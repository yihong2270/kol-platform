"""Paying creators: payments are gathered into a run, a second manager approves it, finance transfers it, then it's marked paid.

A dispute or a refund at Stripe holds the campaign's payouts until a manager has looked.
"""
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import notes

_logger = logging.getLogger(__name__)
MANAGER = "ittify_kol.group_kol_manager"


class KolPayout(models.Model):
    _name = "kol.payout"
    _description = "Payment run"
    _order = "id desc"

    name = fields.Char("Reference", required=True, readonly=True, copy=False, index=True, default="New")
    booking_ids = fields.One2many("kol.booking", "payout_id")
    state = fields.Selection([("ready", "Waiting for approval"), ("approved", "Approved"), ("paid", "Paid"), ("cancelled", "Cancelled")], default="ready", required=True, index=True)
    made_by = fields.Many2one("res.users", readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_at = fields.Datetime(readonly=True)
    paid_on = fields.Date(readonly=True)
    pay_on = fields.Date("Pay day", readonly=True)
    bank_ref = fields.Char("Bank reference")
    total = fields.Monetary(compute="_compute_total", store=True)
    count = fields.Integer(compute="_compute_total", store=True)
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)

    @api.depends("booking_ids.agreed_fee")
    def _compute_total(self):
        for run in self:
            run.total, run.count = sum(run.booking_ids.mapped("agreed_fee")), len(run.booking_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("kol.payout") or "New"
        return super().create(vals_list)

    def _only_managers(self):
        if not self.env.user.has_group(MANAGER):
            raise UserError(_("Only a campaign manager can do this."))

    @api.model
    def _managers(self):
        """People who can approve: managers who have signed in at least once."""
        return self.env["res.users"].sudo().search([("groups_id", "in", self.env.ref(MANAGER).id), ("share", "=", False)]).filtered("login_date")

    @api.model
    def _prepare(self, bookings):
        """Put the ticked payments into a new run."""
        self._only_managers()
        bookings = bookings.filtered(lambda b: b.state == "billed" and not b.payout_id)
        if not bookings:
            raise UserError(_("Those payments are already in a run."))
        stuck = bookings.filtered(lambda b: b._payout_block())
        if stuck:
            raise UserError(_("%(name)s can't be paid yet: %(why)s", name=stuck[0].partner_id.name, why=stuck[0]._payout_block()))
        run = self.create({"made_by": self.env.uid, "pay_on": min(b._paid_on() or fields.Date.context_today(b) for b in bookings)})
        bookings.write({"payout_id": run.id})
        self.env["kol.security.event"].sudo()._note("payment", f"{run.name} prepared: {run.count} payments, {run.total:,.2f}", self.env.user.login)
        return run

    def _may_approve(self):
        """(allowed, why not). The person who prepared it can't approve it, unless they're the only manager."""
        self.ensure_one()
        if self.made_by == self.env.user and len(self._managers()) > 1:
            return False, _("Someone else has to approve it, because you prepared it.")
        return True, ""

    def action_approve(self):
        self._only_managers()
        for run in self:
            if run.state != "ready":
                raise UserError(_("This run was already decided."))
            allowed, why = run._may_approve()
            if not allowed:
                raise UserError(why)
            blocked = run.booking_ids.filtered(lambda b: b._payout_block())
            if blocked:
                raise UserError(_("%(name)s can't be paid yet: %(why)s", name=blocked[0].partner_id.name, why=blocked[0]._payout_block()))
            run.write({"state": "approved", "approved_by": self.env.uid, "approved_at": fields.Datetime.now()})
            alone = run.made_by == self.env.user
            self.env["kol.security.event"].sudo()._note("payment", f"{run.name} approved{' by the person who prepared it' if alone else ''}: {run.total:,.2f}", self.env.user.login, alert=alone)

    def action_cancel(self):
        self._only_managers()
        for run in self:
            if run.state not in ("ready", "approved"):
                raise UserError(_("This run is finished."))
            run.booking_ids.write({"payout_id": False})
            run.state = "cancelled"
            self.env["kol.security.event"].sudo()._note("payment", f"{run.name} cancelled", self.env.user.login)

    def action_paid(self, bank_ref=""):
        self._only_managers()
        for run in self:
            if run.state != "approved":
                raise UserError(_("Approve the run first."))
            blocked = run.booking_ids.filtered(lambda b: b.campaign_id.money_hold)
            if blocked:
                raise UserError(_("%(name)s can't be paid yet: %(why)s", name=blocked[0].partner_id.name, why=blocked[0]._payout_block()))
            run.booking_ids.action_mark_paid()
            run.write({"state": "paid", "paid_on": fields.Date.context_today(run), "bank_ref": (bank_ref or "")[:60]})
            self.env["kol.security.event"].sudo()._note("payment", f"{run.name} marked as paid: {run.total:,.2f}", self.env.user.login)


class KolBookingPayout(models.Model):
    _inherit = "kol.booking"

    payout_id = fields.Many2one("kol.payout", string="Payment run", index=True, readonly=True, copy=False, ondelete="set null")

    def _payout_ref(self):
        """What the creator sees on their bank statement."""
        self.ensure_one()
        return f"{self.payout_id.name}-{self.id}" if self.payout_id else ""

    def _payout_block(self):
        """Why this can't be paid at all, or nothing."""
        self.ensure_one()
        partner, campaign = self.partner_id.sudo(), self.campaign_id
        if campaign.money_hold:
            return _("the campaign is on hold. %s", campaign.money_hold)
        if campaign.is_self_serve and not campaign.is_own and campaign.payment_state not in ("paid", "partly_refunded"):
            return _("the brand's payment isn't in.")
        if not partner.bank_ids or not partner.kol_ic_number:
            return _("their bank or IC details are missing.")
        if self.post_ids.filtered(lambda p: p.odd and not p.odd_ok):
            return _("one of their posts needs a look first.")
        if not self.agreed_fee:
            return _("there's no agreed fee.")
        return ""

    def _payout_look(self):
        """Things a person should check before paying. None of them stops the payment."""
        self.ensure_one()
        partner = self.partner_id.sudo()
        bank = partner.bank_ids[:1]
        found = []
        if partner.kol_bank_changed_at and partner.kol_bank_changed_at > fields.Datetime.now() - timedelta(days=14):
            found.append(_("Bank details changed %s days ago. Call them on the number you knew before.", (fields.Datetime.now() - partner.kol_bank_changed_at).days))
        if bank:
            twins = self.env["res.partner.bank"].sudo().search([("sanitized_acc_number", "=", bank.sanitized_acc_number), ("partner_id", "!=", partner.id)]).partner_id
            if twins:
                found.append(_("The same account belongs to %s too.", ", ".join(twins.mapped("name")[:2])))

            def plain(name):
                return {w for w in "".join(c if c.isalnum() else " " for c in (name or "").lower()).split() if w not in ("bin", "binti", "bt", "b", "a", "l", "p", "al", "ap")}
            if partner.kol_legal_name and bank.acc_holder_name and not plain(partner.kol_legal_name) & plain(bank.acc_holder_name):
                found.append(_("The account holder's name is different from the IC name."))
        return found


class ResPartnerPayout(models.Model):
    _inherit = "res.partner"

    kol_bank_changed_at = fields.Datetime(copy=False, help="When a creator last replaced their bank account.")


class KolCampaignMoney(models.Model):
    _inherit = "kol.campaign"

    money_hold = fields.Char("Payouts on hold", readonly=True, copy=False, tracking=True, help="Why creators on this campaign can't be paid right now.")
    stripe_dispute = fields.Char(readonly=True, copy=False, groups="ittify_kol.group_kol_staff")

    def _hold_money(self, why):
        for campaign in self:
            campaign.money_hold = why
            notes.post(campaign, _("Payouts on hold: %s", why))
            self.env["kol.security.event"].sudo()._note("payment", f"{campaign.code} on hold: {why}", alert=True)
            campaign.activity_schedule("mail.mail_activity_data_todo", summary=_("Payouts on hold"), note=why, user_id=(campaign.user_id or self.env.ref("base.user_admin")).id)

    def _release_money(self):
        if not self.env.user.has_group(MANAGER):
            raise UserError(_("Only a campaign manager can do this."))
        for campaign in self.filtered("money_hold"):
            campaign.sudo().money_hold = False
            notes.post(campaign, _("Payouts released by %s.", self.env.user.name))
            self.env["kol.security.event"].sudo()._note("payment", f"{campaign.code} released", self.env.user.login)

    @api.model
    def _stripe_event(self, kind, obj):
        """What Stripe tells us after a payment. Each one can arrive twice or late, so every step can be repeated."""
        if kind == "refund.failed":  # the bank couldn't take it: the money is back at Stripe and a person has to pay it another way
            refund = self.env["kol.refund"].sudo().search([("stripe_id", "=", obj.get("id") or "-"), ("state", "=", "sent")], limit=1)
            if refund:
                refund.write({"state": "failed", "tries": 99, "error": (obj.get("failure_reason") or "the bank turned it down").replace("_", " ")})
                notes.post(refund.campaign_id, _("A refund of %s came back from the bank. Pay the brand another way, then tick it off.", f"{refund.amount:,.2f}"))
                self.env["kol.security.event"].sudo()._note("payment", f"{refund.campaign_id.code}: refund of {refund.amount:,.2f} came back", alert=True)
            return
        intent = obj.get("payment_intent") if isinstance(obj.get("payment_intent"), str) else (obj.get("payment_intent") or {}).get("id")
        campaign = self.sudo().search([("stripe_payment_intent", "=", intent)], limit=1) if intent else self.browse()
        campaign = campaign or (self.env["kol.payment"].sudo().search([("intent", "=", intent), ("state", "=", "paid")], limit=1).campaign_id if intent else campaign)
        if kind == "checkout.session.async_payment_failed":
            self.env["kol.payment"].sudo().search([("session_id", "=", obj.get("id") or "-"), ("state", "=", "open")]).write({"state": "closed"})
            waiting = self.sudo().search([("stripe_session_id", "=", obj.get("id")), ("payment_state", "=", "pending")], limit=1)
            waiting.payment_state = "unpaid"
            if waiting:
                notes.post(waiting, _("The bank turned the payment down. Nothing was sent to creators."))
                waiting.client_id.commercial_partner_id._brand_tell(_("Your payment didn't go through"), _("The bank turned down the payment for %s. Your plan is saved, so you can try again.", waiting.name), f"/brand/c/{waiting.id}")
            return
        if not campaign:
            return
        if kind == "charge.dispute.created" and campaign.stripe_dispute != obj.get("id"):
            campaign.stripe_dispute = obj.get("id")
            campaign._hold_money(_("The brand's bank is disputing the payment (%s). Answer it in Stripe before the deadline.", (obj.get("reason") or "no reason given").replace("_", " ")))
        elif kind == "charge.dispute.closed" and campaign.stripe_dispute == obj.get("id"):
            if obj.get("status") == "won":
                campaign.money_hold = False
                notes.post(campaign, _("Dispute won. Payouts can go on."))
            elif obj.get("status") == "lost":
                campaign._hold_money(_("The dispute was lost, so the brand's money went back. Decide with the team before paying creators."))
        elif kind == "charge.refunded":
            back = (obj.get("amount_refunded") or 0) / 100.0  # all that went back from this one payment
            ours = sum(campaign.refund_ids.filtered(lambda r: r.intent == intent and not r.again).mapped("amount")) if campaign.payment_ids else campaign.amount_refunded
            if back > ours + 0.5:  # refunded in Stripe itself, not by us
                extra = back - ours
                total = campaign.amount_refunded + extra
                self.env["kol.refund"].sudo().create({"campaign_id": campaign.id, "amount": extra, "note": _("refunded in Stripe by hand"), "intent": intent, "state": "sent", "sent_at": fields.Datetime.now()})
                campaign.write({"amount_refunded": total, "payment_state": "refunded" if total >= campaign.amount_paid - 0.5 else "partly_refunded"})
                campaign._hold_money(_("%s was refunded in Stripe by hand. Check who still gets paid.", f"RM {extra:,.2f}"))
