"""The administrator's security page: what is protecting the site, who is signed in with what, and the log."""
import os
import secrets

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services import turnstile, vault
from ..services.roster_csv import ints, number
from .app import ADMIN, STAFF, StaffApp, guard


class Security(StaffApp):

    @http.route("/app/security", type="http", auth="user")
    @guard(ADMIN)
    def security(self, show="", rows="", **kw):
        env = request.env
        log = env["kol.security.event"].sudo()
        team = env["res.users"].search([("groups_id", "in", env.ref(STAFF).id)])
        without = team.filtered(lambda u: not u.totp_enabled)
        behind = bool(os.environ.get("ORIGIN_SECRET"))
        checks = [
            (_("Two-step sign-in for the team"), not without,
             _("Everyone has it on") if not without else _("%s will be asked to set it up at their next sign-in", ", ".join(without.mapped("name")))),
            (_("Cloudflare in front"), behind, _("The site only answers Cloudflare") if behind else _("Waiting for the domain to be connected")),
            (_("Person check on sign-in and sign-up"), bool(turnstile.site_key(env)), _("Cloudflare Turnstile") if turnstile.site_key(env) else "TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY"),
            (_("IC numbers encrypted"), vault.ready(), _("Unreadable in the database and in backups") if vault.ready() else "DATA_KEY"),
            (_("Team address kept apart"), bool(os.environ.get("TEAM_HOST")), os.environ.get("TEAM_HOST") or _("Comes with the domain")),
            (_("Payments confirmed by Stripe's signature"), bool(os.environ.get("STRIPE_WEBHOOK_SECRET")), "" if os.environ.get("STRIPE_WEBHOOK_SECRET") else "STRIPE_WEBHOOK_SECRET"),
            (_("Nightly backup"), bool(env["ir.config_parameter"].sudo().get_param("ittify_kol.last_backup")),
             env["ir.config_parameter"].sudo().get_param("ittify_kol.last_backup") or _("The first one runs tonight")),
        ]
        domain, seen = [("alert", "=", True)] if show == "alerts" else [], min(max(int(number(rows)) or 15, 15), 1000)
        return self._render("ittify_kol.app_security", "security", _("Security"), {
            "checks": checks, "team": team, "events": log.search(domain, limit=seen), "show": show, "more": f"/app/security?show={'alerts' if show == 'alerts' else ''}&rows={seen + 100}#log" if log.search_count(domain) > seen else "", "blocks": log._open_blocks(),
            "kinds": dict(log._fields["kind"].selection)})

    @http.route("/app/security/do", type="http", auth="user", methods=["POST"])
    @guard(ADMIN)
    def security_do(self, action="", **post):
        env = request.env
        verb, _sep, target = action.partition(":")

        def act():
            if verb == "unblock":
                env["kol.security.event"].sudo()._unblock(target[:64])
                return _("Unblocked.")
            if verb == "two_step" and ints([target]):
                user = env["res.users"].browse(ints([target])).exists()
                if user == env.user:
                    raise UserError(_("You can't reset your own. Set ADMIN_RESET_TWO_STEP=1 in Railway if you lost your phone."))
                user._kol_two_step_off()
                return _("%s sets up two-step sign-in again next time. Their other sessions are closed.", user.name)
            if verb == "sign_out":
                env["res.users"].sudo().with_context(active_test=False).search([("id", "!=", env.uid)]).write({"kol_session_salt": secrets.token_hex(8)})
                env.registry.clear_cache()
                env["kol.security.event"].sudo()._note("two_step", "Signed everyone out", env.user.login, alert=True)
                return _("Everyone else is signed out.")
            raise UserError(_("Unknown action."))
        return self._run("/app/security", act)
