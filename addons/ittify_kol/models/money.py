"""Money on a campaign bought online: a payment page that always matches the plan, refunds that can't go out twice, and an hourly
look for money left behind. Stages added later have a payment of their own (`kol.payment`); a refund goes back to the payments it came from.

Only Stripe says that a campaign is paid, and how much. A refund is written down first and sent by a job afterwards, always with the
same key, so a crash, a retry or two creators saying no at the same moment can't send it twice.
"""
import logging
import re
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, notes, stripe

_logger = logging.getLogger(__name__)
PAID = ("paid", "partly_refunded", "refunded")
SESSION = re.compile(r"cs_[A-Za-z0-9_]{1,250}")
PAGE_HOURS = 3   # how long a payment page stays open
TRIES = 24       # once an hour, then a person looks


class KolRefund(models.Model):
    _name = "kol.refund"
    _description = "Money going back to a brand"
    _order = "id desc"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="restrict", index=True)
    currency_id = fields.Many2one(related="campaign_id.currency_id")
    amount = fields.Monetary(required=True)
    note = fields.Char()
    intent = fields.Char("Payment it goes back to", required=True, index=True)
    again = fields.Boolean("Paid twice", help="A second payment for the same plan. It was never part of the campaign's money.")
    state = fields.Selection([("due", "On its way"), ("sent", "Sent"), ("failed", "Turned down")], default="due", required=True, index=True)
    tries = fields.Integer("Times it was turned down")
    error = fields.Char()
    stripe_id = fields.Char(index=True)
    sent_at = fields.Datetime()

    def _soon(self):
        for refund in self:
            refund.sudo().with_delay(priority=3, identity_key=identity_exact, description=f"Refund {refund.amount:,.2f} for {refund.campaign_id.code}")._send()

    def _send(self):
        """Ask Stripe for this refund. The key only changes after Stripe itself said no: after a timeout nobody knows whether it went
        through, so the same question is asked again and Stripe answers with the refund it already made."""
        self.ensure_one()
        refund = self.sudo()
        if refund.state == "sent":
            return
        campaign = refund.campaign_id
        try:
            answer = stripe.refund(self.env, refund.intent, refund.amount, refund.note or "", key=f"instakol-refund-{refund.id}-{refund.tries}")
        except stripe.StripeError as exc:
            first = refund.state != "failed" and exc.answered
            refund.write({"error": str(exc)[:250], "state": "failed" if exc.answered else "due", "tries": refund.tries + (1 if exc.answered else 0)})
            if first:
                notes.post(campaign, _("Stripe turned down a refund of %(amount)s: %(err)s. It is tried again every hour.", amount=f"{refund.amount:,.2f}", err=exc))
                self.env["kol.security.event"].sudo()._note("payment", f"{campaign.code}: refund of {refund.amount:,.2f} turned down", alert=True)
            return
        refund.write({"state": "sent", "stripe_id": answer.get("id"), "sent_at": fields.Datetime.now(), "error": False})
        notes.post(campaign, _("Refunded %(amount)s to the brand: %(note)s.", amount=f"{refund.amount:,.2f}", note=refund.note or ""))
        if not refund.again:
            campaign._notify_brand("mail_template_brand_refund")

    def action_again(self):
        """A person asks for it once more."""
        for refund in self.filtered(lambda r: r.state != "sent"):
            refund.sudo().tries = min(refund.tries, TRIES - 1)
            refund._soon()


class KolPayment(models.Model):
    """What a brand pays after the first time, for stages it adds to a running campaign."""
    _name = "kol.payment"
    _description = "A later payment on a campaign"
    _order = "id desc"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="restrict", index=True)
    currency_id = fields.Many2one(related="campaign_id.currency_id")
    amount = fields.Monetary(required=True)
    note = fields.Char("For")
    session_id = fields.Char(required=True, index=True)
    intent = fields.Char(index=True)
    state = fields.Selection([("open", "Payment started"), ("paid", "Paid"), ("closed", "Not used")], default="open", required=True, index=True)
    paid_at = fields.Datetime()

    def _look(self):
        """Did it get paid without us hearing?"""
        try:
            self._confirm()
        except stripe.StripeError as exc:
            if exc.answered:
                self.state = "closed"

    def _confirm(self):
        """Ask Stripe whether it was paid, then send the offers of the new stages. True once it is."""
        self.ensure_one()
        payment, campaign = self.sudo(), self.sudo().campaign_id
        if payment.state == "paid":
            return True
        page = stripe.get_checkout(self.env, payment.session_id)
        if str((page.get("metadata") or {}).get("campaign_id")) != str(campaign.id) or page.get("payment_status") != "paid":
            if page.get("status", "expired") == "expired":  # it ran out, or Stripe doesn't know it
                payment.state = "closed"
            return False
        intent, paid = page.get("payment_intent") or "", (page.get("amount_total") or 0) / 100.0
        payment.write({"state": "paid", "intent": intent, "amount": paid, "paid_at": fields.Datetime.now()})
        plan = campaign.booking_ids.filtered(lambda b: b.state == "shortlisted")
        if not plan or campaign.cancelled_on or campaign.state not in ("approved", "running"):  # what it was for is gone, so all of it goes back
            payment.state = "closed"
            campaign._paid_again(intent, paid, _("%s wasn't there any more", payment.note or _("The stage")))
            return True
        covered = campaign._covered(plan, paid)
        campaign.write({"amount_paid": campaign.amount_paid + paid, "payment_state": "partly_refunded" if campaign.amount_refunded else "paid"})
        notes.post(campaign, _("Paid online for %(what)s: %(amount)s %(cur)s.", what=payment.note, amount=f"{paid:,.2f}", cur=campaign.currency_id.name))
        fresh = campaign._extra()
        campaign._sell()
        fresh.payment_id = payment.id
        covered._send_offer()
        campaign.client_id._brand_tell(
            _("The offers for %s are out", payment.note), _("We received RM %(amount)s for %(name)s. %(who)s the offer now.", amount=f"{paid:,.2f}", name=campaign.name, who=_("%s has", campaign._only_one()._first()) if campaign._only_one() else _("Creators have")), f"/brand/c/{campaign.id}")
        campaign._fill_or_refund()
        return True


class KolBookingPlan(models.Model):
    """A plan can't change behind an open payment page: the page is closed first."""
    _inherit = "kol.booking"

    took_over = fields.Boolean("Took over a lost place", readonly=True, copy=False, help="Joined after the brand paid, because someone else said no.")

    def _plan_moves(self):
        self.campaign_id.filtered(lambda c: c.is_self_serve and c.state == "draft")._close_payment_page()

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        bookings._plan_moves()
        bookings.filtered(lambda b: b.campaign_id.is_self_serve and b.campaign_id.state != "draft").took_over = True
        return bookings

    def write(self, vals):
        if {"client_price", "state", "partner_id", "campaign_id"} & set(vals):
            self._plan_moves()
        return super().write(vals)

    def unlink(self):
        self._plan_moves()
        return super().unlink()


class KolCampaignPayment(models.Model):
    _inherit = "kol.campaign"

    refund_ids = fields.One2many("kol.refund", "campaign_id")
    payment_ids = fields.One2many("kol.payment", "campaign_id")

    # ------------------------------------------------------------ the payment page

    def _brand_checkout(self, base_url):
        """The address of a payment page for exactly this plan. One that is still open for the same amount is used again."""
        self.ensure_one()
        self._require_state("draft")
        campaign = self.sudo()
        plan = campaign.booking_ids.filtered(lambda b: b.state == "shortlisted")
        if not plan:
            raise UserError(_("The plan has no creators yet."))
        if campaign.is_practice:
            raise UserError(_("A practice campaign takes no money."))
        if campaign._too_soon() or campaign.start_date < fields.Date.add(fields.Date.context_today(self), days=campaign._lead_days()):
            raise UserError(_("The first post date is too close for creators to answer in time. Choose new dates first."))
        total = round(sum(plan.mapped("client_price")), 2)
        if campaign.payment_state == "pending" and campaign.stripe_session_id:
            page = stripe.get_checkout(self.env, campaign.stripe_session_id)
            if page.get("status") == "open" and page.get("url") and page.get("amount_total") == int(round(total * 100)):
                return page["url"]
            campaign._close_payment_page()
        people = len(plan.partner_id)
        page = stripe.create_checkout(
            self.env, amount=total, currency=campaign.currency_id.name or "MYR",
            name=f"{campaign.name}: creator campaign ({people} creator{'' if people == 1 else 's'})",
            description=f"{campaign.code}. {campaign._after_a_no()}{campaign._tax_words()}",
            email=campaign.client_id.email,
            success_url=f"{base_url}/brand/c/{campaign.id}/paid?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{base_url}/brand/c/{campaign.id}",
            metadata={"campaign_id": campaign.id, "campaign_code": campaign.code}, hours=PAGE_HOURS)
        campaign.write({"stripe_session_id": page["id"], "payment_state": "pending"})
        return page["url"]

    def _close_payment_page(self):
        """The plan is about to change, so the page opened for the old one stops working. Raises when it was already paid."""
        for campaign in self.sudo().filtered(lambda c: c.payment_state == "pending" and c.stripe_session_id):
            try:
                stripe.expire_checkout(self.env, campaign.stripe_session_id)
            except stripe.StripeError as exc:
                if not exc.answered:
                    raise UserError(_("We can't reach the payment service right now. Try again in a minute.")) from exc
                try:
                    page = stripe.get_checkout(self.env, campaign.stripe_session_id)
                except stripe.StripeError:
                    page = {}
                if page.get("status") == "complete":
                    if campaign._brand_confirm_payment():
                        raise UserError(_("This plan is already paid, and the offers are out.")) from exc
                    raise UserError(_("Your payment is on its way, so the plan can't change now.")) from exc
            campaign.write({"stripe_session_id": False, "payment_state": "unpaid"})

    def _brand_confirm_payment(self, session_id=None):
        """Ask Stripe about a payment page of this campaign, and send the offers when it's paid. The return page, the webhook and the
        hourly job all call this, in any order and any number of times. True once the campaign is paid."""
        self.ensure_one()
        campaign = self.sudo()
        done = campaign.payment_state in PAID
        later = campaign.payment_ids.filtered(lambda p: p.session_id == session_id)[:1] if session_id else None
        if later:
            return later._confirm()
        session_id = session_id or campaign.stripe_session_id or ""
        if not SESSION.fullmatch(session_id) or (done and session_id == campaign.stripe_session_id):
            return done
        page = stripe.get_checkout(self.env, session_id)
        if str((page.get("metadata") or {}).get("campaign_id")) != str(campaign.id) or page.get("payment_status") != "paid":
            return done
        intent, paid = page.get("payment_intent") or "", (page.get("amount_total") or 0) / 100.0
        if done or campaign.state != "draft":  # an older page of the same campaign was paid as well
            if intent and intent != campaign.stripe_payment_intent:
                campaign._paid_again(intent, paid)
            return done
        plan = campaign.booking_ids.filtered(lambda b: b.state == "shortlisted")
        campaign.write({"payment_state": "paid", "paid_at": fields.Datetime.now(), "amount_paid": paid, "tax_percent": config.get_float(self.env, "service_tax"), "stripe_session_id": session_id,
                        "stripe_payment_intent": intent or False, "state": "approved", "planning": False})
        notes.post(campaign, _("Paid online: %(amount)s %(cur)s.", amount=f"{paid:,.2f}", cur=campaign.currency_id.name))
        covered = campaign._covered(plan, paid)
        campaign._sell()
        covered._send_offer()
        campaign._offer_own()
        campaign._notify_brand("mail_template_brand_paid")
        campaign._fill_or_refund()
        return True

    def _covered(self, plan, paid):
        """Only what the money covers gets an offer, whatever the plan says by now. A creator's stages are bought together or not at all."""
        self.ensure_one()
        covered, left = plan.browse(), paid + 0.01
        for pack in plan.sorted("id")._packs():
            price = sum(pack.mapped("client_price"))
            if price <= left:
                covered |= pack
                left -= price
        if plan - covered:
            notes.post(self, _("The plan had grown past the amount paid, so %s creators were left out.", len((plan - covered).partner_id)))
            self.env["kol.security.event"].sudo()._note("payment", f"{self.code}: paid {paid:,.2f} for a bigger plan", alert=True)
            (plan - covered).unlink()
        return covered

    # ------------------------------------------------------------ paying for a stage that was added

    def _extra_checkout(self, base_url):
        """The address of a payment page for the stages that were added."""
        self.ensure_one()
        campaign, stages = self.sudo(), self.sudo()._extra()
        plan = campaign.booking_ids.filtered(lambda b: b.stage_id in stages and b.state == "shortlisted")
        if not plan or not campaign._may_add():
            raise UserError(_("There's nothing to pay for here."))
        late = [stage.name for stage, _day in campaign._too_soon()]
        if late:
            raise UserError(_("%s starts too soon now for creators to answer. Take it out and add it again with later dates.", late[0]))
        total, names = round(sum(plan.mapped("client_price")), 2), ", ".join(stages.mapped("name"))[:80]
        for payment in campaign.payment_ids.filtered(lambda p: p.state == "open" and p.kind == "stage"):
            page = stripe.get_checkout(self.env, payment.session_id)
            if page.get("status") == "open" and page.get("url") and page.get("amount_total") == int(round(total * 100)):
                return page["url"]
        campaign._close_extra_page()
        page = stripe.create_checkout(
            self.env, amount=total, currency=campaign.currency_id.name or "MYR", name=f"{campaign.name}: {names} ({len(plan.partner_id)} creator{'' if len(plan.partner_id) == 1 else 's'})",
            description=f"{campaign.code}. {campaign._after_a_no()}{campaign._tax_words()}", email=campaign.client_id.email,
            success_url=f"{base_url}/brand/c/{campaign.id}/paid?session_id={{CHECKOUT_SESSION_ID}}", cancel_url=f"{base_url}/brand/c/{campaign.id}",
            metadata={"campaign_id": campaign.id, "campaign_code": campaign.code}, hours=PAGE_HOURS)
        self.env["kol.payment"].sudo().create({"campaign_id": campaign.id, "amount": total, "note": names, "session_id": page["id"]})
        return page["url"]

    def _close_extra_page(self):
        """What the new stage costs is about to change, so a page opened for it stops working."""
        for payment in self.sudo().payment_ids.filtered(lambda p: p.state == "open"):
            try:
                stripe.expire_checkout(self.env, payment.session_id)
            except stripe.StripeError as exc:
                if not exc.answered:
                    raise UserError(_("We can't reach the payment service right now. Try again in a minute.")) from exc
                if payment._confirm():
                    raise UserError(_("That stage is already paid, and the offers are out.")) from exc
            payment.filtered(lambda p: p.state == "open").state = "closed"

    # ------------------------------------------------------------ giving money back

    def _money_in(self):
        """[(payment, what is left of it)], the latest first: where a refund can come from."""
        self.ensure_one()
        back = {}
        for refund in self.refund_ids.filtered(lambda r: not r.again):
            back[refund.intent] = back.get(refund.intent, 0.0) + refund.amount
        later = self.payment_ids.filtered(lambda p: p.state == "paid")
        rows = [(p.intent, p.amount) for p in later] + [(self.stripe_payment_intent, self.amount_paid - sum(later.mapped("amount")))]
        return [(intent, round(paid - back.get(intent, 0.0), 2)) for intent, paid in rows if intent and paid - back.get(intent, 0.0) > 0.005]

    def _payments(self):
        """Every payment on this campaign for receipts and the books, the first one first: {on, what, paid, back, fees, intent}."""
        self.ensure_one()
        campaign, back = self.sudo(), {}
        for refund in campaign.refund_ids.filtered(lambda r: not r.again):
            back[refund.intent] = back.get(refund.intent, 0.0) + refund.amount
        later, counted = campaign.payment_ids.filtered(lambda p: p.state == "paid").sorted("id"), campaign._counted()

        def fees(bookings):
            return sum(b.agreed_fee if b.fee_locked else b.proposed_rate for b in bookings)
        rows = [{"on": p.paid_at, "what": p.note or "", "paid": p.amount, "back": back.get(p.intent, 0.0), "fees": fees(counted.filtered(lambda b, p=p: (b.sale_payment_id or b.stage_id.payment_id) == p)), "intent": p.intent or ""} for p in later]
        first = {"on": campaign.paid_at, "what": "", "paid": round(campaign.amount_paid - sum(r["paid"] for r in rows), 2), "back": round(campaign.amount_refunded - sum(r["back"] for r in rows), 2),
                 "fees": fees(counted.filtered(lambda b: (b.sale_payment_id or b.stage_id.payment_id) not in later)), "intent": campaign.stripe_payment_intent or ""}
        return [first] + rows

    def _refund_free_money(self, note):
        """Give back what was paid but isn't placed with a creator. Counted now, sent in a moment (see KolRefund)."""
        for campaign in self.sudo():
            amount = round(campaign.amount_free, 2)
            if amount < 1 or not campaign.stripe_payment_intent:
                continue
            back = campaign.amount_refunded + amount
            campaign.write({"amount_refunded": back, "payment_state": "refunded" if back >= campaign.amount_paid - 0.5 else "partly_refunded"})
            notes.post(campaign, _("%(amount)s goes back to the brand: %(note)s.", amount=f"{amount:,.2f}", note=note))
            if not campaign.is_practice:
                sources = campaign._money_in() or [(campaign.stripe_payment_intent, amount)]
                for i, (intent, left) in enumerate(sources):
                    part = round(amount if i == len(sources) - 1 else min(amount, left), 2)
                    if part > 0:
                        self.env["kol.refund"].sudo().create({"campaign_id": campaign.id, "amount": part, "note": note, "intent": intent})._soon()
                    amount -= part

    def _paid_again(self, intent, amount, why=""):
        """A second payment for the same campaign, from an older page. All of it goes back."""
        self.ensure_one()
        Refund = self.env["kol.refund"].sudo()
        if amount and not Refund.search_count([("intent", "=", intent), ("again", "=", True)]):
            Refund.create({"campaign_id": self.id, "amount": amount, "note": why or _("paid twice"), "intent": intent, "again": True})._soon()
            notes.post(self, _("Paid a second time (%s). That payment goes back to the brand.", f"{amount:,.2f}"))
            self.client_id._brand_tell(
                _("Your payment goes back") if why else _("You paid twice, so one goes back"),
                _("RM %(amount)s for %(name)s came in after the plan had changed: %(why)s. We're returning all of it.", amount=f"{amount:,.2f}", name=self.name, why=why) if why
                else _("Two payments came in for %(name)s. We're returning the second one, RM %(amount)s.", name=self.name, amount=f"{amount:,.2f}"), f"/brand/c/{self.id}")

    # ------------------------------------------------------------ once an hour

    @api.model
    def _cron_self_serve(self):
        result = super()._cron_self_serve()
        self._cron_money()
        return result

    @api.model
    def _cron_money(self):
        """Payments whose answer never reached us, refunds that didn't go out, and shares that staff set free."""
        old = fields.Datetime.now() - timedelta(minutes=20)
        self._each(self.sudo().search([("payment_state", "=", "pending"), ("stripe_session_id", "!=", False), ("write_date", "<", old)]), lambda c: c._look_again())
        self._each(self.env["kol.payment"].sudo().search([("state", "=", "open"), ("write_date", "<", old)]), lambda p: p._look())
        self._each(self.env["kol.refund"].sudo().search([("state", "in", ("due", "failed")), ("tries", "<", TRIES), ("write_date", "<", old)]), lambda r: r._soon())
        self._each(self.sudo().search([("payment_state", "in", ("paid", "partly_refunded")), ("is_own", "=", False), ("money_hold", "=", False)]).filtered(lambda c: c.amount_free >= 1),
                   lambda c: c._fill_or_refund())

    def _look_again(self):
        """Did this one get paid while we weren't looking? A page that ran out lets the brand start again."""
        self.ensure_one()
        try:
            over = not self._brand_confirm_payment() and stripe.get_checkout(self.env, self.stripe_session_id).get("status", "expired") == "expired"
        except stripe.StripeError as exc:
            over = exc.answered
        if over:
            self.write({"stripe_session_id": False, "payment_state": "unpaid"})
