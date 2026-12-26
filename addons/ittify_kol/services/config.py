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
    "anthropic_url": "https://api.anthropic.com/v1/messages",
    "tikhub_base_url": "https://api.tikhub.io",
    # TikHub paths, from its published API description (V5.3). It renames endpoints from time to time: each one can be
    # overridden with a system parameter. Responses are read by key name, not position.
    "tikhub_tiktok_profile_path": "/api/v1/tiktok/web/fetch_user_profile", "tikhub_tiktok_profile_param": "uniqueId",
    "tikhub_tiktok_posts_path": "/api/v1/tiktok/app/v3/fetch_user_post_videos_v3", "tikhub_tiktok_posts_param": "unique_id",
    "tikhub_tiktok_post_path": "/api/v1/tiktok/web/fetch_post_detail", "tikhub_tiktok_post_param": "itemId",
    "tikhub_tiktok_search_path": "/api/v1/tiktok/app/v3/fetch_user_search_result", "tikhub_tiktok_search_param": "keyword",
    "tikhub_xhs_profile_path": "/api/v1/xiaohongshu/app_v2/get_user_info", "tikhub_xhs_profile_param": "user_id",
    "tikhub_xhs_posts_path": "/api/v1/xiaohongshu/app_v2/get_user_posted_notes", "tikhub_xhs_posts_param": "user_id",
    "tikhub_xhs_post_path": "/api/v1/xiaohongshu/app_v2/get_image_note_detail", "tikhub_xhs_post_param": "note_id",
    "tikhub_xhs_video_path": "/api/v1/xiaohongshu/app_v2/get_video_note_detail", "tikhub_xhs_video_param": "note_id",
    "tikhub_xhs_search_path": "/api/v1/xiaohongshu/app_v2/search_users", "tikhub_xhs_search_param": "keyword",
    "tikhub_instagram_profile_path": "/api/v1/instagram/v2/fetch_user_info", "tikhub_instagram_profile_param": "username",
    "tikhub_instagram_posts_path": "/api/v1/instagram/v2/fetch_user_posts", "tikhub_instagram_posts_param": "username",
    "tikhub_instagram_reels_path": "/api/v1/instagram/v3/get_user_reels", "tikhub_instagram_reels_param": "username",  # all of them, 50 at a time
    "tikhub_instagram_post_path": "/api/v1/instagram/v2/fetch_post_info", "tikhub_instagram_post_param": "code_or_url",
    "tikhub_instagram_now_path": "/api/v1/instagram/v3/get_post_info_by_code", "tikhub_instagram_now_param": "code",  # the count at this moment: V2 can be days old
    "tikhub_instagram_search_path": "/api/v1/instagram/v2/search_users", "tikhub_instagram_search_param": "keyword",
    "youtube_api_base": "https://www.googleapis.com/youtube/v3",
    # Creators signing in with their platform (services/connect.py)
    "tiktok_authorize_url": "https://www.tiktok.com/v2/auth/authorize/", "tiktok_api": "https://open.tiktokapis.com",
    "instagram_authorize_url": "https://www.facebook.com/dialog/oauth", "instagram_api": "https://graph.facebook.com/v27.0",  # Meta's "Unified Login": the only one new apps get
    "google_authorize_url": "https://accounts.google.com/o/oauth2/v2/auth", "google_token_url": "https://oauth2.googleapis.com/token",
    "tikhub_monthly_request_cap": "25000",
    "whatsapp_graph_version": "v25.0", "whatsapp_api": "https://graph.facebook.com",
    "screenshot_match_tolerance": "0.10",
    "default_markup": "30",
    # Self-serve brand channel
    "stripe_api_base": "https://api.stripe.com",
    "min_budget": "1000",
    "offer_hours": "48",
    "look_hours": "24",  # after a yes: to read who it's for, and hand it back without it counting. 0: none
    "post_grace_days": "3",
    "pay_days": "14, 28",  # of every month; 31 is the last day
    "ad_extra": "20",  # %, for each 30 days a brand may run a post as an ad
    "quiet_extra": "20",  # %, for each 30 days a creator stays away from competitors
    "sales_kept": "20",  # %, of the commission a brand pays on sales: creators get the rest
    "views_share": "80",  # %, of a creator's usual views: what they promise when a brand pays by views
    "views_floor": "60",  # %, of the price: what is paid even when hardly anyone watched
    "identity_when": "yes",  # when creators show who they are: "yes" before their first yes, "pay" before their first payment, "off" never
    "identity_pass": "80",  # what passes by itself, of 100. Below it a campaign manager looks. 80: one stranger in 10,000 gets it
    "service_tax": "0",  # %, once the company is registered. It is inside the prices brands see
    "max_creators": "12",
    "brand_track_limit": "300",
    "contact_legal": "iMedia Asia",
    "team_mail": "1",
    "reach_daily": "40",  # emails a day to creators who aren't here yet, reminders included
    "brevo_url": "https://api.brevo.com/v3/smtp/email",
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
    "tiktok_client_key": "TIKTOK_CLIENT_KEY",
    "tiktok_client_secret": "TIKTOK_CLIENT_SECRET",
    "meta_app_id": "META_APP_ID",
    "meta_app_secret": "META_APP_SECRET",
    "instagram_config_id": "INSTAGRAM_CONFIG_ID",
    "google_client_id": "GOOGLE_CLIENT_ID",
    "google_client_secret": "GOOGLE_CLIENT_SECRET",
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


def contact(env):
    """Who runs this and how to reach them, as typed on the settings page. Empty parts don't show anywhere."""
    found = {key: (get(env, f"contact_{key}") or "").strip() for key in ("legal", "reg", "sst", "address", "email", "whatsapp")}
    digits = "".join(c for c in found["whatsapp"] if c.isdecimal())
    return {**found, "whatsapp": "6" + digits if digits.startswith("0") else digits}
