"""The deals board in the creator portal."""
from urllib.parse import quote

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services.roster_csv import amount, ints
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

    @http.route("/my/kol/deals", type="http", auth="user")
    def deals(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        request.env["kol.security.event"].sudo()._limit("deals", 120, 3600, f"user{request.env.uid}")
        found = []
        for campaign, good in request.env["kol.campaign"].sudo()._deals_for(partner)[:60]:
            parts = campaign._deal_parts(partner)
            plain = len(parts) == 1 and parts[0]["group"]._simple() and parts[0]["stages"].qty == 1
            found.append({"c": campaign, "good": good, "asked": campaign._wishes(partner), "price": parts[0]["price"] if parts else campaign._terms(partner)[1],
                          "work": [p["stages"]._all_say() for p in parts] if not plain else []})
        asked = request.env["kol.pitch"].sudo().search([("partner_id", "=", partner.id)], limit=30)
        return self._kol_render("ittify_kol.portal_deals", "deals", {
            "partner": partner, "deals": found, "asked": asked,
            "pitch_states": dict(asked._fields["state"]._description_selection(request.env))})

    @http.route("/my/kol/deals/<int:campaign_id>", type="http", auth="user", methods=["GET", "POST"])
    def deal(self, campaign_id, price="", note="", group="", **kw):
        partner, campaign = self._deal(campaign_id)
        if not partner:
            return request.redirect("/my")
        if not campaign:
            return request.redirect("/my/kol/deals?error=" + quote(_("This deal is no longer open.")))
        if request.httprequest.method == "POST":
            request.env["kol.security.event"].sudo()._limit("asks", 30, 86400, f"user{request.env.uid}")
            try:
                campaign._pitch(partner, amount(price), note, next(iter(ints([group])), 0))
            except UserError as exc:
                return request.redirect(f"/my/kol/deals/{campaign_id}?error=" + quote(exc.args[0]))
            return request.redirect("/my/kol/deals?message=" + quote(_("Sent. If they pick you, you get the offer here and by email.")))
        parts = campaign._deal_parts(partner)
        return self._kol_render("ittify_kol.portal_deal", "deals", {
            "partner": partner, "campaign": campaign, "wished": campaign._wishes(partner), "questions": campaign._questions_for(partner), "parts": parts, "price": parts[0]["price"] if parts else campaign._terms(partner)[1], "symbol": request.env.company.currency_id.symbol,
            "staged": bool(parts) and not (len(parts) == 1 and parts[0]["group"]._simple() and parts[0]["stages"].qty == 1),
            "account": campaign._main_account(partner), "platforms": dict(request.env["kol.account"]._fields["platform"]._description_selection(request.env))})

    @http.route("/my/kol/deals/do", type="http", auth="user", methods=["POST"])
    def deals_do(self, action="", **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        verb, _sep, target = action.partition(":")
        if verb == "withdraw":
            pitch = request.env["kol.pitch"].sudo().search([("id", "in", ints([target])), ("partner_id", "=", partner.id), ("state", "=", "new")])
            pitch.state = "withdrawn"
            return request.redirect("/my/kol/deals?message=" + quote(_("Withdrawn.") if pitch else _("Nothing changed.")))
        if verb == "mail":
            partner.kol_deal_mail = not partner.kol_deal_mail
            return request.redirect("/my/kol/deals?message=" + quote(_("We'll email you when a deal fits you.") if partner.kol_deal_mail else _("No more deal emails.")))
        return request.redirect("/my/kol/deals")
