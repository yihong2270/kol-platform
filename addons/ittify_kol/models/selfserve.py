"""The self-serve brand channel.

A brand signs up, describes its product, budget and dates, and gets an AI-built plan of creators from the roster.
It pays the plan online (models/money.py). Each creator then gets an offer in the KOL portal and accepts or declines.
A decline is replaced by the next best creator who fits the money left; if none fits, that money is refunded.
From then on the campaign runs itself: it starts and ends on its dates, collects insights and sends the report.
"""
import logging
import string
import time
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, notes

_logger = logging.getLogger(__name__)

OBJECTIVES = [("awareness", "Get seen by as many people as possible"),
              ("engagement", "Get people talking and saving"),
              ("traffic", "Send people to my shop or website")]
OPEN_OFFER = ("offered",)
COMMITTED = ("shortlisted", "proposed", "offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")
ACCEPTED = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
PLAN_MINUTES = 3  # how long the page waits for Claude before it builds the plan without
_ESTIMATE = {}  # (database, what) -> (time, answer); the public estimate reads this, not the roster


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
    planning = fields.Datetime(copy=False, help="Set while a job builds the plan; the brand's page waits for it.")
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

    def _candidate_domain(self):
        """A brand can only book people on the roster who have a price, and an email for the offer."""
        domain = super()._candidate_domain()
        if self.is_self_serve and not self.is_practice:
            domain += [("kol_stage", "!=", "prospect"), ("email", "!=", False), ("kol_rate_ids.price", ">", 0)]
        return domain

    def _terms(self, partner):
        """(account, price, what they make) this campaign would book the creator on. The price is 0 when they have none on that platform."""
        account = self._main_account(partner)
        rates = [r for r in partner.kol_rate_ids if r.price > 0 and r.platform == account.platform]
        rate = min(rates, key=lambda r: r.price) if rates else None
        return account, rate.price if rate else 0.0, (rate.content_format if rate else "") or ""

    def _read_brief_with_ai(self):
        """Let the AI pick niches, languages and audience from the brand's description. Optional: skipped without a key."""
        self.ensure_one()
        if not config.get(self.env, "anthropic_api_key") or self.env.context.get("kol_no_ai"):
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
        values = {"plan_summary": str(result.get("summary") or "")[:600]}
        if niches and not self.niche_ids:
            values["niche_ids"] = [(6, 0, niches.ids)]
        if languages and not self.language_ids:
            values["language_ids"] = [(6, 0, languages.ids)]
        if result.get("location") and not self.target_location:
            values["target_location"] = str(result["location"])[:80]
        self.write(values)
        return True

    def _plan_value(self, partner, score):
        """How good a buy this creator is for the brand's objective: fit times expected result per ringgit."""
        account, fee, _kind = self._terms(partner)
        if not fee:
            return 0.0, 0.0
        price = self.env["kol.booking"]._with_markup(fee)
        if self.objective == "engagement":
            result = (account.median_views or 0) * max(account.engagement_rate or 0.0, 0.5) / 100.0
        else:
            result = account.median_views or 0
        if account.verified_by:  # proved accounts come first when the numbers are close
            result *= 1.1
        return (score / 100.0) * (result or 1.0) / price, price

    def _options(self, taken):
        """[(value, price, creator)] still bookable for this brief, best buy first."""
        cache = self.match_cache or {}
        found = []
        for partner in self.env["res.partner"].browse([int(k) for k in cache]).exists() - taken:
            if not partner.email or partner.kol_stage == "prospect" or not (partner.active or self.is_practice):
                continue
            value, price = self._plan_value(partner, cache[str(partner.id)].get("score") or 0)
            if value > 0:
                found.append((value, price, partner))
        return sorted(found, key=lambda o: -o[0])

    def _book(self, partner):
        """Put a creator on this campaign at their price. Nothing is offered yet."""
        account, fee, kind = self._terms(partner)
        hit = (self.match_cache or {}).get(str(partner.id)) or {}
        Booking = self.env["kol.booking"].sudo()
        return Booking.create({
            "campaign_id": self.id, "partner_id": partner.id, "account_id": account.id, "proposed_rate": fee, "client_price": Booking._with_markup(fee),
            "deliverables": f"1 {kind}" if kind else "1 post", "match_score": hit.get("score") or 0, "match_reason": hit.get("reason") or "",
            "match_concerns": hit.get("concerns") or "", "state": "shortlisted"})

    def _build_plan(self, keep=None):
        """Fill the budget with the best-value creators, keeping any already on the plan. Nothing is offered yet."""
        self.ensure_one()
        self._require_state("draft")
        if not self.budget:
            raise UserError(_("Set a budget first."))
        keep = keep if keep is not None else self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        (self.booking_ids.filtered(lambda b: b.state == "shortlisted") - keep).unlink()
        self._rank_roster(explain=False)
        options = self._options(keep.partner_id)
        if self._explain([partner.id for _value, _price, partner in options[:50]]):
            options = self._options(keep.partner_id)
        spent, limit, added = sum(keep.mapped("client_price")), config.get_int(self.env, "max_creators", 12), 0
        for _value, price, partner in options:
            if len(keep) + added >= limit:
                break
            if spent + price <= self.budget:
                self._book(partner)
                spent += price
                added += 1
        return added

    def action_brand_plan(self):
        """Read the brief, then build a plan that fits the budget. Claude needs half a minute, so then a job does it and the page waits."""
        for campaign in self:
            if config.get(self.env, "anthropic_api_key") and not self.env.context.get("kol_no_ai"):
                campaign.planning = fields.Datetime.now()
                campaign.with_delay(priority=1, max_retries=2, description=f"Plan for {campaign.display_name}")._plan_now()
            else:
                campaign._plan_now()
        return True

    def _plan_now(self):
        if not self.exists():  # deleted while the job was waiting
            return
        self.ensure_one()
        if self.state != "draft" or (self.payment_state == "pending" and self.booking_ids):
            return
        self._read_brief_with_ai()
        self._build_plan(keep=self.booking_ids.browse())
        self.planning = False

    def _reasons_soon(self):
        """After a quick change to the plan, Claude writes why the new creators fit, in the background."""
        self.ensure_one()
        if config.get(self.env, "anthropic_api_key") and self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.match_reason):
            self.with_delay(priority=4, identity_key=identity_exact, description=f"Reasons for {self.display_name}")._write_reasons()

    def _write_reasons(self):
        self.ensure_one()
        new = self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.match_reason)
        if self._explain(new.partner_id.ids):
            cache = self.match_cache or {}
            for booking in new:
                hit = cache.get(str(booking.partner_id.id)) or {}
                booking.write({"match_reason": hit.get("reason") or "", "match_concerns": hit.get("concerns") or ""})

    def _plan_ready(self):
        """Whether the brand's page can show the plan. When Claude takes too long, the plan is made without it."""
        self.ensure_one()
        if self.planning and self.planning < fields.Datetime.now() - timedelta(minutes=PLAN_MINUTES):
            self.with_context(kol_no_ai=True)._plan_now()
            self.planning = False
        return not self.planning

    # ------------------------------------------------------------ public estimate

    @api.model
    def _remember(self, what, work):
        """The answer from the last ten minutes, or a fresh one."""
        key = (self.env.cr.dbname, what)
        hit = _ESTIMATE.get(key)
        if not hit or time.time() - hit[0] > 600:
            hit = _ESTIMATE[key] = (time.time(), work())
        return hit[1]

    @api.model
    def _bookable(self):
        """What each bookable creator offers, without who they are: [{platform: (price, views)}]."""
        def work():
            self.env.flush_all()
            self.env.cr.execute("""
                SELECT a.partner_id, a.platform, r.price, MAX(a.median_views)
                  FROM kol_account a
                  JOIN res_partner p ON p.id = a.partner_id AND p.active AND p.is_kol AND p.kol_stage != 'prospect' AND COALESCE(p.email, '') != ''
                  JOIN (SELECT partner_id, platform, MIN(price) AS price FROM kol_rate WHERE price > 0 GROUP BY partner_id, platform) r
                       ON r.partner_id = a.partner_id AND r.platform = a.platform
                 WHERE a.active AND a.median_views > 0
                 GROUP BY a.partner_id, a.platform, r.price""")
            people = {}
            for partner_id, platform, price, views in self.env.cr.fetchall():
                people.setdefault(partner_id, {})[platform] = (float(price), views)
            return list(people.values())
        return self._remember("bookable", work)

    @api.model
    def _ladder(self, platforms=None):
        """Everyone bookable on these platforms, best buy first: [(price, views, platform)]."""
        def work():
            Booking, rows = self.env["kol.booking"].sudo(), []
            for offers in self._bookable():
                best = max(((views / price, price, views, platform) for platform, (price, views) in offers.items() if not platforms or platform in platforms), default=None)
                if best:
                    rows.append((best[0], Booking._with_markup(best[1]), best[2], best[3]))
            return [row[1:] for row in sorted(rows, reverse=True)]
        return self._remember(("ladder", tuple(sorted(platforms or ()))), work)

    @api.model
    def _brand_estimate(self, budget, platforms=None):
        """Roughly what a budget buys. Only totals leave this method: no names, no single prices."""
        options = self._ladder(platforms)
        limit = config.get_int(self.env, "max_creators", 12)
        spent = total = 0
        mix = []
        for price, seen, platform in options:
            if len(mix) >= limit:
                break
            if spent + price <= budget:
                spent, total = spent + price, total + seen
                mix.append(platform)
        digits = max(0, len(str(int(total))) - 2)
        return {"creators": len(mix), "views": int(round(total, -digits)), "mix": sorted(mix), "open": bool(options)}

    @api.model
    def _brand_curve(self, low, high, points=44):
        """The estimate at every stop along the landing page's budget slider, so dragging needs no requests."""
        def work():
            curve, last = [], None
            for i in range(points):
                budget = low * (high / low) ** (i / (points - 1))
                data = self._brand_estimate(budget)
                if last is None or (data["creators"], data["views"]) != last:
                    curve.append({"budget": round(budget), "creators": data["creators"], "views": data["views"], "mix": data["mix"]})
                    last = (data["creators"], data["views"])
            return {"curve": curve, "open": bool(self._bookable())}
        return self._remember(("curve", low, high), work)

    # ------------------------------------------------------------ after the payment

    def _fill_or_refund(self):
        """Money that isn't placed with a creator: offer it to the next best ones who fit, then give back what's left."""
        for campaign in self.sudo():
            if campaign.payment_state not in ("paid", "partly_refunded") or campaign.is_own or campaign.money_hold or campaign.amount_free < 1:
                continue
            today = fields.Date.context_today(self)
            if campaign.state == "approved" and not campaign.cancelled_on and (not campaign.start_date or campaign.start_date > today):
                # Once posting starts it is too late to brief someone new.
                for _value, price, partner in campaign._options(campaign.booking_ids.partner_id):
                    if price <= campaign.amount_free:
                        campaign._book(partner)._send_offer()
                        notes.post(campaign, _("%s offered as a replacement.", partner.name))
            campaign._refund_free_money(_("creators couldn't take it and no replacement fitted the money left"))

    # ------------------------------------------------------------ running itself

    @api.model
    def _each(self, records, step):
        """One step for each record, on its own: one that fails is logged and the others still move."""
        for record in records:
            try:
                with self.env.cr.savepoint():
                    step(record)
            except Exception:  # noqa: BLE001 - whatever went wrong with this one, the rest go on
                self.env.invalidate_all()
                _logger.exception("InstaKOL: %s %s couldn't be moved along", record._name, record.id)
            self.env.cr.commit()

    @api.model
    def _cron_self_serve(self):
        """Move self-serve campaigns along by date, without staff."""
        today = fields.Date.context_today(self)
        mine, bought = self.sudo(), [("is_self_serve", "=", True), ("is_own", "=", False)]
        self._each(mine.search(bought + [("state", "=", "approved"), ("start_date", "<=", today)]), lambda c: c._start_on_date())
        self._each(mine.search([("is_self_serve", "=", True), ("state", "=", "running"), ("end_date", "<", today)]), lambda c: c.action_end())
        self._each(mine.search([("is_self_serve", "=", True), ("state", "=", "insights")]), lambda c: c._finish_on_date())
        return True

    def _start_on_date(self):
        """The date the brand paid for wins: offers still open are closed and their money goes back."""
        self.ensure_one()
        self.booking_ids.filtered(lambda b: b.state in OPEN_OFFER).action_kol_decline(_("The campaign started before an answer came."), "late")
        if self.booking_ids.filtered(lambda b: b.state in ACCEPTED):
            self.action_start()
            self._notify_brand("mail_template_brand_live")
        else:
            self._refund_free_money(_("no creator accepted"))
            self.state = "done"

    def _finish_on_date(self):
        """The report goes out once everyone's results are in, or three days after they were due."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        waiting = self.booking_ids.filtered(lambda b: b.state == "insights_due" and (not self.is_own or b.partner_id.user_ids))
        if not waiting or all(b.insights_due_date and b.insights_due_date + timedelta(days=3) < today for b in waiting):
            self.action_mark_reported()
            self._notify_brand("mail_template_brand_report")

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
    ended_how = fields.Selection([("no", "Said no"), ("late", "Didn't answer"), ("withdrew", "Withdrew"), ("missed", "Didn't post")],
                                 string="Why it ended", readonly=True, copy=False, index=True)

    def _send_offer(self):
        hours = config.get_int(self.env, "offer_hours", 48)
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

    def action_kol_decline(self, reason="", how="no"):
        for booking in self.sudo():
            if booking.state != "offered":
                raise UserError(_("This offer is no longer open."))
            booking._end(how, reason)
            notes.post(booking, _("%(name)s declined the offer. %(reason)s", name=booking.partner_id.name, reason=reason or ""))
        return True

    def _end(self, how, reason=""):
        """This creator won't do the job. Their share is free again: for someone else, or for the brand."""
        for booking in self.sudo():
            booking.write({"state": "declined", "ended_how": how, "decline_reason": (reason or "")[:200]})
            booking.campaign_id._fill_or_refund()

    @api.model
    def _cron_expire_offers(self):
        expired = self.sudo().search([("state", "=", "offered"), ("offer_deadline", "<", fields.Datetime.now())])
        self.env["kol.campaign"]._each(expired, lambda b: b.action_kol_decline(_("No answer before the deadline."), "late") if b.state == "offered" else None)
        return True
