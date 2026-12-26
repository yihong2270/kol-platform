"""Help with writing: a brief that starts from a link, and scripts for each stage, for the brand, the team and each creator (models/writer.py)."""
from urllib.parse import quote, urlencode

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.selfserve import ACCEPTED
from ..models.writer import LANGS, LONGEST, MOST
from ..services.roster_csv import ints
from .app import StaffApp, guard
from .brand import BrandChannel, _brand
from .portal import KolPortal

SPOKEN = {"malay": "ms_MY", "bahasa melayu": "ms_MY", "chinese": "zh_CN", "mandarin": "zh_CN"}


def chosen(campaign, wanted):
    """The stage a page of scripts is about: the one asked for, or the first that isn't over. Nothing on a campaign without stages."""
    stages = campaign._script_stages()
    return stages.filtered(lambda s: s.id in ints([wanted]))[:1] or stages.filtered(lambda s: s.end_date and s.end_date >= fields.Date.context_today(s))[:1] or stages[:1]


def act(campaign, stage, post, partner=None):
    """What a form on a page of scripts does. Gives what to say about it."""
    do, _sep, which = (post.get("do") or "").partition(":")
    if do == "write":
        request.env["kol.security.event"].sudo()._limit("scripts", 25, 86400, f"script{request.env.uid}")
        campaign._new_script(stage, post.get("lang"), post.get("idea"), partner)
        return ""
    script = campaign._scripts(stage, partner).filtered(lambda s: str(s.id) == which)
    if script and do == "save":
        script._change(post.get("text"))
        return _("Saved.")
    if script and do == "drop":
        script.unlink()
        return _("Deleted.")
    if script and do in ("give", "keep") and not partner:
        script._give(do == "give")
        return _("Creators read it once they've said yes.") if do == "give" else _("Creators don't see it any more.")
    raise UserError(_("Nothing changed."))


def answer(campaign, stage, post, here, partner=None):
    """Do it, and go back to the page."""
    at = f"{here}?s={stage.id}" if stage else f"{here}?"
    try:
        said = act(campaign, stage, post, partner)
    except UserError as exc:
        return request.redirect(f"{at}&error={quote(exc.args[0])}")
    return request.redirect(at + (f"&message={quote(said)}" if said else "") + ("#new" if post.get("do") == "write" else ""))


def view(campaign, stage, here, partner=None):
    """What the pages have in common."""
    mine = campaign._scripts(stage, partner)
    return {"script_stage": stage, "script_stages": campaign._script_stages(), "scripts": mine, "scripts_at": here, "script_langs": LANGS, "script_most": MOST, "script_longest": LONGEST,
            "refresh": "3" if mine.filtered(lambda s: s._waits()) else None}


class BrandWriter(BrandChannel):

    @http.route("/brand/new/from", type="http", auth="user", methods=["POST"])
    def brief_from(self, text="", who="", **kw):
        """Start a brief from a link, an old brief or notes. `who`: it's about one creator, and stays about them."""
        if not _brand():
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("pasted briefs", 20, 3600, f"paste{request.env.uid}")
        try:
            paste = request.env["kol.paste"]._start(request.env.user, text)
        except UserError as exc:
            return request.redirect("/brand/new?" + urlencode({"error": exc.args[0], "who": who[:60]}))
        return request.redirect("/brand/new?" + urlencode({"from": paste.id, "who": who[:60]}))

    @http.route("/brand/c/<int:campaign_id>/scripts", type="http", auth="user", methods=["GET", "POST"])
    def brand_scripts(self, campaign_id, s="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_practice or campaign.cancelled_on:
            return request.redirect(f"/brand/c/{campaign_id}" if campaign else "/brand")
        here, stage = f"/brand/c/{campaign_id}/scripts", chosen(campaign, s)
        if request.httprequest.method == "POST":
            return answer(campaign, stage, post, here)
        spoken = next((SPOKEN[n.lower()] for n in campaign.language_ids.with_context(lang="en_US").mapped("name") if n.lower() in SPOKEN), "en_US")
        return self._render("ittify_kol.brand_scripts", {"campaign": campaign, "script_lang": spoken, **view(campaign, stage, here)})


class CreatorWriter(KolPortal):

    @http.route("/my/kol/booking/<int:booking_id>/script", type="http", auth="user", methods=["GET", "POST"])
    def creator_script(self, booking_id, **post):
        """What the brand gave them to start from, and their own. Only after a yes: both are made of the brief."""
        booking = self._kol_booking(booking_id)
        if not booking or booking.state not in ACCEPTED or booking.campaign_id.is_practice:
            return request.redirect(f"/my/kol/booking/{booking_id}" if booking else "/my/kol")
        campaign, partner, here = booking.campaign_id, booking.partner_id, f"/my/kol/booking/{booking_id}/script"
        if request.httprequest.method == "POST":
            return answer(campaign, booking.stage_id, post, here, partner)
        return self._kol_render("ittify_kol.portal_script", "campaigns", {
            "partner": partner, "booking": booking, "campaign": campaign, "given": campaign._given(booking.stage_id), "script_lang": request.env.lang if request.env.lang in dict(LANGS) else "en_US", **view(campaign, booking.stage_id, here, partner)})


class TeamWriter(StaffApp):

    @http.route("/app/c/<int:campaign_id>/scripts", type="http", auth="user", methods=["GET", "POST"])
    @guard()
    def team_scripts(self, campaign_id, s="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.is_own or campaign.is_practice:
            return request.redirect(f"/app/c/{campaign_id}")
        here, stage = f"/app/c/{campaign_id}/scripts", chosen(campaign, s)
        if request.httprequest.method == "POST":
            return answer(campaign, stage, post, here)
        return self._render("ittify_kol.app_scripts", "campaigns", campaign.name, {"c": campaign, "script_lang": "en_US", **view(campaign, stage, here)})
