"""The deals board in the creator portal."""
from urllib.parse import quote

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services.roster_csv import number
from .portal import KolPortal


class KolDeals(KolPortal):

    def _deal(self, campaign_id):
        """(creator, campaign) when this creator may see it, else (creator, None)."""
        partner = self._kol_partner()
        if not partner:
            return None, None
        partner = partner.sudo()
        campaign = request.env["kol.campaign"].sudo().browse(campaign_id).exists()
        allowed = campaign and campaign in [c for c, _good in campaign._deals_for(partner)]
        return partner, campaign if allowed else None

    def _my_price(self, partner, campaign):
        """What this creator would get at their usual price, on the platform the campaign would use."""
        rate = campaign._rate_for(partner)
        return rate.price if rate else 0.0

    @http.route("/my/kol/deals", type="http", auth="user")
    def deals(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        request.env["kol.security.event"].sudo()._limit("deals", 120, 3600, f"user{request.env.uid}")
        found = request.env["kol.campaign"].sudo()._deals_for(partner)[:60]
        asked = request.env["kol.pitch"].sudo().search([("partner_id", "=", partner.id)], limit=30)
        return self._kol_render("ittify_kol.portal_deals", "deals", {
            "partner": partner, "deals": [{"c": c, "good": good, "price": self._my_price(partner, c)} for c, good in found], "asked": asked,
            "pitch_states": dict(asked._fields["state"]._description_selection(request.env))})

    @http.route("/my/kol/deals/<int:campaign_id>", type="http", auth="user", methods=["GET", "POST"])
    def deal(self, campaign_id, price="", note="", **kw):
        partner, campaign = self._deal(campaign_id)
        if not partner:
            return request.redirect("/my")
        if not campaign:
            return request.redirect("/my/kol/deals?error=" + quote(_("This deal is no longer open.")))
        if request.httprequest.method == "POST":
            request.env["kol.security.event"].sudo()._limit("asks", 30, 86400, f"user{request.env.uid}")
            try:
                campaign._pitch(partner, number(price), note)
            except UserError as exc:
                return request.redirect(f"/my/kol/deals/{campaign_id}?error=" + quote(exc.args[0]))
            return request.redirect("/my/kol/deals?message=" + quote(_("Sent. If they pick you, you get the offer here and by email.")))
        return self._kol_render("ittify_kol.portal_deal", "deals", {
            "partner": partner, "campaign": campaign, "price": self._my_price(partner, campaign), "symbol": request.env.company.currency_id.symbol,
            "account": campaign._main_account(partner), "platforms": dict(request.env["kol.account"]._fields["platform"]._description_selection(request.env))})

    @http.route("/my/kol/deals/do", type="http", auth="user", methods=["POST"])
    def deals_do(self, action="", **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        verb, _sep, target = action.partition(":")
        if verb == "withdraw" and target.isdigit():
            pitch = request.env["kol.pitch"].sudo().search([("id", "=", int(target)), ("partner_id", "=", partner.id), ("state", "=", "new")])
            pitch.state = "withdrawn"
            return request.redirect("/my/kol/deals?message=" + quote(_("Withdrawn.") if pitch else _("Nothing changed.")))
        if verb == "mail":
            partner.kol_deal_mail = not partner.kol_deal_mail
            return request.redirect("/my/kol/deals?message=" + quote(_("We'll email you when a deal fits you.") if partner.kol_deal_mail else _("No more deal emails.")))
        return request.redirect("/my/kol/deals")
