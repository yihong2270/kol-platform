"""Writes Nine's pictures (static/img/nine-*.svg), the inline version that moves (views/nine_templates.xml) and the PNG logos.
Needs playwright. Artwork: nine_parts.py, taken unchanged from the "Catcha Group mascot" boards."""
import asyncio, nine_parts as N
from playwright.async_api import async_playwright
from pathlib import Path
A=str(Path(__file__).resolve().parents[2]/"addons/ittify_kol/static")+"/"
def halo(kind):
    o='fill="#f3f2ee" stroke="#f3f2ee" stroke-linejoin="round" stroke-linecap="round"'
    head=(f'<g {o} stroke-width="24"><path d="M78 134 L100 34 Q107 6 130 22 L186 62 Z M322 134 L300 34 Q293 6 270 22 L214 62 Z"/><path d="M200 48 C272 48 330 92 330 164 C330 232 276 268 200 268 C124 268 70 232 70 164 C70 92 128 48 200 48 Z"/><path d="M74 186 L52 197 L72 205 L60 218 L106 236 Z M326 186 L348 197 L328 205 L340 218 L294 236 Z"/></g>')
    if kind=="pounce":
        l=lambda d,w:f'<path d="{d}" fill="none" stroke="#f3f2ee" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
        return (l("M150 268 C112 250 76 262 70 228 C66 202 96 194 102 216 C105 230 88 236 84 224",42)+l("M172 296 Q150 312 130 320 M192 306 Q178 328 164 342",50)+l("M180 286 Q230 276 268 240",108)
            +l("M288 258 Q352 270 408 250 M298 286 Q352 306 398 298",50)+f'<g transform="translate(160 14) scale(.8) rotate(-9 200 160)">{head}</g>')
    return head
sticker=halo("pounce")+N.POUNCE_BODY+f'<g transform="translate(160 14) scale(.8) rotate(-9 200 160)">{N.POUNCE_FACE}</g>'+N.SPARKS
files={"nine-sit":(N.VIEW["sit"],N.BODY+N.head("curious")),"nine-gotcha":(N.VIEW["sit"],N.BODY+N.head("gotcha")),"nine-wave":(N.VIEW["wave"],N.BODY.replace(N.TAIL,N.TAIL)+N.PAW+N.head("gotcha")),
 "nine-loaf":(N.VIEW["loaf"],N.LOAF),"nine-pounce":(N.VIEW["pounce"],N.POUNCE),"nine-pounce-sticker":("20 0 510 380",sticker),
 **{f"nine-head-{m}":(N.VIEW["head"],N.head(m)) for m in ("curious","locked","gotcha","wink","hmm","backup","sleep")}}
for n,(v,b) in files.items(): open(A+f"img/{n}.svg","w").write(N.svg(v,b))
# inline versions that can move
live={"sit":(N.VIEW["sit"],N.BODY+f'<g class="n-head">{N.live_head()}</g>'),"head":(N.VIEW["head"],N.live_head()),"wave":(N.VIEW["wave"],N.BODY+N.PAW+f'<g class="n-head">{N.live_head()}</g>')}
x='<?xml version="1.0" encoding="utf-8"?>\n<!-- Nine, the Catcha cat, drawn inline so the eyes and mood can move (static/src/portal/nine.js).\n     Generated from the "Catcha Group mascot" boards. Still pictures are in static/img/nine-*.svg. -->\n<odoo>\n'
for n,(v,b) in live.items():
    x+=f'    <template id="nine_{n}" name="Nine: {n}">\n        <svg t-attf-class="nine is-{n} #{{nine_class or \'\'}}" t-att-data-mood="mood or \'curious\'" viewBox="{v}" aria-hidden="true">{b}</svg>\n    </template>\n'
open(A+"../views/nine_templates.xml","w").write(x+"</odoo>\n")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        async def png(svg,w,h,out,bg="transparent",pad=0):
            pg=await b.new_page(viewport={"width":w,"height":h}); t=open(svg).read()
            await pg.set_content(f'<style>body{{margin:0;background:{bg};display:grid;place-items:center;height:100vh}}svg{{width:{w-2*pad}px;height:{h-2*pad}px}}</style>{t}'); await pg.screenshot(path=out,omit_background=True); await pg.close()
        await png(A+"img/logo.svg",1040,184,A+"img/logo.png"); await png(A+"img/logo_light.svg",1060,184,A+"img/logo_light.png")
        await png(A+"img/icon.svg",192,192,A+"img/favicon.png"); await png(A+"img/icon.svg",256,256,A+"description/icon.png")
        await png(A+"img/icon.svg",180,180,A+"img/apple-touch-icon.png")
        await b.close()
asyncio.run(main())
