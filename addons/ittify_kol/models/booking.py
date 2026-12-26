import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, dates, notes

_logger = logging.getLogger(__name__)

INSIGHT_DAYS = 7
REMINDER_DAYS = (3, 5, 7)


class KolBooking(models.Model):
    """One KOL in one campaign: the row on the campaign sheet."""

    _name = "kol.booking"
    _description = "KOL booking"
    _inherit = ["mail.thread", "mail.activity.mixin", "portal.mixin"]
    _order = "campaign_id desc, match_score desc, id"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True, tracking=True)
    partner_id = fields.Many2one("res.partner", string="KOL", required=True, domain=[("is_kol", "=", True)],
                                 index=True, tracking=True)
    account_id = fields.Many2one("kol.account", string="Main account", domain="[('partner_id', '=', partner_id)]")
    deliverables = fields.Text(help="For example: 1 Instagram Reel + 2 Stories.")
    currency_id = fields.Many2one("res.currency", related="campaign_id.currency_id", store=True)
    proposed_rate = fields.Monetary("Proposed rate", tracking=True)
    agreed_fee = fields.Monetary("Agreed fee", readonly=True, tracking=True,
                                 help="Locked from the proposed rate when the client approves.")
    fee_locked = fields.Boolean(readonly=True)
    client_price = fields.Monetary("Client price", tracking=True,
                                   help="What the client pays InstaKOL for this KOL. Shown on the proposal sheet.")
    margin = fields.Monetary(compute="_compute_margin", store=True, help="Client price minus KOL fee.")
    margin_percent = fields.Float("Margin %", compute="_compute_margin", store=True, aggregator="avg",
                                  digits=(5, 1))
    insights_overdue = fields.Boolean(compute="_compute_overdue", search="_search_insights_overdue")
    followers = fields.Integer(related="account_id.followers", string="Follower count")
    median_views = fields.Integer("Median views", compute="_compute_median_views")
    engagement_rate = fields.Float(related="account_id.engagement_rate", string="Engagement %")
    est_cpv = fields.Float("Est. cost per view", compute="_compute_est_cpv", digits=(12, 3),
                           help="Client price divided by this account's median views.")
    post_count = fields.Integer("Posts in", compute="_compute_post_count")
    total_views = fields.Integer("Views", compute="_compute_post_count")
    posts_expected = fields.Integer("Posts agreed", default=1,
                                    help="How many posts this KOL owes. The portal asks for links until all are in.")
    paid_on = fields.Date("Paid on", readonly=True, copy=False)
    match_score = fields.Float(digits=(5, 1), readonly=True)
    match_reason = fields.Text(readonly=True)
    match_concerns = fields.Text(readonly=True)
    state = fields.Selection([
        ("shortlisted", "Shortlisted"),
        ("proposed", "Proposed to client"),
        ("approved", "Client approved"),
        ("posted", "Posted"),
        ("insights_due", "Insights due"),
        ("insights_ok", "Insights approved"),
        ("billed", "Bill ready"),
        ("paid", "Paid"),
        ("cancelled", "Dropped"),
    ], default="shortlisted", tracking=True, index=True)

    post_ids = fields.One2many("kol.post", "booking_id", string="Posts")
    submission_ids = fields.One2many("kol.submission", "booking_id", string="Insight submissions")
    insights_due_date = fields.Date(compute="_compute_dates", store=True)
    payment_due_date = fields.Date(compute="_compute_dates", store=True)
    reminders_sent = fields.Integer(readonly=True)
    bill_id = fields.Many2one("account.move", string="Vendor bill", readonly=True, copy=False)

    # Payment list columns, readable by campaign managers only.
    payout_legal_name = fields.Char(related="partner_id.kol_legal_name", string="Legal name",
                                    groups="ittify_kol.group_kol_manager")
    payout_ic_number = fields.Char(related="partner_id.kol_ic_number", string="IC number",
                                   groups="ittify_kol.group_kol_manager")
    payout_bank_account_id = fields.Many2one("res.partner.bank", compute="_compute_payout_bank",
                                             groups="ittify_kol.group_kol_manager", string="Bank account")
    payout_bank_name = fields.Char(compute="_compute_payout_bank", groups="ittify_kol.group_kol_manager",
                                   string="Bank")
    payout_account_number = fields.Char(compute="_compute_payout_bank", groups="ittify_kol.group_kol_manager",
                                        string="Account number")
    payout_account_holder = fields.Char(compute="_compute_payout_bank", groups="ittify_kol.group_kol_manager",
                                        string="Account holder")

    @api.depends("client_price", "agreed_fee", "proposed_rate", "fee_locked", "campaign_id.tax_percent")
    def _compute_margin(self):
        for booking in self:
            cost, ours = booking.agreed_fee if booking.fee_locked else booking.proposed_rate, booking.campaign_id._without_tax(booking.client_price or 0.0)
            booking.margin = ours - (cost or 0.0)
            booking.margin_percent = 100.0 * booking.margin / ours if ours else 0.0

    @api.depends("account_id.median_views", "deliverables")
    def _compute_median_views(self):
        for booking in self:
            booking.median_views = booking.account_id._views_of(booking.deliverables) if booking.account_id else 0

    @api.depends("client_price", "median_views")
    def _compute_est_cpv(self):
        for booking in self:
            views = booking.median_views
            booking.est_cpv = booking.client_price / views if views and booking.client_price else 0.0

    @api.depends("post_ids.views")
    def _compute_post_count(self):
        for booking in self:
            booking.post_count = len(booking.post_ids)
            booking.total_views = sum(booking.post_ids.mapped("views"))

    def _compute_overdue(self):
        today = fields.Date.context_today(self)
        for booking in self:
            booking.insights_overdue = (booking.state == "insights_due" and booking.insights_due_date
                                        and booking.insights_due_date < today)

    def _search_insights_overdue(self, operator, value):
        domain = [("state", "=", "insights_due"), ("insights_due_date", "<", fields.Date.context_today(self))]
        return domain if (operator == "=") == bool(value) else ["!", "&"] + domain

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        """Adding a KOL by hand: fill in their main account, usual rate and the client price."""
        if not self.partner_id or not self.campaign_id:
            return
        campaign = self.campaign_id
        self.account_id = campaign._main_account(self.partner_id)
        if not self.proposed_rate:
            self.proposed_rate = campaign._usual_rate(self.partner_id)
            self.client_price = self._with_markup(self.proposed_rate) if self.proposed_rate else 0.0

    @api.onchange("proposed_rate")
    def _onchange_proposed_rate(self):
        if self.proposed_rate and not self.client_price:
            self.client_price = self.env["kol.booking"]._with_markup(self.proposed_rate)

    @api.model
    def _with_markup(self, rate):
        """What a brand pays for a creator's fee: our markup, and service tax when we have to charge it. Nothing comes on top of this."""
        markup = float(config.get(self.env, "default_markup") or 30.0)
        return round(rate * (1 + markup / 100.0) * (1 + config.get_float(self.env, "service_tax") / 100.0), 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("proposed_rate") and not vals.get("client_price"):
                vals["client_price"] = self._with_markup(vals["proposed_rate"])
        return super().create(vals_list)

    @api.depends("campaign_id.end_date", "campaign_id.payment_term_days", "results_on")
    def _compute_dates(self):
        for booking in self:
            end = booking.campaign_id.end_date
            booking.insights_due_date = end + timedelta(days=INSIGHT_DAYS) if end else False
            day = booking._pay_day(end) if end else False
            booking.payment_due_date = booking._pay_day(booking.results_on, 0) if day and booking.results_on and booking.results_on >= day else day  # approved after that day: the next one

    def _pay_day(self, ready, term=None):
        """The day this is paid when its results are fine on `ready`: the last fixed pay day within the time the campaign allows."""
        return dates.pay_day(ready, int(self.campaign_id.payment_term_days or 30) if term is None else term, dates.month_days(config.get(self.env, "pay_days")))

    def _paid_on(self):
        """The day a creator can count on: that pay day, or the next one when it has gone by without them."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        if self.state == "paid" or not self.payment_due_date or self.payment_due_date >= today:
            return self.paid_on if self.state == "paid" else self.payment_due_date
        return self._pay_day(today - timedelta(days=1), 1)

    @api.model
    def _new_pay_days(self):
        """The pay days were changed in Settings, or are new: every payment that is still to come gets its day again."""
        params, now = self.env["ir.config_parameter"].sudo(), str(config.get(self.env, "pay_days"))
        if params.get_param("ittify_kol.pay_days_set") != now:
            waiting = self.sudo().with_context(active_test=False).search([("state", "!=", "paid")])
            self.env.add_to_compute(self._fields["payment_due_date"], waiting)
            self.env.add_to_compute(self._fields["insights_due_date"], waiting)
            waiting.flush_recordset()
            params.set_param("ittify_kol.pay_days_set", now)

    def _you_make(self):
        """What the creator makes, in their language when it's one of the usual ones."""
        self.ensure_one()
        usual = {"1 video": _("1 video"), "1 Reel": _("1 Reel"), "1 Short": _("1 Short"), "1 note": _("1 note"), "1 Story": _("1 Story"), "1 post": _("1 post"), "1 photo post": _("1 photo post")}
        return usual.get(self.deliverables or "1 post") or self.deliverables

    def _compute_payout_bank(self):
        for booking in self:
            bank = booking.partner_id.sudo().bank_ids[:1]
            booking.payout_bank_account_id = bank
            booking.payout_bank_name = bank.bank_id.name if bank else False
            booking.payout_account_number = bank.acc_number if bank else False
            booking.payout_account_holder = bank.acc_holder_name or booking.partner_id.name if bank else False

    def _portal_step(self):
        """Where the KOL is on the four-step track: 0 booked, 1 post, 2 insights, 3 payment, 4 all done."""
        self.ensure_one()
        return {"approved": 1, "posted": 2, "insights_due": 2, "insights_ok": 3, "billed": 3, "paid": 4}.get(self.state, 0)

    def _compute_access_url(self):
        super()._compute_access_url()
        for booking in self:
            booking.access_url = f"/my/kol/booking/{booking.id}"

    # ------------------------------------------------------------ campaign sheet actions

    def action_client_approve(self):
        if self.filtered(lambda b: b.state not in ("shortlisted", "proposed")):
            raise UserError(_("Only shortlisted or proposed KOLs can be approved."))
        for booking in self:
            if not booking.proposed_rate:
                raise UserError(_("Set the KOL fee for %s before approval.", booking.partner_id.name))
            if not booking.client_price:
                raise UserError(_("Set the client price for %s before approval.", booking.partner_id.name))
            booking.write({"agreed_fee": booking.proposed_rate, "fee_locked": True, "state": "approved"})

    def action_drop(self):
        if self.filtered(lambda b: b.state not in ("shortlisted", "proposed", "approved")):
            raise UserError(_("A KOL who has posted, been billed or paid can't be dropped."))
        self.write({"state": "cancelled"})

    def action_unlock_fee(self):
        if not self.env.user.has_group("ittify_kol.group_kol_manager"):
            raise UserError(_("Only a campaign manager can change an agreed fee."))
        self.with_context(kol_unlock=True).write({"fee_locked": False, "state": "proposed"})

    def write(self, vals):
        if {"proposed_rate", "client_price"} & set(vals) and not self.env.context.get("kol_unlock"):
            for booking in self.filtered("fee_locked"):
                changed = [f for f in ("proposed_rate", "client_price") if f in vals and vals[f] != booking[f]]
                if changed:
                    raise UserError(_("The fee and client price for %s are locked since the client approved. "
                                      "A campaign manager must unlock them first.", booking.partner_id.name))
        return super().write(vals)

    # ------------------------------------------------------------ insight requests and reminders

    def _send_insight_request(self):
        template = self.env.ref("ittify_kol.mail_template_insight_request", raise_if_not_found=False)
        for booking in self.filtered(lambda b: not b.campaign_id.is_practice):
            if template and booking.partner_id.email:
                template.send_mail(booking.id, force_send=False)
            booking._whatsapp("insights")

    @api.model
    def _cron_insight_reminders(self):
        today = fields.Date.context_today(self)  # campaigns with stages remind post by post: models/stages.py
        for booking in self.search([("state", "=", "insights_due"), ("campaign_id.end_date", "!=", False), ("stage_id", "=", False)]):
            days = (today - booking.campaign_id.end_date).days
            if days in REMINDER_DAYS and booking.reminders_sent < REMINDER_DAYS.index(days) + 1:
                booking._send_insight_request()
                booking.reminders_sent = REMINDER_DAYS.index(days) + 1
                notes.post(booking, _("Reminder %s sent: screenshots due %s.",
                                            booking.reminders_sent, booking.insights_due_date))
            elif days > INSIGHT_DAYS and not booking.activity_ids:
                booking.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=_("Insights overdue"),
                    note=_("%s has not submitted approved screenshots.", booking.partner_id.name),
                    user_id=(booking.campaign_id.user_id or self.env.user).id,
                )

    def _check_insights_complete(self):
        """Insights are approved when every post has an approved submission."""
        for booking in self.filtered(lambda b: b.state == "insights_due"):
            posts = booking.post_ids
            approved_posts = booking.submission_ids.filtered(lambda s: s.state == "approved").post_id | posts.filtered("official")
            if booking.stage_id and (booking._missing() or posts.filtered(lambda p: not p.asked_on)):
                continue  # more is coming, or it's too early to count this one
            if posts and not (posts - approved_posts):
                booking.state = "insights_ok"
                booking._results_in()
                if booking.is_own:  # the company pays its creator itself
                    if booking.own_paid_on:
                        booking.write({"state": "paid", "paid_on": booking.own_paid_on})
                    continue
                # Draft the bill straight away so the payment list is ready; the hourly job retries if this fails.
                try:
                    with self.env.cr.savepoint():
                        booking._create_bill()
                except Exception as exc:  # noqa: BLE001
                    _logger.warning("Bill for booking %s not drafted yet: %s", booking.id, exc)

    # ------------------------------------------------------------ bills and payment list

    @api.model
    def _cron_create_bills(self):
        for booking in self.search([("state", "=", "insights_ok"), ("bill_id", "=", False), ("is_own", "=", False)]):
            try:
                booking._create_bill()
                self.env.cr.commit()
            except Exception as exc:  # noqa: BLE001 - keep going for other bookings, log on the record
                self.env.cr.rollback()
                notes.post(booking, _("Could not draft the vendor bill: %s", exc))

    def _create_bill(self):
        self.ensure_one()
        if self.is_own:
            return
        partner = self.partner_id
        bank = partner.sudo().bank_ids[:1]
        bill = self.env["account.move"].sudo().create({
            "move_type": "in_invoice",
            "partner_id": partner.id,
            "invoice_date": fields.Date.context_today(self),
            "invoice_date_due": self.payment_due_date or fields.Date.context_today(self),
            "ref": f"{self.campaign_id.name} / {partner.name}",
            "partner_bank_id": bank.id if bank else False,
            "invoice_line_ids": [(0, 0, {
                "name": f"KOL fee: {self.with_context(lang='en_US')._job_name()} ({self.deliverables or 'deliverables as agreed'})",
                "quantity": 1,
                "price_unit": self.agreed_fee,
            })],
        })
        self.write({"bill_id": bill.id, "state": "billed"})

    def action_remind(self):
        """Chase the KOL now for whatever they owe: a post link while the campaign runs, insights after it ends."""
        sent = 0
        for booking in self.filtered(lambda b: not b.stage_id or b.stage_id._begun()):
            if booking.state == "insights_due":
                booking._send_insight_request()
                notes.post(booking, _("Insights reminder sent by %s.", self.env.user.name))
                sent += 1
            elif booking.state in ("approved", "posted") and booking.post_count < max(booking.posts_expected, 1):
                booking._write_to("mail_template_post_reminder")
                notes.post(booking, _("Post link reminder sent by %s.", self.env.user.name))
                sent += 1
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("Reminders"), "type": "success" if sent else "warning",
            "message": _("%s reminder(s) sent.", sent) if sent else _("Nothing to chase: these KOLs owe nothing right now.")}}

    def _log_payment_export(self):
        user = self.env.user.name
        for booking in self:
            notes.post(booking, _("Included in the payment list for finance, downloaded by %s.", user))

    def action_download_payment_list(self):
        """Server action on the payment list: download the selected rows as Excel for finance."""
        ids = ",".join(str(i) for i in self.ids)
        return {"type": "ir.actions.act_url", "url": f"/instakol/payments.xlsx?ids={ids}", "target": "self"}

    def action_mark_paid(self):
        if not self.env.user.has_group("ittify_kol.group_kol_manager"):
            raise UserError(_("Only a campaign manager can mark payments as paid."))
        if self.filtered(lambda b: b.state != "billed"):
            raise UserError(_("Only KOLs with a bill ready can be marked paid."))
        for booking in self:
            if booking.bill_id and booking.bill_id.state == "draft":
                booking.bill_id.sudo().action_post()
            booking.write({"state": "paid", "paid_on": fields.Date.context_today(booking)})
            template = self.env.ref("ittify_kol.mail_template_kol_paid", raise_if_not_found=False)
            if template and booking.partner_id.email:
                template.sudo().send_mail(booking.id, force_send=False)
        for campaign in self.campaign_id:  # with stages, people are paid while the campaign still runs: it closes after its report
            if all(b.state in ("paid", "cancelled", "declined") for b in campaign.booking_ids) and (campaign.state == "reporting" or not campaign.group_ids):
                campaign.state = "done"
