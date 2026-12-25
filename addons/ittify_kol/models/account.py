"""Email addresses that really belong to the person who typed them, password links, and the team's morning email."""
import os

from odoo import _, api, fields, models
from odoo.tools.misc import hash_sign, verify_hash_signed

from ..services import config
from .reference import TIMEZONE

CONFIRM_HOURS = 72


class ResUsersEmail(models.Model):
    _inherit = "res.users"

    kol_email_unsure = fields.Boolean("Email not confirmed", copy=False)
    kol_email_asked = fields.Datetime(copy=False)

    @api.model
    def _kol_mail_on(self):
        """Can we send email at all?"""
        return bool(self.env["ir.mail_server"].sudo()._brevo_key() or os.environ.get("SMTP_USER") or self.env["ir.mail_server"].sudo().search_count([]))

    def _kol_must_confirm(self):
        """Nothing goes out in someone's name, and no money comes in, before they've shown the address is theirs. Only asked once email
        is connected: before that there is no way to confirm."""
        self.ensure_one()
        return bool(self.sudo().kol_email_unsure and self._kol_mail_on())

    def _kol_ask_email(self):
        """Write to the address with a link that only its owner can open."""
        template = self.env.ref("ittify_kol.mail_template_confirm_email", raise_if_not_found=False)
        for user in self.sudo().filtered(lambda u: u.kol_email_unsure and u.partner_id.email):
            if template and user._kol_mail_on():
                template.with_context(link=f"/account/email?t={user._kol_email_token()}").send_mail(user.partner_id.id, force_send=False)
                user.kol_email_asked = fields.Datetime.now()

    def _kol_email_token(self):
        """Goes into emails only, so whoever comes with it reads that inbox."""
        self.ensure_one()
        return hash_sign(self.sudo().env, "kol-email", [self.id, self.login], expiration_hours=CONFIRM_HOURS)

    @api.model
    def _kol_ask_late(self):
        """People who signed up before email was connected get their link once it is (every start of the site)."""
        if self._kol_mail_on():
            self.sudo().search([("kol_email_unsure", "=", True), ("kol_email_asked", "=", False), ("share", "=", True)], limit=500)._kol_ask_email()

    @api.model
    def _kol_email_owner(self, token):
        """The login behind a link from _kol_ask_email(). Nobody when the link is wrong, old, or for an address that changed since."""
        try:
            user_id, login = verify_hash_signed(self.sudo().env, "kol-email", token or "") or (0, "")
        except (ValueError, TypeError):
            return self.sudo().browse()
        return self.sudo().search([("id", "=", user_id), ("login", "=", login)])

    def _kol_email_mine(self):
        for user in self.sudo().filtered("kol_email_unsure"):
            user.kol_email_unsure = False
            self.env["kol.security.event"].sudo()._note("sign_up", "Email confirmed", user.login)

    # ------------------------------------------------------------ a lost password

    @api.model
    def _kol_password_link(self, login):
        """Email a link to choose a new password, if there is such a login."""
        user = self.sudo().search([("login", "=", login)], limit=1)
        if user:
            user._action_reset_password()

    def _action_reset_password(self, signup_type="reset"):
        """Our own email, sent with the queue like every other one."""
        template = self.env.ref("ittify_kol.mail_template_new_password", raise_if_not_found=False)
        if signup_type != "reset" or not template or self.env.context.get("create_user") or self.env.context.get("install_mode"):
            return super()._action_reset_password(signup_type=signup_type)
        for user in self.sudo().filtered(lambda u: u.active and u.partner_id.email):
            partner = user.partner_id
            partner.signup_prepare(signup_type="reset")
            template.sudo().with_context(link=f"{partner._get_signup_url_for_action(url='/login')[partner.id]}&t={user._kol_email_token()}").send_mail(user.id, force_send=False)
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {"message": _("Password link sent."), "sticky": False}}

    # ------------------------------------------------------------ warnings about a login

    def _kol_warn(self, said, address=False):
        """Something changed on a login, or someone used it somewhere new: tell its owner."""
        template = self.env.ref("ittify_kol.mail_template_security", raise_if_not_found=False)
        for user in self.sudo().filtered(lambda u: u.partner_id.email):
            if template and user._kol_mail_on():
                template.with_context(said=said).send_mail(user.id, force_send=False, email_values={"email_to": address, "recipient_ids": []} if address else None)

    def _notify_security_setting_update(self, subject, content, mail_values=None, **kwargs):
        """Odoo's own warnings, in our words and look. Not for a first password: nothing changed for somebody who has just arrived."""
        if not self.env.context.get("kol_quiet"):
            self.sudo().filtered("login_date")._kol_warn(_("%s.", str(content or subject).rstrip(".")), kwargs.get("force_email") or False)

    def _alert_new_device(self):
        self.ensure_one()
        seen = self._prepare_new_device_notice_values()
        where = [w for w in (seen.get("browser") and str(seen["browser"]).capitalize(), seen.get("useros") and str(seen["useros"]).capitalize(), seen.get("location_address")) if w]
        self._kol_warn(_("Your account was opened on a device we haven't seen before: %s.", ", ".join(where)) if where else _("Your account was opened on a device we haven't seen before."))

    # ------------------------------------------------------------ the team's morning email

    @api.model
    def _cron_team_day(self):
        """On working days, tell everyone on the team what waits for them. Nothing waiting, no email."""
        today = fields.Date.context_today(self.with_context(tz=TIMEZONE))
        template = self.env.ref("ittify_kol.mail_template_team_day", raise_if_not_found=False)
        if today.weekday() > 4 or not template or not self._kol_mail_on() or config.get(self.env, "team_mail") == "0":
            return
        team = self.sudo().search([("groups_id", "in", self.env.ref("ittify_kol.group_kol_staff").id), ("share", "=", False)]).filtered(lambda u: u.login_date and "@" in (u.partner_id.email or ""))
        for user in team:
            needs = [n for n in self.env["kol.dashboard"].with_user(user).with_context(tz=TIMEZONE)._needs() if not n["waits"]]
            if needs:
                urgent = sum(n["count"] for n in needs if n["alert"])
                template.sudo().with_context(needs=needs[:12], headline=_("%s urgent", urgent) if urgent else _("%s things to look at", len(needs))).send_mail(user.partner_id.id, force_send=False)


class ResPartnerSeen(models.Model):
    _inherit = "res.partner"

    kol_brand_seen = fields.Boolean("Someone said hello", copy=False, help="Ticked once a person on the team has been in touch with a brand that signed up by itself.")
    kol_brand_note = fields.Text("About this brand", help="For the team only.")
    kol_tin = fields.Char("TIN", copy=False, help="Tax identification number. Finance needs it for an e-invoice.")
    kol_sst = fields.Char("SST number", copy=False)
