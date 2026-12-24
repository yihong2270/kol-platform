"""Three sign-in pages that never open for each other's accounts, two-step sign-in, and everyone's own security page."""
import base64
import io
import os
import re
import time
from urllib.parse import urlencode

import qrcode
import werkzeug.exceptions

from odoo import _, http
from odoo.exceptions import AccessDenied, UserError
from odoo.http import request
from odoo.tools.translate import LazyTranslate

from odoo.addons.web.controllers.session import Session

from ..models.guard import FOUND, FOUND_BELOW, address, visitor
from ..services import turnstile
from ..services.roster_csv import ints
from .excel import _Book
from .home import InstaKolHome, home_for

_lt = LazyTranslate(__name__)
DOORS = {
    "brand": {"path": "/brand/login", "title": "Brand sign-in", "wrong": "That email and password don't match a brand account.",
              "new": ("New to InstaKOL?", "/brand", "See what your budget buys")},
    "creator": {"path": "/creator/login", "title": _lt("Creator sign-in"), "wrong": _lt("That email and password don't match a creator account."),
                "new": (_lt("Not on InstaKOL yet?"), "/join", _lt("Join as a creator"))},
    "team": {"path": "/team/login", "title": "Team sign-in", "wrong": "That email and password don't match a team account.", "new": None},
}


def shared(target):
    """Pages that any kind of login may go to after signing in."""
    return (target or "").startswith(("/oauth/authorize?", "/account"))


def door_of(target):
    if (target or "").startswith(("/app", "/odoo", "/team")):
        return "team"
    if (target or "").startswith(("/my/kol", "/creator")):
        return "creator"
    if (target or "").startswith("/brand"):
        return "brand"
    return None


def inside(target):
    """A page of ours to go to after signing in, or nothing. Never another website."""
    return target if re.fullmatch(r"/(?![/\\])[^\s\\]*", target or "") else ""


class Doors(InstaKolHome):

    # ------------------------------------------------------------ choosing a door

    @http.route("/login", type="http", auth="public", sitemap=False)
    def doors(self, redirect="", **kw):
        go = inside(redirect) if shared(redirect) else ""
        if request.session.uid:
            return request.redirect(go or home_for(request.session.uid))
        return request.render("ittify_kol.door_choose", {"closed": bool(kw.get("closed")), "carry": f"?{urlencode({'redirect': go})}" if go else ""})

    @http.route()
    def web_login(self, redirect=None, **kw):
        """Odoo's own sign-in page is closed. Links to it go to the right door."""
        if request.session.uid:
            return request.redirect(inside(redirect) if door_of(redirect) else home_for(request.session.uid))
        if request.session.get("pre_uid"):
            return request.redirect("/web/login/totp?" + urlencode({"redirect": inside(redirect)}))
        door = door_of(redirect)
        back = inside(redirect)
        return request.redirect((DOORS[door]["path"] if door else "/login") + (f"?{urlencode({'redirect': back})}" if back and door else ""))

    @http.route(["/brand/login", "/creator/login", "/team/login"], type="http", auth="public", methods=["GET", "POST"], sitemap=False)
    def door(self, redirect="", again=None, **post):
        door = request.httprequest.path.split("/")[1]
        env = request.env
        log = env["kol.security.event"].sudo()
        if request.session.uid:
            return request.redirect(home_for(request.session.uid))
        error, login = "", (post.get("login") or "").strip().lower()[:120]
        worried = log._seen("fail", f"{login}|{address()}", 900) >= 3 or log._seen("doorfail", visitor(), 900) >= 3
        if request.httprequest.method == "POST":
            log._limit("sign-in", 30, 900)
            user = env["res.users"].sudo().search([("login", "=", login)], limit=1)
            if worried and not turnstile.passed(env, post, address()):
                error = _("Tick the box to show you're a person, then try again.")
            elif user and user._kol_door() != door:
                # Same words as a wrong password, so this page never tells anyone which accounts exist.
                log._hit("doorfail", visitor(), 3, 900)
                log._note("wrong_door", f"Tried the {door} page", login)
                error = str(DOORS[door]["wrong"])
            else:
                try:
                    done = request.session.authenticate(request.db, {"login": login, "password": post.get("password") or "", "type": "password"})
                    if request.session.uid:
                        self._opened(user)
                    return request.redirect(self._login_redirect(done["uid"], redirect=inside(redirect) if door_of(redirect) == door or shared(redirect) else None))
                except AccessDenied as exc:
                    log._hit("doorfail", visitor(), 3, 900)
                    locked = exc.args and exc.args != AccessDenied().args
                    error = exc.args[0] if locked else str(DOORS[door]["wrong"])
            worried = worried or log._seen("doorfail", visitor(), 900) >= 3
        return request.render("ittify_kol.door", {
            "door": DOORS[door], "kind": door, "error": error, "login": login, "redirect": inside(redirect), "again": again,
            "turnstile": turnstile.site_key(env) if worried else ""}, headers={"Cache-Control": "no-store"})

    def _opened(self, user):
        """Someone is in: start the clock that ends the team's sessions."""
        request.session["kol_began"] = request.session["kol_used"] = time.time()
        request.env["kol.security.event"].sudo()._note("sign_in", user._kol_door(), user.login)

    @http.route()
    def web_totp(self, redirect=None, **kwargs):
        request.env["kol.security.event"].sudo()._limit("two-step code", 12, 900)
        waiting = request.session.get("pre_uid")
        if kwargs.get("totp_token"):
            kwargs["totp_token"] = re.sub(r"\D", "", kwargs["totp_token"])[:8] or "0"
        user = request.env["res.users"].sudo().browse(waiting or 0).exists()
        if user and user._is_internal():
            kwargs.pop("remember", None)  # the team types a code every time
        response = super().web_totp(redirect=inside(redirect), **kwargs)
        if waiting and request.session.uid:
            self._opened(user)
        return response

    # ------------------------------------------------------------ two-step set-up

    def _two_step(self, code, needed):
        """(values for the page, backup codes once it worked)."""
        user = request.env.user
        secret = request.session.get("kol_secret")
        if not secret:
            secret = request.session["kol_secret"] = base64.b32encode(os.urandom(20)).decode()
        error, codes = "", []
        if code is not None:
            request.env["kol.security.event"].sudo()._limit("two-step set-up", 12, 900)
            digits = re.sub(r"\D", "", code)
            if len(digits) == 6 and user._totp_try_setting(secret, int(digits)):
                request.session.pop("kol_secret", None)
                codes = user._kol_new_backup_codes()
                request.env["kol.security.event"].sudo()._note("two_step", "Switched on", user.login)
            else:
                error = _("That code didn't match. Wait for the next one and try again.")
        link = f"otpauth://totp/InstaKOL:{user.login}?{urlencode({'secret': secret, 'issuer': 'InstaKOL'})}"
        out = io.BytesIO()
        qrcode.make(link, box_size=6, border=1).save(out, format="PNG")
        return {"qr": base64.b64encode(out.getvalue()).decode(), "secret": " ".join(re.findall(".{1,4}", secret)), "error": error,
                "codes": [f"{c[:4]} {c[4:]}" for c in codes], "needed": needed, "home": home_for(user.id), "user": user}

    @http.route("/team/two-step", type="http", auth="user", methods=["GET", "POST"], sitemap=False)
    def team_two_step(self, code=None, **kw):
        user = request.env.user
        if not user._is_internal() or (user.totp_enabled and code is None):
            return request.redirect(home_for(user.id))
        return request.render("ittify_kol.two_step", self._two_step(code, True))

    # ------------------------------------------------------------ everyone's security page

    @http.route(["/account", "/my/security"], type="http", auth="user", methods=["GET", "POST"], sitemap=False)
    def account(self, action="", **post):
        user = request.env.user
        log = request.env["kol.security.event"].sudo()
        error, done = _("That isn't your current password.") if post.get("wrong") else "", ""
        if request.httprequest.method == "POST":
            log._limit("account changes", 20, 900)
            try:
                with user._assert_can_auth(user=user.id):
                    user._check_credentials({"login": user.login, "password": post.get("password") or "", "type": "password"}, {"interactive": True})
            except AccessDenied as exc:
                known = exc.args and exc.args != AccessDenied().args
                error = exc.args[0] if known else _("That isn't your current password.")
            if not error:
                try:
                    if action == "password":
                        if (post.get("new") or "") != (post.get("again") or ""):
                            raise UserError(_("The two new passwords aren't the same."))
                        user.sudo().with_context(kol_trusted_password=False).write({"password": post.get("new") or ""})
                        done = _("Password changed. Other devices are signed out.")
                    elif action == "two_step_on":
                        return request.redirect("/account/two-step")
                    elif action == "two_step_off" and not user._is_internal():
                        user.sudo().write({"totp_secret": False, "kol_backup_codes": False})
                        log._note("two_step", "Switched off", user.login)
                        done = _("Two-step sign-in is off.")
                    elif action == "copy":
                        log._limit("downloads", 10, 3600, f"user{user.id}")
                        log._note("export", "A copy of their own data", user.login)
                        return self._my_copy(user)
                    elif action == "close" and not user._is_internal():
                        log._note("password", "Account closed" if not user.partner_id._open_ends() else "Asked to close the account", user.login)
                        if user.partner_id._ask_to_leave():
                            request.env.flush_all()
                            request.session.logout(keep_db=True)
                            return request.redirect("/login?" + urlencode({"closed": 1}))
                        done = _("We'll close it by itself once %s is settled.", ", ".join(user.partner_id._open_ends()))
                    elif action == "stay":
                        user.partner_id.sudo().kol_closing = False
                        done = _("Your account stays open.")
                    elif action == "codes" and user.totp_enabled:
                        codes = user._kol_new_backup_codes()
                        log._note("two_step", "New backup codes", user.login)
                        return request.render("ittify_kol.two_step", {
                            "codes": [f"{c[:4]} {c[4:]}" for c in codes], "home": "/account", "user": user, "needed": False, "error": "", "qr": "", "secret": ""})
                    request.env.flush_all()
                    request.session.session_token = user._compute_session_token(request.session.sid)
                except UserError as exc:
                    error = exc.args[0]
        seen = log.search([("who", "=", user.login), ("kind", "in", ("sign_in", "sign_in_failed", "locked", "password", "two_step"))], limit=8)
        return request.render("ittify_kol.account", {
            "user": user, "door": user._kol_door(), "error": error, "done": done, "home": home_for(user.id), "seen": seen, "waits": [] if user._is_internal() else user.partner_id._open_ends(), "tried": action,
            "mcp_url": request.httprequest.url_root + "mcp", "grants": request.env["kol.mcp.grant"].sudo().search([("user_id", "=", user.id)]),
            "new_key": request.session.pop("kol_new_key", "")})

    @staticmethod
    def _my_copy(user):
        """An Excel file with everything we keep about this person."""
        x = _Book()
        for title, heads, rows in user.partner_id._my_copy(user):
            sheet = x.book.add_worksheet(title)
            x.table(sheet, 0, [(head, 34 if len(heads) < 3 else 22) for head in heads])
            for i, row in enumerate(rows, 1):
                for col, value in enumerate(row):
                    sheet.write(i, col, "" if value is None or value is False else value, x.cell)
        return x.response("InstaKOL, my data.xlsx")

    @http.route("/account/apps", type="http", auth="user", methods=["POST"], sitemap=False)
    def apps(self, action="", name="", password="", write="", **kw):
        """Disconnect an app, or make a key for one that can't sign in by itself."""
        user, Grant = request.env.user, request.env["kol.mcp.grant"].sudo()
        log = request.env["kol.security.event"].sudo()
        verb, _sep, target = action.partition(":")
        if verb == "off":
            grant = Grant.search([("id", "in", ints([target])), ("user_id", "=", user.id)])
            if grant:
                log._note("app", f"Disconnected {grant.name}", user.login)
                grant.unlink()
        elif verb == "key" and name.strip():
            log._limit("account changes", 20, 900)
            try:
                with user._assert_can_auth(user=user.id):
                    user._check_credentials({"login": user.login, "password": password, "type": "password"}, {"interactive": True})
            except AccessDenied:
                return request.redirect("/account?wrong=1#apps")
            request.session["kol_new_key"] = Grant._personal(user, name.strip(), bool(write))
            log._note("app", f"Made a key for {name.strip()[:60]}", user.login)
        return request.redirect("/account#apps")

    @http.route("/account/two-step", type="http", auth="user", methods=["GET", "POST"], sitemap=False)
    def account_two_step(self, code=None, **kw):
        if request.env.user.totp_enabled and code is None:
            return request.redirect("/account")
        return request.render("ittify_kol.two_step", self._two_step(code, False))

    # ------------------------------------------------------------ a trap for scrapers

    @http.route(["/directory", "/directory/<path:rest>"], type="http", auth="public", sitemap=False)
    def directory(self, rest="", **kw):
        """No page links here where a person could see it, and robots.txt says to stay out. Whoever comes is collecting pages."""
        if not request.session.uid:
            request.env["kol.security.event"].sudo()._block("Opened the trap page")
        raise werkzeug.exceptions.Forbidden()

    @http.route("/favicon.ico", type="http", auth="none", sitemap=False)
    def favicon(self, **kw):
        """Asked for by browsers and link previews that don't read the page first."""
        return request.redirect("/ittify_kol/static/img/favicon.png", code=301)

    @http.route("/robots.txt", type="http", auth="none", sitemap=False)
    def robots(self, **kw):
        open_pages = "".join(f"Allow: {p}$\n" for p in FOUND) + "".join(f"Allow: {p}\n" for p in FOUND_BELOW)
        return request.make_response("User-agent: *\n" + open_pages + "Disallow: /\n", [("Content-Type", "text/plain")])


class ClosedSession(Session):

    @http.route()
    def authenticate(self, *args, **kw):
        raise AccessDenied()

