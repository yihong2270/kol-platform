import logging
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import api, fields, models

from ..services import platforms
from .reference import PLATFORMS

_logger = logging.getLogger(__name__)

SNAPSHOT_DAYS = (1, 3, 7, 30)
METRICS = ("views", "reach", "impressions", "likes", "comments", "shares", "saves", "story_views")


class KolPost(models.Model):
    _name = "kol.post"
    _description = "Published KOL post"
    _order = "posted_on desc, id desc"

    booking_id = fields.Many2one("kol.booking", required=True, ondelete="cascade", index=True)
    campaign_id = fields.Many2one(related="booking_id.campaign_id", store=True)
    partner_id = fields.Many2one(related="booking_id.partner_id", store=True, string="KOL")
    account_id = fields.Many2one("kol.account", compute="_compute_account", store=True)
    platform = fields.Selection(PLATFORMS, required=True)
    content_format = fields.Selection([("post", "Post"), ("reel", "Reel or short video"), ("video", "Long video"),
                                       ("story", "Story"), ("note", "XHS note")], default="post", required=True)
    url = fields.Char("Post link", required=True)
    external_id = fields.Char()
    posted_on = fields.Date(default=fields.Date.context_today)
    is_sponsored = fields.Boolean(default=True)
    snapshot_ids = fields.One2many("kol.metric.snapshot", "post_id")

    # Latest public numbers, plus the approved KOL-submitted private numbers.
    views = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    reach = fields.Integer(help="KOL-submitted.")
    impressions = fields.Integer(help="KOL-submitted.")
    story_views = fields.Integer(help="KOL-submitted.")
    engagements = fields.Integer(compute="_compute_engagements", store=True)
    last_tracked = fields.Datetime(readonly=True)
    last_error = fields.Char(readonly=True)

    @api.depends("platform", "content_format", "posted_on", "partner_id")
    def _compute_display_name(self):
        platforms = dict(self._fields["platform"]._description_selection(self.env))
        formats = dict(self._fields["content_format"]._description_selection(self.env))
        for post in self:
            when = fields.Date.to_string(post.posted_on) if post.posted_on else ""
            post.display_name = " ".join(filter(None, [
                post.partner_id.name, platforms.get(post.platform), formats.get(post.content_format), when]))

    @api.depends("platform", "booking_id.partner_id.kol_account_ids")
    def _compute_account(self):
        for post in self:
            accounts = post.booking_id.partner_id.kol_account_ids.filtered(lambda a: a.platform == post.platform)
            post.account_id = accounts[:1]

    @api.depends("likes", "comments", "shares", "saves")
    def _compute_engagements(self):
        for post in self:
            post.engagements = (post.likes or 0) + (post.comments or 0) + (post.shares or 0) + (post.saves or 0)

    @api.model_create_multi
    def create(self, vals_list):
        posts = super().create(vals_list)
        posts.booking_id.filtered(lambda b: b.state == "approved").write({"state": "posted"})
        return posts

    def action_track_now(self):
        for post in self:
            post._track()

    def _track(self):
        self.ensure_one()
        self = self.sudo()
        if self.content_format == "story" or self.platform == "facebook":
            return False  # Stories and Facebook come from KOL screenshots only
        try:
            data = platforms.fetch_post(self.env, self)
        except platforms.PlatformError as exc:
            self.write({"last_error": str(exc)[:250], "last_tracked": fields.Datetime.now()})
            return False
        values = {k: data[k] for k in ("views", "likes", "comments", "shares", "saves") if data.get(k) is not None}
        values.update(last_error=False, last_tracked=fields.Datetime.now())
        if data.get("external_id"):
            values["external_id"] = data["external_id"]
        self.write(values)
        self.env["kol.metric.snapshot"].create({"post_id": self.id, "source": "public", **{
            k: data.get(k) for k in ("views", "likes", "comments", "shares", "saves")}})
        return True

    @api.model
    def _cron_track_posts(self):
        """Public numbers on days 1, 3, 7 and 30 after posting, and daily while the campaign runs."""
        today = fields.Date.today()
        posts = self.search([("posted_on", ">=", today - timedelta(days=31))])
        for post in posts:
            age = (today - post.posted_on).days if post.posted_on else None
            running = post.campaign_id.state == "running"
            tracked_today = post.last_tracked and post.last_tracked.date() == today
            if not tracked_today and (running or age in SNAPSHOT_DAYS):
                post.with_delay(priority=20, identity_key=identity_exact,
                                description=f"Track post {post.url}")._track()


class KolMetricSnapshot(models.Model):
    _name = "kol.metric.snapshot"
    _description = "Metric snapshot"
    _order = "captured_at desc"

    post_id = fields.Many2one("kol.post", ondelete="cascade", index=True)
    account_id = fields.Many2one("kol.account", ondelete="cascade", index=True)
    captured_at = fields.Datetime(default=fields.Datetime.now, required=True)
    source = fields.Selection([("public", "Public"), ("kol", "KOL-submitted")], required=True)
    submission_id = fields.Many2one("kol.submission", ondelete="set null")
    followers = fields.Integer()
    views = fields.Integer()
    reach = fields.Integer()
    impressions = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    story_views = fields.Integer()
