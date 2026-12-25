"""Checks how a plan is made: services/mix.py against every possible plan, and services/words.py on briefs in three languages. No Odoo needed:

    python3 scripts/plan_test.py
"""
import importlib.util
import itertools
import pathlib
import random
import time



def load(name):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).resolve().parent.parent / f"addons/ittify_kol/services/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mix, words, bad = load("mix"), load("words"), []


def check(what, right, seen=""):
    print(f"  {'ok ' if right else 'BAD'} {what}" + ("" if right else f": {seen}"))
    if not right:
        bad.append(what)


def floor_of(options, budget, slots):
    """What a ringgit has to bring at least, the way choose() works it out."""
    plan = mix._bargains(mix._people(options, budget), budget, slots)
    return mix.FLOOR * sum(o[0] for o in plan) / sum(o[1] for o in plan) if plan else 0


def brings(plan, floor):
    """The result of a plan, less what its money is worth to the brand."""
    return sum(o[0] - floor * o[1] for o in plan)


def best_of_all(options, budget, slots, floor):
    """The most any plan can bring, by trying every one of them."""
    top = 0
    for size in range(1, slots + 1):
        for plan in itertools.combinations(options, size):
            if len({o[2] for o in plan}) == size and sum(o[1] for o in plan) <= budget:
                top = max(top, brings(plan, floor))
    return top


def roster(count, seed, accounts=1):
    """Fees and views the way they come in life: bigger costs more, with a lot of luck."""
    dice, rows = random.Random(seed), []
    for who in range(count):
        for account in range(dice.randint(1, accounts)):
            views = int(dice.lognormvariate(9.6, 1.1))
            rows.append((views, float(max(200, round(views * dice.lognormvariate(-3.4, 0.5) / 10) * 10)), who, account))
    return rows


print("Against every possible plan")
shares = []
for seed in range(300):
    dice = random.Random(seed)
    options, budget, slots = roster(11, seed, 2), dice.choice((1500, 3000, 6000, 12000)), dice.randint(1, 5)
    plan = mix.choose(options, budget, slots)
    assert sum(o[1] for o in plan) <= budget and len(plan) <= slots and len({o[2] for o in plan}) == len(plan), seed
    floor = floor_of(options, budget, slots)
    top = best_of_all(options, budget, slots, floor)
    if top:
        shares.append(brings(plan, floor) / top)
check("300 plans stay inside the money and the places, one place each", True)
check("on average within 1% of the best plan there is", sum(shares) / len(shares) > 0.99, sum(shares) / len(shares))
check("never under 95% of it", min(shares) > 0.95, min(shares))
print(f"      average {sum(shares) / len(shares):.1%}, lowest {min(shares):.1%}")

print("A big roster")
many = roster(4000, 7, 2)
before, last = time.time(), 0
for budget in (1000, 3000, 8000, 20000, 50000):
    plan = mix.choose(many, budget, 12)
    views, spent = sum(o[0] for o in plan), sum(o[1] for o in plan)
    print(f"      RM {budget:6,}: {len(plan):2} creators, RM {spent:8,.0f}, {views:9,} views")
    check(f"RM {budget:,} brings more than the budget before it", views > last, (views, last))
    last = views
took = (time.time() - before) / 5
check("under half a second each", took < 0.5, took)
check("RM 20,000 is used, not left lying", sum(o[1] for o in mix.choose(many, 20000, 12)) > 18000)
one = [o for o in many if o[3] == 0]
check("a second platform never makes a plan worse", sum(o[0] for o in mix.choose(many, 9000, 12)) >= sum(o[0] for o in mix.choose(one, 9000, 12)) * 0.995)

few = mix.useful(many, 12)
check("the short list for many budgets loses next to nothing", len(few) < 900 and all(
    sum(o[0] for o in mix.choose(few, b, 12)) >= 0.97 * sum(o[0] for o in mix.choose(many, b, 12)) for b in (1000, 4000, 15000, 50000)), len(few))
near = mix.closest(many, 8000, 12, 50)
check("the plan comes first among those to look at", len(near) == 50 and near[:12] == [o[2] for o in mix.choose(many, 8000, 12)])

print("Edges")
check("nobody", mix.choose([], 5000, 12) == [] and mix.choose(many, 0, 12) == [] and mix.choose(many, 5000, 0) == [])
check("money that brings next to nothing stays with the brand", [o[2] for o in mix.choose([(90_000, 1000.0, "a"), (60_000, 900.0, "b"), (50, 4000.0, "c")], 9000, 12)] == ["a", "b"])
check("a bigger name takes the place when places run out", [o[2] for o in mix.choose([(20_000, 200.0, "small"), (90_000, 1500.0, "big")], 1500, 1)] == ["big"])
check("one person, two accounts, one place", len(mix.choose([(10_000, 300.0, "a"), (12_000, 350.0, "a")], 5000, 5)) == 1)

print("What a brief is about, without Claude")
every = sorted(words.NICHES)
for product, text, want in (
        ("Kopi Gula Apong cold brew", "Bottled cold brew with Sarawak palm sugar, for office workers in Klang Valley who buy coffee every day.", "Food"),
        ("Glow Serum 30ml", "A vitamin C serum for women 20 to 35 with dull skin. Halal certified.", "Beauty"),
        ("Baju kurung moden", "Koleksi Raya untuk ibu dan anak, kain sejuk dan tak perlu gosok.", "Fashion"),
        ("宝宝纸尿布", "透气又轻薄，给零到两岁的孩子，妈妈半夜不用起来换。", "Parenting"),
        ("Takaful plan", "Medical takaful from RM 80 a month for young families. Sign up online.", "Finance"),
        ("Tayar EV", "Tayar senyap untuk kereta elektrik.", "Automotive"),
        ("Hotel di Langkawi", "Sea view rooms and free breakfast, for couples on a short holiday.", "Travel"),
        ("Robot vacuum X2", "Mops and empties itself. For condo owners with a cat.", "Home and living"),
        ("Fruit Jelly", "Low sugar fruit jelly in four flavours for young families and students. Halal, RM 5.90 at supermarkets.", "Food"),
        ("Tinted lip balm", "With SPF 15, for women 18 to 30. Halal, RM 25.", "Beauty"),
        ("Aloe Cooling Gel", "A cooling aloe gel for skin after a day in the sun, for people who are outdoors a lot.", "Beauty"),
        ("Power bank 20,000 mAh", "Charges a phone four times. For students and travellers.", "Tech"),
        ("Coconut ice cream", "Dairy free, made in Melaka, in tubs and cones.", "Food"),
        ("Night cream 50ml", "For dry skin, unscented.", "Beauty"),
        ("Air fryer 5L", "Crispy without oil, easy to clean. For small families.", "Home and living"),
        ("Kerepek pisang", "Rangup dan tak manis sangat, tiga perisa.", "Food"),
        ("果冻", "低糖，四种口味，适合学生和小家庭。", "Food"),
        ("Petroleum jelly", "For dry lips and heels.", "Beauty"),
        ("Cashback credit card", "5% back on petrol and groceries, free for life.", "Finance"),
        ("Kids' stroller", "Folds with one hand and fits in an overhead locker.", "Parenting")):
    got = words.niches(product, text, every)
    check(f"{product}: {', '.join(got) or 'nothing'}", got[:1] == [want], got)
check("a brief that says nothing gets no niche", words.niches("Item 7", "Please make a nice video about it for our followers.", every) == [])
check("a fruit jelly gets fruit, not a parcel", words.picture("Teduh Fruit Jelly") == 8 and words.picture("Item 7") == 4)
check("only niches the team uses", words.niches("Glow Serum", "A serum for dull skin", ["Food"]) == [])

print("What a creator has to know, and what they don't read yet")
for text, want in (("Craft beer from Shah Alam", ["alcohol"]), ("No alcohol, halal certified", []), ("Alcohol-free toner", []), ("Bak kut teh in Klang", ["nothalal"]), ("Pinjaman peribadi", ["money"]),
                   ("清酒面膜", ["alcohol"]), ("A 20 minute treatment at our clinic", ["medicine"]), ("Kurus dalam 7 hari", ["slimming"]), ("A serum for dull skin", [])):
    check(f"{text}: {', '.join(want) or 'nothing'}", words.touchy(text) == want, words.touchy(text))
for text, names, product, gone, kept in (
        ("Lumi's Glow Serum makes skin glow, see lumi.my and #GlowWithLumi", ["Lumi Beauty Sdn Bhd"], "Glow Serum 30ml", ("Lumi", "lumi", "Glow Serum"), "makes skin glow"),
        ("A night cream for dry skin", ["Lumi Beauty Sdn Bhd"], "Night cream 50ml", (), "A night cream for dry skin"),
        ("The Phone 17 Pro, a phone with a good camera", ["Shop Sdn Bhd"], "Phone 17 Pro", ("17",), "a phone with a good camera"),
        ("A malt drink for kids", ["Nestle (M) Berhad"], "Milo Kosong", (), "A malt drink for kids")):
    seen = words.nameless(text, names, product)
    check(f"without its names: {seen}", kept in seen and not any(g in seen for g in gone), seen)
seen = words.nameless("Lumi's founder loves it. Your skin will glow, says LUMI", ["Skin Group Sdn Bhd"], "Night cream", ["@lumi.my", "@glow_official"])
check(f"somebody who tags @lumi.my is Lumi: {seen}", "umi" not in seen and "LUMI" not in seen and "Your skin will glow" in seen, seen)
for name, called in (("Lim Mei Yi", "Mei Yi"), ("Chin Yi Hong", "Yi Hong"), ("Siti Nabila Yusof", "Siti Nabila"), ("Muhammad Hafiz bin Osman", "Muhammad Hafiz"), ("Aina Rosli", "Aina"), ("Chloe Tan", "Chloe"), ("Tan Wei", "Wei"), ("Lee Tan", "Lee"), ("Ng Yee", "Yee"),
                     ("Jasmine Lee Siew Ling", "Jasmine"), ("S. Kumar", "Kumar"), ("Kavitha Nair", "Kavitha"), ("Dr. Lynn Skin", "Dr. Lynn"), ("dapurkaksu", "dapurkaksu"), ("Mei | Beauty KL", "Mei"), ("陈美玲", "陈美玲"), ("", ""), (None, "")):
    check(f"{name} is called {called}", words.first_name(name) == called, words.first_name(name))
print("\nAll good" if not bad else f"\n{len(bad)} went wrong: {bad}")
raise SystemExit(bool(bad))
