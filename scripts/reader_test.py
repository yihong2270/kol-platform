#!/usr/bin/env python3
"""Do we read the right numbers out of what TikTok, Instagram, XiaoHongShu and Claude really send? No Odoo, no key and no network needed:

    python3 scripts/reader_test.py

The answers below have the layout of the real ones, with everything that sits next to the numbers we want. Most of it is there to
trip us up, and it once did: TikTok puts the creator's own totals (authorStats) right before the post's (stats), under the same names.
"""
import base64
import importlib.util
import io
import os
import re
import sys
import types
from datetime import datetime
from types import SimpleNamespace

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addons", "ittify_kol", "services")
package = types.ModuleType("services")
package.__path__ = [HERE]
sys.modules["services"] = package
for name in ("config", "usage", "platforms", "ai", "links", "sheet_reader"):
    spec = importlib.util.spec_from_file_location(f"services.{name}", os.path.join(HERE, f"{name}.py"))
    sys.modules[f"services.{name}"] = module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
config, usage, platforms, ai, sheet_reader = (sys.modules[f"services.{name}"] for name in ("config", "usage", "platforms", "ai", "sheet_reader"))

SETTINGS = {"tikhub_api_key": "test", "anthropic_api_key": "test"}
config.get = lambda env, key, default=None: SETTINGS.get(key, config.DEFAULTS.get(key, default))
usage.add = lambda env, service, calls=1, units=0: 1

answers, asked, bad = {}, [], []


class Answer:
    def __init__(self, status, body):
        self.status_code, self.body, self.text = status, body, str(body)

    def json(self):
        return self.body


def get(url, params=None, **kw):
    path = url.replace("https://api.tikhub.io", "")
    asked.append((path, dict(params or {})))
    status, body = answers.get(path, (404, {"detail": {"code": 404, "message": "Not Found"}}))
    return Answer(status(params) if callable(status) else status, body(params) if callable(body) else body)


platforms.requests = SimpleNamespace(get=get, RequestException=OSError)


def wrap(data, path="/x", **params):
    """TikHub's own wrapping, with the parameters we sent echoed back."""
    return {"code": 200, "request_id": "0f1c", "message": "Request successful. This request will incur a charge.", "support": "Discord", "time": "2026-12-23 04:14:11",
            "time_stamp": 1798000000, "time_zone": "America/Los_Angeles", "cache_url": "https://cache.tikhub.io/x", "router": path, "params": params, "data": data}


def say(what, data, status=200, **params):
    path = config.DEFAULTS[f"tikhub_{what}_path"]
    answers[path] = (status, wrap(data, path, **params) if status == 200 else data)


def check(name, good, seen=""):
    print(f"  {'ok  ' if good else 'FAIL'}  {name}" + (f"  ({seen})" if seen != "" and not good else ""))
    if not good:
        bad.append(name)


def fails(call):
    try:
        call()
    except (platforms.PlatformError, ai.AIError) as exc:
        return exc
    return None


def numbers(found):
    return tuple(found[k] for k in ("views", "likes", "comments", "shares", "saves"))


def account(platform, handle, external=""):
    return platforms.fetch_account(None, SimpleNamespace(platform=platform, handle=handle, external_id=external))


def post(platform, url, exact=False):
    return platforms.fetch_post(None, SimpleNamespace(platform=platform, url=url, account_id=None), exact)


print("TikTok")
clip = {
    "AIGCDescription": "", "CategoryType": 119, "IsHDBitrate": False, "author": {"UserStoryStatus": 0, "id": "71", "nickname": "Sugar", "secUid": "MS4", "signature": "KL", "uniqueId": "sugar", "createTime": 1500000000},
    "authorStats": {"diggCount": 65500, "followerCount": 23300, "followingCount": 0, "friendCount": 0, "heart": 74700, "heartCount": 74700, "videoCount": 77},
    "authorStatsV2": {"diggCount": "65500", "followerCount": "23300", "heartCount": "74700", "videoCount": "77"},
    "challenges": [{"id": "1", "title": "owlcity", "stats": {"videoCount": 5, "viewCount": 90000000}}], "collected": False, "contents": [{"desc": "Vegas"}],
    "createTime": "1680733358", "desc": "Vegas - see you this fall! #cocomoon", "digged": False, "id": "7218695166157385985", "music": {"id": "6", "title": "original sound", "playCount": 990000},
    "stats": {"collectCount": 27, "commentCount": 13, "diggCount": 508, "playCount": 11700, "shareCount": 2},
    "statsV2": {"collectCount": "27", "commentCount": "13", "diggCount": "508", "playCount": "11700", "repostCount": "0", "shareCount": "2"}, "video": {"duration": 12}}
say("tiktok_post", {"extra": {"logid": "2", "now": 1793691868000}, "itemInfo": {"itemStruct": clip}, "shareMeta": {"desc": "508 likes", "title": "sugar on TikTok"}, "statusCode": 0}, itemId="7218695166157385985")
link = "https://www.tiktok.com/@sugar/video/7218695166157385985"
found = post("tiktok", link)
check("the likes are the post's, not the creator's", found["likes"] == 508, found["likes"])
check("and so are the rest", numbers(found) == (11700, 508, 13, 2, 27), numbers(found))
check("who made it and when", (found["who"], found["posted_at"]) == ("sugar", "2023-04-05T22:22:38Z"), (found["who"], found["posted_at"]))
say("tiktok_post", {"extra": {}, "itemInfo": {}, "statusCode": 10204, "statusMsg": "item doesn't exist"})
gone = fails(lambda: post("tiktok", link))
check("a video that was taken down is said out loud", gone and "taken down" in str(gone) and not gone.retry, gone)
say("tiktok_profile", {"shareMeta": {"desc": "@sugar 23.3k Followers, 0 Following - Watch the latest video from sugar", "title": "sugar on TikTok"}, "statusCode": 0,
                       "userInfo": {"stats": {"diggCount": 1, "followerCount": 23300, "followingCount": 0, "heart": 74700, "heartCount": 74700, "videoCount": 77},
                                    "user": {"id": "71", "nickname": "Sugar", "secUid": "MS4", "signature": "KL mum of two. IK-7H2KQM", "uniqueId": "sugar", "createTime": 1500000000}}}, uniqueId="sugar")
say("tiktok_posts", {"aweme_list": [
    {"added_sound_music_info": {"id": 6, "title": "original sound", "user_count": 3}, "author": {"unique_id": "sugar", "follower_count": 23300, "total_favorited": 74700, "aweme_count": 77}, "aweme_id": f"72186951661573859{i:02d}",
     "create_time": 1680733358 - 86400 * i, "desc": f"Clip {i} #kecantikan", "music": {"id": 6, "title": "original sound"},
     "statistics": {"aweme_id": f"72186951661573859{i:02d}", "collect_count": 5, "comment_count": 13 + i, "digg_count": 500 + i, "download_count": 1, "play_count": 10000 + 1000 * i, "share_count": 2}} for i in range(5)], "has_more": 1, "max_cursor": 1})
found = account("tiktok", "@sugar")
check("the profile", (found["followers"], found["posts_count"], found["total_likes"]) == (23300, 77, 74700), found["followers"])
check("the latest posts, each with its own numbers", len(found["posts"]) == 5 and numbers(found["posts"][2]) == (12000, 502, 15, 2, 5), found["posts"][:1])
check("everything on TikTok is a video, unless it's pictures", [p["kind"] for p in platforms._tikhub_posts({"aweme_list": [{"aweme_id": "1", "image_post_info": None}, {"aweme_id": "2", "image_post_info": {"images": [{"uri": "x"}]}}]}, "tiktok", "sugar")] == ["reel", "photo"] and found["posts"][0]["kind"] == "reel")
check("their words and links", found["posts"][0]["caption"] == "Clip 0 #kecantikan" and found["posts"][0]["url"] == "https://www.tiktok.com/@sugar/video/7218695166157385900", found["posts"][0])
check("the bio, not the text TikTok shares the profile with", "IK-7H2KQM" in platforms.fetch_bio(None, SimpleNamespace(platform="tiktok", handle="sugar", external_id="")))
say("tiktok_search", {"user_list": [{"user_info": {"unique_id": "nurin.my", "nickname": "Nurin", "follower_count": 48200, "signature": "Beauty, KL", "sec_uid": "MS4a", "custom_verify": ""}, "items": None},
                                    {"user_info": {"unique_id": "aisyah", "nickname": "Aisyah", "follower_count": 91000, "signature": "", "sec_uid": "MS4b", "custom_verify": "verified"}}], "has_more": 1})
found = platforms.search_talent(None, "tiktok", "beauty malaysia")
check("a search, biggest first", [(r["handle"], r["followers"], r["bio"]) for r in found] == [("aisyah", 91000, ""), ("nurin.my", 48200, "Beauty, KL")], found)

print("Instagram")
person = {"pk": "25025320", "username": "lumi.my", "full_name": "Lumi", "is_verified": True, "follower_count": 672000, "following_count": 175, "media_count": 798, "biography": "Skincare. ik-7h2 kqm", "is_business": True}
say("instagram_profile", {"user": person}, username="lumi.my")
feed = [{"pk": str(i), "code": f"DUajw4Yk{i}", "media_type": 2 if i else 1, "taken_at": 1766400000 - 86400 * i, "user": {"username": "lumi.my", "pk": "25025320"}, "caption": {"text": f"Look {i}", "created_at": 1},
         "clips_metadata": {"music_info": {"title": "Song"}}, "like_count": 900 + i, "comment_count": 30 + i, **({"play_count": 12000 + i, "reshare_count": 4} if i else {})} for i in range(6)]
say("instagram_posts", {"items": feed, "pagination_token": "x"}, username="lumi.my")
found = account("instagram", "lumi.my")
check("the profile", (found["followers"], found["posts_count"]) == (672000, 798), found["followers"])
check("a reel has views, a picture doesn't", numbers(found["posts"][1]) == (12001, 901, 31, 4, None) and found["posts"][0]["views"] is None, found["posts"][:2])
check("their words", found["posts"][1]["caption"] == "Look 1", found["posts"][1]["caption"])
check("the bio code, whatever spaces they put in", "ik-7h2kqm" in platforms.fetch_bio(None, SimpleNamespace(platform="instagram", handle="lumi.my", external_id="")).replace(" ", ""))
link = "https://www.instagram.com/reel/DUajw4YkorV/"
reel = {"code": "DUajw4YkorV", "taken_at": 1766400000, "user": {"username": "lumi.my", "pk": "25025320"}, "caption": {"text": "Glow", "user": {"username": "lumi.my"}}, "like_count": 812, "comment_count": 44, "play_count": 15400,
        "coauthor_producers": [{"username": "brand.my"}], "preview_comments": [{"comment_like_count": 3, "text": "nice"}], "carousel_media": None}
say("instagram_post", reel, code_or_url=link)
found = post("instagram", link)
check("a post by itself", numbers(found) == (15400, 812, 44, None, None) and found["who"] == "lumi.my", found)
say("instagram_now", {"items": [{"id": "1", "code": "DUajw4YkorV", "media_type": 2, "taken_at": 1766400000, "user": {"username": "lumi.my"}, "like_count": 990, "comment_count": 51, "view_count": None, "caption": {"text": "Glow"}}]}, code="DUajw4YkorV")
asked.clear()
check("the cheap count on an ordinary day", numbers(post("instagram", link)) == (15400, 812, 44, None, None) and len(asked) == 1, asked)
check("the count of this moment when it matters, and the views only the other one has", numbers(post("instagram", link, exact=True)) == (15400, 990, 51, None, None), post("instagram", link, exact=True))
check("asked for by its short code", asked[-1] == ("/api/v1/instagram/v3/get_post_info_by_code", {"code": "DUajw4YkorV"}), asked[-1])
say("instagram_now", {"detail": {"message": "busy"}}, status=503)
check("no exact count today: the other one is kept", numbers(post("instagram", link, exact=True)) == (15400, 812, 44, None, None))
say("instagram_post", {**reel, "like_and_view_counts_disabled": True, "like_count": 3})
found = post("instagram", link)
check("hidden likes stay unknown, not three", found["likes"] is None and found["comments"] == 44, found)
check("and don't pull down how engaged people are", platforms.engagement_rate([{"likes": None, "comments": 1}, {"likes": 90, "comments": 10}], 1000) == 10.0)
say("instagram_profile", {"user": {"biography": "Hi", "edge_followed_by": {"count": 5120}, "edge_owner_to_timeline_media": {"count": 61, "edges": []}}})
say("instagram_posts", {"items": []})
found = account("instagram", "lumi.my")
check("the other way Instagram counts", (found["followers"], found["posts_count"], found["posts"]) == (5120, 61, []), found)
say("instagram_search", {"items": [{"username": "ayu.kl", "full_name": "Ayu", "is_verified": False, "pk": "9"}]})
check("a search", platforms.search_talent(None, "instagram", "ayu")[0]["url"] == "https://www.instagram.com/ayu.kl/")

say("instagram_posts", {"items": [{"code": "BsOGulcndj-", "like_count": 5, "user": {"username": "lumi.my"}, **extra} for extra in (
    {"media_type": 2, "product_type": "clips"}, {"media_type": 8, "product_type": "carousel_container", "carousel_media": [{"media_type": 2}]}, {"media_type": 2, "product_type": "feed"}, {"media_type": 1}, {"is_video": False}, {})]})
found = platforms._tikhub_posts(platforms._tikhub(None, "instagram_posts", "lumi.my"), "instagram", "lumi.my")
check("what each post is: a Reel, pictures, a video from before there were Reels, a picture, a picture, no idea", [p["kind"] for p in found] == ["reel", "photo", "video", "photo", "photo", None], [p["kind"] for p in found])
check("a post without a date has one in its short code: the egg everybody liked is from January 2019", found[0]["posted_at"] == "2019-01-04T17:05:45Z", found[0]["posted_at"])
check("a video since July 2022 is a Reel", [p["kind"] for p in platforms._tikhub_posts({"items": feed}, "instagram", "lumi.my")][:2] == ["photo", "reel"])

print("All their Reels, page by page")
CODES = platforms.LETTERS


def code(day):
    """The short code Instagram gives a post on that day after New Year 2024."""
    number, text = (1704067200000 + 86400000 * day - 1314220021721) << 23, ""
    while number:
        number, rest = divmod(number, 64)
        text = CODES[rest] + text
    return text


def reels_page(params):
    """110 Reels, the newest first, and the oldest once more on top because it's pinned. No dates: this list has none."""
    start = int(params.get("after") or 0)
    rows = [{"code": code(day), "pk": str(day), "like_count": 10 + day, "comment_count": 2, "play_count": 1000 * (day + 1), "caption": {"text": f"Reel {day}"}, "user": {"username": "lumi.my"}, "image_versions2": {"candidates": [{"url": "x"}]},
             "video_versions": [{"id": "v", "url": "x"}]} for day in range(109 - start, max(59 - start, -1), -1)]
    pinned = [{**rows[0], "code": code(0), "play_count": 1000, "caption": {"text": "Reel 0"}}] if not start else []
    return wrap({"edges": [{"cursor": "c", "node": {"__typename": "XDTClipsItem", "media": row}} for row in pinned + rows], "page_info": {"has_next_page": start < 100, "end_cursor": str(start + 50), "has_previous_page": False}})


def everything(platform, handle="lumi.my", since=None):
    return platforms.everything(None, SimpleNamespace(platform=platform, handle=handle, external_id=""), since)


platforms.AGAIN = (0, 0)
answers[config.DEFAULTS["tikhub_instagram_reels_path"]] = (200, reels_page)
asked.clear()
found, whole = everything("instagram")
check("all of them, each once, in three calls", (len(found), whole, len(asked)) == (110, True, 3), (len(found), whole, len(asked)))
check("asked for 50 at a time, from where the last page ended", [a[1] for a in asked] == [{"username": "lumi.my", "first": 50}, {"username": "lumi.my", "first": 50, "after": "50"}, {"username": "lumi.my", "first": 50, "after": "100"}], asked)
newest = next(p for p in found if p["caption"] == "Reel 109")
check("each with its views, its link and its day", (newest["views"], newest["kind"], newest["url"], newest["posted_at"]) == (110000, "reel", f"https://www.instagram.com/p/{code(109)}/", "2024-04-19T00:00:00Z"), newest)
platforms.MOST_PAGES, keep = 2, platforms.MOST_PAGES
found, whole = everything("instagram")
check("somebody with more pages than we turn: we say so", (len(found), whole) == (101, False), (len(found), whole))
platforms.MOST_PAGES = keep
asked.clear()
found, whole = everything("instagram", since=datetime(2024, 4, 1))
check("those since a day: no further back than that", (len(asked), found[0]["caption"], len(found)) == (1, "Reel 0", 51), (len(asked), len(found)))
hiccups = [503, 503]
answers[config.DEFAULTS["tikhub_instagram_reels_path"]] = (lambda params: hiccups.pop() if params.get("after") == "50" and hiccups else 200, reels_page)
asked.clear()
found, whole = everything("instagram")
check("a page that didn't come is asked for again, and nothing before it is lost", (len(found), whole, len(asked)) == (110, True, 5), (len(found), whole, len(asked)))


def pinned_page(params):
    """A hundred Reels, and the three oldest pinned: they come on top, and once more at the end, where there's nothing else."""
    start, row = int(params.get("after") or 0), reels_page({"after": 10})["data"]["edges"] + reels_page({"after": 60})["data"]["edges"]
    rows = (row[-3:] + row)[start:start + 50]
    return wrap({"edges": rows, "page_info": {"has_next_page": start < 100, "end_cursor": str(start + 50), "has_previous_page": False}})


answers[config.DEFAULTS["tikhub_instagram_reels_path"]] = (200, pinned_page)
found, whole = everything("instagram")
check("a last page with nothing but pinned ones isn't the same page again", (len(found), whole) == (100, True), (len(found), whole))
usage.add, counted = (lambda env, service, calls=1, units=0: 12_500), usage.add
asked.clear()
check("half of the month is used: the rest is for the posts people are paid for", "Half of" in str(fails(lambda: everything("instagram"))) and not asked, asked)
check("those that came since the last count are part of reading an account", len(everything("instagram", since=datetime(2024, 4, 1))[0]) >= 47 and len(asked) == 1, len(asked))
usage.add = counted
say("instagram_reels", {"edges": [], "page_info": {"has_next_page": False, "end_cursor": None}})
check("nobody has to have Reels", everything("instagram") == ([], True))
say("instagram_reels", {"detail": {"message": "busy"}}, status=503)
check("half a count is no count", fails(lambda: everything("instagram")).retry)
stuck = reels_page({})
answers[config.DEFAULTS["tikhub_instagram_reels_path"]] = (200, stuck)
asked.clear()
check("a list that never moves on is an error after three calls, not a number", "twice" in str(fails(lambda: everything("instagram"))) and len(asked) == 3, len(asked))
check("TikTok says it by itself, so it isn't counted", "one by one" in str(fails(lambda: everything("tiktok"))) and not platforms.can_count(None, "tiktok"))

print("Pictures")
before = dict(answers)


def pic(name, kind="jpg"):
    return f"https://scontent.cdninstagram.com/v/t51.71878-15/{name}_n.{kind}?stp=dst-jpg_e15&oh=00_AfA&oe=695A0000"


maker = {"username": "lumi.my", "follower_count": 5120, "profile_pic_url": pic("me-small"), "hd_profile_pic_url_info": {"url": pic("me"), "width": 1080, "height": 1080}, "hd_profile_pic_versions": [{"url": pic("me-320"), "width": 320, "height": 320}]}
cover = {"candidates": [{"width": 1080, "height": 1920, "url": pic("big")}, {"width": 640, "height": 1136, "url": pic("right")}, {"width": 240, "height": 426, "url": pic("small")}, {"width": 640, "height": 640, "url": pic("square")}]}
shown = [
    {"code": "DUajw4YkA", "taken_at": 1766400000, "product_type": "clips", "user": maker, "image_versions2": cover, "clips_metadata": {"music_info": {"music_asset_info": {"cover_artwork_uri": pic("song")}}}},
    {"code": "DUajw4YkB", "taken_at": 1766400000, "media_type": 1, "user": maker, "image_versions": {"additional_items": {"first_frame": {"url": pic("frame"), "width": 640}}, "items": cover["candidates"]}, "thumbnail_url": pic("thumb")},
    {"code": "DUajw4YkC", "taken_at": 1766400000, "media_type": 8, "user": maker, "coauthor_producers": [maker], "carousel_media": [{"image_versions2": {"candidates": [{"width": 1080, "height": 1350, "url": pic("first")}]}}, {"image_versions2": cover}]},
    {"code": "DUajw4YkD", "taken_at": 1766400000, "media_type": 2, "user": maker, "display_uri": None, "thumbnail_url": pic("only")},
    {"code": "DUajw4YkE", "taken_at": 1766400000, "media_type": 1, "user": maker}]
say("instagram_profile", {"user": maker})
say("instagram_posts", {"items": shown})
found = account("instagram", "lumi.my")
check("the cover of a Reel: big enough, then the bigger one, never the square cut", found["posts"][0]["cover"] == [pic("right"), pic("big"), pic("small")], found["posts"][0]["cover"])
check("the other way Instagram names it", found["posts"][1]["cover"] == found["posts"][0]["cover"], found["posts"][1]["cover"])
check("the first of several, one by its address alone, and none from somebody's photo", [p["cover"] for p in found["posts"][2:]] == [[pic("first")], [pic("only")], []], [p["cover"] for p in found["posts"][2:]])
check("their own photo", found["portrait"] == [pic("me")], found["portrait"])
tok = "https://p16-sign-sg.tiktokcdn.com/tos-alisg-p-0037/abc~tplv-tiktokx-origin{}?x-expires=1766500000&x-signature=xyz"
clip = {"aweme_id": "7218695166157385900", "create_time": 1766400000, "music": {"cover_large": {"url_list": [tok.format(".song")]}}, "author": {"avatar_thumb": {"url_list": [tok.format(".me")]}}}
found = platforms._tikhub_posts({"aweme_list": [
    {**clip, "video": {"cover": {"url_list": [tok.format(".cover.jpeg")], "width": 720, "height": 720}, "origin_cover": {"url_list": [tok.format(".heic"), tok.format(".webp"), tok.format(".jpeg")], "width": 360, "height": 640}}},
    {**clip, "aweme_id": "2", "video": {"cover": {"url_list": [tok.format(".cover.jpeg")]}, "origin_cover": {"url_list": [tok.format(".heic")]}}},
    {**clip, "aweme_id": "3", "video": {"cover": {"url_list": [tok.format(".still.jpeg")]}}, "image_post_info": {"images": [{"display_image": {"url_list": [tok.format(".one.jpeg")], "width": 1080, "height": 1440}}, {"display_image": {"url_list": [tok.format(".two.jpeg")]}}]}},
    {**clip, "aweme_id": "4", "video": {"originCover": tok.format(".web.jpeg"), "cover": tok.format(".web-cut.jpeg")}}]}, "tiktok", "sugar")
check("TikTok: the whole picture, without the format nobody can open", found[0]["cover"] == [tok.format(".webp"), tok.format(".jpeg")] and found[1]["cover"] == [tok.format(".cover.jpeg")], [p["cover"] for p in found[:2]])
check("the first of its pictures, and the way the web says it", [p["cover"] for p in found[2:]] == [[tok.format(".one.jpeg")], [tok.format(".web.jpeg")]], [p["cover"] for p in found[2:]])
check("a photo on TikTok, however it comes", platforms.picture_links({"userInfo": {"user": {"avatarThumb": tok.format(".s"), "avatarLarger": tok.format(".l")}}}, platforms.PORTRAIT["tiktok"], post=False) == [tok.format(".l")]
      and platforms.picture_links({"user": {"avatar_larger": {"url_list": [tok.format(".heic"), tok.format(".jpeg")]}}}, platforms.PORTRAIT["tiktok"], post=False) == [tok.format(".jpeg")])
red = "http://sns-na-i3.xhscdn.com/notes_pre_post/1040g3k8{}?imageView2/2/w/576/format/{}/q/46&sign=abc&t=695A"
found = platforms._tikhub_posts({"notes": [{"id": f"65{i:022d}", "type": "normal", "create_time": 1766400000, "images_list": [{"url": red.format(name, kind), "width": 1242, "height": 1660, "fileid": "x"}, {"url": red.format("second", "jpg")}], "user": {"userid": "61b", "images": red.format("me", "jpg")}}
                                           for i, (name, kind) in enumerate((("a", "jpg"), ("b", "heif")))]}, "xhs", "61b")
check("XiaoHongShu: the first picture, asked for in a format we can open", [p["cover"] for p in found] == [[red.format("a", "jpg")], [red.format("b", "webp")]], [p["cover"] for p in found])
check("a photo there", platforms.picture_links({"data": {"images": red.format("me", "jpg"), "nickname": "小红"}}, platforms.PORTRAIT["xhs"], post=False) == [red.format("me", "jpg")])
answers.clear()
answers.update(before)

print("Instagram from Meta")
SETTINGS.update(meta_access_token="test", meta_ig_user_id="17841405309211844")
meta = f"https://graph.facebook.com/{config.DEFAULTS['meta_graph_version']}/17841405309211844"
MEDIA = [{"id": f"1800{i}", "permalink": f"https://www.instagram.com/{'reel' if i % 2 == 0 else 'p'}/C{i}/", "timestamp": f"2026-0{9 - i}-01T04:00:00+0000", "media_type": ("VIDEO", "IMAGE", "VIDEO", "CAROUSEL_ALBUM")[i % 4], "caption": f"Post {i}",
          "like_count": 50 + i, "comments_count": 4, **({"view_count": 9000 + i, "thumbnail_url": pic(f"cover{i}"), "media_url": pic(f"video{i}", "mp4")} if i % 2 == 0 else {"media_url": pic(f"photo{i}")})} for i in range(8)]
MEDIA += [{"id": "18009", "permalink": "https://www.instagram.com/p/C9/", "timestamp": "2021-03-01T04:00:00+0000", "media_type": "VIDEO", "caption": "Before Reels", "like_count": 9, "comments_count": 1}]


def discovery(params):
    start = int((re.search(r"after\((\d+)\)", params["fields"]) or [0, 0])[1])
    size = 4 if "limit(50)" in params["fields"] else 15
    return {"business_discovery": {"followers_count": 5120, "media_count": 9, "biography": "Hi", "media": {"data": MEDIA[start:start + size], "paging": {"cursors": {"before": str(start), "after": str(start + size)}}}, "id": "1"}, "id": "17841405309211844"}


answers[meta] = (200, discovery)
found = account("instagram", "lumi.my")
check("a Reel is a VIDEO there, and so is a video from before", [p["kind"] for p in found["posts"]] == ["reel", "photo"] * 4 + ["video"] and numbers(found["posts"][0]) == (9000, 50, 4, None, None), [p["kind"] for p in found["posts"]])
check("the picture of a video isn't the video", [p["cover"] for p in found["posts"][:2] + found["posts"][-1:]] == [[pic("cover0")], [pic("photo1")], []], [p["cover"] for p in found["posts"][:2]])
answers[meta] = (lambda params: 200 if "thumbnail_url" not in params["fields"] else 400, lambda params: discovery(params) if "thumbnail_url" not in params["fields"] else {"error": {"message": "(#100) Tried accessing nonexisting field (thumbnail_url)", "code": 100}})
found = account("instagram", "lumi.my")
check("should it keep the pictures to itself, the numbers still come", (len(found["posts"]), found["followers"], found["posts"][0]["views"]) == (9, 5120, 9000), found["followers"])
her = SimpleNamespace(platform="instagram", handle="lumi.my", external_id="")
answers[meta] = (200, {"business_discovery": {"profile_picture_url": pic("me"), "id": "1"}, "id": "17841405309211844"})
asked.clear()
check("her photo is asked for by itself", platforms.portrait(None, her) == [pic("me")] and asked[0][1]["fields"] == "business_discovery.username(lumi.my){profile_picture_url}", asked)
answers[meta] = (400, {"error": {"message": "(#10) Application does not have permission for this action", "code": 10}})
check("and a no costs nothing else", platforms.portrait(None, her) == [])
answers[meta] = (200, discovery)
asked.clear()
found, whole = everything("instagram")
check("all of it, until a page comes back empty", (len(found), sum(p["kind"] == "reel" for p in found), whole, len(asked)) == (9, 4, True, 4), (len(found), whole, len(asked)))
check("the next page is asked for inside the brackets", ".limit(50).after(4){id,permalink" in asked[1][1]["fields"] and ".after" not in asked[0][1]["fields"], asked[1][1]["fields"])
answers[meta] = (400, {"error": {"message": "(#110) Business account not found", "code": 110}})
check("a personal account can't be read there", "not found" in str(fails(lambda: everything("instagram"))))
for name in ("meta_access_token", "meta_ig_user_id"):
    SETTINGS.pop(name)

print("YouTube")
SETTINGS["youtube_api_key"] = "test"
tube = config.DEFAULTS["youtube_api_base"]
CLIPS = {  # (length, wide, high, day)
    "short000001": ("PT58S", 562, 1000, "2026-11-02"), "short000002": ("PT2M41S", 562, 1000, "2026-10-02"), "square00001": ("PT3M1S", 1000, 1000, "2026-09-02"), "wide0000001": ("PT45S", 1000, 562, "2026-08-02"),
    "long0000001": ("PT12M4S", 1000, 562, "2026-07-02"), "before00001": ("PT2M41S", 562, 1000, "2024-03-02"), "stream00001": ("P0D", None, None, "2026-12-02"), "hours000001": ("PT1H0M2S", 562, 1000, "2026-05-02"), "noshape0001": ("PT50S", None, None, "2026-04-02")}
answers[f"{tube}/channels"] = (200, {"items": [{"id": "UC1", "snippet": {"description": "Food", "thumbnails": {"default": {"url": "https://yt3.ggpht.com/ytc/abc=s88", "width": 88, "height": 88}, "medium": {"url": "https://yt3.ggpht.com/ytc/abc=s240", "width": 240, "height": 240}, "high": {"url": "https://yt3.ggpht.com/ytc/abc=s800", "width": 800, "height": 800}}}, "statistics": {"subscriberCount": "92000", "videoCount": "9", "viewCount": "1"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
answers[f"{tube}/playlistItems"] = (200, lambda params: {"items": [{"contentDetails": {"videoId": key}} for key in list(CLIPS)[int(params.get("pageToken") or 0):][:5 if params["maxResults"] == 50 else 15]], **({"nextPageToken": "5"} if params["maxResults"] == 50 and not params.get("pageToken") else {})})
answers[f"{tube}/videos"] = (200, lambda params: {"items": [{"id": key, "snippet": {"title": key, "publishedAt": f"{CLIPS[key][3]}T04:00:00Z", "channelId": "UC1", "thumbnails": {
                                                             "medium": {"url": f"https://i.ytimg.com/vi/{key}/mqdefault.jpg", "width": 320, "height": 180}, "high": {"url": f"https://i.ytimg.com/vi/{key}/hqdefault.jpg"}, **({"maxres": {"url": f"https://i.ytimg.com/vi/{key}/maxresdefault.jpg"}} if key[-1] == "1" else {}),
                                                             **({"shortsAspectRatio": {"url": f"https://i.ytimg.com/vi/{key}/chosen.jpg", "width": 1080, "height": 1920}} if key == "short000002" else {})}}, "contentDetails": {"duration": CLIPS[key][0]}, "statistics": {"viewCount": "700", "likeCount": "30", "commentCount": "2"},
                                                         "player": {"embedHtml": "<iframe></iframe>", **({"embedWidth": str(CLIPS[key][1]), "embedHeight": str(CLIPS[key][2])} if CLIPS[key][1] else {})}} for key in params["id"].split(",")]})
found = {p["external_id"]: p["kind"] for p in account("youtube", "@makan")["posts"]}
check("a Short is upright or square and three minutes at most, one before October 2024", found == {"short000001": "reel", "short000002": "reel", "square00001": "reel", "wide0000001": "video", "long0000001": "video", "before00001": "video", "stream00001": None, "hours000001": "video", "noshape0001": None}, found)
pictures = {p["external_id"]: [link.rsplit("/", 1)[1] for link in p["cover"]] for p in account("youtube", "@makan")["posts"]}
check("a Short has an upright picture, a long video a wide one", [pictures[key] for key in ("short000001", "short000002", "long0000001")] == [["oar2.jpg", "maxresdefault.jpg", "mqdefault.jpg"], ["chosen.jpg", "oar2.jpg", "mqdefault.jpg"], ["maxresdefault.jpg", "mqdefault.jpg", "hqdefault.jpg"]], pictures)
check("the channel's picture", account("youtube", "@makan")["portrait"] == ["https://yt3.ggpht.com/ytc/abc=s800"], account("youtube", "@makan")["portrait"])
check("YouTube only says how wide and high when it's asked with a size", asked[-1][1]["maxHeight"] == 1000 and "player" in asked[-1][1]["part"], asked[-1])
found, whole = everything("youtube", "makan")
check("the whole channel, page by page", (len(found), whole, sum(p["kind"] == "reel" for p in found)) == (9, True, 3), (len(found), whole))
SETTINGS.pop("youtube_api_key")

print("XiaoHongShu")
note = {"id": "697c0eee000000000a03c308", "title": "吉隆坡护肤", "desc": "马来西亚女生", "time": 1766400000, "liked_count": 1200, "collected_count": 341, "comments_count": 26, "shared_count": 9, "view_count": 0, "user": {"userid": "61b46d790000000010008153", "nickname": "小红", "fans": 9}}
say("xhs_post", {"code": 0, "data": [{"user": {"userid": "61b46d790000000010008153", "nickname": "小红"}, "note_list": [note]}]}, note_id=note["id"])
found = post("xhs", f"https://www.xiaohongshu.com/explore/{note['id']}")
check("a note", (found["likes"], found["comments"], found["shares"], found["saves"], found["who_id"]) == (1200, 26, 9, 341, "61b46d790000000010008153"), found)
say("xhs_post", {"detail": {"message": "This is a video note"}}, status=400)
say("xhs_video", {"data": [{**note, "liked_count": "1.2万"}]}, note_id=note["id"])
check("a video note has an address of its own, and 1.2万 is 12,000", post("xhs", f"https://www.xiaohongshu.com/explore/{note['id']}")["likes"] == 12000)
say("xhs_profile", {"data": {"desc": "KL 护肤 IK-7H2KQM", "fans": 12034, "liked": 80211, "collected": 100, "ndiscovery": 88, "share_info_v2": {"title": "小红", "content": "x"}}}, user_id="61b46d790000000010008153")
say("xhs_posts", {"data": {"notes": [{"id": f"65{i:022d}", "type": "video" if i == 1 else "normal", "images_list": [{"type": "x"}], "display_title": f"笔记{i}", "likes": 300 + i, "collected_count": 80, "comments_count": 12, "share_count": 4, "create_time": 1766400000 - 86400 * i, "user": {"userid": "61b"}, **({"xsec_token": "AB=1"} if i == 1 else {})} for i in range(4)]}})
found = account("xhs", "小红", "61b46d790000000010008153")
check("the profile and its notes", (found["followers"], found["posts_count"], len(found["posts"]), found["posts"][3]["likes"], found["posts"][0]["caption"]) == (12034, 88, 4, 303, "笔记0"), found)

check("a note's address is its own, and what the platform gives along with it to open it in a browser stays on it", [p["url"] for p in found["posts"][:2]] == ["https://www.xiaohongshu.com/explore/65" + "0" * 22, "https://www.xiaohongshu.com/explore/65" + "0" * 21 + "1?xsec_token=AB%3D1&xsec_source=pc_user"], [p["url"] for p in found["posts"][:2]])
check("notes with a video and notes with pictures", [p["kind"] for p in found["posts"]] == ["photo", "video", "photo", "photo"], [p["kind"] for p in found["posts"]])

print("The connection test")
say("instagram_profile", {"user": person})
say("instagram_posts", {"items": feed})
say("instagram_post", reel)
state, words = platforms.probe(None, "instagram")
check("says what came back, to hold against a phone", state == "ok" and words == "@instagram has 672K followers. 6 latest posts, the newest from 22 Dec 2025. One of them by itself: 15.4K views, 812 likes, 44 comments. A search found 1.", (state, words))
say("instagram_posts", {"items": [{k: v for k, v in p.items() if k != "play_count"} for p in feed]})
state, words = platforms.probe(None, "instagram")
check("and what didn't", state == "part" and words.endswith("Not in the answer: views."), (state, words))
state, words = platforms.probe(None, "xhs") if not say("xhs_search", {"data": {"users": [{"userid": "61b46d790000000010008153", "name": "小红", "fans": "1.2万", "desc": "马来西亚"}]}}) and not say("xhs_post", {"data": [{"note_list": [note]}]}) else ("", "")
check("XiaoHongShu never shows views, and that's fine", state == "ok" and "小红" in words, (state, words))

print("When it goes wrong")
say("tiktok_profile", {"detail": {"code": 402, "message": "Insufficient balance. Please top up."}}, status=402)
broke = fails(lambda: account("tiktok", "sugar"))
check("no credit left: said in words, and tried again tomorrow", broke and str(broke) == "TikHub 402: Insufficient balance. Please top up." and broke.retry, broke)
say("tiktok_profile", None)
check("an empty answer isn't zero followers", (fails(lambda: account("tiktok", "sugar")) or SimpleNamespace(retry=False)).retry)
say("tiktok_profile", {"statusCode": 10221, "userInfo": {"user": {}, "stats": {}}})
check("neither is an account that's gone", "account is gone" in str(fails(lambda: account("tiktok", "sugar"))))

print("Claude and the screenshots")
READ = '{"platform": "instagram", "account_name": "lumi.my", "views": 12480, "reach": "9,120", "likes": 913, "comments": 47, "confidence": "high", "problems": []}'
sent, moods = [], []


def claude(url, headers=None, json=None, **kw):
    """Answers the way Claude Haiku 5.5 does: it thinks first, and that counts towards max_tokens."""
    sent.append(json)
    mood = moods.pop(0) if moods else ""
    if mood == "busy":
        return Answer(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})
    if mood == "old model" and "output_config" in json:
        return Answer(400, {"type": "error", "error": {"message": "This model does not support the effort parameter."}})
    if mood == "refusal":
        return Answer(200, {"content": [], "stop_reason": "refusal", "usage": {}})
    thinking = {"type": "thinking", "thinking": "", "signature": "x"}
    if mood == "cut off" or json["max_tokens"] < 4000:
        return Answer(200, {"content": [thinking], "stop_reason": "max_tokens", "usage": {"input_tokens": 1500, "output_tokens": json["max_tokens"]}})
    return Answer(200, {"content": [thinking, {"type": "text", "text": "Here it is:\n" + READ if mood != "chatty" else "I can't see any."}], "stop_reason": "end_turn", "usage": {"input_tokens": 1500, "output_tokens": 640}})


def shot(wide, high, form="PNG"):
    from PIL import Image
    out = io.BytesIO()
    Image.effect_noise((wide, high), 60).convert("RGB").save(out, form)
    return f"image/{form.lower()}", base64.b64encode(out.getvalue()).decode()


def sizes(call):
    from PIL import Image
    return [Image.open(io.BytesIO(base64.b64decode(c["source"]["data"]))).size for c in call["messages"][0]["content"] if c["type"] == "image"]


ai.requests, ai.time = SimpleNamespace(post=claude, RequestException=OSError), SimpleNamespace(sleep=lambda s: None)
found = ai.read_screenshots(None, [shot(400, 860)], "instagram", "reel")
check("a screenshot is read, with room to think first", (found["views"], found["reach"], found["likes"]) == (12480, 9120, 913), found)
check("nothing the model refuses is sent", not {"temperature", "top_p", "top_k", "thinking"} & set(sent[-1]) and sent[-1]["messages"][-1]["role"] == "user" and sent[-1]["output_config"] == {"effort": "medium"}, list(sent[-1]))
ai.read_screenshots(None, [shot(1170, 2532)], "instagram", "reel")
check("a phone screen stays one picture, sharp enough", len(sizes(sent[-1])) == 1 and sizes(sent[-1])[0][1] == 2400, sizes(sent[-1]))
ai.read_screenshots(None, [shot(1080, 9000, "JPEG")], "instagram", "reel")
check("a long scroll capture is cut into screens a person could read", len(sizes(sent[-1])) == 5 and all(w == 1080 for w, _h in sizes(sent[-1])), sizes(sent[-1]))
ai.read_screenshots(None, [shot(1080, 9000, "JPEG")] * 10, "instagram", "reel")
check("never more than twenty pictures at once", len(sizes(sent[-1])) == 20, len(sizes(sent[-1])))
check("a photo we can't open is said out loud", "No images" in str(fails(lambda: ai.read_screenshots(None, [("image/heic", base64.b64encode(b"heic").decode())]))))
moods[:] = ["busy", "busy"]
check("busy twice, then an answer", ai.tag_niches(None, "KL", ["Serum"], ["Beauty"], ["Malay"]) is not None and not moods)
moods[:] = ["old model"]
check("an older model, set by hand, still works", ai.read_screenshots(None, [shot(400, 860)])["likes"] == 913 and "output_config" not in sent[-1])
moods[:] = ["chatty"]
check("an answer that isn't one is asked for again", ai.read_screenshots(None, [shot(400, 860)])["likes"] == 913)
moods[:] = ["cut off"]
check("cut off: said so, never half a number", "cut off" in str(fails(lambda: ai.read_screenshots(None, [shot(400, 860)]))))
moods[:] = ["refusal"]
check("declined: said so", "declined" in str(fails(lambda: ai.read_screenshots(None, [shot(400, 860)]))))

print("The columns of somebody's Excel, without Claude")
HEADINGS = {
    "instagram": ("Instagram", "IG", "IG handle", "Instagram link"), "tiktok": ("TikTok", "Tik Tok", "TikTok username"), "xhs": ("XHS", "RED", "小红书"), "youtube": ("YouTube channel",), "facebook": ("FB",),
    "name": ("Influencer", "Influencer Name", "KOL", "KOLs", "Creator", "Talent", "Nama", "名字"), "followers": ("Followers", "IG Followers", "No. of followers", "Subscribers", "粉丝"),
    "er": ("ER", "ER%", "Avg ER", "Engagement rate"), "views": ("Views", "Avg. views"), "fee": ("Rate (RM)", "Rates", "Fee (RM)", "RM", "Cost per post", "报价"),
    "phone": ("HP", "H/P", "Tel", "Contact number", "WhatsApp"), "email": ("Email", "E-mail address"), "tags": ("Tags", "Tier", "Campaign", "Status"), "note": ("Remarks", "PIC", "Manager"), "niche": ("Niche", "Category"),
    "location": ("City", "State"), "language": ("Language",), "handle": ("Link", "Profile link", "ID", "Username"), "skip": ("Performance", "Topic", "Hotel", "Gender", "Order", "Number of posts")}
wrong = {h: sheet_reader.guess_heading(h) for field, heads in HEADINGS.items() for h in heads if sheet_reader.guess_heading(h) != field}
check("the headings people use", not wrong, wrong)
table = {"sheet": "Sheet1", "first": 2, "columns": ["Influencer name", "Instagram", "TikTok", "Followers", "Fee (RM)"], "rows": [["Balqis Amira", "balqis.amira", "balqis.my", "38,200", "650"], ["Ryan Teh", "ryanmakan", "", "21.4k", "480"]]}
found, _left = sheet_reader.people([table], [sheet_reader.guess(table)])
check("nobody is left out, and both accounts are read", [(p["name"], [a[0] for a in p["accounts"]]) for p in found] == [("Balqis Amira", ["instagram", "tiktok"]), ("Ryan Teh", ["instagram"])], found)

print("\nAll good." if not bad else f"\n{len(bad)} failed: " + "; ".join(bad))
sys.exit(bool(bad))
