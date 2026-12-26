import base64
import hashlib
import io
import json
import logging
import os
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timedelta

from odoo import _, api, fields, models, tools
from odoo.tools.convert import convert_file
from odoo.tools.misc import exec_pg_environ, file_path, find_pg_tool

from ..services import checks, config, vault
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
THEME_VERSION = "18"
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
        self._setup_quiet()
        self.env["kol.campaign"]._give_stages()
        self.env["kol.booking"]._new_pay_days()
        self.env["kol.content"]._give_kinds()
        self.env["kol.content"]._give_since()
        self.env["res.users"]._kol_ask_late()
        self.env["kol.identity"].with_delay(priority=2, description="Try the identity engine")._try()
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
        params.set_param("auth_signup.signup.validity.hours", str(14 * 24))  # an invitation, or a first password from an offer: no offer waits longer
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
            for partner in env["res.partner"].with_context(active_test=False).search([("kol_ic_locked", "!=", False), ("kol_ic_mark", "=", False)]):
                partner.kol_ic_mark = vault.same(partner.kol_ic_number)  # to notice a number that is used twice
        return True

    @api.model
    def _setup_quiet(self):
        """Odoo's own emails to the team, and what it tells its makers every week (the address, the company's phone, how many people sign in). None of it belongs to InstaKOL."""
        env = self.sudo().env
        jobs = [env.ref(name, raise_if_not_found=False) for name in (
            "digest.ir_cron_digest_scheduler_action", "auth_signup.ir_cron_auth_signup_send_pending_user_reminder", "mail.ir_cron_module_update_notification",
            "partner_autocomplete.ir_cron_partner_autocomplete", "snailmail.snailmail_print", "sms.ir_cron_sms_scheduler_action")]
        ids = tuple(job.id for job in jobs if job)
        if ids:  # past the one that's running this minute, if any: it's switched off on the next start
            env.cr.execute("UPDATE ir_cron SET active = false WHERE id IN (SELECT id FROM ir_cron WHERE id IN %s AND active FOR NO KEY UPDATE SKIP LOCKED)", [ids])
            env["ir.cron"].invalidate_model(["active"])
        # its "Welcome to InstaKOL! Powered by Odoo", to whoever chose their first password a moment ago
        (env.ref("auth_signup.mail_template_user_signup_account_created", raise_if_not_found=False) or env["mail.template"]).unlink()
        if "digest.digest" in env:
            env["digest.digest"].search([("state", "=", "activated")]).action_deactivate()
            env["ir.config_parameter"].set_param("digest.default_digest_emails", False)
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
        # Brands read English (models/guard.py). Some signed up on a phone in Malay before their pages knew that, and their emails would come half in Malay.
        env["res.users"].with_context(active_test=False).search([
            ("partner_id.commercial_partner_id.is_brand", "=", True), ("partner_id.is_kol", "=", False), ("partner_id.lang", "!=", "en_US")]).partner_id.write({"lang": "en_US"})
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

    # ------------------------------------------------------------ do the outside services really work?

    @api.model
    def _check_integrations(self):
        """Use every connected service once (services/checks.py) and keep what came back for the settings page."""
        results = checks.run(self.env)
        self.env["ir.config_parameter"].sudo().set_param("ittify_kol.connection_check", json.dumps({"at": fields.Datetime.to_string(fields.Datetime.now()), "results": results}))
        return results

    @api.model
    def _ask_check(self):
        """It takes a minute, so a background job does it. That also shows whether background jobs run at all."""
        self.env["ir.config_parameter"].sudo().set_param("ittify_kol.connection_check_asked", fields.Datetime.to_string(fields.Datetime.now()))
        self.with_delay(priority=1, description="Test connections")._check_integrations()

    @api.model
    def _check_new_keys(self):
        """On every start: a key that was added or changed since the last time is tried out by itself, in the background."""
        params = self.env["ir.config_parameter"].sudo()
        names = sorted({name for service in checks.SERVICES for name in service.needs})
        mark = hashlib.sha256("|".join([*(str(config.get(self.env, name) or "") for name in names), str(self.env["ir.mail_server"].sudo()._brevo_key() or "")]).encode()).hexdigest()[:16]
        if mark == params.get_param("ittify_kol.connection_keys"):
            return False
        params.set_param("ittify_kol.connection_keys", mark)
        if any(service.key in checks.TESTS and checks.added(self.env, service) for service in checks.SERVICES):
            self._ask_check()
        return True

    @api.model
    def _last_check(self):
        """{"at", "found": {service: [(state, words)]}, "running", "stuck"}"""
        params = self.env["ir.config_parameter"].sudo()
        try:
            kept = json.loads(params.get_param("ittify_kol.connection_check") or "{}")
        except ValueError:
            kept = {}
        at, asked = (fields.Datetime.to_datetime(value) or False for value in (kept.get("at"), params.get_param("ittify_kol.connection_check_asked")))
        waiting, found = bool(asked and (not at or at < asked)), {}
        for service, state, words in kept.get("results") or []:
            found.setdefault(service, []).append((state, words))
        patience = fields.Datetime.now() - timedelta(minutes=4)
        return {"at": at, "found": found, "running": waiting and asked >= patience, "stuck": waiting and asked < patience}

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


class ResConfigSettingsChecks(models.TransientModel):
    _inherit = "res.config.settings"

    kol_last_backup = fields.Char("Last database backup", config_parameter="ittify_kol.last_backup", readonly=True)

    def action_kol_test_connections(self):
        results = self.env["kol.setup"].sudo()._check_integrations()
        names = {service.key: service.name for service in checks.SERVICES}
        lines = [f"{names[key]}. {words}" for key, _state, words in results] or [_("No keys are set yet.")]
        failed = any(state == "failed" for _key, state, _words in results)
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
