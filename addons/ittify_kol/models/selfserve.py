"""The self-serve brand channel.

A brand signs up, describes its product, budget and dates, and gets an AI-built plan of creators from the roster.
It pays the plan online (models/money.py). Each creator then gets an offer in the KOL portal and accepts or declines.
A decline is replaced by the next best creator who fits the money left; if none fits, that money is refunded.
From then on the campaign runs itself: it starts and ends on its dates, collects insights and sends the report.
"""
import logging
import string
import time
from datetime import timedelta

from odoo.addons.queue_job.job import identity_exact

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

from ..services import ai, config, makes, mix, notes, words
from .reference import TIMEZONE

_logger = logging.getLogger(__name__)

OBJECTIVES = [("awareness", "Get seen by as many people as possible"),
              ("engagement", "Get people talking and saving"),
              ("traffic", "Send people to my shop or website")]
OPEN_OFFER = ("offered",)
COMMITTED = ("shortlisted", "proposed", "offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")
ACCEPTED = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
PLAN_MINUTES = 3  # how long the page waits for Claude before it builds the plan without
UNSEEN = 10  # XiaoHongShu shows no views. We count ten for each like, comment, share or save: on the low side, so nobody is oversold
REACTING = 0.03  # and where reactions aren't known yet, three viewers in a hundred
SPREAD = 0.94  # ten times the views counts for 8.7 times as much: for the same money, more creators are safer than one big one
POOR_FIT = 35  # below this, Claude says the creator doesn't suit the brief, and they aren't booked
OFF_NICHE = 0.35  # someone outside the brief's niches has to be about three times the value to be picked
UNREAD = 0.5  # once Claude has read about some creators, the others need to be twice the value
_ESTIMATE = {}  # (database, what) -> (time, answer); the public estimate reads this, not the roster


class ResPartnerBrand(models.Model):
    _inherit = "res.partner"

    is_brand = fields.Boolean("Self-serve brand", index=True,
                              help="A company that signed up to buy campaigns online.")


class KolCampaignSelfServe(models.Model):
    _inherit = "kol.campaign"

    is_self_serve = fields.Boolean("Self-serve", index=True, readonly=True)
    product_name = fields.Char("Product")
    product_url = fields.Char("Product link")
    objective = fields.Selection(OBJECTIVES, default="awareness")
    plan_summary = fields.Text("Plan summary", help="Written by the AI for the brand.")
    planning = fields.Datetime(copy=False, help="Set while a job builds the plan; the brand's page waits for it.")
    niches_by = fields.Selection([("brand", "The brand"), ("ai", "Claude, from the brief"), ("words", "Words in the brief")], string="Niches chosen by", readonly=True, copy=False)
    payment_state = fields.Selection([
        ("unpaid", "Not paid"), ("pending", "Payment started"), ("paid", "Paid"),
        ("partly_refunded", "Paid, part refunded"), ("refunded", "Refunded"),
    ], default="unpaid", tracking=True, readonly=True)
    stripe_session_id = fields.Char(readonly=True, copy=False, groups="ittify_kol.group_kol_staff")
    stripe_payment_intent = fields.Char(readonly=True, copy=False, groups="ittify_kol.group_kol_staff")
    amount_paid = fields.Monetary(readonly=True, copy=False)
    amount_refunded = fields.Monetary(readonly=True, copy=False)
    paid_at = fields.Datetime(readonly=True, copy=False)
    amount_committed = fields.Monetary("Committed to creators", compute="_compute_committed")
    amount_free = fields.Monetary("Paid but not yet placed", compute="_compute_committed")
    est_views = fields.Integer("Expected views", compute="_compute_committed")

    @api.depends("state", "booking_ids.state", "booking_ids.client_price", "amount_paid", "amount_refunded")
    def _compute_committed(self):
        for campaign in self:
            live = campaign._counted().filtered(lambda b: b.state in COMMITTED)
            campaign.amount_committed = sum(live.mapped("client_price"))
            campaign.amount_free = max(0.0, campaign.amount_paid - campaign.amount_refunded - campaign.amount_committed) \
                if campaign.amount_paid else 0.0
            campaign.est_views = sum(b._expected_views() for b in campaign._all("booking_ids").filtered(
                lambda b, paid=campaign.amount_paid: b.state in COMMITTED and not (paid and b.state == "shortlisted")))  # not a stage that was added and isn't paid yet

    # ------------------------------------------------------------ planning

    def _candidate_domain(self):
        """A brand can only book people on the roster who have a price, and an email for the offer."""
        domain = super()._candidate_domain()
        if self.is_self_serve and not self.is_practice:
            domain += [("kol_stage", "!=", "prospect"), ("email", "!=", False), ("kol_rate_ids.price", ">", 0)]
        return domain

    def _terms(self, partner):
        """(account, price, what they make) this campaign would book the creator on. The price is 0 when they have none on that platform."""
        account = self._main_account(partner)
        rate = self._rates(partner).get(account.platform)
        return account, self._with_ads(rate.price) if rate else 0.0, (rate.content_format if rate else "") or ""

    def _read_brief_with_ai(self):
        """Let the AI pick niches, languages and audience from the brand's description. Optional: skipped without a key."""
        self.ensure_one()
        if not config.get(self.env, "anthropic_api_key") or self.env.context.get("kol_no_ai"):
            return False
        env = self.env
        try:
            result = ai.read_brief(env, self.product_name or self.name, self.brief or "", self.objective,
                                   env["kol.niche"].search([]).mapped("name"),
                                   env["kol.language"].search([]).mapped("name"))
        except ai.AIError as exc:
            _logger.warning("Brief reading failed for campaign %s: %s", self.id, exc)
            return False
        niches = env["kol.niche"].search([("name", "in", result.get("niches") or [])])
        languages = env["kol.language"].search([("name", "in", result.get("languages") or [])])
        values = {"plan_summary": str(result.get("summary") or "")[:600]}
        if niches and not self.niche_ids:
            values.update(niche_ids=[(6, 0, niches.ids)], niches_by="ai")
        if languages and not self.language_ids:
            values["language_ids"] = [(6, 0, languages.ids)]
        if result.get("location") and not self.target_location:
            values["target_location"] = str(result["location"])[:80]
        if result.get("teaser") and not self.teaser:
            said = self._nameless(str(result["teaser"])[:90])
            values["teaser"] = said if words.GAP not in said else False
        if isinstance(result.get("sensitive"), list):
            values["touchy_ids"] = [(4, k.id) for k in env["kol.touchy"].sudo().search([("code", "in", [str(c) for c in result["sensitive"]])])]
        self.write(values)
        return True

    @api.model
    def _brings(self, objective, followers, views, engagement):
        """What one post should bring, for comparing creators: views, or people reacting when that's what the brand is after."""
        reactions = (followers or 0) * (engagement or 0.0) / 100.0
        views = views or reactions * UNSEEN
        return ((reactions or views * REACTING) if objective == "engagement" else views) ** SPREAD

    def _worth(self, partner, account, make="any"):
        """What one post on this account should bring this brand. Proved accounts come first when the numbers are close."""
        if make in makes.SEEN:  # nobody outside can see how many people look at a Story, a LIVE or a photo, so this goes by the followers
            brings = self._brings(self.objective, 0, account.followers * makes.SEEN[make], 0 if make in makes.OVER else account.engagement_rate)
        else:
            brings = self._brings(self.objective, account.followers, account.median_views, account.engagement_rate)
        return brings * (1.1 if account.verified_by else 1.0)

    def _offers(self, partner):
        """[(account, price, what they make)]: every way this campaign could book them for a post. Someone with only a price for a Story or a LIVE isn't
        planned by itself: we don't know how many people see those."""
        wanted = set(self.platform_ids.mapped("code"))
        rates = {code: rate for code, rate in self._rates(partner).items() if (not wanted or code in wanted) and not rate.apart}
        return [(a, self._with_ads(rates[a.platform].price), rates[a.platform].content_format or "") for a in partner.kol_account_ids if a.platform in rates]

    def _fitting(self, taken):
        """[(creator, how well they suit the brief, 0 to 1)]: everyone who can still be booked for it."""
        cache, found = self.match_cache or {}, []
        read = any(isinstance(hit.get("fit"), (int, float)) for hit in cache.values())
        for partner in self.env["res.partner"].browse([int(k) for k in cache]).exists() - taken:
            hit = cache[str(partner.id)]
            if not partner.email or partner.kol_stage == "prospect" or not (partner.active or self.is_practice):
                continue
            weight = (hit.get("score") or 0) / 100.0
            if isinstance(hit.get("fit"), (int, float)):
                if hit["fit"] < POOR_FIT:
                    continue
            elif read:
                weight *= UNREAD
            elif self.niche_ids and not (partner.kol_niche_ids & self.niche_ids or self._keen(partner)):
                weight *= OFF_NICHE
            found.append((partner, weight))
        return found

    def _options(self, taken):
        """Everyone who fits, once for each account, the way services/mix.py wants them: (worth, price, who, account, fee, what they call it)."""
        marked = self.env["kol.booking"]._with_markup
        found = [(weight * self._worth(partner, account), marked(fee), partner.id, account, fee, kind) for partner, weight in self._fitting(taken) for account, fee, kind in self._offers(partner)]
        return [option for option in found if option[0] > 0]

    def _keen(self, partner):
        """Filled in by models/deals.py: they asked for this job themselves."""
        return False

    def _book(self, option):
        """Put a creator on this campaign at their price. Nothing is offered yet."""
        _worth, price, partner_id, account, fee, kind = option
        hit = (self.match_cache or {}).get(str(partner_id)) or {}
        return self.env["kol.booking"].sudo().create({
            "campaign_id": self.id, "partner_id": partner_id, "account_id": account.id, "proposed_rate": fee, "client_price": price,
            "deliverables": self.env["kol.rate"]._one(account.platform, kind), "match_score": hit.get("score") or 0, "match_reason": hit.get("reason") or "",
            "match_concerns": hit.get("concerns") or "", "state": "shortlisted"})

    def _build_plan(self, keep=None):
        """Put together the creators who bring the most for this budget, keeping any already on the plan. Nothing is offered yet."""
        self.ensure_one()
        self._require_state("draft")
        if not self.budget:
            raise UserError(_("Set a budget first."))
        keep = keep if keep is not None else self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        (self.booking_ids.filtered(lambda b: b.state == "shortlisted") - keep).unlink()
        self._rank_roster(explain=False)
        if self.group_ids:
            return self._cast(keep)
        options = self._options(keep.partner_id)
        money, places = self.budget - sum(keep.mapped("client_price")), config.get_int(self.env, "max_creators", 12) - len(keep)
        if self._explain(mix.closest(options, money, places, 50)):
            options = self._options(keep.partner_id)
        chosen = mix.choose(options, money, places)
        for option in chosen:
            self._book(option)
        return len(chosen)

    def action_brand_plan(self):
        """Read the brief, then build a plan that fits the budget. Claude needs half a minute, so then a job does it and the page waits."""
        for campaign in self:
            if config.get(self.env, "anthropic_api_key") and not self.env.context.get("kol_no_ai"):
                campaign.planning = fields.Datetime.now()
                campaign.with_delay(priority=1, max_retries=2, description=f"Plan for {campaign.display_name}")._plan_now()
            else:
                campaign._plan_now()
        return True

    def _plan_now(self):
        if not self.exists():  # deleted while the job was waiting
            return
        self.ensure_one()
        if self.state != "draft" or (self.payment_state == "pending" and self.booking_ids):
            return
        self._read_brief_with_ai()
        if not self.niche_ids:
            every = self.env["kol.niche"].search([])
            found = words.niches(self.product_name or self.name, self.brief, every.mapped("name"))
            if found:
                self.write({"niche_ids": [(6, 0, every.filtered(lambda n: n.name in found).ids)], "niches_by": "words"})
        self._build_plan(keep=self.booking_ids.browse())
        self.planning = False

    def _reasons_soon(self):
        """After a quick change to the plan, Claude writes why the new creators fit, in the background."""
        self.ensure_one()
        if config.get(self.env, "anthropic_api_key") and self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.match_reason):
            self.with_delay(priority=4, identity_key=identity_exact, description=f"Reasons for {self.display_name}")._write_reasons()

    def _write_reasons(self):
        self.ensure_one()
        new = self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.match_reason)
        if self._explain(new.partner_id.ids):
            cache = self.match_cache or {}
            for booking in new:
                hit = cache.get(str(booking.partner_id.id)) or {}
                booking.write({"match_reason": hit.get("reason") or "", "match_concerns": hit.get("concerns") or ""})

    def _plan_ready(self):
        """Whether the brand's page can show the plan. When Claude takes too long, the plan is made without it."""
        self.ensure_one()
        if self.planning and self.planning < fields.Datetime.now() - timedelta(minutes=PLAN_MINUTES):
            self.with_context(kol_no_ai=True)._plan_now()
            self.planning = False
        return not self.planning

    # ------------------------------------------------------------ public estimate

    @api.model
    def _remember(self, what, work):
        """The answer from the last ten minutes, or a fresh one."""
        key = (self.env.cr.dbname, what)
        hit = _ESTIMATE.get(key)
        if not hit or time.time() - hit[0] > 600:
            hit = _ESTIMATE[key] = (time.time(), work())
        return hit[1]

    @api.model
    def _bookable(self):
        """What each bookable creator offers, without who they are: [(their niches, [(result, price, number, platform, views)])]."""
        def work():
            self.env.flush_all()
            niches, Booking = self.env["res.partner"]._fields["kol_niche_ids"], self.env["kol.booking"].sudo()
            self.env.cr.execute(f"""
                SELECT a.partner_id, a.platform, r.price, a.followers, a.median_views, a.engagement_rate, n.ids
                  FROM kol_account a
                  JOIN res_partner p ON p.id = a.partner_id AND p.active AND p.is_kol AND p.kol_stage != 'prospect' AND COALESCE(p.email, '') != ''
                  JOIN (SELECT DISTINCT ON (partner_id, platform) partner_id, platform, price FROM kol_rate WHERE price > 0 AND NOT COALESCE(apart, FALSE)
                         ORDER BY partner_id, platform, COALESCE(light, FALSE), COALESCE(odd, FALSE), price) r ON r.partner_id = a.partner_id AND r.platform = a.platform
                  LEFT JOIN (SELECT {niches.column1} AS partner_id, array_agg({niches.column2}) AS ids FROM {niches.relation} GROUP BY 1) n ON n.partner_id = a.partner_id
                 WHERE a.active""")
            people = {}
            for partner_id, platform, price, followers, views, engagement, ids in self.env.cr.fetchall():
                brings = self._brings("awareness", followers, views, engagement)
                if brings > 0:
                    people.setdefault(partner_id, (set(ids or ()), []))[1].append((brings, Booking._with_markup(float(price)), partner_id, platform, views or 0))
            return list(people.values())
        return self._remember("bookable", work)

    @api.model
    def _typical(self, platforms=None):
        """What three ordinary briefs could choose from, for a small, a middling and a big niche: [their options]. Counting the whole roster as if
        everyone fitted every brief would promise more than any one brand gets."""
        def work():
            wanted, places = set(platforms or ()), config.get_int(self.env, "max_creators", 12)
            people = [(ids, [o for o in own if not wanted or o[3] in wanted]) for ids, own in self._bookable()]
            people = [(ids, own) for ids, own in people if own]
            sizes = {}
            for ids, _own in people:
                for niche in ids:
                    sizes[niche] = sizes.get(niche, 0) + 1
            order = sorted(sizes, key=lambda n: (sizes[n], n))
            picked = {order[int((len(order) - 1) * share)] for share in (0.25, 0.5, 0.75)} if order else {None}
            return [mix.useful([(o[0] * (1.0 if niche in ids or niche is None else OFF_NICHE), *o[1:]) for ids, own in people for o in own], places)
                    for niche in sorted(picked, key=str)] if people else []
        return self._remember(("typical", tuple(sorted(platforms or ()))), work)

    @api.model
    def _brand_estimate(self, budget, platforms=None):
        """Roughly what a budget buys an ordinary brief. Only totals leave this method, rounded: no names, no single prices."""
        places = config.get_int(self.env, "max_creators", 12)
        plans = sorted((mix.choose(options, budget, places) for options in self._typical(platforms)), key=lambda plan: sum(o[4] for o in plan))
        plan = plans[len(plans) // 2] if plans else []
        views, spent = sum(o[4] for o in plan), sum(o[1] for o in plan)
        digits = max(0, len(str(int(views))) - 2)
        return {"creators": len(plan), "views": int(round(views, -digits)), "mix": sorted(o[3] for o in plan), "open": bool(plans),
                "spent": min(budget, -(-spent // 50) * 50)}

    @api.model
    def _one_costs(self, who, make, length="", ads="", quiet=""):
        """What a brand pays for one of these by a creator it came to book, with everything it asked for: the sum the plan makes too."""
        asked = self.sudo().new({**self._ad_choice(ads), **self._deal_choice({"quiet": quiet})})
        found = asked._price_for(who.sudo(), make)
        return self.env["kol.booking"].sudo()._with_markup(found[1] * makes.hours(make, length)) if found else 0.0

    @api.model
    def _brand_curve(self, low, high, points=44):
        """The estimate at every stop along the landing page's budget slider, so dragging needs no requests."""
        def work():
            curve, last = [], None
            for i in range(points):
                budget = round(low * (high / low) ** (i / (points - 1)) / 50) * 50
                data = self._brand_estimate(budget)
                if last is None or (data["creators"], data["views"]) != last:
                    curve.append({"budget": budget, **{k: data[k] for k in ("creators", "views", "mix", "spent")}})
                    last = (data["creators"], data["views"])
            for point, after in zip(reversed(curve[:-1]), reversed(curve[1:])):  # more money never shows fewer views: the lower number stands
                point["views"] = min(point["views"], after["views"])
            return {"curve": curve, "open": bool(self._bookable())}
        return self._remember(("curve", low, high), work)

    # ------------------------------------------------------------ after the payment

    def _fill_or_refund(self):
        """Money that isn't placed with a creator: offer it to the next best ones who fit, then give back what's left."""
        for campaign in self.sudo():
            if campaign.payment_state not in ("paid", "partly_refunded") or campaign.is_own or campaign.money_hold or campaign.amount_free < 1:
                continue
            today = fields.Date.context_today(self)
            if campaign.group_ids:
                campaign._recast()
            elif campaign.state == "approved" and not campaign.cancelled_on and (not campaign.start_date or campaign.start_date > today):
                # One for each creator lost, never five small ones for a big one. Once posting starts it is too late to brief someone new.
                everyone = campaign._all("booking_ids")
                gone = everyone.filtered(lambda b: b.state in ("declined", "cancelled"))
                for option in mix.choose(campaign._options(everyone.partner_id), campaign.amount_free, len(gone) - len(everyone.filtered("took_over"))):
                    booking = campaign._book(option)
                    booking._send_offer()
                    notes.post(campaign, _("%s offered as a replacement.", booking.partner_id.name))
            if campaign.state == "approved" and campaign._still_asking():
                continue  # the next no may need this money too, so what's left goes back once, when everybody has answered
            campaign._refund_free_money(_("creators couldn't take it and no replacement fitted the money left"))
            campaign._over_without_anyone()

    def _over_without_anyone(self):
        """Nobody does it and nothing is left to ask others with, so there is no first day to wait for."""
        for campaign in self.sudo():
            if campaign.state == "approved" and campaign.payment_state == "refunded" and not campaign.booking_ids.filtered(lambda b: b.state not in ("declined", "cancelled")):
                campaign.state = "done"

    def _still_asking(self):
        """The offers that wait for an answer. A company's own creators don't count: there is no money of ours in them."""
        self.ensure_one()
        return self.booking_ids.filtered(lambda b: b.state in OPEN_OFFER and not b.is_own)

    # ------------------------------------------------------------ running itself

    @api.model
    def _each(self, records, step):
        """One step for each record, on its own: one that fails is logged and the others still move."""
        for record in records:
            try:
                with self.env.cr.savepoint():
                    step(record)
            except Exception:  # noqa: BLE001 - whatever went wrong with this one, the rest go on
                self.env.invalidate_all()
                _logger.exception("InstaKOL: %s %s couldn't be moved along", record._name, record.id)
            self.env.cr.commit()

    @api.model
    def _cron_self_serve(self):
        """Move self-serve campaigns along by date, without staff."""
        today = fields.Date.context_today(self)
        mine, bought = self.sudo(), [("is_self_serve", "=", True), ("is_own", "=", False)]
        self._each(mine.search(bought + [("state", "=", "approved"), ("start_date", "<=", today)]), lambda c: c._start_on_date())
        self._each(mine.search([("is_self_serve", "=", True), ("state", "=", "running"), ("end_date", "<", today)]), lambda c: c.action_end())
        self._each(mine.search([("is_self_serve", "=", True), ("state", "=", "insights")]), lambda c: c._finish_on_date())
        return True

    def _start_on_date(self):
        """The date the brand paid for wins: offers still open are closed and their money goes back."""
        self.ensure_one()
        self.booking_ids.filtered(lambda b: b.state in OPEN_OFFER).action_kol_decline(_("The campaign started before an answer came."), "late")
        if self.booking_ids.filtered(lambda b: b.state in ACCEPTED):
            self.action_start()
            self._notify_brand("mail_template_brand_live")
        else:
            self._refund_free_money(_("no creator accepted"))
            self.state = "done"

    def _finish_on_date(self):
        """The report goes out once everyone's results are in, or three days after they were due."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        waiting = self.booking_ids.filtered(lambda b: b.state == "insights_due" and (not self.is_own or b.partner_id.user_ids))
        if not waiting or all(b.insights_due_date and b.insights_due_date + timedelta(days=3) < today for b in waiting):
            self.action_mark_reported()
            self._notify_brand("mail_template_brand_report")

    def _notify_brand(self, template_xmlid):
        template = self.env.ref(f"ittify_kol.{template_xmlid}", raise_if_not_found=False)
        for campaign in self.filtered(lambda c: c.client_id.email):
            if template:
                template.sudo().send_mail(campaign.id, force_send=False)

    def _picture(self):
        """The drawing that stands for this campaign in lists, by what it sells."""
        self.ensure_one()
        return words.picture(self.product_name or self.name, self.niche_ids.mapped("name"))

    def _brand_letter(self, booking):
        """Creators stay anonymous to the brand until they accept: Creator A, B, C..."""
        self.ensure_one()
        people = list(dict.fromkeys(self.booking_ids.filtered(lambda b: not b.is_own or self.is_own).sorted("id").partner_id.ids))
        index = people.index(booking.partner_id.id) if booking.partner_id.id in people else 0
        letters = string.ascii_uppercase
        return letters[index % 26] + (str(index // 26 + 1) if index >= 26 else "")


class KolBookingOffer(models.Model):
    _inherit = "kol.booking"

    state = fields.Selection(selection_add=[
        ("offered", "Offer sent to KOL"), ("declined", "KOL declined"),
    ], ondelete={"offered": "set default", "declined": "set default"})
    offer_deadline = fields.Datetime("Answer by", readonly=True, copy=False)
    decline_reason = fields.Char(readonly=True, copy=False)
    ended_how = fields.Selection([("no", "Said no"), ("late", "Didn't answer"), ("withdrew", "Withdrew"), ("looked", "Handed it back after seeing who it's for"), ("missed", "Didn't post")],
                                 string="Why it ended", readonly=True, copy=False, index=True)

    def _expected_views(self):
        """What this booking should bring. Who sees a Story, a LIVE or a photo can't be known beforehand, so those add nothing here."""
        self.ensure_one()
        return 0 if self.stage_id.make in makes.SEEN else (self.median_views or 0) * max(self.posts_expected if self.stage_id else 1, 1)

    def _send_offer(self):
        """One offer for each creator, whatever they'd do on the campaign."""
        hours = config.get_int(self.env, "offer_hours", 48)
        template = self.env.ref("ittify_kol.mail_template_kol_offer", raise_if_not_found=False)
        for pack in self.sudo()._packs():
            booking = pack[:1]
            partner = booking.partner_id
            if not partner.kol_sample and not partner.with_context(active_test=False).user_ids:
                try:
                    partner.with_user(self.env.ref("base.user_root")).action_kol_invite_link()
                except UserError as exc:
                    _logger.warning("No portal login for %s: %s", partner.name, exc)
            deadline = fields.Datetime.now() + timedelta(hours=hours)
            if booking.is_own:  # nobody else is waiting for this one
                deadline = max(deadline, fields.Datetime.to_datetime(booking._by()) + timedelta(hours=16))
            elif booking.stage_id:  # an answer has to come before the last day of what they'd do first
                deadline = min(deadline, max(fields.Datetime.to_datetime(booking._by()) - timedelta(hours=8), fields.Datetime.now() + timedelta(hours=6)))
            pack.write({"state": "offered", "offer_deadline": deadline})
            if template and partner.email:
                template.send_mail(booking.id, force_send=False)
            notes.post(booking, _("Offer sent. An answer is due by %s.", format_datetime(self.env, deadline, tz=TIMEZONE, dt_format="d MMM, HH:mm")))

    def _offer(self):
        """Everything this creator is being offered on the campaign: they say yes or no to all of it."""
        self.ensure_one()
        offer = self._mine().filtered(lambda b: b.state == "offered")
        if self not in offer:
            raise UserError(_("This offer is no longer open."))
        return offer

    def action_kol_accept(self):
        for pack in self.sudo()._packs():
            offer = pack[:1]._offer()
            for booking in offer:
                booking.write({"agreed_fee": booking.proposed_rate, "fee_locked": True, "state": "approved"})
            notes.post(offer[:1], _("%s accepted the offer.", offer[:1].partner_id.name))
            campaign = offer.campaign_id
            if not campaign.is_own and not campaign._still_asking():
                campaign._fill_or_refund()  # what nobody has goes to one more creator, or back to the brand
                if not campaign._still_asking():
                    campaign._notify_brand("mail_template_brand_confirmed")
        return True

    def action_kol_decline(self, reason="", how="no"):
        for pack in self.sudo()._packs():
            offer = pack[:1]._offer()
            offer._end(how, reason)
            notes.post(offer[:1], _("%(name)s declined the offer. %(reason)s", name=offer[:1].partner_id.name, reason=reason or ""))
        return True

    def _end(self, how, reason=""):
        """This creator won't do the job. Their share is free again: for someone else, or for the brand."""
        self.sudo().write({"state": "declined", "ended_how": how, "decline_reason": (reason or "")[:200]})
        self.sudo().campaign_id._fill_or_refund()

    @api.model
    def _cron_expire_offers(self):
        expired = self.sudo().search([("state", "=", "offered"), ("offer_deadline", "<", fields.Datetime.now())])
        why = _("No answer before the deadline.")
        self.env["kol.campaign"]._each(expired, lambda b: b.action_kol_decline(why, "late") if b.state == "offered" else None)
        return True
