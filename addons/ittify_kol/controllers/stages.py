"""The campaign calendar at /brand/c/<id>/calendar, what a brand can still change after paying, and the drafts creators send.

The page works in two ways that end in the same check: dragged, when static/src/portal/calendar.js sends the whole drawing as one field, and typed,
when the browser has no script and sends every field by itself.
"""
import json
from datetime import timedelta
from urllib.parse import quote

from markupsafe import Markup

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date

from ..models.layout import between
from ..models.stages import SIZES
from ..services import config, dates, makes, stripe
from ..services.roster_csv import as_date, ints, number
from ..services.words import GAP
from .brand import BrandChannel, _brand, _logger
from .portal import compact

EXTRA_POSTS = "extra"


class BrandStages(BrandChannel):

    def _here(self, campaign, message="", error="", anchor=""):
        return request.redirect(f"/brand/c/{campaign.id}" + (f"?message={quote(message)}" if message else f"?error={quote(error)}" if error else "") + (f"#{anchor}" if anchor else ""))

    # ------------------------------------------------------------ the calendar

    @staticmethod
    def _for_one(campaign, used=()):
        """For a plan about one creator: (their first name, what they can make, what one of each costs the brand). Otherwise nobody, and everything there is."""
        only, offers = campaign._only_one(), campaign._kinds_of_one()
        kinds = {make: makes.MAKES[make] for make in dict.fromkeys([*offers, *used])} if offers else makes.MAKES  # their own, in the order of their page
        return only._first(), kinds, {make: campaign._one_costs(only, make, "", str(campaign.ad_days or ""), str(campaign.quiet_days or "")) for make in offers}

    def _calendar_page(self, campaign, state, errors=()):
        env, today = request.env, fields.Date.context_today(request.env.user)
        lead, brand = 0 if campaign.is_own else campaign._lead_days(), campaign.client_id.commercial_partner_id
        start = max(campaign.start_date or today, today + timedelta(days=lead))
        asked = (campaign.end_date or start) - (campaign.start_date or start)

        def shape(key):
            natural = timedelta(days=max((s[2] for row in makes.SHAPES[key][1] for s in row[3]), default=7))
            window = natural if natural.days < 2 else asked if campaign.designing else max(natural, asked)  # the dates of the brief, until a plan with one post is split up later
            return campaign._shape(key, start, start + window, links=campaign.group_ids.link_ids if campaign.is_own else None)
        only, kinds, costs = self._for_one(campaign, {s["make"] for s in state["stages"]})
        links = env["kol.brand.creator"].sudo().search([("brand_id", "=", brand.id)], order="name", limit=400) if not campaign.is_practice and not only else env["kol.brand.creator"].sudo().browse()
        people, wanted = [], set(campaign.platform_ids.mapped("code"))

        def part(liked):
            return next((make for make in liked if make in costs), None) or next(iter(costs), None) or makes.pick(liked, wanted)
        for link in links:
            account = link.account_ids.sorted("followers", reverse=True)[:1]
            people.append({"id": link.id, "name": link.name, "on": f"{dict(account._fields['platform'].selection).get(account.platform)} {compact(account.followers) if account.followers else ''}".strip() if account else ""})
        data = {
            "today": fields.Date.to_string(today), "lead": lead, "ship": campaign.delivery == "ship", "steps": [makes.MADE, makes.LOOK, makes.FIX], "own": campaign.is_own, "only": only, "costs": costs, "symbol": env.company.currency_id.symbol,
            "makes": {key: {"one": one, "many": many, "after": after, "most": most, "long": [[k, makes.LENGTHS[k]] for k in makes.LONG[key]]} for key, (one, many, _on, after, most) in kinds.items()}, "called": {key: makes.called(key) for key in kinds}, "sizes": SIZES, "typical": campaign._typical_here(),
            "most": config.get_int(env, "max_creators", 12), "posts": makes.MOST_POSTS, "minimum": float(config.get(env, "min_budget") or 0), "people": people, "state": state,
            "dirty": bool(errors), "parts": [[makes.called(make), make, 1, 1 if make == "story" else 5] for make in costs] or [[name, part(liked), qty if part(liked) == "story" else 1, length] for name, liked, qty, length in (
                (_("Teaser"), makes.STORY, 2, 4), (_("Launch"), makes.VIDEO, 1, 6), (_("Reviews"), makes.REVIEW, 1, 12), (_("Follow-up"), makes.FEED, 1, 5), (_("Last call"), makes.STORY, 1, 2))],
            "named": [[fields.Date.to_string(day), days, name] for day, days, name in dates.named(today, today + timedelta(days=400))],
            "shapes": {} if only else {key: {"name": makes.SHAPES[key][0], **shape(key)} for key in makes.SHAPES}}
        return self._render("ittify_kol.brand_calendar", {
            "campaign": campaign, "only": only, "errors": errors, "state": state, "people": people, "sizes": SIZES, "makes": [(k, v[0]) for k, v in kinds.items()], "lengths": list(makes.LENGTHS.items()), "shapes": [(k, v[0]) for k, v in makes.SHAPES.items()],
            "earliest": fields.Date.to_string(today + timedelta(days=lead)), "most": config.get_int(env, "max_creators", 12), "data": Markup(json.dumps(data).replace("<", "\\u003c"))})

    @http.route("/brand/c/<int:campaign_id>/calendar", type="http", auth="user", methods=["GET", "POST"])
    def brand_calendar(self, campaign_id, calendar="", do="save", **post):
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign.group_ids:
            return request.redirect(f"/brand/c/{campaign_id}" if campaign else "/brand")
        if campaign.state != "draft":
            return self._here(campaign, error=_("The offers are out, so the calendar can only change stage by stage. See below."), anchor="stages")
        if request.httprequest.method == "GET":
            return self._calendar_page(campaign, campaign._calendar())
        request.env["kol.security.event"].sudo()._limit("calendar changes", 120, 3600, f"plan{campaign.client_id.commercial_partner_id.id}")
        data = campaign._calendar_tidy(calendar or campaign._calendar_typed(request.httprequest.form))
        verb, _sep, target = do.partition(":")
        if verb in ("add", "row", "cut", "cutrow", "shape"):  # typed without a script: draw it again with the change in it. Nothing is saved yet
            return self._calendar_page(campaign, self._redraw(campaign, data, verb, target))
        clean, wrong = campaign._calendar_read(data)
        if wrong:
            return self._calendar_page(campaign, {**data, "budget": campaign.budget if data["budget"] is None else data["budget"]} if data["rows"] else campaign._calendar(), list(dict.fromkeys(wrong))[:6])
        try:
            campaign._calendar_save(clean)
            if campaign.is_own:
                campaign.designing = False
                campaign._match_own()
                return self._here(campaign, _("Calendar saved. Check the fees, then send it."))
            if verb == "later":
                return request.redirect(f"/brand?message={quote(_('Calendar saved. Open the campaign when you want to go on.'))}")
            fresh, campaign.designing = campaign.designing, False
            if fresh and not campaign.is_practice:
                campaign.action_brand_plan()
            else:
                campaign.with_context(kol_no_ai=True)._build_plan()
                campaign._reasons_soon()
        except UserError as exc:
            return self._here(campaign, error=exc.args[0])
        return self._here(campaign, "" if fresh else _("Calendar saved."))

    def _redraw(self, campaign, data, verb, target):
        rows, stages = data["rows"], data["stages"]
        fresh = f"n{fields.Datetime.now():%H%M%S}"
        today = fields.Date.context_today(request.env.user)
        if verb == "shape" and target in makes.SHAPES:
            start = max(campaign.start_date, today + timedelta(days=campaign._lead_days()))
            return {**data, **campaign._shape(target, start, start + timedelta(days=30), links=campaign.group_ids.link_ids if campaign.is_own else None)}
        if verb == "row" and len(rows) < makes.MOST_GROUPS:
            rows.append({"id": fresh, "name": _("New group"), "n": 3, "size": "any", "own": campaign.is_own, "who": []})
            target, verb = fresh, "add"
        if verb == "add" and len(stages) < makes.MOST_STAGES:
            last = max([as_date(s["to"]) or today for s in stages if s["row"] == target] or [today + timedelta(days=campaign._lead_days())])
            make = next(iter(self._for_one(campaign)[2]), "any")
            stages.append({"id": f"{fresh}s", "row": target, "name": _("New stage"), "make": make, "qty": 1, "from": fields.Date.to_string(last + timedelta(days=3)), "to": fields.Date.to_string(last + timedelta(days=7)),
                           "after": makes.MAKES[make][3], "send": 3, "draft": False, "words": ""})
        if verb == "cut":
            stages = [s for s in stages if s["id"] != target]
        if verb == "cutrow":
            rows, stages = [r for r in rows if r["id"] != target], [s for s in stages if s["row"] != target]
        return {**data, "rows": rows, "stages": stages}

    @http.route("/brand/c/<int:campaign_id>/later", type="http", auth="user", methods=["POST"])
    def brand_push_back(self, campaign_id, **kw):
        """The first dates have passed while the plan was waiting: everything moves along together."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft":
            return request.redirect("/brand")
        try:
            campaign._close_payment_page()
            count = campaign._push_back()
        except UserError as exc:
            return self._here(campaign, error=exc.args[0])
        return self._here(campaign, _("Everything moved by 1 day.") if count == 1 else _("Everything moved by %s days.", count))

    @http.route("/brand/c/<int:campaign_id>/go", type="http", auth="user", methods=["POST"])
    def brand_own_go(self, campaign_id, **kw):
        """Send a campaign with the company's own creators out to them."""
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign.is_own or campaign.state != "draft":
            return request.redirect("/brand")
        self._own_fees(campaign, kw)
        try:
            campaign._own_go()
        except UserError as exc:
            return self._here(campaign, error=exc.args[0])
        waiting = len(campaign.booking_ids.filtered(lambda b: b.state == "proposed").partner_id)
        return self._here(campaign, _("Sent. %s of them still need an invitation.", waiting) if waiting else _("Sent. Your creators have the offer now."))

    # ------------------------------------------------------------ after paying: other dates, one stage less

    @http.route("/brand/c/<int:campaign_id>/stage/<int:stage_id>", type="http", auth="user", methods=["POST"])
    def brand_stage(self, campaign_id, stage_id, action="", start="", **kw):
        campaign = self._campaign(campaign_id)
        stage = campaign.stage_ids.filtered(lambda s: s.id == stage_id and not s.removed_on) if campaign else None
        if not stage:
            return request.redirect("/brand")
        name = stage.name
        try:
            if action == "move":
                moved = stage._ask_move(as_date(start))
                return self._here(campaign, _("%s has moved.", name) if moved else _("Asked. %s moves once everyone who's booked says yes.", name), anchor="stages")
            if action == "remove":
                stage._take_out()
                return self._here(campaign, _("%s is taken out.", name) if campaign.is_own else _("%s is taken out. Its money is on its way back.", name), anchor="stages")
            if action == "drop":
                stage._drop_extra()
                return self._here(campaign, _("%s isn't added.", name), anchor="stages")
        except UserError as exc:
            return self._here(campaign, error=exc.args[0], anchor="stages")
        return self._here(campaign)

    # ------------------------------------------------------------ after paying: one stage more

    @http.route("/brand/c/<int:campaign_id>/add", type="http", auth="user", methods=["GET", "POST"])
    def brand_add(self, campaign_id, **post):
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign._may_add():
            return self._here(campaign, error=_("Nothing can be added to this campaign any more.")) if campaign else request.redirect("/brand")
        env, today, errors, form = request.env, fields.Date.context_today(request.env.user), [], request.httprequest.form
        groups = campaign.group_ids.filtered(lambda g: g.is_own or campaign.booking_ids.filtered(lambda b: b.group_id == g and b.state not in ("cancelled", "declined")))
        if request.httprequest.method == "POST":
            make = post.get("make") if post.get("make") in makes.MAKES else "any"
            begins, ends, draft = as_date(post.get("start_date")), as_date(post.get("end_date")), bool(post.get("draft"))
            soonest = today + timedelta(days=(0 if campaign.is_own else campaign._lead_days()) + makes.ahead(make, draft))
            group = groups.filtered(lambda g: str(g.id) == post.get("who"))
            newcomers = None
            name = " ".join((post.get("name") or "").split())[:40] or (makes.called(make) if campaign._only_one() else "")
            if not name:
                errors.append(_("Give the stage a name."))
            if not begins or not ends or ends < begins:
                errors.append(_("Choose a first and last post date."))
            elif begins < soonest:
                errors.append(_("It can start on %s at the earliest.", format_date(env, soonest, date_format="d MMM")))
            if not group:
                money = number(post.get("budget"))
                newcomers = {"group": {"name": _("New creators"), "wanted": between(post.get("wanted"), 1, config.get_int(env, "max_creators", 12), 3), "size": post.get("size") if post.get("size") in dict(SIZES) else "any"}, "budget": money}
                if campaign.is_own:
                    picked = env["kol.brand.creator"].sudo().search([("brand_id", "=", _brand().id), ("id", "in", ints(form.getlist("pick")))])
                    newcomers["group"].update(link_ids=[(6, 0, picked.ids)], size="any")
                    if not picked:
                        errors.append(_("Tick at least one creator."))
                elif money <= 0:
                    errors.append(_("Say how much you'd spend on the new creators."))
            if not errors:
                env["kol.security.event"].sudo()._limit("plan changes", 40, 86400, f"plan{campaign.client_id.commercial_partner_id.id}")
                try:
                    with env.cr.savepoint():
                        stage, out = campaign._add_stage({
                            "name": name, "make": make, "qty": between(post.get("qty"), 1, makes.MOST_POSTS, 1), "start_date": begins, "end_date": ends,
                            "after_days": between(post.get("after"), 1, makes.MAKES[make][4], makes.MAKES[make][3]), "send_days": 3, "draft": draft, "words": (post.get("words") or "").strip()[:600] or False,
                            "length": post.get("length") if post.get("length") in makes.LONG[make] else False}, group or None, newcomers)
                    if campaign.is_own:
                        return self._here(campaign, _("%s is added. Your creators have the offer now.", stage.name), anchor="stages")
                    said = _("%(stage)s is ready. Pay for it below and the %(offer)s.", stage=stage.name, offer=_("offer goes out") if campaign._only_one() else _("offers go out"))
                    return self._here(campaign, said + (" " + _("%s can't do this one, so they're left out.", self._called(campaign, out)) if out else ""), anchor=EXTRA_POSTS)
                except UserError as exc:
                    errors.append(exc.args[0])
        last, (only, kinds, costs) = campaign.end_date or today, self._for_one(campaign)
        return self._render("ittify_kol.brand_add", {
            "campaign": campaign, "only": only, "costs": costs, "errors": errors, "form": post, "groups": groups, "sizes": SIZES, "makes": [(k, v[0]) for k, v in kinds.items()], "lengths": list(makes.LENGTHS.items()), "today": today,
            "people": env["kol.brand.creator"].sudo().search([("brand_id", "=", _brand().id)], order="name", limit=300) if campaign.is_own else [],
            "first": fields.Date.to_string(max(last + timedelta(days=3), today + timedelta(days=campaign._lead_days()))), "until": fields.Date.to_string(max(last + timedelta(days=7), today + timedelta(days=campaign._lead_days() + 4))),
            "earliest": fields.Date.to_string(today + timedelta(days=0 if campaign.is_own else campaign._lead_days()))})

    @staticmethod
    def _called(campaign, partners):
        """What the brand calls these creators: by name once they said yes, by letter before."""
        names = []
        for partner in partners:
            mine = campaign.booking_ids.filtered(lambda b, p=partner: b.partner_id == p)
            names.append(partner.name if mine.filtered(lambda b: b.state in ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")) else f"Creator {campaign._brand_letter(mine[:1])}")
        return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""

    @http.route("/brand/c/<int:campaign_id>/pay-extra", type="http", auth="user", methods=["POST"])
    def brand_pay_extra(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice or campaign.is_own:
            return request.redirect("/brand")
        try:
            url = campaign._extra_checkout(request.env["ir.config_parameter"].sudo().get_param("web.base.url"))
            campaign.with_env(request.env)._press_pay()
        except UserError as exc:
            return self._here(campaign, error=exc.args[0], anchor=EXTRA_POSTS)
        except stripe.StripeError as exc:
            _logger.warning("No payment page for the new stages of campaign %s: %s", campaign_id, exc)
            return self._here(campaign, error=_("The payment page did not open, and nothing was charged. Try again in a few minutes."), anchor=EXTRA_POSTS)
        return request.redirect(url, local=False)

    # ------------------------------------------------------------ drafts

    @http.route("/brand/c/<int:campaign_id>/draft/<int:draft_id>", type="http", auth="user", methods=["POST"])
    def brand_draft(self, campaign_id, draft_id, answer="", said="", **kw):
        campaign = self._campaign(campaign_id)
        draft = campaign.booking_ids.draft_ids.filtered(lambda d: d.id == draft_id) if campaign else None
        if not draft:
            return request.redirect("/brand")
        try:
            draft._answer(answer == "yes", said)
        except UserError as exc:
            return self._here(campaign, error=exc.args[0], anchor="drafts")
        who = draft.partner_id.name
        took = " " + _("A phone number, email or price was taken out.") if GAP in (draft.said or "") and GAP not in (said or "") else ""
        return self._here(campaign, (_("%s can post it.", who) if answer == "yes" else _("%s has your change.", who)) + took, anchor="drafts")

    @http.route(["/brand/draft/<int:draft_id>/<int:n>", "/my/kol/draft/<int:draft_id>/<int:n>", "/app/draft/<int:draft_id>/<int:n>"], type="http", auth="user", sitemap=False)
    def draft_file(self, draft_id, n, **kw):
        """A picture or video of a draft, for the brand it was made for, the creator who made it, and the team."""
        env, user = request.env, request.env.user
        draft = env["kol.draft"].sudo().browse(draft_id).exists().with_context(active_test=False)
        brand = _brand()
        mine = draft and (user.has_group("ittify_kol.group_kol_staff") or (user.share and draft.partner_id == user.partner_id)
                          or (brand and draft.booking_id.state not in ("offered", "proposed") and draft.campaign_id.client_id.commercial_partner_id == brand and user._kol_sees(draft.campaign_id)))
        files = draft.file_ids.sorted("id") if mine else None
        if not files or not 0 <= n < len(files):
            raise request.not_found()
        show = draft._files()[n]["kind"] != "file"
        answer = env["ir.binary"].sudo()._get_stream_from(files[n], "raw").get_response(as_attachment=not show or bool(kw.get("download")))
        answer.headers["Cache-Control"] = "private, max-age=600"
        answer.headers["Content-Security-Policy"] = "default-src 'none'; media-src 'self'; img-src 'self'"
        return answer
