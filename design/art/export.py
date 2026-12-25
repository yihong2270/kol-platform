"""Writes the pictures the pages use to static/img/art/. Run it after changing people.py, posts.py or Nine's parts:

    python3 design/art/export.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "nine")]
import nine_parts as N  # noqa: E402
import help as scenes  # noqa: E402
import people  # noqa: E402
import posts  # noqa: E402

OUT = HERE.parents[1] / "addons/ittify_kol/static/img/art"


def write(name, view, body):
    (OUT / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}">{body}</svg>')


OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("*.svg"):
    old.unlink()
for i, draw in enumerate(posts.POSTS, 1):
    write(f"post-{i}", "0 0 90 160", draw())
for name, draw in people.PEOPLE.items():
    write(f"person-{name}", "0 0 200 240", draw())
for name, wear in (("hafiz", {"cap": people.CORAL}), ("jason", {"shirt": people.CORAL})):  # for a lime ground, where lime would disappear
    write(f"person-{name}-coral", "0 0 200 240", people.PEOPLE[name](**wear))
write("holding", "0 0 200 356", posts.holding())
write("filming", "0 0 200 356", posts.filming())
write("box", "0 0 200 240", posts.box())
write("paw", "0 0 300 150", posts.paw())
write("hearts", "0 0 120 260", posts.hearts())
write("sheet", "0 0 460 298", posts.sheet())
for name, draw in scenes.SMALL.items():
    write(name, "0 0 200 150", draw())
for name, color in (("coral", posts.CORAL), ("lime", posts.LIME), ("white", posts.WHITE)):
    write(f"heart-{name}", "-1 -1 26 24", posts.heart(color))
# Nine, by what is going on (the "Catcha Group mascot" boards): the pounce for a call to action and good news,
# the loaf while someone waits or nothing is there yet, a plaster when something went wrong. Sitting and watching is below.
write("nine-pounce", N.VIEW["pounce"], N.POUNCE)
write("nine-loaf", N.VIEW["loaf"], N.LOAF)
write("nine-oops", N.VIEW["sit"], N.BODY + N.head("backup"))
# On the landing page his eyes follow what the visitor does and he smiles at the button, so there he is part of the page (brand.js, landing.scss).
eyes, smile = N.eye(138) + N.eye(262), N.arc(138) + N.arc(262)
LIVE = (N.BODY + N.EARS + N.SKULL + f'<g class="n-awake">{eyes}{N.MOUTH["curious"]}</g><g class="n-glad">{smile}{N.MOUTH["gotcha"]}</g>' + N.CHEEKS)
(HERE.parents[1] / "addons/ittify_kol/views/nine_templates.xml").write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Written by design/art/export.py. Change the artwork there. Drawn into the page, not asked for as pictures, because the page moves their parts. -->
<odoo>
    <template id="nine_watching" name="Nine, watching">
        <svg class="nine" viewBox="{N.VIEW["sit"]}" aria-hidden="true" focusable="false" data-nine="1">{LIVE}</svg>
    </template>
    <template id="art_star" name="A creator with the visitor's product">
        <svg class="star" viewBox="0 0 200 356" aria-hidden="true" focusable="false">{posts.star()}</svg>
    </template>
    <template id="art_maker" name="A creator with her clapperboard">
        <svg class="star" viewBox="0 0 200 356" aria-hidden="true" focusable="false">{posts.maker()}</svg>
    </template>
    <template id="art_sheet" name="Somebody's creator list">
        <svg class="sheet" viewBox="0 0 460 298" aria-hidden="true" focusable="false">{posts.sheet(live=True)}</svg>
    </template>
</odoo>
''')
# Caddy answers by itself while Odoo starts again, so its pages can't ask for a picture: they carry it inside.
import re  # noqa: E402

CADDY = HERE.parents[1] / "odoo/Caddyfile"
INSIDE = {"oops": (N.VIEW["sit"], N.BODY + N.head("backup"), "width:190px"), "loaf": (N.VIEW["loaf"], N.LOAF, "width:300px")}


def inside(found):
    view, body, wide = INSIDE[found[1]]
    return f'<svg data-nine="{found[1]}" viewBox="{view}" aria-hidden="true" style="display:block;{wide};max-width:80%;margin:0 auto 26px">{body}</svg>'


CADDY.write_text(re.sub(r'<svg data-nine="(\w+)".*?</svg>', inside, CADDY.read_text(), flags=re.S))
print(len(list(OUT.glob("*.svg"))), "pictures,", sum(f.stat().st_size for f in OUT.glob("*.svg")) // 1024, "KB")
