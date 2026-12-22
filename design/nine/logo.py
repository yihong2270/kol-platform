"""Draws the InstaKOL wordmark and the app icon: type only, no mascot. Needs fonttools and brotli. Run before export.py."""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

STATIC = Path(__file__).resolve().parents[2] / "addons/ittify_kol/static"
SRC = str(STATIC / "fonts/bricolage-grotesque-latin-standard-normal.woff2")
INK, LIME, WHITE = "#1a1918", "#c8f250", "#ffffff"


def cut(weight):
    return instantiateVariableFont(TTFont(SRC), {"wght": weight, "wdth": 100, "opsz": 96})


def kern(font, a, b):
    """The font's own pair spacing, so the letters sit as its designer set them."""
    total = 0
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            sub = getattr(sub, "ExtSubTable", sub)
            if sub.LookupType != 2 or a not in sub.Coverage.glyphs:
                continue
            if sub.Format == 1:
                for pair in sub.PairSet[sub.Coverage.glyphs.index(a)].PairValueRecord:
                    if pair.SecondGlyph == b and pair.Value1:
                        return pair.Value1.XAdvance or 0
            else:
                record = sub.Class1Record[sub.ClassDef1.classDefs.get(a, 0)].Class2Record[sub.ClassDef2.classDefs.get(b, 0)]
                if record.Value1:
                    return getattr(record.Value1, "XAdvance", 0) or 0
    return total


def run(font, text, x, size, base, track=0.0):
    glyphs, names, out, last = font.getGlyphSet(), font.getBestCmap(), "", None
    scale = size / font["head"].unitsPerEm
    for char in text:
        name = names[ord(char)]
        if last:
            x += kern(font, last, name) * scale
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, base)))
        out, x, last = out + pen.getCommands(), x + glyphs[name].width * scale + track, name
    return out, x


def svg(box, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{body}</svg>'


def word(color):
    font = cut(760)
    path, x = run(font, "InstaKOL", 0, 100, 74, -1.7)
    return svg(f"3 0 {x - 3:.1f} 77", f'<path d="{path}" fill="{color}"/>')


def icon():
    font = cut(800)
    pen = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()["K"].draw(pen)
    left, low, right, high = (v / font["head"].unitsPerEm for v in pen.bounds)
    size = 430
    path, _x = run(font, "K", 256 - size * (left + right) / 2, size, 256 + size * (low + high) / 2)
    return svg("0 0 512 512", f'<rect width="512" height="512" rx="112" fill="{LIME}"/><path d="{path}" fill="{INK}"/>')


if __name__ == "__main__":
    for name, color in (("logo", INK), ("logo_light", WHITE)):
        (STATIC / f"img/{name}.svg").write_text(word(color))
    (STATIC / "img/icon.svg").write_text(icon())
