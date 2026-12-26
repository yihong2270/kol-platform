"""What a brand and a creator agree on, and what follows from it: pay days, service tax, running posts as ads, the agreements people can read back,
messages, and closing an account. Run it in an Odoo shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/deal_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os
from datetime import date

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import dates  # noqa: E402

RULES = ("pay_days", "service_tax", "ad_extra", "company_sst")
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}


def rule(**values):
    for key, value in values.items():
        params.set_param(f"ittify_kol.{key}", str(value))


def login(partner, name):
    return env["res.users"].with_context(no_reset_password=True).create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


rule(pay_days="14, 28", service_tax="0", ad_extra="20")
farah = login(person, "farah")

print("Pay days")
check("typed any way, they're read", dates.month_days("28 and 14") == [14, 28] and dates.month_days("31") == [31] and dates.month_days("0, 45, x") == [])
check("the last one inside 30 days", dates.pay_day(date(2027, 3, 1), 30, [14, 28]) == date(2027, 3, 26), dates.pay_day(date(2027, 3, 1), 30, [14, 28]))  # the 28th is a Sunday
check("never on a day banks are shut", dates.pay_day(date(2027, 1, 10), 30, [6, 22]) == date(2027, 2, 5), dates.pay_day(date(2027, 1, 10), 30, [6, 22]))  # 6 Feb is Chinese New Year and a Saturday
check("the last day of a short month", dates.pay_day(date(2027, 2, 1), 30, [31]) == date(2027, 2, 26), dates.pay_day(date(2027, 2, 1), 30, [31]))
check("without fixed days it's the term", dates.pay_day(date(2027, 3, 1), 30, []) == date(2027, 3, 31))
check("one a month and a short term: the first that comes", dates.pay_day(date(2027, 3, 16), 5, [15]) == date(2027, 4, 15), dates.pay_day(date(2027, 3, 16), 5, [15]))

people = [creator(f"Deal {i}", tiktok=(20_000, 1000), instagram=(15_000, 900), instagram_story=300) for i in range(5)]
tube = creator("Deal tube", youtube=(30_000, 1000))
c = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8), ("m", "Last call", "story", 1, 20, 20)])
pay(c)
for offer in c.booking_ids._packs():
    offer.action_kol_accept()
job = c.booking_ids._packs()[0][0]
ready = job.stage_id.end_date + timedelta(days=job.stage_id.after_days + job.stage_id.send_days)
check("an offer says the day itself", job.payment_due_date == dates.pay_day(ready, 30, [14, 28]) and job.payment_due_date.weekday() < 5, job.payment_due_date)
rule(pay_days="7")
env["kol.booking"]._new_pay_days()
check("other pay days in Settings move every payment that's still to come", job.payment_due_date == dates.pay_day(ready, 30, [7]), job.payment_due_date)
rule(pay_days="14, 28")
env["kol.booking"]._new_pay_days()

print("Service tax")
rule(service_tax="8", company_sst="W10-1808-32000001")
marked = Booking._with_markup
check("it's inside the price brands see", marked(1000) == round(1000 * (1 + env["kol.booking"]._markup() / 100 if hasattr(Booking, "_markup") else 1.25) * 1.08) or marked(1000) > 1000 * 1.08, marked(1000))
t = draw(budget=9000, rows=[("m", "Main", 3, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
check("a plan with tax stays inside the budget", t.total_client <= 9000 and t.tax_percent == 8.0, (t.total_client, t.tax_percent))
net = t.total_client / 1.08
check("what we earn leaves the tax out", abs(sum(t.booking_ids.mapped("margin")) - (net - sum(t.booking_ids.mapped("proposed_rate")))) < 1, sum(t.booking_ids.mapped("margin")))
pay(t)
rule(service_tax="0")
check("a paid campaign keeps the tax of its day", t.tax_percent == 8.0 and "service tax" in " ".join(str(r) for r in t.agreement_ids.filtered(lambda a: a.kind == "order").rows), t.agreement_ids.mapped("rows"))
before_tax = draw(budget=9000, rows=[("m", "Main", 1, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
check("without a tax there is none", before_tax.tax_percent == 0 and before_tax.total_client < t.total_client / 3 + 1, (before_tax.total_client, t.total_client))

print("Running posts as ads")
prices = Campaign._ad_prices()
check("30 days add what Settings says, 60 days twice that", prices == [(30, 20.0), (60, 40.0)], prices)
check("nonsense isn't a choice", Campaign._ad_choice("45")["ad_days"] == 0 and Campaign._ad_choice("' or 1")["ad_days"] == 0 and Campaign._ad_choice("30")["ad_percent"] == 20.0)
check("own creators cost nothing extra here", Campaign._ad_choice("30", own=True) == {"ad_days": 30, "ad_percent": 0.0})
plain = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8), ("m", "Last call", "story", 1, 20, 20)])
ads = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8), ("m", "Last call", "story", 1, 20, 20)], **Campaign._ad_choice("30"))
fee = {x: {b.stage_id.name: b.proposed_rate for b in x.booking_ids} for x in (plain, ads)}
check("the post costs a fifth more, the Story the same", fee[ads]["Launch"] == fee[plain]["Launch"] * 1.2 and fee[ads]["Last call"] == fee[plain]["Last call"], fee)
MAILS.clear()
pay(ads)
packs = ads.booking_ids._packs()
for offer in packs:
    offer.action_kol_accept()
one, two = packs[0][0], packs[1][0]
check("which part of the fee is for it", one.ad_fee == round(one.agreed_fee / 6, 2) and packs[0][1].ad_fee == 0, (one.ad_fee, one.agreed_fee))
days(ads, 7)
post(one)
post(two)
check("a post without its code is asked for one", one.post_ids._wants_code() and two.post_ids._wants_code())
refused("a link to the post isn't a code", one.post_ids._give_code, "https://www.tiktok.com/@a/video/1")
refused("nor is a word", one.post_ids._give_code, "abc")
MAILS.clear()
days(ads, 2)
check("a reminder the day after, once", mails("kol_ad_code") == 2)
days(ads, 1)
check("not every day", mails("kol_ad_code") == 0)
one.post_ids._give_code("#v2ABCdef1234==")
check("the 30 days start with the code", one.post_ids.ad_until == today + timedelta(days=30) and not one.post_ids._wants_code())
MAILS.clear()
Booking._daytime()
told = [m[3] for m in MAILS if m[0] == "brand_note"]
check("the brand hears it, once", told == ["1 post is ready to run as an ad"], told)
Booking._daytime()
check("and not again", len([m for m in MAILS if m[0] == "brand_note"]) == 1, MAILS)
results(two)
bank = env["res.bank"].search([], limit=1) or env["res.bank"].create({"name": "Maybank"})
env["res.partner.bank"].create({"partner_id": two.partner_id.id, "acc_number": f"5{stamp}", "bank_id": bank.id, "acc_holder_name": two.partner_id.name})
two.partner_id.write({"kol_legal_name": two.partner_id.name, "kol_ic_number": "900101145678", "kol_details_received_at": fields.Datetime.now()})
check("the payment waits for the code", "code" in (two._payout_block() or ""), two._payout_block())
paid, back = two.client_price, ads.amount_refunded
two._no_ads("My account is under 18 months old")
check("can't do it: that part comes off, and goes back to the brand", abs(two.agreed_fee - fee[plain]["Launch"]) < 0.02 and abs(ads.amount_refunded - back - (paid - two.client_price)) < 0.02 and level(ads), (two.agreed_fee, ads.amount_refunded, paid - two.client_price))
check("and the payment doesn't wait any more", "code" not in (two._payout_block() or ""), two._payout_block())
refused("once is enough", two._no_ads)
y = draw(rows=[("m", "Tube", 1, "any")], stages=[("m", "Launch", "long", 1, 6, 8)], **Campaign._ad_choice("60"), platform_ids=[(6, 0, env["kol.platform"].search([("code", "=", "youtube")]).ids)])
if y.booking_ids:
    pay(y)
    y.booking_ids[0].action_kol_accept()
    made = post(y.booking_ids[0])
    made._give_code("")
    check("on YouTube a yes is enough", made.ad_code == "ok" and made.ad_until == today + timedelta(days=60), made.ad_code)
else:
    check("a YouTube creator was found", False, y.stage_ids.mapped("make"))

print("Agreements")
yes = ads.agreement_ids.filtered(lambda a: a.kind == "yes")
check("one for each creator's yes, whatever the number of stages", len(yes) == 2 and set(map(len, yes.mapped("booking_ids").grouped("partner_id").values())) == {2}, len(yes))
mine = yes.filtered(lambda a: a.partner_id == one.partner_id)
text, seen = " ".join(" ".join(r) for r in mine.rows), " ".join(" ".join(r) for r in mine.shown)
check("the creator's says what they get, when, and what for", "RM" in text and "pay day" in text and "Launch" in text and "ads for 30 days" in text, text)
check("the brand's has no money in it", "RM" not in seen and "pay day" not in seen.lower() and "fee" not in seen.lower() and "ads for 30 days" in seen, seen)
check("with the terms of that day", mine.terms_ids.mapped("kind") == ["creator"] and "Terms for creators" in mine.terms_ids.html and len(mine.digest) == 64)
check("the fee is the one of the offer, also after it changed", f"{fee[ads]['Launch'] + fee[ads]['Last call']:,.2f}" in " ".join(r[1] for r in yes.filtered(lambda a: a.partner_id == two.partner_id).rows))
order = ads.agreement_ids.filtered(lambda a: a.kind == "order")
check("the brand's own order is kept too, with both texts it ticked", len(order) == 1 and sorted(order.terms_ids.mapped("kind")) == ["brand", "privacy"] and f"{ads.amount_paid:,.2f}" in str(order.rows), order.rows)
same = env["kol.terms"]._now("creator")
check("the same words are kept once", env["kol.terms"]._now("creator") == same)
for lang, word in (("ms_MY", "Terma"), ("zh_CN", "条款")):
    if env["res.lang"].search([("code", "=", lang)]):
        shown = env["kol.terms"]._text("creator", lang)
        check(f"the terms in {lang}", word in shown, shown[:200])
move = draw(rows=[("m", "Main", 1, "mid")], stages=[("m", "Launch", "tiktok", 1, 15, 17)])
pay(move)
move.booking_ids[0].action_kol_accept()
s = move.stage_ids
s._ask_move(s.start_date + timedelta(days=3))
move.booking_ids[0]._answer_move(True)
check("other dates are an agreement of their own", move.agreement_ids.sorted("id").mapped("kind") == ["order", "yes", "dates"], move.agreement_ids.mapped("kind"))
hand = Campaign.create({"name": "By hand", "client_id": person.id, "budget": 9000, "start_date": today + timedelta(days=3), "end_date": today + timedelta(days=9)})
booked = Booking.create({"campaign_id": hand.id, "partner_id": people[0].id, "account_id": people[0].kol_account_ids[0].id, "proposed_rate": 800, "client_price": 1000, "deliverables": "1 video"})
hand.action_propose()
booked.action_client_approve()
MAILS.clear()
hand.action_client_approved()
check("a creator the team booked is asked for their own yes", booked.yes_wanted and mails("kol_booked") == 1)
booked._confirm_yes()
check("and gives it", not booked.yes_wanted and hand.agreement_ids.kind == "yes" and "800" in str(hand.agreement_ids.rows) and "800" not in str(hand.agreement_ids.shown), hand.agreement_ids.rows)
refused("once", booked._confirm_yes)
check("a practice campaign writes none", not env["kol.agreement"].search_count([("campaign_id.is_practice", "=", True)]))

print("Messages")
talk = env["kol.message"]
from odoo.addons.ittify_kol.models.talk import GAP, tidy  # noqa: E402

for words in ("call me 012-345 6789", "0123456789", "+60 12 345 6789 ok?", "wa.me/60123456789", "https://t.me/aina", "aina.k@gmail.com", "aina (at) gmail (dot) com", "office 03-1234 5678", "0 1 2 3 4 5 6 7 8 9", "+65 9123 4567"):
    check(f"taken out: {words}", GAP in tidy(words)[0] and not any(c.isdigit() for c in tidy(words)[0]), tidy(words))
for words in ("Post it on 01-01-2027 at 10:30", "https://www.tiktok.com/@aina/video/7301234567890123456", "RM10 off with code AINA10", "It got 1,000,000 views", "Tracking 630012345678", "@lumi.my and #ad please", "Please tag @lumi.my in the caption", "Level 3, 12 Jalan Bukit, 50450 KL"):
    check(f"left alone: {words}", tidy(words, {1250.0})[0] == words, tidy(words, {1250.0}))
check("a fee is not for the brand to read", GAP in tidy("They pay me RM 1,250 for this", {1250.0})[0] and GAP in tidy("my fee is 1250", {1250.0})[0] and GAP in tidy("about RM1.2k lah", {1250.0})[0], tidy("my fee is 1250", {1250.0}))
login(one.partner_id, "one")
MAILS.clear()
refused("nothing isn't a message", one._say, "brand", "  ")
said = one._say("brand", "Hi! Could you hold the box next to your face? Call 012-345 6789.")
check("the number is gone, the rest is there", said.tidied and "next to your face? Call •••" in said.text, said.text)
check("the creator gets one email", mails("kol_message") == 1)
one._say("brand", "And thank you!")
check("not one for every line", mails("kol_message") == 0)
check("how much is new, and for whom", one._talk("creator")["new"] == 2 and one._talk("brand")["new"] == 0, one._talk("creator"))
check("the team can read it, and isn't asked to", one._talk("team")["any"] and one._talk("team")["new"] == 0, one._talk("team"))
one._read_talk("creator")
answer = one._say("creator", f"Sure. I get RM {one.agreed_fee:,.0f} for it, right?")
check("a creator can't tell the brand the fee by accident", f"{one.agreed_fee:,.0f}" not in answer.text and GAP in answer.text, answer.text)
check("the brand hears about it", [m[3] for m in MAILS if m[0] == "brand_note"] == [f"{one.partner_id.name} wrote to you"], MAILS)
check("and sees it on top of the campaign", [(b.partner_id, n) for b, n, _m in ads._talks("brand")] == [(one.partner_id, 1)])
later = draw(rows=[("m", "Main", 1, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
pay(later)
refused("nobody can write before the yes", later.booking_ids[0]._say, "brand", "Hello?")
check("a campaign the team runs waits for the team", booked._talk("creator")["who"] == "InstaKOL")
login(booked.partner_id, "booked")
booked._say("creator", "Which day is best?")
queue = env.ref("ittify_kol.queue_talks")
check("and shows on the team's list", hand in Campaign.search(Campaign._team_talks()) and queue.count >= 1, queue.count)
ads.with_context(kol_test=True)._days_pass(80)
refused("a month after the campaign it's closed", one._say, "brand", "One more thing")
check("but can still be read", one._talk("brand")["any"] and not one._talk("brand")["open"])

print("Through a connected app")


def tool(who, what, /, **args):
    answer = env["kol.mcp"].with_user(who)._call(what, args, True)
    said = json.dumps(answer, default=str, ensure_ascii=False)
    check(f"{what}: no fee, margin or markup in the answer", not any(word in said.lower() for word in ("proposed_rate", "agreed_fee", "margin", "markup")), said[:300])
    return answer


talent, chat = one.partner_id.user_ids[:1], draw(rows=[("m", "Main", 1, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
pay(chat)
mate = chat.booking_ids[0]
check("nobody to write to before the yes", tool(farah, "messages", campaign_id=chat.id)["conversations"] == [])
mate.action_kol_accept()
speaker = mate.partner_id.user_ids[:1] or login(mate.partner_id, "mate")
found = tool(farah, "messages", campaign_id=chat.id)["conversations"]
check("then there is a conversation", len(found) == 1 and found[0]["may_write"] and found[0]["with"] == mate.partner_id.name, found)
sent = tool(farah, "send_message", conversation_id=found[0]["conversation_id"], text="Hello! Reach me at 012-345 6789.")
check("a message through an app is tidied too", "•••" in sent["sent"] and sent["note"], sent)
theirs = tool(speaker, "messages")["conversations"]
check("the creator reads it in theirs, and it stays unread", any(c["unread"] == 1 and c["messages"][-1]["text"].startswith("Hello!") for c in theirs) and mate._talk("creator")["new"] == 1, theirs)
stranger = login(people[4] if people[4] != mate.partner_id else people[3], "stranger")
refused("not into somebody else's", lambda: env["kol.mcp"].with_user(stranger)._call("send_message", {"conversation_id": mate.id, "text": "Hi"}, True))
made = tool(farah, "make_plan", product="Serum", description="A serum for people with dull skin, sold in pharmacies all over Malaysia.", budget=9000, platforms=["tiktok"], start_date=str(today + timedelta(days=12)), end_date=str(today + timedelta(days=30)), run_as_ads_days=30)
refused("a brief with an email address in it", lambda: env["kol.mcp"].with_user(farah)._call("make_plan", {
    "product": "Serum", "description": "A serum for people with dull skin. Write to farah@lumi.my for samples.", "budget": 9000, "platforms": ["tiktok"], "start_date": str(today + timedelta(days=12)), "end_date": str(today + timedelta(days=30))}, True))
check("a plan can ask for ads", Campaign.browse(made["campaign_id"]).ad_days == 30)

print("Closing an account")
Forgotten, Link = env["kol.forgotten"], env["kol.brand.creator"]
quitter = creator("Quitter", tiktok=(20_000, 1000))
quitter.write({"kol_legal_name": "Quitter bin Quit", "kol_ic_number": "900101145679", "phone": "012-3456789", "kol_bio": "Hi"})
door = login(quitter, "quitter")
handle, account = quitter.kol_account_ids.handle, quitter.kol_account_ids
link, _new = Link._put(brand, {"name": "My Quitter", "accounts": [("tiktok", handle, False, "")], "followers": {}, "views": {}, "note": ["Nice"]})
gone = draw(budget=6000, rows=[("m", "Main", 6, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
if quitter not in gone.booking_ids.partner_id:
    gone.booking_ids[:1].write({"partner_id": quitter.id, "account_id": account.id})
pay(gone)
theirs = gone.booking_ids.filtered(lambda b: b.partner_id == quitter)
theirs.action_kol_accept()
theirs._say("creator", "Hello there")
check("not while a job is open", quitter._open_ends() and quitter._ask_to_leave() is False and quitter.kol_closing and quitter.active, quitter._open_ends())
Partner._cron_leaving()
check("nor by night", quitter.active)
days(gone, 7)
post(theirs, day=0)
days(gone, 8)
results(theirs)
theirs.with_user(env.ref("base.user_admin")).sudo().action_mark_paid()
copy = {name: rows for name, _heads, rows in quitter._my_copy(door)}
check("they can take a copy of everything first", copy["Jobs"] and copy["Messages"] and ["IC number", "900101145679"] in copy["You"] and copy["Agreements"], {k: len(v) for k, v in copy.items()})
MAILS.clear()
Partner._cron_leaving()
env.invalidate_all()
check("once it's paid it closes by itself", not quitter.active and quitter.name == "Closed account" and not quitter.email and not quitter.phone and not door.active and door.login == f"closed-{door.id}", (quitter.active, quitter.name, quitter.email))
check("the profile is gone, the payment stays", not account.active and account.handle.startswith("closed-") and not account.followers and theirs.state == "paid" and theirs.agreed_fee > 0 and theirs.post_ids.url == "https://www.tiktok.com/", (account.handle, theirs.state))
check("name and IC stay for the tax years, because they were paid", quitter.kol_legal_name == "Quitter bin Quit" and quitter.kol_ic_number == "900101145679")
check("messages are gone, the agreement isn't", not env["kol.message"].search_count([("partner_id", "=", quitter.id)]) and env["kol.agreement"].search_count([("partner_id", "=", quitter.id), ("kind", "=", "yes")]) == 1)
check("they're off the company's list, and it hears that", not link.exists() and [m[3] for m in MAILS if m[0] == "brand_note"] == ["My Quitter is off your list"], MAILS)
check("nobody can put them back", Link._put(brand, {"name": "Again", "accounts": [("tiktok", handle, False, "")], "followers": {}, "views": {}}) == (Link, False) and not env["kol.talent.search"]._add({"platform": "tiktok", "handle": handle, "name": handle}, "Search"))
again = Partner.create({"name": "Back again", "is_kol": True, "kol_stage": "prospect", "email": f"back.{stamp}@example.com"})
again._kol_add_account(("tiktok", handle, False, f"https://www.tiktok.com/@{handle}"), 1000, 500, 300)
check("except they themselves", not Forgotten._asked("tiktok", handle) and again.kol_account_ids.handle == handle)
never = creator("Never worked", tiktok=(20_000, 1000))
never.write({"kol_legal_name": "Never", "kol_ic_number": "900101145670"})
never._leave()
check("someone who was never paid leaves nothing", not never.kol_legal_name and not never.kol_ic_number and not never.with_context(active_test=False).kol_account_ids and not never.active)
other = Partner.create({"name": "Colleague", "parent_id": brand.id, "email": f"colleague{stamp}@example.com"})
login(other, "colleague")
check("one person of a company can go while it runs", farah.partner_id._open_ends() == [] and farah.partner_id._colleagues())
person._leave()
env.invalidate_all()
check("their campaigns go to a colleague", not person.active and not farah.active and ads.client_id == other and brand.active, (ads.client_id.name, person.active))
check("the last one waits for what is running", other._open_ends(), other._open_ends())
small_co = Partner.create({"name": f"Small {stamp}", "is_company": True, "is_brand": True, "email": f"small{stamp}@example.com"})
solo = Partner.create({"name": "Solo", "parent_id": small_co.id, "email": f"small{stamp}@example.com"})
login(solo, "solo")
idea = Campaign.create({"name": "Idea", "budget": 5000, "client_id": solo.id, "is_self_serve": True, "start_date": today + timedelta(days=9), "end_date": today + timedelta(days=12)})
kept = Link._put(small_co, {"name": "Theirs", "accounts": [("tiktok", f"theirs{stamp}", False, "")], "followers": {}, "views": {}})[0]
followed = kept.partner_id
solo.with_user(solo.user_ids).with_context(active_test=True)._ask_to_leave()  # as they do it themselves
env.invalidate_all()
check("a company that never bought leaves nothing", not small_co.active and small_co.name == "Closed account" and not idea.exists() and not kept.exists() and not followed.exists(), (small_co.name, idea.exists(), followed.exists()))

print("Nothing of Odoo's own goes out")
env["kol.setup"]._setup_quiet()
loud = [name for name in ("digest.ir_cron_digest_scheduler_action", "auth_signup.ir_cron_auth_signup_send_pending_user_reminder", "mail.ir_cron_module_update_notification", "partner_autocomplete.ir_cron_partner_autocomplete") if env.ref(name).active]
check("its reports to the team and to its makers are off", not loud and not env["digest.digest"].search([("state", "=", "activated")]) and not params.get_param("digest.default_digest_emails"), loud)

print("Numbers")
n = max((env["kol.dashboard"].with_user(env.ref("base.user_admin"))._numbers(year) for year in (today.year, today.year + 1)), key=lambda one: one["total"]["campaigns"])  # in December most campaigns here start next year
check("a year adds up", abs(sum(m["sales"] - m["fees"] - m["margin"] for m in n["months"])) < 1 and n["total"]["campaigns"] > 5 and n["creators"] and n["brands"] and n["platforms"], n["total"])
check("creators are ranked by what their views cost", [r["cpm"] for r in n["creators"] if r["cpm"]] == sorted(r["cpm"] for r in n["creators"] if r["cpm"]))

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
