"""The help pages and the handbooks say what the product has: every button, name, drawing, picture and address in them is there, in every language.

    python3 scripts/guide_test.py        needs no Odoo

It also says which pages have no subject of their own, so a new one doesn't stay without help."""
import ast
import html
import importlib
import re
import sys
import types
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "addons/ittify_kol"
package = types.ModuleType("kolguide")
package.__path__ = [str(MODULE / "services")]
sys.modules["kolguide"] = package
guide = importlib.import_module("kolguide.guide")
bad = []


def check(what, wrong):
    print(f"  {'ok ' if not wrong else 'BAD'} {what}" + (f": {', '.join(sorted(map(str, wrong))[:12])}" if wrong else ""))
    bad.extend([what] if wrong else [])


SIDES = {"brand": ("en",), "creator": guide.LANGS, "team": ("en",)}
subjects = [(side, t) for side in SIDES for g in guide._groups(side) for t in g["topics"]]


def texts(t):
    """Every sentence of a subject, tables too."""
    found = [t["title"], t["lead"], *t["notes"], *t["head"], *([t["go"][1]] if t["go"] else [])]
    for s in t["scenes"]:
        found += [s["say"], s["title"], *s["steps"]]
    found += [words for _pic, words in t["strip"]]

    def walk(row):
        for cell in row:
            walk(cell) if isinstance(cell, (list, tuple)) and not isinstance(cell, guide.T) else found.append(cell)
    walk(t["table"])
    return [x for x in found if x]


# ---------------------------------------------------------------- words
views = "".join(re.sub(r"<!--.*?-->", "", p.read_text(), flags=re.S) for p in MODULE.glob("views/*.xml"))
shown = {line.strip().rstrip(":") for line in html.unescape(re.sub(r"<[^>]*>", "\n", views)).split("\n") if line.strip()}
code = views + "".join(p.read_text() for d in ("controllers", "models", "services") for p in (MODULE / d).glob("*.py") if not p.name.startswith("guide"))
named = [(side, t["key"], m[1] or m[2]) for side, t in subjects for x in texts(t) for one in (x if isinstance(x, guide.T) else (x,)) for m in guide.MARK.finditer(one) if m[1] or m[2]]
check("every button and name is on a page", {f"{side}/{key}: {name}" for side, key, name in named if name not in shown and f'"{name}"' not in code and f"'{name}'" not in code})
check("creators read them in Malay and Chinese", {f"{key}: {name} ({lang})" for side, key, name in named if side == "creator" for lang in ("ms", "zh") if name not in guide._labels(lang)})
mine = [(t["key"], x) for side, t in subjects if side == "creator" for x in texts(t)]
check("everything for creators is in three languages", {f"{key}: {x}" for key, x in mine if not isinstance(x, guide.T) and x not in ("iPhone", "Android")}
      | {f"{key}: {x[0]}" for key, x in mine if isinstance(x, guide.T) and (len(set(x)) < 3 or not re.search(r"[\u4e00-\u9fff]", x[2]) or re.search(r"[\u4e00-\u9fff]", x[0] + x[1]))})
check("no sentence has a mark left in it", {f"{side}/{t['key']}" for side, langs in SIDES.items() for lang in langs for g in guide.side(side, lang) for t in g["topics"] for x in (t["lead"], *t["notes"], *(y for s in t["scenes"] for y in (s["say"], *s["steps"]))) if re.search(r"\[\[|\]\]|&lt;&lt;|&gt;&gt;|\*\*", str(x))})
check("the repository is public: nothing says what is added to a fee", {t["key"] for _side, t in subjects for x in texts(t) for one in (x if isinstance(x, guide.T) else (x,)) if re.search(r"markup\D{0,30}\d|\d+ ?%\D{0,20}markup", one, re.I)})

# ---------------------------------------------------------------- drawings and pictures
keys = [(side, t["key"]) for side, t in subjects]
check("every subject is there once", {k for k in keys if keys.count(k) > 1})
check("every subject has a drawing", {t["art"] for _side, t in subjects if not (MODULE / f"static/img/help/art/{t['art']}.svg").exists()})
wanted = {(guide.whose(pic), pic) for side, t in subjects for pic in (*(s["pic"] for s in t["scenes"]), *(p for p, _words in t["strip"]))}
check("brands and creators only get pictures of their own", {f"{side}/{t['key']}" for side, t in subjects if side != "team" for pic in (*(s["pic"] for s in t["scenes"]), *(p for p, _words in t["strip"])) if guide.whose(pic) != side})
files = {(side, pic): [MODULE / ("handbook/team" if side == "team" else "static/img/help") / f"{pic}{'.' + lang if side == 'creator' else ''}.webp" for lang in SIDES[side]] for side, pic in wanted}
check("every picture was taken", {f.name for made in files.values() for f in made if not f.exists()})
check("and its size is known", {f.stem for made in files.values() for f in made if f.stem not in guide.sizes()})
taken = {("creator", p.stem.split(".")[0]) if p.stem.startswith("c-") else ("brand", p.stem) for p in (MODULE / "static/img/help").glob("*.webp")} | {("team", p.stem) for p in (MODULE / "handbook/team").glob("*.webp")}
check("no picture lies around unused", {p for _side, p in taken - wanted})
check("the PDFs were made", {n for n in ("InstaKOL for brands.pdf", "InstaKOL for creators.pdf", "InstaKOL for creators ms.pdf", "InstaKOL for creators zh.pdf", "InstaKOL handbook.pdf") if not (MODULE / "handbook" / n).exists()})

# ---------------------------------------------------------------- addresses
routes = {}  # address: can it be opened, or only be sent to
for path in (MODULE / "controllers").glob("*.py"):
    for node in ast.walk(ast.parse(path.read_text())):
        for call in getattr(node, "decorator_list", []):
            if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "route" and call.args:
                methods = next((ast.literal_eval(k.value) for k in call.keywords if k.arg == "methods"), ["GET"])
                for address in ([call.args[0]] if isinstance(call.args[0], ast.Constant) else call.args[0].elts):
                    routes[address.value] = "GET" in methods or routes.get(address.value, False)
fits = lambda address: any(re.fullmatch(re.sub(r"<[^>]+>", "[^/]+", r), address.split("#")[0].split("?")[0]) for r in routes)
links = {m[4] for _side, t in subjects for x in texts(t) for one in (x if isinstance(x, guide.T) else (x,)) for m in guide.MARK.finditer(one) if m[4]} | {t["go"][0] for _side, t in subjects if t["go"]}
check("every address leads somewhere", {a for a in links if not fits(a)} | {a for a in links if "/help/" in a and tuple(a.strip("/").replace("app", "team", 1).split("/help/")) not in keys})

source = (MODULE / "controllers/help.py").read_text()
near = ast.literal_eval(re.search(r"^NEAR = (\{.*?^\})", source, re.S | re.M)[1])
check("Help leads to subjects that exist", {key for side, rows in near.items() for _test, key in rows if (side, key) not in keys})
HOME = {"/app", "/brand", "/my/kol", "/my/kol/campaigns"}  # the first page of a part: Help shows everything there is
ELSE = r"/help|/brand/card/|\.xlsx|\.pdf|\.webp|/terms|/login|/signup|/start|/estimate|/stripe|/paid$|/receipt|/agreement|/draft/|/problem/<int:case_id>/|/lang/|/callback|/connect|/file|/pic|/case-|/shared|/doc|/palette|/search|/proposal|/verified|/wish|/no/|/two-step|/print|/whatsapp"
sides = {"brand": "/brand/", "creator": "/my/kol/", "team": "/app/"}
lost = {address for address, opens in routes.items() for side, start in sides.items() if opens and address.startswith(start) and address not in HOME and not re.search(ELSE, address)
        and not any(re.search(test, re.sub(r"<[^>]+>", "7", address)) for test, _key in near[side])}
check("every page has a subject its Help link leads to", lost)

print("All good" if not bad else f"{len(bad)} went wrong")
sys.exit(bool(bad))
