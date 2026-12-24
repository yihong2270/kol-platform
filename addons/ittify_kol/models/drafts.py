"""Drafts: a brand that asked to see the post first gets it here, says yes or asks for one change. Silence is a yes, so nobody waits for ever.

Three days to make it, counted from the day the product arrives, three for the brand to answer and one for the change (services/makes.py).

A video the brand posts itself goes the same way, only that the yes is the end of it: nothing goes up, nobody asks for insights, and the creator is paid.
"""
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import links, makes, notes
from .talk import tidy

_logger = logging.getLogger(__name__)

KEEP_DAYS = 30  # the files go a month after the stage; what was said about them stays
CLIP_DAYS = 90  # a video that was handed over is the brand's: it gets longer to download it
CHANGE_DAYS = 7  # to change a video that is handed over, before the job closes
STATES = [("sent", "With the brand"), ("yes", "The brand said yes"), ("silent", "No answer, so yes"), ("change", "One change asked for"), ("shown", "Changed")]


class KolDraft(models.Model):
    _name = "kol.draft"
    _description = "A post the brand sees before it goes up"
    _order = "id desc"

    booking_id = fields.Many2one("kol.booking", required=True, ondelete="cascade", index=True)
    campaign_id = fields.Many2one(related="booking_id.campaign_id", store=True, index=True)
    partner_id = fields.Many2one(related="booking_id.partner_id", store=True, string="Creator")
    link = fields.Char()
    words = fields.Text("Caption or note")
    file_ids = fields.Many2many("ir.attachment", string="Files")
    state = fields.Selection(STATES, default="sent", required=True, index=True)
    answer_by = fields.Date("Answer by")
    said = fields.Text("What the brand said")
    answered_on = fields.Datetime()
    answered_by = fields.Many2one("res.users")
    told = fields.Integer(help="Emails the brand got about it.")

    def _answer(self, yes, said=""):
        """The brand's answer. One change can be asked for, once."""
        self.ensure_one()
        draft, said = self.sudo(), (said or "").strip()[:1000]
        if said and draft.campaign_id.is_self_serve and not draft.booking_id.is_own:
            said = tidy(said, {v for v in draft.booking_id._mine().mapped("client_price") if v}, draft.campaign_id.must_do or "")[0]
        if draft.state != "sent" or draft.booking_id.state != "approved":
            raise UserError(_("This draft was answered already."))
        if not yes and len(said) < 5:
            raise UserError(_("Say what they should change."))
        draft.write({"state": "yes" if yes else "change", "said": said or False, "answered_on": fields.Datetime.now(), "answered_by": self.env.uid})
        notes.post(draft.booking_id, _("Draft answered: yes.") if yes else _("Draft answered, one change: %s", said))
        draft.booking_id._write_to("mail_template_kol_draft_answer", yes=yes, said=said)
        if yes:
            draft.booking_id._hand_over()

    def _silent(self):
        """Time to answer is over."""
        for draft in self.sudo().filtered(lambda d: d.state == "sent"):
            draft.write({"state": "silent", "answered_on": fields.Datetime.now()})
            notes.post(draft.booking_id, _("The brand didn't answer the draft, so it counts as yes."))
            draft.booking_id._write_to("mail_template_kol_draft_answer", yes=True, said="")
            draft.booking_id._hand_over()

    def _files(self):
        """[{n, name, kind}] for the page: pictures and videos can be shown, anything else is a download."""
        self.ensure_one()
        shown = {"image/png": "image", "image/jpeg": "image", "image/webp": "image", "video/mp4": "video", "video/quicktime": "video"}
        return [{"n": i, "name": f.name, "kind": shown.get(f.mimetype, "file")} for i, f in enumerate(self.sudo().file_ids.sorted("id"))]

    @api.model
    def _daytime(self):
        """Tell brands about drafts that wait for them, all of one campaign in one email, and forget old files."""
        today = fields.Date.context_today(self)
        waiting = self.search([("state", "=", "sent"), ("booking_id.state", "=", "approved"), ("campaign_id.is_practice", "=", False)])
        for campaign in waiting.campaign_id:
            mine = waiting.filtered(lambda d, c=campaign: d.campaign_id == c)
            fresh, closing = mine.filtered(lambda d: not d.told), mine.filtered(lambda d: d.told == 1 and d.answer_by == today)
            if not fresh and not closing:
                continue
            some, last = fresh | closing, min((fresh | closing).mapped("answer_by"))
            names = ", ".join(some.mapped("partner_id.name")[:5])
            campaign.client_id._brand_tell(
                _("1 draft to look at") if len(some) == 1 else _("%s drafts to look at", len(some)),
                _("%(who)s sent what they made for %(name)s. Say yes or ask for one change by %(day)s. No answer by then counts as yes.", who=names, name=campaign.name,
                  day=campaign._dates_text(last, last)), f"/brand/c/{campaign.id}#drafts")
            fresh.write({"told": 1})
            closing.write({"told": 2})
        old = self.search([("file_ids", "!=", False), ("booking_id.stage_id.end_date", "<", today - timedelta(days=KEEP_DAYS))], limit=100)
        old.filtered(lambda d: not d.booking_id.handed_on or d.booking_id.handed_on < today - timedelta(days=CLIP_DAYS)).file_ids.unlink()


class KolBookingDrafts(models.Model):
    _inherit = "kol.booking"

    draft_ids = fields.One2many("kol.draft", "booking_id")
    draft_nudges = fields.Integer("Times asked for the draft", readonly=True, copy=False)
    handed_on = fields.Date("Video handed over on", readonly=True, copy=False, help="A video the brand posts itself. Accepted, so this job is done.")

    def _is_clip(self):
        self.ensure_one()
        return self.stage_id.make == "clip"

    def _hand_over(self):
        """The brand has a video it posts itself. That was the whole job: there are no insights to wait for."""
        for booking in self.sudo().filtered(lambda b: b.stage_id.make == "clip" and b.state == "approved" and not b.handed_on):
            booking.write({"handed_on": fields.Date.context_today(booking), "state": "insights_ok"})
            notes.post(booking, _("The video is with the brand."))
            booking._results_in()
            if booking.is_own:
                booking.write({"state": "paid", "paid_on": booking.own_paid_on}) if booking.own_paid_on else None
                continue
            try:
                with self.env.cr.savepoint():
                    booking._create_bill()
            except Exception as exc:  # noqa: BLE001 - the hourly job tries again
                _logger.warning("Bill for booking %s not drafted yet: %s", booking.id, exc)

    def _clip_today(self):
        """One video that is handed over, today: asked for around the day it's due, a change that doesn't come, and the end of it."""
        self.ensure_one()
        booking, today, now, last = self.sudo(), fields.Date.context_today(self), self._draft_now(), self.draft_ids.sorted("id")[-1:]
        if now == "none" and booking._product_here():
            due = booking._draft_due()
            if today > max(booking._last_day(), due + timedelta(days=3)):
                return None if booking.is_own else booking._missed()
            step = 3 if today > due else 2 if today == due else 1 if today >= due - timedelta(days=makes.MADE) else 0
            if booking.draft_nudges < step:
                booking.draft_nudges = step
                booking._write_to("mail_template_kol_draft_due", due=due, late=step == 3)
        elif now == "sent" and last.answer_by < today:
            last._silent()
        elif now == "change":
            by = fields.Datetime.context_timestamp(last, last.answered_on).date() + timedelta(days=CHANGE_DAYS)
            if today > by and not booking.is_own:
                booking._missed()
            elif today >= by - timedelta(days=CHANGE_DAYS - 3) and booking.draft_nudges < 4:
                booking.draft_nudges = 4
                booking._write_to("mail_template_kol_draft_due", due=by, late=True)
        return None

    def _draft_now(self):
        """'' when this stage has no drafts. Otherwise none (still to come), sent (the brand is looking), change (one was asked for) or ok."""
        self.ensure_one()
        if not self.stage_id.draft:
            return ""
        last = self.draft_ids.sorted("id")[-1:]
        return {"sent": "sent", "change": "change"}.get(last.state, "ok") if last else "none"

    def _product_here(self):
        """Whether they can start: nothing has to be sent, it has arrived, or it left so long ago that it must have."""
        self.ensure_one()
        parcel = self._parcel_booking()
        return self.campaign_id.delivery != "ship" or parcel.ship_state == "got" or bool(parcel.sent_on and parcel.sent_on + timedelta(days=5) <= fields.Date.context_today(self))

    def _draft_due(self):
        """The day their draft is due: later when the product came late."""
        self.ensure_one()
        due, got = self.stage_id._draft_by(), self._parcel_booking().got_on
        return max(due, got + timedelta(days=makes.MADE)) if got else due

    def _may_post(self):
        return super()._may_post() and self._draft_now() in ("", "change", "ok") and not self._is_clip()

    def _send_draft(self, link="", words="", files=None):
        """The creator shows what they made. Until the brand answers they can send another one instead."""
        self.ensure_one()
        booking, today, now = self.sudo(), fields.Date.context_today(self), self._draft_now()
        if not now or booking.state != "approved" or now == "ok":
            raise UserError(_("This stage isn't waiting for a draft."))
        link = (link or "").strip()
        if link and not links.web(link):
            raise UserError(_("That link doesn't look right. Paste it from your browser."))
        if not link and not files:
            raise UserError(_("Add the video, a picture or a link to it."))
        if now == "sent":
            booking.draft_ids.filtered(lambda d: d.state == "sent").unlink()
        by = today + timedelta(days=makes.LOOK) if booking._is_clip() else max(today, min(today + timedelta(days=makes.LOOK), booking._by() - timedelta(days=1)))
        words = (words or "").strip()[:2000]
        if words and booking.campaign_id.is_self_serve and not booking.is_own:
            words = tidy(words, {v for v in booking._mine().mapped("agreed_fee") if v}, booking.campaign_id.must_do or "")[0]
        draft = booking.env["kol.draft"].create({
            "booking_id": booking.id, "link": links.web(link) or False, "words": words or False, "state": "shown" if now == "change" else "sent", "answer_by": by})
        if files:
            draft.file_ids = [(6, 0, booking.env["ir.attachment"].create([
                {"name": name, "raw": data, "mimetype": mimetype, "res_model": "kol.draft", "res_id": draft.id} for name, mimetype, data in files]).ids)]
        notes.post(booking, _("Changed draft sent.") if now == "change" else _("Draft sent. The brand can answer until %s.", by))
        if now == "change":
            booking._hand_over()
        return draft

    def _today(self):
        booking, today = self.sudo(), fields.Date.context_today(self)
        if booking._is_clip():
            return booking._clip_today() if booking.state == "approved" else None
        now = booking._draft_now() if booking.state == "approved" and not booking.post_ids else ""
        if now == "none" and booking._product_here():
            due = booking._draft_due()
            step = 3 if today > due else 2 if today == due else 1 if today >= due - timedelta(days=makes.MADE) else 0
            if booking.draft_nudges < step:
                booking.draft_nudges = step
                booking._write_to("mail_template_kol_draft_due", due=due, late=step == 3)
        elif now == "sent":
            booking.draft_ids.filtered(lambda d: d.state == "sent" and d.answer_by < today)._silent()
        return super()._today()

    @api.model
    def _daytime(self):
        result = super()._daytime()
        self.env["kol.draft"]._daytime()
        return result

    def _add_post(self, text, kind=""):
        """A post that went up before the brand had seen the draft is kept, and a person looks at it."""
        if self._is_clip():
            raise UserError(_("The brand posts this one itself. Send your video here instead of a link."))
        early = self._draft_now() in ("none", "sent")
        post = super()._add_post(text, kind)
        if early and not post.booking_id.campaign_id.is_practice:
            post.sudo().write({"early": True, "odd": post.odd or post._early_words()})
        return post


class KolPostDrafts(models.Model):
    _inherit = "kol.post"

    early = fields.Boolean("Went up before the brand had seen it", readonly=True, copy=False)

    def _early_words(self):
        return _("It went up before the brand had seen the draft.")
