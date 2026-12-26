"""The staff app at /app: every screen a campaign person needs, without Odoo's own back office.

Pages are server-rendered and run as the signed-in user, so Odoo's access rules apply exactly as they do elsewhere:
Campaign staff never see IC numbers or bank accounts, and only Campaign managers reach Payouts.
Each change is a small POST that saves, then redirects back with a message.
"""
import functools
import logging
from datetime import datetime, timedelta
from urllib.parse import quote, urlencode

from dateutil.relativedelta import relativedelta

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date

from ..models.creator_page import COUNT_AGAIN
from ..models.life import DELIVERY, SHIP
from ..models.queue import QUEUES
from ..services import checks, config, dates, links, notes, platforms, roster_csv, usage, words
from ..services import messaging
from ..services.messaging import normalise_phone
from .brand import EMAIL, ints
from .creator_page import drawn, page_url
from .portal import compact

_logger = logging.getLogger(__name__)
STAFF, MANAGER, ADMIN = "ittify_kol.group_kol_staff", "ittify_kol.group_kol_manager", "base.group_system"
LIVE = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
NUMBERS = ("views", "reach", "impressions", "likes", "comments", "shares", "saves", "story_views")
# Where each "Needs you" line leads.
QUEUE_LINKS = {
    "briefs": "/app/campaigns?stage=draft", "with_client": "/app/campaigns?stage=proposed", "client_answers": "/app/campaigns?stage=proposed",
    "running": "/app/campaigns?stage=running", "to_report": "/app/campaigns?stage=insights", "review": "/app/review",
    "niches": "/app/creators?flag=niches", "prospects": "/app/creators?stage=prospect",
    "cases": "/app/cases", "questions": "/app/campaigns?stage=all&kind=ask", "applications": "/app/creators?flag=applied", "wished": "/app/creators?flag=wished", "followups": "/app/creators?flag=followups", "no_creators": "/app/campaigns?stage=draft&kind=self",
    "new_brands": "/app/brands?show=new", "pay_soon": "/app/payouts", "to_pay": "/app/payouts", "to_verify": "/app/tracking?verify=1", "identity": "/app/identity", "on_hold": "/app/campaigns?stage=all&kind=held",
    "sales_open": "/app/campaigns?stage=all&kind=sales", "refunds_failed": "/app/campaigns?stage=all&kind=refund", "talks": "/app/campaigns?stage=all&kind=talk", "storage": "/app/settings#storage",
}
BOOKING_LABELS = {
    "shortlisted": "Shortlisted", "proposed": "With client", "offered": "Offer sent", "declined": "Declined",
    "approved": "Booked", "posted": "Posted", "insights_due": "Insights due", "insights_ok": "Insights in",
    "billed": "To pay", "paid": "Paid", "cancelled": "Dropped",
}
STAGE_LABELS = {
    "draft": "Brief", "proposed": "With client", "approved": "Confirmed", "running": "Live",
    "insights": "Insights", "reporting": "Reported", "done": "Closed",
}


def guard(group=STAFF):
    """Send anyone without the group somewhere sensible instead of showing an error page."""
    def wrap(func):
        @functools.wraps(func)
        def inner(self, *args, **kwargs):
            user = request.env.user
            if not user.has_group(STAFF):
                return request.redirect("/odoo" if user._is_internal() else "/my")
            if not user.has_group(group):
                return request.redirect("/app?error=" + quote(_("Your login doesn't include that page.")))
            return func(self, *args, **kwargs)
        return inner
    return wrap


class StaffApp(http.Controller):

    # ------------------------------------------------------------ helpers

    def _render(self, template, tab, title, values):
        env = request.env
        user = env.user
        currency = env.company.currency_id
        today = fields.Date.context_today(user)

        def money(amount, digits=0):
            return f"{currency.symbol} {(amount or 0.0):,.{digits}f}"

        def day(date, pattern=None):
            if not date:
                return ""
            return format_date(env, date, date_format=pattern or ("d MMM y" if dates.far(date.date() if isinstance(date, datetime) else date, today) else "d MMM"))

        values.update(
            practice=values["c"] if values.get("c") and values["c"]._name == "kol.campaign" and values["c"].is_practice else False,
            practice_view="team", tab=tab, page_title=title, money=money, day=day, compact=compact, today=today, user=user,
            is_manager=user.has_group(MANAGER), is_admin=user.has_group(ADMIN),
            flash=request.params.get("message"), flash_error=request.params.get("error"),
            review_waiting=env["kol.submission"].search_count([("state", "=", "review")]),
            stage_labels=STAGE_LABELS, booking_labels=BOOKING_LABELS, csrf=request.csrf_token())
        return request.render(template, values, headers={"Cache-Control": "no-store"})

    def _go(self, url, message=None, error=None):
        path, _hash, anchor = url.partition("#")
        extra = {k: v for k, v in (("message", message), ("error", error)) if v}
        if extra:
            path += ("&" if "?" in path else "?") + urlencode(extra)
        return request.redirect(path + (f"#{anchor}" if anchor else ""))

    def _run(self, url, func):
        """Do one change. A refused change rolls back and shows its reason; nothing is half saved. `url` may be a function: where to go can depend on what was done."""
        try:
            with request.env.cr.savepoint():
                message = func()
        except (UserError, ValueError) as exc:
            return self._go(url() if callable(url) else url, error=str(exc.args[0] if exc.args else exc))
        return self._go(url() if callable(url) else url, message=message if isinstance(message, str) else _("Saved."))

    def _new_password_link(self, user):
        """A link that sets a new password, for someone who can't get our email. Shown once, and written in the security log."""
        if not user or not user.share:
            raise UserError(_("They have no login yet."))
        partner = user.partner_id.sudo()
        partner.signup_prepare(signup_type="reset")
        request.session["kol_new_link"] = partner._get_signup_url_for_action(url="/login")[partner.id]
        request.env["kol.security.event"].sudo()._note("password", f"New password link made by {request.env.user.login}", user.login, alert=True)
        return _("Link made for %s. It works for four hours.", user.name)

    def _campaign(self, campaign_id):
        campaign = request.env["kol.campaign"].browse(campaign_id).exists()
        return campaign._practice() if campaign.is_practice else campaign

    def _creator(self, partner_id):
        # With accounts the creator added themselves, which stay archived until someone has checked them.
        partner = request.env["res.partner"].browse(partner_id).exists().with_context(active_test=False)
        return partner if partner.is_kol else partner.browse()

    def _more(self, count):
        """This page's own address, asking for more rows."""
        pairs = [(k, v) for k, v in request.httprequest.args.items(multi=True) if k not in ("show", "message", "error")]
        return request.httprequest.path + "?" + urlencode(pairs + [("show", count)])

    def _choices(self):
        env = request.env
        return {
            "platforms": env["kol.platform"].search([]), "languages": env["kol.language"].search([]),
            "niches": env["kol.niche"].search([]), "touchy": env["kol.touchy"].search([]),
            "platform_names": dict(env["kol.account"]._fields["platform"].selection),
        }

    # ------------------------------------------------------------ home

    @http.route("/app", type="http", auth="user")
    @guard()
    def home(self, **kw):
        data = request.env["kol.dashboard"].get_data()
        for need in data["needs"]:
            need["url"] = QUEUE_LINKS.get(need["key"], f"/app/queue/{need['key']}")
        for row in data["deadlines"]:
            if row["model"] == "kol.campaign":
                row["url"] = f"/app/c/{row['id']}"
            elif row["kind"] == "payment":
                row["url"] = "/app/payouts"
            elif row["many"]:
                row["url"] = "/app/queue/insights_due"
            else:
                row["url"] = f"/app/c/{request.env['kol.booking'].browse(row['id']).campaign_id.id}#sheet"
        data["peak"] = max([m["fees"] + m["margin"] for m in data["months"]] + [1])
        opening = self._opening() if request.env.user.has_group(ADMIN) else []
        return self._render("ittify_kol.app_home", "home", _("Home"), {"d": data, "opening": opening if any(not o["done"] for o in opening) else []})

    def _opening(self):
        """What has to be in place before brands and creators can really use this. The list goes away once it's all done."""
        env, who = request.env, config.contact(request.env)
        base = env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        ready, tested = len(env["kol.campaign"].sudo()._bookable()), env["kol.setup"].sudo()._last_check()["found"]
        names = {"stripe": _("Payments"), "brevo": _("Email"), "tikhub": _("Creator numbers")}

        def service(s):
            wrong = [words for state, words in tested.get(s.key, []) if state != "ok"] if checks.added(env, s) else []
            said = wrong[0] if wrong else s.use
            return {"name": names.get(s.key, s.name), "why": f"{s.name}. {said}" if s.key in names else said,
                    "done": checks.added(env, s) and not wrong, "url": "/app/settings#connections", "go": _("Have a look") if wrong else _("How to connect it")}
        return [
            *(service(s) for s in checks.SERVICES if s.first),
            {"name": _("Ways to reach you"), "why": _("An email or WhatsApp number that brands and creators can write to."), "done": bool(who["email"] or who["whatsapp"]), "url": "/app/settings#company", "go": _("Fill it in")},
            {"name": _("Creators to sell"), "why": _("%s can be booked now. Aim for 30, so most briefs find a match.", ready), "done": ready >= 30, "url": "/app/creators/add", "go": _("Add creators")},
            {"name": _("Your own web address"), "why": _("The site still runs on a Railway address."), "done": bool(base) and "railway.app" not in base and "localhost" not in base, "url": "", "go": ""},
        ]

    @http.route("/app/queue/<string:key>", type="http", auth="user")
    @guard()
    def queue(self, key, **kw):
        if key in QUEUE_LINKS:
            return request.redirect(QUEUE_LINKS[key])
        if key not in QUEUES:
            return request.redirect("/app")
        model, domain, title, _views, _context = QUEUES[key]
        records = request.env[model].search(domain(request.env, fields.Date.context_today(request.env.user)), limit=200)
        bookings = records if model == "kol.booking" else records.booking_id
        posts = records if model == "kol.post" else []
        wrong = {post.id: post.odd if key == "odd_posts" else _("Gone since %s.", format_date(request.env, post.gone_on, date_format="d MMM")) if key == "gone_posts" else post.last_error for post in posts}
        return self._render("ittify_kol.app_queue", "home", _(title), {
            "title": _(title), "key": key, "bookings": bookings, "posts": posts, "wrong": wrong, "platform_names": self._choices()["platform_names"],
            "can_remind": key in ("not_posted", "insights_due", "insights_overdue")})

    @http.route("/app/queue/<string:key>/remind", type="http", auth="user", methods=["POST"])
    @guard()
    def queue_remind(self, key, **post):
        bookings = request.env["kol.booking"].browse(ints(request.httprequest.form.getlist("ids"))).exists()
        if not bookings:
            return self._go(f"/app/queue/{key}", error=_("Tick at least one creator."))
        return self._run(f"/app/queue/{key}", lambda: bookings.action_remind()["params"]["message"])

    @http.route("/app/search", type="http", auth="user")
    @guard()
    def search(self, q="", **kw):
        """Results for the "Jump to" box."""
        q = q.strip()[:60]
        rows = []
        if len(q) >= 2:
            env = request.env
            for campaign in env["kol.campaign"].search(
                    ["|", "|", ("name", "ilike", q), ("code", "ilike", q), ("client_id", "ilike", q)], limit=8, order="id desc"):
                rows.append({"title": campaign.name, "url": f"/app/c/{campaign.id}",
                             "note": f"{campaign.client_id.commercial_partner_id.name}, {STAGE_LABELS.get(campaign.state)}"})
            for brand in env["res.partner"].search([("is_brand", "=", True), ("is_company", "=", True), "|", ("name", "ilike", q), ("email", "ilike", q)], limit=5):
                rows.append({"title": brand.name, "url": f"/app/brands/{brand.id}", "note": _("Brand")})
            for partner in env["res.partner"].search(
                    [("is_kol", "=", True), "|", ("name", "ilike", q), ("kol_account_ids.handle", "ilike", q)], limit=8):
                rows.append({"title": partner.name, "url": f"/app/k/{partner.id}", "note": partner.kol_platforms or _("Creator")})
        return request.make_json_response(rows, headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------ campaigns

    @http.route("/app/campaigns", type="http", auth="user")
    @guard()
    def campaigns(self, stage="open", q="", kind="", **kw):
        Campaign = request.env["kol.campaign"]
        base = []
        if q:
            base += ["|", "|", ("name", "ilike", q), ("code", "ilike", q), ("client_id", "ilike", q)]
        if kind in ("self", "managed", "own"):
            base += [("is_own", "=", True)] if kind == "own" else [("is_self_serve", "=", kind == "self"), ("is_own", "=", False)]
        if kind == "held":
            base.append(("money_hold", "!=", False))
        if kind == "ask":
            base += request.env["kol.campaign"]._team_questions()
        if kind == "talk":
            base += Campaign._team_talks()
        if kind == "sales":
            base.append(("id", "in", Campaign.sudo()._sales_over(15).ids))
        if kind == "refund":
            base.append(("refund_ids.state", "=", "failed"))
        counts = {state: count for state, count in Campaign._read_group(base, ["state"], ["__count"])}
        domain = list(base)
        if stage in STAGE_LABELS:
            domain.append(("state", "=", stage))
        elif stage != "all":
            stage = "open"
            unpaid = [("is_self_serve", "=", True), ("state", "=", "draft")]  # a brand's plan it hasn't paid for: under Brief, not in the way here
            domain += [("state", "!=", "done")] + ([] if q else ["!", "&", *unpaid])
        tabs = [("open", _("Open"), Campaign.search_count(base + [("state", "!=", "done"), "!", "&", ("is_self_serve", "=", True), ("state", "=", "draft")]))]
        tabs += [(state, label, counts.get(state, 0)) for state, label in STAGE_LABELS.items()]
        return self._render("ittify_kol.app_campaigns", "campaigns", _("Campaigns"), {
            "campaigns": Campaign.search(domain, limit=200), "tabs": tabs, "stage": stage, "q": q, "kind": kind})

    @http.route("/app/campaigns/new", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def campaign_new(self, **post):
        errors = []
        form = request.httprequest.form
        if request.httprequest.method == "POST":
            name, client = (post.get("name") or "").strip(), (post.get("client") or "").strip()
            start = roster_csv.as_date(post.get("start_date"))
            end = roster_csv.as_date(post.get("end_date"))
            if not name or not client:
                errors.append(_("Campaign name and client are required."))
            if start and end and end < start:
                errors.append(_("The end date is before the start date."))
            if not errors:
                Partner = request.env["res.partner"]
                partner = Partner.search([("name", "=ilike", client), ("is_kol", "=", False)], limit=1) or \
                    Partner.create({"name": client, "is_company": True})
                campaign = request.env["kol.campaign"].create({
                    "name": name, "client_id": partner.id, "brief": post.get("brief"),
                    "budget": roster_csv.number(post.get("budget")), "start_date": start, "end_date": end,
                    "target_location": (post.get("target_location") or "").strip(),
                    "avoid_brands": (post.get("avoid_brands") or "").strip(),
                    "target_views": int(roster_csv.number(post.get("target_views"))),
                    "payment_term_days": "60" if post.get("payment_term_days") == "60" else "30", **request.env["kol.campaign"]._ad_choice(post.get("ads")), **request.env["kol.campaign"]._deal_choice(post),
                    "platform_ids": [(6, 0, ints(form.getlist("platform")))],
                    "language_ids": [(6, 0, ints(form.getlist("language")))],
                    "niche_ids": [(6, 0, ints(form.getlist("niche")))],
                    "touchy_ids": [(6, 0, list({*ints(form.getlist("touchy")), *request.env["kol.campaign"]._touchy_in(name, post.get("brief")).ids}))],
                })
                campaign._rank_roster(explain=False)
                campaign._explain_soon()
                return self._go(f"/app/creators?campaign={campaign.id}", message=_("Campaign created. Now pick creators for it."))
        clients = request.env["res.partner"].search([("is_company", "=", True), ("is_kol", "=", False)], limit=300)
        return self._render("ittify_kol.app_campaign_new", "campaigns", _("New campaign"), {
            "errors": errors, "form": post, "clients": clients, "ad_prices": request.env["kol.campaign"]._ad_prices(), "quiet_prices": request.env["kol.campaign"]._quiet_prices(), **self._choices(),
            "picked": {k: ints(form.getlist(k)) for k in ("platform", "language", "niche", "touchy")}})

    @http.route("/app/c/<int:campaign_id>", type="http", auth="user")
    @guard()
    def campaign(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")
        order, staged = {"cancelled": 2, "declined": 1}, bool(campaign.group_ids)
        packs = campaign.booking_ids.sorted("id")._packs()
        packs.sort(key=lambda p: (min(order.get(b.state, 0) for b in p), p[:1].group_id.sequence, -max(p.mapped("match_score") or [0]), p[:1].id))
        bookings = campaign.booking_ids.browse([b.id for pack in packs for b in pack])
        live = bookings.filtered(lambda b: b.state in LIVE)
        end, due = campaign.end_date, campaign._results_by()
        steps = [
            (_("Start"), campaign.start_date, campaign.state not in ("draft", "proposed", "approved")),
            (_("Last day to post"), end, campaign.state in ("insights", "reporting", "done")),
            (_("Last results in") if staged else _("Insights due"), due, bool(live) and all(b.state in ("insights_ok", "billed", "paid") for b in live)),
            (_("Report to client"), False, campaign.state in ("reporting", "done")),
            (_("Last pay day"), max([b.payment_due_date for b in live if b.payment_due_date and not b.is_own] or [False]) or (dates.pay_day(due if staged else end, int(campaign.payment_term_days or 30), dates.month_days(config.get(request.env, "pay_days"))) if end else False),
             campaign.state == "done"),
        ]
        messages = request.env["mail.message"].sudo().search(
            ["|", "&", ("model", "=", "kol.campaign"), ("res_id", "=", campaign.id),
             "&", ("model", "=", "kol.booking"), ("res_id", "in", campaign.booking_ids.ids),
             ("message_type", "in", ("comment", "notification")), ("body", "!=", "")], order="id desc", limit=25)
        names = {b.id: b.partner_id.name for b in campaign.booking_ids}
        talks = {pack[:1].partner_id.id: pack[:1]._talk("team") for pack in packs if not pack[:1].is_own and not campaign.is_practice}
        return self._render("ittify_kol.app_campaign", "campaigns", campaign.name, {
            "talks": {who: t for who, t in talks.items() if t["any"] or t["open"] and not campaign.is_self_serve}, "questions": campaign.question_ids, "cases": campaign.case_ids.filtered(lambda k: k.state != "closed"),
            "c": campaign, "bookings": bookings, "packs": packs, "live": live, "steps": steps, "status": self._status, "staged": staged and not campaign._one_stage(), "one": campaign._one_stage(),
            "board": campaign._board(live=campaign.state != "draft"), "drafts": campaign.booking_ids.draft_ids.sorted("id", reverse=True), "draft_names": dict(request.env["kol.draft"]._fields["state"].selection),
            "post_numbers": [(label, field) for label, field in ((_("Views"), "views"), (_("Likes"), "likes"), (_("Comments"), "comments"), (_("Shares"), "shares"), (_("Saves"), "saves"), (_("Reach"), "reach")) if any(campaign.post_ids.mapped(field))],
            "agreements": campaign.agreement_ids, "sales": campaign._picks(), "sales_paid": campaign.sudo().booking_ids.filtered("is_sales"), "extra": campaign._extra(), "payments": campaign.sudo().payment_ids.filtered(lambda p: p.state == "paid"),
            "pitches": campaign.pitch_ids.filtered(lambda p: p.state != "withdrawn"), "b_markup": request.env["kol.booking"]._with_markup,
            "pitch_names": dict(request.env["kol.pitch"]._fields["state"].selection), "ship_names": dict(SHIP), "deliveries": DELIVERY,
            "ended_names": dict(request.env["kol.booking"]._fields["ended_how"].selection),
            "editable": campaign.state in ("draft", "proposed") and not campaign.is_self_serve, "told": campaign._client_now(), "ad_prices": campaign._ad_prices(), "quiet_prices": campaign._quiet_prices(),
            "history": [{"when": m.date, "who": names.get(m.res_id, "") if m.model == "kol.booking" else "", "body": m.body}
                        for m in messages],
            **self._choices()})

    @staticmethod
    def _status(booking):
        """Where one creator is, in one or two words."""
        today, now = fields.Date.context_today(booking), booking._draft_now() if booking.state == "approved" else ""
        if booking.state == "proposed" and booking.is_own:
            return _("Not joined yet")
        if booking.state in ("shortlisted", "proposed") and booking.client_said:
            return _("Client: yes") if booking.client_said == "yes" else _("Client: no")
        if booking.state == "declined" and booking.ended_how:
            return dict(booking._fields["ended_how"].selection).get(booking.ended_how)
        if booking.state == "insights_due" and not booking.post_ids:
            return _("No post yet")
        if booking.insights_overdue:
            return _("Insights late")
        if booking.handed_on and booking.state in ("insights_ok", "billed"):
            return _("Video handed over")
        if booking.state == "approved" and booking.stage_id and not booking.post_ids and today > booking._by() and now != "sent":
            return _("Video late") if booking._is_clip() else _("Post late")
        if booking.state == "approved" and booking.yes_wanted:
            return _("Yes to come")
        if now in ("none", "sent", "change"):
            return {"none": _("Video to come") if booking._is_clip() else _("Draft to come"), "sent": _("With the brand"), "change": _("Making a change")}[now]
        return BOOKING_LABELS.get(booking.state)

    @http.route("/app/c/<int:campaign_id>/do", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_do(self, campaign_id, action="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")
        back = f"/app/c/{campaign.id}"
        if action == "rank":
            campaign._require_state("draft", "proposed")
            campaign._rank_roster(explain=False)
            campaign._explain_soon()
            return request.redirect(f"/app/creators?campaign={campaign.id}")
        if action in ("shortlist", "report"):
            url = (campaign.action_open_shortlist if action == "shortlist" else campaign.action_open_report)()["url"]
            return request.redirect(url)
        steps = {
            "propose": (campaign.action_propose, _("Ready. Now send the client the link to its page.")),
            "client_approved": (campaign.action_client_approved, _("Confirmed. Creators not approved were dropped.")),
            "start": (campaign.action_start, _("Campaign is live. Creators can add their post links.")),
            "end": (campaign.action_end, _("Posting closed. Every creator was asked for insights, due in 7 days.")),
            "reported": (campaign.action_mark_reported, _("Marked as reported.")),
            "reset_shortlist": (campaign.action_reset_shortlist_link, _("New shortlist link made. The old one no longer works.")),
            "reset_report": (campaign.action_reset_report_link, _("New report link made. The old one no longer works.")),
        }
        if action == "deal":
            return self._run(back + "#asked", lambda: _("On the deals board. Creators can ask for it now.") if campaign._toggle_deal() else _("Taken off the deals board."))
        if action.startswith("pick:") and ints([action[5:]]):
            return self._run(back + "#sheet", lambda: _("%s added to the sheet.", campaign._pick(request.env["kol.pitch"].browse(ints([action[5:]])).exists()).partner_id.name))
        if action == "remind":
            return self._run(back + "#sheet", lambda: campaign.action_remind_all()["params"]["message"])
        verb, _sep, target = action.partition(":")
        if verb in ("cancel", "refund_again", "refund_done"):
            if not request.env.user.has_group(MANAGER):
                return self._go(back, error=_("Only a campaign manager can do this."))
            refund = campaign.refund_ids.filtered(lambda r: str(r.id) == target)

            def money():
                if verb == "cancel":
                    campaign._cancel((post.get("why") or "").strip()[:200])
                    return _("Cancelled. Creators have been told.")
                if verb == "refund_again":
                    refund.action_again()
                    return _("Asked Stripe again. Refresh in a minute.")
                refund.sudo().write({"state": "sent", "sent_at": fields.Datetime.now(), "error": False})
                notes.post(campaign, _("%(who)s paid back %(amount)s another way.", who=request.env.user.name, amount=f"{refund.amount:,.2f}"))
                return _("Marked as paid back.")
            return self._run(back, money)
        if action not in steps:
            return request.redirect(back)
        method, message = steps[action]

        def step():
            method()
            return message
        return self._run(back, step)

    @staticmethod
    def _numbers_only(post, *starts):
        """Something typed that isn't a number would count as 0: a fee, a markup or a tax of nothing."""
        odd = roster_csv.unread(post, *starts)
        if odd:
            raise UserError(_('"%s" doesn\'t work here. Type a number, like 1,200.', odd))

    def _save_sheet(self, campaign, post):
        """Fees, prices, deliverables and post counts typed on the campaign sheet."""
        self._numbers_only(post, "fee_", "price_")
        for booking in campaign.booking_ids.filtered(lambda b: not b.fee_locked and b.state in ("shortlisted", "proposed")):
            values = {}
            fee, price = post.get(f"fee_{booking.id}"), post.get(f"price_{booking.id}")
            if fee is not None:
                fee = roster_csv.number(fee)
                if fee != booking.proposed_rate:
                    values["proposed_rate"] = fee
                    if fee and price is not None and roster_csv.number(price) == booking.client_price:
                        values["client_price"] = booking._with_markup(fee)  # the price follows the fee until it is typed
            if price is not None and "client_price" not in values and roster_csv.number(price) != booking.client_price:
                values["client_price"] = roster_csv.number(price)
            if post.get(f"deliver_{booking.id}") is not None and post[f"deliver_{booking.id}"].strip() != (booking.deliverables or ""):
                values["deliverables"] = post[f"deliver_{booking.id}"].strip()
            posts = post.get(f"posts_{booking.id}")
            if posts and posts.isdecimal() and min(int(posts[:9]), 99) != booking.posts_expected:
                values["posts_expected"] = min(int(posts[:9]), 99)
            if values:
                booking.write(values)

    @http.route("/app/c/<int:campaign_id>/sheet", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_sheet(self, campaign_id, do="", **post):
        """Save the sheet, then run a row's button if one was pressed ("approve:12"), so typed numbers are never lost."""
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")

        def save():
            self._save_sheet(campaign, post)
            action, _sep, booking_id = do.partition(":")
            if not booking_id.isdecimal():
                return _("Sheet saved.")
            booking = campaign.booking_ids.filtered(lambda b: b.id == int(booking_id))
            if not booking:
                raise UserError(_("That creator is no longer on this campaign."))
            name = booking.partner_id.name
            if action == "approve":
                booking.action_client_approve()
                return _("%s approved. Fee and price are locked.", name)
            if action == "drop":
                booking.action_drop()
                return _("%s dropped.", name)
            if action == "unlock":
                booking.action_unlock_fee()
                return _("%s unlocked. Change the fee, then approve again.", name)
            if action == "off":
                booking._take_off(_("Taken off by our team"))
                return _("%s is off the campaign. Their share goes to a replacement or back to the brand.", name)
            if action == "missed":
                booking._missed()
                return _("%s's job is closed without payment.", name)
            if action == "time":
                booking.more_time = max(booking._last_day(), fields.Date.context_today(booking)) + timedelta(days=7)
                return _("%(name)s can post until %(day)s.", name=name, day=format_date(request.env, booking.more_time, date_format="d MMM"))
            if action == "remind":
                return booking.action_remind()["params"]["message"]
            return _("Sheet saved.")
        return self._run(f"/app/c/{campaign.id}#sheet", save)

    @http.route("/app/c/<int:campaign_id>/post", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_post(self, campaign_id, booking_id="", url="", do="", back="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")

        def add():
            verb, _sep, target = do.partition(":")
            if verb == "gone":
                campaign._all("post_ids").filtered(lambda p: str(p.id) == target)._gone_fine()
                return _("Marked as fine.")
            if verb in ("fine", "off"):
                mine = campaign.post_ids.filtered(lambda p: str(p.id) == target)
                (mine._fine if verb == "fine" else mine._take_off)()
                return _("Marked as fine.") if verb == "fine" else _("Post removed.")
            booking = campaign.booking_ids.filtered(lambda b: str(b.id) == booking_id and b.state in LIVE)
            if not booking:
                raise UserError(_("Choose the creator this post belongs to."))
            booking._add_post(url)
            return _("Post added for %s.", booking.partner_id.name)
        return self._run(f"/app/queue/{back}" if back in QUEUES else f"/app/c/{campaign.id}#posts", add)

    @http.route("/app/c/<int:campaign_id>/edit", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_edit(self, campaign_id, part="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")
        form = request.httprequest.form

        def save():
            if part == "report":
                campaign.write({"report_note": post.get("report_note"), "report_show_cost": bool(post.get("report_show_cost"))})
                return _("Report settings saved.")
            values = {
                "name": (post.get("name") or campaign.name).strip(), "brief": post.get("brief"),
                "target_location": (post.get("target_location") or "").strip(),
                "avoid_brands": (post.get("avoid_brands") or "").strip(), "must_do": (post.get("must_do") or "").strip() or False, "must_not": (post.get("must_not") or "").strip() or False,
                "delivery": post.get("delivery") if post.get("delivery") in dict(DELIVERY) else campaign.delivery, "delivery_note": (post.get("delivery_note") or "").strip() or False,
                "target_views": int(roster_csv.number(post.get("target_views"))),
                "platform_ids": [(6, 0, ints(form.getlist("platform")))],
                "language_ids": [(6, 0, ints(form.getlist("language")))],
                "niche_ids": [(6, 0, ints(form.getlist("niche")))],
                "touchy_ids": [(6, 0, ints(form.getlist("touchy")))],
            }
            if not campaign.is_own:
                values.update(hide_brand=bool(post.get("hide_brand")), teaser=campaign._nameless((post.get("teaser") or "").strip()[:90]) or False)
                if words.GAP in (values["teaser"] or ""):
                    raise UserError(_("The line creators read before their yes can't name the client, the product or a website."))
            if not campaign.is_self_serve:
                start = roster_csv.as_date(post.get("start_date"))
                end = roster_csv.as_date(post.get("end_date"))
                if start and end and end < start:
                    raise UserError(_("The end date is before the start date."))
                values.update(start_date=start, end_date=end, budget=roster_csv.number(post.get("budget")),
                              payment_term_days="60" if post.get("payment_term_days") == "60" else "30")
            wanted = campaign._keep_deal({**campaign._ad_choice(post.get("ads")), **campaign._deal_choice(post)}) if not campaign.is_self_serve and campaign.state in ("draft", "proposed") else {}
            if wanted and any(wanted[k] != campaign[k] for k in ("ad_days", "quiet_days")):
                campaign.write({**values, **wanted})
                return _("Brief saved. New creators come with the new price. Check the fees that were on the sheet already.") if campaign.booking_ids else _("Brief saved.")
            campaign.write({**values, **wanted})
            return _("Brief saved.")
        return self._run(f"/app/c/{campaign.id}#{'share' if part == 'report' else 'brief'}", save)

    # ------------------------------------------------------------ creators

    @http.route("/app/creators", type="http", auth="user")
    @guard()
    def creators(self, campaign=None, q="", size="", stage="", sort="", flag="", max_rate="", show="", **kw):
        args = request.httprequest.args
        filters = {"q": q.strip(), "size": size, "stage": stage, "sort": sort, "max_rate": roster_csv.number(max_rate),
                   "platforms": [p for p in args.getlist("platform") if p], "niches": ints(args.getlist("niche")),
                   "languages": ints(args.getlist("language"))}
        chosen = self._campaign(ints([campaign or 0])) if campaign else False
        if chosen and "filtered" not in args:
            # First look at a brief: its platforms and languages are firm requirements.
            filters["platforms"], filters["languages"] = chosen.platform_ids.mapped("code"), chosen.language_ids.ids
        if chosen and not chosen.match_cache and chosen.state in ("draft", "proposed"):
            chosen._rank_roster(explain=False)
            chosen._explain_soon()
        shown = min(max(int(roster_csv.number(show)) or 40, 40), 2000)
        result = request.env["kol.explore"].search_kols({**filters, "flag": flag}, chosen.id if chosen else None, limit=shown)
        open_campaigns = request.env["kol.campaign"].search(
            [("state", "in", ("draft", "proposed")), ("is_self_serve", "=", False)], limit=50)
        return self._render("ittify_kol.app_creators", "creators", _("Creators"), {
            "rows": result["rows"], "total": result["total"], "more": self._more(shown + 100) if result["total"] > shown else "",
            "reading": bool(chosen and chosen.explain_asked and chosen.explain_asked > fields.Datetime.now() - timedelta(minutes=3)
                            and not any(r["reason"] for r in result["rows"])), "f": filters, "flag": flag, "campaign": chosen,
            "open_campaigns": open_campaigns, "lists": request.env["kol.roster"]._of(), "roster_total": request.env["res.partner"].search_count([("is_kol", "=", True)]),
            **self._choices()})

    @http.route("/app/creators/shortlist", type="http", auth="user", methods=["POST"])
    @guard()
    def creators_shortlist(self, campaign_id="", **post):
        ids = ints(request.httprequest.form.getlist("ids"))
        if not ints([campaign_id]):
            return self._go("/app/creators", error=_("Choose a campaign to add them to."))
        if not ids:
            return self._go(f"/app/creators?campaign={campaign_id}", error=_("Tick at least one creator."))
        return self._run(f"/app/c/{campaign_id}#sheet", lambda: _(
            "Added to the shortlist: %s.", request.env["kol.explore"].add_to_campaign(int(campaign_id), ids)["added"]))

    @http.route("/app/creators/add", type="http", auth="user", methods=["GET"])
    @guard()
    def creators_add(self, **kw):
        return self._render("ittify_kol.app_creators_add", "creators", _("Add creators"), {
            "columns": roster_csv.COLUMNS, **self._choices()})

    @http.route("/app/creators/new", type="http", auth="user", methods=["POST"])
    @guard()
    def creators_new(self, **post):
        name = (post.get("name") or "").strip()
        if not name:
            return self._go("/app/creators/add", error=_("Give the creator a name."))
        partner = request.env["res.partner"].create({
            "name": name, "is_kol": True, "kol_stage": "roster", "email": (post.get("email") or "").strip() or False,
            "phone": (post.get("phone") or "").strip() or False})
        return self._go(f"/app/k/{partner.id}", message=_("%s added. Fill in accounts and a rate so brands can book them.", name))

    @http.route("/app/creators/links", type="http", auth="user", methods=["POST"])
    @guard()
    def creators_links(self, links="", source="", **post):
        def add():
            wizard = request.env["kol.prospect.wizard"].create({"links": links or " ", "source": source or "ZXKOL"})
            return wizard.action_add()["name"]
        return self._run("/app/creators?stage=prospect", add) if links.strip() else \
            self._go("/app/creators/add#links", error=_("Paste at least one profile link."))

    @http.route("/app/creators/template.csv", type="http", auth="user")
    @guard()
    def creators_template(self, **kw):
        return request.make_response(roster_csv.template(), headers=[
            ("Content-Type", "text/csv; charset=utf-8"), ("Content-Disposition", 'attachment; filename="InstaKOL roster.csv"')])

    @http.route("/app/creators/import", type="http", auth="user", methods=["POST"])
    @guard()
    def creators_import(self, **post):
        upload = request.httprequest.files.get("file")
        if not upload or not upload.filename:
            return self._go("/app/creators/add#import", error=_("Choose a CSV file."))
        if not upload.filename.lower().endswith((".csv", ".txt", ".tsv")):
            return self._go("/app/creators/add#import", error=_("Save the sheet as CSV first (File, Download, Comma-separated values)."))
        data = upload.read(6 * 1024 * 1024)

        def load():
            r = roster_csv.load(request.env, data)
            message = _("%(new)s added, %(old)s updated.", new=r["created"], old=r["updated"])
            if r["new_niches"]:
                message += " " + _("New niches: %s.", ", ".join(sorted(set(r["new_niches"]))[:8]))
            if r["unknown_languages"]:
                message += " " + _("Languages not recognised: %s.", ", ".join(sorted(r["unknown_languages"])[:6]))
            if r["skipped"]:
                message += " " + _("Skipped: %s.", ", ".join(r["skipped"][:5]))
            return message
        return self._run("/app/creators", load)

    @http.route("/app/k/<int:partner_id>", type="http", auth="user")
    @guard()
    def creator(self, partner_id, **kw):
        partner = self._creator(partner_id)
        if not partner:
            return request.redirect("/app/creators")
        manager = request.env.user.has_group(MANAGER)
        shown = manager and kw.get("private") == "1"
        if shown:
            request.env["kol.security.event"].sudo()._note("private", partner.name, request.env.user.login)
        invite = False
        first = partner._kol_first_link() if partner.kol_invite_url else ""
        if first:
            text = _("Hi %(name)s, this is your personal link to set up your InstaKOL login: %(url)s",
                     name=words.first_name(partner.name), url=first)
            phone = normalise_phone(partner.phone) if partner.phone else ""
            invite = {"url": first, "whatsapp": f"https://wa.me/{phone}?text={quote(text)}" if phone else ""}
        ready = [
            (_("On the roster"), partner.kol_stage != "prospect"), (_("Email"), bool(partner.email)),
            (_("A social account"), bool(partner.kol_account_ids)),
            (_("Median views"), bool(partner.kol_best_median_views)),
            (_("A usual rate"), any(r.price for r in partner.kol_rate_ids)),
        ]
        brought = partner.kol_account_ids._brought()
        proved, uncounted = partner._kol_verified(), (partner.kol_account_ids - brought).filtered(lambda a: platforms.can_count(request.env, a.platform) and not partner.kol_sample and (a.reels_error or not a.reels_on))
        return self._render("ittify_kol.app_creator", "creators", partner.name, {
            **drawn(partner._page()), "page_url": page_url(partner), "brand_pays": request.env["kol.booking"]._with_markup, "page_open": partner._page_open(), "brought": brought, "uncounted": uncounted, "counting": partner.kol_account_ids._counting(),
            "record": partner._kol_record(), "reach": self._reach_panel(partner, kw.get("lang") or "") if hasattr(self, "_reach_panel") else None, "wish": partner._reach_wish(), "link": request.session.pop("kol_new_link", None), "unsure": any(partner.sudo().user_ids.mapped("kol_email_unsure")),
            "who_when": partner._identity_when(), "waits": [] if partner.kol_closed_on or partner.kol_sample else partner._open_ends(), "agreements": request.env["kol.agreement"].search([("partner_id", "=", partner.id)], limit=40), "stories": [a._story() for a in partner.kol_account_ids], "shown": shown, "k": partner, "d": request.env["kol.explore"].detail(partner.id), "invite": invite, "ready": ready + [(_("Verified account"), proved)],
            "bookable": all(ok for _label, ok in ready), "bank": partner.with_context(active_test=True).bank_ids[:1] if manager else False, **self._choices()})

    @http.route("/app/k/<int:partner_id>/save", type="http", auth="user", methods=["POST"])
    @guard()
    def creator_save(self, partner_id, **post):
        partner = self._creator(partner_id)
        if not partner:
            return request.redirect("/app/creators")
        form = request.httprequest.form

        def save():
            niches = ints(form.getlist("niche"))
            values = {
                "name": (post.get("name") or partner.name).strip(), "email": (post.get("email") or "").strip() or False,
                "phone": (post.get("phone") or "").strip() or False,
                "kol_location": (post.get("kol_location") or "").strip(), "kol_notes": post.get("kol_notes"),
                "kol_reliability": post.get("kol_reliability") or False,
                "kol_language_ids": [(6, 0, ints(form.getlist("language")))],
            }
            if set(niches) != set(partner.kol_niche_ids.ids):
                values.update(kol_niche_ids=[(6, 0, niches)], kol_niche_locked=True)
            partner.write(values)
        return self._run(f"/app/k/{partner.id}", save)

    @http.route("/app/k/<int:partner_id>/do", type="http", auth="user", methods=["POST"])
    @guard()
    def creator_do(self, partner_id, action="", **post):
        partner = self._creator(partner_id)
        if not partner:
            return request.redirect("/app/creators")
        env = request.env
        names = dict(env["kol.account"]._fields["platform"].selection)
        action, _sep, record = action.partition(":")
        record = next(iter(ints([record])), 0)

        def act():
            if action == "account_add":
                typed = (post.get("handle") or "").strip()
                found = links.profiles([typed])[0][1] if "/" in typed else None
                if "/" in typed and not found:
                    raise UserError(_("That link isn't a profile page. Open the profile, tap Share, then Copy link."))
                platform = found[0] if found else post.get("platform")
                if platform not in names or not typed:
                    raise UserError(_("Paste a profile link, or choose the platform and type the handle."))
                values = {"followers": int(roster_csv.number(post.get("followers"))),
                          "median_views": int(roster_csv.number(post.get("median_views"))),
                          "engagement_rate": roster_csv.number(post.get("engagement_rate"))}
                env["kol.account"].create({
                    "partner_id": partner.id, "platform": platform, "handle": found[1] if found else typed.lstrip("@"),
                    "external_id": found[2] if found else False, "profile_url": found[3] if found else False,
                    **{k: v for k, v in values.items() if v}})
                return _("%s account added.", names[platform])
            if action == "account_save":
                self._numbers_only(post, "followers_", "median_views_", "engagement_rate_")
                account = partner.kol_account_ids.filtered(lambda a: a.id == record)
                account.write({"followers": int(roster_csv.number(post.get(f"followers_{record}"))),
                               "median_views": int(roster_csv.number(post.get(f"median_views_{record}"))),
                               "engagement_rate": roster_csv.number(post.get(f"engagement_rate_{record}"))})
                return _("Numbers saved.")
            if action == "account_verify":
                partner.kol_account_ids.filtered(lambda a: a.id == record).sudo()._verified("staff")
                return _("Marked as verified.")
            if action == "account_del":
                account = partner.kol_account_ids.filtered(lambda a: a.id == record)
                if env["kol.booking"].search_count([("account_id", "=", account.id)]):
                    raise UserError(_("This account is used on a campaign, so it stays on file."))
                account.sudo().unlink()
                return _("Account removed.")
            if action == "rate_add":
                price = roster_csv.number(post.get("price"))
                if post.get("platform") not in names or price <= 0:
                    raise UserError(_("Choose a platform and type a price."))
                env["kol.rate"].create({"partner_id": partner.id, "platform": post["platform"], "price": price,
                                        "content_format": (post.get("content_format") or "").strip() or "Post"})
                return _("Rate added.")
            if action == "rate_del":
                partner.kol_rate_ids.filtered(lambda r: r.id == record).sudo().unlink()
                return _("Rate removed.")
            if action == "forget":
                if not request.env.user.has_group(MANAGER):
                    raise UserError(_("Only a campaign manager can do that."))
                request.env["kol.security.event"].sudo()._note("private", f"Deleted what we had about {partner.name}", request.env.user.login)
                partner.sudo()._leave()
                return _("Deleted. Nobody can put them back on a list.")
            if action == "invite":
                partner.action_kol_invite_link()
                return _("Invite link ready. Send it by WhatsApp or copy it.")
            if action == "password":
                return self._new_password_link(partner.sudo().user_ids[:1])
            if action == "accept_niches":
                partner.action_kol_accept_niches()
                return _("Niches accepted.")
            if action == "dismiss_niches":
                partner.action_kol_dismiss_niches()
                return _("Suggestion dismissed.")
            if action == "met":
                request.env["kol.identity"]._team_met(partner, post.get("met_name"), post.get("met_number"), post.get("met_how"))
                return _("%s is checked.", partner.name)
            if action == "decline":
                partner.action_kol_decline_application()
                return _("Declined. They can still sign in, but brands won't see them.")
            if action == "to_roster":
                partner.action_kol_to_roster()
                return _("%s is on the roster.", partner.name)
            if action == "track":
                if partner.kol_sample:
                    raise UserError(_("Sample creators have no accounts to read."))
                for account in partner.kol_account_ids:
                    account.with_delay(priority=5, description=f"Track {account.display_name}")._track()
                counting = (partner.kol_account_ids - partner.kol_account_ids._brought())._ask_count(again=COUNT_AGAIN, first=True)
                return _("Reading the latest numbers and counting every Reel. Refresh in a minute.") if counting else _("Reading the latest numbers. Refresh in a minute.")
            if action in ("page_on", "page_off"):
                partner._page_share(action == "page_on")
                return _("The link is below. It's for brands: whoever has it sees this page and what a brand pays, never a fee or a contact.") if action == "page_on" else _("The link doesn't work any more.")
            raise UserError(_("Unknown action."))
        return self._run(f"/app/k/{partner.id}{'#page' if action == 'page_on' else ''}", act)

    # ------------------------------------------------------------ review desk

    @http.route(["/app/review", "/app/review/<int:submission_id>"], type="http", auth="user")
    @guard()
    def review(self, submission_id=None, **kw):
        Submission = request.env["kol.submission"]
        waiting = Submission.search([("state", "=", "review")], order="create_date asc", limit=100)
        current = Submission.browse(submission_id).exists() if submission_id else waiting[:1]
        rows = []
        if current:
            post = current.post_id
            hidden = {"views", "saves"} if post.content_format == "story" else {"story_views"}
            for field in [n for n in NUMBERS if n not in hidden]:
                public = getattr(post, field) if field in ("views", "likes", "comments", "shares", "saves") else None
                value = getattr(current, field) or (current.views if field == "story_views" else 0)
                off = bool(public and value and abs(value - public) > 0.1 * public)
                rows.append({"field": field, "label": Submission._fields[field].string, "value": value, "public": public, "off": off})
        return self._render("ittify_kol.app_review", "review", _("Review"), {
            "waiting": waiting, "s": current, "rows": rows, **self._choices()})

    @http.route("/app/review/<int:submission_id>/decide", type="http", auth="user", methods=["POST"])
    @guard()
    def review_decide(self, submission_id, decision="", reason="", **post):
        submission = request.env["kol.submission"].browse(submission_id).exists()
        if not submission:
            return request.redirect("/app/review")
        if submission.state not in ("review", "new"):
            return self._go("/app/review", error=_("Someone already decided this one."))

        def decide():
            self._numbers_only(post, *NUMBERS)
            submission.write({f: int(roster_csv.number(post[f])) for f in NUMBERS if f in post})
            name = submission.partner_id.name
            if decision == "approve":
                submission.action_approve()
                return _("Approved. %s's numbers are in the report.", name)
            submission.reject_reason = reason.strip()
            submission.action_reject()
            return _("Sent back to %s with your note.", name)
        return self._run("/app/review" if decision == "approve" or reason.strip() else f"/app/review/{submission.id}", decide)

    # ------------------------------------------------------------ payouts (managers)

    @http.route("/app/payouts", type="http", auth="user")
    @guard(MANAGER)
    def payouts(self, show="due", **kw):
        Booking, Run = request.env["kol.booking"], request.env["kol.payout"]
        due = Booking.search([("state", "=", "billed"), ("payout_id", "=", False)]).sorted(lambda b: (b.payment_due_date or fields.Date.today(), b.id))
        paid = Booking.search([("state", "=", "paid"), ("is_own", "=", False)], order="paid_on desc, id desc", limit=100)
        runs = Run.search([("state", "!=", "cancelled")], limit=60)
        stuck = due.filtered(lambda b: b._payout_block())
        by_day = sorted((due - stuck).grouped(lambda b: b._paid_on() or fields.Date.context_today(b)).items())
        return self._render("ittify_kol.app_payouts", "payouts", _("Payouts"), {
            "by_day": [{"day": day, "rows": rows, "total": sum(rows.mapped("agreed_fee"))} for day, rows in by_day],
            "due": due, "ready": due - stuck, "stuck": stuck, "paid": paid, "runs": runs, "open_runs": len(runs.filtered(lambda r: r.state in ("ready", "approved"))), "show": show if show in ("paid", "runs") else "due",
            "months": [(f"{m:%Y-%m}", format_date(request.env, m, date_format="MMMM y")) for m in (fields.Date.context_today(Booking).replace(day=1) - relativedelta(months=i) for i in range(12))],
            "due_total": sum((due - stuck).mapped("agreed_fee")), "run_states": dict(Run._fields["state"].selection)})

    @http.route("/app/payouts/do", type="http", auth="user", methods=["POST"])
    @guard(MANAGER)
    def payouts_do(self, action="", **post):
        verb, _sep, target = action.partition(":")
        if verb == "release":
            def release():
                request.env["kol.campaign"].browse(ints([target])).exists()._release_money()
                return _("Payouts released.")
            return self._run("/app/payouts", release)
        ids = ints(request.httprequest.form.getlist("ids"))
        if not ids:
            return self._go("/app/payouts", error=_("Tick at least one payment."))
        try:
            with request.env.cr.savepoint():
                run = request.env["kol.payout"]._prepare(request.env["kol.booking"].browse(ids).exists())
        except UserError as exc:
            return self._go("/app/payouts", error=exc.args[0])
        return self._go(f"/app/payouts/{run.id}", message=_("%s is ready to approve.", run.name))

    @http.route("/app/payouts/<int:run_id>", type="http", auth="user", methods=["GET", "POST"])
    @guard(MANAGER)
    def payout_run(self, run_id, action="", bank_ref="", **post):
        run = request.env["kol.payout"].browse(run_id).exists()
        if not run:
            return request.redirect("/app/payouts?show=runs")
        if request.httprequest.method == "POST":
            def act():
                if action == "approve":
                    run.action_approve()
                    return _("Approved. Send the Excel to finance.")
                if action == "cancel":
                    run.action_cancel()
                    return _("Run cancelled. The payments are back in the list.")
                if action == "paid":
                    run.action_paid(bank_ref)
                    return _("Marked as paid: %s. Creators get an email and see it in their portal.", run.count)
                raise UserError(_("Unknown action."))
            return self._run(f"/app/payouts/{run.id}", act)
        allowed, why = run._may_approve()
        return self._render("ittify_kol.app_payout_run", "payouts", run.name, {
            "run": run, "rows": [{"b": b, "stop": b._payout_block() if run.state in ("ready", "approved") else "", "look": b._payout_look() if run.state in ("ready", "approved") else []} for b in run.booking_ids],
            "allowed": allowed, "why": why, "run_states": dict(run._fields["state"].selection), "others": [u.name for u in run._managers() if u != run.made_by]})

    # ------------------------------------------------------------ settings (administrators)

    @http.route("/app/settings", type="http", auth="user")
    @guard(ADMIN)
    def settings(self, **kw):
        env = request.env
        test = env["kol.setup"].sudo()._last_check()
        services = [self._connection(s, test) for s in checks.SERVICES]
        team = env["res.users"].with_context(active_test=False).search([("groups_id", "in", env.ref(STAFF).id)])
        return self._render("ittify_kol.app_settings", "settings", _("Settings"), {
            "services": services, "connected": self._connected(services, test), "test": test, "refresh": f"4; url=/app/settings?look={int(datetime.now().timestamp())}#connections" if test["running"] else False,  # a new address each time: to the same one with a # it would only jump
            "reading": self._reading() if any(s["on"] for s in services if s["key"] in ("tikhub", "youtube", "meta")) else "", "team": team,
            "invites": {u.id: u.partner_id._get_signup_url_for_action(url="/app")[u.partner_id.id]
                        for u in team if not u.login_date and u.partner_id.signup_type},
            "manager_group": MANAGER, "admin_group": ADMIN, "whatsapp_on": messaging.on(env),
            "rules": {k: config.get(env, k) for k in ("default_markup", "min_budget", "offer_hours", "look_hours", "max_creators", "brand_track_limit", "post_grace_days", "pay_days", "ad_extra", "quiet_extra", "sales_kept", "views_share", "views_floor", "service_tax", "reach_daily")},
            "who_rules": env["kol.identity"].sudo()._rules(), "who": config.contact(env), "used": usage.this_month(env), "cap": config.get_int(env, "tikhub_monthly_request_cap", 25000), "team_mail": config.get(env, "team_mail") != "0",
            "last_backup": env["ir.config_parameter"].sudo().get_param("ittify_kol.last_backup"), "disk": env["kol.setup"].sudo()._storage()})

    @http.route("/app/settings/whatsapp", type="http", auth="user")
    @guard(ADMIN)
    def whatsapp_texts(self, **kw):
        return self._render("ittify_kol.app_whatsapp", "settings", _("WhatsApp texts"), {"rows": request.env["kol.booking"].sudo()._whatsapp_texts()})

    def _connection(self, service, test):
        """One line of Settings, Connections. A key that is filled in is "Not tested yet" until something really came back."""
        on = checks.added(request.env, service)
        found = test["found"].get(service.key, []) if on else []
        states = {state for state, _words in found}
        state = "off" if not on else "new" if not states else "ok" if states == {"ok"} else "failed" if states == {"failed"} else "part"
        label = {"off": "", "new": _("Not tested yet") if service.key in checks.TESTS else _("Added"), "ok": _("Works"), "part": _("Works in part"), "failed": _("Doesn't work")}[state]
        return {"key": service.key, "name": service.name, "use": service.use, "on": on, "state": state, "label": label, "found": found,
                "variables": service.variables.split(", "), "url": service.url, "first": service.first}

    def _connected(self, services, test):
        """The whole of it in one line."""
        first, wrong = [s for s in services if s["first"]], [s["name"] for s in services if s["state"] in ("part", "failed")]
        off = [s for s in first if not s["on"]]
        if off:
            return _("%(left)s of %(all)s still to add before you open", left=len(off), all=len(first))
        if wrong:
            return _("%s needs a look", ", ".join(wrong)) if len(wrong) == 1 else _("%s need a look", ", ".join(wrong))
        if any(s["state"] == "new" for s in first):
            return _("All added, not tested yet")
        return _("All working when last tested")

    def _reading(self):
        """Whether numbers really keep coming in by themselves."""
        Account, day = request.env["kol.account"].sudo(), fields.Datetime.now() - timedelta(days=1)
        read = Account.search_count([("last_tracked", ">=", day), ("last_error", "in", (False, ""))])
        lost = Account.search_count([("last_tracked", ">=", day), ("last_error", "not in", (False, ""))])
        if not read and not lost:
            return _("No creator's numbers were due in the past day.")
        return _("In the past day the numbers of %(read)s accounts came in, and %(lost)s couldn't be read.", read=f"{read:,}", lost=f"{lost:,}")

    @http.route("/app/settings/do", type="http", auth="user", methods=["POST"])
    @guard(ADMIN)
    def settings_do(self, action="", **post):
        env = request.env
        if action == "check":
            env["kol.setup"].sudo()._ask_check()
            return request.redirect("/app/settings#connections")

        def act():
            if action == "rules":
                for key, low, high in (("default_markup", 0, 500), ("min_budget", 0, 10 ** 7), ("offer_hours", 1, 336), ("look_hours", 0, 72), ("max_creators", 1, 100), ("brand_track_limit", 10, 5000), ("post_grace_days", 0, 30), ("ad_extra", 0, 300), ("quiet_extra", 0, 300), ("sales_kept", 0, 90), ("views_share", 10, 100), ("views_floor", 0, 100), ("reach_daily", 0, 500)):
                    value = roster_csv.typed(post.get(key))  # nothing typed isn't a 0 here: a markup of 0 would sell at cost
                    if value is None or not low <= value <= high:
                        raise UserError(_("%(key)s must be between %(low)s and %(high)s.", key=key.replace("_", " "), low=low, high=high))
                    env["ir.config_parameter"].sudo().set_param(f"ittify_kol.{key}", f"{value:g}" if value < 1e6 else str(int(value)))
                found = dates.month_days(post.get("pay_days"))
                if not found or len(found) > 4:
                    raise UserError(_("Type one to four pay days of the month, like 14, 28. For the last day of every month, type 31."))
                env["ir.config_parameter"].sudo().set_param("ittify_kol.pay_days", ", ".join(str(day) for day in found))
                env["kol.booking"].sudo()._new_pay_days()
                return _("Rules saved.")
            if action == "identity":
                mark = int(roster_csv.number(post.get("mark")))
                if post.get("when") not in ("yes", "pay", "off") or not 65 <= mark <= 95:
                    raise UserError(_("Choose when, and a score from 65 to 95."))
                env["ir.config_parameter"].sudo().set_param("ittify_kol.identity_when", post["when"])
                env["ir.config_parameter"].sudo().set_param("ittify_kol.identity_pass", str(mark))
                return _("Saved. It counts from the next check on.")
            if action == "company":
                email, params = (post.get("email") or "").strip().lower()[:120], env["ir.config_parameter"].sudo()
                if email and not EMAIL.match(email):
                    raise UserError(_("That email doesn't look right."))
                self._numbers_only(post, "service_tax")
                tax = roster_csv.number(post.get("service_tax"))
                if not 0 <= tax <= 30:
                    raise UserError(_("Service tax must be between 0 and 30%."))
                if tax and not (post.get("sst") or "").strip():
                    raise UserError(_("Add your SST number too: receipts have to show it."))
                for key, value in {"legal": (post.get("legal") or "").strip()[:120], "reg": (post.get("reg") or "").strip()[:60], "sst": (post.get("sst") or "").strip()[:40],
                                   "address": " ".join((post.get("address") or "").split())[:300], "email": email, "whatsapp": (post.get("whatsapp") or "").strip()[:30]}.items():
                    params.set_param(f"ittify_kol.contact_{key}", value or False)
                params.set_param("ittify_kol.team_mail", "1" if post.get("team_mail") else "0")
                if tax != config.get_float(env, "service_tax"):  # what is paid keeps the tax it was paid with
                    params.set_param("ittify_kol.service_tax", f"{tax:g}")
                    env["kol.campaign"].sudo().search([("state", "in", ("draft", "proposed"))]).write({"tax_percent": tax})
                return _("Saved. It shows at the bottom of every page, in the terms and on receipts.")
            if action == "backup":
                if not env["kol.setup"].sudo()._cron_backup():
                    raise UserError(_("The backup failed. The server log has the reason."))
                return _("Backup written.")
            if action == "team_add":
                email = (post.get("email") or "").strip().lower()
                name = (post.get("name") or "").strip()
                if not name or "@" not in email:
                    raise UserError(_("Name and a valid email are required."))
                if env["res.users"].with_context(active_test=False).search_count([("login", "=", email)]):
                    raise UserError(_("%s already has a login.", email))
                group = env.ref(MANAGER if post.get("role") == "manager" else STAFF)
                user = env["res.users"].with_context(no_reset_password=True).create({
                    "name": name, "login": email, "email": email, "tz": "Asia/Kuala_Lumpur", "groups_id": [(6, 0, [group.id])]})
                user.partner_id.signup_prepare()
                return _("%s added. Copy their invite link below and send it to them.", name)
            if action.startswith("team_toggle:"):
                user = env["res.users"].with_context(active_test=False).browse(int(action.split(":")[1]))
                if user == env.user:
                    raise UserError(_("You can't switch off your own login."))
                user.active = not user.active
                return _("%(name)s's login is now %(state)s.", name=user.name, state=_("on") if user.active else _("off"))
            raise UserError(_("Unknown action."))
        return self._run("/app/settings", act)
