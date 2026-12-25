"""Getting back in after a lost password, and showing that an email address is really yours.

Neither page ever tells a stranger whether an account exists.
"""
from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.auth_signup.controllers.main import AuthSignupHome

from ..models.guard import address
from ..services import turnstile
from .brand import EMAIL
from .home import home_for


class Reset(AuthSignupHome):

    def _prepare_signup_values(self, qcontext):
        if qcontext.get("password") != qcontext.get("confirm_password"):
            raise UserError(_("The two passwords aren't the same. Type them again."))
        values = super()._prepare_signup_values(qcontext)
        if request.httprequest.path.endswith("/reset_password"):
            values.pop("lang", None)  # who has a login keeps the language they chose, whatever this phone speaks
        return values

    def _too_old(self):
        """A link to choose a password that was used already, or is too old: a page that helps, not an empty form."""
        return request.render("ittify_kol.door_forgot", {
            "kind": "none", "login": "", "error": "", "done": False, "old": True, "mail": request.env["res.users"]._kol_mail_on(), "turnstile": turnstile.site_key(request.env) if request.env["res.users"]._kol_mail_on() else ""},
            headers={"Cache-Control": "no-store"})

    @http.route()
    def web_auth_signup(self, *args, **kw):
        request.env["kol.security.event"].sudo()._limit("new password", 20, 900)
        return self._too_old() if self.get_auth_signup_qcontext().get("invalid_token") else super().web_auth_signup(*args, **kw)

    @http.route()
    def web_auth_reset_password(self, *args, **kw):
        env, log = request.env, request.env["kol.security.event"].sudo()
        if kw.get("token"):
            log._limit("new password", 20, 900)
            if self.get_auth_signup_qcontext().get("invalid_token"):
                return self._too_old()
            answer = super().web_auth_reset_password(*args, **kw)
            if request.httprequest.method == "POST" and answer.status_code in (302, 303):  # it worked. A link that came by email shows whose inbox it is
                env["res.users"]._kol_email_owner(kw.get("t"))._kol_email_mine()
            return answer
        login, error, done = (kw.get("login") or "").strip().lower()[:120], "", False
        mail = env["res.users"]._kol_mail_on()
        if request.httprequest.method == "POST" and mail:
            log._limit("password link", 8, 900)
            if not turnstile.passed(env, kw, address()):
                error = _("Tick the box to show you're a person, then try again.")
            elif not EMAIL.match(login):
                error = _("Type the email you signed up with.")
            else:
                done = True
                if log._hit("resetname", login, 3, 3600):  # a job does it, so the page takes the same time whether or not there is an account
                    env["res.users"].sudo().with_delay(priority=1, description="Password link")._kol_password_link(login)
        return request.render("ittify_kol.door_forgot", {
            "kind": "none", "login": login, "error": error, "done": done, "mail": mail, "turnstile": turnstile.site_key(env) if mail and not done else ""},
            headers={"Cache-Control": "no-store"})

    @http.route("/account/email", type="http", auth="public", methods=["GET", "POST"], sitemap=False)
    def confirm_email(self, t="", email="", **kw):
        """The link in the confirmation email opens this; a button confirms, because mail scanners open links by themselves."""
        env, log = request.env, request.env["kol.security.event"].sudo()
        me = env["res.users"].sudo().browse(request.session.uid or 0).exists()
        values = {"kind": me._kol_door() if me else "none", "home": home_for(me.id) if me else "/login", "token": t, "me": me, "error": "", "state": "ask"}
        log._limit("confirm email", 20, 900)
        if t:
            user = env["res.users"]._kol_email_owner(t)
            values["who"] = user.login
            if not user:
                values["state"] = "old"
            elif request.httprequest.method == "POST":
                user._kol_email_mine()
                values["state"] = "done"
            elif not user.kol_email_unsure:
                values["state"] = "done"
        elif not me or not me._kol_must_confirm():
            return request.redirect(values["home"])
        else:
            values["state"], values["who"] = "wait", me.login
            if request.httprequest.method == "POST":
                email = email.strip().lower()[:120] or me.login
                if not log._hit("askmail", me.id, 5, 3600):
                    values["error"] = _("That's enough emails for now. Look in your spam folder, or try again in an hour.")
                elif not EMAIL.match(email):
                    values["error"] = _("That email doesn't look right.")
                elif email != me.login and env["res.users"].sudo().with_context(active_test=False).search_count([("login", "=", email)]):
                    values["error"] = _("%s already has an account.", email)
                else:
                    if email != me.login:  # a typo at sign-up: nobody has shown the old address is theirs, so it can still change
                        log._note("sign_up", f"Email changed from {me.login}", email)
                        me.with_context(kol_quiet=True).write({"login": email})
                        me.partner_id.email = email
                        env.flush_all()
                        request.session.session_token = me.with_user(me)._compute_session_token(request.session.sid)
                    me._kol_ask_email()
                    values.update(who=email, state="sent")
        return request.render("ittify_kol.door_email", values, headers={"Cache-Control": "no-store"})
