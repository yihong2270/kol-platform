"""Practice campaigns: staff run one from brief to report with sample creators, before any key or real creator exists.

Everything a practice campaign touches is archived, so lists, totals, payouts and the hourly jobs never see it. Its own pages
read it through _practice(), whose context also stops emails, WhatsApp, payments and bills. The steps call the same methods
a real campaign goes through.
"""
import random
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import makes

SAMPLES = [  # name, city, niches, languages, [(platform, handle, followers, typical views, engagement, format, fee)]
    ("Mira", "Kuala Lumpur", "Beauty", "Malay, English", [("tiktok", "sample.mira", 182_000, 68_000, 6.4, "Video", 1_700), ("instagram", "sample.mira", 121_000, 44_000, 4.4, "Reel", 1_900)]),
    ("Jun Hao", "Penang", "Food, Lifestyle", "Chinese, English", [("instagram", "sample.junhao", 64_000, 31_000, 5.1, "Reel", 900), ("tiktok", "sample.junhao", 58_000, 27_000, 5.8, "Video", 850)]),
    ("Farah", "Johor Bahru", "Beauty, Fashion", "Malay", [("tiktok", "sample.farah", 47_000, 26_000, 8.2, "Video", 700), ("instagram", "sample.farah", 38_000, 15_000, 5.5, "Reel", 650)]),
    ("Suresh", "Ipoh", "Food", "English, Malay", [("facebook", "sample.suresh", 88_000, 18_000, 2.9, "Post", 500)]),
    ("Hui Min", "Petaling Jaya", "Beauty, Lifestyle", "Chinese", [("xhs", "sample.huimin", 39_000, 24_000, 9.4, "Note", 800)]),
    ("Danish", "Shah Alam", "Comedy, Lifestyle", "Malay", [("tiktok", "sample.danish", 410_000, 150_000, 7.0, "Video", 5_000)]),
    ("Priya", "Kuala Lumpur", "Fashion, Beauty", "English", [("instagram", "sample.priya", 82_000, 52_000, 4.8, "Reel", 2_000), ("tiktok", "sample.priya", 71_000, 39_000, 6.0, "Video", 1_300)]),
    ("Wei Ling", "Melaka", "Parenting, Food", "Chinese, English", [("youtube", "sample.weiling", 95_000, 40_000, 5.6, "Video", 1_900)]),
    ("Amirul", "Kota Kinabalu", "Fitness", "Malay, English", [("tiktok", "sample.amirul", 73_000, 35_000, 6.1, "Video", 1_100), ("instagram", "sample.amirul", 52_000, 19_000, 4.9, "Reel", 950)]),
    ("Xin Yi", "Kuala Lumpur", "Beauty", "Chinese, English", [("xhs", "sample.xinyi", 12_400, 7_800, 8.8, "Note", 350)]),
    ("Jia En", "Penang", "Beauty, Lifestyle", "Chinese", [("xhs", "sample.jiaen", 8_900, 6_100, 9.9, "Note", 300)]),
    ("Kai Wen", "Subang Jaya", "Lifestyle, Beauty", "Chinese, English", [("xhs", "sample.kaiwen", 17_600, 9_400, 7.6, "Note", 420)]),
    ("Mei Yan", "Ipoh", "Beauty, Food", "Chinese", [("xhs", "sample.meiyan", 6_200, 4_700, 10.4, "Note", 260)]),
    ("Shu Ting", "Johor Bahru", "Fashion, Beauty", "Chinese, English", [("xhs", "sample.shuting", 14_100, 8_300, 8.1, "Note", 380)]),
    ("Yee Ling", "Melaka", "Beauty", "Chinese", [("xhs", "sample.yeeling", 10_800, 6_900, 9.2, "Note", 330)]),
    ("Sook Mun", "Klang", "Lifestyle, Beauty", "Chinese, English", [("xhs", "sample.sookmun", 9_700, 5_800, 8.5, "Note", 310)]),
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
        have = {partner.name: partner for partner in known}
        for name, city, niches, languages, accounts in SAMPLES:
            partner = have.get(f"{name} (sample)")
            if partner and len(partner.kol_account_ids) >= len(accounts):
                continue
            partner = partner or Partner.create({
                "name": f"{name} (sample)", "is_kol": True, "kol_sample": True, "active": False, "kol_stage": "roster",
                "email": f"{accounts[0][1]}@example.com", "kol_location": city, "kol_niche_locked": True,
                "kol_niche_ids": [(6, 0, env["kol.niche"].search([("name", "in", niches.split(", "))]).ids)],
                "kol_language_ids": [(6, 0, env["kol.language"].search([("name", "in", languages.split(", "))]).ids)],
                "kol_details_received_at": fields.Datetime.now(),
            })
            for platform, handle, followers, views, rate, kind, fee in accounts:
                if platform in partner.kol_account_ids.mapped("platform"):
                    continue
                env["kol.account"].create({"partner_id": partner.id, "platform": platform, "handle": handle, "followers": followers,
                                           "median_views": views, "engagement_rate": rate})
                env["kol.rate"].create({"partner_id": partner.id, "platform": platform, "content_format": kind, "price": fee})
            known |= partner
        return known

    @api.model
    def _practice_start(self, product, budget, shape="once"):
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
            "start_date": today + timedelta(days=5 if shape == "once" else 7), "end_date": today + timedelta(days=18 if shape in makes.ONCE else 40),
            "platform_ids": [(6, 0, Campaign.env["kol.platform"].search([]).ids)], "designing": shape not in makes.ONCE,
        })
        campaign._lay_out(shape, campaign.start_date, campaign.end_date)
        if shape in makes.ONCE:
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
        if self.group_ids and self.state not in ("draft", "reporting", "done") and not offered:
            return self._practice_calendar()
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
        self._sell()
        plan._send_offer()

    def _practice_answer(self):
        """The first time round one creator says no, so the replacement or refund can be seen."""
        offers = self.booking_ids.filtered(lambda b: b.state == "offered")._packs()
        says_no = offers.pop() if len(offers) > 1 and not self.booking_ids.filtered(lambda b: b.state == "declined") else None
        for offer in offers:
            offer.action_kol_accept()
        if says_no:
            says_no.action_kol_decline(_("Travelling that week"))

    # ------------------------------------------------------------ a campaign with a calendar: the next thing on it, whenever that is

    def _practice_calendar(self):
        """(what happens next, the method that does it): time jumps to that day."""
        live, soon = self.booking_ids.filtered(lambda b: b.state in ("approved", "posted", "insights_due")), []
        for stage in self.stage_ids.filtered(lambda s: s.sold and not s.removed_on):
            here = live.filtered(lambda b, s=stage: b.stage_id == s)
            to_draft, shown = here.filtered(lambda b: b._draft_now() == "none"), here.filtered(lambda b: b._draft_now() == "sent")
            to_post, up = here.filtered(lambda b: b._missing() and b._may_post()), here.filtered("post_ids")
            again = here.filtered(lambda b: b._is_clip() and b._draft_now() == "change")
            if to_draft or again:
                soon.append((stage._draft_by(), 0, _("Creators send the changed ones for %s", stage.name) if again and not to_draft else _("Creators send their videos for %s", stage.name) if stage.make == "clip" else
                             _("Creators send their drafts for %s", stage.name), lambda b=to_draft or again: self._practice_drafts(b)))
            elif shown:
                soon.append((stage._draft_by(), 1, _("You answer the drafts for %s", stage.name), lambda b=shown: self._practice_look(b)))
            elif to_post:
                soon.append((stage.end_date, 2, _("%s goes up", stage.name), lambda b=to_post: self._practice_post(b)))
            elif up:
                soon.append((max(up.post_ids.mapped("ask_on")), 3, _("%s: the results come in", stage.name), lambda b=up: self._practice_results(b)))
        if soon:
            day, _order, what, how = min(soon, key=lambda s: s[:2])
            return what, lambda: self._practice_jump(day, how)
        return _("The report goes out"), self._practice_report

    def _days_pass(self, count):
        """As if this many days went by: every date on the campaign moves back. Only for practice, and for scripts/stage_test.py."""
        self.ensure_one()
        if not self.is_practice and not self.env.context.get("kol_test"):
            raise UserError(_("This is a real campaign."))
        days = timedelta(days=count)
        for records, names in ((self.stage_ids, ("start_date", "end_date", "first_start", "move_to", "move_by")), (self.booking_ids.post_ids, ("posted_on", "asked_on", "due_on", "ad_on", "missing_since", "gone_on")),
                               (self.booking_ids.draft_ids, ("answer_by", "answered_on")), (self.booking_ids, ("results_on", "handed_on", "sent_on", "got_on", "offer_deadline", "views_again_on"))):
            for record in records:
                record.write({f: record[f] - days for f in names if record[f]})
        self._sync_dates()

    def _practice_jump(self, day, how):
        """Wait until that day, then do it."""
        self._days_pass(max(0, (day - fields.Date.context_today(self)).days))
        if self.state == "approved" and self.start_date <= fields.Date.context_today(self):
            self.action_start()
        how()

    def _practice_drafts(self, bookings):
        for booking in bookings:
            booking._send_draft("https://drive.google.com/file/d/practice", _("Caption: tried it for a week, here is what changed."))

    def _practice_look(self, bookings):
        for i, draft in enumerate(bookings.draft_ids.filtered(lambda d: d.state == "sent")):
            draft._answer(i > 0 or len(bookings) == 1, "" if i or len(bookings) == 1 else _("Please show the box in the first three seconds."))

    def _practice_results(self, bookings):
        for post in bookings.post_ids:
            post._today()
        self._practice_insights()

    def _practice_report(self):
        if self.state == "approved":
            self.action_start()
        if self.state == "running":
            self.action_end()
        self.action_mark_reported()

    def _practice_post(self, bookings=None):
        for booking in bookings or self.booking_ids.filtered(lambda b: b.state in ("approved", "posted") and not b.post_ids):
            account, make = booking.account_id, booking.stage_id.make
            story = make in makes.OVER
            for n in range(booking._missing()):
                views = int((account.followers * makes.SEEN[make] * 1.2 if story else account.median_views) * random.uniform(0.82, 1.4))
                likes = 0 if make == "story" else int(views * account.engagement_rate / 100 * 0.8)
                self.env["kol.post"].create({
                    "booking_id": booking.id, "platform": account.platform, "content_format": make if story else FORMATS[account.platform],
                    "url": POST_URL[account.platform].format(h=f"{account.handle}-{booking.id}-{n}"), "views": views, "likes": likes, "story_views": views if make == "story" else 0,
                    "comments": likes // 14, "shares": likes // 22, "saves": likes // 9, "last_tracked": fields.Datetime.now(),
                    "posted_on": random.choice([booking._from(), fields.Date.context_today(self)]) if booking.stage_id else fields.Date.context_today(self)})

    def _practice_end(self):
        today = fields.Date.context_today(self)
        self.write({"start_date": min(self.start_date, today - timedelta(days=13)), "end_date": today})
        self.action_end()

    def _practice_insights(self):
        for post in self.booking_ids.filtered(lambda b: b.state == "insights_due").post_ids.filtered(lambda p: not p._settled() and (p.asked_on or not p.booking_id.stage_id)):
            submission = self.env["kol.submission"].with_context(kol_no_autoread=True).create({
                "booking_id": post.booking_id.id, "post_id": post.id, "consent_at": fields.Datetime.now(), "views": post.views,
                "reach": int(post.views * 0.74), "impressions": int(post.views * 1.12), "likes": post.likes,
                "comments": post.comments, "shares": post.shares, "saves": post.saves, "story_views": post.story_views, "ai_confidence": "high",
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
