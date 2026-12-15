import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai
from .reference import PLATFORMS

_logger = logging.getLogger(__name__)

# Starting weights from the design: niche 30, audience 25, views for price 25, record 10, no competitor 10.
WEIGHTS = {"niche": 30, "audience": 25, "value": 25, "record": 10, "clean": 10}


class KolCampaign(models.Model):
    _name = "kol.campaign"
    _description = "Client campaign"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_date desc, id desc"

    name = fields.Char(required=True, tracking=True)
    client_id = fields.Many2one("res.partner", string="Client", required=True, tracking=True)
    user_id = fields.Many2one("res.users", string="Campaign owner", default=lambda self: self.env.user)
    brief = fields.Text()
    budget = fields.Monetary()
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    platform_ids = fields.Many2many("kol.platform", string="Platforms")
    language_ids = fields.Many2many("kol.language", string="Languages")
    niche_ids = fields.Many2many("kol.niche", string="Niches")
    target_location = fields.Char("Audience location")
    avoid_brands = fields.Char("Competitor brands to avoid", help="Comma-separated.")
    target_views = fields.Integer("Target views")
    start_date = fields.Date(tracking=True)
    end_date = fields.Date(tracking=True)
    payment_term_days = fields.Selection([("30", "30 days"), ("60", "60 days")], default="30", required=True,
                                         string="Pay KOLs within")
    state = fields.Selection([
        ("draft", "Brief"),
        ("proposed", "Proposed to client"),
        ("approved", "Client approved"),
        ("running", "Running"),
        ("insights", "Collecting insights"),
        ("reporting", "Reported"),
        ("done", "Paid and closed"),
    ], default="draft", tracking=True, index=True)
    booking_ids = fields.One2many("kol.booking", "campaign_id", string="KOLs")
    booking_count = fields.Integer(compute="_compute_totals")
    total_fees = fields.Monetary(compute="_compute_totals")
    total_views = fields.Integer(compute="_compute_totals")
    report_url = fields.Char("Client report link", help="Metabase public link or PDF link for this campaign.")
    shortlist_token = fields.Char(copy=False, readonly=True)

    @api.depends("booking_ids.agreed_fee", "booking_ids.proposed_rate", "booking_ids.post_ids.views")
    def _compute_totals(self):
        for campaign in self:
            bookings = campaign.booking_ids.filtered(lambda b: b.state != "cancelled")
            campaign.booking_count = len(bookings)
            campaign.total_fees = sum(b.agreed_fee or b.proposed_rate for b in bookings)
            campaign.total_views = sum(bookings.post_ids.mapped("views"))

    # ------------------------------------------------------------ stages

    def action_propose(self):
        self.write({"state": "proposed"})
        self.booking_ids.filtered(lambda b: b.state == "shortlisted").write({"state": "proposed"})

    def action_client_approved(self):
        for campaign in self:
            approved = campaign.booking_ids.filtered(lambda b: b.state == "approved")
            if not approved:
                raise UserError(_("Mark the KOLs the client approved first (Approve on each row)."))
            # KOLs the client did not approve are dropped from the campaign.
            campaign.booking_ids.filtered(lambda b: b.state in ("shortlisted", "proposed")).write({"state": "cancelled"})
            campaign.state = "approved"

    def action_start(self):
        self.write({"state": "running"})

    def action_end(self):
        """Campaign over: insight screenshots are now due within 7 days."""
        for campaign in self:
            if not campaign.end_date:
                campaign.end_date = fields.Date.today()
            campaign.state = "insights"
            campaign.booking_ids.filtered(lambda b: b.state in ("approved", "posted")).write({"state": "insights_due"})
            campaign.booking_ids._send_insight_request()

    def action_mark_reported(self):
        self.write({"state": "reporting"})

    def action_close(self):
        self.write({"state": "done"})

    def action_open_report(self):
        self.ensure_one()
        if not self.report_url:
            raise UserError(_("Add the Metabase report link first."))
        return {"type": "ir.actions.act_url", "url": self.report_url, "target": "new"}

    # ------------------------------------------------------------ matching

    def action_match_roster(self):
        """Filter the roster on firm requirements, score with fixed weights, then AI explains the top 50."""
        self.ensure_one()
        candidates = self._filter_candidates()
        scored = sorted(((self._score(p), p) for p in candidates), key=lambda x: x[0], reverse=True)[:50]
        if not scored:
            raise UserError(_("No KOL on the roster meets the platform and language requirements."))
        explanations = {}
        try:
            explanations = ai.explain_matches(self.env, self._brief_text(), [
                self._candidate_profile(partner, score) for score, partner in scored])
        except ai.AIError as exc:
            self.message_post(body=_("AI explanations unavailable: %s. Rule-based scores were used.", exc))
        existing = self.booking_ids.partner_id
        Booking = self.env["kol.booking"]
        for score, partner in scored:
            if partner in existing:
                continue
            note = explanations.get(partner.id, {})
            final = round(0.6 * score + 0.4 * note["fit"], 1) if isinstance(note.get("fit"), (int, float)) else score
            Booking.create({
                "campaign_id": self.id,
                "partner_id": partner.id,
                "account_id": self._main_account(partner).id,
                "match_score": final,
                "match_reason": note.get("reason") or "",
                "match_concerns": note.get("concerns") or "",
                "proposed_rate": self._usual_rate(partner),
                "state": "shortlisted",
            })
        return {
            "type": "ir.actions.act_window",
            "name": _("Shortlist"),
            "res_model": "kol.booking",
            "view_mode": "list,form",
            "domain": [("campaign_id", "=", self.id)],
            "context": {"search_default_group_state": 1},
        }

    def _filter_candidates(self):
        domain = [("is_kol", "=", True), ("active", "=", True)]
        if self.platform_ids:
            domain.append(("kol_account_ids.platform", "in", self.platform_ids.mapped("code")))
        if self.language_ids:
            domain.append(("kol_language_ids", "in", self.language_ids.ids))
        partners = self.env["res.partner"].search(domain)
        if self.budget:
            partners = partners.filtered(lambda p: not self._usual_rate(p) or self._usual_rate(p) <= self.budget)
        return partners

    def _main_account(self, partner):
        accounts = partner.kol_account_ids
        if self.platform_ids:
            accounts = accounts.filtered(lambda a: a.platform in self.platform_ids.mapped("code")) or accounts
        return accounts.sorted("followers", reverse=True)[:1]

    def _usual_rate(self, partner):
        account = self._main_account(partner)
        rate = self.env["kol.rate"].search([("partner_id", "=", partner.id), ("platform", "=", account.platform)],
                                           order="price asc", limit=1)
        return rate.price if rate else 0.0

    def _score(self, partner):
        score = 0.0
        if self.niche_ids:
            overlap = len(partner.kol_niche_ids & self.niche_ids)
            score += WEIGHTS["niche"] * min(1.0, overlap / max(1, len(self.niche_ids)))
        else:
            score += WEIGHTS["niche"] / 2
        if self.target_location and partner.kol_location:
            score += WEIGHTS["audience"] if self.target_location.lower() in partner.kol_location.lower() else 0
        else:
            score += WEIGHTS["audience"] / 2  # unknown, not zero
        account = self._main_account(partner)
        rate = self._usual_rate(partner)
        if account.median_views and rate:
            views_per_ringgit = account.median_views / rate
            score += WEIGHTS["value"] * min(1.0, views_per_ringgit / 50.0)
        elif account.median_views:
            score += WEIGHTS["value"] / 2
        score += WEIGHTS["record"] * (int(partner.kol_reliability or 3) / 5.0)
        if self.avoid_brands:
            brands = [b.strip().lower() for b in self.avoid_brands.split(",") if b.strip()]
            captions = " ".join((a.recent_captions or "").lower() for a in partner.kol_account_ids)
            score += 0 if any(b in captions for b in brands) else WEIGHTS["clean"]
        else:
            score += WEIGHTS["clean"]
        return round(score, 1)

    def _brief_text(self):
        parts = [self.brief or "", f"Platforms: {', '.join(self.platform_ids.mapped('name'))}",
                 f"Languages: {', '.join(self.language_ids.mapped('name'))}",
                 f"Niches: {', '.join(self.niche_ids.mapped('name'))}",
                 f"Audience location: {self.target_location or 'not given'}",
                 f"Avoid: {self.avoid_brands or 'none'}"]
        return "\n".join(parts)

    def _candidate_profile(self, partner, score):
        account = self._main_account(partner)
        return {
            "id": partner.id,
            "rule_score": score,
            "niches": partner.kol_niche_ids.mapped("name"),
            "languages": partner.kol_language_ids.mapped("name"),
            "location": partner.kol_location,
            "platform": account.platform,
            "followers": account.followers,
            "median_views": account.median_views,
            "engagement_rate": account.engagement_rate,
            "usual_rate": self._usual_rate(partner),
            "reliability": partner.kol_reliability,
            "recent_captions": (account.recent_captions or "")[:600],
        }


class KolRate(models.Model):
    _name = "kol.rate"
    _description = "KOL usual rate"
    _order = "partner_id, platform"

    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade", domain=[("is_kol", "=", True)])
    platform = fields.Selection(PLATFORMS, required=True)
    content_format = fields.Char("Format", help="For example Reel, Story, TikTok video, XHS note.")
    price = fields.Monetary(required=True)
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    usage_rights = fields.Char()
    valid_until = fields.Date()
