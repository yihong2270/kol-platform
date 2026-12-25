"""Excel downloads for staff: the client proposal sheet and the payment list for finance."""

import io
import os
import re
import tarfile
from urllib.parse import quote

import xlsxwriter
from werkzeug.utils import send_file
from werkzeug.wrappers import Response

from odoo import _, fields, http
from odoo.http import content_disposition, request
from odoo.tools import format_date

from ..models.reference import day_of
from ..services.roster_csv import ints

# The proposal goes to the client. Anything about our costs must never be in it.
_MONEY = re.compile(
    r"(\brm\s?\d|\bmyr\b|[$€£]\s?\d|\bfees?\b|\bprice[ds]?\b|\bpricing\b|\bcosts?\b|\bbudgets?\b|\bmargins?\b"
    r"|\bmark-?ups?\b|\bcheap(er)?\b|\bexpensive\b|\baffordable\b|\bscores?\b|\breliab\w+"
    r"|(?<!engagement )(?<!save )(?<!view )(?<!growth )(?<!click )\brates?\b)", re.IGNORECASE)


def client_safe(text):
    """Drop any sentence that talks about money or internal ratings. Used for text the client will read."""
    sentences = re.split(r"(?<=[.!?。！？])\s+", (text or "").strip())
    return " ".join(s for s in sentences if s and not _MONEY.search(s))


def _filename(text):
    return re.sub(r"[^A-Za-z0-9 ._-]+", "", text).strip() or "export"


class _Book:
    """Small helper so both sheets share the same look."""

    def __init__(self):
        self.buffer = io.BytesIO()
        self.book = xlsxwriter.Workbook(self.buffer, {  # a name typed as "=..." stays text
            "in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
        b = self.book
        line = {"border": 1, "border_color": "#D9D5CC", "valign": "top"}
        self.title = b.add_format({"bold": True, "font_size": 16})
        self.label = b.add_format({"font_color": "#6B675F"})
        self.head = b.add_format({"bold": True, "bg_color": "#1A1918", "font_color": "#FFFFFF", "border": 1, "border_color": "#1A1918",
                                  "text_wrap": True, "valign": "vcenter"})
        self.cell = b.add_format({**line, "text_wrap": True})
        self.int = b.add_format({**line, "num_format": "#,##0"})
        self.pct = b.add_format({**line, "num_format": "0.0%"})
        self.money = b.add_format({**line, "num_format": "#,##0.00"})
        self.date = b.add_format({**line, "num_format": "dd mmm yyyy"})
        self.text = b.add_format({**line, "num_format": "@"})
        self.total = b.add_format({"bold": True, "bg_color": "#C8F250", "num_format": "#,##0.00"})
        self.total_label = b.add_format({"bold": True, "bg_color": "#C8F250"})

    def top(self, sheet, title, *lines):
        """What it is, and a few words about it. Each is one cell that runs on over the empty ones next to it, so a narrow first column cuts nothing off."""
        sheet.write(0, 0, title, self.title)
        for n, words in enumerate(lines, 1):
            sheet.write(n, 0, words, self.label)

    def table(self, sheet, row, headers):
        for col, (name, width) in enumerate(headers):
            sheet.write(row, col, name, self.head)
            sheet.set_column(col, col, width)
        sheet.set_row(row, 30)
        sheet.freeze_panes(row + 1, 0)

    def response(self, name):
        self.book.close()
        return request.make_response(self.buffer.getvalue(), headers=[
            ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("Content-Disposition", content_disposition(name)),
        ])


class KolExcel(http.Controller):

    @http.route(["/instakol/campaign/<int:campaign_id>/proposal.xlsx", "/kolab/campaign/<int:campaign_id>/proposal.xlsx", "/ittify/campaign/<int:campaign_id>/proposal.xlsx"], type="http", auth="user")
    def proposal(self, campaign_id, **kw):
        """Client-facing: KOLs, their numbers and the client price. No KOL fees or margins."""
        if not request.env.user.has_group("ittify_kol.group_kol_staff"):
            raise request.not_found()
        campaign = request.env["kol.campaign"].browse(campaign_id).exists()
        if not campaign:
            raise request.not_found()
        campaign.check_access("read")
        bookings = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).sorted(
            lambda b: (-b.match_score, b.partner_id.name or ""))
        packs = bookings._packs()  # one row for each creator, with every stage in it
        currency = campaign.currency_id.name or "MYR"
        platforms = dict(request.env["kol.account"]._fields["platform"].selection)

        x = _Book()
        sheet = x.book.add_worksheet("Proposal")
        day = lambda d: format_date(request.env, d, date_format="d MMM y")
        dates = " to ".join(day(d) for d in (campaign.start_date, campaign.end_date) if d)
        x.top(sheet, campaign.name, f"Creators for {campaign._house() or campaign.client_id.commercial_partner_id.name}", dates or "Dates to be confirmed",
              f"Prepared on {day(fields.Date.context_today(campaign))} by {campaign.user_id.name or request.env.user.name}, {campaign.code}")

        headers = [("No.", 5), ("Creator", 24), ("Platform", 12), ("Profile", 34), ("Followers", 12),
                   ("Median views", 13), ("Engagement rate", 12), ("Niches", 22), ("Languages", 14),
                   ("Based in", 14), ("Deliverables", 30), (f"Price ({currency})", 14), ("Why this creator", 50)]
        row = 5
        x.table(sheet, row, headers)
        for n, pack in enumerate(packs, 1):
            row, booking = row + 1, pack[:1]
            accounts = pack.account_id or booking.partner_id.kol_account_ids.sorted("followers", reverse=True)[:1]
            account, partner = accounts[:1], booking.partner_id
            values = [
                (n, x.cell), (partner.name, x.cell), (", ".join(platforms.get(a.platform, "") for a in accounts), x.cell),
                (", ".join(a.profile_url or a.handle or "" for a in accounts), x.cell),
                (max(accounts.mapped("followers") or [0]), x.int), (max(accounts.mapped("median_views") or [0]), x.int),
                ((account.engagement_rate or 0) / 100.0, x.pct),
                (", ".join(partner.kol_niche_ids.mapped("name")), x.cell),
                (", ".join(partner.kol_language_ids.mapped("name")), x.cell),
                (partner.kol_location or "", x.cell), (", ".join(b.deliverables or "" for b in pack), x.cell),
                (sum(pack.mapped("client_price")), x.money), (client_safe(booking.match_reason), x.cell),
            ]
            for col, (value, fmt) in enumerate(values):
                sheet.write(row, col, value, fmt)
        if bookings:
            sheet.write(row + 1, 10, "Total", x.total_label)
            sheet.write_formula(row + 1, 11, f"=SUM(L7:L{row + 1})", x.total, sum(bookings.mapped("client_price")))
        return x.response(f"{_filename(campaign.code + ' ' + campaign.name)} proposal.xlsx")

    @http.route(["/instakol/payments.xlsx", "/kolab/payments.xlsx", "/ittify/payments.xlsx"], type="http", auth="user")
    def payments(self, ids="", run="", **kw):
        """Finance: who to pay, how much and where. Campaign managers only."""
        if not request.env.user.has_group("ittify_kol.group_kol_manager"):
            raise request.not_found()
        Booking = request.env["kol.booking"]
        payout = request.env["kol.payout"].browse(ints([run or 0])).exists()
        if payout and payout.state in ("approved", "paid"):
            bookings = payout.booking_ids
        elif not payout and request.env.user.has_group("base.group_system"):  # the back office can still list any payments
            booking_ids = ints(ids.replace(" ", "").split(","))
            bookings = Booking.browse(booking_ids).exists() if booking_ids else Booking.search([("state", "=", "billed")])
        else:
            return request.redirect("/app/payouts?error=" + quote(_("Finance only gets runs that were approved.")))
        bookings.check_access("read")
        request.env["kol.security.event"].sudo()._note("export", f"{payout.name or 'No run'}: {len(bookings)} payments", request.env.user.login, alert=True)
        bookings = bookings.sorted(lambda b: (b.payment_due_date or fields.Date.today(), b.partner_id.name or ""))
        currency = (bookings[:1].currency_id or request.env.company.currency_id).name

        x = _Book()
        sheet = x.book.add_worksheet("Payments")
        day = lambda d: format_date(request.env, d, date_format="d MMM y")
        many = f"{len(bookings)} payment{'' if len(bookings) == 1 else 's'}"
        if payout:
            x.top(sheet, f"Payments to creators, {payout.name}", f"{many}, to pay on {day(payout.pay_on)}" if payout.pay_on else many,
                  f"Prepared by {payout.create_uid.name}, approved by {payout.approved_by.name} on {day(day_of(payout.approved_at))}")
        else:
            x.top(sheet, "Payments to creators", many, f"Prepared on {day(fields.Date.context_today(Booking))} by {request.env.user.name}")

        headers = [("No.", 5), ("Pay day", 13), ("Campaign", 28), ("Creator", 22), ("Legal name (as in IC)", 26),
                   ("IC number", 16), ("Bank", 20), ("Account number", 20), ("Account holder", 24),
                   (f"Amount ({currency})", 14), ("Payment reference", 24), ("Bill", 16), ("Status", 12), ("Email", 28), ("Phone", 16)]  # the last two are for self-billed e-invoices
        row = 4
        x.table(sheet, row, headers)
        states = dict(Booking._fields["state"].selection)
        for n, booking in enumerate(bookings, 1):
            row += 1
            values = [
                (n, x.cell), (payout.pay_on or booking._paid_on() or "", x.date if payout.pay_on or booking._paid_on() else x.cell),
                (booking.campaign_id.display_name + (f": {booking.stage_id.name}" if booking._job_name() != booking.campaign_id.name else ""), x.cell), (booking.partner_id.name, x.cell),
                (booking.payout_legal_name or "MISSING", x.cell), (booking.payout_ic_number or "MISSING", x.text),
                (booking.payout_bank_name or "MISSING", x.cell), (booking.payout_account_number or "MISSING", x.text),
                (booking.payout_account_holder or "", x.cell), (booking.agreed_fee or 0.0, x.money), (booking._payout_ref(), x.text),
                (booking.bill_id.name or "", x.cell), (states.get(booking.state, booking.state), x.cell),
                (booking.partner_id.email or "", x.cell), (booking.partner_id.phone or "", x.text),
            ]
            for col, (value, fmt) in enumerate(values):
                sheet.write(row, col, value, fmt)
        if bookings:
            sheet.write(row + 1, 8, "Total", x.total_label)
            sheet.write_formula(row + 1, 9, f"=SUM(J6:J{row + 1})", x.total, sum(bookings.mapped("agreed_fee")))
        request.env["kol.booking"].browse(bookings.ids)._log_payment_export()
        return x.response(f"{payout.name or 'KOL payments ' + fields.Date.to_string(fields.Date.context_today(Booking))}.xlsx")


class KolBackup(http.Controller):

    @http.route(["/instakol/backup/latest", "/kolab/backup/latest", "/ittify/backup/latest"], type="http", auth="user")
    def latest_backup(self, **kw):
        """The newest nightly database dump. Administrators only."""
        if not request.env.user.has_group("base.group_system"):
            raise request.not_found()
        files = request.env["kol.setup"].sudo()._backup_files()
        if not files:
            raise request.not_found()
        request.env["kol.security.event"].sudo()._note("export", f"Backup of the database, {os.path.basename(files[0])}", request.env.user.login, alert=True)
        return send_file(files[0], request.httprequest.environ, as_attachment=True,
                         download_name=os.path.basename(files[0]), mimetype="application/octet-stream")

    @http.route("/instakol/backup/uploads", type="http", auth="user")
    def uploads(self, **kw):
        """Everything people uploaded, which isn't in the database's copy: screenshots, drafts, pictures. ICs and faces go out the way they lie on the disk,
        encrypted. One file that's made while it leaves, so it needs no room here. To put it back:

            tar -xf <file> --strip-components=1 -C /var/lib/odoo/filestore/<database>
        """
        if not request.env.user.has_group("base.group_system"):
            raise request.not_found()
        request.env.cr.execute("SELECT DISTINCT store_fname FROM ir_attachment WHERE store_fname IS NOT NULL AND COALESCE(url, '') NOT LIKE '/web/assets/%%' ORDER BY 1")
        names, store = [row[0] for row in request.env.cr.fetchall()], request.env["ir.attachment"].sudo()._filestore()
        request.env["kol.security.event"].sudo()._note("export", f"All uploads: {len(names)} files", request.env.user.login, alert=True)
        return Response(tarred(store, names), mimetype="application/x-tar", direct_passthrough=True, headers=[
            ("Content-Disposition", content_disposition(f"instakol-uploads-{fields.Date.context_today(request.env.user)}.tar")), ("Cache-Control", "no-store")])


def tarred(folder, names, piece=1 << 18):
    """The files as a tar, a piece at a time."""
    for name in names:
        try:
            file = open(os.path.join(folder, name), "rb")
        except OSError:  # deleted since
            continue
        with file:
            about, info = os.fstat(file.fileno()), tarfile.TarInfo(f"filestore/{name}")
            info.size, info.mtime = about.st_size, int(about.st_mtime)
            yield info.tobuf()
            left = info.size
            while left:
                part = file.read(min(left, piece)) or b"\0" * min(left, piece)
                left -= len(part)
                yield part
            yield b"\0" * (-info.size % tarfile.BLOCKSIZE)
    yield b"\0" * 2 * tarfile.BLOCKSIZE
