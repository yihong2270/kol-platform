"""Pictures that stand in for what people would upload in the sample campaigns: a draft of a video, the insights of a post, a card and a face, and the covers of what they posted.
Drawn here, so nothing in the handbooks shows somebody's real account, post, identity card or face. The card looks like nobody's: it says it's a test, and no real
number has 00 where the state stands.

    python3 design/handbook/stills.py        # writes design/handbook/out/stills/*.png
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "design/art"))
import people as P  # noqa: E402
ART, FONTS = HERE.parents[1] / "addons/ittify_kol/static/img/art", HERE.parents[1] / "addons/ittify_kol/static/fonts"
OUT = HERE / "out/stills"
STYLE = f"""<style>@font-face{{font-family:IS;src:url(file://{FONTS}/instrument-sans-latin-wght-normal.woff2);font-weight:400 700}}
*{{box-sizing:border-box;margin:0}}body{{font:400 16px/1.4 IS;color:#1A1918;background:#fff}}</style>"""


def insights(title, who, still, rows):
    lines = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in rows)
    return 390, STYLE + f"""<style>body{{width:390px;padding:18px 20px 26px}}.t{{display:flex;justify-content:space-between;font-size:13px;font-weight:600;margin-bottom:18px}}
h1{{font-size:19px;font-weight:600;text-align:center;margin-bottom:18px}}.v{{display:flex;gap:16px;align-items:center;padding-bottom:18px;border-bottom:1px solid #DFDCD5}}
.v img{{width:72px;height:128px;border-radius:8px;object-fit:cover}}.v b{{display:block;font-size:17px;font-weight:600}}.v span{{color:#67625B;font-size:14px}}
dl{{display:grid;grid-template-columns:1fr auto}}dt,dd{{padding:13px 0;border-bottom:1px solid #DFDCD5}}dd{{font-weight:600;text-align:right;font-variant-numeric:tabular-nums}}h2{{font-size:16px;font-weight:600;padding:18px 0 4px}}</style>
<div class="t"><span>10:42</span><span>87%</span></div><h1>Insights</h1><div class="v"><img src="file://{ART}/{still}.svg"><div><b>{title}</b><span>{who}</span></div></div><h2>Overview</h2><dl>{lines}</dl>"""


def still(art):
    return 540, STYLE + f'<img src="file://{ART}/{art}.svg" style="display:block;width:540px;height:960px;object-fit:cover">'


LOOKS = {"straight": (0, 0), "up": (0, -13), "down": (0, 13), "left": (-9, 1), "right": (9, 1), "again": (0, 0)}


def drawn(who, look="straight"):
    """One of the drawn people. What is on the face moves when they look up, down or to a side."""
    on_it = {"mei": P.eyes(dy=3) + P.cheeks(P.FAIR) + P.smile(), "aisyah": P.eyes() + P.cheeks(P.WARM) + P.smile()}[who]
    all_of_it, (x, y) = P.PEOPLE[who](), LOOKS[look]
    assert on_it in all_of_it, f"{who} is drawn another way now"
    return all_of_it.replace(on_it, f'<g transform="translate({x} {y})">{on_it}</g>')


def seen(who, look="straight", view="-95 -20 390 260", size=(1260, 840), ground="#CBC6BC"):
    """What the camera sees of them."""
    return size[0] // 2, STYLE + f'<svg viewBox="{view}" style="display:block;width:{size[0] // 2}px;height:{size[1] // 2}px;background:{ground}" preserveAspectRatio="xMidYMid slice">{drawn(who, look)}</svg>', size[1] // 2


SOFT, PEACH, GREY, CORAL = "#E4F7AF", "#FFCDBF", "#CBC6BC", "#FF6A4D"  # never lime or ink: those are behind the pictures on a creator's page
GROUNDS = {1: (PEACH, SOFT), 2: (PEACH, SOFT), 3: (SOFT, GREY), 4: (CORAL, PEACH), 5: (CORAL, PEACH), 6: (SOFT, PEACH), 7: (PEACH, SOFT), 8: (CORAL, PEACH), 9: (CORAL, SOFT), 10: (SOFT, GREY), 11: (PEACH, GREY), 12: (SOFT, PEACH)}


def cover(n, again):
    """What somebody posted: one of the drawings, or the same one the other way round, larger and on another ground, so twelve of them fill a page."""
    start, end, rest = re.fullmatch(r'(<svg[^>]*><path d="M0 0H90V160H0Z" fill=")#\w{6}("/>)(.*)</svg>\s*', (ART / f"post-{n}.svg").read_text(), re.S).groups()
    turned = ' transform="translate(45 88) rotate(-8) scale(-1.18 1.18) translate(-45 -88)"' if again else ""
    return 270, STYLE + f"<style>svg{{display:block;width:270px;height:480px}}</style>{start}{GROUNDS[n][again]}{end}<g{turned}>{rest}</g></svg>", 480


def card(who, name, number, back=False):
    """A card for the pictures of the identity check."""
    inside = f"""<div class="n">{number}</div><div class="s"></div><div class="s" style="width:52%"></div>""" if back else f"""<div class="n">{number}</div><div class="w">{name}</div><div class="s"></div><div class="s" style="width:34%"></div>
        <svg viewBox="30 2 140 176" preserveAspectRatio="xMidYMid slice">{drawn(who)}</svg>"""
    return 600, STYLE + f"""<style>body{{width:600px;padding:0}}.c{{position:relative;height:378px;padding:86px 34px 0;background:#fff;overflow:hidden}}.t{{position:absolute;left:0;right:0;top:0;height:52px;padding:0 34px;background:#1A1918;color:#C8F250;font:600 19px/52px IS}}
.t span{{float:right;color:#fff}}.n{{font:600 38px/1.2 IS;letter-spacing:.01em}}.w{{font:600 27px/1.2 IS;margin:14px 0 26px}}.s{{height:13px;width:44%;border-radius:7px;background:#CBC6BC;margin-top:16px}}
svg{{position:absolute;right:34px;top:86px;width:172px;height:216px;border-radius:12px;background:#FF6A4D}}.b{{position:absolute;left:34px;bottom:26px;font-size:16px;color:#67625B}}</style>
<div class="c"><div class="t">TEST CARD<span>{"Back" if back else "Front"}</span></div>{inside}<div class="b">Not an identity card</div></div>""", 378


ROWS = [("Views", "65,906"), ("Accounts reached", "51,240"), ("Likes", "2,845"), ("Comments", "61"), ("Shares", "118"), ("Saves", "402")]
PICTURES = {"draft-1": still("post-2"), "draft-2": still("post-3"), "draft-3": still("post-9"), "insights": insights("Morning routine in three steps", "aisyahrahman, 22 Dec", "post-2", ROWS),
            **{f"{key}-{side}": card(who, name, number, side == "back") for key, who, name, number in (("vivian", "mei", "Vivian Chong", "900101-00-0027"), ("tiara", "aisyah", "Tiara Zahra", "900101-00-0016"), ("nurin", "aisyah", "Nurin Sofea", "900101-00-0013"))
               for side in ("front", "back")},
            **{f"{key}-{look}": seen(who, look) for key, who in (("vivian", "mei"), ("tiara", "aisyah")) for look in LOOKS},
            **{f"{key}-portrait": seen(who, view="24 0 152 190", size=(640, 800), ground="#FF6A4D") for key, who in (("vivian", "mei"), ("nurin", "aisyah"))}, **{f"{key}-best": seen(who, view="24 0 152 190", size=(640, 800)) for key, who in (("vivian", "mei"), ("nurin", "aisyah"))},
            **{f"cover-{n}{'b' if again else 'a'}": cover(n, again) for n in GROUNDS for again in (False, True)},
            **{f"photo-{who}": (240, STYLE + f'<svg viewBox="12 14 176 176" style="display:block;width:240px;height:240px;background:#DFDCD5">{P.PEOPLE[who]()}</svg>', 240) for who in P.PEOPLE}}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--allow-file-access-from-files"])
        for name, (width, html, *height) in PICTURES.items():
            page = browser.new_page(viewport={"width": width, "height": height[0] if height else 640}, device_scale_factor=2)
            (OUT / "page.html").write_text("<!doctype html><meta charset=utf-8>" + html)
            page.goto(f"file://{OUT}/page.html")
            page.wait_for_timeout(200)
            page.screenshot(path=OUT / f"{name}.png", full_page=True)
            page.close()
        browser.close()
    (OUT / "page.html").unlink()
    print("wrote", ", ".join(PICTURES))
