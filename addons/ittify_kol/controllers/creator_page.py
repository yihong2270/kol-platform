"""A creator's own page behind a secret link, to send to a brand: what kind of creator, how many Reels, how those do, and what they look like. The team has the same on top of /app/k/<id>.

    /shortlist/creator/<token>      one creator's own link
    /shortlist/list/<token>/<key>   the same page, for somebody who has the link to a list they're on
    /shortlist/<token>/<key>        and for the client of a campaign the team runs, who picks from its page
    /shortlist/picture/<key>        a picture on any of them

What it says is `_page()` in models/creator_page.py. It shows who it is, three numbers and one grid (`work()`): the best of what they made, wherever they posted it. Whatever a few people still want to know is behind one line (`places()`, `facts()`).
Nobody has to choose anything before they have seen the work, and nothing stands there twice.
"""
import re

from odoo import fields, http
from odoo.http import request
from odoo.tools import format_date

from ..models.creator_page import behind, called
from ..services import dates
from .report import KolClientReport

WORK = 8  # pictures hang in the grid: two rows of four on a laptop
PHONE = 6  # and three rows of two on a phone
WORDS = 4  # and one row while nobody has their pictures yet: eight cards with words are a page to read
TOPICS = 5  # as many as somebody ticks when they join
# What stands next to the number of a post of the account that the page is about. Any other account's posts go by the name of its platform.
KINDS = {("instagram", "reel"): "Reel", ("instagram", "photo"): "Photo", ("instagram", "video"): "Video", ("youtube", "reel"): "Short", ("youtube", "video"): "Video"}
# Where all of a kind are on the platform itself: Reels, Shorts and videos have a page of their own there
PLACES = {"instagram": (r"https?://(?:www\.)?instagram\.com/[\w.]+", {"reel": "reels/"}), "youtube": (r"https?://(?:www\.|m\.)?youtube\.com/(?:@[^/]+|(?:channel|c|user)/[^/]+)", {"reel": "shorts", "video": "videos"})}


def page_url(partner):
    token = partner.sudo().kol_page_token
    return f"{request.httprequest.url_root.rstrip('/')}/shortlist/creator/{token}" if token else ""


def day(date, pattern=None):
    """12 Dec, with the year when that isn't clear."""
    return format_date(request.env, date, date_format=pattern or ("d MMM y" if dates.far(date, fields.Date.context_today(request.env.user)) else "d MMM")) if date else ""


def said(names):
    """beauty, food and travel. A name with an "and" of its own needs one more comma: food, home and living, and travel."""
    return ("," * any(" and " in n for n in names) + " and ").join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def upper(words):
    """Photo posts, for the start of a line. Names keep their own capitals: TikToks."""
    return words[:1].upper() + words[1:]


def tongue(words):
    """Chinese says so, or a screen reader spells it and a phone draws it with Japanese letters."""
    return "zh-Hans" if any("\u4e00" <= c <= "\u9fff" for c in words) else None


def short(n):
    """31,940 as 31K and 3,190 as 3.1K: nobody compares more digits than that. Never up, as on the platforms themselves: a page doesn't say more than the post it opens."""
    n = int(n)
    for size, letter in ((1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return (str(n // size) if n >= 10 * size else f"{n * 10 // size / 10:.1f}".removesuffix(".0")) + letter
    return str(n)


def many(row):
    """312, 1,240 or 12K, and a plus where there are more than we could turn the pages of."""
    return (f"{row['n']:,}" if row["n"] < 10_000 else short(row["n"])) + ("+" if row.get("more") else "")


def initials(name):
    """What stands where a photo would be. Never a drawing of somebody: that would be taken for them."""
    return "".join(word[0] for word in name.split() if word[0].isalnum())[:2].upper()


def _where(account, kind):
    profile, tabs = PLACES.get(account["platform"], ("", {}))
    plain = account["url"].split("?")[0].split("#")[0].rstrip("/")
    return f"{plain}/{tabs[kind]}" if kind in tabs and re.fullmatch(profile, plain) else account["url"]


# ------------------------------------------------------------ the grid

def tile(r, account):
    """One post: its picture opens it, and below stands how often it was watched, or liked where nobody outside sees that. `wide`: a phone leaves it out."""
    of = "views" if r["views"] else "likes"
    return {"url": r["url"].startswith("http") and r["url"], "pic": r["pic"], "words": r["words"], "n": r[of], "of": of if r[of] != 1 else of[:-1], "at": (account["platform"], account["at"]), "wide": False,
            "what": account["main"] and KINDS.get((account["platform"], r["kind"])) or account["platform_name"], "lies": account["platform"] == "youtube" and r["kind"] != "reel"}


def _hang(rows, most):
    """Out of these rows: half of the places are for what somebody mainly makes, the others take turns for the rest. What was posted on two platforms hangs once.
    Then they hang the way everybody expects of the top ones: what was watched most comes first, and what only shows its likes after that."""
    hung, seen = [[] for _row in rows], {}

    def count():
        return sum(map(len, hung))

    def take(i, n):
        for t in rows[i]:
            if n > 0 and t not in hung[i] and not (t["words"] and seen.setdefault(t["words"], t["at"]) != t["at"]):
                hung[i].append(t)
                n -= 1
    take(0, most // 2 if rows[1:] else most)
    before = most
    while before != count() < most:
        before = count()
        for i in range(1, len(rows)):
            take(i, min(1, most - count()))
    take(0, most - count())
    if count() > 3 and count() % 2:  # two stand next to each other on a phone
        max(hung, key=len).pop()
    for t in max(reversed(hung), key=len)[-2:] if count() > PHONE else ():
        t["wide"] = True
    return sorted((t for row in hung for t in row), key=lambda t: (t["of"].startswith("view"), t["n"]), reverse=True)


def work(p, most=WORK):
    """What hangs there: the best of what they made, wherever they posted it. One grid, or two where they make long videos too: those lie down.
    Only what leads to the post itself and has a number to show. As soon as there's a row of pictures, nothing without one hangs between them."""
    def those(ok):
        return [row for row in ([t for t in (tile(r, a) for r in s["best"]) if t["url"] and t["n"] and ok(t)] for a in p["accounts"] for s in a["shelves"]) if row]
    rows, pictured = those(bool), those(lambda t: t["pic"])
    if sum(map(len, pictured)) >= WORDS:
        rows = pictured
    elif not pictured:
        return [_hang(rows, min(most, WORDS))] if rows else []
    alike, other = ([row for row in rows if (row[0]["lies"] == rows[0][0]["lies"]) == same] for same in (True, False))
    if not other:
        return [_hang(alike, most)]
    both = [_hang(alike, most // 2), _hang(other, most // 2)]
    return [grid for grid in (grid[:len(grid) // 2 * 2] for grid in both) if grid] or both  # two next to each other, in each of them


# ------------------------------------------------------------ what stands next to it

def follow(account, where=""):
    return f"{where}{'subscribers' if account['platform'] == 'youtube' else 'followers'}"


def numbers(p):
    """Three at most, all of the account the page is about: 312 Reels, 31K views per Reel, 68K followers. Where the first one is missing nothing says where these followers are, so they do: 38K Instagram followers."""
    a = p["accounts"][0]
    made, usual = a["shelves"][0]["made"], a["shelves"][0]["usual"]
    return [row for row in (made and (many(made), made["what"]), usual and (short(usual["n"]), f"{usual['of']} per {usual['what'].split()[-1]}"),
                            a["followers"] and (short(a["followers"]), follow(a, "" if made else a["platform_name"] + " "))) if row]


def see(p, hangs):
    """The way to the rest of it, on the platform itself: {words, url}. None where nobody knows their profile. A number of every post leads to the profile, not to a page that only has the Reels."""
    a = p["accounts"][0]
    shelf, name = a["shelves"][0], a["platform_name"]
    made = shelf["made"]
    if not a["url"]:
        return None
    if not hangs or made and not made["more"] and made["n"] <= sum(map(len, hangs)):
        return {"words": f"See {p['first']} on {name}" if hangs else f"See {p['first']}'s posts on {name}", "url": a["url"]}
    everything = made and not made["more"]
    return {"words": f"See all {made['what']} on {name}" if everything and a["platform"] not in ("tiktok", "xhs") else f"See {'all' if everything else 'more'} on {name}", "url": a["url"] if made and made["every"] else _where(a, shelf["kind"])}


def engaged(account):
    """5.3% engagement. Hardly any isn't worth a number: 0.0% looks like a mistake."""
    return f"{account['engagement']:.1f}% engagement" if account["engagement"] >= .05 else ""


def behind_it(p):
    """The answer that most people open the fold for, in the small line below its name: 2 platforms, 5.3% engagement."""
    return ", ".join(filter(None, [len(p["accounts"]) > 1 and f"{len(p['accounts'])} platforms", engaged(p["accounts"][0])]))


def places(p):
    """Every account in two or three plain lines: [{name, at, url, theirs, lines}]. 312 Reels, usually 31K views. Photo posts, usually 2.5K likes. 68K followers, 5.3% engagement.
    A kind of work that nobody counted has its name and no number. `theirs`: we can't read this one, though we read others."""
    found = []
    for a in p["accounts"]:
        lines = []
        for s in a["shelves"]:
            if s["made"] or s["usual"]:
                made = f"{many(s['made'])} {s['made']['what']}" if s["made"] else upper(called(a["platform"], s["kind"]))
                lines.append(made + (f", usually {short(s['usual']['n'])} {s['usual']['of']}" if s["usual"] else ""))
        lines.append(", ".join(filter(None, [a["followers"] and f"{short(a['followers'])} {follow(a)}", engaged(a)])))
        found.append({"name": a["platform_name"], "at": a["at"], "url": a["url"], "theirs": bool(p["read_on"] and not a["read"]), "lines": [line for line in lines if line]})
    return found


def facts(p, day):
    """What else a few people want to know, a line each."""
    work, steady, pace, ever = p["work"], p["steady"], p["pace"], p["ever"]
    lines = (pace and f"About {pace['n']} {pace['what']} a {pace['per']}",
             steady and f"{'All' if steady['n'] == steady['of'] else steady['n']} of the last {steady['of']} got over {short(steady['over'])} views",
             ever and f"{short(ever['views'])} views on {ever['what']} since {day(ever['since'], 'MMMM y')}",
             work and f"{work['campaigns']} campaign{'s' * (work['campaigns'] != 1)} with InstaKOL" + (f", {short(work['views'])} views" if work["views"] else ""), p["checked"] and "ID checked by InstaKOL")
    return [line for line in lines if line]


def means(p, day):
    """What the word for their size means, and whose numbers these are."""
    return " ".join(filter(None, [p["means"] and f"{p['size']} means {p['means']}.", f"Public numbers, read on {day(p['read_on'], 'd MMMM y')}." if p["read_on"] else "The creator gave us these numbers."]))


def drawn(p, day=day):
    """All that the templates in views/creator_page_templates.xml need for one creator. `day`: how a date is written, in the language of whoever looks."""
    if not p:
        return {"p": None}
    hangs = work(p)
    topics, spoken = said([n if n.isupper() else n.lower() for n in p["niches"][:TOPICS]]), p["languages"] and f"posts in {said(p['languages'])}"
    kind = " ".join(filter(None, [p["size"], "creator", topics and f"for {topics}"]))
    return {"p": p, "kind_line": upper(kind), "from_line": upper(", ".join(filter(None, [p["city"], spoken]))), "initials": initials(p["name"]), "numbers": numbers(p), "see": see(p, hangs), "hangs": hangs,
            "top": sum(s["know"] for a in p["accounts"] for s in a["shelves"]) > sum(map(len, hangs)), "mixed": len({t["what"] for grid in hangs for t in grid}) > 1,
            "behind_it": behind_it(p), "places": places(p), "facts": facts(p, day), "means": means(p, day), "short": short, "tongue": tongue}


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
        """Somebody on a list or a client's page. Whoever isn't on it any more leads back to it. `pick`: there people can be ticked. The button for it goes back to where they stand on it, and has them ticked there (client_shortlist() in report.py)."""
        partner = behind(place._pages(), key)
        pick = bool(partner and pick) and any(b.partner_id == partner and b.state in ("shortlisted", "proposed") and b.client_said != "yes" for b in place.booking_ids)
        return self._show(partner._page(), back={"url": back, "name": place.name, "pick": pick and f"{back}?tick={key}#{key}"}) if partner else request.redirect(back)

    @staticmethod
    def _show(page, back=None):
        return request.render("ittify_kol.creator_page", {**drawn(page), "back": back, "company": request.env.company.sudo()},
                              headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=120"})
