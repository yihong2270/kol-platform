"""Questions before a yes, and problems after it: the creator's page, the brand's, and the team's desk where they are decided (models/questions.py, models/cases.py)."""
from datetime import timedelta
from urllib.parse import quote

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.cases import ABOUT, FIX
from ..services.roster_csv import as_date, ints, number
from .agreements import moment
from .app import MANAGER, StaffApp, guard
from .brand import BrandChannel, _brand
from .portal import KolPortal, looks_like

PICTURES, MOST, BYTES = ("image/png", "image/jpeg", "image/webp", "image/heic"), 5, 15 * 1024 * 1024


def pictures():
    """The screenshots somebody added to their side of it."""
    files = []
    for upload in [f for f in request.httprequest.files.getlist("files") if f and f.filename][:MOST]:
        data = upload.read(BYTES + 1)
        if len(data) > BYTES or (upload.mimetype or "") not in PICTURES or not looks_like(data, upload.mimetype):
            raise UserError(_("Add PNG or JPEG pictures, under 15 MB each."))
        files.append((upload.filename[:120], upload.mimetype, data))
    return files


def problem(booking, side, post, here):
    """What a form on a problem page does. Gives the address to go to."""
    request.env["kol.security.event"].sudo()._limit("problems", 20, 86400, f"case{request.env.uid}")
    me, case = booking.with_env(request.env(su=True)), booking._case()
    try:
        with request.env.cr.savepoint():
            if post.get("do") == "report":
                me._report(side, post.get("about") or "", post.get("words") or "", pictures(), next(iter(ints([post.get("part")])), 0))
                said = _("We have it. They have three days to say their side, then we decide. The payment waits until then.") if booking._case().state == "open" else _("We have it, and look at it now.")
            elif post.get("do") == "answer":
                case._reply(side, post.get("words") or "", pictures())
                said = _("Thank you. We look at both sides and tell you what we decide.")
            elif post.get("do") == "settled":
                case._take_back(side)
                said = _("Good. Nothing changes about the price.")
            else:
                raise UserError(_("Nothing changed."))
    except UserError as exc:
        return f"{here}?error={quote(exc.args[0])}"
    return f"{here}?message={quote(said)}"


def view(booking, side):
    """What the page about a problem needs."""
    case = booking._case()
    reasons = {key: label for key, who, label in ABOUT if who in (side, "both")}
    names = {"wrong": _("The post isn't what we agreed"), "numbers": _("The numbers don't look right"), "absent": _("Nothing was posted, or it's gone"), "manner": _("How they behave towards us"),
             "changed": _("They ask for more than we agreed"), "product": _("The product didn't come, or isn't as described"), "pay": _("My payment"), "other": _("Something else")}
    return {"case": case, "side": side, "may": booking._may_report(side), "reasons": [(key, names[key]) for key in reasons], "parts": booking._parts() if booking.stage_id else booking, "moment": lambda at: moment(at, year=False) if at else "",
            "answers": bool(case) and (case.state == "open" and case._other() == side or case.state == "fixing" and side == "creator")}


def picture(case, n):
    """One picture of a problem. Whoever asks was checked before."""
    files = case.sudo().file_ids.sorted("id") + case.sudo().answer_file_ids.sorted("id") if case else None
    if not files or not 0 <= n < len(files):
        raise request.not_found()
    answer = request.env["ir.binary"].sudo()._get_stream_from(files[n], "raw").get_response(as_attachment=files[n].mimetype not in PICTURES[:3])
    answer.headers["Cache-Control"] = "private, max-age=600"
    answer.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'"
    return answer


class CreatorCases(KolPortal):

    @http.route("/my/kol/booking/<int:booking_id>/ask", type="http", auth="user", methods=["POST"])
    def ask_offer(self, booking_id, text="", **kw):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        return self._ask(booking.campaign_id, booking.partner_id, text, f"/my/kol/booking/{booking_id}")

    @http.route("/my/kol/deals/<int:campaign_id>/ask", type="http", auth="user", methods=["POST"])
    def ask_deal(self, campaign_id, text="", **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        return self._ask(request.env["kol.campaign"].sudo().browse(campaign_id).exists(), partner, text, f"/my/kol/deals/{campaign_id}")

    def _ask(self, campaign, partner, text, back):
        request.env["kol.security.event"].sudo()._limit("questions", 20, 86400, f"ask{request.env.uid}")
        if not campaign:
            return request.redirect("/my/kol/deals")
        try:
            campaign._ask(partner.sudo(), text)
        except UserError as exc:
            return request.redirect(f"{back}?error={quote(exc.args[0])}#ask")
        return request.redirect(f"{back}?asked=1#ask")

    @http.route("/my/kol/booking/<int:booking_id>/problem", type="http", auth="user", methods=["GET", "POST"])
    def creator_problem(self, booking_id, **post):
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        here = f"/my/kol/booking/{booking_id}/problem"
        if request.httprequest.method == "POST":
            return request.redirect(problem(booking, "creator", post, here))
        found = view(booking, "creator")
        if not found["case"] and not found["may"]:
            return request.redirect(f"/my/kol/booking/{booking_id}")
        return self._kol_render("ittify_kol.portal_problem", "campaigns", {"partner": booking.partner_id, "booking": booking, "campaign": booking.campaign_id, "files_at": "/my/kol/problem", **found})

    @http.route("/my/kol/problem/<int:case_id>/<int:n>", type="http", auth="user", sitemap=False)
    def creator_picture(self, case_id, n, **kw):
        partner = self._kol_partner()
        case = request.env["kol.case"].sudo().browse(case_id).exists()
        return picture(case if partner and case.partner_id == partner else None, n)


class BrandCases(BrandChannel):

    def _on_it(self, campaign_id, booking_id):
        """The booking of a creator who said yes, on a campaign of this company."""
        campaign = self._campaign(campaign_id)
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id) if campaign and not campaign.is_own and not campaign.is_practice else None
        return booking if booking and (booking._may_report("brand") or booking._case()) else None

    @http.route("/brand/c/<int:campaign_id>/problem/<int:booking_id>", type="http", auth="user", methods=["GET", "POST"])
    def brand_problem(self, campaign_id, booking_id, **post):
        booking = self._on_it(campaign_id, booking_id)
        if not booking:
            return request.redirect(f"/brand/c/{campaign_id}")
        here = f"/brand/c/{campaign_id}/problem/{booking_id}"
        if request.httprequest.method == "POST":
            return request.redirect(problem(booking, "brand", post, here))
        return self._render("ittify_kol.brand_problem", {"campaign": booking.campaign_id, "booking": booking, "files_at": "/brand/problem", **view(booking, "brand")})

    @http.route("/brand/problem/<int:case_id>/<int:n>", type="http", auth="user", sitemap=False)
    def brand_picture(self, case_id, n, **kw):
        case, brand = request.env["kol.case"].sudo().browse(case_id).exists(), _brand()
        return picture(case if case and brand and case.campaign_id.client_id.commercial_partner_id == brand and request.env.user._kol_sees(case.campaign_id) else None, n)

    @http.route("/brand/c/<int:campaign_id>/answer/<int:question_id>", type="http", auth="user", methods=["POST"])
    def brand_answer(self, campaign_id, question_id, text="", **kw):
        campaign = self._campaign(campaign_id)
        question = campaign.question_ids.filtered(lambda q: q.id == question_id) if campaign else None
        if not question:
            return request.redirect(f"/brand/c/{campaign_id}")
        try:
            took = question._reply("brand", text)
        except UserError as exc:
            return request.redirect(f"/brand/c/{campaign_id}?error={quote(exc.args[0])}#questions")
        return request.redirect(f"/brand/c/{campaign_id}?message=" + quote(_("Sent, without the phone number, email or price in it.") if took else _("Sent. Everybody who's deciding about this job reads it.")))


class TeamCases(StaffApp):

    @http.route("/app/cases", type="http", auth="user")
    @guard()
    def cases(self, show="", **kw):
        Case = request.env["kol.case"]
        found = Case.search([("state", "=", "closed")] if show == "closed" else [("state", "!=", "closed")], limit=200)
        order = {"team": 0, "open": 1, "fixing": 2, "closed": 3}
        return self._render("ittify_kol.app_cases", "campaigns", _("Problems"), {"cases": found.sorted(lambda c: (order[c.state], c.team_since or c.create_date)), "show": show, "states": dict(Case._fields["state"].selection), "verdicts": dict(Case._fields["verdict"].selection),
                                                                              "count": Case.search_count([("state", "!=", "closed")])})

    @http.route("/app/cases/<int:case_id>", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def case(self, case_id, verdict="", said="", share="", fix_by="", **post):
        case = request.env["kol.case"].browse(case_id).exists()
        if not case:
            return request.redirect("/app/cases")
        if request.httprequest.method == "POST":
            def decide():
                if not request.env.user.has_group(MANAGER):
                    raise UserError(_("Only a campaign manager can decide this."))
                case._decide(verdict, said, number(share), as_date(fix_by))
                return _("Decided. Both of them have it in their email.")
            return self._run(f"/app/cases/{case.id}", decide)
        jobs = case.booking_ids
        return self._render("ittify_kol.app_case", "campaigns", case.name, {
            "case": case, "record": case._record(), "jobs": jobs, "fee": sum(jobs.mapped("agreed_fee")), "price": sum(jobs.mapped("client_price")), "cuttable": bool(case._cuttable()), "moment": lambda at: moment(at, year=False) if at else "", "fix_on": fields.Date.context_today(request.env.user) + timedelta(days=FIX),
            "names": {"brand": case.campaign_id._house(), "creator": case.partner_id.name, "team": "InstaKOL"}, "states": dict(case._fields["state"].selection), "files_at": "/app/problem", "before": case.search([("partner_id", "=", case.partner_id.id), ("id", "!=", case.id)], limit=10)})

    @http.route("/app/problem/<int:case_id>/<int:n>", type="http", auth="user", sitemap=False)
    @guard()
    def team_picture(self, case_id, n, **kw):
        return picture(request.env["kol.case"].browse(case_id).exists(), n)

    @http.route("/app/c/<int:campaign_id>/problem/<int:booking_id>", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def team_report(self, campaign_id, booking_id, **post):
        """For the client of a campaign the team runs, who has no page of its own."""
        campaign = self._campaign(campaign_id)
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id) if campaign else None
        if not booking:
            return request.redirect(f"/app/c/{campaign_id}")
        if request.httprequest.method == "POST":
            made = {}

            def report():
                made["case"] = booking.sudo()._report("team", post.get("about") or "", post.get("words") or "", pictures(), next(iter(ints([post.get("part")])), 0))
                return _("Noted. The creator has three days to say their side. The payment waits.")
            return self._run(lambda: f"/app/cases/{made['case'].id}" if made else f"/app/c/{campaign_id}/problem/{booking_id}", report)
        if booking._case() and not booking._may_report("team"):
            return request.redirect(f"/app/cases/{booking._case().id}")
        return self._render("ittify_kol.app_report", "campaigns", booking.partner_id.name, {"c": campaign, "booking": booking, "reasons": [(key, label) for key, who, label in ABOUT if who in ("brand", "both")], "may": booking._may_report("team"), "parts": booking._parts() if booking.stage_id else booking})

    @http.route("/app/c/<int:campaign_id>/answer/<int:question_id>", type="http", auth="user", methods=["POST"])
    @guard()
    def team_answer(self, campaign_id, question_id, text="", **post):
        campaign = self._campaign(campaign_id)
        question = campaign.question_ids.filtered(lambda q: q.id == question_id) if campaign else None
        if not question:
            return request.redirect(f"/app/c/{campaign_id}")

        def answer():
            question._reply("team", text)
            return _("Sent. Everybody who's deciding about this job reads it.")
        return self._run(f"/app/c/{campaign_id}#questions", answer)
