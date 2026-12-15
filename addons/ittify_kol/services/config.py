"""Read API keys and settings from Odoo system parameters (Settings > ITTIFY KOL)."""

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
}


def get(env, key, default=None):
    value = env["ir.config_parameter"].sudo().get_param(PREFIX + key)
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
