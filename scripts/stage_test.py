"""A campaign with stages from the first drawing to the last payment, and everything that can go differently on the way. Run it in an Odoo shell on a
TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/stage_test.py

Days pass by moving every date of the campaign back (models/practice.py: _days_pass). Stripe is a stand-in. It says "All good" at the end.
"""
import http.server
import itertools
import json
import threading
import time
import urllib.parse
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import UserError

PAGES, REFUNDS, COUNT = {}, [], itertools.count(1)


class Stripe(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def say(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()).items()}
        if self.path == "/v1/checkout/sessions":
            name = f"cs_test_{time.time_ns()}{next(COUNT)}"
            PAGES[name] = {"id": name, "url": f"http://pay/{name}", "status": "open", "payment_status": "unpaid", "payment_intent": None,
                           "amount_total": int(form["line_items[0][price_data][unit_amount]"]), "metadata": {"campaign_id": form["metadata[campaign_id]"]}}
            return self.say(200, PAGES[name])
        if self.path.endswith("/expire"):
            page = PAGES[self.path.split("/")[-2]]
            if page["status"] != "open":
                return self.say(400, {"error": {"message": "Only open sessions can be expired"}})
            page["status"] = "expired"
            return self.say(200, page)
        REFUNDS.append((form["payment_intent"], int(form["amount"]) / 100))
        return self.say(200, {"id": f"re_{time.time_ns()}"})

    def do_GET(self):
        page = PAGES.get(self.path.rsplit("/", 1)[-1])
        return self.say(200, page) if page else self.say(404, {"error": {"message": "No such session"}})


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stripe)
threading.Thread(target=server.serve_forever, daemon=True).start()
env = api.Environment(env.cr, SUPERUSER_ID, {"tracking_disable": True, "kol_no_ai": True, "kol_test": True, "queue_job__no_delay": True, "tz": "Asia/Kuala_Lumpur"})  # noqa: F821
params = env["ir.config_parameter"]
before = {k: params.get_param(f"ittify_kol.{k}") for k in ("stripe_api_base", "stripe_secret_key")}
params.set_param("ittify_kol.stripe_api_base", f"http://127.0.0.1:{server.server_port}")
params.set_param("ittify_kol.stripe_secret_key", "sk_test_stage")
bad, stamp, today, MAILS = [], str(int(time.time())), fields.Date.context_today(env["res.users"]), []
Campaign, Booking, Partner = env["kol.campaign"], env["kol.booking"], env["res.partner"]
fit = env["kol.language"].create({"name": f"Stage test {stamp}"})  # keeps this test's people to themselves
beauty = env["kol.niche"].search([("name", "=", "Beauty")])
brand = Partner.create({"name": f"Stage test {stamp}", "is_company": True, "is_brand": True, "email": f"stage{stamp}@example.com"})
person = Partner.create({"name": "Farah", "parent_id": brand.id, "email": f"stage{stamp}@example.com"})
send_mail = type(env["mail.template"]).send_mail


def record(self, res_id, *args, **kwargs):
    """Every email is written for real, so a mistake in one shows up here, and remembered."""
    MAILS.append((self.get_external_id().get(self.id, "").split(".")[-1].replace("mail_template_", ""), self.model, res_id, self.env.context.get("note_title") or ""))
    return send_mail(self, res_id, *args, **kwargs)


type(env["mail.template"]).send_mail = record


def mails(name="", of=None):
    """How many went out since the last look, and forget them."""
    found = [m for m in MAILS if m[0].startswith(name) and (of is None or m[2] in of.ids)]
    MAILS.clear()
    return len(found)


def check(what, right, seen=""):
    print(f"  {'ok ' if right else 'BAD'} {what}" + ("" if right else f": {seen}"))
    if not right:
        bad.append(what)


def refused(what, func, *args):
    try:
        with env.cr.savepoint():
            func(*args)
        check(what, False, "it went through")
    except UserError:
        check(what, True)


def creator(name, followers=50_000, **rates):
    """rates: platform=(usual views, price) or platform_story=price"""
    who = Partner.create({"name": f"{name} {stamp}", "is_kol": True, "kol_stage": "roster", "email": f"{name.lower().replace(' ', '')}.{stamp}@example.com", "kol_language_ids": [(6, 0, fit.ids)],
                          "kol_niche_ids": [(6, 0, beauty.ids)]})
    for key, value in rates.items():
        platform, _sep, story = key.partition("_")
        if not story:
            env["kol.account"].create({"partner_id": who.id, "platform": platform, "handle": f"{name}_{platform}_{stamp}".lower().replace(" ", ""), "followers": followers, "median_views": value[0], "engagement_rate": 4.0})
        env["kol.rate"].create({"partner_id": who.id, "platform": platform, "content_format": "Story" if story else "Video", "price": value if story else value[1]})
    return who


def draw(budget=20_000, rows=(), stages=(), **values):
    """rows: (key, name, how many, size); stages: (row, name, what, how many, from day, to day, extra)"""
    campaign = Campaign.create({"name": "Stage test", "product_name": "Serum", "brief": "A serum for people with dull skin, sold in pharmacies.", "budget": budget, "client_id": person.id, "is_self_serve": True,
                                "language_ids": [(6, 0, fit.ids)], "niche_ids": [(6, 0, beauty.ids)], "start_date": today + timedelta(days=5), "end_date": today + timedelta(days=20), "designing": True, **values})
    lay(campaign, budget, rows, stages)
    return campaign


def lay(campaign, budget, rows, stages):
    clean, wrong = campaign._calendar_read(json.dumps({
        "budget": budget, "rows": [{"id": r[0], "name": r[1], "n": r[2], "size": r[3], **(r[4] if len(r) > 4 else {})} for r in rows],
        "stages": [{"id": f"n{i}", "row": s[0], "name": s[1], "make": s[2], "qty": s[3], "from": str(today + timedelta(days=s[4])), "to": str(today + timedelta(days=s[5])), **(s[6] if len(s) > 6 else {})} for i, s in enumerate(stages)]}))
    assert not wrong, wrong
    campaign._calendar_save(clean)
    campaign._plan_now()
    campaign.designing = False


def pay(campaign):
    """The brand pays the page it is sent to."""
    page = PAGES[(campaign._extra_checkout("http://x") if campaign.state != "draft" else campaign._brand_checkout("http://x")).rsplit("/", 1)[-1]]
    page.update(status="complete", payment_status="paid", payment_intent=f"pi_{time.time_ns()}")
    assert campaign._brand_confirm_payment(page["id"])
    return page["payment_intent"]


def days(campaign, count=1):
    """One day after another, with everything the hourly jobs do."""
    for _i in range(count):
        campaign._days_pass(1)
        Booking._cron_expire_offers()
        Campaign._cron_self_serve()
        Campaign._cron_own()
        Booking.with_context(tz="Asia/Kuala_Lumpur").sudo()._daytime()
        env.invalidate_all()


def post(booking, day=0, views=10_000):
    made = env["kol.post"].create({"booking_id": booking.id, "platform": booking.account_id.platform, "content_format": "story" if booking.stage_id.make == "story" else "reel",
                                   "url": f"https://example.com/{booking.id}/{time.time_ns()}", "posted_on": today - timedelta(days=day), "views": views, "likes": views // 20})
    return made


def results(booking):
    """The creator sends screenshots of everything that was asked, and they pass."""
    for one in booking.post_ids.filtered(lambda p: p._waits_for_creator()):
        env["kol.submission"].with_context(kol_no_autoread=True).create({"booking_id": booking.id, "post_id": one.id, "views": one.views, "reach": one.views // 2, "likes": one.likes, "ai_confidence": "high"})._approve()


def level(campaign):
    """Every ringgit is with a creator or back with the brand."""
    here = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined", "shortlisted") and not b.is_own)
    return abs(campaign.amount_paid - campaign.amount_refunded - sum(here.mapped("client_price"))) < 1


print("Drawing it")
for shape in ("once", "launch", "same", "waves", "day", "blank"):
    c = Campaign.create({"name": shape, "budget": 9000, "client_id": person.id, "is_self_serve": True, "start_date": today + timedelta(days=12), "end_date": today + timedelta(days=50),
                         "platform_ids": [(6, 0, env["kol.platform"].search([("code", "in", ("tiktok", "instagram"))]).ids)]})
    c._lay_out(shape, c.start_date, c.end_date)
    inside = all(today + timedelta(days=12) <= s.start_date <= s.end_date <= today + timedelta(days=50) for s in c.stage_ids)
    allowed = all(s.make in ("any", "tiktok", "reel", "story") for s in c.stage_ids)
    clean, wrong = c._calendar_read(c._calendar())
    check(f"{shape}: fits the dates and the platforms, and reads back without a complaint", inside and allowed and (not wrong or shape == "blank"), (inside, allowed, wrong))
    if shape != "blank":
        assert c._board()["rows"]
c = Campaign.create({"name": "Checks", "budget": 9000, "client_id": person.id, "is_self_serve": True, "start_date": today + timedelta(days=12), "end_date": today + timedelta(days=50)})
_clean, wrong = c._calendar_read({"rows": [{"id": "a", "name": "A", "n": 3}], "stages": [{"id": "1", "row": "a", "name": "Teaser", "make": "story", "qty": 99, "from": str(today + timedelta(days=1)), "to": str(today), "after": 30}]})
check("a stage can't start before anyone could be ready", len(wrong) == 1 and "at the earliest" in wrong[0], wrong)
check("numbers are kept inside their limits", _clean["stages"][0]["qty"] == 5 and _clean["stages"][0]["after"] == 4 and _clean["stages"][0]["to"] == _clean["stages"][0]["from"], _clean["stages"])
check("rubbish is refused, not stored", c._calendar_read("not json")[1] and c._calendar_read([1, 2])[1] and c._calendar_read({"rows": "x", "stages": [None, 5]})[1])
_clean, wrong = c._calendar_read({"rows": [{"id": "a", "n": 3}], "stages": [{"id": "1", "row": "a", "make": "tiktok", "draft": True, "from": str(today + timedelta(days=5)), "to": str(today + timedelta(days=9))}]})
check("a draft needs a week more", wrong and "a draft can be made" in wrong[0], wrong)

print("Finding people for every group")
both = [creator(f"Both {i}", tiktok=(20_000 - i * 1000, 1000), instagram=(15_000, 900)) for i in range(6)]
small = [creator(f"Small {i}", 9_000, xhs=(0, 300)) for i in range(5)]
big = creator("Big", 400_000, instagram=(150_000, 6000))
only = creator("Only TikTok", tiktok=(90_000, 1000))
marked = Booking._with_markup
c = draw(rows=[("m", "Main", 3, "mid"), ("r", "Reviewers", 3, "small"), ("b", "Big name", 1, "big")], stages=[
    ("m", "Teaser", "story", 2, 6, 8), ("m", "Launch", "tiktok", 1, 12, 15), ("m", "Last call", "story", 1, 30, 30), ("r", "Reviews", "note", 1, 14, 24), ("b", "Launch day", "reel", 1, 12, 12)])
by = {g.name: c.booking_ids.filtered(lambda b, g=g: b.group_id == g) for g in c.group_ids}
check("every place is filled, one person in one group", [len(by[k].partner_id) for k in ("Main", "Reviewers", "Big name")] == [3, 3, 1] and len(c.booking_ids.partner_id) == 7, {k: len(v.partner_id) for k, v in by.items()})
check("one booking for each stage they do", len(by["Main"]) == 9 and len(by["Reviewers"]) == 3 and len(c.booking_ids) == 13, len(c.booking_ids))
check("someone who can't do every stage isn't in the group", only not in by["Main"].partner_id)
check("a big name is big and a small one small", by["Big name"].partner_id == big and all(b.account_id.followers < 20_000 for b in by["Reviewers"]))
teaser = by["Main"].filtered(lambda b: b.stage_id.name == "Teaser")
check("without a price for a Story it's a share of the other one", set(teaser.mapped("proposed_rate")) == {2 * 270}, teaser.mapped("proposed_rate"))
check("the price is the sum of the parts, and inside the budget", sum(c.booking_ids.mapped("client_price")) == c.total_client <= c.budget)
check("Stories add nothing to the expected views", c.est_views == sum(b.median_views for b in c.booking_ids if b.stage_id.make != "story"), c.est_views)
check("letters go by person, not by stage", len({c._brand_letter(b) for b in c.booking_ids}) == 7)
check("the campaign runs from its first stage to its last", (c.start_date, c.end_date) == (today + timedelta(days=6), today + timedelta(days=30)), (c.start_date, c.end_date))
people, state = c.booking_ids.partner_id, c._calendar()
for s in state["stages"]:
    if s["name"] == "Reviews":
        s.update(to=str(today + timedelta(days=26)))
c._calendar_save(c._calendar_read(state)[0])
check("moving a stage keeps everybody", c.booking_ids.partner_id == people and c.stage_ids.filtered(lambda s: s.name == "Reviews").end_date == today + timedelta(days=26))
state = c._calendar()
for s in state["stages"]:
    if s["name"] == "Last call":
        s.update(qty=2)
c._calendar_save(c._calendar_read(state)[0])
check("other work means other people are looked for, in that group only", not c.booking_ids.filtered(lambda b: b.group_id.name == "Main") and len(c.booking_ids.partner_id) == 4)
c._build_plan()
check("and the places fill again", len(c.booking_ids.partner_id) == 7)
little = draw(1500, rows=[("m", "Main", 6, "any")], stages=[("m", "Launch", "tiktok", 1, 6, 9)])
check("too little money fills what it can", len(little.booking_ids) == 1 and little.total_client <= 1500, little.total_client)
alone = draw(9000, rows=[("m", "Creators", 0, "any")], stages=[("m", "Post", "any", 1, 6, 12)])
check("one group without a number takes as many as the budget buys", len(alone.booking_ids) >= 5 and alone.total_client > 7000, (len(alone.booking_ids), alone.total_client))

print("One offer for all of it")
c = draw(rows=[("m", "Main", 3, "mid")], stages=[("m", "Teaser", "story", 2, 6, 8), ("m", "Launch", "tiktok", 1, 16, 20, {"draft": True, "words": "First use on camera."}), ("m", "Last call", "story", 1, 30, 30)])
MAILS.clear()
first = pay(c)
offers = c.booking_ids.filtered(lambda b: b.state == "offered")
check("paying once sends three offers for nine stages", len(offers) == 9 and mails("kol_offer") == 3, len(offers))
check("the places that were paid for are remembered", c.stage_ids.mapped("places") == [3, 3, 3] and all(c.stage_ids.mapped("sold")))
a, b, d = offers.partner_id
mine = {p: c.booking_ids.filtered(lambda x, p=p: x.partner_id == p)._by_date() for p in (a, b, d)}
mine[a][1].action_kol_accept()
check("one yes covers every stage", mine[a].mapped("state") == ["approved"] * 3 and mine[a][1].fee_locked)
refused("the same offer can't be answered twice", mine[a][0].action_kol_accept)
mine[d][0].action_kol_decline("Busy")
new = c.booking_ids.filtered(lambda x: x.state == "offered" and x.partner_id not in (a, b, d))
check("a no goes to one other person, for all three stages", mine[d].mapped("state") == ["declined"] * 3 and len(new.partner_id) == 1 and len(new) == 3, new.mapped("partner_id.name"))
check("nothing is lost on the way", level(c), (c.amount_paid, c.amount_refunded))
e = new.partner_id
mine[e] = new._by_date()
mine[b][0].action_kol_accept()
mine[e][2].action_kol_accept()
check("the creator sees when each part is paid", mine[a][0].payment_due_date == today + timedelta(days=8 + 1 + 3 + 30), mine[a][0].payment_due_date)

print("Drafts")
MAILS.clear()
days(c, 8)
check("the campaign starts with its first stage", c.state == "running")
check("they are told when it's time to post, once", mails("kol_open", mine[a][0] | mine[b][0] | mine[e][0]) == 3)
for p in (a, b, e):
    for n in (0, 1):
        post(mine[p][0], day=1, views=2000)
days(c, 1)
check("drafts are asked for three days before they're due", mails("kol_draft_due") == 3, (mine[a][1]._draft_due(), today))
draft_a, draft_b = mine[a][1]._send_draft("https://drive.google.com/file/d/abc", "Caption"), mine[b][1]._send_draft("drive.google.com/xyz")
refused("a draft needs something in it", mine[e][1]._send_draft)
check("the brand has three days", draft_a.answer_by == today + timedelta(days=3) and draft_b.link == "https://drive.google.com/xyz")
MAILS.clear()
Booking._daytime()
check("and hears about both in one email", len([m for m in MAILS if m[0] == "brand_note" and "2 drafts" in m[3]]) == 1, MAILS)
refused("asking for a change means saying which", draft_a._answer, False, "")
draft_a._answer(False, "Show the box first, please.")
refused("one round of changes, not two", draft_a._answer, False, "And another thing")
check("after a change was asked they can post", mine[a][1]._may_post() and mine[a][1]._draft_now() == "change")
again = mine[a][1]._send_draft("https://drive.google.com/file/d/new")
check("the changed one is shown, not judged again", again.state == "shown" and mine[a][1]._draft_now() == "ok")
days(c, 4)
check("silence is a yes", draft_b.state == "silent" and mine[b][1]._may_post(), draft_b.state)

print("Results, a set number of days after each post")
check("results of the Stories were asked the next day", all(p.asked_on for p in mine[a][0].post_ids) and mine[a][0].state == "insights_due", mine[a][0].mapped("state"))
check("nobody is asked for a stage that isn't up", mine[a][2].state == "approved")
MAILS.clear()
results(mine[a][0])
check("the first stage is ready to pay while the campaign runs", mine[a][0].state == "billed" and mine[a][0].results_on == today and mine[a][0].payment_due_date == today + timedelta(days=30) and c.state == "running",
      (mine[a][0].state, mine[a][0].payment_due_date))
check("the bill is for that stage alone", mine[a][0].bill_id.amount_total == mine[a][0].agreed_fee and "Teaser" in mine[a][0].bill_id.invoice_line_ids.name)
results(mine[b][0])
results(mine[e][0])
check("the brand hears when a stage is complete", [m[3] for m in MAILS if m[0] == "brand_note"] == ["Teaser: the results are in"], MAILS)
mine[a][0].with_user(env.ref("base.user_admin")).sudo().action_mark_paid()
check("paying someone early doesn't close the campaign", mine[a][0].state == "paid" and c.state == "running")
mine[a][1]._add_post(f"https://www.tiktok.com/video/{time.time_ns()}")
early = mine[e][1]._add_post(f"https://www.tiktok.com/video/{time.time_ns()}")
check("a post the brand never saw as a draft waits for a look", "draft" in (early.odd or "") and not mine[a][1].post_ids.early, (early.odd, mine[a][1].post_ids.odd))
refused("one post is one post", mine[a][1]._add_post, f"https://www.tiktok.com/video/{time.time_ns()}")
early.odd_ok = True
MAILS.clear()
days(c, 6)
check("not a day too early", not mine[a][1].post_ids.asked_on and mine[a][1].state == "posted")
days(c, 1)
check("seven days after the post", mine[a][1].post_ids.asked_on == today and mine[a][1].state == "insights_due", (mine[a][1].post_ids.ask_on, mine[a][1].state))
asked = mails("insight_request", mine[a][1])
days(c, 6)
check("a reminder on the last day and one after it, then a person", asked == 1 and mine[a][1].post_ids.asked_again == 2, (asked, mine[a][1].post_ids.asked_again))

print("Not posting")
check("nobody posted a second stage: closed, and that money goes back", mine[b][1].state == "declined" and mine[b][1].ended_how == "missed" and level(c), (mine[b][1].state, c.amount_paid, c.amount_refunded))
check("the stage after it still stands", mine[b][2].state == "approved")
check("missing a stage is remembered", b.kol_missed == 1)
c2 = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Teaser", "story", 3, 5, 7), ("m", "Launch", "tiktok", 1, 20, 22)])
pay(c2)
for offer in c2.booking_ids._packs():
    offer.action_kol_accept()
days(c2, 6)
x, y = c2.booking_ids.partner_id
some = {p: c2.booking_ids.filtered(lambda z, p=p: z.partner_id == p)._by_date() for p in (x, y)}
fee, price = some[x][0].agreed_fee, some[x][0].client_price
post(some[x][0])
for n in range(3):
    post(some[y][0])
days(c2, 6)
check("one of three Stories pays a third, and the rest goes back", abs(some[x][0].agreed_fee - fee / 3) < 0.01 and abs(some[x][0].client_price - price / 3) < 0.01 and level(c2) and c2.amount_refunded > 0,
      (some[x][0].agreed_fee, fee, c2.amount_refunded))
some[y][1]._withdraw("Moving house")
check("handing back keeps what was done and gives the rest to someone else", some[y][0].state != "declined" and some[y][1].state == "declined" and level(c2)
      and len(c2.booking_ids.filtered(lambda z: z.stage_id.name == "Launch" and z.state == "offered")) == 1, c2.booking_ids.mapped("state"))

print("Changing it after paying")
c3 = draw(rows=[("m", "Main", 2, "mid"), ("r", "Reviewers", 2, "small")], stages=[("m", "Teaser", "story", 1, 5, 6), ("m", "Launch", "tiktok", 1, 20, 22), ("r", "Reviews", "note", 1, 22, 30)])
one = pay(c3)
launch, reviews, start = c3.stage_ids.filtered(lambda s: s.name == "Launch"), c3.stage_ids.filtered(lambda s: s.name == "Reviews"), today + timedelta(days=20)
for offer in c3.booking_ids._packs():
    offer.action_kol_accept()
check("a week either way", launch._move_window() == (start - timedelta(days=7), start + timedelta(days=7)), launch._move_window())
refused("not two weeks", launch._ask_move, start + timedelta(days=14))
MAILS.clear()
launch._ask_move(start + timedelta(days=4))
asked = launch.booking_ids
check("everyone who said yes is asked, and nothing moves yet", asked.mapped("move_ok") == ["ask", "ask"] and launch.start_date == start and mails("kol_move") == 2)
asked[0]._answer_move(True)
check("one yes isn't enough", launch.start_date == start)
asked[1]._answer_move(True)
check("all of them is", launch.start_date == start + timedelta(days=4) and launch.end_date == start + timedelta(days=6) and mails("kol_moved") == 2 and not launch.move_to, (launch.start_date, launch.move_to))
launch._ask_move(start)
asked[0]._answer_move(False)
check("one no keeps the dates", launch.start_date == start + timedelta(days=4) and not launch.move_to and not any(asked.mapped("move_ok")))
launch._ask_move(start + timedelta(days=5))
launch.move_by = fields.Datetime.now() - timedelta(hours=1)
Booking._daytime()
check("and so does silence", launch.start_date == start + timedelta(days=4) and not launch.move_to)
paid, MAILS[:] = c3.amount_refunded, []
worth = sum(reviews.booking_ids.mapped("client_price"))
reviews._take_out()
check("taking a stage out tells its creators and returns its money", mails("kol_cancelled") == 2 and abs(c3.amount_refunded - paid - worth) < 0.01 and level(c3) and c3.end_date == launch.end_date, (c3.amount_refunded, worth))
(launch | c3.stage_ids.filtered(lambda s: s.name == "Teaser")).booking_ids[:1]
c3.stage_ids.filtered(lambda s: s.name == "Teaser")._take_out()
refused("the last one can't be taken out, the campaign has to be cancelled", launch._take_out)
main = c3.group_ids.filtered(lambda g: g.name == "Main")
extra, out = c3._add_stage({"name": "Follow-up", "make": "reel", "qty": 1, "start_date": today + timedelta(days=35), "end_date": today + timedelta(days=38), "after_days": 7, "send_days": 3}, group=main)
check("a new stage asks the same people, at their price for it", extra.booking_ids.partner_id == main.booking_ids.filtered(lambda z: z.state == "approved").partner_id and set(extra.booking_ids.mapped("proposed_rate")) == {900} and not out)
check("until it's paid it isn't part of the campaign's money", level(c3) and c3.total_client == sum(launch.booking_ids.mapped("client_price")) and extra.booking_ids.mapped("state") == ["shortlisted"] * 2, (c3.total_client, c3.amount_free))
two = pay(c3)
check("paying it sends the offers", extra.sold and extra.booking_ids.mapped("state") == ["offered"] * 2 and c3.amount_paid == PAGES[c3.stripe_session_id]["amount_total"] / 100 + 2 * marked(900) and level(c3), c3.amount_paid)
REFUNDS.clear()
for pack in extra.booking_ids._packs():
    pack.action_kol_accept()
c3._days_pass(0)
extra._take_out()
check("its money goes back to the payment it came from", [r[0] for r in REFUNDS] == [two] and abs(REFUNDS[0][1] - 2 * marked(900)) < 0.01 and level(c3), REFUNDS)
new, _out = c3._add_stage({"name": "Second wave", "make": "tiktok", "qty": 1, "start_date": today + timedelta(days=30), "end_date": today + timedelta(days=33), "after_days": 7, "send_days": 3},
                          newcomers={"group": {"name": "Fresh faces", "wanted": 2, "size": "any"}, "budget": 4000})
check("or new people for it", len(new.booking_ids.partner_id) == 2 and not new.booking_ids.partner_id & main.booking_ids.partner_id)
page = PAGES[c3._extra_checkout("http://x").rsplit("/", 1)[-1]]
new._drop_extra()
check("dropping it closes the payment page", page["status"] == "expired" and not new.exists() and not c3.group_ids.filtered(lambda g: g.name == "Fresh faces"))
late, _out = c3._add_stage({"name": "Too late", "make": "tiktok", "qty": 1, "start_date": today + timedelta(days=30), "end_date": today + timedelta(days=33), "after_days": 7, "send_days": 3}, group=main)
page = PAGES[c3._extra_checkout("http://x").rsplit("/", 1)[-1]]
late.booking_ids.unlink()
page.update(status="complete", payment_status="paid", payment_intent=f"pi_gone_{stamp}")
REFUNDS.clear()
c3._brand_confirm_payment(page["id"])
check("a payment for something that's gone comes straight back", REFUNDS and REFUNDS[0][0] == f"pi_gone_{stamp}" and level(c3), REFUNDS)

more = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Teaser", "story", 1, 5, 6), ("m", "Launch", "tiktok", 1, 12, 15)])
pay(more)
stays, leaves = more.booking_ids._packs()
stays.action_kol_accept()
added, _out = more._add_stage({"name": "Follow-up", "make": "reel", "qty": 1, "start_date": today + timedelta(days=20), "end_date": today + timedelta(days=24), "after_days": 7, "send_days": 3}, group=more.group_ids)
gone, was = leaves.partner_id, len(added.booking_ids)
leaves.action_kol_decline("Travelling")
came = more.booking_ids.filtered(lambda z: z.state == "offered").partner_id
check("whoever says no isn't asked for the added stage either, and whoever takes the place is", was == 2 and len(came) == 1 and added.booking_ids.partner_id == stays.partner_id | came and gone not in added.booking_ids.partner_id, (was, came, added.booking_ids.partner_id))
pay(more)
check("and has it all in one offer", len(more.booking_ids.filtered(lambda z: z.partner_id == came and z.state == "offered")) == 3 and level(more), more.booking_ids.mapped(lambda z: (z.partner_id.name, z.stage_id.name, z.state)))

print("To the end")
late._drop_extra()
for step in range(60):
    days(c, 1)
    for z in c.booking_ids.filtered(lambda z: z.state == "approved" and z._from() <= today and z._may_post()):
        for n in range(z._missing()):
            post(z)
    for z in c.booking_ids:
        results(z)
    if c.state in ("reporting", "done"):
        break
check("the report goes out by itself once every stage is in", c.state == "reporting" and c.total_views > 0, (c.state, c.booking_ids.mapped(lambda z: (z.stage_id.name, z.state))))
c.booking_ids.filtered(lambda z: z.state == "billed").with_user(env.ref("base.user_admin")).sudo().action_mark_paid()
check("and closes when everyone is paid", c.state == "done" and level(c), c.state)

print("A company's own creators")
Link = env["kol.brand.creator"].sudo()
links = Link
for i, who in enumerate((both[0], both[1], small[0])):
    links |= Link.create({"brand_id": brand.id, "partner_id": who.id, "name": who.name, "fee": 400, "state": "joined" if i else "listed", "account_ids": [(6, 0, who.kol_account_ids.ids)]})
own = Campaign._own_start(brand, person, {"name": "Raya box", "product_name": "Raya box", "brief": "Open the box on camera, please.", "start_date": today, "end_date": today + timedelta(days=6)}, links, {links[1].id: 550}, after=5)
check("everyone posts once: it starts at once, at the fees that were typed", own.state == "running" and sorted(own.booking_ids.mapped("proposed_rate")) == [400, 400, 550] and own.stage_ids.after_days == 5, own.booking_ids.mapped("proposed_rate"))
check("who joined has the offer, who didn't waits", sorted(own.booking_ids.mapped("state")) == ["offered", "offered", "proposed"], own.booking_ids.mapped("state"))
check("no InstaKOL money in it", own.amount_paid == 0 and own.margin == 0)
staged = Campaign._own_start(brand, person, {"name": "Raya plan", "product_name": "Raya plan", "brief": "Open the box on camera, please.", "start_date": today + timedelta(days=5), "end_date": today + timedelta(days=30)}, links, {}, shape="same")
check("with a calendar nothing goes out yet", staged.state == "draft" and staged.designing and set(staged.booking_ids.mapped("state")) == {"proposed"} and len(staged.booking_ids) == 12, (staged.state, len(staged.booking_ids)))
staged._own_go()
check("until it's sent", staged.state == "approved" and len(staged.booking_ids.filtered(lambda z: z.state == "offered").partner_id) == 2)
mixed = draw(rows=[("m", "Main", 2, "mid"), ("o", "Our own", 0, "any", {"own": True, "who": links[2:].ids})], stages=[("m", "Launch", "tiktok", 1, 6, 9), ("o", "Reviews", "note", 1, 8, 20)])
check("a bought campaign can have its own people on it, outside the price", len(mixed.booking_ids) == 3 and mixed.total_client == 2 * marked(1000) and mixed.booking_ids.filtered("is_own").state == "proposed", (mixed.total_client, mixed.booking_ids.mapped("state")))
pay(mixed)
check("they get their offer with the others", set(mixed.booking_ids.mapped("state")) == {"offered"} and level(mixed))
theirs = mixed.booking_ids.filtered("is_own")
theirs.action_kol_accept()
post(theirs)
days(mixed, 15)
theirs.post_ids.odd = False
results(theirs)
check("their results need no bill from us", theirs.state == "insights_ok" and not theirs.bill_id, theirs.state)

print("A creator who asks for one part")
deal = draw(rows=[("m", "Main", 2, "mid"), ("r", "Reviewers", 2, "small")], stages=[("m", "Teaser", "story", 1, 6, 8), ("m", "Launch", "tiktok", 1, 12, 15), ("r", "Reviews", "note", 1, 14, 24)], open_deal=True)
free = (Partner.concat(*both) - deal.booking_ids.partner_id)[:1]
check("they see only the part they have the accounts for", deal._parts_for(free).mapped("name") == ["Main"] and deal._parts_for(small[0]).mapped("name") == ["Reviewers"])
ask = deal._pitch(free, 1100, "Love it")
booked = deal._pick(ask)._mine()
check("their one price is spread over the stages", sum(booked.mapped("proposed_rate")) == 1100 and len(booked) == 2 and all(booked.mapped("proposed_rate")), booked.mapped("proposed_rate"))
check("and there's a place more for them", deal.group_ids.filtered(lambda g: g.name == "Main").wanted == 3)
state = deal._calendar()
for one in state["stages"]:
    if one["name"] == "Reviews":
        one.update(to=str(today + timedelta(days=22)))
spare = (Partner.concat(*small) - deal.booking_ids.partner_id)[:1]
later = deal._pitch(spare, 350)
deal._calendar_save(deal._calendar_read(state)[0])
check("other dates keep the ask", later.state in ("new", "picked"), later.state)
state = deal._calendar()
for one in state["stages"]:
    if one["name"] == "Reviews":
        one.update(qty=2)
deal._calendar_save(deal._calendar_read(state)[0])
check("other work doesn't: their price was for something else", later.state == "changed" and deal in [d for d, _fit in Campaign._deals_for(spare)], later.state)
again = deal._pitch(spare, 600)
check("and they can ask again", again.state == "new" and not later.exists() and again.price == 600)
state = deal._calendar()
state["rows"], state["stages"] = [r for r in state["rows"] if r["name"] == "Main"], [x for x in state["stages"] if x["name"] in ("Teaser", "Launch")]
deal._calendar_save(deal._calendar_read(state)[0])
check("taking out their whole group does the same", again.state == "changed" and deal.group_ids.mapped("name") == ["Main"], again.state)

star = creator("Star", 500_000, tiktok=(300_000, 5000), instagram=(90_000, 2500))
shaped = Campaign.create({"name": "Shape", "product_name": "Serum", "brief": "A serum for people with dull skin.", "budget": 20_000, "client_id": person.id, "is_self_serve": True, "language_ids": [(6, 0, fit.ids)], "niche_ids": [(6, 0, beauty.ids)],
                     "start_date": today + timedelta(days=12), "end_date": today + timedelta(days=45), "platform_ids": [(6, 0, env["kol.platform"].search([("code", "in", ("tiktok", "instagram"))]).ids)]})
shaped._lay_out("launch", shaped.start_date, shaped.end_date)
shaped._plan_now()
check("a ready-made launch takes a bigger name when there's money for one", star in shaped.booking_ids.partner_id and shaped.total_client > 9_000, (shaped.booking_ids.partner_id.mapped("name"), shaped.total_client))

usual, over = shaped._typical_prices(), []
for shaped.budget in (2_500, 5_000, 9_000, 14_000, 40_000):
    for shape in ("launch", "same", "waves", "day"):
        first = shaped._shape(shape, shaped.start_date, shaped.end_date)
        cost = sum(usual.get(s["make"], usual["any"])[r["size"]][0] * s["qty"] * r["n"] for r in first["rows"] for s in first["stages"] if s["row"] == r["id"])
        least = all((r["n"], r["size"]) == (1, "small") for r in first["rows"])  # nobody costs less than one small creator in each group
        over += [(shaped.budget, shape, cost)] if (cost > shaped.budget and not least) or min(r["n"] for r in first["rows"]) < 1 else []
check("a ready-made calendar costs no more than the budget, with someone in every group", not over, over)

print("Stopping early")
stop = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Teaser", "story", 1, 5, 6), ("m", "Launch", "tiktok", 1, 12, 14), ("m", "Last call", "story", 1, 24, 25)])
pay(stop)
MAILS.clear()
stop._cancel("Out of stock")
check("cancelled before anyone said yes: everything goes back and they are told once", stop.amount_refunded == stop.amount_paid and stop.state == "done" and mails("kol_cancelled") == 2, (stop.amount_refunded, stop.state))
stop = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Teaser", "story", 1, 5, 6), ("m", "Launch", "tiktok", 1, 12, 14), ("m", "Last call", "story", 1, 24, 25)])
pay(stop)
for offer in stop.booking_ids._packs():
    offer.action_kol_accept()
days(stop, 6)
for z in stop.booking_ids.filtered(lambda z: z.stage_id.name == "Teaser"):
    post(z, day=1, views=3000)
stop._cancel("Out of stock")
teasers = stop.booking_ids.filtered(lambda z: z.stage_id.name == "Teaser")
check("cancelled halfway: what is up is paid, the rest goes back", level(stop) and stop.amount_refunded > 0 and set((stop.booking_ids - teasers).mapped("state")) == {"cancelled"} and "cancelled" not in teasers.mapped("state"), (stop.booking_ids.mapped("state"), stop.amount_refunded))
for _i in range(12):
    days(stop, 1)
    for z in teasers:
        results(z)
    if stop.state in ("reporting", "done"):
        break
check("and the report doesn't wait for stages that never came", stop.state == "reporting" and _i < 4, (stop.state, _i))
staged.booking_ids.filtered(lambda z: z.state == "offered")._packs()[0].action_kol_accept()
keen = staged.booking_ids.filtered(lambda z: z.state == "approved").partner_id
days(staged, 6)
first = staged.booking_ids.filtered(lambda z: z.partner_id == keen and z.state == "approved")._by_date()[0]
for _i in range(first.posts_expected):
    post(first, day=1)
refused("someone who posted can't be taken off", staged._own_drop, keen)
other = staged.booking_ids.filtered(lambda z: z.state == "offered").partner_id[:1]
MAILS.clear()
staged._own_drop(other)
check("someone who hasn't can", set(staged.booking_ids.filtered(lambda z: z.partner_id == other).mapped("state")) == {"cancelled"})
staged._own_end()
check("ending it today drops what nobody started and asks for the results now", first.post_ids.mapped("asked_on") == [today] * len(first.post_ids) and staged.end_date == today and all(staged.stage_ids.filtered(lambda x: x.start_date > today).mapped("removed_on"))
      and staged.state in ("insights", "reporting"), (first.post_ids.mapped("asked_on"), staged.end_date, staged.state))
results(first)
days(staged, 5)
check("and it closes with the results of what is up", staged.state in ("reporting", "done"), (staged.state, staged.booking_ids.mapped(lambda z: (z.stage_id.name, z.state))))

print("Receipts")
rows = c3._payments()
check("every payment has its own line, and they add up", len(rows) >= 2 and abs(sum(r["paid"] for r in rows) - c3.amount_paid) < 0.01 and abs(sum(r["back"] for r in rows) - c3.amount_refunded) < 0.01, rows)

print("Through a connected app")
Users = env["res.users"].with_context(no_reset_password=True)
company = Users.create({"login": f"stage{stamp}@example.com", "partner_id": person.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
talent = small[0].user_ids[:1] or Users.create({"login": f"small0.{stamp}@example.com", "partner_id": small[0].id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


def tool(who, what, /, **args):
    answer = env["kol.mcp"].with_user(who)._call(what, args, True)
    said = json.dumps(answer, default=str)
    check(f"{what}: no fee, margin or markup in the answer", who == talent or not any(word in said.lower() for word in ("proposed_rate", "agreed_fee", "margin", "markup")), said[:300])
    return answer


brief = {"product": "Serum", "description": "A serum for people with dull skin, sold in pharmacies all over Malaysia.", "budget": 12000, "platforms": ["tiktok", "instagram"],
         "start_date": str(today + timedelta(days=12)), "end_date": str(today + timedelta(days=45))}
made = tool(company, "make_plan", **brief, shape="launch", results_after_days=5)
check("a launch has its four stages", [x["stage"] for x in made["stages"]] == ["Teaser", "Launch", "Reviews", "Last call"] and made["stages"][1]["results_after_days"] == 5 and made["stages"][0]["results_after_days"] == 4, made["stages"])
check("creators in it have letters", all(x["creator"].startswith("Creator ") for x in made["creators"]), [x["creator"] for x in made["creators"]])
made = tool(company, "make_plan", **brief, groups=[{"name": "Faces", "creators": 2, "size": "mid"}, {"name": "Crowd", "creators": 4}],
            stages=[{"group": "faces", "name": "Tease", "make": "story", "posts": 2, "from": str(today + timedelta(days=12)), "to": str(today + timedelta(days=13))},
                    {"group": "Crowd", "name": "Wave", "make": "tiktok", "from": str(today + timedelta(days=13)), "to": str(today + timedelta(days=20)), "results_after_days": 10, "say": "Your first morning with it."}])
check("or the calendar it draws itself", [(x["stage"], x["group"], x["results_after_days"]) for x in made["stages"]] == [("Tease", "Faces", 1), ("Wave", "Crowd", 10)], made["stages"])
refused("not one that starts too early", lambda: env["kol.mcp"].with_user(company)._call("make_plan", {**brief, "stages": [{"name": "Now", "make": "tiktok", "from": str(today + timedelta(days=1)), "to": str(today + timedelta(days=2))}]}, True))
made = tool(company, "start_own_campaign", name="Raya hampers", brief="Open the hamper on camera, please.", start_date=str(today + timedelta(days=5)), end_date=str(today + timedelta(days=30)), creator_ids=links.ids, shape="waves")
check("their own campaign with stages waits to be sent", made["status"] == "ready to send" and "Nothing is sent yet" in made["next"] and {x["status"] for x in made["creators"]} == {"waiting to join"}, (made["status"], made["creators"][:1]))
got = tool(company, "get_campaign", campaign_id=c.id)
check("a running one says how far every stage is", all("posted" in x and "results_in" in x for x in got["stages"]) and got["report"], got["stages"])
refused("not someone else's", lambda: env["kol.mcp"].with_user(company)._call("get_campaign", {"campaign_id": Campaign.search([("client_id.commercial_partner_id", "!=", brand.id)], limit=1).id}, True))
jobs = tool(talent, "my_offers")["jobs"]
check("a creator sees every stage as its own job, and no client price", jobs and all("price" not in key for job in jobs for key in job), jobs[:1])
env["kol.mcp.grant"].sudo().search([("user_id", "in", (company | talent).ids)]).unlink()
(company | talent).write({"active": False})

type(env["mail.template"]).send_mail = send_mail
for key, value in before.items():
    params.set_param(f"ittify_kol.{key}", value or "")
env.cr.commit()
server.shutdown()
print("All good" if not bad else f"{len(bad)} went wrong: {bad}")
