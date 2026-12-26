"""Showing who you are: what passes by itself, what goes to a person, what waits for it, and what is kept for how long. Run it in an Odoo shell on a TEST
database, with no server running on it:

    odoo shell -d test --no-http < scripts/identity_test.py

The engine that looks at pictures is played by a stand-in here, with the real rules (identity/score.py). How good the real one is with faces and cards says
design/identity/measure.py. It says "All good" at the end.
"""
import base64
import importlib.util
import json
import os
from collections import Counter

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.controllers.identity import NOTICED, dashed, written  # noqa: E402
from odoo.addons.ittify_kol.models import identity as model  # noqa: E402
from odoo.addons.ittify_kol.services import helper, vault  # noqa: E402

os.environ.setdefault("DATA_KEY", "a key for tests")
RULES = {"identity_when": "yes", "identity_pass": "80", "anthropic_api_key": ""}
rules = {k: params.get_param(f"ittify_kol.{k}") for k in RULES}
for key, value in RULES.items():
    params.set_param(f"ittify_kol.{key}", value)
found = importlib.util.spec_from_file_location("kol_score", os.path.join(get_module_path("ittify_kol"), "identity", "score.py"))
score = importlib.util.module_from_spec(found)
found.loader.exec_module(score)
Identity, Partner, Users = env["kol.identity"], env["res.partner"], env["res.users"]
PORTAL, MANAGER, STAFF = env.ref("base.group_portal").id, env.ref("ittify_kol.group_kol_manager").id, env.ref("ittify_kol.group_kol_staff").id
JPG = b"\xff\xd8\xff\xe0" + b"a picture " * 40
Identity.search([]).unlink()  # an earlier run left the same made-up faces and numbers
for field in ("kol_ic_mark", "kol_known_on"):
    Partner.with_context(active_test=False).search([(field, "!=", False)]).write({"kol_ic_number": False, "kol_known_on": False})


class Stand:
    """Answers like identity/engine.py. A picture says who is on it: JPG + b"|" + a letter; two pictures match when the letter is the same."""

    def __init__(self):
        self.here, self.card, self.face, self.asked, self.back = True, {}, {}, [], None

    def ready(self):
        return {"ok": self.here, "alone": True, "why": "" if self.here else "gone"}

    def picture(self, text):
        return base64.b64decode(text)

    def ask(self, do, images=(), **more):
        self.asked.append((do, more))
        if not self.here:
            raise self.NotHere("gone")
        whose = [i.rsplit(b"|", 1)[-1].decode() for i in images]
        if do == "front":
            card = {"kind": "mykad", "number": "900228145678", "sure": 1, "name": "NUR AISYAH BINTI MOHD", "sex": "F", "born": "1990-02-28", "odd": [], "heads": 3, "face": 150, "look": {"dots": 4, "colour": 40, "shine": 0, "light": 140}, "age": 36, **self.card}
            card["score"], card["say"] = score.card_part(card, None)
            return {"ok": True, "found": card, "kept": base64.b64encode(images[0]).decode(), "portrait": base64.b64encode(images[0]).decode(), "mark": whose[0] if card["face"] else ""}
        if do == "back":
            return {"ok": True, "found": {"number": self.card.get("number", "900228145678") if self.back is None else self.back, "look": {}}, "kept": ""}
        if do == "live":
            face = {"faces": len(images), "missed": [], "flat": 0.08, "one": 98, "real": 1.0, "two": False, "shut": 0, "light": 120, "sharp": 40, "wide": 200, **self.face}
            return {"ok": True, "found": face, "mark": whose[0], "best": base64.b64encode(images[0]).decode()}
        if do == "judge":
            front, me = more["front"], more["live_mark"]
            front["same_name"] = 1 if not more["name"] or more["name"].split()[0].upper() == front["name"].split()[0] else 0.2
            twin = next((who for who, mark in more["others"] if mark == me), None)
            score.PASS = more["passing"]
            return {"ok": True, "found": score.answer(score.card_part(front, more["back"], more["name"], more["number"]), score.live_part(more["person"]), self.face.get("match", 98 if me == more["card_mark"] else 7), twin)}
        return {"ok": False, "why": "question"}


stand, real = Stand(), model.engine
stand.NotHere = real.NotHere
model.engine = stand


def login(partner, name, groups=None, lang="en_US"):
    return Users.with_context(no_reset_password=True).create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "lang": lang, "groups_id": [(6, 0, groups or [PORTAL])]})


def somebody(name, lang="en_US"):
    who = creator(name, tiktok=(20_000, 500))
    user = login(who, name.lower().replace(" ", ""), lang=lang)
    return who, user


def begin(who, user, kind="ic"):
    return Identity.with_user(user).with_context(env.context, lang=user.lang).sudo()._begin(who, kind)


def look(check, letter, camera="Front Camera"):
    step, order = check._look_next(camera), []
    while step:
        order.append(step)
        step = check._looked(step, [JPG + b"|" + letter.encode()] * 2)
    return order


def show(who, user, letter, face=None, kind="ic", typed=("", ""), camera="Front Camera", **card):
    """All of it, the way a phone does it. `letter`: whose portrait is on the card, `face`: who sits in front of the camera."""
    stand.card, check = card, begin(who, user, kind)
    check._take("front", JPG + b"|" + letter.encode())
    if kind == "ic":
        check._take("back", JPG + b"|x")
    look(check, face or letter, camera)
    check._send(*typed)
    stand.card = {}
    return check


def says_yes(job, user):
    """The way their page does it."""
    job.with_env(env(user=user.id, context={**env.context, "lang": "en_US"})).sudo().action_kol_accept()


print("What waits for it")
ana, ana_in = somebody("Ana")
launch = draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Launch", "tiktok", 1, 6, 8)], first_ids=[(6, 0, ana.ids)])
pay(launch)
offer = launch.booking_ids.filtered(lambda b: b.state == "offered")
job = offer.filtered(lambda b: b.partner_id == ana) or offer[:1]
if job.partner_id != ana:  # the plan chose somebody else for this place: they are the one then
    ana, ana_in = job.partner_id, login(job.partner_id, "instead")
check("somebody new is asked before a yes and before a payment", ana._identity_needed("yes") and ana._identity_needed("pay"))
refused("no yes to a job before it", says_yes, job, ana_in)
params.set_param("ittify_kol.identity_when", "pay")
check("or only before a payment, when Settings says so", not ana._identity_needed("yes") and ana._identity_needed("pay"))
params.set_param("ittify_kol.identity_when", "off")
check("or never", not ana._identity_needed("yes") and not ana._identity_needed("pay") and "who they are" not in (job._payout_block() or ""))
params.set_param("ittify_kol.identity_when", "yes")
key = os.environ.pop("DATA_KEY")
check("without a key to lock pictures with, nobody is asked for one", ana._identity_when() == "off")
refused("and none is taken", begin, ana, ana_in)
os.environ["DATA_KEY"] = key
sample = Partner.search([("kol_sample", "=", True)], limit=1) or Partner.create({"name": "Sample", "is_kol": True, "kol_sample": True, "active": False})
check("practice never asks", not sample._identity_needed("yes") and not sample._identity_needed("pay"))

print("Saying yes to it")
siti, siti_in = somebody("Siti", "ms_MY" if env["res.lang"].search_count([("code", "=", "ms_MY")]) else "en_US")
mine = begin(siti, siti_in)
paper = mine.agreement_id
check("it's written down before the first picture", paper.kind == "identity" and len(paper.rows) == 6 and paper.partner_id == siti and "privacy" in paper.terms_ids.mapped("kind"))
check("in the words they saw, and in English for the team", siti_in.lang == "en_US" or paper.rows != paper.english and paper.english[0][0] == "What we take" and paper.terms_ids.lang == "ms_MY", (paper.rows[0], paper.english and paper.english[0]))
check("the front, the back, then the face", mine._wants() == ["front", "back", "live"] and begin(siti, siti_in, "passport")._wants() == ["front", "live"])

print("Looking up and down")
mine = begin(siti, siti_in)
orders = Counter(tuple(look(mine, "s")) for _i in range(60))
check("the order is another one every time", len(orders) >= 9 and all(o[0] == "straight" and o[-1] == "again" and {"up", "down"} < set(o) for o in orders), len(orders))
first = mine._look_next()
refused("not the step that was asked", mine._looked, "up", [JPG])
refused("no picture", mine._looked, first, [])
refused("nothing is sent before it's all there", mine._send)
mine.unlink()

print("What passes by itself")
one = show(ana, ana_in, "a", typed=("Nur Aisyah binti Mohd", "900228-14-5678"))
check("the same person, really there, a clean card", one.state == "passed" and one.how == "auto" and one.score >= 80, (one.state, one.look, one.parts))
check("the name and the number come from the card", ana.kol_legal_name == "Nur Aisyah binti Mohd" and ana.kol_ic_number == "900228145678" and ana.kol_known_on == today)
check("one picture of each is kept", max(Counter(one.picture_ids.mapped("what")).values()) == 1 and {"front", "back", "portrait", "best", "up", "down"} <= set(one.picture_ids.mapped("what")), one.picture_ids.mapped("what"))
check("nothing waits any more", not ana._identity_needed("yes") and not ana._identity_needed("pay"))
says_yes(job, ana_in)
check("and the job is theirs", job.state == "approved", job.state)
check("no email: they saw it", not mails("kol_identity"))
params.set_param("ittify_kol.identity_pass", "95")
ben, ben_in = somebody("Ben")
stand.face = {"match": 90}
check("the mark is the one in Settings", show(ben, ben_in, "b", number="880515105433", name="BEN TAN").state == "review")
params.set_param("ittify_kol.identity_pass", "80")
stand.face = {}

print("What goes to a person")
CASES = [("somebody else's face", {"face": "z"}, {}, "match"), ("a flat photo", {}, {"flat": 0.01}, "photo"), ("a screen", {}, {"real": 0.3}, "trick"), ("another face at the end", {}, {"one": 10}, "changed"),
         ("a camera that is a program", {"camera": "OBS Virtual Camera"}, {}, "camera"), ("under 18", {"age": 16}, {}, "young"), ("a card that isn't one", {"heads": 0}, {}, "layout"), ("a picture of a screen", {"look": {"dots": 40}}, {}, "screen"),
         ("another number typed", {"typed": ("", "880515-10-5433")}, {}, "typed_number"), ("a passport that has expired", {"kind": "passport", "until": "2020-01-01", "good": True}, {}, "expired")]
for i, (what, card, face, word) in enumerate(CASES):
    who, user = somebody(f"Case {i}")
    stand.face = face
    if card.get("kind") == "passport":
        card["until"] = fields.Date.from_string(card["until"])  # the stand-in compares days
    was = show(who, user, f"case{i}", **{"number": f"9001011400{i:02d}", "name": "CASE", **card}) if card.get("kind") != "passport" else None
    if was is None:  # the real engine turns the text into a day again
        stand.card, was = {"kind": "passport", "good": True, "number": "A1234567", "name": "CASE", "until": card["until"]}, begin(who, user, "passport")
        was._take("front", JPG + b"|case")
        look(was, "case")
        keep = score.card_part
        score.card_part = lambda front, *rest, **more: keep({**front, "until": fields.Date.from_string(front["until"]) if isinstance(front.get("until"), str) and front.get("until") else front.get("until") or None}, *rest[:3], today=today)
        was._send()
        score.card_part, stand.card = keep, {}
    check(what, was.state == "review" and word in was.look and not who.kol_known_on, (was.state, was.look, was.score))
    check("   in words a manager can read", all(w in NOTICED for w in was.look), was.look)
stand.face = {}
check("a yes to a job is fine meanwhile, a payment isn't", not who._identity_needed("yes") and who._identity_needed("pay"))
who, user = somebody("Often")
again = begin(who, user)
stand.card = {"number": "900101140077", "name": "OFTEN"}
again._take("front", JPG + b"|o")
again._take("back", JPG + b"|x")
for _i in range(6):
    look(again, "o")
again._send()
check("starting over and over", again.state == "review" and "often" in again.look, (again.state, again.look))

print("One person, one account")
twin, twin_in = somebody("Twin")
two = show(twin, twin_in, "a", number="900101140099", name="TWIN")
check("a face we know from somebody else", two.state == "review" and "twin" in two.look and two.twin_id == ana, (two.state, two.look, two.twin_id.name))
thief, thief_in = somebody("Thief")
three = show(thief, thief_in, "t")
check("a number somebody else has", three.state == "review" and "twice" in three.look and three.twin_id == ana, (three.state, three.look))
boss = Users.with_context(no_reset_password=True).create({"name": "Boss", "login": f"boss.{stamp}@example.com", "groups_id": [(6, 0, [MANAGER, env.ref("base.group_user").id])]})
helper_in = Users.with_context(no_reset_password=True).create({"name": "Helper", "login": f"helper.{stamp}@example.com", "groups_id": [(6, 0, [STAFF, env.ref("base.group_user").id])]})
refused("and no manager can pass it by mistake", three.with_user(boss)._team_pass, "Thief", "900228-14-5678")

print("Pictures instead of a camera")
dan, dan_in = somebody("Dan")
stand.card, files = {"number": "850101145555", "name": "DAN LIM"}, begin(dan, dan_in)
files._take("front", JPG + b"|d", "file")
files._take("back", JPG + b"|x", "file")
files._take_selfie(JPG + b"|d")
files._send("Dan Lim", "850101-14-5555")
check("nobody looked up, so a person looks at it", files.state == "review" and "still" in files.look, (files.state, files.look, files.score))
files.with_user(boss)._team_again(["front"], "The number is under your thumb.")
files._take("front", JPG + b"|d")
files._send()
check("taking the card again with the camera doesn't change that", files.state == "review" and "still" in files.look, (files.state, files.look))
stand.card = {}

print("Again by itself")
eve, eve_in = somebody("Eve")
stand.card, blur = {"number": ""}, begin(eve, eve_in)
blur._take("front", JPG + b"|e")
check("a card nobody can read is asked for again at once", blur._wants()[0] == "front" and blur._step("front").say == "front_none", blur._step("front").say)
stand.card = {"number": "870101145555", "name": "EVE"}
blur._take("front", JPG + b"|e")
blur._take("back", JPG + b"|x")
stand.face = {"missed": ["up"]}
for turn in range(1, 4):
    look(blur, "e")
    blur._send()
    if turn < 3:
        check(f"only the face again, time {turn}", blur.state == "again" and blur._wants() == ["live"], (blur.state, blur._wants(), blur.look))
check("the third time a person looks", blur.state == "review" and blur.tries == 3, (blur.state, blur.tries))
stand.face, stand.card = {}, {}

print("The team decides")
mails()
try:
    blur.with_user(helper_in)._team_pass("Eve", "870101145555")
    check("staff can't", False)
except UserError:
    check("staff can't", True)
try:
    env["kol.identity"].with_user(helper_in).search([]).mapped("state")
    check("and can't even list them", False)
except Exception:  # noqa: BLE001 - Odoo's own refusal
    check("and can't even list them", True)
try:
    env["kol.identity.picture"].with_user(boss).search([]).mapped("what")
    check("pictures only open through the page that writes it down", False)
except Exception:  # noqa: BLE001
    check("pictures only open through the page that writes it down", True)
blur.with_user(boss)._team_again(["live"], "It's too dark. Try it near a window.")
check("asking again: an email with the reason, and three new tries", blur.state == "again" and blur.tries == 0 and blur._wants() == ["live"] and mails("kol_identity") == 1)
look(blur, "e")
blur._send()
check("and then it can pass by itself", blur.state == "passed" and eve.kol_known_on, (blur.state, blur.look))
check("what we told them is gone with it", not blur.said)
log = env["kol.security.event"]
seen = log.search_count([("kind", "=", "private"), ("detail", "ilike", eve.name)])
blur.with_user(boss)._opened()
env.cr.commit()  # the log is written on a line of its own, so that it stays when a page goes wrong
check("opening it is in the log", log.search_count([("kind", "=", "private"), ("detail", "ilike", eve.name)]) == seen + 1)
three.with_user(boss)._team_refuse("This card belongs to somebody else.")
check("not accepted: they read why", three.state == "refused" and mails("kol_identity") == 1 and not thief.kol_known_on)
check("and can't take a job", thief._identity_needed("yes"))
refused("or start over without us", begin, thief, thief_in)
other, other_in = somebody("Another login")
four = show(other, other_in, "t", number="920202102222", name="ANOTHER LOGIN")
check("and with another login the face is known", four.state == "review" and "twin" in four.look and four.twin_id == thief, (four.state, four.look, four.twin_id.name))
two.with_user(boss)._team_pass("Twin Sister", "900101-14-0099")
check("a manager can say yes to a twin", twin.kol_known_on and twin.kol_legal_name == "Twin Sister" and two.how == "team" and mails("kol_identity") == 1)
fay, fay_in = somebody("Fay")
Identity.with_user(boss)._team_met(fay, "Fay Lee", "910101-14-5555", "Video call on 4 January")
check("or say it was checked another way", fay.kol_known_on and fay._identity().how == "met" and not fay._identity().picture_ids and fay.kol_ic_number == "910101145555")
refused("not with a number somebody has", Identity.with_user(boss)._team_met, somebody("Gus")[0], "Gus", "910101145555", "Video call")

print("Without the engine")
stand.here = False
hal, hal_in = somebody("Hal")
none = begin(hal, hal_in)
none._take("front", JPG + b"|h")
none._take("back", JPG + b"|x")
look(none, "h")
none._send("Hal Ng", "840101145555")
check("everybody goes to a person, and nothing stops", none.state == "review" and none.look == ["engine"] and none._card()["typed_name"] == "Hal Ng", (none.state, none.look))
Identity._try()
check("Settings says so", not Identity._rules()["works"] and Identity._rules()["why"])
stand.here = True
Identity._try()
check("and when it's back", Identity._rules()["works"])

print("What is kept, and how")
data = env["ir.attachment"].sudo().search([("res_model", "=", "kol.identity.picture"), ("res_id", "in", one.picture_ids.ids), ("res_field", "=", "data")])
check("every picture is a file of its own, encrypted", len(data) == len(one.picture_ids) and all(d.raw.startswith(b"IKP1") and b"a picture" not in d.raw for d in data), len(data))
front, back = one._picture("front"), one._picture("back")
check("and opens in its own place", front._open().startswith(JPG))
back.data = front.data
check("but not in another", back._open() == b"")
env.cr.execute("SELECT string_agg(i::text, ' ') FROM kol_identity i")
everything = env.cr.fetchone()[0]
env.cr.execute("SELECT string_agg(s::text, ' ') FROM kol_identity_step s")
everything += env.cr.fetchone()[0]
check("no name and no number in the database that can be read", "900228145678" not in everything and "NUR AISYAH" not in everything.upper() and "1990-02-28" not in everything)
check("the same number has the same mark, and the mark says nothing", vault.same("900228-14-5678") == ana.sudo().kol_ic_mark and "900228" not in ana.sudo().kol_ic_mark)
rows = dict((r[0], r[1]) for r in dict((n, rr) for n, _h, rr in ana._my_copy(ana_in))["You"])
check("a copy of their details says what we have", "Identity check" in rows and "front of the card" in rows["Pictures of you (open them in your profile, Who you are)"], list(rows))
check("an IC number reads like one", dashed("900228145678") == "900228-14-5678" and dashed("A1234567") == "A1234567")
from PIL import Image  # noqa: E402
import io  # noqa: E402
paper = io.BytesIO()
Image.new("RGB", (400, 250), "#456").save(paper, "JPEG")
check("who looks at a picture stands on it", written(paper.getvalue(), "boss 25.12.2026") != paper.getvalue() and Image.open(io.BytesIO(written(paper.getvalue(), "boss"))).size == (400, 250))

print("Not longer than needed")
new = begin(ana, ana_in)
check("a new IC: they stay checked until it's through", ana.kol_known_on and ana._identity() == new and not ana._identity_needed("pay"))
env.flush_all()
env.cr.execute("UPDATE kol_identity SET write_date = write_date - interval '3 days' WHERE id = %s", (new.id,))
env.invalidate_all()
Identity._tidy()
check("what was never finished goes after two days", not new.exists() and ana._identity() == one)
env.cr.execute("UPDATE kol_identity SET decided_on = decided_on - interval '91 days' WHERE id = %s", (three.id,))
lost = begin(*somebody("Lost"))
lost.write({"state": "checking", "sent_on": fields.Datetime.now() - timedelta(hours=1)})
env.flush_all()
env.invalidate_all()
Identity._tidy()
check("pictures we couldn't accept go after 90", three.exists() and not three.picture_ids)
check("a check whose job was lost goes to a person", lost.state == "review" and lost.look == ["engine"])
Identity._forget(eve)
check("one button deletes it all", not eve.kol_known_on and not Identity.search_count([("partner_id", "=", eve.id)]) and eve._identity_needed("yes"))
Identity._forget(ana, keep_card=True)
left = Identity.search([("partner_id", "=", ana.id)])
check("somebody we paid: only the front of the card stays", left.picture_ids.mapped("what") == ["front"] and not left.face_locked and not left.step_ids and not ana.kol_known_on)
fay._leave()
check("leaving takes everything", not Identity.search_count([("partner_id", "=", fay.id)]) and not fay.sudo().kol_ic_mark and not fay.kol_legal_name)

print("Payments")
ivy, ivy_in = somebody("Ivy")
second = draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Launch", "tiktok", 1, 6, 8)])
pay(second)
work = second.booking_ids.filtered(lambda b: b.state == "offered")[:1]
work.action_kol_accept()  # the team said yes for them, or it was before this existed
paid_one = work.partner_id
paid_one.write({"kol_known_on": False, "kol_identity_id": False, "kol_ic_number": "830101145555"})
env["res.partner.bank"].create({"partner_id": paid_one.id, "acc_number": f"9{stamp}"})
days(second, 9)
post(work)
days(second, 10)
results(work)
check("the results are in", work.state in ("insights_ok", "billed"), work.state)
check("no payment before we know who they are", "who they are" in (work._payout_block() or ""), work._payout_block())
mails()
paid_one.write({"kol_who_asked": False, "kol_who_nudges": 0})
work.with_context(kol_unlock=True).payment_due_date = today + timedelta(days=3)
for _i in range(5):
    Booking.with_context(tz="Asia/Kuala_Lumpur").sudo()._daytime()
once = mails("kol_identity_ask", paid_one)
paid_one.kol_who_asked = today - timedelta(days=8)
Booking.with_context(tz="Asia/Kuala_Lumpur").sudo()._daytime()
paid_one.kol_who_asked = today - timedelta(days=8)
Booking.with_context(tz="Asia/Kuala_Lumpur").sudo()._daytime()
check("they're asked before the pay day, a week apart and twice at most", once == 1 and mails("kol_identity_ask", paid_one) == 1, once)
Identity.with_user(boss)._team_met(paid_one, "Somebody Known", "830101145555", "Video call on 4 January")
check("and then nothing stops it", "who they are" not in (work._payout_block() or ""), work._payout_block())

print("Somebody who tried too often")
for lang, words in (("en_US", ("a few minutes", "an hour", "tomorrow")), ("ms_MY", ("beberapa minit", "sejam", "esok")), ("zh_CN", ("分钟", "小时", "明天"))):
    said = [str(env["ir.qweb"].with_context(lang=lang)._render("ittify_kol.too_fast", {"debug": False, "wait": wait})) for wait in ("", "hour", "day")]
    check(f"reads how long to wait, {lang}", all(word in page for word, page in zip(words, said)), [word for word, page in zip(words, said) if word not in page])

print("Questions about it")
for text, lang in (("Why do you need my IC?", "en_US"), ("kenapa perlu IC saya?", "ms_MY"), ("为什么要身份证？", "zh_CN")):
    check(f"understood: {text}", helper.topics("creator", text) == (["who_you_are"], lang), helper.topics("creator", text))
check("and answered", "campaign managers" in work._knows("who_you_are"))
check("a face in the video isn't about that", "who_you_are" not in helper.topics("creator", "Can I show my face in the video?")[0])

model.engine = real
Identity.search([("partner_id.name", "like", stamp)]).unlink()
for key, value in rules.items():
    params.set_param(f"ittify_kol.{key}", value or "")
params.set_param("ittify_kol.identity_engine", "")
print(json.dumps({"checked": True}) if not bad else "")
done()
