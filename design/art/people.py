"""The people on InstaKOL's pages: made up, flat, in our own colours. Drawn on 200 by 240, cut off at the bottom by whatever they stand in.
Their skin tones are coral mixed with white or ink, so nothing leaves the palette."""
INK, LIME, CORAL, PAPER, WHITE = "#1A1918", "#C8F250", "#FF6A4D", "#F3F2EE", "#FFFFFF"
LEAF, STONE, MIST = "#6E9B00", "#CBC6BC", "#E4F7AF"
FAIR, WARM, DEEP = "#FFCDBF", "#DE9379", "#8D4B3A"


def cheeks(tone): return f'<g fill="{CORAL}" opacity="{.5 if tone != DEEP else .55}"><ellipse cx="75" cy="112" rx="9" ry="5.5"/><ellipse cx="125" cy="112" rx="9" ry="5.5"/></g>'
def eyes(dx=0, dy=0): return f'<g fill="{INK}"><ellipse cx="{84 + dx}" cy="{95 + dy}" rx="4.6" ry="6"/><ellipse cx="{116 + dx}" cy="{95 + dy}" rx="4.6" ry="6"/></g>'
def smile(color=INK): return f'<path d="M87 117 Q100 129 113 117" fill="none" stroke="{color}" stroke-width="3.8" stroke-linecap="round"/>'
def laugh(): return f'<path d="M84 114 Q100 119 116 114 Q114 135 100 135 Q86 135 84 114Z" fill="{INK}"/><path d="M91 128 Q100 121 109 128 Q106 135 100 135 Q94 135 91 128Z" fill="{CORAL}"/>'
def head(tone): return f'<path d="M60 86 C60 50 78 36 100 36 C122 36 140 50 140 86 C140 124 122 150 100 150 C78 150 60 124 60 86Z" fill="{tone}"/>'
def neck(tone): return f'<path d="M83 136 H117 V178 Q100 194 83 178Z" fill="{tone}"/><path d="M83 146 Q100 160 117 146 V152 Q100 168 83 152Z" fill="{INK}" opacity=".14"/>'
def ears(tone): return f'<g fill="{tone}"><circle cx="59" cy="97" r="8.5"/><circle cx="141" cy="97" r="8.5"/></g>'
def body(color): return f'<path d="M8 240 C8 192 48 174 100 174 C152 174 192 192 192 240Z" fill="{color}"/>'


def aisyah(scarf=WHITE, top=INK):
    return (body(top) + f'<path d="M100 16 C60 16 42 48 42 90 C42 126 38 152 24 190 C58 214 142 214 176 190 C162 152 158 126 158 90 C158 48 140 16 100 16Z" fill="{scarf}"/>'
            f'<path d="M66 90 C66 60 80 48 100 48 C120 48 134 60 134 90 C134 122 119 143 100 143 C81 143 66 122 66 90Z" fill="{WARM}"/>'
            f'<path d="M67 80 C70 58 83 48 100 48 C117 48 130 58 133 80 C122 63 78 63 67 80Z" fill="{INK}"/>'
            f'<path d="M50 152 C84 186 132 178 158 134" fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="round" opacity=".18"/>' + eyes() + cheeks(WARM) + smile())


def jason(shirt=LIME):
    return (body(shirt) + neck(FAIR) + ears(FAIR) + head(FAIR)
            + f'<path d="M56 90 C48 46 74 20 104 22 C138 22 152 48 144 90 C142 76 137 68 131 62 C112 70 88 68 76 56 C70 66 60 72 56 90Z" fill="{INK}"/>'
            + eyes() + cheeks(FAIR) + smile()
            + f'<g fill="none" stroke="{INK}" stroke-width="3.6"><rect x="69" y="83" width="28" height="25" rx="10"/><rect x="103" y="83" width="28" height="25" rx="10"/><path d="M97 93 Q100 90 103 93"/></g>')


def priya(top=WHITE, ring=LIME, live=False):
    """`live`: her hair, head and eyes are parts of their own, for the page that moves them."""
    part = lambda name, inner: f'<g class="s-{name}">{inner}</g>' if live else inner
    return (part("hair", f'<path d="M46 98 C40 42 70 16 100 16 C130 16 160 42 154 98 C154 142 164 170 172 204 C146 214 54 214 28 204 C36 170 46 142 46 98Z" fill="{INK}"/>') + body(top) + neck(DEEP)
            + part("head", ears(DEEP) + head(DEEP) + f'<path d="M100 40 C82 44 68 60 61 96 C50 66 62 28 100 28 C138 28 150 66 139 96 C132 60 118 44 100 40Z" fill="{INK}"/>'
                   + part("eyes", eyes()) + cheeks(DEEP) + laugh() + f'<g fill="{ring}"><circle cx="58" cy="116" r="7.5"/><circle cx="142" cy="116" r="7.5"/></g>'))


def mei(top=PAPER, stripe=INK, live=False):
    """`live`: like priya()."""
    part = lambda name, inner: f'<g class="s-{name}">{inner}</g>' if live else inner
    return (part("hair", f'<path d="M44 102 C38 44 68 16 100 16 C132 16 162 44 156 102 C156 128 153 144 146 154 H54 C47 144 44 128 44 102Z" fill="{INK}"/>') + body(top)
            + f'<g fill="none" stroke="{stripe}" stroke-width="7"><path d="M22 212 Q100 186 178 212"/><path d="M12 234 Q100 206 188 234"/></g>' + neck(FAIR)
            + part("head", head(FAIR) + f'<path d="M58 92 C54 52 74 32 100 32 C126 32 146 52 142 92 C128 80 114 77 100 77 C86 77 72 80 58 92Z" fill="{INK}"/>' + part("eyes", eyes(dy=3)) + cheeks(FAIR) + smile()))


def hafiz(top=INK, cap=LIME):
    return (body(top) + neck(WARM) + ears(WARM) + head(WARM)
            + f'<path d="M61 100 C64 140 80 156 100 156 C120 156 136 140 139 100 C134 116 122 110 100 110 C78 110 66 116 61 100Z" fill="{INK}"/><path d="M86 122 Q100 134 114 122" fill="none" stroke="{WHITE}" stroke-width="4.6" stroke-linecap="round"/>'
            + f'<path d="M54 80 C52 40 74 20 100 20 C126 20 148 40 146 80 C118 70 82 70 54 80Z" fill="{cap}"/><path d="M54 80 C82 70 118 70 146 80 L149 71 C118 60 82 60 51 71Z" fill="{INK}"/><circle cx="100" cy="21" r="5" fill="{INK}"/>' + eyes(dy=-1))


PEOPLE = {"aisyah": aisyah, "jason": jason, "priya": priya, "mei": mei, "hafiz": hafiz}
