"""A creator's own page behind a secret link, to send to a brand: what kind of creator, how many Reels, how those do. The team has the same on top of /app/k/<id>.

    /shortlist/creator/<token>      one creator's own link
    /shortlist/list/<token>/<key>   the same page, for somebody who has the link to a list they're on
    /shortlist/<token>/<key>        and for the client of a campaign the team runs, who picks from its page
    /shortlist/picture/<key>        a picture on any of them

What it says is `_page()` in models/creator_page.py. How it hangs is worked out here (`drawn()`), so the templates only put it down.
"""
import re
from datetime import timedelta

from odoo import fields, http
from odoo.http import request
from odoo.tools import format_date

from ..models.creator_page import behind, same
from ..services import dates
from .portal import compact
from .report import KolClientReport

# How many pictures hang where: rows of three on a phone, and on a laptop of six. Long videos lie down, two and four in a row
BEST, BESIDE = 3, 6  # the best ones, and how many of the latest have room next to them on a laptop
MOST = {"tall": 12, "note": 12, "photo": 12, "long": 10}  # of the latest
ROW = 6  # of anything else: photo posts, another platform. Of long videos it's a large one and four small ones
HARDLY = 3  # with fewer than this there's nothing to hang
OVER = 1.02  # so much more than a usual one is better than usual
QUIET = timedelta(days=30)  # without a post there: then it says when the last one was
TABS = {"instagram": (r"https?://(?:www\.)?instagram\.com/[\w.]+", {"reel": "reels/"}), "youtube": (r"https?://(?:www\.|m\.)?youtube\.com/(?:@[^/]+|(?:channel|c|user)/[^/]+)", {"reel": "shorts", "video": "videos"})}


def page_url(partner):
    token = partner.sudo().kol_page_token
    return f"{request.httprequest.url_root.rstrip('/')}/shortlist/creator/{token}" if token else ""


def day(date, pattern=None):
    """12 Dec, with the year when that isn't clear."""
    return format_date(request.env, date, date_format=pattern or ("d MMM y" if dates.far(date, fields.Date.context_today(request.env.user)) else "d MMM")) if date else ""


def roughly(n):
    """27,684 as 28,000: seven bars next to each other have no room for more, and it says no less."""
    return round(n, 2 - len(str(n))) if n >= 100 else n


def said(names):
    """beauty, food and travel"""
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def upper(words):
    """Photo posts, for the start of a line. Names keep their own capitals: TikToks."""
    return words[:1].upper() + words[1:]


def tongue(words):
    """Chinese says so, or a screen reader spells it and a phone draws it with Japanese letters."""
    return "zh-Hans" if any("\u4e00" <= c <= "\u9fff" for c in words) else None


def _where(account, kind):
    """Where all of them are on the platform itself: Reels, Shorts and videos have a page of their own there."""
    profile, tabs = TABS.get(account["platform"], ("", {}))
    plain = account["url"].split("?")[0].split("#")[0].rstrip("/")
    return f"{plain}/{tabs[kind]}" if kind in tabs and re.fullmatch(profile, plain) else account["url"]


def _shape(platform, kind):
    """How a cover lies: most stand upright, a picture note is wider, a photo wider still, and a long video lies down."""
    return "long" if (platform, kind) == ("youtube", "video") else "note" if platform == "xhs" else "photo" if kind == "photo" else "tall"


def tile(r, usual, first=False):
    """One post on the wall. The number below is as large as it's good: with four times what a usual one gets it has four times the ink (--x is how tall it is, the root of that)."""
    of = "views" if r["views"] else "likes"
    times = r[of] / usual["n"] if usual and usual["of"] == of and usual["n"] else 0
    return {**r, "of": of, "n": r[of], "x": round(min(max(times, .1), 25) ** .5, 3) if times else 1, "over": times > OVER, "times": int(times) if first and times >= 2 else 0, "live": r["url"].startswith("http"), "first": first, "title": bool(first and r["pic"] and r["words"])}


def fill(rows, door, most, across=3):
    """(the posts, the door): full rows, with the way to all the others in the last place. A handful is all there is, so nothing is left out and nothing is behind a door."""
    if len(rows) < 5 or not door:
        return rows[:most], None
    n = min(most, len(rows) + 1)
    return rows[:n - n % across - 1], door


def wall(p):
    """The pictures, in the order they hang: the best ones, the latest, then what else they make and where else they post."""
    home, kind, latest = next(a for a in p["accounts"] if a["main"]), p["kind"], p["latest"]
    best, others = p["best"][:BEST], [k for k, row in p["others"].items() if row["n"] >= HARDLY]
    up, usual = {same(r["url"]) for r in best}, lambda r: p["usual"] if kind in ("", r["kind"]) else (p["others"].get(r["kind"]) or {}).get("usual")
    rest = [r for r in latest if same(r["url"]) not in up]
    mine = [r for r in rest if kind in ("", r["kind"])]
    if len(mine) < HARDLY:  # hardly any lately: then the latest are whatever they are
        mine, others = rest, []
    if len(best) < BEST or len(mine) < HARDLY:  # somebody new. None of a handful is the best of anything
        best, mine, others = [], latest, []
    shape, count = _shape(home["platform"], kind), p["count"]
    door = home["url"] and {"words": f"All {many(count)} {count['what']}" if count and not count["more"] and count["n"] > 1 else f"More on {home['platform_name']}", "url": _where(home, count["kind"] if count else kind)}
    shown, way = fill(mine, door, MOST[shape], 2 if shape == "long" else 3)
    walls = []
    for k in others:
        row, here = p["others"][k], _shape(home["platform"], k)
        some = [r for r in latest if r["kind"] == k]
        some = sorted(some, key=lambda r: (-r["views"], -r["likes"])) if here == "long" else some  # one of them hangs larger than the rest
        posts, on = fill(some, home["url"] and {"words": f"More on {home['platform_name']}", "url": _where(home, k)}, 5 if here == "long" else ROW, 5 if here == "long" else 3)
        walls.append({"title": upper(row["what"]), "short": row["what"], "note": _note(row["usual"], len(some) if here == "long" and len(some) > len(posts) else 0), "shape": here, "tiles": [tile(r, row["usual"]) for r in posts], "door": on, "strip": False})
    for a in p["accounts"]:
        posts = [r for r in a["latest"] if a["kind"] in ("", r["kind"])]
        posts, here = (posts, _shape(a["platform"], a["kind"])) if len(posts) >= HARDLY else (a["latest"], _shape(a["platform"], ""))
        if a["main"] or len(posts) < HARDLY:
            continue
        made, twice = next((m for m in a["made"] if a["kind"] in ("", m["kind"]) or m["every"]), None), len([b for b in p["accounts"] if b["platform"] == a["platform"]]) > 1
        posts, on = fill(posts, a["url"] and {"words": f"All {many(made)} {made['what']}" if made and not made["more"] else f"More on {a['platform_name']}", "url": _where(a, a["kind"])}, ROW)
        walls.append({"title": f"The latest on {a['platform_name']}" + (f", {a['at']}" if twice and a["at"] else ""), "short": a["platform_name"], "note": _note(a["usual"]), "shape": here, "tiles": [tile(r, a["usual"]) for r in posts], "door": on, "strip": True})
    if not latest and not walls:
        return None
    of, hung = p["best_of"], [*best, *shown, *(r for w in walls for r in w["tiles"])]
    return {"bare": not any(r["pic"] for r in hung), "by": "watched" if best and best[0]["views"] else "liked", "of": " ".join(filter(None, ["of", of["which"], many(of), "" if count and of["what"] == count["what"] else of["what"]])) if of else "", "shape": shape, "few": len(shown) < 5 and not best,
            "best": [tile(r, usual(r), i == 0) for i, r in enumerate(best)], "latest": [tile(r, usual(r)) for r in shown], "door": way, "walls": walls}


def _note(usual, out_of=0):
    """What stands next to the name of a row: best of the last 9, usually 45K views."""
    return ", ".join(filter(None, [out_of and f"best of the last {out_of}", usual and f"usually {compact(usual['n'])} {usual['of']}"]))


def many(row):
    """312, 1,240 or 12.3K, and a plus where there are more than we could turn the pages of."""
    return (f"{row['n']:,}" if row["n"] < 10_000 else compact(row["n"])) + ("+" if row.get("more") else "")


def _stats(p):
    """The three numbers next to the name: how many, what a usual one gets, who follows. What isn't known makes room for the next."""
    count, usual, home = p["count"], p["usual"], next(a for a in p["accounts"] if a["main"])
    return [row for row in (count and (many(count), count["what"]), usual and (compact(usual["n"]), f"usual {usual['of']}"), p["followers"] and (compact(p["followers"]), "followers"),
                            home["engagement"] and (f"{home['engagement']:.1f}%", "engagement")) if row][:3]


def _years(p):
    """Year by year, the last seven of them: how many they made, and what a usual one got. A year with a handful has no usual one, and with none at all the bars are how many there were."""
    count, years = p["count"], p["years"][-7:]
    if not count or count["n"] < 10 or len(years) < 2:
        return None
    of = "usual" if any(y["usual"] for y in years) else "n"
    most = max(y[of] for y in years)
    return {"of": of, "rows": [{**y, "high": round(y[of] / most, 3), "bar": roughly(y[of]) if of == "usual" else y[of]} for y in years]}


def _about(a, read, say=day):
    """The line under an account: 312 Reels, 96 photo posts. When the last one was only says something once it's been quiet for a while."""
    looked = a["read_on"] or read
    return upper(", ".join(filter(None, [*(f"{many(m)} {m['what']}" for m in a["made"]), a["likes"] and f"{compact(a['likes'])} likes in all", a["last"] and looked and a["last"] < looked - QUIET and f"last post {say(a['last'])}",
                                         a["read_on"] and f"read {say(a['read_on'])}"])))


def _places(p, say=day):
    """The table of where they post: a column for each number that at least one of the accounts has."""
    unit = next((a["usual"]["of"] for a in p["accounts"] if a["usual"]), "views")
    rows = [{**a, "line": _about(a, p["read_on"], say), "cells": {"Followers": (compact(a["followers"]) if a["followers"] else "", ""), "In 30 days": (f"{a['growth']:+.1f}%" if a["growth"] else "", ""),
                            f"Usual {unit}": (compact(a["usual"]["n"]) if a["usual"] else "", a["usual"]["of"] if a["usual"] and a["usual"]["of"] != unit else ""), "Engagement": (f"{a['engagement']:.1f}%" if a["engagement"] else "", "")}} for a in p["accounts"]]
    return {"rows": rows, "heads": [head for head in rows[0]["cells"] if any(r["cells"][head][0] for r in rows)]}


def drawn(p):
    """All that the templates in views/creator_page_templates.xml need for one creator."""
    if not p:
        return {"p": None}
    topics = [n if n.isupper() else n.lower() for n in p["niches"][:3]]
    kind = " ".join(filter(None, [p["size"], said(topics), "creator", p["city"] and f"in {p['city']}"]))
    hung, years = wall(p), _years(p)
    rest = ", ".join([*dict.fromkeys(w["short"] for w in (hung["walls"] if hung else [])), *(["year by year"] if years else []), "followers and engagement"])
    return {"p": p, "kind_line": upper(kind), "stats": _stats(p), "wall": hung, "years": years, "places": _places(p), "rest": upper(rest), "compact": compact, "many": many, "day": day, "tongue": tongue, "said": said}


class CreatorPage(KolClientReport):

    @http.route("/shortlist/creator/<string:token>", type="http", auth="public", methods=["GET"], sitemap=False)
    def creator_page(self, token, **kw):
        partner = self._found("res.partner", "kol_page_token", token)
        page = partner._page() if partner._page_open() else None
        return self._show(page) if page else self._lost()

    @http.route("/shortlist/list/<string:token>/<string:key>", type="http", auth="public", methods=["GET"], sitemap=False)
    def listed_page(self, token, key, **kw):
        return self._below(self._found("kol.roster", "token", token), f"/shortlist/list/{token}", key)

    @http.route("/shortlist/<string:token>/<string:key>", type="http", auth="public", methods=["GET"], sitemap=False)
    def proposed_page(self, token, key, **kw):
        campaign = self._found("kol.campaign", "shortlist_token", token)
        return self._below(campaign, f"/shortlist/{token}", key, pick=campaign._client_asked())

    @http.route("/shortlist/picture/<string:key>", type="http", auth="public", methods=["GET"], sitemap=False, save_session=False)
    def picture(self, key, **kw):
        """One picture on such a page. It isn't counted among the pages somebody opens: one of those has dozens."""
        cover = len(key) >= 20 and request.env["kol.cover"].sudo().search([("key", "=", key)], limit=1)
        if not cover or not cover._open_to(request.env.user):
            return request.make_response("", status=404)
        answer = request.env["ir.binary"].sudo()._get_stream_from(cover, "picture", mimetype="image/webp").get_response(as_attachment=False)
        answer.headers["Cache-Control"] = "private, max-age=86400"  # a day: whoever leaves isn't in other people's browsers for long
        return answer

    def _found(self, model, field, token):
        """What a secret link belongs to, or a page that says it leads nowhere."""
        self._slow()
        return len(token) >= 20 and request.env[model].sudo().search([(field, "=", token)], limit=1) or self._lost()

    def _below(self, place, back, key, pick=False):
        """Somebody on a list or a client's page. Whoever isn't on it any more leads back to it. `pick`: there people can be ticked, as long as they aren't confirmed yet."""
        partner = behind(place._pages(), key)
        pick = bool(partner and pick) and any(b.partner_id == partner and b.state in ("shortlisted", "proposed") for b in place.booking_ids)
        return self._show(partner._page(), back={"url": back, "name": place.name, "pick": pick}) if partner else request.redirect(back)

    @staticmethod
    def _show(page, back=None):
        return request.render("ittify_kol.creator_page", {**drawn(page), "back": back, "company": request.env.company.sudo()},
                              headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=120"})
