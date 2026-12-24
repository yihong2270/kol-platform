"""The team's numbers: what a year brought, month by month, and what it teaches about brands, creators and platforms. For campaign managers, because fees and
margin are in it. Sales are what brands pay without service tax, counted in the month a campaign starts, like the home page does."""
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_date

from ..services import makes
from .dashboard import BOOKED_STATES
from .selfserve import ACCEPTED


class KolNumbers(models.AbstractModel):
    _inherit = "kol.dashboard"

    @api.model
    def _numbers(self, year):
        if not self.env.user.has_group("ittify_kol.group_kol_manager"):
            raise AccessError(_("Only campaign managers see fees and margin."))
        first, last, today = date(year, 1, 1), date(year, 12, 31), fields.Date.context_today(self)
        campaigns = self.env["kol.campaign"].search([("is_own", "=", False), ("is_practice", "=", False), ("state", "in", BOOKED_STATES), ("start_date", ">=", first), ("start_date", "<=", last)])
        jobs = campaigns.booking_ids.filtered(lambda b: b.state in ACCEPTED and not b.is_own)
        months = []
        for i in range(12):
            start = first + relativedelta(months=i)
            if start > today and not any(c.start_date >= start for c in campaigns):
                break
            sales, fees, count = self._totals(start, start + relativedelta(months=1) - timedelta(days=1))
            months.append({"label": format_date(self.env, start, date_format="MMMM"), "short": format_date(self.env, start, date_format="MMM"), "sales": sales, "fees": fees, "margin": sales - fees,
                           "percent": 100.0 * (sales - fees) / sales if sales else 0.0, "campaigns": count})
        while len(months) > 1 and not months[0]["campaigns"]:
            months.pop(0)  # a year starts with its first campaign
        total = {key: sum(m[key] for m in months) for key in ("sales", "fees", "margin", "campaigns")}
        total["percent"] = 100.0 * total["margin"] / total["sales"] if total["sales"] else 0.0
        return {"year": year, "months": months, "total": total, "peak": max([m["sales"] for m in months] or [0]) or 1, "brands": self._numbers_brands(campaigns), "creators": self._numbers_creators(jobs),
                "platforms": self._numbers_platforms(jobs), "steps": self._numbers_steps(first, last), "years": self._numbers_years(today)}

    def _numbers_years(self, today):
        self.env.cr.execute("SELECT DISTINCT extract(year FROM start_date)::int FROM kol_campaign WHERE start_date IS NOT NULL AND NOT coalesce(is_own, false) AND NOT coalesce(is_practice, false) AND state IN %s", (BOOKED_STATES,))
        return sorted({row[0] for row in self.env.cr.fetchall()} | {today.year}, reverse=True)

    def _numbers_brands(self, campaigns):
        rows = []
        for brand, theirs in campaigns.grouped(lambda c: c.client_id.commercial_partner_id).items():
            sales, fees = sum(c._without_tax(c.total_client) for c in theirs), sum(theirs.mapped("total_fees"))
            rows.append({"id": brand.id, "name": brand.name, "campaigns": len(theirs), "sales": sales, "margin": sales - fees, "percent": 100.0 * (sales - fees) / sales if sales else 0.0, "views": sum(theirs.mapped("total_views"))})
        return sorted(rows, key=lambda r: -r["sales"])

    def _numbers_creators(self, jobs):
        """Who brought the most views for their fee, and who can be relied on."""
        rows = []
        for creator, theirs in jobs.grouped("partner_id").items():
            seen = theirs.filtered(lambda b: b.post_ids and b.stage_id.make not in makes.OVER)
            views, fees = sum(p.at_views or p.views for p in seen.post_ids), sum(seen.mapped("agreed_fee"))
            rows.append({"id": creator.id, "name": creator.name, "jobs": len(theirs.campaign_id), "fees": sum(theirs.mapped("agreed_fee")), "views": views, "cpm": 1000.0 * fees / views if views else 0.0, "missed": creator.kol_missed})
        return sorted(rows, key=lambda r: (not r["cpm"], r["cpm"], -r["fees"]))

    def _numbers_platforms(self, jobs):
        names, rows = dict(self.env["kol.post"]._fields["platform"]._description_selection(self.env)), []
        for platform, posts in jobs.post_ids.filtered(lambda p: p.content_format not in makes.OVER).grouped("platform").items():
            fees = sum(b.agreed_fee / max(len(b.post_ids), 1) * len(b.post_ids & posts) for b in posts.booking_id)
            views, engaged = sum(p.at_views or p.views for p in posts), sum(p.at_engagements or p.engagements for p in posts)
            rows.append({"code": platform, "name": names.get(platform), "posts": len(posts), "views": views, "rate": 100.0 * engaged / views if views else 0.0, "cpm": 1000.0 * fees / views if views else 0.0})
        return sorted(rows, key=lambda r: -r["posts"])

    def _numbers_steps(self, first, last):
        """How far brands that signed up by themselves this year got."""
        brands = self.env["res.partner"].with_context(active_test=False).search([("is_brand", "=", True), ("is_company", "=", True), ("create_date", ">=", first), ("create_date", "<", last + timedelta(days=1))])
        campaigns = self.env["kol.campaign"].search([("client_id.commercial_partner_id", "in", brands.ids), ("is_self_serve", "=", True), ("is_own", "=", False), ("is_practice", "=", False)])
        paid = campaigns.filtered("amount_paid").grouped(lambda c: c.client_id.commercial_partner_id)
        return [(_("Signed up"), len(brands)), (_("Got a plan"), len(campaigns.client_id.commercial_partner_id)), (_("Paid"), len(paid)), (_("Came back"), len([1 for theirs in paid.values() if len(theirs) > 1]))]
