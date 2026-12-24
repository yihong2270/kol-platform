"""InstaKOL as an app on a phone: what the phone reads to put it on the home screen, and posts that are shared to it from another app.

Nothing is kept on the phone and nothing works without a connection. It is the same site, opened without the browser around it."""
import json
from urllib.parse import quote

from odoo import _, http
from odoo.http import request

from ..models.static_version import STATIC_VERSION
from ..services import links
from .portal import KolPortal

STARTS = {"creator": "/my/kol", "brand": "/brand", "team": "/app"}  # one phone can have all three: each has an address of its own


class Phone(KolPortal):
    @http.route("/instakol/app/<string:door>.webmanifest", type="http", auth="none", sitemap=False)
    def phone_app(self, door, **kw):
        start = STARTS.get(door)
        if not start:
            return request.not_found()
        picture = lambda name, size, use: {"src": f"/ittify_kol/static/img/{name}.png?v={STATIC_VERSION}", "sizes": f"{size}x{size}", "type": "image/png", "purpose": use}
        app = {"id": start, "name": "InstaKOL", "short_name": "InstaKOL", "start_url": start, "scope": "/", "display": "standalone", "theme_color": "#1A1918", "background_color": "#C8F250",
               "icons": [picture("app-192", 192, "any"), picture("app-512", 512, "any"), picture("app-full", 512, "maskable")]}
        if door == "creator":  # Android then lists InstaKOL under Share in TikTok, Instagram and the rest
            app["share_target"] = {"action": "/my/kol/shared", "method": "GET", "params": {"title": "title", "text": "text", "url": "url"}}
        return request.make_response(json.dumps(app), headers=[("Content-Type", "application/manifest+json"), ("Cache-Control", "public, max-age=86400")])

    @http.route("/my/kol/shared", type="http", auth="user")
    def kol_shared(self, title="", text="", url="", **kw):
        """A post shared from another app: to the job that waits for it, with the link filled in. Nothing is saved before they press the button."""
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        link = links.find(" ".join((url, text, title))[:2000])
        if not link:
            return request.redirect("/my/kol?error=" + quote(_("There's no link to a post in what you shared.")))
        jobs = self._kol_bookings(partner.sudo()).filtered(lambda b: b.state in ("approved", "posted", "insights_due") and not b._is_clip() and (b._missing() if b.stage_id else not b.post_ids) and (not b.stage_id or b.stage_id._begun()))
        to = lambda b: f"/my/kol/booking/{b.id}?link={quote(link, safe='')}#" + (f"s{b.id}" if b.stage_id else "post")
        if len(jobs) == 1:
            return request.redirect(to(jobs))
        if not jobs:
            return request.redirect("/my/kol?error=" + quote(_("No job is waiting for a link right now.")))
        return self._kol_render("ittify_kol.portal_shared", "home", {"partner": partner.sudo(), "rows": [(b, to(b)) for b in jobs.sorted(lambda b: (str(b._by() or "9999"), b.id))], "link": link})
