"""`/my/kol/identity`: a creator shows an IC and a face. `/app/identity`: the campaign managers look at what the computer wasn't sure of.

The page works in three ways: with a camera and a script, with a script and pictures from the phone, and with neither, as one form with three files. Only the
first can pass by itself.
"""
import io

import qrcode

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.guard import CSP
from ..models.identity import ASK_FOR, STEPS
from ..services import config, notes
from ..services.roster_csv import ints
from .app import MANAGER, StaffApp, guard
from .portal import KolPortal, looks_like

MOST = 15 * 1024 * 1024  # one picture
KINDS = ("image/jpeg", "image/png", "image/webp")


def say(word):
    """What somebody can do about it, in a sentence."""
    return {
        "front_none": _("We can't find the number on it. Get the whole card into the frame."),
        "front_blur": _("The number is hard to read. Hold still, and take it again."),
        "front_face": _("The photo on the card is too small or covered. Come closer."),
        "front_shine": _("Light shines on the card. Tilt it a little."),
        "front_dark": _("It's too dark. Go where there's more light."),
        "back_none": _("We can't read the back. Take it again."),
        "face_none": _("We couldn't see your face."),
        "face_dark": _("It was too dark to see your face. Turn towards a window or a lamp."),
        "face_blur": _("Your face was blurred. Wipe the lens and move slowly."),
        "face_far": _("You were too far away. Hold the phone closer."),
        "face_two": _("Somebody else was in the picture."),
        "eyes": _("Keep your eyes open when you look straight ahead."),
        "steps": _("We didn't see you look where we asked. Turn your head, not only your eyes."),
    }.get(word, "")


def dashed(number):
    """An IC number the way it stands on the card, so that it's easy to compare."""
    number = number or ""
    return f"{number[:6]}-{number[6:8]}-{number[8:]}" if len(number) == 12 and number.isdigit() else number


def upload(name):
    """[bytes] of the pictures in a form field."""
    out = []
    for item in request.httprequest.files.getlist(name)[:3]:
        data = item.read(MOST + 1)
        if not data:
            continue
        if len(data) > MOST or (item.mimetype or "") not in KINDS or not looks_like(data, item.mimetype):
            raise UserError(_("Send a photo as JPG or PNG, up to 15 MB."))
        out.append(data)
    return out


class KolIdentityPortal(KolPortal):

    def _mine(self):
        """(the creator, the check that counts now)"""
        partner = self._kol_partner()
        return (partner.sudo(), partner._identity()) if partner else (None, None)

    @staticmethod
    def _back(back):
        return back if back and back.startswith("/my/kol") and "//" not in back else ""

    def _go(self, back="", error="", message=""):
        parts = [f"back={http.url_quote(back)}"] if back else []
        parts += [f"error={http.url_quote(error)}"] if error else []
        parts += [f"message={http.url_quote(message)}"] if message else []
        return request.redirect("/my/kol/identity" + ("?" + "&".join(parts) if parts else ""))

    @http.route("/my/kol/identity", type="http", auth="user", methods=["GET"])
    def identity(self, back="", anew="", **kw):
        partner, check = self._mine()
        if not partner:
            return request.redirect("/my")
        env = request.env
        if anew and check and check.state == "passed":
            check = check.browse()
        state = check.state if check else ""
        steps = {s.what: {"state": s.state, "words": say(s.say)} for s in (check.step_ids if check else [])}
        response = self._kol_render("ittify_kol.portal_identity", "me", {
            "partner": partner, "check": check, "state": state, "steps": steps, "wants": check._wants() if check and state in ("open", "again") else [],
            "back": self._back(back), "words": env["kol.identity"]._words(), "ready": env["kol.identity"]._ready(),
            "needed": partner._identity_when(), "kept": check.picture_ids.filtered(lambda p: p.what in ("front", "back", "best")) if check and state in ("passed", "review") else [],
            "contact": config.contact(env), "anew": bool(anew), "card": check._card() if check and state in ("open", "again") else {}, "dashed": dashed,
        })
        response.kol_csp = CSP.replace("script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'")
        return response

    @http.route("/my/kol/identity/begin", type="http", auth="user", methods=["POST"])
    def identity_begin(self, kind="ic", consent="", back="", **kw):
        partner, check = self._mine()
        if not partner:
            return request.redirect("/my")
        back = self._back(back)
        if not consent:
            return self._go(back, _("Say yes to it first, or we can't take any pictures."))
        try:
            request.env["kol.security.event"].sudo()._limit("identity checks", 12, 86400, f"user{request.env.uid}")
            request.env["kol.identity"]._begin(partner, kind)
        except UserError as exc:
            return self._go(back, exc.args[0])
        return self._go(back)

    def _open(self):
        """The check they're in the middle of, or an error in words."""
        partner, check = self._mine()
        if not check or check.state not in ("open", "again"):
            raise UserError(_("Nothing is open here. Load the page again."))
        request.env["kol.security.event"].sudo()._limit("identity pictures", 240, 3600, f"user{request.env.uid}")
        return check

    def _json(self, work):
        """Run it and answer in JSON. What went wrong is a sentence for the page."""
        try:
            with request.env.cr.savepoint():
                return request.make_json_response(work())
        except UserError as exc:
            return request.make_json_response({"error": exc.args[0]})

    @http.route("/my/kol/identity/picture", type="http", auth="user", methods=["POST"])
    def identity_picture(self, what="", how="camera", **kw):
        def work():
            check, found = self._open(), upload("picture")
            if what not in ("front", "back") or not found:
                raise UserError(_("No picture arrived. Take it again."))
            check._take(what, found[0], "file" if how == "file" else "camera")
            return {"ok": True}
        return self._json(work)

    @http.route("/my/kol/identity/state", type="http", auth="user", methods=["GET"])
    def identity_state(self, **kw):
        """Where it stands, for the page that waits. Only their own."""
        _partner, check = self._mine()
        if not check:
            return request.make_json_response({"state": ""})
        card = check._card() if check.state in ("open", "again") else {}
        return request.make_json_response({
            "state": check.state, "wants": check._wants() if check.state in ("open", "again") else [],
            "steps": {s.what: {"state": s.state, "words": say(s.say)} for s in check.step_ids},
            "name": card.get("typed_name") or card.get("name") or card.get("was_name") or "", "number": dashed(card.get("typed_number") or card.get("number") or card.get("was_number"))})

    @http.route("/my/kol/identity/look", type="http", auth="user", methods=["POST"])
    def identity_look(self, step="", camera="", **kw):
        """One step of looking here and there. Without a step it begins. The answer says where to look next."""
        def work():
            check = self._open()
            if not step:
                return {"next": check._look_next(camera[:120]), "of": 5}
            return {"next": check._looked(step, upload("frame"))}
        return self._json(work)

    @http.route("/my/kol/identity/send", type="http", auth="user", methods=["POST"])
    def identity_send(self, name="", number="", back="", **kw):
        back = self._back(back)
        try:
            with request.env.cr.savepoint():
                check = self._open()
                for what, field in (("front", "front"), ("back", "back_side")):
                    found = upload(field)
                    if found:
                        check._take(what, found[0], "file")
                selfie = upload("selfie")
                if selfie:
                    check._take_selfie(selfie[0])
                check._send(name, number)
        except UserError as exc:
            return self._go(back, exc.args[0])
        return self._go(back)

    @http.route("/my/kol/identity/qr", type="http", auth="user", methods=["GET"])
    def identity_qr(self, **kw):
        """The address of this page, for somebody who sits at a computer and has a better camera in their pocket."""
        if not self._kol_partner():
            return request.not_found()
        out = io.BytesIO()
        qrcode.make(request.env["ir.config_parameter"].sudo().get_param("web.base.url") + "/my/kol/identity", box_size=6, border=1).save(out, format="PNG")
        return request.make_response(out.getvalue(), headers=[("Content-Type", "image/png"), ("Cache-Control", "private, max-age=86400")])

    @http.route("/my/kol/identity/forget", type="http", auth="user", methods=["POST"])
    def identity_forget(self, **kw):
        """They change their mind: that has to be as easy as saying yes was."""
        partner, _check = self._mine()
        if not partner:
            return request.redirect("/my")
        paid = request.env["kol.booking"].sudo().search_count([("partner_id", "=", partner.id), ("state", "=", "paid"), ("is_own", "=", False)], limit=1)
        request.env["kol.identity"]._forget(partner, keep_card=bool(paid))
        request.env["kol.security.event"].sudo()._note("identity", f"{partner.name} had their pictures deleted", request.env.user.login)
        notes.post(partner, _("They had their identity pictures deleted."))
        return request.redirect("/my/kol/me?message=" + http.url_quote(_("Deleted.")))

    @http.route("/my/kol/identity/see/<int:picture_id>", type="http", auth="user", methods=["GET"])
    def identity_see(self, picture_id, **kw):
        """Their own pictures: what we keep is no secret to them."""
        partner, _check = self._mine()
        picture = request.env["kol.identity.picture"].sudo().browse(picture_id).exists()
        if not partner or not picture or picture.identity_id.partner_id != partner:
            return request.not_found()
        return shown(picture._open())


def shown(data, words=""):
    """A picture as an answer nobody keeps, with who is looking written across it."""
    if not data:
        return request.not_found()
    if words:
        data = written(data, words)
    return request.make_response(data, headers=[("Content-Type", "image/jpeg"), ("Cache-Control", "no-store"), ("Content-Disposition", "inline"), ("Content-Length", len(data))])


def written(data, words):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.open(io.BytesIO(data)).convert("RGB")
    size = max(13, image.width // 46)
    try:
        font = ImageFont.load_default(size)
    except TypeError:  # an old Pillow
        font = ImageFont.load_default()
    layer = Image.new("RGBA", (image.width * 2, image.height * 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    wide = pen.textlength(words, font=font) + size * 4
    for row, y in enumerate(range(0, layer.height, size * 7)):
        for x in range(-int(wide) // 2 * (row % 2), layer.width, int(wide)):
            pen.text((x + 1, y + 1), words, font=font, fill=(0, 0, 0, 70))
            pen.text((x, y), words, font=font, fill=(255, 255, 255, 105))
    layer = layer.rotate(24, resample=Image.BICUBIC).crop((image.width // 2, image.height // 2, image.width // 2 + image.width, image.height // 2 + image.height))
    image.paste(layer, (0, 0), layer)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=84)
    return out.getvalue()


# What a manager reads about each thing that was noticed: (which part it belongs to, the words)
NOTICED = {
    "front_none": ("card", "The number couldn't be read"), "front_blur": ("card", "The number is hard to read"), "front_face": ("card", "The portrait is too small or covered"),
    "front_shine": ("card", "Light shines on the card"), "front_dark": ("card", "The card is dark"), "back_none": ("card", "The back couldn't be read"), "no_name": ("card", "The name couldn't be read"),
    "odd_day": ("card", "The first six digits aren't a day"), "odd_place": ("card", "No state or country has the 7th and 8th digit"), "odd_sex": ("card", "The last digit and LELAKI or PEREMPUAN don't fit"),
    "back_other": ("card", "The back has another number than the front"), "layout": ("card", "Nothing on it says it's an identity card"), "screen": ("card", "Looks like a picture of a screen"),
    "copy": ("card", "Looks like a black-and-white copy"), "mrz": ("card", "The two lines at the bottom don't add up"), "expired": ("card", "The passport has expired"),
    "typed_number": ("card", "They typed another number than the card has"), "typed_name": ("card", "They typed another name than the card has"), "twice": ("card", "Another creator has this number"),
    "young": ("card", "Under 18: a parent has to agree"),
    "face_none": ("person", "No face to see"), "face_dark": ("person", "The face is dark"), "face_blur": ("person", "The face is blurred"), "face_far": ("person", "The face is far away"),
    "face_two": ("person", "Somebody else is in the picture"), "eyes": ("person", "Eyes shut"), "steps": ("person", "Didn't look where they were asked"), "photo": ("person", "Flat like a photo, not a head"),
    "changed": ("person", "The face changed halfway"), "trick": ("person", "May be a screen or a print"), "slow": ("person", "Took long to follow"), "camera": ("person", "The camera is a program, not a lens"),
    "still": ("person", "Sent as pictures: nobody looked up or down"), "match": ("match", "The card and the face may be two people"), "twin": ("match", "Looks like another creator"),
    "often": ("person", "Started looking up and down many times"), "engine": ("person", "The computer didn't look at it. Compare them yourself"),
}
LOOKED = {"best": "Now", "portrait": "On the card", "straight": "Straight", "up": "Up", "down": "Down", "left": "Left", "right": "Right", "again": "Straight again", "selfie": "Selfie", "front": "Front", "back": "Back"}
CARDS = {"mykad": "MyKad", "mypr": "MyPR", "mykas": "MyKAS", "passport": "Passport", "ic": "IC"}


class KolIdentityApp(StaffApp):

    @http.route("/app/identity", type="http", auth="user", methods=["GET"])
    @guard(MANAGER)
    def identities(self, show="", **kw):
        Identity = request.env["kol.identity"].sudo()
        waiting = Identity.search([("state", "=", "review")], order="sent_on, id")
        done = Identity.search([("state", "in", ("passed", "refused", "again")), ("decided_on", "!=", False)], order="decided_on desc", limit=200 if show == "all" else 12)
        count = Identity.search_count([("state", "in", ("passed", "refused", "again")), ("decided_on", "!=", False)])
        return self._render("ittify_kol.app_identities", "creators", _("Identities"), {
            "waiting": waiting, "done": done, "done_count": count, "noticed": NOTICED, "cards": CARDS, "open_count": Identity.search_count([("state", "in", ("open", "checking"))]),
            "without": request.env["res.partner"].search_count([("is_kol", "=", True), ("kol_stage", "=", "roster"), ("kol_known_on", "=", False), ("kol_sample", "=", False)]), "mark": config.get_int(request.env, "identity_pass", 80), "when": config.get(request.env, "identity_when")})

    def _identity(self, identity_id):
        return request.env["kol.identity"].sudo().browse(identity_id).exists()

    @http.route("/app/identity/<int:identity_id>", type="http", auth="user", methods=["GET"])
    @guard(MANAGER)
    def identity_desk(self, identity_id, **kw):
        check = self._identity(identity_id)
        if not check:
            return self._go("/app/identity", error=_("That check isn't here any more."))
        check.with_env(request.env)._opened()
        pictures, card = {p.what: p.id for p in check.picture_ids.sorted("id")}, check._card()
        following = request.env["kol.identity"].sudo().search([("state", "=", "review"), ("id", "!=", check.id)], order="sent_on, id", limit=1)
        look = [(NOTICED[w][0], NOTICED[w][1]) for w in (check.look or []) if w in NOTICED]
        return self._render("ittify_kol.app_identity", "creators", check.partner_id.name, {
            "check": check, "k": check.partner_id, "pictures": pictures, "card": card, "dashed": dashed, "looked": LOOKED, "cards": CARDS, "found": check.found or {}, "parts": check.parts or {}, "noticed": look,
            "poses": [(w, pictures[w]) for w in ("straight", "up", "down", "left", "right", "again", "selfie") if w in pictures], "mark": config.get_int(request.env, "identity_pass", 80),
            "following": following, "steps": [(s, {"front": _("Front of the card"), "back": _("Back of the card"), "live": _("Face")}[s]) for s in STEPS if s != "back" or check.kind == "ic"],
            "redo": {ASK_FOR[w] for w in (check.look or []) if w in ASK_FOR}})

    @http.route("/app/identity/<int:identity_id>/<int:picture_id>", type="http", auth="user", methods=["GET"])
    @guard(MANAGER)
    def identity_picture_team(self, identity_id, picture_id, **kw):
        picture = request.env["kol.identity.picture"].sudo().browse(picture_id).exists()
        if not picture or picture.identity_id.id != identity_id:
            return request.not_found()
        picture.identity_id.with_env(request.env)._opened(page=False)
        now = fields.Datetime.context_timestamp(request.env.user, fields.Datetime.now())
        return shown(picture._open(), f"{request.env.user.login}  {now:%d.%m.%Y %H:%M}")

    @http.route("/app/identity/<int:identity_id>/do", type="http", auth="user", methods=["POST"])
    @guard(MANAGER)
    def identity_do(self, identity_id, action="", name="", number="", said="", **kw):
        check = self._identity(identity_id)
        if not check:
            return self._go("/app/identity", error=_("That check isn't here any more."))
        here, redo = check.with_env(request.env), request.httprequest.form.getlist("redo")
        following = request.env["kol.identity"].sudo().search([("state", "=", "review"), ("id", "!=", check.id)], order="sent_on, id", limit=1)

        def work():
            if action == "pass":
                here._team_pass(name, number)
                return _("%s is checked.", check.partner_id.name)
            if action == "again":
                here._team_again(redo, said)
                return _("Asked for it again. They get an email.")
            if action == "refuse":
                here._team_refuse(said)
                return _("Not accepted. They get an email with your reason.")
            raise UserError(_("That button doesn't exist any more."))
        done = {}

        def run():
            done["message"] = work()
            return done["message"]
        return self._run(lambda: f"/app/identity/{check.id}" if not done else f"/app/identity/{following.id}" if following else "/app/identity", run)
