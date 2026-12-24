"""What a price is for besides the post: lengths, photo posts and Shorts, posts that stay up, no competitors, and paying by views. Run it in an Odoo shell on a TEST database, with
no server running on it:

    odoo shell -d test --no-http < scripts/promise_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import makes, platforms  # noqa: E402

RULES = {"quiet_extra": "20", "views_share": "80", "views_floor": "60", "ad_extra": "20", "default_markup": "30", "service_tax": "0", "look_hours": "24"}
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
for key, value in RULES.items():
    params.set_param(f"ittify_kol.{key}", value)


def once(budget=20_000, make="tiktok", more=None, wanted=2, **values):
    return draw(budget, rows=[("m", "Main", wanted, "any")], stages=[("m", "Post", make, 1, 4, 6, more or {})], **values)


def terms(**typed):
    return Campaign._deal_choice(typed)


def yes(campaign):
    pay(campaign)
    campaign.booking_ids.filtered(lambda b: b.state == "offered").action_kol_accept()
    return campaign.booking_ids.filtered(lambda b: b.state == "approved")


def up(job, views):
    """It goes up on its first day, and seven days later its numbers are read."""
    return post(job, views=views)


people = [creator(f"Promise {i}", tiktok=(20_000, 1000), instagram=(15_000, 1500)) for i in range(3)]

print("What can be made")
c = once(make="photo", more={"long": "p3"})
one = c.booking_ids[:1]
check("a photo post costs a share of their Reel until they name a price", one.proposed_rate == makes.guess("photo", 1500) == 1050, one.proposed_rate)
check("nobody promises how many see a photo", one._expected_views() == 0)
check("how many photos is on the stage", c.stage_ids.length == "p3" and c.stage_ids._how_long() == "3 to 5 photos", c.stage_ids.length)
check("a length that doesn't go with it is dropped", once(make="photo", more={"long": "s30"}).stage_ids.length is False)
env["kol.rate"].create({"partner_id": people[0].id, "platform": "instagram", "content_format": "Photo post", "price": 700})
c = once(make="photo", wanted=3)
check("their own price for it counts", c.booking_ids.filtered(lambda b: b.partner_id == people[0]).proposed_rate == 700, c.booking_ids.mapped("proposed_rate"))
check("and isn't taken for a Reel", c._prices(people[0])["instagram"] == 1500, c._prices(people[0]))
tuber = creator("Tuber", youtube=(40_000, 3000))
c = once(make="short", wanted=1)
check("a Short is a share of their usual video", c.booking_ids.partner_id == tuber and c.booking_ids.proposed_rate == 1200, (c.booking_ids.partner_id.name, c.booking_ids.proposed_rate))
check("says what it is", c.stage_ids._says() == "1 YouTube Short" and c.stage_ids.with_context(lang="ms_MY")._says() != "", c.stage_ids._says())
like = Campaign.create({"name": "Again", "client_id": person.id, "is_self_serve": True, "start_date": today + timedelta(days=9), "end_date": today + timedelta(days=20)})
like._lay_like(once(make="tiktok", more={"long": "s15"}))
check("running it again keeps the length", like.stage_ids.length == "s15")

print("No competitors")
quiet = once(**terms(quiet="30"))
check("it adds a fifth to the price", quiet.booking_ids[:1].proposed_rate == 1200 and quiet.quiet_percent == 20, quiet.booking_ids.mapped("proposed_rate"))
check("and the creator reads which part is for it", quiet.booking_ids[:1]._quiet_part() == 200, quiet.booking_ids[:1]._quiet_part())
both = once(**terms(quiet="30"), **Campaign._ad_choice("30"))
check("together with ads, each has its own part", both.booking_ids[:1].proposed_rate == 1440 and both.booking_ids[:1].ad_fee == 240 and both.booking_ids[:1]._quiet_part() == 240, (both.booking_ids[:1].proposed_rate, both.booking_ids[:1].ad_fee))
params.set_param("ittify_kol.quiet_extra", "50")
values = quiet._keep_deal(terms(quiet="30"))
check("a new rule in Settings doesn't change what was chosen", "quiet_percent" not in values and terms(quiet="30")["quiet_percent"] == 50, values)
params.set_param("ittify_kol.quiet_extra", "20")
jobs = yes(quiet)
busy = jobs.partner_id
rival_co = Partner.create({"name": f"Rival {stamp}", "is_company": True, "is_brand": True, "email": f"rival{stamp}@example.com"})
rival = once(wanted=3, client_id=rival_co.id)
check("they aren't planned for another beauty brand meanwhile", rival.booking_ids and not rival.booking_ids.partner_id & busy, (busy.mapped("name"), rival.booking_ids.partner_id.mapped("name")))
check("nor see its deal", rival._suits(busy[0]) is None)
same = once(wanted=3)
check("more work for the same brand is fine", same.booking_ids.partner_id & busy)
later = once(wanted=3, client_id=rival_co.id)
later.stage_ids.write({"start_date": today + timedelta(days=60), "end_date": today + timedelta(days=62)})
later._sync_dates()
check("and so is a rival once that time is over", later._suits(busy[0]) is not None)
said = " ".join(" ".join(r) for r in jobs[0].agreement_ids.filtered(lambda a: a.kind == "yes").rows)
check("the agreement says so", "until 30 days after the last post" in said and "stays up for 30 days" in said, said[-600:])
order = c = quiet.agreement_ids.filtered(lambda a: a.kind == "order")
check("the brand's order too, without a fee", "until 30 days after" in str(order.rows) and "200" not in str(order.rows), order.rows)

print("Paying by views")
people += [creator(f"Views {i}", tiktok=(20_000, 1000)) for i in range(4)]
c = once(wanted=2, **terms(pay_by="views"))
check("the plan says what is promised", c._promised() == 32_000 and c.booking_ids[0]._promise() == 16_000, c._promised())
params.set_param("ittify_kol.views_share", "10")
first, second = yes(c)
check("the offer keeps it, whatever Settings say later", first.promised_views == 16_000, first.promised_views)
params.set_param("ittify_kol.views_share", "80")
first.account_id.median_views = 90_000
check("and whatever their usual views become", first._promise() == 16_000, first._promise())
first.account_id.median_views = 20_000
said = " ".join(" ".join(r) for r in first.agreement_ids.filtered(lambda a: a.kind == "yes").rows)
check("the agreement has the number and how it's counted", "At least 16,000" in said and "80% of what" in said and "never under 60% of it" in said, said)
fee, price, paid = first.agreed_fee, first.client_price, c.amount_paid
days(c, 4)
up(first, 21_000)
low = up(second, 8_000)
mails()
days(c, 7)
results(first), results(second)
check("enough views: the fee stands and the bill is there", first.views_done and first.state == "billed" and first.agreed_fee == fee and first.bill_id, (first.state, first.agreed_fee))
check("too few: one more week, and no bill yet", second.state == "insights_ok" and second.views_again_on == today + timedelta(days=7) and not second.bill_id, (second.state, second.views_again_on))
check("the creator hears it", mails("kol_views", second) == 1)
env["kol.booking"]._cron_create_bills()
check("the hourly job doesn't bill it before that", not second.bill_id)
low.views = 12_000
days(c, 7)
check("the higher number counts", second.views_got == 12_000 and second.views_done, second.views_got)
check("three quarters of the views, three quarters of the fee", second.agreed_fee == fee * 0.75 and second.client_price == price * 0.75 and second.views_cut == fee * 0.25, (second.agreed_fee, second.client_price))
check("the brand gets its part back", c.amount_refunded == price * 0.25 and level(c), (c.amount_refunded, c.amount_free))
check("the bill is for what's left", second.state == "billed" and second.bill_id.amount_untaxed == second.agreed_fee, second.bill_id.amount_untaxed)
check("both hear it", mails("kol_views", second) == 1)
c = once(wanted=1, **terms(pay_by="views"))
job = yes(c)
days(c, 4)
up(job, 300)
days(c, 7)
results(job)
days(c, 7)
check("never under the floor", job.agreed_fee == 600 and job.views_got == 300, (job.agreed_fee, job.views_got))
c = once(wanted=1, **terms(pay_by="views"))
job = yes(c)
days(c, 4)
seen = up(job, 5_000)
days(c, 7)
results(job)
seen.views = 17_000
env["kol.booking"]._cron_create_bills()
check("a post that catches up early is paid at once", job.state == "billed" and job.agreed_fee == 1000, (job.state, job.agreed_fee))
c = once(wanted=1, **terms(pay_by="views"))
job = yes(c)
days(c, 4)
up(job, 0)
days(c, 7)
results(job)
check("views nobody could count cost nobody anything", job.state == "billed" and job.agreed_fee == 1000 and job.views_done, (job.state, job.agreed_fee))
c = once(wanted=1, make="reel", **terms(pay_by="views"))
xhs = creator("Note", xhs=(20_000, 900))
n = once(wanted=1, make="note", **terms(pay_by="views"))
check("no promise where nobody can count", c._promised() > 0 and n.booking_ids.partner_id == xhs and n._promised() == 0, (c._promised(), n._promised()))
check("a company's own creators have a fixed fee", Campaign._deal_choice({"pay_by": "views", "quiet": "30"}, own=True)["pay_by"] == "post" and Campaign._deal_choice({"quiet": "30"}, own=True)["quiet_percent"] == 0)

print("Posts that stay up")
c = once(wanted=1, stay_days=90)
job = yes(c)
days(c, 4)
there = up(job, 21_000)
check("it has a last day", there.stay_until == today + timedelta(days=90), there.stay_until)
answer, real = {}, platforms.fetch_post


def fetch(env, one, exact=False):
    if answer.get("gone"):
        raise platforms.PlatformError("No numbers came back for this post.", gone=True)
    if answer.get("down"):
        raise platforms.PlatformError("TikHub could not be reached.", retry=True)
    return {"views": 21_000, "likes": 900, "comments": 10, "shares": 5, "saves": 7}


platforms.fetch_post = fetch
mails()
answer["down"] = True
there._track(), days(c, 1), there._track()
check("a platform that doesn't answer means nothing", not there.gone_on and not there.missing_since)
answer.clear()
answer["gone"] = True
there._track()
check("not there once means nothing yet", there.missing_since == today and not there.gone_on and not mails("kol_gone"))
there._track()
check("nor twice on the same day", not there.gone_on)
days(c, 1)
mails()
there._track()
check("two days in a row: the creator hears it", there.gone_on == today and mails("kol_gone", job) == 1, there.gone_on)
check("and the payment waits", "isn't up any more" in job._payout_block() or "IC" in job._payout_block(), job._payout_block())
days(c, 3)
check("three days later the team and the brand know", there.gone_told and job.activity_ids.filtered(lambda a: a.summary == "A post came down"))
check("it's on the team's list", there in env["kol.post"].search(env.ref("ittify_kol.queue_gone_posts")._domain()))
refused("a link that isn't a post is refused", there._moved_to, "hello")
refused("so is one on another platform", there._moved_to, "https://www.instagram.com/reel/C1234567890/")
answer.clear()
there._moved_to(f"https://www.tiktok.com/@{job.account_id.handle}/video/73{stamp}00000000")
check("the new link takes its place", not there.gone_on and "73" + stamp in there.url, there.url)
answer["gone"] = True
there._track(), days(c, 1), there._track()
there._gone_fine()
check("the team can say it's fine", there.gone_ok and there not in env["kol.post"].search(env.ref("ittify_kol.queue_gone_posts")._domain()))
answer.clear()
there._track()
check("a post that comes back is a post again", not there.gone_on and not there.gone_ok)
c.state = "done"
there.write({"posted_on": today - timedelta(days=42), "last_tracked": fields.Datetime.now() - timedelta(days=3)})
looked = []
track = type(there)._track
type(there)._track = lambda self, exact=False: looked.append(self.id)
env["kol.post"]._cron_track_posts()
check("once the campaign is over it's looked at once a week", there.id in looked, there.stay_until)
looked.clear()
there.posted_on = today - timedelta(days=43)
env["kol.post"]._cron_track_posts()
check("not every day", there.id not in looked)
type(there)._track = track
platforms.fetch_post = real

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
