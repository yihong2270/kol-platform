"""The handbooks as PDFs: for brands, for creators in three languages, and the whole one for the team.

    python3 design/handbook/book.py [brand creator-en creator-ms creator-zh team] [--site https://...]

The words are the ones of the help pages (addons/ittify_kol/services/guide*.py) and the pictures are the masters of shots.py, so take those first. The files go to
addons/ittify_kol/handbook, where the help pages offer them. `--site` is what the addresses in the text lead to: make the books again once the site has its own name.
"""
import argparse
import datetime
import html
import importlib
import json
import sys
import types
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1] / "addons/ittify_kol"
MASTERS, WORK, ART = HERE / "out/shots", HERE / "out/book", MODULE / "static/img/help/art"
SITE = "https://odoo-production-39d28667.up.railway.app"
package = types.ModuleType("kolguide")  # the guide without the rest of the module, which needs Odoo
package.__path__ = [str(MODULE / "services")]
sys.modules["kolguide"] = package
guide = importlib.import_module("kolguide.guide")

SAY = {
    "en": {"inside": "Inside", "know": "Good to know", "open": "Open InstaKOL", "in": "Sign in", "same": "The same help, on the site", "day": "{d} {m} {y}"},
    "ms": {"inside": "Kandungan", "know": "Perlu tahu", "open": "Buka InstaKOL", "in": "Log masuk", "same": "Bantuan yang sama, di laman web", "day": "{d}.{n}.{y}"},
    "zh": {"inside": "目录", "know": "请留意", "open": "打开 InstaKOL", "in": "登录", "same": "网站上的帮助页面", "day": "{y}年{n}月{d}日"},
}
COVERS = {  # colour, first page, what it's about, the drawings that stand out on that colour
    "brand": ("lime", {"en": ("Handbook<br>for brands", guide.about("brand"))},
              ("live", "plan", "calendar", "report", "talk", "scripts", "drafts", "refund", "own", "yes", "ads", "people")),
    "creator": ("coral", {"en": ("Handbook<br>for creators", guide.about("creator")), "ms": ("Panduan<br>pencipta", guide.about("creator", "ms")),
                          "zh": ("创作者<br>手册", guide.about("creator", "zh"))},
                ("profile", "prove", "secret", "money", "code", "publish", "steps", "draft", "deals", "sales", "bank", "product")),
    "team": ("ink", {"en": ("For the<br>team", "How a campaign runs, what to press each day, and what to do when something goes wrong.")},
             ("day", "late", "review", "people", "money", "flow", "practice", "tools", "find", "load", "weigh", "ledger")),
}
FILES = {"brand": "InstaKOL for brands.pdf", "creator-en": "InstaKOL for creators.pdf", "creator-ms": "InstaKOL for creators ms.pdf", "creator-zh": "InstaKOL for creators zh.pdf", "team": "InstaKOL handbook.pdf"}
TITLES = {"brand": "InstaKOL, handbook for brands", "creator-en": "InstaKOL, handbook for creators", "creator-ms": "InstaKOL, panduan pencipta", "creator-zh": "InstaKOL 创作者手册", "team": "InstaKOL, the whole handbook"}
WHOLE = ("b-front", "b-signup", "b-login", "b-safe", "t-login")  # a door or a front page: there is less to read on it
NINE = (HERE / "nine.svg.txt").read_text()


def picture(key):
    """A master, as small as paper allows."""
    out = WORK / "img" / f"{key}.jpg"
    master = MASTERS / f"{key}.png"
    if not out.exists() or out.stat().st_mtime < master.stat().st_mtime:
        im = Image.open(master).convert("RGB")
        wide = 720 if key.startswith("c-") else 1500
        if im.width > wide:
            im = im.resize((wide, round(im.height * wide / im.width)), Image.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        im.save(out, quality=80, subsampling=0, optimize=True)
    return f"img/{key}.jpg"


def art(name):
    return (ART / f"{name}.svg").as_uri()


def numbered(steps):
    return '<ol class="steps">' + "".join(f'<li><b class="num">{i}</b><span>{s}</span></li>' for i, s in enumerate(steps, 1)) + "</ol>"


def part(s):
    """One picture of a page and what to do on it. The type in all pictures is equally large; a narrow one stands beside its words."""
    wide, high = guide.sizes()[s["pic"]]
    mm = min(170, wide * (.125 if s["pic"] in WHOLE else .1771), 178 * wide / high)
    words = (f"<h2>{html.escape(s['title'])}</h2>" if s["title"] else "") + (f'<p class="say">{s["say"]}</p>' if s["say"] else "") + (numbered(s["steps"]) if s["steps"] else "")
    return f'<section class="blk part{" is-side" if mm < 96 else ""}" style="--w:{mm:.1f}"><div>{words}</div><figure class="shot"><img src="{picture(s["pic"])}" alt=""></figure></section>'


def strip(t, lang="en", phones=False):
    """A row of small pictures: one campaign from page to page."""
    still = lambda pic: f'<span class="still{" is-phone" if pic.startswith("c-") else ""}"><img src="{picture(pic + ("." + lang if pic.startswith("c-") else ""))}" alt=""></span>'
    return f'<section class="blk strip is-{len(t["strip"])}{" is-phones" if phones else ""}">' + "".join(f'<figure>{still(s["pic"])}<figcaption><b class="num">{i}</b><span>{s["say"]}</span></figcaption></figure>' for i, s in enumerate(t["strip"], 1)) + "</section>"


def notes(t, lang, two=True):
    if not t["notes"]:
        return ""
    return f'<section class="blk notes{" is-two" if two and len(t["notes"]) > 1 else ""}"><h2>{SAY[lang]["know"]}</h2><ul>' + "".join(f"<li>{n}</li>" for n in t["notes"]) + "</ul></section>"


def phones(t, lang):
    """The scenes of a creators' subject in one row, with the notes next to them when there's room."""
    n = len(t["scenes"])
    phone = lambda s: f'<div class="phone"><img src="{picture(s["pic"] + "." + lang)}" alt=""></div>'
    if n == 1:
        s = t["scenes"][0]
        return f'<div class="blk alone">{phone(s)}<div><p class="say">{s["say"]}</p>{notes(t, lang, two=False)}</div></div>'
    if n == 4:  # two by two, each with its words at its side
        return '<div class="blk four">' + "".join(f'<figure>{phone(s)}<figcaption><b class="num">{i}</b><span>{s["say"]}</span></figcaption></figure>' for i, s in enumerate(t["scenes"], 1)) + "</div>" + notes(t, lang)
    row = "".join(f'<figure><figcaption><b class="num">{i}</b><span>{s["say"]}</span></figcaption>{phone(s)}</figure>' for i, s in enumerate(t["scenes"], 1))
    return f'<div class="blk row is-{n}">{row}</div>' + notes(t, lang)


def table(t):
    line = lambda r: "<tr>" + "".join(f'<th scope="row">{c}</th>' if i == 0 else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>"
    head = "<thead><tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in t["head"]) + "</tr></thead>" if t["head"] else ""
    kind = " is-wide" if len(t["head"]) == 3 else " is-5" if len(t["head"]) == 5 else ""
    if not isinstance(t["table"][0], dict):
        return f'<section class="blk tbl{kind}"><table>{head}<tbody>{"".join(map(line, t["table"]))}</tbody></table></section>'
    return "".join(f'<section class="blk tbl is-part{kind}"><table>{head if not i else ""}<tbody class="sub"><tr><th colspan="{max(2, len(t["head"]))}">{html.escape(r["name"])}</th></tr></tbody><tbody>{"".join(map(line, r["rows"]))}</tbody></table></section>' for i, r in enumerate(t["table"]))


def subject(t, side, lang, at):
    top = f'<header class="blk hd"><div><h1>{html.escape(t["title"])}</h1><p class="lead">{t["lead"]}</p></div><img src="{art(t["art"])}" alt=""></header>'
    flow = f'<div class="blk flow">{guide.flow()}</div>' if side == "team" and t["key"] == "flow" else ""
    if side == "creator":
        rest = (strip(t, lang, phones=True) if t["strip"] else "") + (phones(t, lang) if t["scenes"] else "") + (table(t) if t["table"] else "") + ("" if t["scenes"] else notes(t, lang))
    else:
        rest = flow + "".join(map(part, t["scenes"])) + (strip(t) if t["strip"] else "") + (table(t) if t["table"] else "") + notes(t, lang)
    return f'<article class="topic" id="{at}-{t["key"]}" data-name="{html.escape(t["title"])}" data-foot="{html.escape(t["group"])}">{top}{rest}</article>'


def cover(side, lang, first=True, title="", about=""):
    color, words, wall = COVERS[side]
    known = {t["key"]: t["art"] for g in guide.side(side) for t in g["topics"]}
    name, says = words.get(lang) or words["en"]
    today = datetime.date.today()
    day = SAY[lang]["day"].format(d=today.day, n=today.month, y=today.year, m=today.strftime("%B"))
    return (f'<section class="pg cover is-{color}" data-name="{html.escape((title or name).replace("<br>", " "))}"><img class="logo" src="{(MODULE / "static/img" / ("logo_light.svg" if color == "ink" else "logo.svg")).as_uri()}" alt="InstaKOL">'
            + (f'<p class="when">{day}</p>' if first else "") + f'<h1>{title or name}</h1><p class="about">{about or says}</p>{NINE if color != "ink" else ""}<div class="wall" aria-hidden="true">' + "".join(f'<i style="background-image:url({art(known.get(k, k))})"></i>' for k in wall) + "</div></section>")


def inside(side, lang, at, site):
    """What is in this part: the drawings again, small, with their pages."""
    groups = "".join(f'<div class="set"><h2>{html.escape(g["name"])}</h2><div class="cards">' + "".join(f'<a class="card" href="#{at}-{t["key"]}"><img src="{art(t["art"])}" alt=""><span><b>{html.escape(t["title"])}</b><i data-to="{at}-{t["key"]}"></i></span></a>' for t in g["topics"]) + "</div></div>" for g in guide.side(side, lang, site))
    door = {"brand": ("/brand", "/brand/login", "/brand/help"), "creator": ("/creator", "/creator/login", "/creator/help"), "team": ("/app", "/team/login", "/app/help")}[side]
    lines = "".join(f'<p><b>{SAY[lang][k]}</b><br><a href="{site}{path}">{site.split("//")[-1] + path if k == "open" else path}</a></p>' for k, path in zip(("open", "in", "same"), door))
    return f'<section class="pg toc" data-foot="{SAY[lang]["inside"]}"><h1>{SAY[lang]["inside"]}</h1>{groups}<div class="where">{lines}</div><div class="ft"><span>{SAY[lang]["inside"]}</span><b></b></div></section>'


# Puts the subjects on pages. One may start below the one before it, and pictures may shrink a little. Of all the ways to do that for the whole book, the one with
# the least empty paper is taken: a gap costs its square, a picture that shrinks by a tenth as much as a fifth of a page left empty, and notes stay with what they're about.
LAY = """()=>{const MM=96/25.4,TALL=253*MM,LINE=8*MM,SIZES=[1,.97,.94,.91,.88,.85,.82,.79],store=document.getElementById('store'),names=[];let here,sheet,room;
const add=foot=>{const p=document.createElement('section');p.className='pg';p.innerHTML='<div class="in"></div><div class="ft"><span></span><b></b></div>';p.querySelector('span').textContent=foot;here.append(p);sheet=p.firstChild;room=TALL};
const lost=gap=>1.8*(gap/TALL)**2,flow=(h,left,last)=>{let cost=0;h.forEach((x,i)=>{const want=i===0&&h[1]?Math.min(x+h[1],TALL):x;if(want>left+1){cost+=lost(left)+.12+(last&&i===h.length-1?.3:0);left=TALL}left-=x});return {cost,left}};
for(const holder of [...document.querySelectorAll('.book')]){here=holder;sheet=null;room=0;
 const todo=[...store.querySelectorAll('.topic[data-book="'+holder.id+'"]')].map(t=>{const blocks=[...t.children];return {t,blocks,last:blocks[blocks.length-1].matches('.notes'),high:SIZES.map(k=>{t.style.setProperty('--k',k);return blocks.map(b=>b.getBoundingClientRect().height)})}});
 let ways=[{room:0,cost:0,picks:[]}];
 for(const {high,last} of todo){const next=[],seen=new Set();
  for(const w of ways)high.forEach((h,n)=>{const small=.6*(1-SIZES[n]);
   if(w.picks.length&&h[0]+(h[1]||0)+LINE<=w.room){const f=flow(h,w.room-LINE,last);next.push({room:f.left,cost:w.cost+f.cost+small,picks:[...w.picks,[n,true]]})}
   const f=flow(h,TALL,last);next.push({room:f.left,cost:w.cost+f.cost+small+.12+(w.picks.length?lost(w.room):0),picks:[...w.picks,[n,false]]})});
  ways=next.sort((a,b)=>a.cost-b.cost).filter(w=>{const at=Math.round(w.room/9);if(seen.has(at))return false;seen.add(at);return true}).slice(0,90)}
 todo.forEach(({t,blocks,high},i)=>{const [n,follow]=ways[0].picks[i],h=high[n];
  if(follow){const line=document.createElement('div');line.style.cssText='height:0;border-top:.35mm solid #1A1918;margin-bottom:'+(LINE/MM-.4)+'mm';sheet.append(line);room-=LINE}else add(t.dataset.foot);
  const anchor=t.id;t.removeAttribute('id');blocks[0].id=anchor;
  blocks.forEach((b,x)=>{const want=x===0&&h[1]?Math.min(h[0]+h[1],TALL):h[x];if(want>room+1&&room<TALL)add(t.dataset.foot);b.style.setProperty('--k',SIZES[n]);sheet.append(b);room-=h[x]})});
}
store.remove();const pages=[...document.querySelectorAll('.pg')],at={};pages.forEach((p,i)=>{const n=p.querySelector('.ft b');if(n)n.textContent=i+1;if(p.dataset.name)names.push([0,p.dataset.name,i]);p.querySelectorAll('.blk.hd').forEach(h=>{at[h.id]=i+1;names.push([1,h.querySelector('h1').textContent,i])})});
document.querySelectorAll('[data-to]').forEach(e=>{e.textContent=at[e.dataset.to]||'?'});
const end=p=>{const P=p.getBoundingClientRect();let b=0;p.querySelectorAll('.blk,.cards').forEach(e=>{b=Math.max(b,e.getBoundingClientRect().bottom-P.top)});return Math.round(b/MM)};
return {names,pages:pages.length,low:pages.map((p,i)=>[i+1,end(p)]).filter(x=>x[1]>277),empty:pages.map((p,i)=>[i+1,end(p),p]).filter(x=>!x[2].matches('.cover,.toc')&&x[1]<150).map(x=>x[0])}}"""


def make(browser, which, site):
    side, _dash, lang = which.partition("-")
    lang = lang or "en"
    chapters = [("team", "en"), ("brand", "en"), ("creator", "en")] if side == "team" else [(side, lang)]
    store, body = [], []
    if side == "team":
        body.append(cover("team", "en", title="The whole<br>handbook", about="For the team first, then everything that brands and creators read."))
        doors = "".join(f'<div class="is-{c}"><h2>{n}</h2><p>{x}</p><p><a href="{site}{a}">{a}</a><br><a href="{site}{b}">{b}</a></p></div>' for c, n, x, a, b in (
            ("lime", "Brands", "Buy campaigns, and run them with their own creators.", "/brand", "/brand/login"), ("coral", "Creators", "English, Malay and Chinese.", "/creator", "/creator/login"), ("ink", "The team", "With a code from the phone.", "/app", "/team/login")))
        store_door = f'<div class="door">{doors}</div>'
    for n, (part_side, part_lang) in enumerate(chapters):
        at = f"p{n}"
        if side == "team" and n:
            body.append(cover(part_side, "en", first=False, title={"brand": "For<br>brands", "creator": "For<br>creators"}[part_side]))
        elif side != "team":
            body.append(cover(part_side, part_lang))
        toc = inside(part_side, part_lang, at, site)
        if side == "team" and not n:
            toc = toc.replace('<div class="where">', '<div class="where" style="display:block">' + store_door + "<!--").replace('</div><div class="ft">', '--></div><div class="ft">')
        body.append(f'{toc}<div class="book" id="{at}"></div>')
        store += [subject(t, part_side, part_lang, at).replace('class="topic"', f'class="topic" data-book="{at}"', 1) for g in guide.side(part_side, part_lang, site) for t in g["topics"]]
    page = f'<!doctype html><html lang="{ {"en": "en-GB", "ms": "ms", "zh": "zh"}[lang] }"><head><meta charset="utf-8"><title>{TITLES[which]}</title><link rel="stylesheet" href="../../book.css"></head><body>{"".join(body)}<div id="store">{"".join(store)}</div></body></html>'
    WORK.mkdir(parents=True, exist_ok=True)
    source, out = WORK / f"{which}.html", MODULE / "handbook" / FILES[which]
    source.write_text(page)
    tab = browser.new_page(viewport={"width": 794, "height": 1123})
    tab.goto(source.as_uri())
    tab.evaluate("Promise.all([document.fonts.ready,...[...document.images].map(i=>i.complete?0:new Promise(r=>{i.onload=i.onerror=r}))])")
    tab.emulate_media(media="print")
    made = tab.evaluate(LAY)
    tab.pdf(path=str(out), prefer_css_page_size=True, print_background=True, tagged=True)
    tab.close()
    writer = PdfWriter(clone_from=PdfReader(str(out)))
    writer.add_metadata({"/Title": TITLES[which], "/Author": "InstaKOL", "/Creator": "InstaKOL", "/Producer": "InstaKOL"})
    above = None
    for depth, name, number in made["names"]:
        if depth == 0:
            above = writer.add_outline_item(name, number) if side == "team" else None
        else:
            writer.add_outline_item(name, number, parent=above)
    writer.write(str(out))
    print(f"{out.name}: {made['pages']} pages, half empty: {made['empty']}, {out.stat().st_size / 1e6:.1f} MB" + (f", TOO LOW on {made['low']}" if made["low"] else ""))


def main():
    parse = argparse.ArgumentParser()
    parse.add_argument("which", nargs="*", default=[])
    parse.add_argument("--site", default=SITE)
    ask = parse.parse_args()
    (MODULE / "handbook").mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--allow-file-access-from-files"])
        for which in ask.which or FILES:
            make(browser, which, ask.site)
        browser.close()


if __name__ == "__main__":
    main()
