"""The terms and the privacy notice, in three languages, and what people agreed to: for the creator who said yes, the brand it's for, and the team."""
from urllib.parse import quote

from markupsafe import Markup

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date, format_datetime

from ..models.agreements import DOCS, KINDS
from ..models.reference import TIMEZONE
from .app import StaffApp, guard
from .brand import BrandChannel
from .portal import LANGUAGES, KolPortal

PAGES = {"brand": "/brand/terms", "creator": "/creator/terms", "privacy": "/privacy"}


def moment(at, year=True):
    """24 Dec 2026, 14:02"""
    zh = (request.env.lang or "").startswith("zh")
    return format_datetime(request.env, at, tz=TIMEZONE, dt_format=("y年" if year and zh else "") + "M月d日 HH:mm" if zh else "d MMM y, HH:mm" if year else "d MMM, HH:mm") if at else ""


class Terms(BrandChannel):

    def _doc(self, kind, lang="", version=None):
        user, active = request.env.user, dict(request.env["res.lang"].sudo().search([("code", "in", [code for code, _label in LANGUAGES])]).mapped(lambda l: (l.code, l)))
        mine = version.lang if version else "en_US" if kind == "brand" else lang or (user.lang if not user._is_public() else request.env.lang)  # brands work in English here
        lang = mine if mine in active else "en_US"
        request.update_context(lang=lang)
        names = {"brand": _("Terms for brands"), "creator": _("Terms for creators"), "privacy": _("Privacy notice")}
        about = {"brand": _("What you agree to when you buy a creator campaign on InstaKOL, and how refunds work."), "creator": _("What you agree to when you take a job on InstaKOL, and how you get paid."),
                 "privacy": _("What InstaKOL does with information about you, and what you can ask.")}
        return self._render("ittify_kol.terms_page", {
            "kind": kind, "title": names[kind], "about": about[kind], "page_lang": lang, "languages": [] if version or kind == "brand" else [(code, label) for code, label in LANGUAGES if code in active],
            "docs": [("brand", PAGES["brand"], _("For brands")), ("creator", PAGES["creator"], _("For creators")), ("privacy", PAGES["privacy"], _("Privacy"))], "now": PAGES[kind],
            "old": format_date(request.env, version.create_date, date_format="d MMMM y") if version else "", "body": Markup(version.html if version else request.env["kol.terms"]._text(kind, lang))})

    @http.route("/brand/terms", type="http", auth="public", sitemap=True)
    def brand_terms(self, lang="", **kw):
        return self._doc("brand", lang)

    @http.route("/creator/terms", type="http", auth="public", sitemap=True)
    def creator_terms(self, lang="", **kw):
        return self._doc("creator", lang)

    @http.route("/privacy", type="http", auth="public", sitemap=True)
    def privacy(self, lang="", **kw):
        return self._doc("privacy", lang)

    @http.route("/terms/<int:terms_id>", type="http", auth="public", sitemap=False)
    def old_terms(self, terms_id, **kw):
        """The version somebody agreed to. There is nothing private in it."""
        version = request.env["kol.terms"].sudo().browse(terms_id).exists()
        return self._doc(version.kind, version=version) if version else request.redirect("/brand/terms")

    @http.route("/brand/c/<int:campaign_id>/agreement/<int:agreement_id>", type="http", auth="user")
    def brand_agreement(self, campaign_id, agreement_id, **kw):
        campaign = self._campaign(campaign_id)
        found = campaign.agreement_ids.filtered(lambda a: a.id == agreement_id) if campaign else None
        if not found:
            return request.redirect(f"/brand/c/{campaign_id}" if campaign else "/brand")
        return self._render("ittify_kol.brand_agreement", {"campaign": campaign, "a": found, "rows": found.rows if found.kind == "order" else found.shown, "when": moment(found.signed_at)})


class PortalAgreements(KolPortal):

    @http.route("/my/kol/agreement/<int:agreement_id>", type="http", auth="user")
    def agreement(self, agreement_id, **kw):
        partner = self._kol_partner()
        found = request.env["kol.agreement"].sudo().search([("id", "=", agreement_id), ("partner_id", "=", partner.id if partner else 0), ("kind", "in", ("yes", "dates", "identity"))], limit=1)
        if not found:
            return request.redirect("/my/kol")
        job = found.booking_ids[:1]
        return self._kol_render("ittify_kol.portal_agreement", "campaigns", {"partner": partner.sudo(), "a": found, "when": moment(found.signed_at), "back": f"/my/kol/booking/{job.id}" if job else "/my/kol/campaigns"})

    @http.route("/my/kol/booking/<int:booking_id>/confirm", type="http", auth="user", methods=["POST"])
    def confirm(self, booking_id, **kw):
        """A job the team booked by hand: the creator reads it and says yes."""
        booking = self._kol_booking(booking_id)
        if not booking:
            return request.redirect("/my/kol")
        try:
            booking.with_env(request.env)._confirm_yes()
        except UserError as exc:
            return request.redirect(f"/my/kol/booking/{booking_id}?error=" + quote(exc.args[0]))
        return request.redirect(f"/my/kol/booking/{booking_id}?message=" + quote(_("Thank you. Your copy is on this page.")))


class AppAgreements(StaffApp):

    @http.route("/app/agreement/<int:agreement_id>", type="http", auth="user")
    @guard()
    def app_agreement(self, agreement_id, **kw):
        found = request.env["kol.agreement"].browse(agreement_id).exists()
        if not found:
            return request.redirect("/app/campaigns")
        return self._render("ittify_kol.app_agreement", "campaigns", found.name, {
            "a": found, "kinds": dict(KINDS), "docs": dict(DOCS), "when": moment(found.signed_at),
            "back": f"/app/c/{found.campaign_id.id}" if found.campaign_id else f"/app/k/{found.partner_id.id}" if found.partner_id.is_kol else f"/app/brands/{found.partner_id.commercial_partner_id.id}"})
