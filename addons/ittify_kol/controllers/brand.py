"""The brand side of the self-serve channel, at /brand.

Brands are portal users whose company is marked as a brand. They never see the back office, other brands,
creators' names before they accept, KOL fees or InstaKOL's margin. Every route checks ownership before sudo().
"""
import json
import logging
import math
import re
from datetime import timedelta
from urllib.parse import quote, urlencode

from markupsafe import Markup

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date

from ..models.guard import address
from ..models.life import DELIVERY
from ..services import config, links, stripe, turnstile
from ..services.roster_csv import as_date, number
from .excel import _Book, _filename, client_safe
from .portal import compact

_logger = logging.getLogger(__name__)
LINKISH = re.compile(r"https?:|www\.|://|\.(com|my|net|org|io|xyz|top|shop)\b/?", re.I)  # a name with a link in it is spam
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BRAND_STAGES = ("Plan", "Creators confirm", "Live", "Results")
# Shown on the landing page, marked "Example plan", until the roster can answer for itself. Client prices, not fees.
EXAMPLE_CREATORS = [
    ("TikTok, 1 video", "Beauty, Kuala Lumpur", 68_000, 2_210), ("Instagram, 1 reel", "Lifestyle, Penang", 31_000, 1_170),
    ("TikTok, 1 video", "Skincare, Johor Bahru", 26_000, 910), ("Facebook, 1 post", "Food, Melaka", 18_000, 650),
    ("TikTok, 1 video", "Family, Kota Kinabalu", 64_000, 2_340), ("XiaoHongShu, 1 note", "Beauty, Kuala Lumpur", 52_000, 2_600),
    ("TikTok, 1 video", "Fitness, Kuala Lumpur", 150_000, 6_500), ("Instagram, 1 reel", "Fashion, Kuala Lumpur", 88_000, 4_550),
    ("YouTube, 1 video", "Beauty, Petaling Jaya", 120_000, 6_500), ("TikTok, 1 video", "Comedy, Shah Alam", 210_000, 11_700),
    ("YouTube, 1 video", "Tech, Cyberjaya", 180_000, 10_400),
]
PLATFORM_NAMES = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube", "facebook": "Facebook", "xhs": "XiaoHongShu"}


def ints(values):
    return [int(v) for v in values if str(v).isdigit()]


def _brand():
    user = request.env.user
    if user._is_public() or not user.share:
        return None
    company = user.partner_id.commercial_partner_id.sudo()
    return company if company.is_brand else None


class BrandChannel(http.Controller):

    # ------------------------------------------------------------ helpers

    def _campaign(self, campaign_id):
        campaign = request.env["kol.campaign"].sudo().browse(campaign_id).exists()
        if campaign.is_practice:  # staff trying things out: the same page, with nothing real behind it
            return campaign._practice() if request.env.user.has_group("ittify_kol.group_kol_staff") else None
        brand = _brand()
        if not brand:
            return None
        if not campaign or not campaign.is_self_serve or campaign.client_id.commercial_partner_id != brand:
            return None
        return campaign

    def _render(self, template, values, status=200):
        env = request.env
        currency = env.company.currency_id

        def money(amount, digits=0):
            return f"{currency.symbol} {(amount or 0.0):,.{digits}f}"

        def day(date, pattern="EEE d MMM y"):
            return format_date(env, date, date_format=pattern) if date else ""

        practice = values["campaign"] if values.get("campaign") and values["campaign"].is_practice else False
        values.update(practice=practice, practice_view="brand", money=money, day=day, compact=compact, brand=_brand(), company=env.company.sudo(),
                      flash=request.params.get("message"), flash_error=request.params.get("error"), confirm_email=env.user.login if env.user._kol_must_confirm() else "",
                      stripe_on=stripe.enabled(env) or bool(values.get("campaign") and values["campaign"].is_practice), min_budget=float(config.get(env, "min_budget") or 0),
                      offer_hours=int(config.get(env, "offer_hours") or 48), platform_names=PLATFORM_NAMES,
                      symbol=currency.symbol)
        return request.render(template, values, status=status)

    def _budget(self, value, default=5000):
        """A typed or linked budget, never below the smallest one we take."""
        minimum = float(config.get(request.env, "min_budget") or 0)
        return min(max(number(value) or default, minimum), 1_000_000)

    def _stage(self, campaign):
        if campaign.state == "draft":
            return 0
        if campaign.state == "approved":
            return 1
        if campaign.state == "running":
            return 2
        return 3

    def _creators(self, campaign):
        labels = dict(request.env["kol.account"]._fields["platform"].selection)
        rows = []
        for booking in campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled",)).sorted("id"):
            account = booking.account_id
            revealed = booking.state in ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
            rows.append({
                "id": booking.id, "state": booking.state, "revealed": revealed,
                "name": booking.partner_id.name if revealed else f"Creator {campaign._brand_letter(booking)}",
                "handle": (account.handle or "").lstrip("@") if revealed else "",
                "url": account.profile_url if revealed else "",
                "platform": labels.get(account.platform, ""), "code": account.platform,
                "location": booking.partner_id.kol_location or "",
                "followers": compact(account.followers) if account.followers else "",
                "views": compact(account.median_views) if account.median_views else "",
                "er": f"{account.engagement_rate:.1f}%" if account.engagement_rate else "",
                "niches": booking.partner_id.kol_niche_ids.mapped("name")[:3],
                "languages": booking.partner_id.kol_language_ids.mapped("name"),
                "deliverables": booking.deliverables or "", "price": booking.client_price,
                "verified": bool(booking.account_id.verified_by), "why": client_safe(booking.match_reason), "letter": campaign._brand_letter(booking),
                "posts": [{"url": p.url, "views": compact(p.views), "likes": compact(p.likes)} for p in booking.post_ids]
                if revealed else [],
                "ship": self._parcel(booking) if revealed else None, "ended": booking.ended_how or "no",
            })
        return rows

    @staticmethod
    def _parcel(booking):
        """What the company needs to send the product: only once the creator said yes, and only while the job runs."""
        if booking.campaign_id.delivery != "ship" or not booking.ship_state:
            return None
        return {"id": booking.id, "state": booking.ship_state, "to": booking.ship_to or "", "phone": booking.partner_id.phone or "" if booking.ship_to else "", "with": booking.ship_with or "",
                "ref": booking.ship_ref or "", "sent": booking.sent_on, "got": booking.got_on, "open": booking.state in ("approved", "posted")}

    # ------------------------------------------------------------ public: landing, sign-up

    def _landing_offer(self, stage, budget):
        """What the landing page's plan card says for a budget. brand.js redraws it the same way as the budget moves."""
        symbol, rows, views, spent = stage["symbol"], [], 0, 0
        if stage["open"]:
            hit = next((point for point in reversed(stage["curve"]) if point["budget"] <= budget), None) or {"mix": [], "views": 0, "spent": 0}
            for code in sorted(set(hit["mix"]), key=lambda c: -hit["mix"].count(c)):
                count = hit["mix"].count(code)
                rows.append({"key": str(count), "size": count, "title": PLATFORM_NAMES.get(code, code),
                             "sub": f"{count} creators" if count > 1 else "1 creator", "views": "", "price": ""})
            views, spent, creators = hit["views"], hit["spent"], len(hit["mix"])
            said = f"{symbol} {spent:,.0f} of {symbol} {budget:,.0f}"
        else:
            for person in stage["example"]:
                if spent + person["price"] <= budget:
                    spent, views = spent + person["price"], views + person["views"]
                    rows.append({"key": chr(65 + len(rows)), "size": person["price"], "title": person["title"], "sub": person["sub"],
                                 "views": f"{compact(person['views'])} views", "price": f"{symbol} {person['price']:,.0f}"})
            creators, said = len(rows), f"{symbol} {spent:,.0f} of {symbol} {budget:,.0f}"
        return {"open": stage["open"], "caption": "Your budget buys about" if stage["open"] else "Example plan", "rows": rows, "creators": creators,
                "views": compact(views), "spent": said, "cpv": f"{symbol} {spent / views:.3f}" if views else "0"}

    def _landing_calendar(self):
        """The example calendar: real dates, counted from today."""
        env = request.env
        today = fields.Date.context_today(env.user)
        hours = int(config.get(env, "offer_hours") or 48)
        first = today + timedelta(days=max(3, -(-hours // 24) + 1))
        last = first + timedelta(days=13)
        results = last + timedelta(days=7)
        report = results + timedelta(days=1)
        days = 35.0

        def label(day):
            return format_date(env, day, date_format="d MMM")

        def row(name, text, kind, start, end, when, inside=True):
            return {"name": name, "text": text, "kind": kind, "when": when, "inside": inside,
                    "left": round(100 * (start - today).days / days, 2), "width": round(100 * (end - start).days / days, 2)}

        return {"weeks": [{"left": 20 * i, "label": label(today + timedelta(days=7 * i))} for i in range(5)], "rows": [
            row("Creators say yes", f"Each one gets your offer and has {hours} hours to answer.", "ask", today, first, f"{label(today)} to {label(first - timedelta(days=1))}", False),
            row("Posts go live", "Every link shows up on your page with its views.", "live", first, last + timedelta(days=1), f"{label(first)} to {label(last)}"),
            row("Results come in", "Creators send the numbers only they can see. We check them.", "tail", last + timedelta(days=1), report, f"{label(last + timedelta(days=1))} to {label(results)}"),
            row("Report", "Views, reach, engagement and cost per view.", "end", report, report + timedelta(days=1), label(report), False),
        ]}

    @http.route("/brand", type="http", auth="public", website=True, sitemap=True)
    def brand_home(self, **kw):
        brand = _brand()
        if not brand:
            if kw.get("product") or kw.get("budget") or kw.get("preview"):
                pass  # a shared link can carry a product and budget; staff can look with ?preview=1
            elif request.env.user._is_internal():
                return request.redirect("/app")
            low = float(config.get(request.env, "min_budget") or 0) or 1000.0
            high = max(50_000.0, low * 20)
            budget = self._budget(kw.get("budget"))
            stage = request.env["kol.campaign"].sudo()._brand_curve(low, high)
            stage = {**stage, "low": low, "high": high, "names": PLATFORM_NAMES, "symbol": request.env.company.currency_id.symbol,
                     "example": [{"title": t, "sub": s, "views": v, "price": p} for t, s, v, p in EXAMPLE_CREATORS]}
            ticks = [t for t in (1000, 2000, 5000, 10_000, 20_000, 50_000, 100_000, 200_000) if low <= t <= high]
            at = max(0.0, min(1.0, math.log(budget / low) / math.log(high / low)))
            return self._render("ittify_kol.brand_landing", {
                "product": (kw.get("product") or "")[:120], "budget": budget, "at": round(at, 4),
                "offer": self._landing_offer(stage, budget), "calendar": self._landing_calendar(),
                "stage_json": Markup(json.dumps(stage).replace("<", "\\u003c")),
                "ticks": [(f"{t // 1000}k", round(math.log(t / low) / math.log(high / low), 4)) for t in ticks]})
        campaigns = request.env["kol.campaign"].sudo().search(
            [("is_self_serve", "=", True), ("client_id.commercial_partner_id", "=", brand.id)], order="id desc")
        return self._render("ittify_kol.brand_home", {"campaigns": campaigns, "stage": self._stage})

    @http.route("/brand/estimate", type="http", auth="public", sitemap=False)
    def brand_estimate(self, budget="", platforms="", **kw):
        """Live estimate under the budget field. Totals only; see _brand_estimate."""
        request.env["kol.security.event"].sudo()._limit("budget estimate", 60, 60)
        codes = [p for p in platforms.split(",") if p in PLATFORM_NAMES]
        data = request.env["kol.campaign"].sudo()._brand_estimate(min(number(budget), 1_000_000), codes)
        data["views_text"] = compact(data["views"])
        return request.make_json_response(data, headers={"Cache-Control": "public, max-age=300"})

    @http.route(["/brand/start"], type="http", auth="public", sitemap=False)
    def brand_start(self, product="", budget="", **kw):
        """The landing form lands here: signed-in brands go to the brief, new ones to sign-up, both with it filled in."""
        carry = urlencode({"product": product.strip()[:120], "budget": f"{self._budget(budget):.0f}"})
        return request.redirect(("/brand/new?" if _brand() else "/brand/signup?") + carry)

    @http.route("/brand/terms", type="http", auth="public", sitemap=True)
    def brand_terms(self, **kw):
        return self._render("ittify_kol.brand_terms", {"grace": config.get_int(request.env, "post_grace_days", 3)})

    @http.route("/brand/signup", type="http", auth="public", website=True, methods=["GET", "POST"], sitemap=False)
    def brand_signup(self, **post):
        if _brand():
            return request.redirect("/brand")
        errors = []
        if request.httprequest.method == "POST":
            request.env["kol.security.event"].sudo()._limit("sign-up", 15, 3600)
            if not turnstile.passed(request.env, post, address()):
                errors.append(_("Tick the box to show you're a person, then try again."))
            company = (post.get("company") or "").strip()
            name = (post.get("name") or "").strip()
            email = (post.get("email") or "").strip().lower()
            password = post.get("password") or ""
            if not company or not name:
                errors.append(_("Company and your name are required."))
            elif LINKISH.search(company) or LINKISH.search(name):
                errors.append(_("Type the company's name, without a web address."))
            if not EMAIL.match(email):
                errors.append(_("Enter a valid work email."))
            weak = request.env["res.users"]._kol_password_problem(password, email)
            if weak:
                errors.append(weak)
            if not post.get("terms"):
                errors.append(_("Please agree to the terms."))
            Users = request.env["res.users"].sudo()
            if not errors and Users.with_context(active_test=False).search_count([("login", "=", email)]):
                errors.append(_("An account with this email already exists. Sign in instead."))
            if not errors:
                Partner = request.env["res.partner"].sudo()
                brand = Partner.create({"name": company, "is_company": True, "is_brand": True, "email": email,
                                        "phone": (post.get("phone") or "").strip(), "website": post.get("website") or False})
                person = Partner.create({"name": name, "parent_id": brand.id, "email": email,
                                         "phone": (post.get("phone") or "").strip()})
                Users.with_context(no_reset_password=True).create({
                    "name": name, "login": email, "password": password, "partner_id": person.id, "kol_email_unsure": True,
                    "groups_id": [(6, 0, [request.env.ref("base.group_portal").id])],
                })._kol_ask_email()
                request.env.cr.commit()
                request.session.authenticate(request.db, {"login": email, "password": password, "type": "password"})
                request.env["kol.security.event"].sudo()._note("sign_up", "brand", email)
                carry = {k: post[k][:120] for k in ("product", "budget") if post.get(k)}
                if post.get("then") == "creators":
                    return request.redirect("/brand/creators")
                return request.redirect("/brand/new" + ("?" + urlencode(carry) if carry else ""))
        return self._render("ittify_kol.brand_signup", {
            "errors": errors, "form": post, "budget": self._budget(post["budget"]) if post.get("budget") else 0,
            "turnstile": turnstile.site_key(request.env)})

    # ------------------------------------------------------------ the brief

    def _brief(self, post):
        """What the brief form says, checked: (values for the campaign, what is wrong)."""
        env, form, errors = request.env, request.httprequest.form, []
        today = fields.Date.context_today(env.user)
        product, text = (post.get("product") or "").strip(), (post.get("description") or "").strip()
        budget, minimum = number(post.get("budget")), float(config.get(env, "min_budget") or 0)
        start, end = as_date(post.get("start_date")), as_date(post.get("end_date"))
        delivery = post.get("delivery") if post.get("delivery") in dict(DELIVERY) else "none"
        days = 7 if delivery == "ship" else 3
        if not product:
            errors.append(_("Tell us what the product is."))
        if len(text) < 30:
            errors.append(_("Describe the product and who it's for in a few sentences."))
        if budget < minimum:
            errors.append(_("The minimum budget is %s.", f"{env.company.currency_id.symbol} {minimum:,.0f}"))
        if not start or start < today + timedelta(days=days):
            errors.append(_("Start at least 7 days from today, so creators can answer and the parcel can arrive.") if delivery == "ship"
                          else _("Start at least 3 days from today, so creators have time to accept."))
        if not end or (start and end < start):
            errors.append(_("The end date must be after the start date."))
        if delivery == "visit" and len((post.get("delivery_note") or "").strip()) < 5:
            errors.append(_("Say where creators should come, and when."))
        platforms = env["kol.platform"].sudo().browse(ints(form.getlist("platform"))).exists()
        languages = env["kol.language"].sudo().browse(ints(form.getlist("language"))).exists()
        niches = env["kol.niche"].sudo().browse(ints(form.getlist("niche"))).exists()
        if not platforms:
            errors.append(_("Pick at least one platform."))
        if (post.get("product_url") or "").strip() and not links.web(post["product_url"]):
            errors.append(_("The product link doesn't look right. Paste it from your browser."))
        return {
            "name": product[:80], "product_name": product[:120], "product_url": links.web(post.get("product_url")) or False, "brief": text[:4000],
            "objective": post.get("objective") if post.get("objective") in dict(env["kol.campaign"]._fields["objective"].selection) else "awareness",
            "budget": min(budget, 1_000_000), "start_date": start, "end_date": end, "platform_ids": [(6, 0, platforms.ids)], "language_ids": [(6, 0, languages.ids)],
            "niche_ids": [(6, 0, niches.ids)], "niches_by": "brand" if niches else False,
            "target_location": (post.get("location") or "").strip()[:80] or False, "avoid_brands": (post.get("avoid") or "").strip()[:200] or False,
            "open_deal": bool(post.get("open_deal")), **self._brief_extra(post, delivery)}, errors

    @staticmethod
    def _brief_extra(post, delivery):
        return {"must_do": (post.get("must_do") or "").strip()[:1500] or False, "must_not": (post.get("must_not") or "").strip()[:1000] or False,
                "delivery": delivery, "delivery_note": (post.get("delivery_note") or "").strip()[:1000] or False}

    def _brief_page(self, errors, form, campaign=None):
        env = request.env
        today = fields.Date.context_today(env.user)
        chosen = request.httprequest.form
        if campaign and not errors:
            picked = campaign.platform_ids.ids, campaign.language_ids.ids, campaign.niche_ids.ids if campaign.niches_by == "brand" else []
        else:
            picked = ints(chosen.getlist("platform")), ints(chosen.getlist("language")), ints(chosen.getlist("niche"))
        budget = self._budget(form.get("budget"))
        return self._render("ittify_kol.brand_new", {
            "errors": errors, "form": form, "edit": campaign, "platforms": env["kol.platform"].sudo().search([]), "languages": env["kol.language"].sudo().search([]),
            "niches": env["kol.niche"].sudo().search([]), "picked_niches": picked[2], "objectives": env["kol.campaign"]._fields["objective"].selection, "deliveries": DELIVERY, "earliest": fields.Date.to_string(today + timedelta(days=3)),
            "picked_platforms": picked[0], "picked_languages": picked[1], "estimate": env["kol.campaign"].sudo()._brand_estimate(budget), "budget": budget})

    @http.route("/brand/new", type="http", auth="user", website=True, methods=["GET", "POST"])
    def brand_new(self, **post):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        env, errors = request.env, []
        if request.httprequest.method == "POST":
            values, errors = self._brief(post)
            if not errors:
                env["kol.security.event"].sudo()._limit("new plans", 15, 86400, f"brand{brand.id}")
                campaign = env["kol.campaign"].sudo().create({
                    **values, "client_id": env.user.partner_id.id, "is_self_serve": True, "user_id": env.ref("base.user_admin").id})
                campaign.action_brand_plan()
                return request.redirect(f"/brand/c/{campaign.id}")
        return self._brief_page(errors, post)

    @http.route("/brand/c/<int:campaign_id>/edit", type="http", auth="user", methods=["GET", "POST"])
    def brand_edit(self, campaign_id, **post):
        """Change the brief until the plan is paid. The plan is built again from the new one."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_own or campaign.is_practice:
            return request.redirect("/brand")
        here = f"/brand/c/{campaign.id}"
        if campaign.state != "draft":
            return request.redirect(f"{here}?error={quote(_('The offers are out, so the brief stays as it is.'))}")
        if request.httprequest.method == "GET":
            return self._brief_page([], {
                "product": campaign.product_name or campaign.name, "description": campaign.brief or "", "product_url": campaign.product_url or "", "objective": campaign.objective,
                "budget": f"{campaign.budget:.0f}", "start_date": fields.Date.to_string(campaign.start_date), "end_date": fields.Date.to_string(campaign.end_date),
                "location": campaign.target_location or "", "avoid": campaign.avoid_brands or "", "open_deal": "1" if campaign.open_deal else "", "must_do": campaign.must_do or "",
                "must_not": campaign.must_not or "", "delivery": campaign.delivery, "delivery_note": campaign.delivery_note or ""}, campaign)
        values, errors = self._brief(post)
        if errors:
            return self._brief_page(errors, post, campaign)
        request.env["kol.security.event"].sudo()._limit("plan changes", 40, 86400, f"plan{campaign.client_id.commercial_partner_id.id}")
        try:
            campaign._close_payment_page()
        except UserError as exc:
            return request.redirect(f"{here}?error={quote(exc.args[0])}")
        # A new brief means new judgements: nothing Claude said about the old one is kept.
        campaign.write({**values, "match_cache": False, "plan_summary": False})
        campaign.action_brand_plan()
        return request.redirect(f"{here}?message={quote(_('Brief saved.'))}")

    @http.route("/brand/c/<int:campaign_id>/delete", type="http", auth="user", methods=["POST"])
    def brand_delete(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice or campaign.is_own or campaign.state != "draft":
            return request.redirect("/brand")
        try:
            campaign._close_payment_page()
            if campaign.refund_ids or campaign.amount_paid:
                raise UserError(_("Money came in for this plan, so it stays on file."))
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
        name = campaign.name
        campaign.unlink()
        return request.redirect(f"/brand?message={quote(_('%s is deleted.', name))}")

    @http.route("/brand/c/<int:campaign_id>/cancel", type="http", auth="user", methods=["POST"])
    def brand_cancel(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice or campaign.is_own:
            return request.redirect("/brand")
        if not campaign._brand_may_cancel():
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('A creator already said yes, so this can only be cancelled by writing to us.'))}")
        campaign._cancel(_("Cancelled by the brand"))
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Cancelled. Your money is on its way back.'))}")

    # ------------------------------------------------------------ sending the product

    @http.route("/brand/c/<int:campaign_id>/ship/<int:booking_id>", type="http", auth="user", methods=["POST"])
    def brand_ship(self, campaign_id, booking_id, courier="", ref="", **kw):
        campaign = self._campaign(campaign_id)
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id and b.state in ("approved", "posted")) if campaign else None
        if not booking:
            return request.redirect("/brand")
        try:
            booking._ship(courier, ref)
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Marked as sent. %s has been told.', booking.partner_id.name))}")

    @http.route("/brand/c/<int:campaign_id>/addresses.xlsx", type="http", auth="user")
    def brand_addresses(self, campaign_id, **kw):
        """Everyone still waiting for a parcel, for a courier's bulk form."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.delivery != "ship":
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("downloads", 30, 3600, f"user{request.env.uid}")
        x = _Book()
        sheet = x.book.add_worksheet("Parcels")
        x.table(sheet, 0, [("Creator", 26), ("Phone", 18), ("Address", 60), ("For", 24)])
        for row, booking in enumerate(campaign.booking_ids.filtered(lambda b: b.state == "approved" and b.ship_state == "to_send"), 1):
            for col, (value, look) in enumerate([(booking.partner_id.name, x.cell), (booking.partner_id.phone or "", x.text), (booking.ship_to or "", x.cell), (booking.deliverables or "", x.cell)]):
                sheet.write(row, col, value, look)
        return x.response(_filename(f"{campaign.name} parcels") + ".xlsx")

    # ------------------------------------------------------------ one campaign

    @http.route("/brand/c/<int:campaign_id>", type="http", auth="user", website=True)
    def brand_campaign(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/brand")
        if campaign.is_own:
            return self._own_page(campaign)
        if not campaign.is_practice and not campaign._plan_ready():
            waited = (fields.Datetime.now() - campaign.planning).total_seconds()
            return self._render("ittify_kol.brand_planning", {"campaign": campaign, "refresh": 3, "line": min(int(waited // 7), 3)})
        creators = self._creators(campaign)
        plan = [c for c in creators if c["state"] not in ("declined",)]
        total = sum(c["price"] for c in plan)
        unseen = [c for c in plan if not c["views"]]  # XiaoHongShu shows no views, so those creators aren't in the estimate or its cost
        views, soonest = campaign.est_views, fields.Date.context_today(request.env.user) + timedelta(days=campaign._lead_days())
        report = False
        if campaign.state in ("running", "insights", "reporting", "done"):
            campaign._ensure_report_token()
            report = f"/report/{campaign.report_token}"
        return self._render("ittify_kol.brand_campaign", {
            "campaign": campaign, "creators": plan, "declined": [c for c in creators if c["state"] == "declined"],
            "total": total, "est_views": compact(views) if views else "",
            "cpv": ((total - sum(c["price"] for c in unseen)) / views) if views else 0, "unseen": unseen, "budget_left": (campaign.budget or 0) - total,
            "asked": self._asked(campaign) if campaign.state == "draft" else [],
            "too_soon": campaign.state == "draft" and campaign.start_date < soonest, "earliest": fields.Date.to_string(soonest),
            "parcels": [c for c in plan if c["ship"] and c["ship"]["state"] == "to_send"], "may_cancel": not campaign.is_practice and campaign._brand_may_cancel(),
            "delivery": dict(DELIVERY).get(campaign.delivery), "coming_back": sum(campaign.refund_ids.filtered(lambda r: r.state != "sent" and not r.again).mapped("amount")),
            "stage": self._stage(campaign), "stages": BRAND_STAGES, "report": report,
            "objective": dict(campaign._fields["objective"].selection).get(campaign.objective),
        })

    @http.route("/brand/c/<int:campaign_id>/remove/<int:booking_id>", type="http", auth="user", methods=["POST"])
    def brand_remove(self, campaign_id, booking_id, **kw):
        campaign = self._campaign(campaign_id)
        if campaign and campaign.state == "draft":
            try:
                campaign.booking_ids.filtered(lambda b: b.id == booking_id and b.state == "shortlisted").unlink()
            except UserError as exc:
                return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
            campaign._settle_pitches()
        return request.redirect(f"/brand/c/{campaign_id}")

    def _asked(self, campaign):
        """Creators who asked to be on this, with no name: brands learn who it is once they're booked."""
        labels = dict(request.env["kol.account"]._fields["platform"].selection)
        rows = []
        for pitch in campaign.pitch_ids.filtered(lambda p: p.state == "new" and p.partner_id.kol_stage != "prospect").sorted("id")[:30]:
            account, partner = pitch.account_id, pitch.partner_id
            rows.append({"id": pitch.id, "code": account.platform, "platform": labels.get(account.platform, ""), "location": partner.kol_location or "",
                         "tags": ", ".join(partner.kol_niche_ids.mapped("name")[:3] + partner.kol_language_ids.mapped("name")),
                         "followers": compact(account.followers) if account.followers else "", "views": compact(account.median_views) if account.median_views else "",
                         "er": f"{account.engagement_rate:.1f}%" if account.engagement_rate else "", "price": request.env["kol.booking"].sudo()._with_markup(pitch.price)})
        return rows

    @http.route("/brand/c/<int:campaign_id>/pick/<int:pitch_id>", type="http", auth="user", methods=["POST"])
    def brand_pick(self, campaign_id, pitch_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft":
            return request.redirect("/brand")
        try:
            campaign._pick(request.env["kol.pitch"].sudo().browse(pitch_id).exists())
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}#asked")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Added to your plan.'))}")

    @http.route("/brand/c/<int:campaign_id>/refill", type="http", auth="user", methods=["POST"])
    def brand_refill(self, campaign_id, budget=None, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft":
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("plan changes", 40, 86400, f"plan{campaign.client_id.commercial_partner_id.id}")
        start, end = as_date(kw.get("start_date")), as_date(kw.get("end_date"))
        if start and end and (start, end) != (campaign.start_date, campaign.end_date):
            if start < fields.Date.context_today(request.env.user) + timedelta(days=campaign._lead_days()) or end < start:
                return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('Start at least %s days from today, and end after that.', campaign._lead_days()))}")
            campaign.write({"start_date": start, "end_date": end})
        if budget:
            value = number(budget)
            if value >= float(config.get(request.env, "min_budget") or 0):
                campaign.budget = value
        keep = campaign.booking_ids.filtered(lambda b: b.state == "shortlisted" and not kw.get("rebuild"))
        try:
            added = campaign.with_context(kol_no_ai=True)._build_plan(keep=keep)
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
        campaign._reasons_soon()
        if added:
            message = _("Creators added: %s.", added)
        else:
            most, left = config.get_int(request.env, "max_creators", 12), campaign.budget - sum(campaign.booking_ids.mapped("client_price"))
            if len(campaign.booking_ids) >= most and left > campaign.budget * 0.15:
                message = _("Saved. A plan holds %s creators and yours is full. To use the rest, press Start the plan over and we pick bigger names.", most)
            else:
                message = _("Saved. No more creators fit the money left.") if campaign.booking_ids else _("Saved. We keep looking for creators.")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(message)}")

    @http.route("/brand/c/<int:campaign_id>/pay", type="http", auth="user", methods=["POST"])
    def brand_pay(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/brand")
        if not kw.get("terms"):
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('Please agree to the campaign terms.'))}#pay")
        if not campaign.is_practice and request.env.user._kol_must_confirm():
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('Confirm your email first. We sent a link to %s.', request.env.user.login))}#pay")
        if campaign.is_practice:
            campaign._practice_step()
            return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Payment received. Creators are getting their offers now.'))}")
        try:
            url = campaign._brand_checkout(request.env["ir.config_parameter"].sudo().get_param("web.base.url"))
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}#pay")
        except stripe.StripeError as exc:  # its own words are for us, not for the brand
            _logger.warning("No payment page for campaign %s: %s", campaign_id, exc)
            log = request.env["kol.security.event"].sudo()
            if log._hit("toldpay", "stripe", 1, 900):
                log._note("payment", f"A brand couldn't open the payment page: {exc}", request.env.user.login, alert=True)
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('The payment page did not open, and nothing was charged. Try again in a few minutes.'))}#pay")
        return request.redirect(url, local=False)

    @http.route("/brand/c/<int:campaign_id>/paid", type="http", auth="user")
    def brand_paid(self, campaign_id, session_id=None, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/brand")
        try:
            ok = campaign._brand_confirm_payment(session_id)
        except stripe.StripeError as exc:
            _logger.warning("Payment check failed for campaign %s: %s", campaign_id, exc)
            ok = False
        message = _("Payment received. Creators are getting their offers now.") if ok else \
            _("We're still waiting for the payment to clear. This page updates once it does.")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(message)}")

    @http.route("/brand/stripe/webhook", type="http", auth="public", methods=["POST"], csrf=False)
    def stripe_webhook(self, **kw):
        payload = request.httprequest.get_data()
        if not stripe.verify_webhook(request.env, payload, request.httprequest.headers.get("Stripe-Signature")):
            return request.make_response("bad signature", status=400)
        event = json.loads(payload or b"{}")
        obj = (event.get("data") or {}).get("object") or {}
        if event.get("type") in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            campaign_id = int(number((obj.get("metadata") or {}).get("campaign_id")))
            campaign = request.env["kol.campaign"].sudo().browse(campaign_id).exists()
            if campaign:
                campaign._brand_confirm_payment(obj.get("id"))
        elif event.get("type") in ("charge.dispute.created", "charge.dispute.closed", "charge.refunded", "checkout.session.async_payment_failed", "refund.failed"):
            request.env["kol.campaign"].sudo()._stripe_event(event["type"], obj)
        return request.make_response("ok")
