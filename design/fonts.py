"""The heading font, cut down to what the pages use: its one weight at full width, and a second file that can also be narrow, for the film on the front page.

    pip install fonttools brotli && python3 design/fonts.py

Writes static/fonts/bricolage-grotesque-700.woff2 and bricolage-grotesque-700-narrow.woff2 from the full font next to them.
"""
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONTS = Path(__file__).resolve().parents[1] / "addons/ittify_kol/static/fonts"

for name, axes in (("700", {"wght": 700, "wdth": 100}), ("700-narrow", {"wght": 700})):
    font = instancer.instantiateVariableFont(TTFont(FONTS / "bricolage-grotesque-latin-standard-normal.woff2"), axes)
    font.flavor = "woff2"
    font.save(FONTS / f"bricolage-grotesque-{name}.woff2")
    print(name, (FONTS / f"bricolage-grotesque-{name}.woff2").stat().st_size)
