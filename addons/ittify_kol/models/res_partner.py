from odoo import api, fields, models

from ..services import vault, words


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_kol = fields.Boolean("Is a KOL", index=True)
    kol_account_ids = fields.One2many("kol.account", "partner_id", string="Social accounts")
    kol_niche_ids = fields.Many2many("kol.niche", string="Niches")
    kol_niche_locked = fields.Boolean(
        "Niches set by staff", help="When ticked, AI re-tagging never overwrites these niches.")
    kol_language_ids = fields.Many2many("kol.language", string="Content languages")
    kol_location = fields.Char("Based in")
    kol_bio = fields.Text("Bio")
    kol_manager_id = fields.Many2one("res.users", string="KOL manager")
    kol_reliability = fields.Selection(
        [("1", "Poor"), ("2", "Fair"), ("3", "Good"), ("4", "Very good"), ("5", "Excellent")],
        string="Reliability")
    kol_notes = fields.Text("Internal notes")
    kol_booking_ids = fields.One2many("kol.booking", "partner_id", string="Bookings")
    kol_booking_count = fields.Integer(compute="_compute_kol_booking_count")
    kol_rate_ids = fields.One2many("kol.rate", "partner_id", string="Usual rates")
    kol_portal_state = fields.Selection(
        [("none", "Not invited"), ("invited", "Invited, not signed in yet"), ("active", "Uses the portal")],
        string="KOL portal", compute="_compute_kol_portal_state")

    @api.model
    def _first(self, name=None):
        """How to greet them, or whoever is called `name`."""
        return words.first_name(name if name is not None else self.name)

    @api.depends("user_ids.login_date")
    def _compute_kol_portal_state(self):
        for partner in self:
            users = partner.sudo().with_context(active_test=False).user_ids.filtered("share")
            partner.kol_portal_state = "active" if any(users.mapped("login_date")) else ("invited" if users else "none")
    kol_total_followers = fields.Integer("Followers (all platforms)", compute="_compute_kol_reach", store=True)
    kol_platforms = fields.Char("Platforms", compute="_compute_kol_reach", store=True)
    kol_best_median_views = fields.Integer("Median views (best account)", compute="_compute_kol_reach", store=True)

    @api.depends("kol_account_ids.followers", "kol_account_ids.platform", "kol_account_ids.median_views", "kol_account_ids.active")
    def _compute_kol_reach(self):
        labels = dict(self.env["kol.account"]._fields["platform"].selection)
        for partner in self:
            accounts = partner.kol_account_ids
            partner.kol_total_followers = sum(accounts.mapped("followers"))
            partner.kol_platforms = ", ".join(labels.get(p, p) for p in sorted(set(accounts.mapped("platform"))))
            partner.kol_best_median_views = max(accounts.mapped("median_views") or [0])

    # Sensitive: only campaign managers can read these fields.
    kol_legal_name = fields.Char("Legal name (as in IC)", groups="ittify_kol.group_kol_manager", copy=False)
    kol_ic_number = fields.Char("IC number", groups="ittify_kol.group_kol_manager", copy=False,
                                compute="_compute_kol_ic", inverse="_inverse_kol_ic")
    kol_ic_locked = fields.Char(copy=False, groups=fields.NO_ACCESS, help="The IC number, encrypted. See services/vault.py.")
    kol_details_received = fields.Boolean(
        "Details received", compute="_compute_kol_details_received", store=True,
        help="Shows that IC and bank details were submitted, without showing them.")
    kol_details_received_at = fields.Datetime(copy=False)
    kol_privacy_consent_at = fields.Datetime("Privacy consent given", copy=False)

    @api.depends("kol_ic_locked")
    def _compute_kol_ic(self):
        for partner in self:
            partner.kol_ic_number = vault.unlock(partner.sudo().kol_ic_locked) or False

    def _inverse_kol_ic(self):
        for partner in self:
            partner.sudo().kol_ic_locked = vault.lock(partner.kol_ic_number) if partner.kol_ic_number else False

    @api.depends("kol_details_received_at")
    def _compute_kol_details_received(self):
        for partner in self:
            partner.kol_details_received = bool(partner.kol_details_received_at)

    def _compute_kol_booking_count(self):
        for partner in self:
            partner.kol_booking_count = len(partner.kol_booking_ids)

    def action_view_kol_bookings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Bookings",
            "res_model": "kol.booking",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }

    def action_invite_kol_portal(self):
        """Opens Odoo's standard portal invitation wizard: the KOL gets an email to set a password."""
        return {
            "type": "ir.actions.act_window",
            "name": "Invite to KOL portal",
            "res_model": "portal.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"active_ids": self.ids, "active_model": "res.partner"},
        }
