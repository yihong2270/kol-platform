import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

TIMEZONE = "Asia/Kuala_Lumpur"


class KolSetup(models.AbstractModel):
    """One-off company setup for ITTIFY. Safe to run on every start: each step only runs when needed."""

    _name = "kol.setup"
    _description = "ITTIFY company setup"

    @api.model
    def _setup_company(self):
        env = self.sudo().env
        company = env.ref("base.main_company")
        malaysia = env.ref("base.my")
        myr = env.ref("base.MYR")
        has_entries = bool(env["account.move"].search_count([("company_id", "=", company.id)], limit=1))

        if company.name in ("My Company", "YourCompany"):
            company.name = "ITTIFY"
        if not myr.active:
            myr.active = True
        if has_entries:
            # Currency and chart of accounts cannot change once there are accounting entries.
            if company.currency_id != myr or company.chart_template != "my":
                _logger.warning("ITTIFY setup: accounting entries exist, currency/chart left unchanged.")
        else:
            if company.country_id != malaysia:
                company.country_id = malaysia
            if company.currency_id != myr:
                company.currency_id = myr
            if company.chart_template != "my":
                env["account.chart.template"].try_loading("my", company, install_demo=False)
                _logger.info("ITTIFY setup: Malaysian chart of accounts loaded.")
        users = env["res.users"].with_context(active_test=False).search([("share", "=", False), ("tz", "!=", TIMEZONE)])
        users.write({"tz": TIMEZONE})
        env["res.partner"].search([("tz", "=", False), ("is_kol", "=", True)]).write({"tz": TIMEZONE})
        return True
