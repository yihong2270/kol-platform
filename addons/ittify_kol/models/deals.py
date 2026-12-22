"""The deals board: creators see open campaigns that suit their accounts and ask to be on them, at their own price.

An ask is not a booking. It becomes one when the brand (or staff) picks it, and the creator still says yes to the offer.
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, notes

PLANNING = ("draft", "proposed")


class KolPitch(models.Model):
    _name = "kol.pitch"
    _description = "A creator asking to be on a campaign"
    _order = "id desc"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade", index=True, string="Creator")
    account_id = fields.Many2one("kol.account", ondelete="set null")
    price = fields.Monetary("Creator's price", required=True)
    currency_id = fields.Many2one(related="campaign_id.currency_id")
    note = fields.Char(help="Only staff see this: it can give away who the creator is.")
    state = fields.Selection([("new", "Asked"), ("picked", "Picked"), ("passed", "Not this time"), ("withdrawn", "Withdrawn")],
                             default="new", required=True, index=True)

    _sql_constraints = [("one_each", "unique(campaign_id, partner_id)", "You already asked for this one.")]


class ResPartnerDeals(models.Model):
    _inherit = "res.partner"

    kol_deal_mail = fields.Boolean("Email new deals", default=True)
    kol_deal_mail_at = fields.Datetime(copy=False)


class KolCampaignDeals(models.Model):
    _inherit = "kol.campaign"

    open_deal = fields.Boolean("On the deals board", copy=False, index=True,
                               help="Creators on the roster can see this brief and ask to be on it. They never see the budget.")
    deal_mailed = fields.Boolean(copy=False)
    pitch_ids = fields.One2many("kol.pitch", "campaign_id")
    pitch_mail_at = fields.Datetime(copy=False)

    # ------------------------------------------------------------ what a creator sees

    @api.model
    def _deals_domain(self):
        soonest = fields.Date.context_today(self) + timedelta(days=3)
        return [("open_deal", "=", True), ("state", "in", PLANNING), ("start_date", ">=", soonest), ("is_practice", "=", False),
                ("create_date", ">", fields.Datetime.now() - timedelta(days=45))]

    @api.model
    def _deals_for(self, partner):
        """[(campaign, fits well)] for one creator: only platforms they post on, best fit first."""
        mine = set(partner.kol_account_ids.mapped("platform"))
        if partner.kol_stage == "prospect" or not mine:
            return []
        busy = self.env["kol.booking"].sudo().search([("partner_id", "=", partner.id)]).campaign_id
        asked = self.env["kol.pitch"].sudo().search([("partner_id", "=", partner.id)]).campaign_id
        found = []
        for campaign in self.sudo().search(self._deals_domain(), limit=300) - busy - asked:
            wanted = set(campaign.platform_ids.mapped("code"))
            if wanted and not wanted & mine:
                continue
            speaks = not campaign.language_ids or campaign.language_ids & partner.kol_language_ids or not partner.kol_language_ids
            if not speaks:
                continue
            shared = campaign.niche_ids & partner.kol_niche_ids
            found.append((bool(shared), campaign._score(partner), campaign))
        found.sort(key=lambda f: (-f[0], -f[1], -f[2].id))
        return [(campaign, good) for good, _score, campaign in found]

    def _pitch(self, partner, price, note=""):
        """A creator asks to be on this campaign."""
        self.ensure_one()
        campaign = self.sudo()
        if campaign not in [c for c, _good in campaign._deals_for(partner)]:
            raise UserError(_("This deal is no longer open."))
        if not 0 < price <= 1_000_000:
            raise UserError(_("Type the price you want for this post."))
        pitch = self.env["kol.pitch"].sudo().create({
            "campaign_id": campaign.id, "partner_id": partner.id, "account_id": campaign._main_account(partner).id, "price": price, "note": (note or "")[:300]})
        cache = dict(campaign.match_cache or {})
        cache.setdefault(str(partner.id), {"score": campaign._score(partner)})
        campaign.match_cache = cache
        if campaign.plan_waiting and campaign.is_self_serve and campaign._build_plan():
            campaign._notify_brand("mail_template_brand_plan")
        return pitch

    def _toggle_deal(self):
        self.ensure_one()
        self._require_state(*PLANNING)
        if not self.open_deal and (not self.start_date or self.start_date < fields.Date.context_today(self) + timedelta(days=3)):
            raise UserError(_("Set a first post date at least 3 days from today, so creators have time to ask."))
        self.open_deal = not self.open_deal
        notes.post(self, _("On the deals board.") if self.open_deal else _("Taken off the deals board."))
        return self.open_deal

    # ------------------------------------------------------------ an ask counts in the plan

    def _asked(self, partner):
        return self.env["kol.pitch"].sudo().search([("campaign_id", "=", self.id), ("partner_id", "=", partner.id), ("state", "in", ("new", "picked"))], limit=1)

    def _rate_for(self, partner):
        rate = super()._rate_for(partner)
        pitch = self._asked(partner) if self.open_deal else None
        if not pitch:
            return rate
        return self.env["kol.rate"].sudo().new({
            "partner_id": partner.id, "platform": pitch.account_id.platform or rate.platform, "content_format": rate.content_format or "Post", "price": pitch.price})

    def _plan_value(self, partner, score):
        """Someone who wants the job is more likely to say yes, so they count for a bit more."""
        value, price = super()._plan_value(partner, score)
        return (value * 1.3 if value and self.open_deal and self._asked(partner) else value), price

    def _pick(self, pitch):
        """Put a creator who asked onto the plan or the sheet, at their price."""
        self.ensure_one()
        self._require_state(*PLANNING)
        if pitch.campaign_id != self or pitch.state not in ("new", "passed"):
            raise UserError(_("That creator is no longer available."))
        if self.booking_ids.filtered(lambda b: b.partner_id == pitch.partner_id and b.state not in ("cancelled", "declined")):
            raise UserError(_("They're already on this campaign."))
        Booking = self.env["kol.booking"].sudo()
        rate = self._rate_for(pitch.partner_id)
        booking = Booking.create({
            "campaign_id": self.id, "partner_id": pitch.partner_id.id, "account_id": pitch.account_id.id or self._main_account(pitch.partner_id).id,
            "proposed_rate": pitch.price, "client_price": Booking._with_markup(pitch.price), "deliverables": f"1 {rate.content_format}" if rate.content_format else "1 post",
            "match_score": self._score(pitch.partner_id), "state": "shortlisted" if self.state == "draft" else "proposed"})
        pitch.state = "picked"
        self.sudo().plan_waiting = False
        total = sum(self.booking_ids.filtered(lambda b: b.state == "shortlisted").mapped("client_price"))
        if self.is_self_serve and total > self.budget:
            self.sudo().budget = total
        return booking

    def _build_plan(self, keep=None):
        added = super()._build_plan(keep=keep)
        self._settle_pitches()
        return added

    def _settle_pitches(self):
        """Asks follow the plan: on it is picked, off it is still asked, and once the campaign is confirmed the rest hear no."""
        for campaign in self.sudo():
            on = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id
            for pitch in campaign.pitch_ids.filtered(lambda p: p.state in ("new", "picked", "passed")):
                state = "picked" if pitch.partner_id in on else "new" if campaign.state in PLANNING else "passed"
                if pitch.state != state:
                    pitch.state = state

    @api.model
    def _cron_deals(self):
        """Hourly: settle asks, tell brands who asked, and tell creators about new deals."""
        Pitch = self.env["kol.pitch"].sudo()
        Pitch.search([("state", "in", ("new", "picked"))]).campaign_id._settle_pitches()
        now = fields.Datetime.now()
        for campaign in Pitch.search([("state", "=", "new")]).campaign_id.filtered(lambda c: c.is_self_serve and c.state == "draft"):
            fresh = campaign.pitch_ids.filtered(lambda p: p.state == "new" and (not campaign.pitch_mail_at or p.create_date > campaign.pitch_mail_at))
            if fresh and (not campaign.pitch_mail_at or campaign.pitch_mail_at < now - timedelta(hours=20)):
                campaign.with_context(asked=len(fresh))._notify_brand("mail_template_brand_pitches")
                campaign.pitch_mail_at = now
        self._mail_new_deals()

    @api.model
    def _mail_new_deals(self):
        """At most one email a day to each creator, only with deals that fit, and only to those who want them."""
        new = self.sudo().search(self._deals_domain() + [("deal_mailed", "=", False)])
        template = self.env.ref("ittify_kol.mail_template_kol_deals", raise_if_not_found=False)
        if not new or not template:
            return
        cap, now = config.get_int(self.env, "deal_mail_cap", 200), fields.Datetime.now()
        creators = self.env["res.partner"].sudo().search([
            ("is_kol", "=", True), ("kol_stage", "=", "roster"), ("kol_deal_mail", "=", True), ("email", "!=", False),
            "|", ("kol_deal_mail_at", "=", False), ("kol_deal_mail_at", "<", now - timedelta(hours=20))], limit=2000)
        for partner in creators:
            if cap <= 0:
                break
            deals = [c for c, good in self._deals_for(partner) if c in new and (good or not c.niche_ids)][:4]
            if deals:
                template.sudo().with_context(deals=[{"id": d.id, "name": d.product_name or d.name, "brand": d.client_id.commercial_partner_id.name} for d in deals]
                                             ).send_mail(partner.id, force_send=False)
                partner.kol_deal_mail_at = now
                cap -= 1
        new.write({"deal_mailed": True})


class KolBookingDeals(models.Model):
    _inherit = "kol.booking"

    def action_drop(self):
        result = super().action_drop()
        self.campaign_id._settle_pitches()
        return result
