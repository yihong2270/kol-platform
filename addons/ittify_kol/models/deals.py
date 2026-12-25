"""The deals board: creators see open campaigns that suit their accounts and ask to be on them, at their own price.

An ask is not a booking. It becomes one when the brand (or staff) picks it, and the creator still says yes to the offer.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, makes, notes, words
from .talk import tidy

PLANNING = ("draft", "proposed")


class KolPitch(models.Model):
    _name = "kol.pitch"
    _description = "A creator asking to be on a campaign"
    _order = "id desc"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade", index=True, string="Creator")
    account_id = fields.Many2one("kol.account", ondelete="set null")
    group_id = fields.Many2one("kol.group", "Which part of it", ondelete="set null")
    price = fields.Monetary("Creator's price", required=True, help="For everything they'd do on the campaign.")
    currency_id = fields.Many2one(related="campaign_id.currency_id")
    note = fields.Char(help="The brand reads it without names, contacts and prices.")
    turned_down = fields.Boolean("The brand said no", readonly=True)
    state = fields.Selection([("new", "Asked"), ("picked", "Picked"), ("passed", "Not this time"), ("withdrawn", "Withdrawn"), ("changed", "The work changed")],
                             default="new", required=True, index=True)

    _sql_constraints = [("one_each", "unique(campaign_id, partner_id)", "You already asked for this one.")]

    def _turn_down(self):
        """The brand doesn't want this one: not from the list, and not in a plan either. The creator hears it at once and looks further."""
        for pitch in self.sudo().filtered(lambda p: p.state in ("new", "picked") and p.campaign_id.state in PLANNING):
            if pitch.campaign_id.booking_ids.filtered(lambda b, p=pitch: b.partner_id == p.partner_id and b.state not in ("cancelled", "declined")):
                raise UserError(_("They're on your plan. Take them off there."))
            pitch.write({"state": "passed", "turned_down": True})

    def _note_for_brand(self):
        """Why they think they fit, without anything that says who they are or what they charge."""
        self.ensure_one()
        pitch = self.sudo()
        said = re.sub(r"(?:RM|MYR)\s?[\d.,]+k?|[\d.,]+k?\s?(?:ringgit|令吉)", words.GAP, tidy(pitch.note or "", {pitch.price})[0], flags=re.I)
        return words.nameless(said, [pitch.partner_id.name, *(a.handle.lstrip("@") for a in pitch.partner_id.kol_account_ids if a.handle)])

    def _work_changed(self):
        """The brand changed what there is to make, so their price was for something else. They can ask again."""
        self.filtered(lambda p: p.state != "withdrawn").state = "changed"


class ResPartnerDeals(models.Model):
    _inherit = "res.partner"

    kol_deal_mail = fields.Boolean("Email new deals", default=True)
    kol_deal_mail_at = fields.Datetime(copy=False)


class KolCampaignDeals(models.Model):
    _inherit = "kol.campaign"

    open_deal = fields.Boolean("On the deals board", copy=False, index=True,
                               help="Creators on the roster can see this brief and ask to be on it. They never see the budget.")
    ask_only = fields.Boolean("The brand picks from those who ask", help="Nobody is planned by itself: the brand chooses from the creators who asked.")
    deal_mailed = fields.Boolean(copy=False)
    pitch_ids = fields.One2many("kol.pitch", "campaign_id")
    pitch_mail_at = fields.Datetime(copy=False)

    # ------------------------------------------------------------ what a creator sees

    @api.model
    def _deals_domain(self):
        soonest = fields.Date.context_today(self) + timedelta(days=3)
        return [("open_deal", "=", True), ("state", "in", PLANNING), ("start_date", ">=", soonest), ("is_practice", "=", False), ("designing", "=", False),
                ("create_date", ">", fields.Datetime.now() - timedelta(days=45))]

    @api.model
    def _spoken_for(self, partners):
        """{creator id: campaigns they are on or already asked for}"""
        found = {}
        for model, only in (("kol.booking", []), ("kol.pitch", [("state", "!=", "changed")])):
            for partner, campaigns in self.env[model].sudo()._read_group([("partner_id", "in", partners.ids)] + only, ["partner_id"], ["campaign_id:array_agg"]):
                found.setdefault(partner.id, set()).update(campaigns)
        return found

    def _suits(self, partner):
        """None when this creator can't do it, else whether it's their kind of thing."""
        wanted, mine = set(self.platform_ids.mapped("code")), {a.platform for a in partner.kol_account_ids}
        if not mine or (wanted and not wanted & mine) or (self.group_ids and not self._parts_for(partner)):
            return None
        if self.language_ids and partner.kol_language_ids and not self.language_ids & partner.kol_language_ids:
            return None
        return bool(self.niche_ids & partner.kol_niche_ids)

    def _parts_for(self, partner):
        """The groups of this campaign this creator is the right size for, and has the accounts for all its work."""
        self.ensure_one()
        mine, wanted = {a.platform: max(a.followers or 0, 0) for a in partner.kol_account_ids}, set(self.platform_ids.mapped("code"))
        anywhere, biggest = bool(set(mine) & wanted) if wanted else bool(mine), max(mine.values(), default=0)
        return self.group_ids.filtered(lambda g: not g.is_own and g._open_stages() and (not biggest or makes.fits(g.size, biggest)) and all(
            makes.MAKES[s.make][2] in mine if s.make not in makes.ANYWHERE else anywhere for s in g._open_stages()))

    def _deal_parts(self, partner):
        """What this creator could ask for: [{group, stages, price}], the price being their usual one for all of it."""
        self.ensure_one()
        found = []
        for group in self._parts_for(partner):
            stages = group._open_stages()
            if group._simple():
                price = (self._terms(partner)[1] or 0) * stages.qty
            else:
                price = sum(fee for _stage, _account, fee, _kind in self._group_offer(partner, stages) or [])
            found.append({"group": group, "stages": stages, "price": price})
        return found

    @api.model
    def _deals_for(self, partner):
        """[(campaign, fits well)] for one creator: only platforms they post on, best fit first."""
        if partner.kol_stage == "prospect" or not partner.kol_account_ids:
            return []
        gone, found = self._spoken_for(partner).get(partner.id, set()), []
        for campaign in self.sudo().search(self._deals_domain(), limit=300):
            good = campaign._suits(partner) if campaign.id not in gone else None
            if good is not None:
                found.append((good, campaign._score(partner), campaign))
        found.sort(key=lambda f: (-f[0], -f[1], -f[2].id))
        return [(campaign, good) for good, _score, campaign in found]

    def _pitch(self, partner, price, note="", group_id=0):
        """A creator asks to be on this campaign, in one of its groups when there are several."""
        self.ensure_one()
        campaign = self.sudo()
        if campaign not in [c for c, _good in campaign._deals_for(partner)]:
            raise UserError(_("This deal is no longer open."))
        if not 0 < price <= 1_000_000:
            raise UserError(_("Type the price you want."))
        parts = campaign._parts_for(partner)
        group = parts.filtered(lambda g: g.id == group_id) or parts[:1]
        main = campaign._group_offer(partner, group._open_stages(), price) if group and not group._simple() else None
        campaign.pitch_ids.filtered(lambda p: p.partner_id == partner and p.state == "changed").unlink()  # this one takes its place
        pitch = self.env["kol.pitch"].sudo().create({
            "campaign_id": campaign.id, "partner_id": partner.id, "account_id": (main[0][1] if main else campaign._main_account(partner)).id, "price": price, "note": (note or "")[:300], "group_id": group.id})
        cache = dict(campaign.match_cache or {})
        cache.setdefault(str(partner.id), {"score": campaign._score(partner)})
        campaign.match_cache = cache
        if campaign.plan_waiting and campaign.is_self_serve and campaign.with_context(kol_no_ai=True)._build_plan():
            campaign._reasons_soon()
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

    def _hears(self, partner):
        """Whether what this creator asked for counts here. models/reach.py adds those the brand asked for by name."""
        return self.open_deal

    def _asked(self, partner):
        pitches = self.sudo().pitch_ids
        return pitches.filtered(lambda p: p.partner_id == partner and p.state in ("new", "picked", "passed") and not p.turned_down)[:1] if pitches else pitches  # passed: heard no when the plan was paid, and first in line when a place comes free

    def _terms(self, partner):
        """Someone who asked is booked on the account and at the price they asked for."""
        account, price, kind = super()._terms(partner)
        pitch = self._asked(partner) if self._hears(partner) and all(g._simple() for g in self.group_ids) else None
        return (pitch.account_id or account, pitch.price, kind or "Post") if pitch else (account, price, kind)

    def _offers(self, partner):
        """In a plan too: only the account they asked with, at the price they asked for."""
        pitch = self._asked(partner) if self._hears(partner) and all(g._simple() for g in self.group_ids) else None
        if not pitch:
            return super()._offers(partner)
        account, price, kind = self._terms(partner)
        return [(account, price, kind)] if account else []

    def _keen(self, partner):
        return bool(self._hears(partner) and self._asked(partner)) or super()._keen(partner)

    def _filter_candidates(self):
        """Whoever asked is looked at too, even when their usual price is over the budget: the price they asked for is the one that counts."""
        partners = super()._filter_candidates()
        partners |= self.sudo().pitch_ids.filtered(lambda p: p.state in ("new", "picked") and (not self.budget or p.price <= self.budget) and self._hears(p.partner_id)).partner_id
        return partners

    def _worth(self, partner, account, make="any"):
        """Someone who wants the job is more likely to say yes, so they count for a bit more."""
        return super()._worth(partner, account, make) * (1.3 if self._keen(partner) else 1.0)

    def _pick(self, pitch):
        """Put a creator who asked onto the plan or the sheet, at their price."""
        self.ensure_one()
        self._require_state(*PLANNING)
        if pitch.campaign_id != self or pitch.state not in ("new", "passed") or pitch.turned_down:
            raise UserError(_("That creator is no longer available."))
        if self.booking_ids.filtered(lambda b: b.partner_id == pitch.partner_id and b.state not in ("cancelled", "declined")):
            raise UserError(_("They're already on this campaign."))
        Booking = self.env["kol.booking"].sudo()
        kind = self._terms(pitch.partner_id)[2]
        group = pitch.group_id or self.group_ids.filtered(lambda g: not g.is_own)[:1]
        if group:
            stages = group._open_stages()
            parts = [(stages, pitch.account_id or self._main_account(pitch.partner_id), pitch.price, kind)] if group._simple() else self._group_offer(pitch.partner_id, stages, pitch.price)
            if not parts:
                raise UserError(_("They can't do everything this group does any more."))
            booking = self._book_group(group, (0, 0, pitch.partner_id.id, parts))
            booking.match_score = self._score(pitch.partner_id)
            if group.wanted and len(self.booking_ids.filtered(lambda b: b.group_id == group and b.state == "shortlisted").partner_id) > group.wanted:
                group.wanted += 1  # the brand picked this one by hand, so there's a place more
            booking = booking[:1]
        else:
            booking = Booking.create({
                "campaign_id": self.id, "partner_id": pitch.partner_id.id, "account_id": pitch.account_id.id or self._main_account(pitch.partner_id).id,
                "proposed_rate": pitch.price, "client_price": Booking._with_markup(pitch.price), "deliverables": self.env["kol.rate"]._one(pitch.account_id.platform, kind),
                "match_score": self._score(pitch.partner_id), "state": "shortlisted" if self.state == "draft" else "proposed"})
        pitch.state = "picked"
        self.sudo().plan_waiting = False
        total = sum(self.booking_ids.filtered(lambda b: b.state == "shortlisted").mapped("client_price"))
        if self.is_self_serve and total > self.budget:
            self.sudo().budget = total
        return booking

    def _build_plan(self, keep=None):
        if self.ask_only:  # the plan is whoever the brand picked
            self.ensure_one()
            self._require_state("draft")
            self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.is_own and not self._asked(b.partner_id)).unlink()
            self._match_own()
            self.sudo().plan_waiting = False
            self._settle_pitches()
            return 0
        added = super()._build_plan(keep=keep)
        self._settle_pitches()
        return added

    def _fitting(self, taken):
        """Whoever the brand said no to stays off its plan. When it picks from those who ask, so does everyone else."""
        no = self.sudo().pitch_ids.filtered("turned_down").partner_id
        return [(partner, weight) for partner, weight in super()._fitting(taken | no) if not self.ask_only or self._asked(partner)]

    def _settle_pitches(self):
        """Asks follow the plan: on it is picked, off it is still asked, and once the campaign is confirmed the rest hear no."""
        for campaign in self.sudo():
            on = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id
            for pitch in campaign.pitch_ids.filtered(lambda p: p.state in ("new", "picked", "passed")):
                state = "picked" if pitch.partner_id in on else "new" if campaign.state in PLANNING and not pitch.turned_down else "passed"
                if pitch.state != state:
                    pitch.state = state

    @api.model
    def _cron_deals(self):
        """Hourly: settle asks, tell brands who asked, and tell creators about new deals."""
        Pitch = self.env["kol.pitch"].sudo()
        self._each(Pitch.search([("state", "in", ("new", "picked"))]).campaign_id, lambda c: c._settle_pitches())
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
        if not new or not template or not self.env["res.users"]._kol_mail_on():
            return
        cap, now = config.get_int(self.env, "deal_mail_cap", 200), fields.Datetime.now()
        creators = self.env["res.partner"].sudo().search([
            ("is_kol", "=", True), ("kol_stage", "=", "roster"), ("kol_deal_mail", "=", True), ("email", "!=", False),
            "|", ("kol_deal_mail_at", "=", False), ("kol_deal_mail_at", "<", now - timedelta(hours=20))], order="kol_deal_mail_at asc nulls first, id", limit=5000)
        gone = self._spoken_for(creators)
        for partner in creators:  # whoever heard from us longest ago comes first
            if cap <= 0:
                break
            taken = gone.get(partner.id, set())
            deals = [c for c in new if c.id not in taken and (good := c._suits(partner)) is not None and (good or not c.niche_ids)][:4]
            if deals:
                said = [d.with_context(lang=partner.lang or "en_US") for d in deals]
                template.sudo().with_context(deals=[{"id": d.id, "name": d._title_for(partner), "brand": d._brand_for(partner)} for d in said]).send_mail(partner.id, force_send=False)
                partner.kol_deal_mail_at = now
                cap -= 1
        new.write({"deal_mailed": True})


class KolBookingDeals(models.Model):
    _inherit = "kol.booking"

    def action_drop(self):
        result = super().action_drop()
        self.campaign_id._settle_pitches()
        return result
