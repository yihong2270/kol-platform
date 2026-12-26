"""A small world for the pictures in the handbooks and on the help pages: one skincare brand, an agency, thirty creators, and a campaign at every step.

On an empty local database with the module installed, never on the live one (DATA_KEY set to anything):

    odoo shell -d book --no-http < design/handbook/sample.py                      the world of the brands' pictures
    KOL_SAMPLE=rest odoo shell -d book2 --no-http < design/handbook/sample.py     the same one with other prices, for the creators' and the team's

There are two because anybody can read both handbooks: with one world, a price in one and the fee for the same job in the other would tell what InstaKOL adds. In the second one every
creator charges something else, and what is added isn't what InstaKOL adds.

Everyone's password is `demo-pass-1234`. The team: admin/admin and aina@instakol.example. Everything is made the way people make it, so the pages look the way they look for real.
"""
import base64
import functools
import io
import os
import random

from odoo.modules import get_module_path

from odoo.addons.ittify_kol.models.creator_page import FACE, same
from odoo.addons.ittify_kol.services import pictures

ROOT = os.path.abspath(os.path.join(get_module_path("ittify_kol"), "..", ".."))
exec(open(os.path.join(ROOT, "scripts/test_kit.py")).read(), globals())  # noqa: S102
random.seed(11)
REST = os.environ.get("KOL_SAMPLE") == "rest"
PW, STILLS = "demo-pass-1234", os.path.join(ROOT, "design/handbook/out/stills")
env = env(context=dict(env.context, no_reset_password=True, kol_trusted_password=True))  # noqa: F821
Campaign, Booking, Partner, Users = env["kol.campaign"], env["kol.booking"], env["res.partner"], env["res.users"]
for key, value in {"service_tax": "8", "identity_engine": "ok", "contact_legal": "InstaKOL", "contact_email": "hello@instakol.example", "contact_whatsapp": "", "contact_reg": "", "contact_sst": ""}.items():
    params.set_param(f"ittify_kol.{key}", value)
if REST:
    params.set_param("ittify_kol.default_markup", "19")
    params.set_param("ittify_kol.sales_kept", "0")
ref = lambda name: env.ref(name).id  # noqa: E731
PORTAL = ref("base.group_portal")
day = lambda n: today + timedelta(days=n)  # noqa: E731


def login(who, email, groups=(PORTAL,), **more):
    return Users.create({"name": who.name, "login": email, "password": PW, "partner_id": who.id, "groups_id": [(6, 0, list(groups))], "lang": "en_US", **more})


# ---------------------------------------------------------------- people
brand.write({"name": "Lumi Beauty", "email": "farah@lumi.my", "phone": "012-771 4410"})
person.write({"name": "Farah Aziz", "email": "farah@lumi.my"})
brand, person = brand.with_env(env), person.with_env(env)
farah = login(person, "farah@lumi.my")
aina = Users.create({"name": "Aina Rosli", "login": "aina@instakol.example", "email": "aina@instakol.example", "password": PW, "groups_id": [(6, 0, [ref("ittify_kol.group_kol_manager"), ref("base.group_user")])]})
Users.create({"name": "Zul Hakimi", "login": "zul@instakol.example", "email": "zul@instakol.example", "password": PW, "groups_id": [(6, 0, [ref("ittify_kol.group_kol_staff" if env.ref("ittify_kol.group_kol_staff", raise_if_not_found=False) else "ittify_kol.group_kol_user"), ref("base.group_user")])]})
NICHES = {n.name: n.id for n in env["kol.niche"].search([])}
TONGUES = {n.name: n.id for n in env["kol.language"].search([])}
BANK = env["res.bank"].search([("name", "=", "Maybank")], limit=1) or env["res.bank"].create({"name": "Maybank"})
PEOPLE = [  # name, city, niches, {platform: (followers, usual views, price)}
    ("Aisyah Rahman", "Kuala Lumpur", "Beauty,Lifestyle", {"instagram": (68000, 31000, 1500), "tiktok": (54400, 27000, 1300)}),
    ("Chloe Tan", "Penang", "Beauty,Fashion", {"instagram": (54000, 24000, 1200), "tiktok": (43200, 21000, 1100)}),
    ("Nurin Sofea", "Shah Alam", "Beauty,Parenting", {"instagram": (41000, 19000, 900), "tiktok": (32800, 22000, 850)}),
    ("Jasmine Lee", "Petaling Jaya", "Beauty,Lifestyle", {"instagram": (88000, 36000, 1900), "tiktok": (70400, 33000, 1600), "xhs": (88000, 0, 1200)}),
    ("Sara Iman", "Johor Bahru", "Beauty,Food", {"instagram": (35000, 16000, 750), "tiktok": (28000, 18000, 800)}),
    ("Tiara Zahra", "Kuala Lumpur", "Beauty,Fashion", {"instagram": (340000, 120000, 6500), "tiktok": (272000, 140000, 6200)}),
    ("Kavitha Nair", "Klang", "Beauty,Lifestyle", {"instagram": (38000, 17000, 780)}), ("Priya Menon", "Petaling Jaya", "Fashion,Beauty", {"instagram": (64000, 26000, 1400)}),
    ("Fatin Adlina", "Melaka", "Beauty,Lifestyle", {"tiktok": (31000, 15000, 690)}), ("Danial Hakim", "Shah Alam", "Lifestyle,Tech", {"tiktok": (128000, 52000, 2400)}),
    ("Siti Nabila", "Kuala Terengganu", "Food", {"tiktok": (46000, 21000, 850)}), ("Marcus Lee", "Penang", "Food,Travel", {"youtube": (92000, 34000, 1900)}),
    ("Hana Yusof", "Kuala Lumpur", "Parenting", {"facebook": (57000, 22000, 1100)}), ("Izzat Rahim", "Ipoh", "Fitness", {"tiktok": (71000, 30000, 1300)}),
    ("Adam Zulkifli", "Kuantan", "Automotive", {"youtube": (84000, 40000, 1700)}), ("Haziq Fitri", "Seremban", "Gaming", {"tiktok": (105000, 48000, 2000)}),
    *[(n, c, "Beauty", {"xhs": (f, 0, p)}) for n, c, f, p in (("Vivian Chong", "Klang", 12500, 320), ("Emily Koh", "Subang Jaya", 9800, 280), ("Grace Lim", "Melaka", 15600, 390), ("Joey Wong", "Penang", 7400, 240),
      ("Hazel Ng", "Kuala Lumpur", 18200, 420), ("Amanda Foo", "Cheras", 11900, 350), ("Celine Teoh", "Ipoh", 10400, 300), ("Wong Jia Hui", "Kuala Lumpur", 19300, 460))]]
if REST:
    other = random.Random(5)
    PEOPLE = [(name, city, niches, {code: (followers, views, round(price * share, -1)) for code, (followers, views, price) in accounts.items()}) for name, city, niches, accounts in PEOPLE for share in [other.choice((.8, .86, .92, 1.1, 1.18, 1.26))]]
NOT_KNOWN = ("Vivian Chong", "Joey Wong", "Marcus Lee", "Tiara Zahra", "Hana Yusof")  # they haven't shown who they are yet, so they have no job
WHO = {}
for name, city, niches, accounts in PEOPLE:
    handle = name.lower().replace(" ", "")
    who = WHO[name] = Partner.create({"name": name, "is_kol": True, "kol_stage": "roster", "email": f"{handle}@example.com", "kol_location": city, "kol_niche_locked": True,
                                      "kol_niche_ids": [(6, 0, [NICHES[n] for n in niches.split(",")])], "kol_language_ids": [(6, 0, [TONGUES["Chinese"] if "xhs" in accounts else TONGUES["Malay"], TONGUES["English"], fit.id])],
                                      "kol_ship_to": f"{name}\n12, Jalan Mawar 3\n47800 {city}"})
    for platform, (followers, views, price) in accounts.items():
        env["kol.account"].create({"partner_id": who.id, "platform": platform, "handle": handle, "followers": followers, "median_views": views, "engagement_rate": round(random.uniform(3, 8), 1),
                                   "last_tracked": fields.Datetime.now(), **({"verified_by": "login", "verified_at": fields.Datetime.now()} if name != "Fatin Adlina" else {})})
        env["kol.rate"].create({"partner_id": who.id, "platform": platform, "content_format": {"xhs": "Note", "instagram": "Reel"}.get(platform, "Video"), "price": price})

# what they posted, for a creator's own page (models/creator_page.py): the latest ones, and how many there ever were
LINES = {
    "Beauty": """Raya glam in 60 seconds|Cushion that survives KL heat|My mum tries my blush|Sunscreen without the white cast|RM 30 full face|Get ready with me, Jalan TAR|Lip tint for warm undertones|Tudung friendly eyeliner|Skin after 30 days|
        3 things I stopped buying|Setting spray, rain test|Office look in 5 minutes|What's in my pouch|Night routine, slow|The serum you all asked about|Foundation match at Sephora|Fixing my brows myself|Glass skin, no filter|Unboxing the raya set|Fragrance for hot days""",
    "Food": """Nasi kerabu at 6 am|RM 10 dinner in Ipoh|Teh tarik contest|My grandma's rendang|Laksa, but make it dry|Three stalls you walk past|Char koay teow, ranked|Bazaar run in the rain|What RM 5 still buys|Kuih I grew up with""",
    "Tech": """Phone under RM 800|Two weeks without my laptop|Earbuds on the LRT|A desk for small rooms|What I sold this year|Camera test at Merdeka 118|Fast charging, slowly explained|Is the old one still fine""",
    "xhs": """吉隆坡护肤日记|空瓶记：这五支会回购|Mid Valley 逛街一日|油皮夏天怎么防晒|平价面膜红黑榜|通勤五分钟淡妆|换季泛红急救|新山两天一夜|药妆店必买清单|唇釉试色合集|租房改造第一周|妈妈也能用的精华""",
}
HUNG = {  # which drawings are the covers of their posts, one after the other (stills.py draws them)
    "Beauty": "2a 5a 4b 3a 11a 7b 10a 6a 12b 1a 2b 4a 5b 11b 7a 3b 6b 12a 10b 1b", "Food": "9a 6b 5a 8b 1a 12a 9b 6a 5b 8a 1b", "Tech": "10a 4b 12a 6a 10b 4a 12b 1a", "xhs": "11a 2b 7a 4b 12a 3a 11b 2a 7b 4a 12b 10a"}
PHOTO = {**dict.fromkeys(("Kavitha", "Priya", "Shalini"), "priya"), **dict.fromkeys(("Danial", "Izzat", "Adam", "Haziq"), "hafiz"), **dict.fromkeys(("Marcus", "Ben"), "jason"), **dict.fromkeys(("Chloe", "Jasmine", "Vivian", "Emily", "Grace", "Joey", "Hazel", "Amanda", "Celine", "Wong"), "mei")}
MADE = {"Aisyah Rahman": (312, 5.8), "Chloe Tan": (148, 3.1), "Jasmine Lee": (506, 6.4), "Tiara Zahra": (884, 7.2), "Marcus Lee": (164, 4.5)}  # Reels, and for how many years


@functools.lru_cache(None)
def copy_of(name):
    """A drawing, made small the way a cover from a platform is."""
    path = os.path.join(STILLS, f"{name}.png")
    return os.path.exists(path) and pictures.small(open(path, "rb").read(), pictures.WIDE)


def lately(account, name, topic):
    """As many above their usual number as below it, and one that everybody saw."""
    dice, now, code, usual = random.Random(name + account.platform), fields.Datetime.now(), account.platform, account.median_views
    about = "xhs" if code == "xhs" else topic if topic in LINES else "Beauty"
    lines = [line.strip() for line in LINES[about].split("|")]
    link = {"instagram": "https://www.instagram.com/p/{}/", "tiktok": f"https://www.tiktok.com/@{account.handle}/video/{{}}", "youtube": "https://www.youtube.com/watch?v={}", "xhs": "https://www.xiaohongshu.com/explore/{}"}[code]
    most, other = {"instagram": ("reel", "photo"), "youtube": ("reel", "video"), "xhs": ("photo", "video")}.get(code, ("reel", "reel"))
    times = [1, dice.uniform(4, 13)] + [dice.uniform(1.03, 1.9) for _ in range(8)] + [dice.uniform(.45, .97) for _ in range(9)]
    dice.shuffle(lines)
    dice.shuffle(times)
    ever, years = MADE.get(name, (dice.randrange(60, 240), dice.uniform(1.5, 5)))
    ever = ever * 8 // 5 if code == "tiktok" and name in MADE else ever
    posts, made, at = [], 0, now - timedelta(hours=dice.randrange(5, 40))
    while made < ever:
        i, kind = len(posts), other if len(posts) % 5 == 2 else most
        made += kind == most or code in ("tiktok", "xhs")
        younger = 1 - .8 * min((now - at).days / 365 / years, 1)  # fewer people watched when they started
        views = round(usual * (times.pop() if times and kind == "reel" else dice.uniform(.3, 1.6) * younger) * (.45 if kind == "video" else 1)) if code != "xhs" and kind != "photo" else 0
        likes = round(views * dice.uniform(.05, .09)) if views else round(account.followers * dice.uniform(.02, .06))
        posts.append({"external_id": f"{account.id}x{i}", "url": link.format(f"{account.id}x{i}"), "posted_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "caption": lines[i % len(lines)], "kind": kind,
                      "views": views, "likes": likes, "comments": likes // 40, "shares": likes // 30, "saves": likes // 9})
        at -= timedelta(days=dice.uniform(.8, 2.6) if i < 40 else dice.uniform(.5, 1.5) * years * 365 / ever * (1 if most == other or code == "xhs" else .8))
    usual_of = lambda key: sorted(p[key] for p in posts[:15])[7]  # noqa: E731
    env["kol.content"]._store(account, posts[:24])
    account.write({"posts_count": len(posts), "avg_likes": usual_of("likes"), "avg_comments": usual_of("comments"), "last_post_at": account.content_ids[:1].posted_at, "growth_30d": round(dice.uniform(.4, 5.2), 1),
                   "posts_30d": len(account.content_ids.filtered(lambda p: p.posted_at > now - timedelta(days=30)))})
    if code in ("instagram", "youtube"):
        account._count_in(posts)
    for ago in range(56, -1, -7):
        env["kol.metric.snapshot"].create({"account_id": account.id, "source": "public", "followers": round(account.followers * (1 - account.growth_30d / 100 * ago / 30)), "captured_at": now - timedelta(days=ago, minutes=5)})


def hang(who, topic):
    """Their photo, and a drawing for every post that can hang on their page. What hangs there first, four of what they mainly make and the others in turn, has no drawing twice."""
    accounts = who.kol_account_ids.filtered("content_ids")
    main, *others = [[same(r["url"]) for r in s["best"]] for a in who._page()["accounts"] for s in a["shelves"] if s["best"]]
    needs = {post: account for account in accounts for post in account._needs()}
    kinds = {account: HUNG["xhs" if account.platform == "xhs" else topic if topic in LINES else "Beauty"].split() for account in accounts}
    covers = [(needs[post], post, f"cover-{kinds[needs[post]][i % len(kinds[needs[post]])]}") for i, post in enumerate(dict.fromkeys([*main[:4], *(post for row in zip(*others) for post in row), *needs]))]
    for account, post, file in [*((account, FACE, f"photo-{PHOTO.get(who.name.split()[0], 'aisyah')}") for account in accounts), *covers]:
        if picture := copy_of(file):
            env["kol.cover"].create({"account_id": account.id, "post": post, "picture": base64.b64encode(picture[0]), "wide": picture[1], "high": picture[2]})
    accounts.covers_on = today


for name, _city, niches, _accounts in PEOPLE:
    for account in WHO[name].kol_account_ids.filtered(lambda a: a.platform != "facebook"):
        lately(account, name, niches.split(",")[0])
    if WHO[name].kol_account_ids.content_ids:
        hang(WHO[name], niches.split(",")[0])


def bank(who, n):
    """IC and bank details, made up."""
    env["res.partner.bank"].create({"partner_id": who.id, "acc_number": f"51401234{n:04d}", "bank_id": BANK.id, "acc_holder_name": who.name})
    who.write({"kol_legal_name": who.name, "kol_ic_number": f"90010100{n:04d}", "kol_details_received_at": fields.Datetime.now()})


for i, who in enumerate(WHO.values()):
    login(who, who.email)
    if i % 4 != 1:
        bank(who, i + 11)

# ---------------------------------------------------------------- the brand's campaigns, one at every step
BRIEF = {"brief": "A vitamin C serum for women 20 to 35 with dull skin. Halal certified, sold on Shopee and in Watsons.", "must_do": "Tag @lumi.my and use #GlowWithLumi. Say it's in Watsons.", "must_not": "No medical claims.",
         "platform_ids": [(6, 0, env["kol.platform"].search([("code", "in", ("instagram", "tiktok", "xhs"))]).ids)]}
MAIN, REVIEWERS = ("m", "Main creators", 3, "mid"), ("r", "Reviewers", 5, "small")
LAUNCH = [("m", "Teaser", "story", 2, 5, 8, {"words": "Show the box, not the product. Say when it's out."}), ("m", "Launch", "tiktok", 1, 13, 18, {"draft": True, "words": "First use, on camera."}),
          ("r", "Reviews", "note", 1, 17, 30, {"words": "An honest review after a week of use."}), ("m", "Last call", "story", 1, 32, 34, {})]


def camp(name, budget, rows, stages, **values):
    made = draw(budget=budget, rows=rows, stages=stages, product_name=name, **{**BRIEF, **values})
    made.name = name
    return made


def offers(campaign):
    return campaign.booking_ids.filtered(lambda b: b.state == "offered")._packs()


def file(name):
    with open(os.path.join(STILLS, f"{name}.png"), "rb") as f:
        return f.read()


# finished, with a report
balm = camp("Cleansing Balm", 9600, [("m", "Creators", 0, "any")], [("m", "Post", "any", 1, 4, 12)], brief="A melting balm that takes off waterproof make-up. Sold in Guardian.")
pay(balm)
for pack in offers(balm):
    pack[:1].action_kol_accept()
days(balm, 6)
for b in balm.booking_ids.filtered(lambda b: b.state == "approved"):
    post(b, views=random.randint(9000, 42000))
days(balm, 12)
for b in balm.booking_ids:
    results(b)
days(balm, 10)

# running: a teaser that is over, a launch that is up, reviews to come, products on their way, and people who talk
SHIPPED = [(row, name, what, count, start + 3, end + 3, more) for row, name, what, count, start, end, more in LAUNCH]  # a parcel needs a few days
sun = camp("Mineral Sunscreen", 20000, [MAIN, REVIEWERS], SHIPPED, delivery="ship", brief="A light sunscreen for daily use, SPF 50. No white cast. Sold on Shopee and in Watsons.", **Campaign._ad_choice("30"))
pay(sun)
for pack in offers(sun):
    pack[:1].action_kol_accept()
main = [p._by_date() for p in sun.booking_ids.filtered(lambda b: b.state == "approved")._packs() if len(p) > 1]
for named in [p for p in main if p.partner_id.name == "Aisyah Rahman"]:  # the second one: it's her name on the screenshot that comes in later
    main.remove(named)
    main.insert(1, named)
rest = [p for p in sun.booking_ids.filtered(lambda b: b.state == "approved")._packs() if len(p) == 1]
for pack in main:
    pack[0]._parcel_booking()._ship("Pos Laju", f"ERC{random.randint(10**8, 10**9 - 1)}MY")
days(sun, 3)
for pack in main:
    pack[0]._parcel_booking()._got()
for pack in rest[:2]:
    pack[0]._parcel_booking()._ship("J&T Express", f"6300{random.randint(10**8, 10**9 - 1)}")
days(sun, 6)
for pack in main:
    for _n in range(2):
        post(pack[0], views=random.randint(3000, 9000))
days(sun, 2)
main[0][1]._send_draft("", "Morning routine in three steps. #GlowWithLumi", [("morning-routine.png", "image/png", file("draft-1"))])
main[1][1]._send_draft("", "I open with the texture, then the price at the end.", [("texture-first.png", "image/png", file("draft-2"))])
main[1][1].draft_ids._answer(True)
main[0][0]._say("brand", "Hi! Love the teaser. Could you show the SPF number close up in the next one?")
main[0][0]._say("creator", "Sure, I'll open with it. Do you want the price in the video too?")
main[0][0]._say("brand", "Yes please, at the end. It's RM 49 at Watsons.")
main[2][0]._say("brand", "Hi! Please film it outdoors if you can, the texture looks best in daylight.")

# just paid: some said yes, some still have it, and one asks something first
lip = camp("Lip Oil", 6500, [("m", "Creators", 0, "any")], [("m", "Post", "any", 1, 6, 16)], hide_brand=True, brief="A lip oil with a tint that lasts through lunch. Four shades, sold on Shopee.")
pay(lip)
waiting = offers(lip)
for pack in waiting[: max(1, len(waiting) // 2)]:
    pack[:1].action_kol_accept()
asker = offers(lip)[0][:1]
lip._ask(asker.partner_id, "Can I film it with my sister? We often do lip colours together.")

# a draft to come
mask = camp("Night Mask", 4200, [("m", "Creators", 0, "any")], [("m", "Post", "tiktok", 1, 11, 18, {"draft": True, "words": "Your evening routine, with the mask as the last step."})], brief="An overnight mask with rice water, for tired skin. Sold in Guardian.")
pay(mask)
for pack in offers(mask):
    pack[:1].action_kol_accept()

# a plan that isn't paid yet, with people who asked for the job at their own price
plan = camp("Glow Serum 30ml", 16000, [MAIN, REVIEWERS], LAUNCH, hide_brand=True, open_deal=True)
asked = [w for w in WHO.values() if w.name not in NOT_KNOWN and w not in plan.booking_ids.partner_id and plan in [c for c, _good in Campaign._deals_for(w)]]
for who, price, note in zip(asked, (650, 340), ("I've used vitamin C for two years and can show my own before and after.", "My followers ask me about serums every week.")):
    plan._pitch(who, price, note)
try:
    plan._wish("https://www.instagram.com/dr.lynnskin/")
except UserError as exc:
    print("  no wish:", exc.args[0])

# ---------------------------------------------------------------- the brand's own creators, from its Excel
import openpyxl  # noqa: E402

book = openpyxl.Workbook()
sheet = book.active
sheet.append(["Name", "Instagram", "TikTok", "Followers", "Fee (RM)", "Phone", "Email", "Niche", "Notes"])
OWN = [("Balqis Amira", "balqis.amira", "balqis.amira", 38200, 650, "012-334 1200", "balqis@example.com", "Beauty", "Great with skincare"), ("Ryan Teh", "ryanmakan", "", 21400, 480, "016-220 8841", "ryan@example.com", "Food", ""),
       ("Kirthana Devi", "kirthanadevi", "kirthanadevi", 55900, 900, "017-551 2098", "kirthana@example.com", "Beauty", "Tamil and English"), ("Mia Sofia", "miasofia", "miasofia.my", 17300, 350, "011-2098 7741", "mia@example.com", "Lifestyle", "Raya campaign 2026"),
       ("Hui Min", "huimin.daily", "", 26800, 550, "012-998 1043", "huimin@example.com", "Beauty", ""), ("Arif Danish", "", "arifdanish", 74100, 1100, "013-448 2210", "arif@example.com", "Fitness", "Gym sets")]
for row in OWN:
    sheet.append(list(row))
data = io.BytesIO()
book.save(data)
env["kol.brand.sheet"]._open(brand, "Our creators.xlsx", data.getvalue())._add_all()
mine = env["kol.brand.creator"].search([("brand_id", "=", brand.id)])
for n, link in enumerate(mine):
    for account in link.account_ids:
        account.write({"followers": account.followers or 20000, "median_views": random.randint(6000, 30000), "engagement_rate": round(random.uniform(3, 8), 1), "last_tracked": fields.Datetime.now()})
    link.write({"state": ("joined", "joined", "invited", "listed", "joined", "listed")[n % 6], "tags": ("Ambassador", "Raya 2026", "Ambassador, Gifted", "", "Gifted", "")[n % 6],
                "joined_at": fields.Datetime.now() if n % 6 in (0, 1, 4) else False, "invited_at": fields.Datetime.now() if n % 6 != 3 else False})

# ---------------------------------------------------------------- an agency with three brands
north = Partner.create({"name": "Northstar Media", "is_company": True, "is_brand": True, "email": "mei@northstar.example"})
if "brand_kind" in Partner._fields:
    north.brand_kind = "agency"
mei = Partner.create({"name": "Mei Tan", "parent_id": north.id, "email": "mei@northstar.example"})
login(mei, "mei@northstar.example")
adam = login(Partner.create({"name": "Adam Lim", "parent_id": north.id, "email": "adam@northstar.example"}), "adam@northstar.example")
House = env["kol.house"]
kopi = House.create({"company_id": north.id, "name": "Kopi Kita", "must_do": "Tag @kopikita.my", "website": "kopikita.example"})
zelora = House.create({"company_id": north.id, "name": "Zelora", "must_do": "Tag @zelora.my", "must_not": "No medical claims", "avoid_brands": "CeraVe, Cetaphil"})
House.create({"company_id": north.id, "name": "Batik Boutique", "website": "batikboutique.example"})
kopi.user_ids = [(4, adam.id)]
camp("Barrier Cream", 9000, [("m", "Creators", 0, "any")], [("m", "Post", "any", 1, 9, 18)], client_id=mei.id, house_id=zelora.id, brief="A ceramide cream for dry skin, for women 25 to 40. Sold in Watsons.")

# ---------------------------------------------------------------- a campaign the team runs by hand
cafe = Partner.create({"name": "Kopi Lane", "is_company": True, "email": "ops@kopilane.example"})
hand = Campaign.create({"name": "New outlet, Bangsar", "client_id": cafe.id, "brief": "Come by for breakfast and show the coffee.", "budget": 9000, "start_date": day(-2), "end_date": day(9), "platform_ids": [(6, 0, env["kol.platform"].search([("code", "=", "tiktok")]).ids)]})
for name in ("Siti Nabila", "Danial Hakim"):
    Booking.create({"campaign_id": hand.id, "partner_id": WHO[name].id, "account_id": WHO[name].kol_account_ids[0].id, "proposed_rate": 800, "client_price": 1100, "deliverables": "1 video"})
hand.action_propose()
hand.booking_ids.action_client_approve()
hand.action_client_approved()
hand.action_start()
hand.booking_ids[0]._confirm_yes()
raya = Campaign.with_user(aina).create({"name": "Raya Open House", "client_id": cafe.id, "brief": "Show the set for six at home, with friends or family. It can be ordered until two days before.", "budget": 6000, "start_date": day(20), "end_date": day(32),
                                        "platform_ids": [(6, 0, env["kol.platform"].search([("code", "in", ("tiktok", "instagram"))]).ids)], "niche_ids": [(6, 0, [NICHES["Food"], NICHES["Lifestyle"]])]})
for name, fee, work in (("Siti Nabila", 730, "1 TikTok video"), ("Fatin Adlina", 550, "1 TikTok video"), ("Danial Hakim", 1900, "1 TikTok video, 2 Stories"), ("Kavitha Nair", 980, "1 Reel")):
    job = Booking.create({"campaign_id": raya.id, "partner_id": WHO[name].id, "account_id": WHO[name].kol_account_ids[0].id, "proposed_rate": fee, "deliverables": work})
    job.client_price = job._with_markup(fee)
raya._rank_roster(explain=False)
raya.action_propose()
raya._client_says({raya._client_key(b) for b in raya.booking_ids if b.partner_id != WHO["Kavitha Nair"]}, "Farid Osman", "Can Danial post in the last week, when people order?")

# ---------------------------------------------------------------- the launch goes up, one creator is late with a teaser's numbers, and something goes wrong
days(sun, 5)
for pack in main[:2]:
    post(pack[1], views=random.randint(20000, 60000))
days(sun, 2)
main[2][1]._send_draft("", "Me at the beach at noon, no white cast.", [("at-noon.png", "image/png", file("draft-3"))])  # the brand has until tomorrow
days(sun, 2)
main[1][1].post_ids[:1]._give_code("#v2aB3cD4eF5gH6iJ7kL8mN9==")
for one in main[1][0].post_ids.filtered(lambda p: p._waits_for_creator()):
    env["kol.submission"].with_context(kol_no_autoread=True).create({"booking_id": main[1][0].id, "post_id": one.id, "views": one.views, "reach": one.views // 2, "likes": one.likes, "ai_confidence": "high"})._approve()
main[0][1]._report("brand", "wrong", "The video doesn't show the SPF number, and we agreed on that.")

# ---------------------------------------------------------------- lists, and what waits for the team
Roster = env["kol.roster"]
lists = Roster.create([{"company_id": brand.id, "name": "Skincare regulars", "partner_ids": [(6, 0, (sun | balm).booking_ids.partner_id[:5].ids)]}, {"company_id": False, "name": "Beauty, under RM 1,000", "partner_ids": [(6, 0, [WHO[n].id for n in ("Sara Iman", "Kavitha Nair", "Fatin Adlina", "Grace Lim")])]}])
for name, handle, platform, followers, views, price, city in (("Alya Batrisyia", "alya.glow", "tiktok", 38200, 14500, 650, "Shah Alam"), ("Ben Ooi", "benmakan", "instagram", 21400, 8900, 480, "Ipoh"), ("Shalini Raj", "shaliniraj", "tiktok", 55900, 19800, 900, "Penang")):
    new = Partner.create({"name": name, "is_kol": True, "kol_stage": "prospect", "kol_application": "new", "email": f"{handle.replace('.', '')}@example.com", "kol_location": city, "kol_niche_ids": [(6, 0, [NICHES["Beauty" if platform == "tiktok" else "Food"]])]})
    theirs = env["kol.account"].create({"partner_id": new.id, "platform": platform, "handle": handle, "followers": followers, "median_views": views, "engagement_rate": 5.2, "last_tracked": fields.Datetime.now()})
    lately(theirs, name, "Beauty" if platform == "tiktok" else "Food")
    hang(new, "Beauty" if platform == "tiktok" else "Food")
    env["kol.rate"].create({"partner_id": new.id, "platform": platform, "content_format": "Video" if platform == "tiktok" else "Reel", "price": price})
login(Partner.search([("name", "=", "Alya Batrisyia")]), "alyaglow@example.com")
found = env["kol.talent.search"]._add({"platform": "tiktok", "handle": "nadia.skin", "external_id": "", "name": "Nadia Zulkifli", "url": "https://www.tiktok.com/@nadia.skin", "followers": 18400, "bio": "Skincare murah tapi power"}, "Search: skincare")
nadia = found if found._name == "res.partner" else found.partner_id
nadia.write({"kol_niche_ids": [(6, 0, [NICHES["Beauty"]])], "kol_language_ids": [(6, 0, [TONGUES["Malay"]])], "kol_location": "Shah Alam"})
nadia.kol_account_ids[:1].write({"followers": 18400, "median_views": 9200, "engagement_rate": 6.4, "last_tracked": fields.Datetime.now()})
nadia.kol_account_ids[:1]._keep_about({"bio": "Skincare murah tapi power. Collab: nadia.skin@example.com | WhatsApp 013-222 3344 | IG: @nadia.skin | linktr.ee/nadiaskin"})
doubt = main[1][1].post_ids[:1]
doubt.write({"views": 56906, "likes": 2845, "comments": 58, "shares": 109, "saves": 377})
seen = {"views": 65906, "reach": 51240, "likes": 2845, "comments": 61, "shares": 118, "saves": 402}
upload = env["kol.submission"].with_context(kol_no_autoread=True).create({"booking_id": main[1][1].id, "post_id": doubt.id, **seen, "ai_confidence": "high"})
upload.attachment_ids = [(6, 0, env["ir.attachment"].create({"name": "insights.png", "raw": file("insights"), "mimetype": "image/png", "res_model": "kol.submission", "res_id": upload.id}).ids)]
upload.write({"state": "review", "check_notes": "\n".join(upload._run_checks({**seen, "confidence": "high", "account_name": "aisyahrahman"}))})
for c in (balm, sun):
    c._ensure_report_token()

# ---------------------------------------------------------------- a LIVE and a sale with a share of what is sold, and videos the brand posts itself
SHARE = Campaign._deal_choice({"sales": "10"})
live = camp("Payday Bundle", 5200, [("m", "Creators", 2, "any")], [("m", "LIVE", "live", 1, 5, 7, {"length": "h1", "words": "Show all three, then the price with your code."})], brief="Three of our best sellers in one box, for one payday weekend. Sold on Shopee and TikTok Shop.", **SHARE)
sale = camp("Year-end Sale", 5200, [("m", "Creators", 3, "any")], [("m", "Post", "tiktok", 1, 4, 9, {"words": "Your three favourites, and your code at the end."})], brief="30% off everything for the last week of the year, on Shopee and in our own shop.", **SHARE)
clips = camp("Body Wash", 3600, [("m", "Creators", 3, "any")], [("m", "Videos", "clip", 1, 7, 17, {"words": "Your shower shelf, the foam up close, then how your skin feels."})], brief="A gentle body wash with oat milk, for the whole family. Sold in Guardian.")
for c in (live, sale, clips):
    pay(c)
    for pack in offers(c):
        pack[:1].action_kol_accept()
sale._save_codes(sale._suggest_codes())
days(live, 5)
days(sale, 9)
for one, sold in zip(sale._sellers(), (2480.0, 1315.5, 890.0)):
    post(one, views=random.randint(12000, 48000))
    sale._save_sales({one.id: sold})
days(clips, 8)
films = clips.booking_ids.filtered(lambda b: b.state == "approved")
films[0]._send_draft("", "Foam first, then the shelf. 28 seconds.", [("body-wash.png", "image/png", file("draft-2"))])
films[0].draft_ids._answer(True)
films[1]._send_draft("", "I filmed it with my daughter's towel in the background, hope that's fine!", [("shower-shelf.png", "image/png", file("draft-3"))])
ready = balm.booking_ids.filtered(lambda b: b.state == "billed")
run = env["kol.payout"].with_user(aina)._prepare(ready[-3:])  # waits for the other manager
practice = Campaign.with_user(aina)._practice_start("Glow Serum 30ml", 8000, "once")
for _step in ("the brand pays", "creators answer"):
    practice._practice_step()
for model in ("kol.post", "kol.account"):  # these links don't lead anywhere
    env[model].search([("last_error", "!=", False)]).write({"last_error": False})

for who in (farah, Users.search([("login", "=", "mei@northstar.example")])):  # they were here today
    env["res.users.log"].with_user(who).sudo().create({})

# ---------------------------------------------------------------- who everybody is: most passed by themselves, two wait for a manager, one is asked again, one is halfway and one hasn't begun
from odoo.addons.ittify_kol.services import vault  # noqa: E402

Identity, rng = env["kol.identity"], random.Random(3)
LOOKING, PHOTOS, AGAIN, HALFWAY, NOT_YET = (WHO[n] for n in NOT_KNOWN)


def number_of(who):
    return f"90010100{list(WHO.values()).index(who) + 11:04d}"


def check(who, state, days_ago, parts=None, look=(), stills="", **more):
    """One identity check, the way it is after the computer has looked."""
    named = {"name": who.name, "number": number_of(who), "typed_name": who.name, "typed_number": number_of(who)}
    then = fields.Datetime.now() - timedelta(days=days_ago, hours=rng.randint(1, 7))
    made = Identity.create({"partner_id": who.id, "state": state, "sent_on": then, "tries": 1, "score": min(parts.values()) if parts else 0, "parts": parts, "look": list(look), "read_locked": vault.lock(json.dumps(named)),
                            "found": {"kind": "ic", "front": {"kind": "ic"}, "back": {}, "live": {}}, **({"decided_on": then} if state != "review" else {}), **more})
    for what in ("front", "back", "portrait", "best", "straight", "up", "down", "left", "again") if stills else ():
        path = os.path.join(STILLS, f"{stills}-{what}.png")
        if os.path.exists(path):
            env["kol.identity.picture"]._keep(made, what, small(path))
    if state == "passed":
        who.write({"kol_identity_id": made.id, "kol_known_on": then.date(), "kol_legal_name": who.name, "kol_ic_number": number_of(who)})
    return made


def small(path):
    from PIL import Image
    out, image = io.BytesIO(), Image.open(path).convert("RGB")
    image.thumbnail((1200, 1200))
    image.save(out, "JPEG", quality=90)
    return out.getvalue()


params.set_param("ittify_kol.identity_engine", "ok")
nurin = main[0].partner_id
for n, who in enumerate(w for w in WHO.values() if w not in (LOOKING | PHOTOS | AGAIN | HALFWAY | NOT_YET)):
    sure = {"match": rng.randint(84, 99), "person": rng.randint(88, 100), "card": rng.randint(86, 100)}
    by = {"how": "auto"} if n % 7 != 3 else {"how": "team", "decided_by": aina.id}
    check(who, "passed", 3 + n, sure if by["how"] == "auto" else {**sure, "match": 74 - n}, stills="nurin" if who == nurin else "", **by)
looking = check(LOOKING, "review", 0, {"match": 71, "person": 96, "card": 93}, ["match"], "vivian")
check(PHOTOS, "review", 1, {"match": 88, "person": 50, "card": 90}, ["still"])
check(AGAIN, "again", 1, {"match": 82, "person": 94, "card": 41}, ["front_shine"], how="team", decided_by=aina.id, said="Light shines on the number. Please take the front again.")
for who in (LOOKING, PHOTOS, AGAIN, HALFWAY, NOT_YET):
    who.write({"kol_legal_name": False, "kol_ic_number": False})
Identity.with_user(Users.search([("login", "=", HALFWAY.email)])).sudo()._begin(HALFWAY)
nurin.kol_identity_id.agreement_id = env["kol.agreement"]._sign("identity", nurin, "Checking who you are", Identity._words(), env["kol.terms"]._now("privacy", lang="en_US"))

# ---------------------------------------------------------------- where everything is, for shots.py
open_offer = next((p for p in offers(lip) if p.partner_id != asker.partner_id and p[:1].account_id.platform == "tiktok"), offers(lip)[0])[:1]
IDS = {**{name: c.id for name, c in (("balm", balm), ("sun", sun), ("lip", lip), ("plan", plan), ("hand", hand), ("live", live), ("sale", sale), ("clips", clips), ("raya", raya), ("practice", practice))}, "client": f"/shortlist/{raya.shortlist_token}", "applied": Partner.search([("name", "=", "Shalini Raj")], limit=1).id, "asker": asker.id, "offer": open_offer.id, "yes": lip.booking_ids.filtered(lambda b: b.state == "approved")[:1].id,
       **{f"{part}_{n}": b.id for part, pack in zip(("nurin", "aisyah", "jasmine"), main) for n, b in enumerate(pack, 1)}, "parcel": rest[0][:1].id, "case": env["kol.case"].search([], limit=1).id,
       "own": mine[:1].id, "invited": mine.filtered(lambda l: l.state == "invited")[:1].id, "zelora": zelora.id, "adam": adam.id, "last_call": main[0][2].stage_id.id, "reviews": rest[0][:1].stage_id.id, "nadia": nadia.id, "list": f"/brand/creators/lists/{lists[0].id}", "roster": lists[1].id, "run": run.id,
       "report": f"/report/{balm.report_token}", "going": f"/report/{sun.report_token}", "goes_live": live._sellers()[:1].id, "seller": sale._sellers()[:1].id, "film": films[2:3].id, "aisyah": main[1].partner_id.id, "brand": brand.id, "page": f"/shortlist/creator/{WHO['Aisyah Rahman']._page_share()}", "book": f"/brand/card/{WHO['Aisyah Rahman']._page_share()}?book=1", "card": "" if REST else f"/card/{WHO['Aisyah Rahman']._page_share(own=True)}", "draft": mask.booking_ids.filtered(lambda b: b.state == "approved")[:1].id, "agreement": env["kol.agreement"].search([("partner_id", "=", main[1].partner_id.id)], limit=1).id,
       "looking": looking.id,
       "logins": {"new": "alyaglow@example.com", "halfway": HALFWAY.email, "not_yet": NOT_YET.email, "dealer": asked[2].email, "pitcher": asked[0].email, "draft": mask.booking_ids.filtered(lambda b: b.state == "approved")[:1].partner_id.email, "offer": open_offer.partner_id.email, "asker": asker.partner_id.email, "yes": lip.booking_ids.filtered(lambda b: b.state == "approved")[:1].partner_id.email,
                                                             "nurin": main[0].partner_id.email, "aisyah": main[1].partner_id.email, "jasmine": main[2].partner_id.email, "parcel": rest[0].partner_id.email, "goes_live": live._sellers()[:1].partner_id.email, "seller": sale._sellers()[:1].partner_id.email, "film": films[2:3].partner_id.email}}
unknown = {who.email for who in (LOOKING, PHOTOS, AGAIN)} | {HALFWAY.email, NOT_YET.email}
unknown &= {login for key, login in IDS["logins"].items() if key not in ("halfway", "not_yet")}
assert not unknown, f"they have a page in the pictures, so they have to be known: {unknown}"
with open(os.path.join(ROOT, f"design/handbook/out/ids{'-rest' if REST else ''}.json"), "w") as f:
    json.dump(IDS, f, indent=1)
(sun | balm | live | sale | clips).booking_ids.write({"free_until": fields.Datetime.now() - timedelta(days=9)})  # days() moves dates, not this moment
print("asked for the job:", asked[:4], "| made:", IDS)
done()
