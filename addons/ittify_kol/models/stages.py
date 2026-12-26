"""Stages: what a campaign is made of.

A group is who: a row on the calendar. A stage is what that group posts, and when: a block on the row. Each creator has one booking for every
stage of their group, so a post, its results, the fee and a refund all belong to one stage. The offer covers the whole group's work: one yes or no.

Nothing here waits for the campaign to end. Every post is measured the same number of days after it went up, and paid for once that is done.
Campaigns the team runs by hand, and those from before stages, have no groups and keep the dates of the campaign.
"""
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools import format_date

from ..services import makes, notes
from .reference import TIMEZONE
from .selfserve import ACCEPTED, OPEN_OFFER

_logger = logging.getLogger(__name__)
SIZES = [("any", "Any size"), ("small", "Small, under 20K followers"), ("mid", "Mid, 20K to 100K"), ("big", "Big, over 100K")]
GOING = ("proposed", "offered", "approved", "posted", "insights_due")  # something still has to happen
GONE = ("cancelled", "declined")
AWAKE = (9, 21)  # nobody hears from us at night


class KolGroup(models.Model):
    _name = "kol.group"
    _description = "Creators who do the same stages of a campaign"
    _order = "campaign_id, sequence, id"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    wanted = fields.Integer("How many creators", default=3, help="0: as many as the budget buys.")
    size = fields.Selection(SIZES, default="any", required=True)
    is_own = fields.Boolean("The company's own creators", help="The company agrees the fee with them and pays them itself.")
    link_ids = fields.Many2many("kol.brand.creator", string="Chosen from its list")
    stage_ids = fields.One2many("kol.stage", "group_id")
    booking_ids = fields.One2many("kol.booking", "group_id")

    def _open_stages(self):
        return self.stage_ids.filtered(lambda s: not s.removed_on).sorted(lambda s: (s.start_date, s.id))


class KolStage(models.Model):
    _name = "kol.stage"
    _description = "A stage: what a group of creators posts, and when"
    _order = "start_date, id"

    group_id = fields.Many2one("kol.group", required=True, ondelete="cascade", index=True)
    campaign_id = fields.Many2one(related="group_id.campaign_id", store=True, index=True)
    name = fields.Char(required=True)
    make = fields.Selection([(key, names[0]) for key, names in makes.MAKES.items()], default="any", required=True)
    qty = fields.Integer("Posts from each creator", default=1, required=True)
    length = fields.Selection(list(makes.LENGTHS.items()), help="How long the videos are, or how many photos. Empty: the creator decides.")
    start_date = fields.Date("Post from", required=True)
    end_date = fields.Date("Post by", required=True)
    after_days = fields.Integer("Results asked, days after each post", default=7, required=True)
    send_days = fields.Integer("Days to send them", default=3, required=True)
    draft = fields.Boolean("The brand sees a draft first")
    words = fields.Text("What to say in this stage")
    booking_ids = fields.One2many("kol.booking", "stage_id")
    sold = fields.Boolean("Confirmed", readonly=True, help="Paid for, or started by a company with its own creators.")
    places = fields.Integer("Creators paid for", readonly=True)
    first_start = fields.Date("First day when it was paid", readonly=True)
    removed_on = fields.Date(readonly=True)
    told = fields.Boolean(readonly=True, help="The brand knows that every result is in.")

    @staticmethod
    def _whole(values, make):
        """What goes without saying for some kinds: a LIVE has a length, and a video that is handed over is looked at, never measured."""
        if make == "clip":
            values = {**values, "draft": True, "after_days": 1, "send_days": makes.LOOK}
        elif make == "live" and "length" in values and values["length"] not in makes.LONG["live"]:
            values = {**values, "length": "h1"}
        return values

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._whole({"length": False, **vals}, vals.get("make")) for vals in vals_list])

    def write(self, vals):
        for make, stages in self.grouped(lambda s: vals.get("make") or s.make).items():
            super(KolStage, stages).write(self._whole({**vals, "length": vals.get("length", stages[:1].length)} if "make" in vals else vals, make))
        return True

    def _says(self, qty=0):
        """'2 Instagram Stories', in the reader's language."""
        self.ensure_one()
        n = qty or self.qty
        if n == 1:
            return {"any": _("1 post"), "tiktok": _("1 TikTok video"), "reel": _("1 Instagram Reel"), "photo": _("1 Instagram photo post"), "story": _("1 Instagram Story"),
                    "note": _("1 XiaoHongShu note"), "youtube": _("1 YouTube video"), "short": _("1 YouTube Short"), "facebook": _("1 Facebook post"), "live": _("1 TikTok LIVE"), "clip": _("1 video for the brand to post")}[self.make]
        return {"any": _("%s posts", n), "tiktok": _("%s TikTok videos", n), "reel": _("%s Instagram Reels", n), "photo": _("%s Instagram photo posts", n), "story": _("%s Instagram Stories", n),
                "note": _("%s XiaoHongShu notes", n), "youtube": _("%s YouTube videos", n), "short": _("%s YouTube Shorts", n), "facebook": _("%s Facebook posts", n), "live": _("%s TikTok LIVEs", n), "clip": _("%s videos for the brand to post", n)}[self.make]

    def _how_long(self):
        """'30 to 60 seconds' or '3 to 5 photos', in the reader's language. Empty when the creator decides."""
        return {"s15": _("15 to 30 seconds"), "s30": _("30 to 60 seconds"), "s60": _("1 to 3 minutes"), "l3": _("3 to 8 minutes"), "l8": _("8 to 15 minutes"), "l15": _("Over 15 minutes"),
                "p1": _("1 photo"), "p3": _("3 to 5 photos"), "p6": _("6 to 10 photos"), "h1": _("1 hour"), "h2": _("2 hours"), "h3": _("3 hours")}.get(self.length or "", "")

    def _made(self, many=False):
        """What a brand reads one creator makes here: '2 TikTok LIVEs, 3 hours each'. `many`: the line is about several of them and says "each" itself."""
        return makes.says(self.make, self.qty) + (f", {self._how_long()}{' each' if self.qty > 1 and not many else ''}" if self.length else "")

    def _clip_says(self, topic, by=""):
        """What a creator hears about a video somebody else posts, when they ask about a post. Empty: the usual answer is right."""
        if not self or any(s.make != "clip" for s in self):
            return ""
        send = _("Send it on the job's page by %s. They post it, not you.", by) if by else _("You send the video on the job's page. They post it, not you.")
        return {"dates": send, "draft": send, "link": send, "results": _("No results needed. Nothing goes up on your account."), "stay": _("Nothing goes up on your account."),
                "ads": _("Yes. They may post it themselves, use it on their website and run it as an ad, for a year.")}.get(topic, "")

    def _all_say(self):
        """All of it in one line: '1 Instagram Reel, 3 posts'."""
        return ", ".join(same[:1]._says(sum(same.mapped("qty"))) for same in self.grouped("make").values())

    def _draft_by(self):
        """The day drafts are due: the brand has a few days to answer, and one is kept for the change. A video it posts itself is due when its stage ends."""
        return self.end_date if self.make == "clip" else self.start_date - timedelta(days=makes.LOOK + makes.FIX)

    def _results_by(self):
        """The day the last results of this stage should be in."""
        return self.end_date + timedelta(days=self.after_days + self.send_days)

    def _soonest(self):
        """The first day it can start: time to answer, for a parcel, and for a draft to be made and looked at."""
        days = self.campaign_id._lead_days() + makes.ahead(self.make, self.draft)
        return fields.Date.context_today(self) + timedelta(days=days)

    def _still_time(self):
        """Whether someone new could still say yes, get the product, have a draft seen and post before it ends."""
        days = 2 + (4 if self.campaign_id.delivery == "ship" else 0) + (makes.MADE if self.make == "clip" else makes.MADE + makes.FIX if self.draft else 0)
        return not self.removed_on and self.end_date >= fields.Date.context_today(self) + timedelta(days=days)

    def _begun(self):
        return self.start_date <= fields.Date.context_today(self)

    def _here(self):
        """The bookings of this stage that still count."""
        return self.campaign_id._all("booking_ids").filtered(lambda b: b.stage_id in self and b.state not in GONE)

    def _tally(self):
        """How far it is: {everyone, booked, posted, results}. Counted in creators."""
        self.ensure_one()
        here = self._here()
        return {"all": len(here), "booked": len(here.filtered(lambda b: b.state in ACCEPTED)), "posted": len(here.filtered(lambda b: b.post_ids or b.handed_on)),
                "results": len(here.filtered(lambda b: b.state in ("insights_ok", "billed", "paid")))}

    def _tell_when_done(self):
        """Every result of a stage is in: the brand hears it now, not when the whole campaign is over."""
        for stage in self.sudo().filtered(lambda s: s.sold and not s.told and not s.removed_on):
            campaign, here = stage.campaign_id, stage._here()
            if campaign.is_practice or here.filtered(lambda b: b.state in GOING):
                continue
            stage.told = True
            if not here or not campaign.stage_ids.filtered(lambda s, me=stage: s != me and not s.removed_on and s._here().filtered(lambda b: b.state in GOING)):
                continue  # it was the last one: the report is on its way
            views = sum(here.post_ids.mapped("at_views"))
            seen = _("%(views)s views from %(count)s, counted %(days)s days after each post.", views=f"{views:,}", count=stage._count(len(here.post_ids)), days=stage.after_days) if views else ""
            campaign.client_id._brand_tell(
                _("%s: the results are in", stage.name), _("Every creator has finished this part of %(name)s. %(seen)s", name=campaign.name, seen=seen), f"/brand/c/{campaign.id}")

    @staticmethod
    def _count(n):
        return "1 post" if n == 1 else f"{n} posts"


class KolBookingStage(models.Model):
    _inherit = "kol.booking"

    group_id = fields.Many2one("kol.group", ondelete="cascade", index=True)
    stage_id = fields.Many2one("kol.stage", ondelete="cascade", index=True)
    is_own = fields.Boolean("One of the company's own creators", compute="_compute_is_own", store=True, index=True)
    results_on = fields.Date("Results approved on", readonly=True, copy=False)
    opened = fields.Boolean("Told it's time to post", readonly=True, copy=False)
    nudges = fields.Integer("Times asked for the post", readonly=True, copy=False)

    @api.depends("campaign_id.is_own", "group_id.is_own")
    def _compute_is_own(self):
        for booking in self:
            booking.is_own = booking.campaign_id.is_own or booking.group_id.is_own

    # ------------------------------------------------------------ one creator, all their stages

    def _by_date(self):
        return self.sorted(lambda b: (b._from() or fields.Date.today(), b.stage_id.id, b.id))

    def _mine(self):
        """Everything this creator does on this campaign, first stage first. Without stages, just this booking."""
        self.ensure_one()
        if not self.stage_id:
            return self
        return self.campaign_id._all("booking_ids").filtered(lambda b: b.partner_id == self.partner_id and b.stage_id)._by_date()

    def _packs(self):
        """These bookings, those of one creator on one campaign together: they are offered, answered and handed back as one."""
        packs = {}
        for booking in self.filtered(lambda b: not b.is_sales):  # commission is money, not a job
            key = (booking.campaign_id.id, booking.partner_id.id) if booking.stage_id else booking.id
            packs[key] = packs.get(key, self.browse()) | booking
        return [pack._by_date() for pack in packs.values()]

    def _steps_done(self):
        """The row of marks on lists: one for each stage, or the four steps of a single post. [is-done, is-now or nothing]"""
        self.ensure_one()
        jobs = self._mine().filtered(lambda b: b.state not in GONE)
        if len(jobs) < 2:
            step = self._portal_step()
            return ["is-done" if i < step else "is-now" if i == step else "" for i in range(4)]
        finished = [b.state in ("insights_ok", "billed", "paid") for b in jobs]
        now = finished.index(False) if False in finished else -1
        return ["is-done" if done else "is-now" if i == now else "" for i, done in enumerate(finished)]

    def _next_job(self):
        """Of these bookings of one creator, the one to talk about: what comes next, or the last one when all is done."""
        going = self.filtered(lambda b: b.state in ("offered", "approved", "posted", "insights_due"))
        return (going.filtered(lambda b: b.state == "insights_due" and b.post_ids.filtered(lambda p: p._waits_for_creator())) or going or self._by_date()[-1:])[:1]

    def _packs_whole(self):
        """Everything the creators of these bookings do on their campaigns."""
        found = self.browse()
        for booking in self:
            found |= booking._mine().filtered(lambda b, me=booking: b.state == me.state)
        return found

    def _parcel_booking(self):
        """The booking that carries the delivery: one parcel for all their stages."""
        self.ensure_one()
        mine = self._mine()
        return mine.filtered(lambda b: b.ship_state and b.state not in GONE)[:1] or mine.filtered("ship_state")[:1] or self

    # ------------------------------------------------------------ dates

    def _from(self):
        """The first day this can be posted."""
        return self.stage_id.start_date or self.campaign_id.start_date

    def _by(self):
        """The last day it should be."""
        return self.stage_id.end_date or self.campaign_id.end_date

    @api.depends("stage_id.end_date", "stage_id.after_days", "stage_id.send_days", "results_on", "post_ids.due_on", "post_ids.official", "submission_ids.state")
    def _compute_dates(self):
        staged = self.filtered("stage_id")
        super(KolBookingStage, self - staged)._compute_dates()
        for booking in staged:
            planned = booking.stage_id._results_by()
            waiting = booking.post_ids.filtered(lambda p: p.asked_on and not p._settled())
            booking.insights_due_date = min(waiting.mapped("due_on")) if waiting else planned
            booking.payment_due_date = booking._pay_day(booking.results_on or max(planned, booking.insights_due_date))

    def _you_make(self):
        self.ensure_one()
        if self.stage_id and self.stage_id.make != "any":
            return self.stage_id._says(self.posts_expected)
        if self.stage_id and self.posts_expected > 1 and (self.deliverables or "1 post").startswith("1 "):
            return self.stage_id._says(self.posts_expected)
        return super()._you_make()

    def _job_name(self):
        """What emails and lists call it: the campaign, and the stage when they have several."""
        self.ensure_one()
        return f"{self.campaign_id.name}: {self.stage_id.name}" if self.stage_id and len(self._mine().filtered(lambda b: b.state not in GONE)) > 1 else self.campaign_id.name

    def _day(self, date, weekday=True):
        """A date the way it's written in the reader's language."""
        if (self.env.lang or "").startswith("zh"):
            return format_date(self.env, date, date_format="M月d日 EEE" if weekday else "M月d日")
        return format_date(self.env, date, date_format="EEE d MMM" if weekday else "d MMM")

    def _missing(self):
        """Posts still to come."""
        self.ensure_one()
        return 0 if self.handed_on else max(max(self.posts_expected, 1) - len(self.post_ids), 0)

    # ------------------------------------------------------------ what the calendar brings

    @api.model
    def _cron_stages(self):
        """Once an hour, but only in the daytime: whatever today's date means for each stage."""
        me = self.with_context(tz=TIMEZONE).sudo()
        if AWAKE[0] <= fields.Datetime.context_timestamp(me, fields.Datetime.now()).hour < AWAKE[1]:
            me._daytime()

    @api.model
    def _daytime(self):
        """What the calendar brings today, for every stage that is still going. models/drafts.py and models/changes.py add their own part."""
        one_by_one, today = self.env["kol.campaign"]._each, fields.Date.context_today(self)
        one_by_one(self.search([("stage_id", "!=", False), ("state", "in", ("approved", "posted", "insights_due"))]), lambda b: b._today())
        one_by_one(self.env["kol.stage"].search([("sold", "=", True), ("told", "=", False), ("removed_on", "=", False), ("start_date", "<", today)]), lambda s: s._tell_when_done())

    def _today(self):
        """One creator's stage today: time to post, a reminder, the end of it, or the day its results count."""
        self.ensure_one()
        booking, today = self.sudo(), fields.Date.context_today(self)
        if booking.state not in ("approved", "posted", "insights_due"):
            return
        if booking._missing():
            if today > booking._last_day():
                if not booking.is_own:
                    booking._settle_short() if booking.post_ids else booking._missed()
            elif today > booking._by():
                booking._ask_post(2, last_day=booking._last_day())
            elif today == booking._by() and booking.opened and booking._from() < today:
                booking._ask_post(1, closing=True)
            elif today >= booking._from() and not booking.opened and not booking.post_ids and booking._may_post():
                booking.opened = True
                booking._write_to("mail_template_kol_open")
        for post in booking.post_ids:
            post._today()

    def _may_post(self):
        """Filled in by models/drafts.py: with drafts, the brand has to have seen it."""
        return True

    def _write_to(self, template_xmlid, **context):
        """An email to the creator of each of these bookings."""
        template = self.env.ref(f"ittify_kol.{template_xmlid}", raise_if_not_found=False)
        for booking in self.sudo().filtered(lambda b: b.partner_id.email and not b.campaign_id.is_practice):
            if template:
                template.sudo().with_context(**context).send_mail(booking.id, force_send=False)

    def _ask_post(self, step, **context):
        """Two reminders at most: on the last day, and once more after it."""
        for booking in self.filtered(lambda b: b.nudges < step):
            booking.nudges = step
            booking._write_to("mail_template_post_reminder", **context)
            notes.post(booking, _("Asked for the post again."))

    def _settle_short(self):
        """Fewer posts than agreed when time ran out: those that came are paid, the rest of the money is the brand's again."""
        for booking in self.sudo():
            came, owed = len(booking.post_ids), booking.posts_expected
            if not 0 < came < owed or booking.is_own:
                continue
            fee, price = round(booking.agreed_fee * came / owed, 2), round(booking.client_price * came / owed, 2)
            booking.with_context(kol_unlock=True).write({"posts_expected": came, "agreed_fee": fee, "proposed_rate": fee, "client_price": price, "deliverables": makes.says(booking.stage_id.make, came)})
            notes.post(booking, _("%(came)s of %(owed)s posts came in time, so this stage pays %(fee)s.", came=came, owed=owed, fee=f"{fee:,.2f}"))
            booking._write_to("mail_template_kol_short", owed=owed)
            booking.campaign_id._fill_or_refund()
            booking._check_insights_complete()

    def _given_up(self):
        """The report doesn't wait for this one any longer."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        if self.is_own and (not self.partner_id.user_ids or self.state in ("approved", "offered")):
            return self._last_day() < today
        return self.state == "insights_due" and bool(self.insights_due_date) and self.insights_due_date + timedelta(days=3) < today

    def _results_in(self):
        """Called when a booking's results are complete."""
        self.filtered(lambda b: not b.results_on).write({"results_on": fields.Date.context_today(self)})
        self.stage_id._tell_when_done()


class KolPostStage(models.Model):
    _inherit = "kol.post"

    ask_on = fields.Date("Results asked on", compute="_compute_ask_on", store=True, index=True, help="A set number of days after this post went up, so every post of a stage is measured at the same age.")
    asked_on = fields.Date(readonly=True, copy=False)
    due_on = fields.Date("Results due", readonly=True, copy=False)
    asked_again = fields.Integer("Reminders for the results", readonly=True, copy=False)
    at_views = fields.Integer("Views on the results day", readonly=True, copy=False)
    at_engagements = fields.Integer("Engagements on the results day", readonly=True, copy=False)

    @api.depends("posted_on", "booking_id.stage_id.after_days")
    def _compute_ask_on(self):
        for post in self:
            stage = post.booking_id.stage_id
            post.ask_on = post.posted_on + timedelta(days=stage.after_days) if stage and post.posted_on else False

    def _settled(self):
        """Its results are in: read from the platform itself, or from a screenshot that passed."""
        self.ensure_one()
        return self.official or bool(self.booking_id.submission_ids.filtered(lambda s: s.post_id == self and s.state == "approved"))

    def _waits_for_creator(self):
        """Asked for, and nothing sent yet or sent back."""
        self.ensure_one()
        return bool(self.asked_on) and not self._settled() and not self.booking_id.submission_ids.filtered(lambda s: s.post_id == self and s.state in ("new", "review"))

    def _today(self):
        """Ask for this post's results on its day, and remind twice: when they're due and two days later."""
        self.ensure_one()
        post, today = self.sudo(), fields.Date.context_today(self)
        if not post.ask_on or post.ask_on > today:
            return
        if not post.asked_on:
            post.write({"asked_on": today, "due_on": today + timedelta(days=post.booking_id.stage_id.send_days)})
            if post.booking_id.campaign_id.is_practice:
                post._results_day()
            else:  # reading its numbers can be slow, so a job does it
                post.with_delay(priority=8, description=f"Results day of {post.url}")._results_day()
        elif post._waits_for_creator():
            step = 2 if today >= post.due_on + timedelta(days=2) else 1 if today >= post.due_on else 0
            if post.asked_again < step:
                post.asked_again = step
                post.booking_id._send_insight_request()
            elif today > post.due_on + timedelta(days=3) and not post.booking_id.activity_ids and not post.booking_id.is_own:
                post.booking_id.activity_schedule("mail.mail_activity_data_todo", summary=_("Insights overdue"), note=_("%s has not submitted approved screenshots.", post.partner_id.name),
                                                  user_id=(post.campaign_id.user_id or self.env.ref("base.user_admin")).id)

    def _results_day(self):
        """This is the day the post is measured on. Its public numbers are read, and the creator is asked for what only they can see."""
        self.ensure_one()
        post = self.sudo().exists()
        booking = post.booking_id
        if not post or booking.state not in ("posted", "insights_due"):
            return
        if not booking.campaign_id.is_practice:
            post._track(exact=True)
        post._keep_day()
        if booking.state == "posted":
            booking.state = "insights_due"
        booking._check_insights_complete()
        if booking.state == "insights_due" and post._waits_for_creator():
            booking._send_insight_request()

    def _keep_day(self, seen=None):
        """Remember its numbers at this age: what a screenshot said comes before what the public can see."""
        for post in self:
            got = {field: (seen or {}).get(field) or post[field] or 0 for field in ("views", "likes", "comments", "shares", "saves")}
            post.write({"at_views": got["views"], "at_engagements": got["likes"] + got["comments"] + got["shares"] + got["saves"]})


class KolCampaignStages(models.Model):
    _inherit = "kol.campaign"

    group_ids = fields.One2many("kol.group", "campaign_id")
    stage_ids = fields.One2many("kol.stage", "campaign_id")
    designing = fields.Boolean("Calendar not finished", copy=False, help="The brand is still drawing its calendar, so nobody has been looked for.")

    def _staged(self):
        """Campaigns whose calendar has stages."""
        return self.filtered("group_ids")

    def _sync_dates(self):
        """A campaign runs from its first stage to its last. Stages nobody does any more don't count once it's paid."""
        for campaign in self._staged().filtered(lambda c: not c.cancelled_on):
            stages = campaign.stage_ids.filtered(lambda s: not s.removed_on)
            if campaign.state != "draft":
                stages = stages.filtered(lambda s: s.sold and s._here()) or stages.filtered("sold")
            if stages:
                start, end = min(stages.mapped("start_date")), max(stages.mapped("end_date"))
                if (start, end) != (campaign.start_date, campaign.end_date):
                    campaign.write({"start_date": start, "end_date": end})

    def _results_by(self):
        """The day the last results should be in."""
        self.ensure_one()
        stages = self.stage_ids.filtered(lambda s: not s.removed_on and (s.sold or self.state == "draft"))
        return max((s._results_by() for s in stages), default=self.end_date + timedelta(days=7) if self.end_date else False)

    # ------------------------------------------------------------ the campaign follows its stages

    def _start_on_date(self):
        if not self.group_ids:
            return super()._start_on_date()
        today = fields.Date.context_today(self)
        live, asked = self.booking_ids.filtered(lambda b: b.state in ACCEPTED), self.booking_ids.filtered(lambda b: b.state in OPEN_OFFER)
        if live:
            if min(b._from() for b in live) <= today:
                self.action_start()
                self._notify_brand("mail_template_brand_live")
        elif not asked:
            self._refund_free_money(_("no creator accepted"))
            self.state = "done"
        return None

    def action_end(self):
        """With stages nothing happens all at once at the end: every post already has its own day for results."""
        staged = self._staged()
        super(KolCampaignStages, self - staged).action_end()
        staged._require_state("running")
        staged.write({"state": "insights"})

    def _finish_on_date(self):
        if not self.group_ids:
            return super()._finish_on_date()
        if self.booking_ids.filtered(lambda b: b.state in ("offered", "approved", "posted", "insights_due") and not b._given_up()):
            return None
        if not self.booking_ids.filtered(lambda b: b.state in ACCEPTED and (b.post_ids or b.handed_on)):
            self.state = "done"  # nobody posted, so there is nothing to report
            return None
        self.action_mark_reported()
        if self._only_clips():
            self.client_id._brand_tell(_("Your videos are in"), _("Every video for %s is yours to post. Download them within 90 days.", self.name), f"/brand/c/{self.id}#videos")
        else:
            self._notify_brand("mail_template_brand_report")
        return None

    def _only_clips(self):
        """Nothing goes up on this one, so there is nothing to report: the videos are what the brand gets."""
        self.ensure_one()
        stages = self.stage_ids.filtered(lambda s: not s.removed_on)
        return bool(stages) and all(s.make == "clip" for s in stages)

    def action_mark_reported(self):
        result = super().action_mark_reported()
        for campaign in self._staged():  # stages are paid one by one, so everyone may have their money already
            if all(b.state in ("paid",) + GONE for b in campaign.booking_ids):
                campaign.state = "done"
        return result

    def _dates_text(self, start, end):
        """'10 Jan', '10 to 14 Jan', '30 Jan to 4 Feb'"""
        if start == end:
            return format_date(self.env, start, date_format="d MMM")
        same = (start.year, start.month) == (end.year, end.month)
        return f"{format_date(self.env, start, date_format='d' if same else 'd MMM')} to {format_date(self.env, end, date_format='d MMM')}"
