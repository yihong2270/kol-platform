"""Who is buying: a brand for itself, or an agency for its clients.

A company can keep several brands apart. Each brand has a name, rules that go into every brief and its own campaigns, and people can be limited to some of them. A company with one
brand never sees any of this; an agency says for whom each campaign is.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import links

MOST_HOUSES = 200
CLIENT_KINDS = [("brand", "A brand"), ("agency", "An agency")]


class KolHouse(models.Model):
    _name = "kol.house"
    _description = "A brand that a company runs campaigns for"
    _order = "name, id"

    company_id = fields.Many2one("res.partner", "Company", required=True, ondelete="cascade", index=True)
    name = fields.Char(required=True)
    website = fields.Char()
    must_do = fields.Text("In every post")
    must_not = fields.Text("To avoid")
    avoid_brands = fields.Char("Competitors")
    touchy_ids = fields.Many2many("kol.touchy", string="Not for everyone")
    active = fields.Boolean(default=True)
    campaign_ids = fields.One2many("kol.campaign", "house_id")
    user_ids = fields.Many2many("res.users", "kol_house_users_rel", "house_id", "user_id", string="People who only see this brand")

    @api.model
    def _of(self, company, user=None):
        """The brands of a company, or those of them this person may see."""
        found = self.sudo().search([("company_id", "=", company.id)])
        return found & user.sudo().kol_house_ids if user and user.sudo().kol_house_ids else found

    @api.model
    def _named(self, company, name):
        """This company's brand with that name. A new one is made for it."""
        name, House = " ".join((name or "").split())[:60], self.sudo().with_context(active_test=False)
        if not name:
            return House.browse()
        known = House.search([("company_id", "=", company.id), ("name", "=ilike", name.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_"))], limit=1)
        if known:
            known.active = True
            return known
        if House.search_count([("company_id", "=", company.id)]) >= MOST_HOUSES:
            raise UserError(_("That's the most brands one company can have."))
        return House.create({"company_id": company.id, "name": name})

    def _into(self, values):
        """A brief with this brand's own rules in it. What the brief says already isn't said twice."""
        self.ensure_one()
        for name, joint in (("must_do", "\n"), ("must_not", "\n"), ("avoid_brands", ", ")):
            ours, typed = (self[name] or "").strip(), (values.get(name) or "").strip()
            if ours and ours not in typed:
                values[name] = joint.join(filter(None, [ours, typed]))
        if self.touchy_ids:
            values["touchy_ids"] = [(6, 0, list({*(values.get("touchy_ids") or [(6, 0, [])])[0][2], *self.touchy_ids.ids}))]
        return {**values, "house_id": self.id}

    def _save(self, typed, touchy=()):
        """What the page of a brand says."""
        self.ensure_one()
        name, twin = " ".join((typed.get("name") or "").split())[:60], self.with_context(active_test=False)._of(self.company_id) - self
        if not name:
            raise UserError(_("A brand needs a name."))
        if name.lower() in [h.name.lower() for h in twin]:
            raise UserError(_("You already have a brand called %s.", name))
        self.write({"name": name, "website": links.web(typed.get("website")) or False, "must_do": (typed.get("must_do") or "").strip()[:1000] or False, "must_not": (typed.get("must_not") or "").strip()[:800] or False,
                    "avoid_brands": (typed.get("avoid") or "").strip()[:150] or False, "touchy_ids": [(6, 0, list(touchy))]})

    def _sums(self):
        """{brand: (campaigns, how many are going, spent after refunds, views)}"""
        found = {}
        for house in self:
            here = house.sudo().campaign_ids.filtered(lambda c: not c.is_practice)
            found[house] = (len(here), len(here.filtered(lambda c: c.state in ("approved", "running", "insights"))), sum(here.mapped("amount_paid")) - sum(here.mapped("amount_refunded")), sum(here.mapped("total_views")))
        return found


class KolCampaignHouse(models.Model):
    _inherit = "kol.campaign"

    house_id = fields.Many2one("kol.house", "For the brand", index=True, ondelete="set null")

    def _house(self):
        """The brand a campaign is for. An agency runs it, but creators and reports go by its client's name."""
        self.ensure_one()
        return self.house_id.sudo().name or super()._house()

    def _through(self):
        """The company that runs it for that brand, when they aren't the same."""
        self.ensure_one()
        company = self.client_id.commercial_partner_id.name or ""
        return company if company.strip().lower() != self._house().strip().lower() else ""

    @api.model_create_multi
    def create(self, vals_list):
        campaigns = super().create(vals_list)
        for campaign, vals in zip(campaigns, vals_list):  # an agency's client doesn't have to see what the agency pays
            if "report_show_cost" not in vals and campaign.client_id.commercial_partner_id.kol_client_kind == "agency":
                campaign.report_show_cost = False
        return campaigns


class ResPartnerClient(models.Model):
    _inherit = "res.partner"

    kol_client_kind = fields.Selection(CLIENT_KINDS, "Kind of client", default="brand")
    kol_house_list_ids = fields.One2many("kol.house", "company_id")


class ResUsersClient(models.Model):
    _inherit = "res.users"

    kol_house_ids = fields.Many2many("kol.house", "kol_house_users_rel", "user_id", "house_id", string="Only sees these brands", context={"active_test": False})

    def _kol_sees(self, campaign):
        """Whether this person of a company may open one of its campaigns."""
        self.ensure_one()
        mine = self.sudo().kol_house_ids
        return not mine or campaign.sudo().house_id in mine

    def _kol_seen(self):
        """The same as a domain on campaigns."""
        self.ensure_one()
        mine = self.sudo().kol_house_ids
        return [("house_id", "in", mine.ids)] if mine else []
