"""Public numbers from Instagram (Meta Business Discovery), YouTube Data API and TikHub (TikTok, XHS).

Each fetcher returns plain dicts so the models stay independent of any one provider.
Facebook has no public-numbers source here: Facebook figures come from KOL screenshots.
"""
import logging
import re
from datetime import date, datetime

import requests

from . import config

_logger = logging.getLogger(__name__)
TIMEOUT = 30


class PlatformError(Exception):
    pass


# ---------------------------------------------------------------- helpers

def _find_number(data, keys):
    """Search a nested JSON response for the first numeric value under any of `keys`."""
    stack = [data]
    while stack:
        item = stack.pop(0)
        if isinstance(item, dict):
            for key in keys:
                if key in item:
                    value = _to_int(item[key])
                    if value is not None:
                        return value
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return None


def _to_int(value):
    """Turn 1234, "1234", "1.2万", "3.4k" or "1,234" into an int."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "").lower()
        multipliers = {"万": 10_000, "w": 10_000, "千": 1_000, "k": 1_000, "m": 1_000_000, "亿": 100_000_000}
        for suffix, factor in multipliers.items():
            if text.endswith(suffix):
                try:
                    return int(float(text[: -len(suffix)]) * factor)
                except ValueError:
                    return None
        try:
            return int(float(text))
        except ValueError:
            return None
    return None


def _metrics(views=None, likes=None, comments=None, shares=None, saves=None):
    return {"views": views, "likes": likes, "comments": comments, "shares": shares, "saves": saves}


def engagement_rate(posts, followers):
    if not posts or not followers:
        return 0.0
    totals = [sum(p.get(k) or 0 for k in ("likes", "comments", "shares", "saves")) for p in posts]
    return round(100.0 * (sum(totals) / len(totals)) / followers, 2)


def median_views(posts):
    views = sorted(p["views"] for p in posts if p.get("views"))
    if not views:
        return 0
    mid = len(views) // 2
    return views[mid] if len(views) % 2 else (views[mid - 1] + views[mid]) // 2


# ---------------------------------------------------------------- Instagram

def _instagram(env, username, limit=15):
    token = config.get(env, "meta_access_token")
    ig_user = config.get(env, "meta_ig_user_id")
    if not token or not ig_user:
        raise PlatformError("Instagram is not connected yet, so numbers don't update by themselves.")
    version = config.get(env, "meta_graph_version")
    fields = (
        f"business_discovery.username({username})"
        f"{{followers_count,media_count,media.limit({limit})"
        "{id,permalink,timestamp,media_type,caption,like_count,comments_count,view_count}}"
    )
    resp = requests.get(
        f"https://graph.facebook.com/{version}/{ig_user}",
        params={"fields": fields, "access_token": token},
        timeout=TIMEOUT,
    )
    payload = resp.json()
    if resp.status_code != 200 or "error" in payload:
        raise PlatformError(f"Instagram: {payload.get('error', {}).get('message', resp.text)[:300]}")
    return payload.get("business_discovery", {})


def instagram_account(env, account):
    data = _instagram(env, account.handle.lstrip("@"))
    posts = []
    for media in (data.get("media") or {}).get("data", []):
        posts.append({
            "external_id": media.get("id"),
            "url": media.get("permalink"),
            "posted_at": media.get("timestamp"),
            "caption": media.get("caption"),
            **_metrics(media.get("view_count"), media.get("like_count"), media.get("comments_count")),
        })
    return {"followers": data.get("followers_count"), "posts": posts}


def instagram_post(env, post):
    data = instagram_account(env, post.account_id)
    wanted = _instagram_shortcode(post.url)
    for item in data["posts"]:
        if wanted and wanted == _instagram_shortcode(item["url"] or ""):
            return item
    raise PlatformError("Instagram: post not among the account's latest 15 posts, or the account is not Business/Creator.")


def _instagram_shortcode(url):
    match = re.search(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)", url or "")
    return match.group(1) if match else None


# ---------------------------------------------------------------- YouTube

def _youtube(env, path, params):
    key = config.get(env, "youtube_api_key")
    if not key:
        raise PlatformError("YouTube is not connected yet, so numbers don't update by themselves.")
    resp = requests.get(f"https://www.googleapis.com/youtube/v3/{path}", params={**params, "key": key}, timeout=TIMEOUT)
    payload = resp.json()
    if resp.status_code != 200:
        raise PlatformError(f"YouTube: {payload.get('error', {}).get('message', resp.text)[:300]}")
    return payload


def _youtube_video_stats(env, video_ids):
    if not video_ids:
        return []
    data = _youtube(env, "videos", {"part": "statistics,snippet", "id": ",".join(video_ids)})
    posts = []
    for item in data.get("items", []):
        stats = item.get("statistics", {})
        posts.append({
            "external_id": item["id"],
            "url": f"https://www.youtube.com/watch?v={item['id']}",
            "posted_at": item.get("snippet", {}).get("publishedAt"),
            "caption": item.get("snippet", {}).get("title"),
            **_metrics(_to_int(stats.get("viewCount")), _to_int(stats.get("likeCount")), _to_int(stats.get("commentCount"))),
        })
    return posts


def youtube_account(env, account):
    handle = account.handle if account.handle.startswith("@") else "@" + account.handle
    data = _youtube(env, "channels", {"part": "statistics,contentDetails", "forHandle": handle})
    if not data.get("items"):
        raise PlatformError(f"YouTube: no channel found for {handle}.")
    channel = data["items"][0]
    uploads = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    items = _youtube(env, "playlistItems", {"part": "contentDetails", "playlistId": uploads, "maxResults": 15})
    ids = [i["contentDetails"]["videoId"] for i in items.get("items", [])]
    return {
        "followers": _to_int(channel["statistics"].get("subscriberCount")),
        "external_id": channel["id"],
        "posts": _youtube_video_stats(env, ids),
    }


def youtube_post(env, post):
    match = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", post.url or "")
    if not match:
        raise PlatformError("YouTube: could not find a video ID in the link.")
    found = _youtube_video_stats(env, [match.group(1)])
    if not found:
        raise PlatformError("YouTube: video not found or private.")
    return found[0]


# ---------------------------------------------------------------- TikHub (TikTok, XHS)

def _tikhub(env, path_key, param_key, value):
    key = config.get(env, "tikhub_api_key")
    if not key:
        raise PlatformError("TikHub is not connected yet, so TikTok and XiaoHongShu numbers don't update by themselves.")
    _count_tikhub_request(env)
    base = config.get(env, "tikhub_base_url").rstrip("/")
    resp = requests.get(
        base + config.get(env, path_key),
        params={config.get(env, param_key): value},
        headers={"Authorization": f"Bearer {key}"},
        timeout=TIMEOUT,
    )
    try:
        payload = resp.json()
    except ValueError as exc:
        raise PlatformError(f"TikHub: unreadable response ({resp.status_code}).") from exc
    if resp.status_code != 200:
        raise PlatformError(f"TikHub {resp.status_code}: {str(payload)[:300]}")
    return payload


def _count_tikhub_request(env):
    """Hard monthly cap so TikHub spending can't pass the budget."""
    params = env["ir.config_parameter"].sudo()
    month_key = f"{config.PREFIX}tikhub_used_{date.today():%Y%m}"
    used = int(params.get_param(month_key, "0"))
    cap = config.get_int(env, "tikhub_monthly_request_cap", 25000)
    if used >= cap:
        raise PlatformError(f"TikHub monthly cap of {cap} requests reached.")
    params.set_param(month_key, str(used + 1))


def _tikhub_post_metrics(payload):
    return _metrics(
        views=_find_number(payload, ["playCount", "play_count", "view_count", "viewCount"]),
        likes=_find_number(payload, ["diggCount", "digg_count", "liked_count", "likedCount", "like_count"]),
        comments=_find_number(payload, ["commentCount", "comment_count", "comments_count"]),
        shares=_find_number(payload, ["shareCount", "share_count", "shared_count", "sharedCount"]),
        saves=_find_number(payload, ["collectCount", "collect_count", "collected_count", "collectedCount"]),
    )


def tiktok_account(env, account):
    payload = _tikhub(env, "tikhub_tiktok_profile_path", "tikhub_tiktok_profile_param", account.handle.lstrip("@"))
    return {"followers": _find_number(payload, ["followerCount", "follower_count"]), "posts": []}


def tiktok_post(env, post):
    match = re.search(r"/video/(\d+)", post.url or "")
    if not match:
        raise PlatformError("TikTok: could not find a video ID in the link. Use the full tiktok.com link.")
    payload = _tikhub(env, "tikhub_tiktok_post_path", "tikhub_tiktok_post_param", match.group(1))
    return {"external_id": match.group(1), "url": post.url, **_tikhub_post_metrics(payload)}


def xhs_account(env, account):
    payload = _tikhub(env, "tikhub_xhs_profile_path", "tikhub_xhs_profile_param", account.external_id or account.handle)
    return {"followers": _find_number(payload, ["fans", "fansCount", "follower_count", "followers"]), "posts": []}


def xhs_post(env, post):
    match = re.search(r"(?:explore|discovery/item|item)/([0-9a-f]{24})", post.url or "")
    note_id = match.group(1) if match else None
    if not note_id:
        raise PlatformError("XHS: could not find a note ID. Use the full xiaohongshu.com link.")
    payload = _tikhub(env, "tikhub_xhs_post_path", "tikhub_xhs_post_param", note_id)
    return {"external_id": note_id, "url": post.url, **_tikhub_post_metrics(payload)}


# ---------------------------------------------------------------- dispatch

ACCOUNT_FETCHERS = {
    "instagram": instagram_account,
    "youtube": youtube_account,
    "tiktok": tiktok_account,
    "xhs": xhs_account,
}
POST_FETCHERS = {
    "instagram": instagram_post,
    "youtube": youtube_post,
    "tiktok": tiktok_post,
    "xhs": xhs_post,
}


def fetch_account(env, account):
    fetcher = ACCOUNT_FETCHERS.get(account.platform)
    if not fetcher:
        raise PlatformError(f"{account.platform}: no public source; use KOL screenshots.")
    return fetcher(env, account)


def fetch_post(env, post):
    fetcher = POST_FETCHERS.get(post.platform)
    if not fetcher:
        raise PlatformError(f"{post.platform}: no public source; use KOL screenshots.")
    return fetcher(env, post)


def parse_time(value):
    if not value:
        return False
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=None)
        except (ValueError, TypeError):
            continue
    return False
