"""WhatsApp messages to creators, next to the emails: a new offer, a draft, time to post, insights, a message, a payment. Nothing goes out without the keys, to
someone who turned it off, or for practice."""
import json

from odoo import _, api, fields, models
from odoo.tools import format_datetime

from ..services import messaging, words
from .reference import TIMEZONE

ALSO = {"mail_template_kol_open": "post", "mail_template_post_reminder": "post", "mail_template_kol_draft_due": "draft", "mail_template_kol_message": "message"}  # emails that go out on WhatsApp too


class ResPartnerWhatsapp(models.Model):
    _inherit = "res.partner"

    kol_whatsapp = fields.Boolean("WhatsApp about their jobs", default=True)


class KolBookingWhatsapp(models.Model):
    _inherit = "kol.booking"

    def _whatsapp(self, moment, **about):
        """Send it in the background, so nobody waits for WhatsApp."""
        if not messaging.on(self.env):
            return
        for booking in self.sudo().filtered(lambda b: b.partner_id.phone and b.partner_id.kol_whatsapp and not b.campaign_id.is_practice):
            words = booking.with_context(lang=booking.partner_id.lang or "en_US")._whatsapp_words(moment, **about)
            booking.with_delay(priority=4, description=f"WhatsApp: {moment}")._send_whatsapp(moment, words)

    def _whatsapp_words(self, moment, who="", **_more):
        """What goes into {{1}}, {{2}} and so on."""
        self.ensure_one()
        campaign, first = self.campaign_id, words.first_name(self.partner_id.name)
        brand = self._brand()
        if not self._known() and not (self.env.lang or "").startswith("zh"):  # it stands in the middle of a sentence
            brand = brand[:1].lower() + brand[1:]
        if moment == "offer":
            offer = self._mine().filtered(lambda b: b.state == "offered") or self
            until = format_datetime(self.env, self.offer_deadline, tz=TIMEZONE, dt_format="M月d日 HH:mm" if (self.env.lang or "").startswith("zh") else "EEE d MMM, h:mm a")
            return [first, brand, ", ".join(b._you_make() for b in offer._by_date()), f"{sum(offer.mapped('proposed_rate')):,.0f}", until]
        if moment == "paid":
            return [first, f"{self.agreed_fee:,.2f}", self._job_name()]
        if moment == "message":
            return [first, who, campaign.name]
        day = {"draft": lambda: self._draft_due() if self.stage_id else False, "insights": lambda: self.insights_due_date}.get(moment, self._by)()
        return [first, brand if moment == "draft" else self._job_name(), self._day(day) or _("today")]

    def _send_whatsapp(self, moment, words):
        self.ensure_one()
        booking = self.sudo()
        went, said = messaging.send(self.env, moment, booking.partner_id.phone, words, booking.partner_id.lang or "en_US")
        self.env["ir.config_parameter"].sudo().set_param(f"ittify_kol.whatsapp_said_{moment}", json.dumps({"at": fields.Datetime.to_string(fields.Datetime.now()), "ok": went, "said": said}))
        return went

    def _write_to(self, template_xmlid, **context):
        result = super()._write_to(template_xmlid, **context)
        if template_xmlid in ALSO:
            self._whatsapp(ALSO[template_xmlid], **context)
        return result

    def _send_offer(self):
        result = super()._send_offer()
        for pack in self.sudo()._packs():
            pack[:1]._whatsapp("offer")
        return result

    def action_mark_paid(self):
        result = super().action_mark_paid()
        self._whatsapp("paid")
        return result

    @api.model
    def _whatsapp_texts(self):
        """For the settings page: the texts to enter at Meta, and how the last one of each went."""
        params, rows = self.env["ir.config_parameter"].sudo(), []
        for moment, (name, label, texts) in messaging.MOMENTS.items():
            try:
                last = json.loads(params.get_param(f"ittify_kol.whatsapp_said_{moment}") or "null")
            except ValueError:
                last = None
            rows.append({"moment": moment, "name": name, "label": label, "texts": [(code, {"en": "English", "ms": "Malay", "zh_CN": "Chinese (CHN)"}[code], text) for code, text in texts.items()], "last": last})
        return rows
