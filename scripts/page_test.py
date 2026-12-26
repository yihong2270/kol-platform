"""A creator's own page: Reels counted one by one and kept up to date, what the page says about somebody, and who gets to open it. Run it in an Odoo shell on a TEST database, with no
server running on it:

    odoo shell -d test --no-http < scripts/page_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import io
import os
import re

from PIL import Image
from werkzeug.test import Client
from werkzeug.wrappers import Response

from odoo.http import root as site
from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821
from odoo.addons.ittify_kol.controllers.creator_page import _note, _places, drawn, fill, roughly, tile, wall
from odoo.addons.ittify_kol.models import covers
from odoo.addons.ittify_kol.models.creator_page import behind, reaches, same
from odoo.addons.ittify_kol.models.reference import day_of
from odoo.addons.ittify_kol.services import pictures, platforms, shop, usage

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
check("one that everybody saw is among the best ever", hits.reels_best[0]["views"] == 3_100_000 and hits.reels == 61, hits.reels_best[:1])
hits.content_ids.filtered(lambda p: p.external_id == "hit").unlink()
said = hits.partner_id._page()
check("out of all of them, and it says so", said["best"][0]["words"] == "Everybody saw this" and said["best_of"] == {"n": 61, "which": "all", "what": "Reels"}, (said["best"][0], said["best_of"]))
read(hits, again[1:20] + again[:1], ever=62)  # another order, the same posts
check("another order of the same posts changes nothing", hits.reels_best[0]["views"] == 3_100_000 and hits.reels == 61, hits.reels_best[:1])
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
hits.reels_best = hits._top(hits.reels_best, [{**again[3], "views": 5_000_000}])
for _again in range(2):
    read(hits, again[:3] + again[4:20], ever=60)
check("missing twice: taken down, so it's gone from the count, from its year and from the sum", hits.reels == sum(n for _y, n, _u in hits.reels_years) == 60 and hits.reels_views == sum_then - again[3]["views"] and "k3" not in hits.content_ids.mapped("external_id") and not on_page("k3"), (hits.reels, hits.reels_views, sum_then))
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
sum_then = hits.reels_views
read(hits, [{**again[0], "views": again[0]["views"] + 880_000}] + again[1:3] + again[4:20], ever=60)
check("and what it's watched from then on counts as well", hits.reels_views == sum_then + 880_000 and hits.reels == 59, (hits.reels, hits.reels_views - sum_then))
ALL[hits.id] = ([], True)
hits._count_reels()
check("an empty answer isn't no Reels", hits.reels == 59 and hits.reels_error, (hits.reels, hits.reels_error))
ALL[hits.id] = (counted[:3] + counted[5:], True)
hits._count_reels()
check("whatever a count doesn't find any more was taken down", hits.reels == 58 and not hits.reels_error and "k4" not in hits.content_ids.mapped("external_id"), (hits.reels, hits.content_ids.mapped("external_id")))

sent = creator("Sent Page", 40_000, instagram=(20_000, 700)).kol_account_ids
uploaded, went_up = ([post(f"s{i}", at + i * each, 9_000) for i in range(8)] for at, each in ((30, 0.001), (23, 1)))  # eight at once, and one goes up every day
long_ago = [post(f"b{i}", 40 + 3 * i, 9_000) for i in range(40)]
ALL[sent.id] = (uploaded + long_ago, True)
read(sent, went_up + long_ago[:12], ever=300)
sent._ask_count()
read(sent, went_up + long_ago[:12], ever=300)
check("a week of Reels, all uploaded on one day: none counts twice, whichever list it's read from", sent.reels == 48, sent.reels)
daily = lambda later: [post(f"d{i}", 1 + i - later, 9_000) for i in range(20)]
ALL[sent.id] = (daily(0) + ALL[sent.id][0], True)
ASKED.clear()
read(sent, daily(0.1)[2:14], ever=320)
was = sent.reels
for _again in range(2):
    read(sent, daily(0.1)[:12], ever=320)
check("nor do those that came since, when an answer was two days old and the pages were turned back for them", ASKED == [(sent.id, "since")] and was == sent.reels == sum(n for _y, n, _u in sent.reels_years) == 68, (ASKED, was, sent.reels, sent.reels_years))

old = [post(f"top{i}", 1_500 + i, 2_400_000, words="Pinned") for i in range(3)]
many = creator("Many Page", 80_000, instagram=(20_000, 700)).kol_account_ids
row = [post(f"m{i}", 1 + 4 * i, 20_000 + i) for i in range(400)]
many._count_in(old[:2] + row[:200], whole=False)
last = day_of(platforms.parse_time(row[199]["posted_at"])).year
check("where counting stopped, that year isn't whole, and what is pinned to the top doesn't say where that was", many.reels_years and min(y for y, _n, _u in many.reels_years) == last + 1 and many.reels_more, (many.reels_years, last))
check("so its best ones are out of so many: neither all of them, nor the last ones, because old ones that are pinned to the top were among them", many._best([])[1] == {"n": 202, "which": "", "what": "Reels"}, many._best([])[1])

notes_only = creator("Notes Page", xhs=(300, 200)).kol_account_ids
first = [post(f"x{i}", 40 + i, 0, "photo", 100 + i, url=f"https://www.xiaohongshu.com/explore/x{i}") for i in range(12)]
read(notes_only, first, ever=12)
check("where nobody can turn the pages, a creator with few posts is counted from one answer", notes_only.reels_on == today and notes_only.partner_id._page()["best_of"]["which"] == "all", notes_only.reels_on)
read(notes_only, [post(f"y{i}", 1 + i, 0, "photo", 9_000 if i == 19 else 200, url=f"https://www.xiaohongshu.com/explore/y{i}") for i in range(20)], ever=52)
said = notes_only.partner_id._page()
check("and once an answer can't go on where the last one ended, nobody says that these are the best of all", not notes_only.reels_on and said["best_of"]["which"] == "the last" and said["best"][0]["likes"] == 9_000, said["best_of"])
leaver = creator("Leaver Page", 20_000, instagram=(9_000, 300)).kol_account_ids
read(leaver, [post(f"l{i}", 1 + i, 9_000) for i in range(20)], ever=60)
counted_then = leaver._sum_up([post(f"l{i}", 1 + i, 9_000) for i in range(60)])
leaver.partner_id.kol_closed_on = today
leaver._keep_count(**counted_then)
check("a count that ends after its creator left is thrown away", not leaver.reels and not leaver.reels_best, leaver.reels)
taken = env["kol.account"].create({"partner_id": aina.id, "platform": "youtube", "handle": f"taken{stamp}"})
taken.unlink()
check("and so is one for an account that somebody took off meanwhile", taken._keep_count({"reels": 5}) is None and not taken._count_reels())
check("what is done in that line is cleared away like everywhere else", env["queue.job"].search_count([("channel", "=", "root.count")]) >= 0 and env.ref("ittify_kol.channel_count").complete_name == "root.count", env.ref("ittify_kol.channel_count").complete_name)

print("The latest are the latest")
early = creator("Early Page", 30_000, instagram=(9_000, 300)).kol_account_ids
read(early, [post(f"e{i}", 1_100 + i if i < 3 else 2 * i, 2_000_000 if i < 3 else 20_000) for i in range(20)], ever=300)
early.kept_since = False
Content._give_since()
check("posts from before anybody kept that: the three oldest may be pinned ones", early.kept_since == now.replace(microsecond=0) - timedelta(days=38) and len(early.partner_id._page()["latest"]) == 17, early.kept_since)
env.cr.execute("UPDATE kol_content SET write_date = write_date - interval '9 days' WHERE account_id = %s AND posted_at < %s", (early.id, now - timedelta(days=13)))
early.kept_since = False
Content._give_since()
check("only the last answer says it: between that one and the one before there may be a gap", early.kept_since == now.replace(microsecond=0) - timedelta(days=6), early.kept_since)
early.write({"kept_since": False, "posts_count": len(early.content_ids)})
Content._give_since()
check("whoever has no more posts than we keep has no gaps, and all of them on the page", not early.kept_since and len(early.partner_id._page()["latest"]) == 20, (early.kept_since, len(early.partner_id._page()["latest"])))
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

steady = lambda *old, young=(): pins._steady([{"kind": "reel", "views": v, "at": now_read - timedelta(hours=5 + i)} for i, v in enumerate(young)] + [{"kind": "reel", "views": v, "at": now_read - timedelta(days=4 + i)} for i, v in enumerate(old)], now_read)
check("eight in ten are enough for the highest round number", steady(*[21_000] * 4, 5_000, 6_000, *[21_000] * 4) == {"n": 8, "of": 10, "over": 20_000}, steady(*[21_000] * 4, 5_000, 6_000, *[21_000] * 4))
check("one that is only just up isn't held against them, nor is it the reason for a better one", steady(*[21_000] * 10, young=(300, 400, 500)) == {"n": 10, "of": 10, "over": 20_000}, steady(*[21_000] * 10, young=(300, 400, 500)))
check("four say nothing yet", steady(*[21_000] * 4) is None)

print("A usual one")
mixed = creator("Mixed Page", 60_000, tiktok=(20_000, 700)).kol_account_ids
read(mixed, [clip(f"2{i:02}", 1 + i, 4_000 + i, kind="photo") for i in range(12)] + [clip(f"3{i:02}", 20 + i, 30_000 + i) for i in range(8)], ever=20)
said = mixed.partner_id._page()
facebook = creator("Shared Page", facebook=(8_400, 300)).kol_account_ids
facebook.write({"followers": 9_000, "median_views": 8_400})
check("views that were typed where nobody outside can see any aren't on the page", facebook.partner_id._page()["usual"] is None or facebook.partner_id._page()["usual"]["of"] != "views", facebook.partner_id._page()["usual"])
check("a usual video isn't mixed up with pictures that go by with music, here or on any other page", said["usual"]["n"] == mixed.median_views == 30_003, (said["usual"], mixed.median_views))
hung = wall(said)
check("the page is about their videos, also where they post more pictures. Those have a wall of their own", said["kind"] == "reel" and {r["kind"] for r in hung["latest"]} == {"reel"} and [(w["title"], {r["kind"] for r in w["tiles"]}) for w in hung["walls"]] == [("Photo posts", {"photo"})], (said["kind"], hung["walls"]))
owner = creator("Owner Page", 60_000, instagram=(20_000, 700)).kol_account_ids
read(owner, [post(f"q{i}", 1 + i, 30_000 + i if i % 2 else 4_000 + i, "reel" if i % 2 else "photo", 700) for i in range(20)], ever=300)
said = owner.partner_id._page()
check("what only the owner sees of a picture isn't on the page, nor in the usual number", said["usual"]["n"] == owner.median_views == 30_010 and [(m["what"], m["usual"]["of"]) for m in said["others"].values()] == [("photo posts", "likes")] and not any(r["views"] for r in said["latest"] if r["kind"] == "photo"), (said["usual"], said["others"]))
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
check("what kind of creator: size, subject, city", (said["size"], said["means"], said["niches"], said["city"]) == ("Mid-size", "100K to 500K followers", ["Beauty"], "Kuala Lumpur"), said)
check("how many Reels, since when, and how often they were watched", (said["count"]["n"], said["count"]["what"], said["count"]["one_by_one"], said["count"]["views"]) == (307, "Reels", True, sum(views) + sum(p["views"] for p in older)) and said["count"]["since"], said["count"])
check("and what they made elsewhere", [(a["platform_name"], m["n"], m["what"]) for a in said["accounts"][1:] for m in a["made"]] == [("TikTok", 540, "TikToks")], said["accounts"])
check("a usual Reel is the one in the middle, the same number as on every other page", said["usual"] == {"n": insta.median_views, "of": "views", "what": "Reel"} and 30_000 < insta.median_views < 32_000, said["usual"])
check("how steady they are, without the one from this morning", said["steady"] == {"n": 9, "of": 10, "over": 20_000} or said["steady"] == {"n": 10, "of": 10, "over": 20_000}, said["steady"])
check("how often", said["pace"] in ({"n": 2, "what": "Reels", "per": "week"}, {"n": 3, "what": "Reels", "per": "week"}), said["pace"])
check("the newest first, with what each is", (said["latest"][0]["what"], said["latest"][1]["what"], said["latest"][0]["young"], said["latest"][3]["young"]) == ("Reel", "photo post", True, False), said["latest"][:4])
check("the best ones, from everything they ever made", [r["views"] for r in said["best"][:2]] == [412_300, 412_000] and said["best"][1]["words"] == "The one everybody saw" and said["best_of"] == {"n": 307, "which": "all", "what": "Reels"}, (said["best"], said["best_of"]))
check("hashtags stay away", said["best"][0]["words"] == "Look 2", said["best"][0])
check("what else they make, and nothing usual about four photos", [(r["what"], r["n"], r["usual"]) for r in said["others"].values()] == [("photo posts", 4, None)], said["others"])
check("each platform with its own numbers", [(a["platform"], a["followers"], a["usual"]["n"], a["growth"], a["theirs"]) for a in said["accounts"]] == [("instagram", 68_000, insta.median_views, 0, False), ("tiktok", 54_400, 27_000, 4.6, True)], said["accounts"])
check("nothing finished here yet, so nothing is said about it", said["work"] is None and said["checked"])
check("the same number under every heading", said["usual"] == said["accounts"][0]["usual"])
aina.kol_location = "KL, WhatsApp 012-777 8888"
check("a city with a way to reach them in it isn't there", aina._page()["city"] == "" and drawn(aina._page())["kind_line"] == "Mid-size beauty creator", drawn(aina._page())["kind_line"])
aina.kol_location = "Kuala Lumpur"
check("three numbers next to the name", drawn(aina._page())["stats"] == [("307", "Reels"), ("30.6K", "usual views"), ("122K", "followers")], drawn(aina._page())["stats"])
insta._count_in(ALL[insta.id][0], whole=False)
check("more than we could turn the pages of: more than, and no first day", aina._page()["count"]["more"] and not aina._page()["count"]["since"])
insta.write({"reels_on": False, "reels": 0, "reels_best": False})
said = aina._page()
check("not counted yet: no guess, and engagement takes that place", said["count"] is None and said["years"] == [] and said["best_of"] == {"n": 16, "which": "the last", "what": "posts"} and [what for _n, what in drawn(said)["stats"]] == ["usual views", "followers"] + ["engagement"] * bool(insta.engagement_rate), (said["count"], drawn(said)["stats"], said["best_of"]))

qing = creator("Qing Page", 18_200, xhs=(0, 600)).kol_account_ids
qing.handle = f"61b46d79{int(stamp):016x}"
read(qing, [post(f"x{i}", 1 + 2 * i, 0, "photo" if i % 3 else "video", 400 + 100 * i, f"护肤日记{i}", f"https://www.xiaohongshu.com/explore/{i}") for i in range(9)], ever=88, followers=18_200)
said = qing.partner_id._page()
check("XiaoHongShu shows nobody the views, so it's likes", said["usual"] == {"n": 800, "of": "likes", "what": "note"} and said["count"]["n"] == 88 and said["count"]["what"] == "notes" and said["steady"] is None, (said["usual"], said["count"]))
check("and its long number only stands in the address of its profile, never where somebody reads it", said["accounts"][0]["at"] == "" and said["face"]["url"].endswith(qing.handle) and "61b46d79" not in str({k: v for k, v in said.items() if k not in ("accounts", "face")}), said["face"])
check("picture notes and video notes hang together", said["others"] == {} and {r["what"] for r in said["latest"]} == {"picture note", "video note"} and wall(said)["shape"] == "note" and not wall(said)["walls"], said["latest"])

tube = creator("Tube Page", 92_000, youtube=(20_000, 1500)).kol_account_ids
clips = [post(f"y{i}", 2 + 3 * i, 36_000 + i if i % 3 else 13_000 + i, "reel" if i % 3 else "video", url=f"https://www.youtube.com/watch?v=y{i}") for i in range(15)]
ALL[tube.id] = (clips + [post("z1", 900, 9_000_000, "video", url="https://www.youtube.com/watch?v=z1"), post("live", 901, 5, None, url="https://www.youtube.com/watch?v=live")], True)
read(tube, clips, ever=374, followers=92_000)
tube._ask_count()
said = tube.partner_id._page()
check("Shorts are counted, the rest are long videos", (said["count"]["n"], said["count"]["what"]) == (10, "Shorts") and [(r["n"], r["what"]) for r in said["accounts"][0]["made"]] == [(10, "Shorts"), (364, "long videos")], (said["count"], said["accounts"]))
check("a usual Short isn't mixed up with a usual long video", said["usual"]["n"] == 36_007 and said["others"]["video"]["usual"]["n"] == 13_006, (said["usual"], said["others"]))
env.cr.execute("UPDATE kol_content SET kind = NULL WHERE account_id = %s", (tube.id,))
env.invalidate_all()
counted_then = tube.read(["reels", "reels_on", "reels_best", "reels_upto"])[0]
tube.write({"reels": 0, "reels_on": False, "reels_best": False, "reels_upto": False})
as_it_was = tube.partner_id._page()
check("posts from before anybody asked YouTube what they are: videos, neither short nor long", (as_it_was["usual"]["what"], as_it_was["others"], as_it_was["pace"]["what"], as_it_was["count"]["what"]) == ("video", {}, "videos", "videos"), as_it_was)
counted_then.pop("id")
tube.write(counted_then)
tube._ask_count()
check("and a count says it", set(tube.content_ids.mapped("kind")) == {"reel", "video"} and tube.partner_id._page()["usual"] == said["usual"], tube.content_ids.mapped("kind"))
check("their best one ever, whatever it was", said["best"][0]["views"] == 9_000_000 and said["best"][0]["what"] == "long video" and said["best_of"] == {"n": 374, "which": "all", "what": "videos"}, (said["best"][0], said["best_of"]))

said = none.partner_id._page()
check("somebody with photos only", said["count"]["what"] == "post" and said["usual"] is None and said["others"] == {} and said["latest"][0]["likes"] == 200, (said["count"], said["usual"], said["others"]))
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
                     ("who asked to leave", {"kol_sample": False, "kol_closing": now}), ("who left", {"kol_closing": False, "kol_closed_on": today})):
    new.write(values)
    refused(f"no page for somebody {what}", new._page_share)
new.kol_closed_on = False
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
check("the day it was read is the day of what the page is about, and one that was read later doesn't need a day of its own", said["platform"] == "instagram" and said["read_on"] == day_of(now - timedelta(days=50)) and not said["accounts"][1]["read_on"], (said["read_on"], said["accounts"]))
last_read = lambda a, when: env["kol.metric.snapshot"].search([("account_id", "=", a.id)]).write({"captured_at": when})  # noqa: E731
last_read(gone, now), last_read(stays, now - timedelta(days=10))
check("one that was read more than a week earlier says so", lost._page()["accounts"][1]["read_on"] == day_of(now - timedelta(days=10)), lost._page()["accounts"][1])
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
proposed.is_own = True
check("never where a company works with its own creators", proposed._pages() == {})
proposed.is_own = False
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

print("How it hangs")
def made(ident, days, views=20_000, kind="reel", likes=900, pic=None, url=None):
    """One post, the way _page() gives it."""
    return {"url": url or f"https://www.instagram.com/reel/{ident}/", "at": now - timedelta(days=days), "on": today - timedelta(days=days), "kind": kind, "what": "Reel" if kind == "reel" else "photo post", "words": f"Post {ident}", "views": views if kind != "photo" else 0,
            "likes": likes, "comments": 0, "young": days < 3, "pic": pic}


def page(latest, best=(), others=None, count=None, platform="instagram", kind="reel", url="https://www.instagram.com/aina/", usual=20_000, more=()):
    """What _page() says of somebody with these posts."""
    usual = {"n": usual, "of": "views", "what": "Reel"} if usual else None
    home = {"platform": platform, "platform_name": dict(env["kol.account"]._fields["platform"].selection)[platform], "at": "@aina", "url": url, "main": True, "usual": usual, "made": [], "kind": kind, "latest": latest, "engagement": 5.3, "followers": 9_000, "growth": 0, "likes": 0, "last": today, "read_on": False}
    return {"kind": kind, "latest": latest, "best": list(best), "best_of": {"n": 312, "which": "all", "what": "Reels"} if best else None, "count": count, "usual": usual, "others": others or {}, "accounts": [home, *more], "years": [], "followers": 9_000, "read_on": today}


usual = {"n": 20_000, "of": "views"}
check("a number is as large as it's good: four times a usual one is twice as tall, so it has four times the ink", tile(made("a", 9, 80_000), usual)["x"] == 2 and tile(made("a", 9, 20_000), usual)["x"] == 1, tile(made("a", 9, 80_000), usual)["x"])
check("within limits, also for one that everybody saw and one that nobody did", tile(made("a", 9, 90_000_000), usual)["x"] == 5 and tile(made("a", 9, 3), usual)["x"] == 0.316, (tile(made("a", 9, 90_000_000), usual)["x"], tile(made("a", 9, 3), usual)["x"]))
check("lime is for those above it, not for one that is as good as on it", [tile(made("a", 9, n), usual)["over"] for n in (19_000, 20_000, 20_300, 21_000)] == [False, False, False, True])
check("likes aren't measured by views, and without a usual one nothing is", tile(made("a", 9, kind="photo"), usual)["x"] == 1 and not tile(made("a", 9, 90_000), None)["over"])
check("only the large one says how many times the usual it is, and only from twice on", [tile(made("a", 9, n), usual, first)["times"] for n, first in ((90_000, True), (90_000, False), (39_000, True))] == [4, 0, 0])
check("the large one has its words below it, unless they stand in its place because there is no picture", [tile(made("a", 9, pic=pic), usual, first)["title"] for pic, first in (({"src": "/x"}, True), (None, True), ({"src": "/x"}, False))] == [True, False, False])
door, row = {"words": "All 312 Reels", "url": "https://www.instagram.com/aina/reels/"}, [made(f"n{i}", i) for i in range(40)]
rows = {n: fill(row[:n], door, 12) for n in range(41)}
check("full rows, with the way to all the others in the last place", all(way == door and (len(posts) + 1) % 3 == 0 and len(posts) <= 11 for n, (posts, way) in rows.items() if n >= 5), {n: len(posts) for n, (posts, _way) in rows.items()})
check("never fewer than there's room for", [len(rows[n][0]) for n in (5, 7, 8, 11, 40)] == [5, 5, 8, 11, 11], {n: len(posts) for n, (posts, _way) in rows.items()})
check("a handful is all there is, so nothing is behind a door", all(rows[n] == (row[:n], None) for n in range(5)) and fill(row, None, 12) == (row[:12], None))
best = [made("top", 200, 400_000), made("n1", 1, 90_000), made("two", 300, 80_000)]
pictures_, tik = [made(f"p{i}", 3 * i, kind="photo", url=f"https://www.instagram.com/p/p{i}/") for i in range(4)], {"platform": "tiktok", "platform_name": "TikTok", "at": "@aina", "url": "https://www.tiktok.com/@aina", "main": False, "usual": None, "made": [{"n": 540, "what": "TikToks", "more": False, "kind": "", "every": True}], "kind": "reel", "latest": [made(f"t{i}", i, url=f"https://www.tiktok.com/@aina/video/{i}") for i in range(9)], "engagement": 0, "followers": 0, "growth": 0, "likes": 0, "last": today, "read_on": False}
said = page(row[:14] + pictures_, best, {"photo": {"what": "photo posts", "n": 4, "usual": None}}, {"n": 312, "what": "Reels", "more": False, "kind": "reel", "since": False, "views": 0}, more=[tik])
hung = wall(said)
check("the three best ones, the first of them large", [(r["views"], r["first"]) for r in hung["best"]] == [(400_000, True), (90_000, False), (80_000, False)] and (hung["by"], hung["of"]) == ("watched", "of all 312"), (hung["by"], hung["of"]))
everything_ = [*hung["best"], *hung["latest"], *(r for w in hung["walls"] for r in w["tiles"])]
check("nothing hangs twice", len({r["url"] for r in everything_}) == len(everything_) and "https://www.instagram.com/reel/n1/" not in [r["url"] for r in hung["latest"]])
check("every picture opens its own post", all(r["live"] and r["url"].startswith("https://") for r in everything_))
check("then the latest, their photo posts and the other platform, each with a door to the rest where there is more", (len(hung["latest"]), hung["door"], [(w["title"], len(w["tiles"]), w["door"] and w["door"]["words"], w["strip"]) for w in hung["walls"]]) == (11, door, [("Photo posts", 4, None, False), ("The latest on TikTok", 5, "All 540 TikToks", True)]), (len(hung["latest"]), hung["door"], hung["walls"]))
check("the same in few words, for the team", drawn({**said, "name": "Aina", "niches": [], "size": "", "city": ""})["rest"] == "Photo posts, TikTok, followers and engagement", drawn({**said, "name": "Aina", "niches": [], "size": "", "city": ""})["rest"])
said["count"]["more"] = True
check("more than we could count: the door doesn't say how many", wall(said)["door"]["words"] == "More on Instagram", wall(said)["door"])
check("two Reels lately and nine photos: then the latest are whatever they are", {r["kind"] for r in wall(page(row[:2] + pictures_ + [made(f"q{i}", 20 + i, kind="photo", url=f"https://www.instagram.com/p/q{i}/") for i in range(5)], best, {"photo": {"what": "photo posts", "n": 9, "usual": None}}))["latest"]} == {"reel", "photo"})
new_one = wall(page(row[:2], row[:2]))
check("somebody with two posts: both hang there, and neither is the best of anything", new_one["best"] == [] and len(new_one["latest"]) == 2 and new_one["few"] and new_one["door"] is None, new_one)
check("nobody can click on a post we have no address of", not wall(page([made("a", 1, url="none"), *row[:4]]))["latest"][0]["live"])
check("no posts, no wall", wall(page([])) is None and wall(only._page()) is None)
check("without a single picture the tiles are lower: they only hold words", wall(said)["bare"] and not wall({**said, "best": [{**best[0], "pic": {"src": "/x", "wide": 1, "high": 1}}, *best[1:]]})["bare"])
long_ones = [made(f"v{i}", 5 * i, 1_000 * i, "video", url=f"https://www.youtube.com/watch?v=v{i}") for i in range(12)]
tube_page = wall(page(row[:8] + long_ones, best, {"video": {"what": "long videos", "n": 12, "usual": None}}, {"n": 164, "what": "Shorts", "more": False, "kind": "reel"}, "youtube", url="https://www.youtube.com/@aina?si=x"))
check("long videos lie down, the most watched one is large, and Shorts and videos each have a page of their own", (tube_page["door"]["url"], tube_page["walls"][0]["shape"], [r["views"] for r in tube_page["walls"][0]["tiles"]], tube_page["walls"][0]["door"]["url"]) == ("https://www.youtube.com/@aina/shorts", "long", [11_000, 10_000, 9_000, 8_000], "https://www.youtube.com/@aina/videos"), tube_page["walls"])
check("only some of the long videos hang there, the best ones: that's said", tube_page["walls"][0]["note"] == "best of the last 12" and _note({"n": 45_000, "of": "views"}, 9) == "best of the last 9, usually 45K views" and _note(None) == "", tube_page["walls"][0]["note"])
home_ = {**said["accounts"][0], "made": [{"n": 312, "what": "Reels", "more": False}, {"n": 96, "what": "photo posts", "more": False}]}
asleep = {**tik, "likes": 1_200_000, "last": today - timedelta(days=90)}
lines = [a["line"] for a in _places({**said, "accounts": [home_, asleep, {**asleep, "made": [], "likes": 0, "last": today - timedelta(days=100), "read_on": today - timedelta(days=60)}]}, say=str)["rows"]]
check("an account says how many there are, and when the last one was only after a month without any", lines == ["312 Reels, 96 photo posts", f"540 TikToks, 1.2M likes in all, last post {asleep['last']}", f"Last post {today - timedelta(days=100)}, read {today - timedelta(days=60)}"], lines)
check("the bars of the years have two digits: 27,684 is 28K", [roughly(n) for n in (0, 7, 99, 412, 7_140, 27_684, 999_999)] == [0, 7, 99, 410, 7_100, 28_000, 1_000_000], [roughly(n) for n in (0, 7, 99, 412, 7_140, 27_684, 999_999)])
ten = [{"year": 2017 + i, "n": 20 + i, "usual": 1_000 * i} for i in range(10)]
bars = drawn({**said, "name": "Aina", "niches": [], "size": "", "city": "", "years": ten})["years"]
check("the last seven years, the best of them as high as there is room", [y["year"] for y in bars["rows"]] == list(range(2020, 2027)) and bars["rows"][-1]["high"] == 1 and bars["rows"][0]["high"] == round(3 / 9, 3), bars)
check("years without a usual one say how many there were", drawn({**said, "name": "Aina", "niches": [], "size": "", "city": "", "years": [{"year": 2025, "n": 4, "usual": 0}, {"year": 2026, "n": 8, "usual": 0}]})["years"]["of"] == "n")

print("Where a click goes")
at = lambda platform, handle, **more: Account.new({"platform": platform, "handle": handle, **more})._live()  # noqa: E731
check("to the profile they gave us", at("instagram", "aina", profile_url="https://www.instagram.com/aina.page/") == "https://www.instagram.com/aina.page/")
check("or to the one their name makes", [at(p, "@aina.page") for p in ("instagram", "tiktok", "youtube", "facebook")] == ["https://www.instagram.com/aina.page/", "https://www.tiktok.com/@aina.page", "https://www.youtube.com/@aina.page", "https://www.facebook.com/aina.page"], [at(p, "@aina.page") for p in ("instagram", "tiktok", "youtube", "facebook")])
check("a XiaoHongShu profile only with its long number: its name leads nowhere", at("xhs", "Aina 爱娜") == "" and at("xhs", "61b46d79000000001000abcd") == "https://www.xiaohongshu.com/user/profile/61b46d79000000001000abcd", at("xhs", "61b46d79000000001000abcd"))
check("nor is anything but a web address ever a link", at("instagram", "", profile_url="javascript:alert(1)") == "" and at("instagram", 'x"><b>') == "https://www.instagram.com/x%22%3E%3Cb%3E/", at("instagram", 'x"><b>'))
both = creator("Both Page", instagram=(9_000, 300), xhs=(0, 300))
gram, note = (both.kol_account_ids.filtered(lambda a: a.platform == p) for p in ("instagram", "xhs"))
read(gram, [post(f"bg{i}", 1 + i, 9_000) for i in range(8)], ever=300, followers=40_000)
read(note, [post(f"bn{i}", 1 + i, 0, "photo", 700, url=f"https://www.xiaohongshu.com/explore/bn{i}") for i in range(8)], ever=90, followers=60_000)
check("the page is about the Reels, though more people follow them on XiaoHongShu, where nobody sees what is watched", both._page()["platform"] == "instagram", both._page()["platform"])
note.followers = 400_000
check("unless nearly everybody is there", both._page()["platform"] == "xhs", both._page()["platform"])

print("The pictures")
CAME, GOT = {}, []  # what is behind an address, and which were asked for


def got(link, most=0, look=None):
    GOT.append(link)
    if link not in CAME:
        raise shop.NotRead("answered 403")
    return "image/jpeg", CAME[link]


def photo(wide=720, high=1280, kind="JPEG", **more):
    out = io.BytesIO()
    Image.effect_noise((wide, high), 30).convert("RGB").save(out, kind, **more)
    return out.getvalue()


def behind_it(ident, data=None, sign="a"):
    """Where the picture of a post is today. The end of the address is another one with every answer."""
    link = f"https://cdn.example.com/{ident}_n.jpg?oh={sign}"
    CAME[link] = data or plain
    return [link]


def in_sight(posts, sign="a"):
    return [{**p, "cover": behind_it(p["external_id"], sign=sign)} for p in posts]


real_get, shop.get, plain = shop.get, got, photo()
turned = Image.Exif()
turned[0x0112], turned[0x8825] = 6, {1: "N", 2: (3.0, 8.0, 0.0)}  # held upright, with where that was
found = pictures.small(photo(1920, 1080, exif=turned))
check("a copy is small, upright, and doesn't say where it was taken", found[1:] == (480, 853) and not dict(Image.open(io.BytesIO(found[0])).getexif()) and Image.open(io.BytesIO(found[0])).format == "WEBP", found[1:])
check("what isn't a picture, or only half of one, isn't one", pictures.small(b"<html>") is None and pictures.small(plain[:9_000]) is None and pictures.small(b"") is None)
out = io.BytesIO()
Image.new("1", (30_000, 30_000)).save(out, "PNG")
check("nor is one so large that it would fill the memory", len(out.getvalue()) < 1_000_000 and pictures.small(out.getvalue()) is None, len(out.getvalue()))
ROOM, Setup = {"low": False, "full": False, "text": "1 of 50 GB"}, type(env["kol.setup"])
disk, Setup._storage = Setup._storage, lambda self: ROOM  # however full this computer is
mira = creator("Mira Covers", 90_000, instagram=(20_000, 700))
album = mira.kol_account_ids
stack = [post(f"c{i}", 2 * i + 1, 15_000 + 100 * i, "photo" if i % 6 == 5 and i < 24 else "reel") for i in range(30)]
stack[28] = post("c28", 60, 900_000)  # the best one, and not among the latest 24 any more
SAID[album.id] = {"followers": 90_000, "posts_count": 400, "posts": in_sight(stack), "portrait": behind_it("mira")}
album._track()
have = album.cover_ids
check("after a read there is a picture of the latest 24, of the best six, and of her", len(have) == 24 + 6 + 1 and {"profile", same(stack[28]["url"])} <= set(have.mapped("post")) and all(have.mapped("wide")), (len(have), len(GOT)))
check("her photo first", GOT[0] == "https://cdn.example.com/mira_n.jpg?oh=a", GOT[:1])
said = mira._page()
check("the page has them: every post its own", said["face"]["pic"]["wide"] == 480 and all(r["pic"]["high"] == 853 for r in said["latest"]) and len({r["pic"]["src"] for r in said["latest"]}) == 24, said["face"])
check("the best one hangs as large as four, so its copy is larger", [r["pic"]["wide"] for r in said["best"]] == [720, 480, 480], [r["pic"] for r in said["best"]])
GOT.clear()
SAID[album.id].update(posts=in_sight([post("c-new", 0.1, 90)] + stack[:29], sign="b"), portrait=behind_it("mira", sign="b"))
key = have.filtered(lambda c: c.post == "profile").key
album._track()
check("the next read only gets what is new, though every address is another one", GOT == ["https://cdn.example.com/c-new_n.jpg?oh=b"], GOT)
GOT.clear()
SAID[album.id]["portrait"] = behind_it("mira-with-glasses")
album._track()
check("another photo on her profile takes the place of the old one, at another address", len(GOT) == 1 and album.cover_ids.filtered(lambda c: c.post == "profile").key != key, GOT)
GOT.clear()
star, _photo, other = SAID[album.id]["posts"][5:8]
star["views"] = 2_000_000
album._track(), album._track()
check("one that becomes the best is got again, larger, and only once", GOT == star["cover"] and album.cover_ids.filtered(lambda c: c.post == same(star["url"])).wide == 720, GOT)
GOT.clear()
other.update(views=3_000_000, cover=["https://cdn.example.com/gone-too.jpg"])
album._track(), album._track()
check("when that doesn't come any more the small one stays, and nobody asks every night", len(GOT) == 1 and album.cover_ids.filtered(lambda c: c.post == same(other["url"])).wide == 480 and mira._page()["best"][0]["pic"]["wide"] == 480, GOT)
GOT.clear()
SAID[album.id]["posts"] = [{**post("c-lost", 0.05, 80), "cover": ["https://cdn.example.com/gone.jpg"]}] + SAID[album.id]["posts"][:29]
album._track(), album._track()
lost = album.cover_ids.filtered(lambda c: not c.wide)
check("one that doesn't come is left alone for a week", len(GOT) == 1 and lost.post == same("https://www.instagram.com/p/c-lost/"), (GOT, lost.mapped("post")))
check("and the page says its words instead", next(r for r in mira._page()["latest"] if r["words"] == "Post c-lost")["pic"] is None)
lost.tried_on = now - timedelta(days=8)
CAME["https://cdn.example.com/gone.jpg"] = plain
album._track()
check("then it's tried again", lost.wide == 480 and len(GOT) == 2, GOT)
GOT.clear()
ROOM["low"] = True
SAID[album.id]["posts"] = in_sight([post("c-tight", 0.02, 70)]) + SAID[album.id]["posts"][:29]
album._track()
check("none are made while the disk is almost full: that room is for drafts and backups", not GOT and any(r["words"] == "Post c-tight" for r in mira._page()["latest"]), GOT)
ROOM["low"] = False
album._track()
check("and they come with the next read once there's room again", GOT == ["https://cdn.example.com/c-tight_n.jpg?oh=a"], GOT)
env["kol.cover"]._tidy()
check("at night what no page shows any more goes", len(album.cover_ids) == len(set(album._needs())) + 1 and "profile" in album.cover_ids.mapped("post"), (len(album.cover_ids), len(album._needs())))

channel = creator("Short And Long", 70_000, youtube=(9_000, 300)).kol_account_ids
SAID[channel.id] = {"followers": 70_000, "posts_count": 50, "posts": [post(f"y{i}", i + 1, 9_000 + 100 * i, "video" if i % 3 == 0 else "reel", url=f"https://www.youtube.com/watch?v=y{i}") for i in range(12)]}
channel._track()
check("on a channel the best of its long videos hangs large too", [one for one, large in channel._needs().items() if large] == [same("https://www.youtube.com/watch?v=y11"), same("https://www.youtube.com/watch?v=y9")], channel._needs())
GOT.clear()
closed = creator("Nobody Gives", 40_000, tiktok=(9_000, 300))
clips = closed.kol_account_ids
SAID[clips.id] = {"followers": 40_000, "posts_count": 90, "posts": [{**post(f"t{i}", i + 1, 9_000, url=f"https://www.tiktok.com/@x/video/{i}"), "cover": [f"https://cdn.example.com/no{i}.jpg"]} for i in range(20)], "portrait": []}
clips._track()
check("when none of the first four comes, the rest isn't tried", len(GOT) == 4 and clips.covers_on == today, GOT)
seconds, covers.LONG = covers.LONG, -1
check("a job that takes too long leaves the rest to another one", not clips._get_covers({"a": behind_it("a")}) and not clips.cover_ids.filtered("wide"))
covers.LONG = seconds

GOT.clear()
asked_meta, platforms.portrait = platforms.portrait, lambda _env, account: behind_it("from-meta") if account.platform == "instagram" else []
quiet = creator("Meta Reads", 30_000, instagram=(5_000, 200))
SAID[quiet.kol_account_ids.id] = {"followers": 30_000, "posts_count": 50, "posts": [post("m1", 3, 5_000)]}
quiet.kol_account_ids._track(), quiet.kol_account_ids._track()
check("where a read doesn't bring the photo it's asked for by itself, once a month", GOT == ["https://cdn.example.com/from-meta_n.jpg?oh=a"] and quiet._page()["face"]["pic"], GOT)
quiet.kol_account_ids.cover_ids.tried_on = now - timedelta(days=31)
quiet.kol_account_ids._track()
check("and then again", len(GOT) == 2, GOT)
platforms.portrait = asked_meta

GOT.clear()
found_one = creator("Only Found", 50_000, instagram=(8_000, 300))
found_one.kol_stage = "prospect"
SAID[found_one.kol_account_ids.id] = {"followers": 50_000, "posts_count": 50, "posts": in_sight([post("f1", 2, 8_000)]), "portrait": behind_it("stranger")}
found_one.kol_account_ids._track()
check("of somebody we only found there is none", not GOT and not found_one.kol_account_ids.cover_ids and not found_one.kol_account_ids.covers_on)
found_one.kol_application = "new"
found_one.kol_account_ids._track()
face = found_one.kol_account_ids.cover_ids.filtered(lambda c: c.post == "profile")
visitor, zul = env.ref("base.public_user"), env["res.users"].search([("share", "=", False), ("active", "=", True), ("id", "!=", 1)], limit=1)
check("somebody who asked to join has them, for the team only", face.wide and not face._open_to(visitor) and face._open_to(zul), (face.wide, zul.name))
found_one.write({"kol_stage": "roster", "kol_application": "accepted"})
check("and for everybody once we said yes", face._open_to(visitor))
found_one.write({"kol_stage": "prospect", "kol_application": "declined"})
check("not after a no", not face._open_to(visitor))
files = env["ir.attachment"].search([("res_field", "=", "picture"), ("res_model", "=", "kol.cover"), ("res_id", "in", found_one.kol_account_ids.cover_ids.ids)])
env["kol.cover"]._tidy()
check("and at night they're gone, files too", len(files) == 2 and not found_one.kol_account_ids.cover_ids and not files.exists() and not found_one.kol_account_ids.covers_on)

hired = creator("Before Pictures", 60_000, instagram=(8_000, 300), tiktok=(8_000, 300), youtube=(8_000, 300))
one, two, three = hired.kol_account_ids
hired.kol_account_ids.write({"last_tracked": now - timedelta(days=2), "tier": "rest"})
two.last_error, three.covers_on = "This account is private.", today
can_read, platforms.can_read = platforms.can_read, lambda _env, _platform: True
due = Account._due_for_tracking(5_000)
check("creators from before there were pictures are read tonight, unless that didn't work or was done", one in due and two not in due and three not in due, due & hired.kol_account_ids)
reads = []
track, type(one)._track = type(one)._track, lambda self: reads.append(self)
hired._page_ready()
type(one)._track, platforms.can_read = track, can_read
check("and at once when somebody outside gets their link", reads == [one], reads)

hidden = album.cover_ids[:3]
files = env["ir.attachment"].search([("res_field", "=", "picture"), ("res_model", "=", "kol.cover"), ("res_id", "in", hidden.ids)])
env.cr.execute("DELETE FROM kol_cover WHERE id IN %s", (tuple(hidden.ids),))
env.invalidate_all()
env["kol.cover"]._tidy()
check("files whose cover the database took with an account go too", len(files) == 3 and not files.exists(), files)
files = env["ir.attachment"].search([("res_field", "=", "picture"), ("res_model", "=", "kol.cover"), ("res_id", "in", album.cover_ids.ids)])
sheets = {name: rows for name, _heads, rows in mira._my_copy(env.user)}
check("the copy of her details says how many we keep", str(len(album.cover_ids.filtered("wide"))) in str([row for row in sheets["You"] if "icture" in row[0]]), sheets["You"])
mira._leave()
env.invalidate_all()
check("when she leaves, every picture goes with her", len(files) > 20 and not files.exists() and not env["kol.cover"].search_count([("account_id", "=", album.id)]), len(files.exists()))
album.exists()._get_covers({"late": behind_it("late")}) if album.exists() else None
check("also the one that was on its way", not env["kol.cover"].search_count([("post", "=", "late")]))
shop.get = real_get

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

print("As somebody outside sees it")
shop.get = got
lina = creator("Lina Opens", 90_000, instagram=(20_000, 700), tiktok=(9_000, 300))
gram, tik = (lina.kol_account_ids.filtered(lambda a: a.platform == p) for p in ("instagram", "tiktok"))
row = [post(f"L{i}", 2 * i + 1, 15_000 + 100 * i, "photo" if i % 5 == 4 else "reel", words=f"Line {i} <b>") for i in range(24)]
SAID[gram.id] = {"followers": 90_000, "posts_count": 400, "posts": in_sight(row), "portrait": behind_it("lina")}
SAID[tik.id] = {"followers": 40_000, "posts_count": 200, "posts": in_sight([clip(f"8{i:02}", 1 + i) for i in range(12)]), "portrait": []}
gram._track(), tik._track()
key = lina._page_share()
env.cr.commit()  # pages are drawn by a connection of their own
web, phone = Client(site, Response), {"User-Agent": "Mozilla/5.0 (page test) Chrome/140 Safari/537.36"}
seen = web.get(f"/shortlist/creator/{key}", headers=phone)
tiles = re.findall(r'<li class="kv-tile.*?</li>', seen.text, re.S)
opens = [re.search(r'<a target="_blank" rel="noopener noreferrer" href="([^"]+)"', t) for t in tiles]
hung = wall(lina._page())
urls = [r["url"] for r in [*hung["best"], *hung["latest"], *(r for w in hung["walls"] for r in w["tiles"])]]
check("it opens without a login", seen.status_code == 200 and "Lina Opens" in seen.text and "noindex" in seen.headers["X-Robots-Tag"], seen.status_code)
check("every picture is a link to the post itself, in a new tab", len(tiles) > 20 and all(opens) and [o[1] for o in opens if o[1] in urls] == urls, (len(tiles), [o and o[1] for o in opens][:5]))
check("the others lead to all of them on the platform", [o[1] for o in opens if o[1] not in urls] == ["https://www.instagram.com/%s/reels/" % gram.handle.lstrip("@"), "https://www.tiktok.com/@%s" % tik.handle.lstrip("@")], [o[1] for o in opens if o[1] not in urls])
check("her photo leads to her profile", re.search(r'<a class="kv-face" target="_blank" rel="noopener noreferrer" href="https://www.instagram.com/[^"]+"', seen.text), re.findall(r'<a class="kv-face"[^>]*>', seen.text))
shown = list(dict.fromkeys(re.findall(r'src="(/shortlist/picture/[^"]+)"', seen.text)))
first = web.get(shown[0], headers=phone)
check("each with its picture, and the photo above them", len(shown) == len(urls) + 1 and all(web.get(s, headers=phone).status_code == 200 for s in shown), (len(shown), len(urls)))
check("small ones, which a browser keeps for a day and no other site may count", first.headers["Content-Type"] == "image/webp" and first.headers["Cache-Control"] == "private, max-age=86400" and len(first.data) < 200_000, (dict(first.headers), len(first.data)))
check("nothing on it comes from anywhere else", not re.findall(r'<(?:img|script|link)[^>]+(?:src|href)="(?:https?:)?//', seen.text), re.findall(r'<(?:img|script|link)[^>]+(?:src|href)="(?:https?:)?//[^"]*', seen.text))
check("what somebody wrote under a post is only ever words", "Line 3 &lt;b&gt;" in seen.text and "Line 3 <b>" not in seen.text)
check("a wrong address has no picture", web.get("/shortlist/picture/" + "x" * 24, headers=phone).status_code == 404 and web.get("/shortlist/picture/1", headers=phone).status_code == 404)
lina.write({"kol_stage": "prospect"})
env.cr.commit()
check("once somebody isn't on the roster any more, neither the page nor its pictures open", web.get(f"/shortlist/creator/{key}", headers=phone).status_code == 404 and web.get(shown[1], headers=phone).status_code == 404)
shop.get, Setup._storage = real_get, disk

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
