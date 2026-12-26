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

from ..models.drafts import CLIP_DAYS
from ..models.guard import address
from ..models.layout import between
from ..models.life import DELIVERY
from ..models.sales import RATES
from ..models.selfserve import ACCEPTED
from ..services import config, links, makes, stripe, turnstile, words
from ..services.roster_csv import as_date, ints, number
from . import steps
from .excel import _Book, _filename, client_safe
from .portal import compact

_logger = logging.getLogger(__name__)
LINKISH = re.compile(r"https?:|www\.|://|\.(com|my|net|org|io|xyz|top|shop)\b/?", re.I)  # a name with a link in it is spam
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BRAND_STAGES = ("Plan", "Creators confirm", "Live", "Results")
# Until there are creators to sell, the landing page shows what posts like these usually do and says "For example": (views, client price).
EXAMPLE_CREATORS = [(68_000, 2_210), (31_000, 1_170), (26_000, 910), (18_000, 650), (64_000, 2_340), (52_000, 2_600), (150_000, 6_500), (88_000, 4_550), (120_000, 6_500), (210_000, 11_700), (180_000, 10_400)]
PLATFORM_NAMES = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube", "facebook": "Facebook", "xhs": "XiaoHongShu"}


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
        if not campaign or not campaign.is_self_serve or campaign.client_id.commercial_partner_id != brand or not request.env.user._kol_sees(campaign):
            return None
        return campaign

    @staticmethod
    def _houses():
        """The brands this person may work for."""
        brand = _brand()
        return request.env["kol.house"]._of(brand, request.env.user) if brand else request.env["kol.house"].sudo().browse()

    def _first(self, post, edit=None):
        """Whom this brand wants asked first: InstaKOL creators from one of its lists, those of a campaign it runs again, or the one creator it's about: whose own page it comes from (`who`), who did the campaign it runs again, or whom the plan is about that's being changed. {name, people, how, one, card}: `one` is the last of these, and `card` what they can be booked for in a new brief."""
        brand, how, Roster = _brand(), post.get("first") or "", request.env["kol.roster"]
        like = self._like(post) if brand and not edit else None
        who = (request.env["res.partner"]._by_link(post.get("who")) or like and like._did_one()) if brand and not edit else None
        page = who._page() if who else None
        if page and who._can_book(page):
            return {"name": who.name, "people": who, "how": "first" if how == "first" else "only", "one": who, "card": who._card_for("brand", page)}
        roster = Roster._of(brand).filtered(lambda r: str(r.id) == str(post.get("list") or "")) if brand else Roster
        if roster:
            name, people = roster.name, roster._here() & Roster._worked_with(brand)
        elif like and not like.is_own:
            name, people = _("The creators of %s", like.name), like.booking_ids.filtered(lambda b: not b.is_own and b.state in ACCEPTED).partner_id & Roster._worked_with(brand)
        else:
            name, people = _("The ones you asked for"), edit.first_ids if edit else request.env["res.partner"].sudo().browse()
        how = how if how in ("first", "only", "new") else ("only" if edit.only_first else "first") if edit and people else "first"
        return {"name": name, "people": people, "how": how, "one": people if edit and len(people) == 1 else None, "card": []}

    def _costs(self, first, make, post):
        """What a brand pays for the one creator its brief is about, for what it chose so far. 0 for every other brief."""
        return request.env["kol.campaign"].sudo()._one_costs(first["one"], make, self._length(post, make), post.get("ads"), post.get("quiet")) if first["card"] else 0

    def _for_house(self, post, errors, edit=None):
        """Which of the company's brands a brief is for: one it has, or a new one typed here. An agency always says."""
        brand, mine, chosen = _brand(), self._houses(), post.get("house") or ""
        house = mine.filtered(lambda h: str(h.id) == chosen)
        limited = bool(request.env.user.sudo().kol_house_ids)
        name = (post.get("house_new") or "").strip()
        if not house and name and not limited:
            if LINKISH.search(name):
                errors.append(_("Type the brand's name, without a web address."))
                return house
            house = request.env["kol.house"]._named(brand, name) if not errors else house
        if not house and not errors and brand and (limited or brand.kol_client_kind == "agency"):
            errors.append(_("Say which brand it's for."))
        return house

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
        if campaign.state == "approved" or campaign.state == "done" and campaign.payment_state == "refunded" and not campaign.booking_ids.filtered(lambda b: b.ended_how in ("missed", "case")):
            return 1  # nobody took it, or it was cancelled: it never went live
        if campaign.state == "running":
            return 2
        return 3

    def _creators(self, campaign):
        """One row for each creator on the campaign, with everything they do on it. Names only once they said yes."""
        labels, extra = dict(request.env["kol.account"]._fields["platform"].selection), campaign._extra()
        rows = []
        for pack in campaign.booking_ids.filtered(lambda b: b.state != "cancelled" and b.stage_id not in extra).sorted("id")._packs():
            here = pack.filtered(lambda b: b.state != "declined") or pack
            booking, booked = here[:1], here.filtered(lambda b: b.state in ACCEPTED)
            account, partner, own = booking.account_id, booking.partner_id, booking.is_own
            revealed, known = bool(booked) or own, campaign._known_already(partner)
            accounts = [{"code": a.platform, "platform": labels.get(a.platform, ""), "handle": a._shown(instead="") if revealed or known else ""} for a in here.account_id]
            views = {b.account_id: b.median_views for b in here if b.median_views and b.stage_id.make not in makes.SEEN}
            jobs = [{
                "id": b.id, "stage": b.stage_id.name or "", "stage_id": b.stage_id.id, "state": b.state, "made": b.deliverables or "", "when": campaign._dates_text(b._from(), b._by()) if b.stage_id else "", "begun": bool(b.stage_id and b.stage_id._begun()),
                "draft": b._draft_now() if b.state == "approved" else "", "missing": b._missing(), "ended": b.ended_how or "", "label": self._job_label(b), "goal": compact(b._promise()) if b._promise() else "", "less": bool(b.views_cut), "again": b.views_again_on if not b.views_done else False,
                "gone": bool(b.post_ids.filtered(lambda p: p.gone_on and p.gone_told and not p.gone_ok)),
                "posts": [{"url": p.url, "views": compact(p.views), "likes": compact(p.likes), "story": p.content_format in makes.OVER} for p in b.post_ids] if revealed else []} for b in pack]
            rows.append({
                "id": booking.id, "state": "offered" if here.filtered(lambda b: b.state == "offered") and not booked else booking.state, "revealed": revealed, "group": booking.group_id.id, "own": own,
                "name": partner.name if revealed or known else f"Creator {campaign._brand_letter(booking)}",
                "url": account.profile_url if revealed else "", "accounts": accounts, "platform": labels.get(account.platform, ""), "code": account.platform,
                "location": partner.kol_location or "", "followers": compact(max(here.account_id.mapped("followers") or [0])) if any(here.account_id.mapped("followers")) else "",
                "views": compact(max(views.values())) if views else "", "counted": any(b.stage_id.make not in makes.SEEN for b in here), "er": f"{account.engagement_rate:.1f}%" if account.engagement_rate else "",
                "niches": partner.kol_niche_ids.mapped("name")[:3], "languages": partner.kol_language_ids.mapped("name"),
                "deliverables": booking.deliverables or "", "price": sum(here.mapped("client_price")), "seen": sum(b.client_price for b in here if b._expected_views()),  # `seen`: what is paid for posts whose views can be counted
                "verified": bool(here.account_id.filtered("verified_by")), "checked": bool(partner.kol_known_on) and not own, "why": client_safe(booking.match_reason), "letter": campaign._brand_letter(booking), "jobs": jobs, "by_stage": {job["stage_id"]: job for job in jobs},
                "posts": [p for job in jobs for p in job["posts"]], "ship": self._parcel(booking._parcel_booking()) if revealed else None, "ended": booking.ended_how or "no", "talk": booking._talk("brand") if booked else None,
            })
        return rows

    @staticmethod
    def _job_label(booking):
        """Where one stage of one creator is, in the brand's words."""
        now = booking._draft_now() if booking.state == "approved" else ""
        if booking.handed_on:
            return _("You have it")
        if booking.state == "approved" and now in ("none", "sent", "change"):
            return {"none": _("Video to come") if booking._is_clip() else _("Draft to come"), "sent": _("Video to answer") if booking._is_clip() else _("Draft to answer"), "change": _("Making your change")}[now]
        if booking.state == "approved" and (booking.stage_id._begun() if booking.stage_id else booking.campaign_id.state == "running") and not booking.post_ids:
            return _("Post to come")
        if booking.state in ("approved", "posted") and booking.post_ids and booking._missing():
            return _("%(done)s of %(all)s posted", done=len(booking.post_ids), all=booking.posts_expected)
        return {"shortlisted": "", "proposed": _("Not invited yet"), "offered": _("Waiting for an answer"), "approved": _("Booked"), "posted": _("Posted"), "insights_due": _("Results coming in"),
                "insights_ok": _("Results in"), "billed": _("Results in"), "paid": _("Results in"), "declined": {"missed": _("Didn't post"), "case": _("Money back")}.get(booking.ended_how) or _("Out")}.get(booking.state, "")

    @staticmethod
    def _parcel(booking):
        """What the company needs to send the product: only once the creator said yes, and only while the job runs."""
        if booking.campaign_id.delivery != "ship" or not booking.ship_state:
            return None
        return {"id": booking.id, "state": booking.ship_state, "to": booking.ship_to or "", "phone": booking.partner_id.phone or "" if booking.ship_to else "", "with": booking.ship_with or "",
                "ref": booking.ship_ref or "", "sent": booking.sent_on, "got": booking.got_on, "open": bool(booking._mine().filtered(lambda b: b.state in ("approved", "posted")))}

    # ------------------------------------------------------------ public: landing, sign-up

    @staticmethod
    def _landing_range():
        """The smallest and the biggest budget the slider goes to."""
        low = float(config.get(request.env, "min_budget") or 0) or 1000.0
        return low, max(50_000.0, low * 20)

    @staticmethod
    def _landing_curve(stage):
        """How many creators and views each budget buys. Until there are creators to sell, the examples: each budget takes what still fits."""
        if stage["open"]:
            return [{k: point[k] for k in ("budget", "creators", "views")} for point in stage["curve"]]
        curve = []
        for budget in range(500, 50_001, 100):
            people = views = spent = 0
            for seen, price in EXAMPLE_CREATORS:
                if spent + price <= budget:
                    people, views, spent = people + 1, views + seen, spent + price
            if people and (not curve or curve[-1]["views"] < views):
                curve.append({"budget": budget, "creators": people, "views": views})
        return curve

    @staticmethod
    def _landing_offer(curve, budget, is_open):
        """What the pile shows for a budget. brand.js reads the curve the same way as the budget moves."""
        hit = next((point for point in reversed(curve) if point["budget"] <= budget), None)
        shown, people = hit or (curve or [{"creators": 1, "views": 0}])[0], hit["creators"] if hit else 1
        return {"about": _("A bit more, and you get") if not hit else _("About") if is_open else _("For example"), "creators": people, "views": compact(shown["views"]) if shown["views"] else "",
                "size": "is-many" if people > 5 else ""}

    @http.route("/brand", type="http", auth="public", website=True, sitemap=True)
    def brand_home(self, **kw):
        brand = _brand()
        if not brand:
            if kw.get("product") or kw.get("budget") or kw.get("preview"):
                pass  # a shared link can carry a product and budget; staff can look with ?preview=1
            elif request.env.user._is_internal():
                return request.redirect("/app")
            low, high = self._landing_range()
            budget = self._budget(kw.get("budget"))
            stage = request.env["kol.campaign"].sudo()._brand_curve(low, high)
            curve, symbol = self._landing_curve(stage), request.env.company.currency_id.symbol
            at = max(0.0, min(1.0, math.log(budget / low) / math.log(high / low)))
            return self._render("ittify_kol.brand_landing", {
                "product": (kw.get("product") or "")[:120], "budget": budget, "at": round(at, 4), "offer": self._landing_offer(curve, budget, stage["open"]),
                "stage_json": Markup(json.dumps({"low": low, "high": high, "symbol": symbol, "open": stage["open"], "curve": curve}).replace("<", "\\u003c"))})
        houses = self._houses()
        chosen = houses.filtered(lambda h: str(h.id) == str(kw.get("for") or ""))
        campaigns = request.env["kol.campaign"].sudo().search(
            [("is_self_serve", "=", True), ("client_id.commercial_partner_id", "=", brand.id), *request.env.user._kol_seen(), *([("house_id", "=", chosen.id)] if chosen else [])], order="id desc")
        needs = {c.id: self._needs(c) for c in campaigns}

        def turn(c):
            """What can't wait first, then what is ready to pay, what runs, what isn't finished, what is over."""
            if needs[c.id]:
                return 0 if needs[c.id][1] else 3 if c.designing else 1
            return 4 if c.state in ("reporting", "done") else 2
        campaigns = campaigns.sorted(turn)
        return self._render("ittify_kol.brand_home", {"campaigns": campaigns if kw.get("all") or len(campaigns) < 14 else campaigns[:12], "more": len(campaigns), "stage": self._stage, "needs": needs, "houses": houses, "house": chosen})

    @staticmethod
    def _needs(campaign):
        """What this campaign waits for from the brand, as (words, is it late soon). None while it runs by itself."""
        if campaign._cases_for("brand").filtered(lambda c: c.state == "open" and c._other() == "brand"):
            return _("A problem to answer"), True
        questions = len(campaign._open_questions())
        if questions:
            return (_("1 question to answer") if questions == 1 else _("%s questions to answer", questions)), True
        if campaign.state == "draft":
            if campaign.designing:
                return _("Finish your calendar"), False
            if campaign.is_own:
                return _("Ready to send"), False
            if campaign.ask_only and not campaign.booking_ids:
                asked = len(campaign.pitch_ids.filtered(lambda p: p.state == "new"))
                return ((_("1 creator asked") if asked == 1 else _("%s creators asked", asked)), False) if asked else None
            return None if campaign.plan_waiting or not campaign._plan_ready() else (_("Review and pay"), False)
        going = campaign.booking_ids.filtered(lambda b: b.state in ("approved", "posted"))
        drafts = going.draft_ids.filtered(lambda d: d.state == "sent" and d.booking_id.state == "approved")
        if drafts:
            return (_("1 draft to answer") if len(drafts) == 1 else _("%s drafts to answer", len(drafts))), True
        parcels = going.filtered(lambda b: b.ship_state == "to_send").partner_id if campaign.delivery == "ship" else []
        if parcels:
            return (_("1 parcel to send") if len(parcels) == 1 else _("%s parcels to send", len(parcels))), True
        talks = campaign._talks("brand")
        if talks:
            return (_("%s wrote to you", talks[0][0].partner_id.name) if len(talks) == 1 else _("%s creators wrote to you", len(talks))), False
        return (_("Pay for the new post") if campaign._only_one() else _("Pay for your new stage"), False) if campaign._extra() else None

    @staticmethod
    def _before_ads(budget, ads, quiet=""):
        """What is left of a budget for the posts themselves when running them as ads, or keeping competitors away, is part of the price."""
        Campaign = request.env["kol.campaign"].sudo()
        return budget / (1 + Campaign._ad_choice(ads)["ad_percent"] / 100.0) / (1 + Campaign._deal_choice({"quiet": quiet})["quiet_percent"] / 100.0)

    @http.route("/brand/estimate", type="http", auth="public", sitemap=False)
    def brand_estimate(self, budget="", platforms="", ads="", quiet="", who="", **kw):
        """The number beside the brief while it's filled in: what a budget buys, in totals (_brand_estimate), or what the creator costs a brand came to book (`who`). For brands only: whoever tries enough budgets knows what somebody costs."""
        request.env["kol.security.event"].sudo()._limit("budget estimate", 60, 60)
        first = self._first({"who": who, "like": kw.get("like")}) if who or kw.get("like") else None
        if not _brand() or first and not first["card"]:
            raise request.not_found()
        if first:
            costs = self._costs(first, self._drawn(kw, first["card"]), {**kw, "ads": ads, "quiet": quiet})
            data = {"costs": costs, "text": f"{request.env.company.currency_id.symbol} {costs:,.0f}"}
        else:
            data = request.env["kol.campaign"].sudo()._brand_estimate(self._before_ads(min(number(budget), 1_000_000), ads, quiet), [p for p in platforms.split(",") if p in PLATFORM_NAMES])
            data["views_text"] = compact(data["views"]) if data["views"] else ""
        return request.make_json_response(data, headers={"Cache-Control": "private, no-store"})

    @http.route(["/brand/start"], type="http", auth="public", sitemap=False)
    def brand_start(self, product="", budget="", **kw):
        """The landing form lands here: signed-in brands go to the brief, new ones to sign-up, both with it filled in."""
        carry = urlencode({"product": product.strip()[:120], "budget": f"{self._budget(budget):.0f}"})
        return request.redirect(("/brand/new?" if _brand() else "/brand/signup?") + carry)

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
                brand = Partner.create({"name": company, "is_company": True, "is_brand": True, "email": email, "kol_client_kind": "agency" if post.get("kind") == "agency" else "brand",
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
                request.env["kol.agreement"].sudo()._joined(Users.search([("login", "=", email)], limit=1), "brand", "privacy")
                carry = {k: post[k][:120] for k in ("product", "budget") if post.get(k)}
                if request.env["res.partner"]._by_link(post.get("card")):  # they came from a creator's own page: back to where they were going
                    return request.redirect(f"/brand/card/{quote(post['card'][:60], safe='')}" + ("?book=1" if post.get("book") else ""))
                if post.get("then") == "creators":
                    return request.redirect("/brand/creators")
                return request.redirect("/brand/new" + ("?" + urlencode(carry) if carry else ""))
        budget = self._budget(post.get("budget"))
        stage = request.env["kol.campaign"].sudo()._brand_curve(*self._landing_range()) if post.get("product") else None
        return self._render("ittify_kol.brand_signup", {
            "errors": errors, "form": post, "who": request.env["res.partner"]._by_link(post.get("card")), "product": (post.get("product") or "")[:60], "offer": self._landing_offer(self._landing_curve(stage), budget, stage["open"]) if stage else None,
            "turnstile": turnstile.site_key(request.env)})

    # ------------------------------------------------------------ the brief

    @staticmethod
    def _drawn(post, card=()):
        """Which shape the brand chose to start from. In a brief about one creator: what they should make, out of what's on their `card`."""
        kinds = [make for make, _much in card]
        return post.get("shape") if post.get("shape") in (kinds or makes.SHAPES) else (kinds or ["once"])[0]

    def _brief(self, post, edit=None, first=None):
        """What the brief form says, checked: (values for the campaign, what is wrong). `first`: whom it wants asked first."""
        env, form, errors = request.env, request.httprequest.form, []
        first = first or self._first(post, edit)
        today = fields.Date.context_today(env.user)
        product, text = (post.get("product") or "").strip(), (post.get("description") or "").strip()
        budget, minimum = number(post.get("budget")), float(config.get(env, "min_budget") or 0)
        start, end = as_date(post.get("start_date")), as_date(post.get("end_date"))
        delivery = post.get("delivery") if post.get("delivery") in dict(DELIVERY) else "none"
        drawn = self._drawn(post, first["card"])
        days, make = 7 if delivery == "ship" else 3, edit._one_stage().make if edit else makes.ONCE.get(drawn) or (drawn if first["card"] else "")
        named = make and make != "any"  # it says what everyone makes, so where it goes is clear
        if make in makes.NO_ADS:  # these questions aren't asked for it
            post = {**post, "ads": "", "stay": "", "sales": "" if make == "clip" else post.get("sales")}
        if named and not makes.in_public(makes.MAKES[make][2], make):  # nor is this one, where nobody can count the views
            post = {**post, "pay_by": "post"}
        if edit and not edit._plain():  # its dates are on the calendar
            start, end = edit.start_date, edit.end_date
        costs = self._costs(first, make, post)
        if first["one"] and first["how"] == "only":  # nobody else is asked, so what they cost is the budget. After a change that's worked out again (_budget_for_one)
            budget = max(costs or (edit.budget if edit else 0), minimum)
        if first["card"] and post.get("shape") not in dict(first["card"]):  # they took that price away while the form was open
            errors.append(steps.on(1, _("%s doesn't offer that any more. Choose something else.", first["one"]._first())))
        if not product:
            errors.append(_("Tell us what the product is."))
        if len(text) < 30:
            errors.append(_("Describe the product and who it's for in a few sentences."))
        reach = words.contact(f"{product}\n{text}")
        if reach:
            errors.append(_("Creators read the description, so leave %s out of it. What every post needs goes under Rules for their posts.", reach))
        if budget < minimum:
            errors.append(_("The minimum budget is %s.", f"{env.company.currency_id.symbol} {minimum:,.0f}"))
        elif budget < costs:
            errors.append(steps.on(2, _("%(name)s alone costs %(price)s. Type at least that much.", name=first["one"]._first(), price=f"{env.company.currency_id.symbol} {costs:,.0f}")))
        if edit and not edit._plain():
            pass
        elif make == "clip" and (not start or start < today + timedelta(days=days + makes.MADE)):
            errors.append(steps.on(1, _("Start at least %s days from today, so creators can answer and film it.", days + makes.MADE)))
        elif not start or start < today + timedelta(days=days):
            errors.append(steps.on(1, _("Start at least 7 days from today, so creators can answer and the parcel can arrive.") if delivery == "ship"
                             else _("Start at least 3 days from today, so there's time to answer.")))
        elif post.get("draft") and make and make not in ("live", "clip") and start < today + timedelta(days=days + makes.MADE + makes.LOOK + makes.FIX):
            errors.append(steps.on(1, _("To see drafts first, start at least %s days from today: three to make them, three for you to look and one for a change.", days + makes.MADE + makes.LOOK + makes.FIX)))
        if not end or (start and end < start):
            errors.append(steps.on(1, _("The end date must be after the start date.")))
        if delivery == "visit" and len((post.get("delivery_note") or "").strip()) < 5:
            errors.append(_("Say where creators should come, and when."))
        platforms = env["kol.platform"].sudo().browse(ints(form.getlist("platform"))).exists()
        languages = env["kol.language"].sudo().browse(ints(form.getlist("language"))).exists()
        niches = env["kol.niche"].sudo().browse(ints(form.getlist("niche"))).exists()
        if named:  # for a video the brand posts itself that's nowhere: whoever films well will do
            platforms = env["kol.platform"].sudo().search([("code", "=", makes.MAKES[make][2])])
        elif not platforms and not (edit and not edit._plain()):
            errors.append(steps.on(1, _("Pick at least one platform.")))
        if (post.get("product_url") or "").strip() and not links.web(post["product_url"]):
            errors.append(_("The product link doesn't look right. Paste it from your browser."))
        secret = self._brief_secret(post, product, text, edit)
        if secret["hide_brand"] and words.GAP in (secret["teaser"] or ""):
            errors.append(steps.on(2, _("The line creators read before their yes can't name your brand, the product or a website.")))
            secret["teaser"] = False
        return {
            "name": product[:80], "product_name": product[:120], "product_url": links.web(post.get("product_url")) or False, "brief": text[:4000],
            "objective": post.get("objective") if post.get("objective") in dict(env["kol.campaign"]._fields["objective"].selection) else "awareness",
            "budget": min(budget, 1_000_000), "start_date": start, "end_date": end, "platform_ids": [(6, 0, platforms.ids)], "language_ids": [(6, 0, languages.ids)],
            "niche_ids": [(6, 0, niches.ids)], "niches_by": "brand" if niches else False,
            "target_location": (post.get("location") or "").strip()[:80] or False, "avoid_brands": (post.get("avoid") or "").strip()[:200] or False,
            **secret, **self._brief_extra(post, delivery), **env["kol.campaign"].sudo()._ad_choice(post.get("ads")), **env["kol.campaign"].sudo()._deal_choice(post)}, errors

    @staticmethod
    def _brief_secret(post, product, text, edit=None):
        """Who picks, and what creators read before their yes. What the words of a new brief give away (wine, a loan) is ticked for the brand, which can take it off again."""
        env = request.env
        casting = post.get("casting") if post.get("casting") in ("mix", "only", "ask") else "mix"
        ticked, Campaign = env["kol.touchy"].sudo().browse(ints(request.httprequest.form.getlist("touchy"))).exists(), env["kol.campaign"].sudo()
        found = Campaign._touchy_in(product, text) - (Campaign._touchy_in(edit.product_name, edit.brief) if edit else ticked.browse())
        brand = _brand()
        houses = request.env["kol.house"]._of(brand).filtered(lambda h: str(h.id) == post.get("house")) if brand else env["kol.house"]
        teaser = words.nameless((post.get("teaser") or "").strip()[:90], [brand.name if brand else "", post.get("house_new") or "", houses.name or ""], product)
        return {"open_deal": casting != "only", "ask_only": casting == "ask", "hide_brand": bool(post.get("hide_brand")), "teaser": teaser or False,
                "touchy_ids": [(6, 0, (ticked | found).ids)], "visit_area": (post.get("visit_area") or "").strip()[:80] or False}

    @staticmethod
    def _brief_extra(post, delivery):
        return {"must_do": (post.get("must_do") or "").strip()[:1500] or False, "must_not": (post.get("must_not") or "").strip()[:1000] or False,
                "delivery": delivery, "delivery_note": (post.get("delivery_note") or "").strip()[:1000] or False}

    def _like(self, post):
        """The finished campaign someone wants again: one of this company's, or nothing."""
        found = ints([post.get("like")])
        campaign = self._campaign(found[0]) if found else None
        return campaign if campaign and not campaign.is_practice else None

    def _like_form(self, like):
        """The brief of a campaign that runs again: everything is filled in, with new dates."""
        start, end = like._again(fields.Date.context_today(request.env.user))
        alone = like._did_one()  # then what they made is asked with the prices, and the budget is what they cost
        once = like._one_stage() if like.is_own or alone else like._plain()
        shape = once.make if alone else next((key for key, make in makes.ONCE.items() if once and once.make == make), "once")
        return {**self._as_form(like), **({"budget": "", "hours": once.length, "film": once.length, f"length_{once.make}": once.length} if alone else {}), "like": like.id, "start_date": fields.Date.to_string(start), "end_date": fields.Date.to_string(end), "shape": shape if once or not like.group_ids or like._only_one() and like._one_stage() else "launch",
                "after": once.after_days or "", "draft": "1" if once.draft else ""}

    @staticmethod
    def _as_form(campaign):
        """A campaign's brief, the way the form has it."""
        stage = campaign._plain()
        return {
            "ads": str(campaign.ad_days or ""), "stay": str(campaign.stay_days or 30), "quiet": str(campaign.quiet_days or ""), "sales": f"{campaign.sales_percent:g}" if campaign.sales_percent else "", "pay_by": campaign.pay_by, "house": str(campaign.house_id.id or ""), "after": stage.after_days or "", "draft": "1" if stage.draft else "", "length": stage.length or "", "hours": stage.length or "", "film": stage.length or "", "product": campaign.product_name or campaign.name, "description": campaign.brief or "", "product_url": campaign.product_url or "", "objective": campaign.objective,
            "budget": f"{campaign.budget:.0f}", "start_date": fields.Date.to_string(campaign.start_date), "end_date": fields.Date.to_string(campaign.end_date),
            "location": campaign.target_location or "", "avoid": campaign.avoid_brands or "", "casting": "ask" if campaign.ask_only else "mix" if campaign.open_deal else "only", "teaser": campaign.teaser or "", "hide_brand": "1" if campaign.hide_brand else "",
            "visit_area": campaign.visit_area or "", "must_do": campaign.must_do or "",
            "must_not": campaign.must_not or "", "delivery": campaign.delivery, "delivery_note": campaign.delivery_note or ""}

    def _brief_page(self, errors, form, campaign=None, like=None, alike=None):
        env = request.env
        today = fields.Date.context_today(env.user)
        chosen = request.httprequest.form
        source = campaign or like
        if source and not errors:
            picked, touchy = (source.platform_ids.ids, source.language_ids.ids, source.niche_ids.ids if source.niches_by == "brand" else []), source.touchy_ids.ids
        else:
            picked, touchy = (ints(chosen.getlist("platform")), ints(chosen.getlist("language")), ints(chosen.getlist("niche"))), ints(chosen.getlist("touchy"))
        if alike:  # what the creators on a list have in common
            picked = alike["platforms"], alike["languages"], alike["niches"]
        first = self._first(form, campaign)
        drawn = self._drawn(form, first["card"])
        costs = self._costs(first, drawn, form)
        budget = self._budget(form.get("budget"), max(5000, -(-costs // 250) * 500))  # asked first, with others after them: that starts at two like them
        made, deal = campaign._one_stage().make if campaign else "", self._deal_choices()
        if made and made != "any" and not makes.in_public(makes.MAKES[made][2], made):  # nobody can count its views, so nobody promises them
            deal["prices_by"] = []
        return self._render("ittify_kol.brand_new", {
            "first": first, "card": self._card_rows(first["card"]), "costs": costs, **deal, "kept": made if made in makes.NO_ADS else "",
            **self._house_choices(), "shapes": self._shape_cards(), "drawn": drawn, "plain": not campaign or bool(campaign._plain()),
            "errors": errors, "st_at": steps.first(errors), "form": form, "edit": campaign, "platforms": env["kol.platform"].sudo().search([]), "languages": env["kol.language"].sudo().search([]),
            "niches": env["kol.niche"].sudo().search([]), "picked_niches": picked[2], "objectives": env["kol.campaign"]._fields["objective"].selection, "deliveries": DELIVERY, "earliest": fields.Date.to_string(today + timedelta(days=3)),
            "picked_platforms": picked[0], "picked_languages": picked[1], "estimate": env["kol.campaign"].sudo()._brand_estimate(self._before_ads(budget, form.get("ads"), form.get("quiet"))), "budget": budget,
            "touchy": env["kol.touchy"].sudo().search([]), "picked_touchy": touchy, "casting": form.get("casting") or "mix",
            "castings": (("mix", _("InstaKOL picks, and creators can ask too")), ("only", _("InstaKOL picks")), ("ask", _("I pick, from creators who ask"))), "hiding": "1" if form.get("hide_brand") or not (source or request.httprequest.method == "POST") else "", "may_paste": not (campaign or like or errors or alike and not form.get("pasted") or form.get("pasted") == "ready")})

    def _pasted_page(self, post, paste):
        """The form, filled in from what they pasted. It's theirs to check."""
        said, asks = {k: v for k, v in paste._form().items() if v}, self._house_choices()
        named = said.pop("brand", "")
        if named and asks["ask_house"]:
            known = asks["houses"].filtered(lambda h: h.name.lower() == named.lower())[:1]
            said.update({"house": str(known.id)} if known else {"house_new": named} if asks["new_house"] else {})
        return self._brief_page([], {**post, **said, "pasted": paste.state}, alike=paste._ticks())

    def _house_choices(self):
        """What the question "which brand" needs. Only a company with several brands, or an agency, is asked."""
        brand, houses = _brand(), self._houses()
        return {"houses": houses, "ask_house": bool(houses) or bool(brand and brand.kol_client_kind == "agency"), "agency_asks": bool(brand and brand.kol_client_kind == "agency") or bool(request.env.user.sudo().kol_house_ids), "new_house": not request.env.user.sudo().kol_house_ids}

    @staticmethod
    def _length(post, make="any"):
        """How long it should be, or how many photos. Each kind has a question of its own, because each has other answers."""
        typed = post.get({"any": "length", "live": "hours", "clip": "film"}.get(make) or f"length_{make}")
        return typed if typed in makes.LONG[make] else False

    @staticmethod
    def _card_rows(card):
        """What one creator can be booked for, the way the brief asks it. `gone`: nothing that stays up. `unseen`: nobody can count how often it's watched."""
        return [{"make": make, "price": much, "name": makes.PRICED[make].split(",")[0], "short": "Video" if make == "clip" else makes.PRICED[make].split(",")[0], "gone": make in makes.NO_ADS, "unseen": not makes.in_public(makes.MAKES[make][2], make),
                 "lengths": [(key, makes.LENGTHS[key]) for key in makes.LONG[make]] if make not in ("live", "clip") else [], "asks": {"photo": _("How many photos?"), "note": _("Photos or a video?"), "facebook": _("Photos or a video?")}.get(make) or _("How long should it be?")} for make, much in card]

    @staticmethod
    def _deal_choices(own=False):
        """What the questions about the rest of the deal offer. A company settles prices with its own creators itself."""
        Campaign = request.env["kol.campaign"].sudo()
        return {"ad_prices": [(d, 0 if own else p) for d, p in Campaign._ad_prices()], "quiet_prices": [(d, 0 if own else p) for d, p in Campaign._quiet_prices()], "stays": ((30, _("30 days")), (90, _("90 days")), (365, _("A year"))),
                "prices_by": [] if own else [(key, name, _("Each creator promises %(share)s%% of their usual views. What is missing comes off the price, down to %(floor)s%%.", share=f"{config.get_float(request.env, 'views_share', 80.0):g}",
                                                           floor=f"{config.get_float(request.env, 'views_floor', 60.0):g}") if key == "views" else "") for key, name in Campaign._fields["pay_by"].selection],
                "lengths": [(key, makes.LENGTHS[key]) for key in makes.LONG["any"]], "hours": [(key, makes.LENGTHS[key]) for key in makes.LONG["live"]], "kept": "", "sales_rates": () if own else RATES}

    @staticmethod
    def _shape_cards(own=False):
        """What kind of campaign it is, as small pictures: rows of bars, in hundredths. The other shapes are on the calendar, for whoever needs one."""
        cards = []
        for key, name, about in (("once", _("Everyone posts once"), _("One post each, between two dates.")), ("launch", _("In stages"), _("A teaser, a launch, reviews. You draw it on a calendar next.")),
                                 ("live", _("They go live"), _("A TikTok LIVE each, for one to three hours.")), ("clip", _("You post it yourself"), _("They film a video, you use it.")))[:2 if own else 4]:
            if key in ("live", "clip"):  # a few short ones, and one that ends up with the brand
                cards.append({"key": key, "name": name, "about": about, "rows": [[(6, 9), (42, 9), (78, 9)]] if key == "live" else [[(0, 58)], [(62, 38, "is-yours")]]})
                continue
            rows = makes.SHAPES[key][1] or [("", 0, "", [("", 0, 12, (), 1, False, "")])]
            length = max(stage[2] + 1 for row in rows for stage in row[3])
            cards.append({"key": key, "name": name, "about": about, "rows": [[(round(100 * s[1] / length), max(8, round(100 * (s[2] + 1 - s[1]) / length))) for s in row[3]] for row in rows]})
        return cards

    @http.route("/brand/new", type="http", auth="user", website=True, methods=["GET", "POST"])
    def brand_new(self, **post):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        env, errors = request.env, []
        gone = _("This creator can't be booked from their page any more. Send the brief anyway, and we pick who fits.")
        if request.httprequest.method == "POST":
            first = self._first(post)
            values, errors = self._brief(post, first=first)
            house = self._for_house(post, errors)
            if post.get("who") and not first["one"]:
                errors.append(gone)
            if not errors:
                values = house._into(values) if house else values
                if first["people"] and first["how"] != "new":
                    values.update(first_ids=[(6, 0, first["people"].ids)], only_first=first["how"] == "only", **({"open_deal": False, "ask_only": False} if first["how"] == "only" else {}))
                env["kol.security.event"].sudo()._limit("new plans", 15, 86400, f"brand{brand.id}")
                drawn = self._drawn(post, first["card"])
                once = drawn in makes.ONCE or bool(first["card"])
                campaign = env["kol.campaign"].sudo().create({
                    **values, "client_id": env.user.partner_id.id, "is_self_serve": True, "user_id": env.ref("base.user_admin").id, "designing": not once})
                like = self._like(post) if not once else None
                if like and like.group_ids and not like._plain():
                    campaign._lay_like(like)
                else:
                    campaign._lay_out(drawn, campaign.start_date, campaign.end_date, between(post.get("after"), 1, 30, 7) if drawn == "once" else 0, bool(post.get("draft")))
                    campaign._one_stage().length = self._length(post, makes.ONCE.get(drawn) or (drawn if first["card"] else "any"))
                if not once:
                    return request.redirect(f"/brand/c/{campaign.id}/calendar")
                campaign.action_brand_plan()
                return request.redirect(f"/brand/c/{campaign.id}")
        else:
            paste = env["kol.paste"].sudo().search([("id", "in", ints([post.get("from")])), ("user_id", "=", env.uid)], limit=1) if post.get("from") else None
            if paste and paste._waits():
                return self._render("ittify_kol.brand_reading", {"refresh": "2"})
            if paste:
                return self._pasted_page(post, paste)
            like = self._like(post)
            if like and like.is_own:
                return request.redirect(f"/brand/own/new?like={like.id}")
            if like:
                return self._brief_page([], self._like_form(like), like=like)
            if post.get("who") and not self._first(post)["one"]:
                errors.append(gone)
            alike = request.env["kol.roster"]._of(brand).filtered(lambda r: str(r.id) == post.get("alike"))
            if alike:
                return self._brief_page([], {**post, "alike_name": alike.name}, alike=alike._alike())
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
        stage = campaign._plain()
        if request.httprequest.method == "GET":
            return self._brief_page([], self._as_form(campaign), campaign)
        values, errors = self._brief(post, campaign)
        house = self._for_house(post, errors, campaign)
        if not errors:
            values = {**values, "house_id": house.id} if house == campaign.house_id or not house else house._into(values)
            first = self._first(post, campaign)
            if campaign.first_ids:
                values.update(first_ids=[(6, 0, first["people"].ids if first["how"] != "new" else [])], only_first=first["how"] == "only", **({"open_deal": False, "ask_only": False} if first["how"] == "only" else {}))
        if errors:
            return self._brief_page(errors, post, campaign)
        request.env["kol.security.event"].sudo()._limit("plan changes", 40, 86400, f"plan{campaign.client_id.commercial_partner_id.id}")
        try:
            campaign._close_payment_page()
        except UserError as exc:
            return request.redirect(f"{here}?error={quote(exc.args[0])}")
        campaign._keep_deal(values)
        # A new brief means new judgements: nothing Claude said about the old one is kept.
        if not stage:  # these come from its calendar
            for key in ("start_date", "end_date", "platform_ids"):
                values.pop(key)
        campaign.write({**values, "match_cache": False, "plan_summary": False})
        if stage:
            stage.write({"start_date": campaign.start_date, "end_date": campaign.end_date, "after_days": between(post.get("after"), 1, makes.MAKES[stage.make][4], stage.after_days), "draft": bool(post.get("draft")), "length": self._length(post, stage.make)})
        if campaign._only_one() and not stage:  # the calendar was drawn for several: read it again as the one creator's
            campaign._calendar_save(campaign._calendar_read(campaign._calendar())[0])
        campaign._budget_for_one()
        if campaign.designing:
            return request.redirect(f"{here}/calendar")
        campaign.action_brand_plan()
        return request.redirect(f"{here}?message={quote(_('Brief saved.'))}")

    @http.route("/brand/c/<int:campaign_id>/delete", type="http", auth="user", methods=["POST"])
    def brand_delete(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice or campaign.state != "draft":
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
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id and b.ship_state and b._mine().filtered(lambda m: m.state in ("approved", "posted"))) if campaign else None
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
        for row, booking in enumerate(campaign.booking_ids.filtered(lambda b: b.state in ("approved", "posted") and b.ship_state == "to_send"), 1):
            for col, (value, look) in enumerate([(booking.partner_id.name, x.cell), (booking.partner_id.phone or "", x.text), (booking.ship_to or "", x.cell), (booking.deliverables or "", x.cell)]):
                sheet.write(row, col, value, look)
        return x.response(_filename(f"{campaign.name} parcels") + ".xlsx")

    # ------------------------------------------------------------ one campaign

    @http.route("/brand/c/<int:campaign_id>", type="http", auth="user", website=True)
    def brand_campaign(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/brand")
        if campaign.designing and campaign.state == "draft":
            return request.redirect(f"/brand/c/{campaign.id}/calendar")
        if campaign.is_own:
            return self._own_page(campaign)
        if not campaign.is_practice and not campaign._plan_ready():
            waited = (fields.Datetime.now() - campaign.planning).total_seconds()
            return self._render("ittify_kol.brand_planning", {"campaign": campaign, "refresh": 3, "line": min(int(waited // 7), 3)})
        creators = self._creators(campaign)
        plan = [c for c in creators if c["state"] not in ("declined",)]
        bought = [c for c in plan if not c["own"]]
        total = sum(c["price"] for c in bought)
        unseen = [c for c in bought if not c["views"]]  # XiaoHongShu shows no views, so those creators aren't in the estimate or its cost
        views, soonest = campaign.est_views, fields.Date.context_today(request.env.user) + timedelta(days=campaign._lead_days())
        report = False
        if plan and campaign.state in ("running", "insights", "reporting", "done") and not campaign._only_clips():
            campaign._ensure_report_token()
            report = f"/report/{campaign.report_token}"
        draft, extra = campaign.state == "draft", campaign._extra()
        groups = [{"g": g, "creators": [c for c in plan if c["group"] == g.id], "missing": max((g.wanted or 0) - len({c["id"] for c in plan if c["group"] == g.id}), 0) if draft and not g.is_own else 0} for g in campaign.group_ids]
        short, prices = [g for g in groups if g["missing"]], {}
        if short:
            prices = request.env["kol.campaign"].sudo()._typical_prices()
        for part in short:  # with money left for one more of them, it isn't the budget
            part["poor"] = (campaign.budget or 0) - total < sum(((prices.get(s.make) or {}).get(part["g"].size) or [0])[0] * s.qty for s in part["g"]._open_stages())
        return self._render("ittify_kol.brand_campaign", {
            "groups": [g for g in groups if g["creators"] or g["missing"]] if len(campaign.group_ids) > 1 else [], "board": campaign._board(live=not draft), "one": campaign._one_stage(),
            "unseen_makes": [name for make, name in (("story", _("Stories")), ("live", _("LIVEs")), ("photo", _("photo posts"))) if campaign.booking_ids.filtered(lambda b, m=make: b.stage_id.make == m and b.state == "shortlisted")], "only_clips": campaign._only_clips(),
            "late": [(s.name, day) for s, day in campaign._too_soon()] if draft else [], "drafts": self._drafts(campaign), "clips": self._clips(campaign), "sales": None if draft else self._sales(campaign), "stage_rows": [] if draft else self._stage_rows(campaign), "plan_rows": self._plan_rows(campaign) if draft else [],
            "extra": {"stages": extra, "creators": len(campaign.booking_ids.filtered(lambda b: b.stage_id in extra).partner_id), "total": sum(campaign.booking_ids.filtered(lambda b: b.stage_id in extra).mapped("client_price"))} if extra else None,
            "may_add": campaign._may_add(), "bought": bought,
            "campaign": campaign, "creators": plan, "declined": [c for c in creators if c["state"] == "declined"],
            "total": total, "est_views": compact(views) if views else "",
            "promised": compact(campaign._promised()) if campaign.pay_by == "views" and campaign._promised() else "",
            "cpv": sum(c["seen"] for c in bought) / views if views else 0, "unseen": unseen, "budget_left": (campaign.budget or 0) - total,
            "asked": self._asked(campaign) if campaign.state == "draft" else [], "only": campaign._only_one(), "left_out": campaign._left_out(),
            "too_soon": campaign.state == "draft" and (campaign.start_date < soonest or bool(campaign._too_soon())), "earliest": fields.Date.to_string(soonest),
            "parcels": [c for c in plan if c["ship"] and c["ship"]["state"] == "to_send"], "may_cancel": not campaign.is_practice and campaign._brand_may_cancel(),
            "talks": campaign._talks("brand"), "questions": campaign._open_questions(), "cases": campaign._cases_for("brand"), "ads": self._ads(campaign), "agreements": campaign.agreement_ids.sorted("id"), "delivery": dict(DELIVERY).get(campaign.delivery), "coming_back": sum(campaign.refund_ids.filtered(lambda r: r.state != "sent" and not r.again).mapped("amount")),
            "stage": self._stage(campaign), "stages": ("Plan", "Answer", "Live", "Results") if campaign._only_one() else BRAND_STAGES, "report": report,
            "objective": dict(campaign._fields["objective"].selection).get(campaign.objective),
        })

    @staticmethod
    def _ads(campaign):
        """The posts this brand can run as ads, with their codes. None when it never asked for that."""
        if not campaign.ad_days or campaign.state in ("draft", "proposed"):
            return None
        today, names = fields.Date.context_today(campaign), dict(campaign.post_ids._fields["platform"].selection)
        posts, given = campaign._all("post_ids").filtered(lambda p: p.booking_id.state in ACCEPTED), campaign._ad_posts()
        wait, live = posts.filtered(lambda p: p._wants_code()), given.filtered(lambda p: p.ad_until >= today)
        if not wait and not given:
            return None
        return {"wait": len(wait), "over": len(given - live), "on": [code for code in PLATFORM_NAMES if code in (wait | live).mapped("platform")],
                "live": [{"id": p.id, "name": p.partner_id.name, "url": p.url, "made": f"{names.get(p.platform)} {p._kind()}", "until": p.ad_until, "code": "" if p.platform == "youtube" else p.ad_code} for p in live]}

    def _drafts(self, campaign):
        """Drafts for the brand to look at, the ones that wait first."""
        found = campaign.booking_ids.filtered(lambda b: b.state in ACCEPTED).draft_ids
        rows = [{"d": d, "files": d._files(), "name": d.partner_id.name, "stage": d.booking_id.stage_id.name if len(campaign.stage_ids) > 1 else "", "make": d.booking_id.deliverables or "",
                 "open": d.state == "sent" and d.booking_id.state == "approved", "last": d == d.booking_id.draft_ids.sorted("id")[-1:]} for d in found]
        return sorted([r for r in rows if r["last"] and (r["open"] or not r["d"].booking_id.post_ids and not r["d"].booking_id.handed_on)], key=lambda r: (not r["open"], r["d"].answer_by, r["d"].id))

    @staticmethod
    def _clips(campaign):
        """The videos this brand has to post itself: whose they are, their files, and until when they can be downloaded."""
        here = campaign._all("booking_ids").filtered(lambda b: b.handed_on and b.draft_ids).sorted(lambda b: (b.handed_on, b.id), reverse=True)
        return [{"d": d, "files": d._files(), "name": b.partner_id.name, "stage": b.stage_id.name if len(campaign.stage_ids) > 1 else "", "until": b.handed_on + timedelta(days=CLIP_DAYS)} for b in here for d in b.draft_ids.sorted("id")[-1:]]

    @staticmethod
    def _plan_rows(campaign):
        """The calendar in words, for a screen too narrow to draw it."""
        return [{"name": s.name, "when": campaign._dates_text(s.start_date, s.end_date), "who": campaign._row_name(s.group_id), "made": s._made(many), "called": "" if s.name in makes.NAMELESS else s.name, "many": many}
                for s in campaign.stage_ids.filtered(lambda s: not s.removed_on).sorted(lambda s: (s.start_date, s.id)) for many in [not campaign._only_one() and (s.group_id.wanted or len(s._here().partner_id)) != 1]]

    def _stage_rows(self, campaign):
        """Every stage once it's paid: how far it is, and what can still change."""
        rows, alone = [], bool(campaign._only_one())
        for stage in campaign.stage_ids.filtered(lambda s: s.sold and not s.removed_on).sorted(lambda s: (s.start_date, s.id)):
            tally, window = stage._tally(), stage._move_window()
            asked = stage._here().filtered("move_ok")
            rows.append({
                "s": stage, "t": tally, "who": campaign._row_name(stage.group_id), "made": stage._made(tally["all"] > 1), "called": "" if stage.name in makes.NAMELESS else stage.name, "when": campaign._dates_text(stage.start_date, stage.end_date), "window": window, "may_remove": not stage._why_stays(),
                "moving": {"to": campaign._dates_text(stage.move_to, stage.move_to + (stage.end_date - stage.start_date)), "yes": len(asked.filtered(lambda b: b.move_ok == "yes")), "all": len(asked)} if stage.move_to else None,
                "part": round(100 * tally["posted"] / tally["all"]) if tally["all"] else 0, "in": round(100 * tally["results"] / tally["all"]) if tally["all"] else 0,
                "views": sum(stage._here().post_ids.mapped("views")), "done": bool(tally["all"]) and tally["results"] == tally["all"],
                "far": not alone or stage._begun() or bool(tally["posted"]) or not tally["all"]})  # one creator who hasn't begun: the date says it already
        return rows

    @http.route("/brand/c/<int:campaign_id>/remove/<int:booking_id>", type="http", auth="user", methods=["POST"])
    def brand_remove(self, campaign_id, booking_id, **kw):
        campaign = self._campaign(campaign_id)
        if campaign and campaign.state == "draft":
            try:
                campaign.booking_ids.filtered(lambda b: b.id == booking_id and b.state == "shortlisted")._packs_whole().unlink()
            except UserError as exc:
                return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
            campaign._settle_pitches()
        return request.redirect(f"/brand/c/{campaign_id}")

    def _asked(self, campaign):
        """Creators who asked to be on this, with no name: brands learn who it is once they're booked."""
        labels = dict(request.env["kol.account"]._fields["platform"].selection)
        rows = []
        scores = {int(who): hit.get("score") or 0 for who, hit in (campaign.match_cache or {}).items()}
        for pitch in campaign.pitch_ids.filtered(lambda p: p.state == "new" and p.partner_id.kol_stage != "prospect").sorted(lambda p: (not p._wished(), -scores.get(p.partner_id.id, 0), p.id))[:30]:
            account, partner = pitch.account_id, pitch.partner_id
            record = partner._kol_record()
            rows.append({"id": pitch.id, "name": pitch._wished(), "part": pitch.group_id.name if len(campaign.group_ids) > 1 else "", "code": account.platform, "platform": labels.get(account.platform, ""), "location": partner.kol_location or "",
                         "tags": ", ".join(partner.kol_niche_ids.mapped("name")[:3] + partner.kol_language_ids.mapped("name")),
                         "followers": compact(account.followers) if account.followers else "", "views": compact(account.median_views) if account.median_views and any(s.make not in makes.SEEN for s in (pitch.group_id or campaign.group_ids)._open_stages()) else "",
                         "er": f"{account.engagement_rate:.1f}%" if account.engagement_rate else "", "price": request.env["kol.booking"].sudo()._with_markup(pitch.price),
                         "verified": bool(account.verified_by), "checked": bool(partner.kol_known_on), "done": record["done"], "missed": record["missed"], "note": pitch._note_for_brand()})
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
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Added to your plan.'))}#asked")

    @http.route("/brand/c/<int:campaign_id>/pass/<int:pitch_id>", type="http", auth="user", methods=["POST"])
    def brand_pass(self, campaign_id, pitch_id, **kw):
        """Not this one."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft":
            return request.redirect("/brand")
        try:
            campaign.pitch_ids.filtered(lambda p: p.id == pitch_id)._turn_down()
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}#asked")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(_('Noted. They hear that it is not them this time.'))}#asked")

    @http.route("/brand/c/<int:campaign_id>/refill", type="http", auth="user", methods=["POST"])
    def brand_refill(self, campaign_id, budget=None, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft":
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("plan changes", 40, 86400, f"plan{campaign.client_id.commercial_partner_id.id}")
        start, end, stage = as_date(kw.get("start_date")), as_date(kw.get("end_date")), campaign._one_stage()
        if start and end and stage and (start, end) != (campaign.start_date, campaign.end_date):
            if start < stage._soonest() or end < start:
                return request.redirect(f"/brand/c/{campaign_id}?error={quote(_('Start at least %s days from today, and end after that.', (stage._soonest() - fields.Date.context_today(request.env.user)).days))}")
            stage.write({"start_date": start, "end_date": end})
            campaign._sync_dates()
        if budget:
            value = number(budget)
            if value >= float(config.get(request.env, "min_budget") or 0):
                campaign.budget = value
        if kw.get("others"):  # whoever was asked for by name can't, so others may
            campaign.only_first = False
        keep = campaign.booking_ids.filtered(lambda b: b.state == "shortlisted" and not kw.get("rebuild"))
        try:
            added = campaign.with_context(kol_no_ai=True)._build_plan(keep=keep)
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}")
        campaign._reasons_soon()
        if added:
            message = _("Creators added: %s.", added)
        else:
            most, left = config.get_int(request.env, "max_creators", 12), campaign.budget - campaign.total_client
            if len(campaign.booking_ids.partner_id) >= most and left > campaign.budget * 0.15:
                message = _("Saved. A plan holds %s creators and yours is full. To use the rest, press Start the plan over and we pick bigger names.", most)
            else:
                message = _("Saved. No more creators fit the money left.") if campaign.booking_ids else _("Saved. We keep looking for creators.")
        return request.redirect(f"/brand/c/{campaign_id}?message={quote(message)}")

    @staticmethod
    def _offers_go(campaign):
        only = campaign._only_one()._first()
        return _("Payment received. %s is getting the offer now.", only) if only else _("Payment received. Creators are getting their offers now.")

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
            campaign._practice_step()  # the real thing would go to Stripe here
            return request.redirect(f"/brand/c/{campaign_id}?message={quote(self._offers_go(campaign))}")
        try:
            url = campaign._brand_checkout(request.env["ir.config_parameter"].sudo().get_param("web.base.url"))
            campaign.with_env(request.env)._press_pay()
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
        sales = bool(session_id) and request.env["kol.payment"].sudo().search_count([("session_id", "=", session_id), ("campaign_id", "=", campaign.id), ("kind", "=", "sales")])
        message = _("We're still waiting for the payment to clear. This page updates once it does.") if not ok else \
            _("Payment received. Your creators get their part on the next pay day.") if sales else self._offers_go(campaign)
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
