"""Whether a creator is who they say: an IC or a passport, a face that looks up and down when it's asked to, and whether the two are one person.

`services/identity.py` asks the engine, this keeps what came of it. The computer only ever says yes. Whatever it isn't sure of goes to a campaign manager, and
nobody is turned down by a machine. The pictures are encrypted before they're written (services/vault.py), each for its own place, and every time the team opens
them it's in the security log.

`kol_known_on` on the creator is what the rest of InstaKOL asks for: `_identity_needed()` before a first yes and before a payment.

What a job finds on the card goes on a row of its own (`kol.identity.step`): the creator is taking the next picture while it reads, and two hands on one row
make the job start over.
"""
import base64
import json
import logging
import random
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, notes, vault
from ..services import identity as engine
from .reference import day_of

_logger = logging.getLogger(__name__)

STATES = [("open", "Not finished"), ("checking", "Being checked"), ("review", "To check"), ("passed", "Checked"), ("again", "Asked again"), ("refused", "Not accepted")]
SENT = ("checking", "review", "passed")  # they did their part
STEPS = ("front", "back", "live")
MOVES = ("straight", "up", "down", "left", "right", "again")
PARTS = {"front": ("front", "portrait"), "back": ("back",), "live": ("best", "selfie", *MOVES)}
TRIES = 3  # by themselves. After that a person looks, whatever it is
ASK_FOR = {  # what can be put right on the spot, and where. The rest is for the team
    "front_none": "front", "front_blur": "front", "front_face": "front", "front_shine": "front", "front_dark": "front", "back_none": "back",
    "face_none": "live", "face_dark": "live", "face_blur": "live", "face_far": "live", "face_two": "live", "eyes": "live", "steps": "live"}
HOLD_BACK = ("twin", "twice", "young", "engine", "still", "camera", "often")  # somebody looks at these whatever the score
OPEN_DAYS, REFUSED_DAYS = 2, 90
VIRTUAL = ("obs", "manycam", "virtual", "snap camera", "droidcam", "xsplit", "splitcam", "iriun", "epoccam", "webcamoid", "fake")
STEP_SECONDS, STARTS = 25, 4  # what is usual. More than that, and somebody looks
ASK_DAYS = 10  # this long before a pay day


class KolIdentity(models.Model):
    _name = "kol.identity"
    _description = "Whether a creator is who they say"
    _order = "id desc"
    _rec_name = "partner_id"

    partner_id = fields.Many2one("res.partner", "Creator", required=True, ondelete="cascade", index=True)
    state = fields.Selection(STATES, default="open", required=True, index=True)
    kind = fields.Selection([("ic", "IC"), ("passport", "Passport")], default="ic", required=True)
    agreement_id = fields.Many2one("kol.agreement", "What they said yes to", ondelete="set null", readonly=True)
    step_ids = fields.One2many("kol.identity.step", "identity_id")
    picture_ids = fields.One2many("kol.identity.picture", "identity_id")
    way = fields.Json(help="Which way they were asked to look, and when.")
    tries = fields.Integer()
    sent_on = fields.Datetime()
    score = fields.Integer(help="The lowest of the three parts.")
    parts = fields.Json(help="The card, the person and the match, 0 to 100 each.")
    look = fields.Json(help="What a person should look at.")
    found = fields.Json(help="What was measured. No name and no number.")
    twin_id = fields.Many2one("res.partner", "Looks like", ondelete="set null")
    decided_on = fields.Datetime()
    decided_by = fields.Many2one("res.users", "Decided by")
    how = fields.Selection([("auto", "By itself"), ("team", "By the team"), ("met", "Seen another way")])
    said = fields.Text("What we told them")
    seen_on = fields.Datetime("Last opened by the team")
    read_locked = fields.Text(groups=fields.NO_ACCESS, help="What stands on the card and what they typed, encrypted.")
    face_locked = fields.Text(groups=fields.NO_ACCESS, help="The marks of the face, encrypted.")

    def unlink(self):
        self.sudo().picture_ids.unlink()  # by themselves, so that their files go too
        return super().unlink()

    def _card(self):
        """{name, number, sex, born, until, from, ic} as it was read, {typed_name, typed_number} as they put it right, {was_name, was_number} what they typed about a
        picture before this one."""
        self.ensure_one()
        me = self.sudo()
        return {**_open_card(me._step("front").read_locked), **_open_card(me.read_locked)}

    def _step(self, what):
        return self.sudo().step_ids.filtered(lambda s: s.what == what)[:1]

    def _set_step(self, what, state, say="", how=False):
        """Where a step stands. Starting one over forgets what was read on it."""
        self.ensure_one()
        if what == "front" and state != "ok":
            card = _open_card(self.read_locked)
            was = {"was_name": card.get("typed_name") or card.get("was_name"), "was_number": card.get("typed_number") or card.get("was_number")}
            self.read_locked = vault.lock(json.dumps(was)) if any(was.values()) else False
        step, values = self._step(what), {"state": state, "say": say, "how": how, **({} if state == "ok" else {"found": False, "read_locked": False, "mark_locked": False})}
        if step:
            step.write(values)
        else:
            self.env["kol.identity.step"].sudo().create({"identity_id": self.id, "what": what, **values})

    def _picture(self, what):
        return self.sudo().picture_ids.filtered(lambda p: p.what == what).sorted("id")[-1:]

    def _wants(self):
        """The steps that are still to do, in order."""
        self.ensure_one()
        done = set(self.sudo().step_ids.filtered(lambda s: s.state in ("ok", "reading")).mapped("what"))
        return [s for s in STEPS if s not in done and (s != "back" or self.kind == "ic")]

    # ------------------------------------------------------------ the creator's part

    @api.model
    def _ready(self):
        """Pictures of ICs are never kept without a key to lock them with."""
        return vault.ready()

    @api.model
    def _begin(self, partner, kind="ic"):
        """They said yes to it, in the words of `_words()`. Whoever is checked already stays checked until the new one is through."""
        me = self.sudo()
        if not me._ready():
            raise UserError(_("This isn't open yet. We'll email you when it is."))
        now = partner._identity()
        if now.state in ("checking", "review"):
            raise UserError(_("We have your pictures already."))
        if now.state == "refused":
            raise UserError(_("Write to us first, so that somebody can look at it with you."))
        me.search([("partner_id", "=", partner.id), ("state", "in", ("open", "again"))]).unlink()
        lang = self.env.lang or "en_US"
        signed = self.env["kol.agreement"]._sign("identity", partner, _("Checking who you are"), me._words(), self.env["kol.terms"]._now("privacy", lang=lang),
                                                 english=None if lang == "en_US" else me.with_context(lang="en_US")._words())
        return me.create({"partner_id": partner.id, "kind": kind if kind in ("ic", "passport") else "ic", "agreement_id": signed.id})

    def _words(self):
        """What somebody agrees to before the first picture. The privacy notice says the same: change them together."""
        return [
            [_("What we take"), _("Pictures of your IC or passport, and of your face while you look where we ask.")],
            [_("What for"), _("To make sure you are who you say, that nobody else is paid in your name, and that nobody signs up twice.")],
            [_("Who decides"), _("Our own computer reads the card and compares the faces. It can say yes. It never says no: when it isn't sure, a person on our team looks.")],
            [_("Who sees it"), _("Campaign managers at InstaKOL, and every time is written down. Never another company. A brand only reads that we checked you.")],
            [_("How long"), _("As long as you're on InstaKOL. When you leave, all of it is deleted. If we've paid you, the picture of your card stays with the payment for seven years.")],
            [_("If you change your mind"), _("Delete it in your profile at any time. For new jobs we then have to check you another way, for example on a video call.")],
        ]

    def _still_open(self):
        if self.sudo().state not in ("open", "again"):
            raise UserError(_("We have your pictures already."))
        return self.sudo()

    def _take(self, what, data, how="camera"):
        """A picture of the card came in: lock it away and have it read."""
        self.ensure_one()
        me = self._still_open()
        me.picture_ids.filtered(lambda p: p.what in PARTS[what]).unlink()
        me._set_step(what, "reading", how=how)
        me.env["kol.identity.picture"]._keep(me, what, data)
        me.with_delay(priority=0, max_retries=3, description=f"Read the {what} of an IC")._read(what)

    def _take_selfie(self, data):
        """One picture of a face, sent as a file. Nobody looked anywhere, so somebody on the team compares it."""
        self.ensure_one()
        me = self._still_open()
        me.picture_ids.filtered(lambda p: p.what in PARTS["live"]).unlink()
        me.way = False
        me._set_step("live", "ok", how="file")
        me.env["kol.identity.picture"]._keep(me, "selfie", data)

    def _look_next(self, camera=""):
        """They start looking here and there. The order is another one every time, and the next one is only told when the last picture is here."""
        self.ensure_one()
        me = self._still_open()
        moves = ["up", "down", random.SystemRandom().choice(("left", "right"))]
        random.SystemRandom().shuffle(moves)
        me.picture_ids.filtered(lambda p: p.what in PARTS["live"]).unlink()
        me._set_step("live", "open", how="camera")
        me.way = {"order": ["straight", *moves, "again"], "at": 0, "since": fields.Datetime.now().isoformat(), "late": 0, "starts": (me.way or {}).get("starts", 0) + 1,
                  "camera": any(v in (camera or "").lower() for v in VIRTUAL)}
        return "straight"

    def _looked(self, step, frames):
        """Pictures of one step. Answers with the next one, or with nothing when that was the last."""
        self.ensure_one()
        me = self._still_open()
        way = dict(me.way or {})
        if not way or way["at"] >= len(way["order"]) or step != way["order"][way["at"]] or not frames:
            raise UserError(_("Let's start this step again."))
        now = fields.Datetime.now()
        if (now - fields.Datetime.from_string(way["since"].replace("T", " ")[:19])).total_seconds() > STEP_SECONDS:
            way["late"] += 1
        for data in frames[:3]:
            me.env["kol.identity.picture"]._keep(me, step, data)
        way.update({"at": way["at"] + 1, "since": now.isoformat()})
        me.way = way
        if way["at"] < len(way["order"]):
            return way["order"][way["at"]]
        me._set_step("live", "ok", how="camera")
        return ""

    def _send(self, name="", number=""):
        """They're done: the name and the number as they stand on the card, put right where the computer misread them."""
        self.ensure_one()
        me = self._still_open()
        if me._wants():
            raise UserError(_("Something is missing. Do the open steps first."))
        card = me._card()
        digits = plain(number) or card.get("typed_number") or card.get("number") or card.get("was_number") or ""
        if me.kind == "ic" and digits and not (len(digits) == 12 and digits.isdigit()):
            raise UserError(_("An IC number has 12 digits."))
        typed = {"typed_name": " ".join((name or card.get("typed_name") or card.get("name") or card.get("was_name") or "").split())[:120], "typed_number": digits[:20]}
        me.write({"state": "checking", "sent_on": fields.Datetime.now(), "tries": me.tries + 1, "read_locked": vault.lock(json.dumps(typed))})
        me.with_delay(priority=0, max_retries=3, description="Compare an IC with a face")._judge()

    # ------------------------------------------------------------ in jobs: reading and comparing

    def _ask(self, do, images=(), **more):
        """The engine, or nothing when there is none: then a person looks at it all."""
        try:
            return engine.ask(do, images, **more)
        except engine.NotHere:
            return {"ok": False, "why": "engine"}

    def _read(self, what):
        """What stands on one side of the card."""
        me = self.sudo()
        step = me.exists() and me._step(what)
        if not step or step.state != "reading":
            return
        picture = me._picture(what)
        data, partner = picture._open(), me.partner_id
        if what == "front":
            said = me._ask("front", [data], kind=me.kind, name=partner.kol_legal_name or "", today=fields.Date.context_today(me).isoformat())
        else:
            said = me._ask("back", [data])
        if not said.get("ok"):
            wrong = said.get("why") == "picture"
            step.write({"state": "again" if wrong else "ok", "say": f"{what}_none" if wrong else ""})  # without an engine a person reads it
            return
        found, Picture = dict(said["found"]), me.env["kol.identity.picture"]
        if what == "front":
            card = {k: found.pop(k, None) for k in ("name", "number", "sex", "born", "until", "from", "ic")}
            picture.unlink()  # the one with the line about faith on it
            Picture._keep(me, "front", engine.picture(said["kept"]))
            if said.get("portrait"):
                Picture._keep(me, "portrait", engine.picture(said["portrait"]))
            wrong = next((w for w in ASK_FOR if ASK_FOR[w] == "front" and w in found.get("say", [])), "")
            if card.get("number") and wrong in ("front_shine", "front_dark"):
                wrong = ""  # it could be read all the same
            step.write({"state": "again" if wrong else "ok", "say": wrong, "found": found, "read_locked": vault.lock(json.dumps(card, default=str)), "mark_locked": vault.lock(said["mark"]) if said.get("mark") else False})
        else:
            number = found.pop("number", "")
            step.write({"state": "ok" if number else "again", "say": "" if number else "back_none", "found": found, "read_locked": vault.lock(json.dumps({"number": number}))})

    def _judge(self):
        """Is it a live person, and the one on the card?"""
        me = self.sudo()
        if not me.exists() or me.state != "checking":
            return
        for what in ("front", "back"):
            me._read(what)  # when it was all sent at once, and no job has yet
        front, back, way, look = me._step("front"), me._step("back"), me.way or {}, []
        card = me._card()
        me.read_locked = vault.lock(json.dumps(card))
        shots = me.picture_ids.sorted("id").filtered(lambda p: p.what in (*MOVES, "selfie"))
        said = me._ask("live", [p._open() for p in shots], steps=["straight" if p.what == "selfie" else p.what for p in shots]) if shots else {"ok": False, "why": "picture"}
        live = {}
        if said.get("ok"):
            live = said["found"]
            me.face_locked = vault.lock(said["mark"]) if said.get("mark") else False
            if said.get("best"):
                me._picture("best").unlink()
                me.env["kol.identity.picture"]._keep(me, "best", engine.picture(said["best"]))
        elif said.get("why") == "picture":
            live = {"faces": 0}
        live.update({"slow": way.get("late", 0) > 1, "camera": bool(way.get("camera")), "still": not way or way["at"] < len(way["order"])})
        mark, name, number = config.get_int(me.env, "identity_pass", 80), card.get("typed_name") or "", card.get("typed_number") or ""
        end = {}
        if front.found and "faces" in live:
            on_back = _open_card(back.read_locked).get("number") if back else None
            known = me.search([("state", "in", ("passed", "review", "refused")), ("face_locked", "!=", False), ("partner_id", "!=", me.partner_id.id)], order="id")  # somebody we turned down comes back with another login
            end = me._ask("judge", front={**front.found, **{k: card.get(k) or "" for k in ("name", "number", "born", "until", "ic")}}, back={"number": on_back or ""} if back else None, person=live,
                          card_mark=vault.unlock(front.mark_locked) if front.mark_locked else "", live_mark=vault.unlock(me.face_locked) if me.face_locked else "",
                          others=[[i.partner_id.id, vault.unlock(i.face_locked)] for i in known], name=name, number=number, today=fields.Date.context_today(me).isoformat(), passing=mark)
        if end.get("ok"):
            answer = end["found"]
            look, twin = list(answer["look"]), me.env["res.partner"].browse(answer.get("twin") or [])
            me.write({"score": answer["score"], "parts": answer["parts"]})
        else:  # a side nobody can read, or no engine at all
            look, twin = [s.say for s in front | back if s.state == "again" and s.say] or ["engine"], me.env["res.partner"]
            me.write({"score": 0, "parts": False})
        if way.get("starts", 0) > STARTS:
            look.append("often")
        used = me._used(number, me.partner_id)
        if used:
            look.append("twice")
        look = list(dict.fromkeys(look))
        me.write({"look": look, "twin_id": (twin or used).id, "found": {"kind": (front.found or {}).get("kind") or me.kind, "front": front.found or {}, "back": back.found or {}, "live": live}})
        redo, held = list(dict.fromkeys(ASK_FOR[w] for w in ASK_FOR if w in look)), set(look) & set(HOLD_BACK)
        if live["still"]:  # a better picture of the card, yes. A face that was sent as a file stays with the team
            redo, held = [s for s in redo if s != "live"], held - {"still"}
        if me.score >= mark and not set(look) & set(HOLD_BACK):
            me._pass("auto")
        elif redo and me.tries < TRIES and not held:
            me._once_more(redo, look)
        else:
            me.state = "review"
            notes.post(me.partner_id, _("Somebody should look at their identity check: %s of 100.", me.score))

    @api.model
    def _used(self, number, partner):
        """Another creator with this number."""
        mark, Partner = vault.same(number), self.env["res.partner"].sudo()
        return Partner.search([("kol_ic_mark", "=", mark), ("id", "!=", partner.id), ("is_kol", "=", True), ("kol_sample", "=", False)], limit=1) if mark else Partner

    def _once_more(self, redo, look=(), said=""):
        """Only what went wrong, not all of it."""
        me = self.sudo()
        for step in redo:
            me._set_step(step, "again", next((w for w in ASK_FOR if ASK_FOR[w] == step and w in look), ""))
        me.write({"state": "again", "said": said or False})

    def _pass(self, how, by=None, name="", number="", said=""):
        """They are who they say. The name and the number on the card become the ones we pay."""
        for me in self.sudo():
            card, partner, now = me._card(), me.partner_id, fields.Datetime.now()
            name, number = " ".join((name or card.get("typed_name") or card.get("name") or "").split()), plain(number or card.get("typed_number") or card.get("number"))
            me.write({"state": "passed", "how": how, "decided_on": now, "decided_by": by.id if by else False, "said": said or False,
                      "read_locked": vault.lock(json.dumps({**card, "typed_name": name, "typed_number": number}))})
            partner.write({"kol_identity_id": me.id, "kol_known_on": fields.Date.context_today(me), **({"kol_legal_name": name} if name else {}), **({"kol_ic_number": number} if number else {})})
            me.search([("partner_id", "=", partner.id), ("id", "!=", me.id)]).unlink()
            shown = {}
            for picture in me.picture_ids.sorted("id"):  # one of each is enough to look at later
                if picture.what in shown:
                    shown[picture.what].unlink()
                shown[picture.what] = picture
            notes.post(partner, _("Identity checked by itself: %s of 100.", me.score) if how == "auto" else
                       _("Identity checked by %(who)s: %(how)s", who=by.name, how=said) if how == "met" else _("Identity checked by %s.", by.name))
            me.env["kol.security.event"]._note("identity", f"{partner.name}: {'passed by itself, ' + str(me.score) if how == 'auto' else 'passed by the team'}", by.login if by else partner.email or "")

    # ------------------------------------------------------------ the team's part

    def _team(self):
        if not self.env.user.has_group("ittify_kol.group_kol_manager"):
            raise UserError(_("Only a campaign manager can do that."))
        return self.env.user

    def _team_pass(self, name, number):
        self.ensure_one()
        by = self._team()
        if self.sudo().state not in ("review", "refused", "again"):
            raise UserError(_("This one is decided already."))
        if not (name or "").strip() or len(plain(number)) < 6:
            raise UserError(_("Type the name and the number as they stand on the card."))
        twin = self.sudo()._used(plain(number), self.partner_id)
        if twin:
            raise UserError(_("%s has this number already. Nobody signs up twice: close one of the two first.", twin.name))
        self._pass("team", by, name, number)
        self._tell("passed")

    @api.model
    def _team_met(self, partner, name, number, said):
        """Somebody who can't or doesn't want to do it with the camera: a manager has seen them and their card, and says how."""
        by = self._team()
        name, number, said = " ".join((name or "").split()), plain(number), " ".join((said or "").split())
        if not name or len(number) < 6 or len(said) < 5:
            raise UserError(_("Type the name, the number, and how you checked it."))
        twin = self.sudo()._used(number, partner)
        if twin:
            raise UserError(_("%s has this number already.", twin.name))
        check = self.sudo().create({"partner_id": partner.id, "kind": "ic" if len(number) == 12 and number.isdigit() else "passport", "state": "review", "sent_on": fields.Datetime.now()})
        check._pass("met", by, name, number, said[:300])

    def _team_again(self, redo, said):
        self.ensure_one()
        by, me = self._team(), self.sudo()
        redo = [s for s in STEPS if s in redo and (s != "back" or me.kind == "ic")]
        if not redo or len((said or "").strip()) < 5:
            raise UserError(_("Say which pictures you need again, and why."))
        me.write({"decided_by": by.id, "decided_on": fields.Datetime.now(), "how": "team", "tries": 0, "way": me.way if "live" not in redo else False})
        me._once_more(redo, said=said.strip()[:600])
        me._tell("again")

    def _team_refuse(self, said):
        self.ensure_one()
        by, me = self._team(), self.sudo()
        if len((said or "").strip()) < 5:
            raise UserError(_("Say why, in a sentence. They read it."))
        me.write({"state": "refused", "decided_by": by.id, "decided_on": fields.Datetime.now(), "how": "team", "said": said.strip()[:600]})
        if me.partner_id.kol_identity_id == me:
            me.partner_id.write({"kol_identity_id": False, "kol_known_on": False})
        me.env["kol.security.event"]._note("identity", f"{me.partner_id.name}: not accepted", by.login)
        me._tell("refused")

    def _opened(self, page=True):
        """The team looks at it: written down every time the page opens, and when somebody goes straight for a picture of it."""
        me, log = self.sudo(), self.env["kol.security.event"].sudo()
        fresh = log._hit("identity opened", f"{me.id}-{self.env.uid}", 1, 600)
        if page or fresh:
            me.seen_on = fields.Datetime.now()
            log._note("private", f"Identity of {me.partner_id.name}", self.env.user.login)

    def _tell(self, moment):
        """An email to the creator about what the team decided."""
        template = self.env.ref("ittify_kol.mail_template_kol_identity", raise_if_not_found=False)
        for me in self.sudo().filtered("partner_id.email"):
            if template:
                title = me.with_context(lang=me.partner_id.lang or "en_US")._heading(moment)
                template.sudo().with_context(moment=moment, identity_title=title).send_mail(me.id, force_send=False)

    def _heading(self, moment):
        return {"passed": _("We know it's you now"), "again": _("We need another picture"), "refused": _("We couldn't confirm who you are")}[moment]

    # ------------------------------------------------------------ the engine

    @api.model
    def _try(self):
        """In a job, after every start: whether the engine runs on this server. Settings shows it."""
        said = engine.ready()
        if said.get("ok") and not said.get("alone"):
            _logger.warning("InstaKOL identity engine: this server lets it use the network, though nothing in it does")
        state = "ok" if said.get("ok") else str(said.get("what") or said.get("why") or "?")[:200]
        self.env["ir.config_parameter"].sudo().set_param("ittify_kol.identity_engine", state)
        _logger.info("InstaKOL identity engine: %s", state)  # the deploy log is where it's looked for first
        return state == "ok"

    @api.model
    def _rules(self):
        said = self.env["ir.config_parameter"].sudo().get_param("ittify_kol.identity_engine")
        return {"when": self.env["res.partner"]._identity_when(), "mark": config.get_int(self.env, "identity_pass", 80), "works": said == "ok", "why": "" if said in (False, "ok") else said}

    # ------------------------------------------------------------ not longer than needed

    @api.model
    def _forget(self, partner, keep_card=False):
        """The pictures and the marks go. With `keep_card` the front of the card stays, for the payments made to them."""
        mine = self.sudo().search([("partner_id", "=", partner.id)])
        keep = mine.filtered(lambda i: i.state == "passed")[:1] if keep_card else mine.browse()
        (mine - keep).unlink()
        if keep:
            keep.picture_ids.filtered(lambda p: p.what != "front").unlink()
            keep.step_ids.unlink()
            keep.write({"face_locked": False, "found": False, "look": False, "way": False, "twin_id": False})
        partner.sudo().write({"kol_identity_id": False, "kol_known_on": False})

    @api.model
    def _tidy(self):
        """Every night: what was never finished, and what was turned down long ago."""
        now = fields.Datetime.now()
        self.search([("state", "=", "open"), ("write_date", "<", now - timedelta(days=OPEN_DAYS))]).unlink()
        self.search([("state", "=", "again"), ("write_date", "<", now - timedelta(days=30))]).unlink()
        self.search([("state", "=", "refused"), ("decided_on", "<", now - timedelta(days=REFUSED_DAYS))]).picture_ids.unlink()
        self.search([("state", "=", "checking"), ("sent_on", "<", now - timedelta(minutes=30))]).write({"state": "review", "look": ["engine"]})  # its job was lost


def plain(number):
    """A number without what people put between its digits."""
    return "".join(c for c in (number or "").upper() if c.isalnum())


def _open_card(locked):
    text = vault.unlock(locked) if locked else ""
    return json.loads(text) if text else {}


class KolIdentityStep(models.Model):
    _name = "kol.identity.step"
    _description = "One step of an identity check"
    _sql_constraints = [("once", "unique(identity_id, what)", "Each step stands there once.")]

    identity_id = fields.Many2one("kol.identity", required=True, ondelete="cascade", index=True)
    what = fields.Selection([(s, s) for s in STEPS], required=True)
    state = fields.Selection([(s, s) for s in ("open", "reading", "ok", "again")], default="open", required=True)
    say = fields.Char(help="What was wrong with it.")
    how = fields.Char(help="With the camera or as a file.")
    found = fields.Json(help="What was measured. No name and no number.")
    read_locked = fields.Text(groups=fields.NO_ACCESS, help="What stands there, encrypted.")
    mark_locked = fields.Text(groups=fields.NO_ACCESS, help="The marks of the portrait, encrypted.")


class KolIdentityPicture(models.Model):
    _name = "kol.identity.picture"
    _description = "A picture of an IC or a face, encrypted"
    _order = "id"

    identity_id = fields.Many2one("kol.identity", required=True, ondelete="cascade", index=True)
    what = fields.Char(required=True)
    key = fields.Char(required=True, groups=fields.NO_ACCESS, help="Its place. A file that is put somewhere else doesn't open.")
    data = fields.Binary(attachment=True, groups=fields.NO_ACCESS)

    @api.model
    def _keep(self, identity, what, data):
        key = f"{identity.id}.{what}.{secrets.token_hex(8)}"
        return self.sudo().create({"identity_id": identity.id, "what": what, "key": key, "data": base64.b64encode(vault.seal(data, key))})

    def _open(self):
        """The picture itself."""
        me = self.sudo()[:1]
        return vault.unseal(base64.b64decode(me.data or b""), me.key) if me else b""


class ResPartnerIdentity(models.Model):
    _inherit = "res.partner"

    kol_identity_ids = fields.One2many("kol.identity", "partner_id")
    kol_identity_id = fields.Many2one("kol.identity", "Identity check", copy=False, readonly=True, ondelete="set null")
    kol_known_on = fields.Date("Identity checked on", copy=False, readonly=True, index=True)
    kol_who_asked = fields.Date("Last asked to show who they are", copy=False, readonly=True)
    kol_who_nudges = fields.Integer(copy=False, readonly=True)
    kol_ic_mark = fields.Char(copy=False, readonly=True, index=True, groups=fields.NO_ACCESS, help="The same for the same IC number, and says nothing about it.")

    def unlink(self):
        self.sudo().with_context(active_test=False).kol_identity_ids.unlink()
        return super().unlink()

    def _inverse_kol_ic(self):
        super()._inverse_kol_ic()
        for partner in self:
            partner.sudo().kol_ic_mark = vault.same(partner.kol_ic_number)

    def _identity(self):
        """The check that counts now: one that runs, or the one that was passed."""
        self.ensure_one()
        me = self.sudo()
        return me.kol_identity_ids.filtered(lambda i: i.state != "passed").sorted("id")[-1:] or me.kol_identity_id

    def _identity_copy(self):
        """For somebody who wants to know what we keep about them (models/leaving.py)."""
        me = self._identity()
        if not me:
            return []
        kept = {"front": "front of the card", "back": "back of the card", "portrait": "the portrait on it", "best": "your face", "selfie": "your face"}
        looks = [kept[w] for w in kept if w in me.picture_ids.mapped("what")] + (["your face, looking around"] if set(me.picture_ids.mapped("what")) & set(MOVES) else [])
        return [["Identity check", dict(STATES)[me.state] + (f", {self.sudo().kol_known_on}" if me.state == "passed" else "")], ["You said yes to it on", str(day_of(me.agreement_id.signed_at) or "")],
                ["Pictures of you (open them in your profile, Who you are)", ", ".join(dict.fromkeys(looks))], ["Your face in numbers, to compare it", "yes" if me.face_locked else "no"]]

    def _identity_when(self):
        when = config.get(self.env, "identity_when")
        return when if when in ("yes", "pay") and self.env["kol.identity"]._ready() else "off"

    def _identity_needed(self, moment="pay"):
        """Whether something is missing before a first yes ("yes": they have to have sent it) or before a payment ("pay": it has to be through)."""
        self.ensure_one()
        me, when = self.sudo(), self._identity_when()
        if when == "off" or me.kol_sample or me.kol_known_on:
            return False
        return True if moment == "pay" else when == "yes" and me._identity().state not in SENT


class KolBookingIdentity(models.Model):
    _inherit = "kol.booking"

    def action_kol_accept(self):
        """Nobody we don't know takes a job. A company's own creators are its own business."""
        me = self.env.user.partner_id
        if self.sudo().filtered(lambda b: b.partner_id == me and not b.is_own and not b.campaign_id.is_practice) and me._identity_needed("yes"):
            raise UserError(_("Show who you are first. It takes two minutes, and you do it once."))
        return super().action_kol_accept()

    @api.model
    def _daytime(self):
        """A payment is close and we still don't know who gets it: ask, a week apart and twice at most."""
        result = super()._daytime()
        today, soon = fields.Date.context_today(self), []
        for booking in self.search([("state", "in", ("insights_ok", "billed")), ("is_own", "=", False), ("campaign_id.is_practice", "=", False), ("partner_id.kol_known_on", "=", False)]):
            if (booking._paid_on() or today) <= today + timedelta(days=ASK_DAYS):
                soon.append(booking.partner_id.id)
        template = self.env.ref("ittify_kol.mail_template_kol_identity_ask", raise_if_not_found=False)
        for partner in self.env["res.partner"].browse(list(dict.fromkeys(soon))):
            fresh = partner.kol_who_asked and partner.kol_who_asked > today - timedelta(days=7)
            if template and partner.email and not fresh and partner.kol_who_nudges < 2 and partner._identity_needed("pay") and partner._identity().state not in (*SENT, "refused"):
                partner.write({"kol_who_asked": today, "kol_who_nudges": partner.kol_who_nudges + 1})
                template.sudo().send_mail(partner.id, force_send=False)
        return result

    def _payout_block(self):
        why = super()._payout_block()
        if not why and not self.is_own and self.partner_id._identity_needed("pay"):
            return _("we haven't confirmed who they are yet.")
        return why
