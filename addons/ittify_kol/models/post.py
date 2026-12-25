import logging
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import links, makes, notes, platforms
from .reference import PLATFORMS, TIMEZONE, day_of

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
                                       ("story", "Story"), ("note", "XHS note"), ("live", "LIVE")], default="post", required=True)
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
    story_views = fields.Integer("Story views", help="KOL-submitted.")
    engagements = fields.Integer(compute="_compute_engagements", store=True)
    last_tracked = fields.Datetime(readonly=True)
    last_error = fields.Char(readonly=True)
    missing_since = fields.Date("Not found since", readonly=True, copy=False, help="The platform says there is no such post. One bad answer means little: models/promise.py waits for a second day.")
    odd = fields.Char("Worth checking", readonly=True, index=True, help="Why this may not be the creator's own post for this campaign. Payment waits until someone has looked.")
    odd_ok = fields.Boolean("Looked at, it's fine", copy=False)

    @api.depends("platform", "content_format", "posted_on", "partner_id")
    def _compute_display_name(self):
        platforms = dict(self._fields["platform"]._description_selection(self.env))
        for post in self:
            when = fields.Date.to_string(post.posted_on) if post.posted_on else ""
            post.display_name = " ".join(filter(None, [post.partner_id.name, platforms.get(post.platform), post._kind(), when]))

    def _kind(self):
        """What it is, said after the platform's name: TikTok video, Instagram Reel, YouTube Short."""
        self.ensure_one()
        if self.content_format in makes.OVER:
            return _("Story") if self.content_format == "story" else _("LIVE")
        if self.platform == "xhs" or self.content_format == "note":
            return _("note")
        if self.content_format == "reel":
            return {"instagram": _("Reel"), "facebook": _("Reel"), "youtube": _("Short")}.get(self.platform) or _("video")
        return _("video") if self.content_format == "video" else _("post")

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

    # ------------------------------------------------------------ is it really theirs?

    def _look(self, who="", who_id="", when=None):
        """Compare what the link or the platform says with the creator and the dates. Anything odd waits for a person."""
        self.ensure_one()
        post = self.sudo()
        if post.odd_ok:
            return
        accounts = post.partner_id.with_context(active_test=False).kol_account_ids.filtered(lambda a: a.platform == post.platform)
        names = {(a.handle or "").lstrip("@").lower() for a in accounts}
        ids = {str(a.external_id).lower() for a in accounts if a.external_id} | (names if post.platform == "xhs" else set())
        who, who_id = str(who or "").lstrip("@").lower(), str(who_id or "").lower()
        start, odd = post.booking_id._from(), False
        if ((who and names) or (who_id and ids)) and who not in names and who_id not in ids:
            odd = _("It's by @%(who)s, not by %(name)s.", who=who or who_id, name=post.partner_id.name)
        elif when and start and day_of(when) < start - timedelta(days=2):
            odd = _("It was posted on %s, before it was meant to go up.", fields.Date.to_string(day_of(when)))
        elif not who and not who_id and not when:
            return  # nothing new to go by
        odd = odd or post._elsewhere() or (post.early and post._early_words())
        if post.odd != odd:
            post.odd = odd

    def _elsewhere(self):
        places = self.booking_id._other_place(self.platform)
        return places and _("It's on %(there)s, and the job is for %(here)s.", there=places[0], here=places[1])

    def _fine(self):
        for post in self.sudo().filtered("odd"):
            notes.post(post.booking_id, _("%(who)s checked the post and it's fine. (%(why)s)", who=self.env.user.name, why=post.odd))
            post.odd_ok = True

    def _take_off(self):
        """A wrong link: remove it, unless its results were already accepted."""
        for post in self.sudo():
            booking = post.booking_id
            if booking.state not in ("approved", "posted", "insights_due") or booking.submission_ids.filtered(lambda s, p=post: s.post_id == p and s.state == "approved"):
                raise UserError(_("The results of this post are already in, so it stays."))
            notes.post(booking, _("Post link removed by %(who)s: %(url)s", who=self.env.user.name, url=post.url))
            post.unlink()
            if not booking.post_ids and (booking.state == "posted" or booking.stage_id):
                booking.state = "approved"

    # ------------------------------------------------------------ reading its numbers

    def action_track_now(self):
        for post in self:
            post._track()

    def _open_link(self):
        """A short link from a phone, read again until it opens: the platforms need the full one."""
        if links.is_short(self.url):
            found = links.post(links.expand(self.url))
            if not found or found.get("short"):
                raise platforms.PlatformError(_("The short link doesn't open. Paste the full link from a browser."))
            self.write({"url": found["url"], "platform": found["platform"], "content_format": found["kind"], "external_id": found["id"] or False})
            self._look(found["who"] if found["platform"] != "xhs" else "", found["who"] if found["platform"] == "xhs" else "")

    def _track(self, exact=False):
        """Read the public numbers. `exact` asks for the count of this moment, on the days that end up in a report or next to a screenshot."""
        self.ensure_one()
        self = self.sudo()
        if self.content_format in makes.OVER or self.platform == "facebook":
            return False  # Stories, LIVEs and Facebook come from KOL screenshots only
        try:
            self._open_link()
            data = platforms.fetch_post(self.env, self, exact)
        except platforms.PlatformError as exc:
            self.write({"last_error": str(exc)[:250], "last_tracked": fields.Datetime.now(), **({"missing_since": self.missing_since or fields.Date.context_today(self)} if exc.gone else {})})
            return False
        values = {k: data[k] for k in ("views", "likes", "comments", "shares", "saves") if data.get(k) is not None}
        values.update(last_error=False, missing_since=False, last_tracked=fields.Datetime.now())
        if data.get("external_id"):
            values["external_id"] = data["external_id"]
        when = platforms.parse_time(data.get("posted_at"))
        if when:
            values["posted_on"] = fields.Datetime.context_timestamp(self.with_context(tz=TIMEZONE), when).date()
        self.write(values)
        self._look(data.get("who"), data.get("who_id"), when)
        self.env["kol.metric.snapshot"].create({"post_id": self.id, "source": "public", **{
            k: data.get(k) for k in ("views", "likes", "comments", "shares", "saves")}})
        return True

    @api.model
    def _cron_track_posts(self):
        """Public numbers on days 1, 3, 7 and 30 after posting, and daily while the campaign runs."""
        today = fields.Date.context_today(self)
        posts = self.search([("posted_on", ">=", today - timedelta(days=31)), ("partner_id.kol_closed_on", "=", False)])
        for post in posts:
            age = (today - post.posted_on).days if post.posted_on else None
            running = post.campaign_id.state in ("running", "insights")  # until the report is out
            tracked_today = post.last_tracked and fields.Datetime.context_timestamp(self, post.last_tracked).date() == today
            if not tracked_today and (running or age in SNAPSHOT_DAYS):
                post.with_delay(priority=20, identity_key=identity_exact,
                                description=f"Track post {post.url}")._track(exact=age in SNAPSHOT_DAYS)


class KolBookingPosts(models.Model):
    _inherit = "kol.booking"

    def _other_place(self, platform):
        """(where a post is, where it had to be) when that isn't the same platform. A job is for one account of a creator, at that account's price.
        What a company does with its own creators is up to them, and a job somebody typed may be for two platforms."""
        job, names = self.sudo(), dict(PLATFORMS)
        here = job.account_id.platform
        if not here or platform == here or job.campaign_id.is_own or names.get(platform, "?").lower() in (job.deliverables or "").lower():
            return None
        return names.get(platform, platform), names[here]

    def _add_post(self, text, kind=""):
        """Put a post on this job from whatever was pasted. UserError says what to do instead."""
        self.ensure_one()
        booking, link = self.sudo(), links.find(text)
        if booking.stage_id and not booking._missing():
            raise UserError(_("Everything for this stage is in already. Remove a link first if it was the wrong one."))
        if not link:
            raise UserError(_("That isn't a link from Instagram, TikTok, YouTube, Facebook or XiaoHongShu. On the post, tap Share, then Copy link."))
        found = links.live(links.expand(link)) if kind == "live" else links.post(links.expand(link))
        if not found:
            raise UserError(_("That isn't a TikTok LIVE. Tap Share in your LIVE, then Copy link.") if kind == "live" else _("That link doesn't open a post. Open the post itself, tap Share, then Copy link."))
        places = booking._other_place(found["platform"])
        if places and booking.campaign_id.is_self_serve and not self.env.user._is_internal():  # the team may add it, and then it's on the Review page
            raise UserError(_("This is on %(there)s, and the job is for %(here)s. Paste the link of your %(here)s post.", there=places[0], here=places[1]))
        if kind == "live":  # every LIVE of one person is at the same address
            found["url"] += f"?job={booking.id}.{len(booking.post_ids) + 1}"
        same = [("url", "=", found["url"])] if not found["id"] else ["|", ("url", "=", found["url"]), "&", ("platform", "=", found["platform"]), ("external_id", "=", found["id"])]
        twin = self.env["kol.post"].sudo().search(same + [("booking_id.state", "not in", ("cancelled", "declined"))], limit=1)
        if twin:
            raise UserError(_("This link is already on the campaign.") if twin.campaign_id == booking.campaign_id else _("This post is already used for another campaign. Each campaign needs its own post."))
        post = booking.env["kol.post"].create({
            "booking_id": booking.id, "platform": found["platform"], "url": found["url"], "external_id": found["id"] or False,
            "content_format": kind if kind in makes.OVER else found["kind"], "posted_on": fields.Date.context_today(booking)})
        if places:
            post.odd = post._elsewhere()
        if found["who"]:
            post._look(*(("", found["who"]) if found["platform"] == "xhs" else (found["who"], "")))
        campaign = booking.campaign_id
        if not campaign.is_practice and found["platform"] != "facebook":
            post.with_delay(priority=10, description=f"First read of {found['url']}")._track()
        if campaign.is_self_serve and not campaign.is_practice and campaign._all("post_ids") == post:
            campaign.client_id._brand_tell(_("The first post is up"), _("%(who)s posted for %(name)s. Its numbers come in from today.", who=booking.partner_id.name, name=campaign.name), f"/brand/c/{campaign.id}")
        return post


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
    story_views = fields.Integer("Story views")
