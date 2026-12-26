"""Does each outside service really work? For Settings, Connections.

A key that is filled in proves nothing. So every service is used once, the way the daily work uses it, and what came back is said in
words: a person can hold "@instagram, 702M followers" against the app on their phone. Keys are never shown or logged.
"""
import base64
import io
import logging
from collections import namedtuple

import requests

from . import ai, config, platforms, stripe, turnstile

_logger = logging.getLogger(__name__)

Service = namedtuple("Service", "key name use needs variables url first")
SERVICES = [Service(*row) for row in (
    ("stripe", "Stripe", "Brands pay online.", ("stripe_secret_key", "stripe_webhook_secret"),
     "STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET", "https://dashboard.stripe.com/apikeys", True),
    ("brevo", "Brevo", "Sends every email: offers, reminders, receipts.", (), "BREVO_API_KEY, EMAIL_FROM", "https://app.brevo.com/settings/keys/api", True),
    ("tikhub", "TikHub", "Reads Instagram, TikTok and XiaoHongShu: every creator's numbers, every post's, and finds new creators.", ("tikhub_api_key",),
     "TIKHUB_API_KEY", "https://tikhub.io", True),
    ("claude", "Claude", "Reads insight screenshots and briefs, tags creators, explains each match.", ("anthropic_api_key",),
     "ANTHROPIC_API_KEY", "https://platform.claude.com/settings/keys", True),
    ("youtube", "YouTube", "Reads YouTube channels and videos. Free.", ("youtube_api_key",),
     "YOUTUBE_API_KEY", "https://console.cloud.google.com/apis/library/youtube.googleapis.com", False),
    ("turnstile", "Turnstile", "Keeps bots off the sign-in and sign-up forms. Free.", ("turnstile_site_key", "turnstile_secret_key"),
     "TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY", "https://dash.cloudflare.com/?to=/:account/turnstile", False),
    ("whatsapp", "WhatsApp", "Offers and reminders to creators, next to the emails.", ("whatsapp_token", "whatsapp_phone_number_id"),
     "WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID", "https://developers.facebook.com/apps/", False),
    ("tiktok_login", "TikTok sign-in", "Creators prove their TikTok with one tap. Without it they put a code in their bio.", ("tiktok_client_key", "tiktok_client_secret"),
     "TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET", "https://developers.tiktok.com/apps/", False),
    ("instagram_login", "Instagram sign-in", "The same for Instagram, and their reach comes in without screenshots.", ("meta_app_id", "meta_app_secret", "instagram_config_id"),
     "META_APP_ID, META_APP_SECRET, INSTAGRAM_CONFIG_ID", "https://developers.facebook.com/apps/", False),
    ("google_login", "YouTube sign-in", "The same for YouTube.", ("google_client_id", "google_client_secret"),
     "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET", "https://console.cloud.google.com/apis/credentials", False),
    ("meta", "Instagram from Meta", "Instagram numbers for free instead of from TikHub, for business and creator accounts only.", ("meta_access_token", "meta_ig_user_id"),
     "META_ACCESS_TOKEN, META_IG_USER_ID", "https://developers.facebook.com/apps/", False),
)]
NAMES = {"instagram": "Instagram", "tiktok": "TikTok", "xhs": "XiaoHongShu", "youtube": "YouTube"}
SHOT = {"views": 12480, "likes": 913}


def added(env, service):
    """Its keys are filled in. That alone doesn't mean it works."""
    if service.key == "brevo":
        return bool(env["ir.mail_server"].sudo()._brevo_key())
    return all(config.get(env, key) for key in service.needs)


def run(env):
    """[(service, "ok" | "part" | "failed", what came back)] for everything that has its keys."""
    results = []
    for service in SERVICES:
        test = TESTS.get(service.key)
        if not test or not added(env, service):
            continue
        for call in test:
            try:
                state, words = call(env)
            except requests.RequestException as exc:
                state, words = "failed", f"{service.name} could not be reached ({type(exc).__name__})."
            except Exception as exc:  # noqa: BLE001 - whatever its type, somebody should read it
                state, words = "failed", getattr(call, "what", "") + (str(exc)[:300] or type(exc).__name__)
            _logger.info("InstaKOL connection %s: %s, %s", service.name, state, words)
            results.append((service.key, state, words))
    return results


def _platform(platform):
    def look(env):
        state, words = platforms.probe(env, platform)
        return state, f"{NAMES[platform]}: {words}"
    look.what = f"{NAMES[platform]}: "
    return look


def _picture():
    """An insight screen to try the reader on. Drawn small and blown up, so it needs no font files."""
    from PIL import Image, ImageDraw
    small = Image.new("RGB", (180, 110), "white")
    pen = ImageDraw.Draw(small)
    for line, words in enumerate(("Reel insights", f"Views      {SHOT['views']:,}", f"Likes      {SHOT['likes']}", "Comments   47", "Shares     12")):
        pen.text((12, 8 + line * 19), words, fill="black")
    out = io.BytesIO()
    small.resize((1080, 660), Image.LANCZOS).save(out, "PNG")
    return "image/png", base64.b64encode(out.getvalue()).decode()


def _claude(env):
    read = ai.read_screenshots(env, [_picture()], "instagram", "reel")
    got = {name: read.get(name) for name in SHOT}
    if got == SHOT:
        return "ok", f"It read a test screenshot right: {SHOT['views']:,} views, {SHOT['likes']} likes."
    return "part", f"It answers, but read {got['views']} views and {got['likes']} likes on a test screenshot that says {SHOT['views']:,} and {SHOT['likes']}."


def _brevo(env):
    server = env["ir.mail_server"].sudo()
    resp = requests.get("https://api.brevo.com/v3/account", headers={"api-key": server._brevo_key()}, timeout=20)
    if resp.status_code != 200:
        raise ValueError(f"Brevo {resp.status_code}: {resp.text[:200]}")
    sender = server._brevo_sender()
    if not sender:
        return "part", "The key is right, but there is no sender. Set EMAIL_FROM to an address you verified in Brevo."
    return "ok", f"The key is right. Emails go out as {sender}."


def _turnstile(env):
    """A made-up token must be refused because of the token, not because of our key."""
    codes = requests.post(config.get(env, "turnstile_verify_url") or turnstile.VERIFY, timeout=15,
                          data={"secret": config.get(env, "turnstile_secret_key"), "response": "test"}).json().get("error-codes") or []
    if "invalid-input-secret" in codes:
        raise ValueError("The secret key is wrong, so nobody is checked.")
    return "ok", "The secret key is right."


def _whatsapp(env):
    resp = requests.get(f"https://graph.facebook.com/{config.get(env, 'whatsapp_graph_version')}/{config.get(env, 'whatsapp_phone_number_id')}",
                        params={"fields": "verified_name,quality_rating"}, timeout=20, headers={"Authorization": f"Bearer {config.get(env, 'whatsapp_token')}"})
    if resp.status_code != 200:
        raise ValueError(f"WhatsApp {resp.status_code}: {resp.text[:200]}")
    who, wrong = resp.json().get("verified_name", "an unnamed number"), []
    for row in env["kol.booking"]._whatsapp_texts():
        if row["last"] and not row["last"]["ok"]:
            wrong.append(f"\"{row['label']}\": {row['last']['said']}")
    if wrong:
        return "part", f"The number works ({who}), but WhatsApp turned messages down. " + " ".join(wrong)[:400]
    return "ok", f"Messages go out as {who}. Each text has to be entered at Meta once: see Settings, WhatsApp."


def _stripe(env):
    return stripe.check(env, (env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/") + "/brand/stripe/webhook")


TESTS = {
    "stripe": (_stripe,), "brevo": (_brevo,), "claude": (_claude,), "turnstile": (_turnstile,), "whatsapp": (_whatsapp,),
    "tikhub": (_platform("instagram"), _platform("tiktok"), _platform("xhs")), "youtube": (_platform("youtube"),), "meta": (_platform("instagram"),),
}
