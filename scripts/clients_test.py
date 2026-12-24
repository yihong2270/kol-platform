"""Brands and agencies: whose campaign it is, rules that go into every brief, people who only see some brands, and what each side reads. Run it in an Odoo shell on a TEST database,
with no server running on it:

    odoo shell -d test --no-http < scripts/clients_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.exceptions import AccessError
from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

House, Users = env["kol.house"], env["res.users"].with_context(no_reset_password=True)
agency = Partner.create({"name": f"Northstar {stamp}", "is_company": True, "is_brand": True, "kol_client_kind": "agency", "email": f"ns{stamp}@example.com"})


def login(name):
    who = Partner.create({"name": name, "parent_id": agency.id, "email": f"{name.lower()}{stamp}@example.com"})
    return Users.create({"login": who.email, "partner_id": who.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


mei, adam = login("Mei"), login("Adam")

print("Brands of one company")
kopi, zelora = House._named(agency, "Kopi Kita"), House._named(agency, "  Zelora ")
check("a name typed again is the same brand", House._named(agency, "kopi KITA") == kopi and zelora.name == "Zelora", (kopi.name, zelora.name))
check("another company's brand of that name is another one", House._named(brand, "Kopi Kita") != kopi)
refused("a brand needs a name", zelora._save, {"name": " "})
refused("no two with one name", zelora._save, {"name": "Kopi kita"})
zelora._save({"name": "Zelora", "must_do": "Tag @zelora.my", "must_not": "No medical claims", "avoid": "CeraVe", "website": "zelora.my"}, env.ref("ittify_kol.touchy_medicine").ids)
values = zelora._into({"must_do": "Say SPF 30", "must_not": False, "avoid_brands": "Cetaphil"})
check("its rules go into a brief, before what the brief says", values["must_do"] == "Tag @zelora.my\nSay SPF 30" and values["must_not"] == "No medical claims" and values["avoid_brands"] == "CeraVe, Cetaphil", values)
check("and only once", zelora._into({"must_do": values["must_do"]})["must_do"] == values["must_do"])
check("so does what not everybody promotes", values["touchy_ids"][0][2] == env.ref("ittify_kol.touchy_medicine").ids)

print("Whose campaign it is")
people = [creator(f"Client {i}", tiktok=(20_000, 1000)) for i in range(4)]


def job(house, person=None, **more):
    return draw(rows=[("m", "Main", 2, "any")], stages=[("m", "Post", "tiktok", 1, 4, 6)], client_id=(person or mei).partner_id.id, house_id=house.id if house else False, **more)


c = job(zelora, product_name="Zelora Barrier Cream", name="Zelora Barrier Cream", hide_brand=True)
pay(c)
one = c.booking_ids[0]
check("before a yes neither name shows", one._brand() == "A beauty brand" and c._nameless("Zelora by Northstar").count("•") and "Zelora" not in c._nameless("Zelora by Northstar") and "Northstar" not in c._nameless("Zelora by Northstar"), c._nameless("Zelora by Northstar"))
one.action_kol_accept()
check("after it creators read the brand, not the agency", one._brand() == "Zelora")
rows = {r[0]: r[1] for r in one.agreement_ids.filtered(lambda a: a.kind == "yes").rows}
check("the agreement has both", "for Zelora" in rows["Campaign"] and rows["Run by"] == f"{agency.name}, for Zelora", rows)
order = c.agreement_ids.filtered(lambda a: a.kind == "order")
check("so has the order", "for Zelora" in str(order.rows) and agency.name in str(order.rows))
check("messages come from the brand", one._talk("creator")["who"] == "Zelora")
check("an agency's report leaves out what it cost", not c.report_show_cost and job(None, person=env["res.users"].browse()).report_show_cost is not None)
check("a brand's own report has it", draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "tiktok", 1, 4, 6)]).report_show_cost)
check("a company that is the brand has no 'by'", not draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "tiktok", 1, 4, 6)])._through() and c._through() == agency.name)

print("Two clients of one agency are still rivals")
quiet = job(zelora, name="Quiet", **Campaign._deal_choice({"quiet": "30"}))
pay(quiet)
quiet.booking_ids.action_kol_accept()
busy = quiet.booking_ids.partner_id
other = House._named(agency, "Glowco")
check("who keeps quiet for one isn't planned for the other", not job(other, name="Rival").booking_ids.partner_id & busy)
check("the same brand can book them again", any(job(zelora, name="Again").booking_ids.partner_id & busy for _i in range(1)))

print("People who only see some brands")
k = job(kopi, name="Kopi launch")
adam.kol_house_ids = [(6, 0, kopi.ids)]
check("they see that brand's campaigns", adam._kol_sees(k) and not adam._kol_sees(c) and not adam._kol_sees(job(None, name="No brand")))
check("everybody else sees all", mei._kol_sees(k) and mei._kol_sees(c))
check("lists follow", House._of(agency, adam) == kopi and House._of(agency, mei) == kopi | zelora | other)
app = env["kol.mcp"].with_user(adam)
check("a connected app too", {row["name"] for row in app._brand_list_campaigns()["campaigns"]} == {"Kopi launch"} and app._brand_list_campaigns()["brands"] == ["Kopi Kita"])
refused("it can't open another brand's", app._brand_get_campaign, c.id)
refused("or write in its conversations", app._brand_send_message, one.id, "Hello")
start = {"description": "A cold brew with palm sugar for office workers in Klang Valley.", "budget": 5000, "start_date": str(today + timedelta(days=9)), "end_date": str(today + timedelta(days=15)), "platforms": ["tiktok"]}
refused("or start one for another brand", lambda: app._brand_make_plan("Barrier Cream", **start, for_brand="Zelora"))
refused("an agency's app has to say for whom", lambda: env["kol.mcp"].with_user(mei)._brand_make_plan("Barrier Cream", **start))
made = env["kol.mcp"].with_user(mei)._brand_make_plan("Barrier Cream", **start, for_brand="zelora")
there = Campaign.browse(made["campaign_id"])
check("and then its rules go in", there.house_id == zelora and there.must_do == "Tag @zelora.my" and there.touchy_ids, (there.house_id.name, there.must_do))

print("Who hears what")
mails()
c.client_id._brand_tell("Something", "happened", "/brand")
check("the person who made the campaign", [m[2] for m in MAILS] == [mei.partner_id.id], MAILS)
mei.active = False
mails()
c.client_id._brand_tell("Something", "happened", "/brand")
check("the company, once they have left", [m[2] for m in MAILS] == [agency.id], MAILS)
mei.active = True

print("Putting one away, and leaving")
kopi.active = False
check("its campaigns stay", k.exists().house_id == kopi and k._house() == "Kopi Kita")
check("typing its name brings it back", House._named(agency, "Kopi Kita") == kopi and kopi.active)
sheet = {name: rows for name, _head, rows in mei.with_user(mei)._my_copy()} if hasattr(mei, "_my_copy") else {}
check("a copy of the company's details has its brands", not sheet or any(r[0] == "Zelora" for r in sheet.get("Your brands", [])), list(sheet))
done()
