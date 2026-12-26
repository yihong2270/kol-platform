"""Creators who put themselves forward at /join. They wait as prospects until staff say yes, then brands can book them."""
from odoo import _, api, fields, models

from ..services import notes

RATE_FORMAT = {"instagram": "Reel", "tiktok": "Video", "youtube": "Video", "facebook": "Post", "xhs": "Note"}


class ResPartnerJoin(models.Model):
    _inherit = "res.partner"

    kol_application = fields.Selection([("new", "To check"), ("accepted", "Accepted"), ("declined", "Declined")],
                                       string="Application", index=True, copy=False)

    def _kol_add_account(self, found, followers, views, price):
        """One account with the creator's own numbers. `found` is what profile_from_link() returned.

        Brands can already book someone on the roster, so their new account stays archived until staff have looked at it."""
        self.ensure_one()
        platform, handle, external, link = found
        self.env["kol.forgotten"]._back(platform, handle)
        known = self.env["kol.account"].with_context(active_test=False).search([("platform", "=", platform), ("handle", "=ilike", handle)], limit=1)
        if known and known.partner_id != self:  # on a company's list or found in a search, and nobody's until now
            self._kol_absorb(known.partner_id)
        if known:
            known.write({"followers": known.followers or int(followers), "median_views": known.median_views or int(views),
                         "active": self.kol_stage == "prospect", "profile_url": known.profile_url or link})
        account = known or self.env["kol.account"].create({
            "partner_id": self.id, "platform": platform, "handle": handle, "external_id": external, "profile_url": link,
            "followers": int(followers), "median_views": int(views), "active": self.kol_stage == "prospect"})
        if price > 0:
            self.env["kol.rate"].create({"partner_id": self.id, "platform": platform, "price": price,
                                         "content_format": RATE_FORMAT[platform]})
        if platform != "facebook":
            account.with_delay(priority=10, description=f"First read of {handle}")._track()
        return account

    def action_kol_to_roster(self):
        checked = self.filtered(lambda p: p.kol_application == "new")
        applied = checked.filtered(lambda p: p.kol_stage == "prospect")
        result = super().action_kol_to_roster()
        checked.write({"kol_application": "accepted"})
        checked.with_context(active_test=False).kol_account_ids.write({"active": True})
        template = self.env.ref("ittify_kol.mail_template_kol_accepted", raise_if_not_found=False)
        for partner in applied.filtered("email"):
            if template:
                template.sudo().send_mail(partner.id, force_send=False)
        return result

    def action_kol_decline_application(self):
        for partner in self.filtered(lambda p: p.kol_application == "new"):
            partner.write({"kol_application": "declined", "kol_stage": "prospect"})
            notes.post(partner, _("Application declined by %s.", self.env.user.name))


class KolCampaignWaiting(models.Model):
    _inherit = "kol.campaign"

    plan_waiting = fields.Boolean("Waiting for creators", index=True, copy=False, readonly=True,
                                  help="A brand's brief nobody fits yet. It is tried again every hour.")

    def _build_plan(self, keep=None):
        added = super()._build_plan(keep=keep)
        self.sudo().plan_waiting = self.is_self_serve and not self.booking_ids.filtered(lambda b: b.state == "shortlisted")
        return added

    @api.model
    def _cron_self_serve(self):
        result = super()._cron_self_serve()
        self._retry_waiting()
        self._practice_clean()
        return result

    def _retry_waiting(self):
        """Briefs that found nobody: look again as creators join, and tell the brand once there is a plan."""
        soonest = fields.Date.add(fields.Date.context_today(self), days=3)

        def look(campaign):
            # The quick estimate first: most hours nobody new has joined.
            if (campaign.first_ids or self._brand_estimate(campaign.budget, campaign.platform_ids.mapped("code"))["creators"]) and campaign._build_plan():
                campaign._notify_brand("mail_template_brand_plan")
        self._each(self.sudo().search([("plan_waiting", "=", True), ("state", "=", "draft"), ("start_date", ">=", soonest)]), look)
