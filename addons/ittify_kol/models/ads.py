"""Running a creator's post as an ad. A brand that wants to asks for it in its brief, so it is part of every price and of the offer. Once a post is up
its creator hands over the code the app makes for it (TikTok, Instagram, Facebook, XiaoHongShu), or says yes to the request the brand sends (YouTube).
The brand uses that in its own ad account: InstaKOL never runs an ad.

A Story or a LIVE is over, so nobody is asked for one and it costs nothing extra. A video the brand posts itself is its own anyway.
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, links, makes, notes

AD_DAYS = (30, 60)  # TikTok's codes work for 7, 30, 60 or 365 days
HANDING = ("posted", "insights_due", "insights_ok", "billed")


class KolCampaignAds(models.Model):
    _inherit = "kol.campaign"

    ad_days = fields.Integer("Days its posts may run as ads", readonly=True)
    ad_percent = fields.Float("What that adds to each price, %", readonly=True, help="Set when the brand asks for it, so a new rule in Settings doesn't change prices that were already given.")

    @api.model
    def _ad_prices(self):
        """[(days, what it adds in %)] to choose from."""
        extra = config.get_float(self.env, "ad_extra", 20.0)
        return [(days, extra * days / 30) for days in AD_DAYS]

    @api.model
    def _ad_choice(self, typed, own=False):
        """What a form said, as values for the campaign. A company agrees the fee with its own creators itself."""
        days = int(typed) if str(typed or "") in map(str, AD_DAYS) else 0
        return {"ad_days": days, "ad_percent": 0.0 if own else dict(self._ad_prices()).get(days, 0.0)}

    def _with_ads(self, price, make="any"):
        """A creator's price for one post, with what running it as an ad adds."""
        return float(round(price * (1 + self.ad_percent / 100.0))) if price and self.ad_days and self.ad_percent and make not in makes.NO_ADS else price

    def _typical_here(self):
        """What the calendar goes by while a brand draws: the usual prices, with the ads it asked for."""
        self.ensure_one()
        return {make: {size: [self._with_ads(price, make), views] for size, (price, views) in sizes.items()} for make, sizes in self._typical_prices().items()}

    def _ad_posts(self):
        """Every post with a code, the ones that can still run first."""
        today = fields.Date.context_today(self)
        return self._all("post_ids").filtered("ad_code").sorted(lambda p: (p.ad_until < today, p.partner_id.name or "", p.id))


class KolBookingAds(models.Model):
    _inherit = "kol.booking"

    ad_off = fields.Boolean("Can't run as an ad after all", readonly=True, copy=False)
    ad_fee = fields.Monetary("Of the fee, for running it as an ad", compute="_compute_ad_fee", store=True)

    def _for_ads(self):
        """Whether the brand gets to run these posts as ads."""
        self.ensure_one()
        return bool(self.campaign_id.ad_days and self.stage_id.make not in makes.NO_ADS and not self.ad_off)

    def _ad_part(self):
        """Which part of the price is for that: a sixth when it adds 20%."""
        self.ensure_one()
        extra = self.campaign_id.ad_percent / 100.0 if self._for_ads() and not self.is_own else 0.0
        return extra / (1 + extra)

    @api.depends("agreed_fee", "proposed_rate", "fee_locked", "campaign_id.ad_days", "campaign_id.ad_percent", "stage_id.make", "is_own", "ad_off")
    def _compute_ad_fee(self):
        for booking in self:
            booking.ad_fee = round((booking.agreed_fee if booking.fee_locked else booking.proposed_rate) * booking._ad_part(), 2)

    def _no_ads(self, reason=""):
        """Their account can't do it. Posts without a code lose that part of the fee, and the brand gets its part back."""
        self.ensure_one()
        booking = self.sudo()
        if not booking._for_ads() or booking.state not in ("approved",) + HANDING or booking.payout_id:
            raise UserError(_("That's settled already."))
        owed = max(booking.posts_expected, 1)
        part = booking._ad_part() * max(owed - len(booking.post_ids.filtered("ad_code")), 0) / owed
        cut = round(booking.agreed_fee * part, 2)
        fee, price = booking.agreed_fee - cut, round(booking.client_price * (1 - part), 2)
        booking.ad_off = True
        why = (reason or "").strip()[:200]
        notes.post(booking, _("%(name)s can't let the post run as an ad. %(why)s", name=booking.partner_id.name, why=why))
        campaign = booking.campaign_id
        if cut:
            booking.with_context(kol_unlock=True).write({"agreed_fee": fee, "proposed_rate": fee, "client_price": price})
            if booking.bill_id.state == "draft":
                booking.bill_id.invoice_line_ids[:1].price_unit = fee
        if campaign.is_self_serve and not campaign.is_practice:
            campaign.client_id._brand_tell(
                _("%s can't be run as an ad", booking.partner_id.name),
                _("The post itself stays up. What you paid for the ad goes back to you.") if cut and not booking.is_own else _("The post itself stays up."), f"/brand/c/{campaign.id}")
        if cut and campaign.is_self_serve and not booking.is_own:
            campaign._refund_free_money(_("%s can't be run as an ad", booking.partner_id.name))

    def _payout_block(self):
        stop = super()._payout_block()
        if not stop and self.post_ids.filtered(lambda p: p._wants_code()):
            return _("the code to run their post as an ad is missing.")
        return stop

    @api.model
    def _daytime(self):
        """Ask for codes that don't come, and tell brands which ones did: all of one campaign in one email."""
        result = super()._daytime()
        Post, today, each = self.env["kol.post"], fields.Date.context_today(self), self.env["kol.campaign"]._each
        real = [("campaign_id.is_practice", "=", False), ("campaign_id.ad_days", ">", 0)]
        each(Post.search(real + [("ad_code", "=", False), ("booking_id.state", "in", HANDING), ("posted_on", "<", today), ("ad_nudges", "<", 2)]), lambda p: p._ask_code())
        fresh = Post.search(real + [("ad_code", "!=", False), ("ad_told", "=", False)])
        for campaign in fresh.campaign_id.filtered("is_self_serve"):
            mine = fresh.filtered(lambda p, c=campaign: p.campaign_id == c)
            campaign.client_id._brand_tell(
                _("1 post is ready to run as an ad") if len(mine) == 1 else _("%s posts are ready to run as ads", len(mine)),
                _("%(who)s gave you the code for %(name)s. Paste it in your own ad account.", who=", ".join(list(dict.fromkeys(mine.mapped("partner_id.name")))[:5]), name=campaign.name),
                f"/brand/c/{campaign.id}#ads")
        fresh.write({"ad_told": True})
        return result


class KolPostAds(models.Model):
    _inherit = "kol.post"

    ad_code = fields.Char("Code to run it as an ad", readonly=True, copy=False)
    ad_on = fields.Date("Code given on", readonly=True, copy=False)
    ad_until = fields.Date("May run as an ad until", compute="_compute_ad_until", store=True)
    ad_nudges = fields.Integer("Times asked for the code", readonly=True, copy=False)
    ad_told = fields.Boolean(readonly=True, copy=False, help="The brand knows there is a code.")

    @api.depends("ad_on", "campaign_id.ad_days")
    def _compute_ad_until(self):
        for post in self:
            post.ad_until = post.ad_on + timedelta(days=post.campaign_id.ad_days) if post.ad_on else False

    def _ad_makes(self):
        """Whether this post is one the brand may run as an ad."""
        self.ensure_one()
        return self.content_format not in makes.NO_ADS and self.booking_id._for_ads()

    def _wants_code(self):
        self.ensure_one()
        booking = self.booking_id
        return self._ad_makes() and not self.ad_code and booking.state in HANDING and not (booking.is_own and not booking.partner_id.user_ids)  # whoever never joined settles it with the company

    def _give_code(self, code=""):
        """The creator hands it over. On YouTube there is no code: they said yes to the brand's request."""
        self.ensure_one()
        post, code = self.sudo(), " ".join((code or "").split())[:600]
        if not post._ad_makes() or post.booking_id.state not in HANDING:
            raise UserError(_("This post doesn't need a code."))
        if post.platform == "youtube":
            code = "ok"
        elif len(code) < 5:
            raise UserError(_("Paste the whole code."))
        elif links.find(code):
            raise UserError(_("That's the link to the post. Paste the code the app gives you."))
        post.write({"ad_code": code, "ad_on": fields.Date.context_today(self), "ad_told": False})
        notes.post(post.booking_id, _("Gave the code to run the post as an ad."))

    def _ask_code(self):
        """A day after posting, and once more after five."""
        self.ensure_one()
        if not self._wants_code():
            return
        step = 2 if (fields.Date.context_today(self) - self.posted_on).days >= 5 else 1
        if self.ad_nudges < step:
            self.ad_nudges = step
            self.booking_id._write_to("mail_template_kol_ad_code")
