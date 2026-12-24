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
import sys
import types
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
    return Answer(status, body)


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

print("XiaoHongShu")
note = {"id": "697c0eee000000000a03c308", "title": "吉隆坡护肤", "desc": "马来西亚女生", "time": 1766400000, "liked_count": 1200, "collected_count": 341, "comments_count": 26, "shared_count": 9, "view_count": 0, "user": {"userid": "61b46d790000000010008153", "nickname": "小红", "fans": 9}}
say("xhs_post", {"code": 0, "data": [{"user": {"userid": "61b46d790000000010008153", "nickname": "小红"}, "note_list": [note]}]}, note_id=note["id"])
found = post("xhs", f"https://www.xiaohongshu.com/explore/{note['id']}")
check("a note", (found["likes"], found["comments"], found["shares"], found["saves"], found["who_id"]) == (1200, 26, 9, 341, "61b46d790000000010008153"), found)
say("xhs_post", {"detail": {"message": "This is a video note"}}, status=400)
say("xhs_video", {"data": [{**note, "liked_count": "1.2万"}]}, note_id=note["id"])
check("a video note has an address of its own, and 1.2万 is 12,000", post("xhs", f"https://www.xiaohongshu.com/explore/{note['id']}")["likes"] == 12000)
say("xhs_profile", {"data": {"desc": "KL 护肤 IK-7H2KQM", "fans": 12034, "liked": 80211, "collected": 100, "ndiscovery": 88, "share_info_v2": {"title": "小红", "content": "x"}}}, user_id="61b46d790000000010008153")
say("xhs_posts", {"data": {"notes": [{"id": f"65{i:022d}", "display_title": f"笔记{i}", "likes": 300 + i, "collected_count": 80, "comments_count": 12, "share_count": 4, "create_time": 1766400000 - 86400 * i, "user": {"userid": "61b"}} for i in range(4)]}})
found = account("xhs", "小红", "61b46d790000000010008153")
check("the profile and its notes", (found["followers"], found["posts_count"], len(found["posts"]), found["posts"][3]["likes"], found["posts"][0]["caption"]) == (12034, 88, 4, 303, "笔记0"), found)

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
