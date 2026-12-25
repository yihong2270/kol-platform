"""Creator tracking: what each account gets per post on each platform, how it grows, and whether the numbers look right."""
from datetime import timedelta

from odoo import _, api, fields, models

from ..services import platforms
from .reference import day_of

PER_POST = ("views", "likes", "comments", "shares", "saves")


def average(posts, key):
    """The usual number per post: the middle one, so a single viral post doesn't bend it. False when the platform doesn't say."""
    values = sorted(p[key] for p in posts if p.get(key) is not None)
    if not values:
        return 0
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) // 2


class KolAccountTracking(models.Model):
    _inherit = "kol.account"

    avg_likes = fields.Integer("Likes a post")
    avg_comments = fields.Integer("Comments a post")
    avg_shares = fields.Integer("Shares a post")
    avg_saves = fields.Integer("Saves a post")
    total_likes = fields.Integer("Likes ever", help="TikTok and XiaoHongShu show this on the profile.")
    posts_count = fields.Integer("Posts ever")
    last_post_at = fields.Datetime("Last post")
    posts_30d = fields.Integer("Posts in 30 days")
    growth_30d = fields.Float("Growth in 30 days (%)", digits=(6, 1))
    flag = fields.Char("Worth a look", index=True, help="Why these numbers should be checked by a person.")

    def _learn(self, data):
        """After a read: the per-post numbers, growth, and anything odd."""
        super()._learn(data)
        posts = data.get("posts") or []
        now = fields.Datetime.now()
        values = {k: data[k] for k in ("total_likes", "posts_count") if data.get(k)}
        if posts:
            values.update({f"avg_{k}": average(posts, k) for k in PER_POST[1:]})
            times = [t for t in (platforms.parse_time(p.get("posted_at")) for p in posts) if t]
            if times:
                values.update(last_post_at=max(times), posts_30d=len([t for t in times if t > now - timedelta(days=30)]))
        self.write(values)
        Snapshot = self.env["kol.metric.snapshot"]
        newest = Snapshot.search([("account_id", "=", self.id)], order="id desc", limit=1)
        newest.write({"views": self.median_views, "likes": self.avg_likes, "comments": self.avg_comments, "shares": self.avg_shares, "saves": self.avg_saves})
        before = Snapshot.search([("account_id", "=", self.id), ("followers", ">", 0), ("captured_at", "<=", now - timedelta(days=25))],
                                 order="captured_at desc", limit=1)
        week = Snapshot.search([("account_id", "=", self.id), ("followers", ">", 0), ("captured_at", "<=", now - timedelta(days=6))],
                               order="captured_at desc", limit=1)
        self.growth_30d = round(100.0 * (self.followers - before.followers) / before.followers, 1) if before else 0.0
        self.flag = self._odd(week)

    def _odd(self, week):
        """Signs of bought followers or a quiet account. A reason to look, not a verdict."""
        if week and week.followers >= 2000 and self.followers > week.followers * 1.25:
            return _("Followers jumped %s%% in a week", round(100 * (self.followers / week.followers - 1)))
        if self.followers >= 20_000 and self.avg_likes and self.avg_likes < self.followers * 0.002:
            return _("Very few likes for this many followers")
        if self.followers >= 20_000 and self.median_views and self.median_views < self.followers * 0.01:
            return _("Very few views for this many followers")
        if self.last_post_at and self.last_post_at < fields.Datetime.now() - timedelta(days=45):
            return _("No post for over 45 days")
        return False

    # ------------------------------------------------------------ for the pages

    def _story(self, points=24):
        """Everything a page needs to draw this account."""
        self.ensure_one()
        snapshots = self.env["kol.metric.snapshot"].search(
            [("account_id", "=", self.id), ("followers", ">", 0)], order="captured_at desc", limit=points).sorted("captured_at")
        days = {day_of(s.captured_at): s.followers for s in snapshots}  # one point a day: the last time it was read
        seen, posts = list(days.values()), self.env["kol.content"].search([("account_id", "=", self.id)], limit=15)
        return {
            "account": self, "trend": line(seen, 640, 96), "from": snapshots[:1].captured_at, "first": seen[0] if seen else 0, "last": seen[-1] if seen else 0,
            "posts": posts, "top": max(posts.mapped("views") + posts.mapped("likes") or [1]) or 1,
        }

    @api.model
    def _board(self, platform="", sort="followers", flagged=False, q="", limit=200, verify=False):
        """The tracking table: one row per account."""
        order = {"followers": "followers desc", "growth": "growth_30d desc", "views": "median_views desc", "likes": "avg_likes desc",
                 "comments": "avg_comments desc", "shares": "avg_shares desc", "saves": "avg_saves desc", "engagement": "engagement_rate desc",
                 "last": "last_post_at desc nulls last"}.get(sort, "followers desc")
        domain = [("partner_id.active", "=", True)]
        if platform:
            domain.append(("platform", "=", platform))
        if flagged:
            domain.append(("flag", "!=", False))
        if verify:
            domain.append(("verify_asked", "=", True))
        if q:
            domain += ["|", ("handle", "ilike", q), ("partner_id.name", "ilike", q)]
        accounts = self.search(domain, order=order + ", id", limit=limit)
        trends = {}
        if accounts:
            self.env.cr.execute("""SELECT account_id, followers FROM (SELECT account_id, followers, captured_at,
                row_number() OVER (PARTITION BY account_id ORDER BY captured_at DESC) AS n FROM kol_metric_snapshot
                WHERE account_id = ANY(%s) AND followers > 0) s WHERE n <= 14 ORDER BY account_id, captured_at""", (accounts.ids,))
            for account_id, followers in self.env.cr.fetchall():
                trends.setdefault(account_id, []).append(followers)
        return accounts, {k: line(v, 84, 24) for k, v in trends.items()}, self.search_count(domain)


def line(values, width, height):
    """An SVG path through the values, or nothing when there is only one."""
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1
    step = width / (len(values) - 1)
    return "M" + " L".join(f"{i * step:.1f},{height - 3 - (v - low) / span * (height - 6):.1f}" for i, v in enumerate(values))
