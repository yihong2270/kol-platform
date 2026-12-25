"""The team's view of the companies that signed up: who they are, what they spend, and who still needs a hello. And the sales file for finance."""
from datetime import date, datetime

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.reference import TIMEZONE
from ..services.messaging import normalise_phone
from ..services.roster_csv import ints
from .app import MANAGER, StaffApp, guard
from .excel import _Book


class Brands(StaffApp):

    def _brand_rows(self, brands):
        """What each company has done here, in two queries however many there are."""
        env, rows = request.env, {b.id: {"plans": 0, "paid": 0, "spent": 0.0, "own": 0, "last": b.create_date} for b in brands}
        env.cr.execute("""SELECT COALESCE(p.commercial_partner_id, p.id), COUNT(*) FILTER (WHERE NOT COALESCE(c.is_own, false)), COUNT(*) FILTER (WHERE c.amount_paid > 0),
                                 SUM(COALESCE(c.amount_paid, 0) - COALESCE(c.amount_refunded, 0)), COUNT(*) FILTER (WHERE c.is_own), MAX(c.create_date)
                            FROM kol_campaign c JOIN res_partner p ON p.id = c.client_id
                           WHERE c.is_self_serve AND c.active AND COALESCE(p.commercial_partner_id, p.id) = ANY(%s) GROUP BY 1""", (brands.ids,))
        for brand, plans, paid, spent, own, last in env.cr.fetchall():
            rows[brand].update(plans=plans, paid=paid, spent=float(spent or 0), own=own, last=max(last, rows[brand]["last"]))
        houses = dict(env["kol.house"].sudo()._read_group([("company_id", "in", brands.ids)], ["company_id"], ["__count"]))
        lists = dict(env["kol.brand.creator"].sudo()._read_group([("brand_id", "in", brands.ids)], ["brand_id"], ["__count"]))
        people = env["res.users"].sudo().search([("partner_id.commercial_partner_id", "in", brands.ids), ("share", "=", True)], order="id")
        for brand in brands:
            who = people.filtered(lambda u, b=brand: u.partner_id.commercial_partner_id == b)
            seen = max((u.login_date for u in who if u.login_date), default=False)
            rows[brand.id].update(brand=brand, person=who[:1].name or "", creators=lists.get(brand, 0), houses=houses.get(brand, 0), seen=seen, unsure=any(who.mapped("kol_email_unsure")))
        return [rows[b.id] for b in brands]

    @http.route("/app/brands", type="http", auth="user")
    @guard()
    def brands(self, q="", show="", **kw):
        Partner = request.env["res.partner"]
        domain = [("is_brand", "=", True), ("is_company", "=", True)]
        fresh = Partner.search_count(domain + [("kol_brand_seen", "=", False)])
        if show == "new":
            domain.append(("kol_brand_seen", "=", False))
        elif show == "agency":
            domain.append(("kol_client_kind", "=", "agency"))
        if q.strip():
            domain += ["|", "|", ("name", "ilike", q.strip()[:60]), ("email", "ilike", q.strip()[:60]), ("phone", "ilike", q.strip()[:60])]
        found = Partner.search(domain, order="create_date desc", limit=200)
        return self._render("ittify_kol.app_brands", "brands", _("Brands"), {
            "rows": self._brand_rows(found), "q": q, "show": show, "fresh": fresh, "total": Partner.search_count(domain)})

    def _one(self, brand_id):
        brand = request.env["res.partner"].browse(brand_id).exists()
        return brand if brand.is_brand and brand.is_company else brand.browse()

    @http.route("/app/brands/<int:brand_id>", type="http", auth="user")
    @guard()
    def brand(self, brand_id, **kw):
        brand = self._one(brand_id)
        if not brand:
            return request.redirect("/app/brands")
        env = request.env
        people = env["res.users"].sudo().with_context(active_test=False).search([("partner_id.commercial_partner_id", "=", brand.id), ("share", "=", True)], order="id")
        phone = normalise_phone(brand.phone or people[:1].partner_id.phone or "")
        return self._render("ittify_kol.app_brand", "brands", brand.name, {
            "row": self._brand_rows(brand)[0], "b": brand, "people": people, "whatsapp": f"https://wa.me/{phone}" if phone else "",
            "campaigns": env["kol.campaign"].search([("client_id.commercial_partner_id", "=", brand.id)], order="id desc", limit=60),
            "waits": [] if brand.kol_closed_on else brand._open_ends(), "agreements": env["kol.agreement"].search([("partner_id.commercial_partner_id", "=", brand.id)], limit=60), "link": request.session.pop("kol_new_link", None)})

    @http.route("/app/brands/<int:brand_id>/do", type="http", auth="user", methods=["POST"])
    @guard()
    def brand_do(self, brand_id, action="", note="", **kw):
        brand = self._one(brand_id)
        if not brand:
            return request.redirect("/app/brands")

        def act():
            verb, _sep, target = action.partition(":")
            if verb == "seen":
                brand.kol_brand_seen = not brand.kol_brand_seen
                return _("Marked as contacted.") if brand.kol_brand_seen else _("Back on the list.")
            if verb == "note":
                brand.write({"kol_brand_note": note.strip()[:4000] or False, "kol_brand_seen": True})
                return _("Note saved.")
            if verb == "forget":
                if not request.env.user.has_group(MANAGER):
                    raise UserError(_("Only a campaign manager can do that."))
                request.env["kol.security.event"].sudo()._note("private", f"Closed the account of {brand.name}", request.env.user.login)
                brand.sudo()._leave()
                return _("Closed. What the law asks for stays, the rest is deleted.")
            if verb == "link":
                user = request.env["res.users"].sudo().search([("partner_id.commercial_partner_id", "=", brand.id), ("share", "=", True), ("id", "in", ints([target]))])
                return self._new_password_link(user)
            return _("Nothing changed.")
        return self._run(f"/app/brands/{brand.id}", act)

    # ------------------------------------------------------------ for finance

    @http.route("/app/payouts/sales.xlsx", type="http", auth="user")
    @guard(MANAGER)
    def sales(self, month="", **kw):
        """What brands paid in a month, for the books: one row a payment, with what went back."""
        env = request.env
        try:
            first = date.fromisoformat(f"{month}-01")
        except ValueError:
            first = fields.Date.context_today(env.user).replace(day=1)
        zone, after = pytz.timezone(TIMEZONE), first + relativedelta(months=1)
        begins, ends = (zone.localize(datetime(d.year, d.month, 1)).astimezone(pytz.utc).replace(tzinfo=None) for d in (first, after))  # a month here, not in London
        found = env["kol.campaign"].search([("amount_paid", ">", 0), ("is_practice", "=", False), "|", "&", ("paid_at", ">=", begins), ("paid_at", "<", ends), "&", ("payment_ids.paid_at", ">=", begins), ("payment_ids.paid_at", "<", ends)])
        rows = sorted(((c, p) for c in found for p in c._payments() if p["on"] and begins <= p["on"] < ends), key=lambda r: r[1]["on"])
        env["kol.security.event"].sudo()._note("export", f"Sales {first:%Y-%m}: {len(rows)} payments", env.user.login)
        x = _Book()
        sheet = x.book.add_worksheet(f"{first:%Y-%m}")
        x.table(sheet, 0, [("Paid on", 13), ("Campaign", 14), ("Name", 28), ("Company", 28), ("Registration number", 20), ("TIN", 18), ("SST number", 18), ("Address", 34), ("Email", 26), ("Phone", 16), ("Paid (RM)", 13), ("Refunded (RM)", 13),
                           ("Kept (RM)", 13), ("Service tax in it (RM)", 15), ("Sales (RM)", 13), ("Creator fees (RM)", 15), ("Margin (RM)", 13), ("Stripe payment", 30), ("Status", 14)])
        for n, (c, p) in enumerate(rows, 1):
            brand, kept = c.client_id.commercial_partner_id, p["paid"] - p["back"]
            sales = round(c._without_tax(kept), 2)
            values = [(pytz.utc.localize(p["on"]).astimezone(zone).date(), x.date), (c.code, x.cell), (f"{c.name}: {p['what']}" if p["what"] else c.name, x.cell), (brand.name, x.cell), (brand.vat or "", x.text), (brand.kol_tin or "", x.text), (brand.kol_sst or "", x.text), (brand.street or "", x.cell), (c.client_id.email or brand.email or "", x.cell), (brand.phone or c.client_id.phone or "", x.text),
                      (p["paid"], x.money), (p["back"], x.money), (kept, x.money), (kept - sales, x.money), (sales, x.money), (p["fees"], x.money), (sales - p["fees"], x.money),
                      (p["intent"], x.text), (dict(c._fields["state"].selection).get(c.state), x.cell)]
            for col, (value, look) in enumerate(values):
                sheet.write(n, col, value, look)
        if rows:
            for col in range(10, 17):
                letter = "ABCDEFGHIJKLMNOPQRS"[col]
                sheet.write_formula(len(rows) + 1, col, f"=SUM({letter}2:{letter}{len(rows) + 1})", x.total)
        return x.response(f"InstaKOL sales {first:%Y-%m}.xlsx")
