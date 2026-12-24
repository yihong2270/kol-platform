"""The team's numbers, on a page and in Excel. Campaign managers only: fees and margin are in it."""
from odoo import _, fields, http
from odoo.http import request

from ..services.roster_csv import ints
from .app import MANAGER, StaffApp, guard
from .excel import _Book


class Numbers(StaffApp):

    @staticmethod
    def _year(year):
        asked, now = ints([year]), fields.Date.context_today(request.env.user).year
        return asked[0] if asked and 2020 <= asked[0] <= now + 1 else now

    @http.route("/app/numbers", type="http", auth="user")
    @guard(MANAGER)
    def numbers(self, year="", **kw):
        return self._render("ittify_kol.app_numbers", "home", _("Numbers"), {"n": request.env["kol.dashboard"]._numbers(self._year(year)), "few": 10})

    @http.route("/app/numbers.xlsx", type="http", auth="user")
    @guard(MANAGER)
    def numbers_excel(self, year="", **kw):
        n = request.env["kol.dashboard"]._numbers(self._year(year))
        request.env["kol.security.event"].sudo()._note("export", f"Numbers of {n['year']}", request.env.user.login)
        x = _Book()
        for title, heads, rows in (
                ("Months", [("Month", 14), ("Campaigns", 12), ("Sales (RM)", 14), ("Creator fees (RM)", 16), ("Margin (RM)", 14), ("Margin %", 11)], [[m["label"], m["campaigns"], m["sales"], m["fees"], m["margin"], m["percent"] / 100] for m in n["months"]]),
                ("Brands", [("Brand", 34), ("Campaigns", 12), ("Sales (RM)", 14), ("Margin (RM)", 14), ("Margin %", 11), ("Views", 14)], [[b["name"], b["campaigns"], b["sales"], b["margin"], b["percent"] / 100, b["views"]] for b in n["brands"]]),
                ("Creators", [("Creator", 34), ("Campaigns", 12), ("Fees (RM)", 14), ("Views", 14), ("Fee per 1,000 views (RM)", 18), ("Didn't post", 12)], [[c["name"], c["jobs"], c["fees"], c["views"], c["cpm"], c["missed"]] for c in n["creators"]]),
                ("Platforms", [("Platform", 20), ("Posts", 10), ("Views", 14), ("Engagement %", 14), ("Fee per 1,000 views (RM)", 18)], [[p["name"], p["posts"], p["views"], p["rate"] / 100, p["cpm"]] for p in n["platforms"]])):
            sheet = x.book.add_worksheet(title)
            x.table(sheet, 0, heads)
            for i, row in enumerate(rows, 1):
                for col, value in enumerate(row):
                    head = heads[col][0]
                    sheet.write(i, col, value, x.pct if "%" in head else x.money if "RM" in head else x.int if isinstance(value, (int, float)) else x.cell)
        return x.response(f"InstaKOL numbers {n['year']}.xlsx")
