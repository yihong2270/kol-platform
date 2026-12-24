"""Tracking every creator's numbers per platform, and finding new ones."""
from urllib.parse import urlencode

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..services import contacts, platforms, roster_csv
from .app import StaffApp, guard
from .brand import ints
from .excel import _Book

SORTS = ("followers", "growth", "views", "likes", "comments", "shares", "saves", "engagement", "last")


class Tracking(StaffApp):

    @http.route("/app/tracking", type="http", auth="user")
    @guard()
    def tracking(self, platform="", sort="followers", flagged="", q="", verify="", show="", **kw):
        names = self._choices()["platform_names"]
        platform, sort = platform if platform in names else "", sort if sort in SORTS else "followers"
        shown = min(max(int(roster_csv.number(show)) or 40, 40), 2000)
        accounts, trends, total = request.env["kol.account"]._board(platform, sort, bool(flagged), q.strip()[:60], limit=shown, verify=bool(verify))
        columns = [("followers", _("Followers"), "followers"), ("growth", _("30 days"), "growth_30d"), ("views", _("Views"), "median_views"), ("likes", _("Likes"), "avg_likes"), ("comments", _("Comments"), "avg_comments"),
                   ("shares", _("Shares"), "avg_shares"), ("saves", _("Saves"), "avg_saves"), ("engagement", _("Engagement"), "engagement_rate"), ("last", _("Last post"), "last_post_at")]
        columns = [c for c in columns if c[0] in ("followers", sort) or any(accounts.mapped(c[2]))]  # a column nobody has a number for is left out
        count = {p: n for p, n in request.env["kol.account"]._read_group([("partner_id.active", "=", True)], ["platform"], ["__count"])}
        asleep = [names[p] for p in names if p != "facebook" and count.get(p) and p in (platform or p) and not platforms.can_read(request.env, p)]  # nothing reads these yet
        return self._render("ittify_kol.app_tracking", "creators", _("Tracking"), {
            "accounts": accounts, "trends": trends, "total": total, "platform": platform, "sort": sort, "flagged": flagged, "q": q,
            "count": count, "verify": verify, "asleep": " and ".join(filter(None, [", ".join(asleep[:-1]), asleep[-1]])) if asleep else "", "asking": request.env["kol.account"].search_count([("verify_asked", "=", True)]), "flags": request.env["kol.account"].search_count([("partner_id.active", "=", True), ("flag", "!=", False)]),
            "sorts": [c[:2] for c in columns], "known": {c[0] for c in columns}, "more": self._more(shown + 100) if total > shown else "", **self._choices()})

    @http.route("/app/tracking.xlsx", type="http", auth="user")
    @guard()
    def tracking_file(self, platform="", **kw):
        accounts, _trends, _total = request.env["kol.account"]._board(platform if platform in self._choices()["platform_names"] else "", limit=5000)
        x = _Book()
        sheet = x.book.add_worksheet("Tracking")
        x.table(sheet, 0, [("Creator", 26), ("Platform", 13), ("Handle", 24), ("Followers", 12), ("30 days %", 10), ("Views a post", 13), ("Likes a post", 13),
                           ("Comments a post", 13), ("Shares a post", 12), ("Saves a post", 12), ("Engagement %", 12), ("Posts in 30 days", 12), ("Last post", 14),
                           ("Last read", 14), ("Worth a look", 34)])
        names = self._choices()["platform_names"]
        for row, a in enumerate(accounts, 1):
            for col, (value, look) in enumerate([
                    (a.partner_id.name, x.cell), (names.get(a.platform), x.cell), (a.handle, x.text), (a.followers, x.int), (a.growth_30d, x.money), (a.median_views, x.int),
                    (a.avg_likes, x.int), (a.avg_comments, x.int), (a.avg_shares, x.int), (a.avg_saves, x.int), (a.engagement_rate, x.money), (a.posts_30d, x.int),
                    (a.last_post_at.date() if a.last_post_at else "", x.date), (a.last_tracked.date() if a.last_tracked else "", x.date), (a.flag or "", x.cell)]):
                sheet.write(row, col, value, look)
        return x.response("InstaKOL tracking")

    # ------------------------------------------------------------ finding talent

    @http.route("/app/find", type="http", auth="user")
    @guard()
    def find(self, platform="", words="", minimum="", campaign="", **kw):
        env = request.env
        names = {k: v for k, v in self._choices()["platform_names"].items() if k != "facebook"}
        ready = {p: platforms.can_search(env, p) for p in names}
        platform = platform if platform in names else next((p for p in names if ready[p]), "tiktok")
        chosen = self._campaign(ints([campaign or 0])) if campaign else env["kol.campaign"]
        ideas = env["kol.talent.search"].sudo()._words_for(chosen) if chosen else [
            "kecantikan", "makan sedap", "mommy malaysia", "gadget malaysia", "马来西亚美食", "ootd malaysia"]
        rows, error = [], ""
        if words.strip():
            env["kol.security.event"].sudo()._limit("talent searches", 120, 3600, f"user{env.uid}")
            try:
                rows = env["kol.talent.search"]._look(platform, words, int(roster_csv.number(minimum)))
            except UserError as exc:
                error = exc.args[0]
        names_of = {"email": _("Email"), "whatsapp": "WhatsApp", "instagram": "Instagram", "telegram": "Telegram", "page": _("Link page")}
        rows = [(row, known, ", ".join(dict.fromkeys(names_of[w["how"]] for w in contacts.read(row.get("bio"))))) for row, known in rows]
        return self._render("ittify_kol.app_find", "creators", _("Find new creators"), {
            "rows": rows, "error": error, "platform": platform, "names": names, "ready": ready, "words": words, "minimum": minimum,
            "ideas": ideas, "campaign": chosen, "join_url": f"{env['ir.config_parameter'].sudo().get_param('web.base.url')}/join", **self._choices()})

    @http.route("/app/find/add", type="http", auth="user", methods=["POST"])
    @guard()
    def find_add(self, platform="", words="", minimum="", campaign="", **post):
        picks = set(ints(request.httprequest.form.getlist("pick")))
        back = "/app/find?" + urlencode({"platform": platform, "words": words, "minimum": minimum, "campaign": campaign})

        def add():
            if not picks:
                raise UserError(_("Tick at least one person."))
            Search = request.env["kol.talent.search"]
            rows = Search._look(platform, words, int(roster_csv.number(minimum)))
            added = sum(bool(Search._add(row, f"Search: {words}")) for i, (row, known) in enumerate(rows) if i in picks and not known)
            return _("%s kept as prospects. Their numbers are being read now.", added)
        return self._run(back, add)
