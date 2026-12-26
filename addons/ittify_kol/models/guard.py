"""The guard: who may open what, how often, and a log of what it saw.

- Three kinds of login (team, creator, brand). Each only ever reaches its own pages.
- The team must use two-step sign-in, and is signed out after 12 hours, or 2 hours without use.
- Limits on tries, sign-ups and reading speed. Counters are kept outside the request's transaction, so an error can't undo them.
- Security headers on every page.
"""
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from collections import OrderedDict

import requests
import werkzeug.exceptions

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessDenied, UserError
from odoo.http import request

from ..services import usage
from ..services.roster_csv import MOST
from .reference import LANGUAGES, TIMEZONE

_logger = logging.getLogger(__name__)

TEAM_MAX, TEAM_IDLE = 12 * 3600, 2 * 3600
OPEN = ("/brand", "/join", "/creator", "/team", "/login", "/account", "/web/login", "/web/reset_password", "/web/signup", "/web/assets/",
        "/web/session/logout", "/report/", "/shortlist/", "/card/", "/instakol/", "/kolab/", "/ittify/", "/robots.txt", "/.well-known/",
        "/web/health", "/directory", "/web/image/res.company/", "/favicon.ico", "/oauth", "/mcp", "/privacy", "/terms")
FOUND = ("/brand", "/creator", "/join", "/brand/terms", "/creator/terms", "/privacy")  # what search engines may keep
FOUND_BELOW = ("/brand/help", "/creator/help")  # and everything under these
ALSO = {"creator": ("/my/kol",), "brand": (), "none": (), "team": ("/app", "/my/kol/booking/", "/web/content/", "/web/image/")}
ENGLISH = ("/brand", "/app", "/team", "/report", "/shortlist", "/card")  # pages with one language
CLOSED = ("/web/database", "/xmlrpc", "/jsonrpc", "/web/session/authenticate", "/web/session/get_lang_list", "/web/become")
TEAM_ONLY = ("/app", "/odoo", "/team", "/scoped_app", "/websocket", "/web/dataset", "/web/action", "/web/webclient")
WEBHOOK = "/brand/stripe/webhook"
FORM_PAGE = re.compile(r"/(?:brand/c|brand/creators|my/kol/booking|my/kol/deals|app/c|app/k|app/brands|app/payouts|app/identity)/\d+")  # pages whose forms are sent to an address below them
TOO_MANY = '<!doctype html><html lang="en"><title>Slow down a moment</title><p>That was a lot of requests in a short time. Wait a minute, then try again.</p></html>'
APPS = ("/mcp", "/oauth/token", "/oauth/register", "/oauth/revoke", "/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server")
SCRIPTS = ("python-", "scrapy", "curl/", "wget", "go-http", "aiohttp", "httpx", "okhttp", "java/", "libwww", "httpclient", "phantomjs",
           "headlesschrome", "node-fetch", "axios", "colly", "nutch", "semrush", "ahrefs", "mj12bot", "dotbot", "bytespider", "petalbot",
           "gptbot", "ccbot", "claudebot", "dataforseo", "masscan", "sqlmap", "nikto", "zgrab", "nmap")
WEAK = {"password", "passw0rd", "qwertyuiop", "1234567890", "0123456789", "iloveyou", "letmein", "welcome", "malaysia", "instakol", "admin"}
CSP = ("default-src 'self'; script-src 'self' 'inline-speculation-rules' https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; frame-src https://challenges.cloudflare.com; "
       "form-action 'self' https://checkout.stripe.com; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
KINDS = [
    ("sign_in", "Signed in"), ("sign_in_failed", "Wrong password or code"), ("locked", "Locked out for too many tries"),
    ("wrong_door", "Used the wrong sign-in page"), ("sign_up", "Signed up"), ("too_fast", "Slowed down"), ("bot", "Script or bot turned away"),
    ("blocked", "Blocked for an hour"), ("two_step", "Two-step sign-in changed"), ("password", "Password changed"),
    ("export", "Payment file downloaded"), ("private", "IC or bank details opened"), ("payment", "Payment alert"),
    ("app", "Connected app"), ("identity", "Identity check"),
]
_speed = OrderedDict()   # (address, minute) -> requests seen by this worker
_blocks = {"read": 0.0, "until": {}}


def starts(path, prefixes):
    return any(path == p.rstrip("/") or path.startswith(p if p.endswith("/") else p + "/") for p in prefixes)


def address():
    return request.httprequest.remote_addr or "" if request else ""


def visitor():
    """An address and a browser together: many phones in Malaysia share one address."""
    agent = request.httprequest.headers.get("User-Agent", "") if request else ""
    return hashlib.sha256(f"{address()}|{agent}".encode()).hexdigest()[:24]


class KolSecurityEvent(models.Model):
    _name = "kol.security.event"
    _description = "Security log"
    _order = "id desc"
    _log_access = False

    at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    kind = fields.Selection(KINDS, required=True, index=True)
    who = fields.Char("Login")
    ip = fields.Char("Address", index=True)
    detail = fields.Char()
    alert = fields.Boolean(index=True)

    def init(self):
        self.env.cr.execute("""
            CREATE UNLOGGED TABLE IF NOT EXISTS kol_guard_hit (bucket text, slot bigint, hits int NOT NULL, ends double precision, PRIMARY KEY (bucket, slot));
            CREATE UNLOGGED TABLE IF NOT EXISTS kol_guard_block (visitor text PRIMARY KEY, ip text, reason text, ends double precision)""")
        self.env.cr.execute(usage.TABLE)

    # ------------------------------------------------------------ counters, in their own transaction

    @contextlib.contextmanager
    def _apart(self):
        with self.env.registry.cursor() as cr:
            cr._cnx.autocommit = True
            yield cr

    @api.model
    def _hit(self, name, key, limit, seconds):
        """Count one more. False once there are more than `limit` within `seconds`."""
        now = time.time()
        bucket = f"{name}:{hashlib.sha256(str(key).lower().encode()).hexdigest()[:24]}"
        try:
            with self._apart() as cr:
                cr.execute("INSERT INTO kol_guard_hit VALUES (%s, %s, 1, %s) ON CONFLICT (bucket, slot) DO UPDATE SET hits = kol_guard_hit.hits + 1 "
                           "RETURNING hits", (bucket, int(now // seconds), now + 2 * seconds))
                return cr.fetchone()[0] <= limit
        except Exception as exc:  # noqa: BLE001 - a broken counter must not close the shop
            _logger.warning("Guard counter failed: %s", exc)
            return True

    @api.model
    def _seen(self, name, key, seconds):
        bucket = f"{name}:{hashlib.sha256(str(key).lower().encode()).hexdigest()[:24]}"
        with self._apart() as cr:
            cr.execute("SELECT hits FROM kol_guard_hit WHERE bucket = %s AND slot = %s", (bucket, int(time.time() // seconds)))
            row = cr.fetchone()
        return row[0] if row else 0

    @api.model
    def _forget(self, name, key):
        bucket = f"{name}:{hashlib.sha256(str(key).lower().encode()).hexdigest()[:24]}"
        with self._apart() as cr:
            cr.execute("DELETE FROM kol_guard_hit WHERE bucket = %s", (bucket,))

    @api.model
    def _note(self, kind, detail="", who="", alert=False):
        try:
            with self.env.registry.cursor() as cr:
                api.Environment(cr, SUPERUSER_ID, {})["kol.security.event"].create(
                    {"kind": kind, "detail": (detail or "")[:200], "who": (who or "")[:120], "ip": address(), "alert": alert})
        except Exception as exc:  # noqa: BLE001
            _logger.warning("Security log failed: %s", exc)

    @api.model
    def _limit(self, name, limit, seconds, key=None):
        """Stop this request with "too fast" once it goes over."""
        if not self._hit(name, key or visitor(), limit, seconds):
            if self._hit("told", f"{name}{key or visitor()}", 1, 600):
                self._note("too_fast", f"{name}: over {limit} in {seconds // 60 or 1} min")
            page = self.env["ir.qweb"].sudo()._render("ittify_kol.too_fast", {"debug": False, "wait": "day" if seconds > 3600 else "hour" if seconds > 900 else ""})
            left = int(seconds - time.time() % seconds) + 1  # that's when `_hit` starts from nothing again
            werkzeug.exceptions.abort(request.make_response(page, status=429, headers=[("Content-Type", "text/html; charset=utf-8"), ("Retry-After", str(left))]))

    @api.model
    def _block(self, reason, seconds=3600):
        who = visitor()
        with self._apart() as cr:
            cr.execute("INSERT INTO kol_guard_block VALUES (%s, %s, %s, %s) ON CONFLICT (visitor) DO UPDATE SET ends = excluded.ends, reason = excluded.reason",
                       (who, address(), reason, time.time() + seconds))
        _blocks["until"][who] = time.time() + seconds
        self._note("blocked", reason, alert=True)

    @api.model
    def _blocked(self):
        now = time.time()
        if now - _blocks["read"] > 20:
            with self._apart() as cr:
                cr.execute("SELECT visitor, ends FROM kol_guard_block WHERE ends > %s", (now,))
                _blocks["until"] = dict(cr.fetchall())
            _blocks["read"] = now
        return _blocks["until"].get(visitor(), 0) > now

    @api.model
    def _open_blocks(self):
        with self._apart() as cr:
            cr.execute("SELECT visitor, ip, reason, ends FROM kol_guard_block WHERE ends > %s ORDER BY ends DESC LIMIT 50", (time.time(),))
            return [{"visitor": v, "ip": i, "reason": r, "minutes": int((e - time.time()) // 60) + 1} for v, i, r, e in cr.fetchall()]

    @api.model
    def _unblock(self, who):
        with self._apart() as cr:
            cr.execute("DELETE FROM kol_guard_block WHERE visitor = %s", (who,))
        _blocks["read"] = 0.0

    @api.model
    def _cron_clean(self):
        with self._apart() as cr:
            cr.execute("DELETE FROM kol_guard_hit WHERE ends < %s; DELETE FROM kol_guard_block WHERE ends < %s", (time.time(), time.time()))
        self.sudo().search([("at", "<", fields.Datetime.subtract(fields.Datetime.now(), days=180))]).unlink()
        self.env["res.partner"].sudo()._cron_leaving()
        self.env["kol.cover"].sudo()._tidy()
        self.env["mail.mail"].sudo().search([("state", "in", ("cancel", "exception")), ("create_date", "<", fields.Datetime.subtract(fields.Datetime.now(), days=14))], limit=2000).unlink()


class ResUsers(models.Model):
    _inherit = "res.users"

    kol_backup_codes = fields.Char(copy=False, groups=fields.NO_ACCESS)
    kol_session_salt = fields.Char(copy=False, groups=fields.NO_ACCESS)

    def _get_session_token_fields(self):
        return super()._get_session_token_fields() | {"kol_session_salt"}

    def _kol_door(self):
        """Which of the three sides this login belongs to."""
        self.ensure_one()
        user = self.sudo()
        if user._is_internal():
            return "team"
        if user.partner_id.is_kol:
            return "creator"
        return "brand" if user.partner_id.commercial_partner_id.is_brand else "none"

    # ------------------------------------------------------------ signing in

    @contextlib.contextmanager
    def _assert_can_auth(self, user=None):
        if not request:
            with super()._assert_can_auth(user=user):
                yield
            return
        log, name = self.env["kol.security.event"], str(user or "").strip().lower()
        near = f"{name}|{address()}"
        if log._seen("fail", near, 900) >= 8 or log._seen("failname", name, 900) >= 40 or log._seen("failip", address(), 900) >= 80:
            if log._hit("toldlock", near, 1, 900):
                log._note("locked", "Too many wrong tries", name, alert=True)
            raise AccessDenied(_("Too many tries. Wait 15 minutes, or reset your password."))
        try:
            with super()._assert_can_auth(user=user):
                yield
        except AccessDenied:
            log._hit("fail", near, 8, 900)
            log._hit("failname", name, 40, 900)
            log._hit("failip", address(), 80, 900)
            log._note("sign_in_failed", "", name if isinstance(user, str) else self.sudo().browse(user).login if user else "")
            raise
        log._forget("fail", near)

    # ------------------------------------------------------------ passwords

    @api.model
    def _kol_password_problem(self, password, login=""):
        """Why a password isn't good enough, or False."""
        password, plain = password or "", (password or "").lower()
        if len(password) < 10:
            return _("Use a password of at least 10 characters.")
        name = (login or "").split("@")[0].lower()
        bare = plain.rstrip("0123456789!@#$%^&*.?")
        if len(set(plain)) < 5 or bare in WEAK or plain in WEAK or (len(name) > 3 and name in plain):
            return _("That password is too easy to guess. Use a few unrelated words.")
        digest = hashlib.sha1(password.encode()).hexdigest().upper()  # noqa: S324 - the lookup needs SHA-1; only 5 letters leave here
        try:
            found = requests.get(f"https://api.pwnedpasswords.com/range/{digest[:5]}", timeout=2.5, headers={"Add-Padding": "true"})
            if found.status_code == 200 and any(
                    row.split(":")[0] == digest[5:] and row.split(":")[1].strip() != "0" for row in found.text.splitlines()):
                return _("That password has appeared in a data leak. Choose another one.")
        except (requests.RequestException, IndexError):
            pass
        return False

    def _kol_mind_password(self, vals):
        if vals.get("password") and not self.env.context.get("kol_trusted_password"):
            problem = self._kol_password_problem(vals["password"], vals.get("login") or self[:1].login)
            if problem:
                raise UserError(problem)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._kol_mind_password(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._kol_mind_password(vals)
        result = super().write(vals)
        if vals.get("password") and request and not self.env.context.get("kol_trusted_password"):
            for user in self:
                self.env["kol.security.event"]._note("password", "", user.login)
        return result

    # ------------------------------------------------------------ two-step sign-in

    def _kol_new_backup_codes(self):
        """Ten one-time codes for a lost phone. Shown once; only their fingerprints are kept."""
        codes = [str(secrets.randbelow(90_000_000) + 10_000_000) for _i in range(10)]
        self.sudo().kol_backup_codes = json.dumps([self._crypt_context().hash(c) for c in codes])
        return codes

    def _totp_check(self, code):
        user = self.sudo()
        if len(str(code)) == 8 and user.kol_backup_codes:
            left = json.loads(user.kol_backup_codes)
            for hashed in left:
                if self._crypt_context().verify(str(code), hashed):
                    left.remove(hashed)
                    user.kol_backup_codes = json.dumps(left)
                    self.env["kol.security.event"]._note("two_step", f"Used a backup code, {len(left)} left", user.login, alert=True)
                    return None
        return super()._totp_check(code)

    def _kol_two_step_off(self):
        """For someone who lost their phone and their codes. They set it up again at the next sign-in."""
        for user in self.sudo():
            user.write({"totp_secret": False, "kol_backup_codes": False})
            self.env["kol.security.event"]._note("two_step", f"Reset by {self.env.user.login}", user.login, alert=True)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _pre_dispatch(cls, rule, args):
        cls._kol_guard()
        result = super()._pre_dispatch(rule, args)
        if not request.env.context.get("tz"):  # visitors and new customers: without this their today is yesterday until 8 in the morning
            request.update_context(tz=TIMEZONE)
        lang = cls._kol_lang(request.httprequest.path)
        if lang and request.env.lang != lang:
            request.update_context(lang=lang)
        return result

    @classmethod
    def _kol_lang(cls, path):
        """The language of a page, or nothing for somebody who is signed in and has their own. Pages for brands and the team are in English, whatever a phone says: half a page in Malay is
        worse than none. Creators read what they chose at the top of a page, and before that the language of their phone."""
        if starts(path, ENGLISH):
            return "en_US"
        if request.session.uid:
            return None
        active = {code for code, _name in request.env["res.lang"].sudo().get_installed()}
        ours, kept = [code for code, _label in LANGUAGES if code in active], request.session.get("kol_lang")
        spoken = [code for wanted, _quality in request.httprequest.accept_languages for code in ours if code[:2] == wanted[:2].lower()]  # the one they like best comes first
        return kept if kept in ours else spoken[0] if spoken else "en_US"

    @classmethod
    def _kol_speaks(cls, path):
        langs = request.env["res.lang"].sudo()
        return langs._get_data(code=cls._kol_lang(path) or request.env.context.get("lang")) or langs._get_data(code="en_US")

    @classmethod
    def _match(cls, path_info):
        """Two things Odoo does with an address and we don't want.
        It puts a language into it (/ms/brand) for everybody whose phone isn't in English. Our pages have one address each, and `_kol_lang` knows their language.
        And whoever sends a form after their login ran out signs in and is sent back to the form's own address, which isn't a page. They get the page it was on."""
        first = not hasattr(request, "is_frontend")
        if first:
            said = re.match(r"/(?:en|en_US|ms|ms_MY|zh|zh_CN)(?=/|$)", path_info)
            if said and request.httprequest.method == "GET":  # an address from before
                werkzeug.exceptions.abort(request.redirect_query(path_info[said.end():] or "/", request.httprequest.args, code=301))
            request.lang, request.is_frontend, request.is_frontend_multilang = cls._kol_speaks(path_info), False, False
        try:
            rule, args = super()._match(path_info)
            if first:
                request.is_frontend = rule.endpoint.routing.get("website", False)
            if any(isinstance(v, int) and v > MOST for v in args.values()):  # no record has a number the database can't hold
                raise werkzeug.exceptions.NotFound()
            return rule, args
        except werkzeug.exceptions.MethodNotAllowed:
            path = request.httprequest.path
            page = FORM_PAGE.match(path) or re.match(r"/(?:my/kol/identity|my/kol|app|brand|account)(?=/)", path)
            if request.httprequest.method != "GET" or not page:
                raise
            werkzeug.exceptions.abort(request.redirect(page.group(0)))

    @classmethod
    def _handle_error(cls, exception):
        """What goes wrong on a page of ours looks like a page of ours (views/error_templates.xml). Odoo itself does that for website addresses only."""
        path = request.httprequest.path
        blocked = isinstance(exception, werkzeug.exceptions.Forbidden) and not request.session.uid
        if request.dispatcher.routing_type == "http" and not blocked and path != WEBHOOK and not starts(path, (*APPS, "/odoo", "/web", "/scoped_app", "/queue_job")):
            request.cr.rollback()  # whatever failed may have left the transaction unusable, and the page needs one
            request.lang, request.is_frontend, request.is_frontend_multilang = cls._kol_speaks(path), True, False
            if isinstance(exception, werkzeug.exceptions.RequestEntityTooLarge):  # Odoo would read the form again for its page, and fail again
                page = request.env["ir.ui.view"]._render_template("ittify_kol.oops", {"oops_title": _("That’s too big"), "oops_text": _("Go back and send fewer or smaller files.")})
                response = request.make_response(page, status=413, headers=[("Content-Type", "text/html; charset=utf-8"), ("Connection", "close")])
                cls._post_dispatch(response)
                return response
        return super()._handle_error(exception)

    @classmethod
    def _handle_debug(cls):
        """Debug mode shows what broke and how a page is made. Odoo gives it to anyone who adds ?debug=1; here it's for administrators."""
        user = request.env(user=SUPERUSER_ID)["res.users"].browse(request.session.uid or [])  # /odoo has nobody in its environment yet
        if user and user.has_group("base.group_system"):
            super()._handle_debug()
        elif request.session.debug:
            request.session.debug = ""

    @classmethod
    def _kol_guard(cls):
        web, path = request.httprequest, request.httprequest.path
        local = address() in ("127.0.0.1", "::1")
        if path.startswith("/queue_job"):
            if not local:
                raise werkzeug.exceptions.NotFound()
            return
        if path == "/web/health":
            return
        env = request.env(user=SUPERUSER_ID)
        log = env["kol.security.event"]
        # Only Cloudflare may knock, once it stands in front. Stripe signs its own calls.
        secret = os.environ.get("ORIGIN_SECRET", "").strip()
        if secret and not local and path != WEBHOOK and not hmac.compare_digest(web.headers.get("X-Origin-Secret", ""), secret):
            raise werkzeug.exceptions.Forbidden()
        if path == WEBHOOK or starts(path, APPS):  # apps call from shared addresses; they have their own keys and limits
            return
        if log._blocked():
            raise werkzeug.exceptions.Forbidden()
        cls._kol_speed(log)
        if starts(path, CLOSED):
            raise werkzeug.exceptions.NotFound()
        team_host = os.environ.get("TEAM_HOST", "").strip().lower()
        host = web.host.split(":")[0].lower()
        if team_host and not local and host != team_host and starts(path, TEAM_ONLY):
            raise werkzeug.exceptions.NotFound()

        uid = request.session.uid
        user = env["res.users"].browse(uid).exists() if uid else env["res.users"]
        if not user:
            agent = web.headers.get("User-Agent", "").lower()
            if (not agent or any(s in agent for s in SCRIPTS)) and os.environ.get("ALLOW_SCRIPTS") != "1":
                if log._hit("toldbot", agent + address(), 1, 3600):
                    log._note("bot", agent[:120] or "no browser name")
                raise werkzeug.exceptions.Forbidden()
            if path != "/" and not starts(path, OPEN) and request.httprequest.method != "OPTIONS" and not starts(path, ("/app", "/odoo", "/my", "/web")):
                raise werkzeug.exceptions.NotFound()
            return
        door = user._kol_door()
        if door == "team":
            cls._kol_team(user, path)
            if user._is_system():
                return
        if path != "/" and not starts(path, OPEN + ALSO[door]) and path not in ("/my", "/my/home", "/my/security", "/web", "/odoo"):
            raise werkzeug.exceptions.NotFound()

    @classmethod
    def _kol_speed(cls, log):
        """More than 600 pages a minute through one worker is not a person."""
        slot = (address(), int(time.time() // 60))
        _speed[slot] = _speed.get(slot, 0) + 1
        while len(_speed) > 5000:
            _speed.popitem(last=False)
        if _speed[slot] > 600:
            if _speed[slot] == 601:
                log._note("too_fast", "Over 600 pages a minute", alert=True)
            werkzeug.exceptions.abort(request.make_response(TOO_MANY, status=429, headers=[("Content-Type", "text/html; charset=utf-8"), ("Retry-After", "60")]))

    @classmethod
    def _kol_team(cls, user, path):
        now, session = time.time(), request.session
        if starts(path, ("/web/session/logout", "/web/assets/")):
            return
        began, used = session.get("kol_began"), session.get("kol_used")
        if not began or now - began > TEAM_MAX or now - (used or began) > TEAM_IDLE:
            session.logout(keep_db=True)
            werkzeug.exceptions.abort(request.redirect("/team/login?again=1"))
        if now - (used or 0) > 60:
            session["kol_used"] = now
        if os.environ.get("TEAM_TWO_STEP", "1") != "0" and not user.totp_enabled and not starts(path, ("/team/two-step",)):
            werkzeug.exceptions.abort(request.redirect("/team/two-step"))

    @classmethod
    def _post_dispatch(cls, response):
        super()._post_dispatch(response)
        path, headers = request.httprequest.path, response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        camera = "(self)" if path == "/my/kol/identity" else "()"  # the one page that looks at an IC and a face
        headers["Permissions-Policy"] = f"camera={camera}, microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()"
        if starts(path, ("/odoo", "/web", "/scoped_app")) and not starts(path, ("/web/login", "/web/reset_password", "/web/signup")):
            headers.setdefault("X-Frame-Options", "SAMEORIGIN")
            return
        headers["X-Frame-Options"] = "DENY"
        headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if "text/html" in (headers.get("Content-Type") or ""):
            headers["Content-Security-Policy"] = getattr(response, "kol_csp", None) or CSP
            if request.session.uid or starts(path, ("/brand/login", "/creator/login", "/team", "/login", "/web")):
                headers["Cache-Control"] = "no-store"
        if path not in FOUND and not starts(path, FOUND_BELOW):
            headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
