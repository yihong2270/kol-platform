"""Lists of creators: /brand/creators/lists for a company, /app/lists for the team, and /shortlist/list/<token> for whoever gets the link."""
from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services import makes
from ..services.roster_csv import ints
from .app import StaffApp, guard
from .brand import PLATFORM_NAMES, _brand
from .portal import compact
from .report import KolClientReport
from .workspace import Workspace


def shown(roster, public=False):
    """The people on a list the way every page draws them. `public`: by the name they go by, not what the company calls them."""
    return [{**row, "name": row["partner"].name if public else row["name"], "accounts": [{"code": a.platform, "platform": PLATFORM_NAMES.get(a.platform), "handle": a._shown(instead=""), "url": a.profile_url if (a.profile_url or "").startswith("http") else "", "verified": bool(a.verified_by),
                                  "followers": compact(a.followers) if a.followers else "", "views": compact(a.median_views) if a.median_views else "", "er": f"{a.engagement_rate:.1f}%" if a.engagement_rate else ""} for a in row["accounts"][:4]],
             "location": row["partner"].kol_location or "", "niches": row["partner"].kol_niche_ids.mapped("name")[:3], "languages": row["partner"].kol_language_ids.mapped("name")} for row in roster._rows()]


def share_url(roster):
    return f"{request.httprequest.url_root.rstrip('/')}/shortlist/list/{roster.sudo().token}" if roster.sudo().token else ""


class BrandLists(Workspace):

    def _list(self, roster_id):
        brand = _brand()
        return request.env["kol.roster"]._of(brand).filtered(lambda r: r.id == roster_id) if brand else None

    @http.route("/brand/creators/lists", type="http", auth="user", methods=["GET", "POST"])
    def lists(self, name="", **post):
        """Put the ticked creators on a list: a new name starts one."""
        brand, Roster = _brand(), request.env["kol.roster"]
        if not brand:
            return request.redirect("/brand")
        if request.httprequest.method == "GET":
            return self._render("ittify_kol.brand_lists", {"has_worked": bool(Roster._worked_with(brand, request.env.user)), "lists": [
                {"r": r, "n": len(people), "who": ", ".join(p.name for p in people[:4]), "link": bool(r.sudo().token)} for r, people in ((r, r._here()) for r in Roster._of(brand))]})
        form, Partner = request.httprequest.form, request.env["res.partner"].sudo()
        people = self._mine(ints(form.getlist("pick"))).partner_id | Partner.browse(ints(form.getlist("who"))).exists()
        campaign = self._campaign((ints([post.get("campaign")]) or [0])[0]) if post.get("campaign") else None
        if campaign:
            people |= campaign.booking_ids.filtered(lambda b: b.is_own or b._known() and b.state not in ("offered", "declined", "cancelled", "shortlisted")).partner_id
            name = name or campaign.name
        back = f"/brand/c/{campaign.id}" if campaign else "/brand/creators"
        if not people:
            return self._back(back, error=_("Tick at least one creator."))
        try:
            roster, fresh = Roster._put(brand, name, people)
        except UserError as exc:
            return self._back(back, error=exc.args[0])
        return self._back(f"/brand/creators/lists/{roster.id}", message=_("%s added.", fresh) if fresh else _("They were on it already."))

    @http.route("/brand/creators/lists/<int:roster_id>", type="http", auth="user", methods=["GET", "POST"])
    def one_list(self, roster_id, do="", name="", **post):
        roster = self._list(roster_id)
        if not roster:
            return request.redirect("/brand/creators/lists")
        here = f"/brand/creators/lists/{roster.id}"
        if request.httprequest.method == "POST":
            verb, _sep, target = do.partition(":")
            try:
                if verb == "name":
                    roster._rename(name)
                    return self._back(here, message=_("Saved."))
                if verb == "copy":
                    twin = roster._twin()
                    return self._back(f"/brand/creators/lists/{twin.id}", message=_("A copy to change as you like."))
                if verb == "share":
                    roster._share(True)
                    return self._back(here + "#share", message=_("The link is below. Whoever has it sees this list, without fees or contacts."))
                if verb == "unshare":
                    roster._share(False)
                    return self._back(here, message=_("The link doesn't work any more."))
                if verb == "off":
                    roster.partner_ids = [(3, i) for i in ints([target])]
                    return self._back(here, message=_("Taken off this list."))
                if verb == "delete":
                    roster.unlink()
                    return self._back("/brand/creators/lists", message=_("The list is deleted. The creators stay where they were."))
            except UserError as exc:
                return self._back(here, error=exc.args[0])
            return request.redirect(here)
        rows = shown(roster)
        return self._render("ittify_kol.brand_list", {"roster": roster, "rows": rows, "own": [r["link"].id for r in rows if r["own"]], "others": [r for r in rows if not r["own"]], "share": share_url(roster)})

    @http.route("/brand/creators/worked", type="http", auth="user")
    def worked(self, **kw):
        """Creators from InstaKOL who said yes to this company before."""
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        Roster, own = request.env["kol.roster"].sudo(), request.env["kol.roster"]._own(brand)
        people = Roster._worked_with(brand, request.env.user)
        jobs = request.env["kol.booking"].sudo().search([("partner_id", "in", people.ids), ("campaign_id.client_id.commercial_partner_id", "=", brand.id), ("is_own", "=", False), ("campaign_id.is_practice", "=", False),
                                                         ("state", "in", ("approved", "posted", "insights_due", "insights_ok", "billed", "paid"))], order="id desc")
        rows = []
        for partner in people:
            mine = jobs.filtered(lambda b, p=partner: b.partner_id == p and request.env.user._kol_sees(b.campaign_id))
            rows.append({"partner": partner, "name": partner.name, "accounts": partner.kol_account_ids.sorted("followers", reverse=True)[:3], "jobs": len(mine.campaign_id), "last": mine[:1].campaign_id, "views": sum(mine.post_ids.mapped("views")), "listed": partner in own})
        rows.sort(key=lambda r: (-r["jobs"], -r["views"]))
        return self._render("ittify_kol.brand_worked", {"rows": rows, "lists": Roster._of(brand)})


    @http.route("/brand/c/<int:campaign_id>/choose", type="http", auth="user", methods=["GET", "POST"])
    def choose(self, campaign_id, **post):
        """A brand that picks its creators itself: who is on the plan, and who else fits, by their numbers."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft" or campaign.is_own or campaign.ask_only or campaign.designing:
            return request.redirect(f"/brand/c/{campaign_id}" if campaign else "/brand")
        guard_, who = request.env["kol.security.event"].sudo(), campaign.client_id.commercial_partner_id.id
        back = f"/brand/c/{campaign.id}"
        if request.httprequest.method == "POST":
            guard_._limit("plan changes", 40, 86400, f"plan{who}")
            form = request.httprequest.form
            try:
                campaign._choose(campaign.booking_ids.filtered(lambda b: b.id in ints(form.getlist("on"))), set(form.getlist("add")))
            except UserError as exc:
                return self._back(back + "/choose", error=exc.args[0])
            campaign._reasons_soon()
            return self._back(back, message=_("This is your plan now."))
        guard_._limit("choosing", 60, 3600, f"choose{who}")
        Booking, labels = request.env["kol.booking"].sudo(), PLATFORM_NAMES
        worked, on, parts = request.env["kol.roster"]._worked_with(campaign.client_id.commercial_partner_id), self._creators(campaign), []
        for group in campaign.group_ids.filtered(lambda g: not g.is_own and g._open_stages()):
            others, counted = [], any(stage.make not in makes.SEEN for stage in group._open_stages())
            for option in campaign._others(group, everyone=bool(post.get("all"))):
                partner, accounts = request.env["res.partner"].sudo().browse(option[2]), Booking.env["kol.account"].browse([a.id for _s, a, _f, _k in option[3]])
                top = accounts.sorted("followers", reverse=True)[:1]
                others.append({"key": campaign._choice(group, option), "name": partner.name if partner in worked or campaign._known_already(partner) else "", "worked": partner in worked, "codes": [(a.platform, labels.get(a.platform)) for a in accounts], "place": partner.kol_location or "",
                               "tags": ", ".join(partner.kol_niche_ids.mapped("name")[:2] + partner.kol_language_ids.mapped("name")[:2]), "followers": compact(top.followers) if top.followers else "",
                               "views": compact(max(accounts.mapped("median_views"))) if counted and any(accounts.mapped("median_views")) else "", "er": f"{top.engagement_rate:.1f}%" if top.engagement_rate else "", "price": option[1], "verified": bool(accounts.filtered("verified_by")), "checked": bool(partner.kol_known_on)})
            parts.append({"g": group, "on": [c for c in on if c["group"] == group.id and c["state"] == "shortlisted"], "others": others})
        return self._render("ittify_kol.brand_choose", {"campaign": campaign, "parts": parts, "total": sum(c["price"] for part in parts for c in part["on"]), "n": sum(len(part["on"]) for part in parts), "everybody": bool(post.get("all")) or not campaign.niche_ids})


class TeamLists(StaffApp):

    def _roster(self, roster_id):
        return request.env["kol.roster"]._of().filtered(lambda r: r.id == roster_id)

    @http.route("/app/lists", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def team_lists(self, name="", **post):
        Roster = request.env["kol.roster"]
        if request.httprequest.method == "POST":
            people = request.env["res.partner"].browse(ints(request.httprequest.form.getlist("ids"))).exists()
            if not people:
                return self._go("/app/creators", error=_("Tick at least one creator."))
            made = {}

            def put():
                made["roster"], fresh = Roster._put(None, name, people)
                return _("%s added.", fresh) if fresh else _("They were on it already.")
            return self._run(lambda: f"/app/lists/{made['roster'].id}" if made else "/app/creators", put)
        lists = Roster._of()
        return self._render("ittify_kol.app_lists", "creators", _("Lists"), {"lists": [(r, len(r._here()), bool(r.sudo().token)) for r in lists]})

    @http.route("/app/lists/<int:roster_id>", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def team_list(self, roster_id, do="", name="", campaign_id="", **post):
        roster = self._roster(roster_id)
        if not roster:
            return request.redirect("/app/lists")
        here = [f"/app/lists/{roster.id}"]
        if request.httprequest.method == "POST":
            verb, _sep, target = do.partition(":")

            def act():
                if verb == "name":
                    roster._rename(name)
                    return _("Saved.")
                if verb == "copy":
                    here[0] = f"/app/lists/{roster._twin().id}"
                    return _("A copy to change as you like.")
                if verb in ("share", "unshare"):
                    if roster._share(verb == "share"):
                        roster._here()._page_ready()
                    return _("The link is below. It's for brands: whoever has it sees this list, and what a brand pays, never a fee or a contact.") if verb == "share" else _("The link doesn't work any more.")
                if verb == "off":
                    roster.partner_ids = [(3, i) for i in ints([target])]
                    return _("Taken off this list.")
                if verb == "delete":
                    roster.unlink()
                    here[0] = "/app/lists"
                    return _("The list is deleted. The creators stay where they were.")
                if verb == "campaign":
                    found = ints([campaign_id])
                    if not found:
                        raise UserError(_("Choose a campaign to add them to."))
                    here[0] = f"/app/c/{found[0]}#sheet"
                    return _("Added to the shortlist: %s.", request.env["kol.explore"].add_to_campaign(found[0], roster._here().ids)["added"])
                return _("Nothing changed.")
            return self._run(lambda: here[0], act)
        campaigns = request.env["kol.campaign"].search([("state", "in", ("draft", "proposed")), ("is_self_serve", "=", False)], limit=50)
        return self._render("ittify_kol.app_list", "creators", roster.name, {"roster": roster, "rows": shown(roster), "share": share_url(roster), "open_campaigns": campaigns})


class SharedList(KolClientReport):

    @http.route("/shortlist/list/<string:token>", type="http", auth="public", sitemap=False)
    def shared_list(self, token, **kw):
        """A list for somebody without a login: names, accounts and public numbers. No fee, no contact, no note."""
        self._slow()
        roster = request.env["kol.roster"].sudo().search([("token", "=", token)], limit=1) if len(token) >= 20 else None
        if not roster:
            self._lost()
        pages = roster._pages()
        rows = [{**row, "page": f"/shortlist/list/{token}/{pages[row['partner']]}" if row["partner"] in pages else ""} for row in shown(roster, public=True)]
        return request.render("ittify_kol.shared_list", {"roster": roster, "company": request.env.company.sudo(), "rows": rows, "by": roster.company_id.name or request.env.company.sudo().name},
                              headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=120"})
