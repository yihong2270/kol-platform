"""Public numbers and talent search: Instagram (Meta Business Discovery, or TikHub), YouTube Data API, TikHub (TikTok, XHS).

Each fetcher returns plain dicts so the models stay independent of any one provider.
Facebook has no public-numbers source here: Facebook figures come from KOL screenshots.
"""
import logging
import re
from datetime import datetime, timezone

import requests

from . import config, usage

_logger = logging.getLogger(__name__)
TIMEOUT = 30


class PlatformError(Exception):
    """`retry` when it may well work tomorrow: the service was down or busy, and nothing is wrong with the account."""

    def __init__(self, message, retry=False):
        super().__init__(message)
        self.retry = retry


# ---------------------------------------------------------------- helpers

def _get(who, url, **kw):
    """(answer, its JSON). Whatever goes wrong on the way comes back as a PlatformError, never with the address: it holds the key."""
    try:
        resp = requests.get(url, timeout=TIMEOUT, **kw)
        return resp, resp.json()
    except requests.RequestException as exc:
        raise PlatformError(f"{who} could not be reached: {type(exc).__name__}.", retry=True) from exc
    except ValueError as exc:
        raise PlatformError(f"{who}: unreadable response ({resp.status_code}).", retry=True) from exc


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


def _find(data, keys, kind=str):
    """The first value of the wanted kind under any of `keys`, nearest to the top."""
    stack = [data]
    while stack:
        item = stack.pop(0)
        if isinstance(item, dict):
            for key in keys:
                if isinstance(item.get(key), kind) and item[key] != "":
                    return item[key]
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return None


def _rows(data, id_keys):
    """The first list of records that carry one of `id_keys`, directly or one level down (user, node, media ...)."""
    stack = [data]
    while stack:
        item = stack.pop(0)
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            hits = [row for row in item if isinstance(row, dict) and (
                any(row.get(k) for k in id_keys) or any(isinstance(v, dict) and any(v.get(k) for k in id_keys) for v in row.values()))]
            if hits:
                return hits
            stack.extend(item)
    return []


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
    resp, payload = _get("Instagram", f"https://graph.facebook.com/{version}/{ig_user}", params={"fields": fields, "access_token": token})
    if resp.status_code != 200 or "error" in payload:
        error = payload.get("error") or {}
        raise PlatformError(f"Instagram: {error.get('message', resp.text)[:300]}", retry=error.get("code") in (1, 2, 4, 17, 32, 613) or resp.status_code >= 500)
    return payload.get("business_discovery", {})


def instagram_account(env, account):
    if not (config.get(env, "meta_access_token") and config.get(env, "meta_ig_user_id")) and config.get(env, "tikhub_api_key"):
        handle = account.handle.lstrip("@")
        profile = _tikhub(env, "instagram_profile", handle)
        return {**_profile(profile), "posts": _tikhub_posts(_tikhub(env, "instagram_posts", handle), "instagram", handle)}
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
    return {"followers": data.get("followers_count"), "posts_count": data.get("media_count"), "posts": posts}


def instagram_post(env, post):
    if not (config.get(env, "meta_access_token") and config.get(env, "meta_ig_user_id")) and config.get(env, "tikhub_api_key"):
        payload = _tikhub(env, "instagram_post", post.url)
        return {"url": post.url, **_tikhub_post_metrics(payload), **_byline(payload)}
    if not post.account_id:
        raise PlatformError("Instagram: this creator has no Instagram account on file.")
    data = instagram_account(env, post.account_id)
    wanted = _instagram_shortcode(post.url)
    for item in data["posts"]:
        if wanted and wanted == _instagram_shortcode(item["url"] or ""):
            return item
    raise PlatformError("Instagram: post not among the account's latest 15 posts, or the account is not Business/Creator.")


def _byline(payload):
    """Who made a post and when, as TikHub gives it."""
    when = _find_number(payload, ["createTime", "create_time", "taken_at", "time", "timestamp"])
    if when and when > 10 ** 11:
        when //= 1000
    return {"who": _find(payload, ("uniqueId", "unique_id", "username")) or "", "who_id": _find(payload, ("user_id", "userid", "userId")) or "",
            "posted_at": _stamp(when) if when and when > 10 ** 9 else None}


def _stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _instagram_shortcode(url):
    match = re.search(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)", url or "")
    return match.group(1) if match else None


# ---------------------------------------------------------------- YouTube

def _youtube(env, path, params):
    key = config.get(env, "youtube_api_key")
    if not key:
        raise PlatformError("YouTube is not connected yet, so numbers don't update by themselves.")
    resp, payload = _get("YouTube", f"{config.get(env, 'youtube_api_base')}/{path}", params={**params, "key": key})
    if resp.status_code != 200:
        raise PlatformError(f"YouTube: {payload.get('error', {}).get('message', resp.text)[:300]}", retry=resp.status_code in (403, 429) or resp.status_code >= 500)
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
            "caption": item.get("snippet", {}).get("title"), "who_id": item.get("snippet", {}).get("channelId"),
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
        "posts_count": _to_int(channel["statistics"].get("videoCount")),
        "total_views": _to_int(channel["statistics"].get("viewCount")),
        "external_id": channel["id"],
        "posts": _youtube_video_stats(env, ids),
    }


def youtube_post(env, post):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|live/)([A-Za-z0-9_-]{11})", post.url or "")
    if not match:
        raise PlatformError("YouTube: could not find a video ID in the link.")
    found = _youtube_video_stats(env, [match.group(1)])
    if not found:
        raise PlatformError("YouTube: video not found or private.")
    return found[0]


# ---------------------------------------------------------------- TikHub (TikTok, XHS)

def _tikhub(env, what, value, **extra):
    """Call one TikHub endpoint. `what` names it in services/config.py, for example tiktok_profile."""
    key = config.get(env, "tikhub_api_key")
    if not key:
        raise PlatformError("TikHub is not connected yet, so TikTok and XiaoHongShu numbers don't update by themselves.")
    cap = config.get_int(env, "tikhub_monthly_request_cap", 25000)
    if usage.add(env, "tikhub") > cap:  # a hard stop, so spending can't pass the budget
        raise PlatformError(f"TikHub monthly cap of {cap} requests reached.")
    base = config.get(env, "tikhub_base_url").rstrip("/")
    try:
        resp = requests.get(base + config.get(env, f"tikhub_{what}_path"), params={config.get(env, f"tikhub_{what}_param"): value, **extra},
                            headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
        payload = resp.json()
    except requests.RequestException as exc:
        raise PlatformError(f"TikHub could not be reached: {type(exc).__name__}.", retry=True) from exc
    except ValueError as exc:
        raise PlatformError(f"TikHub: unreadable response ({resp.status_code}).", retry=True) from exc
    if resp.status_code != 200:
        raise PlatformError(f"TikHub {resp.status_code}: {str(payload)[:300]}", retry=resp.status_code in (402, 408, 429) or resp.status_code >= 500)
    return payload


def _tikhub_post_metrics(payload):
    return _metrics(
        views=_find_number(payload, ["playCount", "play_count", "ig_play_count", "view_count", "viewCount", "views_count", "video_view_count"]),
        likes=_find_number(payload, ["diggCount", "digg_count", "liked_count", "likedCount", "like_count", "likes"]),
        comments=_find_number(payload, ["commentCount", "comment_count", "comments_count"]),
        shares=_find_number(payload, ["shareCount", "share_count", "shared_count", "sharedCount", "reshare_count"]),
        saves=_find_number(payload, ["collectCount", "collect_count", "collected_count", "collectedCount", "save_count"]),
    )


def _profile(payload):
    return {
        "followers": _find_number(payload, ["followerCount", "follower_count", "fans", "fansCount", "followers_count", "followers"]),
        "posts_count": _find_number(payload, ["videoCount", "video_count", "aweme_count", "media_count", "note_count", "ndiscovery", "notes"]),
        "total_likes": _find_number(payload, ["heartCount", "heart_count", "total_favorited", "liked_and_collected", "liked"]),
    }


POST_LINK = {"tiktok": "https://www.tiktok.com/@{who}/video/{id}", "instagram": "https://www.instagram.com/p/{id}/",
             "xhs": "https://www.xiaohongshu.com/explore/{id}"}
POST_ID = {"tiktok": ("aweme_id", "id"), "instagram": ("code", "shortcode"), "xhs": ("note_id", "id")}


def _tikhub_posts(payload, platform, who, limit=20):
    """The latest posts with their likes, comments, shares, saves and views, whatever shape the answer has."""
    posts = []
    for row in _rows(payload, POST_ID[platform])[:limit]:
        ident = _find(row, POST_ID[platform], (str, int))
        when = _find_number(row, ["create_time", "createTime", "taken_at", "time", "timestamp"])
        if when and when > 10 ** 11:
            when //= 1000
        text = _find(row, ("desc", "text", "display_title", "title", "caption")) or ""
        posts.append({"external_id": str(ident), "url": POST_LINK[platform].format(who=who, id=ident), "caption": text,
                      "posted_at": _stamp(when) if when else None, **_tikhub_post_metrics(row)})
    return posts


def tiktok_account(env, account):
    handle = account.handle.lstrip("@")
    profile = _tikhub(env, "tiktok_profile", handle)
    return {**_profile(profile), "posts": _tikhub_posts(_tikhub(env, "tiktok_posts", handle, count=20, sort_type=0), "tiktok", handle)}


def tiktok_post(env, post):
    match = re.search(r"/(?:video|photo)/(\d+)", post.url or "")
    if not match:
        raise PlatformError("TikTok: could not find a video ID in the link. Use the full tiktok.com link.")
    payload = _tikhub(env, "tiktok_post", match.group(1))
    return {"external_id": match.group(1), "url": post.url, **_tikhub_post_metrics(payload), **_byline(payload), "who_id": ""}


def xhs_account(env, account):
    who = account.external_id or account.handle
    return {**_profile(_tikhub(env, "xhs_profile", who)), "posts": _tikhub_posts(_tikhub(env, "xhs_posts", who), "xhs", who)}


def xhs_post(env, post):
    match = re.search(r"(?:explore|discovery/item|item)/([0-9a-f]{24})", post.url or "")
    if not match:
        raise PlatformError("XHS: could not find a note ID. Use the full xiaohongshu.com link.")
    payload = _tikhub(env, "xhs_post", match.group(1))
    if _tikhub_post_metrics(payload)["likes"] is None:  # picture notes and video notes have separate addresses
        payload = _tikhub(env, "xhs_video", match.group(1))
    return {"external_id": match.group(1), "url": post.url, **_tikhub_post_metrics(payload), **_byline(payload), "who": ""}


# ---------------------------------------------------------------- finding new talent

def _found(platform, handle, external, name, followers, bio, verified=False, url=""):
    links = {"tiktok": f"https://www.tiktok.com/@{handle}", "instagram": f"https://www.instagram.com/{handle}/",
             "youtube": f"https://www.youtube.com/@{handle}", "xhs": f"https://www.xiaohongshu.com/user/profile/{external}"}
    return {"platform": platform, "handle": str(handle), "external_id": str(external or ""), "name": (name or handle)[:80], "followers": followers or 0,
            "bio": (bio or "")[:240], "verified": bool(verified), "url": url or links[platform]}


def _search_tikhub(env, platform, words):
    extra = {"tiktok": {"offset": 0, "count": 30}, "xhs": {"page": 1}, "instagram": {}}[platform]
    names = {"tiktok": ("unique_id", "uniqueId"), "instagram": ("username",), "xhs": ("user_id", "userid", "id")}[platform]
    found = []
    for row in _rows(_tikhub(env, f"{platform}_search", words, **extra), names):
        handle = _find(row, names)
        if not handle:
            continue
        external = handle if platform == "xhs" else _find(row, ("sec_uid", "secUid", "pk", "id"), (str, int))
        found.append(_found(platform, handle, external, _find(row, ("nickname", "full_name", "name")),
                            _find_number(row, ["follower_count", "followerCount", "fans", "followers"]),
                            _find(row, ("signature", "biography", "desc", "bio")), _find(row, ("is_verified", "verified"), bool)))
    return found


def _search_youtube(env, words):
    hits = _youtube(env, "search", {"part": "snippet", "type": "channel", "q": words, "regionCode": "MY", "maxResults": 25})
    ids = [i["id"]["channelId"] for i in hits.get("items", []) if i.get("id", {}).get("channelId")]
    if not ids:
        return []
    found = []
    for item in _youtube(env, "channels", {"part": "snippet,statistics", "id": ",".join(ids)}).get("items", []):
        snippet, stats = item.get("snippet", {}), item.get("statistics", {})
        handle = (snippet.get("customUrl") or item["id"]).lstrip("@")
        found.append(_found("youtube", handle, item["id"], snippet.get("title"), _to_int(stats.get("subscriberCount")), snippet.get("description"),
                            url=f"https://www.youtube.com/channel/{item['id']}"))
    return found


def can_search(env, platform):
    if platform == "youtube":
        return bool(config.get(env, "youtube_api_key"))
    return platform in ("tiktok", "instagram", "xhs") and bool(config.get(env, "tikhub_api_key"))


def search_talent(env, platform, words):
    """Public profiles that match the words, biggest first."""
    rows = _search_youtube(env, words) if platform == "youtube" else _search_tikhub(env, platform, words)
    seen, out = set(), []
    for row in sorted(rows, key=lambda r: -r["followers"]):
        if row["handle"].lower() not in seen:
            seen.add(row["handle"].lower())
            out.append(row)
    return out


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


def fetch_bio(env, account):
    """The words on a public profile, to look for a creator's code in."""
    handle = account.handle.lstrip("@")
    if account.platform == "youtube":
        found = _youtube(env, "channels", {"part": "snippet", "forHandle": f"@{handle}"} if not account.external_id else {"part": "snippet", "id": account.external_id})
        return (found.get("items") or [{}])[0].get("snippet", {}).get("description") or ""
    if account.platform == "instagram" and not config.get(env, "tikhub_api_key"):
        token, ig_user = config.get(env, "meta_access_token"), config.get(env, "meta_ig_user_id")
        if not token or not ig_user:
            raise PlatformError("Instagram is not connected yet.")
        _resp, payload = _get("Instagram", f"https://graph.facebook.com/{config.get(env, 'meta_graph_version')}/{ig_user}",
                              params={"fields": f"business_discovery.username({handle}){{biography}}", "access_token": token})
        return (payload.get("business_discovery") or {}).get("biography") or ""
    if account.platform not in ("tiktok", "instagram", "xhs"):
        raise PlatformError("Facebook pages can't be read automatically.")
    who = (account.external_id or handle) if account.platform == "xhs" else handle
    return _find(_tikhub(env, f"{account.platform}_profile", who), ("signature", "biography", "desc", "bio", "desc_text")) or ""


def parse_time(value):
    if not value:
        return False
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=None)
        except (ValueError, TypeError):
            continue
    return False
