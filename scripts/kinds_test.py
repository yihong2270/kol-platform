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

print("Commission on what they sell")
deal = Campaign._deal_choice({"sales": "10"})
check("creators get most of it", deal["sales_percent"] == 10 and deal["sales_share"] == 8, deal)
check("nothing with a company's own creators", Campaign._deal_choice({"sales": "10"}, own=True)["sales_percent"] == 0)
check("only what can be chosen", Campaign._deal_choice({"sales": "7"})["sales_percent"] == 0 and Campaign._deal_choice({"sales": "x"})["sales_percent"] == 0)
c = one("tiktok", wanted=3, **deal)
check("the price stays what it was", set(c.booking_ids.mapped("proposed_rate")) == {1000.0}, c.booking_ids.mapped("proposed_rate"))
jobs = yes(c)
rows = {r[0]: r for r in jobs[0]._deal_rows()}
check("their agreement has their share, and it stays between them and us", "8%" in rows["Commission"][1] and rows["Commission"][2] is True, rows.get("Commission"))
check("the brand's copy doesn't", "8%" not in str(jobs[0].agreement_ids.mapped("shown")), jobs[0].agreement_ids.mapped("shown"))
codes = c._suggest_codes()
check("a code for each to start from", len(codes) == 3 and all(v == f"KIND{i or ''}" or v.startswith("KIND") for i, v in enumerate(codes.values())) and len(set(codes.values())) == 3, codes)
refused("no code twice", c._save_codes, {jobs[0].id: "SAME", jobs[1].id: "same"})
refused("no strange ones", c._save_codes, {jobs[0].id: "10% off!"})
mails()
check("everybody hears theirs", c._save_codes({b: v for b, v in codes.items()}) == 3 and mails("kol_code") == 3)
check("saving again tells nobody", c._save_codes({b: v for b, v in codes.items()}) == 0)
days(c, 9)
for job in jobs:
    post(job)
sale = jobs[0]._sale()
check("the creator sees it", sale["code"] == codes[jobs[0].id] and sale["percent"] == 8 and sale["until"] == c.end_date + timedelta(days=30), sale)
c._save_sales({jobs[0].id: 1050.0, jobs[1].id: 200.0})
refused("a code that sold stays", c._save_codes, {jobs[0].id: "OTHER"})
rows = c._commission()
check("what is owed", [(r["price"], r["fee"]) for r in rows] == [(105.0, 84.0), (20.0, 16.0)], rows)
before_paid, creators_before = c.amount_paid, len(c.booking_ids.partner_id)
page = PAGES[c._sales_checkout("http://x").rsplit("/", 1)[-1]]
check("the brand pays exactly that", page["amount_total"] == 12500, page["amount_total"])
check("pressed again, the same page", PAGES[c._sales_checkout("http://x").rsplit("/", 1)[-1]]["id"] == page["id"])
c._save_sales({jobs[1].id: 300.0})
fresh = PAGES[c._sales_checkout("http://x").rsplit("/", 1)[-1]]
check("another sum is another page, and the old one is closed", fresh["amount_total"] == 13500 and page["status"] == "expired", (fresh["amount_total"], page["status"]))
fresh.update(status="complete", payment_status="paid", payment_intent=f"pi_{time.time_ns()}")
mails()
check("Stripe says it's paid", c._brand_confirm_payment(fresh["id"]) and c.amount_paid == before_paid + 135, c.amount_paid)
money = c.booking_ids.filtered("is_sales")
check("each gets their part on a pay day", money.mapped("agreed_fee") == [84.0, 24.0] and set(money.mapped("state")) == {"billed"} and all(b._paid_on() for b in money), (money.mapped("agreed_fee"), money.mapped("state")))
check("and hears it", mails("kol_sold") == 2)
check("asked twice, paid once", c._brand_confirm_payment(fresh["id"]) and len(c.booking_ids.filtered("is_sales")) == 2)
check("every ringgit is somewhere", level(c) and c.amount_refunded == 0, (c.amount_paid, c.amount_refunded))
check("the books know what it was for", [r for r in c._payments() if r["what"]][0]["fees"] == 108 and c._payments()[0]["fees"] == 3000, c._payments())
check("it isn't a job", len(c.booking_ids._packs()) == 3 and not money._packs() and len(c.booking_ids.partner_id) == creators_before and money[0]._missing() == 0 and c.est_views == sum(b._expected_views() for b in jobs), c.est_views)
check("nothing is owed twice", not c._commission())
refused("and it can't be taken back", c._save_sales, {jobs[0].id: 900.0})
refused("nothing to pay", c._sales_checkout, "http://x")
c._save_sales({jobs[0].id: 1055.0})
refused("under RM 2 it waits", c._sales_checkout, "http://x")
c._save_sales({jobs[0].id: 1150.0})
check("later sales are a payment of their own", [(r["price"], r["fee"]) for r in c._commission()] == [(10.0, 8.0)], c._commission())
job = one("clip", wanted=1, **deal)
yes(job)
check("no code for a video they don't post", not job._sellers() and job.booking_ids[:1]._sale() is None)
asked = one("tiktok", wanted=1, **deal)
job = yes(asked)
asked._save_codes(asked._suggest_codes())
days(asked, 9)
post(job)
days(asked, 9)
results(job)
MAILS.clear()
days(asked, 22)
check("not asked while the codes still count", asked.sales_asked == 0, asked.sales_asked)
days(asked, 3)
check("the brand is asked once they stopped", asked.sales_asked == 1, (asked.sales_asked, asked._sales_until()))
days(asked, 8)
check("and once more", asked.sales_asked == 2, asked.sales_asked)
days(asked, 7)
check("then the team sees it", asked in Campaign._sales_over(15))
asked.sales_none = True
check("until the brand says nothing was sold", asked not in Campaign._sales_over(15))
c = one("tiktok", wanted=1, **deal)
job = yes(c)
c._save_codes({job.id: "OLDNAME"})
c.booking_ids.write({"state": "paid"})
user = env["res.users"].with_context(no_reset_password=True).create({"name": job.partner_id.name, "login": f"seller.{stamp}@example.com", "partner_id": job.partner_id.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]}) if not job.partner_id.user_ids else job.partner_id.user_ids[:1]
check("a copy of their details has the code", "OLDNAME" in str(job.partner_id._my_copy(user)))

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
