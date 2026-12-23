"""Practice campaigns for staff: see the brand's page, the creator's page and the team's page, one step at a time."""
from odoo import _, http
from odoo.http import request

from ..services import config, makes
from ..services.roster_csv import number
from .app import StaffApp, guard
from .brand import BrandChannel


class Practice(StaffApp):

    def _practice(self, campaign_id):
        campaign = request.env["kol.campaign"].sudo().browse(campaign_id).exists()
        return campaign._practice() if campaign and campaign.is_practice else None

    @http.route("/app/practice", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def practice(self, product="", budget="", shape="once", **kw):
        if request.httprequest.method == "POST":
            low = float(config.get(request.env, "min_budget") or 0) or 1000.0
            campaign = request.env["kol.campaign"]._practice_start(
                (product.strip() or "Glow Serum 30ml")[:80], min(max(number(budget) or 6000, low), 200_000), shape if shape in makes.SHAPES else "once")
            return request.redirect(f"/brand/c/{campaign.id}")
        mine = request.env["kol.campaign"].sudo().with_context(active_test=False).search(
            [("is_practice", "=", True)], order="id desc", limit=10)
        return self._render("ittify_kol.app_practice", "home", _("Practice"), {"mine": mine, "shapes": BrandChannel._shape_cards(), "drawn": "launch"})

    @http.route("/app/practice/<int:campaign_id>/next", type="http", auth="user", methods=["POST"])
    @guard()
    def practice_next(self, campaign_id, **kw):
        campaign = self._practice(campaign_id)
        if not campaign:
            return request.redirect("/app/practice")
        return self._run(f"/brand/c/{campaign.id}", lambda: _("Done: %s.", campaign._practice_step() or _("nothing left to do")))

    @http.route("/app/practice/<int:campaign_id>/creator", type="http", auth="user")
    @guard()
    def practice_creator(self, campaign_id, **kw):
        """The page of whichever creator has something to do."""
        campaign = self._practice(campaign_id)
        if not campaign:
            return request.redirect("/app/practice")
        order = ("offered", "insights_due", "approved", "posted", "insights_ok", "billed", "paid")
        bookings = campaign.booking_ids.filtered(lambda b: b.state in order).sorted(lambda b: (order.index(b.state), -len(b._mine()), b.id))
        if not bookings:
            return self._go(f"/brand/c/{campaign.id}", error=_("Creators see nothing until the brand pays."))
        return request.redirect(f"/my/kol/booking/{bookings[0].id}")

    @http.route("/app/practice/<int:campaign_id>/end", type="http", auth="user", methods=["POST"])
    @guard()
    def practice_end(self, campaign_id, **kw):
        campaign = self._practice(campaign_id)
        if campaign:
            campaign.unlink()
        return self._go("/app/practice", message=_("Practice campaign deleted."))
