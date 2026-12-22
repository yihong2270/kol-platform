"""The staff app at /app: every screen a campaign person needs, without Odoo's own back office.

Pages are server-rendered and run as the signed-in user, so Odoo's access rules apply exactly as they do elsewhere:
Campaign staff never see IC numbers or bank accounts, and only Campaign managers reach Payouts.
Each change is a small POST that saves, then redirects back with a message.
"""
import functools
import logging
from datetime import timedelta
from urllib.parse import quote, urlencode

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date

from ..models.queue import QUEUES
from ..services import config, notes, roster_csv
from ..services.messaging import normalise_phone
from .brand import ints
from .portal import DEFAULT_FORMAT, compact, detect_platform

_logger = logging.getLogger(__name__)
STAFF, MANAGER, ADMIN = "ittify_kol.group_kol_staff", "ittify_kol.group_kol_manager", "base.group_system"
LIVE = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
NUMBERS = ("views", "reach", "impressions", "likes", "comments", "shares", "saves", "story_views")
# Where each "Needs you" line leads.
QUEUE_LINKS = {
    "briefs": "/app/campaigns?stage=draft", "with_client": "/app/campaigns?stage=proposed",
    "running": "/app/campaigns?stage=running", "to_report": "/app/campaigns?stage=insights", "review": "/app/review",
    "niches": "/app/creators?flag=niches", "prospects": "/app/creators?stage=prospect",
    "applications": "/app/creators?flag=applied", "no_creators": "/app/campaigns?stage=draft&kind=self",
    "pay_soon": "/app/payouts", "to_pay": "/app/payouts", "to_verify": "/app/tracking?verify=1", "on_hold": "/app/campaigns?stage=all&kind=held",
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
            return format_date(env, date, date_format=pattern or ("d MMM" if date.year == today.year else "d MMM y"))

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
        """Do one change. A refused change rolls back and shows its reason; nothing is half saved."""
        try:
            with request.env.cr.savepoint():
                message = func()
        except (UserError, ValueError) as exc:
            return self._go(url, error=str(exc.args[0] if exc.args else exc))
        return self._go(url, message=message if isinstance(message, str) else _("Saved."))

    def _campaign(self, campaign_id):
        campaign = request.env["kol.campaign"].browse(campaign_id).exists()
        return campaign._practice() if campaign.is_practice else campaign

    def _creator(self, partner_id):
        # With accounts the creator added themselves, which stay archived until someone has checked them.
        partner = request.env["res.partner"].browse(partner_id).exists().with_context(active_test=False)
        return partner if partner.is_kol else partner.browse()

    def _choices(self):
        env = request.env
        return {
            "platforms": env["kol.platform"].search([]), "languages": env["kol.language"].search([]),
            "niches": env["kol.niche"].search([]),
            "platform_names": dict(env["kol.account"]._fields["platform"].selection),
            "format_names": dict(env["kol.post"]._fields["content_format"].selection),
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
            else:
                row["url"] = f"/app/c/{request.env['kol.booking'].browse(row['id']).campaign_id.id}#sheet"
        data["peak"] = max([m["fees"] + m["margin"] for m in data["months"]] + [1])
        return self._render("ittify_kol.app_home", "home", _("Home"), {"d": data})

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
        errors = {post.booking_id.id: post.last_error for post in records} if model == "kol.post" else {}
        return self._render("ittify_kol.app_queue", "home", _(title), {
            "title": _(title), "key": key, "bookings": bookings, "errors": errors,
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
        counts = {state: count for state, count in Campaign._read_group(base, ["state"], ["__count"])}
        domain = list(base)
        if stage in STAGE_LABELS:
            domain.append(("state", "=", stage))
        elif stage != "all":
            stage = "open"
            domain.append(("state", "!=", "done"))
        tabs = [("open", _("Open"), sum(n for s, n in counts.items() if s != "done"))]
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
                    "payment_term_days": "60" if post.get("payment_term_days") == "60" else "30",
                    "platform_ids": [(6, 0, ints(form.getlist("platform")))],
                    "language_ids": [(6, 0, ints(form.getlist("language")))],
                    "niche_ids": [(6, 0, ints(form.getlist("niche")))],
                })
                campaign._rank_roster()
                return self._go(f"/app/creators?campaign={campaign.id}", message=_("Campaign created. Now pick creators for it."))
        clients = request.env["res.partner"].search([("is_company", "=", True), ("is_kol", "=", False)], limit=300)
        return self._render("ittify_kol.app_campaign_new", "campaigns", _("New campaign"), {
            "errors": errors, "form": post, "clients": clients, **self._choices(),
            "picked": {k: ints(form.getlist(k)) for k in ("platform", "language", "niche")}})

    @http.route("/app/c/<int:campaign_id>", type="http", auth="user")
    @guard()
    def campaign(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")
        order = {"cancelled": 2, "declined": 1}
        bookings = campaign.booking_ids.sorted(lambda b: (order.get(b.state, 0), -b.match_score, b.id))
        live = bookings.filtered(lambda b: b.state in LIVE)
        end = campaign.end_date
        steps = [
            (_("Start"), campaign.start_date, campaign.state not in ("draft", "proposed", "approved")),
            (_("Last day to post"), end, campaign.state in ("insights", "reporting", "done")),
            (_("Insights due"), end + timedelta(days=7) if end else False,
             bool(live) and all(b.state in ("insights_ok", "billed", "paid") for b in live)),
            (_("Report to client"), False, campaign.state in ("reporting", "done")),
            (_("Pay creators by"), end + timedelta(days=int(campaign.payment_term_days or 30)) if end else False,
             campaign.state == "done"),
        ]
        messages = request.env["mail.message"].sudo().search(
            ["|", "&", ("model", "=", "kol.campaign"), ("res_id", "=", campaign.id),
             "&", ("model", "=", "kol.booking"), ("res_id", "in", campaign.booking_ids.ids),
             ("message_type", "in", ("comment", "notification")), ("body", "!=", "")], order="id desc", limit=25)
        names = {b.id: b.partner_id.name for b in campaign.booking_ids}
        return self._render("ittify_kol.app_campaign", "campaigns", campaign.name, {
            "c": campaign, "bookings": bookings, "live": live, "steps": steps,
            "pitches": campaign.pitch_ids.filtered(lambda p: p.state != "withdrawn"), "b_markup": request.env["kol.booking"]._with_markup,
            "pitch_names": dict(request.env["kol.pitch"]._fields["state"].selection),
            "editable": campaign.state in ("draft", "proposed") and not campaign.is_self_serve,
            "history": [{"when": m.date, "who": names.get(m.res_id, "") if m.model == "kol.booking" else "", "body": m.body}
                        for m in messages],
            **self._choices()})

    @http.route("/app/c/<int:campaign_id>/do", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_do(self, campaign_id, action="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")
        back = f"/app/c/{campaign.id}"
        if action == "rank":
            campaign._require_state("draft", "proposed")
            campaign._rank_roster()
            return request.redirect(f"/app/creators?campaign={campaign.id}")
        if action in ("shortlist", "report"):
            url = (campaign.action_open_shortlist if action == "shortlist" else campaign.action_open_report)()["url"]
            return request.redirect(url)
        steps = {
            "propose": (campaign.action_propose, _("Marked as sent to the client. Share the shortlist link or the Excel file.")),
            "client_approved": (campaign.action_client_approved, _("Confirmed. Creators not approved were dropped.")),
            "start": (campaign.action_start, _("Campaign is live. Creators can add their post links.")),
            "end": (campaign.action_end, _("Posting closed. Every creator was asked for insights, due in 7 days.")),
            "reported": (campaign.action_mark_reported, _("Marked as reported.")),
            "reset_shortlist": (campaign.action_reset_shortlist_link, _("New shortlist link made. The old one no longer works.")),
            "reset_report": (campaign.action_reset_report_link, _("New report link made. The old one no longer works.")),
        }
        if action == "deal":
            return self._run(back + "#asked", lambda: _("On the deals board. Creators can ask for it now.") if campaign._toggle_deal() else _("Taken off the deals board."))
        if action.startswith("pick:") and action[5:].isdigit():
            return self._run(back + "#sheet", lambda: _("%s added to the sheet.", campaign._pick(request.env["kol.pitch"].browse(int(action[5:])).exists()).partner_id.name))
        if action == "remind":
            return self._run(back + "#sheet", lambda: campaign.action_remind_all()["params"]["message"])
        if action not in steps:
            return request.redirect(back)
        method, message = steps[action]

        def step():
            method()
            return message
        return self._run(back, step)

    def _save_sheet(self, campaign, post):
        """Fees, prices, deliverables and post counts typed on the campaign sheet."""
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
            if posts and posts.isdigit() and int(posts) != booking.posts_expected:
                values["posts_expected"] = int(posts)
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
            if not booking_id.isdigit():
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
            if action == "remind":
                return booking.action_remind()["params"]["message"]
            return _("Sheet saved.")
        return self._run(f"/app/c/{campaign.id}#sheet", save)

    @http.route("/app/c/<int:campaign_id>/post", type="http", auth="user", methods=["POST"])
    @guard()
    def campaign_post(self, campaign_id, booking_id="", url="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign:
            return request.redirect("/app/campaigns")

        def add():
            booking = campaign.booking_ids.filtered(lambda b: str(b.id) == booking_id and b.state in LIVE)
            platform = detect_platform(url.strip())
            if not booking:
                raise UserError(_("Choose the creator this post belongs to."))
            if not platform:
                raise UserError(_("That isn't a post link from Instagram, TikTok, YouTube, Facebook or XiaoHongShu."))
            if booking.post_ids.filtered(lambda p: p.url == url.strip()):
                raise UserError(_("This link is already on the campaign."))
            booking.env["kol.post"].create({"booking_id": booking.id, "platform": platform, "url": url.strip(),
                                            "content_format": DEFAULT_FORMAT[platform]})
            return _("Post added for %s.", booking.partner_id.name)
        return self._run(f"/app/c/{campaign.id}#posts", add)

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
                "avoid_brands": (post.get("avoid_brands") or "").strip(),
                "target_views": int(roster_csv.number(post.get("target_views"))),
                "platform_ids": [(6, 0, ints(form.getlist("platform")))],
                "language_ids": [(6, 0, ints(form.getlist("language")))],
                "niche_ids": [(6, 0, ints(form.getlist("niche")))],
            }
            if not campaign.is_self_serve:
                start = roster_csv.as_date(post.get("start_date"))
                end = roster_csv.as_date(post.get("end_date"))
                if start and end and end < start:
                    raise UserError(_("The end date is before the start date."))
                values.update(start_date=start, end_date=end, budget=roster_csv.number(post.get("budget")),
                              payment_term_days="60" if post.get("payment_term_days") == "60" else "30")
            campaign.write(values)
            return _("Brief saved.")
        return self._run(f"/app/c/{campaign.id}#{'share' if part == 'report' else 'brief'}", save)

    # ------------------------------------------------------------ creators

    @http.route("/app/creators", type="http", auth="user")
    @guard()
    def creators(self, campaign=None, q="", size="", stage="", sort="", flag="", max_rate="", **kw):
        args = request.httprequest.args
        filters = {"q": q.strip(), "size": size, "stage": stage, "sort": sort, "max_rate": roster_csv.number(max_rate),
                   "platforms": [p for p in args.getlist("platform") if p], "niches": ints(args.getlist("niche")),
                   "languages": ints(args.getlist("language"))}
        chosen = self._campaign(int(campaign)) if str(campaign or "").isdigit() else False
        if chosen and "filtered" not in args:
            # First look at a brief: its platforms and languages are firm requirements.
            filters["platforms"], filters["languages"] = chosen.platform_ids.mapped("code"), chosen.language_ids.ids
        if chosen and not chosen.match_cache and chosen.state in ("draft", "proposed"):
            chosen._rank_roster()
        Explore = request.env["kol.explore"]
        result = Explore.search_kols(filters, chosen.id if chosen else None, limit=200 if not flag else 600)
        rows = result["rows"]
        if flag:
            Partner = request.env["res.partner"]
            domains = {"niches": [("kol_niche_pending", "=", True)], "details": [("kol_details_received", "=", False)],
                       "errors": [("kol_account_ids.last_error", "!=", False)], "applied": [("kol_application", "=", "new")]}
            keep = set(Partner.search([("is_kol", "=", True)] + domains.get(flag, [])).ids)
            rows = [r for r in rows if r["id"] in keep]
        open_campaigns = request.env["kol.campaign"].search(
            [("state", "in", ("draft", "proposed")), ("is_self_serve", "=", False)], limit=50)
        return self._render("ittify_kol.app_creators", "creators", _("Creators"), {
            "rows": rows, "total": len(rows) if flag else result["total"], "f": filters, "flag": flag, "campaign": chosen,
            "open_campaigns": open_campaigns, "roster_total": request.env["res.partner"].search_count([("is_kol", "=", True)]),
            **self._choices()})

    @http.route("/app/creators/shortlist", type="http", auth="user", methods=["POST"])
    @guard()
    def creators_shortlist(self, campaign_id="", **post):
        ids = ints(request.httprequest.form.getlist("ids"))
        if not campaign_id.isdigit():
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
        if partner.kol_invite_url and partner.kol_portal_state != "active":
            text = _("Hi %(name)s, this is your personal link to set up your InstaKOL login: %(url)s",
                     name=partner.name.split(" ")[0], url=partner.kol_invite_url)
            phone = normalise_phone(partner.phone) if partner.phone else ""
            invite = {"url": partner.kol_invite_url, "whatsapp": f"https://wa.me/{phone}?text={quote(text)}" if phone else ""}
        ready = [
            (_("On the roster"), partner.kol_stage != "prospect"), (_("Email"), bool(partner.email)),
            (_("A social account"), bool(partner.kol_account_ids)),
            (_("Median views"), bool(partner.kol_best_median_views)),
            (_("A usual rate"), any(r.price for r in partner.kol_rate_ids)),
        ]
        proved = partner._kol_verified()
        return self._render("ittify_kol.app_creator", "creators", partner.name, {
            "stories": [a._story() for a in partner.kol_account_ids], "shown": shown, "k": partner, "d": request.env["kol.explore"].detail(partner.id), "invite": invite, "ready": ready + [(_("Verified account"), proved)],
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
        record = int(record) if record.isdigit() else 0

        def act():
            if action == "account_add":
                from ..models.roster import profile_from_link
                typed = (post.get("handle") or "").strip()
                found = profile_from_link(typed) if "/" in typed else None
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
            if action == "invite":
                partner.action_kol_invite_link()
                return _("Invite link ready. Send it by WhatsApp or copy it.")
            if action == "accept_niches":
                partner.action_kol_accept_niches()
                return _("Niches accepted.")
            if action == "dismiss_niches":
                partner.action_kol_dismiss_niches()
                return _("Suggestion dismissed.")
            if action == "decline":
                partner.action_kol_decline_application()
                return _("Declined. They can still sign in, but brands won't see them.")
            if action == "to_roster":
                partner.action_kol_to_roster()
                return _("%s is on the roster.", partner.name)
            if action == "track":
                for account in partner.kol_account_ids:
                    account.with_delay(priority=5, description=f"Track {account.display_name}")._track()
                return _("Reading the latest numbers. Refresh in a minute.")
            raise UserError(_("Unknown action."))
        return self._run(f"/app/k/{partner.id}", act)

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
            for field in NUMBERS:
                public = getattr(post, field) if field in ("views", "likes", "comments", "shares", "saves") else None
                value = getattr(current, field)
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
        paid = Booking.search([("state", "=", "paid"), ("campaign_id.is_own", "=", False)], order="paid_on desc, id desc", limit=100)
        runs = Run.search([("state", "!=", "cancelled")], limit=60)
        return self._render("ittify_kol.app_payouts", "payouts", _("Payouts"), {
            "due": due, "paid": paid, "runs": runs, "open_runs": len(runs.filtered(lambda r: r.state in ("ready", "approved"))), "show": show if show in ("paid", "runs") else "due",
            "due_total": sum(due.mapped("agreed_fee")), "soon": fields.Date.context_today(Booking) + timedelta(days=7), "run_states": dict(Run._fields["state"].selection)})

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
    def settings(self, checks=None, **kw):
        env = request.env
        keys = [
            ("Stripe", _("Brands pay online"), ("stripe_secret_key", "stripe_webhook_secret"), "STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET"),
            ("Claude", _("Reads briefs and screenshots, tags niches, explains matches"), ("anthropic_api_key",), "ANTHROPIC_API_KEY"),
            ("Instagram", _("Public Instagram numbers"), ("meta_access_token", "meta_ig_user_id"), "META_ACCESS_TOKEN, META_IG_USER_ID"),
            ("YouTube", _("Public YouTube numbers"), ("youtube_api_key",), "YOUTUBE_API_KEY"),
            ("TikHub", _("TikTok, XiaoHongShu and Instagram numbers, and finding new creators"), ("tikhub_api_key",), "TIKHUB_API_KEY"),
            ("TikTok sign-in", _("Creators prove their TikTok is theirs"), ("tiktok_client_key", "tiktok_client_secret"), "TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET"),
            ("Instagram sign-in", _("Creators prove their Instagram is theirs, and their reach comes in by itself"), ("instagram_app_id", "instagram_app_secret"), "INSTAGRAM_APP_ID, INSTAGRAM_APP_SECRET"),
            ("YouTube sign-in", _("Creators prove their channel is theirs"), ("google_client_id", "google_client_secret"), "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET"),
            ("Turnstile", _("Keeps bots off the sign-in and sign-up forms"), ("turnstile_site_key", "turnstile_secret_key"), "TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY"),
            ("WhatsApp", _("Reminders to creators"), ("whatsapp_token", "whatsapp_phone_number_id"), "WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID"),
        ]
        services = [{"name": n, "use": use, "on": all(config.get(env, k) for k in needed), "env": names}
                    for n, use, needed, names in keys]
        services.insert(1, {"name": "Brevo", "use": _("Email: offers, reminders, reports"),
                            "on": bool(env["ir.mail_server"].sudo()._brevo_key()), "env": "BREVO_API_KEY, EMAIL_FROM"})
        results = env["kol.setup"].sudo()._check_integrations() if checks else []
        team = env["res.users"].with_context(active_test=False).search([("groups_id", "in", env.ref(STAFF).id)])
        return self._render("ittify_kol.app_settings", "settings", _("Settings"), {
            "services": services, "results": results, "team": team,
            "invites": {u.id: u.partner_id._get_signup_url_for_action(url="/app")[u.partner_id.id]
                        for u in team if not u.login_date and u.partner_id.signup_type},
            "manager_group": MANAGER, "admin_group": ADMIN,
            "rules": {k: config.get(env, k) for k in ("default_markup", "min_budget", "offer_hours", "max_creators", "brand_track_limit")},
            "last_backup": env["ir.config_parameter"].sudo().get_param("ittify_kol.last_backup")})

    @http.route("/app/settings/do", type="http", auth="user", methods=["POST"])
    @guard(ADMIN)
    def settings_do(self, action="", **post):
        env = request.env

        def act():
            if action == "rules":
                for key, low, high in (("default_markup", 0, 500), ("min_budget", 0, 10 ** 7), ("offer_hours", 1, 336), ("max_creators", 1, 100), ("brand_track_limit", 10, 5000)):
                    value = roster_csv.number(post.get(key))
                    if not low <= value <= high:
                        raise UserError(_("%(key)s must be between %(low)s and %(high)s.", key=key.replace("_", " "), low=low, high=high))
                    env["ir.config_parameter"].sudo().set_param(f"ittify_kol.{key}", f"{value:g}" if value < 1e6 else str(int(value)))
                return _("Rules saved.")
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
