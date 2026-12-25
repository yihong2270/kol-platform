from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_date

from ..services import config, dates, words

BOOKED_STATES = ("approved", "running", "insights", "reporting", "done")


class KolDashboard(models.AbstractModel):
    """Numbers for the staff home page. One call returns everything, already formatted for display."""

    _name = "kol.dashboard"
    _description = "KOL dashboard"

    @api.model
    def get_data(self):
        if not self.env.user.has_group("ittify_kol.group_kol_staff"):
            raise AccessError(_("The KOL dashboard is for campaign staff."))
        today = fields.Date.context_today(self)
        return {
            "user": words.first_name(self.env.user.name),
            "today": format_date(self.env, today, date_format="EEEE d MMMM"),
            "is_manager": self.env.user.has_group("ittify_kol.group_kol_manager"),
            "needs": self._needs(),
            "pipeline": self._pipeline(),
            "money": self._money(today),
            "months": self._months(today),
            "deadlines": self._deadlines(today),
            "roster": self._roster(),
            "board": self._board(today),
        }

    # ------------------------------------------------------------ parts

    def _money_text(self, amount):
        currency = self.env.company.currency_id
        return f"{currency.symbol} {amount:,.0f}"

    THEIR_TURN = ("with_client", "details_missing", "not_posted", "insights_due")  # a brand or a creator has to move first

    def _needs(self):
        queues = self.env["kol.queue"].search([("key", "!=", "running")])
        rows = [{"id": q.id, "key": q.key, "name": q.name, "description": q.description, "count": q.count, "alert": q.is_alert, "waits": q.key in self.THEIR_TURN}
                for q in queues]
        if any(r["key"] == "pay_soon" and r["count"] for r in rows):  # the same payments, seen twice
            rows = [r for r in rows if r["key"] != "to_pay"]
        if self.env.user.has_group("base.group_system"):
            disk = self.env["kol.setup"].sudo()._storage()
            if disk["low"]:
                rows.append({"id": 0, "key": "storage", "name": _("Storage is almost full"), "description": _("%s used. Make the volume bigger in Railway.", disk["text"]), "count": 1, "alert": True, "waits": False})
        # Problems first, then the rest of the open work; empty queues are left out.
        return sorted((r for r in rows if r["count"]), key=lambda r: (r["waits"], not r["alert"], -r["count"]))

    def _board(self, today, weeks=8, limit=16):
        """The schedule board: open campaigns on an eight-week strip, starting last week."""
        start = today - timedelta(days=today.weekday() + 7)
        days = weeks * 7
        last = start + timedelta(days=days)

        def left(day):
            return max(0.0, min(100.0, 100.0 * (day - start).days / days))

        def bar(first, end):
            if not first or not end or end <= start or first >= last:
                return False
            return {"left": round(left(first), 2), "width": round(max(left(end) - left(first), 0.8), 2)}

        rows, days_paid = [], dates.month_days(config.get(self.env, "pay_days"))
        unpaid = [("is_self_serve", "=", True), ("state", "=", "draft")]  # a brand's plan it hasn't paid for is nobody's work yet
        campaigns = self.env["kol.campaign"].search(
            [("is_own", "=", False), ("state", "!=", "done"), ("start_date", "!=", False), ("start_date", "<", last), "!", "&", *unpaid], order="start_date, id")
        for campaign in campaigns:
            end, results = campaign.end_date or campaign.start_date, campaign._results_by()
            insights_end = max(results or end, end) + timedelta(days=1)
            pay = dates.pay_day(max(results or end, end) if campaign.group_ids else end, int(campaign.payment_term_days or 30), days_paid)
            live = bar(campaign.start_date, end + timedelta(days=1))
            insights = bar(end + timedelta(days=1), insights_end)
            pay_mark = round(left(pay), 2) if start <= pay < last else False
            if campaign.state in ("draft", "proposed"):  # nothing is promised yet, so only the hoped-for dates
                insights = pay_mark = False
            if not live and not insights and pay_mark is False:
                continue
            rows.append({"id": campaign.id, "name": campaign.name, "client": campaign.client_id.commercial_partner_id.name,
                         "state": campaign.state, "live": live, "insights": insights, "pay": pay_mark,
                         "pay_text": _("Pay %s", format_date(self.env, pay, date_format="d MMM")),
                         "late": campaign.overdue_count, "review": campaign.review_count, **self._board_labels(campaign),
                         "title": f"{format_date(self.env, campaign.start_date, date_format='d MMM')} to "
                                  f"{format_date(self.env, end, date_format='d MMM')}"})
        now = round(left(today) + 50.0 / days, 2)
        marks = [{"label": format_date(self.env, start + timedelta(days=7 * i), date_format="d MMM"),
                  "left": round(100.0 * i / weeks, 2), "now": False} for i in range(weeks)]
        marks[(today - start).days // 7] = {"label": _("Today"), "left": now, "now": True}  # takes the place of its own week
        return {"weeks": marks, "today": now, "rows": rows[:limit], "more": max(0, len(rows) - limit), "unpaid": self.env["kol.campaign"].search_count([("is_own", "=", False), *unpaid])}

    def _board_labels(self, campaign):
        """What each bar says: counts of creators, so the board can be read without opening anything."""
        bookings = campaign.booking_ids.filtered(lambda b: not b.is_sales)
        booked = bookings.filtered(lambda b: b.state in ("approved", "posted", "insights_due", "insights_ok", "billed", "paid"))
        total = len(booked)  # one for each stage a creator does, so a bar fills up as the campaign goes on
        posted = len(booked.filtered(lambda b: b.post_ids or b.handed_on))
        results = len(booked.filtered(lambda b: b.state in ("insights_ok", "billed", "paid")))
        if campaign.state in ("draft", "proposed"):
            picked = len(bookings.filtered(lambda b: b.state in ("shortlisted", "proposed")).partner_id)
            live = _("%s picked, not confirmed", picked) if picked else _("Not confirmed")
        elif campaign.state == "approved":
            asked = len(bookings.filtered(lambda b: b.state == "offered").partner_id)
            live = _("%(yes)s booked, %(ask)s to answer", yes=len(booked.partner_id), ask=asked) if asked else _("%s booked", len(booked.partner_id))
        else:
            live = _("%(done)s of %(all)s posted", done=posted, all=total)
        tail = _("%(done)s of %(all)s in", done=results, all=total) if campaign.state in ("insights", "reporting") else _("Results")
        return {"live_text": live, "tail_text": tail, "creators": len((booked or bookings.filtered(lambda b: b.state in ("shortlisted", "proposed", "offered"))).partner_id),
                "done": round(100.0 * posted / total) if total and campaign.state == "running" else 0}

    def _pipeline(self):
        Campaign = self.env["kol.campaign"]
        groups = {state: (count, total) for state, count, total in Campaign._read_group(
            [("is_own", "=", False)], ["state"], ["__count", "total_client:sum"])}
        return [{"state": state, "label": label, "count": groups.get(state, (0, 0))[0],
                 "amount": self._money_text(groups.get(state, (0, 0))[1] or 0)}
                for state, label in Campaign._fields["state"]._description_selection(self.env)]

    def _quarter(self, day):
        start = date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
        return start, start + relativedelta(months=3) - timedelta(days=1)

    def _totals(self, start, end):
        campaigns = self.env["kol.campaign"].search([
            ("is_own", "=", False), ("state", "in", BOOKED_STATES), ("start_date", ">=", start), ("start_date", "<=", end)])
        client = sum(c._without_tax(c.total_client) for c in campaigns)
        fees = sum(campaigns.mapped("total_fees"))
        return client, fees, len(campaigns)

    def _money(self, today):
        start, end = self._quarter(today)
        client, fees, count = self._totals(start, end)
        prev_start, prev_end = self._quarter(start - timedelta(days=1))
        prev_client, _prev_fees, _prev_count = self._totals(prev_start, prev_end)
        margin = client - fees
        change = round(100.0 * (client - prev_client) / prev_client) if prev_client else None
        return {
            "period": f"{format_date(self.env, start, date_format='MMM')} to {format_date(self.env, end, date_format='MMM y')}",
            "client": self._money_text(client),
            "fees": self._money_text(fees),
            "margin": self._money_text(margin),
            "margin_percent": round(100.0 * margin / client, 1) if client else 0.0,
            "fees_share": round(100.0 * fees / client, 1) if client else 0.0,
            "campaigns": count,
            "change": change,
        }

    def _months(self, today, count=6):
        first = today.replace(day=1) - relativedelta(months=count - 1)
        rows = []
        for i in range(count):
            start = first + relativedelta(months=i)
            end = start + relativedelta(months=1) - timedelta(days=1)
            client, fees, _n = self._totals(start, end)
            rows.append({"label": format_date(self.env, start, date_format="MMM"), "fees": fees, "margin": client - fees})
        return rows

    def _deadlines(self, today, days=14, limit=8):
        horizon = today + timedelta(days=days)
        rows = []

        def add(day, title, where, model, res_id, kind, many=0):
            rows.append({
                "date": format_date(self.env, day, date_format="EEE d MMM"), "sort": fields.Date.to_string(day),
                "days": (day - today).days, "title": title, "where": where, "model": model, "id": res_id, "kind": kind, "many": many})

        def by_day(bookings, field, kind, one, several):
            """The same thing from several creators on one day is one line."""
            for day, group in bookings.grouped(field).items():
                people = group.partner_id
                add(day, one(people.name) if len(people) == 1 else several(len(people)), group._job_name() if len(group) == 1 else ", ".join(list(dict.fromkeys(group.campaign_id.mapped("name")))[:3]),
                    "kol.booking", group[:1].id, kind, len(people) if len(people) > 1 else 0)

        Booking = self.env["kol.booking"]
        by_day(Booking.search([("is_own", "=", False), ("state", "=", "insights_due"), ("insights_due_date", "<=", horizon)]), "insights_due_date", "insights",
               lambda name: _("Insights from %s", name), lambda n: _("Insights from %s creators", n))
        if self.env.user.has_group("ittify_kol.group_kol_manager"):
            by_day(Booking.search([("state", "=", "billed"), ("payment_due_date", "<=", horizon)]), "payment_due_date", "payment",
                   lambda name: _("Pay %s", name), lambda n: _("Pay %s creators", n))
        Campaign = self.env["kol.campaign"]
        for campaign in Campaign.search([("is_own", "=", False), ("state", "=", "running"), ("end_date", "<=", horizon)]):
            add(campaign.end_date, _("Campaign ends"), campaign.name, "kol.campaign", campaign.id, "end")
        for campaign in Campaign.search([("is_own", "=", False), ("state", "=", "approved"), ("start_date", "<=", horizon)]):
            add(campaign.start_date, _("Campaign starts"), campaign.name, "kol.campaign", campaign.id, "start")
        for stage in self.env["kol.stage"].search([("campaign_id.is_own", "=", False), ("campaign_id.state", "=", "running"), ("campaign_id.is_practice", "=", False), ("sold", "=", True), ("removed_on", "=", False),
                                                   ("start_date", ">=", today), ("start_date", "<=", horizon)]):
            add(stage.start_date, _("%s starts", stage.name), stage.campaign_id.name, "kol.campaign", stage.campaign_id.id, "start")
        return sorted(rows, key=lambda r: r["sort"])[:limit]

    def _roster(self):
        Partner = self.env["res.partner"]
        total = Partner.search_count([("is_kol", "=", True)])
        return {
            "kols": total,
            "no_details": Partner.search_count([("is_kol", "=", True), ("kol_details_received", "=", False)]),
            "errors": self.env["kol.account"].search_count([("last_error", "!=", False)]),
        }
