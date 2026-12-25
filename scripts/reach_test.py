"""Writing to creators who aren't here yet, and brands that ask for somebody by name: what a bio says, one email and one reminder, "never again", and who hears what. Run it in an Odoo
shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/reach_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821
from odoo.addons.ittify_kol.services import contacts

Approach, Wish, Search, Account = env["kol.approach"], env["kol.wish"], env["kol.talent.search"], env["kol.account"].with_context(active_test=False)

print("What a bio says")
for bio, wanted in (
        ("Collab: hello.aina@gmail.com 📩 012-345 6789", [("email", "hello.aina@gmail.com"), ("whatsapp", "012-345 6789")]),
        ("aina(at)gmail(dot)com | wasap.my/60123456789", [("email", "aina@gmail.com"), ("whatsapp", "012-345 6789")]),
        ("business at gmail dot com", [("email", "business@gmail.com")]),
        ("PR: 0112345678 IG: @aina.kl", [("whatsapp", "011-234 5678"), ("instagram", "@aina.kl")]),
        ("🇸🇬 +65 9123 4567 linktr.ee/aina.kl", [("whatsapp", "+6591234567"), ("page", "linktr.ee/aina.kl")]),
        ("t.me/ainakl https://wa.me/60123456789?text=hi", [("whatsapp", "012-345 6789"), ("telegram", "@ainakl")]),
        ("Order no 20230112345678, since 2012. IG reels every day", []), ("", [])):
    got = [(w["how"], w["value"]) for w in contacts.read(bio)]
    check(f"{bio[:44] or 'nothing'}", got == wanted, got)
check("and the buttons of a business profile", [w["value"] for w in contacts.read("", ["https://linktr.ee/aina"], "Biz@Aina.my", "+60 12-888 9999")] == ["biz@aina.my", "012-888 9999", "linktr.ee/aina"])


def stranger(name, bio):
    return Search._add({"platform": "tiktok", "handle": f"{name}{stamp}", "external_id": "", "name": name.title(), "url": f"https://www.tiktok.com/@{name}{stamp}", "followers": 20_000, "bio": bio}, "A search")


print("Writing to somebody")
nadia = stranger("nadia", f"Skincare. nadia{stamp}@example.com or 013-222 3344")
ways = nadia._ways()
check("the surest way comes first, their inbox last", [w["how"] for w in ways] == ["email", "whatsapp", "tiktok"], ways)
check("the words have their own link", nadia._reach_url() in nadia._reach_words() and "InstaKOL" in nadia._reach_words())
mails()
type(env["res.users"])._kol_mail_on = lambda self: False
refused("nothing is written down as sent while email isn't connected", nadia._reach, "email")
type(env["res.users"])._kol_mail_on = lambda self: True
sent = nadia._reach("email")
check("one email goes to the address on their profile", mails("kol_reach") == 1 and sent.to == f"nadia{stamp}@example.com" and sent.state == "sent", sent.to)
mail = env["mail.mail"].sudo().search([("email_to", "=", sent.to)], order="id desc", limit=1)
check("it says where we found it, and how to never hear from us again", "on your TikTok" in str(mail.body_html) and nadia._reach_url(no=True) in str(mail.body_html), str(mail.body_html)[-700:])
refused("no second one", nadia._reach, "email")
Approach._cron_reach()
check("no reminder yet", mails("kol_reach") == 0)
sent.sent_at = fields.Datetime.now() - timedelta(days=4)
Approach._cron_reach()
check("one reminder after three days", mails("kol_reach") == 1 and sent.again_at)
sent.write({"sent_at": fields.Datetime.now() - timedelta(days=8), "again_at": fields.Datetime.now() - timedelta(days=5)})
Approach._cron_reach()
check("and no more", mails("kol_reach") == 0 and sent.state == "sent")
sent.write({"sent_at": fields.Datetime.now() - timedelta(days=20), "again_at": fields.Datetime.now() - timedelta(days=15)})
Approach._cron_reach()
check("then we stop waiting", sent.state == "quiet")
by_hand = nadia._reach("whatsapp")
check("what a person sent is written down", by_hand.how == "whatsapp" and by_hand.to == "013-222 3344" and mails() == 0)
refused("a way they don't have", nadia._reach, "facebook")
params.set_param("ittify_kol.reach_daily", "0")
refused("not more emails a day than the setting allows", stranger("limit", f"limit{stamp}@example.com")._reach, "email")
params.set_param("ittify_kol.reach_daily", "")

print("Never again")
old = Account.search([("handle", "=", f"nadia{stamp}")])
nadia._reach_stop()
check("what we had is gone", not nadia.active and not Account.search([("handle", "=", f"nadia{stamp}")]) and not nadia.kol_approach_ids.filtered("to"))
check("and nobody adds them again", not stranger("nadia", "again"))
listed = env["kol.brand.creator"]._put(brand, {"name": "Lina", "accounts": [("tiktok", f"lina{stamp}", False, f"https://www.tiktok.com/@lina{stamp}")], "followers": {}, "views": {}}, "A sheet")[0]
listed.partner_id._reach_stop()
check("a company's own creator stays on its list, and isn't written to", listed.exists() and listed.partner_id.active and not listed.partner_id._may_write())

print("A brand asks for somebody who is here")
siti, others = creator("Reach siti", tiktok=(12_000, 800)), [creator(f"Reach {i}", tiktok=(15_000, 900)) for i in range(3)]
c = draw(rows=[("m", "Main", 2, "any")], stages=[("m", "Post", "tiktok", 1, 5, 8)], hide_brand=True, name="Zelora oil", product_name="Zelora oil")
c.open_deal = False
c.booking_ids.filtered(lambda b: b.partner_id == siti)._packs_whole().unlink()
mails()
name = siti.kol_account_ids.handle
wish = c._wish(f"https://www.tiktok.com/@{name}")
check("she hears it, not from whom", mails("kol_wished") == 1 and wish.partner_id == siti and wish.state == "asking")
note = env["mail.mail"].sudo().search([("subject", "=", "A brand asked for you")], order="id desc", limit=1)
check("the email doesn't name the brand", "Zelora" not in str(note.body_html) and brand.name not in str(note.body_html) and "A beauty brand" in str(note.body_html), str(note.body_html)[:600])
check("she finds it among her deals, others don't", c in [d for d, _g in Campaign._deals_for(siti)] and c not in [d for d, _g in Campaign._deals_for(others[0])])
refused("asking twice changes nothing", c._wish, f"tiktok.com/@{name}")
refused("a link that is no profile", c._wish, "hello")
check("until she answers the brand isn't told anything", not c._known_already(siti))
mails()
pitch = c._pitch(siti, 750, "I use oils")
check("she says her price, and the brand hears it", wish.state == "yes" and mails("brand_note") == 1 and pitch._wished() == f"@{name}")
c._pick(pitch)
check("on the plan with her name, at her price", c._known_already(siti) and c.booking_ids.filtered(lambda b: b.partner_id == siti).proposed_rate == 750)

print("Somebody who is on the plan already, without a name")
hidden = c.booking_ids.filtered(lambda b: b.partner_id != siti)[:1].partner_id
handle = hidden.kol_account_ids[:1].handle
wish = c._wish(f"tiktok.com/@{handle}")
check("the brand learns nothing from asking", wish.state == "asking" and not c._known_already(hidden))
check("she can still say what she wants", c in [d for d, _g in Campaign._deals_for(hidden)])
c._pitch(hidden, 1234)
there = c.booking_ids.filtered(lambda b: b.partner_id == hidden)
check("then she stands there once, with her name and that price", len(there) == 1 and there.proposed_rate == 1234 and c._known_already(hidden), (len(there), there.mapped("proposed_rate")))

print("Somebody who doesn't want to")
wish = c._wish(f"tiktok.com/@{others[2].kol_account_ids[:1].handle}") if others[2] not in c.booking_ids.partner_id else c._wish(f"tiktok.com/@{others[1].kol_account_ids[:1].handle}")
c._wish_no(wish.partner_id)
check("the brand reads: not this time", wish.state == "no" and c not in [d for d, _g in Campaign._deals_for(wish.partner_id)])

print("Somebody who isn't here")
wish = c._wish(f"https://www.tiktok.com/@brandnew{stamp}")
new = wish.partner_id
check("goes to the team, as somebody to write to", new.kol_stage == "prospect" and wish.state == "asking" and not wish.told_at and new in env["res.partner"].search(env.registry["kol.queue"] and [("kol_stage", "=", "prospect"), ("kol_approach_ids", "=", False), ("kol_wish_ids.state", "=", "asking")]))
check("what we write says a brand asked, not which", "A beauty brand asked for you" in new._reach_words("en_US") and "Zelora" not in new._reach_words("en_US") and brand.name not in new._reach_words("en_US"), new._reach_words("en_US"))
new.kol_account_ids._keep_about({"bio": f"me: brandnew{stamp}@example.com"})
new._reach("email")
me = Partner.create({"name": "Brand New", "is_kol": True, "kol_stage": "prospect", "kol_application": "new", "email": f"brandnew{stamp}@example.com"})
mails()
me._kol_add_account(("tiktok", f"brandnew{stamp}", False, f"https://www.tiktok.com/@brandnew{stamp}"), 20_000, 9_000, 600)
check("she joins, and what we knew moves to her", wish.partner_id == me and me.kol_approach_ids.state == "joined" and not me.kol_account_ids.contacts, (wish.partner_id.name, me.kol_approach_ids.mapped("state")))
check("nothing opens before the team has said yes", not Campaign._deals_for(me) and mails("kol_wished") == 0)
me.action_kol_to_roster()
check("then she is asked", mails("kol_wished") == 1 and wish.told_at and c in [d for d, _g in Campaign._deals_for(me)])

print("Too late, and forgotten")
c.wish_ids.filtered(lambda w: w.partner_id == me).state = "asking"
pay(c)
Wish._close()
check("once it is paid, asking is over", wish.state == "late", wish.state)
check("who asked us to stop is never asked", draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "tiktok", 1, 5, 8)])._wish(f"tiktok.com/@nadia{stamp}").state == "no")
gone, kept = stranger("longago", "x"), stranger("recent", "x")
env.cr.execute("UPDATE res_partner SET create_date = now() - interval '400 days' WHERE id = %s", (gone.id,))
env.invalidate_all()
Approach._cron_reach()
check("after a year without an answer they are forgotten", not gone.exists() and kept.exists())

print("Through a connected app")
Users = env["res.users"].with_context(no_reset_password=True)
farah = Users.create({"login": person.email, "partner_id": person.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
plan = draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "tiktok", 1, 5, 8)])
app = env["kol.mcp"].with_user(farah)
said = app._brand_ask_for_creator(plan.id, f"https://www.tiktok.com/@{others[0].kol_account_ids[:1].handle}")
check("a brand asks for somebody", said["status"] == "asked, no answer yet" and app._brand_get_campaign(plan.id)["asked_for"][0]["creator"] == said["asked_for"], said)
done()
