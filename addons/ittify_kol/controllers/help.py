"""Help: /brand/help, /creator/help (English, Malay, Chinese) and /app/help.

What it says is in services/guide*.py, which the handbooks read too. The pictures come from design/handbook/shots.py, the PDFs from design/handbook/book.py.
Anybody may read the help for brands and creators. The team's words, pictures and handbook are for people who are signed in for the team."""
import re

from odoo import _, http
from odoo.http import request

from ..services import guide
from .app import StaffApp, guard
from .brand import BrandChannel
from .join import in_language
from .portal import KolPortal

BASE = {"brand": "/brand/help", "creator": "/creator/help", "team": "/app/help"}
BOOKS = guide.MODULE / "handbook"
SHORT = {"ms_MY": "ms", "zh_CN": "zh"}
# the subject that belongs to a page: its Help link leads there. The first that fits counts
NEAR = {
    "brand": ((r"/calendar$|/add$|/stage/", "calendar"), (r"/choose$", "choose"), (r"/scripts", "scripts"), (r"/talk", "talk"), (r"/problem", "problem"), (r"/brand/(new|c/\d+/edit)", "brief"), (r"/brand/own", "invite"),
              (r"/brand/c/\d+$", "numbers"), (r"/creators/(lists|worked)", "lists"), (r"/brand/creators", "own"), (r"/company/(brands|people)", "brands"), (r"/brand/company", "people")),
    "creator": ((r"/identity", "who"), (r"/deals", "deals"), (r"/money", "money"), (r"/kol/page", "card"), (r"/kol/(me|details)", "profile"), (r"/talk", "talk"), (r"/problem", "problem"), (r"/script", "script"), (r"/agreement", "agreement"), (r"/booking/", "steps")),
    "team": ((r"/app/identity", "identity"), (r"/app/review", "review"), (r"/app/cases", "problems"), (r"/app/payouts", "pay"), (r"/app/queue", "queue"), (r"/app/creators/add", "load"), (r"/app/creators", "creator"), (r"/app/k/", "creator"), (r"/app/tracking", "tracking"), (r"/app/find", "find"),
             (r"/app/lists", "lists"), (r"/app/campaigns/new", "managed"), (r"/app/c/\d+/talk", "talk"), (r"/app/(campaigns|c/)", "campaign"), (r"/app/brands", "brands"), (r"/app/settings", "open"), (r"/app/security", "safe"), (r"/app/practice", "practice"), (r"/app/numbers", "books")),
}


STATE = {"draft": "plan", "proposed": "plan", "approved": "offers", "running": "numbers", "insights": "numbers", "reporting": "report", "done": "report"}  # a campaign's own page: what it's about now


def near(side, campaign=None):
    """Where Help leads from the page somebody is on."""
    path = request.httprequest.path
    if campaign and re.search(r"/brand/c/\d+$", path) and campaign.state in STATE:
        return f"{BASE[side]}/{STATE[campaign.state]}"
    key = next((key for test, key in NEAR[side] if re.search(test, path)), "") if not path.startswith(BASE[side]) else ""
    return f"{BASE[side]}/{key}" if key else BASE[side]


def book(side, lang="en"):
    """The handbook as a file, if it was made."""
    path = BOOKS / {"brand": "InstaKOL for brands.pdf", "team": "InstaKOL handbook.pdf", "creator": f"InstaKOL for creators{'' if lang == 'en' else ' ' + lang}.pdf"}[side]
    return path if path.exists() else None


def send(path, kind, private=False):
    return request.make_response(path.read_bytes(), headers=[("Content-Type", kind), ("Content-Disposition", f'inline; filename="{path.name}"'), ("Cache-Control", "private, no-store" if private else "public, max-age=3600")])


def page(side, key, q, lang="en_US"):
    """What a page needs, and its title. (None, None) when there's no such subject."""
    short = SHORT.get(lang, "en")
    values = {"side": side, "base": BASE[side], "topic": None, "before": None, "after": None, "q": (q or "")[:60].strip(), "sizes": guide.sizes(), "pdf": bool(book(side, short)), "short": short,
              "shot": lambda name: f"/app/help/pic/{name}.webp" if guide.whose(name) == "team" else f"/ittify_kol/static/img/help/{name}{'.' + short if guide.whose(name) == 'creator' else ''}.webp"}
    if key:
        found = guide.find(side, key, short)
        if not found:
            return None, None
        values.update(zip(("topic", "before", "after"), found), page_about=found[0]["lead"].striptags())
        values["flow"] = guide.flow() if side == "team" and key == "flow" else ""
        values["others"] = [t for g in guide.side(side, short) if g["name"] == found[0]["group"] for t in g["topics"] if t["key"] != key]
        return values, found[0]["title"]
    said = values["q"].lower().split()
    values["groups"] = [{**g, "topics": [t for t in g["topics"] if all(w in t["words"] for w in said)]} for g in guide.side(side, short)]
    values["page_about"] = guide.about(side, short)
    return values, _("Help")


class BrandHelp(BrandChannel):

    @http.route(["/brand/help", "/brand/help/<string:key>"], type="http", auth="public", website=True, sitemap=False)
    def brand_help(self, key="", q="", **kw):
        values, title = page("brand", key, q)
        return self._render("ittify_kol.brand_help", {**values, "page_title": title, "tab": "help"}) if values else request.redirect(BASE["brand"])

    @http.route("/brand/help/handbook.pdf", type="http", auth="public", sitemap=False)
    def brand_book(self, **kw):
        path = book("brand")
        return send(path, "application/pdf") if path else request.redirect(BASE["brand"])

    def _render(self, template, values, status=200):
        return super()._render(template, {"help_at": near("brand", values.get("campaign")), **values}, status)


class CreatorHelp(KolPortal):

    @http.route(["/creator/help", "/creator/help/<string:key>"], type="http", auth="public", sitemap=False)
    def creator_help(self, key="", q="", lang=None, **kw):
        partner = self._kol_partner() if not request.env.user._is_public() else None
        if partner and not lang:
            values, title = page("creator", key, q, request.env.lang)
            return self._kol_render("ittify_kol.portal_help", "help", {**values, "page_title": title, "partner": partner.sudo()}) if values else request.redirect(BASE["creator"])
        active, lang = in_language(lang)
        values, title = page("creator", key, q, lang)
        return request.render("ittify_kol.open_help", {**values, "page_title": title, "languages": active.items(), "current_lang": lang, "help_at": BASE["creator"]}) if values else request.redirect(BASE["creator"])

    @http.route("/creator/help/handbook.pdf", type="http", auth="public", sitemap=False)
    def creator_book(self, lang="", **kw):
        path = book("creator", lang if lang in guide.LANGS else SHORT.get(request.env.lang, "en"))
        return send(path, "application/pdf") if path else request.redirect(BASE["creator"])

    def _kol_render(self, template, tab, values):
        return super()._kol_render(template, tab, {"help_at": near("creator"), **values})


class StaffHelp(StaffApp):

    @http.route(["/app/help", "/app/help/<string:key>"], type="http", auth="user")
    @guard()
    def app_help(self, key="", q="", **kw):
        values, title = page("team", key, q)
        return self._render("ittify_kol.app_help", "help", title, values) if values else request.redirect(BASE["team"])

    @http.route("/app/help/handbook.pdf", type="http", auth="user")
    @guard()
    def app_book(self, **kw):
        path = book("team")
        return send(path, "application/pdf", private=True) if path else request.redirect(BASE["team"])

    @http.route("/app/help/pic/<string:name>.webp", type="http", auth="user")
    @guard()
    def app_picture(self, name, **kw):
        path = BOOKS / "team" / f"{name}.webp"
        return send(path, "image/webp") if re.fullmatch(r"t-[\w-]{2,30}", name) and path.exists() else request.not_found()

    def _render(self, template, tab, title, values):
        return super()._render(template, tab, title, {"help_at": near("team"), **values})
