"""What a price is for, besides the post itself: how long it stays up, no posts for a competitor meanwhile, and the views a brand can count on.

Posts stay up for 30 days unless a brand asks for longer. They are looked at until then. When one isn't there on two days in a row its creator hears it first and can put it back or
give the new link; three days later the team and the brand hear it too, and the payment waits.

A brand that wants to can pay by views. Every creator's promise is a share of what their posts usually get, fixed with the offer. Short on the results day, a post gets a second week
and the higher number counts. What is still missing comes off the price, for the creator and for the brand alike, down to a floor. Nobody can promise what can't be counted from
outside (Stories, photos, XiaoHongShu, Facebook), so there the price is fixed.
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, links, makes, notes, words

STAYS = (30, 90, 365)   # days a post stays up, to choose from
QUIETS = (14, 30, 60)   # days without a competitor
COUNTED = ("tiktok", "instagram", "youtube")  # where anybody can see how often a post was watched
AGAIN = 7               # days a post gets on top when it's short of its views
BACK = 3                # days to put a post back
WORKING = ("offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")


class KolCampaignPromise(models.Model):
    _inherit = "kol.campaign"

    stay_days = fields.Integer("Days its posts stay up", default=30)
    quiet_days = fields.Integer("Days without a competitor", help="No posts for another brand of the same kind, from the first post until this long after the last one.")
    quiet_percent = fields.Float("What staying away from competitors adds to each price, %", readonly=True)
    pay_by = fields.Selection([("post", "The same price, whatever a post gets"), ("views", "Less when a post gets fewer views than promised")], "Price", default="post", required=True)
    views_share = fields.Float("Views promised, % of what's usual", readonly=True, help="Kept from the day the brand chose it, so a new rule in Settings doesn't change a deal.")
    views_floor = fields.Float("The least that is paid, %", readonly=True)

    @api.model
    def _quiet_prices(self):
        """[(days, what it adds in %)] to choose from."""
        extra = config.get_float(self.env, "quiet_extra", 20.0)
        return [(days, float(round(extra * days / 30))) for days in QUIETS]

    @api.model
    def _deal_choice(self, typed, own=False):
        """What a form or an app said about all this, as values for the campaign. A company agrees the fee with its own creators itself."""
        def one(name, allowed, usual):
            value = str(typed.get(name) or "")
            return int(value) if value in map(str, allowed) else usual
        quiet, by_views = one("quiet", QUIETS, 0), typed.get("pay_by") == "views" and not own
        return {"stay_days": one("stay", STAYS, 30), "quiet_days": quiet, "quiet_percent": 0.0 if own else dict(self._quiet_prices()).get(quiet, 0.0), "pay_by": "views" if by_views else "post",
                "views_share": config.get_float(self.env, "views_share", 80.0) if by_views else 0.0, "views_floor": config.get_float(self.env, "views_floor", 60.0) if by_views else 0.0}

    def _keep_deal(self, values):
        """Rules that changed in Settings meanwhile don't change what this campaign chose before."""
        self.ensure_one()
        for name, kept in (("ad_days", ("ad_percent",)), ("quiet_days", ("quiet_percent",)), ("pay_by", ("views_share", "views_floor"))):
            if values.get(name) == self[name]:
                for key in kept:
                    values.pop(key, None)
        return values

    def _with_ads(self, price, make="any"):
        """Staying away from competitors is part of the price, like running a post as an ad."""
        price = super()._with_ads(price, make)
        return float(round(price * (1 + self.quiet_percent / 100.0))) if price and self.quiet_days and self.quiet_percent else price

    # ------------------------------------------------------------ no two brands of a kind at the same time

    def _main_niche(self):
        """What it's about first: the topic its words point at, or the first one that says something."""
        self.ensure_one()
        niches = self.with_context(lang="en_US").niche_ids
        names = words.niches(self.product_name or self.name, self.brief, niches.mapped("name"))
        return niches.filtered(lambda n: n.name == names[0])[:1] if names else niches.filtered(lambda n: n.name != "Lifestyle")[:1] or niches[:1]

    def _busy_with(self, job):
        """Whether this job of a creator and this campaign can't go together: one of the two asks for no competitors, and they'd overlap."""
        self.ensure_one()
        other = job.campaign_id
        if other == self or not (self.quiet_days or other.quiet_days) or job.state not in WORKING or other.is_practice or not self.start_date or not job._by():
            return False
        kind = self._main_niche()
        if not kind or other._main_niche() != kind or other._house().strip().lower() == self._house().strip().lower():
            return False
        mine, theirs = (self.start_date, (self.end_date or self.start_date) + timedelta(days=self.quiet_days)), (job._from(), job._by() + timedelta(days=other.quiet_days))
        return mine[0] <= theirs[1] and theirs[0] <= mine[1]

    def _busy_people(self):
        """Who can't do this one because of a job for another brand of the same kind. Read at once, for a whole roster."""
        self.ensure_one()
        if not self.niche_ids or not self.start_date or self.is_own:
            return self.env["res.partner"]
        near = [("state", "in", WORKING), ("campaign_id", "!=", self.id), ("campaign_id.is_practice", "=", False), ("campaign_id.niche_ids", "in", self._main_niche().ids),
                ("campaign_id.end_date", ">=", self.start_date - timedelta(days=max(QUIETS)))]
        if not self.quiet_days:
            near.append(("campaign_id.quiet_days", ">", 0))
        return self.env["kol.booking"].sudo().search(near).filtered(lambda b: self._busy_with(b)).partner_id

    def _fitting(self, taken):
        busy = self._busy_people()
        return [(partner, weight) for partner, weight in super()._fitting(taken) if partner not in busy]

    def _suits(self, partner):
        if any(self._busy_with(job) for job in partner.sudo().kol_booking_ids if self.quiet_days or job.campaign_id.quiet_days):
            return None
        return super()._suits(partner)

    # ------------------------------------------------------------ what a brand reads about it

    def _promised(self):
        """The views all creators on the plan promise together. 0 when the price is fixed."""
        self.ensure_one()
        return sum(b._promise() for b in self._all("booking_ids").filtered(lambda b: b.state not in ("cancelled", "declined"))) if self.pay_by == "views" else 0


class KolBookingPromise(models.Model):
    _inherit = "kol.booking"

    promised_views = fields.Integer("Views promised", readonly=True, copy=False)
    views_again_on = fields.Date("Views counted again on", readonly=True, copy=False)
    views_done = fields.Boolean("Views counted", readonly=True, copy=False)
    views_got = fields.Integer("Views it was paid for", readonly=True, copy=False)
    views_cut = fields.Monetary("Taken off the fee for missing views", readonly=True, copy=False)

    def _promise_now(self):
        """A share of what this creator's posts usually get, rounded down. Nothing where nobody can count them."""
        self.ensure_one()
        campaign = self.campaign_id
        if campaign.pay_by != "views" or self.is_own or self.account_id.platform not in COUNTED:
            return 0
        views = int(self._expected_views() * campaign.views_share / 100.0)
        step = 10 ** max(len(str(views)) - 2, 0)
        return views // step * step

    def _promise(self):
        """The views this price is for. Fixed when the offer goes out."""
        self.ensure_one()
        return self.promised_views or self._promise_now()

    def write(self, vals):
        result = super().write(vals)
        if vals.get("state") == "offered" or vals.get("fee_locked"):
            for booking in self.filtered(lambda b: b.campaign_id.pay_by == "views" and (vals.get("state") == "offered" or not b.promised_views)):
                booking.promised_views = booking._promise_now()
        return result

    def _quiet_part(self):
        """What of the fee is for staying away from competitors."""
        self.ensure_one()
        extra = self.campaign_id.quiet_percent / 100.0 if self.campaign_id.quiet_days and not self.is_own else 0.0
        return round((self.agreed_fee if self.fee_locked else self.proposed_rate) * extra / (1 + extra), 2)

    def _quiet_until(self):
        """The day a creator can work for a competitor again."""
        self.ensure_one()
        campaign, jobs = self.campaign_id, self._mine().filtered(lambda b: b.state in WORKING) or self
        last = max([p.posted_on for p in jobs.post_ids if p.posted_on] + [b._by() for b in jobs if b._missing() and b._by()], default=self._by())
        return last + timedelta(days=campaign.quiet_days) if campaign.quiet_days and last else False

    # ------------------------------------------------------------ paying by views

    def _create_bill(self):
        self.ensure_one()
        return super()._create_bill() if self._views_settled() else None

    def _views_settled(self):
        """Whether the price is final: the views are there, nobody could count them, or what was missing is off it."""
        self.ensure_one()
        job, today = self.sudo(), fields.Date.context_today(self)
        if not job.promised_views or job.views_done or job.is_own:
            return True
        posts, again = job.post_ids, job.views_again_on
        got = sum(max(p.at_views or 0, (p.views or 0) if again else 0) for p in posts)
        if not posts or not all(p.at_views for p in posts):  # nobody loses money over a number nobody has
            job.views_done = True
            notes.post(job, _("The views couldn't be counted, so the whole fee stands."))
        elif got >= job.promised_views:
            job.write({"views_done": True, "views_got": got})
        elif job.campaign_id.is_practice or again and today >= again + timedelta(days=2):
            job._views_short(got)
        elif not again:
            job.views_again_on = today + timedelta(days=AGAIN)
            notes.post(job, _("%(got)s of %(goal)s views on the results day. They're counted again on %(day)s.", got=f"{got:,}", goal=f"{job.promised_views:,}", day=fields.Date.to_string(job.views_again_on)))
            job._write_to("mail_template_kol_views", again=True, got=got)
        return job.views_done

    def _views_again(self):
        """The second look, in a job: reading a post can be slow."""
        for job in self.sudo().exists().filtered(lambda b: b.state == "insights_ok" and not b.views_done and b.views_again_on):
            for post in job.post_ids:
                post._track(exact=True)
            got = sum(max(p.at_views or 0, p.views or 0) for p in job.post_ids)
            if got >= job.promised_views:
                job.write({"views_done": True, "views_got": got})
            else:
                job._views_short(got)
            job.results_on = fields.Date.context_today(self)  # the days until the pay day count from here
            job._create_bill()

    def _views_short(self, got):
        """Fewer views than promised: the creator is paid for what came, the brand pays that much less."""
        self.ensure_one()
        campaign, goal, name = self.campaign_id, self.promised_views, self.partner_id.name
        share = min(1.0, max(campaign.views_floor / 100.0, got / goal))
        fee, price = round(self.agreed_fee * share, 2), round(self.client_price * share, 2)
        cut, back = self.agreed_fee - fee, self.client_price - price
        self.with_context(kol_unlock=True).write({"agreed_fee": fee, "proposed_rate": fee, "client_price": price, "views_done": True, "views_got": got, "views_cut": cut})
        notes.post(self, _("%(got)s views, and %(goal)s were promised. The fee is %(fee)s now.", got=f"{got:,}", goal=f"{goal:,}", fee=f"{fee:,.2f}"))
        self._write_to("mail_template_kol_views", got=got)
        if campaign.is_practice:
            return
        if campaign.is_self_serve:
            campaign.client_id.commercial_partner_id._brand_tell(
                _("Fewer views than promised, so you pay less"), _("%(who)s got %(got)s of the %(goal)s views promised for %(name)s. RM %(back)s goes back to you.", who=name, got=f"{got:,}", goal=f"{goal:,}",
                                                                   name=campaign.name, back=f"{back:,.2f}"), f"/brand/c/{campaign.id}")
            campaign._refund_free_money(_("%s got fewer views than promised", name))
        else:
            campaign.activity_schedule("mail.mail_activity_data_todo", summary=_("Fewer views than promised"), user_id=(campaign.user_id or self.env.ref("base.user_admin")).id,
                                       note=_("%(who)s: the client pays RM %(back)s less.", who=name, back=f"{back:,.2f}"))

    # ------------------------------------------------------------ what stops a payment

    def _payout_block(self):
        stop = super()._payout_block()
        if not stop and self.post_ids.filtered(lambda p: p.gone_on and not p.gone_ok):
            return _("their post isn't up any more.")
        return stop

    @api.model
    def _daytime(self):
        """The second look at views, and posts that didn't come back."""
        result = super()._daytime()
        today, each = fields.Date.context_today(self), self.env["kol.campaign"]._each
        real = [("campaign_id.is_practice", "=", False)]
        for job in self.search(real + [("state", "=", "insights_ok"), ("views_done", "=", False), ("views_again_on", "=", today)]):
            job.with_delay(priority=9, identity_key=f"views {job.id}", description=f"Second look at the views of {job.partner_id.name}")._views_again()
        each(self.env["kol.post"].search(real + [("gone_on", "!=", False), ("gone_ok", "=", False), ("gone_told", "=", False), ("gone_on", "<=", today - timedelta(days=BACK))]), lambda p: p._still_gone())
        return result


class KolPostPromise(models.Model):
    _inherit = "kol.post"

    stay_until = fields.Date("Stays up until", compute="_compute_stay_until", store=True)
    gone_on = fields.Date("Gone since", readonly=True, copy=False, index=True)
    gone_ok = fields.Boolean("Gone, and that's fine", readonly=True, copy=False)
    gone_told = fields.Boolean(readonly=True, copy=False, help="The team and the brand know.")

    @api.depends("posted_on", "content_format", "campaign_id.stay_days")
    def _compute_stay_until(self):
        for post in self:
            post.stay_until = post.posted_on + timedelta(days=post.campaign_id.stay_days or 30) if post.posted_on and post.content_format != "story" else False

    def _track(self, exact=False):
        seen = super()._track(exact)
        post, today = self.sudo(), fields.Date.context_today(self)
        if post.gone_on and not post.missing_since and seen:
            post.write({"gone_on": False, "gone_ok": False, "gone_told": False})
            notes.post(post.booking_id, _("The post is up again: %s", post.url))
        elif post.missing_since and post.missing_since < today and not post.gone_on and post.stay_until and post.stay_until >= today:
            post.gone_on = today
            notes.post(post.booking_id, _("The post isn't there any more: %s", post.url))
            post.booking_id._write_to("mail_template_kol_gone", back_by=today + timedelta(days=BACK))
        return seen

    def _still_gone(self):
        """Nobody put it back. The team decides what happens to the payment, and the brand knows that we saw it."""
        self.ensure_one()
        post, campaign = self.sudo(), self.campaign_id
        post.gone_told = True
        post.booking_id.activity_schedule("mail.mail_activity_data_todo", summary=_("A post came down"), user_id=(campaign.user_id or self.env.ref("base.user_admin")).id,
                                          note=_("%(who)s's post isn't up any more, and it was meant to stay until %(day)s. %(url)s", who=post.partner_id.name, day=fields.Date.to_string(post.stay_until), url=post.url))
        if campaign.is_self_serve:
            campaign.client_id.commercial_partner_id._brand_tell(_("A post came down"), _("%(who)s's post for %(name)s isn't up any more. Our team is on it, and you hear from us.", who=post.partner_id.name, name=campaign.name),
                                                                 f"/brand/c/{campaign.id}")

    def _gone_fine(self):
        """A person looked at it: they don't have to put it back."""
        for post in self.sudo().filtered("gone_on"):
            post.gone_ok = True
            notes.post(post.booking_id, _("%s said it's fine that the post came down.", self.env.user.name))

    def _moved_to(self, text):
        """The creator put it up again under another address."""
        self.ensure_one()
        post, link = self.sudo(), links.find(text)
        found = links.post(links.expand(link)) if link else None
        if not post.gone_on or not found:
            raise UserError(_("That link doesn't open a post. Open the post itself, tap Share, then Copy link."))
        if found["platform"] != post.platform:
            raise UserError(_("It has to be on the same platform as before."))
        twin = self.env["kol.post"].sudo().search([("url", "=", found["url"]), ("id", "!=", post.id)], limit=1)
        if twin or found["url"] == post.url:
            raise UserError(_("That's the link we have already.") if not twin else _("This post is already used for another campaign. Each campaign needs its own post."))
        notes.post(post.booking_id, _("The post moved from %(old)s to %(new)s.", old=post.url, new=found["url"]))
        post.write({"url": found["url"], "external_id": found["id"] or False, "missing_since": False, "gone_on": False, "gone_ok": False, "gone_told": False, "odd": False, "odd_ok": False})
        if found["who"]:
            post._look(*(("", found["who"]) if found["platform"] == "xhs" else (found["who"], "")))
        if found["platform"] != "facebook":
            post.with_delay(priority=10, description=f"First read of {found['url']}")._track()

    @api.model
    def _cron_track_posts(self):
        """Between the days that count, and until the last day a post has to stay up, it's enough to see once a week that it's there. A post that wasn't is looked at every day."""
        result, today = super()._cron_track_posts(), fields.Date.context_today(self)
        up = self.search([("stay_until", ">=", today), ("platform", "!=", "facebook"), ("campaign_id.is_practice", "=", False), ("campaign_id.state", "not in", ("running", "insights")), ("partner_id.kol_closed_on", "=", False)])
        for post in up.filtered(lambda p: p.missing_since or (today - p.posted_on).days % 7 == 0):
            if not post.last_tracked or fields.Datetime.context_timestamp(self, post.last_tracked).date() < today:
                post.with_delay(priority=22, identity_key=f"up {post.id} {today}", description=f"Is it still up? {post.url}")._track()
        return result
