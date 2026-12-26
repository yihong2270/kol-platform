import logging
import re
import secrets

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, makes, notes
from .reference import PLATFORMS

_logger = logging.getLogger(__name__)

# Starting weights from the design: niche 30, audience 25, views for price 25, record 10, no competitor 10.
WEIGHTS = {"niche": 30, "audience": 25, "value": 25, "record": 10, "clean": 10}


class KolCampaign(models.Model):
    _name = "kol.campaign"
    _description = "Client campaign"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_date desc, id desc"

    code = fields.Char("Reference", readonly=True, copy=False, default="New", index=True)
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
    start_date = fields.Date("Start date", tracking=True)
    end_date = fields.Date("End date", tracking=True)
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
    ], default="draft", tracking=True, index=True, group_expand="_expand_states")
    booking_ids = fields.One2many("kol.booking", "campaign_id", string="KOLs")
    post_ids = fields.One2many("kol.post", "campaign_id", string="Posts")
    booking_count = fields.Integer("Number of KOLs", compute="_compute_totals", store=True)
    total_client = fields.Monetary("Client total", compute="_compute_totals", store=True,
                                   help="Sum of client prices for KOLs still in the campaign.")
    total_fees = fields.Monetary("KOL fees", compute="_compute_totals", store=True)
    margin = fields.Monetary(compute="_compute_totals", store=True)
    margin_percent = fields.Float("Margin %", compute="_compute_totals", store=True, aggregator="avg", digits=(5, 1))
    budget_left = fields.Monetary("Budget left", compute="_compute_totals", store=True)
    total_views = fields.Integer("Views", compute="_compute_totals", store=True)
    total_engagements = fields.Integer("Engagements", compute="_compute_totals", store=True)
    cost_per_view = fields.Float("Client cost per view", compute="_compute_totals", store=True, digits=(12, 4),
                                 aggregator="avg")
    insights_progress = fields.Float("Insights in", compute="_compute_progress",
                                     help="Share of KOLs whose insight screenshots are approved.")
    review_count = fields.Integer(compute="_compute_progress")
    overdue_count = fields.Integer(compute="_compute_progress")
    report_token = fields.Char(copy=False, readonly=True, groups="ittify_kol.group_kol_staff")
    report_url = fields.Char("Client report link", compute="_compute_report_url",
                             help="A live report page for the client. Anyone with the link can view it; no login.")
    shortlist_token = fields.Char(copy=False, readonly=True, groups="ittify_kol.group_kol_staff")
    shortlist_url = fields.Char("Client shortlist link", compute="_compute_report_url",
                                help="A view-only page of the proposed KOLs and client prices. No login for the client.")
    report_note = fields.Text("Summary for the client", help="Shown at the top of the client report. Two or three sentences.")
    report_show_cost = fields.Boolean("Show campaign cost in the report", default=True,
                                      help="Shows the client total and cost per view. KOL fees and margins are never shown.")
    posts_missing = fields.Integer(compute="_compute_progress")

    tax_percent = fields.Float("Service tax, %", readonly=True, copy=False, default=lambda self: config.get_float(self.env, "service_tax"),
                               help="Inside the prices the client sees. What it was on the day the client paid.")

    def _without_tax(self, amount):
        """What is left of a client's price once the service tax inside it is paid."""
        return amount / (1 + (self.tax_percent or 0.0) / 100.0)

    def _tax_words(self):
        rate = config.get_float(self.env, "service_tax")
        return f" Includes {rate:g}% service tax." if rate else ""

    def _all(self, name):
        """The campaign's creators or posts, archived ones too: a practice campaign keeps everything archived."""
        return self.with_context(active_test=False)[name]

    def _counted(self):
        """The bookings that make up this campaign's money. Left out: whoever is gone, a stage that was added and isn't paid yet, and the
        company's own creators on a campaign it bought, because it pays those itself."""
        self.ensure_one()
        open_plan = self.state in ("draft", "proposed") or not self.is_self_serve
        return self._all("booking_ids").filtered(lambda b: b.state not in ("cancelled", "declined") and (open_plan or self.is_own or b.state != "shortlisted") and (self.is_own or not b.is_own))

    @api.depends("budget", "state", "tax_percent", "booking_ids.state", "booking_ids.agreed_fee", "booking_ids.proposed_rate", "booking_ids.is_own",
                 "booking_ids.fee_locked", "booking_ids.client_price", "post_ids.views", "post_ids.engagements")
    def _compute_totals(self):
        for campaign in self:
            bookings = campaign._counted()
            campaign.booking_count = len(campaign._all("booking_ids").filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id)
            campaign.total_client = sum(bookings.mapped("client_price"))
            campaign.total_fees = sum(b.agreed_fee if b.fee_locked else b.proposed_rate for b in bookings)
            ours = campaign._without_tax(campaign.total_client)
            campaign.margin = ours - campaign.total_fees
            campaign.margin_percent = 100.0 * campaign.margin / ours if ours else 0.0
            campaign.budget_left = (campaign.budget - campaign.total_client) if campaign.budget else 0.0
            posts = campaign._all("post_ids").filtered(lambda p: p.booking_id.state not in ("cancelled", "declined"))
            campaign.total_views = sum(posts.mapped("views"))
            campaign.total_engagements = sum(posts.mapped("engagements"))
            bought = sum(posts.filtered(lambda p: p.booking_id in bookings).mapped("views"))
            campaign.cost_per_view = campaign.total_client / bought if bought else 0.0

    @api.depends("booking_ids.state", "booking_ids.insights_due_date", "booking_ids.submission_ids.state")
    def _compute_progress(self):
        done_states = ("insights_ok", "billed", "paid")
        for campaign in self:
            bookings = campaign._all("booking_ids").filtered(lambda b: b.state not in ("cancelled", "declined", "shortlisted", "proposed", "offered") and not b.is_sales)
            done = bookings.filtered(lambda b: b.state in done_states)
            campaign.insights_progress = 100.0 * len(done) / len(bookings) if bookings else 0.0
            campaign.review_count = self.env["kol.submission"].search_count(
                [("booking_id.campaign_id", "=", campaign.id), ("state", "=", "review")])
            campaign.overdue_count = len(bookings.filtered("insights_overdue"))
            campaign.posts_missing = sum(
                b._missing() for b in bookings if b.state in ("approved", "posted") and campaign.state == "running" and (not b.stage_id or b.stage_id._begun()))

    def _expand_states(self, states, domain):
        return [key for key, _label in self._fields["state"].selection]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code", "New") == "New":
                vals["code"] = self.env["ir.sequence"].next_by_code("kol.campaign") or "New"
        return super().create(vals_list)

    @api.depends("code", "name")
    def _compute_display_name(self):
        for campaign in self:
            campaign.display_name = f"{campaign.code} {campaign.name}" if campaign.code not in (False, "New") else campaign.name

    # ------------------------------------------------------------ smart buttons

    def _open(self, model, name, domain, views="list,form", context=None):
        return {"type": "ir.actions.act_window", "name": name, "res_model": model, "view_mode": views,
                "domain": domain, "context": context or {}}

    def action_view_bookings(self):
        self.ensure_one()
        return self._open("kol.booking", _("KOLs"), [("campaign_id", "=", self.id)], "list,kanban,form",
                          {"default_campaign_id": self.id})

    def action_view_posts(self):
        self.ensure_one()
        return self._open("kol.post", _("Posts"), [("campaign_id", "=", self.id)])

    def action_view_review(self):
        self.ensure_one()
        return self._open("kol.submission", _("Screenshots to review"),
                          [("booking_id.campaign_id", "=", self.id), ("state", "=", "review")])

    def action_view_bills(self):
        self.ensure_one()
        return self._open("account.move", _("KOL bills"), [("id", "in", self.booking_ids.bill_id.ids)])

    # ------------------------------------------------------------ stages

    def _require_state(self, *states):
        labels = dict(self._fields["state"]._description_selection(self.env))
        for campaign in self:
            if campaign.state not in states:
                raise UserError(_("%(name)s is at stage \"%(stage)s\", so this step doesn't apply.",
                                  name=campaign.display_name, stage=labels.get(campaign.state)))

    def action_propose(self):
        self._require_state("draft")
        if self.filtered(lambda c: not c.booking_ids):
            raise UserError(_("Add at least one KOL to the campaign sheet first."))
        self.write({"state": "proposed"})
        self.booking_ids.filtered(lambda b: b.state == "shortlisted").write({"state": "proposed"})

    def action_client_approved(self):
        self._require_state("proposed")
        for campaign in self:
            approved = campaign.booking_ids.filtered(lambda b: b.state == "approved")
            if not approved:
                raise UserError(_("Mark the KOLs the client approved first (Approve on each row)."))
            # KOLs the client did not approve are dropped from the campaign.
            campaign.booking_ids.filtered(lambda b: b.state in ("shortlisted", "proposed")).write({"state": "cancelled"})
            campaign.state = "approved"

    def action_start(self):
        self._require_state("approved")
        for campaign in self.filtered(lambda c: not c.start_date):
            campaign.start_date = fields.Date.context_today(campaign)
        self.write({"state": "running"})

    def action_end(self):
        """Campaign over: insight screenshots are now due within 7 days."""
        self._require_state("running")
        for campaign in self:
            if not campaign.end_date:
                campaign.end_date = fields.Date.context_today(campaign)
            campaign.state = "insights"
            due = campaign.booking_ids.filtered(lambda b: b.state in ("approved", "posted"))
            due.write({"state": "insights_due"})
            due._send_insight_request()

    def action_mark_reported(self):
        self._require_state("insights")
        self._ensure_report_token()
        self.write({"state": "reporting"})

    def action_close(self):
        self.write({"state": "done"})

    def action_download_proposal(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": f"/instakol/campaign/{self.id}/proposal.xlsx", "target": "self"}

    @api.depends("report_token", "shortlist_token")
    def _compute_report_url(self):
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        for campaign in self:
            campaign.report_url = f"{base}/report/{campaign.report_token}" if campaign.report_token else False
            campaign.shortlist_url = f"{base}/shortlist/{campaign.shortlist_token}" if campaign.shortlist_token else False

    def _ensure_report_token(self):
        for campaign in self.filtered(lambda c: not c.report_token):
            campaign.report_token = secrets.token_urlsafe(24)

    def action_open_report(self):
        self.ensure_one()
        self._ensure_report_token()
        return {"type": "ir.actions.act_url", "url": f"/report/{self.report_token}", "target": "new"}

    def action_open_shortlist(self):
        """The client's view-only shortlist page. The link is made the first time this is pressed."""
        self.ensure_one()
        if not self.shortlist_token:
            self.shortlist_token = secrets.token_urlsafe(24)
        return {"type": "ir.actions.act_url", "url": f"/shortlist/{self.shortlist_token}", "target": "new"}

    def action_reset_shortlist_link(self):
        for campaign in self:
            campaign.shortlist_token = secrets.token_urlsafe(24)
            notes.post(campaign, _("Client shortlist link reset by %s.", self.env.user.name))

    def action_reset_report_link(self):
        """Old link stops working at once; a new one is made."""
        for campaign in self:
            campaign.report_token = secrets.token_urlsafe(24)
            notes.post(campaign, _("Client report link reset by %s.", self.env.user.name))

    def action_remind_all(self):
        self.ensure_one()
        return self.booking_ids.filtered(lambda b: b.state in ("approved", "posted", "insights_due")).action_remind()

    # ------------------------------------------------------------ matching

    def _candidate_domain(self):
        domain = [("is_kol", "=", True)]
        if self.platform_ids:
            domain.append(("kol_account_ids.platform", "in", self.platform_ids.mapped("code")))
        if self.language_ids:
            domain.append(("kol_language_ids", "in", self.language_ids.ids))
        return domain

    def _filter_candidates(self):
        partners = self.env["res.partner"].search(self._candidate_domain())
        if self.budget:
            partners = partners.filtered(lambda p: self._usual_rate(p) <= self.budget)
        return partners

    @staticmethod
    def _rates(partner):
        """{platform: their cheapest price for one post}. A Story, a LIVE, a photo post or a Short is seen by fewer people than what an account is known for,
        so its price only counts for someone who has no other. The same for one that was typed for a case of its own. Read from the creator's list, so thousands load together."""
        best = {}
        for rate in partner.kol_rate_ids:
            if rate.price > 0:
                order = (rate.apart, rate.light, rate.odd, rate.price)
                if rate.platform not in best or order < best[rate.platform][0]:
                    best[rate.platform] = (order, rate)
        return {platform: rate for platform, (_order, rate) in best.items()}

    def _prices(self, partner):
        return {platform: rate.price for platform, rate in self._rates(partner).items()}

    def _main_account(self, partner):
        """The account this campaign would use: on the brief's platforms, the one whose price buys the most views, or else the biggest."""
        accounts = partner.kol_account_ids
        if self.platform_ids:
            wanted = set(self.platform_ids.mapped("code"))
            accounts = accounts.filtered(lambda a: a.platform in wanted) or accounts
        prices = self._prices(partner)
        priced = [a for a in accounts if a.platform in prices]
        if priced:
            return max(priced, key=lambda a: ((a.median_views or 0) / prices[a.platform], a.followers))
        return accounts.sorted("followers", reverse=True)[:1]

    def _usual_rate(self, partner):
        """The creator's usual price on the account we'd book; if none is recorded there, their lowest price anywhere."""
        prices = self._prices(partner)
        return prices.get(self._main_account(partner).platform) or min(prices.values(), default=0.0)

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
        score += WEIGHTS["record"] * max(0.0, int(partner.kol_reliability or 3) / 5.0 - 0.3 * partner.kol_missed)  # each no-show costs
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
            # No rates or internal ratings here: the AI's reason is shown to the client.
            "recent_captions": (account.recent_captions or "")[:600],
        }


class KolRate(models.Model):
    _name = "kol.rate"
    _description = "KOL usual rate"
    _order = "partner_id, platform, id"

    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade", domain=[("is_kol", "=", True)])
    platform = fields.Selection(PLATFORMS, required=True)
    content_format = fields.Char("Format", help="For example Reel, Story, TikTok video, XHS note.")
    price = fields.Monetary(required=True)
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    usage_rights = fields.Char()
    valid_until = fields.Date()
    light = fields.Boolean(compute="_compute_light", store=True, help="A Story, a photo post, a Short: less than what this account usually gets its views from.")
    apart = fields.Boolean(compute="_compute_light", store=True, help="A Story, a LIVE, a video the brand posts itself: nothing that stays up. Never planned as if it were a post.")
    odd = fields.Boolean(compute="_compute_light", store=True, help="Named for a case of its own: 2 Stories, Reel with a Story, a price for friends. Brands don't see it, and a plan takes it only when there's no other.")

    @api.depends("platform", "content_format")
    def _compute_light(self):
        for rate in self:
            rate.light, rate.apart, rate.odd = makes.light(rate.platform, rate.content_format), makes.apart(rate.platform, rate.content_format), not makes.plain(rate.platform, rate.content_format)

    @api.model
    def _one(self, platform, kind):
        """What a creator makes for one fee, in that platform's own words: TikTok has no Reels, XiaoHongShu has notes."""
        said = re.sub(r"^1x? ", "", " ".join((kind or "").split()))
        low, what = said.lower(), makes.kind(platform, said)
        if low in ("", "post"):
            return "1 post"
        if not makes.plain(platform, said):  # more in it than one thing: only what is made, a brand reads this
            said = makes.told(said) or "post"
            return said if said[:1].isdigit() else f"1 {said}"
        if what in ("story", "live", "clip", "photo"):
            return {"story": "1 Story", "live": "1 LIVE", "clip": "1 video for the brand", "photo": "1 photo post"}[what]
        if low in ("note", "xhs note", "video note"):
            return "1 note"
        if low in ("reel", "reels", "video", "short", "shorts", "short video", "tiktok", "tiktok video", "instagram reel", "ig reel", "youtube video", "youtube short"):
            if platform == "xhs":
                return "1 note"
            if platform in ("instagram", "facebook"):
                return "1 Reel" if low != "video" else "1 video"
            return "1 Short" if platform == "youtube" and "short" in low else "1 video"
        return f"1 {said}"
