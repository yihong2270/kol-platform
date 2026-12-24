"""What happens to a campaign besides going to plan: the product has to reach people, someone can't do the job after all, someone never
posts, or the whole thing is called off. Money that comes free along the way goes to a replacement or back to the brand (models/money.py).
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from ..services import config, notes
from .selfserve import ACCEPTED

DELIVERY = [("none", "They don't need it"), ("ship", "We send it to them"), ("visit", "They come to us")]
SHIP = [("ask", "Waiting for their address"), ("to_send", "To send"), ("sent", "On its way"), ("got", "Received")]


class KolCampaignLife(models.Model):
    _inherit = "kol.campaign"

    must_do = fields.Text("Must be in every post", help="Tags, hashtags, words or shots every creator has to include.")
    must_not = fields.Text("Please avoid")
    delivery = fields.Selection(DELIVERY, "How creators get the product", default="none", required=True)
    delivery_note = fields.Text("About the visit or parcel", help="Where to come and when, or what is in the parcel.")
    parcels_told = fields.Datetime(copy=False)
    cancelled_on = fields.Date(readonly=True, copy=False)
    cancel_reason = fields.Char(readonly=True, copy=False)

    def _lead_days(self):
        """Days between paying and the first post: time to answer, and for a parcel to arrive."""
        return 7 if self.delivery == "ship" else 3

    # ------------------------------------------------------------ calling it off

    def _brand_may_cancel(self):
        """A brand can call it off by itself until the first creator says yes."""
        self.ensure_one()
        return self.state == "approved" and not self.cancelled_on and not self.booking_ids.filtered(lambda b: b.state in ACCEPTED)

    def _cancel(self, why=""):
        """Close every offer and every job that hasn't been posted, and give that money back. Creators who already posted still get paid."""
        self.ensure_one()
        campaign, today = self.sudo(), fields.Date.context_today(self)
        if campaign.state not in ("proposed", "approved", "running") or campaign.cancelled_on:
            raise UserError(_("This campaign can't be cancelled any more."))
        campaign._extra()._drop_extra()
        campaign.write({"cancelled_on": today, "cancel_reason": (why or "")[:200]})
        going = campaign.booking_ids.filtered(lambda b: b.state in ("shortlisted", "proposed", "offered", "approved") and not b.post_ids)
        told = going.filtered(lambda b: b.state in ("offered", "approved"))
        going.write({"state": "cancelled"})
        template = self.env.ref("ittify_kol.mail_template_kol_cancelled", raise_if_not_found=False)
        for booking in [pack[:1] for pack in told._packs() if pack.partner_id.email]:
            if template:
                template.sudo().send_mail(booking.id, force_send=False)
        notes.post(campaign, _("Cancelled by %(who)s. %(why)s", who=self.env.user.name, why=why or ""))
        campaign._settle_pitches()
        campaign._refund_free_money(_("the campaign was cancelled"))
        if campaign.booking_ids.filtered(lambda b: b.state in ACCEPTED):  # some posts are up: their results are still collected
            if campaign.state == "approved":
                campaign.action_start()
            campaign.end_date = today
            campaign.action_end()
        else:
            campaign.state = "done"

    # ------------------------------------------------------------ by date

    def _finish_on_date(self):
        """Close the jobs that never got a post before looking at the results."""
        self.ensure_one()
        if not self.is_own:
            today = fields.Date.context_today(self)
            for booking in self.booking_ids.filtered(lambda b: b.state == "insights_due" and not b.post_ids and not b.handed_on):
                if booking._last_day() < today:
                    booking._missed()
            if not self.booking_ids.filtered(lambda b: b.state in ACCEPTED):
                self.state = "done"  # nobody posted, so there is nothing to report
                return None
        return super()._finish_on_date()

    @api.model
    def _cron_self_serve(self):
        result = super()._cron_self_serve()
        self._cron_parcels()
        return result

    @api.model
    def _cron_parcels(self):
        """Once a day, tell a brand who is waiting for a parcel. Addresses are forgotten six weeks after the campaign."""
        now, Booking = fields.Datetime.now(), self.env["kol.booking"].sudo()
        waiting = Booking.search([("ship_state", "=", "to_send"), ("state", "=", "approved"), ("campaign_id.state", "in", ("approved", "running"))])
        for campaign in waiting.campaign_id.filtered(lambda c: not c.parcels_told or c.parcels_told < now - timedelta(hours=22)):
            names = waiting.filtered(lambda b, c=campaign: b.campaign_id == c).partner_id.mapped("name")
            campaign.client_id._brand_tell(
                _("%s to send", _("1 parcel") if len(names) == 1 else _("%s parcels", len(names))),
                _("%(who)s said yes to %(name)s and gave an address. Send the product, then add the tracking number so they know it's coming.", who=", ".join(names[:6]), name=campaign.name),
                f"/brand/c/{campaign.id}")
            campaign.parcels_told = now
        Booking.search([("ship_to", "!=", False), ("campaign_id.end_date", "<", fields.Date.context_today(self) - timedelta(days=45))]).write({"ship_to": False})


class KolBookingLife(models.Model):
    _inherit = "kol.booking"

    more_time = fields.Date("Can post until", copy=False, help="Given by staff to one creator who is late.")
    ship_state = fields.Selection(SHIP, "Product", copy=False, index=True)
    ship_to = fields.Text("Send it to", copy=False)
    ship_with = fields.Char("Courier", copy=False)
    ship_ref = fields.Char("Tracking number", copy=False)
    sent_on = fields.Date(copy=False)
    got_on = fields.Date(copy=False)

    # ------------------------------------------------------------ the product

    def action_kol_accept(self):
        typed = {b.partner_id.id: b.ship_to for b in self.sudo() if b.ship_to}
        result = super().action_kol_accept()
        for pack in self.sudo().filtered(lambda b: b.campaign_id.delivery == "ship")._packs():
            booking = pack[:1]._mine().filtered(lambda b: b.state == "approved")[:1]
            if booking and not pack[:1]._mine().filtered(lambda b: b.ship_state and b.state not in ("cancelled", "declined")):  # one parcel, however many stages
                booking._send_to(typed.get(booking.partner_id.id) or booking.partner_id.kol_ship_to)
        return result

    def _brand_agree(self):
        mine = self.sudo().filtered(lambda b: b.state in ("proposed", "offered") and b.campaign_id.delivery == "ship")
        result = super()._brand_agree()
        for pack in mine._packs():
            if not pack[:1]._mine().filtered("ship_state"):
                pack[:1].ship_state = "ask"
        return result

    def _send_to(self, address):
        """The creator says where the parcel should go. They can change it until it has been sent."""
        self.ensure_one()
        booking, address = self.sudo(), (address or "").strip()[:600]
        if booking.campaign_id.delivery != "ship" or booking.ship_state in ("sent", "got"):
            return
        booking.write({"ship_to": address or False, "ship_state": "to_send" if address else "ask"})
        if address:
            booking.partner_id.kol_ship_to = address

    def _ship(self, courier="", ref=""):
        self.ensure_one()
        booking = self.sudo()
        if booking.ship_state not in ("ask", "to_send", "sent"):
            raise UserError(_("There's nothing to send here."))
        first = booking.ship_state != "sent"
        booking.write({"ship_state": "sent", "ship_with": (courier or "").strip()[:60] or False, "ship_ref": (ref or "").strip()[:60] or False,
                       "sent_on": booking.sent_on or fields.Date.context_today(booking)})
        template = self.env.ref("ittify_kol.mail_template_kol_parcel", raise_if_not_found=False)
        if first and template and booking.partner_id.email:
            template.sudo().send_mail(booking.id, force_send=False)

    def _got(self):
        for booking in self.sudo().filtered(lambda b: b.ship_state in ("ask", "to_send", "sent")):
            booking.write({"ship_state": "got", "got_on": fields.Date.context_today(booking)})

    # ------------------------------------------------------------ not going to happen

    def _left_how(self):
        """What handing a job back counts as. models/blind.py knows when it doesn't count."""
        return "withdrew"

    def _withdraw(self, reason=""):
        """A creator who said yes can't do it after all."""
        self.ensure_one()
        booking, campaign = self.sudo(), self.sudo().campaign_id
        rest = booking._mine().filtered(lambda b: b.state == "approved" and not b.post_ids)  # what is posted stays theirs, and is paid
        if not rest:
            raise UserError(_("You've posted for this one already, so it can't be handed back here. Write to us."))
        rest._end(booking._left_how(), reason)
        notes.post(rest[:1], _("%(name)s can't do it after all. %(reason)s", name=booking.partner_id.name, reason=reason or ""))
        if booking.is_own:
            campaign.client_id._brand_tell(_("%s can't do it", booking.partner_id.name), _("%(name)s handed back %(job)s. %(why)s", name=booking.partner_id.name, job=campaign.name, why=reason or ""), f"/brand/c/{campaign.id}")
        elif not campaign.is_self_serve:
            campaign.activity_schedule("mail.mail_activity_data_todo", summary=_("%s withdrew", booking.partner_id.name), note=reason or "", user_id=(campaign.user_id or self.env.ref("base.user_admin")).id)

    def _last_day(self):
        """The last day a post still counts: a few days after the campaign, or longer when staff said so."""
        self.ensure_one()
        end = (self._by() or fields.Date.context_today(self)) + timedelta(days=config.get_int(self.env, "post_grace_days", 3))
        return max(end, self.more_time or end)

    def _missed(self):
        """Nobody pays for a post that never came: the share is free again, and the creator is told."""
        template = self.env.ref("ittify_kol.mail_template_kol_missed", raise_if_not_found=False)
        for booking in self.sudo():
            if booking.post_ids or booking.state not in ("approved", "insights_due"):
                raise UserError(_("%s has a post on this campaign.", booking.partner_id.name))
            booking._end("missed", _("No post by %s", format_date(self.env, fields.Date.context_today(booking), date_format="d MMM")))
            notes.post(booking, _("%s didn't post. Closed without payment.", booking.partner_id.name))
            if template and booking.partner_id.email:
                template.send_mail(booking.id, force_send=False)

    def _take_off(self, reason=""):
        """Staff take someone off a campaign the brand paid for: like a creator saying no."""
        for pack in self.sudo()._packs():
            rest = pack[:1]._mine().filtered(lambda b: not b.post_ids and b.state in ("offered", "approved", "insights_due"))
            if not rest:
                raise UserError(_("%s has posted or was already closed.", pack[:1].partner_id.name))
            rest._end("withdrew", reason)
            notes.post(rest[:1], _("Taken off by %(who)s. %(why)s", who=self.env.user.name, why=reason or ""))

    def _send_insight_request(self):
        """Someone who hasn't posted yet is told the last day for that, not asked for screenshots."""
        late = self.filtered(lambda b: not b.post_ids and not b.campaign_id.is_practice)
        for booking in late:
            booking._write_to("mail_template_post_reminder", last_day=booking._last_day())
        return super(KolBookingLife, self - late)._send_insight_request()


class ResPartnerLife(models.Model):
    _inherit = "res.partner"

    kol_ship_to = fields.Text("Delivery address", copy=False, help="Kept so a creator types it once. A brand only sees it after the creator said yes to its campaign.")

    kol_missed = fields.Integer("Times they didn't post", compute="_compute_kol_missed", store=True)

    @api.depends("kol_booking_ids.ended_how")
    def _compute_kol_missed(self):
        for partner in self:
            partner.kol_missed = len(partner.kol_booking_ids.filtered(lambda b: b.ended_how == "missed"))

    def _kol_record(self):
        """How reliable someone has been here: {done, missed, withdrew, looked}."""
        self.ensure_one()
        jobs = self.sudo().kol_booking_ids.filtered(lambda b: not b.is_sales)
        return {"done": len(jobs.filtered(lambda b: b.state in ("insights_ok", "billed", "paid"))), "missed": len(jobs.filtered(lambda b: b.ended_how == "missed")),
                "withdrew": len(jobs.filtered(lambda b: b.ended_how == "withdrew").campaign_id), "looked": len(jobs.filtered(lambda b: b.ended_how == "looked").campaign_id)}
