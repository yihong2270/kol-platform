"""Read API keys and settings.

Order: Odoo system parameter (KOL > Configuration > Settings), then an environment variable
(set on the hosting service, so keys never sit in the database), then the default below.
"""
import os

PREFIX = "ittify_kol."

DEFAULTS = {
    "meta_graph_version": "v25.0",
    "anthropic_model": "claude-haiku-5-5",
    "anthropic_version": "2023-06-01",
    "tikhub_base_url": "https://api.tikhub.io",
    # TikHub endpoint paths. Check them against https://api.tikhub.io before go-live:
    # TikHub renames endpoints from time to time. Responses are parsed by key name, not position.
    "tikhub_tiktok_profile_path": "/api/v1/tiktok/web/fetch_user_profile",
    "tikhub_tiktok_profile_param": "uniqueId",
    "tikhub_tiktok_post_path": "/api/v1/tiktok/web/fetch_post_detail",
    "tikhub_tiktok_post_param": "itemId",
    "tikhub_xhs_profile_path": "/api/v1/xiaohongshu/web/get_user_info",
    "tikhub_xhs_profile_param": "user_id",
    "tikhub_xhs_post_path": "/api/v1/xiaohongshu/web/get_note_info",
    "tikhub_xhs_post_param": "note_id",
    "tikhub_monthly_request_cap": "25000",
    "whatsapp_graph_version": "v25.0",
    "whatsapp_reminder_template": "insights_reminder",
    "whatsapp_template_language": "en",
    "screenshot_match_tolerance": "0.10",
    "default_markup": "30",
    # Self-serve brand channel
    "stripe_api_base": "https://api.stripe.com",
    "min_budget": "1000",
    "offer_hours": "48",
    "max_creators": "12",
}


ENV_VARS = {
    "anthropic_api_key": "ANTHROPIC_API_KEY",
    "youtube_api_key": "YOUTUBE_API_KEY",
    "tikhub_api_key": "TIKHUB_API_KEY",
    "meta_access_token": "META_ACCESS_TOKEN",
    "meta_ig_user_id": "META_IG_USER_ID",
    "whatsapp_token": "WHATSAPP_TOKEN",
    "whatsapp_phone_number_id": "WHATSAPP_PHONE_NUMBER_ID",
    "stripe_secret_key": "STRIPE_SECRET_KEY",
    "stripe_webhook_secret": "STRIPE_WEBHOOK_SECRET",
    "turnstile_site_key": "TURNSTILE_SITE_KEY",
    "turnstile_secret_key": "TURNSTILE_SECRET_KEY",
}


def get(env, key, default=None):
    value = env["ir.config_parameter"].sudo().get_param(PREFIX + key)
    if value in (None, False, "") and key in ENV_VARS:
        value = os.environ.get(ENV_VARS[key], "").strip()
    if value in (None, False, ""):
        return DEFAULTS.get(key, default)
    return value


def get_int(env, key, default=0):
    try:
        return int(get(env, key, default))
    except (TypeError, ValueError):
        return default


def get_float(env, key, default=0.0):
    try:
        return float(get(env, key, default))
    except (TypeError, ValueError):
        return default
