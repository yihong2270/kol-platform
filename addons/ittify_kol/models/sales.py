"""Commission on what creators sell, on top of their price. The brand gives each creator a code for its own shop and types what was sold with it. InstaKOL can't look into
that shop, so both sides see the same numbers, and a creator who doubts one reports a problem like any other.

What the brand pays is a share of the sales, and creators get most of it: the rest is InstaKOL's. Both shares are kept from the day the brand chose them. The commission is a payment
of its own (`kol.payment`, kind "sales"). Once Stripe says it's in, every creator who sold something gets a booking that is nothing but money (`is_sales`), so payouts, bills, receipts and
the books treat it like any other fee.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, notes, stripe, words
from .money import PAGE_HOURS, PAID
from .selfserve import ACCEPTED

RATES = (5, 10, 15, 20)  # % of what is sold, to choose from
COUNTS = 30  # days the codes count after the last day to post
ASK = (1, 8)  # days after that the brand is asked what was sold
LATE = 15  # and then the team looks
LEAST = 2.0  # Stripe takes nothing smaller
CODE = re.compile(r"[A-Z0-9][A-Z0-9_-]{1,29}")


class KolCampaignSales(models.Model):
    _inherit = "kol.campaign"

    sales_percent = fields.Float("Commission the brand pays, % of sales", readonly=True)
    sales_share = fields.Float("What creators get of what they sell, %", readonly=True, help="Kept from the day the brand chose it, so a new rule in Settings doesn't change a deal.")
    sales_asked = fields.Integer("Times the brand was asked what was sold", readonly=True, copy=False)
    sales_none = fields.Boolean("Nothing was sold", readonly=True, copy=False, help="The brand said so, or settled what there was.")

    @api.model
    def _deal_choice(self, typed, own=False):
        """A company agrees everything about money with its own creators itself."""
        percent = int(typed["sales"]) if str(typed.get("sales") or "") in map(str, RATES) and not own else 0
        return {**super()._deal_choice(typed, own), "sales_percent": percent, "sales_share": self._share_of(percent)}

    @api.model
    def _share_of(self, percent):
        """What a creator gets of a sale when the brand pays this much of it."""
        return round(percent * (1 - config.get_float(self.env, "sales_kept", 20.0) / 100.0), 2)

    def _keep_deal(self, values):
        values = super()._keep_deal(values)
        if values.get("sales_percent") == self.sales_percent:
            values.pop("sales_share", None)
        return values

    def _sells(self):
        self.ensure_one()
        return bool(self.sales_percent) and not self.is_own and not self.is_practice

    def _sales_until(self):
        """The last day a sale with a code counts."""
        self.ensure_one()
        return self.end_date + timedelta(days=COUNTS) if self.end_date else False

    def _sellers(self):
        """One booking for each creator who posts for this campaign and said yes: it carries their code and what was sold with it."""
        self.ensure_one()
        found = self.env["kol.booking"]
        for pack in self._all("booking_ids").filtered(lambda b: b.state in ACCEPTED and not b.is_own and not b.is_sales).sorted("id")._packs():
            if any(b.stage_id.make != "clip" for b in pack):
                found |= pack[:1]._seller()
        return found

    def _suggest_codes(self):
        """{booking: a code to start from}: their first name, and a number when two share it."""
        self.ensure_one()
        used, found = set(self._sellers().filtered("sales_code").mapped("sales_code")), {}
        for booking in self._sellers().filtered(lambda b: not b.sales_code):
            word = re.sub(r"[^A-Z]", "", words.first_name(booking.partner_id.name).upper())[:12] or "CREATOR"
            code = next(c for c in (word, *(f"{word}{n}" for n in range(2, 99))) if c not in used)
            used.add(code)
            found[booking.id] = code
        return found

    def _save_codes(self, typed):
        """typed: {booking id: code}. Whoever gets a new one hears it. How many did."""
        self.ensure_one()
        sellers, told = self.sudo()._sellers(), self.env["kol.booking"]
        wanted = {b: "".join((typed.get(b.id) or "").split()).upper() for b in sellers if b.id in typed}
        for booking, code in wanted.items():
            if code and not CODE.fullmatch(code):
                raise UserError(_("%s can't be a code. Use letters and numbers, without spaces.", typed[booking.id]))
        everyone = [wanted.get(b, b.sales_code) for b in sellers]
        twice = next((c for c in everyone if c and everyone.count(c) > 1), "")
        if twice:
            raise UserError(_("%s is there twice. Give everybody a code of their own.", twice))
        for booking, code in wanted.items():
            if code and code != booking.sales_code:
                if booking.sold:
                    raise UserError(_("%s has sold with this code already, so it stays.", booking.partner_id.name))
                booking.sales_code = code
                told |= booking
        for booking in told:
            notes.post(booking, _("Got the code %s for the brand's shop.", booking.sales_code))
            booking._write_to("mail_template_kol_code")
        return len(told)

    def _save_sales(self, typed):
        """typed: {booking id: everything sold with their code so far, in ringgit}."""
        self.ensure_one()
        for booking in self.sudo()._sellers().filtered(lambda b: b.id in typed and b.sales_code):
            sold = round(min(max(typed[booking.id], 0.0), 10_000_000), 2)
            if sold < booking.sold_paid:
                raise UserError(_("The commission on RM %(sold)s from %(who)s is paid already, so it can't go below that.", sold=f"{booking.sold_paid:,.2f}", who=booking.partner_id.name))
            self.sudo().sales_none = False
            if sold != booking.sold:
                notes.post(booking, _("Sold with %(code)s, says the brand: RM %(sold)s.", code=booking.sales_code, sold=f"{sold:,.2f}"))
                booking.sold = sold

    def _commission(self):
        """What is owed now: [{b, sold, price, fee}], only for creators with sales that aren't settled. Whoever closed their account can't be paid any more."""
        self.ensure_one()
        rows = []
        for booking in self.sudo()._sellers().filtered(lambda b: b.sold - b.sold_paid > 0.004 and not b.partner_id.kol_closed_on):
            fresh = booking.sold - booking.sold_paid
            price, fee = round(fresh * self.sales_percent / 100.0, 2), round(fresh * self.sales_share / 100.0, 2)
            if fee > 0:
                rows.append({"b": booking.id, "sold": booking.sold, "price": price, "fee": min(fee, price)})
        return rows

    def _may_sell(self):
        """Whether codes and sales can still be typed: from the first yes until long after the codes ended."""
        self.ensure_one()
        return self._sells() and self.payment_state in PAID and self.state not in ("draft", "proposed", "cancelled") and not self.money_hold \
            and fields.Date.context_today(self) <= (self._sales_until() or fields.Date.context_today(self)) + timedelta(days=90)

    def _sales_checkout(self, base_url):
        """The address of a page where the brand pays the commission that is open now."""
        self.ensure_one()
        campaign, rows = self.sudo(), self.sudo()._commission()
        total = round(sum(r["price"] for r in rows), 2)
        if not campaign._may_sell() or not rows:
            raise UserError(_("There's no commission to pay."))
        if total < LEAST:
            raise UserError(_("That's under RM 2. Pay it once more was sold."))
        for payment in campaign.payment_ids.filtered(lambda p: p.state == "open" and p.kind == "sales"):
            page = stripe.get_checkout(self.env, payment.session_id)
            if page.get("status") == "open" and page.get("url") and payment.lines == rows:
                return page["url"]
        campaign._close_extra_page()
        page = stripe.create_checkout(
            self.env, amount=total, currency=campaign.currency_id.name or "MYR", name=f"{campaign.name}: commission on sales ({len(rows)} creators)", description=f"{campaign.code}. {campaign.sales_percent:g}% of what was sold.{campaign._tax_words()}",
            email=campaign.client_id.email, success_url=f"{base_url}/brand/c/{campaign.id}/paid?session_id={{CHECKOUT_SESSION_ID}}", cancel_url=f"{base_url}/brand/c/{campaign.id}#sales",
            metadata={"campaign_id": campaign.id, "campaign_code": campaign.code}, hours=PAGE_HOURS)
        self.env["kol.payment"].sudo().create({"campaign_id": campaign.id, "amount": total, "note": _("Commission on sales"), "session_id": page["id"], "kind": "sales", "lines": rows})
        return page["url"]

    @api.model
    def _sales_over(self, days, most=60):
        """Campaigns whose codes stopped counting this many days ago, or up to two months, and where commission is still open or nobody typed a thing."""
        today = fields.Date.context_today(self)
        ended = self.search([("sales_percent", ">", 0), ("is_own", "=", False), ("is_practice", "=", False), ("payment_state", "in", PAID), ("end_date", "<=", today - timedelta(days=COUNTS + days)), ("end_date", ">", today - timedelta(days=COUNTS + most))])
        return ended.filtered(lambda c: c._sellers() and (c._commission() or not c._sellers().filtered("sold")) and not c.sales_none)

    def _ask_sales(self):
        """The codes stopped counting: the brand is asked what was sold with them, and once more a week later."""
        self.ensure_one()
        waited = (fields.Date.context_today(self) - self._sales_until()).days
        if self.sales_asked < len(ASK) and waited >= ASK[self.sales_asked]:
            self.sales_asked += 1
            self.client_id._brand_tell(
                _("What did they sell for %s?", self.name), _("The codes of %(who)s have stopped counting. Type what was sold with each one, and pay the commission.", who=", ".join(self._sellers().mapped("partner_id.name")[:5])),
                f"/brand/c/{self.id}#sales")

    def _picks(self):
        """For the books, reports and connected apps: [{b, name, code, sold}], the most sold first."""
        self.ensure_one()
        return [{"b": b, "name": b.partner_id.name, "code": b.sales_code, "sold": b.sold} for b in self.sudo()._sellers().sorted(lambda b: (-b.sold, b.id))] if self._sells() else []


class KolBookingSales(models.Model):
    _inherit = "kol.booking"

    sales_code = fields.Char("Code for the brand's shop", readonly=True, copy=False)
    sold = fields.Monetary("Sold with their code", readonly=True, copy=False, help="All of it so far, typed by the brand.")
    sold_paid = fields.Monetary("Of that, settled", readonly=True, copy=False)
    is_sales = fields.Boolean("Commission on sales", readonly=True, copy=False, index=True, help="Nothing to do for this one: it's money for what somebody sold.")
    sale_payment_id = fields.Many2one("kol.payment", "Commission paid with", readonly=True, copy=False)

    def _seller(self):
        """Which of a creator's bookings on a campaign carries the code: the first, and always the same one."""
        self.ensure_one()
        mine = self._mine().sorted("id")
        return mine.filtered("sales_code")[:1] or mine[:1]

    def _sale(self):
        """What a creator reads about it: {code, percent, sold, theirs, until}, or nothing when this campaign pays no commission."""
        self.ensure_one()
        campaign, booking = self.campaign_id.sudo(), self.sudo()._seller()
        if not campaign._sells() or self.is_own or all(b.stage_id.make == "clip" for b in self._mine()):
            return None
        return {"code": booking.sales_code or "", "percent": campaign.sales_share, "sold": booking.sold, "theirs": round(booking.sold * campaign.sales_share / 100.0, 2), "until": campaign._sales_until()}

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        bookings.filtered("is_sales").took_over = False
        return bookings

    @api.model
    def _daytime(self):
        result = super()._daytime()
        self.env["kol.campaign"]._each(self.env["kol.campaign"]._sales_over(ASK[0]).filtered(lambda c: c.sales_asked < len(ASK)), lambda c: c._ask_sales())
        return result

    def _job_name(self):
        self.ensure_one()
        return _("%s: commission", self.campaign_id.name) if self.is_sales else super()._job_name()

    def _you_make(self):
        self.ensure_one()
        return _("Commission on what you sold") if self.is_sales else super()._you_make()

    def _expected_views(self):
        return 0 if self.is_sales else super()._expected_views()

    def _missing(self):
        return 0 if self.is_sales else super()._missing()


class KolPaymentSales(models.Model):
    _inherit = "kol.payment"

    kind = fields.Selection([("stage", "A stage that was added"), ("sales", "Commission on sales")], default="stage", required=True)
    lines = fields.Json("What it was for", readonly=True)

    def _confirm(self):
        """The commission is in: every creator's part of it goes to the next pay day."""
        self.ensure_one()
        payment, campaign = self.sudo(), self.sudo().campaign_id
        if payment.kind != "sales" or payment.state == "paid":
            return super()._confirm()
        page = stripe.get_checkout(self.env, payment.session_id)
        if str((page.get("metadata") or {}).get("campaign_id")) != str(campaign.id) or page.get("payment_status") != "paid":
            if page.get("status", "expired") == "expired":
                payment.state = "closed"
            return False
        intent, paid, Booking, today = page.get("payment_intent") or "", (page.get("amount_total") or 0) / 100.0, self.env["kol.booking"].sudo(), fields.Date.context_today(self)
        payment.write({"state": "paid", "intent": intent, "amount": paid, "paid_at": fields.Datetime.now()})
        campaign.write({"amount_paid": campaign.amount_paid + paid, "payment_state": "partly_refunded" if campaign.amount_refunded else "paid"})
        made = Booking.browse()
        for line in payment.lines or []:
            seller = Booking.browse(line["b"]).exists()
            if not seller or seller.partner_id.kol_closed_on or seller.sold_paid >= line["sold"]:
                continue  # paid from another page meanwhile, or nobody is there to pay: what is left over goes back below
            seller.sold_paid = line["sold"]
            made |= Booking.create({
                "campaign_id": campaign.id, "partner_id": seller.partner_id.id, "account_id": seller.account_id.id, "is_sales": True, "sale_payment_id": payment.id, "deliverables": "Commission on sales", "posts_expected": 0,
                "proposed_rate": line["fee"], "agreed_fee": line["fee"], "client_price": line["price"], "fee_locked": True, "state": "insights_ok", "results_on": today})
        notes.post(campaign, _("Commission paid: %(amount)s for what %(n)s creators sold.", amount=f"{paid:,.2f}", n=len(made)))
        for booking in made:
            booking._create_bill()
            booking._write_to("mail_template_kol_sold")
        campaign._refund_free_money(_("commission nobody could be paid"))
        campaign.client_id._brand_tell(_("The commission is paid"), _("We received RM %(amount)s for %(name)s. The creators get their part on the next pay day.", amount=f"{paid:,.2f}", name=campaign.name), f"/brand/c/{campaign.id}#sales")
        return True
