"""Who a plan picks, and at what price. Run it in an Odoo shell on a TEST database. It leaves nothing behind:

    odoo shell -d test --no-http < scripts/pick_test.py
"""
import time
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields

env = api.Environment(env.cr, SUPERUSER_ID, {"tracking_disable": True, "kol_no_ai": True})  # noqa: F821 - given by the shell
Campaign, Partner, today, stamp, bad = env["kol.campaign"], env["res.partner"], fields.Date.today(), str(int(time.time())), []
only = env["kol.language"].create({"name": f"Pick test {stamp}"})  # keeps this test's people to themselves
niches = {n.name: n for n in env["kol.niche"].search([])}
brand = Partner.create({"name": f"Pick test {stamp}", "is_company": True, "is_brand": True, "email": f"pick{stamp}@example.com"})
person = Partner.create({"name": "Farah", "parent_id": brand.id, "email": f"pick{stamp}@example.com"})
marked = env["kol.booking"]._with_markup


def check(what, right, seen=""):
    print(f"  {'ok ' if right else 'BAD'} {what}" + ("" if right else f": {seen}"))
    if not right:
        bad.append(what)


def creator(name, niche, **accounts):
    """accounts: platform=(usual views, what they make, price)"""
    who = Partner.create({"name": f"{name} {stamp}", "is_kol": True, "kol_stage": "roster", "email": f"{name.lower()}.{stamp}@example.com",
                          "kol_language_ids": [(6, 0, only.ids)], "kol_niche_ids": [(6, 0, niches[niche].ids)]})
    for platform, (views, makes, price) in accounts.items():
        env["kol.account"].create({"partner_id": who.id, "platform": platform, "handle": f"{name}_{platform}_{stamp}".lower(), "followers": 50_000, "median_views": views, "engagement_rate": 4.0})
        env["kol.rate"].create({"partner_id": who.id, "platform": platform, "content_format": makes, "price": price})
    return who


def plan(budget, **values):
    campaign = Campaign.create({
        "name": "Pick test", "product_name": "Serum", "brief": "A serum for people with dull skin, sold in pharmacies.", "budget": budget, "client_id": person.id, "is_self_serve": True,
        "start_date": today + timedelta(days=6), "end_date": today + timedelta(days=12), "language_ids": [(6, 0, only.ids)], "niche_ids": [(6, 0, niches["Beauty"].ids)],
        "platform_ids": [(6, 0, env["kol.platform"].search([]).ids)], **values})
    campaign._build_plan()
    return campaign


video = creator("Video", "Beauty", tiktok=(20_000, "Video", 1000))
eater = creator("Eater", "Food", tiktok=(30_000, "Video", 1000))
story = creator("Story", "Beauty", instagram=(90_000, "Story", 100))
notes = creator("Notes", "Beauty", xhs=(0, "Note", 500))
double = creator("Double", "Beauty", tiktok=(15_000, "Reel", 900), instagram=(15_000, "Reel", 300))

c = plan(8000)
who = c.booking_ids.partner_id
check("someone with only a Story price isn't planned", story not in who)
check("XiaoHongShu can be picked, though it shows no views", notes in who, who.mapped("name"))
check("one place each, on the account that brings more for the money", len(c.booking_ids) == len(who) and c.booking_ids.filtered(lambda b: b.partner_id == double).account_id.platform == "instagram")
check("each platform's own words", {b.account_id.platform: b.deliverables for b in c.booking_ids} == {"tiktok": "1 video", "instagram": "1 Reel", "xhs": "1 note"}, c.booking_ids.mapped("deliverables"))
c = plan(marked(1000), platform_ids=[(6, 0, env["kol.platform"].search([("code", "=", "tiktok")]).ids)])
check("the right topic comes before somewhat more views", c.booking_ids.partner_id == video, c.booking_ids.partner_id.mapped("name"))

eater.kol_account_ids.median_views = 60_000
c = plan(marked(700), open_deal=True)
pitch = env["kol.pitch"].create({"campaign_id": c.id, "partner_id": eater.id, "account_id": eater.kol_account_ids.id, "price": 600})
c._build_plan(keep=c.booking_ids.browse())
hit = c.booking_ids.filtered(lambda b: b.partner_id == eater)
check("someone who asks for less than usual is planned at that price", hit.proposed_rate == 600 and pitch.state == "picked", (c.booking_ids.mapped("proposed_rate"), pitch.state))

c = plan(5000, niche_ids=[(5, 0, 0)])
c._plan_now()
check("without Claude, a serum is beauty", c.niche_ids == niches["Beauty"] and c.niches_by == "words", c.niche_ids.mapped("name"))
c = plan(8000, objective="engagement")
check("a plan for people talking builds too", len(c.booking_ids) > 1)

# The numbers of people who were added before there was a key
params, account = env["ir.config_parameter"].sudo(), video.kol_account_ids
keep = params.get_param("ittify_kol.tikhub_api_key")
params.set_param("ittify_kol.tikhub_api_key", False)
account._track()
check("without a key it says so", "is not connected yet" in (account.last_error or "") or bool(__import__("os").environ.get("TIKHUB_API_KEY")), account.last_error)
check("and isn't tried every hour", account not in account._due_for_tracking(5000))
params.set_param("ittify_kol.tikhub_api_key", "test")
check("the hour after the key is added, they're first in line", account in account._due_for_tracking(5000))
params.set_param("ittify_kol.tikhub_api_key", keep or False)
env.cr.rollback()
print("All good" if not bad else f"{len(bad)} went wrong: {bad}")
