import logging
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import api, fields, models

from ..services import ai, notes, platforms
from .reference import PLATFORMS

_logger = logging.getLogger(__name__)

TIER_DAYS = {"live": 1, "active": 7, "rest": 30}


class KolAccount(models.Model):
    _name = "kol.account"
    _description = "KOL social account"
    _inherit = ["mail.thread"]
    _order = "followers desc"
    _rec_name = "display_label"

    partner_id = fields.Many2one("res.partner", string="KOL", required=True, ondelete="cascade",
                                 domain=[("is_kol", "=", True)], index=True)
    platform = fields.Selection(PLATFORMS, required=True, index=True)
    handle = fields.Char(required=True, help="Username without the @, or the XHS user ID.")
    profile_url = fields.Char("Profile link")
    external_id = fields.Char("Platform ID")
    display_label = fields.Char(compute="_compute_display_label", store=True)

    followers = fields.Integer("Follower count", tracking=True)
    median_views = fields.Integer("Median views (last 15 posts)")
    engagement_rate = fields.Float("Engagement rate (%)", digits=(6, 2))
    recent_captions = fields.Text(help="Latest captions, used for AI niche tagging.")

    tier = fields.Selection([("live", "In a live campaign"), ("active", "Active roster"), ("rest", "Everyone else")],
                            default="rest", index=True)
    last_tracked = fields.Datetime(readonly=True)
    last_error = fields.Char(readonly=True)

    _sql_constraints = [
        ("handle_platform_unique", "unique(platform, handle)", "This account is already on the roster."),
    ]

    @api.depends("platform", "handle", "partner_id.name")
    def _compute_display_label(self):
        labels = dict(PLATFORMS)
        for account in self:
            account.display_label = f"{account.partner_id.name or ''} · {labels.get(account.platform, '')} @{account.handle or ''}"

    # ------------------------------------------------------------ tracking

    def _update_tiers(self):
        today = fields.Date.today()
        Booking = self.env["kol.booking"]
        live_partners = Booking.search([
            ("campaign_id.state", "in", ("running", "insights")),
            ("state", "not in", ("cancelled", "declined", "shortlisted")),
        ]).partner_id
        active_partners = Booking.search([
            ("create_date", ">=", fields.Datetime.to_string(today - timedelta(days=180))),
        ]).partner_id | self.env["kol.brand.creator"].sudo().search([]).partner_id  # companies' own lists are kept fresh too
        accounts = self.search([])
        accounts.filtered(lambda a: a.partner_id in live_partners and a.tier != "live").write({"tier": "live"})
        accounts.filtered(lambda a: a.partner_id not in live_partners and a.partner_id in active_partners
                          and a.tier != "active").write({"tier": "active"})
        accounts.filtered(lambda a: a.partner_id not in live_partners | active_partners
                          and a.tier != "rest").write({"tier": "rest"})

    def _due_for_tracking(self, limit):
        now = fields.Datetime.now()
        due = self.browse()
        for tier, days in TIER_DAYS.items():
            cutoff = now - timedelta(days=days) + timedelta(hours=1)
            due |= self.search([
                ("tier", "=", tier),
                ("platform", "!=", "facebook"),
                "|", ("last_tracked", "=", False), ("last_tracked", "<", cutoff),
            ], order="last_tracked asc nulls first", limit=limit - len(due))
            if len(due) >= limit:
                break
        return due

    def action_track_now(self):
        for account in self:
            account._track()

    def _track(self):
        self.ensure_one()
        self = self.sudo()  # whoever asked for it, reading numbers writes history that only the system keeps
        try:
            data = self._read_numbers()
        except platforms.PlatformError as exc:
            self.write({"last_error": str(exc)[:250], "last_tracked": fields.Datetime.now()})
            return False
        posts = data.get("posts") or []
        values = {"last_error": False, "last_tracked": fields.Datetime.now()}
        if data.get("followers") is not None:
            values["followers"] = data["followers"]
        if data.get("external_id"):
            values["external_id"] = data["external_id"]
        if posts:
            values["median_views"] = platforms.median_views(posts)
            values["engagement_rate"] = platforms.engagement_rate(posts, data.get("followers") or self.followers)
            values["recent_captions"] = "\n".join(p.get("caption") or "" for p in posts if p.get("caption"))[:6000]
        self.write(values)
        if posts:
            self.env["kol.content"]._store(self, posts)
        self.env["kol.metric.snapshot"].create({
            "account_id": self.id,
            "source": "public",
            "followers": data.get("followers"),
        })
        self._learn(data)
        return True

    def _read_numbers(self):
        """models/verify.py asks the creator's own sign-in first."""
        return platforms.fetch_account(self.env, self)

    def _learn(self, data):
        """Filled in by models/tracking.py."""

    @api.model
    def _cron_track_accounts(self, limit=400):
        self._update_tiers()
        # One background job per account: jobs run in parallel, retry on their own and show in Job Queue.
        for account in self._due_for_tracking(limit):
            account.with_delay(priority=30, identity_key=identity_exact,
                               description=f"Track {account.display_name}")._track()

    # ------------------------------------------------------------ AI niche tagging

    @api.model
    def _cron_tag_niches(self, limit=100):
        niches = self.env["kol.niche"].search([])
        languages = self.env["kol.language"].search([])
        partners = self.env["res.partner"].search([
            ("is_kol", "=", True), ("kol_niche_locked", "=", False),
            ("kol_account_ids.recent_captions", "!=", False),
        ], limit=limit, order="write_date asc")
        for partner in partners:
            captions = []
            for account in partner.kol_account_ids:
                captions += (account.recent_captions or "").splitlines()
            try:
                result = ai.tag_niches(self.env, partner.kol_bio, captions,
                                       niches.mapped("name"), languages.mapped("name"))
            except ai.AIError as exc:
                _logger.warning("Niche tagging failed for %s: %s", partner.name, exc)
                continue
            suggested = niches.filtered(lambda n: n.name in (result.get("niches") or []))
            if result.get("confidence") != "high":
                # Not sure enough to tag by itself: park the suggestion for staff to confirm.
                partner.write({
                    "kol_niche_pending": True, "kol_niche_suggested_ids": [(6, 0, suggested.ids)],
                    "kol_niche_evidence": (result.get("evidence") or "")[:250],
                })
                self.env.cr.commit()
                continue
            partner.write({
                "kol_niche_ids": [(6, 0, niches.filtered(lambda n: n.name in result["niches"]).ids)],
                "kol_language_ids": [(6, 0, languages.filtered(lambda l: l.name in result["languages"]).ids)],
            })
            notes.post(partner, f"AI tagged niches: {', '.join(result['niches'])}. Evidence: {result.get('evidence', '')}")
            self.env.cr.commit()
