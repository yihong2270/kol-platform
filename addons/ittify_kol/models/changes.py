"""Changing a campaign that is already paid. A stage that hasn't started can move by up to a week when its creators agree, or be taken out, and its
money goes back. A new stage is a new payment (models/money.py); a company's own creators simply get the offer.
"""
import contextlib
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, makes, mix, notes
from ..services.words import contact
from .money import PAID

A_WEEK = timedelta(days=7)


class KolStageChanges(models.Model):
    _inherit = "kol.stage"

    payment_id = fields.Many2one("kol.payment", "Paid later with", readonly=True, copy=False, help="Empty: it was part of the first payment.")
    move_to = fields.Date("The brand wants it to start on", readonly=True)
    move_by = fields.Datetime("Creators answer that by", readonly=True)

    # ------------------------------------------------------------ other dates

    def _move_window(self):
        """(first, last) day this stage may be moved to, or None. A week either way from the day that was agreed, and never too soon to be ready."""
        self.ensure_one()
        today, here = fields.Date.context_today(self), self._here()
        if not self.sold or self.removed_on or self.move_to or self._begun() or here.post_ids or self.campaign_id.state not in ("approved", "running"):
            return None
        ready = makes.LOOK + makes.FIX + 1 if here.filtered(lambda b: b._draft_now() == "none") else 2
        low, high = max(self.first_start - A_WEEK, today + timedelta(days=ready)), self.first_start + A_WEEK
        return (low, high) if low <= high else None

    def _ask_move(self, day):
        """Ask everyone who said yes. Whoever still has the offer open sees the new dates in it. True when the stage moved at once."""
        self.ensure_one()
        window = self._move_window()
        if not window or not day or not window[0] <= day <= window[1]:
            raise UserError(_("%s can't move to that day.", self.name))
        if day == self.start_date:
            raise UserError(_("That's the day it starts now."))
        stage, booked = self.sudo(), self._here().filtered(lambda b: b.state == "approved")
        asked = booked.filtered(lambda b: b.partner_id.user_ids or not b.is_own)  # someone who never joined agreed with the company itself
        if not asked:
            stage._move(day)
            return True
        until = min(fields.Datetime.now() + timedelta(hours=config.get_int(self.env, "offer_hours", 48)), fields.Datetime.to_datetime(min(day, stage.start_date)) - timedelta(hours=11))  # nine in the evening before
        asked.write({"move_ok": "ask"})
        stage.write({"move_to": day, "move_by": until})
        notes.post(stage.campaign_id, _("%(stage)s: asked creators to move it to %(day)s.", stage=stage.name, day=day))
        asked._write_to("mail_template_kol_move")
        return False

    def _settle_move(self):
        """Everyone agreed: it moves. One no, or somebody's silence, and it stays where it was."""
        for stage in self.sudo().filtered("move_to"):
            asked = stage._here().filtered("move_ok")
            against, waiting = asked.filtered(lambda b: b.move_ok == "no"), asked.filtered(lambda b: b.move_ok == "ask")
            brand, page, campaign = stage.campaign_id.client_id, f"/brand/c/{stage.campaign_id.id}", stage.campaign_id
            if against or waiting and stage.move_by < fields.Datetime.now():
                can, late = asked.filtered(lambda b: b.move_ok == "yes"), against or waiting
                stage.write({"move_to": False, "move_by": False})
                asked.write({"move_ok": False})
                can._write_to("mail_template_kol_moved", moved=False)
                notes.post(campaign, _("%s keeps its dates: not everyone could move.", stage.name))
                if not campaign.is_practice:
                    brand._brand_tell(_("%s keeps its dates", stage.name), _("%(who)s couldn't make the new ones, so nothing changes for %(name)s.", who=", ".join(late.mapped("partner_id.name")[:4]), name=campaign.name), page)
            elif not waiting:
                stage._move(stage.move_to)
                asked._write_to("mail_template_kol_moved", moved=True)
                if not campaign.is_practice:
                    brand._brand_tell(_("%s has moved", stage.name), _("Everyone agreed. It now runs %(dates)s in %(name)s.", dates=campaign._dates_text(stage.start_date, stage.end_date), name=campaign.name), page)

    def _move(self, day):
        for stage in self.sudo():
            shift = day - stage.start_date
            stage.write({"start_date": day, "end_date": stage.end_date + shift, "move_to": False, "move_by": False})
            stage._here().write({"move_ok": False})
            notes.post(stage.campaign_id, _("%(stage)s now starts on %(day)s.", stage=stage.name, day=day))
            stage.campaign_id._sync_dates()

    # ------------------------------------------------------------ taking one out

    def _why_stays(self):
        """Why this stage can't be taken out, or nothing."""
        self.ensure_one()
        campaign = self.campaign_id
        if not self.sold or self.removed_on or campaign.cancelled_on or campaign.state not in ("approved", "running"):
            return _("%s can't be taken out any more.", self.name)
        if self._begun() or self._here().post_ids:
            return _("%s has started, so it stays.", self.name)
        if self._here().draft_ids:
            return _("Someone already made a draft for %s, so it stays. Write to us if you have to stop it.", self.name)
        if not campaign.stage_ids.filtered(lambda s: s != self and s.sold and not s.removed_on and s._here()):
            return _("%s is all that is left of the campaign. Cancel the campaign instead.", self.name)
        return ""

    def _take_out(self):
        """The brand doesn't want this stage after all: its creators are told and its money goes back."""
        self.ensure_one()
        why = self._why_stays()
        if why:
            raise UserError(why)
        stage, campaign = self.sudo(), self.sudo().campaign_id
        here = stage._here()
        told = here.filtered(lambda b: b.state in ("offered", "approved"))
        here._keep_parcel()
        here.write({"state": "cancelled"})
        stage.write({"removed_on": fields.Date.context_today(self), "move_to": False, "move_by": False})
        for booking in told:
            booking._write_to("mail_template_kol_cancelled", stage=stage.name, rest=bool(booking._mine().filtered(lambda b: b.state in ("offered", "approved", "posted", "insights_due"))))
        notes.post(campaign, _("%(who)s took out %(stage)s.", who=self.env.user.name, stage=stage.name))
        campaign._refund_free_money(_("%s was taken out", stage.name))
        campaign._sync_dates()

    # ------------------------------------------------------------ one that isn't paid yet

    def _drop_extra(self):
        """An added stage the brand decides not to pay for."""
        campaigns = self.sudo().campaign_id
        for stage in self.sudo().filtered(lambda s: not s.sold and s.campaign_id.state != "draft"):
            stage.campaign_id._close_extra_page()
            group, campaign = stage.group_id, stage.campaign_id
            campaign.booking_ids.filtered(lambda b, s=stage: b.stage_id == s).unlink()
            stage.unlink()
            if not group.stage_ids:
                group.unlink()
        campaigns._over_without_anyone()  # it may have been the last thing somebody still stood on


class KolBookingChanges(models.Model):
    _inherit = "kol.booking"

    move_ok = fields.Selection([("ask", "Asked"), ("yes", "Yes"), ("no", "No")], "Other dates", readonly=True, copy=False)

    def _answer_move(self, yes):
        self.ensure_one()
        booking = self.sudo()
        if booking.move_ok != "ask" or not booking.stage_id.move_to:
            raise UserError(_("The dates are settled already."))
        booking.move_ok = "yes" if yes else "no"
        booking.stage_id._settle_move()

    def _keep_parcel(self):
        """The delivery travels on one booking of each creator. When that one goes and others stay, it moves over."""
        for booking in self.sudo().filtered("ship_state"):
            rest = (booking._mine() - self).filtered(lambda b: b.state in ("offered", "approved", "posted", "insights_due"))[:1]
            if rest and not rest.ship_state:
                rest.write({f: booking[f] for f in ("ship_state", "ship_to", "ship_with", "ship_ref", "sent_on", "got_on")})
                booking.write({"ship_state": False, "ship_to": False})

    def _end(self, how, reason=""):
        self.filtered("stage_id")._keep_parcel()
        result = super()._end(how, reason)
        for booking in self.sudo().filtered(lambda b: b.stage_id and b.campaign_id.state != "draft"):  # nobody who left is asked for a stage that was added and isn't paid yet
            waiting = booking._mine().filtered(lambda b: b.state == "shortlisted")
            stages = waiting.stage_id
            waiting.unlink()
            with contextlib.suppress(UserError):  # Stripe is out of reach: the empty stage stays, and there's nothing to pay for in it
                stages.filtered(lambda s: not s.booking_ids)._drop_extra()
        self.sudo().campaign_id._over_without_anyone()
        return result

    @api.model
    def _daytime(self):
        result = super()._daytime()
        self.env["kol.campaign"]._each(self.env["kol.stage"].search([("move_to", "!=", False), ("move_by", "<", fields.Datetime.now())]), lambda s: s._settle_move())
        return result


class KolCampaignAdding(models.Model):
    _inherit = "kol.campaign"

    def _may_add(self):
        self.ensure_one()
        return bool(self.group_ids) and not self.cancelled_on and not self.is_practice and not self.money_hold and self.state in ("approved", "running") and (self.is_own or self.payment_state in PAID)

    def _extra(self):
        """Stages that were added and aren't paid yet."""
        self.ensure_one()
        return self.stage_ids.filtered(lambda s: not s.sold and not s.removed_on) if self.state not in ("draft", "proposed") else self.stage_ids.browse()

    def _add_stage(self, values, group=None, newcomers=None):
        """One more stage. With a group: the same people, at their price for it. Without: `newcomers` says how many, how big and for how much money.
        Returns (stage, who can't do it)."""
        self.ensure_one()
        campaign = self.sudo()
        if not campaign._may_add():
            raise UserError(_("Nothing can be added to this campaign any more."))
        reach = "" if campaign.is_own or group and group.is_own else contact(f"{values['name']}\n{values.get('words') or ''}", campaign.must_do or "")
        if reach:
            raise UserError(_("Creators read what to say in %(stage)s, so leave %(what)s out of it.", stage=values["name"], what=reach))
        campaign._close_extra_page()
        if not group:
            group = self.env["kol.group"].sudo().create({"campaign_id": campaign.id, "sequence": 50 + len(campaign.group_ids), "is_own": campaign.is_own, **newcomers["group"]})
        stage = self.env["kol.stage"].sudo().create({**values, "group_id": group.id})
        out = self.env["res.partner"]
        if group.is_own:
            campaign._match_own()
            campaign._sell()
            stage._here().filtered(lambda b: b.state == "proposed" and campaign._joined(b.partner_id))._send_offer()
        elif newcomers:
            campaign._rank_roster(explain=False)
            taken = campaign._all("booking_ids").partner_id
            for option in mix.share([(campaign._group_options(group, taken), group.wanted)], newcomers["budget"])[0]:
                campaign._book_group(group, option)
        else:
            people = campaign._all("booking_ids").filtered(lambda b: b.group_id == group and b.state not in ("cancelled", "declined")).partner_id
            for person in people:
                parts = campaign._group_offer(person, stage)
                if parts:
                    campaign._book_group(group, (0, 0, person.id, parts))
                else:
                    out |= person
        if not stage.booking_ids and not group.is_own:
            alone = not (group.stage_ids - stage)
            stage.unlink()
            group.unlink() if alone else None
            raise UserError(_("Nobody new fits that budget. Try more money or another size.") if newcomers else _("None of them has a price for that. Choose something else, or new creators."))
        return stage, out

    def _join_extra(self, group, person):
        """A replacement does what the others of the group do, so also a stage that was added and isn't paid yet."""
        for stage in self._extra().filtered(lambda s: s.group_id == group and s._still_time()):
            parts = self._group_offer(person, stage)
            if parts:
                self._book_group(group, (0, 0, person.id, parts))

    def _joined(self, partner):
        """Whether one of the company's own creators can get an offer here: they accepted its invitation."""
        return bool(self.env["kol.brand.creator"].sudo().search_count([("brand_id", "=", self.client_id.commercial_partner_id.id), ("partner_id", "=", partner.id), ("state", "=", "joined")]))
