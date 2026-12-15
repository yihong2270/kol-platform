"""KOL portal, built on Odoo's standard customer portal (/my).

KOLs are Odoo *portal* users: a separate account type that can never open the staff back office.
Every route checks that the signed-in portal user is a KOL and owns the booking before using sudo().
"""
import base64
import re
from urllib.parse import quote

from odoo import _, fields, http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

MAX_FILES = 10
MAX_BYTES = 15 * 1024 * 1024
ALLOWED_TYPES = ("image/png", "image/jpeg", "image/webp", "image/heic", "video/mp4", "video/quicktime")
IC_PATTERN = re.compile(r"^\d{6}-?\d{2}-?\d{4}$")
VISIBLE_STATES = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
PLATFORM_URL = {
    "instagram": "instagram.com", "tiktok": "tiktok.com", "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.watch"), "xhs": ("xiaohongshu.com", "xhslink.com"),
}


class KolPortal(CustomerPortal):

    # ------------------------------------------------------------ helpers

    def _kol_partner(self):
        partner = request.env.user.partner_id
        return partner if partner.sudo().is_kol else None

    def _kol_booking(self, booking_id):
        partner = self._kol_partner()
        if not partner:
            return None
        booking = request.env["kol.booking"].sudo().browse(booking_id)
        if not booking.exists() or booking.partner_id != partner or booking.state not in VISIBLE_STATES:
            return None
        return booking

    def _kol_render(self, template, values):
        """Render with the standard portal layout values (user menu, language selector, breadcrumbs)."""
        layout = self._prepare_portal_layout_values()
        layout.update(values)
        return request.render(template, layout)

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "kol_booking_count" in counters:
            partner = self._kol_partner()
            values["kol_booking_count"] = request.env["kol.booking"].sudo().search_count([
                ("partner_id", "=", partner.id), ("state", "in", VISIBLE_STATES)]) if partner else 0
        return values

    # ------------------------------------------------------------ pages

    @http.route("/my/kol", type="http", auth="user", website=True)
    def kol_home(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        bookings = request.env["kol.booking"].sudo().search(
            [("partner_id", "=", partner.id), ("state", "in", VISIBLE_STATES)], order="create_date desc")
        return self._kol_render("ittify_kol.portal_kol_home", {
            "page_name": "kol_home",
            "partner": partner.sudo(),
            "bookings": bookings,
        })

    @http.route("/my/kol/details", type="http", auth="user", methods=["GET", "POST"], website=True)
    def kol_details(self, **post):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        errors, saved = [], False
        if request.httprequest.method == "POST":
            errors = self._validate_details(post)
            if not errors:
                self._save_details(partner.sudo(), post)
                saved = True
        return self._kol_render("ittify_kol.portal_kol_details", {
            "page_name": "kol_details",
            "partner": partner.sudo(),
            "errors": errors,
            "saved": saved,
            "form": {k: v for k, v in post.items() if k in ("email", "phone", "bank_name", "acc_holder")} if errors else {},
        })

    def _validate_details(self, post):
        errors = []
        required = {
            "legal_name": _("Legal name"), "ic_number": _("IC number"), "email": _("Email"), "phone": _("Phone"),
            "bank_name": _("Bank"), "acc_number": _("Account number"), "acc_holder": _("Account holder"),
        }
        for key, label in required.items():
            if not (post.get(key) or "").strip():
                errors.append(_("%s is required.", label))
        if post.get("ic_number") and not IC_PATTERN.match(post["ic_number"].strip()):
            errors.append(_("IC number should be 12 digits, for example 900101-14-5678."))
        if post.get("acc_number") and not re.fullmatch(r"[0-9\- ]{6,20}", post["acc_number"].strip()):
            errors.append(_("Account number should contain only digits."))
        if not post.get("consent"):
            errors.append(_("Please agree to the privacy notice."))
        return errors

    def _save_details(self, partner, post):
        now = fields.Datetime.now()
        partner.write({
            "kol_legal_name": post["legal_name"].strip(),
            "kol_ic_number": re.sub(r"\D", "", post["ic_number"]),
            "email": post["email"].strip(),
            "phone": post["phone"].strip(),
            "kol_details_received_at": now,
            "kol_privacy_consent_at": now,
        })
        Bank = request.env["res.bank"].sudo()
        bank = Bank.search([("name", "=ilike", post["bank_name"].strip())], limit=1) or Bank.create(
            {"name": post["bank_name"].strip()})
        number = re.sub(r"\D", "", post["acc_number"])
        PartnerBank = request.env["res.partner.bank"].sudo()
        existing = PartnerBank.search([("partner_id", "=", partner.id), ("acc_number", "=", number)], limit=1)
        old = partner.bank_ids - existing
        if existing:
            existing.write({"bank_id": bank.id, "acc_holder_name": post["acc_holder"].strip(), "sequence": 1})
        else:
            PartnerBank.create({
                "partner_id": partner.id, "bank_id": bank.id, "acc_number": number,
                "acc_holder_name": post["acc_holder"].strip(), "sequence": 1,
            })
        if old:
            old.write({"active": False})
            partner.message_post(body=_("Bank details changed through the KOL portal. "
                                        "Confirm by phone on the number already on file before the next payment."))

    @http.route("/my/kol/booking/<int:booking_id>", type="http", auth="user", website=True)
    def kol_booking(self, booking_id, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        return self._kol_render("ittify_kol.portal_kol_booking", {
            "page_name": "kol_booking",
            "booking": booking,
            "message": kw.get("message"),
            "error": kw.get("error"),
            "platforms": dict(request.env["kol.post"]._fields["platform"].selection),
            "formats": dict(request.env["kol.post"]._fields["content_format"].selection),
        })

    @http.route("/my/kol/booking/<int:booking_id>/post", type="http", auth="user", methods=["POST"], website=True)
    def kol_add_post(self, booking_id, url=None, platform=None, content_format=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        url = (url or "").strip()
        hosts = PLATFORM_URL.get(platform)
        hosts = hosts if isinstance(hosts, tuple) else (hosts,)
        if not url.startswith("http") or not hosts[0] or not any(h in url for h in hosts):
            return request.redirect(f"/my/kol/booking/{booking.id}?error=" + quote(_("Paste the full link from the platform's Share button.")))
        request.env["kol.post"].sudo().create({
            "booking_id": booking.id, "url": url, "platform": platform,
            "content_format": content_format or "post", "posted_on": fields.Date.today(),
        })
        return request.redirect(f"/my/kol/booking/{booking.id}?message=" + quote(_("Post link saved.")))

    @http.route("/my/kol/booking/<int:booking_id>/upload", type="http", auth="user", methods=["POST"], website=True)
    def kol_upload(self, booking_id, post_id=None, consent=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"
        post = booking.post_ids.filtered(lambda p: str(p.id) == str(post_id))
        if not post:
            return request.redirect(back + "?error=" + quote(_("Choose which post these screenshots are for.")))
        if not consent:
            return request.redirect(back + "?error=" + quote(_("Please agree to share these numbers with the client.")))
        files = [f for f in request.httprequest.files.getlist("screenshots") if f and f.filename][:MAX_FILES]
        if not files:
            return request.redirect(back + "?error=" + quote(_("Attach at least one screenshot.")))
        submission = request.env["kol.submission"].sudo().create({
            "booking_id": booking.id, "post_id": post.id, "consent_at": fields.Datetime.now()})
        attachments = request.env["ir.attachment"].sudo()
        for upload in files:
            data = upload.read()
            if len(data) > MAX_BYTES or (upload.mimetype or "") not in ALLOWED_TYPES:
                submission.unlink()
                return request.redirect(back + "?error=" + quote(_("Use PNG or JPEG screenshots, or an MP4 recording, under 15 MB each.")))
            attachments |= attachments.create({
                "name": upload.filename, "datas": base64.b64encode(data), "mimetype": upload.mimetype,
                "res_model": "kol.submission", "res_id": submission.id,
            })
        submission.attachment_ids = [(6, 0, attachments.ids)]
        return request.redirect(back + "?message=" + quote(_("Screenshots received. We'll tell you if anything is unclear.")))
