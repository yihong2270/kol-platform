import base64
import hashlib
import io
import logging
import os
import shutil
import subprocess
from collections import Counter
from datetime import datetime

import requests

from odoo import _, api, fields, models, tools
from odoo.tools.convert import convert_file
from odoo.tools.misc import exec_pg_environ, file_path, find_pg_tool

from ..services import config, platforms, stripe, vault
from .reference import TIMEZONE

_logger = logging.getLogger(__name__)

try:
    from PIL import Image
except ImportError:  # pragma: no cover - Pillow ships with Odoo
    Image = None

PORTAL_LANGUAGES = ("ms_MY", "zh_CN")
BACKUP_KEEP = 7

# InstaKOL identity: ink, lime, coral and paper. The staff app has its own styles; this is Odoo underneath.
# Bump THEME_VERSION to re-apply after changing these values or the logo files in static/img.
THEME_VERSION = "13"
THEME_COLORS = {
    "color_brand": "#1A1918",      # ink: top bar
    "color_primary": "#1A1918",    # ink: buttons and links
    "color_success": "#178F5F",
    "color_info": "#3B6FE0",
    "color_warning": "#E59A00",
    "color_danger": "#D92D20",
}
THEME_APPBAR = {
    "color_appsmenu_text": "#F5F4FA",
    "color_appbar_text": "#2A2840",
    "color_appbar_active": "#EEFBCB",      # lime: marks "where you are"
    "color_appbar_background": "#FFFFFF",
}


class KolSetup(models.AbstractModel):
    """Company setup, health checks and backups. Safe to run on every start: each step only acts when needed."""

    _name = "kol.setup"
    _description = "InstaKOL setup and maintenance"

    # ------------------------------------------------------------ run on every start

    @api.model
    def _setup_all(self):
        self._setup_company()
        self._setup_theme()
        self._setup_languages()
        self._setup_words()
        self._setup_security()
        self.env["kol.campaign"]._give_stages()
        # Logins come from an invite or the brand sign-up page, never from Odoo's own open sign-up form.
        self.env["ir.config_parameter"].sudo().set_param("auth_signup.invitation_scope", "b2b")
        return True

    @api.model
    def _setup_security(self):
        env = self.sudo().env
        params = env["ir.config_parameter"]
        # Links in emails always use this address. Without the freeze, Odoo changes it to wherever an administrator last signed in.
        url = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
        if url.startswith("https://"):
            params.set_param("web.base.url", url)
        params.set_param("web.base.url.freeze", "True")
        params.set_param("sessions.max_inactivity_seconds", str(30 * 86400))
        params.set_param("auth_signup.reset_password.validity.hours", "4")
        # IC numbers written before encryption, or before DATA_KEY was set, are locked now.
        cr = env.cr
        cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'res_partner' AND column_name = 'kol_ic_number'")
        if cr.fetchone():
            cr.execute("SELECT id, kol_ic_number FROM res_partner WHERE kol_ic_number IS NOT NULL AND kol_ic_number != ''")
            for partner_id, number in cr.fetchall():
                env["res.partner"].browse(partner_id).kol_ic_number = number
            env.flush_all()
            cr.execute("ALTER TABLE res_partner DROP COLUMN kol_ic_number")
        if vault.ready():
            for partner in env["res.partner"].with_context(active_test=False).search([("kol_ic_locked", "!=", False), ("kol_ic_locked", "not like", vault.MARK)]):
                partner.kol_ic_number = partner.kol_ic_number
        return True

    @api.model
    def _setup_admin(self, password, reset_two_step=False):
        """The administrator's password comes from ODOO_ADMIN_PASSWORD. Only written when it differs: writing it signs them out."""
        admin = self.sudo().env.ref("base.user_admin")
        self.env.cr.execute("SELECT password FROM res_users WHERE id = %s", (admin.id,))
        stored = self.env.cr.fetchone()[0] or ""
        if not stored or not admin._crypt_context().verify(password, stored):
            admin.with_context(kol_trusted_password=True).password = password
            _logger.info("InstaKOL setup: administrator password set.")
        if reset_two_step:
            admin._kol_two_step_off()
            _logger.warning("InstaKOL setup: two-step sign-in reset for the administrator. Remove ADMIN_RESET_TWO_STEP now.")
        return True

    @api.model
    def _setup_company(self):
        env = self.sudo().env
        company = env.ref("base.main_company")
        malaysia = env.ref("base.my")
        myr = env.ref("base.MYR")
        has_entries = bool(env["account.move"].search_count([("company_id", "=", company.id)], limit=1))

        if company.name in ("My Company", "YourCompany"):
            company.name = "InstaKOL"
        if not myr.active:
            myr.active = True
        if has_entries:
            # Currency and chart of accounts cannot change once there are accounting entries.
            if company.currency_id != myr or company.chart_template != "my":
                _logger.warning("InstaKOL setup: accounting entries exist, currency/chart left unchanged.")
        else:
            if company.country_id != malaysia:
                company.country_id = malaysia
            if company.currency_id != myr:
                company.currency_id = myr
            if company.chart_template != "my":
                env["account.chart.template"].try_loading("my", company, install_demo=False)
                _logger.info("InstaKOL setup: Malaysian chart of accounts loaded.")
        english = env.ref("base.lang_en", raise_if_not_found=False)
        if english and english.date_format == "%m/%d/%Y":
            english.write({"date_format": "%d/%m/%Y", "week_start": "1"})
        users = env["res.users"].with_context(active_test=False).search([("share", "=", False), ("tz", "!=", TIMEZONE)])
        users.write({"tz": TIMEZONE})
        env["res.partner"].search([("tz", "=", False), "|", ("is_kol", "=", True), ("user_ids", "!=", False)]).write({"tz": TIMEZONE})
        return True

    @api.model
    def _setup_theme(self):
        """Apply InstaKOL colours and logo once per THEME_VERSION, so later changes in Settings are kept."""
        env = self.sudo().env
        params = env["ir.config_parameter"]
        if params.get_param("ittify_kol.theme_version") == THEME_VERSION:
            return False
        settings = env["res.config.settings"]
        assets = env["web_editor.assets"]
        assets.replace_color_variables_values(
            settings.COLOR_ASSET_LIGHT_URL, settings.COLOR_BUNDLE_LIGHT_NAME,
            [{"name": name, "value": value} for name, value in THEME_COLORS.items()])
        assets.replace_color_variables_values(
            settings.COLOR_ASSET_THEME_URL, settings.COLOR_BUNDLE_THEME_NAME,
            [{"name": name, "value": value} for name, value in THEME_APPBAR.items()])
        company = env.ref("base.main_company")
        if company.name in ("IT" + "TIFY", "Ko" + "lab", "My Company", "YourCompany"):
            company.name = "InstaKOL"
        # Emails were first loaded as "don't update"; reload them so they carry the current name and colours.
        env["ir.model.data"].search([("module", "=", "ittify_kol"), ("model", "=", "mail.template")]).write(
            {"noupdate": False})
        convert_file(env, "ittify_kol", "data/mail_templates.xml", {}, mode="update", noupdate=False)
        for field, filename in (("logo", "logo.png"), ("appbar_image", "logo.png"), ("favicon", "favicon.png")):
            if field not in company._fields:
                continue
            path = file_path(f"ittify_kol/static/img/{filename}")
            if path:
                with open(path, "rb") as handle:
                    company[field] = base64.b64encode(handle.read())
        menu = env.ref("ittify_kol.menu_kol_root", raise_if_not_found=False)
        icon = file_path("ittify_kol/static/description/icon.png")
        if menu and icon:
            with open(icon, "rb") as handle:
                menu.web_icon_data = base64.b64encode(handle.read())
        params.set_param("ittify_kol.theme_version", THEME_VERSION)
        _logger.info("InstaKOL setup: theme colours and logo applied.")
        return True

    @api.model
    def _setup_languages(self):
        """Malay and Chinese for the KOL portal."""
        env = self.sudo().env
        Lang = env["res.lang"].with_context(active_test=False)
        missing = [code for code in PORTAL_LANGUAGES if not Lang.search([("code", "=", code)]).active]
        for code in missing:
            Lang._activate_lang(code)
        if missing:
            modules = env["ir.module.module"].search([("state", "=", "installed")])
            modules._update_translations(missing)
            _logger.info("InstaKOL setup: languages activated: %s", ", ".join(missing))
        return bool(missing)

    @api.model
    def _setup_words(self):
        """Malay and Chinese exactly as i18n/ has them. An update only fills in what's missing, so better wording would never reach the site by itself."""
        env = self.sudo().env
        params, folder = env["ir.config_parameter"], file_path("ittify_kol/i18n")
        mark = hashlib.sha256()
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), "rb") as words:
                mark.update(words.read())
        if params.get_param("ittify_kol.words") == mark.hexdigest():
            return False
        env["ir.module.module"]._load_module_terms(["ittify_kol"], list(PORTAL_LANGUAGES), overwrite=True)
        params.set_param("ittify_kol.words", mark.hexdigest())
        _logger.info("InstaKOL setup: Malay and Chinese reloaded.")
        return True

    # ------------------------------------------------------------ integration checks

    @api.model
    def _check_integrations(self):
        """Try each outside service with one cheap call. Returns [(name, state, detail)]; never logs a key."""
        env = self.env
        results = []

        def run(name, needed, call):
            if not all(config.get(env, key) for key in needed):
                results.append((name, "missing", "no key set"))
                return
            try:
                results.append((name, "ok", call()))
            except Exception as exc:  # noqa: BLE001 - report every failure, whatever its type
                results.append((name, "failed", str(exc)[:300]))

        def claude():
            model = config.get(env, "anthropic_model")
            resp = requests.get(f"https://api.anthropic.com/v1/models/{model}", timeout=20, headers={
                "x-api-key": config.get(env, "anthropic_api_key"),
                "anthropic-version": config.get(env, "anthropic_version")})
            if resp.status_code != 200:
                raise ValueError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            return f"model {model} available"

        def youtube():
            payload = platforms._youtube(env, "channels", {"part": "statistics", "forHandle": "@YouTube"})
            return f"channel lookup returned {len(payload.get('items', []))} result"

        def instagram():
            data = platforms._instagram(env, "instagram", limit=1)
            return f"business discovery works, followers field {'present' if data.get('followers_count') else 'absent'}"

        def tikhub():
            notes = []
            payload = platforms._tikhub(env, "tiktok_profile", "tiktok")
            followers = platforms._profile(payload)["followers"]
            notes.append(f"TikTok profile: followers {'found' if followers else 'NOT found, keys ' + _keys(payload)}")
            for platform in ("tiktok", "instagram", "xhs"):
                found = platforms.search_talent(env, platform, "beauty malaysia")
                notes.append(f"{platform} search: {len(found)} people")
            return "; ".join(notes)

        def whatsapp():
            version = config.get(env, "whatsapp_graph_version")
            resp = requests.get(
                f"https://graph.facebook.com/{version}/{config.get(env, 'whatsapp_phone_number_id')}",
                params={"fields": "verified_name,quality_rating"}, timeout=20,
                headers={"Authorization": f"Bearer {config.get(env, 'whatsapp_token')}"})
            if resp.status_code != 200:
                raise ValueError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            return f"sender verified as {resp.json().get('verified_name', 'unknown')}"

        def brevo():
            key = env["ir.mail_server"]._brevo_key()
            resp = requests.get("https://api.brevo.com/v3/account", headers={"api-key": key}, timeout=20)
            if resp.status_code != 200:
                raise ValueError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            sender = env["ir.mail_server"]._brevo_sender()
            return f"account ok, sending as {sender or 'NO SENDER SET (set EMAIL_FROM)'}"

        if env["ir.mail_server"]._brevo_key():
            try:
                results.append(("Email (Brevo API)", "ok", brevo()))
            except Exception as exc:  # noqa: BLE001
                results.append(("Email (Brevo API)", "failed", str(exc)[:300]))
        else:
            results.append(("Email (Brevo API)", "missing", "no key set"))
        address = (env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/") + "/brand/stripe/webhook"
        run("Stripe", ["stripe_secret_key"], lambda: stripe.check(env, address))
        run("Claude API", ["anthropic_api_key"], claude)
        run("YouTube Data API", ["youtube_api_key"], youtube)
        run("Instagram (Meta)", ["meta_access_token", "meta_ig_user_id"], instagram)
        run("TikHub (TikTok, XHS)", ["tikhub_api_key"], tikhub)
        run("WhatsApp Cloud API", ["whatsapp_token", "whatsapp_phone_number_id"], whatsapp)
        for name, state, detail in results:
            _logger.info("InstaKOL check: %s: %s (%s)", name, state.upper(), detail)
        return results

    # ------------------------------------------------------------ backups

    @api.model
    def _storage(self):
        """The disk with uploads, drafts and backups. `low`: someone should make it bigger. `full`: no room for videos any more."""
        disk = shutil.disk_usage(tools.config["data_dir"])
        size, free = disk.total / 1e9, disk.free / 1e9
        return {"text": f"{size - free:.1f} of {size:.0f} GB", "low": free < min(size * 0.25, 3), "full": free < min(size * 0.1, 1)}

    @api.model
    def _backup_folder(self):
        folder = os.path.join(tools.config["data_dir"], "backups")
        os.makedirs(folder, exist_ok=True)
        return folder

    @api.model
    def _backup_files(self):
        folder = self._backup_folder()
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".dump")]
        return sorted(files, key=os.path.getmtime, reverse=True)

    @api.model
    def _cron_backup(self):
        """Nightly database dump onto the Odoo volume (next to the uploaded files). Keeps the newest 7."""
        dbname = self.env.cr.dbname
        path = os.path.join(self._backup_folder(), f"{dbname}-{datetime.utcnow():%Y%m%d-%H%M}.dump")
        command = [find_pg_tool("pg_dump"), "--no-owner", "--format=custom", "--file", path + ".part", dbname]
        try:
            subprocess.run(command, env=exec_pg_environ(), check=True, capture_output=True, timeout=3600)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            detail = getattr(exc, "stderr", b"") or str(exc).encode()
            _logger.error("InstaKOL backup failed: %s", detail.decode(errors="replace")[:500])
            if os.path.exists(path + ".part"):
                os.remove(path + ".part")
            return False
        os.replace(path + ".part", path)
        for old in self._backup_files()[BACKUP_KEEP:]:
            os.remove(old)
        size_mb = os.path.getsize(path) / 1048576.0
        self.env["ir.config_parameter"].sudo().set_param(
            "ittify_kol.last_backup", f"{fields.Datetime.now()} UTC, {size_mb:.1f} MB")
        _logger.info("InstaKOL backup written: %s (%.1f MB)", os.path.basename(path), size_mb)
        return path


def _image_info(data):
    """Size, transparency, brightness and main colours of an image. Used to place a logo on the right background."""
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    width, height = image.size
    image.thumbnail((160, 160))
    pixels = [(r, g, b) for r, g, b, a in image.getdata() if a > 128]
    if not pixels:
        raise ValueError("image is fully transparent")
    luminance = sum(0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in pixels) / len(pixels) / 255.0
    buckets = Counter((r // 32, g // 32, b // 32) for r, g, b in pixels)

    def mean(bucket):
        members = [p for p in pixels if (p[0] // 32, p[1] // 32, p[2] // 32) == bucket]
        return tuple(round(sum(c[i] for c in members) / len(members)) for i in range(3))

    def saturation(colour):
        return (max(colour) - min(colour)) / max(colour) if max(colour) else 0.0

    top = [(mean(bucket), count) for bucket, count in buckets.most_common(5)]
    # Accent: the most vivid colour that covers a real part of the logo (not dark navy, not grey, not a stray pixel).
    vivid = [(saturation(c) * max(c), c) for c, n in ((mean(b), n) for b, n in buckets.most_common(12))
             if n >= len(pixels) * 0.015 and max(c) >= 110 and saturation(c) >= 0.45]
    accent = max(vivid)[1] if vivid else None
    return {
        "width": width, "height": height, "luminance": round(luminance, 2),
        "transparent": len(pixels) < image.width * image.height * 0.97,
        "colours": [("#%02X%02X%02X" % c, round(100 * n / len(pixels))) for c, n in top],
        "accent": "#%02X%02X%02X" % accent if accent else None,
    }


def _as_png(data, max_width=900):
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    if image.width > max_width:
        image = image.resize((max_width, round(image.height * max_width / image.width)), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _on_plate(data, colour, max_width=900, pad=0.14):
    """The logo on a rounded plate of the given colour, for backgrounds it would otherwise vanish into."""
    from PIL import ImageDraw
    logo = Image.open(io.BytesIO(_as_png(data, max_width=max_width)))
    margin = round(logo.height * pad) + 6
    plate = Image.new("RGBA", (logo.width + 2 * margin, logo.height + 2 * margin), (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle((0, 0, plate.width - 1, plate.height - 1), radius=margin, fill=colour)
    plate.alpha_composite(logo, (margin, margin))
    out = io.BytesIO()
    plate.save(out, "PNG")
    return out.getvalue()


def _keys(payload, depth=2):
    """Top-level shape of an API response, for diagnosing a renamed endpoint. Keys only, no values."""
    if not isinstance(payload, dict) or depth == 0:
        return type(payload).__name__
    return "{" + ", ".join(f"{k}: {_keys(v, depth - 1)}" for k, v in list(payload.items())[:12]) + "}"


class ResConfigSettingsChecks(models.TransientModel):
    _inherit = "res.config.settings"

    kol_last_backup = fields.Char("Last database backup", config_parameter="ittify_kol.last_backup", readonly=True)

    def action_kol_test_connections(self):
        results = self.env["kol.setup"].sudo()._check_integrations()
        icons = {"ok": "✓", "missing": "–", "failed": "✗"}
        lines = [f"{icons[state]} {name}: {detail}" for name, state, detail in results]
        failed = any(state == "failed" for _name, state, _detail in results)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": _("Connection test"), "message": "\n".join(lines), "sticky": True,
                       "type": "danger" if failed else "info"},
        }

    def action_kol_backup_now(self):
        path = self.env["kol.setup"].sudo()._cron_backup()
        message = _("Backup written.") if path else _("Backup failed. See the server log.")
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"title": _("Database backup"), "message": message, "type": "success" if path else "danger"}}

    def action_kol_backup_download(self):
        return {"type": "ir.actions.act_url", "url": "/instakol/backup/latest", "target": "self"}
