"""A creator's own page behind a secret link, to send to a brand: what kind of creator, how many Reels, how those do. The team has the same on top of /app/k/<id>.

    /shortlist/creator/<token>      one creator's own link
    /shortlist/list/<token>/<key>   the same page, for somebody who has the link to a list they're on
    /shortlist/<token>/<key>        and for the client of a campaign the team runs, who picks from its page

What it says is `_page()` in models/creator_page.py. How it's drawn is worked out here, so the templates only put it down.
"""
from odoo import fields, http
from odoo.http import request
from odoo.tools import format_date

from ..models.creator_page import behind, called
from ..services import dates
from .portal import compact
from .report import KolClientReport

# The latest posts stand next to each other like houses in a street, and all of these are shares of how high it can be.
LINE = .26  # where a usual one ends, on every page: a creator is compared with themselves
ROOM = .8  # the third best one ends here at most, so two that everybody saw don't press the rest flat
NEARLY = 1.25  # when the best one is only this much too tall, all of them shrink a little. Taller than that, it's cut and says so
SECOND = .84  # where the second best ends when it has to be cut as well
CLOSE = .06  # this near to a usual one, a bar ends on the line
FEW = .7  # the best of somebody new, who has no usual one yet. The room above it is for what each bar says
MARKS = ((420, 6, 11, 5), (800, 5, 8, 3), (1500, 4, 6, 2))  # up to so many posts: how wide and high the mark for each is, and what's between two. The more there are, the smaller


def page_url(partner):
    token = partner.sudo().kol_page_token
    return f"{request.httprequest.url_root.rstrip('/')}/shortlist/creator/{token}" if token else ""


def day(date, pattern=None):
    """12 Dec, with the year when that isn't clear."""
    return format_date(request.env, date, date_format=pattern or ("d MMM y" if dates.far(date, fields.Date.context_today(request.env.user)) else "d MMM")) if date else ""


def said(names):
    """beauty, food and travel"""
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def tongue(words):
    """Chinese says so, or a screen reader spells it and a phone draws it with Japanese letters."""
    return "zh-Hans" if any("\u4e00" <= c <= "\u9fff" for c in words) else None


def street(p):
    """The latest posts as bars, oldest first, and the line that a usual one reaches. None when there's nothing to draw.
    Somebody with a handful of posts (`few`) has no usual one, so no line either: each bar says its own number and what it was about."""
    here = [r for r in reversed(p["latest"]) if p["kind"] in ("", r["kind"])]
    of, line = (p["usual"]["of"], p["usual"]["n"]) if p["usual"] else ("views" if any(r["views"] for r in here) else "likes", 0)
    here = [r for r in here if r[of]]
    if not here:
        return None
    n, by = len(here), sorted(range(len(here)), key=lambda i: -here[i][of])
    best = here[by[0]][of]
    top = max(line / LINE, here[by[min(2, n - 1)]][of] / ROOM) if line else best / FEW
    if best <= top * NEARLY:
        top = max(top, best)
    at, second, bars = by[0], by[1] if n > 1 else None, []
    for i, r in enumerate(here):
        near, cut = line and abs(r[of] - line) <= line * CLOSE, r[of] > top
        bars.append({**r, "n": r[of], "cut": cut, "own": not line or cut and i == second, "over": bool(line and r[of] > line and not near), "late": 2 * i >= n,
                     "high": round(line / top if near else SECOND if cut and i == second else min(r[of] / top, 1), 3), "left": line and at > i})
    side = (" is-late" if 2 * at >= n else "") + (" is-late-thin" if at > .3 * n else "")  # which way the words on top of the best one go. On a phone there's room above the words on the left
    return {"bars": bars, "best": bars[at], "side": side, "of": of, "times": int(best // line) if line else 0, "least": min(r[of] for r in here), "few": not line, "what": called(p["platform"], p["kind"], n != 1),
            "young": len([r for r in here if r["young"]]), "style": f"--line:{line / top:.3f};--top:{max(b['high'] for b in bars)};--n:{n};--before:{at / n:.4f};--after:{(n - 1 - at) / n:.4f}"}


def marks(n):
    """A mark for each of n posts, in rows: what an <svg> needs to draw them."""
    wide, high, gap = next(size for most, *size in MARKS if n <= most)
    each, step, down = (560 + gap) // (wide + gap), wide + gap, high + gap
    return {"wide": each * step - gap, "high": -(-n // each) * down - gap, "path": "".join(f"M{i % each * step} {i // each * down}h{wide}v{high}h-{wide}z" for i in range(n))}


def others(count, rows):
    """and 540 TikToks: what they made besides the number that is written large. A second account on the same platform is in the table of platforms only."""
    rows = [r for i, r in enumerate(rows) if (r["platform"], r["what"]) not in [(o["platform"], o["what"]) for o in (count, *rows[:i])]]
    return "and " + ", ".join(f"{r['n']:,}{'+' if r['more'] else ''} {r['platform_name'] + ' ' if r['what'] in ('video', 'videos', 'post', 'posts') else ''}{r['what']}" for r in rows) if rows else ""


def _hero(p, where):
    """The one number that is written large: how many they made. Until somebody counted, what a usual one gets, and without any posts how many follow them."""
    count, usual = p["count"], p["usual"]
    if count:
        return {"of": "count", "n": f"{count['n']:,}{'+' if count['more'] else ''}", "what": count["what"], "small": f"since {day(count['since'], 'MMMM y')}" if count["since"] else "", "also": others({**count, "platform": p["platform"]}, p["also"])}
    if usual:
        return {"of": "usual", "n": compact(usual["n"]), "what": f"{usual['of']} on a usual {usual['what']}", "small": "", "also": ""}
    return {"of": "followers", "n": compact(p["followers"]), "what": f"followers on {said(where)}", "small": "", "also": ""}


def _facts(p):
    """What the bars add up to, three lines at most: [(what is large, the rest)]."""
    count, steady, pace, out = p["count"], p["steady"], p["pace"], []
    if count and count["views"] and count["n"] > 2:
        out.append((compact(count["views"]), f"views on {'' if count['more'] else 'all '}{count['n']:,}{' of them' if count['more'] else ''}"))
    elif count and count["likes"]:
        out.append((compact(count["likes"]), "likes in all"))
    if steady:
        out.append((f"All of the latest {steady['of']}" if steady["n"] == steady["of"] else f"{steady['n']} of the latest {steady['of']}", f"got over {compact(steady['over'])} views"))
    if pace:
        out.append((f"About {pace['n']}", f"new {pace['what']} a {pace['per']}"))
    return out


def _places(p):
    """The table of where they post: a column for each number that at least one of the accounts has."""
    unit = next((a["usual"]["of"] for a in p["accounts"] if a["usual"]), "views")
    rows = [{**a, "cells": {"Followers": (compact(a["followers"]) if a["followers"] else "", ""), "In 30 days": (f"{a['growth']:+.1f}%" if a["growth"] else "", ""),
                            f"Usual {unit}": (compact(a["usual"]["n"]) if a["usual"] else "", a["usual"]["of"] if a["usual"] and a["usual"]["of"] != unit else ""), "Engagement": (f"{a['engagement']:.1f}%" if a["engagement"] else "", "")}} for a in p["accounts"]]
    return {"rows": rows, "heads": [head for head in rows[0]["cells"] if any(r["cells"][head][0] for r in rows)]}


def drawn(p):
    """All that the templates in views/creator_page_templates.xml need for one creator."""
    if not p:
        return {"p": None}
    topics, where = [n if n.isupper() else n.lower() for n in p["niches"][:3]], list(dict.fromkeys(a["platform_name"] for a in p["accounts"] if a["followers"]))
    kind = " ".join(filter(None, [p["size"], said(topics), "creator", p["city"] and f"in {p['city']}"]))
    hero, bars, count, years = _hero(p, where), street(p), p["count"], p["years"] if len(p["years"]) > 1 else []
    most, before = max((y["n"] for y in years), default=0), count["before"] if count and bars and not count["more"] else 0
    return {"p": p, "hero": hero, "street": bars, "facts": _facts(p), "places": _places(p), "kind_line": kind[:1].upper() + kind[1:], "compact": compact, "day": day, "tongue": tongue,
            "years": [{**y, "wide": round(y["n"] / most, 3)} for y in years] if count and count["n"] >= 10 else [], "marks": {**marks(before), "n": before} if not years and 10 <= before <= MARKS[-1][0] else None,
            "more_lines": [line for line in (f"{compact(p['followers'])} followers on {said(where)}" if where and hero["of"] != "followers" else "", p["languages"] and f"Posts in {said(p['languages'])}") if line]}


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

    def _found(self, model, field, token):
        """What a secret link belongs to, or a page that says it leads nowhere."""
        self._slow()
        return len(token) >= 20 and request.env[model].sudo().search([(field, "=", token)], limit=1) or self._lost()

    def _below(self, place, back, key, pick=False):
        """Somebody on a list or a client's page. Whoever isn't on it any more leads back to it. `pick`: they can be ticked there."""
        partner = behind(place._pages(), key)
        return self._show(partner._page(), back={"url": back, "name": place.name, "pick": pick}) if partner else request.redirect(back)

    @staticmethod
    def _show(page, back=None):
        return request.render("ittify_kol.creator_page", {**drawn(page), "back": back, "company": request.env.company.sudo()},
                              headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=120"})
