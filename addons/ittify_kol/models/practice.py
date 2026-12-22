"""Practice campaigns: staff run one from brief to report with sample creators, before any key or real creator exists.

Everything a practice campaign touches is archived, so lists, totals, payouts and the hourly jobs never see it. Its own pages
read it through _practice(), whose context also stops emails, WhatsApp, payments and bills. The steps call the same methods
a real campaign goes through.
"""
import random
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SAMPLES = [  # name, city, niches, languages, [(platform, handle, followers, typical views, engagement, format, fee)]
    ("Mira", "Kuala Lumpur", "Beauty", "Malay, English", [("tiktok", "sample.mira", 182_000, 68_000, 6.4, "Video", 1_700)]),
    ("Jun Hao", "Penang", "Food, Lifestyle", "Chinese, English", [("instagram", "sample.junhao", 64_000, 31_000, 5.1, "Reel", 900)]),
    ("Farah", "Johor Bahru", "Beauty, Fashion", "Malay", [("tiktok", "sample.farah", 47_000, 26_000, 8.2, "Video", 700)]),
    ("Suresh", "Ipoh", "Food", "English, Malay", [("facebook", "sample.suresh", 88_000, 18_000, 2.9, "Post", 500)]),
    ("Hui Min", "Petaling Jaya", "Beauty, Lifestyle", "Chinese", [("xhs", "sample.huimin", 39_000, 24_000, 9.4, "Note", 800)]),
    ("Danish", "Shah Alam", "Comedy, Lifestyle", "Malay", [("tiktok", "sample.danish", 410_000, 150_000, 7.0, "Video", 5_000)]),
    ("Priya", "Kuala Lumpur", "Fashion, Beauty", "English", [("instagram", "sample.priya", 120_000, 52_000, 4.8, "Reel", 2_000)]),
    ("Wei Ling", "Melaka", "Parenting, Food", "Chinese, English", [("youtube", "sample.weiling", 95_000, 40_000, 5.6, "Video", 1_900)]),
    ("Amirul", "Kota Kinabalu", "Fitness", "Malay, English", [("tiktok", "sample.amirul", 73_000, 35_000, 6.1, "Video", 1_100)]),
]
POST_URL = {
    "tiktok": "https://www.tiktok.com/@{h}/video/practice", "instagram": "https://www.instagram.com/reel/practice-{h}",
    "youtube": "https://www.youtube.com/watch?v=practice-{h}", "facebook": "https://www.facebook.com/{h}/posts/practice",
    "xhs": "https://www.xiaohongshu.com/explore/practice-{h}",
}
FORMATS = {"tiktok": "reel", "instagram": "reel", "youtube": "video", "facebook": "post", "xhs": "note"}


def _live(self):
    return not self.env.context.get("kol_practice")


class ResPartnerSample(models.Model):
    _inherit = "res.partner"

    kol_sample = fields.Boolean("Sample creator", index=True, copy=False, help="Only used in practice campaigns.")


class KolAccountPractice(models.Model):
    _inherit = "kol.account"

    active = fields.Boolean(default=_live)


class KolPostPractice(models.Model):
    _inherit = "kol.post"

    active = fields.Boolean(default=_live)


class KolSubmissionPractice(models.Model):
    _inherit = "kol.submission"

    active = fields.Boolean(default=_live)


class KolBookingPractice(models.Model):
    _inherit = "kol.booking"

    active = fields.Boolean(default=_live)

    def _create_bill(self):
        self.ensure_one()
        if self.campaign_id.is_practice:
            self.state = "billed"
            return None
        return super()._create_bill()


class MailTemplatePractice(models.Model):
    _inherit = "mail.template"

    def send_mail(self, res_id, *args, **kwargs):
        if self.env.context.get("kol_practice"):
            return False
        return super().send_mail(res_id, *args, **kwargs)


class KolCampaignPractice(models.Model):
    _inherit = "kol.campaign"

    active = fields.Boolean(default=_live)
    is_practice = fields.Boolean("Practice", index=True, readonly=True, copy=False)

    def _practice(self):
        """This campaign seen with its archived creators, and with nothing going out to anyone."""
        return self.with_context(active_test=False, kol_practice=True)

    @api.model
    def _practice_creators(self):
        env = self.with_context(active_test=False, kol_practice=True).sudo().env
        Partner = env["res.partner"]
        known = Partner.search([("kol_sample", "=", True), ("is_kol", "=", True)])
        if known:
            return known
        for name, city, niches, languages, accounts in SAMPLES:
            partner = Partner.create({
                "name": f"{name} (sample)", "is_kol": True, "kol_sample": True, "active": False, "kol_stage": "roster",
                "email": f"{accounts[0][1]}@example.com", "kol_location": city, "kol_niche_locked": True,
                "kol_niche_ids": [(6, 0, env["kol.niche"].search([("name", "in", niches.split(", "))]).ids)],
                "kol_language_ids": [(6, 0, env["kol.language"].search([("name", "in", languages.split(", "))]).ids)],
                "kol_details_received_at": fields.Datetime.now(),
            })
            for platform, handle, followers, views, rate, kind, fee in accounts:
                env["kol.account"].create({"partner_id": partner.id, "platform": platform, "handle": handle, "followers": followers,
                                           "median_views": views, "engagement_rate": rate})
                env["kol.rate"].create({"partner_id": partner.id, "platform": platform, "content_format": kind, "price": fee})
            known |= partner
        return known

    @api.model
    def _practice_start(self, product, budget):
        """A new practice campaign with its plan ready, as if a brand had just sent the brief."""
        self._practice_creators()
        Campaign = self.with_context(active_test=False, kol_practice=True).sudo()
        Partner = Campaign.env["res.partner"]
        brand = Partner.search([("kol_sample", "=", True), ("is_kol", "=", False)], limit=1) or Partner.create(
            {"name": "Practice brand", "is_company": True, "active": False, "kol_sample": True})
        today = fields.Date.context_today(self)
        campaign = Campaign.create({
            "name": product, "product_name": product, "code": "Practice", "is_practice": True, "is_self_serve": True,
            "brief": _("%s, a new product. We want people in Malaysia to see it, try it and talk about it.", product),
            "objective": "awareness", "budget": budget, "client_id": brand.id, "user_id": self.env.user.id,
            "start_date": today + timedelta(days=5), "end_date": today + timedelta(days=18),
            "platform_ids": [(6, 0, Campaign.env["kol.platform"].search([]).ids)],
        })
        campaign._plan_now()
        return campaign

    def _candidate_domain(self):
        return super()._candidate_domain() + ([] if self.is_practice else [("kol_sample", "=", False)])

    def _filter_candidates(self):
        return self._practice_creators() if self.is_practice else super()._filter_candidates()

    # ------------------------------------------------------------ one step at a time

    def _practice_next(self):
        """(what happens next, the method that does it), or None when the campaign is finished."""
        self.ensure_one()
        offered = self.booking_ids.filtered(lambda b: b.state == "offered")
        booked = self.booking_ids.filtered(lambda b: b.state in ("approved", "posted"))
        if self.state == "draft":
            return (_("The brand pays"), self._practice_pay) if self.booking_ids else None
        if self.state == "approved":
            return (_("Creators answer"), self._practice_answer) if offered else (_("The start date arrives"), self.action_start)
        if self.state == "running":
            return (_("Creators post"), self._practice_post) if booked.filtered(lambda b: not b.post_ids) \
                else (_("Posting ends"), self._practice_end)
        if self.state == "insights":
            return (_("Creators send their insights"), self._practice_insights) \
                if self.booking_ids.filtered(lambda b: b.state == "insights_due") else (_("The report goes out"), self.action_mark_reported)
        if self.state == "reporting":
            return _("Finance pays the creators"), self._practice_paid
        return None

    def _practice_step(self):
        self.ensure_one()
        if not self.is_practice:
            raise UserError(_("This is a real campaign."))
        campaign = self.sudo()._practice()
        step = campaign._practice_next()
        if step:
            step[1]()
        return step[0] if step else False

    def _practice_pay(self):
        """Stands in for Stripe. Everything after the money arrives is the real thing."""
        self._require_state("draft")
        plan = self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        if not plan:
            raise UserError(_("The plan has no creators yet."))
        self.write({"payment_state": "paid", "paid_at": fields.Datetime.now(), "amount_paid": sum(plan.mapped("client_price")),
                    "stripe_payment_intent": "practice", "state": "approved"})
        plan._send_offer()

    def _practice_answer(self):
        """The first time round one creator says no, so the replacement or refund can be seen."""
        offers = self.booking_ids.filtered(lambda b: b.state == "offered")
        says_no = offers[-1:] if len(offers) > 1 and not self.booking_ids.filtered(lambda b: b.state == "declined") else offers.browse()
        (offers - says_no).action_kol_accept()
        if says_no:
            says_no.action_kol_decline(_("Travelling that week"))

    def _practice_post(self):
        for booking in self.booking_ids.filtered(lambda b: b.state in ("approved", "posted") and not b.post_ids):
            account = booking.account_id
            views = int(account.median_views * random.uniform(0.82, 1.4))
            likes = int(views * account.engagement_rate / 100 * 0.8)
            self.env["kol.post"].create({
                "booking_id": booking.id, "platform": account.platform, "content_format": FORMATS[account.platform],
                "url": POST_URL[account.platform].format(h=account.handle), "views": views, "likes": likes,
                "comments": likes // 14, "shares": likes // 22, "saves": likes // 9, "last_tracked": fields.Datetime.now()})

    def _practice_end(self):
        today = fields.Date.context_today(self)
        self.write({"start_date": min(self.start_date, today - timedelta(days=13)), "end_date": today})
        self.action_end()

    def _practice_insights(self):
        for post in self.booking_ids.filtered(lambda b: b.state == "insights_due").post_ids:
            submission = self.env["kol.submission"].with_context(kol_no_autoread=True).create({
                "booking_id": post.booking_id.id, "post_id": post.id, "consent_at": fields.Datetime.now(), "views": post.views,
                "reach": int(post.views * 0.74), "impressions": int(post.views * 1.12), "likes": post.likes,
                "comments": post.comments, "shares": post.shares, "saves": post.saves, "ai_confidence": "high",
                "check_notes": _("All checks passed.")})
            submission._approve()

    def _practice_paid(self):
        self.booking_ids.filtered(lambda b: b.state in ("insights_ok", "billed")).write(
            {"state": "paid", "paid_on": fields.Date.context_today(self)})
        self.state = "done"

    @api.model
    def _practice_clean(self):
        old = self.with_context(active_test=False).sudo().search(
            [("is_practice", "=", True), ("create_date", "<", fields.Datetime.now() - timedelta(days=14))])
        old.unlink()
