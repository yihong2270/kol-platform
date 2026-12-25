"""Talking and falling out: the helper that answers from the record, questions before a yes, one message to everyone, and problems from the report to the decision and the money. Run it in
an Odoo shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/case_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import base64
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import helper  # noqa: E402

RULES = {"look_hours": "24", "default_markup": "30", "service_tax": "0", "anthropic_api_key": ""}
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
for key, value in RULES.items():
    params.set_param(f"ittify_kol.{key}", value)
SECRETS = ("Glow Serum", "lumi", "Stage test")
Case, Message, App = env["kol.case"], env["kol.message"], env["kol.mcp"]


def login(partner, name):
    return env["res.users"].with_context(no_reset_password=True).create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


def told(text):
    return [s for s in SECRETS if s.lower() in str(text).lower()]


def job(wanted=2, stages=None, **values):
    return draw(rows=[("m", "Main", wanted, "mid")], stages=stages or [("m", "Launch", "tiktok", 1, 6, 8, {"words": "Say Glow Serum in the first line"})], product_name="Glow Serum 30ml", name="Glow Serum 30ml",
                brief="A serum for dull skin. Tag @lumi.my, link shopee.com.my/lumi.", teaser="A vitamin C serum for dull skin", **values)


def run(**values):
    """Paid, and everybody said yes."""
    campaign = job(**values)
    pay(campaign)
    campaign.booking_ids.filtered(lambda b: b.state == "offered").action_kol_accept()
    mails()
    return campaign


farah = login(person, "farah.case")
people = [creator(f"Case {i}", tiktok=(20_000, 1000), instagram=(18_000, 900), instagram_story=200) for i in range(4)]
users = {p: login(p, f"case{i}") for i, p in enumerate(people)}
for i, p in enumerate(people):
    env["res.partner.bank"].create({"acc_number": f"77{stamp}{i}", "partner_id": p.id})
    p.kol_ic_number = f"90010114560{i}"

print("What a question is about")
for words, side, wanted in (("When do I get paid?", "creator", ["paid_when"]), ("Bila saya dibayar?", "creator", ["paid_when"]), ("什么时候付款？", "creator", ["paid_when"]), ("Can I delete the post after a week?", "creator", ["stay"]),
                            ("Can my husband be in the video?", "creator", []), ("I love this product", "creator", []), ("Perlu hantar draf dulu ke?", "creator", ["draft"]), ("When will you post?", "brand", ["their_dates"]),
                            ("When do I post, who is it for and what do I say about the price of the product?", "creator", [])):
    check(words, helper.topics(side, words)[0] == wanted, helper.topics(side, words))
check("and in which language", [helper.topics("creator", w)[1] for w in ("When do I get paid?", "Bila saya dibayar?", "什么时候付款？")] == ["en_US", "ms_MY", "zh_CN"])

print("Questions before a yes")
c = job()
pay(c)
one, two = [pack[:1] for pack in c.booking_ids._packs()]
mails()
asked = c._ask(one.partner_id, "When do I have to post?")
check("the record answers at once", asked.state == "answered" and asked.by == "helper" and asked.answer, (asked.state, asked.answer))
check("and nobody is written to", not mails())
check("nothing it says names the brand", not told([one._knows(t) for t, *_p in helper.CREATOR]), told([one._knows(t) for t, *_p in helper.CREATOR]))
check("or the client's price", f"{sum(one._mine().mapped('client_price')):,.0f}" not in str([one._knows(t) for t, *_p in helper.CREATOR]))
asked = c._ask(one.partner_id, "Can my husband be in it? Call me 012-345 6789, I usually charge RM 1,000. Case 0 here")
check("anything else goes to the brand", asked.state == "asked" and len(MAILS) == 1, MAILS)
mails()
check("without a number, a price or who asks", "345" not in asked.text and "1,000" not in asked.text and one.partner_id.name not in asked.text, asked.text)
check("the brand has it to answer", c._open_questions() == asked)
one.offer_deadline = fields.Datetime.now() + timedelta(hours=1)
took = asked._reply("brand", f"Yes, {brand.name} loves that, and so does Lumi's founder. We pay RM 1300 anyway, see lumi.my")
mine = c._questions_for(one.partner_id)[-1]
check("its price doesn't get through", took and "1300" not in asked.answer, asked.answer)
check("whoever asked reads the answer without the brand's name", mine["mine"] and mine["answer"] and not told(mine["answer"]), mine["answer"])
check("and has time to decide with it", one.offer_deadline > fields.Datetime.now() + timedelta(hours=11))
check("they get an email that names nobody", mails("kol_answer", one.partner_id) == 1)
others = c._questions_for(two.partner_id)
check("others who are deciding read it too, without who asked", len(others) == 1 and not others[0]["mine"] and not told(others[0]["answer"]), others)
refused("not twice", asked._reply, "brand", "Again")
refused("somebody who isn't asked for it can't ask", c._ask, next(p for p in people if p not in c.booking_ids.partner_id), "Is it for me?")
refused("an empty question is none", c._ask, one.partner_id, "  ")
check("the same question twice is one", c._ask(one.partner_id, "when do I have to post?") == c.question_ids.filtered(lambda q: q.partner_id == one.partner_id)[:1] and len(c.question_ids) == 2, len(c.question_ids))
for i in range(3):
    c._ask(one.partner_id, f"Can my cat number {i} be in it?")
refused("five are the most", c._ask, one.partner_id, "And my dog?")
one.action_kol_accept()
check("after a yes they read the brand's own words", told(c._questions_for(one.partner_id)[1]["answer"]), c._questions_for(one.partner_id)[1]["answer"])
app = App.with_user(users[two.partner_id])
offers = app._call("my_offers", {}, True)["jobs"]
check("an app shows the questions of an offer", offers[0].get("offer_id") == two.id and offers[0]["questions"] and not told(offers), told(offers))
said = app._call("ask_before_yes", {"question": "Do they want a draft first?", "offer_id": two.id}, True)
check("and can ask", said["answer"] and "draft" in said["answer"].lower(), said)
refused("not about somebody else's offer", app._call, "ask_before_yes", {"question": "When do I post?", "offer_id": one.id}, True)
open_now = App.with_user(farah)._call("get_campaign", {"campaign_id": c.id}, True)
check("the brand's app has the questions to answer", len(open_now["questions_to_answer"]) == 3, open_now["questions_to_answer"])
done_now = App.with_user(farah)._call("answer_question", {"question_id": open_now["questions_to_answer"][0]["question_id"], "text": "Sure, bring it."}, True)
check("and answers one", done_now["answered"] == "Sure, bring it." and len(c._open_questions()) == 2, done_now)

print("The helper in a conversation")
c = run()
a, b = [pack[:1] for pack in c.booking_ids._packs()]
waits = a.with_context(queue_job__no_delay=False)  # the email about a message goes out minutes later, not at once
first = waits._say("creator", "When do I get paid?").with_context(queue_job__no_delay=True)
thread = a._talk("creator")["thread"]
check("the creator reads the answer", thread[-1:].side == "helper" and "pay day" in thread[-1:].text, thread[-1:].text)
check("the brand reads the question, not the answer", a._talk("brand")["thread"][-1:] == first)
first._tell()
check("and isn't written to about it", not mails() and first.held)
first._ask_anyway()
check("until the creator wants them to answer", not first.held and first.told)
said = a._say("creator", "Can my husband be in the video?")
check("what the record doesn't say has no answer", a._talk("creator")["thread"][-1:] == said and not said.held)
facts = {t: a._knows_for_brand(t) for t, *_p in helper.BRAND}
check("the brand is never told a fee", f"{a.agreed_fee:,.0f}" not in str(facts) and "1000" not in str(facts), facts)
check("the creator is never told the price", f"{a.client_price:,.0f}" not in str({t: a._knows(t) for t, *_p in helper.CREATOR}))
check("it knows whether something is up", "Nothing is up yet" in a._knows_for_brand("their_dates"), a._knows_for_brand("their_dates"))
reply = App.with_user(users[a.partner_id])._call("send_message", {"conversation_id": a.id, "text": "How long do I have to keep the post?"}, True)
check("an app gets the answer with it", "30 days" in (reply["answer_from_the_record"] or ""), reply)
env["kol.message"].search([("campaign_id", "=", c.id)]).unlink()

print("To everyone")
c = run(wanted=3, stages=[("m", "Launch", "tiktok", 1, 6, 8), ("m", "Last call", "story", 1, 12, 13)])
price = c.booking_ids[:1]._mine().mapped("client_price")
sent, took = c._say_all("brand", f"New tag: @glow. The price is RM {price[0]:,.0f}, call 03-2345 6789")
lines = Message.search([("campaign_id", "=", c.id)])
check("each gets it in their own conversation", sent == 3 == len(lines) and len(lines.partner_id) == 3 and all(lines.mapped("shout")), (sent, len(lines)))
check("without the number and the price", took and "2345" not in lines[0].text and f"{price[0]:,.0f}" not in lines[0].text, lines[0].text)
c.booking_ids.filtered(lambda b: b.partner_id == lines[0].partner_id and b.stage_id.name == "Last call").with_context(kol_unlock=True).write({"state": "declined"})
sent, took = c._say_all("brand", "Only for the last call", c.stage_ids.filtered(lambda s: s.name == "Last call"))
check("or only those on one stage", sent == 2, sent)
refused("nobody to write to is said", job()._say_all, "brand", "Hello")
sent = App.with_user(farah)._call("message_everyone", {"campaign_id": c.id, "text": "See you there", "stage": "last call"}, True)
check("an app can too", sent["sent_to_creators"] == 2, sent)
refused("not on a stage that isn't there", App.with_user(farah)._call, "message_everyone", {"campaign_id": c.id, "text": "Hi", "stage": "Nope"}, True)

print("A problem, and it's paid as agreed")
c = run()
a, b = [pack[:1] for pack in c.booking_ids._packs()]
days(c, 7)
post(a), post(b)
mails()
check("before anything is wrong nothing waits for it", not (a._payout_block() or "").startswith("a problem"))
refused("a word isn't a report", a._report, "brand", "wrong", "Bad")
refused("only what this side can say", a._report, "brand", "pay", "They don't pay me what we agreed on.")
case = a._report("brand", "wrong", f"The bottle isn't in it. We paid RM {a.client_price:,.0f} for this, call me 012-345 6789", [("shot.png", "image/png", base64.b64decode("iVBORw0KGgo="))])
check("it has a number and a day to answer by", case.name.startswith("P20") and case.state == "open" and case.answer_by == today + timedelta(days=3), (case.name, case.answer_by))
check("the creator doesn't read the price or the number", f"{a.client_price:,.0f}" not in case.words and "345" not in case.words, case.words)
check("the creator gets an email, the brand none", [m[0] for m in MAILS] == ["kol_case"], MAILS)
mails()
check("the picture is kept", [f["kind"] for f in case._files()] == ["image"])
check("the payment waits", "problem" in (a._payout_block() or ""), a._payout_block())
check("nobody else's does", "problem" not in (b._payout_block() or ""))
refused("one at a time", a._report, "creator", "other", "And I have something to say as well.")
check("the brand's app shows it", App.with_user(farah)._call("get_campaign", {"campaign_id": c.id}, True)["problems"][0]["status"] == "waiting for the other side")
refused("the one who reported can't answer it", case._reply, "brand", "It's still wrong.")
case._reply("creator", f"It's there from second 9. I get RM {a.agreed_fee:,.0f} for this.")
check("with both sides it's with the team", case.state == "team" and case in Case.search(env.ref("ittify_kol.queue_cases")._domain()))
check("the brand doesn't read the fee", f"{a.agreed_fee:,.0f}" not in case.answer, case.answer)
record = [line[2] for line in case._record()]
check("the record has the agreement and the post", any("Agreement" in w for w in record) and any(w.startswith(("Post for", "Post, ")) for w in record), record)
mails()
refused("a decision needs a reason", case._decide, "pay", "ok")
case._decide("pay", "The bottle is in the video from second 9, like the brief asks.")
check("it's closed, and both were told", case.state == "closed" and sorted(m[0] for m in MAILS) == ["brand_note", "kol_case"], MAILS)
check("the payment goes on", "problem" not in (a._payout_block() or "") and a.agreed_fee and level(c))
refused("decided is decided", case._decide, "none", "We changed our mind about this one.")

print("Part of the price")
fee, price, back = b.agreed_fee, b.client_price, c.amount_refunded
case = b._report("brand", "wrong", "One of the two scenes we agreed on is missing.")
case._reply("creator", "I forgot the second scene, sorry about that.")
refused("how much has to be said", case._decide, "part", "The second scene is missing.", 0)
case._decide("part", "One of two scenes is there, so 60% is paid.", 60)
check("the fee goes down", abs(b.agreed_fee - fee * 0.6) < 0.01, (fee, b.agreed_fee))
check("the price by the same share", abs(b.client_price - price * 0.6) < 0.01, (price, b.client_price))
check("and the brand gets the rest", abs(c.amount_refunded - back - price * 0.4) < 1 and level(c), (back, c.amount_refunded))
check("both read the share, nobody a sum", "60%" in case._verdict_says() and "RM" not in case._verdict_says(), case._verdict_says())

print("Nothing is paid")
back, price = c.amount_refunded, a.client_price
case = a._report("brand", "numbers", "The views went up by a million in one night, and nobody commented.")
case._reply("creator", "I bought some, I'm sorry.")
case._decide("none", "The views were bought, which the agreement doesn't allow.")
check("the job ends with it", a.state == "declined" and a.ended_how == "case", (a.state, a.ended_how))
check("all of its price goes back", abs(c.amount_refunded - back - price) < 1 and level(c), (back, c.amount_refunded))
check("the post doesn't count for the brand any more", c.total_views == b.total_views, (c.total_views, b.total_views))

print("Put right, and too late")
c = run()
a, b = [pack[:1] for pack in c.booking_ids._packs()]
days(c, 7)
post(a), post(b)
case = a._report("brand", "wrong", "The caption doesn't have our tag in it.")
case._reply("creator", "I can add it today.")
refused("a day in the past isn't one", case._decide, "fix", "Add the tag to the caption.", 0, today - timedelta(days=1))
case._decide("fix", "Add the tag to the caption, please.", 0, today + timedelta(days=5))
check("the creator has until then", case.state == "fixing" and "put right" in case._verdict_says() and "problem" in a._payout_block())
case._reply("creator", "It's in the caption now.")
check("says it's done, and the team looks", case.state == "team" and case.fixed)
case._decide("fix", "It isn't there yet. Add it, please.", 0, today + timedelta(days=2))
case.fix_by = today - timedelta(days=1)
Case._daily()
check("a day that went by brings it back to the team", case.state == "team")
case._decide("pay", "The tag is in the caption now.")
late = b._report("brand", "absent", "The post was gone the next morning.")
late.answer_by = today - timedelta(days=1)
Case._daily()
check("no answer in three days, and the team decides without it", late.state == "team" and not late.answer)
refused("then it's too late to answer", late._reply, "creator", "Wait, I'm here.")
refused("the other side can't close it", late._take_back, "creator")
mails()
late._take_back("brand")
check("whoever reported it can", late.state == "closed" and late.verdict == "talk" and mails("kol_case") == 1)

print("One stage, a payment run, and what stays between the creator and us")
c = run(stages=[("m", "Launch", "tiktok", 1, 6, 8), ("m", "Last call", "story", 1, 12, 13)])
a = c.booking_ids._packs()[0]
days(c, 7)
launch, last = a.filtered(lambda b: b.stage_id.name == "Launch"), a.filtered(lambda b: b.stage_id.name == "Last call")
post(launch, day=0)
case = launch._report("brand", "wrong", "It's the wrong shade in the video.", only=launch.id)
check("it can be about one stage", case.booking_ids == launch and case._part_says() == "Launch")
check("then only that part waits", "problem" in launch._payout_block() and "problem" not in (last._payout_block() or ""))
case._take_back("brand")
mails()
pay_case = launch._report("creator", "pay", "My bank says nothing came in last week.")
check("a creator's payment is between them and us", pay_case.state == "team" and pay_case not in c._cases_for("brand") and not mails())
check("nor in the brand's app", not App.with_user(farah)._call("get_campaign", {"campaign_id": c.id}, True)["problems"])
pay_case._decide("pay", "It leaves on the next pay day, like always.")
Payout = env["kol.payout"]
launch.with_context(kol_unlock=True).write({"state": "billed"})
ready = Payout.create({"booking_ids": [(6, 0, launch.ids)]})
case = launch._report("brand", "wrong", "There is another brand's logo in the video.")
check("it's taken out of a run nobody approved yet", launch not in ready.booking_ids, ready.state)
case._decide("pay", "The logo was agreed on in the messages.")
ready = Payout.create({"booking_ids": [(6, 0, launch.ids)]})
ready.state = "approved"
case = launch._report("brand", "wrong", "Now there is a second logo in the video.", only=launch.id)
refused("an approved run waits as well", ready.action_paid)
refused("and what is on its way can't be cut", case._decide, "none", "There are two logos in it.")
case._decide("pay", "Both logos were agreed on.")
case = last._report("brand", "manner", "They wrote rude things about our product to other creators.")
fee, case_fee = launch.agreed_fee, last.agreed_fee
case._decide("part", "The rest of the job is paid by half, because of what they wrote.", 50)
check("what was paid before stays, only the rest is cut", launch.agreed_fee == fee and abs(last.agreed_fee - case_fee / 2) < 0.01 and "wasn't paid yet" in case._verdict_says(), (launch.agreed_fee, last.agreed_fee, case._verdict_says()))

print("Where it doesn't belong")
c.end_date = today - timedelta(days=61)
check("two months after the campaign it's too late", not last._may_report("brand"))
c.end_date = today
link = env["kol.brand.creator"].create({"brand_id": brand.id, "partner_id": people[3].id, "name": "Own"})
own = Campaign.create({"name": "Own work", "client_id": person.id, "is_self_serve": True, "is_own": True, "state": "running", "start_date": today, "end_date": today + timedelta(days=9)})
work = Booking.create({"campaign_id": own.id, "partner_id": people[3].id, "state": "approved", "is_own": True})
check("nor between a company and its own creators", not work._may_report("brand") and not work._may_report("creator"))
elsewhere = login(Partner.create({"name": f"Rival {stamp}", "is_company": True, "is_brand": True, "email": f"rivalcase{stamp}@example.com"}), "rival.case")
refused("another company can't answer", App.with_user(elsewhere)._call, "answer_question", {"question_id": env["kol.question"].search([("campaign_id.client_id", "=", person.id)], limit=1).id, "text": "Hello"}, True)

print("What stays when somebody leaves")
sheets = {name: rows for name, _heads, rows in case.partner_id._my_copy(users[case.partner_id])}
check("their copy has the problems", any(case.name == row[0] for row in sheets["Problems"]), sheets["Problems"][:2])
hers = {name: rows for name, _heads, rows in person._my_copy(farah)}
check("the brand's hasn't what a creator told only us", pay_case.name not in str(hers["Problems"]) and case.name in str(hers["Problems"]))
check("and no fee", f"{launch.agreed_fee:,.0f}" not in str(hers["Problems"]) and f"{launch.agreed_fee:,.0f}" not in str(hers["Questions"]))
case._forget_words()
check("the decision stays, the words go", case.verdict == "part" and not case.words and not case.said)

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
