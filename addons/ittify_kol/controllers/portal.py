"""KOL portal at /my/kol.

KOLs are Odoo *portal* users: a separate account type that can never open the staff back office.
Every route checks that the signed-in portal user is a KOL and owns the booking before using sudo().
The pages use their own light layout (no Odoo web client), so they load fast on a phone.
"""
import base64
import re
from urllib.parse import quote, urlparse

from odoo import _, fields, http
from odoo.http import request

from ..services import connect, notes
from odoo.tools import format_date

from odoo.addons.portal.controllers.portal import CustomerPortal

MAX_FILES = 10
MAX_BYTES = 15 * 1024 * 1024
ALLOWED_TYPES = ("image/png", "image/jpeg", "image/webp", "image/heic", "video/mp4", "video/quicktime")
IC_PATTERN = re.compile(r"^\d{6}-?\d{2}-?\d{4}$")
VISIBLE_STATES = ("offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")
OPEN_STATES = ("offered", "approved", "posted", "insights_due", "insights_ok", "billed")
PLATFORM_HOSTS = {
    "instagram": ("instagram.com",), "tiktok": ("tiktok.com",), "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.watch"), "xhs": ("xiaohongshu.com", "xhslink.com"),
}
DEFAULT_FORMAT = {"instagram": "reel", "tiktok": "reel", "youtube": "video", "facebook": "post", "xhs": "note"}
LANGUAGES = (("en_US", "EN"), ("ms_MY", "BM"), ("zh_CN", "中文"))
MALAYSIAN_BANKS = (
    "Maybank", "CIMB Bank", "Public Bank", "RHB Bank", "Hong Leong Bank", "AmBank", "Bank Islam", "Bank Rakyat",
    "Bank Simpanan Nasional (BSN)", "Bank Muamalat", "Affin Bank", "Alliance Bank", "OCBC Bank", "UOB Bank",
    "HSBC Bank", "Standard Chartered", "Agrobank", "MBSB Bank", "GXBank", "Touch 'n Go eWallet (GO+)",
)


def detect_platform(url):
    """Which platform a post link belongs to, from its host name. None if it isn't one we track."""
    host = (urlparse(url).hostname or "").lower()
    for platform, hosts in PLATFORM_HOSTS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return platform
    return None


def looks_like(data, mimetype):
    """The first bytes must match what the browser says the file is."""
    if mimetype == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mimetype == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mimetype == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return data[4:8] == b"ftyp"  # HEIC photos, MP4 and QuickTime recordings


def compact(number):
    """12,345 -> 12.3K. For follower and view counts."""
    number = number or 0
    for limit, suffix in ((1_000_000, "M"), (1_000, "K")):
        if number >= limit:
            value = number / limit
            return f"{value:.0f}{suffix}" if value >= 100 else f"{value:.1f}".rstrip("0").rstrip(".") + suffix
    return str(int(number))


class KolPortal(CustomerPortal):

    # ------------------------------------------------------------ helpers

    def _kol_partner(self):
        partner = request.env.user.partner_id
        return partner if partner.sudo().is_kol else None

    def _kol_bookings(self, partner, states=VISIBLE_STATES):
        return request.env["kol.booking"].sudo().search(
            [("partner_id", "=", partner.id), ("state", "in", states)], order="create_date desc")

    def _kol_booking(self, booking_id):
        partner = self._kol_partner()
        booking = request.env["kol.booking"].sudo().browse(booking_id)
        if not partner:  # staff can stand in for a sample creator in a practice campaign, never for a real one
            staff = request.env.user.has_group("ittify_kol.group_kol_staff")
            return booking.with_context(active_test=False, kol_practice=True) if staff and booking.exists() \
                and booking.campaign_id.is_practice and booking.state in VISIBLE_STATES else None
        if not booking.exists() or booking.partner_id != partner or booking.state not in VISIBLE_STATES:
            return None
        return booking

    def _kol_render(self, template, tab, values):
        env = request.env
        partner = values["partner"]
        currency = env.company.currency_id

        def money(amount):
            amount = amount or 0.0
            digits = 0 if float(amount).is_integer() else 2
            return f"{currency.symbol} {amount:,.{digits}f}"

        def day(date, pattern="EEE d MMM"):
            if not date:
                return ""
            if date.year != fields.Date.context_today(partner).year:
                pattern += " y"
            return format_date(env, date, date_format=pattern)

        active = env["res.lang"].sudo().search([("code", "in", [code for code, _label in LANGUAGES])]).mapped("code")
        practice = values["campaign"] if values.get("campaign") and values["campaign"].is_practice else False
        values.update(
            practice=practice, practice_view="creator",
            tab=tab,
            money=money,
            day=day,
            compact=compact,
            today=fields.Date.context_today(partner),
            languages=[(code, label) for code, label in LANGUAGES if code in active],
            current_lang=env.lang or "en_US",
            flash=request.params.get("message"),
            flash_error=request.params.get("error"),
            company=env.company.sudo(),
            todo_count=len(values.get("todos") or self._todos(partner, self._kol_bookings(partner, OPEN_STATES))),
        )
        return request.render(template, values)

    def _todos(self, partner, bookings):
        """What the KOL needs to do next, most urgent first."""
        today = fields.Date.context_today(partner)
        todos = []
        for booking in bookings:
            campaign = booking.campaign_id
            url = f"/my/kol/booking/{booking.id}"
            if booking.state == "offered":
                hours = max(0, int((booking.offer_deadline - fields.Datetime.now()).total_seconds() // 3600)) \
                    if booking.offer_deadline else 48
                todos.append({
                    "kind": "offer", "booking": booking, "url": url + "#offer",
                    "title": _("New offer: %s", campaign.name), "cta": _("See the offer"),
                    "due": booking.offer_deadline.date() if booking.offer_deadline else False, "days": -1,
                    "urgency": "soon",
                    "note": _("Answer within %s hours, or it goes to another creator.", hours),
                })
                continue
            if booking.state == "insights_due":
                rejected = booking.submission_ids.filtered(lambda s: s.state == "rejected")
                waiting = booking.post_ids.filtered(
                    lambda p: not booking.submission_ids.filtered(lambda s: s.post_id == p and s.state != "rejected"))
                if waiting or not booking.post_ids:
                    days = (booking.insights_due_date - today).days if booking.insights_due_date else 0
                    todos.append({
                        "kind": "insights", "booking": booking, "url": url + "#insights",
                        "title": _("Send clearer screenshots") if rejected and waiting else _("Upload your insight screenshots"),
                        "cta": _("Upload screenshots"),
                        "due": booking.insights_due_date, "days": days,
                        "urgency": "late" if days < 0 else ("soon" if days <= 3 else "normal"),
                        "note": rejected[:1].reject_reason if rejected and waiting else False,
                    })
            elif booking.state in ("approved", "posted") and campaign.state == "running":
                missing = max(booking.posts_expected, 1) - len(booking.post_ids)
                if missing > 0:
                    todos.append({
                        "kind": "post", "booking": booking, "url": url + "#post",
                        "title": _("Add your post link"), "cta": _("Add post link"),
                        "due": campaign.end_date, "days": (campaign.end_date - today).days if campaign.end_date else 99,
                        "urgency": "normal", "note": False,
                    })
        if partner.kol_account_ids and not partner._kol_verified() and not partner.kol_account_ids.filtered("verify_asked"):
            todos.append({
                "kind": "verify", "booking": False, "url": "/my/kol/me#accounts",
                "title": _("Show that your accounts are yours"), "cta": _("Verify my accounts"),
                "due": False, "days": 98, "urgency": "normal", "note": _("It takes a minute, and brands see a verified mark."),
            })
        if (bookings.filtered(lambda b: not b.campaign_id.is_own) or partner.kol_application == "new") and not partner.kol_details_received:
            todos.append({
                "kind": "details", "booking": False, "url": "/my/kol/me#payment",
                "title": _("Add your payment details"), "cta": _("Add payment details"),
                "due": False, "days": 99, "urgency": "normal",
                "note": _("We need your IC and bank account before we can pay you."),
            })
        order = {"late": 0, "soon": 1, "normal": 2}
        return sorted(todos, key=lambda t: (order[t["urgency"]], t["days"]))

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "kol_booking_count" in counters:
            partner = self._kol_partner()
            values["kol_booking_count"] = len(self._kol_bookings(partner)) if partner else 0
        return values

    # ------------------------------------------------------------ pages

    @http.route()
    def home(self, **kw):
        """KOLs go straight to their own portal instead of Odoo's generic account page."""
        if self._kol_partner():
            return request.redirect("/my/kol")
        if request.env.user.partner_id.commercial_partner_id.sudo().is_brand:
            return request.redirect("/brand")
        return super().home(**kw)

    @http.route("/my/kol", type="http", auth="user")
    def kol_home(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        bookings = self._kol_bookings(partner)
        open_bookings = bookings.filtered(lambda b: b.state in OPEN_STATES)
        return self._kol_render("ittify_kol.portal_home", "home", {
            "partner": partner,
            "todos": self._todos(partner, open_bookings),
            "deal_count": len(request.env["kol.campaign"].sudo()._deals_for(partner)),
            "open_bookings": open_bookings,
            "on_the_way": sum(open_bookings.filtered(lambda b: not b.campaign_id.is_own).mapped("agreed_fee")),
            "paid_total": sum(bookings.filtered(lambda b: b.state == "paid" and not b.campaign_id.is_own).mapped("agreed_fee")),
        })

    @http.route("/my/kol/campaigns", type="http", auth="user")
    def kol_campaigns(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        bookings = self._kol_bookings(partner)
        return self._kol_render("ittify_kol.portal_campaigns", "campaigns", {
            "partner": partner.sudo(),
            "open_bookings": bookings.filtered(lambda b: b.state in OPEN_STATES),
            "past_bookings": bookings.filtered(lambda b: b.state == "paid"),
        })

    @http.route("/my/kol/money", type="http", auth="user")
    def kol_money(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        bookings = self._kol_bookings(partner)
        direct = bookings.filtered(lambda b: b.campaign_id.is_own and b.state != "offered")
        bookings = bookings.filtered(lambda b: not b.campaign_id.is_own)
        paid = bookings.filtered(lambda b: b.state == "paid")
        year = fields.Date.context_today(partner).year
        return self._kol_render("ittify_kol.portal_money", "money", {
            "partner": partner, "direct": direct,
            "pending": bookings - paid,
            "paid": paid.sorted(lambda b: b.paid_on or b.write_date.date(), reverse=True),
            "on_the_way": sum((bookings - paid).mapped("agreed_fee")),
            "paid_year": sum(b.agreed_fee for b in paid if (b.paid_on or b.write_date.date()).year == year),
            "paid_total": sum(paid.mapped("agreed_fee")),
            "year": year,
            "bank": partner.bank_ids[:1],
        })

    @http.route(["/my/kol/me", "/my/kol/details"], type="http", auth="user", methods=["GET", "POST"])
    def kol_me(self, **post):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        errors = []
        if request.httprequest.method == "POST":
            errors = self._validate_details(post)
            if not errors:
                self._save_details(partner, post)
                return request.redirect("/my/kol/me?message=" + quote(_("Payment details saved.")))
        bank = partner.bank_ids[:1]
        return self._kol_render("ittify_kol.portal_me", "me", {
            "partner": partner, "accounts": partner.with_context(active_test=False).kol_account_ids,
            "stories": [a._story() for a in partner.kol_account_ids if a.last_tracked or a.followers],
            "errors": errors,
            "form": {k: v for k, v in post.items() if k in ("email", "phone", "bank_name", "acc_holder")} if errors else {},
            "bank": bank,
            "bank_tail": (bank.acc_number or "")[-4:],
            "banks": MALAYSIAN_BANKS,
            "platforms": dict(request.env["kol.account"]._fields["platform"]._description_selection(request.env)),
            "symbol": request.env.company.currency_id.symbol, "can_connect": connect.ready(request.env),
            "codes": {a.id: a._code() for a in partner.with_context(active_test=False).kol_account_ids if not a.verified_by},
        })

    @http.route("/my/kol/lang/<string:code>", type="http", auth="user")
    def kol_language(self, code, back="/my/kol", **kw):
        partner = self._kol_partner()
        allowed = request.env["res.lang"].sudo().search([("code", "in", [c for c, _label in LANGUAGES])]).mapped("code")
        if partner and code in allowed:
            partner.sudo().lang = code
            # The session remembers the language from sign-in; change it there too so it applies at once.
            request.session.context = dict(request.session.context, lang=code)
        return request.redirect(back if back.startswith("/my/kol") else "/my/kol")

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
            partner.kol_bank_changed_at = now
            notes.post(partner, _("Bank details changed through the KOL portal. "
                                        "Confirm by phone on the number already on file before the next payment."))

    @http.route("/my/kol/booking/<int:booking_id>", type="http", auth="user")
    def kol_booking(self, booking_id, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        partner = booking.partner_id
        env = request.env
        return self._kol_render("ittify_kol.portal_booking", "campaigns", {
            "partner": partner,
            "booking": booking,
            "campaign": booking.campaign_id,
            "bank": partner.bank_ids[:1],
            "bank_tail": (partner.bank_ids[:1].acc_number or "")[-4:],
            "platforms": dict(env["kol.post"]._fields["platform"]._description_selection(env)),
            "formats": dict(env["kol.post"]._fields["content_format"]._description_selection(env)),
            "max_files": MAX_FILES,
            "max_mb": MAX_BYTES // (1024 * 1024),
        })

    # ------------------------------------------------------------ actions

    @http.route("/my/kol/booking/<int:booking_id>/answer", type="http", auth="user", methods=["POST"])
    def kol_answer(self, booking_id, answer=None, reason=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking or booking.state != "offered":
            return request.redirect("/my/kol?error=" + quote(_("This offer is no longer open.")))
        if answer == "accept":
            booking.action_kol_accept()
            return request.redirect(f"/my/kol/booking/{booking.id}?message=" + quote(
                _("You're booked. Post between the campaign dates, then paste your link here.")))
        booking.action_kol_decline((reason or "")[:200])
        if booking.campaign_id.is_practice:
            return request.redirect(f"/brand/c/{booking.campaign_id.id}")
        return request.redirect("/my/kol?message=" + quote(_("Offer declined. Thanks for letting us know.")))

    @http.route("/my/kol/booking/<int:booking_id>/post", type="http", auth="user", methods=["POST"])
    def kol_add_post(self, booking_id, url=None, content_format=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"
        url = (url or "").strip()
        platform = detect_platform(url) if url.startswith(("http://", "https://")) else None
        if not platform:
            return request.redirect(back + "?error=" + quote(
                _("That link isn't from Instagram, TikTok, YouTube, Facebook or XiaoHongShu. "
                  "Paste the full link from the Share button.")) + "#post")
        if booking.post_ids.filtered(lambda p: p.url == url):
            return request.redirect(back + "?error=" + quote(_("You already added this link.")) + "#post")
        formats = dict(request.env["kol.post"]._fields["content_format"].selection)
        booking.env["kol.post"].create({
            "booking_id": booking.id, "url": url, "platform": platform,
            "content_format": content_format if content_format in formats else DEFAULT_FORMAT[platform],
            "posted_on": fields.Date.context_today(booking.partner_id),
        })
        return request.redirect(back + "?message=" + quote(_("Post link saved.")) + "#post")

    @http.route("/my/kol/booking/<int:booking_id>/upload", type="http", auth="user", methods=["POST"])
    def kol_upload(self, booking_id, post_id=None, consent=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"

        def fail(message):
            return request.redirect(back + "?error=" + quote(message) + "#insights")

        post = booking.post_ids.filtered(lambda p: str(p.id) == str(post_id))
        if not post:
            return fail(_("Choose which post these screenshots are for."))
        if not consent:
            return fail(_("Please agree to share these numbers with the client."))
        files = [f for f in request.httprequest.files.getlist("screenshots") if f and f.filename][:MAX_FILES]
        if not files:
            return fail(_("Attach at least one screenshot."))
        payloads = []
        for upload in files:
            data = upload.read()
            if len(data) > MAX_BYTES or (upload.mimetype or "") not in ALLOWED_TYPES or not looks_like(data, upload.mimetype):
                return fail(_("Use PNG or JPEG screenshots, or an MP4 recording, under 15 MB each."))
            payloads.append((upload.filename, upload.mimetype, data))
        # Create without the automatic AI read, attach the files, then queue the read.
        submission = booking.env["kol.submission"].with_context(kol_no_autoread=True).create({
            "booking_id": booking.id, "post_id": post.id, "consent_at": fields.Datetime.now()})
        attachments = request.env["ir.attachment"].sudo().create([{
            "name": name, "datas": base64.b64encode(data), "mimetype": mimetype,
            "res_model": "kol.submission", "res_id": submission.id,
        } for name, mimetype, data in payloads])
        submission.attachment_ids = [(6, 0, attachments.ids)]
        if not booking.campaign_id.is_practice:
            submission.with_delay(priority=5, description="Read insight screenshots")._read_with_ai()
        return request.redirect(back + "?message=" + quote(
            _("Screenshots received. We'll tell you here if anything is unclear.")) + "#insights")
