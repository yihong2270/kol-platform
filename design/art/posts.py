"""Posts, the way they look in a feed: upright pictures of 90 by 160. What Malaysian creators show, drawn flat in our own colours."""
import math

from people import CORAL, DEEP, FAIR, INK, LEAF, LIME, MIST, PAPER, STONE, WARM, WHITE, PEOPLE


def ground(color): return f'<path d="M0 0H90V160H0Z" fill="{color}"/>'
def play(color=WHITE): return f'<path d="M10 140.5 V152 Q10 153.6 11.4 152.8 L20.6 147.4 Q21.8 146.4 20.6 145.6 L11.4 139.8 Q10 139 10 140.5Z" fill="{color}"/>'
def person(name, size, x, y, **kw): return f'<g transform="translate({x} {y}) scale({size})">{PEOPLE[name](**kw)}</g>'


def tarik():
    """Teh tarik: poured from one mug to the other, as high as the arm allows."""
    mug = lambda x, y, turn, tea: (f'<g transform="translate({x} {y}) rotate({turn})"><path d="M17 -9 C31 -11 31 13 16 10" fill="none" stroke="{STONE}" stroke-width="5"/><path d="M-17 -16 H17 L14 17 Q13.6 20 10 20 H-10 Q-13.6 20 -14 17Z" fill="{WHITE}"/>'
                                   + (f'<path d="M-17 -16 H17 L16.4 -9 H-16.4Z" fill="{WARM}"/>' if tea else "") + f'<path d="M-15.4 0 H15.4 L15 5 H-15Z" fill="{STONE}"/></g>')
    return (ground(INK) + f'<path d="M36 40 C54 42 53 62 52 116" fill="none" stroke="{WARM}" stroke-width="8" stroke-linecap="round"/>'
            + mug(23, 32, 62, False) + mug(52, 122, 0, True) + f'<ellipse cx="52" cy="106" rx="17" ry="4.6" fill="{FAIR}"/>')


def lipstick():
    return (ground(FAIR) + f'<path d="M14 52 Q40 22 76 34" fill="none" stroke="{CORAL}" stroke-width="15" stroke-linecap="round" opacity=".92"/>'
            f'<path d="M36 92 V66 Q36 58 45 54 L54 50 V92Z" fill="{CORAL}"/><path d="M33 90 H57 V106 H33Z" fill="{STONE}"/><path d="M29 104 H61 V142 Q61 146 57 146 H33 Q29 146 29 142Z" fill="{INK}"/><path d="M29 113 H61 V117 H29Z" fill="{LIME}"/>')


def lapis():
    """Kuih lapis, steamed one layer at a time."""
    colors, rows = [LEAF, WHITE, FAIR, CORAL, FAIR, WHITE, LIME, WHITE], ""
    for i, c in enumerate(colors):
        rows += f'<path d="M0 {i * 7} H46 V{i * 7 + 7.4} H0Z" fill="{c}"/>'
    slab = lambda x, y, turn: f'<g transform="translate({x} {y}) rotate({turn})"><path d="M0 0 L9 -9 H55 L46 0Z" fill="{MIST}"/><path d="M46 0 L55 -9 V47 L46 56Z" fill="{LEAF}"/>{rows}</g>'
    return ground(CORAL) + f'<path d="M-10 128 C20 104 66 104 104 124 C70 146 18 148 -10 128Z" fill="{LEAF}"/><path d="M-6 128 C30 122 62 120 100 124" fill="none" stroke="{LIME}" stroke-width="2" opacity=".6"/>' + slab(16, 72, 0) + slab(27, 26, -8)


def boba():
    pearls = "".join(f'<circle cx="{x}" cy="{y}" r="4.6" fill="{INK}"/>' for x, y in ((36, 128), (46, 131), (55, 127), (40, 119), (51, 118)))
    return (ground(MIST) + f'<path d="M56 18 L49 74" stroke="{CORAL}" stroke-width="7" stroke-linecap="round"/><path d="M23 58 H67 L61 136 Q60.4 142 54 142 H36 Q29.6 142 29 136Z" fill="{WHITE}"/>'
            f'<path d="M24.6 78 H65.4 L61 136 Q60.4 142 54 142 H36 Q29.6 142 29 136Z" fill="{WARM}"/>{pearls}<path d="M25 57 C25 43 34 37 45 37 C56 37 65 43 65 57Z" fill="{WHITE}" opacity=".75"/><path d="M19 55 H71 Q74 55 74 58.500 Q74 62 71 62 H19 Q16 62 16 58.500 Q16 55 19 55Z" fill="{INK}"/>')


def durian():
    n, points, inner = 26, [], ""
    for i in range(n * 2):
        a, r = math.pi * i / n, 1 if i % 2 else 1.2
        points.append(f"{45 + 27 * r * math.cos(a):.1f} {84 + 34 * r * math.sin(a):.1f}")
    for row, (y, xs) in enumerate(((62, (34, 45, 56)), (74, (28, 40, 51, 62)), (86, (25, 36, 47, 58)), (98, (31, 42, 53, 63)), (110, (38, 49)))):
        inner += "".join(f'<path d="M{x - 4.2} {y + 4} L{x} {y - 5} L{x + 4.2} {y + 4}Z"/>' for x in xs)
    return (ground(INK) + f'<path d="M45 50 C45 38 42 32 50 26" fill="none" stroke="{STONE}" stroke-width="6" stroke-linecap="round"/><path d="M{" L".join(points)}Z" fill="{LIME}"/><g fill="{LEAF}">{inner}</g>')


def bunga():
    """Bunga raya, the national flower."""
    petal = f'<path d="M0 0 C-19 -9 -21 -35 -5 -40 C-1 -36 1 -36 5 -40 C21 -35 19 -9 0 0Z" fill="{CORAL}"/><path d="M0 -4 V-24" stroke="{INK}" stroke-width="1.6" opacity=".25" stroke-linecap="round"/>'
    return (ground(FAIR) + f'<path d="M46 86 C44 118 30 128 34 160" fill="none" stroke="{LEAF}" stroke-width="5"/><path d="M38 128 C54 112 72 116 80 126 C66 138 50 138 38 128Z" fill="{LEAF}"/>'
            + "".join(f'<g transform="translate(45 74) rotate({a})">{petal}</g>' for a in range(0, 360, 72)) + f'<circle cx="45" cy="74" r="6" fill="{INK}"/><path d="M45 74 Q56 60 70 58" fill="none" stroke="{LIME}" stroke-width="4" stroke-linecap="round"/>'
            + "".join(f'<circle cx="{x}" cy="{y}" r="2.6" fill="{LIME}"/>' for x, y in ((64, 54), (70, 52), (74, 58), (68, 63))))


def noodles():
    waves = "".join(f'<path d="M20 {y} q6 -7 12 0 t12 0 t12 0 t14 0" fill="none" stroke="{LIME}" stroke-width="5" stroke-linecap="round"/>' for y in (80, 88))
    return (ground(CORAL) + f'<path d="M66 20 L40 84 M78 26 L50 84" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>{waves}<circle cx="34" cy="76" r="10" fill="{WHITE}"/><circle cx="34" cy="76" r="5" fill="{LIME}"/>'
            f'<path d="M12 90 H78 C78 114 64 126 56 128 H34 C26 126 12 114 12 90Z" fill="{WHITE}"/><path d="M14 100 H76 L75 105 H15Z" fill="{INK}"/><path d="M34 128 H56 L58 134 H32Z" fill="{STONE}"/>')


def kasut():
    return (ground(MIST) + f'<path d="M-4 124 H94 V160 H-4Z" fill="{STONE}"/><path d="M11 112 V84 Q11 76 19 78 Q28 81 34 70 Q36 66 41 69 L56 86 Q62 92 72 93 Q82 95 82 106 V112Z" fill="{CORAL}"/><path d="M36 70 L41 69 L56 86 L50 91Z" fill="{WHITE}"/>'
            f'<path d="M41 82 L47 76 M46 88 L52 82" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/><path d="M12 96 C28 98 34 88 38 84" fill="none" stroke="{WHITE}" stroke-width="4.500" stroke-linecap="round"/><path d="M8 110 H84 Q87 110 87 114 Q87 124 78 124 H16 Q8 124 8 116Z" fill="{INK}"/><path d="M12 116 H83" stroke="{WHITE}" stroke-width="2.2"/>')


def unbox():
    star = lambda x, y, r, c: f'<path d="M{x} {y - r} Q{x + r * .16} {y - r * .16} {x + r} {y} Q{x + r * .16} {y + r * .16} {x} {y + r} Q{x - r * .16} {y + r * .16} {x - r} {y} Q{x - r * .16} {y - r * .16} {x} {y - r}Z" fill="{c}"/>'
    return (ground(INK) + star(45, 46, 17, LIME) + star(67, 30, 7, CORAL) + star(22, 34, 5.500, WHITE) + f'<path d="M18 92 L4 76 L36 72 L45 88Z M72 92 L86 76 L54 72 L45 88Z" fill="{STONE}"/><path d="M16 90 H74 V134 Q74 138 70 138 H20 Q16 138 16 134Z" fill="{PAPER}"/><path d="M39 90 H51 V138 H39Z" fill="{CORAL}"/>')


def serum():
    return (ground(FAIR) + f'<path d="M45 18 C52 28 55 33 55 38 A10 10 0 0 1 35 38 C35 33 38 28 45 18Z" fill="{LIME}"/><path d="M37 60 H53 V76 H37Z" fill="{INK}"/><path d="M33 72 H57 V82 H33Z" fill="{INK}"/><path d="M27 92 Q27 82 37 82 H53 Q63 82 63 92 V138 Q63 144 57 144 H33 Q27 144 27 138Z" fill="{CORAL}"/><path d="M27 98 H63 V128 H27Z" fill="{INK}"/><path d="M34 108 H56 M34 114 H50" stroke="{WHITE}" stroke-width="2.600" stroke-linecap="round"/>')


def shades():
    return ground(MIST) + person("aisyah", .62, -17, 26, scarf=CORAL, top=INK) + f'<g fill="{INK}"><path d="M25 78 H44 Q44 91 35 91 Q26 91 25 78Z M46 78 H65 Q64 91 55 91 Q46 91 46 78Z M25 77 H65 V80.500 H25Z"/></g>'


def musik():
    return ground(MIST) + person("jason", .62, -17, 30, shirt=CORAL) + f'<path d="M16 92 C14 38 76 38 74 92" fill="none" stroke="{LIME}" stroke-width="6"/><g fill="{INK}"><rect x="10" y="80" width="13" height="24" rx="6"/><rect x="67" y="80" width="13" height="24" rx="6"/></g>'


# In the order a bigger budget brings them in: neighbours never share a ground colour.
POSTS = [tarik, serum, shades, unbox, lapis, boba, bunga, durian, noodles, musik, lipstick, kasut]


def star(live=True):
    """A creator holding up a box. The page writes the product's name on it. 200 by 356, no ground, and a bit of shirt under the edge: on the front page she steps out of her post."""
    finger = lambda x, y, w: f'<rect x="{x}" y="{y}" width="{w}" height="12.5" rx="6.2" fill="{DEEP}"/>'
    hand = "".join(finger(9 + d, 262 + i * 13.5, 27 - d) + finger(164, 262 + i * 13.5, 27 - d) for i, d in enumerate((2, 0, 1, 4)))
    return ('<g transform="translate(-6 26) scale(1.06)">' + PEOPLE["priya"](top=WHITE, ring=LIME, live=live) + '</g>'
            + (f'<path d="M-26 480 C-24 380 -20 312 -8 270 C0 240 14 227 40 224 H160 C186 227 200 240 208 270 C220 312 224 380 226 480Z" fill="{WHITE}"/>' if live else  # her arms run on past the edges of the post
               f'<path d="M0 262 C2 236 14 226 40 224 L34 356 H0Z M200 262 C198 236 186 226 160 224 L166 356 H200Z" fill="{WHITE}"/><path d="M0 286 H200 V356 H0Z" fill="{WHITE}"/>')
            + f'<path d="M22 236 L34 224 H166 L178 236Z" fill="{LEAF}"/><path d="M22 235 H178 V336 Q178 340 174 340 H26 Q22 340 22 336Z" fill="{LIME}"/>{hand}')


def holding():
    """The same creator as a post: the big one in the pile."""
    return f'<path d="M0 0H200V356H0Z" fill="{CORAL}"/>' + star(live=False)


def maker(live=True):
    """A creator with her clapperboard. The page writes her name and her price on it, and shuts it (`.s-clap`). As wide and as high as star(), with the same edges."""
    finger = lambda x, y, w: f'<rect x="{x}" y="{y}" width="{w}" height="12.5" rx="6.2" fill="{FAIR}"/>'
    hand = "".join(finger(9 + d, 266 + i * 13.5, 27 - d) + finger(164, 266 + i * 13.5, 27 - d) for i, d in enumerate((2, 0, 1, 4)))
    stripes = lambda y, high, lean: f'<path d="M22 {y} H178 V{y + high} H22Z" fill="{WHITE}"/><g fill="{INK}">' + "".join(
        f'<path d="M{x} {y} H{min(178, x + 19)} L{max(22, min(178, x + 19 + lean))} {y + high} H{max(22, x + lean)}Z"/>' for x in range(22, 178, 39)) + '</g>'
    sleeve = lambda side: (f'<path d="M{100 - side * 126} 480 C{100 - side * 124} 380 {100 - side * 120} 312 {100 - side * 108} 270 C{100 - side * 100} 240 {100 - side * 86} 227 {100 - side * 60} 224 H100 V480Z" fill="{PAPER}"/>' if live else
                           f'<path d="M{100 - side * 100} 262 C{100 - side * 98} 236 {100 - side * 86} 226 {100 - side * 60} 224 H100 V356 H{100 - side * 100}Z" fill="{PAPER}"/>')
    bands = "".join(f'<path d="M{100 - side * a} {y} Q{100 - side * (a - 30)} {y - 10} {100 - side * (a - 62)} {y + 2}" fill="none" stroke="{INK}" stroke-width="7.4"/>' for side in (1, -1) for a, y in (((107, 268), (115, 298), (120, 328)) if live else ((102, 268), (104, 298), (106, 328))))
    return ('<g transform="translate(-6 26) scale(1.06)">' + PEOPLE["mei"](top=PAPER, live=live) + '</g>' + sleeve(1) + sleeve(-1) + bands
            + f'<path d="M22 246 H178 V336 Q178 340 174 340 H26 Q22 340 22 336Z" fill="{INK}"/><path d="M34 311 H166" stroke="{WHITE}" stroke-width="1.6" opacity=".35"/>' + stripes(234, 13, 9)
            + f'<g class="s-clap">{stripes(219, 13, -9)}<circle cx="29" cy="232" r="3.4" fill="{LIME}"/></g>{hand}')


def filming():
    """The same creator as a post."""
    return f'<path d="M0 0H200V356H0Z" fill="{LIME}"/>' + maker(live=False)


def box():
    """What a brand brings: a parcel with the product coming out of it. 200 by 240, on the page's own colour."""
    return (f'<path d="M84 8 H116 V36 H84Z" fill="{INK}"/><path d="M76 30 H124 V48 H76Z" fill="{INK}"/><path d="M62 66 Q62 48 80 48 H120 Q138 48 138 66 V190 H62Z" fill="{CORAL}"/><path d="M62 76 H138 V122 H62Z" fill="{INK}"/>'
            f'<path d="M76 91 H116 M76 106 H102" stroke="{WHITE}" stroke-width="5.500" stroke-linecap="round"/><path d="M28 166 L0 140 L52 134 L78 166Z M172 166 L200 140 L148 134 L122 166Z" fill="{STONE}"/>'
            f'<path d="M24 164 H176 V240 H24Z" fill="{WHITE}"/><path d="M88 164 H112 V240 H88Z" fill="{INK}"/>')


def paw():
    """Nine's arm, reaching in from the right to pull something. 300 by 150."""
    arm = lambda color, wide: f'<path d="M330 104 C240 112 160 78 70 60" fill="none" stroke="{color}" stroke-width="{wide}" stroke-linecap="round"/>'
    return (arm(LIME, 78) + arm(INK, 62)
            + '<path d="M45 45 Q57 47 62 55 M40 60 Q52 60 58 65 M46 76 Q56 73 62 74" fill="none" stroke="#4A4642" stroke-width="3.4" stroke-linecap="round"/>')


def heart(color=CORAL): return f'<path d="M12 21.4 C-1.6 11.700 1.300 0 7.6 0 C10.6 0 12 2.500 12 4 C12 2.500 13.4 0 16.4 0 C22.700 0 25.600 11.700 12 21.4Z" fill="{color}"/>'


def hearts():
    one = lambda x, y, s, c, t: f'<path transform="translate({x} {y}) rotate({t}) scale({s})" d="M0 9 C-14 -1 -11 -13 -4.5 -13 C-1.500 -13 0 -10.500 0 -9 C0 -10.500 1.500 -13 4.500 -13 C11 -13 14 -1 0 9Z" fill="{c}"/>'
    return one(70, 236, 2.1, CORAL, -10) + one(38, 176, 1.3, LIME, 12) + one(84, 138, 1.6, WHITE, 8) + one(48, 92, 1, CORAL, -14) + one(78, 58, .7, LIME, 10) + one(56, 28, .5, WHITE, -6)


def sheet(live=False):
    """Somebody's creator list, awake: a face, their numbers, which way they're going. 460 by 300. `live`: every cell is a part of its own, so they can fly in."""
    import people as P
    count = iter(range(99))
    part = lambda inner: f'<g class="l-cell" style="--i:{next(count)}">{inner}</g>' if live else inner
    lines, rows, faces = "", "", (("aisyah", CORAL), ("hafiz", MIST), ("mei", CORAL), ("priya", LIME))
    for i, (who, ground_) in enumerate(faces):
        y, wide = 58 + i * 60, ((86, 44, 52), (64, 56, 34), (98, 38, 48), (74, 50, 40))[i]
        lines += f'<path d="M0 {y - 1} H460" stroke="{STONE}" stroke-width="1.6" opacity=".6"/>'
        trend = (f'M386 {y + 42} L402 {y + 27} L411 {y + 34} L428 {y + 17}', LEAF) if i != 1 else (f'M386 {y + 24} L401 {y + 31} L411 {y + 27} L428 {y + 36}', CORAL)
        rows += (part(f'<clipPath id="f{i}"><circle cx="42" cy="{y + 30}" r="22"/></clipPath><circle cx="42" cy="{y + 30}" r="22" fill="{ground_}"/><g clip-path="url(#f{i})"><g transform="translate(14 {y + 5}) scale(.28)">{P.PEOPLE[who]()}</g></g>')
                 + part(f'<rect x="82" y="{y + 23}" width="{wide[0]}" height="13" rx="4" fill="{INK}"/>') + part(f'<rect x="208" y="{y + 23}" width="{wide[1]}" height="13" rx="4" fill="{STONE}"/>')
                 + part(f'<rect x="298" y="{y + 23}" width="{wide[2]}" height="13" rx="4" fill="{STONE}"/>')
                 + f'<path class="l-trend" pathLength="1" d="{trend[0]}" fill="none" stroke="{trend[1]}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'.replace(' class="l-trend" pathLength="1"', "" if not live else ' class="l-trend" pathLength="1"'))
    return (f'<path d="M0 14 Q0 0 14 0 H446 Q460 0 460 14 V298 H0Z" fill="{WHITE}"/><path d="M0 14 Q0 0 14 0 H446 Q460 0 460 14 V57 H0Z" fill="{INK}"/>'
            f'<g fill="{WHITE}" opacity=".9"><rect x="82" y="23" width="58" height="11" rx="4"/><rect x="208" y="23" width="40" height="11" rx="4"/><rect x="298" y="23" width="40" height="11" rx="4"/><rect x="386" y="23" width="40" height="11" rx="4"/></g>{lines}{rows}')
