"""The self-serve brand channel.

A brand signs up, describes its product, budget and dates, and gets an AI-built plan of creators from the roster.
It pays the plan online (Stripe). Each creator then gets an offer in the KOL portal and accepts or declines.
A decline is replaced by the next best creator who fits the money left; if none fits, that money is refunded.
From then on the campaign runs itself: it starts and ends on its dates, collects insights and sends the report.
"""
import logging
import string
import time
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, notes, stripe

_logger = logging.getLogger(__name__)

OBJECTIVES = [("awareness", "Get seen by as many people as possible"),
              ("engagement", "Get people talking and saving"),
              ("traffic", "Send people to my shop or website")]
OPEN_OFFER = ("offered",)
COMMITTED = ("shortlisted", "proposed", "offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")
ACCEPTED = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
_ESTIMATE = {}  # database name -> (time, bookable creators); the public estimate reads this, not the roster


class ResPartnerBrand(models.Model):
    _inherit = "res.partner"

    is_brand = fields.Boolean("Self-serve brand", index=True,
                              help="A company that signed up to buy campaigns online.")


class KolCampaignSelfServe(models.Model):
    _inherit = "kol.campaign"

    is_self_serve = fields.Boolean("Self-serve", index=True, readonly=True)
    product_name = fields.Char("Product")
    product_url = fields.Char("Product link")
    objective = fields.Selection(OBJECTIVES, default="awareness")
    plan_summary = fields.Text("Plan summary", help="Written by the AI for the brand.")
    payment_state = fields.Selection([
        ("unpaid", "Not paid"), ("pending", "Payment started"), ("paid", "Paid"),
        ("partly_refunded", "Paid, part refunded"), ("refunded", "Refunded"),
    ], default="unpaid", tracking=True, readonly=True)
    stripe_session_id = fields.Char(readonly=True, copy=False, groups="ittify_kol.group_kol_staff")
    stripe_payment_intent = fields.Char(readonly=True, copy=False, groups="ittify_kol.group_kol_staff")
    amount_paid = fields.Monetary(readonly=True, copy=False)
    amount_refunded = fields.Monetary(readonly=True, copy=False)
    paid_at = fields.Datetime(readonly=True, copy=False)
    amount_committed = fields.Monetary("Committed to creators", compute="_compute_committed")
    amount_free = fields.Monetary("Paid but not yet placed", compute="_compute_committed")
    est_views = fields.Integer("Expected views", compute="_compute_committed")

    @api.depends("booking_ids.state", "booking_ids.client_price", "amount_paid", "amount_refunded")
    def _compute_committed(self):
        for campaign in self:
            live = campaign._all("booking_ids").filtered(lambda b: b.state in COMMITTED)
            campaign.amount_committed = sum(live.mapped("client_price"))
            campaign.amount_free = max(0.0, campaign.amount_paid - campaign.amount_refunded - campaign.amount_committed) \
                if campaign.amount_paid else 0.0
            campaign.est_views = sum(live.mapped("median_views"))

    # ------------------------------------------------------------ planning

    def _rate_for(self, partner):
        """The usual rate the plan books: on the brand's platforms, cheapest first. Returns a kol.rate or empty."""
        account = self._main_account(partner)
        Rate = self.env["kol.rate"].sudo()
        return Rate.search([("partner_id", "=", partner.id), ("platform", "=", account.platform), ("price", ">", 0)],
                           order="price asc", limit=1) or \
            Rate.search([("partner_id", "=", partner.id), ("price", ">", 0)], order="price asc", limit=1)

    def _read_brief_with_ai(self):
        """Let the AI pick niches, languages and audience from the brand's description. Optional: skipped without a key."""
        self.ensure_one()
        if not config.get(self.env, "anthropic_api_key"):
            return False
        env = self.env
        try:
            result = ai.read_brief(env, self.product_name or self.name, self.brief or "", self.objective,
                                   env["kol.niche"].search([]).mapped("name"),
                                   env["kol.language"].search([]).mapped("name"))
        except ai.AIError as exc:
            _logger.warning("Brief reading failed for campaign %s: %s", self.id, exc)
            return False
        niches = env["kol.niche"].search([("name", "in", result.get("niches") or [])])
        languages = env["kol.language"].search([("name", "in", result.get("languages") or [])])
        values = {"plan_summary": (result.get("summary") or "")[:600]}
        if niches and not self.niche_ids:
            values["niche_ids"] = [(6, 0, niches.ids)]
        if languages and not self.language_ids:
            values["language_ids"] = [(6, 0, languages.ids)]
        if result.get("location") and not self.target_location:
            values["target_location"] = result["location"][:80]
        self.write(values)
        return True

    def _plan_value(self, partner, score):
        """How good a buy this creator is for the brand's objective: fit times expected result per ringgit."""
        account = self._main_account(partner)
        rate = self._rate_for(partner)
        price = self.env["kol.booking"]._with_markup(rate.price) if rate else 0.0
        if not price:
            return 0.0, price
        if self.objective == "engagement":
            result = (account.median_views or 0) * max(account.engagement_rate or 0.0, 0.5) / 100.0
        else:
            result = account.median_views or 0
        if account.verified_by:  # proved accounts come first when the numbers are close
            result *= 1.1
        return (score / 100.0) * (result or 1.0) / price, price

    # ------------------------------------------------------------ public estimate

    @api.model
    def _bookable(self):
        """What each bookable creator offers, without who they are: [(rates by platform, views by platform)]."""
        hit = _ESTIMATE.get(self.env.cr.dbname)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        partners = self.env["res.partner"].sudo().search([
            ("is_kol", "=", True), ("kol_stage", "!=", "prospect"), ("email", "!=", False),
            ("kol_rate_ids.price", ">", 0), ("kol_account_ids.median_views", ">", 0)], limit=5000)
        rows = []
        for partner in partners:
            rates, views = {}, {}
            for rate in partner.kol_rate_ids.filtered(lambda r: r.price > 0):
                rates[rate.platform] = min(rate.price, rates.get(rate.platform, rate.price))
            for account in partner.kol_account_ids:
                views[account.platform] = max(account.median_views or 0, views.get(account.platform, 0))
            rows.append((rates, views))
        _ESTIMATE[self.env.cr.dbname] = (time.time(), rows)
        return rows

    @api.model
    def _brand_estimate(self, budget, platforms=None):
        """Roughly what a budget buys. Only totals leave this method: no names, no single prices."""
        Booking = self.env["kol.booking"].sudo()
        options = []
        for rates, views in self._bookable():
            allowed = {p: v for p, v in views.items() if v and (not platforms or p in platforms)}
            if not allowed:
                continue
            platform = max(allowed, key=allowed.get)
            price = Booking._with_markup(rates.get(platform) or min(rates.values()))
            options.append((allowed[platform] / price, price, allowed[platform], platform))
        options.sort(reverse=True)
        limit = int(config.get(self.env, "max_creators") or 12)
        spent = total = 0
        mix = []
        for _value, price, seen, platform in options:
            if len(mix) < limit and spent + price <= budget:
                spent, total = spent + price, total + seen
                mix.append(platform)
        digits = max(0, len(str(int(total))) - 2)
        return {"creators": len(mix), "views": int(round(total, -digits)), "mix": sorted(mix), "open": bool(options)}

    @api.model
    def _brand_curve(self, low, high, points=44):
        """The estimate at every stop along the landing page's budget slider, so dragging needs no requests."""
        key = (self.env.cr.dbname, "curve", low, high)
        hit = _ESTIMATE.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        curve, last = [], None
        for i in range(points):
            budget = low * (high / low) ** (i / (points - 1))
            data = self._brand_estimate(budget)
            if last is None or (data["creators"], data["views"]) != last:
                curve.append({"budget": round(budget), "creators": data["creators"], "views": data["views"], "mix": data["mix"]})
                last = (data["creators"], data["views"])
        result = {"curve": curve, "open": bool(self._bookable())}
        _ESTIMATE[key] = (time.time(), result)
        return result

    def _build_plan(self, keep=None):
        """Fill the budget with the best-value creators, keeping any already on the plan. Nothing is offered yet."""
        self.ensure_one()
        self._require_state("draft")
        if not self.budget:
            raise UserError(_("Set a budget first."))
        Booking = self.env["kol.booking"].sudo()
        keep = keep if keep is not None else self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        (self.booking_ids.filtered(lambda b: b.state == "shortlisted") - keep).unlink()
        self._rank_roster()
        cache = self.match_cache or {}
        taken = keep.partner_id
        spent = sum(keep.mapped("client_price"))
        limit = int(config.get(self.env, "max_creators") or 12)
        options = []
        for partner in self.env["res.partner"].browse([int(k) for k in cache]).exists():
            if partner in taken or not partner.email or partner.kol_stage == "prospect":
                continue
            value, price = self._plan_value(partner, cache[str(partner.id)].get("score") or 0)
            if value > 0:
                options.append((value, price, partner))
        options.sort(key=lambda o: -o[0])
        added = 0
        for value, price, partner in options:
            if len(keep) + added >= limit:
                break
            if spent + price > self.budget:
                continue
            rate = self._rate_for(partner)
            hit = cache.get(str(partner.id), {})
            Booking.create({
                "campaign_id": self.id, "partner_id": partner.id, "account_id": self._main_account(partner).id,
                "proposed_rate": rate.price, "client_price": Booking._with_markup(rate.price),
                "deliverables": f"1 {rate.content_format}" if rate.content_format else "1 post",
                "match_score": hit.get("score") or 0, "match_reason": hit.get("reason") or "",
                "match_concerns": hit.get("concerns") or "", "state": "shortlisted",
            })
            spent += price
            added += 1
        return added

    def action_brand_plan(self):
        """Read the brief, then build a plan that fits the budget."""
        for campaign in self:
            campaign._read_brief_with_ai()
            campaign._build_plan(keep=campaign.booking_ids.browse())
        return True

    # ------------------------------------------------------------ payment

    def _brand_checkout(self, base_url):
        self.ensure_one()
        self._require_state("draft")
        plan = self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        if not plan:
            raise UserError(_("The plan has no creators yet."))
        if self.is_practice:
            raise UserError(_("A practice campaign takes no money."))
        if self.start_date < fields.Date.add(fields.Date.context_today(self), days=3):
            raise UserError(_("The first post date is too close for creators to answer in time. Choose new dates first."))
        total = sum(plan.mapped("client_price"))
        session = stripe.create_checkout(
            self.env, amount=total, currency=self.currency_id.name or "MYR",
            name=f"{self.name}: creator campaign ({len(plan)} creators)",
            description=f"{self.code}. Creators who decline are replaced or refunded.",
            email=self.client_id.email,
            success_url=f"{base_url}/brand/c/{self.id}/paid?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{base_url}/brand/c/{self.id}",
            metadata={"campaign_id": self.id, "campaign_code": self.code},
        )
        self.sudo().write({"stripe_session_id": session["id"], "payment_state": "pending"})
        return session["url"]

    def _brand_confirm_payment(self, session_id=None):
        """Check the Stripe session; if paid, send the offers. Safe to call more than once (return page and webhook)."""
        self.ensure_one()
        campaign = self.sudo()
        if campaign.payment_state in ("paid", "partly_refunded", "refunded"):
            return True
        session_id = session_id or campaign.stripe_session_id
        if not session_id or session_id != campaign.stripe_session_id:
            return False
        session = stripe.get_checkout(self.env, session_id)
        if session.get("payment_status") != "paid":
            return False
        campaign.write({
            "payment_state": "paid", "paid_at": fields.Datetime.now(),
            "amount_paid": (session.get("amount_total") or 0) / 100.0,
            "stripe_payment_intent": session.get("payment_intent") or False,
            "state": "approved",
        })
        notes.post(campaign, _("Paid online: %(amount)s %(cur)s.", amount=campaign.amount_paid,
                               cur=campaign.currency_id.name))
        campaign.booking_ids.filtered(lambda b: b.state == "shortlisted")._send_offer()
        campaign._notify_brand("mail_template_brand_paid")
        return True

    def _refund_free_money(self, note):
        """Give back what was paid but can't be placed with a creator."""
        for campaign in self.sudo():
            amount = round(campaign.amount_free, 2)
            if amount < 1 or not campaign.stripe_payment_intent:
                continue
            try:
                if not campaign.is_practice:
                    stripe.refund(self.env, campaign.stripe_payment_intent, amount, note)
            except stripe.StripeError as exc:
                notes.post(campaign, _("Refund of %(amount)s failed: %(err)s. Refund it by hand in Stripe.",
                                       amount=amount, err=exc))
                continue
            campaign.amount_refunded += amount
            campaign.payment_state = "refunded" if campaign.amount_refunded >= campaign.amount_paid - 0.5 \
                else "partly_refunded"
            notes.post(campaign, _("Refunded %(amount)s to the brand: %(note)s", amount=amount, note=note))
            campaign._notify_brand("mail_template_brand_refund")

    def _fill_or_refund(self):
        """After a decline: offer the free money to the next best creators who fit it, then refund what's left."""
        for campaign in self.sudo():
            if campaign.state not in ("approved", "running"):
                continue
            cache = campaign.match_cache or {}
            in_time = not campaign.start_date or campaign.start_date > fields.Date.context_today(self)
            if campaign.state == "approved" and in_time:  # once posting starts it is too late to brief someone new
                options = []
                for partner in self.env["res.partner"].browse([int(k) for k in cache]).exists():
                    if partner in campaign.booking_ids.partner_id or not partner.email or partner.kol_stage == "prospect":
                        continue
                    value, price = campaign._plan_value(partner, cache[str(partner.id)].get("score") or 0)
                    if value > 0:
                        options.append((value, price, partner))
                options.sort(key=lambda o: -o[0])
                for _value, price, partner in options:
                    if price > campaign.amount_free:
                        continue
                    rate = campaign._rate_for(partner)
                    hit = cache.get(str(partner.id), {})
                    booking = self.env["kol.booking"].sudo().create({
                        "campaign_id": campaign.id, "partner_id": partner.id,
                        "account_id": campaign._main_account(partner).id,
                        "proposed_rate": rate.price, "client_price": price,
                        "deliverables": f"1 {rate.content_format}" if rate.content_format else "1 post",
                        "match_score": hit.get("score") or 0, "match_reason": hit.get("reason") or "",
                        "state": "shortlisted",
                    })
                    booking._send_offer()
                    notes.post(campaign, _("%s offered as a replacement.", partner.name))
            if campaign.amount_free >= 1:
                campaign._refund_free_money(_("creators declined and no replacement fitted the money left"))

    # ------------------------------------------------------------ running itself

    @api.model
    def _cron_self_serve(self):
        """Move self-serve campaigns along by date, without staff."""
        today = fields.Date.context_today(self)
        Campaign = self.sudo()
        for campaign in Campaign.search([("is_self_serve", "=", True), ("is_own", "=", False), ("state", "=", "approved")]):
            if campaign.start_date and campaign.start_date <= today:
                # The date the brand paid for wins: offers still open are closed and their money goes back.
                campaign.booking_ids.filtered(lambda b: b.state in OPEN_OFFER).action_kol_decline(
                    _("The campaign started before an answer came."))
                accepted = campaign.booking_ids.filtered(lambda b: b.state in ACCEPTED)
                if accepted:
                    campaign.action_start()
                    campaign._notify_brand("mail_template_brand_live")
                else:
                    campaign._refund_free_money(_("no creator accepted"))
                    campaign.write({"state": "done"})
        for campaign in Campaign.search([("is_self_serve", "=", True), ("state", "=", "running"),
                                         ("end_date", "<", today)]):
            campaign.action_end()
        for campaign in Campaign.search([("is_self_serve", "=", True), ("state", "=", "insights")]):
            bookings = campaign.booking_ids.filtered(lambda b: b.state in ACCEPTED)
            waiting = bookings.filtered(lambda b: b.state == "insights_due" and (not campaign.is_own or b.partner_id.user_ids))
            late = all(b.insights_due_date and b.insights_due_date + timedelta(days=3) < today for b in waiting)
            if not waiting or late:
                campaign.action_mark_reported()
                campaign._notify_brand("mail_template_brand_report")
        return True

    def _notify_brand(self, template_xmlid):
        template = self.env.ref(f"ittify_kol.{template_xmlid}", raise_if_not_found=False)
        for campaign in self.filtered(lambda c: c.client_id.email):
            if template:
                template.sudo().send_mail(campaign.id, force_send=False)

    def _brand_letter(self, booking):
        """Creators stay anonymous to the brand until they accept: Creator A, B, C..."""
        self.ensure_one()
        order = self.booking_ids.sorted("id")
        index = list(order.ids).index(booking.id) if booking.id in order.ids else 0
        letters = string.ascii_uppercase
        return letters[index % 26] + (str(index // 26 + 1) if index >= 26 else "")


class KolBookingOffer(models.Model):
    _inherit = "kol.booking"

    state = fields.Selection(selection_add=[
        ("offered", "Offer sent to KOL"), ("declined", "KOL declined"),
    ], ondelete={"offered": "set default", "declined": "set default"})
    offer_deadline = fields.Datetime("Answer by", readonly=True, copy=False)
    decline_reason = fields.Char(readonly=True, copy=False)

    def _send_offer(self):
        hours = int(config.get(self.env, "offer_hours") or 48)
        template = self.env.ref("ittify_kol.mail_template_kol_offer", raise_if_not_found=False)
        for booking in self.sudo():
            partner = booking.partner_id
            if not partner.kol_sample and not partner.with_context(active_test=False).user_ids:
                try:
                    partner.with_user(self.env.ref("base.user_root")).action_kol_invite_link()
                except UserError as exc:
                    _logger.warning("No portal login for %s: %s", partner.name, exc)
            deadline = fields.Datetime.now() + timedelta(hours=hours)
            if booking.campaign_id.is_own:  # nobody else is waiting for this one
                deadline = max(deadline, fields.Datetime.to_datetime(booking.campaign_id.end_date) + timedelta(hours=16))
            booking.write({"state": "offered", "offer_deadline": deadline})
            if template and partner.email:
                template.send_mail(booking.id, force_send=False)
            notes.post(booking, _("Offer sent; answer due within %s hours.", hours))

    def action_kol_accept(self):
        for booking in self.sudo():
            if booking.state != "offered":
                raise UserError(_("This offer is no longer open."))
            booking.write({"agreed_fee": booking.proposed_rate, "fee_locked": True, "state": "approved"})
            notes.post(booking, _("%s accepted the offer.", booking.partner_id.name))
            campaign = booking.campaign_id
            if not campaign.is_own and not campaign.booking_ids.filtered(lambda b: b.state in OPEN_OFFER):
                campaign._notify_brand("mail_template_brand_confirmed")
        return True

    def action_kol_decline(self, reason=""):
        for booking in self.sudo():
            if booking.state != "offered":
                raise UserError(_("This offer is no longer open."))
            booking.write({"state": "declined", "decline_reason": (reason or "")[:200]})
            notes.post(booking, _("%(name)s declined the offer. %(reason)s", name=booking.partner_id.name,
                                  reason=reason or ""))
            booking.campaign_id._fill_or_refund()
        return True

    @api.model
    def _cron_expire_offers(self):
        expired = self.sudo().search([("state", "=", "offered"), ("offer_deadline", "<", fields.Datetime.now())])
        for booking in expired:
            booking.action_kol_decline(_("No answer before the deadline."))
        return True
