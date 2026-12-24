"""Pictures that stand in for what people would upload in the sample campaigns: a draft of a video and the insights of a post.
Drawn here, so nothing in the handbooks shows somebody's real account.

    python3 design/handbook/stills.py        # writes design/handbook/out/stills/*.png
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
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


ROWS = [("Views", "65,906"), ("Accounts reached", "51,240"), ("Likes", "2,845"), ("Comments", "61"), ("Shares", "118"), ("Saves", "402")]
PICTURES = {"draft-1": still("post-2"), "draft-2": still("post-3"), "draft-3": still("post-9"), "insights": insights("Morning routine in three steps", "aisyahrahman, 22 Dec", "post-2", ROWS)}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--allow-file-access-from-files"])
        for name, (width, html) in PICTURES.items():
            page = browser.new_page(viewport={"width": width, "height": 640}, device_scale_factor=2)
            (OUT / "page.html").write_text("<!doctype html><meta charset=utf-8>" + html)
            page.goto(f"file://{OUT}/page.html")
            page.wait_for_timeout(200)
            page.screenshot(path=OUT / f"{name}.png", full_page=True)
            page.close()
        browser.close()
    (OUT / "page.html").unlink()
    print("wrote", ", ".join(PICTURES))
