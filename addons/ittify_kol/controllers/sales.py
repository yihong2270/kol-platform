"""/brand/c/<id>/sales: the codes a brand gives its creators, what was sold with them, and paying the commission. What stands behind it is in models/sales.py."""
import logging
from urllib.parse import quote

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services import stripe
from ..services.roster_csv import number, unread
from .brand import BrandChannel

_logger = logging.getLogger(__name__)


class BrandSales(BrandChannel):

    @staticmethod
    def _sales(campaign):
        """What the campaign's page shows about it, or None. The brand reads what it pays, never what a creator gets of it."""
        rows = campaign._picks()
        if not rows or not (campaign._may_sell() or any(r["sold"] for r in rows)):
            return None
        fresh, owed = campaign._suggest_codes(), {r["b"]: r["price"] for r in campaign.sudo()._commission()}
        over = bool(campaign._sales_until()) and campaign._sales_until() < fields.Date.context_today(campaign)
        return {"rows": [{"id": r["b"].id, "name": r["name"], "code": r["code"] or fresh.get(r["b"].id, ""), "new": not r["code"], "sold": r["sold"], "paid": r["b"].sold_paid, "owed": owed.get(r["b"].id, 0)} for r in rows],
                "missing": len(fresh), "total": sum(r["sold"] for r in rows), "owed": round(sum(owed.values()), 2), "until": campaign._sales_until(), "over": over, "open": campaign._may_sell(),
                "due": campaign._may_sell() and over and not campaign.sales_none and (bool(owed) or not any(r["sold"] for r in rows))}

    @http.route("/brand/c/<int:campaign_id>/sales", type="http", auth="user", methods=["POST"])
    def brand_sales(self, campaign_id, action="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign._may_sell():
            return request.redirect("/brand")
        here, env = f"/brand/c/{campaign.id}", request.env

        def typed(name):
            return {int(key.split("_")[1]): value for key, value in post.items() if key.startswith(f"{name}_") and key.split("_")[1].isdecimal()}
        try:
            if action == "codes":
                told = campaign._save_codes(typed("code"))
                return request.redirect(f"{here}?message=" + quote(_("Saved. 1 creator has a code now.") if told == 1 else _("Saved. %s creators have their code now.", told) if told else _("Nothing changed.")) + "#sales")
            if action in ("sold", "pay"):
                if unread(post, "sold_"):
                    raise UserError(_('"%s" doesn\'t work here. Type a number, like 1,200.', unread(post, "sold_")))
                campaign._save_sales({key: number(value) for key, value in typed("sold").items()})
                if action == "sold":
                    return request.redirect(f"{here}?message=" + quote(_("Saved. Your creators see it too.")) + "#sales")
                env["kol.security.event"].sudo()._limit("payments", 20, 3600, f"pay{campaign.id}")
                return request.redirect(campaign._sales_checkout(env["ir.config_parameter"].sudo().get_param("web.base.url")), local=False)
            if action == "none":
                campaign.sudo().sales_none = True
                return request.redirect(f"{here}?message=" + quote(_("Noted: nothing to settle.")) + "#sales")
        except UserError as exc:
            return request.redirect(f"{here}?error=" + quote(exc.args[0]) + "#sales")
        except stripe.StripeError as exc:
            _logger.warning("No payment page for the commission of campaign %s: %s", campaign_id, exc)
            return request.redirect(f"{here}?error=" + quote(_("The payment page did not open, and nothing was charged. Try again in a few minutes.")) + "#sales")
        return request.redirect(here)
