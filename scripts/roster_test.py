"""Lists of creators: who may be on one, copying and sharing it, asking the same people first, and a brand that picks its creators itself. Run it in an Odoo shell on a TEST database,
with no server running on it:

    odoo shell -d test --no-http < scripts/roster_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

Roster, Users = env["kol.roster"], env["res.users"].with_context(no_reset_password=True)
people = [creator(f"List {i}", followers=20_000 + i * 1000, tiktok=(10_000 + i * 500, 1000 + i * 50)) for i in range(7)]
ali, bea, cik, dee, eli, fay, gus = people
one = [("m", "Main", 2, "any")], [("m", "Post", "tiktok", 1, 5, 8)]


def job(money=20_000, rows=one[0], stages=one[1], **more):
    return draw(budget=money, rows=rows, stages=stages, **more)


print("Who can be on a company's list")
first = job(name="First", first_ids=[(6, 0, (ali | bea).ids)], only_first=True)
check("those it asks for by name get the places", first.booking_ids.partner_id == ali | bea, first.booking_ids.partner_id.mapped("name"))
pay(first)
check("before a yes they haven't worked together", not Roster._worked_with(brand))
first.booking_ids.action_kol_accept()
check("after it they have", Roster._worked_with(brand) == ali | bea)
own = env["kol.brand.creator"].create({"brand_id": brand.id, "partner_id": gus.id, "name": "Gus from the fair", "fee": 777, "email": "gus@secret.example.com", "phone": "0123334444"})
mine, fresh = Roster._put(brand, "  Skin   people ", ali | bea | cik | gus)
check("only creators it knows go on", mine.partner_ids == ali | bea | gus and fresh == 3 and mine.name == "Skin people", (mine.partner_ids.mapped("name"), fresh))
again, fresh = Roster._put(brand, "skin people", ali | bea)
check("the same name is the same list", again == mine and fresh == 0)
refused("a list needs a name", Roster._put, brand, "  ", ali)
Roster._of().filtered(lambda r: r.name == "Skin people").unlink()  # from the last time this ran
team, fresh = Roster._put(None, "Skin people", ali | cik | dee)
check("the team's is another one, with anybody", team != mine and team.partner_ids == ali | cik | dee and team not in Roster._of(brand) and mine not in Roster._of(), team.partner_ids.mapped("name"))

print("Copying, renaming and sharing")
twin = mine._twin()
check("a copy has a name of its own", twin.name == "Skin people 2" and twin.partner_ids == mine.partner_ids and not twin.token)
refused("no two with one name", twin._rename, "SKIN PEOPLE")
twin._rename("Winter")
link = mine._share()
check("the link is made once", link and mine._share() == link)
mine._share(False)
check("and a new one is another", not mine.token and mine._share() != link)
rows = mine._rows()
check("no fee and no contact in its rows", not {"fee", "phone", "email", "note"} & set(rows[0]) and "777" not in str([(r["name"], r["followers"]) for r in rows]), rows[0].keys())
check("the company reads the name it typed", {r["name"] for r in rows if r["own"]} == {"Gus from the fair"})

print("Asked first")
second = job(name="Second", first_ids=[(6, 0, (ali | cik).ids)])
check("they come first, others fill up", ali in second.booking_ids.partner_id, second.booking_ids.partner_id.mapped("name"))
check("the brand reads their names, and no others", second._known_already(ali) and not second._known_already(eli))
wide = job(name="Wide", rows=[("m", "Main", 5, "any")], first_ids=[(6, 0, (ali | cik).ids)])
check("both of them, and three more", ali | cik <= wide.booking_ids.partner_id and len(wide.booking_ids.partner_id) == 5, wide.booking_ids.partner_id.mapped("name"))
small = job(name="Small", money=1700, rows=[("m", "Main", 5, "any")], first_ids=[(6, 0, (ali | gus).ids)], only_first=True)
check("as many as the money reaches, and nobody else", len(small.booking_ids.partner_id) == 1 and small.total_client <= 1700, (small.total_client, small.booking_ids.partner_id.mapped("name")))
medicine = env.ref("ittify_kol.touchy_medicine")
ali.kol_never_ids = [(6, 0, medicine.ids)]
check("not for what they never promote", ali not in job(name="Pills", touchy_ids=[(6, 0, medicine.ids)], first_ids=[(6, 0, ali.ids)]).booking_ids.partner_id)
ali.kol_never_ids = [(5,)]

print("A brand that picks for itself")
plan = job(name=f"Chosen by hand {stamp}", rows=[("m", "Main", 3, "any")])
group, here = plan.group_ids, plan.booking_ids
others = plan._others(group)
check("the others are not on the plan yet", others and not {o[2] for o in others} & set(here.partner_id.ids) and len({o[2] for o in others}) == len(others))
known = {ali.id, bea.id} - set(here.partner_id.ids)
check("those it knows come first", {o[2] for o in others[:len(known)]} == known, [o[2] for o in others])
check("the same creator has another key on every campaign", all(plan._choice(group, o) != wide._choice(wide.group_ids, o) for o in others))
keep, add = here[:1], others[-1]
plan._choose(keep, {plan._choice(group, add), "nonsense"})
check("what it ticked is the plan", plan.booking_ids.partner_id == keep.partner_id | Partner.browse(add[2]), plan.booking_ids.partner_id.mapped("name"))
check("and the group is that big", plan.group_ids.wanted == 2)
refused("nobody at all is no plan", plan._choose, Booking.browse(), set())
plan.budget = 1500
plan._choose(plan.booking_ids, {plan._choice(group, o) for o in plan._others(group)})
check("the budget follows what it picked", plan.budget == plan.total_client and plan.total_client > 1500, (plan.budget, plan.total_client))
check("a plan has as many as a plan can hold", len(plan.booking_ids.partner_id) <= 12)
address = plan._brand_checkout("http://x").rsplit("/", 1)[-1]
plan._choose(plan.booking_ids[:2], set())
check("a page to pay for the old plan is closed", PAGES[address]["status"] == "expired", PAGES[address]["status"])

print("More like these")
alike = team._alike()
check("what they have in common", alike["niches"] == beauty.ids and alike["platforms"] == env["kol.platform"].search([("code", "=", "tiktok")]).ids and fit.id in alike["languages"], alike)

print("Somebody who only sees some brands")
House = env["kol.house"]
a, b = House._named(brand, "Kopi"), House._named(brand, "Zelora")
adam = Users.create({"login": f"adam{stamp}@example.com", "partner_id": Partner.create({"name": "Adam", "parent_id": brand.id, "email": f"adam{stamp}@example.com"}).id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
adam.kol_house_ids = [(6, 0, a.ids)]
check("sees no list somebody else made", not env["kol.roster"].with_user(adam)._of(brand))
check("or who worked for other brands", not Roster._worked_with(brand, adam))
made, _n = env["kol.roster"].with_user(adam)._put(brand, "Skin people", own.partner_id)
check("their list of that name is their own", made != mine and env["kol.roster"].with_user(adam)._of(brand) == made)

print("Through a connected app")
farah = Users.create({"login": person.email, "partner_id": person.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
app = env["kol.mcp"].with_user(farah)
lists = app._brand_my_lists()["lists"]
check("it reads the lists, without a fee", {row["name"] for row in lists} >= {"Skin people", "Winter"} and "777" not in str(lists) and "secret.example" not in str(lists), lists)
saved = app._brand_save_list("From the campaign", campaign_id=first.id)
check("saves one from a campaign", saved["on_it_now"] == 2, saved)
ask = {"description": "A serum for people with dull skin, sold in pharmacies all over the country.", "budget": 5000, "start_date": str(today + timedelta(days=9)), "end_date": str(today + timedelta(days=15)), "platforms": ["tiktok"], "for_brand": "Kopi"}
planned = Campaign.browse(app._brand_make_plan("Serum again", **ask, ask_first="winter", only_them=True)["campaign_id"])
check("and asks a list first", planned.first_ids == ali | bea and planned.booking_ids.partner_id <= ali | bea and planned.booking_ids, (planned.first_ids.mapped("name"), planned.booking_ids.partner_id.mapped("name")))
refused("a list that isn't there", lambda: app._brand_make_plan("Serum again", **ask, ask_first="Nope"))

print("When somebody goes")
double = creator("List double", tiktok=(9000, 900))
double.kol_stage = "prospect"
team.partner_ids = [(4, double.id)]
dee._kol_absorb(double)
check("two entries that are one person become one on a list", dee in team.partner_ids and double not in team.partner_ids)
own.unlink()
check("somebody a company took off its own list isn't on its lists", gus not in mine._here())
cik._leave()
check("somebody who closed their account is on no list", cik not in team.partner_ids)
done()
