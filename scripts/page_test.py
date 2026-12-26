"""A creator's own page: Reels counted one by one and kept up to date, what the page says about somebody, and who gets to open it. Run it in an Odoo shell on a TEST database, with no
server running on it:

    odoo shell -d test --no-http < scripts/page_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821
from odoo.addons.ittify_kol.controllers.creator_page import MARKS, marks, others, street
from odoo.addons.ittify_kol.models.creator_page import behind, reaches
from odoo.addons.ittify_kol.models.reference import day_of
from odoo.addons.ittify_kol.services import platforms, usage

Account, Content = env["kol.account"], env["kol.content"]
now = fields.Datetime.now()
real = {name: getattr(platforms, name) for name in ("fetch_account", "everything", "can_count")}
SAID, ALL, ASKED = {}, {}, []


def everything(_env, account, since=None):
    ASKED.append((account.id, "since") if since else account.id)
    if isinstance(ALL.get(account.id), Exception):
        raise ALL[account.id]
    posts, whole = ALL.get(account.id, ([], True))
    return [p for p in posts if not since or platforms.parse_time(p["posted_at"]) >= since], whole


def fetch_account(_env, account):
    if account.id not in SAID:
        raise platforms.PlatformError("Nobody has read this one yet.")
    return SAID[account.id]


platforms.fetch_account = fetch_account
platforms.everything = everything
platforms.can_count = lambda _env, platform: platform in ("instagram", "youtube")


def post(ident, days, views=0, kind="reel", likes=None, words="", url=""):
    """One post the way a reader gives it, so many days old."""
    return {"external_id": str(ident), "url": url or f"https://www.instagram.com/p/{ident}/", "posted_at": (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"), "caption": words or f"Post {ident}", "kind": kind,
            "views": views or None, "likes": views // 20 if likes is None else likes, "comments": 3, "shares": None, "saves": None}


def read(account, posts, ever=None, followers=68_000):
    SAID[account.id] = {"followers": followers, "posts_count": ever, "posts": posts}
    account._track()
    account.invalidate_recordset()
    return account


print("How many Reels")
aina = creator("Aina Page", 68_000, instagram=(30_000, 900))
insta = aina.kol_account_ids
latest = [post(f"r{i}", 2 * i + 1, 30_000 + 500 * i, "photo" if i % 4 == 3 else "reel") for i in range(20)]
read(insta, latest, ever=420)
check("what each post is, is kept", Content.search([("account_id", "=", insta.id)]).mapped("kind").count("photo") == 5)
check("nobody asked, so nobody counted", not insta.reels_on and not insta.reels and not ASKED)
older = [post(f"o{i}", 50 + 3 * i, 20_000 + i) for i in range(295)]
older[200] = post("o200", 650, 412_000, words="The one everybody saw")
ALL[insta.id] = ([p for p in latest if p["kind"] == "reel"] + older, True)
check("somebody wants to know", insta._ask_count(again=30) and insta.reels == 310, insta.reels)
check("since the first one, with everybody who watched", insta.reels_since == day_of(now - timedelta(days=50 + 3 * 294)) and insta.reels_views == sum(p["views"] for p in ALL[insta.id][0]), (insta.reels_since, insta.reels_views))
check("every year has its own, and together they're all of them", sum(n for _year, n, _usual in insta.reels_years) == 310 and all(usual > 15_000 for _year, _n, usual in insta.reels_years), insta.reels_years)
check("the best of all time is kept with it", len(insta.reels_best) == 6 and insta.reels_best[0]["caption"] == "The one everybody saw" and insta.reels_best[0]["views"] == 412_000, insta.reels_best[:1])
ASKED.clear()
check("not again within the month", not insta._ask_count(again=30) and not ASKED)
fresh = [post("n1", 0.2, 900), post("n2", 0.1, 100, "photo")]
read(insta, fresh + latest[:18])
check("a new one counts from the next read on, a photo doesn't", insta.reels == 311 and not ASKED, insta.reels)
check("and goes to its year", sum(n for _year, n, _usual in insta.reels_years) == 311, insta.reels_years)
read(insta, fresh + latest[:18])
check("once", insta.reels == 311, insta.reels)
insta._count_in([p for p in ALL[insta.id][0] if platforms.parse_time(p["posted_at"]) < now - timedelta(days=100)])
had = insta.reels
read(insta, latest)
check("so many new ones that some may be missing: the pages are turned back to the last one we knew, and no further", ASKED == [(insta.id, "since")] and had < 300 and insta.reels == 310 and insta.reels_views == sum(p["views"] for p in ALL[insta.id][0]), (ASKED, had, insta.reels, insta.reels_views))
check("each in its year again", sum(n for _year, n, _usual in insta.reels_years) == 310, insta.reels_years)
insta._count_in([p for p in ALL[insta.id][0] if platforms.parse_time(p["posted_at"]) < now - timedelta(days=100)])
whole_of_it, ALL[insta.id] = ALL[insta.id], platforms.PlatformError("busy", retry=True)
read(insta, latest)
check("when that doesn't work, the read is still a read", insta.reels == had and not insta.last_error and not insta.reels_error, (insta.reels, insta.last_error))
ALL[insta.id] = whole_of_it
read(insta, latest)
check("and the next one makes up for it", insta.reels == 310, insta.reels)
ALL[insta.id] = platforms.PlatformError("TikHub monthly cap of 25000 requests reached.")
insta._ask_count()
check("when it can't be done, the number from before stays, and the team hears why", insta.reels == 310 and "cap" in insta.reels_error, (insta.reels, insta.reels_error))
ALL[insta.id] = ([p for p in latest if p["kind"] == "reel"], False)
check("then it's tried again, however short ago it was", insta._ask_count(again=30) and not insta.reels_error and insta.reels == 15 and insta.reels_more, (insta.reels, insta.reels_more))

ASKED.clear()
waiting = insta.with_context(queue_job__no_delay=False)
check("pressed twice, or while it's running: one count", waiting._ask_count() and waiting._ask_count() and insta._counting() == insta and env["queue.job"].search_count([("identity_key", "=", f"kol-reels-{insta.id}")]) == 1, insta._counting())
job = env["queue.job"].search([("identity_key", "=", f"kol-reels-{insta.id}")])
check("in a line of its own", job.channel == "root.count" and not ASKED, job.channel)
check("somebody waits for this one: it's counted before those of a whole list", job.priority == 12 and waiting._ask_count(first=True) and job.priority == 10, job.priority)
env.cr.execute("UPDATE queue_job SET state = 'started' WHERE id = %s", (job.id,))
env.invalidate_all()
check("also while it runs", waiting._ask_count() and env["queue.job"].search_count([("identity_key", "=", f"kol-reels-{insta.id}")]) == 1)
job.unlink()
check("done", not insta._counting())
pretend = creator("Pretend Page", instagram=(9_000, 300))
pretend.kol_sample = True
check("nobody pays to count a sample creator", not pretend.kol_account_ids._ask_count() and not ASKED, ASKED)

hana = creator("Hana Page", 3_000, instagram=(0, 100)).kol_account_ids
read(hana, [post("h1", 4, 2_000), post("h2", 19, 900)], ever=2, followers=3_000)
check("two posts in all: counted on the spot, without a call", hana.reels == 2 and hana.reels_on and hana.id not in ASKED)
read(hana, [post("h3", 0.1, 50), post("h1", 4, 2_100), post("h2", 19, 900)], ever=3, followers=3_000)
check("and the third", hana.reels == 3 and hana.reels_views == 3_050, (hana.reels, hana.reels_views))
none = creator("Photos Page", 9_000, instagram=(0, 100)).kol_account_ids
read(none, [post("p1", 4, 0, "photo", 200)], ever=1)
check("nobody has to have Reels", none.reels == 0 and none.reels_on)
read(none, [post("p2", 0.1, 700), post("p1", 4, 0, "photo", 200)], ever=300)
check("and their first one is one", none.reels == 1, none.reels)
none.content_ids.filtered(lambda p: p.external_id == "p2").unlink()
none.write({"reels": 0, "posts_count": 1})
tik = creator("Tik Page", 54_000, tiktok=(27_000, 900)).kol_account_ids
read(tik, [post(f"t{i}", i, 9_000, url=f"https://www.tiktok.com/@x/video/{i}") for i in range(20)], ever=540)
check("TikTok says it by itself", tik.reels == 540 and not tik._ask_count(), tik.reels)

print("What changes after that")
hits = creator("Hits Page", 40_000, instagram=(20_000, 700)).kol_account_ids
counted = [post(f"k{i}", 3 * i + 2, 20_000 + i) for i in range(60)]
read(hits, counted[:20], ever=61)
hits.content_ids[0].views = 900  # it was only an hour old when we read it
ALL[hits.id] = (counted, True)
hits._ask_count()
check("a count knows better than the read before it", hits.content_ids[0].views == 20_000 and hits.reels == 60, hits.content_ids[0].views)
sum_then = hits.reels_views
again = [{**p, "views": p["views"] + 1_000} for p in counted[:20]]
read(hits, again, ever=61)
check("watched more since: the sum goes up with them", hits.reels_views == sum_then + 20_000 and hits.reels == 60, hits.reels_views - sum_then)
hit = post("hit", 1, 3_100_000, words="Everybody saw this")
read(hits, [hit] + again[:19], ever=62)
check("one that everybody saw is among the best ever, and stays there when it isn't among the latest any more", hits.reels_best[0]["views"] == 3_100_000 and hits.reels == 61, hits.reels_best[:1])
hits.content_ids.filtered(lambda p: p.external_id == "hit").unlink()
said = hits.partner_id._page()
check("out of all of them, and it says so", said["best"][0]["words"] == "Everybody saw this" and said["best_of"] == {"n": 61, "which": "all", "what": "Reels"}, (said["best"][0], said["best_of"]))
read(hits, again[1:20] + again[:1], ever=62)  # another order, the same posts
sum_then = hits.reels_views
read(hits, again[2:20], ever=61)
check("an answer from a few days ago: what came since isn't missing", hits.reels == 61 and not any(hits.content_ids.mapped("missed")), hits.content_ids.filtered("missed").mapped("external_id"))


def on_page(ident):
    said = hits.partner_id._page()
    return any(f"/{ident}/" in r["url"] for r in said["latest"] + said["best"])


hits.reels_best = hits._top(hits.reels_best, [{**again[3], "views": 5_000_000}])
read(hits, again[:3] + again[4:20], ever=60)
check("missing once: nobody sees it any more, but it still counts", hits.reels == 61 and hits.reels_views == sum_then and not on_page("k3"), (hits.reels, hits.reels_views - sum_then))
read(hits, again[:20], ever=61)
check("only out of sight for a while: it's back, and nothing was lost", hits.reels == 61 and hits.reels_views == sum_then and on_page("k3"), (hits.reels, hits.reels_views - sum_then))
for _again in range(2):
    read(hits, again[:3] + again[4:20], ever=60)
check("missing twice: taken down, so it's gone from the count and from the sum", hits.reels == 60 and hits.reels_views == sum_then - again[3]["views"] and "k3" not in hits.content_ids.mapped("external_id") and not on_page("k3"), (hits.reels, hits.reels_views, sum_then))
Content.create({"account_id": hits.id, "external_id": "18005550000000009", "url": "https://www.instagram.com/reel/k5/", "posted_at": hits.content_ids.filtered(lambda p: p.external_id == "k5").posted_at, "kind": "reel", "views": 20_000})
sum_then = hits.reels_views
read(hits, again[:3] + again[4:20], ever=60)
check("the same post kept twice, from before we knew it by its link: one goes, and the count stays", hits.reels == 60 and hits.reels_views == sum_then and len(hits.content_ids.filtered(lambda p: "/k5/" in p.url)) == 1, (hits.reels, hits.reels_views - sum_then))
ALL[hits.id] = (counted[:3] + counted[4:], True)
hits._count_reels()
check("and out of its year", sum(n for _y, n, _u in hits.reels_years) == hits.reels == 59, hits.reels_years)
hits.reels_last, hits.reels_upto = ["k0"], platforms.parse_time(counted[0]["posted_at"]) - timedelta(minutes=2)
read(hits, again[:3] + again[4:20], ever=60)
check("the newest one we counted isn't new because it went up a minute after it was uploaded", hits.reels == 59, hits.reels)
ALL[hits.id] = ([], True)
hits._count_reels()
check("an empty answer isn't no Reels", hits.reels == 59 and hits.reels_error, (hits.reels, hits.reels_error))

old = [post(f"top{i}", 1_500 + i, 2_400_000, words="Pinned") for i in range(3)]
many = creator("Many Page", 80_000, instagram=(20_000, 700)).kol_account_ids
row = [post(f"m{i}", 1 + 4 * i, 20_000 + i) for i in range(400)]
many._count_in(old[:2] + row[:200], whole=False)
last = day_of(platforms.parse_time(row[199]["posted_at"])).year
check("where counting stopped, that year isn't whole, and what is pinned to the top doesn't say where that was", many.reels_years and min(y for y, _n, _u in many.reels_years) == last + 1 and many.reels_more, (many.reels_years, last))
check("so its best ones are out of so many: neither all of them, nor the last ones, because old ones that are pinned to the top were among them", many._best([])[1] == {"n": 202, "which": "", "what": "Reels"}, many._best([])[1])

print("The latest are the latest")
pins = creator("Pins Page", 60_000, tiktok=(20_000, 700)).kol_account_ids


def clip(ident, days, views=20_000, **kw):
    return post(ident, days, views, url=f"https://www.tiktok.com/@pins/video/{ident}", **kw)


old, row = [clip(f"9{i}", 900 + i, 2_400_000) for i in range(3)], [clip(f"1{i:02}", 1 + i) for i in range(60)]
read(pins, old + row[20:37], ever=500)
said = pins.partner_id._page()
check("three from years ago are pinned to the top: they aren't among the last ones, nor the best of those", len(said["latest"]) == 17 and said["best"][0]["views"] == 20_000 and said["best_of"] == {"n": 17, "which": "the last", "what": "videos"}, (len(said["latest"]), said["best_of"]))
read(pins, old + row[10:27], ever=510)
check("read again before they had made that many: together it's all of them since then", len(pins.partner_id._page()["latest"]) == 24 and len(pins.content_ids) == 30, (len(pins.partner_id._page()["latest"]), len(pins.content_ids)))
read(pins, old + row[:8], ever=520)
said = pins.partner_id._page()
check("read again too late, so some are missing in between: only those we have in a row", len(said["latest"]) == 8, len(said["latest"]))
few = creator("Few Page", 6_000, tiktok=(20_000, 700)).kol_account_ids
read(few, old[:1] + row[:4], ever=5)
check("whoever made five has all five on the page, pinned or not", len(few.partner_id._page()["latest"]) == 5)

print("How often")
now_read = now - timedelta(minutes=1)
for what, days, wanted in (("one a day, and the answer goes back twenty days", range(20), (7, "week")), ("twelve in one afternoon, and nothing before that for a month", [0.1 + i / 50 for i in range(12)] + [400 + i for i in range(8)], (3, "week")),
                           ("two a month", [15 * i + 3 for i in range(20)], (2, "month")), ("five a day: only four days are in the answer", [i / 5 for i in range(20)], (20, "week")), ("who stopped in spring", [200 + i for i in range(20)], None), ("three posts", range(3), None)):
    rows = [{"kind": "reel", "at": now_read - timedelta(days=d)} for d in days]
    said = pins._pace(rows, now_read)
    check(what, (said and (said["n"], said["per"])) == wanted, said)

print("A usual one")
mixed = creator("Mixed Page", 60_000, tiktok=(20_000, 700)).kol_account_ids
read(mixed, [clip(f"2{i:02}", 1 + i, 4_000 + i, kind="photo") for i in range(12)] + [clip(f"3{i:02}", 20 + i, 30_000 + i) for i in range(8)], ever=20)
said = mixed.partner_id._page()
check("a usual video isn't mixed up with pictures that go by with music, here or on any other page", said["usual"]["n"] == mixed.median_views == 30_003, (said["usual"], mixed.median_views))
owner = creator("Owner Page", 60_000, instagram=(20_000, 700)).kol_account_ids
read(owner, [post(f"q{i}", 1 + i, 30_000 + i if i % 2 else 4_000 + i, "reel" if i % 2 else "photo", 700) for i in range(20)], ever=300)
said = owner.partner_id._page()
check("what only the owner sees of a picture isn't on the page, nor in the usual number", said["usual"]["n"] == owner.median_views == 30_010 and [(m["what"], m["usual"]["of"]) for m in said["mix"]] == [("Reels", "views"), ("photo posts", "likes")] and not any(r["views"] for r in said["latest"] if r["kind"] == "photo"), (said["usual"], said["mix"]))
read(owner, [{**post(f"q{i}", 1 + i, 0, "reel" if i % 2 else "photo", 700)} for i in range(20)], ever=300)
check("an answer that says nothing about views doesn't take them away", owner.partner_id._page()["latest"][1]["views"] == 30_001, owner.partner_id._page()["latest"][1])
four = creator("Four Page", 6_000, instagram=(20_000, 700)).kol_account_ids
read(four, [post(f"f{i}", 1 + i, 9_000 + i) for i in range(4)], ever=4)
check("four Reels aren't enough to call one usual", four.partner_id._page()["usual"] is None and four.partner_id._page()["count"]["n"] == 4)

print("The same post, read in two ways")
mine = creator("Two Ways", 20_000, instagram=(9_000, 300)).kol_account_ids
read(mine, [post("DUajw4YkorV", 3, 9_000, None), post("DUajw4YkorW", 5, 0, None, 700)], ever=90)
check("where the answer doesn't say what it is, being watched makes it a Reel", {p.external_id: p.kind for p in mine.content_ids} == {"DUajw4YkorV": "reel", "DUajw4YkorW": "photo"}, mine.content_ids.mapped("kind"))
read(mine, [post("18005550000000001", 3, 9_500, url="https://www.instagram.com/reel/DUajw4YkorV/")], ever=90)
check("once the creator signs in, Instagram's own number for it doesn't make a second one", len(mine.content_ids) == 2 and max(mine.content_ids.mapped("views")) == 9_500, mine.content_ids.mapped("external_id"))
env.cr.execute("UPDATE kol_content SET kind = NULL WHERE account_id IN %s", ((mine.id, tik.id),))
env.invalidate_all()
Content._give_kinds()
check("posts from before anybody asked get theirs when the site starts", set(tik.content_ids.mapped("kind")) == {"reel"} and sorted(mine.content_ids.mapped("kind")) == ["photo", "reel"], mine.content_ids.mapped("kind"))

print("What the page says")
aina.write({"kol_location": "Kuala Lumpur", "kol_niche_ids": [(6, 0, beauty.ids)], "kol_known_on": today})
views = [26_649, 31_200, 412_300, 28_900, 30_100, 35_400, 24_000, 29_700, 33_000, 38_500, 22_100, 31_900]  # the newest first, one that everybody saw
latest = [post(f"a{i}", 0.5 + 3 * i, v, words=f"Look {i} #beauty") for i, v in enumerate(views)] + [post(f"p{i}", 1.5 + 9 * i, 0, "photo", 2_000 + i) for i in range(4)]
Content.search([("account_id", "=", insta.id)]).unlink()
insta.reels_upto = False
ALL[insta.id] = ([p for p in latest if p["kind"] == "reel"] + older, True)
read(insta, sorted(latest, key=lambda p: p["posted_at"], reverse=True), ever=420)
insta._ask_count()
env["kol.account"].create({"partner_id": aina.id, "platform": "tiktok", "handle": f"ainapage{stamp}", "followers": 54_400, "median_views": 27_000, "posts_count": 540, "engagement_rate": 5.8, "growth_30d": 4.6, "verified_by": "staff"})
said = aina._page()
check("what kind of creator: size, subject, city, what they make most", (said["size"], said["means"], said["niches"], said["city"]) == ("Mid-size", "100K to 500K followers", ["Beauty"], "Kuala Lumpur"), said)
check("how many Reels, since when, and how often they were watched", (said["count"]["n"], said["count"]["what"], said["count"]["one_by_one"], said["count"]["views"]) == (307, "Reels", True, sum(views) + sum(p["views"] for p in older)) and said["count"]["since"], said["count"])
check("and what they made elsewhere", [(r["n"], r["what"], r["platform_name"]) for r in said["also"]] == [(540, "TikToks", "TikTok")], said["also"])
check("a usual Reel is the one in the middle, the same number as on every other page", said["usual"] == {"n": insta.median_views, "of": "views", "what": "Reel"} and 30_000 < insta.median_views < 32_000, said["usual"])
check("how steady they are, without the one from this morning", said["steady"] == {"n": 9, "of": 10, "over": 20_000} or said["steady"] == {"n": 10, "of": 10, "over": 20_000}, said["steady"])
check("how often", said["pace"] in ({"n": 2, "what": "Reels", "per": "week"}, {"n": 3, "what": "Reels", "per": "week"}), said["pace"])
check("the newest first, with what each is", (said["latest"][0]["what"], said["latest"][1]["what"], said["latest"][0]["young"], said["latest"][3]["young"]) == ("Reel", "photo post", True, False), said["latest"][:4])
check("the best ones, from everything they ever made", [r["views"] for r in said["best"][:2]] == [412_300, 412_000] and said["best"][1]["words"] == "The one everybody saw" and said["best_of"] == {"n": 307, "which": "all", "what": "Reels"}, (said["best"], said["best_of"]))
check("hashtags stay away", said["best"][0]["words"] == "Look 2", said["best"][0])
check("what they make, and nothing usual about four photos", [(r["what"], r["n"], r["of"], r["usual"] and r["usual"]["of"]) for r in said["mix"]] == [("Reels", 12, 16, "views"), ("photo posts", 4, 16, None)], said["mix"])
check("each platform with its own numbers", [(a["platform"], a["followers"], a["usual"]["n"], a["growth"], a["theirs"]) for a in said["accounts"]] == [("instagram", 68_000, insta.median_views, 0, False), ("tiktok", 54_400, 27_000, 4.6, True)], said["accounts"])
check("nothing finished here yet, so nothing is said about it", said["work"] is None and said["checked"])
check("the same number under every heading", said["usual"] == said["mix"][0]["usual"] == said["accounts"][0]["usual"])
insta._count_in(ALL[insta.id][0], whole=False)
check("more than we could turn the pages of: more than, and no first day", aina._page()["count"]["more"] and not aina._page()["count"]["since"])
insta.write({"reels_on": False, "reels": 0, "reels_best": False})
said = aina._page()
check("not counted yet: how many of the latest instead of a guess", said["count"] is None and said["share"] == {"n": 12, "of": 16, "what": "Reels"} and said["best_of"] == {"n": 16, "which": "the last", "what": "posts"}, (said["count"], said["share"], said["best_of"]))

qing = creator("Qing Page", 18_200, xhs=(0, 600)).kol_account_ids
qing.handle = "61b46d790000000010008153"
read(qing, [post(f"x{i}", 1 + 2 * i, 0, "photo" if i % 3 else "video", 400 + 100 * i, f"护肤日记{i}", f"https://www.xiaohongshu.com/explore/{i}") for i in range(9)], ever=88, followers=18_200)
said = qing.partner_id._page()
check("XiaoHongShu shows nobody the views, so it's likes", said["usual"] == {"n": 800, "of": "likes", "what": "note"} and said["count"]["n"] == 88 and said["count"]["what"] == "notes" and said["steady"] is None, (said["usual"], said["count"]))
check("and never its long number", said["accounts"][0]["at"] == "" and "61b46d79" not in str({k: v for k, v in said.items() if k != "accounts"}), said["accounts"])
check("picture notes and video notes", [(r["what"], r["n"]) for r in said["mix"]] == [("picture notes", 6), ("video notes", 3)], said["mix"])

tube = creator("Tube Page", 92_000, youtube=(20_000, 1500)).kol_account_ids
clips = [post(f"y{i}", 2 + 3 * i, 36_000 + i if i % 3 else 13_000 + i, "reel" if i % 3 else "video", url=f"https://www.youtube.com/watch?v=y{i}") for i in range(15)]
ALL[tube.id] = (clips + [post("z1", 900, 9_000_000, "video", url="https://www.youtube.com/watch?v=z1"), post("live", 901, 5, None, url="https://www.youtube.com/watch?v=live")], True)
read(tube, clips, ever=374, followers=92_000)
tube._ask_count()
said = tube.partner_id._page()
check("Shorts are counted, the rest are long videos", (said["count"]["n"], said["count"]["what"]) == (10, "Shorts") and [(r["n"], r["what"]) for r in said["also"]] == [(364, "long videos")], (said["count"], said["also"]))
check("a usual Short isn't mixed up with a usual long video", said["usual"]["n"] == 36_007 and said["mix"][1]["usual"]["n"] == 13_006, (said["usual"], said["mix"]))
env.cr.execute("UPDATE kol_content SET kind = NULL WHERE account_id = %s", (tube.id,))
env.invalidate_all()
counted_then = tube.read(["reels", "reels_on", "reels_best", "reels_upto"])[0]
tube.write({"reels": 0, "reels_on": False, "reels_best": False, "reels_upto": False})
as_it_was = tube.partner_id._page()
check("posts from before anybody asked YouTube what they are: videos, neither short nor long", (as_it_was["usual"]["what"], as_it_was["posts"], as_it_was["mix"], as_it_was["pace"]["what"], as_it_was["count"]["what"]) == ("video", "videos", [], "videos", "videos"), as_it_was)
counted_then.pop("id")
tube.write(counted_then)
tube._ask_count()
check("and a count says it", set(tube.content_ids.mapped("kind")) == {"reel", "video"} and tube.partner_id._page()["usual"] == said["usual"], tube.content_ids.mapped("kind"))
check("their best one ever, whatever it was", said["best"][0]["views"] == 9_000_000 and said["best"][0]["what"] == "long video" and said["best_of"] == {"n": 374, "which": "all", "what": "videos"}, (said["best"][0], said["best_of"]))

said = none.partner_id._page()
check("somebody with photos only", said["count"]["what"] == "post" and said["usual"] is None and said["mix"] == [] and said["latest"][0]["likes"] == 200, (said["count"], said["usual"], said["mix"]))
said = hana.partner_id._page()
check("somebody new: two or three Reels, and nothing that needs more than that", said["count"]["n"] == 3 and said["steady"] is None and said["pace"] is None and said["size"] == "Nano", said)
check("one is one", Account.new({"platform": "instagram", "reels": 1, "reels_on": today})._made() == [{"n": 1, "what": "Reel", "more": False, "kind": "reel", "every": False}])
empty = creator("Empty Page")
check("nobody without an account has a page", empty._page() is None)
only = creator("Typed Page", 7_000, facebook=(1_500, 200))
said = only._page()
check("numbers somebody typed: the page says those, and no day it was read on", said["followers"] == 7_000 and said["read_on"] is None and said["count"] is None and said["latest"] == [], said)

print("Words under a post")
for caption, wanted in (("Raya glam #raya #glam\n\nmore", "Raya glam"), ("#ootd #kl\nToday's look", "Today's look"), ("🌸🌸\n防晒测评", "防晒测评"), ("Order at 012-345 6789 now", ""), ("Collab: hello@aina.my\nNew in", "New in"), ("", ""), (None, ""),
                        ("word " * 40, ("word " * 18).strip() + "…")):
    check(repr((caption or "")[:30]), Account._words(caption) == wanted, Account._words(caption))
reach = ("DM @ainapage to book", "WhatsApp 0 1 2 - 3 4 5 6 7 8 9", "0️⃣1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣8️⃣9️⃣", "٠١٢٣٤٥٦٧٨٩", "微信号:aina_kl", "vx: ainakl88", "wechat ID: ainakl", "ainapage.my for more", "hello at aina dot my", "wasap: 012.345.6789", "Line ID: ainakl",
         "beacons.ai/aina", "bit.ly/ainaraya", "all my links: lynk.id/aina", "solo.to/aina", "taplink.cc/aina")
check("a line with a way to reach somebody", all(reaches(line) for line in reach), [line for line in reach if not reaches(line)])
harmless = ("RM 129.90 instead of 259.90", "12.12 sale from 10 am", "31/12/2026 countdown", "Polka dot nails", "Lunch @ Pavilion KL", "Top 10 in 2026", "Punch line: it's cheap", "300,000 of you", "微信红包封面 is back", "Open 24/7, no kidding", "50/50 wool. And/or not")
check("a price, a day, a place", not any(reaches(line) for line in harmless), [line for line in harmless if reaches(line)])
from odoo.addons.ittify_kol.models.creator_page import round_down
check("round numbers below", [round_down(n) for n in (7, 12, 17, 99, 860, 1_999, 23_400, 412_300)] == [7, 10, 15, 90, 800, 1_500, 20_000, 400_000], [round_down(n) for n in (7, 12, 17, 99, 860, 1_999, 23_400, 412_300)])

print("Who gets to open it")
ALL[insta.id] = ([p for p in latest if p["kind"] == "reel"] + older, True)
ASKED.clear()
check("nobody, until somebody on the team makes a link", not aina.kol_page_token)
token = aina._page_share()
check("a secret one, and their Reels are counted by the time it's opened", len(token) >= 30 and ASKED == [insta.id] and insta.reels == 307, (token, ASKED))
check("asked again, it's the same one, without another count", aina._page_share() == token and ASKED == [insta.id])
aina._page_share(False)
check("taken back it's gone, and a new one is another one", not aina.kol_page_token and aina._page_share() not in (token, False))
new = creator("New Page", instagram=(9_000, 300))
for what, values in (("who waits for our yes", {"kol_application": "new", "kol_stage": "prospect"}), ("who got a no", {"kol_application": "declined"}), ("who isn't on the roster", {"kol_application": False}), ("who only exists for practice", {"kol_stage": "roster", "kol_sample": True}),
                     ("who asked to leave", {"kol_sample": False, "kol_closing": now})):
    new.write(values)
    refused(f"no page for somebody {what}", new._page_share)
new.kol_closing = False
new._page_share()
env["kol.account"].create({"partner_id": new.id, "platform": "tiktok", "handle": f"newtik{stamp}", "followers": 900_000, "median_views": 5, "active": False})
new.kol_application = "new"
check("somebody on the roster adds an account: that one waits for our yes, the link goes on working", new._page_open() and [a["platform"] for a in new._page()["accounts"]] == ["instagram"] and new._page()["followers"] == 50_000, new._page()["accounts"])
new.kol_stage = "prospect"
check("who isn't on the roster any more: a link from before doesn't open either", not new._page_open())
lost = creator("Lost Page", instagram=(9_000, 300), tiktok=(4_000, 300))
gone, stays = (lost.kol_account_ids.filtered(lambda a: a.platform == p) for p in ("instagram", "tiktok"))
read(gone, [post(f"g{i}", 60 + i, 9_000) for i in range(12)], ever=300, followers=9_000)
env["kol.metric.snapshot"].search([("account_id", "=", gone.id)]).captured_at = now - timedelta(days=50)
check("read fifty days ago, and tried since: shown", len(lost._page()["accounts"]) == 2)
gone.write({"last_error": "This account is private.", "last_tracked": now})
check("nobody outside can see it any more: not shown, and not among the followers", [a["platform"] for a in lost._page()["accounts"]] == ["tiktok"] and lost._page()["followers"] == stays.followers, lost._page()["accounts"])
gone.last_error = "TikHub monthly cap of 25000 requests reached."
check("when it's us who couldn't look, it stays", len(lost._page()["accounts"]) == 2)
read(stays, [clip(f"5{i:02}", 1 + i) for i in range(12)], ever=300, followers=4_000)
said = lost._page()
check("the day it was read is the day of what the page is about, and an account that was read much earlier or later says so", said["platform"] == "instagram" and said["read_on"] == day_of(now - timedelta(days=50)) and not said["accounts"][1]["read_on"], (said["read_on"], said["accounts"]))
typed = creator("Theirs Page", instagram=(9_000, 300))
ours = env["kol.account"].create({"partner_id": typed.id, "platform": "facebook", "handle": f"ours{stamp}", "followers": 3_000})
farah = env["res.users"].create({"name": "Farah", "login": f"page.{stamp}@example.com", "partner_id": person.id, "groups_id": [(6, 0, [env.ref("base.group_portal").id])]})
def sheet(name, *accounts):
    """A row of a company's own list, put there by somebody who works there."""
    link, _new = env["kol.brand.creator"].with_user(farah).sudo()._put(brand, {"name": name, "accounts": [(p, h, False, "") for p, h, _n in accounts], "followers": {p: n for p, _h, n in accounts}, "views": {}})
    return link


on_page = lambda who: [(a["platform"], a["followers"]) for a in who._page()["accounts"]]
env.cr.execute("UPDATE res_partner SET create_date = create_date - interval '1 day' WHERE id = %s", (typed.id,))  # they were here before
typed.invalidate_recordset(["create_date"])
link = sheet("Our friend", ("instagram", typed.kol_account_ids.filtered(lambda a: a.platform == "instagram").handle, 9), ("facebook", ours.handle, 652_000), ("tiktok", f"theirs{stamp}", 77_000))
theirs = typed.kol_account_ids.filtered(lambda a: a.platform == "tiktok")
check("what a company typed about somebody who is here isn't on their page, what we know is", link.partner_id == typed and theirs.followers == 77_000 and on_page(typed) == [("instagram", 50_000), ("facebook", 3_000)], on_page(typed))
link.unlink()
check("nor once it takes them off its list again", on_page(typed) == [("instagram", 50_000), ("facebook", 3_000)], on_page(typed))
theirs._verified("staff")
check("until one of us has looked", on_page(typed) == [("tiktok", 77_000), ("instagram", 50_000), ("facebook", 3_000)], on_page(typed))
fresh = sheet("Brought Page", ("facebook", f"brought{stamp}", 8_000)).partner_id
check("somebody a company brought has no page", not fresh._page_open() and fresh.kol_stage == "prospect")
fresh.action_kol_to_roster()
check("with our yes to them they do, with what we saw then", fresh._page_open() and on_page(fresh) == [("facebook", 8_000)], fresh._page())
refused("nothing to show, nothing to send", empty._page_share)

print("From a list")
Roster = env["kol.roster"]
team, _n = Roster._put(None, f"Team {stamp}", aina | new | hana.partner_id)
theirs = env["kol.brand.creator"].create({"brand_id": brand.id, "partner_id": hana.partner_id.id, "name": "Our Hana"})
own, _n = Roster._put(brand, f"Ours {stamp}", hana.partner_id)
keys = team._pages()
check("everybody on it who may be seen has a page there", set(keys) == {aina, hana.partner_id}, keys)
check("the address below a list's link is another one on every list", len(keys[aina]) == 24 and team._twin()._pages()[aina] != keys[aina] and behind(keys, keys[aina]) == aina, keys)
check("a wrong one opens nothing", not any(behind(keys, wrong) for wrong in ("x" * 24, "", keys[aina][:-1], "é" * 24)))
team.partner_ids = [(3, aina.id)]
check("nor the one of somebody who was taken off", not behind(team._pages(), keys[aina]))
check("a company's own creators have none: whether they are here is between them and us", hana.partner_id in own._here() and hana.partner_id not in own._pages())

print("From a client's shortlist")
proposed = env["kol.campaign"].create({"name": "Page test", "brief": "A serum.", "client_id": person.id, "budget": 9_000})
def on_it(who, price):
    return env["kol.booking"].create({"campaign_id": proposed.id, "partner_id": who.id, "account_id": who.kol_account_ids[:1].id, "state": "shortlisted", "client_price": price})


on_it(aina, 1_800), on_it(new, 700)
insta.reels_on = today - timedelta(days=40)
ASKED.clear()
proposed.action_propose()
check("sending it counts the Reels of those who are on it, and nobody else's", ASKED == [insta.id] and insta.reels_on == today, ASKED)
on_it(hana.partner_id, 0)
check("only who stands on it, and may be seen", set(proposed._pages()) == {aina}, proposed._pages())
check("with another key than anywhere else", proposed._pages()[aina] not in keys.values())
proposed.booking_ids.filtered(lambda b: b.partner_id == aina).state = "cancelled"
check("nobody who was dropped from it", not proposed._pages())
mine = draw(budget=9_000, rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "reel", 1, 6, 8)])
check("never on a campaign a brand buys itself, where nobody has a name yet", mine.booking_ids and mine._pages() == {})

print("What they finished here")
finished = env["kol.campaign"].create({"name": "Finished page test", "brief": "A serum.", "client_id": person.id, "budget": 9_000})
work = env["kol.booking"].create({"campaign_id": finished.id, "partner_id": aina.id, "account_id": insta.id, "state": "shortlisted", "client_price": 1_800})
did = [env["kol.post"].create({"booking_id": work.id, "url": f"https://www.instagram.com/{where}/W{stamp}{where}/", "platform": "instagram", "content_format": what, "posted_on": today}) for where, what in (("reel", "reel"), ("p", "reel"), ("stories/aina", "story"))]
check("a job that isn't done says nothing", aina._page()["work"] is None)
work.state = "paid"
did[0].views = 16_700
check("while one of the posts has no number yet, there is no sum", aina._page()["work"] == {"campaigns": 1, "posts": 3, "views": 0, "seen": 2}, aina._page()["work"])
did[1].views = 40_000
check("then there is. Nobody outside can count a Story, so it isn't waited for", aina._page()["work"] == {"campaigns": 1, "posts": 3, "views": 56_700, "seen": 2}, aina._page()["work"])
did += [env["kol.post"].create({"booking_id": work.id, "url": f"https://www.instagram.com/p/X{stamp}{n}/", "platform": "instagram", "content_format": "post", "posted_on": today, "views": 9_999}) for n in range(2)]
check("nor a picture, whatever the creator sent us about it. Two out of five say too little about all of it", aina._page()["work"] == {"campaigns": 1, "posts": 5, "views": 0, "seen": 2}, aina._page()["work"])

print("How it's drawn")


def drawn(*views, usual=None, kind="reel"):
    latest = [{"url": "", "on": today, "kind": "reel", "what": "Reel", "words": "", "views": v, "likes": 0, "young": False} for v in reversed(views)]
    return street({"latest": latest, "kind": kind, "platform": "instagram", "usual": {"n": usual, "of": "views", "what": "Reel"} if usual else None})


level = drawn(*[30_000, 20_000, 40_000, 31_000, 29_500, 38_000] * 3, usual=30_000)
check("a usual one ends on the line, the line is where a quarter is, and nothing is cut", [b["high"] for b in level["bars"][:2]] == [0.26, 0.173] and not any(b["cut"] for b in level["bars"]), level["bars"][:3])
check("whoever is above it goes through the line, whoever is as good as on it doesn't", [b["over"] for b in level["bars"][:5]] == [False, False, True, False, False], level["bars"][:5])
viral = drawn(*[30_000] * 5, 412_000, *[30_000] * 6, usual=30_000)
check("one that everybody saw is cut, and says how many times the usual it is", viral["best"]["cut"] and viral["times"] == 13 and viral["bars"][0]["high"] == 0.26, (viral["best"], viral["times"]))
two = drawn(*[30_000] * 5, 412_000, *[30_000] * 4, 300_000, 30_000, usual=30_000)
check("two of them: the second is cut as well, a little lower, with its own number, and the rest isn't pressed flat", [(b["high"], b["own"]) for b in two["bars"] if b["cut"]] == [(1, False), (0.84, True)] and two["bars"][0]["high"] == 0.26, [b for b in two["bars"] if b["cut"]])
new_one = drawn(860, 2_100)
check("somebody with two: no line, and each says its number", new_one["few"] and all(b["own"] and not b["cut"] for b in new_one["bars"]) and new_one["bars"][1]["high"] == 0.7, new_one)
check("nothing to draw", drawn() is None and drawn(0, 0) is None)
check("a mark for every post from before, also for the most there can be", all(marks(n)["path"].count("M") == n and marks(n)["wide"] <= 560 for n in (10, 406, 540, 1_500)) and marks(MARKS[-1][0])["high"] < 160, [(n, marks(n)["wide"], marks(n)["high"]) for n in (10, 406, 540, 1_500)])
check("two accounts on one platform are named once", others({"platform": "instagram", "what": "Reels"}, [{"platform": "instagram", "platform_name": "Instagram", "what": "Reels", "n": 45, "more": False}, {"platform": "tiktok", "platform_name": "TikTok", "what": "TikToks", "n": 540, "more": False}, {"platform": "tiktok", "platform_name": "TikTok", "what": "TikToks", "n": 12, "more": False}]) == "and 540 TikToks")

print("What it never says")
aina.write({"phone": "012-777 8888", "kol_notes": "Late twice, but lovely", "kol_legal_name": "Aina binti Page", "kol_bio": "PR: aina@agency.my"})
env["kol.rate"].create({"partner_id": aina.id, "platform": "instagram", "content_format": "Reel", "price": 4321})
insta.flag = "Followers jumped 40% in a week"
Content.search([("account_id", "=", insta.id)], limit=1).caption = "Bookings: 012-777 8888\nor aina@agency.my"
said = str(aina._page())
check("no fee, no contact, no note, no warning, no legal name", not any(x in said for x in ("4321", "4,321", "777", aina.email, "Late twice", "agency.my", "jumped", "binti", str(aina.kol_page_token))), said)

print("When they leave")
sheets = {name: rows for name, _heads, rows in aina._my_copy(env.user)}
check("the copy of their details has what the page is made of", any(307 in row for row in sheets["Accounts"]) and len(sheets["Your public posts"]) == 17, (sheets["Accounts"], len(sheets["Your public posts"])))
check("word for word: it's theirs, whatever the page leaves out", "012-777 8888" in str(sheets["Your public posts"]) and ["Link to your page", "yes"] in [list(row) for row in sheets["You"]], sheets["You"])
job = draw(budget=9_000, rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "reel", 1, 6, 8)])
job.booking_ids.unlink()
env["kol.booking"].create({"campaign_id": job.id, "partner_id": aina.id, "account_id": insta.id, "state": "declined"})
aina._leave()
env.invalidate_all()
check("link, count and posts go with them", not aina.kol_page_token and not insta.reels and not insta.reels_best and not insta.reels_on and not insta.content_ids and not aina._page_open(), (aina.kol_page_token, insta.reels, insta.reels_best))

print("Counting calls")
env.cr.commit()
name, answers = f"test-{stamp}", []
usage.add(env, name)
with env.registry.cursor() as other:  # somebody is right in the middle of it
    other.execute("UPDATE kol_api_use SET calls = calls + 1 WHERE service = %s", (name,))
    side = threading.Thread(target=lambda: answers.append(usage.add(env, name)))
    side.start()
    time.sleep(0.5)
side.join(10)
check("two at the same moment wait for each other, and none is lost", answers == [3] and usage.add(env, name, 0) == 3, answers)
with env.registry.cursor() as other:
    other.execute("DELETE FROM kol_api_use WHERE service = %s", (name,))

for name, func in real.items():
    setattr(platforms, name, func)
done()
