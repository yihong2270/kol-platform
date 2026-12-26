import logging
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import api, fields, models

from ..services import ai, links, notes, platforms
from .reference import PLATFORMS

_logger = logging.getLogger(__name__)

TIER_DAYS = {"live": 1, "active": 7, "rest": 30}
HIDDEN = "It has posts, but none came back. The account may be private."


class KolAccount(models.Model):
    _name = "kol.account"
    _description = "KOL social account"
    _inherit = ["mail.thread"]
    _order = "followers desc, id"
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
    recent_captions = fields.Text(prefetch=False, help="Latest captions, used for AI niche tagging.")  # long: only read when asked for

    tier = fields.Selection([("live", "In a live campaign"), ("active", "Active roster"), ("rest", "Everyone else")],
                            default="rest", index=True)
    last_tracked = fields.Datetime(readonly=True)
    last_error = fields.Char(readonly=True)
    misses = fields.Integer("Failed reads in a row", readonly=True, copy=False)

    _sql_constraints = [
        ("handle_platform_unique", "unique(platform, handle)", "This account is already on the roster."),
    ]

    @api.depends("platform", "handle", "partner_id.name")
    def _compute_display_label(self):
        labels = dict(PLATFORMS)
        for account in self:
            account.display_label = f"{account.partner_id.name or ''} · {labels.get(account.platform, '')} @{account.handle or ''}"

    def _shown(self, at="", instead=None):
        """Its name the way people know it. The address of a XiaoHongShu profile only holds a long number: then the platform's name stands in for it, or `instead`."""
        self.ensure_one()
        name = links.called(self.platform, self.handle, at)
        return instead if instead is not None and self.platform == "xhs" and name == "XiaoHongShu" else name

    # ------------------------------------------------------------ tracking

    def _update_tiers(self):
        """live: on a running campaign, read daily. active: worked with us lately or on a company's list, weekly. rest: monthly."""
        today = fields.Date.today()
        Booking = self.env["kol.booking"]
        live = set(Booking.search([
            ("campaign_id.state", "in", ("running", "insights")),
            ("state", "not in", ("cancelled", "declined", "shortlisted")),
        ]).partner_id.ids)
        active = set(Booking.search([
            ("create_date", ">=", fields.Datetime.to_string(today - timedelta(days=180))),
        ]).partner_id.ids) | set(self.env["kol.brand.creator"].sudo().search([]).partner_id.ids)  # companies' own lists are kept fresh too
        active -= live
        for tier, people in (("live", live), ("active", active)):
            self.search([("partner_id", "in", list(people)), ("tier", "!=", tier)]).write({"tier": tier})
        self.search([("partner_id", "not in", list(live | active)), ("tier", "!=", "rest")]).write({"tier": "rest"})

    def _due_for_tracking(self, limit):
        now, ready = fields.Datetime.now(), [p for p in ("instagram", "tiktok", "youtube", "xhs") if platforms.can_read(self.env, p)]
        due = self.search([("platform", "in", ready), ("last_error", "like", "is not connected yet")], limit=limit)  # its key was added since: now, not next month
        due |= self.search([  # the service was down or busy: tomorrow again, not next month
            ("misses", ">", 0), ("misses", "<=", 4), ("platform", "!=", "facebook"), ("last_tracked", "<", now - timedelta(hours=20))], limit=limit - len(due) or 1)
        for tier, days in TIER_DAYS.items():
            if len(due) >= limit:
                break
            cutoff = now - timedelta(days=days) + timedelta(hours=1)
            due |= self.search([
                ("tier", "=", tier),
                ("platform", "!=", "facebook"),
                "|", ("last_tracked", "=", False), ("last_tracked", "<", cutoff),
            ], order="last_tracked asc nulls first", limit=limit - len(due))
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
            self.write({"last_error": str(exc)[:250], "last_tracked": fields.Datetime.now(), "misses": self.misses + 1 if exc.retry else 0})
            return False
        posts = data.get("posts") or []
        hidden = bool(data.get("posts_count")) and not posts  # private by now, or the platform had a bad moment: tomorrow again
        values = {"last_error": HIDDEN if hidden else False, "last_tracked": fields.Datetime.now(), "misses": self.misses + 1 if hidden else 0}
        if data.get("followers") is not None:
            values["followers"] = data["followers"]
        if data.get("external_id"):
            values["external_id"] = data["external_id"]
        if posts:
            latest, _since = platforms.in_a_row(posts, data.get("posts_count"))  # an old hit that is pinned to the profile isn't a usual one
            values["median_views"] = platforms.median_views(platforms.watched(self.platform, latest)) or self.median_views  # XiaoHongShu shows none: what somebody told us stays
            values["engagement_rate"] = platforms.engagement_rate(latest, data.get("followers") or self.followers)
            values["recent_captions"] = "\n".join(p.get("caption") or "" for p in posts if p.get("caption"))[:6000]
        self.write(values)
        if hidden:  # what we know of its posts stays as it is, and so does the day they were read: after a while nobody outside is shown them any more
            return False
        if posts:
            self.env["kol.content"]._store(self, posts, data.get("posts_count"))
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
