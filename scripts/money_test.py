"""Every way money moves on a campaign bought online, checked against a stand-in for Stripe. Run it in an Odoo shell on a TEST database:

    odoo shell -d test --no-http < scripts/money_test.py

Stop the server on that database first, or its job runner answers for the test. It makes its own brand and creators, starts a small
Stripe look-alike, and says "All good" at the end. Lines about "could not serialize access" are expected: four people press at once.
"""
import http.server
import itertools
import json
import threading
import time
import urllib.parse
from datetime import timedelta

import odoo
from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import UserError
from odoo.service.model import retrying

PAGES, REFUNDS, KEYS, COUNT, LOCK, MOOD = {}, [], {}, itertools.count(1), threading.Lock(), {"refund": "ok"}


class Stripe(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def say(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def no(self, why, code=400):
        self.say(code, {"error": {"message": why}})

    def do_POST(self):
        form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()).items()}
        if self.path == "/v1/checkout/sessions":
            name = f"cs_test_{time.time_ns()}{next(COUNT)}"
            PAGES[name] = {"id": name, "url": f"http://pay/{name}", "status": "open", "payment_status": "unpaid", "payment_intent": None,
                           "amount_total": int(form["line_items[0][price_data][unit_amount]"]), "metadata": {"campaign_id": form["metadata[campaign_id]"]}}
            return self.say(200, PAGES[name])
        if self.path.endswith("/expire"):
            page = PAGES.get(self.path.split("/")[-2])
            if not page:
                return self.no("No such checkout.session", 404)
            if page["status"] != "open":
                return self.no(f"Only open sessions can be expired, this one is {page['status']}")
            page["status"] = "expired"
            return self.say(200, page)
        if self.path == "/v1/refunds":
            key, made = self.headers.get("Idempotency-Key") or "", None
            with LOCK:
                if MOOD["refund"] == "no":
                    return self.no("Insufficient funds", 402)
                if key not in KEYS:
                    KEYS[key] = {"id": f"re_{time.time_ns()}", "amount": int(form["amount"])}
                    REFUNDS.append((form["payment_intent"], int(form["amount"]) / 100, key))
                made = KEYS[key]
                if MOOD["refund"] == "lost":  # Stripe did it, but the answer never arrived
                    MOOD["refund"] = "ok"
                    return self.connection.close()
            return self.say(200, made)
        return self.no("no such thing", 404)

    def do_GET(self):
        page = PAGES.get(self.path.rsplit("/", 1)[-1])
        return self.say(200, page) if page else self.no("No such session", 404)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stripe)
threading.Thread(target=server.serve_forever, daemon=True).start()
env = api.Environment(env.cr, SUPERUSER_ID, {"tracking_disable": True, "kol_no_ai": True})  # noqa: F821 - given by the shell
params = env["ir.config_parameter"]
before = {k: params.get_param(f"ittify_kol.{k}") for k in ("stripe_api_base", "stripe_secret_key")}
params.set_param("ittify_kol.stripe_api_base", f"http://127.0.0.1:{server.server_port}")
params.set_param("ittify_kol.stripe_secret_key", "sk_test_money")
env.cr.commit()
bad, stamp, today = [], str(int(time.time())), fields.Date.today()
Campaign, Booking, Refund, Partner = env["kol.campaign"], env["kol.booking"], env["kol.refund"], env["res.partner"]
fit = env["kol.language"].create({"name": f"Money test {stamp}"})  # keeps this test's people to themselves
brand = Partner.create({"name": f"Money test {stamp}", "is_company": True, "is_brand": True, "email": f"money{stamp}@example.com"})
person = Partner.create({"name": "Farah", "parent_id": brand.id, "email": f"money{stamp}@example.com"})
people = Partner
for i in range(6):
    creator = Partner.create({"name": f"Creator {i} {stamp}", "is_kol": True, "kol_stage": "roster", "email": f"m{i}.{stamp}@example.com", "kol_language_ids": [(6, 0, fit.ids)]})
    env["kol.account"].create({"partner_id": creator.id, "platform": "tiktok", "handle": f"money{i}_{stamp}", "followers": 50_000, "median_views": 20_000 - i * 1000})
    env["kol.rate"].create({"partner_id": creator.id, "platform": "tiktok", "content_format": "Video", "price": 1000})
    people |= creator
each = Booking._with_markup(1000)


def check(what, right, seen=""):
    print(f"  {'ok ' if right else 'BAD'} {what}" + ("" if right else f": {seen}"))
    if not right:
        bad.append(what)


def plan(count, **values):
    campaign = Campaign.create({
        "name": f"Money {next(COUNT)}", "product_name": "Serum", "brief": "A serum for people with dull skin, sold in pharmacies.", "budget": each * count,
        "start_date": today + timedelta(days=5), "end_date": today + timedelta(days=12), "client_id": person.id, "is_self_serve": True, "language_ids": [(6, 0, fit.ids)], **values})
    campaign._build_plan()
    env.cr.commit()
    return campaign


def open_page(campaign):
    name = campaign._brand_checkout("http://test").rsplit("/", 1)[-1]
    env.cr.commit()
    return name


def pay(name):
    PAGES[name].update(status="complete", payment_status="paid", payment_intent=f"pi_{name}")


def paid(count, **values):
    campaign = plan(count, **values)
    name = open_page(campaign)
    pay(name)
    campaign._brand_confirm_payment(name)
    env.cr.commit()
    return campaign


def send():
    """What the job queue does with refunds."""
    for refund in Refund.search([("state", "!=", "sent")]):
        refund._send()
    env.cr.commit()


def sent(campaign):
    intents = {campaign.stripe_payment_intent, *campaign.refund_ids.mapped("intent")}
    return round(sum(amount for intent, amount, _key in REFUNDS if intent in intents), 2)


def together(records, step):
    """Several people press the button at the same moment, each in their own transaction, retried the way the web server does it."""
    env.cr.commit()
    gate = threading.Barrier(len(records))

    def one(record_id):
        with odoo.modules.registry.Registry(env.cr.dbname).cursor() as cr:
            mine, first = api.Environment(cr, SUPERUSER_ID, {"kol_no_ai": True}), [True]

            def work():
                record = mine[records._name].browse(record_id)
                record.read(["state"])
                if first.pop() if first else False:
                    gate.wait()
                step(record)
            retrying(work, mine)
    threads = [threading.Thread(target=one, args=(i,)) for i in records.ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    env.cr.commit()
    env.invalidate_all()


try:
    print("Paying")
    c = plan(2)
    check("the plan fits the budget", len(c.booking_ids) == 2 and c.total_client == each * 2, c.total_client)
    page = open_page(c)
    check("asking again gives the same page", open_page(c) == page)
    c.budget = each * 5
    c._build_plan()
    env.cr.commit()
    check("a changed plan closes the open page", PAGES[page]["status"] == "expired" and c.payment_state == "unpaid", c.payment_state)
    page = open_page(c)
    check("the new page is for the new total", PAGES[page]["amount_total"] == each * 5 * 100, PAGES[page]["amount_total"])
    gone, _forgotten = page, PAGES.pop(page)
    page = open_page(c)
    check("a page Stripe doesn't know, from the test key for one, is replaced at once", page != gone and PAGES[page]["status"] == "open" and c.payment_state == "pending", c.payment_state)
    check("an unpaid page confirms nothing", not c._brand_confirm_payment(page) and c.state == "draft")
    other = plan(1)
    small = open_page(other)
    pay(small)
    check("another campaign's payment can't be used", not c._brand_confirm_payment(small) and c.state == "draft")
    check("nor a made-up address", not c._brand_confirm_payment("cs_x/../refunds") and not c._brand_confirm_payment("../balance"))
    pay(page)
    try:
        c.booking_ids[:1].unlink()
        check("a paid plan can't change", False)
    except UserError:
        check("a paid plan can't change, and the payment counts at once", c.state == "approved" and len(c.booking_ids.filtered(lambda b: b.state == "offered")) == 5, c.state)
    env.cr.commit()

    c = plan(2)
    page = open_page(c)
    env.cr.execute("UPDATE kol_booking SET client_price = client_price * 3 WHERE campaign_id = %s", (c.id,))
    env.invalidate_all()
    pay(page)
    c._brand_confirm_payment(page)
    env.cr.commit()
    check("only what the money covers gets an offer", c.amount_committed <= c.amount_paid - c.amount_refunded + 0.01, (c.amount_committed, c.amount_paid))

    c = plan(1)
    old = open_page(c)
    env.cr.execute("UPDATE kol_campaign SET stripe_session_id = NULL, payment_state = 'unpaid' WHERE id = %s", (c.id,))
    env.invalidate_all()
    new = open_page(c)
    pay(old), pay(new)
    c._brand_confirm_payment(new), c._brand_confirm_payment(old), c._brand_confirm_payment(old), c._brand_confirm_payment()
    env.cr.commit()
    send(), send()
    check("paying twice returns the second payment once", [r[1] for r in REFUNDS if r[0] == f"pi_{old}"] == [each] and not [r for r in REFUNDS if r[0] == f"pi_{new}"], REFUNDS)
    check("and the campaign still counts one", c.amount_paid == each and c.amount_refunded == 0, (c.amount_paid, c.amount_refunded))

    c = plan(1)
    page = open_page(c)
    pay(page)
    env.cr.execute("UPDATE kol_campaign SET write_date = now() - interval '1 hour' WHERE id = %s", (c.id,))
    Campaign._cron_money()
    check("a payment nobody told us about is found within the hour", c.payment_state == "paid", c.payment_state)

    print("Saying no")
    c = paid(6)
    offers = c.booking_ids.filtered(lambda b: b.state == "offered")
    together(offers[:4], lambda b: b.action_kol_decline("busy"))
    send()
    check("four creators say no at once: their money waits for the other two", sent(c) == 0 == c.amount_refunded and c.amount_free == each * 4, (sent(c), c.amount_refunded, c.amount_free))
    offers[4].action_kol_accept()
    check("also while the last one hasn't answered", not c.refund_ids)
    offers[5].action_kol_decline("fee")
    env.cr.commit()
    MOOD["refund"] = "lost"
    send(), send()
    check("then it goes back once, and an answer that gets lost doesn't refund twice", sent(c) == each * 5 == c.amount_refunded and len(c.refund_ids) == 1, (sent(c), len(c.refund_ids)))
    c = paid(6)  # everybody there is, so nobody can take over
    offers = c.booking_ids.filtered(lambda b: b.state == "offered")
    offers[0].action_kol_decline("no")
    offers[1:].filtered(lambda b: b.state == "offered").action_kol_accept()
    send()
    check("a yes as the last answer sends it back too", sent(c) == each and len(c.refund_ids) == 1, (sent(c), len(c.refund_ids)))
    c = paid(2)
    MOOD["refund"] = "no"
    c.booking_ids[0].action_kol_accept()
    c.booking_ids[1].write({"state": "offered"})
    c.match_cache = {}
    c.booking_ids[1].action_kol_decline("no")
    env.cr.commit()
    send(), send()
    refund = c.refund_ids
    check("a refund Stripe turns down is kept for later", refund.state == "failed" and refund.tries == 2 and sent(c) == 0, (refund.state, refund.tries))
    MOOD["refund"] = "ok"
    send()
    check("and goes out once it can", refund.state == "sent" and sent(c) == each, (refund.state, sent(c)))
    c = paid(2)
    c.booking_ids[0].action_kol_decline("no")
    check("a replacement takes the free share", c.amount_committed == each * 2 and len(c.booking_ids) == 3 and not c.refund_ids, (c.amount_committed, len(c.booking_ids)))
    big = Partner.create({"name": f"Big {stamp}", "is_kol": True, "kol_stage": "roster", "email": f"big.{stamp}@example.com", "kol_language_ids": [(6, 0, fit.ids)]})
    env["kol.account"].create({"partner_id": big.id, "platform": "tiktok", "handle": f"big_{stamp}", "followers": 900_000, "median_views": 400_000})
    env["kol.rate"].create({"partner_id": big.id, "platform": "tiktok", "content_format": "Story", "price": 50})
    env["kol.rate"].create({"partner_id": big.id, "platform": "tiktok", "content_format": "Video", "price": 4000})
    c = paid(4)
    check("the plan takes the bigger name when that brings more, at the price of a full post", c.booking_ids.partner_id == big and c.amount_paid == each * 4, (c.booking_ids.mapped("partner_id.name"), c.amount_paid))
    c.booking_ids.action_kol_decline("no")
    env.cr.commit()
    send()
    check("one creator replaces one, and the rest waits for the answer", len(c.booking_ids) == 2 and c.amount_committed == each and c.amount_free == each * 3 and sent(c) == 0, (len(c.booking_ids), c.amount_committed, sent(c)))
    c.booking_ids[1].action_kol_decline("no")
    check("a replacement who says no is replaced too", len(c.booking_ids) == 3 and c.amount_committed == each, (len(c.booking_ids), c.amount_committed))
    c.booking_ids.filtered(lambda b: b.state == "offered").action_kol_accept()
    env.cr.commit()
    send()
    check("until there is a yes, and the rest goes back once", c.amount_committed == each and sent(c) == each * 3 and len(c.refund_ids) == 1, (c.amount_committed, sent(c), len(c.refund_ids)))
    big.kol_rate_ids.unlink()

    print("Not going to plan")
    c = paid(2)
    c.match_cache = {}
    for b in c.booking_ids:
        b.action_kol_accept()
    c.booking_ids.free_until = False  # the day to look at the brief is over
    c.booking_ids[0]._withdraw("ill")
    env.cr.commit()
    send()
    check("someone who can't do it frees their share", sent(c) == each and c.booking_ids[0].ended_how == "withdrew", sent(c))
    check("a brand can't cancel by itself once someone is booked", not c._brand_may_cancel())
    c = paid(3)
    check("a brand can cancel before anyone says yes", c._brand_may_cancel())
    c._cancel("changed our mind")
    env.cr.commit()
    send()
    check("and gets everything back", sent(c) == each * 3 and c.state == "done" and set(c.booking_ids.mapped("state")) == {"cancelled"}, (sent(c), c.state))
    c = paid(3)
    for b in c.booking_ids:
        b.action_kol_accept()
    c.write({"start_date": today - timedelta(days=9), "end_date": today - timedelta(days=1)})
    Campaign._cron_self_serve()
    env["kol.post"].create({"booking_id": c.booking_ids[0].id, "platform": "tiktok", "url": f"https://www.tiktok.com/@money0_{stamp}/video/7{stamp}000"})
    Campaign._cron_self_serve()
    Campaign._cron_self_serve()
    check("late creators get a few days", c.state == "insights" and len(c.booking_ids.filtered(lambda b: b.state == "insights_due")) == 3, c.booking_ids.mapped("state"))
    c.end_date = today - timedelta(days=4)
    c.booking_ids[1].more_time = today + timedelta(days=2)
    Campaign._cron_self_serve()
    send()
    check("then a post that never came is refunded", c.booking_ids[2].ended_how == "missed" and sent(c) == each, (c.booking_ids.mapped("ended_how"), sent(c)))
    check("unless staff gave more time", c.booking_ids[1].state == "insights_due")
    check("and it counts against them", c.booking_ids[2].partner_id.kol_missed == 1)
    c = paid(3)
    for b in c.booking_ids:
        b.action_kol_accept()
    env["kol.post"].create({"booking_id": c.booking_ids[0].id, "platform": "tiktok", "url": f"https://www.tiktok.com/@money0_{stamp}/video/7{stamp}001"})
    c._cancel("product recall")
    env.cr.commit()
    send()
    check("cancelling later keeps who already posted", sent(c) == each * 2 and c.state == "insights" and c.booking_ids[0].state == "insights_due", (sent(c), c.state))
    left = Campaign.search([("client_id", "=", person.id), ("payment_state", "in", ("paid", "partly_refunded", "refunded"))])
    wrong = [x.name for x in left if abs(x.amount_paid - x.amount_refunded - x.amount_committed) > 0.01 and not (x.state == "approved" and x._still_asking())]
    check("every ringgit is with a creator or back with the brand", not wrong, wrong)
finally:
    server.shutdown()
    env.cr.rollback()
    for key, value in before.items():
        params.set_param(f"ittify_kol.{key}", value or False)
    people.user_ids.write({"active": False})
    people.write({"active": False})
    Campaign.search([("client_id", "=", person.id)]).write({"active": False})
    fit.unlink()
    env.cr.commit()
print(f"{len(bad)} wrong: {', '.join(bad)}" if bad else "All good")
