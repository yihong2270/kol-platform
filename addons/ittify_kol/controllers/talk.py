"""Messages between a brand and a creator: the brand's page, the creator's page, and the team's."""
from datetime import timedelta
from urllib.parse import quote

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.talk import GAP, LONGEST
from ..services.roster_csv import ints
from .agreements import moment
from .app import StaffApp, guard
from .brand import ACCEPTED, BrandChannel
from .portal import KolPortal

SHOWN = 30


def early():
    """The browser fetches a page before anyone opens it. Then nobody has read anything yet, so it has to come back when they do."""
    return request.make_response("", status=503) if "prefetch" in (request.httprequest.headers.get("Sec-Purpose") or "") else None


def newer(booking, side, since):
    """Asked by static/src/portal/talk.js while the page is open."""
    last = ints([since]) or [0]
    return request.make_json_response({"new": bool(booking._talk(side)["thread"].filtered(lambda m: m.id > last[0] and m.side != side))}, headers={"Cache-Control": "no-store"})


def page(booking, side, back, here, show_all=False):
    """What the template needs, and the messages are read from now on."""
    talk = booking._talk(side)
    thread = talk["thread"]
    fresh = thread.filtered(lambda m: m.side != side and not m[f"seen_{side}"])
    booking._read_talk(side)
    lines = thread if show_all else thread[-SHOWN:]
    return {"talk": talk, "lines": lines, "fresh": fresh, "earlier": len(thread) - len(lines), "mine": side, "moment": lambda at: moment(at, year=at < fields.Datetime.now() - timedelta(days=180)), "gap": GAP, "longest": LONGEST, "here": here, "talk_back": back,
            "bare": not booking.is_own, "took": any(GAP in m.text for m in lines if m.tidied)}


def send(booking, side, text, here):
    try:
        request.env["kol.security.event"].sudo()._limit("messages", 40, 3600, f"talk{request.env.uid}")
        said = booking.with_env(request.env(su=True))._say(side, text)
    except UserError as exc:
        return request.redirect(f"{here}?error={quote(exc.args[0])}#write")
    return request.redirect(here + (f"?message={quote(_('Sent, without the phone number, email or price in it.'))}" if said.tidied else "") + "#last")


class BrandTalk(BrandChannel):

    def _talking(self, campaign_id, booking_id):
        campaign = self._campaign(campaign_id)
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id) if campaign and not campaign.is_practice else None
        if not booking or not (booking._mine().filtered(lambda b: b.state in ACCEPTED) or booking._talk("brand")["any"]):
            return None  # who it is stays a secret until they say yes
        return booking

    @http.route("/brand/c/<int:campaign_id>/talk/<int:booking_id>", type="http", auth="user", methods=["GET", "POST"])
    def brand_talk(self, campaign_id, booking_id, text="", **kw):
        booking = self._talking(campaign_id, booking_id)
        if not booking:
            return request.redirect(f"/brand/c/{campaign_id}")
        here = f"/brand/c/{campaign_id}/talk/{booking_id}"
        if request.httprequest.method == "POST":
            return send(booking, "brand", text, here)
        if kw.get("since"):
            return newer(booking, "brand", kw["since"])
        if early():
            return early()
        return self._render("ittify_kol.brand_talk", {"campaign": booking.campaign_id, **page(booking, "brand", f"/brand/c/{campaign_id}", here, kw.get("all"))})


class PortalTalk(KolPortal):

    @http.route("/my/kol/booking/<int:booking_id>/talk", type="http", auth="user", methods=["GET", "POST"])
    def portal_talk(self, booking_id, text="", **kw):
        booking = self._kol_booking(booking_id)
        talk = booking._talk("creator") if booking and not booking.campaign_id.is_practice else None
        if not talk or not (talk["open"] or talk["any"]):
            return request.redirect(f"/my/kol/booking/{booking_id}" if booking else "/my/kol")
        here = f"/my/kol/booking/{booking_id}/talk"
        if request.httprequest.method == "POST":
            return send(booking, "creator", text, here)
        if kw.get("since"):
            return newer(booking, "creator", kw["since"])
        if early():
            return early()
        return self._kol_render("ittify_kol.portal_talk", "campaigns", {"partner": booking.partner_id, "campaign": booking.campaign_id, **page(booking, "creator", f"/my/kol/booking/{booking_id}", here, kw.get("all"))})


    @http.route("/my/kol/whatsapp", type="http", auth="user", methods=["POST"])
    def portal_whatsapp(self, **kw):
        """WhatsApp messages about their jobs, on or off. Emails go on."""
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        partner.sudo().kol_whatsapp = not partner.sudo().kol_whatsapp
        return request.redirect("/my/kol/me?message=" + quote(_("You get your jobs on WhatsApp too.") if partner.sudo().kol_whatsapp else _("No more WhatsApp messages. Emails still come.")))


class AppTalk(StaffApp):

    @http.route("/app/c/<int:campaign_id>/talk/<int:booking_id>", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def app_talk(self, campaign_id, booking_id, text="", **kw):
        campaign = self._campaign(campaign_id)
        booking = campaign.booking_ids.filtered(lambda b: b.id == booking_id) if campaign and not campaign.is_own and not campaign.is_practice else None  # what a company and its own creators write is theirs
        if not booking or not (booking._talk("team")["open"] or booking._talk("team")["any"]):
            return request.redirect(f"/app/c/{campaign_id}")
        here = f"/app/c/{campaign_id}/talk/{booking_id}"
        if request.httprequest.method == "POST":
            return send(booking, "team", text, here)
        if kw.get("since"):
            return newer(booking, "team", kw["since"])
        if early():
            return early()
        return self._render("ittify_kol.app_talk", "campaigns", booking.partner_id.name, {"c": campaign, **page(booking, "team", f"/app/c/{campaign_id}", here, kw.get("all"))})
