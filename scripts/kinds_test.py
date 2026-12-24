"""LIVEs, videos the brand posts itself, and commission on what creators sell. Run it in an Odoo shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/kinds_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import links, makes, writer  # noqa: E402

RULES = {"default_markup": "30", "service_tax": "0", "quiet_extra": "20", "ad_extra": "20", "offer_hours": "48", "post_grace_days": "3", "sales_kept": "20"}
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
for key, value in RULES.items():
    params.set_param(f"ittify_kol.{key}", value)


def one(make, more=None, wanted=2, qty=1, first=8, last=10, budget=20_000, **values):
    return draw(budget, rows=[("m", "Main", wanted, "any")], stages=[("m", "Part", make, qty, first, last, more or {})], **values)


def yes(campaign):
    pay(campaign)
    campaign.booking_ids.filtered(lambda b: b.state == "offered").action_kol_accept()
    return campaign.booking_ids.filtered(lambda b: b.state == "approved")


people = [creator(f"Kind {i}", tiktok=(20_000, 1000), instagram=(15_000, 1500)) for i in range(3)]

print("Prices are read for what they are")
for platform, text, kind in (("tiktok", "TikTok LIVE", "live"), ("tiktok", "LIVE, one hour", "live"), ("tiktok", "直播一小时", "live"), ("tiktok", "Video", "tiktok"), ("tiktok", "Lively video", "tiktok"), ("instagram", "Live", ""),
                             ("tiktok", "UGC video", "clip"), ("instagram", "Video for the brand", "clip"), ("youtube", "Short", "short"), ("facebook", "Story", "")):
    check(f"{platform}, {text}: {kind or 'nothing we know'}", makes.kind(platform, text) == kind, makes.kind(platform, text))

print("A LIVE")
c = one("live", {"long": "h2"})
job = c.booking_ids[:1]
check("two hours cost twice their usual video", job.proposed_rate == 2000, job.proposed_rate)
check("nobody promises how many watch", job._expected_views() == 0 and c.est_views == 0)
check("it says so in the creator's language", c.stage_ids._says() == "1 TikTok LIVE" and c.stage_ids._how_long() == "2 hours", (c.stage_ids._says(), c.stage_ids._how_long()))
check("without a length it is an hour", one("live").stage_ids.length == "h1", one("live").stage_ids.length)
check("its results come the day after", c.stage_ids.after_days == 1 or c.stage_ids.after_days <= 4, c.stage_ids.after_days)
env["kol.rate"].create({"partner_id": people[0].id, "platform": "tiktok", "content_format": "LIVE, one hour", "price": 700})
c = one("live", {"long": "h3"}, wanted=3)
check("their own price for an hour counts", c.booking_ids.filtered(lambda b: b.partner_id == people[0]).proposed_rate == 2100, c.booking_ids.mapped("proposed_rate"))
check("and isn't taken for a video", c._prices(people[0])["tiktok"] == 1000, c._prices(people[0]))
check("another length picks them again", c.group_ids._work() != one("live", {"long": "h1"}, wanted=3).group_ids._work() and c.group_ids._work()[2][0][2] == 3, c.group_ids._work())
c = one("live", ad_days=30, ad_percent=20.0)
check("an ad adds nothing to it", c.booking_ids[:1].proposed_rate in (700, 1000) and not c.booking_ids[:1]._for_ads(), c.booking_ids[:1].proposed_rate)
handle = people[0].kol_account_ids.filtered(lambda a: a.platform == "tiktok").handle
found = links.live(f"https://www.tiktok.com/@{handle}/live?is_from_webapp=1")
check("its link is read", found and found["who"] == handle and found["kind"] == "live", found)
check("a video link is somebody's too", links.live(f"https://www.tiktok.com/@{handle}/video/7301234567890123456")["who"] == handle)
check("other apps have none", links.live("https://www.instagram.com/reel/Cabc12345/") is None)
c = one("live", wanted=1, qty=2)
job = yes(c)
mine = job.partner_id.kol_account_ids.filtered(lambda a: a.platform == "tiktok").handle
days(c, 8)
up = job._add_post(f"https://www.tiktok.com/@{mine}/live", "live")
again = job._add_post(f"https://www.tiktok.com/@{mine}/live", "live")
check("two LIVEs of one person share an address", up.url != again.url and up.content_format == "live" and not up.odd, (up.url, again.url, up.odd))
check("nobody reads its numbers from outside", up._track() is False)
check("it doesn't have to stay up", not up.stay_until)
days(c, 1)
check("the creator is asked the day after", up._waits_for_creator() and job.state == "insights_due", (up.asked_on, job.state))
sub = env["kol.submission"].with_context(kol_no_autoread=True).create({"booking_id": job.id, "post_id": up.id, "views": 3200, "reach": 2100, "likes": 900, "ai_confidence": "high"})
check("without public numbers a person looks", "No public numbers" in "".join(sub._run_checks({"views": 3200, "confidence": "high", "account_name": mine})), sub._run_checks({"views": 3200, "confidence": "high", "account_name": mine}))
sub._approve()
check("the screenshot's numbers are its numbers", up.views == 3200 and up.reach == 2100 and up.likes == 900, (up.views, up.reach, up.likes))
rows = dict((r[0], r[1]) for r in job._deal_rows())
check("the agreement doesn't ask to keep it up", "Stays up" not in rows and "Live between" in rows["The work"], rows.get("The work"))
script = writer.outline("live", "h1", "ms_MY", "Glow Serum")
check("a rundown to start from", script.count("\n\n") >= 4 and "Glow Serum" in script and "Kapsyen" not in script, script[:120])

print("A video the brand posts itself")
c = one("clip", {"long": "s30"})
job, stage = c.booking_ids[:1], c.stage_ids
check("it costs a part of their lowest price", job.proposed_rate == makes.guess("clip", 1000) == 600, job.proposed_rate)
check("the brand always sees it", stage.draft and stage.after_days == 1 and stage.send_days == 3, (stage.draft, stage.after_days, stage.send_days))
stage.draft = False
check("and can't switch that off", stage.draft)
check("it's due when the stage ends", stage._draft_by() == stage.end_date and stage._soonest() == today + timedelta(days=6), (stage._draft_by(), stage._soonest()))
check("any platform will do", not c.platform_ids and c.group_ids in c._parts_for(people[0]), c.platform_ids)
env["kol.rate"].create({"partner_id": people[1].id, "platform": "tiktok", "content_format": "Video for the brand", "price": 450})
c = one("clip", wanted=3)
check("their own price for it counts", c.booking_ids.filtered(lambda b: b.partner_id == people[1]).proposed_rate == 450, c.booking_ids.mapped("proposed_rate"))
jobs = yes(c)
a, b, d = jobs
rows = dict((r[0], r[1]) for r in a._deal_rows())
check("the agreement says whose it is", "Whose video it is" in rows and "doesn't post it" in rows["The work"] and "screenshot" not in rows["The work"] and "Stays up" not in rows, rows)
refused("a link to a post isn't taken", a._add_post, "https://www.tiktok.com/@x/video/7301234567890123456")
mails()
draft = a._send_draft("https://drive.google.com/file/d/abc", "Three takes")
check("the brand has three days", draft.answer_by == today + timedelta(days=3) and draft.state == "sent", draft.answer_by)
draft._answer(True)
check("a yes ends the job", a.handed_on == today and a.state == "billed" and a.bill_id and not a.post_ids, (a.handed_on, a.state))
check("with a pay day", a._paid_on() and a._paid_on() <= today + timedelta(days=31), a._paid_on())
check("nothing is missing any more", a._missing() == 0 and stage and c.stage_ids._tally()["posted"] == 1, c.stage_ids._tally())
other = b._send_draft("https://drive.google.com/file/d/def", "")
other._answer(False, "Please show the box first.")
check("one change can be asked", b._draft_now() == "change" and b.state == "approved")
b._send_draft("https://drive.google.com/file/d/ghi", "")
check("the changed one is the end of it", b.handed_on == today and b.state == "billed", (b.handed_on, b.state))
days(c, 8)
check("someone who sends nothing is asked", d.draft_nudges >= 1, d.draft_nudges)
paid_out = c.amount_refunded
days(c, 6)
check("and then it closes, and the brand gets that part back", d.state == "declined" and d.ended_how == "missed" and c.amount_refunded > paid_out and level(c), (d.state, d.ended_how, c.amount_refunded))
days(c, 1)
check("a campaign without a single post is finished too", c.state in ("reporting", "done") and c._only_clips(), c.state)
c = one("clip", wanted=1)
job = yes(c)
job._send_draft("https://drive.google.com/file/d/jkl", "")
days(c, 4)
check("silence is a yes here too", job.handed_on and job.draft_ids.state == "silent" and job.state == "billed", (job.handed_on, job.draft_ids.state))
c = one("clip", wanted=1)
job = yes(c)
job._send_draft("https://drive.google.com/file/d/mno", "")._answer(False, "Please say the name once.")
days(c, 5)
check("a change that doesn't come is asked for", job.draft_nudges == 4 and job.state == "approved", (job.draft_nudges, job.state))
days(c, 4)
check("and closes the job after a week", job.state == "declined" and level(c), job.state)
check("the helper says how it works", "They post it, not you" in jobs[:1]._knows("link") and "Nothing goes up" in jobs[:1]._knows("stay"), jobs[:1]._knows("link"))
c = draw(30_000, rows=[("m", "Main", 2, "any")], stages=[("m", "Film", "clip", 2, 8, 10, {}), ("m", "Launch", "tiktok", 1, 14, 18, {}), ("m", "LIVE", "live", 1, 20, 22, {"long": "h1"})])
pack = c.booking_ids._packs()[0]
check("all three kinds in one offer", len(pack) == 3 and pack.mapped("proposed_rate") == [2 * pack[0]._mine()[:1].campaign_id._price_for(pack.partner_id, "clip")[1], 1000, c._price_for(pack.partner_id, "live")[1]], pack.mapped("proposed_rate"))
board = c._board()
check("it is drawn", board and any(bar["tail_text"] == "" for row in board["rows"] for bar in row["bars"]))
like = Campaign.create({"name": "Again", "client_id": person.id, "is_self_serve": True, "start_date": today + timedelta(days=9), "end_date": today + timedelta(days=20)})
like._lay_like(one("live", {"long": "h2"}))
check("running it again keeps the hours", like.stage_ids.length == "h2")
for shape, make in (("live", "live"), ("clip", "clip"), ("once", "any")):
    c = Campaign.create({"name": shape, "product_name": "Serum", "brief": "A serum for dull skin.", "budget": 5000, "client_id": person.id, "is_self_serve": True, "language_ids": [(6, 0, fit.ids)], "start_date": today + timedelta(days=9), "end_date": today + timedelta(days=20)})
    c._lay_out(shape, c.start_date, c.end_date)
    c._plan_now()
    check(f"the brief can start with {shape}", c._plain().make == make and len(c.booking_ids) >= 1, (c.stage_ids.mapped("make"), len(c.booking_ids)))

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
