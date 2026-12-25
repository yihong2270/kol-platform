"""What the help pages and the handbooks say. Both read it from here, so a change is made once.

    guide_brand.py, guide_creator.py (three languages) and guide_team.py have the words
    controllers/help.py draws the pages, design/handbook/book.py the PDFs

A subject has a drawing (static/img/help/art), parts with a picture of the page (design/handbook/shots.py takes them all) and a few short sentences. The
numbered sentences of a part belong to the numbers on its picture. In a sentence: [[a button]], <<the name of something on the page>>, **what matters**
and {/address|words}. Buttons and names are written the way the page has them in English; creators read them in their own language, out of the .po files.
"""
import functools
import json
import re
from pathlib import Path

from markupsafe import Markup, escape

MODULE = Path(__file__).resolve().parents[1]
LANGS = ("en", "ms", "zh")
MARK = re.compile(r"\[\[(.+?)\]\]|<<(.+?)>>|\*\*(.+?)\*\*|\{(/[^|}]*)\|(.+?)\}")


class T(tuple):
    """One sentence in the three languages."""

    def __new__(cls, en, ms, zh):
        return super().__new__(cls, (en, ms, zh))


def scene(pic, *steps, say="", title=""):
    """One picture and what to do on it. `steps` have the numbers of the picture; `say` is a sentence without one."""
    return {"pic": pic, "steps": steps, "say": say, "title": title}


def topic(key, art, title, lead, *scenes, notes=(), go=None, table=(), head=(), strip=()):
    """`go`: (address, words) of the page itself. `table`: rows of two or three cells, or (name, rows) for a table in parts. `strip`: a row of small pictures, (picture, words),
    also from what brands (b-...) and creators (c-...) read."""
    return {"key": key, "art": art, "title": title, "lead": lead, "scenes": scenes, "notes": notes, "go": go, "table": table, "head": head, "strip": strip}


def group(name, *topics):
    return {"name": name, "topics": topics}


@functools.lru_cache(maxsize=None)
def _labels(lang):
    """What a button or a fold is called in Malay and Chinese."""
    if lang == "en":
        return {}
    import polib
    return {e.msgid: e.msgstr for e in polib.pofile(str(MODULE / "i18n" / {"ms": "ms.po", "zh": "zh_CN.po"}[lang])) if e.msgstr}


@functools.lru_cache(maxsize=None)
def whose(pic):
    """Who a picture is for, by how its name begins."""
    return {"b": "brand", "c": "creator", "t": "team"}[pic[0]]


def sizes():
    """How large each picture is on the page it was taken from: {name: [wide, high]}."""
    try:
        return json.loads((MODULE / "static/img/help/sizes.json").read_text())
    except (OSError, ValueError):
        return {}


def plain(text):
    """A sentence without its marks, for a title or a search."""
    return MARK.sub(lambda m: m[1] or m[2] or m[3] or m[5], text)


def say(text, lang="en", site=""):
    """A sentence as it is shown. `site` goes in front of addresses, for paper."""
    out, at, names = Markup(""), 0, _labels(lang)
    for m in MARK.finditer(text):
        out += escape(text[at:m.start()])
        if m[1]:
            out += Markup('<b class="hp-key">%s</b>') % names.get(m[1], m[1])
        elif m[4]:
            out += Markup('<a href="%s">%s</a>') % (site + m[4], m[5])
        else:
            out += Markup("<b>%s</b>") % (names.get(m[2], m[2]) if m[2] else m[3])
        at = m.end()
    return out + escape(text[at:])


ABOUT = {  # what each is for: on the cover of a handbook, and when somebody shares a link to the help
    "brand": "From a product and a budget to a report, with a picture of every page.",
    "creator": T("From your first offer to your pay day, with a picture of every page.", "Daripada tawaran pertama hingga hari bayaran, dengan gambar setiap halaman.", "从第一个邀约到付款日，每一页都有图片说明。"),
}


def _groups(side):
    from . import guide_brand, guide_creator, guide_team
    return {"brand": guide_brand.GUIDE, "creator": guide_creator.GUIDE, "team": guide_team.GUIDE}[side]


@functools.lru_cache(maxsize=None)
def side(which, lang="en", site=""):
    """Everything for one kind of reader, in one language: [{name, topics: [{key, art, title, lead, scenes, notes, go, table, group}]}]."""
    at = LANGS.index(lang)
    one = lambda text: text[at] if isinstance(text, T) else text
    draw = lambda text: say(one(text), lang, site) if text else ""

    def rows(table):
        return [{"name": one(r[0]), "rows": rows(r[1])} if len(r) == 2 and isinstance(r[1], (list, tuple)) and not isinstance(r[1], T) else [draw(c) for c in r] for r in table]
    return [{"name": one(g["name"]), "topics": [{
        "key": t["key"], "art": t["art"], "title": one(t["title"]), "lead": draw(t["lead"]), "group": one(g["name"]),
        "scenes": [{"pic": s["pic"], "title": one(s["title"]), "say": draw(s["say"]), "steps": [draw(x) for x in s["steps"]]} for s in t["scenes"]],
        "notes": [draw(n) for n in t["notes"]], "go": (t["go"][0], one(t["go"][1])) if t["go"] else None, "table": rows(t["table"]), "head": [one(h) for h in t["head"]], "strip": [{"pic": p, "say": draw(w)} for p, w in t["strip"]],
        "words": " ".join(plain(one(x)) for x in (t["title"], t["lead"], *(w for s in t["scenes"] for w in (s["title"], s["say"], *s["steps"]) if w), *(w for _p, w in t["strip"]), *t["notes"])).lower(),
    } for t in g["topics"]]} for g in _groups(which)]


def about(which, lang="en"):
    text = ABOUT.get(which, "")
    return text[LANGS.index(lang)] if isinstance(text, T) else text


def find(which, key, lang="en"):
    """(the subject, the one before it, the one after it), or nothing."""
    flat = [t for g in side(which, lang) for t in g["topics"]]
    at = next((i for i, t in enumerate(flat) if t["key"] == key), None)
    return (flat[at], flat[at - 1] if at else None, flat[at + 1] if at + 1 < len(flat) else None) if at is not None else None


@functools.lru_cache(maxsize=None)
def flow():
    """Who does what in a campaign, as a drawing: the page and the handbook both have it."""
    W, H, STEP, TOP = 152, 48, 74, 36
    cx = {"brand": 76, "insta": 252, "creator": 428, "team": 604}
    fill = {"brand": "#C8F250", "insta": "#E6E2DB", "creator": "#FF6A4D", "team": "#1A1918"}
    y = lambda n: TOP + (n - 1) * STEP
    out = [f'<svg viewBox="0 0 680 {TOP + 9 * STEP + H + 2}" class="hp-flow" role="img" aria-label="Who does what in a campaign, from the brief to the last payment. The team steps in twice.">'
           '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M0 .8 9.4 5 0 9.2z" fill="#1A1918"/></marker></defs>']
    for lane, words in (("brand", "Brand"), ("insta", "InstaKOL, by itself"), ("creator", "Creator"), ("team", "Team")):
        out.append(f'<text x="{cx[lane]}" y="14" text-anchor="middle" font-size="14.5" font-weight="600">{words}</text>')
    b, i, c, t = cx["brand"], cx["insta"], cx["creator"], cx["team"]
    half, mid = W / 2, H / 2
    paths = [
        f"M{b + half} {y(1) + mid}H{i}V{y(2) - 1}", f"M{i - half} {y(2) + mid}H{b}V{y(3) - 1}", f"M{b + half} {y(3) + mid}H{i}V{y(4) - 1}", f"M{i + half} {y(4) + mid}H{c}V{y(5) - 1}",
        f"M{c - half} {y(5) + mid}H{i}V{y(4) + H + 1}",
        f"M{c} {y(5) + H}V{y(6) - 1}", f"M{c} {y(5) + H + 12}H{b}V{y(6) - 1}", f"M{b + half} {y(6) + mid}H{c - half - 1}", f"M{c} {y(6) + H}V{y(7) - 1}", f"M{c} {y(7) + H}V{y(8) - 1}",
        f"M{c - half} {y(8) + mid}H{i}V{y(9) - 1}", f"M{i + half} {y(9) + mid}H{t - half - 1}", f"M{i - half} {y(9) + mid}H{b}V{y(10) - 1}", f"M{t} {y(9) + H}V{y(10) - 1}"]
    out.append('<g fill="none" stroke="#1A1918" stroke-width="1.3">' + "".join(f'<path d="{p}" marker-end="url(#a)"/>' for p in paths) + "</g>")
    for lane, n, words, small in (("brand", 1, "Types a brief", "Product, days, budget"), ("insta", 2, "Makes a plan", "Creators and a price"), ("brand", 3, "Pays once", "Or changes it first"),
                                  ("insta", 4, "Sends the offers", "One for all stages"), ("creator", 5, "Says yes or no", "Within 48 hours"), ("brand", 6, "Sends the product", "If there is one"),
                                  ("creator", 6, "Shows a draft", "If the brand asked"), ("creator", 7, "Posts", "And adds the link"), ("creator", 8, "Sends the insights", "Within 3 days"),
                                  ("insta", 9, "Checks them", "With the public numbers"), ("team", 9, "Looks at odd ones", "On the Review page"), ("brand", 10, "Reads the report", "Live from the first post"),
                                  ("team", 10, "Pays the creators", "On the 14th or the 28th")):
        ink, soft = ("#fff", "#CFCBC3") if lane == "team" else ("#1A1918", "#1A1918")
        out.append(f'<rect x="{cx[lane] - half}" y="{y(n)}" width="{W}" height="{H}" rx="7" fill="{fill[lane]}"/><text x="{cx[lane]}" y="{y(n) + 20.5}" text-anchor="middle" font-size="15" font-weight="600" fill="{ink}">{words}</text>'
                   f'<text x="{cx[lane]}" y="{y(n) + 37}" text-anchor="middle" font-size="12.2" fill="{soft}">{small}</text>')
    out.append(f'<text x="{i + 8}" y="{y(5) + mid - 6}" font-size="12.2">No: next one</text>')
    out.append(f'<text x="{i + 8}" y="{y(5) + H + 27}" font-size="12.2">Yes</text>')
    return Markup("".join(out) + "</svg>")
