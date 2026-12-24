"""The brands of one company: /brand/company/brands. Their rules, what they spent, and who sees which. An agency lives here; a brand on its own only meets it when it adds a second one."""
from urllib.parse import quote

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services.roster_csv import ints
from .brand import _brand
from .company import Company


class Houses(Company):

    def _owner(self):
        """The company, for someone who sees all of it."""
        brand = _brand()
        return brand if brand and not request.env.user.sudo().kol_house_ids else None

    @staticmethod
    def _to(path, message="", error=""):
        return request.redirect(f"{path}?{'error' if error else 'message'}={quote(error or message)}")

    @http.route("/brand/company/brands", type="http", auth="user", methods=["POST"])
    def house_new(self, name="", **kw):
        brand = self._owner()
        if not brand:
            return request.redirect("/brand/company")
        request.env["kol.security.event"].sudo()._limit("brands", 60, 86400, f"brand{brand.id}")
        try:
            house = request.env["kol.house"]._named(brand, name)
            if not house:
                raise UserError(_("A brand needs a name."))
        except UserError as exc:
            return self._to("/brand/company", error=exc.args[0])
        return self._to(f"/brand/company/brands/{house.id}", _("%s is there. Its rules go into every brief you write for it.", house.name))

    @http.route("/brand/company/brands/<int:house_id>", type="http", auth="user", methods=["GET", "POST"])
    def house(self, house_id, do="save", **post):
        house = self._houses().filtered(lambda h: h.id == house_id)
        if not house:
            return request.redirect("/brand/company")
        owner, here = self._owner(), f"/brand/company/brands/{house.id}"
        if request.httprequest.method == "POST":
            if not owner:
                return request.redirect(here)
            if do == "away":
                house.active = False
                return self._to("/brand/company", _("%s is put away. Its campaigns and receipts stay. Type its name again to bring it back.", house.name))
            try:
                house._save(post, request.env["kol.touchy"].sudo().browse(ints(request.httprequest.form.getlist("touchy"))).exists().ids)
            except UserError as exc:
                return self._to(here, error=exc.args[0])
            return self._to(here, _("Saved. New briefs for %s start with this.", house.name))
        campaigns = house.campaign_ids.filtered(lambda c: not c.is_practice).sorted("id", reverse=True)
        return self._render("ittify_kol.brand_house", {
            "house": house, "owner": bool(owner), "campaigns": campaigns[:40], "sums": house._sums()[house], "stage": self._stage, "needs": {c.id: self._needs(c) for c in campaigns[:40]},
            "touchy": request.env["kol.touchy"].sudo().search([]), "people": self._people(_brand()).filtered(lambda u: house in u.kol_house_ids and u.active)})

    @http.route("/brand/company/people/<int:user_id>", type="http", auth="user", methods=["GET", "POST"])
    def person(self, user_id, sees="all", **post):
        """What one colleague sees: everything, or some brands."""
        brand = self._owner()
        user = self._people(brand).filtered(lambda u: u.id == user_id and u.active and u != request.env.user) if brand else None
        if not user:
            return request.redirect("/brand/company")
        houses = request.env["kol.house"]._of(brand)
        if request.httprequest.method == "POST":
            ticked = houses.filtered(lambda h: h.id in ints(request.httprequest.form.getlist("house"))) if sees == "some" else houses.browse()
            if sees == "some" and not ticked:
                return self._to(f"/brand/company/people/{user.id}", error=_("Tick at least one brand."))
            user.kol_house_ids = [(6, 0, ticked.ids)]
            request.env["kol.security.event"].sudo()._note("password", f"What they see changed by {request.env.user.login}: {', '.join(ticked.mapped('name')) or 'everything'}", user.login)
            return self._to("/brand/company", _("%(name)s sees %(what)s now.", name=user.name, what=", ".join(ticked.mapped("name")) or _("everything")))
        return self._render("ittify_kol.brand_person", {"person": user, "houses": houses})

    @http.route("/brand/c/<int:campaign_id>/report-choices", type="http", auth="user", methods=["POST"])
    def report_choices(self, campaign_id, note="", **post):
        """What the client of an agency, or a boss, reads in the report."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice:
            return request.redirect("/brand")
        campaign.write({"report_show_cost": bool(post.get("cost")), "report_note": note.strip()[:1500] or False})
        return self._to(f"/brand/c/{campaign.id}", _("Saved. The report shows it now."))
