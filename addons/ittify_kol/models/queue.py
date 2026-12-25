from datetime import timedelta

from odoo import _, fields, models

# Each card on the Overview: what it counts, and the list it opens.
#   key: (model, domain builder, list title, view mode, extra context)
ASKED_AGAIN = ("booking_ids", "any", [("state", "in", ("shortlisted", "proposed")), ("client_said", "=", False), ("client_price", ">", 0)])  # somebody new or changed since the client's answer
QUEUES = {
    "briefs": ("kol.campaign", lambda env, today: [("state", "=", "draft"), ("is_self_serve", "=", False)],
               "Briefs to shortlist", "list,kanban,form", {}),
    "client_answers": ("kol.campaign", lambda env, today: [("state", "=", "proposed"), ("client_answered_on", "!=", False), "!", ASKED_AGAIN], "Clients who answered", "list,form", {}),
    "with_client": ("kol.campaign", lambda env, today: [("state", "=", "proposed"), "|", ("client_answered_on", "=", False), ASKED_AGAIN],
                    "Waiting for client approval", "list,kanban,form", {}),
    "running": ("kol.campaign", lambda env, today: [("state", "=", "running")],
                "Running campaigns", "list,kanban,form", {}),
    "not_posted": ("kol.booking", lambda env, today: [
        ("state", "=", "approved"), ("campaign_id.state", "=", "running"), "|", ("stage_id", "=", False), ("stage_id.start_date", "<=", today)],
        "Approved KOLs with no post link yet", "list,form", {}),
    "details_missing": ("kol.booking", lambda env, today: [
        ("state", "in", ("approved", "posted", "insights_due", "insights_ok")),
        ("partner_id.kol_details_received", "=", False)],
        "Booked KOLs missing IC or bank details", "list,form", {}),
    "insights_overdue": ("kol.booking", lambda env, today: [("insights_overdue", "=", True)],
                         "Insight screenshots overdue", "list,form", {}),
    "insights_due": ("kol.booking", lambda env, today: [
        ("state", "=", "insights_due"), ("insights_overdue", "=", False)],
        "Waiting for insight screenshots", "list,form", {}),
    "review": ("kol.submission", lambda env, today: [("state", "=", "review")],
               "Screenshots to review", "list,form", {}),
    "tracking_errors": ("kol.post", lambda env, today: [
        ("last_error", "!=", False), ("posted_on", ">=", today - timedelta(days=31))],
        "Posts that could not be tracked", "list,form", {}),
    "niches": ("res.partner", lambda env, today: [("is_kol", "=", True), ("kol_niche_pending", "=", True)],
               "Niche tags to confirm", "list,form", {"list_view": "ittify_kol.view_partner_kol_niche_list",
                                                      "form_view": "ittify_kol.view_partner_kol_form"}),
    "identity": ("kol.identity", lambda env, today: [("state", "=", "review")], "Identities to check", "list,form", {}),
    "applications": ("res.partner", lambda env, today: [("is_kol", "=", True), ("kol_application", "=", "new")],
                     "Creators who applied", "list,form", {"list_view": "ittify_kol.view_partner_kol_list",
                                                           "form_view": "ittify_kol.view_partner_kol_form"}),
    "no_creators": ("kol.campaign", lambda env, today: [("plan_waiting", "=", True), ("state", "=", "draft")],
                    "Brands waiting for creators", "list,form", {}),
    "wished": ("res.partner", lambda env, today: [("is_kol", "=", True), ("kol_stage", "=", "prospect"), ("kol_approach_ids", "=", False), ("kol_wish_ids.state", "=", "asking")],
               "Creators a brand asked for", "list,form", {}),
    "followups": ("res.partner", lambda env, today: [("is_kol", "=", True), ("kol_stage", "=", "prospect"), ("kol_approach_ids", "any", [
        ("state", "=", "sent"), ("how", "!=", "email"), ("again_at", "=", False), ("sent_at", "<", fields.Datetime.now() - timedelta(days=3))])], "No answer yet", "list,form", {}),
    "prospects": ("res.partner", lambda env, today: [
        ("is_kol", "=", True), ("kol_stage", "=", "prospect"), ("kol_application", "=", False), ("kol_brand_link_ids", "=", False), ("kol_approach_ids", "=", False), ("kol_reach_no", "=", False)],
                  "Prospects to reach out to", "list,form", {"list_view": "ittify_kol.view_partner_kol_list",
                                                             "form_view": "ittify_kol.view_partner_kol_form"}),
    "to_report": ("kol.campaign", lambda env, today: [("state", "=", "insights")],
                  "Campaigns to report to client", "list,kanban,form", {}),
    "to_verify": ("kol.account", lambda env, today: [("verify_asked", "=", True)], "Accounts to verify by hand", "list,form", {}),
    "new_brands": ("res.partner", lambda env, today: [("is_brand", "=", True), ("is_company", "=", True), ("kol_brand_seen", "=", False)], "New brands", "list,form", {}),
    "sales_open": ("kol.campaign", lambda env, today: [("id", "in", env["kol.campaign"].sudo()._sales_over(15).ids)], "Commission to settle", "list,form", {}),
    "refunds_failed": ("kol.campaign", lambda env, today: [("refund_ids.state", "=", "failed")], "Refunds Stripe turned down", "list,form", {}),
    "odd_posts": ("kol.post", lambda env, today: [("odd", "!=", False), ("odd_ok", "=", False), ("booking_id.state", "in", ("posted", "insights_due", "insights_ok", "billed"))],
                  "Posts to check", "list,form", {}),
    "gone_posts": ("kol.post", lambda env, today: [("gone_on", "!=", False), ("gone_ok", "=", False), ("campaign_id.is_practice", "=", False)], "Posts that came down", "list,form", {}),
    "talks": ("kol.campaign", lambda env, today: env["kol.campaign"]._team_talks(), "Creators waiting for an answer", "list,form", {}),
    "cases": ("kol.case", lambda env, today: [("state", "=", "team")], "Problems to decide", "list,form", {}),
    "questions": ("kol.campaign", lambda env, today: env["kol.campaign"]._team_questions(), "Questions to answer", "list,form", {}),
    "on_hold": ("kol.campaign", lambda env, today: [("money_hold", "!=", False)], "Campaigns with payouts on hold", "list,form", {}),
    "pay_soon": ("kol.booking", lambda env, today: [
        ("state", "=", "billed"), ("payment_due_date", "<=", today + timedelta(days=7))],
        "KOL payments due within 7 days", "list", {"payment_list": True}),
    "to_pay": ("kol.booking", lambda env, today: [("state", "=", "billed"), ("payout_id", "=", False), ("campaign_id.money_hold", "=", False), ("case_ids", "not any", [("state", "!=", "closed")]),
                                                  ("partner_id.kol_details_received", "=", True)],  # what is held up shows under its own reason
               "All KOL payments to send to finance", "list", {"payment_list": True}),
}


class KolQueue(models.Model):
    """A card on the Overview: a count of records that need someone's attention."""

    _name = "kol.queue"
    _description = "Overview card"
    _order = "section, sequence"

    name = fields.Char(required=True, translate=True)
    description = fields.Char(translate=True)
    key = fields.Selection([(k, k) for k in QUEUES], required=True)
    section = fields.Selection([("1_sell", "Selling"), ("2_run", "Running"), ("3_close", "Closing and paying")],
                               required=True)
    sequence = fields.Integer(default=10)
    is_alert = fields.Boolean(help="Shown in red when the count is above zero.")
    manager_only = fields.Boolean()
    count = fields.Integer(compute="_compute_count")

    def _domain(self):
        self.ensure_one()
        model, domain = QUEUES[self.key][:2]
        own = {"kol.campaign": [("is_own", "=", False)], "kol.booking": [("is_own", "=", False)], "kol.post": [("booking_id.is_own", "=", False)]}.get(model, [])  # companies run their own
        return domain(self.env, fields.Date.context_today(self)) + own

    def _compute_count(self):
        for queue in self:
            queue.count = self.env[QUEUES[queue.key][0]].search_count(queue._domain())

    def action_open(self):
        self.ensure_one()
        model, _domain, title, views, context = QUEUES[self.key]
        action = {
            "type": "ir.actions.act_window",
            "name": _(title),
            "res_model": model,
            "view_mode": views,
            "domain": self._domain(),
            "context": dict(context),
        }
        if context.get("payment_list"):
            action["views"] = [(self.env.ref("ittify_kol.view_kol_payment_list").id, "list")]
        if context.get("list_view"):
            action["views"] = [(self.env.ref(context["list_view"]).id, "list"), (self.env.ref(context["form_view"]).id, "form")]
            action["context"] = {}
        return action
