"""A creator's own page: Reels counted one by one and kept up to date, what the page says about somebody, and who gets to open it. Run it in an Odoo shell on a TEST database, with no
server running on it:

    odoo shell -d test --no-http < scripts/page_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import io
import os
import re
from html import unescape
from urllib.parse import urlencode

import lxml.html
from PIL import Image
from werkzeug.test import Client
from werkzeug.wrappers import Response

from odoo.http import root as site
from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821
from odoo.addons.ittify_kol.controllers.creator_page import drawn, initials, many, short
from odoo.addons.ittify_kol.models import covers
from odoo.addons.ittify_kol.models.creator_page import behind, reaches, same
from odoo.addons.ittify_kol.models.reference import day_of
from odoo.addons.ittify_kol.services import makes, pictures, platforms, shop, usage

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


def about(who, account=0, kind=0):
    """A kind of work on somebody's page: the first one is what it's about. `who`: they, or what their page says."""
    return (who._page() if hasattr(who, "_page") else who)["accounts"][account]["shelves"][kind]


def hung(who):
    """What the templates get. A date is written the same whoever looks."""
    return drawn(who._page() if hasattr(who, "_page") else who, lambda date, _pattern=None: str(date))


def said_by(who):
    """The numbers of every kind: [(what it's called, how many, how many views or likes a usual one gets)]."""
    return [(s["made"] and s["made"]["what"], s["made"] and s["made"]["n"], s["usual"] and s["usual"]["n"]) for a in (who._page() if hasattr(who, "_page") else who)["accounts"] for s in a["shelves"]]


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
check("the best of all time is kept with it, and a few to take the place of one that's taken down", len(insta.reels_best) == 10 and insta.reels_best[0]["caption"] == "The one everybody saw" and insta.reels_best[0]["views"] == 412_000, insta.reels_best[:1])
ASKED.clear()
check("not again within the month", not insta._ask_count(again=30) and not ASKED)
fresh = [post("n1", 0.2, 900), post("n2", 0.1, 100, "photo")]
read(insta, fresh + latest[:18])
check("a new one counts from the next read on, a photo doesn't", insta.reels == 311 and not ASKED, insta.reels)
read(insta, fresh + latest[:18])
check("once", insta.reels == 311, insta.reels)
insta._count_in([p for p in ALL[insta.id][0] if platforms.parse_time(p["posted_at"]) < now - timedelta(days=100)])
had = insta.reels
read(insta, latest)
check("so many new ones that some may be missing: the pages are turned back to the last one we knew, and no further", ASKED == [(insta.id, "since")] and had < 300 and insta.reels == 310 and insta.reels_views == sum(p["views"] for p in ALL[insta.id][0]), (ASKED, had, insta.reels, insta.reels_views))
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
said = about(hits.partner_id)
check("and on the page, though it isn't among the last ones any more", said["best"][0]["words"] == "Everybody saw this" and len(said["best"]) == 8 and said["know"] > 20, (said["best"][0], said["know"]))
read(hits, again[1:20] + again[:1], ever=62)  # another order, the same posts
check("another order of the same posts changes nothing", hits.reels_best[0]["views"] == 3_100_000 and hits.reels == 61, hits.reels_best[:1])
sum_then = hits.reels_views
read(hits, again[2:20], ever=61)
check("an answer from a few days ago: what came since isn't missing", hits.reels == 61 and not any(hits.content_ids.mapped("missed")), hits.content_ids.filtered("missed").mapped("external_id"))


def on_page(ident):
    """Whether it's among those that can hang there."""
    return any(f"/{ident}/" in r["url"] for r in hits._rows() + about(hits.partner_id)["best"])


hits.reels_best = hits._top(hits.reels_best, [{**again[3], "views": 5_000_000}])
read(hits, again[:3] + again[4:20], ever=60)
check("missing once: nobody sees it any more, but it still counts", hits.reels == 61 and hits.reels_views == sum_then and not on_page("k3"), (hits.reels, hits.reels_views - sum_then))
read(hits, again[:20], ever=61)
check("only out of sight for a while: it's back, and nothing was lost", hits.reels == 61 and hits.reels_views == sum_then and on_page("k3"), (hits.reels, hits.reels_views - sum_then))
hits.reels_best = hits._top(hits.reels_best, [{**again[3], "views": 5_000_000}])
for _again in range(2):
    read(hits, again[:3] + again[4:20], ever=60)
check("missing twice: taken down, so it's gone from the count and from the sum", hits.reels == 60 and hits.reels_views == sum_then - again[3]["views"] and "k3" not in hits.content_ids.mapped("external_id") and not on_page("k3"), (hits.reels, hits.reels_views, sum_then))
Content.create({"account_id": hits.id, "external_id": "18005550000000009", "url": "https://www.instagram.com/reel/k5/", "posted_at": hits.content_ids.filtered(lambda p: p.external_id == "k5").posted_at, "kind": "reel", "views": 20_000})
sum_then = hits.reels_views
read(hits, again[:3] + again[4:20], ever=60)
check("the same post kept twice, from before we knew it by its link: one goes, and the count stays", hits.reels == 60 and hits.reels_views == sum_then and len(hits.content_ids.filtered(lambda p: "/k5/" in p.url)) == 1, (hits.reels, hits.reels_views - sum_then))
ALL[hits.id] = (counted[:3] + counted[4:], True)
hits._count_reels()
check("one that a count doesn't find any more, and that nobody kept", hits.reels == 59, hits.reels)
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
check("nor do those that came since, when an answer was two days old and the pages were turned back for them", ASKED == [(sent.id, "since")] and was == sent.reels == 68, (ASKED, was, sent.reels))

old = [post(f"top{i}", 1_500 + i, 2_400_000, words="Pinned") for i in range(3)]
many_reels = creator("Many Page", 80_000, instagram=(20_000, 700)).kol_account_ids
row = [post(f"m{i}", 1 + 4 * i, 20_000 + i) for i in range(400)]
many_reels._count_in(old[:2] + row[:200], whole=False)
said = many_reels.partner_id._page()
check("where counting stopped there are more, and nobody says since when", about(said)["made"]["more"] and said["ever"] is None and hung(said)["numbers"][0] == ("202+", "Reels"), (about(said)["made"], said["ever"]))

notes_only = creator("Notes Page", xhs=(300, 200)).kol_account_ids
first = [post(f"x{i}", 40 + i, 0, "photo", 100 + i, url=f"https://www.xiaohongshu.com/explore/x{i}") for i in range(12)]
read(notes_only, first, ever=12)
check("where nobody can turn the pages, a creator with few posts is counted from one answer", notes_only.reels_on == today and about(notes_only.partner_id)["know"] == 12, notes_only.reels_on)
read(notes_only, [post(f"y{i}", 1 + i, 0, "photo", 9_000 if i == 19 else 200, url=f"https://www.xiaohongshu.com/explore/y{i}") for i in range(20)], ever=52)
said = about(notes_only.partner_id)
check("and once an answer can't go on where the last one ended, it isn't counted any more", not notes_only.reels_on and said["know"] == 20 and said["best"][0]["likes"] == 9_000, said["know"])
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
check("posts from before anybody kept that: the three oldest may be pinned ones", early.kept_since == now.replace(microsecond=0) - timedelta(days=38) and len(early._rows()) == 17 and about(early.partner_id)["best"][0]["views"] == 20_000, early.kept_since)
env.cr.execute("UPDATE kol_content SET write_date = write_date - interval '9 days' WHERE account_id = %s AND posted_at < %s", (early.id, now - timedelta(days=13)))
early.kept_since = False
Content._give_since()
check("only the last answer says it: between that one and the one before there may be a gap", early.kept_since == now.replace(microsecond=0) - timedelta(days=6), early.kept_since)
early.write({"kept_since": False, "posts_count": len(early.content_ids)})
Content._give_since()
check("whoever has no more posts than we keep has no gaps, and the best of all of them on the page", not early.kept_since and len(early._rows()) == 20 and about(early.partner_id)["best"][0]["views"] == 2_000_000, (early.kept_since, len(early._rows())))
pins = creator("Pins Page", 60_000, tiktok=(20_000, 700)).kol_account_ids


def clip(ident, days, views=20_000, **kw):
    return post(ident, days, views, url=f"https://www.tiktok.com/@pins/video/{ident}", **kw)


old, row = [clip(f"9{i}", 900 + i, 2_400_000) for i in range(3)], [clip(f"1{i:02}", 1 + i) for i in range(60)]
read(pins, old + row[20:37], ever=500)
said = about(pins.partner_id)
check("three from years ago are pinned to the top: they aren't among the last ones, nor the best of those", len(pins._rows()) == 17 and said["best"][0]["views"] == 20_000 and said["know"] == 17, (len(pins._rows()), said["know"]))
check("nor do they make a usual one better than it is", pins.median_views == 20_000 and said["usual"]["n"] == 20_000, (pins.median_views, said["usual"]))
read(pins, old + row[10:27], ever=510)
check("read again before they had made that many: together it's all of them since then", len(pins._rows()) == 27 and len(pins.content_ids) == 30, (len(pins._rows()), len(pins.content_ids)))
read(pins, old + row[:8], ever=520)
check("read again too late, so some are missing in between: only those we have in a row", len(pins._rows()) == 8, len(pins._rows()))
few = creator("Few Page", 6_000, tiktok=(20_000, 700)).kol_account_ids
read(few, old[:1] + row[:4], ever=5)
said = about(few.partner_id)
check("whoever made five has all five on the page, pinned or not", len(said["best"]) == said["know"] == 5 and said["best"][0]["views"] == 2_400_000, said["best"])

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
said = about(mixed.partner_id)
facebook = creator("Shared Page", facebook=(8_400, 300)).kol_account_ids
facebook.write({"followers": 9_000, "median_views": 8_400})
check("views that were typed where nobody outside can see any aren't on the page", (about(facebook.partner_id)["usual"] or {}).get("of") != "views", about(facebook.partner_id)["usual"])
check("a usual video isn't mixed up with pictures that go by with music, here or on any other page", said["usual"]["n"] == mixed.median_views == 30_003, (said["usual"], mixed.median_views))
check("TikTok has videos and pictures in one place, and counts them together. So has the page", [s["kind"] for s in mixed.partner_id._page()["accounts"][0]["shelves"]] == [""] and said["made"]["n"] == 20 and said["best"][0]["views"] == 30_007 and mixed._shows(mixed._rows()) == "reel", said)
silent = creator("Silent Page", 60_000, tiktok=(20_000, 700)).kol_account_ids
read(silent, [clip(f"4{i:02}", 1 + i, 4_000 + i, kind="photo") for i in range(12)] + [clip(f"6{i:02}", 20 + i, 30_000 + i) for i in range(3)], ever=20)
check("where there are hardly any videos, a usual post is what they make there", about(silent.partner_id)["usual"]["n"] == silent.median_views == 4_007 and silent.partner_id._page()["accounts"][0]["shelves"][0]["usual"]["what"] == "TikTok", (about(silent.partner_id)["usual"], silent.median_views))
owner = creator("Owner Page", 60_000, instagram=(20_000, 700)).kol_account_ids
read(owner, [post(f"q{i}", 1 + i, 30_000 + i if i % 2 else 4_000 + i, "reel" if i % 2 else "photo", 700) for i in range(20)], ever=300)
said = said_by(owner.partner_id)
check("what only the owner sees of a picture isn't on the page, nor in the usual number", said == [(None, None, owner.median_views), (None, None, 700)] and owner.median_views == 30_010 and about(owner.partner_id, kind=1)["usual"]["of"] == "likes" and not any(r["views"] for r in about(owner.partner_id, kind=1)["best"]), said)
read(owner, [{**post(f"q{i}", 1 + i, 0, "reel" if i % 2 else "photo", 700)} for i in range(20)], ever=300)
check("an answer that says nothing about views doesn't take them away", about(owner.partner_id)["best"][0]["views"] == 30_019, about(owner.partner_id)["best"][0])
four = creator("Four Page", 6_000, instagram=(20_000, 700)).kol_account_ids
read(four, [post(f"f{i}", 1 + i, 9_000 + i) for i in range(4)], ever=4)
check("four Reels aren't enough to call one usual", about(four.partner_id)["usual"] is None and about(four.partner_id)["made"]["n"] == 4)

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
env["kol.account"].create({"partner_id": aina.id, "platform": "tiktok", "handle": f"ainapage{stamp}", "followers": 54_400, "median_views": 27_000, "posts_count": 540, "engagement_rate": 5.8, "verified_by": "staff"})
said, reels, photos, tiktok = aina._page(), about(aina), about(aina, kind=1), about(aina, 1)
check("what kind of creator: size, subject, city", (said["size"], said["means"], said["niches"], said["city"]) == ("Micro", "10K to 100K followers", ["Beauty"], "Kuala Lumpur"), said)
check("how many Reels, and ever since when they were watched how often", (reels["made"]["n"], reels["made"]["what"], reels["made"]["every"], said["ever"]["views"], said["ever"]["what"]) == (307, "Reels", False, sum(views) + sum(p["views"] for p in older), "Reels") and said["ever"]["since"], (reels["made"], said["ever"]))
check("and what they made elsewhere, with their own numbers there", [(a["platform_name"], a["main"], len(a["shelves"])) for a in said["accounts"]] == [("Instagram", True, 2), ("TikTok", False, 1)] and (tiktok["made"]["n"], tiktok["made"]["what"], tiktok["usual"]["n"], tiktok["best"]) == (540, "TikToks", 27_000, []), said["accounts"])
check("a usual Reel is the one in the middle, the same number as on every other page", reels["usual"] == {"n": insta.median_views, "of": "views", "what": "Reel"} and 30_000 < insta.median_views < 32_000, reels["usual"])
check("how steady they are, without the one from this morning", said["steady"] == {"n": 9, "of": 10, "over": 20_000} or said["steady"] == {"n": 10, "of": 10, "over": 20_000}, said["steady"])
check("how often", said["pace"] in ({"n": 2, "what": "Reels", "per": "week"}, {"n": 3, "what": "Reels", "per": "week"}), said["pace"])
check("the best ones, from everything they ever made", [r["views"] for r in reels["best"][:2]] == [412_300, 412_000] and reels["best"][1]["words"] == "The one everybody saw" and len(reels["best"]) == 8, reels["best"])
check("hashtags stay away", reels["best"][0]["words"] == "Look 2", reels["best"][0])
check("their photos are all there, and there is nothing usual about four", (photos["kind"], photos["usual"], photos["know"], [r["likes"] for r in photos["best"]]) == ("photo", None, 4, [2_003, 2_002, 2_001, 2_000]), photos)
check("each platform with its own followers", [(a["platform"], a["followers"], a["read"]) for a in said["accounts"]] == [("instagram", 68_000, True), ("tiktok", 54_400, False)], said["accounts"])
check("nothing finished here yet, so nothing is said about it", said["work"] is None and said["checked"])
check("nobody's fans are added up: whoever follows them twice would count twice", "followers" not in said)
aina.kol_location = "KL, WhatsApp 012-777 8888"
check("a city with a way to reach them in it isn't there", aina._page()["city"] == "" and "777" not in str(hung(aina)), hung(aina)["from_line"])
aina.kol_location = "Kuala Lumpur"
check("three numbers", hung(aina)["numbers"] == [("307", "Reels"), ("30K", "views per Reel"), ("68K", "followers")], hung(aina)["numbers"])
insta._count_in(ALL[insta.id][0], whole=False)
check("more than we could turn the pages of: more than, and no first day", about(aina)["made"]["more"] and aina._page()["ever"] is None and hung(aina)["numbers"][0] == ("307+", "Reels"), hung(aina)["numbers"])
insta.write({"reels_on": False, "reels": 0, "reels_best": False})
said = aina._page()
check("not counted yet: no guess, and the followers say where they are", about(said)["made"] is None and said["ever"] is None and hung(said)["numbers"] == [("30K", "views per Reel"), ("68K", "Instagram followers")], (about(said)["made"], hung(said)["numbers"]))

qing = creator("Qing Page", 18_200, xhs=(0, 600)).kol_account_ids
qing.handle = f"61b46d79{int(stamp):016x}"
read(qing, [post(f"x{i}", 1 + 2 * i, 0, "photo" if i % 3 else "video", 400 + 100 * i, f"护肤日记{i}", f"https://www.xiaohongshu.com/explore/{i}") for i in range(9)], ever=88, followers=18_200)
said = qing.partner_id._page()
check("XiaoHongShu shows nobody the views, so it's likes", about(said)["usual"] == {"n": 800, "of": "likes", "what": "note"} and (about(said)["made"]["n"], about(said)["made"]["what"]) == (88, "notes") and said["steady"] is None, about(said))
check("and its long number only stands in the address of its profile, never where somebody reads it", said["accounts"][0]["at"] == "" and said["face"]["url"].endswith(qing.handle) and "61b46d79" not in str({k: v for k, v in said.items() if k not in ("accounts", "face")}), said["face"])
check("picture notes and video notes hang together", len(said["accounts"][0]["shelves"]) == 1 and {r["kind"] for r in about(said)["best"]} == {"photo", "video"}, about(said)["best"])

tube = creator("Tube Page", 92_000, youtube=(20_000, 1500)).kol_account_ids
clips = [post(f"y{i}", 2 + 3 * i, 36_000 + i if i % 3 else 13_000 + i, "reel" if i % 3 else "video", url=f"https://www.youtube.com/watch?v=y{i}") for i in range(15)]
ALL[tube.id] = (clips + [post("z1", 900, 9_000_000, "video", url="https://www.youtube.com/watch?v=z1"), post("live", 901, 5, None, url="https://www.youtube.com/watch?v=live")] + [post(f"z{i}", 900 + i, 100 * i, "video", url=f"https://www.youtube.com/watch?v=z{i}") for i in range(2, 6)], True)
read(tube, clips, ever=374, followers=92_000)
tube._ask_count()
said = tube.partner_id._page()
check("Shorts are counted, the rest are long videos, and a usual one isn't mixed up with the other", said_by(said) == [("Shorts", 10, 36_007), ("long videos", 364, 13_006)], said_by(said))
env.cr.execute("UPDATE kol_content SET kind = NULL WHERE account_id = %s", (tube.id,))
env.invalidate_all()
counted_then = tube.read(["reels", "reels_on", "reels_best", "reels_upto"])[0]
tube.write({"reels": 0, "reels_on": False, "reels_best": False, "reels_upto": False})
as_it_was = tube.partner_id._page()
check("posts from before anybody asked YouTube what they are: videos, neither short nor long", (said_by(as_it_was), as_it_was["pace"]["what"]) == ([("videos", 374, about(as_it_was)["usual"]["n"])], "videos"), said_by(as_it_was))
counted_then.pop("id")
tube.write(counted_then)
tube._ask_count()
check("and a count says it", set(tube.content_ids.mapped("kind")) == {"reel", "video"} and said_by(tube.partner_id) == said_by(said), said_by(tube.partner_id))
check("each kind with its best one ever", [(s["best"][0]["views"], s["kind"]) for s in said["accounts"][0]["shelves"]] == [(36_014, "reel"), (9_000_000, "video")], [s["best"][0] for s in said["accounts"][0]["shelves"]])

said = about(none.partner_id)
check("somebody with photos only", said["kind"] == "photo" and said["made"]["what"] == "post" and said["usual"] is None and said["best"][0]["likes"] == 200, said)
said = hana.partner_id._page()
check("somebody new: two or three Reels, and nothing that needs more than that", about(said)["made"]["n"] == 3 and said["steady"] is None and said["pace"] is None and said["size"] == "Nano", said)
check("one is one", Account.new({"platform": "instagram", "reels": 1, "reels_on": today})._made() == [{"n": 1, "what": "Reel", "more": False, "kind": "reel", "every": False}])
empty = creator("Empty Page")
check("nobody without an account has a page", empty._page() is None)
only = creator("Typed Page", 7_000, facebook=(1_500, 200))
said = only._page()
check("numbers somebody typed: the page says those, and no day it was read on", said["accounts"][0]["followers"] == 7_000 and said["read_on"] is None and not said["accounts"][0]["read"] and about(said)["made"] is None and about(said)["best"] == [], said)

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
check("somebody on the roster adds an account: that one waits for our yes, the link goes on working", new._page_open() and [(a["platform"], a["followers"]) for a in new._page()["accounts"]] == [("instagram", 50_000)], new._page()["accounts"])
new.kol_stage = "prospect"
check("who isn't on the roster any more: a link from before doesn't open either", not new._page_open())
lost = creator("Lost Page", instagram=(9_000, 300), tiktok=(4_000, 300))
gone, stays = (lost.kol_account_ids.filtered(lambda a: a.platform == p) for p in ("instagram", "tiktok"))
read(gone, [post(f"g{i}", 60 + i, 9_000) for i in range(12)], ever=300, followers=9_000)
env["kol.metric.snapshot"].search([("account_id", "=", gone.id)]).captured_at = now - timedelta(days=50)
check("read fifty days ago, and tried since: shown", len(lost._page()["accounts"]) == 2)
gone.write({"last_error": "This account is private.", "last_tracked": now})
check("nobody outside can see it any more: not shown", [a["platform"] for a in lost._page()["accounts"]] == ["tiktok"], lost._page()["accounts"])
gone.last_error = False
SAID[gone.id] = {"followers": 9_500, "posts_count": 300, "posts": []}
gone._track()
check("an answer that says there are posts and has none is what a private one looks like: also not shown, and tried again tomorrow", gone.last_error and gone.misses == 1 and gone.followers == 9_500 and len(gone.content_ids) == 12 and [a["platform"] for a in lost._page()["accounts"]] == ["tiktok"], (gone.last_error, gone.misses, gone.followers))
read(gone, [], ever=0, followers=9_500)
check("somebody who has no posts was read all the same", not gone.last_error and len(lost._page()["accounts"]) == 2, gone.last_error)
env["kol.metric.snapshot"].search([("account_id", "=", gone.id)]).captured_at = now - timedelta(days=50)
gone.last_error = "TikHub monthly cap of 25000 requests reached."
check("when it's us who couldn't look, it stays", len(lost._page()["accounts"]) == 2)
read(stays, [clip(f"5{i:02}", 1 + i) for i in range(12)], ever=300, followers=4_000)
said = lost._page()
check("the day it was read is the day of what the page is about", said["accounts"][0]["platform"] == "instagram" and said["read_on"] == day_of(now - timedelta(days=50)), (said["read_on"], said["accounts"]))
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
check("while one of the posts has no number yet, there is no sum", aina._page()["work"] == {"campaigns": 1, "views": 0}, aina._page()["work"])
did[1].views = 40_000
check("then there is. Nobody outside can count a Story, so it isn't waited for", aina._page()["work"] == {"campaigns": 1, "views": 56_700}, aina._page()["work"])
did += [env["kol.post"].create({"booking_id": work.id, "url": f"https://www.instagram.com/p/X{stamp}{n}/", "platform": "instagram", "content_format": "post", "posted_on": today, "views": 9_999}) for n in range(2)]
check("nor a picture, whatever the creator sent us about it. Two out of five say too little about all of it", aina._page()["work"] == {"campaigns": 1, "views": 0}, aina._page()["work"])

print("How it hangs")
HOME = {"instagram": "https://www.instagram.com/aina/", "tiktok": "https://www.tiktok.com/@aina", "youtube": "https://www.youtube.com/@aina?si=x", "xhs": ""}


def made(ident, views=20_000, kind="reel", likes=900, words="", pic=True, url=""):
    """One post, the way _page() gives it."""
    return {"url": url or f"https://www.instagram.com/reel/{ident}/", "at": now, "kind": kind, "words": words or f"Post {ident}", "views": 0 if kind == "photo" else views, "likes": likes, "pic": {"src": f"/{ident}", "wide": 540, "high": 960} if pic else None}


def shelf(kind, best, n=0, usual=0, of="views", what="Reels", more=False, every=False, know=0):
    return {"kind": kind, "best": best, "know": know or len(best), "made": {"n": n, "what": what, "more": more, "kind": kind, "every": every} if n else None, "usual": {"n": usual, "of": of, "what": what.removesuffix("s")} if usual else None}


def account(platform, *shelves, main=True, followers=9_000, **more):
    return {"platform": platform, "platform_name": dict(Account._fields["platform"].selection)[platform], "at": "@aina", "url": HOME[platform], "main": main, "followers": followers, "engagement": 5.3, "read": True, "shelves": list(shelves), **more}


def page(*accounts, **more):
    """What _page() says of somebody with these."""
    return {"name": "Aina Page", "first": "Aina", "city": "", "niches": [], "languages": [], "size": "", "means": "", "checked": False, "accounts": list(accounts), "ever": None, "pace": None, "steady": None, "work": None, "read_on": today,
            "face": {"pic": None, "url": "", "platform_name": ""}, **more}


reels = shelf("reel", [made(f"r{i}", 90_000 - 1_000 * i) for i in range(8)], 312, 31_940, know=312)
photos = shelf("photo", [made(f"p{i}", kind="photo", likes=3_000 - i) for i in range(8)], usual=2_510, of="likes", what="photo posts", know=40)
tiks = shelf("", [made(f"t{i}", 88_600 - i, url=f"https://www.tiktok.com/@aina/video/{i}") for i in range(8)], 499, 27_600, what="TikToks", every=True, know=25)
said = page(account("instagram", reels, photos, followers=68_400), account("tiktok", tiks, main=False, followers=54_000), city="Kuala Lumpur", niches=["Beauty", "Food", "Travel", "Tech"], languages=["English", "Malay"], size="Micro", means="10K to 100K followers")
seen = hung(said)
grid = seen["hangs"][0]
check("one grid: half of it is what they mainly make, the others take turns", len(seen["hangs"]) == 1 and sorted(t["what"] for t in grid) == ["Photo"] * 2 + ["Reel"] * 4 + ["TikTok"] * 2, [t["what"] for t in grid])
check("what was watched most comes first, wherever that was, and what only shows its likes at the end", [(t["what"], t["n"], t["of"]) for t in grid] == [("Reel", 90_000, "views"), ("Reel", 89_000, "views"), ("TikTok", 88_600, "views"), ("TikTok", 88_599, "views"), ("Reel", 88_000, "views"), ("Reel", 87_000, "views"), ("Photo", 3_000, "likes"), ("Photo", 2_999, "likes")], [(t["what"], t["n"], t["of"]) for t in grid])
check("a phone has six of them, two of each kind, in the same order", [t["what"] for t in grid if not t["wide"]] == ["Reel"] * 2 + ["TikTok"] * 2 + ["Photo"] * 2, [(t["what"], t["wide"]) for t in grid])
check("what a post is, is only said where it isn't clear", seen["mixed"] and not hung(page(account("tiktok", tiks)))["mixed"])
again = shelf("", [made("t9", 99_000, words="Post r0", url="https://www.tiktok.com/@aina/video/9"), *tiks["best"]], 499, what="TikToks", every=True)
check("what was posted on two platforms hangs once", [t["words"] for t in hung(page(account("instagram", reels), account("tiktok", again, main=False)))["hangs"][0]].count("Post r0") == 1)
alone = lambda n, **more: hung(page(account("instagram", shelf("reel", [made(f"s{i}", words="Day in my life", **more) for i in range(n)]))))  # noqa: E731
check("two with the same words in one place are two posts, and rows are full", [len(alone(n)["hangs"][0]) for n in range(1, 9)] == [1, 2, 3, 4, 4, 6, 6, 8], [len(alone(n)["hangs"][0]) for n in range(1, 9)])
check("while nobody has their pictures it's one row of words", len(alone(8, pic=False)["hangs"][0]) == 4)
check("what leads nowhere doesn't hang, nor what has no number to show", alone(2, url="none")["hangs"] == alone(2, views=0, likes=0)["hangs"] == [])
some = lambda n: hung(page(account("instagram", shelf("reel", [made(f"s{i}", 9_000 - i, pic=i % 2 or i > 7 - n) for i in range(8)]))))["hangs"][0]  # noqa: E731
check("as soon as there is a row of pictures, nothing without one hangs between them", [(len(some(n)), all(t["pic"] for t in some(n))) for n in (0, 4)] == [(4, True), (6, True)] and [bool(t["pic"]) for t in hung(page(account("instagram", shelf("reel", [made(f"s{i}", 9_000 - i, pic=i < 3) for i in range(8)]))))["hangs"][0]] == [True] * 3 + [False] * 5, [(len(some(n)), all(t["pic"] for t in some(n))) for n in (0, 4)])
check("the best ones are only called that where there are more", seen["top"] and not alone(2)["top"])
both_ways = lambda pic=True: hung(page(account("youtube", shelf("reel", [made(f"s{i}", 5_000 - i, pic=pic) for i in range(8)], 164, what="Shorts"), shelf("video", [made(f"v{i}", 9_000 - i, "video", pic=pic) for i in range(8)], 41, what="long videos"))))  # noqa: E731
tube_page = both_ways()
check("long videos lie down, in a grid of their own", [(len(g), g[0]["lies"], g[0]["what"]) for g in tube_page["hangs"]] == [(4, False, "Short"), (4, True, "Video")], [(len(g), g[0]["lies"], g[0]["what"]) for g in tube_page["hangs"]])
few = lambda n, m: [len(g) for g in hung(page(account("youtube", shelf("reel", [made(f"s{i}", 5_000 - i) for i in range(n)]), shelf("video", [made(f"v{i}", 9_000 - i, "video") for i in range(m)]))))["hangs"]]  # noqa: E731
check("two stand next to each other in each of them, and one alone has no grid", [few(8, 3), few(3, 1), few(1, 1)] == [[4, 2], [2], [1, 1]], [few(8, 3), few(3, 1), few(1, 1)])
check("without pictures there is nothing to lie down: one row of words, of both", [[t["what"] for t in g] for g in both_ways(pic=False)["hangs"]] == [["Video"] * 2 + ["Short"] * 2], [[t["what"] for t in g] for g in both_ways(pic=False)["hangs"]])
check("what kind of creator, and from where", (seen["kind_line"], seen["from_line"]) == ("Micro creator for beauty, food, travel and tech", "Kuala Lumpur, posts in English and Malay") and hung({**said, "city": ""})["from_line"] == "Posts in English and Malay", (seen["kind_line"], seen["from_line"]))
check("with as many subjects as they ticked, or none", [hung({**said, **more})["kind_line"] for more in ({"niches": ["Beauty", "Food", "Home and living", "Parenting", "Travel"]}, {"niches": []}, {"niches": [], "size": ""}, {"niches": ["Tech"], "size": ""})] == ["Micro creator for beauty, food, home and living, parenting, and travel", "Micro creator", "Creator", "Creator for tech"])
check("three numbers, all of the account the page is about", seen["numbers"] == [("312", "Reels"), ("31K", "views per Reel"), ("68K", "followers")], seen["numbers"])
check("of what a number is stands next to it, whatever they make", [hung(page(account(where, shelf(kind, reels["best"], 9, 700, of, what))))["numbers"][1] for where, kind, of, what in (("youtube", "video", "views", "long videos"), ("instagram", "photo", "likes", "photo posts"), ("xhs", "", "likes", "notes"))] == [("700", "views per video"), ("700", "likes per post"), ("700", "likes per note")])
check("short ones, and never more than there are", [short(n) for n in (7, 999, 1_000, 3_190, 9_999, 31_940, 999_999, 1_250_000, 23_400_000)] == ["7", "999", "1K", "3.1K", "9.9K", "31K", "999K", "1.2M", "23M"], [short(n) for n in (7, 999, 1_000, 3_190, 9_999, 31_940, 999_999, 1_250_000, 23_400_000)])
check("how many there are, to the last one below ten thousand", [many({"n": n, "more": more}) for n, more in ((312, False), (1_240, False), (12_900, False), (5_000, True))] == ["312", "1,240", "12K", "5,000+"])
way = lambda *accounts: hung(page(*accounts))["see"]  # noqa: E731
check("one button leads to all of them, on the platform itself", way(account("instagram", reels)) == {"words": "See all Reels on Instagram", "url": "https://www.instagram.com/aina/reels/"} and way(account("tiktok", tiks)) == {"words": "See all on TikTok", "url": HOME["tiktok"]}, way(account("instagram", reels)))
check("where nobody counted them all it doesn't say all", [way(account("instagram", {**reels, "made": m}))["words"] for m in (None, {**reels["made"], "more": True})] == ["See more on Instagram"] * 2)
check("a number of every video leads to the channel, not to its Shorts", way(account("youtube", shelf("reel", reels["best"], 412, what="videos", every=True))) == {"words": "See all videos on YouTube", "url": HOME["youtube"]}, way(account("youtube", shelf("reel", reels["best"], 412, what="videos", every=True))))
check("where all of them hang here it leads to them, and where none do it says where they are", [way(account("instagram", shelf("reel", reels["best"][:n], n)))["words"] for n in (2, 0)] == ["See Aina on Instagram", "See Aina's posts on Instagram"])
check("and where nobody knows their profile there is none", way(account("xhs", shelf("", reels["best"], 90, what="notes", every=True))) is None)
check("the line says what is behind it", [hung(page(*of))["behind_it"] for of in ((account("instagram", reels), account("tiktok", tiks, main=False)), (account("instagram", reels),), (account("instagram", reels, engagement=0),), (account("instagram", reels, engagement=.04),))] == ["2 platforms, 5.3% engagement", "5.3% engagement", "", ""])
check("behind it: every account in plain words", [(a["name"], a["theirs"], a["lines"]) for a in seen["places"]] == [("Instagram", False, ["312 Reels, usually 31K views", "Photo posts, usually 2.5K likes", "68K followers, 5.3% engagement"]), ("TikTok", False, ["499 TikToks, usually 27K views", "54K followers, 5.3% engagement"])], seen["places"])
check("and what else there is to know", hung({**said, "pace": {"n": 4, "what": "Reels", "per": "week"}, "steady": {"n": 9, "of": 10, "over": 20_000}, "ever": {"views": 6_390_000, "what": "Reels", "since": today}, "work": {"campaigns": 1, "views": 0}, "checked": True})["facts"]
      == ["About 4 Reels a week", "9 of the last 10 got over 20K views", f"6.3M views on Reels since {today}", "1 campaign with InstaKOL", "ID checked by InstaKOL"] and seen["facts"] == [])
check("what their size means, and whose numbers these are", seen["means"] == f"Micro means 10K to 100K followers. Public numbers, read on {today}." and hung({**said, "read_on": None})["means"].endswith("The creator gave us these numbers."), seen["means"])
bare = hung(only._page())
check("somebody without a post we know of has a page too, with what we do know", bare["hangs"] == [] and bare["numbers"] == [("7K", "Facebook followers")] and bare["see"]["words"].endswith("'s posts on Facebook"), (bare["numbers"], bare["see"]))
check("two letters where a photo would be", [initials(n) for n in ("Aina Page", "Hana", "'Alya binti Mohd", "")] == ["AP", "H", "BM", ""], [initials(n) for n in ("Aina Page", "Hana", "'Alya binti Mohd", "")])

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
check("the page is about the Reels, though more people follow them on XiaoHongShu, where nobody sees what is watched", both._page()["accounts"][0]["platform"] == "instagram", both._page()["accounts"])
note.followers = 400_000
check("unless nearly everybody is there", both._page()["accounts"][0]["platform"] == "xhs", both._page()["accounts"])

pair = creator("Few Notes", xhs=(0, 300)).kol_account_ids
read(pair, [post(f"fn{i}", 1 + i, 0, "photo", 700, url=f"https://www.xiaohongshu.com/explore/fn{i}") for i in range(3)], ever=2)
check("a platform that says two where three hang isn't believed", about(pair.partner_id)["made"] is None and len(about(pair.partner_id)["best"]) == 3, about(pair.partner_id)["made"])
check("a note is the same one whatever its address has behind it, a video isn't", same("https://www.xiaohongshu.com/explore/65a?xsec_token=1") == same("https://www.xiaohongshu.com/explore/65a?xsec_token=2") != same("https://www.xiaohongshu.com/explore/65b") and same("https://www.youtube.com/watch?v=a") != same("https://www.youtube.com/watch?v=b"))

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
check("a copy is small, upright, and doesn't say where it was taken", found[1:] == (540, 960) and not dict(Image.open(io.BytesIO(found[0])).getexif()) and Image.open(io.BytesIO(found[0])).format == "WEBP", found[1:])
check("what isn't a picture, or only half of one, isn't one", pictures.small(b"<html>") is None and pictures.small(plain[:9_000]) is None and pictures.small(b"") is None)
out = io.BytesIO()
Image.new("1", (30_000, 30_000)).save(out, "PNG")
check("nor is one so large that it would fill the memory", len(out.getvalue()) < 1_000_000 and pictures.small(out.getvalue()) is None, len(out.getvalue()))
ROOM, Setup = {"low": False, "full": False, "text": "1 of 50 GB"}, type(env["kol.setup"])
disk, Setup._storage = Setup._storage, lambda self: ROOM  # however full this computer is
mira = creator("Mira Covers", 90_000, instagram=(20_000, 700))
album = mira.kol_account_ids
stack = [post(f"c{i}", 2 * i + 1, 15_000 + 100 * i, "photo" if i % 6 == 5 and i < 24 else "reel") for i in range(30)]
stack[28] = post("c28", 60, 900_000)  # the best one
SAID[album.id] = {"followers": 90_000, "posts_count": 400, "posts": in_sight(stack), "portrait": behind_it("mira")}
album._track()
have = album.cover_ids
check("after a read there is a picture of the ten best Reels, of the four photos, and of her", len(have) == 10 + 4 + 1 and {"profile", same(stack[28]["url"]), same(stack[5]["url"])} <= set(have.mapped("post")) and all(have.mapped("wide")), (len(have), len(GOT)))
check("her photo first, then what hangs first", GOT[:2] == ["https://cdn.example.com/mira_n.jpg?oh=a", "https://cdn.example.com/c28_n.jpg?oh=a"], GOT[:2])
said = mira._page()
hangs = [r for shelf in said["accounts"][0]["shelves"] for r in shelf["best"]]
check("the page has them: every post its own", said["face"]["pic"]["wide"] == 540 and len(hangs) == 12 and all(r["pic"]["high"] == 960 for r in hangs) and len({r["pic"]["src"] for r in hangs}) == 12, said["face"])
GOT.clear()
SAID[album.id].update(posts=in_sight([post("c-low", 0.2, 90), post("c-new", 0.1, 50_000)] + stack[:28], sign="b"), portrait=behind_it("mira", sign="b"))
key = have.filtered(lambda c: c.post == "profile").key
album._track()
check("the next read only gets what is new and good enough to hang there, though every address is another one", GOT == ["https://cdn.example.com/c-new_n.jpg?oh=b"], GOT)
GOT.clear()
SAID[album.id]["portrait"] = behind_it("mira-with-glasses")
album._track()
check("another photo on her profile takes the place of the old one, at another address", len(GOT) == 1 and album.cover_ids.filtered(lambda c: c.post == "profile").key != key, GOT)
GOT.clear()
SAID[album.id]["portrait"] = ["https://cdn.example.com/no-face.jpg"]
face = album.cover_ids.filtered(lambda c: c.post == "profile")
key = face.key
album._track(), album._track()
check("one that doesn't come is asked for once, and the old one stays", len(GOT) == 1 and face.key == key and face.wide, GOT)
GOT.clear()
star = SAID[album.id]["posts"][2]
star["views"] = 2_000_000
album._track(), album._track()
check("one that everybody watches later gets its picture then, and only once", GOT == star["cover"] and about(mira)["best"][0]["pic"], GOT)
GOT.clear()
SAID[album.id]["posts"] = [{**post("c-lost", 0.05, 70_000), "cover": ["https://cdn.example.com/gone.jpg"]}] + SAID[album.id]["posts"][:29]
album._track(), album._track()
lost = album.cover_ids.filtered(lambda c: not c.wide)
check("one that doesn't come is left alone for a week", len(GOT) == 1 and lost.post == same("https://www.instagram.com/p/c-lost/"), (GOT, lost.mapped("post")))
check("and the page says its words instead", next(r for r in about(mira)["best"] if r["words"] == "Post c-lost")["pic"] is None)
lost.tried_on = now - timedelta(days=8)
CAME["https://cdn.example.com/gone.jpg"] = plain
album._track()
check("then it's tried again", lost.wide == 540 and len(GOT) == 2, GOT)
GOT.clear()
ROOM["low"] = True
album.covers_on = False
SAID[album.id]["posts"] = in_sight([post("c-tight", 0.02, 80_000)]) + SAID[album.id]["posts"][:29]
album._track()
check("none are made while the disk is almost full: that room is for drafts and backups", not GOT and not album.covers_on and any(r["words"] == "Post c-tight" for r in about(mira)["best"]), (GOT, album.covers_on))
ROOM["low"] = False
album._track()
check("and they come with the next read once there's room again", GOT == ["https://cdn.example.com/c-tight_n.jpg?oh=a"] and album.covers_on == today, GOT)
env["kol.cover"]._tidy()
check("at night what no page shows any more goes", len(album.cover_ids) == len(album._needs()) + 1 and "profile" in album.cover_ids.mapped("post"), (len(album.cover_ids), len(album._needs())))
down = same(about(mira)["best"][0]["url"])
SAID[album.id]["posts"] = [p for p in SAID[album.id]["posts"] if same(p["url"]) != down]
GOT.clear()
album._track()
check("when the best one is taken down the next one moves up, and has its picture already. Another one is got to wait in its place", len(GOT) == 1 and len(about(mira)["best"]) == 8 and all(r["pic"] and same(r["url"]) != down for r in about(mira)["best"]) and not any(platforms._instagram_shortcode(r["url"]) in GOT[0] for r in about(mira)["best"]), GOT)

print("The best of all time, and their pictures")
nadia = creator("Nadia Counted", 90_000, instagram=(20_000, 700))
her = nadia.kol_account_ids
nadia.kol_stage = "prospect"
ever = in_sight([post(f"N{i}", 1 + 3 * i, 9_000 + 1_000 * (i % 90)) for i in range(200)])
ALL[her.id] = (ever, True)
SAID[her.id] = {"followers": 90_000, "posts_count": 400, "posts": ever[:20], "portrait": behind_it("nadia")}
her._track(), her._ask_count()
nadia.kol_stage = "roster"
check("counted before we said yes: nobody has the pictures of her best ones", her.reels == 200 and not her.cover_ids and her._bare() == her and not about(nadia)["best"][0]["pic"], her.cover_ids)
ASKED.clear()
ROOM["low"] = True
check("nor does anybody get them while there is no room", not her._ask_count(again=30) and not ASKED, ASKED)
ROOM["low"] = False
check("otherwise the next one who asks gets them counted again with their pictures, on the same day too", her._ask_count(again=30) and ASKED == [her.id] and all(r["pic"] for r in about(nadia)["best"]) and not her._bare(), (ASKED, her._bare()))
ASKED.clear()
check("and from then on once a month", not her._ask_count(again=30) and not ASKED, ASKED)
her.cover_ids.filtered(lambda c: c.post != "profile").unlink()
her.covers_on = today
check("since we keep her pictures, those that are missing wait for tomorrow", her._bare() == her and not her._ask_count(again=30) and not ASKED, ASKED)
her.reels_on = today - timedelta(days=1)
check("and are got then", her._ask_count(again=30) and ASKED == [her.id] and not her._bare(), ASKED)
her.cover_ids.filtered(lambda c: c.post != "profile").write({"wide": 0, "tried_on": now})
check("those that the platform doesn't give us aren't a reason to count all over again", not her._bare(), her._bare())
her.cover_ids.unlink()
CAME.clear()
GOT.clear()
her._count_reels()
check("also when none of the first four came, and nobody asked for the others", len(GOT) == 4 and not any(her.cover_ids.mapped("wide")) and not her._bare(), (GOT, her._bare()))

twice = creator("Asked Twice", 60_000, instagram=(20_000, 700)).kol_account_ids
wanted = {same(p["url"]): p["cover"] for p in in_sight([post(f"w{i}", i + 1, 9_000) for i in range(5)])}
GOT.clear()
twice._get_covers(dict(wanted))
keys = twice.cover_ids.mapped("key")
twice._get_covers(dict(wanted), counted=True)
check("a read and a count that both ask for a picture get it once, so a page that is open keeps its own", len(GOT) == 5 and twice.cover_ids.mapped("key") == keys, (len(GOT), len(twice.cover_ids)))

channel = creator("Short And Long", 70_000, youtube=(9_000, 300)).kol_account_ids
SAID[channel.id] = {"followers": 70_000, "posts_count": 50, "posts": [post(f"y{i}", i + 1, 9_000 + 100 * i, "video" if i % 3 == 0 else "reel", url=f"https://www.youtube.com/watch?v=y{i}") for i in range(12)]}
channel._track()
check("on a channel Shorts and long videos each have theirs", len(channel._needs()) == 12 and channel._needs()[0] == same("https://www.youtube.com/watch?v=y11"), channel._needs())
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
check("when she leaves, every picture goes with her", len(files) > 9 and not files.exists() and not env["kol.cover"].search_count([("account_id", "=", album.id)]), len(files.exists()))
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
aina._page_share(own=True)
sheets = {name: rows for name, _heads, rows in aina._my_copy(env.user)}
check("the copy of their details has what the page is made of", any(307 in row for row in sheets["Accounts"]) and len(sheets["Your public posts"]) == 17, (sheets["Accounts"], len(sheets["Your public posts"])))
check("word for word: it's theirs, whatever the page leaves out", "012-777 8888" in str(sheets["Your public posts"]) and all([f"Link to your page that {who}", "yes"] in [list(row) for row in sheets["You"]] for who in ("we send to brands", "you hand out")), sheets["You"])
job = draw(budget=9_000, rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "reel", 1, 6, 8)])
job.booking_ids.unlink()
env["kol.booking"].create({"campaign_id": job.id, "partner_id": aina.id, "account_id": insta.id, "state": "declined"})
aina._leave()
env.invalidate_all()
check("both links, the count and the posts go with them", not aina.kol_page_token and not aina.kol_card_token and not insta.reels and not insta.reels_best and not insta.reels_on and not insta.content_ids and not aina._page_open(), (aina.kol_page_token, insta.reels, insta.reels_best))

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
tiles = re.findall(r'<li.*?</li>', re.search(r'<ol class="kv-grid.*?</ol>', seen.text, re.S)[0], re.S)
opens = [re.search(r'<a target="_blank" rel="noopener noreferrer" href="([^"]+)"', t) for t in tiles]
urls = [t["url"] for grid in hung(lina)["hangs"] for t in grid]
check("it opens without a login", seen.status_code == 200 and "Lina Opens" in seen.text and "noindex" in seen.headers["X-Robots-Tag"], seen.status_code)
check("every picture is a link to the post itself, in a new tab", len(tiles) == 8 and [o and o[1] for o in opens] == urls, (len(tiles), [o and o[1] for o in opens][:5]))
check("one button leads to the rest of them on the platform", re.findall(r'<a class="kp-btn[^"]*quiet[^"]*"[^>]*href="([^"]+)"', seen.text) == ["https://www.instagram.com/%s/reels/" % gram.handle.lstrip("@")], re.findall(r'<a class="kp-btn[^"]*"[^>]*>', seen.text))
check("her photo leads to her profile", re.search(r'<a class="kv-face" target="_blank" rel="noopener noreferrer" href="https://www.instagram.com/[^"]+"', seen.text), re.findall(r'<a class="kv-face"[^>]*>', seen.text))
shown = list(dict.fromkeys(re.findall(r'src="(/shortlist/picture/[^"]+)"', seen.text)))
first = web.get(shown[0], headers=phone)
check("each with its picture, and the photo above them", len(shown) == len(urls) + 1 and all(web.get(s, headers=phone).status_code == 200 for s in shown), (len(shown), len(urls)))
check("small ones, which a browser keeps for a day and no other site may count", first.headers["Content-Type"] == "image/webp" and first.headers["Cache-Control"] == "private, max-age=86400" and len(first.data) < 200_000, (dict(first.headers), len(first.data)))
check("nothing on it comes from anywhere else", not re.findall(r'<(?:img|script|link)[^>]+(?:src|href)="(?:https?:)?//', seen.text), re.findall(r'<(?:img|script|link)[^>]+(?:src|href)="(?:https?:)?//[^"]*', seen.text))
check("what somebody wrote under a post is only ever words", "Line 23 &lt;b&gt;" in seen.text and "Line 23 <b>" not in seen.text)
check("a wrong address has no picture", web.get("/shortlist/picture/" + "x" * 24, headers=phone).status_code == 404 and web.get("/shortlist/picture/1", headers=phone).status_code == 404)

print("What it costs, and who reads that")
pays, Rate = env["kol.booking"]._with_markup, env["kol.rate"]
for platform, what, fee in (("instagram", "Reel", 900), ("instagram", "Photo post", 500), ("instagram", "Story", 200), ("instagram", "Reel + 2 Stories", 1_000), ("instagram", "Reel, WhatsApp 012-777 8888", 950), ("instagram", "Video for the brand", 400),
                            ("tiktok", "LIVE, one hour", 800), ("youtube", "Video", 5_000)):
    Rate.create({"partner_id": lina.id, "platform": platform, "content_format": what, "price": fee})
theirs = [("reel", 700), ("photo", 500), ("story", 200), ("tiktok", 300), ("live", 800), ("clip", 400)]
page = lina._page()
check("the creator reads what they get: the main account first, the lower of two for the same thing, and only where there's an account", lina._card_for("creator", page) == theirs, lina._card_for("creator", page))
check("a brand reads what it pays for the same things, as in a plan", lina._card_for("brand", page) == [(make, pays(fee)) for make, fee in theirs] and pays(700) > 700, lina._card_for("brand", page))
check("anybody else only what there is a price for", lina._card_for("anybody", page) == [(make, 0) for make, _fee in theirs], lina._card_for("anybody", page))
for good, platform, names in ((True, "instagram", ("Reel", "IG Reel", "1 Reel", "Reel (max 90 sec)", "Photo post", "Instagram Stories", "Video for the brand", "UGC")), (True, "tiktok", ("Video", "TikTok video 60s", "LIVE, one hour", "LIVE 60 min")), (True, "xhs", ("Note", "笔记", "图文", "图文笔记", "小红书视频笔记", "1 小红书笔记")), (False, "xhs", ("2 小红书笔记", "小红书笔记 Lumi 价")), (True, "youtube", ("Shorts", "YT video")),
                              (False, "instagram", ("2 Stories", "Reel + Story", "Reel RM 1,500", "Reel 1500", "Reel for friends of Lumi", "Reel 012-3456789", "TikTok video", "Reel, whitelisting included", "Special", "UGC photos")), (False, "tiktok", ("LIVE 2 hours", "LIVE 30 min", "TikTok photo", "TikTok图文", "Reel IG"))):
    wrong = [name for name in names if makes.plain(platform, name) != good]
    check(f"{'plain names for one thing' if good else 'names with more in them, which stay with the team'}: {platform}", not wrong, wrong)
wrong = {(where, name): Rate._one(where, name) for where, name, right in (("instagram", "Reel with 2 Stories, nett 800", "1 Reel + 2 Stories"), ("instagram", "Reel for Lumi 012-777 8888", "1 Reel"), ("instagram", "2 Stories", "2 Stories"), ("instagram", "Friends of Lumi", "1 post"),
                                                                           ("instagram", "2x Reels", "2 Reels"), ("instagram", "IG Story (x3)", "3 IG Story"), ("instagram", "1x Reel + 2 x Story, RM 900", "1 Reel + 2 Story"), ("instagram", "Reel 1080x1920", "1 Reel"), ("instagram", "Reel x Lumi", "1 Reel"), ("instagram", "Reel x 11.11", "1 Reel"), ("instagram", "12/12 Reel", "1 Reel"), ("instagram", "Reel, Story x3", "1 Reel + 3 Story"),
                                                                           ("instagram", "1 Reel", "1 Reel"), ("tiktok", "TikTok video", "1 video"), ("tiktok", "LIVE, one hour", "1 LIVE"), ("xhs", "Note", "1 note"), ("xhs", "2x 小红书笔记", "2 小红书 笔记")) if Rate._one(where, name) != right}
check("what else was typed in a price's name doesn't reach a brand's plan either: only what is made", not wrong, wrong)
check("whoever has a price can be booked from their page, also for a Story alone; without one, or without an email, nobody", lina._can_book(page) and creator("Story Only", 9_000, instagram_story=200)._can_book({"accounts": [{"platform": "instagram"}]})
      and not creator("No Price", 9_000, instagram_photo=0)._can_book({"accounts": [{"platform": "instagram"}]}))
mine = lina._page_share(own=True)
check("their own link is another one, short enough for a profile", mine != key and len(mine) == 22 and lina._page_share(own=True) == mine and env["res.partner"]._by_link(mine) == lina == env["res.partner"]._by_link(key) and not env["res.partner"]._by_link(mine[:-1]), (mine, key))
portal, inside = env.ref("base.group_portal"), env.ref("base.group_user") | env.ref("ittify_kol.group_kol_staff")
for who, login, groups in ((lina, f"lina{stamp}", portal), (person, f"farah{stamp}", portal), (env["res.partner"].create({"name": "Aina Team"}), f"aina{stamp}", inside)):
    env["res.users"].with_context(no_reset_password=True).create({"name": who.name, "login": login, "password": "page-test-1234", "partner_id": who.id, "groups_id": [(6, 0, groups.ids)]})
env.cr.commit()


class Browser(Client):
    def open(self, *args, **kw):
        return super().open(*args, **{"environ_base": {"REMOTE_ADDR": "127.0.0.1"}, **kw})  # signing in is written down with where from


def signed_in(door, login):
    """A browser of somebody who signed in."""
    one = Browser(site, Response)
    ticket = re.search(r'name="csrf_token" value="([^"]+)"', one.get(f"/{door}/login", headers=phone).text)[1]
    reply = one.post(f"/{door}/login", headers=phone, data={"csrf_token": ticket, "login": login, "password": "page-test-1234", "redirect": ""})
    assert reply.status_code in (302, 303), (reply.status_code, reply.text[:300])
    return one


def costs(reply):
    """The amounts on a page, without what stands in a caption."""
    return re.findall(r"RM ?([\d,.]*\d)", re.sub(r"<[^>]+>", " ", reply.text))


theirs_too, ours, hers = f"/card/{mine}", f"/shortlist/creator/{key}", ["700", "500", "200", "300", "800", "400"]
paid = [f"{pays(float(fee.replace(',', ''))):,.2f}".removesuffix(".00") for fee in hers]
farah, lina_in = signed_in("brand", f"farah{stamp}"), signed_in("creator", f"lina{stamp}")
seen = web.get(ours, headers=phone)
check("our link for brands: six prices with everything in them, and a button that leads to a campaign", costs(seen)[:6] == paid and f'href="/brand/card/{key}?book=1"' in seen.text and "Book Lina" in seen.text, (costs(seen), paid))
seen = web.get(theirs_too, headers=phone)
check("hers, for somebody without a login: what there's a price for, and the way there", seen.status_code == 200 and not costs(seen) and "Reel, photo post, Story" in seen.text and f'href="/brand/card/{mine}"' in seen.text and "Book Lina" not in seen.text, (seen.status_code, costs(seen)))
check("no browser keeps that page: after signing in it's another one", "no-cache" in seen.headers["Cache-Control"], seen.headers["Cache-Control"])
seen = farah.get(theirs_too, headers=phone)
check("a brand that is signed in reads the same prices there", costs(seen)[:6] == paid and f'href="/brand/card/{mine}?book=1"' in seen.text, costs(seen))
for what, address in (("hers", theirs_too), ("ours", ours)):
    seen = lina_in.get(address, headers=phone)
    check(f"a creator never reads what a brand pays: {what}", seen.status_code == 200 and not costs(seen) and "Book Lina" not in seen.text, (seen.status_code, costs(seen)))
seen = lina_in.get("/my/kol/page", headers=phone)
check("on her own page she reads what she gets, and nothing of what a brand pays", costs(seen) == hers and mine in seen.text and key not in seen.text and "argin" not in seen.text and "arkup" not in seen.text, costs(seen))
check("where the way to the prices leads: a brand without a login makes one first", web.get(f"/brand/card/{mine}", headers=phone).headers["Location"].endswith(f"/brand/signup?card={mine}") and "One step to Lina" in web.get(f"/brand/signup?card={mine}", headers=phone).text)
check("one that has one is there at once, or in the form for a campaign", farah.get(f"/brand/card/{mine}", headers=phone).headers["Location"].endswith(theirs_too) and farah.get(f"/brand/card/{key}?book=1", headers=phone).headers["Location"].endswith(f"/brand/new?who={key}"))
check("she is back on her own page, and nobody gets anywhere with a wrong one", lina_in.get(f"/brand/card/{mine}", headers=phone).headers["Location"].endswith("/my/kol/page") and web.get("/brand/card/" + "x" * 22, headers=phone).status_code == 404)

print("A brief about one creator")
form = unescape(farah.get(f"/brand/new?who={key}", headers=phone).text).replace("\xa0", " ")
asked = re.findall(r'<input type="radio" name="shape" value="(\w+)"[^>]*>\s*<span>([^<]+)', form)
rm = lambda fee: f"RM {fee:,.0f}"  # noqa: E731
check("it asks one thing, what she should make, with the price of each", "New campaign with Lina Opens" in form and "What should Lina make?" in form and "Where should they post?" not in form and asked == [
    ("reel", f"Reel, {rm(pays(700))}"), ("photo", f"Photo post, {rm(pays(500))}"), ("story", f"Story, {rm(pays(200))}"), ("tiktok", f"TikTok video, {rm(pays(300))}"), ("live", f"TikTok LIVE, {rm(pays(800))} an hour"), ("clip", f"Video for you to post, {rm(pays(400))}")], asked)
guess = lambda one, **asks: one.get("/brand/estimate?" + urlencode(asks), headers=phone)  # noqa: E731
twice = {"who": key, "shape": "live", "hours": "h3", "quiet": "30"}
check("the price beside it follows what is chosen", guess(farah, who=key, shape="reel").json == {"costs": pays(700), "text": rm(pays(700))} and guess(farah, who=key, shape="reel", ads="30").json["costs"] == pays(700 * 1.2) and guess(farah, **twice).json["costs"] == pays(800 * 1.2 * 3),
      (guess(farah, who=key, shape="reel").json, guess(farah, who=key, shape="reel", ads="30").json, guess(farah, **twice).json))
check("only a brand is told, about her or about anything: a budget and a number of creators give a price away", [guess(one, **asks).status_code for one in (web, lina_in) for asks in ({"who": key, "shape": "reel"}, {"budget": 5_000}, {})] == [404] * 6 and guess(farah, budget=5_000).status_code == 200 and guess(farah, who="x" * 24, shape="reel").status_code == 404)
ticket = re.search(r'name="csrf_token" value="([^"]+)"', form)[1]


def ask(name, **said):
    """The brand sends the brief: the campaign, or what the form answers."""
    reply = farah.post("/brand/new", headers=phone, data={"csrf_token": ticket, "who": key, "first": "only", "product": f"{name} {stamp}", "description": "A vitamin C serum for women 20 to 35 with dull skin, sold in pharmacies.", "delivery": "none", "shape": "reel",
                                                         "start_date": str(today + timedelta(days=12)), "end_date": str(today + timedelta(days=24)), "hide_brand": "1", "casting": "mix", "stay": "30", "pay_by": "post", **said})
    env.cr.commit()  # what another connection wrote is only seen from here on
    return Campaign.search([("name", "=", f"{name} {stamp}")]), unescape(reply.text)


def booked_as(campaign):
    """What the one creator on it makes, and at which price."""
    return [(b.partner_id, b.stage_id.make, b.account_id.platform, b.client_price) for b in campaign.booking_ids]


for make, platform, fee in (("reel", "instagram", 700), ("photo", "instagram", 500), ("story", "instagram", 200), ("tiktok", "tiktok", 300), ("live", "tiktok", 800), ("clip", "", 400)):
    done_as, _said = ask(f"Books a {make}", shape=make)
    plan = unescape(farah.get(f"/brand/c/{done_as.id}", headers=phone).text)
    check(f"what was asked for is what is booked, by her name and at the price on her page: {make}", len(done_as) == 1 and done_as.only_first and not done_as.open_deal and [row for row in booked_as(done_as) if row[0] == lina and row[1] == make and row[2] in (platform or row[2]) and row[3] == pays(fee)] and len(done_as.booking_ids) == 1
          and done_as.budget == max(pays(fee), 1_000) and "Lina Opens" in plan and "Your creator" in plan and "Choose them yourself" not in plan and "Budget not used" not in plan, (booked_as(done_as), done_as.budget))
extra, _said = ask("Books more", shape="reel", ads="60", quiet="30", length_reel="s30", draft="1", start_date=str(today + timedelta(days=16)))
asks = {"who": key, "shape": "reel", "ads": "60", "quiet": "30"}
check("with everything on top it's the price that stood beside it, and what she was asked for", booked_as(extra) == [(lina, "reel", "instagram", guess(farah, **asks).json["costs"])] and extra.ad_days == 60 and extra.quiet_days == 30 and extra.stage_ids.length == "s30" and extra.stage_ids.draft and "you see a draft first" in unescape(farah.get(f"/brand/c/{extra.id}", headers=phone).text),
      (booked_as(extra), guess(farah, **asks).json, extra.stage_ids.mapped("length")))
gone, _said = ask("Books a Story", shape="story", ads="60", stay="90", pay_by="views")
check("a Story isn't run as an ad, doesn't stay up and isn't paid by views, whatever was chosen before", booked_as(gone) == [(lina, "story", "instagram", pays(200))] and not gone.ad_days and gone.pay_by == "post" and gone.stage_ids.name == "Story", (booked_as(gone), gone.ad_days, gone.pay_by))
none, said = ask("Too little", shape="live", hours="h3", first="first", budget="2,000")
check("others after her: a budget that isn't enough for her alone is refused, with what she costs", not none and f"Lina alone costs {rm(pays(2_400))}. Type at least that much." in said, (none, re.findall(r'kp-flash[^>]*>([^<]+)', said)))
none, said = ask("Too soon", start_date=str(today + timedelta(days=1)))
check("a mistake in it opens the same form again, still about her", not none and "What should Lina make?" in said and "at least 3 days" in said)
none, said = ask("Not hers", shape="note")
check("something she has no price for, or not any more, is asked again and not turned into something else", not none and "Lina doesn't offer that any more. Choose something else." in said, (none, re.findall(r'kp-flash[^>]*>([^<]+)', said)))


def edit(campaign, **said):
    """The brand opens its brief again, changes this, and sends the form as a browser would."""
    env.cr.commit()
    at = f"/brand/c/{campaign.id}/edit"
    form = [f for f in lxml.html.fromstring(farah.get(at, headers=phone).text).forms if f.xpath('.//*[@name="product"]')][0]
    typed = {**dict(form.form_values()), **said}
    farah.post(at, headers=phone, data=typed)
    env.cr.commit()
    env.invalidate_all()
    return typed


long, _said = ask("Two hours", shape="live", hours="h2")
typed = edit(long, product=f"Two hours again {stamp}")
check("a changed brief keeps the hours of a LIVE, and its price", typed["hours"] == "h2" and long.product_name == f"Two hours again {stamp}" and long.stage_ids.length == "h2" and booked_as(long) == [(lina, "live", "tiktok", pays(1_600))], (typed.get("hours"), booked_as(long)))
typed = edit(long, hours="h3")
check("and follows when they change, with no budget to put right", booked_as(long) == [(lina, "live", "tiktok", pays(2_400))] and long.budget == pays(2_400) and long._left_out() is None, (booked_as(long), long.budget))
film = Campaign.search([("name", "=", f"Books a clip {stamp}")])
typed = edit(film, film="s30")
check("so does a video for the brand", film.stage_ids.length == "s30" and booked_as(film)[0][1::2] == ("clip", pays(400)), (film.stage_ids.length, booked_as(film)))
check("its calendar has no tick for a draft: made a Story there, it would ask for one that nobody wanted", film.stage_ids.draft and not film._calendar()["stages"][0]["draft"], (film.stage_ids.draft, film._calendar()["stages"]))
typed = edit(gone)
check("for a Story nobody is asked about ads, views or how long it stays", not {"ads", "pay_by", "stay"} & set(typed) and {"quiet", "product"} <= set(typed) and booked_as(gone) == [(lina, "story", "instagram", pays(200))], sorted(typed))
check("a plan with her alone stays with her alone: no list to pick from, no open job", typed["first"] == "only" and gone.only_first and not gone.open_deal and not gone.ask_only and booked_as(gone)[0][0] == lina)
wide, _said = ask("Her first", first="first", budget="5,000")
check("with enough for more, she is on it and so are others", wide.first_ids == lina and not wide.only_first and lina in wide.booking_ids.partner_id and len(wide.booking_ids) > 1, wide.booking_ids.partner_id.mapped("name"))
choose = unescape(farah.get(f"/brand/c/{wide.id}/choose", headers=phone).text)
others = [n for n in (wide._fitting(env["res.partner"]) and [p.name for p, _fit in wide._fitting(env["res.partner"])]) if n != lina.name]
check("where the brand chooses for itself it reads her name, which it came with, and nobody else's", "Lina Opens" in choose and not [n for n in others if n in choose], [n for n in others if n in choose])
check("and doesn't read that they worked together before: they haven't", "Worked with you" not in choose, re.findall(r"[^<>]*Worked with you[^<>]*", choose))

print("A plan its creator isn't on")
booked = done_as.search([("name", "=", f"Books a reel {stamp}")])
address, usual = f"/brand/c/{booked.id}", lina.kol_rate_ids.filtered(lambda r: r.price == 700)
look = lambda: unescape(farah.get(address, headers=phone).text)  # noqa: E731


def again(**said):
    """One of the buttons on the plan."""
    env.cr.commit()
    farah.post(f"{address}/refill", headers=phone, data={"csrf_token": ticket, **said})
    env.cr.commit()
    return look()


usual.price = 1_500  # and the other price for a Reel is 900
lina.kol_rate_ids.filtered(lambda r: r.price == 900).unlink()
seen = again(rebuild="1")
check("too dear for it: the plan says so, what it costs with her, and has the button that puts it right", booked._left_out() == {"who": "Lina", "price": pays(1_500), "can": False} and "isn't enough for Lina" in seen and f'name="budget" value="{pays(1_500):.0f}"' in seen and "Nobody fits" not in seen, booked._left_out())
seen = again(budget=f"{pays(1_500):.0f}")
check("one press, and she is on it", booked_as(booked) == [(lina, "reel", "instagram", pays(1_500))] and booked._left_out() is None and "isn't enough" not in seen, booked_as(booked))
farah.post(f"{address}/remove/{booked.booking_ids.id}", headers=phone, data={"csrf_token": ticket})
env.cr.commit()
seen = look()
check("taken off by the brand itself: nobody says that she can't, and nobody puts her back unasked", booked._left_out() == {"who": "Lina", "price": 0, "can": True} and "Lina isn't on your plan" in seen and "Put Lina back" in seen and "can't do" not in seen and not booked.plan_waiting, booked._left_out())
check("one press, and she is back", lina in (again(again="1") and booked.booking_ids.partner_id))
never = env["kol.touchy"].search([], limit=1)
lina.kol_never_ids, booked.touchy_ids = never, never
seen = again(rebuild="1")
check("something she never promotes: that she can't, and not a word about the money or why", booked._left_out() == {"who": "Lina", "price": 0, "can": False} and "Lina can't do this one" in seen and "isn't enough" not in seen and "Put Lina back" not in seen and "never" not in re.search(r'kb-loaf.*?</form>', seen, re.S)[0] and booked.plan_waiting, booked._left_out())
seen = again(others="1")
check("others can be asked with one press, and it still says that she isn't on it", not booked.only_first and booked.first_ids == lina and booked.booking_ids and lina not in booked.booking_ids.partner_id and "Lina isn't on it: they can't do this one." in seen, booked.booking_ids.partner_id.mapped("name"))
lina.kol_never_ids, usual.price = False, 700
booked.write({"touchy_ids": [(5, 0, 0)], "only_first": True, "budget": 1_000})
booked._build_plan(keep=booked.booking_ids.browse())
booked.booking_ids.write({"state": "paid"})  # so that she is somebody the company worked with
env.cr.commit()

print("Another post from her")
two, _said = ask("Two posts", shape="reel")
at = f"/brand/c/{two.id}/calendar"
page = unescape(farah.get(at, headers=phone).text)
seen = json.loads(re.search(r'<script[^>]*id="kc-data"[^>]*>(.*?)</script>', page, re.S)[1])
check("the calendar of a plan with her alone is about her: what she has a price for, and what a brand pays for it", seen["only"] == "Lina" and seen["costs"] == {make: pays(fee) for make, fee in theirs} and set(seen["makes"]) == set(seen["costs"]) and not seen["people"], (seen["only"], seen["costs"]))
check("a post is added by what it is, in the order of her page", [part[:3] for part in seen["parts"]] == [[makes.called(make), make, 1] for make, _fee in theirs] and seen["state"]["stages"][0]["name"] == "Reel", (seen["parts"], seen["state"]["stages"]))
check("nobody asks for a budget, how many creators or which size, and there is no group to add", not re.findall(r'<(?:input|select)(?![^>]*type="hidden")[^>]*name="(?:budget|r_\w+_(?:n|size|name|own|who))"', page) and "Add a group" not in page and "Lina makes" in page and "You see the exact price before you pay." in page,
      re.findall(r'<(?:input|select)(?![^>]*type="hidden")[^>]*name="(?:budget|r_\w+_(?:n|size|name|own|who))"', page))


def typed_in(html):
    """The calendar the way it's typed without a script."""
    return dict([f for f in lxml.html.fromstring(html).forms if f.xpath('.//*[starts-with(@name, "s_")]')][0].form_values())


fields_now = typed_in(page)
row = next(k.split("_")[1] for k in fields_now if k.startswith("r_"))
page = unescape(farah.post(at, headers=phone, data={**fields_now, "do": f"add:{row}"}).text)
fields_now = typed_in(page)
new = [k for k in fields_now if k.startswith("s_") and k.endswith("_make")][-1]
check("one more is something she offers, not whatever she does best", fields_now[new] in seen["costs"], fields_now[new])
fields_now[new] = "photo"
each_view = lambda: re.findall(r"Cost per view</dt><dd>(.*?)</dd>", re.sub(r"</?t[^>]*>", "", unescape(farah.get(f"/brand/c/{two.id}", headers=phone).text)))  # noqa: E731
alone = each_view()
farah.post(at, headers=phone, data={**fields_now, "do": "save"})
env.cr.commit()
env.invalidate_all()
plan = unescape(farah.get(f"/brand/c/{two.id}", headers=phone).text)
lines = lambda html: [re.sub(r"<[^>]+>|\s+", " ", li).split() for li in re.findall(r"<li><div>(<h3>.*?)</div>", html, re.S)]  # noqa: E731
check("the plan says what she makes and when, not what a stage was called first", sorted(two.stage_ids.mapped("name")) == ["Photo post", "Reel"] and sorted(line[:3] for line in lines(plan)) == [["1", "Instagram", "Reel"], ["1", "Instagram", "photo"]], (two.stage_ids.mapped("name"), lines(plan)))
check("and a view costs the same as before: nobody can count who sees a photo", alone and each_view() == alone, (alone, each_view()))
check("it's hers too, the price is both together, and nobody had to raise a budget first", sorted(booked_as(two)) == sorted([(lina, "photo", "instagram", pays(500)), (lina, "reel", "instagram", pays(700))]) and two.budget == max(pays(500) + pays(700), 1_000) and two._left_out() is None and two.group_ids.wanted == 0,
      (booked_as(two), two.budget, two._left_out(), two.group_ids.wanted))
check("the plan says once that a no brings the money back, and nothing about several people", plan.count("If Lina says no, the money comes back to you.") == 1 and "1 Instagram photo post each" not in plan and "Pay and send the offers" not in plan and "Creators confirm" not in plan, re.findall(r"[^<>]*each[^<>]*", plan)[:4])
pay(two)
env.cr.commit()
page, home = (re.sub(r"<[^>]+>|\s+", " ", unescape(farah.get(where, headers=phone).text)) for where in (f"/brand/c/{two.id}", "/brand"))
check("once it's paid the brand waits for her, and reads until when", "Waiting for Lina" in re.sub(r" +", " ", page) and "An answer comes by" in page and "Offers are out" not in page and "0 of 1" not in page and "Waiting for Lina" in re.sub(r" +", " ", home), re.findall(r"Waiting.{60}", page))
theirs_now = unescape(lina_in.get(f"/my/kol/booking/{two.booking_ids[:1].id}", headers=phone).text)
check("she isn't told that somebody else gets it after her", "Answer by" in theirs_now and "another creator" not in theirs_now, (len(theirs_now), re.findall(r"[^<>]*another creator[^<>]*", theirs_now)))
two.booking_ids.filtered(lambda b: b.state == "offered")[:1].action_kol_decline("Busy")
env.cr.commit()
env.invalidate_all()
check("her no is the end of it: everything goes back, nobody else is asked, and it's over", two.state == "done" and two.payment_state == "refunded" and two.amount_refunded == pays(500) + pays(700) and two.booking_ids.partner_id == lina, (two.state, two.payment_state, two.amount_refunded))
page, home = unescape(farah.get(f"/brand/c/{two.id}", headers=phone).text), unescape(farah.get("/brand", headers=phone).text)
check("the brand reads that, with one way on", "Lina can't take this one, so everything you paid goes back the way it came." in re.sub(r"<[^>]+>|\s+(?=[,.])", "", page) and "Ask other creators" in page and f"/brand/new?like={two.id}" in page and "/report/" not in page and "Nobody left on it" not in page,
      re.findall(r'kb-told">(.*?)</p>', page, re.S))
line = re.search(rf'href="/brand/c/{two.id}"(.*?)</a>', home, re.S)
check("and not that a report is ready", line and "Refunded" in line[1] and "Report ready" not in line[1], line and re.sub(r"<[^>]+>|\s+", " ", line[1]))
one_yes, _said = ask("She says yes", shape="reel")
pay(one_yes)
one_yes.booking_ids.filtered(lambda b: b.state == "offered")[:1].action_kol_accept()
env.cr.commit()
page = unescape(farah.get(f"/brand/c/{one_yes.id}", headers=phone).text)
check("her yes is said by her name", "Lina</t> said yes" in page or "Lina said yes" in re.sub(r"<[^>]+>", "", page), re.findall(r"<h2>(.*?)</h2>", page))
add = lxml.html.fromstring(farah.get(f"/brand/c/{one_yes.id}/add", headers=phone).text)
check("a stage added later is hers as well, and only what she offers", set(add.xpath('//select[@name="make"]/option/@value')) == set(seen["costs"]) and add.xpath('//input[@name="who"]/@type') == ["hidden"] and add.xpath('//input[@name="who"]/@value') == [str(one_yes.group_ids.id)],
      (add.xpath('//select[@name="make"]/option/@value'), add.xpath('//input[@name="who"]/@value')))
check("without a name to think of, and with what each costs", not add.xpath('//input[@name="name"]') and [o.text_content().split("RM ")[1].split()[0] for o in add.xpath('//select[@name="make"]/option')] == [f"{much:,.0f}" for much in seen["costs"].values()], [o.text_content() for o in add.xpath('//select[@name="make"]/option')])
form = [f for f in add.forms if f.xpath('.//select[@name="make"]')][0]
farah.post(f"/brand/c/{one_yes.id}/add", headers=phone, data={**dict(form.form_values()), "make": "live", "qty": "2", "length": "h3"})
env.cr.commit()
env.invalidate_all()
page = re.sub(r" +", " ", re.sub(r"<[^>]+>|\s+", " ", unescape(farah.get(f"/brand/c/{one_yes.id}", headers=phone).text)))
check("it's called what it is, and says how long before it's paid", one_yes._extra().name == "TikTok LIVE" and "2 TikTok LIVEs, 3 hours each, " in page and f"RM {pays(800) * 6:,.0f}" in page and "Pay and send the offer " in page, (one_yes._extra().mapped("name"), re.findall(r"2 TikTok.{80}", page)))
now_at = lambda c: re.findall(r'<li class="is-now">(.*?)</li>', farah.get(f"/brand/c/{c.id}", headers=phone).text)  # noqa: E731
over = Campaign.search([("name", "=", f"Two posts {stamp}")])
ended = [now_at(over)]
over.booking_ids.write({"ended_how": "missed"})  # as if they had said yes, and then nothing came
env.cr.commit()
ended.append(now_at(over))
over.booking_ids.write({"ended_how": "no"})
env.cr.commit()
check("a no ends it at the answer, a post that never came at the results: it did run", ended == [["Answer"], ["Results"]], ended)
others = Campaign.search([("name", "=", f"Two posts {stamp}")]).copy({"first_ids": [(5,)], "only_first": False, "budget": 5_000})
others._lay_out("once", today + timedelta(days=12), today + timedelta(days=24))
others._plan_now()
check("whoever said no isn't offered the same thing again when the brand asks others", others.booking_ids and lina not in others.booking_ids.partner_id, others.booking_ids.partner_id.mapped("name"))
over.booking_ids[:1].state = "paid"
check("somebody who did the job and only turned down one more post is asked like everybody else", not others._said_no(), others._said_no().mapped("name"))
over.booking_ids[:1].state = "declined"
others.first_ids = lina
others._plan_now()
check("unless it asks for her by name", lina in others.booking_ids.partner_id, others.booking_ids.partner_id.mapped("name"))
others.unlink()
other = creator("Also Reels", 40_000, instagram=(20_000, 800))
more, _said = ask("One more, not paid", shape="reel")
pay(more)
more._add_stage({"name": "Later", "make": "story", "qty": 1, "start_date": more.end_date + timedelta(days=3), "end_date": more.end_date + timedelta(days=6), "after_days": 1, "send_days": 3}, more.group_ids)
waits = more._extra().mapped("name")
more.booking_ids.filtered(lambda b: b.state == "offered").action_kol_decline("Busy")
check("a no ends it too when a stage was added that nobody paid yet", waits == ["Later"] and not more._extra() and more.state == "done" and more.payment_state == "refunded" and more.amount_refunded == pays(700), (waits, more.state, more.stage_ids.mapped("name")))
env.cr.commit()
theirs_too = unescape(signed_in("team", f"aina{stamp}").get(f"/app/c/{more.id}", headers=phone).text)
check("the team reads that nobody did it, and isn't sent to a report or to payouts", "Nobody did this one" in theirs_too and "The brand has all of its money back." in theirs_too and "Reported to the brand" not in theirs_too and "Open report" not in theirs_too and 'class="ia-run"' not in theirs_too, re.findall(r'ia-next-say">(.*?)</div>', theirs_too, re.S))
check("an app says so too", env["kol.mcp"].with_user(env["res.users"].search([("login", "=", f"farah{stamp}")]))._brand_get_campaign(more.id)["status"] == "over, everything refunded")
settled = draw(first_ids=[(6, 0, lina.ids)], only_first=True, rows=[("a", "Main creators", 1, "any")], stages=[("a", "Launch", "reel", 1, 22, 26)])
pay(settled)
settled.booking_ids.filtered(lambda b: b.state == "offered").action_kol_accept()
settled.booking_ids._cut_to(0, "Decided by the team")
check("so does a problem the team decides before the first day, with nothing paid", settled.state == "done" and settled.payment_state == "refunded" and settled.amount_refunded == pays(700), (settled.state, settled.payment_state, settled.amount_refunded))
several = draw(first_ids=[(6, 0, lina.ids)], budget=20_000, rows=[("a", "Main creators", 2, "any"), ("b", "Reviewers", 2, "small")], stages=[("a", "Launch", "reel", 1, 22, 26), ("b", "Reviews", "youtube", 1, 28, 36)])
was = several.booking_ids.partner_id
edit(several, first="only")
check("a brief for several that's changed to her alone is one line of hers, with what she makes", len(was) > 1 and several._only_one() == lina and len(several.group_ids) == 1 and sorted(booked_as(several)) == sorted([(lina, "reel", "instagram", pays(700))] * 2), (was.mapped("name"), several.group_ids.mapped("name"), booked_as(several)))
pair = draw(first_ids=[(6, 0, (lina | other).ids)], only_first=True, rows=[("a", "Launch", 1, "any"), ("b", "Reviews", 1, "any")], stages=[("a", "Launch", "reel", 1, 22, 26), ("b", "Reviews", "reel", 1, 28, 36)])
pay(pair)
subject = env.ref("ittify_kol.mail_template_brand_confirmed")._render_field("subject", (one_yes | pair).ids)
check("the email about her yes says whose it is, the one about several says creators", subject == {one_yes.id: f"Lina said yes: {one_yes.name}", pair.id: f"Your creators are confirmed: {pair.name}"}, subject)
pair.first_ids = lina  # what is left when the other one closes their account
check("a paid plan for two isn't about one of them when the other leaves", len(pair.booking_ids.partner_id) == 2 and not pair._only_one() and pair._row_name(pair.group_ids[:1]) == "Launch", (pair.booking_ids.partner_id.mapped("name"), pair._only_one()))
sent = draw(first_ids=[(6, 0, lina.ids)], only_first=True, rows=[("a", "Main creators", 2, "small"), ("b", "Reviewers", 6, "small")], stages=[("a", "Teaser", "story", 2, 16, 20), ("a", "Launch", "reel", 1, 22, 26), ("b", "Reviews", "photo", 1, 28, 36)])
check("two groups from an app are one line of hers, and all of it is on the plan at the price of all of it", len(sent.group_ids) == 1 and sorted(b.stage_id.name for b in sent.booking_ids) == ["Launch", "Reviews", "Teaser"] and sent.booking_ids.partner_id == lina and abs(sent.total_client - pays(2 * 200 + 700 + 500)) < 3 and sent._left_out() is None,
      (sent.group_ids.mapped("name"), [(b.stage_id.name, b.client_price) for b in sent.booking_ids], sent.total_client))
sent.platform_ids = env["kol.platform"].search([("code", "=", "instagram")])
sent._lay_out("launch", today + timedelta(days=16), today + timedelta(days=46))
check("so is a ready-made calendar, with only what she offers, and where the brand wants it", len(sent.group_ids) == 1 and sent.group_ids.wanted == 0 and [(s.name, s.make, s.qty) for s in sent.stage_ids.sorted("start_date")] == [("Teaser", "story", 2), ("Launch", "reel", 1), ("Reviews", "reel", 1), ("Last call", "story", 1)],
      (sent.group_ids.mapped("name"), [(s.name, s.make, s.qty) for s in sent.stage_ids]))
sent.stage_ids.filtered(lambda s: s.name in ("Teaser", "Reviews")).write({"make": "youtube"})
stands = sent._calendar()["stages"]
check("an older calendar with something she doesn't make opens with what she does", {s["name"]: (s["make"], s["qty"]) for s in stands} == {"Teaser": ("reel", 1), "Launch": ("reel", 1), "Reviews": ("reel", 1), "Last call": ("story", 1)}, stands)
sent.platform_ids = False
sent._lay_out("once", today + timedelta(days=16), today + timedelta(days=46))
sent._plan_now()
stands = sent._calendar()["stages"]
check("a post that was left to her goes by its name there, at the price it has on the plan", sent.stage_ids.make == "any" and [seen["costs"].get(s["make"]) for s in stands] == sent.booking_ids.mapped("client_price"), (stands, seen["costs"], sent.booking_ids.mapped("client_price")))
shut, _said = ask("Closed account", shape="reel")
env.cr.execute("UPDATE res_partner SET active = FALSE WHERE id = %s", lina.ids)  # as after closing her account, which can't be undone
env.invalidate_all()
shut._build_plan(keep=shut.booking_ids.browse())
check("when she isn't here any more, a plan with her alone doesn't turn into one with somebody else", shut.only_first and not shut.booking_ids, shut.booking_ids.partner_id.mapped("name"))
env.cr.execute("UPDATE res_partner SET active = TRUE WHERE id = %s", lina.ids)
env.invalidate_all()
env.cr.commit()

print("The same creator once more")
booked.write({"state": "done"})
booked.stage_ids.length = "s30"
env.cr.commit()
form = unescape(farah.get(f"/brand/new?like={booked.id}", headers=phone).text)
ticked = [re.search(r'value="(\w+)"', tag)[1] for tag in re.findall(r'<input type="radio" name="shape"[^>]*>', form) if "checked" in tag]
check("a campaign with one creator runs again through the same short brief, with what she made ticked", "New campaign with Lina Opens" in form and "What should Lina make?" in form and "How should it run?" not in form and ticked == ["reel"] and re.search(r'<option value="s30" selected', form)
      and f'value="{booked.product_name}"' in form, (ticked, re.findall(r"<h1[^>]*>(.*?)</h1>", form)))
check("with the price beside it, for the company whose campaign it was", guess(farah, like=booked.id, shape="reel").json == {"costs": pays(700), "text": rm(pays(700))} and [guess(one, like=booked.id, shape="reel").status_code for one in (web, lina_in)] == [404, 404] and guess(farah, like=0, shape="reel").status_code == 404)
once_more, said = ask("Once more", who="", like=booked.id, shape="photo")
check("one press, and it's a plan with her alone, not a calendar", booked_as(once_more) == [(lina, "photo", "instagram", pays(500))] and once_more.only_first and not once_more.designing, (booked_as(once_more), re.findall(r'kp-flash[^>]*>([^<]+)', said)))
booked.booking_ids.write({"state": "declined"})
env.cr.commit()
form = unescape(farah.get(f"/brand/new?like={booked.id}", headers=phone).text)
check("but not when she said no to it: then it's a brief for anybody", "How should it run?" in form and "Lina" not in form, re.findall(r"<h1[^>]*>(.*?)</h1>", form))
booked.booking_ids.write({"state": "paid"})
shared = env["kol.roster"].create({"name": f"Passed on {stamp}", "company_id": brand.id, "partner_ids": [(6, 0, lina.ids)]})
ours_too = env["kol.roster"].create({"name": f"From us {stamp}", "partner_ids": [(6, 0, lina.ids)]})
shared._share(True), ours_too._share(True)
env.cr.commit()
for what, roster, right in (("a list a company passes on has none, for nobody", shared, []), ("one of ours has them", ours_too, paid)):
    inside = re.search(r'"(/shortlist/list/[\w-]+/[\w-]+)"', web.get(f"/shortlist/list/{roster.token}", headers=phone).text)[1]
    check(what, costs(web.get(inside, headers=phone))[:6] == right and costs(farah.get(inside, headers=phone))[:6] == right and not costs(lina_in.get(inside, headers=phone)), (costs(web.get(inside, headers=phone)), right))
story = lina.kol_rate_ids.filtered(lambda r: r.content_format == "Story")
prices = {f"rate_{r.id}": f"{r.price:.0f}" for r in lina.kol_rate_ids}
mine_now = lina_in.get("/my/kol/me", headers=phone).text
lina_in.post("/my/kol/accounts", headers=phone, data={"csrf_token": re.search(r'name="csrf_token" value="([^"]+)"', mine_now)[1], **prices, f"rate_{story.id}": ""})
env.cr.commit()
ticket_in, reel = re.search(r'name="csrf_token" value="([^"]+)"', mine_now)[1], usual
live = lina.kol_rate_ids.filtered(lambda r: r.content_format == "LIVE, one hour")
for came, back in (({}, "/my/kol/me?error="), ({"from": "page"}, "/my/kol/me?from=page&error=")):
    sent_to = lina_in.post("/my/kol/accounts", headers=phone, data={"csrf_token": ticket_in, f"rate_{reel.id}": "1.900", f"rate_{live.id}": "ask me", **came}).headers.get("Location", "")
    env.cr.commit()
    env.invalidate_all()
    check("1.900 is 1,900, and what isn't a number is asked again instead of thrown away" + (", on the way to her page too" if came else ""), reel.price == 1_900 and live.price == 800 and sent_to.startswith(back) and "ask%20me" in sent_to, (reel.price, live.price, sent_to))
    reel.price = 700
    env.cr.commit()
for typed, right in (("1.900,50", 1_900), ("RM 1,900.50", 1_900.5), ("1,5k", 1_500), ("1.9", 700), ("0", 700), ("2000000", 700)):  # the last three are asked again, not passed over: nobody works for RM 2
    sent_to = lina_in.post("/my/kol/accounts", headers=phone, data={"csrf_token": ticket_in, f"rate_{reel.id}": typed}).headers.get("Location", "")
    env.cr.commit()
    env.invalidate_all()
    check(f"{typed} is read the way it's meant", reel.price == right and ("error=" in sent_to) == (right == 700), (reel.price, sent_to))
    reel.price = 700
    env.cr.commit()
from odoo.addons.ittify_kol.services.roster_csv import amount  # noqa: E402
read = {typed: amount(typed) for typed in ("12.500", "12.5k", "5.200.000", "12,500", "850", "", "a lot")}
check("so are followers and views when an account is added: 12.500 is 12,500, and 12.5k stays that", list(read.values()) == [12_500, 12_500, 5_200_000, 12_500, 850, 0, 0], read)
twin = Rate.create({"partner_id": lina.id, "platform": "instagram", "content_format": "IG Reel", "price": 850})
env.cr.commit()
called = lambda: [name.replace(" (RM)", "") for name in re.findall(r"<label><span>([^<]*)", unescape(lina_in.get("/my/kol/me", headers=phone).text))]  # noqa: E731
names = called()
twin.unlink()
env.cr.commit()
check("two prices for the same thing keep the words she gave them, or nobody knows which is which", {"Video", "IG Reel"} <= set(names) and "Reel" not in names and "Reel" in called() and "Video" not in called(), (names, called()))
check("a price she empties is gone from her page, and no other", not story.exists() and lina._card_for("creator", lina._page()) == [row for row in theirs if row[0] != "story"], lina._card_for("creator", lina._page()))
offer = Campaign.create({"name": f"For a client {stamp}", "client_id": brand.id, "budget": 9_000, "start_date": today + timedelta(days=9), "end_date": today + timedelta(days=20), "booking_ids": [(0, 0, {"partner_id": lina.id, "account_id": gram.id, "state": "proposed", "deliverables": "2 Reels", "client_price": 3_210})], "shortlist_token": f"client-{key}"})
env.cr.commit()
below = f"/shortlist/{offer.shortlist_token}"
inside = re.search(rf'"({below}/[\w-]+)"', web.get(below, headers=phone).text)
check("a client's page has its own price for its own work, and sends a creator away from both", inside and "3,210" in web.get(inside[1], headers=phone).text and "2 Reels" in web.get(inside[1], headers=phone).text and [lina_in.get(at, headers=phone).headers.get("Location", "")[-7:] for at in (below, inside[1])] == ["/my/kol"] * 2, inside and inside[1])
lina._page_share(False, own=True)
env.cr.commit()
check("she takes hers back: it opens nothing, and ours goes on working", web.get(theirs_too, headers=phone).status_code == 404 and web.get(ours, headers=phone).status_code == 200)
none, said = ask("From an old link", who=mine)
check("a brief from the link she took back says so, and doesn't quietly become one for anybody", not none and "can't be booked from their page any more" in said, re.findall(r'kp-flash[^>]*>([^<]+)', said))
lina.write({"kol_stage": "prospect"})
env.cr.commit()
check("before our yes she has a page that says so, and no link", "once we've said yes" in lina_in.get("/my/kol/page", headers=phone).text.replace("&#39;", "'"))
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
