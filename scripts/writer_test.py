"""Help with writing: a brief from a link, an old brief or notes, and scripts for each stage, with a stand-in for Claude and for a shop. Run it in an Odoo shell on a TEST database, with
no server running on it:

    odoo shell -d test --no-http < scripts/writer_test.py

What it plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import gzip
import os

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.services import ai, makes, shop, writer  # noqa: E402

RULES = {"look_hours": "24", "default_markup": "30", "service_tax": "0", "anthropic_api_key": ""}
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
for key, value in RULES.items():
    params.set_param(f"ittify_kol.{key}", value)
Paste, Script, App = env["kol.paste"], env["kol.script"], env["kol.mcp"]
PAGE = """<html><head><title>Glow Serum 30ml | Lumi Beauty</title><meta property="og:site_name" content="Lumi Beauty">
<script type="application/ld+json">{"@type": "Product", "name": "Glow Serum 30ml", "description": "<p>A 15% vitamin C serum for dull skin.</p> Halal certified &amp; made in Malaysia."}</script></head>
<body><nav>Home Cart</nav><main><h1>Glow Serum</h1><p>Use it in the morning, under sunscreen.</p></main></body></html>"""


class Shop(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        where = self.path.split("?")[0]
        if where in ("/moved", "/round"):
            self.send_response(302)
            self.send_header("Location", "/serum" if where == "/moved" else "/round")
            self.end_headers()
            return
        body, kind = {"/serum": (PAGE.encode(), "text/html; charset=utf-8"), "/packed": (gzip.compress(PAGE.encode()), "text/html"), "/bomb": (gzip.compress(b"<title>x</title>" + b" " * 60_000_000), "text/html"),
                      "/empty": (b"<html><body><div id=app></div></body></html>", "text/html"), "/file": (b"%PDF", "application/pdf")}.get(where, (b"gone", "text/plain"))
        self.send_response(200 if where in ("/serum", "/packed", "/bomb", "/empty", "/file") else 404)
        self.send_header("Content-Type", kind)
        if where in ("/packed", "/bomb"):
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


stall = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shop)
threading.Thread(target=stall.serve_forever, daemon=True).start()
home, private, real_open = f"http://127.0.0.1:{stall.server_port}", shop._private, shop._open


def login(partner, name):
    return env["res.users"].with_context(no_reset_password=True).create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})


def unread(link):
    try:
        shop.look(link)
    except shop.NotRead as exc:
        return str(exc)
    return ""


print("Links that aren't on the public internet")
for link in (home, "http://localhost/", "http://10.1.2.3/", "http://169.254.169.254/latest/meta-data", "http://[::1]/", "http://[::ffff:10.0.0.1]/", "http://[64:ff9b::a00:1]/", "http://[fd12::3]/", "file:///etc/passwd", "http://me:pw@example.com/", "http://example.com:5432/"):
    check(f"{link} isn't opened", unread(link) in ("not a public address", "not a web address", "no such address"), unread(link))

print("A product's page")
shop._private = lambda ip: False  # the stand-in is on this machine
urlsplit = shop.urlsplit
shop.urlsplit = lambda link: type("Here", (), {**{k: getattr(urlsplit(link), k) for k in ("scheme", "hostname", "path", "query", "username")}, "port": None})()  # any port, for the same reason
pool = shop.urllib3.HTTPConnectionPool
shop.urllib3.HTTPConnectionPool = lambda address, port, **more: pool("127.0.0.1", stall.server_port, **more)
found = shop.look(home + "/serum")
check("its name and what it says", found["product"] == "Glow Serum 30ml" and found["about"] == "A 15% vitamin C serum for dull skin. Halal certified & made in Malaysia.", found)
check("its words, without the menu", "under sunscreen" in found["text"] and "Cart" not in found["text"], found["text"])
check("after it moved, and packed", shop.look(home + "/moved")["product"] == shop.look(home + "/packed")["product"] == "Glow Serum 30ml")
check("one that unpacks to 60 MB is cut", unread(home + "/bomb") == "has nothing to read")
check("nothing on it, not a page, in circles, or gone", [unread(home + p) for p in ("/empty", "/file", "/round", "/no")] == ["has nothing to read", "isn't a web page", "sent us in circles", "answered 404"], [unread(home + p) for p in ("/empty", "/file", "/round", "/no")])

print("A brief that starts from something")
farah = login(person, "farah.writer")
paste = Paste._start(farah, home + "/serum")
check("a link fills in the form", paste.state == "ready" and paste._form()["product"] == "Glow Serum 30ml" and "vitamin C" in paste._form()["description"] and paste._form()["product_url"] == home + "/serum", (paste.state, paste.found))
lost = Paste._start(farah, home + "/empty")
check("one that can't be read says so, and keeps the link", lost.state == "failed" and lost._form()["product"] == "" and lost._form()["product_url"], (lost.state, lost.found))
notes = Paste._start(farah, "Kopi Gula Apong\nCold brew with Sarawak palm sugar, for people who buy coffee every day.")
check("notes: the first line is the product", notes._form()["product"] == "Kopi Gula Apong" and notes._form()["description"].startswith("Cold brew"), notes.found)
old = Paste._start(farah, "Product: Kopi Gula Apong\nFor people who buy coffee every day, with Sarawak palm sugar.\nWajib: tag @kopikita.my\nPlatform: TikTok, IG\nBahasa: BM\nBajet: RM 8,000\nHubungi: 012-345 6789")
check("an old brief goes where it belongs", old._form()["product"] == "Kopi Gula Apong" and old._form()["must_do"] == "Tag @kopikita.my" and old._form()["budget"] == "8000", old.found)
check("creators won't read the budget or a phone number", old._form()["description"] == "For people who buy coffee every day, with Sarawak palm sugar.", old._form()["description"])
check("what can be ticked is ticked", set(env["kol.platform"].browse(old._ticks()["platforms"]).mapped("code")) == {"tiktok", "instagram"} and env["kol.language"].browse(old._ticks()["languages"]).mapped("name") == ["Malay"], old._ticks())
long = Paste._start(farah, "We sell a cold brew with Sarawak palm sugar, and want people who buy coffee every day to try it.\nSee www.apong.my")
check("without a short one, everything is what it is", long._form()["product"] == "" and long._form()["description"].startswith("We sell") and long.link == "https://www.apong.my", (long.found, long.link))
refused("nothing isn't a brief", Paste._start, farah, " ")
params.set_param("ittify_kol.anthropic_api_key", "sk-test")
asked, answers, call = [], [], ai._call


def claude(env, system, content, effort="low"):
    asked.append((system, content[0]["text"] if isinstance(content, list) else content))
    said = answers.pop(0)
    if isinstance(said, Exception):
        raise said
    return said


ai._call = claude
answers.append({"product": "Glow Serum 30ml", "description": "A vitamin C serum for dull skin. Halal certified.", "must_do": "Tag @lumi.my", "must_not": "", "teaser": "A vitamin C serum for dull skin", "extra": "no"})
smart = Paste._start(farah, home + "/serum")
check("with Claude the rules come too", smart._form()["must_do"] == "Tag @lumi.my" and smart._form()["teaser"] and "extra" not in smart.found, smart.found)
check("it reads the page's words", "under sunscreen" in asked[-1][1])
answers.append({"product": "Kopi Gula Apong", "description": "A cold brew with palm sugar. The budget is RM 8,000. Call 012-345 6789.", "must_do": "", "must_not": "", "teaser": ""})
both = Paste._start(farah, "Kopi Gula Apong\nWajib: tag @kopikita.my\nBajet: RM 8,000")
check("Claude writes, the labels still count, and the money stays out", both._form()["description"] == "A cold brew with palm sugar." and both._form()["must_do"] == "Tag @kopikita.my" and both._form()["budget"] == "8000", both.found)
answers.append(ai.AIError("busy"))
check("and when it's busy, the page's own are there", Paste._start(farah, home + "/serum")._form()["product"] == "Glow Serum 30ml")
shop.urlsplit, shop.urllib3.HTTPConnectionPool, shop._private = urlsplit, pool, private
params.set_param("ittify_kol.anthropic_api_key", "")

print("What to show, and when")
for make in makes.MAKES:
    for length in (False, *makes.LONG[make]):
        texts = {lang: writer.outline(make, length, lang, "Glow Serum", "Beauty", "traffic", "Tag @lumi.my", "No claims") for lang in writer.LANGS}
        good = all("{p}" not in t and len(writer.parts(t)) >= 3 and all(head for head, _what in writer.parts(t)) and "@lumi.my" in t for t in texts.values()) and len(set(texts.values())) == 3
        if not good:
            check(f"{make} {length}", False, texts)
check("every kind and length has one in three languages", not bad)
check("every turn opens another way", len({writer.outline("tiktok", "s30", "en_US", "Glow Serum", "Beauty", turn=i).split("\n\n")[0] for i in range(5)}) == 5)
check("one Story is one, three are three", [len([h for h, _w in writer.parts(writer.outline("story", False, "en_US", "Glow Serum", qty=q)) if h.startswith("Story")]) for q in (1, 2, 3)] == [1, 2, 3])
check("somebody's own idea is where it starts", writer.outline("tiktok", "s15", "en_US", "Glow Serum", idea="A morning before work").split("\n")[1].startswith("A morning before work. "))
check("no space around a Chinese name", "涂上晨光精华，" in writer.outline("tiktok", "s30", "zh_CN", "晨光精华", "Beauty"))

print("A brand's scripts")
people = [creator(f"Script {i}", tiktok=(20_000, 1000), instagram=(18_000, 900), instagram_story=200) for i in range(3)]
users = {p: login(p, f"script{i}") for i, p in enumerate(people)}
c = draw(rows=[("m", "Main", 2, "mid")], stages=[("m", "Launch", "tiktok", 1, 6, 8, {"long": "s15"}), ("m", "Last call", "story", 1, 14, 15)], product_name="Glow Serum 30ml", name="Glow Serum 30ml", brief="A serum for dull skin.", must_do="Tag @lumi.my #Glow")
launch, last = c._script_stages()
one = c._new_script(launch, "ms_MY", "Pagi sebelum kerja")
check("it's there at once without Claude", one.state == "ready" and one.by == "outline" and one.text.startswith("Saat 0 hingga 3\nPagi sebelum kerja. "), one.text)
check("without the pack size in it", "30ml" not in one.text, one.text)
two = c._new_script(launch, "ms_MY")
two._give()
one._give()
check("creators get one for each stage and language", one.given and not two.given)
price = sum(c.booking_ids.mapped("client_price")[:1])
one._change(f"0 to 3 s\nYour skin, close up. We pay RM {price:,.0f}, call 012-345 6789.")
check("no price and no number gets through it", f"{price:,.0f}" not in one.text and "345" not in one.text and "close up" in one.text, one.text)
refused("an empty one isn't kept", one._change, "  ")
pay(c)
offer = c.booking_ids.filtered(lambda b: b.state == "offered")._packs()[0]
me = users[offer.partner_id]
app = App.with_user(me)
check("before a yes a creator's app has none of it", not app._call("my_offers", {}, True)["jobs"][0]["script_to_start_from"], app._call("my_offers", {}, True)["jobs"][0])
offer.action_kol_accept()
seen = {j["you_make"]: j["script_to_start_from"] for j in app._call("my_offers", {}, True)["jobs"]}
check("after it, the one of that stage", one.text in seen.values() and len([v for v in seen.values() if v]) == 1, seen)
check("in their language first", c.with_context(lang="ms_MY")._given(launch)[:1] == one)
for _i in range(8):
    c._new_script(launch, "en_US")
refused("ten are enough", c._new_script, launch, "en_US")

print("A creator's own")
own = c._new_script(last, "en_US", "In the car", offer.partner_id)
check("nobody else has it", own not in c._scripts(last) and own in c._scripts(last, offer.partner_id) and not c._scripts(last, people[0] if offer.partner_id != people[0] else people[1]))
own._give()
check("and it's never given to others", not own.given)
own._change("Story 1\nMe in the car. My number is 012-345 6789.")
check("what they write for themselves stays as it is", "345 6789" in own.text)

print("Written by Claude")
params.set_param("ittify_kol.anthropic_api_key", "sk-test")
answers.append({"title": "Three alarms", "beats": [{"when": "0 to 3 s", "show": "Your phone, three alarms", "say": "I get up at six for this"}, {"when": "3 to 20 s", "show": "The serum", "say": ""}, "rubbish"], "caption": "Six in the morning @lumi.my"})
c.script_ids.filtered(lambda s: s.stage_id == launch and not s.given).unlink()
clever = c.with_context(kol_no_ai=False)._new_script(launch, "en_US", "Mornings")
check("its beats become the same plain text", clever.by == "claude" and clever.title == "Three alarms" and [h for h, _w in clever._parts()] == ["0 to 3 s", "3 to 20 s", "Caption"], (clever.by, clever.text))
facts = asked[-1][1]
check("it reads the brief, and no money", "dull skin" in facts and "15 to 30 seconds" in facts and "RM" not in facts and f"{price:.0f}" not in facts, facts)
answers.append(ai.AIError("busy"))
check("when it's busy there is an outline", c.with_context(kol_no_ai=False)._new_script(launch, "en_US").by == "outline")
answers.append({"title": "For her", "beats": [{"when": "Story 1", "show": "Her", "say": "Hi"}], "caption": ""})
c.with_context(kol_no_ai=False)._new_script(last, "zh_CN", "", offer.partner_id)
check("for a creator it knows what they post about", "the_creator" in asked[-1][1] and offer.partner_id.name not in asked[-1][1] and "Beauty" in asked[-1][1], asked[-1][1])
ai._call = call
params.set_param("ittify_kol.anthropic_api_key", "")

print("Through an app, and leaving")
app = App.with_user(farah)
refused("it has to say which stage", app._call, "save_script", {"campaign_id": c.id, "text": "0 to 3 s\nThe box."}, True)
made = app._call("save_script", {"campaign_id": c.id, "stage": "last call", "text": "Story 1\nThe box. Call 012-345 6789", "language": "English"}, True)
check("a brand's app gives one to creators", "The box" in made["saved"] and "345" not in made["saved"] and c._given(last)[:1].text == made["saved"], made)
rival = login(Partner.create({"name": f"Rival {stamp}", "is_company": True, "is_brand": True, "email": f"rivalwriter{stamp}@example.com"}), "rival.writer")
refused("not for somebody else's campaign", App.with_user(rival)._call, "save_script", {"campaign_id": c.id, "stage": "Launch", "text": "0 to 3 s\nThe box."}, True)
sheets = {name: rows for name, _heads, rows in offer.partner_id._my_copy(me)}
check("their copy has their own scripts, not the brand's", len(sheets["Your scripts"]) == 2 and "The box" not in str(sheets["Your scripts"]), sheets["Your scripts"])
sheets = {name: rows for name, _heads, rows in person._my_copy(farah)}
check("the brand's has its own, not a creator's", "The box" in str(sheets["Your scripts"]) and "in the car" not in str(sheets["Your scripts"]))
env.flush_all()
env.cr.execute("UPDATE kol_paste SET create_date = now() - interval '2 days' WHERE id = %s", [paste.id])
env.invalidate_all()
Paste._gc()
check("what was pasted is gone after a day", not paste.exists() and notes.exists())

stall.shutdown()
for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
done()
