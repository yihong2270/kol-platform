"""Nine, the Catcha cat, as reusable SVG parts (artwork from the "Catcha Group mascot" boards, unchanged)."""
INK, LIME, CORAL, PAPER = "#1a1918", "#c8f250", "#ff6a4d", "#f3f2ee"
EARS = ('<path d="M78 134 L92.5 68 L110 60 L96.5 50 L100 34 Q107 6 130 22 L186 62 Z" fill="#1a1918"/><path d="M322 134 L300 34 Q293 6 270 22 L214 62 Z" fill="#1a1918"/>'
        '<path d="M121 84 L126 42 L150 64 Z" fill="#ff6a4d" stroke="#ff6a4d" stroke-width="5" stroke-linejoin="round"/><path d="M279 84 L274 42 L250 64 Z" fill="#ff6a4d" stroke="#ff6a4d" stroke-width="5" stroke-linejoin="round"/>')
SKULL = ('<path d="M74 186 L52 197 L72 205 L60 218 L106 236 Z M326 186 L348 197 L328 205 L340 218 L294 236 Z" fill="#1a1918"/>'
         '<path d="M200 48 C272 48 330 92 330 164 C330 232 276 268 200 268 C124 268 70 232 70 164 C70 92 128 48 200 48 Z" fill="#1a1918"/>')
CHEEKS = ('<ellipse cx="103" cy="216" rx="15" ry="8.5" fill="#ff7f66" opacity=".9"/><ellipse cx="297" cy="216" rx="15" ry="8.5" fill="#ff7f66" opacity=".9"/>'
          '<path d="M193 197 Q200 193 207 197 L202 204 Q200 206 198 204 Z" fill="#ff6a4d"/>')
def eye(cx, rx=19, dx=0, dy=0):
    x, y = cx + dx, 172 + dy
    return (f'<circle cx="{cx}" cy="172" r="38" fill="#c8f250"/><g class="n-pupil"><ellipse cx="{x}" cy="{y}" rx="{rx}" ry="24" fill="#1a1918"/>'
            f'<circle cx="{x+9}" cy="{y-12}" r="8.5" fill="#fff"/><circle cx="{x-8}" cy="{y+12}" r="4" fill="#fff"/></g>')
def arc(cx, down=False):
    return f'<path d="M{cx-30} {170 if down else 180} Q{cx} {198 if down else 138} {cx+30} {170 if down else 180}" fill="none" stroke="#c8f250" stroke-width="11" stroke-linecap="round"/>'
def line(d): return f'<path d="{d}" fill="none" stroke="#f3f2ee" stroke-width="3.8" stroke-linecap="round" stroke-linejoin="round"/>'
MOUTH = {
    "curious": line("M187 212 Q194 221 200 210 Q206 221 213 212"), "locked": line("M191 216 L209 216"),
    "gotcha": '<path d="M182 210 Q200 206 218 210 Q217 240 200 240 Q183 240 182 210 Z" fill="#f3f2ee"/><path d="M190 229 Q200 220 210 229 Q207 240 200 240 Q193 240 190 229 Z" fill="#ff6a4d"/>',
    "wink": line("M188 213 Q204 224 218 207"),
    "hmm": '<circle cx="205" cy="218" r="6" fill="none" stroke="#f3f2ee" stroke-width="3.8"/>', "backup": line("M184 211 Q200 228 216 211"),
}
MOUTH["sleep"] = MOUTH["curious"]
LIDS = {
    "locked": '<path d="M94 126 L182 126 L182 160 L94 146 Z M306 126 L218 126 L218 160 L306 146 Z" fill="#1a1918"/>',
    "hmm": '<path d="M94 126 L182 126 L182 158 L94 162 Z" fill="#1a1918"/>',
    "backup": '<path d="M94 126 L182 126 L182 158 L94 142 Z M306 126 L218 126 L218 158 L306 142 Z" fill="#1a1918"/><g transform="rotate(-18 250 92)"><rect x="231" y="86" width="38" height="12" rx="6" fill="#f3f2ee"/><rect x="244" y="73" width="12" height="38" rx="6" fill="#f3f2ee"/></g>',
}
def eyes(mood):
    if mood == "gotcha": return arc(138) + arc(262)
    if mood == "sleep": return arc(138, True) + arc(262, True)
    if mood == "wink": return eye(138) + arc(262)
    if mood == "hmm": return eye(138, dx=8, dy=-4) + LIDS["hmm"] + eye(262, dx=8, dy=-7)
    if mood == "locked": return eye(138, 13) + eye(262, 13) + LIDS["locked"]
    if mood == "backup": return eye(138) + eye(262) + LIDS["backup"]
    return eye(138) + eye(262)
def head(mood): return EARS + SKULL + eyes(mood) + CHEEKS + MOUTH[mood]
def live_head():
    """Every mood at once; CSS shows the one named in data-mood."""
    g = lambda cls, body: f'<g class="{cls}">{body}</g>'
    return (EARS + SKULL + g("n-open", eye(138) + eye(262)) + "".join(g(f"n-lid n-{m}", LIDS[m]) for m in ("locked", "hmm", "backup"))
            + g("n-shut n-gotcha", arc(138) + arc(262)) + g("n-shut n-sleep", arc(138, True) + arc(262, True)) + CHEEKS
            + "".join(g(f"n-mouth n-{m}", MOUTH[m]) for m in ("curious", "locked", "gotcha", "hmm", "backup")))
TAIL = '<path class="n-tail" d="M258 342 C306 352 336 322 327 286 C320 261 289 262 286 285 C284 302 303 306 306 292" fill="none" stroke="#1a1918" stroke-width="23" stroke-linecap="round" stroke-linejoin="round"/>'
BODY = (TAIL + '<ellipse cx="146" cy="352" rx="27" ry="12" fill="#1a1918"/><ellipse cx="254" cy="352" rx="27" ry="12" fill="#1a1918"/>'
        '<path d="M160 248 C140 280 126 318 130 342 Q132 358 150 358 L250 358 Q268 358 270 342 C274 318 260 280 240 248 Z" fill="#1a1918"/>'
        '<path d="M178 356 Q177 338 189 338 Q200 338 200 356 Q200 338 211 338 Q223 338 222 356 M132 346 Q146 334 164 344 M268 346 Q254 334 236 344" fill="none" stroke="#4a4642" stroke-width="3.2" stroke-linecap="round"/>'
        '<path d="M158 272 Q200 296 242 272" fill="none" stroke="#ff6a4d" stroke-width="11" stroke-linecap="round"/><circle cx="200" cy="296" r="13.5" fill="#c8f250"/>'
        # the 9 on the tag, drawn so it never depends on a font
        '<path d="M205.2 293 a5 5 0 1 0 -5 5 c3 0 5 -2.2 5 -5 c0 5 -2.4 8.4 -6.4 9.2" fill="none" stroke="#1a1918" stroke-width="2.7" stroke-linecap="round"/>')
PAW = ('<g class="n-paw"><path d="M158 300 Q118 296 104 258" fill="none" stroke="#1a1918" stroke-width="30" stroke-linecap="round"/><g transform="rotate(-18 104 256)"><ellipse cx="104" cy="261" rx="7.5" ry="6" fill="#ff6a4d"/>'
       '<circle cx="95" cy="250" r="3.4" fill="#ff6a4d"/><circle cx="104" cy="246" r="3.4" fill="#ff6a4d"/><circle cx="113" cy="250" r="3.4" fill="#ff6a4d"/></g></g>')
POUNCE_BODY = ('<path d="M150 268 C112 250 76 262 70 228 C66 202 96 194 102 216 C105 230 88 236 84 224" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-linejoin="round" stroke-width="22"/>'
    '<path d="M172 296 Q150 312 130 320 M192 306 Q178 328 164 342" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-width="30"/><path d="M180 286 Q230 276 268 240" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-width="88"/>'
    '<path d="M288 258 Q352 270 408 250 M298 286 Q352 306 398 298" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-width="30"/><circle cx="411" cy="249" r="5.5" fill="#ff6a4d"/><circle cx="401" cy="298" r="5.5" fill="#ff6a4d"/>')
POUNCE_FACE = EARS + SKULL + eye(138, dx=5) + eye(262, dx=5) + '<path d="M94 126 L182 126 L182 154 L94 142 Z M306 126 L218 126 L218 154 L306 142 Z" fill="#1a1918"/>' + CHEEKS + MOUTH["backup"]
SPARKS = '<g class="n-sparks"><path d="M476 196 Q480 224 508 228 Q480 232 476 260 Q472 232 444 228 Q472 224 476 196 Z" fill="#ff6a4d"/><path d="M506 160 Q508 172 520 174 Q508 176 506 188 Q504 176 492 174 Q504 172 506 160 Z" fill="#ff6a4d"/></g>'
SPEED = '<path d="M30 300 L84 290 M18 334 L66 326 M52 368 L96 360" fill="none" stroke="#1a1918" stroke-width="6" stroke-linecap="round" opacity=".28"/>'
POUNCE = SPEED + POUNCE_BODY + f'<g transform="translate(160 14) scale(.8) rotate(-9 200 160)">{POUNCE_FACE}</g>' + SPARKS
LOAF = ('<path d="M388 292 C428 296 442 264 423 251 C408 241 394 256 404 266" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-width="21"/><path d="M150 300 C140 236 190 198 270 198 C352 198 402 236 398 290 Q397 306 380 306 L166 306 Q151 306 150 300 Z" fill="#1a1918"/>'
        '<path d="M176 306 Q176 290 192 290 Q208 290 208 306 M220 306 Q220 290 236 290 Q252 290 252 306" fill="none" stroke="#4a4642" stroke-width="3.2" stroke-linecap="round"/>'
        f'<g transform="translate(34 64) scale(.78)">{head("sleep")}</g>'
        '<g class="n-zz" fill="none" stroke="#1a1918" stroke-linecap="round" stroke-linejoin="round"><path d="M354 132 h16 l-16 18 h16" stroke-width="5" opacity=".45"/><path d="M384 104 h11 l-11 13 h11" stroke-width="4" opacity=".3"/></g>')
def _halo(body, w): return f'<g stroke="#f3f2ee" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round" fill="#f3f2ee">{body}</g>'
def svg(view, body, **kw):
    attrs = "".join(f' {k.replace("_","-")}="{v}"' for k, v in kw.items())
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"{attrs}>{body}</svg>'
VIEW = {"head": "44 4 312 270", "sit": "44 4 312 362", "wave": "44 4 312 362", "pounce": "10 8 516 372", "loaf": "64 70 382 240"}
