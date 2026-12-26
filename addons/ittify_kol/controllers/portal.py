"""KOL portal at /my/kol.

KOLs are Odoo *portal* users: a separate account type that can never open the staff back office.
Every route checks that the signed-in portal user is a KOL and owns the booking before using sudo().
The pages use their own light layout (no Odoo web client), so they load fast on a phone.
"""
import base64
import re
from datetime import datetime, timedelta
from urllib.parse import quote

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.blind import LOOKS
from ..models.creator_page import reaches
from ..models.join import RATE_FORMAT
from ..models.reference import LANGUAGES, TIMEZONE, day_of
from ..models.selfserve import ACCEPTED
from ..services import connect, dates, links, makes, messaging, notes, platforms, words
from ..services.roster_csv import as_date, ints
from ..services.words import GAP
from odoo.tools import format_date, format_datetime

from odoo.addons.portal.controllers.portal import CustomerPortal

MAX_FILES = 10
MAX_BYTES = 15 * 1024 * 1024
DRAFT_BYTES = 100 * 1024 * 1024  # a minute of video from a phone; bigger ones go in as a link
MOST_AT_ONCE = 160 * 1024 * 1024  # what odoo/Caddyfile lets through to these two addresses, and to those of a problem. Odoo stops at 128 by itself
ALLOWED_TYPES = ("image/png", "image/jpeg", "image/webp", "image/heic", "video/mp4", "video/quicktime")
IC_PATTERN = re.compile(r"^\d{6}-?\d{2}-?\d{4}$")
VISIBLE_STATES = ("offered", "approved", "posted", "insights_due", "insights_ok", "billed", "paid")
OPEN_STATES = ("offered", "approved", "posted", "insights_due", "insights_ok", "billed")
JOINED = ("new", "accepted")  # signed up themselves: what they still have to do is on their page, with a job or without
MALAYSIAN_BANKS = (
    "Maybank", "CIMB Bank", "Public Bank", "RHB Bank", "Hong Leong Bank", "AmBank", "Bank Islam", "Bank Rakyat",
    "Bank Simpanan Nasional (BSN)", "Bank Muamalat", "Affin Bank", "Alliance Bank", "OCBC Bank", "UOB Bank",
    "HSBC Bank", "Standard Chartered", "Agrobank", "MBSB Bank", "GXBank", "Touch 'n Go eWallet (GO+)",
)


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

    def _kol_bookings(self, partner, states=VISIBLE_STATES, sales=False):
        """Their jobs. `sales`: with commission, which is money and nothing to do."""
        return request.env["kol.booking"].sudo().search(
            [("partner_id", "=", partner.id), ("state", "in", states)] + ([] if sales else [("is_sales", "=", False)]), order="create_date desc")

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
            return self._day(partner, date, pattern)

        def clock(at):
            """A moment, on the clock everyone here goes by."""
            return format_datetime(env, at, tz=TIMEZONE, dt_format="M月d日 EEE HH:mm" if (env.lang or "").startswith("zh") else "EEE d MMM, h:mm a") if at else ""

        active = env["res.lang"].sudo().search([("code", "in", [code for code, _label in LANGUAGES])]).mapped("code")
        practice = values["campaign"] if values.get("campaign") and values["campaign"].is_practice else False
        values.update(
            practice=practice, practice_view="creator",
            tab=tab,
            money=money,
            day=day, clock=clock,
            compact=compact,
            today=fields.Date.context_today(partner),
            languages=[(code, label) for code, label in LANGUAGES if code in active],
            current_lang=env.lang or "en_US",
            flash=request.params.get("message"),
            flash_error=request.params.get("error"),
            company=env.company.sudo(), confirm_email=env.user.login if env.user._kol_must_confirm() else "",
            todo_count=len(values.get("todos") or self._todos(partner, self._kol_bookings(partner, OPEN_STATES))),
        )
        return request.render(template, values)

    @staticmethod
    def _day(partner, date, pattern="EEE d MMM"):
        if not date:
            return ""
        if isinstance(date, datetime):  # a moment is stored in UTC, and people read it on their own day
            date = fields.Datetime.context_timestamp(partner, date - timedelta(seconds=1)).date()
        other_year = dates.far(date, fields.Date.context_today(partner))
        if (request.env.lang or "").startswith("zh"):  # the year first, the weekday last
            pattern = ("y年" if other_year else "") + "M月d日" + (" EEE" if "EEE" in pattern else "")
        elif other_year:
            pattern += " y"
        return format_date(request.env, date, date_format=pattern).replace(" ", "\u00a0")  # "Sat 9" on one line and "Jan" on the next reads badly

    def _jobs(self, bookings):
        """One row for each campaign, however many stages: (what comes next on it, what all of it pays)."""
        return [{"next": pack._next_job(), "all": pack, "fee": sum(b.proposed_rate if b.state == "offered" else b.agreed_fee for b in pack)} for pack in bookings._packs()]

    def _todos(self, partner, bookings):
        """What the KOL needs to do next, most urgent first."""
        today = fields.Date.context_today(partner)
        todos, seen = [], set()

        def add(kind, booking, title, cta, anchor, due=False, days=None, urgency="normal", note=False):
            days = days if days is not None else (due - today).days if due else 99
            todos.append({"kind": kind, "booking": booking, "url": f"/my/kol/booking/{booking.id}#{anchor}", "title": title, "cta": cta, "due": due, "days": days, "urgency": urgency, "note": note})

        for booking in bookings:
            campaign, stage = booking.campaign_id, booking.stage_id
            who, name = campaign._brand_for(partner), campaign._title_for(partner)
            job, here = stage.name if stage and len(booking._mine()) > 1 else "", f"s{booking.id}" if stage else ""
            if booking.state == "offered":
                if (campaign.id, "offer") not in seen or not stage:
                    seen.add((campaign.id, "offer"))
                    offered = booking._mine().filtered(lambda b: b.state == "offered")
                    more = stage and booking._mine().filtered(lambda b: b.state not in ("offered", "declined", "cancelled"))
                    hours = max(0, int((booking.offer_deadline - fields.Datetime.now()).total_seconds() // 3600)) if booking.offer_deadline else 48
                    title = _("One more stage: %s", stage.name) if more and len(offered) == 1 else _("More stages: %s", name) if more else _("New offer: %s", name)
                    note = _("Answer within %s hours.", hours) if hours <= 72 and not booking.is_own else _("Answer by %s.", self._day(partner, booking.offer_deadline))
                    add("offer", booking, title, _("See the offer"), "offer", booking.offer_deadline, -1, "soon", note)
                    todos[-1].update(pay=sum(offered.mapped("proposed_rate")), new=not more)
                continue
            if booking.state == "insights_due" and not booking.post_ids:
                last = booking._last_day()
                add("post", booking, _("Add your post link"), _("Add post link"), "post", last, None, "late" if last < today else "soon", _("The campaign is over. Without a link by then, the job closes without payment."))
                continue
            if (campaign.id, "talk") not in seen and booking.state in ACCEPTED:
                seen.add((campaign.id, "talk"))
                talk = booking._talk("creator")
                if talk["new"]:
                    said = talk["thread"].filtered(lambda m: m.side != "creator")[-1:]
                    add("talk", booking, _("%s wrote to you", said._whose()), _("Read it"), "last", False, 1, "soon", said.text[:160])
                    todos[-1]["url"] = f"/my/kol/booking/{booking.id}/talk#last"
            if (campaign.id, "case") not in seen and booking.state in ACCEPTED:
                seen.add((campaign.id, "case"))
                case = booking._case()
                if case.state == "open" and case._other() == "creator" or case.state == "fixing":
                    due = case.fix_by if case.state == "fixing" else case.answer_by
                    add("case", booking, _("Put it right: %s", name) if case.state == "fixing" else _("%s says something is wrong", who), _("See what it is"), "", due, -1, "late", _("Your payment waits until it's settled."))
                    todos[-1]["url"] = f"/my/kol/booking/{booking.id}/problem"
            if booking.yes_wanted and booking.state in ("approved", "posted", "insights_due") and (campaign.id, "yes") not in seen:
                seen.add((campaign.id, "yes"))
                add("yes", booking, _("Say yes to %s", campaign.name), _("Read it and say yes"), "yes", False, 0, "soon", _("Our team booked you. Check that it's what you agreed."))
            if booking.ship_state == "ask" and booking.state == "approved":
                add("address", booking, _("Say where to send the product"), _("Add your address"), "product", False, 0, "soon", _("%s needs an address before it can send anything.", who))
            if booking.move_ok == "ask" and stage.move_to:
                add("move", booking, _("New dates for %s?", stage.name), _("Answer"), f"m{booking.id}", stage.move_by, 0, "soon", _("%s would like to move it. Your fee stays the same.", who))
            if booking.state == "insights_due":
                rejected = booking.submission_ids.filtered(lambda s: s.state == "rejected")
                waiting = booking.post_ids.filtered(lambda p: p._waits_for_creator()) if stage else booking.post_ids.filtered(
                    lambda p: not booking.submission_ids.filtered(lambda s: s.post_id == p and s.state != "rejected"))
                if waiting:
                    due = min(waiting.mapped("due_on")) if stage else booking.insights_due_date
                    days = (due - today).days if due else 0
                    add("insights", booking, (_("Send clearer screenshots") if rejected else _("Upload your insight screenshots")) + (f": {job}" if job else ""), _("Upload screenshots"), here or "insights", due, days,
                        "late" if days < 0 else "soon" if days <= 3 else "normal", rejected[:1].reject_reason if rejected else False)
            draft = booking._draft_now() if booking.state == "approved" and not booking.post_ids else ""
            if draft == "none" and booking._product_here():
                due = booking._draft_due()
                if (due - today).days <= 7:
                    add("draft", booking, _("Send your video: %s", job or campaign.name) if booking._is_clip() else _("Send your draft: %s", job or campaign.name), _("Send my video") if booking._is_clip() else _("Send my draft"), here, due, None, "late" if due < today else "soon" if (due - today).days <= 3 else "normal")
            elif draft == "change":
                add("draft", booking, _("One change: %s", job or campaign.name), _("See what they asked"), here, booking._by(), None, "soon", booking.draft_ids.sorted("id")[-1:].said)
            missing = booking._missing() if not booking._is_clip() else 0
            gone = booking.post_ids.filtered(lambda p: p.gone_on and not p.gone_ok)
            if gone:
                add("gone", booking, _("Your post isn't up any more: %s", job or campaign.name), _("Put it right"), here or "post", False, -1, "late", _("Put it back, or paste its new link. Your payment waits until it's there."))
            codes = booking.post_ids.filtered(lambda p: p._wants_code())
            if codes:
                waited = (today - min(p.posted_on or today for p in codes)).days
                add("ads", booking, _("Give the code for the ad: %s", job or campaign.name), _("Add the code"), f"ads{booking.id}" if not stage or not job else here, False, max(0, 3 - waited), "late" if waited > 5 else "soon",
                    _("%s may run your post as an ad and needs a code from the app.", who) + ("" if booking.is_own else " " + _("Your payment waits for it.")))
            if missing and booking.state in ("approved", "posted", "insights_due") and (stage and stage._begun() and draft in ("", "ok") or not stage and campaign.state == "running"):
                last, due = booking._last_day(), booking._by()
                over = bool(stage and due and today > due)
                add("post", booking, (_("Post it and add the link: %s", job) if job else _("Add your post link")), _("Add post link"), here or "post", last if over else due, None if due else 99,
                    "late" if over and last < today else "soon" if over or stage and (due - today).days <= 1 else "normal",
                    (_("Its time is over. Without a link by then, what's missing isn't paid.") if booking.post_ids else _("Its time is over. Without a link by then, it closes without payment.")) if over else False)
        todos += self._who_todo(partner, bookings)
        if partner.kol_account_ids and not partner._kol_verified() and not partner.kol_account_ids.filtered("verify_asked"):
            todos.append({
                "kind": "verify", "booking": False, "url": "/my/kol/me#verify",
                "title": _("Show that your accounts are yours"), "cta": _("Verify my accounts"),
                "due": False, "days": 98, "urgency": "normal", "note": _("It takes a minute, and brands see a verified mark."),
            })
        if (bookings.filtered(lambda b: not b.is_own) or partner.kol_application in JOINED) and not partner.kol_details_received:
            todos.append({
                "kind": "details", "booking": False, "url": "/my/kol/me#payment",
                "title": _("Add your payment details"), "cta": _("Add payment details"),
                "due": False, "days": 99, "urgency": "normal",
                "note": _("We need your bank account before we can pay you.") if partner._identity_when() != "off" else _("We need your IC and bank account before we can pay you."),
            })
        order = {"late": 0, "soon": 1, "normal": 2}
        return sorted(todos, key=lambda t: (order[t["urgency"]], t["days"]))

    @staticmethod
    def _who_todo(partner, bookings):
        """Showing who they are, when something waits for it. A company's own creators are its own business."""
        jobs = bookings.filtered(lambda b: not b.is_own)
        if not (jobs or partner.kol_application in JOINED) or not partner._identity_needed("pay"):
            return []
        check, first = partner._identity(), partner._identity_when() == "yes"
        if check.state in ("checking", "review"):
            return []
        out = {"kind": "identity", "booking": False, "url": "/my/kol/identity", "due": False, "days": 0 if jobs else 97, "urgency": "soon" if jobs else "normal"}
        if check.state == "refused":
            return [{**out, "title": _("We couldn't confirm who you are"), "cta": _("See why"), "note": check.said}]
        if check.state == "again":
            return [{**out, "title": _("One more picture of you or your IC"), "cta": _("Take it"), "note": check.said or False, "urgency": "soon"}]
        return [{**out, "title": _("Show who you are"), "cta": _("Start"),
                 "note": _("Your IC and your face, two minutes. It comes before your first yes to a job.") if first else _("Your IC and your face, two minutes. It comes before your first payment.")}]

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
            "deal_count": len(request.env["kol.campaign"].sudo()._deals_for(partner)), "has_page": partner._page_open(),
            "open_jobs": self._jobs(open_bookings),
            "on_the_way": sum(open_bookings.filtered(lambda b: not b.is_own).mapped("agreed_fee")),
            "paid_total": sum(bookings.filtered(lambda b: b.state == "paid" and not b.is_own).mapped("agreed_fee")),
        })

    @http.route("/my/kol/campaigns", type="http", auth="user")
    def kol_campaigns(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        jobs = self._jobs(self._kol_bookings(partner))
        return self._kol_render("ittify_kol.portal_campaigns", "campaigns", {
            "partner": partner.sudo(),
            "open_jobs": [j for j in jobs if j["all"].filtered(lambda b: b.state in OPEN_STATES)],
            "past_jobs": [j for j in jobs if not j["all"].filtered(lambda b: b.state in OPEN_STATES)],
        })

    @http.route("/my/kol/money", type="http", auth="user")
    def kol_money(self, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner = partner.sudo()
        bookings = self._kol_bookings(partner, sales=True)
        direct = bookings.filtered(lambda b: b.is_own and b.state != "offered")
        bookings = bookings.filtered(lambda b: not b.is_own and b.state != "offered")
        paid = bookings.filtered(lambda b: b.state == "paid")
        year = fields.Date.context_today(partner).year
        return self._kol_render("ittify_kol.portal_money", "money", {
            "partner": partner, "direct": direct,
            "pending": (bookings - paid).sorted(lambda b: b.payment_due_date or fields.Date.today()),
            "paid": paid.sorted(lambda b: b.paid_on or day_of(b.write_date), reverse=True),
            "on_the_way": sum((bookings - paid).mapped("agreed_fee")),
            "paid_year": sum(b.agreed_fee for b in paid if (b.paid_on or day_of(b.write_date)).year == year),
            "paid_total": sum(paid.mapped("agreed_fee")),
            "year": year,
            "bank": partner.bank_ids[:1],
        })

    @http.route(["/my/kol/me", "/my/kol/details"], type="http", auth="user", methods=["GET", "POST"])
    def kol_me(self, **post):
        """Their profile: accounts and prices, their numbers, and how they're paid."""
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
            "partner": partner, "accounts": partner.with_context(active_test=False).kol_account_ids, "more_prices": self._more_prices(partner), "called": self._called(),
            "stories": [a._story() for a in partner.kol_account_ids if a.last_tracked or a.followers],
            "errors": errors,
            "form": {k: v for k, v in post.items() if k in ("email", "phone", "bank_name", "acc_holder")} if errors else {},
            "bank": bank,
            "bank_tail": (bank.acc_number or "")[-4:],
            "banks": MALAYSIAN_BANKS,
            "platforms": dict(request.env["kol.account"]._fields["platform"]._description_selection(request.env)),
            "symbol": request.env.company.currency_id.symbol, "whatsapp_on": messaging.on(request.env), "can_connect": connect.ready(request.env), "reads": platforms.by_itself(request.env), "own_script": "numbers",
            "who": partner._identity_when(), "check": partner._identity(), "niches": request.env["kol.niche"].sudo().search([]), "touchy": request.env["kol.touchy"].sudo().search([]), "talk": request.env["kol.language"].sudo().search([]),
            "codes": {a.id: a._code() for a in partner.with_context(active_test=False).kol_account_ids if not a.verified_by},
        })

    @staticmethod
    def _makes():
        """What there can be a price for, in the creator's own language."""
        return {"reel": _("Reel"), "photo": _("Photo post"), "story": _("Story"), "tiktok": _("TikTok video"), "live": _("LIVE, one hour"), "note": _("XiaoHongShu note"), "youtube": _("YouTube video"), "short": _("YouTube Short"),
                "facebook": _("Facebook post"), "clip": _("Video a brand posts")}

    def _called(self):
        """What a price of theirs is called on their pages. One that was typed for a case of its own keeps its words: brands don't see it. So do two for the same thing, or nobody knows which is which."""
        names = self._makes()

        def name(rate):
            kind = makes.kind(rate.platform, rate.content_format)
            same = rate.partner_id.kol_rate_ids.filtered(lambda r: r.platform == rate.platform and not r.odd and makes.kind(r.platform, r.content_format) == kind)
            return rate.content_format if rate.odd or len(same) > 1 else names[kind]
        return name

    @classmethod
    def _more_prices(cls, partner):
        """A Story, a photo post, a Short, a LIVE and a video a brand posts itself each have a price of their own. Whoever never gave one is asked for it, and
        sees what offers go by until then. An account they signed in with has no price at all yet: its usual one comes first. `format`: what it's kept as."""
        accounts, rows, names = partner.with_context(active_test=False).kol_account_ids, [], cls._makes()
        prices = partner.kol_rate_ids.filtered(lambda r: r.price > 0).sorted(lambda r: (r.odd, r.price))
        for platform in dict.fromkeys(accounts.mapped("platform")):
            usual = makes.kind(platform, RATE_FORMAT[platform])
            if not prices.filtered(lambda r, on=platform, u=usual: r.platform == on and not r.odd and makes.kind(on, r.content_format) == u):
                rows.append({"account": accounts.filtered(lambda a, on=platform: a.platform == on)[:1].id, "key": f"usual_{platform}", "name": names[usual], "format": RATE_FORMAT[platform], "guess": 0, "on": platform})
        for make, (usual, _share) in makes.GUESSED.items():
            if make == "clip":
                continue
            platform = makes.MAKES[make][2]
            mine, rates = accounts.filtered(lambda a, on=platform: a.platform == on)[:1], prices.filtered(lambda r, on=platform: r.platform == on)
            if not mine or rates.filtered(lambda r, m=make, on=platform: not r.odd and makes.kind(on, r.content_format) == m):
                continue
            price = rates.filtered(lambda r, u=usual, on=platform: makes.kind(on, r.content_format) == u)[:1].price
            rows.append({"account": mine.id, "key": make, "name": names[make], "format": {"story": "Story", "photo": "Photo post", "short": "Short", "live": "LIVE, one hour"}[make], "guess": makes.guess(make, price) if price else 0, "on": platform})
        lowest = prices.filtered(lambda r: not r.apart).sorted(lambda r: (r.light, r.odd, r.price))[:1]
        first = accounts.filtered(lambda a: a.platform == lowest.platform)[:1]
        if first and not prices.filtered(lambda r: not r.odd and makes.kind(r.platform, r.content_format) == "clip"):  # any of their accounts would do, so it stands once, where their lowest price is
            rows.append({"account": first.id, "key": "clip", "name": names["clip"], "format": "Video for the brand", "guess": makes.guess("clip", lowest.price), "on": first.platform})
        return rows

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
            **({} if request.env.user.partner_id.sudo()._identity_when() != "off" else {"legal_name": _("Legal name"), "ic_number": _("IC number")}),  # these come from their card
            "email": _("Email"), "phone": _("Phone"), "bank_name": _("Bank"), "acc_number": _("Account number"), "acc_holder": _("Account holder"),
        }
        for key, label in required.items():
            if not (post.get(key) or "").strip():
                errors.append(_("%s is required.", label))
        if "ic_number" in required and post.get("ic_number") and not IC_PATTERN.match(post["ic_number"].strip()):
            errors.append(_("IC number should be 12 digits, for example 900101-14-5678."))
        if post.get("acc_number") and not re.fullmatch(r"[0-9\- ]{6,20}", post["acc_number"].strip()):
            errors.append(_("Account number should contain only digits."))
        if not post.get("consent"):
            errors.append(_("Please agree to the privacy notice."))
        return errors

    def _save_details(self, partner, post):
        now = fields.Datetime.now()
        partner.write({
            **({} if partner._identity_when() != "off" else {"kol_legal_name": post["legal_name"].strip(), "kol_ic_number": re.sub(r"\D", "", post["ic_number"])}),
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
        if booking.is_sales:  # there's nothing on it but money: the job it came from says more
            job = booking.campaign_id._sellers().filtered(lambda b: b.partner_id == booking.partner_id)[:1]
            return request.redirect(f"/my/kol/booking/{job.id}#sales" if job else "/my/kol/money")
        partner = booking.partner_id
        env = request.env
        jobs = booking._mine().filtered(lambda b: b.state in VISIBLE_STATES)
        offer = jobs.filtered(lambda b: b.state == "offered")
        return self._kol_render("ittify_kol.portal_booking", "campaigns", {
            "partner": partner,
            "booking": booking, "offer": offer, "jobs": jobs - offer, "gone": booking._mine() - jobs if booking.stage_id else booking.browse(), "parcel": booking._parcel_booking(), "next_job": (jobs - offer)._next_job() if jobs - offer else booking,
            "campaign": booking.campaign_id, "looks_left": partner.sudo()._kol_looks() < LOOKS, "talk": booking._talk("creator"), "questions": booking.campaign_id._questions_for(partner), "sale": booking._sale(), "case": booking._case(), "may_report": booking._may_report("creator"), "agreements": booking.campaign_id.agreement_ids.filtered(lambda a: a.partner_id == partner and a.kind in ("yes", "dates")).sorted("id"),
            "bank": partner.bank_ids[:1], "shared_link": links.find(kw.get("link") or ""),
            "bank_tail": (partner.bank_ids[:1].acc_number or "")[-4:],
            "platforms": dict(env["kol.post"]._fields["platform"]._description_selection(env)),
            "last_day": booking._last_day() if booking.state == "insights_due" and not booking.post_ids and not booking.is_own else False,
            "max_files": MAX_FILES,
            "max_mb": MAX_BYTES // (1024 * 1024), "draft_mb": DRAFT_BYTES // (1024 * 1024),
        })

    # ------------------------------------------------------------ actions

    @http.route("/my/kol/booking/<int:booking_id>/answer", type="http", auth="user", methods=["POST"])
    def kol_answer(self, booking_id, answer=None, reason=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking or booking.state != "offered":
            return request.redirect("/my/kol?error=" + quote(_("This offer is no longer open.")))
        booking = booking._offer()[:1]
        if answer == "accept":
            if not booking.is_own and not booking.campaign_id.is_practice and booking.partner_id._identity_needed("yes"):
                return request.redirect("/my/kol/identity?back=" + quote(f"/my/kol/booking/{booking.id}"))
            if booking.campaign_id.delivery == "ship" and not booking._parcel_booking().ship_state:
                if len((kw.get("ship_to") or "").strip()) < 12:
                    return request.redirect(f"/my/kol/booking/{booking.id}?error=" + quote(_("Add the address the product should go to, then accept.")) + "#offer")
                booking.ship_to = kw["ship_to"].strip()[:600]
            booking.action_kol_accept()
            return request.redirect(f"/my/kol/booking/{booking.id}?message=" + quote(
                _("You're booked. Everything you have to do is on this page, with its date.") if booking.stage_id else _("You're booked. Post between the campaign dates, then paste your link here.")))
        booking.action_kol_decline((reason or "")[:200])
        if booking.campaign_id.is_practice:
            return request.redirect(f"/brand/c/{booking.campaign_id.id}")
        return request.redirect("/my/kol?message=" + quote(_("Offer declined. Thanks for letting us know.")))

    @http.route("/my/kol/booking/<int:booking_id>/post", type="http", auth="user", methods=["POST"])
    def kol_add_post(self, booking_id, url=None, content_format=None, take_off=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back, anchor = f"/my/kol/booking/{booking.id}", f"#s{booking.id}" if booking.stage_id else "#post"
        try:
            if take_off:
                booking.post_ids.filtered(lambda p: str(p.id) == take_off)._take_off()
                return request.redirect(back + "?message=" + quote(_("Link removed.")) + anchor)
            if booking.state not in ("approved", "posted", "insights_due"):
                raise UserError(_("This job isn't waiting for a post."))
            request.env["kol.security.event"].sudo()._limit("post links", 60, 3600, f"user{request.env.uid}")
            post = booking._add_post(url, content_format if content_format in makes.OVER else "")
        except UserError as exc:
            return request.redirect(back + "?error=" + quote(exc.args[0]) + anchor)
        if post.early:
            return request.redirect(back + "?error=" + quote(_("Saved, but the brand hadn't seen a draft yet. Our team looks at it before you're paid.")) + anchor)
        if post.odd:
            return request.redirect(back + "?error=" + quote(_("Saved, but it looks like someone else's post. If you pasted the wrong link, remove it and add yours.")) + anchor)
        return request.redirect(back + "?message=" + quote(_("Post link saved.")) + anchor)

    @http.route("/my/kol/booking/<int:booking_id>/again", type="http", auth="user", methods=["POST"])
    def kol_post_again(self, booking_id, post_id=None, url=None, **kw):
        """A post that came down is up again under another link."""
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back, anchor = f"/my/kol/booking/{booking.id}", f"#s{booking.id}" if booking.stage_id else "#post"
        request.env["kol.security.event"].sudo()._limit("post links", 60, 3600, f"user{request.env.uid}")
        try:
            post = booking.post_ids.filtered(lambda p: str(p.id) == str(post_id))
            if not post:
                raise UserError(_("This job isn't waiting for a post."))
            post._moved_to(url)
        except UserError as exc:
            return request.redirect(back + "?error=" + quote(exc.args[0]) + anchor)
        return request.redirect(back + "?message=" + quote(_("Post link saved.")) + anchor)

    @http.route("/my/kol/booking/<int:booking_id>/draft", type="http", auth="user", methods=["POST"], max_content_length=MOST_AT_ONCE)
    def kol_draft(self, booking_id, link="", words="", **kw):
        """What they made, for the brand to see before it goes up: a file from the phone, or a link to it."""
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"
        request.env["kol.security.event"].sudo()._limit("drafts", 30, 3600, f"user{request.env.uid}")
        try:
            files, uploads = [], [f for f in request.httprequest.files.getlist("files") if f and f.filename][:5]
            if uploads and request.env["kol.setup"].sudo()._storage()["full"]:
                raise UserError(_("Files can't be taken right now. Paste a link to it instead."))
            for upload in uploads:
                data = upload.read(DRAFT_BYTES + 1)
                if len(data) + sum(len(f[2]) for f in files) > DRAFT_BYTES or (upload.mimetype or "") not in ALLOWED_TYPES or not looks_like(data, upload.mimetype):
                    raise UserError(_("Send a video or picture under %s MB, or paste a link to it.", DRAFT_BYTES // (1024 * 1024)))
                files.append((upload.filename[:120], upload.mimetype, data))
            draft = booking._send_draft(link, words, files)
        except UserError as exc:
            return request.redirect(back + "?error=" + quote(exc.args[0]) + f"#s{booking.id}")
        said = _("Sent. Post it on the dates below.") if draft.state == "shown" else _("Sent. We tell you as soon as they answer.")
        if GAP in (draft.words or "") and GAP not in (words or ""):
            said += " " + _("A phone number, email or price was taken out.")
        return request.redirect(back + "?message=" + quote(said) + f"#s{booking.id}")

    @http.route("/my/kol/booking/<int:booking_id>/ads", type="http", auth="user", methods=["POST"])
    def kol_ads(self, booking_id, action="", post_id="", code="", reason="", **kw):
        """The code a brand needs to run a post as an ad, or word that this account has none."""
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"
        try:
            if action == "cant":
                booking._no_ads(reason)
                return request.redirect(back + "?message=" + quote(_("Noted. The brand knows.")) + f"#s{booking.id}")
            post = booking.post_ids.filtered(lambda p: str(p.id) == post_id)
            if not post:
                raise UserError(_("That post isn't here any more."))
            post._give_code(code)
        except UserError as exc:
            return request.redirect(back + "?error=" + quote(exc.args[0]) + f"#s{booking.id}")
        return request.redirect(back + "?message=" + quote(_("Thank you. They have the code now.")) + f"#s{booking.id}")

    @http.route("/my/kol/booking/<int:booking_id>/move", type="http", auth="user", methods=["POST"])
    def kol_move(self, booking_id, answer="", **kw):
        """The brand wants other dates for a stage."""
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"
        try:
            booking._answer_move(answer == "yes")
        except UserError as exc:
            return request.redirect(back + "?error=" + quote(exc.args[0]))
        return request.redirect(back + "?message=" + quote(_("Thanks. We tell you once everyone has answered.") if booking.move_ok else _("Thanks. The dates below are final.")) + f"#s{booking.id}")

    @http.route("/my/kol/booking/<int:booking_id>/product", type="http", auth="user", methods=["POST"])
    def kol_product(self, booking_id, action="", ship_to="", **kw):
        """Where the parcel goes, and that it arrived."""
        booking = self._kol_booking(booking_id)
        if not booking or not booking._mine().filtered(lambda b: b.state in ("approved", "posted")):
            return request.redirect("/my/kol")
        back, booking = f"/my/kol/booking/{booking.id}?", booking._parcel_booking()
        if action == "got":
            booking._got()
            return request.redirect(back + "message=" + quote(_("Good. Now make your post.")))
        if len(ship_to.strip()) < 12:
            return request.redirect(back + "error=" + quote(_("Type the full address, with the postcode.")) + "#product")
        booking._send_to(ship_to)
        return request.redirect(back + "message=" + quote(_("Address saved.")) + "#product")

    @http.route("/my/kol/booking/<int:booking_id>/withdraw", type="http", auth="user", methods=["POST"])
    def kol_withdraw(self, booking_id, reason="", **kw):
        booking = self._kol_booking(booking_id)
        if not booking or booking.campaign_id.is_practice:
            return request.redirect("/my/kol")
        try:
            booking._withdraw(reason.strip()[:200])
        except UserError as exc:
            return request.redirect(f"/my/kol/booking/{booking.id}?error=" + quote(exc.args[0]))
        return request.redirect("/my/kol?message=" + quote(_("The job is handed back. Thanks for telling us early.")))

    @http.route("/my/kol/about", type="http", auth="user", methods=["POST"])
    def kol_about(self, name="", location="", ship_to="", tied_until="", **kw):
        """What the matching goes by. Creators know this best themselves."""
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        form, env = request.httprequest.form, request.env

        def picked(model, field):
            return env[model].sudo().browse(ints(form.getlist(field))[:8]).exists().ids
        reach = words.contact(name) or reaches(location)  # both stand on their page, which nobody looks at before a brand does. A name can look like an address: aina.my
        partner.sudo().write({
            **({} if reach else {"name": name.strip()[:80] or partner.sudo().name, "kol_location": location.strip()[:80] or False}), "kol_ship_to": ship_to.strip()[:600] or False,
            "kol_niche_ids": [(6, 0, picked("kol.niche", "niche"))], "kol_language_ids": [(6, 0, picked("kol.language", "language"))], "kol_niche_locked": True,
            "kol_never_ids": [(6, 0, picked("kol.touchy", "never"))], "kol_tied_ids": [(6, 0, picked("kol.niche", "tied") if as_date(tied_until) else [])], "kol_tied_until": as_date(tied_until) or False})
        if reach:
            return request.redirect("/my/kol/me?error=" + quote(_("The rest is saved. Leave phone numbers, emails and links out of your name and city: brands write to you here.")) + "#about")
        return request.redirect("/my/kol/me?message=" + quote(_("Saved.")) + "#about")

    @http.route("/my/kol/booking/<int:booking_id>/upload", type="http", auth="user", methods=["POST"], max_content_length=MOST_AT_ONCE)
    def kol_upload(self, booking_id, post_id=None, consent=None, **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        back = f"/my/kol/booking/{booking.id}"

        anchor = f"#s{booking.id}" if booking.stage_id else "#insights"

        def fail(message):
            return request.redirect(back + "?error=" + quote(message) + anchor)

        post = booking.post_ids.filtered(lambda p: str(p.id) == str(post_id))
        if not post:
            return fail(_("Choose which post these screenshots are for."))
        if booking.stage_id and not post.asked_on:
            return fail(_("It's too early for this one. We ask for its numbers on the day they count."))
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
            _("Screenshots received. We'll tell you here if anything is unclear.")) + anchor)
