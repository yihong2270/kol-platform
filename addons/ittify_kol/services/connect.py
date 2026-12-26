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
KEYS = {"tiktok": ("tiktok_client_key", "tiktok_client_secret"), "instagram": ("meta_app_id", "meta_app_secret", "instagram_config_id"),
        "youtube": ("google_client_id", "google_client_secret")}


class ConnectError(Exception):
    """Its words are read by the creator."""


def ready(env):
    """The platforms whose sign-in is set up."""
    return [p for p, names in KEYS.items() if all(config.get(env, n) for n in names)]


def _keys(env, platform):
    return tuple(config.get(env, n) for n in KEYS[platform])


def _call(env, method, url, what, **kw):
    try:
        resp = requests.request(method, url, timeout=TIMEOUT, **kw)
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ConnectError(env._("%s can't be reached right now. Try again in a minute.", what)) from exc
    error = data.get("error") if isinstance(data, dict) else None
    if resp.status_code >= 400 or (error and not (isinstance(error, dict) and error.get("code") in ("ok", 0))):
        _logger.warning("%s refused: %s", what, str(data)[:300])
        raise ConnectError(env._("%s said no. Try again in a minute.", what))
    return data


def start_url(env, platform, back, state):
    """Where to send the creator to sign in."""
    client, _secret, *more = _keys(env, platform)
    if platform == "tiktok":
        return config.get(env, "tiktok_authorize_url") + "?" + urlencode({
            "client_key": client, "scope": "user.info.basic,user.info.profile,user.info.stats,video.list", "response_type": "code", "redirect_uri": back, "state": state})
    if platform == "instagram":  # what we ask for is written in the configuration at Meta, not in the address
        return config.get(env, "instagram_authorize_url") + "?" + urlencode({
            "client_id": client, "config_id": more[0], "redirect_uri": back, "response_type": "code", "state": state, "prompt": "login"})
    return config.get(env, "google_authorize_url") + "?" + urlencode({
        "client_id": client, "redirect_uri": back, "response_type": "code", "scope": "https://www.googleapis.com/auth/youtube.readonly", "state": state, "prompt": "select_account"})


def finish(env, platform, code, back):
    """Swap the code for what they shared: [{handle, link_id, followers ..., access, refresh, seconds}]. `link_id` is the account's number inside this sign-in, `external_id` the one
    everybody can see, and no seconds means that the key doesn't run out. Instagram can share more than one account at a time."""
    client, secret, *_more = _keys(env, platform)
    if platform == "tiktok":
        token = _call(env, "POST", config.get(env, "tiktok_api") + "/v2/oauth/token/", "TikTok", data={
            "client_key": client, "client_secret": secret, "code": code, "grant_type": "authorization_code", "redirect_uri": back})
        return [{**_tiktok_me(env, token.get("access_token")), "access": token.get("access_token"), "refresh": token.get("refresh_token"), "seconds": token.get("expires_in") or 86400}]
    if platform == "instagram":
        graph, asked = config.get(env, "instagram_api"), {"client_id": client, "client_secret": secret, "code": code.split("#")[0]}
        try:
            token = _call(env, "GET", graph + "/oauth/access_token", "Instagram", params={**asked, "redirect_uri": back})
        except ConnectError:  # Meta's other logins want the address again, the guide of this one leaves it out
            token = _call(env, "GET", graph + "/oauth/access_token", "Instagram", params=asked)
        access = token.get("access_token")
        shared = _call(env, "GET", graph + "/me/assigned_instagram_accounts", "Instagram", params={"fields": "id,username", "access_token": access}).get("data") or []
        if not shared:
            raise ConnectError(env._("No Instagram account was shared. Choose yours when Instagram asks. It has to be a Creator or Business account."))
        return [{**_instagram_me(env, access, one["id"]), "access": access, "refresh": "", "seconds": token.get("expires_in") or 0} for one in shared[:5]]
    token = _call(env, "POST", config.get(env, "google_token_url"), "Google", data={
        "client_id": client, "client_secret": secret, "code": code, "grant_type": "authorization_code", "redirect_uri": back})
    data = _call(env, "GET", config.get(env, "youtube_api_base") + "/channels", "YouTube", params={"part": "snippet,statistics", "mine": "true"},
                 headers={"Authorization": f"Bearer {token.get('access_token')}"})
    if not data.get("items"):
        raise ConnectError(env._("That Google account has no YouTube channel."))
    item = data["items"][0]
    # The public key already reads YouTube's numbers, so nothing from Google is kept: this only proves whose channel it is.
    return [{"handle": (item.get("snippet", {}).get("customUrl") or item["id"]).lstrip("@"), "external_id": item["id"], "link_id": item["id"],
             "followers": platforms._to_int(item.get("statistics", {}).get("subscriberCount")) or 0, "access": "", "refresh": "", "seconds": 0}]


def renew(env, platform, access, refresh):
    """A fresh token before the old one runs out: (access, refresh, seconds)."""
    client, secret, *_more = _keys(env, platform)
    if platform == "tiktok":
        token = _call(env, "POST", config.get(env, "tiktok_api") + "/v2/oauth/token/", "TikTok", data={
            "client_key": client, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh})
        return token.get("access_token"), token.get("refresh_token") or refresh, token.get("expires_in") or 86400
    token = _call(env, "GET", config.get(env, "instagram_api") + "/oauth/access_token", "Instagram", params={  # only when the configuration at Meta lets keys run out
        "grant_type": "fb_exchange_token", "client_id": client, "client_secret": secret, "set_token_expires_in_60_days": "true", "fb_exchange_token": access})
    return token.get("access_token"), "", token.get("expires_in") or 0


# ---------------------------------------------------------------- official numbers

def _tiktok_me(env, access):
    data = _call(env, "GET", config.get(env, "tiktok_api") + "/v2/user/info/", "TikTok", headers={"Authorization": f"Bearer {access}"},
                 params={"fields": "open_id,username,display_name,follower_count,likes_count,video_count,avatar_large_url"})
    user = (data.get("data") or {}).get("user") or {}
    if not user.get("username"):
        raise ConnectError(env._("TikTok didn't share your username. Tick every box when it asks."))
    return {"handle": user["username"], "link_id": user.get("open_id") or "", "followers": user.get("follower_count") or 0,
            "total_likes": user.get("likes_count"), "posts_count": user.get("video_count"), "portrait": list(filter(None, [user.get("avatar_large_url")]))}


def _instagram_me(env, access, who):
    data = _call(env, "GET", f"{config.get(env, 'instagram_api')}/{who}", "Instagram", params={"fields": "username,followers_count,media_count,profile_picture_url", "access_token": access})
    if not data.get("username"):
        raise ConnectError(env._("Instagram didn't share your username. It needs a Creator or Business account."))
    return {"handle": data["username"], "link_id": str(who), "followers": data.get("followers_count") or 0, "posts_count": data.get("media_count"),
            "portrait": list(filter(None, [data.get("profile_picture_url")]))}


def read_account(env, platform, access, who):
    """The same shape as platforms.fetch_account(), from the creator's own sign-in. `who` is the account's `link_id`."""
    if platform == "tiktok":
        me = _tiktok_me(env, access)
        data = _call(env, "POST", config.get(env, "tiktok_api") + "/v2/video/list/", "TikTok", json={"max_count": 20}, headers={"Authorization": f"Bearer {access}"},
                     params={"fields": "id,title,video_description,create_time,share_url,view_count,like_count,comment_count,share_count,cover_image_url"})
        posts = [{"external_id": str(v.get("id")), "url": (v.get("share_url") or f"https://www.tiktok.com/@{me['handle']}/video/{v.get('id')}").split("?")[0],
                  "caption": v.get("video_description") or v.get("title") or "", "kind": "photo" if "/photo/" in (v.get("share_url") or "") else "reel", "cover": list(filter(None, [v.get("cover_image_url")])),
                  "posted_at": datetime.fromtimestamp(v["create_time"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if v.get("create_time") else None,
                  **platforms._metrics(v.get("view_count"), v.get("like_count"), v.get("comment_count"), v.get("share_count"))}
                 for v in (data.get("data") or {}).get("videos") or []]
    else:
        me = _instagram_me(env, access, who)
        data = _call(env, "GET", f"{config.get(env, 'instagram_api')}/{who}/media", "Instagram", params={
            "fields": "id,caption,permalink,timestamp,media_type,like_count,comments_count,media_url,thumbnail_url", "limit": 20, "access_token": access})
        posts = [{"external_id": m.get("id"), "url": m.get("permalink"), "caption": m.get("caption") or "", "posted_at": m.get("timestamp"),
                  "kind": platforms._instagram_kind(m.get("media_type"), m.get("permalink"), m.get("timestamp")), "cover": platforms.media_cover(m),
                  **platforms._metrics(None, m.get("like_count"), m.get("comments_count"))} for m in data.get("data") or []]
        for post in posts:  # what a Reel was watched stands nowhere else in what a sign-in gives
            post.update({k: v for k, v in instagram_insights(env, post["external_id"], access).items() if k in ("views", "shares", "saves")})
    return {"handle": me["handle"], "followers": me["followers"], "total_likes": me.get("total_likes"), "posts_count": me.get("posts_count"), "portrait": me["portrait"], "posts": posts}


def instagram_stories(env, access, who):
    """[{id, url, posted_at}] of the Stories that are up right now."""
    data = _call(env, "GET", f"{config.get(env, 'instagram_api')}/{who}/stories", "Instagram",
                 params={"fields": "id,permalink,timestamp", "access_token": access})
    return [{"id": s.get("id"), "url": s.get("permalink") or "", "posted_at": platforms.parse_time(s.get("timestamp"))} for s in data.get("data") or [] if s.get("id")]


def instagram_insights(env, media_id, access, story=False):
    """The numbers only the owner can see. Empty when Instagram has none for this post. A Story can't be saved, and has them for 24 hours."""
    try:
        data = _call(env, "GET", f"{config.get(env, 'instagram_api')}/{media_id}/insights", "Instagram",
                     params={"metric": "views,reach,shares" if story else "views,reach,saved,shares", "access_token": access})
    except ConnectError:
        return {}
    found = {}
    for row in data.get("data") or []:
        value = (row.get("total_value") or {}).get("value") if row.get("total_value") else ((row.get("values") or [{}])[0].get("value"))
        if value is not None:
            found["saves" if row.get("name") == "saved" else row.get("name")] = platforms._to_int(value)
    return found
