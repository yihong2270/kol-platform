"""The drawings of the handbooks and the help pages: one for each subject, 360 by 220, in the same flat colours as the people and the posts.

    python3 design/art/help.py        writes static/img/help/art/

No words in any of them: the creators' pages come in three languages. Numbers and RM are the same everywhere.
"""
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import posts as P  # noqa: E402
from people import CORAL, FAIR, INK, LEAF, LIME, MIST, PAPER, PEOPLE, STONE, WARM, WHITE  # noqa: E402

OUT = HERE.parents[1] / "addons/ittify_kol/static/img/help/art"
_n = iter(range(10_000))
LETTER = re.search(r'<path d="([^"]+)"', (HERE.parents[1] / "addons/ittify_kol/static/img/icon.svg").read_text()).group(1)  # the K of the app's own icon, 512 wide


# ---------------------------------------------------------------- parts
def ground(color): return f'<path d="M0 0H360V220H0Z" fill="{color}"/>'
def g(x, y, body, s=1, r=0): return f'<g transform="translate({x} {y}) rotate({r}) scale({s})">{body}</g>'
def box(x, y, w, h, color=WHITE, r=10): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>'
def dot(x, y, r, color): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>'
def word(x, y, w, color=INK, h=9): return box(x, y, w, h, color, 4)
def words(x, y, wide, color=STONE, gap=17, h=8): return "".join(word(x, y + i * gap, w, color, h) for i, w in enumerate(wide))
def stroke(d, color=INK, w=6): return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
def shape(d, color=INK): return f'<path d="{d}" fill="{color}"/>'


def tick(x, y, r=17, on=INK, mark=LIME): return dot(x, y, r, on) + stroke(f"M{x - r * .42:.1f} {y + r * .04:.1f} L{x - r * .1:.1f} {y + r * .36:.1f} L{x + r * .44:.1f} {y - r * .32:.1f}", mark, r * .25)
def cross(x, y, r=17, on=CORAL, mark=INK): return dot(x, y, r, on) + stroke(f"M{x - r * .3:.1f} {y - r * .3:.1f} L{x + r * .3:.1f} {y + r * .3:.1f} M{x + r * .3:.1f} {y - r * .3:.1f} L{x - r * .3:.1f} {y + r * .3:.1f}", mark, r * .24)
def plus(x, y, r=17, on=INK, mark=LIME): return dot(x, y, r, on) + stroke(f"M{x - r * .42:.1f} {y} H{x + r * .42:.1f} M{x} {y - r * .42:.1f} V{y + r * .42:.1f}", mark, r * .25)


def face(who, x, y, r=22, on=CORAL, **wear):
    """Somebody in a circle, the way the lists show them."""
    i, s = next(_n), r / 78
    return (f'<clipPath id="h{i}"><circle cx="{x}" cy="{y}" r="{r}"/></clipPath><circle cx="{x}" cy="{y}" r="{r}" fill="{on}"/>'
            f'<g clip-path="url(#h{i})"><g transform="translate({x - 100 * s:.1f} {y - 92 * s:.1f}) scale({s:.3f})">{PEOPLE[who](**wear)}</g></g>')


def bust(who, x, y, s, **wear): return g(x, y, PEOPLE[who](**wear), s)


def post(draw, x, y, w=60, r=0, corner=7):
    """One of the posts from the front page, w wide."""
    i = next(_n)
    return g(x, y, f'<clipPath id="h{i}"><rect width="90" height="160" rx="{corner * 90 / w:.1f}"/></clipPath><g clip-path="url(#h{i})">{draw()}</g>', round(w / 90, 4), r)


def phone(x, y, inside, w=104, h=196, r=0, screen=WHITE, frame=INK):
    """`inside` is drawn from the screen's own corner: the screen is w - 12 by h - 12."""
    i = next(_n)
    return g(x, y, box(0, 0, w, h, frame, 17) + f'<clipPath id="h{i}"><rect x="6" y="6" width="{w - 12}" height="{h - 12}" rx="12"/></clipPath><g clip-path="url(#h{i})">{box(6, 6, w - 12, h - 12, screen, 12)}{g(6, 6, inside)}</g>', 1, r)


def bubble(x, y, w, h, color=WHITE, side="l", r=14):
    tail = f"M{x + 16} {y + h - 6} L{x + 6} {y + h + 15} L{x + 40} {y + h - 4}Z" if side == "l" else f"M{x + w - 16} {y + h - 6} L{x + w - 6} {y + h + 15} L{x + w - 40} {y + h - 4}Z"
    return box(x, y, w, h, color, r) + shape(tail, color)


def bottle(x, y, s=1): return g(x, y, '<path d="M23 0 H43 V18 H23Z" fill="{i}"/><path d="M17 14 H49 V26 H17Z" fill="{i}"/><path d="M8 40 Q8 26 22 26 H44 Q58 26 58 40 V112 Q58 120 50 120 H16 Q8 120 8 112Z" fill="{c}"/><path d="M8 48 H58 V88 H8Z" fill="{i}"/><path d="M18 61 H48 M18 73 H38" stroke="{w}" stroke-width="5" stroke-linecap="round"/>'.format(i=INK, c=CORAL, w=WHITE), s)


def parcel(x, y, s=1, open_=True, body=WHITE, tape=INK):
    lid = f'<path d="M4 18 L-24 -6 L28 -12 L54 18Z M156 18 L184 -6 L132 -12 L106 18Z" fill="{STONE}"/>' if open_ else f'<path d="M0 0 H160 V20 H0Z" fill="{STONE}"/><path d="M66 0 H94 V20 H66Z" fill="{tape}"/>'
    return g(x, y, lid + f'<path d="M4 16 H156 V104 Q156 110 150 110 H10 Q4 110 4 104Z" fill="{body}"/><path d="M66 16 H94 V110 H66Z" fill="{tape}"/>', s)


def note(x, y, s=1, r=0, color=LIME, ink=INK):
    """Money: one flat note with RM on it."""
    return g(x, y, box(0, 0, 118, 62, color, 7) + box(6, 6, 106, 50, "none", 4).replace("/>", f' stroke="{ink}" stroke-width="2.4"/>') + dot(59, 31, 18, ink)
             + stroke("M49 38 V25 H53.5 Q57 25 57 28.500 Q57 32 53.5 32 H49 M53.500 32 L57.500 38 M61.500 38 V25 L66 32.500 L70.500 25 V38", color, 2.6), s, r)


def chart(x, y, tall, w=22, gap=9, color=INK, last=LIME, base=100):
    """Bars that go up; the last one has the colour."""
    return "".join(box(x + i * (w + gap), y + base - h, w, h, last if i == len(tall) - 1 else color, 5) for i, h in enumerate(tall))


def lens(x, y, r=38, glass=WHITE, inside="", rim=INK, turn=45, long=52):
    i, a = next(_n), math.radians(turn)
    return (stroke(f"M{x + r * math.cos(a):.1f} {y + r * math.sin(a):.1f} L{x + (r + long) * math.cos(a):.1f} {y + (r + long) * math.sin(a):.1f}", rim, 15) + dot(x, y, r + 7, rim)
            + f'<clipPath id="h{i}"><circle cx="{x}" cy="{y}" r="{r}"/></clipPath>{dot(x, y, r, glass)}<g clip-path="url(#h{i})">{inside}</g>')


def pencil(x, y, r=45, s=1, body=CORAL): return g(x, y, f'<path d="M-9 -92 H9 V0 H-9Z" fill="{body}"/><path d="M-9 -104 Q-9 -110 -3 -110 H3 Q9 -110 9 -104 V-96 H-9Z" fill="{WHITE}"/><path d="M-9 -98 H9 V-90 H-9Z" fill="{INK}"/><path d="M-9 0 H9 L0 21Z" fill="{FAIR}"/><path d="M-3.600 12.600 H3.600 L0 21Z" fill="{INK}"/>', s, r)
def lock(x, y, s=1, body=INK, hole=LIME, bow=INK): return g(x, y, stroke("M22 44 V28 Q22 6 45 6 Q68 6 68 28 V44", bow, 13) + box(4, 42, 82, 66, body, 12) + dot(45, 68, 9, hole) + stroke("M45 70 V88", hole, 8), s)
def key(x, y, r=0, s=1, color=INK, hole=LIME): return g(x, y, dot(0, 0, 24, color) + dot(-4, 0, 9, hole) + shape("M20 -6 H92 V6 H86 V20 H74 V6 H66 V14 H55 V6 H20Z", color), s, r)
def eye(x, y, s=1, white=WHITE, iris=INK, light=WHITE): return g(x, y, f'<path d="M-46 0 Q0 -46 46 0 Q0 46 -46 0Z" fill="{white}"/><circle r="17" fill="{iris}"/><circle cx="6" cy="-6" r="5.500" fill="{light}"/>', s)
def heart(x, y, s, color=CORAL, r=0): return g(x, y, P.heart(color), s, r)
def play(x, y, r=20, on=WHITE, mark=INK): return dot(x, y, r, on) + shape(f"M{x - r * .28:.1f} {y - r * .42:.1f} L{x + r * .46:.1f} {y} L{x - r * .28:.1f} {y + r * .42:.1f}Z", mark)
def arrow(d, tip, color=INK, w=7): return stroke(d, color, w) + stroke(tip, color, w)
def tag(x, y, s=1, r=0, color=LIME, ink=INK): return g(x, y, f'<path d="M0 30 L26 4 Q30 0 36 0 H126 Q134 0 134 8 V52 Q134 60 126 60 H36 Q30 60 26 56Z" fill="{color}"/>' + dot(27, 30, 7, ink) + stroke("M52 42 V19 H60 Q66 19 66 25 Q66 31 60 31 H52 M60 31 L67 42 M74 42 V19 L82 32 L90 19 V42 M100 31 H118", ink, 5), s, r)


def grid(x, y, across, down, fill, cell=22, gap=5, plain=PAPER):
    """Days of a month. `fill`: {(row, column): colour}."""
    return "".join(box(x + c * (cell + gap), y + r * (cell + gap), cell, cell, fill.get((r, c), plain), 5) for r in range(down) for c in range(across))


# ---------------------------------------------------------------- buying a campaign
def door():
    return (ground(LIME) + shape("M0 188 H360 V220 H0Z", MIST) + box(112, 22, 136, 168, INK, 8) + box(124, 34, 112, 156, WHITE, 3) + '<clipPath id="door"><path d="M124 34 H236 V190 H124Z"/></clipPath><g clip-path="url(#door)">'
            + bust("mei", 112, 62, .68, top=CORAL, stripe=INK) + "</g>" + shape("M236 34 L286 22 V206 L236 190Z", CORAL) + dot(249, 116, 5, INK))


def brief():
    return (ground(LIME) + bottle(42, 38, 1.24) + box(150, 34, 178, 152) + word(168, 54, 92, INK, 12) + words(168, 80, (140, 126, 74))
            + box(168, 142, 142, 6, STONE, 3) + box(168, 142, 84, 6, INK, 3) + dot(252, 145, 11, INK) + dot(252, 145, 4.500, LIME))


def shapes():
    row = lambda y, who, on, bars: face(who, 52, y + 14, 19, on) + "".join(box(x, y, w, 28, c, 6) for x, w, c in bars)
    return ground(MIST) + box(20, 22, 320, 176, WHITE, 12) + row(42, "aisyah", CORAL, ((92, 60, INK), (164, 96, INK), (272, 48, INK))) + row(96, "jason", FAIR, ((164, 96, INK),)) + row(150, "priya", LIME, ((236, 84, CORAL),)) + stroke("M152 34 V186 M260 34 V186", STONE, 2)


def plan():
    out = ground(INK) + box(46, 20, 268, 180, WHITE, 12)
    for i, (who, on, wide) in enumerate((("aisyah", CORAL, 74), ("hafiz", MIST, 58), ("mei", FAIR, 86))):
        y = 52 + i * 57
        out += face(who, 82, y, 20, on) + word(114, y - 12, wide, INK, 10) + word(114, y + 6, wide * .7, STONE, 8) + tick(284, y, 13, LIME, INK) + (box(62, y + 27, 236, 2, PAPER, 1) if i < 2 else "")
    return out


def swap():
    card = lambda x, y, who, on, r: g(x, y, box(0, 0, 112, 138, WHITE, 12) + face(who, 56, 50, 32, on) + word(24, 96, 64, INK, 10) + word(34, 113, 44, STONE, 8), 1, r)
    return ground(LIME) + card(34, 46, "jason", FAIR, -5) + card(216, 36, "priya", CORAL, 5) + arrow("M152 74 Q180 50 206 70", "M192 62 L207 71 L205 53") + arrow("M206 150 Q180 174 152 154", "M166 162 L151 153 L154 171")


def calendar():
    return (ground(MIST) + box(34, 26, 292, 172, WHITE, 12) + shape("M34 38 Q34 26 46 26 H314 Q326 26 326 38 V58 H34Z", INK) + "".join(box(58 + i * 38, 39, 18, 7, WHITE if i != 4 else LIME, 3) for i in range(7))
            + "".join(stroke(f"M{84 + i * 38} 58 V198", PAPER, 2) for i in range(6)) + box(48, 76, 66, 28, STONE, 6) + box(124, 112, 104, 28, INK, 6) + box(196, 148, 66, 28, CORAL, 6)
            + shape("M222 122 L222 164 L232 155 L239 170 L247 166 L240 152 L253 151Z", WHITE) + shape("M225 129 L225 157 L232 150 L240 165 L243 163 L236 148 L246 148Z", INK) + dot(226, 126, 0, INK))


def pay():
    return (ground(LIME) + g(40, 62, box(0, 0, 180, 112, INK, 13) + box(0, 24, 180, 20, CORAL, 0) + box(18, 62, 34, 24, STONE, 5) + word(64, 70, 58, WHITE, 8), 1, -7)
            + g(214, 24, '<path d="M0 0 H112 V168 L98 158 L84 168 L70 158 L56 168 L42 158 L28 168 L14 158 L0 168Z" fill="{w}"/>'.format(w=WHITE) + word(16, 20, 54, INK, 10) + words(16, 48, (80, 80, 80)) + box(16, 104, 80, 2, STONE, 1) + word(16, 120, 34, INK, 10) + word(66, 120, 30, INK, 10), 1, 5))


# ---------------------------------------------------------------- while it runs
def yes():
    row = lambda y, who, on: box(12, y, 68, 40, PAPER, 8) + face(who, 30, y + 20, 13, on)
    return (ground(CORAL) + phone(126, 14, row(18, "aisyah", LIME) + row(66, "mei", FAIR) + row(114, "hafiz", MIST) + tick(64, 38, 10, INK, LIME) + tick(64, 86, 10, INK, LIME) + word(52, 130, 22, STONE, 8), h=230)
            + bubble(28, 44, 78, 52, WHITE, "r") + tick(67, 70, 16, LIME, INK) + bubble(254, 92, 78, 52, INK, "l") + tick(293, 118, 16, LIME, INK))


def product():
    return ground(LIME) + shape("M0 190 H360 V220 H0Z", MIST) + bottle(148, 14, 1) + parcel(92, 88, 1.08) + heart(284, 34, 1.5, CORAL, 12) + heart(46, 58, 1.1, WHITE, -12)


def draft():
    return (ground(MIST) + phone(52, 14, post(P.serum, 0, 0, 92, corner=0) + play(46, 92, 19), h=228) + bubble(178, 34, 142, 76) + words(196, 54, (104, 86, 60), INK, 16, 8) + tick(214, 158, 22, INK, LIME) + dot(272, 158, 22, WHITE) + pencil(265, 166, 40, .3, CORAL))


def talk():
    return ground(CORAL) + face("aisyah", 58, 72, 34, LIME) + bubble(108, 34, 168, 58, WHITE, "l") + words(126, 52, (128, 86), INK, 16, 8) + face("jason", 302, 158, 34, FAIR) + bubble(84, 122, 168, 58, INK, "r") + words(102, 140, (128, 70), WHITE, 16, 8)


def script():
    return (ground(INK) + g(84, 22, box(0, 0, 164, 190, WHITE, 10) + word(20, 22, 62, INK, 11) + word(20, 48, 40, CORAL, 8) + words(20, 64, (124, 108), STONE, 15, 7) + word(20, 100, 40, CORAL, 8) + words(20, 116, (124, 92), STONE, 15, 7) + word(20, 152, 40, CORAL, 8) + words(20, 168, (124,), STONE, 15, 7), 1, -4)
            + pencil(256, 170, 28, 1.15, LIME))


def change():
    return (ground(MIST) + box(28, 58, 110, 34, INK, 7) + box(28, 104, 74, 34, STONE, 7) + arrow("M116 121 H206", "M192 107 L207 121 L192 135", CORAL, 8) + box(222, 104, 110, 34, INK, 7)
            + box(222, 58, 74, 34, LIME, 7) + plus(320, 75, 17) + box(28, 150, 304, 5, STONE, 2) + "".join(dot(48 + i * 44, 152, 6, INK if i in (1, 5) else STONE) for i in range(7)))


def live():
    wave = lambda r, c: f'<path d="M{180 - r} {62 + r * .7:.0f} A{r} {r} 0 0 1 {180 - r} {62 - r * .7:.0f} M{180 + r} {62 + r * .7:.0f} A{r} {r} 0 0 0 {180 + r} {62 - r * .7:.0f}" fill="none" stroke="{c}" stroke-width="9" stroke-linecap="round"/>'
    return (ground(CORAL) + stroke("M108 60 Q86 104 108 148 M84 44 Q50 104 84 164", INK, 9) + stroke("M252 60 Q274 104 252 148 M276 44 Q310 104 276 164", INK, 9)
            + phone(128, 14, box(0, 0, 92, 220, LIME, 0) + bust("priya", -8, 40, .54, top=WHITE) + dot(20, 20, 7, CORAL) + word(32, 16, 24, INK, 8) + heart(66, 96, .7, CORAL, 10) + heart(74, 74, .5, WHITE, -8), h=230))


# ---------------------------------------------------------------- what it did
def numbers():
    return (ground(LIME) + "".join(post(d, 44 + i * 74, 152 - h, 54) for i, (d, h) in enumerate(((P.lipstick, 74), (P.serum, 98), (P.unbox, 122), (P.bunga, 138)))) + shape("M0 172 H360 V220 H0Z", INK)
            + "".join(box(44 + i * 74, 186, w, 9, WHITE if i < 3 else LIME, 4) for i, w in enumerate((22, 30, 40, 54))))


def ads():
    cone = shape("M0 34 H26 L92 0 V96 L26 62 H0 Q-8 62 -8 54 V42 Q-8 34 0 34Z", CORAL) + shape("M8 62 H28 L38 98 H20Z", INK) + shape("M92 0 Q104 48 92 96Z", INK)
    return ground(MIST) + phone(38, 14, post(P.serum, 0, 0, 92, corner=0) + play(46, 92, 19), h=228) + g(178, 62, cone, 1.06) + stroke("M304 78 L326 66 M308 112 H336 M304 146 L326 158", INK, 8)


def report():
    return (ground(CORAL) + g(98, 18, box(0, 0, 164, 200, WHITE, 10) + word(18, 20, 76, INK, 12) + word(18, 40, 50, STONE, 8) + chart(18, 58, (26, 44, 38, 66), 26, 8, INK, LIME, 70) + "".join(post(d, 18 + i * 45, 146, 36, corner=5) for i, d in enumerate((P.serum, P.boba, P.kasut))), 1, 3)
            + tick(80, 66, 24, INK, LIME) + dot(292, 150, 27, INK) + stroke("M283 158 L301 140 M281 146 L277 150 Q271 157 277 163 Q283 168 289 162 L292 159 M303 153 L307 149 Q313 142 307 136 Q301 131 295 137 L292 140", LIME, 4.5))


# ---------------------------------------------------------------- when something goes wrong
def problem():
    plaster = g(180, 112, box(-66, -19, 132, 38, FAIR, 19) + box(-22, -19, 44, 38, CORAL, 0) + "".join(dot(x, y, 2.6, INK) for x in (-10, 0, 10) for y in (-8, 0, 8)), 1, -28)
    return ground(LIME) + post(P.shades, 129, 18, 102, 0, 9) + plaster


def refund():
    return ground(INK) + note(150, 40, 1.4, 6) + note(136, 104, 1.4, -5, WHITE) + arrow("M122 66 Q36 70 44 124 Q50 166 108 162", "M92 146 L110 162 L92 178", CORAL, 9)


def weigh():
    """Both sides are heard before anybody decides."""
    pan = lambda x, y: stroke(f"M{x - 34} {y} L{x} {y - 46} L{x + 34} {y}", INK, 3) + shape(f"M{x - 42} {y} H{x + 42} Q{x + 36} {y + 24} {x} {y + 24} Q{x - 36} {y + 24} {x - 42} {y}Z", INK)
    return ground(CORAL) + stroke("M180 44 V186 M132 190 H228", INK, 10) + stroke("M84 52 L276 52", INK, 9) + dot(180, 40, 12, LIME) + pan(84, 118) + pan(276, 118) + bubble(58, 82, 52, 30, WHITE, "l", 9) + words(68, 92, (32,), INK, 8, 7) + bubble(250, 82, 52, 30, LIME, "r", 9) + words(260, 92, (32,), INK, 8, 7)


# ---------------------------------------------------------------- a company's own creators, and the company
def own():
    return ground(CORAL) + g(38, 28, P.sheet(), .618)


def invite():
    return (ground(MIST) + shape("M70 92 L180 24 L290 92 V194 Q290 202 282 202 H78 Q70 202 70 194Z", INK) + g(102, 34, box(0, 0, 156, 128, WHITE, 10) + face("priya", 78, 42, 26, LIME) + word(42, 82, 72, INK, 10) + box(38, 100, 80, 20, LIME, 6))
            + shape("M70 96 L180 160 L290 96 V194 Q290 202 282 202 H78 Q70 202 70 194Z", CORAL) + stroke("M74 198 L150 144 M286 198 L210 144", INK, 3))


def lists():
    sheet_ = lambda x, y, c, who, on, r: g(x, y, box(0, 0, 190, 118, c, 12) + face(who, 40, 40, 24, on) + word(76, 28, 78, INK if c != INK else WHITE, 10) + word(76, 46, 50, STONE, 8), 1, r)
    return ground(LIME) + sheet_(64, 28, INK, "hafiz", MIST, -8) + sheet_(80, 50, CORAL, "jason", FAIR, -2) + sheet_(94, 76, WHITE, "aisyah", CORAL, 5)


def people():
    return ground(CORAL) + bust("hafiz", 18, 74, .66, cap=LIME) + bust("mei", 212, 74, .66, top=WHITE) + bust("aisyah", 100, 40, .82, scarf=WHITE)


def brands():
    def shop(x, a, b, inside):
        awning = "".join(shape(f"M{x + i * 17} 74 H{x + 17 + i * 17} V96 Q{x + 8.5 + i * 17} 108 {x + i * 17} 96Z", a if i % 2 else b) for i in range(5))
        return box(x + 3, 80, 79, 112, WHITE, 3) + awning + shape(f"M{x} 74 L{x + 8} 48 H{x + 77} L{x + 85} 74Z", a) + inside
    return (ground(MIST) + shape("M0 190 H360 V220 H0Z", INK) + shop(24, INK, LIME, bottle(50, 124, .52)) + shop(138, CORAL, WHITE, g(160, 114, shape("M4 14 H36 L32 74 H8Z", WARM) + shape("M0 4 H40 V16 H0Z", INK) + stroke("M24 -10 L20 8", CORAL, 5)))
            + shop(252, INK, CORAL, g(268, 116, shape("M14 0 L0 14 L8 26 L14 22 V72 H40 V22 L46 26 L54 14 L40 0 Q27 12 14 0Z", LEAF))))


def apps():
    return (ground(INK) + g(30, 48, box(0, 0, 146, 124, WHITE, 12) + box(16, 18, 86, 22, PAPER, 8) + box(46, 50, 84, 34, LIME, 8) + words(56, 60, (60,), INK, 9, 7) + words(56, 72, (40,), INK, 9, 5) + box(16, 96, 114, 14, PAPER, 6))
            + stroke("M176 110 H214", LIME, 9) + shape("M210 88 H232 Q246 88 246 110 Q246 132 232 132 H210Z", LIME) + stroke("M246 100 H262 M246 120 H262", LIME, 8) + g(262, 48, box(0, 0, 72, 124, CORAL, 12) + dot(12, 52, 5, INK) + dot(12, 72, 5, INK) + chart(26, 34, (20, 34, 52), 10, 4, INK, WHITE, 56)))


def safe():
    return ground(LIME) + lock(108, 32, 1.42) + phone(238, 54, words(16, 34, (28,), INK, 9, 9) + "".join(dot(20 + i * 14, 66, 5, INK if i < 3 else STONE) for i in range(4)) + box(16, 88, 42, 20, LIME, 6), 86, 152, 8, WHITE, CORAL)


# ---------------------------------------------------------------- creators
def join():
    return (ground(CORAL) + phone(118, 14, box(0, 0, 112, 62, LIME, 0) + face("aisyah", 56, 62, 30, WHITE) + word(28, 104, 56, INK, 10) + "".join(box(12 + i * 31, 126, 26, 46, c, 5) for i, c in enumerate((MIST, FAIR, STONE))) + box(12, 178, 88, 40, PAPER, 5), 124, 230)
            + plus(258, 82, 25) + tag(20, 118, .8, -9, WHITE))


def prove():
    badge = "M0 -34 L10 -26 L22 -28 L26 -16 L36 -9 L32 3 L36 15 L25 21 L20 32 L8 30 L-2 37 L-11 29 L-23 30 L-26 18 L-36 10 L-32 -1 L-36 -13 L-25 -19 L-20 -30 L-8 -28Z"
    return ground(INK) + face("mei", 164, 108, 76, CORAL) + g(236, 160, shape(badge, LIME), 1.05) + stroke("M221 160 L232 171 L252 149", INK, 8)


def card(x, y, who, s=1, r=0, on=CORAL, color=WHITE):
    """Any card with a portrait on it. Not anybody's identity card: no arms, no flag, no number."""
    i = next(_n)
    return g(x, y, box(0, 0, 172, 108, color, 11) + word(14, 16, 64, INK, 10) + words(14, 40, (76, 58, 66), STONE, 17, 8) + box(14, 88, 34, 8, LEAF, 4)
             + f'<clipPath id="h{i}"><rect x="106" y="22" width="54" height="66" rx="6"/></clipPath><rect x="106" y="22" width="54" height="66" rx="6" fill="{on}"/><g clip-path="url(#h{i})">{g(133 - 100 * .4, 60 - 92 * .4, PEOPLE[who](), .4)}</g>', s, r)


def ring(x, y, r, lit=lambda a: True, color=LIME, rest=STONE, marks=48, long=.13, w=4):
    """A mark all around for every few degrees: 0 is up. `lit` says which ones have the colour."""
    out = []
    for i in range(marks):
        a = i * 360 / marks
        s, c = math.sin(math.radians(a)), -math.cos(math.radians(a))
        out.append(stroke(f"M{x + r * s:.1f} {y + r * c:.1f} L{x + r * (1 + long) * s:.1f} {y + r * (1 + long) * c:.1f}", color if lit(a) else rest, w))
    return "".join(out)


def updown(a): return min(a, 360 - a) <= 46 or abs(a - 180) <= 46


def identity():
    """A card, and the same face in the circle that asks for a look up and a look down."""
    return (ground(INK) + card(20, 64, "aisyah", .92, -7) + dot(254, 110, 86, INK) + face("aisyah", 254, 110, 62, CORAL) + ring(254, 110, 70, updown, LIME, "#5A554E", 60)
            + stroke("M242 20 L254 9 L266 20", LIME, 6) + stroke("M242 200 L254 211 L266 200", LIME, 6))


def profile():
    return (ground(LIME) + box(44, 30, 176, 160, WHITE, 14) + face("priya", 92, 78, 32, CORAL) + word(136, 62, 62, INK, 10) + word(136, 80, 42, STONE, 8) + "".join(box(62 + i * 48, 128, 40, 14, c, 7) for i, c in enumerate((INK, STONE, INK))) + "".join(box(62 + i * 48, 150, 40, 14, c, 7) for i, c in enumerate((STONE, INK, STONE)))
            + tag(202, 92, .96, 10, CORAL))


def offer():
    inside = (word(14, 20, 40, STONE, 7) + box(12, 36, 84, 92, INK, 9) + g(26, 50, stroke("M0 26 V2 H10 Q17 2 17 9 Q17 16 10 16 H0 M10 16 L18 26 M28 26 V2 L38 18 L48 2 V26", LIME, 5)) + word(26, 92, 52, WHITE, 8) + word(26, 106, 34, STONE, 6)
              + box(12, 138, 84, 24, LIME, 7) + word(36, 146, 36, INK, 8) + box(12, 168, 84, 24, PAPER, 7) + word(40, 176, 28, STONE, 8))
    return ground(CORAL) + phone(120, 12, inside, 120, 230) + dot(278, 66, 31, LIME) + stroke("M278 48 V68 L290 76", INK, 6) + bubble(30, 96, 66, 48, WHITE, "r") + heart(51, 108, 1, CORAL)


def secret():
    return (ground(INK) + f'<path d="M0 186 H360 V220 H0Z" fill="{WHITE}" opacity=".12"/>' + shape("M96 186 C102 146 126 132 132 92 C136 52 158 36 180 36 C202 36 224 52 228 92 C234 132 258 146 264 186 Q250 176 238 186 Q224 196 210 186 Q196 176 180 186 Q164 196 150 186 Q136 176 122 186 Q110 194 96 186Z", CORAL)
            + f'<g opacity=".2">{stroke("M150 160 Q156 124 150 96 M206 160 Q200 126 208 92 M178 172 V140", INK, 5)}</g>' + stroke("M168 74 Q168 60 181 60 Q194 60 194 73 Q194 83 181 88 V97", WHITE, 9) + dot(181, 113, 6, WHITE))


def ask():
    return ground(LIME) + face("jason", 74, 148, 42, CORAL) + bubble(112, 30, 116, 104, WHITE, "l", 20) + stroke("M152 66 Q152 48 170 48 Q188 48 188 65 Q188 78 170 84 V93", INK, 11) + dot(170, 112, 7.5, CORAL) + bubble(252, 88, 78, 62, INK, "r", 16) + tick(291, 119, 17, LIME, INK)


def deals():
    card = lambda x, y, draw, r=0, up=False: g(x, y, box(0, 0, 90, 132, WHITE, 11) + post(draw, 18, 14, 54, corner=6) + (box(18, 116, 54, 8, STONE, 4) if not up else box(18, 116, 54, 8, INK, 4)), 1, r)
    return ground(MIST) + card(22, 62, P.kasut) + card(248, 62, P.boba) + card(135, 26, P.serum, 0, True) + tag(196, 146, .82, -7, CORAL) + tick(148, 40, 17, INK, LIME)


def agreement():
    return ground(CORAL) + g(92, 16, box(0, 0, 176, 200, WHITE, 10) + word(22, 22, 84, INK, 12) + words(22, 50, (132, 120, 132, 88)) + box(22, 162, 132, 3, INK, 1) + stroke("M34 152 C42 126 54 126 52 144 C50 160 62 150 68 138 C74 126 82 134 78 146 C76 156 92 146 104 138", INK, 5), 1, -2) + pencil(222, 150, 30, 1.05, LIME)


def steps():
    out = ground(LIME) + stroke("M54 160 C96 160 96 60 138 60 C180 60 180 160 222 160 C264 160 264 72 306 66", INK, 7)
    for i, (x, y) in enumerate(((54, 160), (138, 60), (222, 160))):
        out += tick(x, y, 25, INK, LIME) if i < 2 else dot(x, y, 25, CORAL) + dot(x, y, 9, INK)
    return out + note(258, 38, .8, 4, WHITE)


def publish():
    return (ground(MIST) + phone(60, 14, post(P.bunga, 0, 0, 92, corner=0), h=230) + dot(216, 78, 38, INK) + arrow("M216 98 V60", "M200 74 L216 58 L232 74", LIME, 9)
            + box(178, 140, 150, 44, WHITE, 10) + stroke("M196 168 L208 156 M194 160 L190 164 M210 164 L214 160", INK, 5) + word(224, 150, 88, INK, 8) + word(224, 165, 56, STONE, 8))


def insights():
    return (ground(CORAL) + phone(128, 14, word(14, 18, 44, INK, 9) + chart(12, 34, (22, 36, 30, 54), 13, 5, STONE, LIME, 58) + words(14, 110, (30, 38, 26, 34), INK, 18, 7) + "".join(word(62, 110 + i * 18, 16, STONE, 7) for i in range(4)), h=230)
            + stroke("M92 60 V36 H116 M268 60 V36 H244 M92 164 V188 H116 M268 164 V188 H244", INK, 9) + dot(304, 110, 24, INK) + stroke("M294 110 A10 10 0 1 0 314 110 A10 10 0 1 0 294 110", LIME, 5) + tick(54, 110, 24, LIME, INK))


def code():
    return ground(INK) + phone(42, 14, post(P.kasut, 0, 0, 92, corner=0), h=230) + g(168, 72, '<path d="M0 10 Q0 0 10 0 H152 Q162 0 162 10 V26 A14 14 0 0 0 162 54 V70 Q162 80 152 80 H10 Q0 80 0 70 V54 A14 14 0 0 0 0 26Z" fill="{l}"/>'.format(l=LIME) + "".join(box(26 + i * 29, 28, 20, 24, INK, 5) for i in range(4)), 1, -6) + stroke("M186 176 H316", CORAL, 9)


def bank():
    return (ground(MIST) + g(44, 54, box(0, 0, 186, 118, INK, 13) + box(20, 24, 36, 26, LIME, 6) + "".join(box(20 + i * 42, 70, 32, 9, WHITE if i == 3 else STONE, 4) for i in range(4)) + word(20, 94, 66, STONE, 7), 1, -5)
            + g(222, 74, shape("M52 0 L102 18 V62 Q98 104 52 124 Q6 104 2 62 V18Z", CORAL)) + stroke("M254 134 L269 149 L296 118", WHITE, 11))


def money():
    return (ground(LIME) + g(38, 34, box(0, 0, 140, 150, WHITE, 12) + shape("M0 12 Q0 0 12 0 H128 Q140 0 140 12 V34 H0Z", INK) + dot(38, 17, 5, LIME) + dot(102, 17, 5, LIME) + stroke("M46 72 L58 62 V118 M82 118 M108 62 V118 M108 62 L80 100 H118", INK, 10), 1, -4)
            + note(188, 52, 1.16, 7, INK, LIME) + note(182, 106, 1.16, -4, CORAL, INK))


def install():
    app = lambda x, y, c: box(x, y, 24, 24, c, 7)
    return (ground(CORAL) + phone(120, 14, "".join(app(16 + c * 32, 24 + r * 34, STONE if (r, c) != (1, 1) else LIME) for r in range(3) for c in range(3)) + g(48, 58, shape(LETTER, INK), 24 / 512) + box(16, 176, 88, 30, PAPER, 9), 120, 230)
            + plus(280, 74, 27) + arrow("M76 74 V126", "M58 110 L76 128 L94 110", INK, 9) + stroke("M48 146 H104", INK, 9))


def clip():
    """A video goes to the brand, and the brand puts it up."""
    awning = "".join(shape(f"M{226 + i * 20} 62 H{246 + i * 20} V88 Q{236 + i * 20} 102 {226 + i * 20} 88Z", INK if i % 2 else CORAL) for i in range(5))
    return (ground(LIME) + post(P.serum, 34, 38, 82, -5, 9) + play(80, 122, 21) + arrow("M138 116 H196", "M180 98 L198 116 L180 134", INK, 9)
            + box(232, 70, 88, 132, WHITE, 3) + post(P.serum, 249, 104, 54, 0, 5) + play(276, 157, 13) + awning + shape("M226 62 L236 32 H316 L326 62Z", INK) + shape("M0 200 H360 V220 H0Z", INK))


def sales():
    """What people buy with a creator's own code."""
    ticket = '<path d="M0 10 Q0 0 10 0 H142 Q152 0 152 10 V28 A14 14 0 0 0 152 56 V76 Q152 86 142 86 H10 Q0 86 0 76 V56 A14 14 0 0 0 0 28Z" fill="{l}"/>'.format(l=CORAL)
    return (ground(LIME) + stroke("M70 82 V58 Q70 26 100 26 Q130 26 130 58 V82", INK, 9) + bottle(78, 44, .66) + shape("M40 78 H160 L170 196 Q170 202 164 202 H36 Q30 202 30 196Z", WHITE) + heart(74, 124, 2, CORAL)
            + g(178, 34, ticket + stroke("M58 62 L94 24", INK, 9) + dot(60, 29, 10, INK) + dot(60, 29, 3.600, CORAL) + dot(92, 58, 10, INK) + dot(92, 58, 3.600, CORAL), 1, 7) + note(196, 140, 1, -5, INK, LIME))


# ---------------------------------------------------------------- the team
def day():
    return (ground(LIME) + dot(290, 66, 34, CORAL) + "".join(stroke(f"M{290 + 46 * math.cos(a):.1f} {66 + 46 * math.sin(a):.1f} L{290 + 58 * math.cos(a):.1f} {66 + 58 * math.sin(a):.1f}", CORAL, 7) for a in (math.radians(d) for d in range(0, 360, 45)))
            + box(36, 28, 184, 176, WHITE, 12) + "".join((tick(66, y, 13, INK, LIME) if i < 2 else dot(66, y, 13, PAPER)) + word(92, y - 5, w, INK if i > 1 else STONE, 10) for i, (y, w) in enumerate(((60, 94), (98, 70), (136, 104), (174, 82)))))


def late():
    return (ground(CORAL) + dot(180, 118, 72, INK) + dot(180, 118, 58, WHITE) + stroke("M180 82 V120 L204 136", INK, 9) + dot(180, 119, 7, CORAL) + stroke("M128 60 L112 46 M232 60 L248 46", INK, 13) + g(118, 46, f'<path d="M-24 14 A26 26 0 0 1 14 -22Z" fill="{INK}"/>') + g(242, 46, f'<path d="M24 14 A26 26 0 0 0 -14 -22Z" fill="{INK}"/>')
            + stroke("M62 92 Q50 118 62 146 M298 92 Q310 118 298 146", INK, 8))


def review():
    return ground(MIST) + phone(70, 14, word(14, 18, 44, INK, 9) + words(14, 42, (34, 42, 30, 38, 32, 40), INK, 24, 8) + "".join(word(62, 42 + i * 24, 18, STONE, 8) for i in range(6)), h=230) + lens(224, 96, 48, WHITE, g(224, 96, stroke("M-26 -22 V-2 L-14 -22 V-2", INK, 0) + chart(-34, -34, (18, 32, 26, 48), 13, 5, INK, CORAL, 60)))


def compare():
    """The portrait on a card next to the face of today."""
    return (ground(LIME) + g(40, 38, box(0, 0, 118, 144, WHITE, 12) + box(12, 12, 94, 104, CORAL, 7) + word(12, 124, 58, STONE, 8)) + g(202, 38, box(0, 0, 118, 144, INK, 12) + box(12, 12, 94, 104, WHITE, 7) + word(12, 124, 40, LIME, 8))
            + _half("mei", 52, 50, 94, 104, .74) + _half("mei", 214, 50, 94, 104, .74) + dot(180, 110, 27, INK) + stroke("M169 103 H191 M169 117 H191", LIME, 7))


def _half(who, x, y, w, h, s):
    i = next(_n)
    return f'<clipPath id="h{i}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7"/></clipPath><g clip-path="url(#h{i})">{g(x + w / 2 - 100 * s, y + h * .56 - 96 * s, PEOPLE[who](), s)}</g>'


def keys():
    return ground(INK) + stroke("M126 78 A44 44 0 1 0 170 34", STONE, 9) + key(150, 116, 62, 1.02, LIME, INK) + key(178, 104, 22, 1.02, CORAL, INK) + key(184, 74, -16, 1.02, WHITE, INK)


def settings():
    return ground(CORAL) + box(56, 28, 248, 164, WHITE, 14) + "".join(box(82, y - 4, 196, 8, STONE, 4) + box(82, y - 4, x - 82, 8, INK, 4) + dot(x, y, 14, INK) + dot(x, y, 5.5, LIME) for y, x in ((66, 214), (110, 132), (154, 178)))


def flow():
    ring = lambda x, c: dot(x, 110, 46, c)
    return (ground(MIST) + stroke("M64 110 H296", INK, 8) + ring(64, INK) + ring(180, CORAL) + ring(296, LIME) + bottle(43, 72, .64).replace(INK, WHITE) + post(P.unbox, 158, 71, 44, corner=6)
            + chart(268, 82, (22, 36, 54), 15, 6, INK, WHITE, 54) + shape("M113 99 L130 110 L113 121Z M229 99 L246 110 L229 121Z", INK))


def managed():
    return (ground(LIME) + g(112, 22, box(0, 10, 150, 188, INK, 12) + box(12, 24, 126, 162, WHITE, 6) + box(46, 0, 58, 26, CORAL, 7) + "".join(tick(36, 58 + i * 38, 11, INK if i < 2 else STONE, LIME if i < 2 else WHITE) + word(58, 53 + i * 38, w, INK if i < 2 else STONE, 9) for i, w in enumerate((62, 48, 58))), 1, -3)
            + face("hafiz", 62, 158, 32, CORAL) + face("aisyah", 306, 74, 32, WHITE))


def fresh():
    return (ground(CORAL) + bust("aisyah", 122, 62, .62) + arrow("M92 132 A92 92 0 0 1 252 62", "M254 36 L254 64 L226 66", INK, 10) + arrow("M272 92 A92 92 0 0 1 108 164", "M106 190 L106 162 L134 160", INK, 10) + dot(46, 60, 22, WHITE) + heart(35, 49, .92, CORAL) + dot(318, 158, 22, LIME) + play(319, 158, 14, LIME, INK))


def load():
    return (ground(MIST) + g(44, 26, P.sheet(), .36) + arrow("M224 80 H262 Q276 80 276 94 V104", "M260 92 L276 108 L292 92", INK, 8) + parcel(214, 124, .76, True, CORAL, INK) + face("mei", 90, 172, 26, LIME) + face("jason", 146, 172, 26, FAIR))


def find():
    return ground(LIME) + "".join(face(w, x, y, 25, c) for w, x, y, c in (("hafiz", 48, 56, WHITE), ("mei", 312, 58, FAIR), ("jason", 52, 164, MIST), ("aisyah", 306, 168, WHITE))) + lens(172, 96, 56, CORAL, bust("priya", 112, 42, .6, top=INK), INK, 50, 48)


def reach():
    plane = shape("M0 58 L170 0 L112 132 L78 84Z", WHITE) + shape("M170 0 L78 84 L84 128 L100 106 L78 84Z", STONE) + shape("M170 0 L78 84 L112 132Z", WHITE)
    return ground(CORAL) + g(128, 34, plane, 1.06) + stroke("M44 166 Q74 142 96 152 M40 124 Q72 104 104 116 M92 190 Q112 172 132 174", INK, 7) + dot(306, 166, 24, LIME) + stroke("M316 166 A10 10 0 1 0 306 176 M316 160 V169 Q317 175 322 172 Q326 166 322 157 A18 18 0 1 0 314 180", INK, 4)


def ledger():
    return (ground(LIME) + box(58, 26, 244, 168, WHITE, 10) + shape("M58 36 Q58 26 68 26 H292 Q302 26 302 36 V56 H58Z", LEAF) + "".join(box(58, 84 + i * 28, 244, 2, STONE, 1) for i in range(4)) + "".join(box(x, 56, 2, 138, STONE, 1) for x in (132, 216))
            + "".join(word(74, 66 + i * 28, w, INK, 8) + word(148, 66 + i * 28, 44, STONE, 8) + word(232, 66 + i * 28, 52, INK if i < 4 else CORAL, 8) for i, w in enumerate((40, 32, 44, 36, 28))) + dot(304, 176, 30, INK) + stroke("M316 162 H292 L306 176 L292 190 H316", LIME, 6))


def practice():
    return (ground(CORAL) + g(80, 40, box(0, 40, 200, 118, INK, 12) + shape("M0 40 L6 12 L200 -14 V14Z", WHITE) + "".join(shape(f"M{16 + i * 48} {36 - i * 6.4:.1f} L{36 + i * 48} {8 - i * 6.4:.1f} H{58 + i * 48} L{38 + i * 48} {33 - i * 6.4:.1f}Z", INK) for i in range(4))
                               + stroke("M126 82 A30 30 0 1 0 132 110", LIME, 9) + stroke("M130 64 V84 H110", LIME, 9)))


def shield():
    return ground(INK) + g(122, 20, shape("M58 0 L116 20 V84 Q112 146 58 178 Q4 146 0 84 V20Z", LIME) + f'<path d="M58 0 L116 20 V84 Q112 146 58 178Z" fill="{LEAF}" opacity=".28"/>') + lock(148, 66, .72, INK, LIME, INK)


def locked():
    """A card and a face that nobody opens without the key."""
    return ground(CORAL) + card(34, 50, "mei", 1.16, -5, LIME) + dot(262, 122, 78, CORAL) + lock(204, 56, 1.24, INK, LIME, INK)


def tools():
    return (ground(LIME) + stroke("M136 74 V54 Q136 40 150 40 H210 Q224 40 224 54 V74", INK, 13) + box(62, 72, 236, 116, INK, 14) + box(62, 112, 236, 15, CORAL, 0) + box(160, 98, 40, 42, WHITE, 7) + dot(180, 120, 6, INK)
            + g(96, 66, box(-7, -50, 14, 56, WHITE, 3) + box(-14, -62, 28, 20, STONE, 4), 1, -14) + g(262, 66, box(-6, -44, 12, 50, CORAL, 4) + box(-3, -66, 6, 24, WHITE, 2), 1, 13) + box(62, 72, 236, 20, INK, 8))


def hours():
    return (ground(MIST) + shape("M112 26 H248 V42 H112Z M112 178 H248 V194 H112Z", INK) + shape("M126 42 H234 V60 Q234 88 196 110 Q234 132 234 160 V178 H126 V160 Q126 132 164 110 Q126 88 126 60Z", WHITE) + shape("M142 66 H218 Q210 86 180 102 Q150 86 142 66Z", CORAL) + shape("M138 178 Q142 152 180 142 Q218 152 222 178Z", CORAL) + stroke("M180 104 V140", CORAL, 4)
            + "".join(box(40, 60 + i * 38, w, 18, INK if i == 1 else STONE, 6) for i, w in enumerate((44, 58, 32))) + "".join(box(270, 60 + i * 38, w, 18, LIME if i == 0 else STONE, 6) for i, w in enumerate((52, 34, 48))))


def sees():
    return ground(CORAL) + eye(104, 110, 1.5) + g(258, 110, stroke("M-60 -4 Q0 50 60 -4", INK, 11) + stroke("M-38 20 L-50 38 M0 32 V54 M38 20 L50 38", INK, 9))


def rows():
    return ground(INK) + "".join(box(60, 26 + i * 44, 240, 34, WHITE if i != 1 else LIME, 8) + word(98, 39 + i * 44, w, INK, 9) + dot(80, 43 + i * 44, 8, c) for i, (w, c) in enumerate(((92, CORAL), (128, INK), (74, STONE), (106, STONE)))) + shape("M286 92 L286 134 L296 125 L303 140 L311 136 L304 122 L317 121Z", WHITE) + shape("M289 99 L289 127 L296 120 L304 135 L307 133 L300 118 L310 118Z", INK)


def showcase():
    """A page about one creator: the photo, the best posts, and what they cost."""
    return (ground(MIST) + box(62, 22, 190, 220, WHITE, 14) + face("aisyah", 104, 66, 28, CORAL) + word(144, 52, 78, INK, 10) + word(144, 71, 50, STONE, 8)
            + post(P.serum, 78, 108, 48) + post(P.lapis, 133, 108, 48) + post(P.shades, 188, 108, 48) + tag(204, 160, 1, -8, LIME))


# Three small ones for the page where somebody shows who they are, 200 by 150 (static/img/art, written by export.py)
SMALL = {
    "who-card": lambda: box(0, 0, 200, 150, MIST, 0) + card(16, 22, "aisyah", .98, -4),
    "who-face": lambda: box(0, 0, 200, 150, INK, 0) + face("aisyah", 100, 75, 41, CORAL) + ring(100, 75, 47, updown, LIME, "#5A554E", 48, .13, 3.2) + stroke("M91 16 L100 8 L109 16 M91 134 L100 142 L109 134", LIME, 4.5),
    "who-done": lambda: box(0, 0, 200, 150, LIME, 0) + face("aisyah", 88, 80, 48, CORAL) + tick(134, 112, 24, INK, LIME),
}


ART = {name: draw for name, draw in list(globals().items()) if callable(draw) and getattr(draw, "__module__", "") == __name__ and draw.__code__.co_argcount == 0}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    for name, draw in ART.items():
        (OUT / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 220">{draw()}</svg>')
    print(len(ART), "drawings")


if __name__ == "__main__":
    main()
