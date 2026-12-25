"""What the tests that run in an Odoo shell share: a stand-in for Stripe, creators and campaigns to play with, days that pass, and the emails that went out.

    exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())

Days pass by moving every date of the campaign back (models/practice.py: _days_pass). Never on the live database.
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
            page = PAGES.get(self.path.split("/")[-2])
            if not page:
                return self.say(404, {"error": {"message": "No such checkout.session"}})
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
before = {k: params.get_param(f"ittify_kol.{k}") for k in ("stripe_api_base", "stripe_secret_key", "identity_when")}
params.set_param("ittify_kol.stripe_api_base", f"http://127.0.0.1:{server.server_port}")
params.set_param("ittify_kol.stripe_secret_key", "sk_test_stage")
params.set_param("ittify_kol.identity_when", "off")  # scripts/identity_test.py is about that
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
mail_on, last_mail = type(env["res.users"])._kol_mail_on, env["mail.mail"].sudo().search([], order="id desc", limit=1).id or 0
type(env["res.users"])._kol_mail_on = lambda self: True  # as if email were connected. What was written is thrown away in done()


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


def done():
    """Everything as it was, and what went wrong."""
    type(env["mail.template"]).send_mail, type(env["res.users"])._kol_mail_on = send_mail, mail_on
    env["mail.mail"].sudo().search([("id", ">", last_mail), ("state", "=", "outgoing")]).write({"state": "cancel"})
    for key, value in before.items():
        params.set_param(f"ittify_kol.{key}", value or "")
    fit.unlink()  # or the sign-up page would offer it
    env.cr.commit()
    server.shutdown()
    print("All good" if not bad else f"{len(bad)} went wrong: {bad}")
