"""Creators prove an account is theirs (sign in with the platform, or a code in their bio) and answer a company's invitation."""
import hmac
import secrets
from urllib.parse import quote, urlencode

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.guard import address
from ..services import connect, notes, turnstile
from .brand import EMAIL, PLATFORM_NAMES
from .join import in_language
from .portal import KolPortal

ACCOUNTS = "/my/kol/me#accounts"


class CreatorProof(KolPortal):

    def _to(self, message="", error="", url=ACCOUNTS):
        path, _h, anchor = url.partition("#")
        return request.redirect(f"{path}?{'error' if error else 'message'}={quote(error or message)}#{anchor}")

    def _connect_back(self, platform):
        return (request.env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/") + f"/my/kol/connect/{platform}/back"

    @http.route("/my/kol/connect/<string:platform>", type="http", auth="user", sitemap=False)
    def connect_start(self, platform, **kw):
        if not self._kol_partner() or platform not in connect.ready(request.env):
            return request.redirect(ACCOUNTS)
        request.env["kol.security.event"].sudo()._limit("connecting accounts", 20, 3600, f"user{request.env.uid}")
        state = secrets.token_urlsafe(24)
        request.session["kol_connect"] = {"platform": platform, "state": state}
        return request.redirect(connect.start_url(request.env, platform, self._connect_back(platform), state), local=False)

    @http.route("/my/kol/connect/<string:platform>/back", type="http", auth="user", sitemap=False)
    def connect_back(self, platform, code="", state="", **kw):
        partner = self._kol_partner()
        waiting = request.session.pop("kol_connect", None) or {}
        if not partner or platform not in connect.ready(request.env):
            return request.redirect("/my")
        if not code or waiting.get("platform") != platform or not hmac.compare_digest(waiting.get("state") or "-", state or ""):
            return self._to(error=_("%s wasn't connected. Try again when you're ready.", PLATFORM_NAMES[platform]))
        try:
            shared, linked, wrong = connect.finish(request.env, platform, code[:2000], self._connect_back(platform)), [], ""
        except connect.ConnectError as exc:
            return self._to(error=str(exc.args[0]))
        for me in shared:
            try:
                with request.env.cr.savepoint():
                    linked.append(request.env["kol.account"].sudo()._linked(partner.sudo(), platform, me))
            except UserError as exc:
                wrong = str(exc.args[0])
        if not linked:
            return self._to(error=wrong)
        names = ", ".join(account._shown("@") for account in linked)
        unpriced = any(more["key"] == f"usual_{platform}" for more in self._more_prices(partner.sudo()))
        return self._to(message=_("Connected and verified: %s. Now add your price.", names) if unpriced else _("Connected and verified: %s.", names))

    @http.route("/my/kol/verify", type="http", auth="user", methods=["POST"])
    def verify(self, action="", **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        verb, _sep, target = action.partition(":")
        account = partner.sudo().with_context(active_test=False).kol_account_ids.filtered(lambda a: str(a.id) == target)
        if not account:
            return request.redirect(ACCOUNTS)
        if verb == "off":
            account._unlink_login()
            return self._to(message=_("Disconnected. We no longer read @%s with your sign-in.", account.handle.lstrip("@")))
        request.env["kol.security.event"].sudo()._limit("bio checks", 12, 3600, f"user{request.env.uid}")
        try:
            found = account._check_bio()
        except UserError as exc:
            return self._to(error=exc.args[0])
        if not found:
            return self._to(error=_("The code isn't in @%s's bio yet. Save your profile, wait a minute and check again.", account.handle.lstrip("@")))
        return self._to(message=_("@%s is verified. You can take the code out of your bio.", account.handle.lstrip("@")))


class Invitation(http.Controller):

    @http.route("/join/<string:token>", type="http", auth="public", methods=["GET", "POST"], sitemap=False)
    def invited(self, token, lang=None, action="", **post):
        env = request.env
        log = env["kol.security.event"].sudo()
        log._limit("invitations opened", 60, 3600)
        active, lang = in_language(lang)
        env = request.env
        link = env["kol.brand.creator"].sudo().search([("token", "=", token)], limit=1) if len(token) >= 20 else None
        if not link and env["res.partner"].sudo()._reach_person(token):  # somebody we wrote to: the form of /join, with what we know filled in
            return request.redirect(f"/join?for={quote(token)}" + (f"&lang={lang}" if request.httprequest.args.get("lang") else ""))
        values = {"page_class": "is-join", "languages": active.items(), "current_lang": lang, "token": token, "errors": [], "form": post, "link": link,
                  "names": PLATFORM_NAMES, "turnstile": "", "way": "gone", "symbol": env.company.currency_id.symbol}
        if not link:
            log._hit("badlink", address(), 10, 3600)
            return request.render("ittify_kol.invited", values, status=404)
        user, partner = env.user, link.partner_id
        accounts = link.with_context(active_test=False).account_ids
        campaign = env["kol.booking"].sudo().search([("partner_id", "=", partner.id), ("state", "=", "proposed"), ("is_own", "=", True), ("campaign_id.state", "in", ("approved", "running")),
                                                     ("campaign_id.client_id.commercial_partner_id", "=", link.brand_id.id)], limit=1).campaign_id
        values.update(company_name=link.brand_id.name, accounts=accounts, campaign=campaign)
        signed_in = not user._is_public()
        if signed_in:
            values["way"] = "accept" if user.partner_id.sudo().is_kol and user.share else "other"
        else:
            values["way"] = "new" if partner._kol_claimable() else "sign_in"
        if request.httprequest.method == "POST":
            if values["way"] == "accept":
                try:
                    with env.cr.savepoint():
                        link._accept(user.partner_id.sudo())
                    return request.redirect("/my/kol?message=" + quote(_("You're connected with %s.", values["company_name"])))
                except UserError as exc:
                    values["errors"] = [exc.args[0]]
            elif values["way"] == "sign_in" and action == "send" and partner.email and not partner.user_ids.filtered("login_date"):
                log._limit("sign-in links", 3, 86400, f"kol{partner.id}")
                partner.with_user(env.ref("base.user_root")).action_kol_invite_link()
                partner.user_ids[:1].sudo().action_reset_password()
                values["sent"] = True
            elif values["way"] == "new":
                values["errors"] = self._sign_up(link, partner, post, lang)
                if not values["errors"]:
                    return request.redirect("/my/kol?message=" + quote(_("Welcome. You're connected with %s.", values["company_name"])))
        values["turnstile"] = turnstile.site_key(env) if values["way"] == "new" else ""
        values["login_url"] = "/creator/login?" + urlencode({"redirect": f"/creator/invite/{token}"})
        values["has_login"] = bool(partner.user_ids)
        return request.render("ittify_kol.invited", values)

    @http.route("/creator/invite/<string:token>", type="http", auth="user", sitemap=False)
    def invited_after_login(self, token, **kw):
        return request.redirect(f"/join/{quote(token, safe='')}")

    def _sign_up(self, link, partner, post, lang):
        """Give the person on the company's list a login. Returns what is wrong, or nothing."""
        env = request.env
        log = env["kol.security.event"].sudo()
        log._limit("sign-up", 15, 3600)
        if post.get("website"):
            return [_("Try again.")]
        errors = []
        name, email = (post.get("name") or "").strip()[:80], (post.get("email") or "").strip().lower()[:120]
        if not name:
            errors.append(_("Tell us your name."))
        if not EMAIL.match(email):
            errors.append(_("Enter a valid email."))
        if len([c for c in post.get("phone") or "" if c.isdecimal()]) < 8:
            errors.append(_("Enter your WhatsApp number."))
        weak = env["res.users"]._kol_password_problem(post.get("password"), email)
        if weak:
            errors.append(weak)
        if not post.get("terms"):
            errors.append(_("Please agree to the privacy notice."))
        if not turnstile.passed(env, post, address()):
            errors.append(_("Tick the box to show you're a person, then try again."))
        Users = env["res.users"].sudo()
        if not errors and Users.with_context(active_test=False).search_count([("login", "=", email)]):
            errors.append(_("This email already has a login. Sign in, then open this invitation again."))
        if errors:
            return errors
        partner.write({"name": name, "email": email, "phone": post["phone"].strip()[:40], "lang": lang, "kol_application": "new", "kol_deal_mail": True})
        Users.with_context(no_reset_password=True).create({
            "name": name, "login": email, "password": post["password"], "partner_id": partner.id, "lang": lang, "kol_email_unsure": True, "groups_id": [(6, 0, [env.ref("base.group_portal").id])]})._kol_ask_email()
        notes.post(partner, _("Joined through %s's invitation.", link.brand_id.name))
        link._accept(partner)
        env.cr.commit()
        request.session.authenticate(request.db, {"login": email, "password": post["password"], "type": "password"})
        log._note("sign_up", "creator", email)
        env["kol.agreement"].sudo().with_context(lang=lang)._joined(Users.search([("login", "=", email)], limit=1), "creator", "privacy")
        return []
