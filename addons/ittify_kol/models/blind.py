"""Who a job is for stays between the brand and InstaKOL until a creator says yes.

A deal, an offer, its email, a WhatsApp message and a connected app say what kind of product it is, what to make, when, and what it pays. Not the brand, the product, a link or the
brief: a competitor who signs up as a creator learns nothing, and nobody can take a brief elsewhere and do it for less. The yes opens everything. Whoever then finds that it isn't for
them has a day to hand it back without it counting against them, a few times.

What not everybody promotes (alcohol, loans, ...) is always said before the yes, and whoever never does it isn't asked at all.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models

from ..services import config, words
from .selfserve import ACCEPTED

LOOKS = 3        # jobs somebody may hand back this way in LOOKS_DAYS; after that it counts like any other
LOOKS_DAYS = 90


class KolTouchy(models.Model):
    _name = "kol.touchy"
    _description = "What not every creator promotes"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True, help="services/words.py finds it in a brief by these.")
    sequence = fields.Integer(default=10)

    _sql_constraints = [("code_unique", "unique(code)", "This one exists already.")]


class ResPartnerBlind(models.Model):
    _inherit = "res.partner"

    kol_never_ids = fields.Many2many("kol.touchy", string="Doesn't promote")
    kol_tied_ids = fields.Many2many("kol.niche", "kol_partner_tied_rel", string="Tied to another brand for", help="Under contract with one brand, so no other of that kind until the date.")
    kol_tied_until = fields.Date("Tied until")

    def _kol_looks(self):
        """How often they said yes, saw who it was for, and handed it back lately."""
        self.ensure_one()
        since = fields.Datetime.now() - timedelta(days=LOOKS_DAYS)
        return len(self.sudo().kol_booking_ids.filtered(lambda b: b.ended_how == "looked" and b.ended_at and b.ended_at > since).campaign_id)


class KolCampaignBlind(models.Model):
    _inherit = "kol.campaign"

    hide_brand = fields.Boolean("Creators see who it's for after their yes", default=True)
    teaser = fields.Char("What they read before that", help="What the product is, without its name.")
    touchy_ids = fields.Many2many("kol.touchy", string="Not for everyone", help="Said before a creator answers. Whoever doesn't promote it isn't asked.")
    visit_area = fields.Char("Area of the visit", help="Creators see it before they say yes. The address comes after.")

    def _house(self):
        """The brand's name, for whoever may read it."""
        self.ensure_one()
        return self.client_id.commercial_partner_id.name or ""

    def _blind(self):
        """Whether this campaign hides who it's for at all. A company asks its own creators itself."""
        self.ensure_one()
        return bool(self.hide_brand and not self.is_own)

    def _known_to(self, partner):
        """Whether this creator may read the brand, the product and the brief."""
        self.ensure_one()
        if not self._blind():
            return True
        return bool(self.sudo()._all("booking_ids").filtered(lambda b: b.partner_id == partner and (b.is_own or b.knows or b.state in ACCEPTED)))

    def _kind(self):
        """What creators read instead of the name: 'A beauty brand'."""
        self.ensure_one()
        names = self.with_context(lang="en_US").niche_ids.mapped("name")
        first = (words.niches(self.product_name or self.name, self.brief, names) or names or [""])[0]
        return {"Beauty": _("A beauty brand"), "Fashion": _("A fashion brand"), "Food": _("A food or drinks brand"), "Travel": _("A travel brand"), "Parenting": _("A brand for parents"),
                "Tech": _("A tech brand"), "Gaming": _("A gaming brand"), "Fitness": _("A fitness brand"), "Lifestyle": _("A lifestyle brand"), "Finance": _("A finance brand"),
                "Automotive": _("A car or motorbike brand"), "Home and living": _("A home brand")}.get(first) or _("A brand")

    def _title_for(self, partner):
        """What this creator calls the job: its name, or what the product is in a few words."""
        self.ensure_one()
        return self.name if self._known_to(partner) else self.teaser or self._kind()

    def _brand_for(self, partner):
        self.ensure_one()
        return self._house() if self._known_to(partner) else self._kind()

    def _picture_for(self, partner):
        """The drawing: of the product, or of its kind."""
        self.ensure_one()
        return self._picture() if self._known_to(partner) else words.picture("", self.with_context(lang="en_US").niche_ids.mapped("name"))

    def _nameless(self, text):
        """A brand's own words for creators who don't know it yet, without its name, the product's and any address."""
        self.ensure_one()
        return words.nameless(text or "", [self._house(), self.client_id.commercial_partner_id.name], self.product_name or self.name, re.findall(r"@[\w.]+", f"{self.brief or ''} {self.must_do or ''}"))

    # ------------------------------------------------------------ who isn't asked

    def _clashes(self, partner):
        """Something this creator doesn't promote, or they're under contract with another brand of this kind."""
        self.ensure_one()
        if self.touchy_ids & partner.kol_never_ids:
            return True
        return bool(partner.kol_tied_until and self.niche_ids[:1] & partner.kol_tied_ids and (self.start_date or fields.Date.context_today(self)) <= partner.kol_tied_until)

    def _candidate_domain(self):
        domain = super()._candidate_domain()
        return domain + [("kol_never_ids", "not in", self.touchy_ids.ids)] if self.touchy_ids else domain

    def _fitting(self, taken):
        return [(partner, weight) for partner, weight in super()._fitting(taken) if not self._clashes(partner)]

    def _suits(self, partner):
        return None if self._clashes(partner) else super()._suits(partner)

    @api.model
    def _touchy_in(self, *texts):
        """What a brief should say it is, by the words in it."""
        return self.env["kol.touchy"].sudo().search([("code", "in", words.touchy(" ".join(t or "" for t in texts)))])


class KolBookingBlind(models.Model):
    _inherit = "kol.booking"

    knows = fields.Boolean("Knows who it's for", readonly=True, copy=False)
    free_until = fields.Datetime("Can hand it back freely until", readonly=True, copy=False)
    ended_at = fields.Datetime(readonly=True, copy=False)

    def _known(self):
        self.ensure_one()
        return self.campaign_id._known_to(self.partner_id)

    def _title(self):
        self.ensure_one()
        return self.campaign_id._title_for(self.partner_id)

    def _brand(self):
        self.ensure_one()
        return self.campaign_id._brand_for(self.partner_id)

    def _look(self):
        self.ensure_one()
        return self.campaign_id._picture_for(self.partner_id)

    def action_kol_accept(self):
        """The yes opens the brief. They have a day to read it and hand the job back."""
        for pack in self.sudo()._packs():
            first = pack[:1]
            if first.campaign_id._blind() and not first._known():
                offer, hours = first._offer(), config.get_int(self.env, "look_hours", 24)
                until = fields.Datetime.now() + timedelta(hours=hours)
                free = hours and first.partner_id._kol_looks() < LOOKS
                offer.write({"knows": True, "free_until": until if free else False})
        return super().action_kol_accept()

    def _still_free(self):
        """Whether handing it back now doesn't count."""
        self.ensure_one()
        return bool(self.free_until and self.free_until > fields.Datetime.now())

    def _left_how(self):
        return "looked" if self._still_free() else super()._left_how()

    def _end(self, how, reason=""):
        self.sudo().write({"ended_at": fields.Datetime.now()})
        return super()._end(how, reason)
