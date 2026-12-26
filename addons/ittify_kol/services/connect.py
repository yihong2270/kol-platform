"""Creators sign in with TikTok, Instagram or YouTube to prove an account is theirs and share its official numbers.

Each platform needs its own app (see README, "Verified creators"). Without the keys the button isn't shown, and creators
prove it with a code in their bio instead.
"""
import logging
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests

from . import config, platforms

_logger = logging.getLogger(__name__)
TIMEOUT = 20
KEYS = {"tiktok": ("tiktok_client_key", "tiktok_client_secret"), "instagram": ("instagram_app_id", "instagram_app_secret"),
        "youtube": ("google_client_id", "google_client_secret")}


class ConnectError(Exception):
    pass


def ready(env):
    """The platforms whose sign-in is set up."""
    return [p for p, names in KEYS.items() if all(config.get(env, n) for n in names)]


def _keys(env, platform):
    return tuple(config.get(env, n) for n in KEYS[platform])


def _call(method, url, what, **kw):
    try:
        resp = requests.request(method, url, timeout=TIMEOUT, **kw)
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ConnectError(f"{what} could not be reached.") from exc
    error = data.get("error") if isinstance(data, dict) else None
    if resp.status_code >= 400 or (error and not (isinstance(error, dict) and error.get("code") in ("ok", 0))):
        _logger.warning("%s refused: %s", what, str(data)[:300])
        raise ConnectError(f"{what} said no. Try again in a minute.")
    return data


def start_url(env, platform, back, state):
    """Where to send the creator to sign in."""
    client, _secret = _keys(env, platform)
    if platform == "tiktok":
        return config.get(env, "tiktok_authorize_url") + "?" + urlencode({
            "client_key": client, "scope": "user.info.basic,user.info.profile,user.info.stats,video.list", "response_type": "code", "redirect_uri": back, "state": state})
    if platform == "instagram":
        return config.get(env, "instagram_authorize_url") + "?" + urlencode({
            "client_id": client, "redirect_uri": back, "response_type": "code", "scope": "instagram_business_basic,instagram_business_manage_insights", "state": state})
    return config.get(env, "google_authorize_url") + "?" + urlencode({
        "client_id": client, "redirect_uri": back, "response_type": "code", "scope": "https://www.googleapis.com/auth/youtube.readonly", "state": state, "prompt": "select_account"})


def finish(env, platform, code, back):
    """Swap the code for the account: {handle, external_id, followers ..., access, refresh, seconds}."""
    client, secret = _keys(env, platform)
    if platform == "tiktok":
        token = _call("POST", config.get(env, "tiktok_api") + "/v2/oauth/token/", "TikTok", data={
            "client_key": client, "client_secret": secret, "code": code, "grant_type": "authorization_code", "redirect_uri": back})
        return {**_tiktok_me(env, token.get("access_token")), "access": token.get("access_token"), "refresh": token.get("refresh_token"), "seconds": token.get("expires_in") or 86400}
    if platform == "instagram":
        short = _call("POST", config.get(env, "instagram_token_url"), "Instagram", data={
            "client_id": client, "client_secret": secret, "grant_type": "authorization_code", "redirect_uri": back, "code": code.split("#")[0]})
        short = (short.get("data") or [short])[0] if isinstance(short.get("data"), list) else short
        token = _call("GET", config.get(env, "instagram_api") + "/access_token", "Instagram", params={
            "grant_type": "ig_exchange_token", "client_secret": secret, "access_token": short.get("access_token")})
        return {**_instagram_me(env, token.get("access_token")), "access": token.get("access_token"), "refresh": "", "seconds": token.get("expires_in") or 5_184_000}
    token = _call("POST", config.get(env, "google_token_url"), "Google", data={
        "client_id": client, "client_secret": secret, "code": code, "grant_type": "authorization_code", "redirect_uri": back})
    data = _call("GET", config.get(env, "youtube_api_base") + "/channels", "YouTube", params={"part": "snippet,statistics", "mine": "true"},
                 headers={"Authorization": f"Bearer {token.get('access_token')}"})
    if not data.get("items"):
        raise ConnectError("That Google account has no YouTube channel.")
    item = data["items"][0]
    # The public key already reads YouTube's numbers, so nothing from Google is kept: this only proves whose channel it is.
    return {"handle": (item.get("snippet", {}).get("customUrl") or item["id"]).lstrip("@"), "external_id": item["id"],
            "followers": platforms._to_int(item.get("statistics", {}).get("subscriberCount")) or 0, "access": "", "refresh": "", "seconds": 0}


def renew(env, platform, access, refresh):
    """A fresh token before the old one runs out: (access, refresh, seconds)."""
    client, secret = _keys(env, platform)
    if platform == "tiktok":
        token = _call("POST", config.get(env, "tiktok_api") + "/v2/oauth/token/", "TikTok", data={
            "client_key": client, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh})
        return token.get("access_token"), token.get("refresh_token") or refresh, token.get("expires_in") or 86400
    token = _call("GET", config.get(env, "instagram_api") + "/refresh_access_token", "Instagram", params={"grant_type": "ig_refresh_token", "access_token": access})
    return token.get("access_token"), "", token.get("expires_in") or 5_184_000


# ---------------------------------------------------------------- official numbers

def _tiktok_me(env, access):
    data = _call("GET", config.get(env, "tiktok_api") + "/v2/user/info/", "TikTok", headers={"Authorization": f"Bearer {access}"},
                 params={"fields": "open_id,username,display_name,follower_count,likes_count,video_count,avatar_large_url"})
    user = (data.get("data") or {}).get("user") or {}
    if not user.get("username"):
        raise ConnectError("TikTok didn't share your username. Tick every box when it asks.")
    return {"handle": user["username"], "external_id": user.get("open_id") or "", "followers": user.get("follower_count") or 0,
            "total_likes": user.get("likes_count"), "posts_count": user.get("video_count"), "portrait": list(filter(None, [user.get("avatar_large_url")]))}


def _instagram_me(env, access):
    data = _call("GET", f"{config.get(env, 'instagram_api')}/{config.get(env, 'meta_graph_version')}/me", "Instagram",
                 params={"fields": "user_id,username,followers_count,media_count,profile_picture_url", "access_token": access})
    if not data.get("username"):
        raise ConnectError("Instagram didn't share your username. It needs a Creator or Business account.")
    return {"handle": data["username"], "external_id": str(data.get("user_id") or ""), "followers": data.get("followers_count") or 0, "posts_count": data.get("media_count"),
            "portrait": list(filter(None, [data.get("profile_picture_url")]))}


def read_account(env, platform, access):
    """The same shape as platforms.fetch_account(), from the creator's own sign-in."""
    if platform == "tiktok":
        me = _tiktok_me(env, access)
        data = _call("POST", config.get(env, "tiktok_api") + "/v2/video/list/", "TikTok", json={"max_count": 20}, headers={"Authorization": f"Bearer {access}"},
                     params={"fields": "id,title,video_description,create_time,share_url,view_count,like_count,comment_count,share_count,cover_image_url"})
        posts = [{"external_id": str(v.get("id")), "url": (v.get("share_url") or f"https://www.tiktok.com/@{me['handle']}/video/{v.get('id')}").split("?")[0],
                  "caption": v.get("video_description") or v.get("title") or "", "kind": "photo" if "/photo/" in (v.get("share_url") or "") else "reel", "cover": list(filter(None, [v.get("cover_image_url")])),
                  "posted_at": datetime.fromtimestamp(v["create_time"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if v.get("create_time") else None,
                  **platforms._metrics(v.get("view_count"), v.get("like_count"), v.get("comment_count"), v.get("share_count"))}
                 for v in (data.get("data") or {}).get("videos") or []]
    else:
        me = _instagram_me(env, access)
        data = _call("GET", f"{config.get(env, 'instagram_api')}/{config.get(env, 'meta_graph_version')}/me/media", "Instagram", params={
            "fields": "id,caption,permalink,timestamp,media_type,like_count,comments_count,media_url,thumbnail_url", "limit": 20, "access_token": access})
        posts = [{"external_id": m.get("id"), "url": m.get("permalink"), "caption": m.get("caption") or "", "posted_at": m.get("timestamp"),
                  "kind": platforms._instagram_kind(m.get("media_type"), m.get("permalink"), m.get("timestamp")), "cover": platforms.media_cover(m),
                  **platforms._metrics(None, m.get("like_count"), m.get("comments_count"))} for m in data.get("data") or []]
        for post in posts:  # what a Reel was watched stands nowhere else in what a sign-in gives
            post.update({k: v for k, v in instagram_insights(env, post["external_id"], access).items() if k in ("views", "shares", "saves")})
    return {"followers": me["followers"], "total_likes": me.get("total_likes"), "posts_count": me.get("posts_count"), "portrait": me["portrait"], "posts": posts}


def instagram_stories(env, access):
    """[{id, url, posted_at}] of the Stories that are up right now."""
    data = _call("GET", f"{config.get(env, 'instagram_api')}/{config.get(env, 'meta_graph_version')}/me/stories", "Instagram",
                 params={"fields": "id,permalink,timestamp", "access_token": access})
    return [{"id": s.get("id"), "url": s.get("permalink") or "", "posted_at": platforms.parse_time(s.get("timestamp"))} for s in data.get("data") or [] if s.get("id")]


def instagram_insights(env, media_id, access, story=False):
    """The numbers only the owner can see. Empty when Instagram has none for this post. A Story can't be saved, and has them for 24 hours."""
    try:
        data = _call("GET", f"{config.get(env, 'instagram_api')}/{config.get(env, 'meta_graph_version')}/{media_id}/insights", "Instagram",
                     params={"metric": "views,reach,shares" if story else "views,reach,saved,shares", "access_token": access})
    except ConnectError:
        return {}
    found = {}
    for row in data.get("data") or []:
        value = (row.get("total_value") or {}).get("value") if row.get("total_value") else ((row.get("values") or [{}])[0].get("value"))
        if value is not None:
            found["saves" if row.get("name") == "saved" else row.get("name")] = platforms._to_int(value)
    return found
