import base64
import io
import logging
import os
import re
import subprocess
from collections import Counter
from datetime import datetime

import requests

from odoo import _, api, fields, models, tools
from odoo.tools.misc import exec_pg_environ, file_path, find_pg_tool

from ..services import config, platforms

_logger = logging.getLogger(__name__)

try:
    from PIL import Image
except ImportError:  # pragma: no cover - Pillow ships with Odoo
    Image = None

TIMEZONE = "Asia/Kuala_Lumpur"

# The company's own website is the source for its logo and colours (read once, on the server).
BRAND_SITE = "https://ittify.com/"
BRAND_IMAGES = {
    "logo": "https://ittify.com/wp-content/uploads/2020/02/Ittify-Sdn-Bhd.png",
    "menu": "https://ittify.com/wp-content/uploads/2020/02/Ittify-Logo-Menu.png",
    "icon": "https://ittify.com/wp-content/uploads/2020/02/cropped-Ittify-Sdn-Bhd-270x270.png",
}
BRAND_AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
               "Accept": "image/avif,image/webp,image/png,image/*,text/html;q=0.9,*/*;q=0.8"}
PORTAL_LANGUAGES = ("ms_MY", "zh_CN")
BACKUP_KEEP = 7

# ITTIFY identity, taken from ittify.com and the logo: a teal-to-purple gradient on white.
# Bump THEME_VERSION to re-apply after changing these values.
THEME_VERSION = "5"
THEME_COLORS = {
    "color_brand": "#8E4796",      # ITTIFY purple: top bar
    "color_primary": "#7B3A82",    # deeper purple: buttons and links
    "color_success": "#178F5F",
    "color_info": "#2A8C82",
    "color_warning": "#E59A00",
    "color_danger": "#D92D20",
}
THEME_APPBAR = {
    "color_appsmenu_text": "#F4F5FA",
    "color_appbar_text": "#2B2333",        # dark text on a white sidebar, where the logo sits as on the website
    "color_appbar_active": "#CDEDE8",      # ITTIFY teal, lightened: marks "where you are"
    "color_appbar_background": "#FFFFFF",
}


class KolSetup(models.AbstractModel):
    """Company setup, health checks and backups. Safe to run on every start: each step only acts when needed."""

    _name = "kol.setup"
    _description = "ITTIFY setup and maintenance"

    # ------------------------------------------------------------ run on every start

    @api.model
    def _setup_all(self):
        self._setup_company()
        self._setup_theme()
        self._setup_brand()
        self._setup_languages()
        return True

    @api.model
    def _setup_company(self):
        env = self.sudo().env
        company = env.ref("base.main_company")
        malaysia = env.ref("base.my")
        myr = env.ref("base.MYR")
        has_entries = bool(env["account.move"].search_count([("company_id", "=", company.id)], limit=1))

        if company.name in ("My Company", "YourCompany"):
            company.name = "ITTIFY"
        if not myr.active:
            myr.active = True
        if has_entries:
            # Currency and chart of accounts cannot change once there are accounting entries.
            if company.currency_id != myr or company.chart_template != "my":
                _logger.warning("ITTIFY setup: accounting entries exist, currency/chart left unchanged.")
        else:
            if company.country_id != malaysia:
                company.country_id = malaysia
            if company.currency_id != myr:
                company.currency_id = myr
            if company.chart_template != "my":
                env["account.chart.template"].try_loading("my", company, install_demo=False)
                _logger.info("ITTIFY setup: Malaysian chart of accounts loaded.")
        english = env.ref("base.lang_en", raise_if_not_found=False)
        if english and english.date_format == "%m/%d/%Y":
            english.write({"date_format": "%d/%m/%Y", "week_start": "1"})
        users = env["res.users"].with_context(active_test=False).search([("share", "=", False), ("tz", "!=", TIMEZONE)])
        users.write({"tz": TIMEZONE})
        env["res.partner"].search([("tz", "=", False), ("is_kol", "=", True)]).write({"tz": TIMEZONE})
        return True

    @api.model
    def _setup_theme(self):
        """Apply ITTIFY colours and logo once per THEME_VERSION, so later changes in Settings are kept."""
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
        if not params.get_param("ittify_kol.brand_imported_v2"):
            # No real logo imported yet: use the built-in wordmark until the import succeeds.
            for field, filename in (("logo", "logo.png"), ("appbar_image", "logo.png"), ("favicon", "favicon.png")):
                if field not in company._fields:
                    continue
                path = file_path(f"ittify_kol/static/img/{filename}")
                if path:
                    with open(path, "rb") as handle:
                        company[field] = base64.b64encode(handle.read())
        params.set_param("ittify_kol.theme_version", THEME_VERSION)
        _logger.info("ITTIFY setup: theme colours and logo applied.")
        return True

    @api.model
    def _setup_brand(self):
        """Bring in the real ITTIFY logo from the company website (once), and put it everywhere a logo shows:
        back-office sidebar, login page, client report, KOL portal, browser tab and the KOL app icon."""
        env = self.sudo().env
        params = env["ir.config_parameter"]
        company = env.ref("base.main_company")
        if params.get_param("ittify_kol.brand_imported_v2") or not Image:
            self._apply_brand_icon(company)
            return False
        found = {}
        for name, url in self._brand_urls().items():
            try:
                resp = requests.get(url, headers=BRAND_AGENT, timeout=12)
                if resp.status_code != 200 or len(resp.content) > 4_000_000:
                    raise ValueError(f"HTTP {resp.status_code}, {len(resp.content)} bytes")
                info = _image_info(resp.content)
            except Exception as exc:  # noqa: BLE001 - any failure means: keep what is there
                _logger.warning("ITTIFY brand: could not read %s (%s)", url, str(exc)[:200])
                continue
            found[name] = (resp.content, info)
            _logger.info("ITTIFY brand: %s %s %sx%s transparent=%s luminance=%s colours=%s accent=%s",
                         name, url, info["width"], info["height"], info["transparent"], info["luminance"],
                         info["colours"], info["accent"])
            thumb = base64.b64encode(_as_png(resp.content, max_width=220)).decode()
            for i in range(0, len(thumb), 3000):
                _logger.info("ITTIFY brand thumb %s %03d %s", name, i // 3000, thumb[i:i + 3000])
        self._log_site_styles()
        wordmarks = [item for name, item in found.items() if name != "icon"]
        if not wordmarks:
            _logger.warning("ITTIFY brand: no logo could be read from %s; keeping the current one.", BRAND_SITE)
            return False

        def pick(order):
            for kind in order:
                for data, info in wordmarks:
                    # A mid-tone logo (like ITTIFY's teal-to-purple mark) reads on white and on navy alike.
                    this = "boxed" if not info["transparent"] else (
                        "dark" if info["luminance"] < 0.4 else ("light" if info["luminance"] > 0.85 else "any"))
                    if this == kind:
                        return data, kind
            return wordmarks[0][0], "boxed"

        # On white pages (login, client report, documents): a dark logo, or a light one on a navy plate.
        wordmarks.sort(key=lambda item: -item[1]["width"])  # sharpest version first
        data, kind = pick(("any", "dark", "boxed", "light"))
        company.logo = base64.b64encode(_as_png(data) if kind != "light" else _on_plate(data, THEME_COLORS["color_brand"]))
        # On the dark sidebar and the KOL portal's top bar: a light logo, or a dark one on a white plate.
        data, kind = pick(("any", "light", "boxed", "dark"))
        on_dark = _as_png(data, max_width=480) if kind in ("any", "light") else _on_plate(data, "#FFFFFF", max_width=480)
        if "appbar_image" in company._fields:
            company.appbar_image = base64.b64encode(on_dark)
        icon = found.get("icon")
        if icon and "favicon" in company._fields:
            company.favicon = base64.b64encode(_as_png(icon[0], max_width=128))
        accent = next((info["accent"] for _data, info in list(found.values()) if info["accent"]), None)
        params.set_param("ittify_kol.brand_imported_v2", accent or "1")
        self._apply_brand_icon(company)
        _logger.info("ITTIFY brand: logo imported from %s (accent %s)", BRAND_SITE, accent)
        return True

    @api.model
    def _brand_urls(self):
        return dict(BRAND_IMAGES)

    @api.model
    def _apply_brand_icon(self, company):
        """The KOL app icon follows the imported brand icon. Re-applied on every start because updates reset it."""
        menu = self.env.ref("ittify_kol.menu_kol_root", raise_if_not_found=False)
        imported = self.env["ir.config_parameter"].sudo().get_param("ittify_kol.brand_imported_v2")
        if menu and imported and "favicon" in company._fields and company.favicon:
            menu.sudo().web_icon_data = company.favicon

    @api.model
    def _log_site_styles(self):
        """Log the website's own colour and font settings, so the theme can be matched to them."""
        try:
            html = requests.get(BRAND_SITE, headers=BRAND_AGENT, timeout=10).text
            sheets = [u for u in re.findall(r'href=["\']([^"\']+\.css[^"\']*)', html) if "elementor" in u][:6]
            colours, fonts = {}, set()
            for url in sheets:
                css = requests.get(url, headers=BRAND_AGENT, timeout=10).text
                colours.update(re.findall(r"--e-global-color-([a-z0-9]+):\s*(#[0-9A-Fa-f]{3,8})", css))
                fonts.update(re.findall(r'font-family:\s*"([^"]+)"', css)[:12])
            theme = re.search(r'name="theme-color" content="([^"]+)"', html)
            _logger.info("ITTIFY brand: site colours=%s fonts=%s theme-color=%s",
                         dict(list(colours.items())[:12]), sorted(fonts)[:8], theme.group(1) if theme else None)
        except Exception as exc:  # noqa: BLE001 - diagnostics only
            _logger.warning("ITTIFY brand: could not read site styles (%s)", str(exc)[:200])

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
            _logger.info("ITTIFY setup: languages activated: %s", ", ".join(missing))
        return bool(missing)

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
            payload = platforms._tikhub(env, "tikhub_tiktok_profile_path", "tikhub_tiktok_profile_param", "tiktok")
            followers = platforms._find_number(payload, ["followerCount", "follower_count"])
            notes.append(f"TikTok profile: followers {'found' if followers else 'NOT found, keys ' + _keys(payload)}")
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
        run("Claude API", ["anthropic_api_key"], claude)
        run("YouTube Data API", ["youtube_api_key"], youtube)
        run("Instagram (Meta)", ["meta_access_token", "meta_ig_user_id"], instagram)
        run("TikHub (TikTok, XHS)", ["tikhub_api_key"], tikhub)
        run("WhatsApp Cloud API", ["whatsapp_token", "whatsapp_phone_number_id"], whatsapp)
        for name, state, detail in results:
            _logger.info("ITTIFY check: %s: %s (%s)", name, state.upper(), detail)
        return results

    # ------------------------------------------------------------ backups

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
            _logger.error("ITTIFY backup failed: %s", detail.decode(errors="replace")[:500])
            if os.path.exists(path + ".part"):
                os.remove(path + ".part")
            return False
        os.replace(path + ".part", path)
        for old in self._backup_files()[BACKUP_KEEP:]:
            os.remove(old)
        size_mb = os.path.getsize(path) / 1048576.0
        self.env["ir.config_parameter"].sudo().set_param(
            "ittify_kol.last_backup", f"{fields.Datetime.now()} UTC, {size_mb:.1f} MB")
        _logger.info("ITTIFY backup written: %s (%.1f MB)", os.path.basename(path), size_mb)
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
        return {"type": "ir.actions.act_url", "url": "/ittify/backup/latest", "target": "self"}
