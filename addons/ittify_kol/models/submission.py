from datetime import timedelta
import json
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, makes

_logger = logging.getLogger(__name__)

READ_FIELDS = ("views", "reach", "impressions", "likes", "comments", "shares", "saves", "story_views")
PUBLIC_CHECK_FIELDS = ("views", "likes", "comments")


class KolSubmission(models.Model):
    """Insight screenshots a KOL uploads for one post. AI reads them; checks decide if staff must look."""

    _name = "kol.submission"
    _description = "Insight screenshot submission"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    booking_id = fields.Many2one("kol.booking", required=True, ondelete="cascade", index=True)
    campaign_id = fields.Many2one(related="booking_id.campaign_id", store=True)
    partner_id = fields.Many2one(related="booking_id.partner_id", store=True, string="KOL")
    post_id = fields.Many2one("kol.post", required=True, ondelete="cascade",
                              domain="[('booking_id', '=', booking_id)]")
    attachment_ids = fields.Many2many("ir.attachment", string="Screenshots")
    state = fields.Selection([
        ("new", "Waiting for AI"),
        ("review", "Needs staff review"),
        ("approved", "Approved"),
        ("rejected", "Rejected, ask again"),
    ], default="new", tracking=True, index=True)
    consent_at = fields.Datetime("Consent given", readonly=True)

    ai_raw = fields.Text("AI reading (JSON)", readonly=True)
    ai_confidence = fields.Selection([("high", "High"), ("medium", "Medium"), ("low", "Low")], readonly=True,
                                     string="AI confidence")
    check_notes = fields.Text("Check results", readonly=True)
    reviewer_id = fields.Many2one("res.users", readonly=True)
    reject_reason = fields.Char("What to resend")

    views = fields.Integer()
    reach = fields.Integer()
    impressions = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    story_views = fields.Integer("Story views")
    audience_json = fields.Text("Audience (JSON)")

    # Public numbers for the same post, shown beside the submitted ones when reviewing.
    post_url = fields.Char(related="post_id.url", string="Post link")
    public_views = fields.Integer(related="post_id.views", string="Public views")
    public_likes = fields.Integer(related="post_id.likes", string="Public likes")
    public_comments = fields.Integer(related="post_id.comments", string="Public comments")
    public_shares = fields.Integer(related="post_id.shares", string="Public shares")
    public_saves = fields.Integer(related="post_id.saves", string="Public saves")

    @api.depends("partner_id", "campaign_id")
    def _compute_display_name(self):
        for submission in self:
            submission.display_name = f"{submission.partner_id.name or ''}, {submission.campaign_id.name or ''}"

    # ------------------------------------------------------------ AI reading

    @api.model_create_multi
    def create(self, vals_list):
        submissions = super().create(vals_list)
        if not self.env.context.get("kol_no_autoread"):
            for submission in submissions:
                # Read as soon as the upload is saved, in the background.
                submission.with_delay(priority=5, eta=20, description="Read insight screenshots")._read_with_ai()
        return submissions

    @api.model
    def _cron_read_submissions(self, limit=30):
        """Safety net: anything still unread 15 minutes after upload."""
        cutoff = fields.Datetime.now() - timedelta(minutes=15)
        for submission in self.search([("state", "=", "new"), ("create_date", "<", cutoff)],
                                      limit=limit, order="create_date asc"):
            submission._read_with_ai()
            self.env.cr.commit()

    def action_read_again(self):
        self.write({"state": "new"})
        for submission in self:
            submission._read_with_ai()

    def _read_with_ai(self):
        self.ensure_one()
        if not self.exists() or self.state != "new":
            return  # already handled
        images = [(a.mimetype, a.datas.decode() if isinstance(a.datas, bytes) else a.datas)
                  for a in self.attachment_ids.sudo() if (a.mimetype or "").startswith("image/")]
        if not images:
            self.write({"state": "review", "check_notes": _("No images: the KOL may have uploaded a video. Check by hand.")})
            return
        try:
            result = ai.read_screenshots(self.env, images, self.post_id.platform, self.post_id.content_format)
        except ai.AIError as exc:
            self.write({"state": "review", "check_notes": _("AI could not read the images: %s", exc)})
            return
        values = {f: result.get(f) or 0 for f in READ_FIELDS}
        values.update(
            ai_raw=json.dumps(result, ensure_ascii=False, indent=1),
            ai_confidence=result.get("confidence") if result.get("confidence") in ("high", "medium", "low") else "low",
            audience_json=json.dumps(result.get("audience"), ensure_ascii=False) if result.get("audience") else False,
        )
        self.write(values)
        post = self.post_id
        if not self.campaign_id.is_practice and (not post.last_tracked or post.last_tracked < fields.Datetime.now() - timedelta(hours=1)):
            post._track(exact=True)  # yesterday's public number next to today's screenshot would look like a difference
        problems = self._run_checks(result)
        if problems:
            self.write({"state": "review", "check_notes": "\n".join(problems)})
        else:
            self.write({"check_notes": _("All checks passed.")})
            self._approve()

    def _run_checks(self, result):
        """Return a list of problems. Empty list = approve automatically."""
        problems = []
        post = self.post_id
        if result.get("problems"):
            problems += [f"AI: {p}" for p in result["problems"]]
        if result.get("confidence") != "high":
            problems.append(_("AI confidence is %s.", result.get("confidence") or "unknown"))
        if not any(result.get(f) for f in READ_FIELDS):
            problems.append(_("No numbers could be read."))
        if (result.get("reach") or 0) and (result.get("views") or 0) and result["reach"] > result["views"]:
            problems.append(_("Reach is higher than views."))
        account = post.account_id
        name = (result.get("account_name") or "").lstrip("@").lower()
        if account and name and account.handle.lstrip("@").lower() not in name and name not in account.handle.lower():
            problems.append(_("Account in screenshot (%s) differs from @%s.", name, account.handle))
        checksums = self.attachment_ids.mapped("checksum")
        reused = self.env["ir.attachment"].sudo().search_count([
            ("checksum", "in", checksums), ("res_model", "=", self._name), ("res_id", "!=", self.id)])
        if reused:
            problems.append(_("Image was submitted before."))
        if post.content_format in makes.OVER or post.platform == "facebook" or not any(getattr(post, f) for f in PUBLIC_CHECK_FIELDS):
            problems.append(_("No public numbers to compare against: staff check required."))
        else:
            tolerance = config.get_float(self.env, "screenshot_match_tolerance", 0.10)
            for field in PUBLIC_CHECK_FIELDS:
                public, submitted = getattr(post, field), result.get(field)
                if public and submitted and abs(submitted - public) > tolerance * public:
                    problems.append(_("%(seen)s %(what)s on the screenshot, %(public)s in public.", seen=f"{submitted:,}", what={"views": _("views"), "likes": _("likes"), "comments": _("comments")}.get(field, field), public=f"{public:,}"))
        return problems

    # ------------------------------------------------------------ staff decisions

    def action_approve(self):
        for submission in self:
            submission.reviewer_id = self.env.user
            submission._approve()

    def _approve(self):
        self.ensure_one()
        self.state = "approved"
        numbers = {f: getattr(self, f) for f in READ_FIELDS}
        self.env["kol.metric.snapshot"].create({
            "post_id": self.post_id.id, "source": "kol", "submission_id": self.id, **numbers})
        private = {f: numbers[f] for f in ("reach", "impressions", "story_views") if numbers[f]}
        if self.post_id.content_format in makes.OVER or self.post_id.platform == "facebook":
            private.update({f: numbers[f] for f in ("views", "likes", "comments", "shares", "saves") if numbers[f]})
        else:  # what the public can't see, such as the views of a XiaoHongShu note, comes from the screenshot too
            private.update({f: numbers[f] for f in ("views", "likes", "comments", "shares", "saves") if numbers[f] and not self.post_id[f]})
        if self.post_id.content_format == "story":  # one number under two names: whichever was filled in counts in every total
            private["views"] = private["story_views"] = numbers["story_views"] or numbers["views"]
        if private:
            self.post_id.write(private)
        self.post_id._keep_day({**numbers, "views": private.get("views") or numbers["views"]})
        self.booking_id._check_insights_complete()

    def action_reject(self):
        for submission in self:
            if not submission.reject_reason:
                raise UserError(_("Write a reason first: the KOL will see it."))
            submission.write({"state": "rejected", "reviewer_id": self.env.user.id})
            if submission.post_id.due_on:  # they get two more days to send better ones
                submission.post_id.due_on = max(submission.post_id.due_on, fields.Date.add(fields.Date.context_today(self), days=2))
            submission.booking_id._send_insight_request()
