"""Open jobs: what a creator reads before a yes and after it, asking and being picked, and handing a job back. Run it in an Odoo shell on a TEST database, with no server
running on it:

    odoo shell -d test --no-http < scripts/open_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import words  # noqa: E402

RULES = ("look_hours", "default_markup")
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
params.set_param("ittify_kol.look_hours", "24")
BRIEF = "A serum for people with dull skin, sold in pharmacies. Tag @lumi.my, link shopee.com.my/lumi."
SECRETS = ("Stage test", "Glow Serum", "lumi", "pharmacies")


def login(partner, name):
    return env["res.users"].with_context(no_reset_password=True).create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


def written(template, record, **context):
    """What an email says, subject and text."""
    mail = env.ref(f"ittify_kol.{template}").with_context(**context)
    found = mail._generate_template(record.ids, ("subject", "body_html"))[record.id]
    return f"{found['subject']} {found['body_html']}"


def told(text):
    """Which of the things that have to stay secret are in it."""
    return [s for s in SECRETS if s.lower() in str(text).lower()]


def job(**values):
    return draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Glow Serum launch", "tiktok", 1, 6, 8, {"words": "Say Glow Serum in the first line"})], product_name="Glow Serum 30ml", name="Glow Serum 30ml", brief=BRIEF, **values)


people = [creator(f"Open {i}", tiktok=(20_000, 1000)) for i in range(5)]
users = [login(p, f"open{i}") for i, p in enumerate(people)]

print("Before a yes")
c = job(teaser="A vitamin C serum for dull skin")
pay(c)
offers = c.booking_ids._packs()
first, second = offers[0][0], offers[1][0]
check("the campaign hides who it's for", c._blind() and not first._known())
check("a job goes by what the product is", first._title() == "A vitamin C serum for dull skin" and first._brand() == "A beauty brand", (first._title(), first._brand()))
check("without that line, by its kind", job()._title_for(people[0]) == "A beauty brand")
check("the email names nobody", not told(written("mail_template_kol_offer", first)), told(written("mail_template_kol_offer", first)))
check("WhatsApp neither", not told(first._whatsapp_words("offer")), first._whatsapp_words("offer"))
by_app = env["kol.mcp"].with_user(users[people.index(first.partner_id)])
check("a connected app neither", not told(by_app._creator_my_offers()) and by_app._creator_my_offers()["jobs"][0]["brand"] == "A beauty brand", told(by_app._creator_my_offers()))
check("calling it off names nobody either", not told(written("mail_template_kol_cancelled", first)), told(written("mail_template_kol_cancelled", first)))
check("in Malay and Chinese too", first.with_context(lang="ms_MY")._brand() == "Jenama kecantikan" and first.with_context(lang="zh_CN")._brand() == "美妆品牌", (first.with_context(lang="ms_MY")._brand(), first.with_context(lang="zh_CN")._brand()))

print("After it")
first.action_kol_accept()
check("the yes opens everything", first._known() and first._title() == "Glow Serum 30ml" and first._brand() == brand.name, (first._title(), first._brand()))
check("the other one still knows nothing", not second._known() and second._brand() == "A beauty brand")
check("a day to hand it back", first._still_free() and timedelta(hours=23) < first.free_until - fields.Datetime.now() <= timedelta(hours=24), first.free_until)
paper = first.agreement_ids.filtered(lambda a: a.kind == "yes")
said = " ".join(" ".join(row) for row in paper.rows)
check("the agreement says so, and that it stays between them", "without it counting against them" in said and "stays between the people" in said, said[-500:])
check("the brand's copy says it too, without the fee", "without it counting" in str(paper.shown) and "Fee" not in [r[0] for r in paper.shown])
body = written("mail_template_kol_booked", first)
check("the email after a yes names the brand and the last moment", brand.name in body and "hand it back by" in body)
mails()
first._withdraw("I work with another serum")
check("handed back in time, it doesn't count", first.ended_how == "looked" and first.partner_id._kol_record()["withdrew"] == 0 and first.partner_id._kol_looks() == 1, (first.ended_how, first.partner_id._kol_record()))
check("somebody else is asked", c.booking_ids.filtered(lambda b: b.state == "offered" and b.partner_id not in (first | second).partner_id), c.booking_ids.mapped("state"))
second.action_kol_accept()
second.free_until = fields.Datetime.now() - timedelta(minutes=1)
second._withdraw("Something came up")
check("after that day it counts", second.ended_how == "withdrew" and second.partner_id._kol_record()["withdrew"] == 1, second.ended_how)
looker = creator("Looker", tiktok=(20_000, 1000))
for i in range(3):
    Booking.create({"campaign_id": job().id, "partner_id": looker.id, "account_id": looker.kol_account_ids.id, "proposed_rate": 100, "state": "declined", "ended_how": "looked", "ended_at": fields.Datetime.now()})
d = job()
d.booking_ids.unlink()
last = Booking.create({"campaign_id": d.id, "partner_id": looker.id, "account_id": looker.kol_account_ids.id, "proposed_rate": 100, "state": "offered"})
last.action_kol_accept()
check("whoever keeps looking and handing back has had their three", last._known() and not last._still_free(), last.free_until)

print("Who isn't asked")
check("words in a brief say what not everybody promotes", Campaign._touchy_in("Craft beer", "A loan app").mapped("code") == ["alcohol", "money"] and not Campaign._touchy_in("Serum", "No alcohol, halal certified"))
people[0].kol_never_ids = [(6, 0, env.ref("ittify_kol.touchy_alcohol").ids)]
wine = job(touchy_ids=[(6, 0, env.ref("ittify_kol.touchy_alcohol").ids)], open_deal=True)
check("who never promotes it isn't planned", people[0] not in wine.booking_ids.partner_id and wine.booking_ids, wine.booking_ids.partner_id.mapped("name"))
check("and doesn't see the deal", wine not in [x for x, _good in Campaign._deals_for(people[0])] and wine._suits(people[0]) is None)
people[1].write({"kol_tied_ids": [(6, 0, beauty.ids)], "kol_tied_until": today + timedelta(days=60)})
tied = job(open_deal=True)
check("under contract with another beauty brand: no beauty jobs", tied._suits(people[1]) is None and people[1] not in tied.booking_ids.partner_id)
people[1].kol_tied_until = today
check("until that ends", tied._suits(people[1]) is not None)

print("Asking and being picked")
o = job(open_deal=True, ask_only=True, teaser="A vitamin C serum for dull skin")
check("nobody is planned when the brand picks from who asks", not o.booking_ids and not o.plan_waiting, o.booking_ids)
asked = [o._pitch(p, 700 + 100 * i, f"I'm {p.name}, I charge RM 900, call 012-3456789") for i, p in enumerate(people[2:5])]
note = asked[0]._note_for_brand()
check("the brand reads their note without name, price and number", people[2].name not in note and "900" not in note and "3456789" not in note, note)
asked[0]._turn_down()
check("a no is heard at once", asked[0].state == "passed" and asked[0].turned_down)
o._settle_pitches()
check("and stays a no", asked[0].state == "passed")
refused("nobody can add them after that", o._pick, asked[0])
o._pick(asked[2])
check("a yes puts them on the plan at their own price", o.booking_ids.partner_id == people[4] and o.booking_ids.proposed_rate == 900, (o.booking_ids.partner_id.name, o.booking_ids.mapped("proposed_rate")))
refused("who is on the plan can't be turned down", asked[2]._turn_down)
o.action_brand_plan()
check("changing the brief keeps who was picked", o.booking_ids.partner_id == people[4], o.booking_ids.partner_id.mapped("name"))
pay(o)
job1 = o.booking_ids
check("they get the offer, still without a name", job1.state == "offered" and not job1._known())
job1.action_kol_decline("Too busy")
again = o.booking_ids.filtered(lambda b: b.state == "offered")
check("a replacement comes from those who asked, at the price they asked", again.partner_id == people[3] and again.proposed_rate == 800 and asked[1].state == "picked", o.booking_ids.mapped(lambda b: (b.partner_id.name, b.state)))
o.booking_ids.filtered(lambda b: b.state == "offered").action_kol_decline("")
check("and when nobody is left the money goes back", o.payment_state == "refunded", o.payment_state)
mix = job(open_deal=True)
late = mix._pitch(next(p for p in people if p not in mix.booking_ids.partner_id and mix._suits(p) is not None), 500)
late._turn_down()
mix._build_plan(keep=mix.booking_ids.browse())
check("a no keeps them off a plan InstaKOL makes", late.partner_id not in mix.booking_ids.partner_id)
own = Campaign.create({"name": "Raya box", "client_id": person.id, "is_self_serve": True, "is_own": True, "start_date": today, "end_date": today})
check("a company's own campaign hides nothing", not own._blind() and own._known_to(people[0]))
shown = Campaign.create({"name": "Open brand", "client_id": person.id, "is_self_serve": True, "hide_brand": False})
check("nor does one whose brand wants to be seen", shown._known_to(people[0]))

print("Names in a line")
for line, names, product, right in (("Glow Serum is a serum that makes skin glow", ["Lumi Beauty Sdn Bhd"], "Glow Serum 30ml", "••• is a serum that makes skin glow"),
                                    ("Lumi's serum, see lumi.my", ["Lumi Beauty Sdn Bhd"], "Glow Serum 30ml", None), ("A malt drink for kids", ["Nestle (M) Berhad"], "Milo Kosong", "A malt drink for kids")):
    seen = words.nameless(line, names, product)
    check(f"{line[:34]}", (seen == right) if right else words.GAP in seen and "lumi" not in seen.lower(), seen)

for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
