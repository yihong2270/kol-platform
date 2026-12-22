"""Writes the PNG logos and icons, and Nine's portrait. Needs playwright. Run logo.py first.
Artwork: nine_parts.py, taken unchanged from the "Catcha Group mascot" boards."""
import asyncio, nine_parts as N
from playwright.async_api import async_playwright
from pathlib import Path
A=str(Path(__file__).resolve().parents[2]/"addons/ittify_kol/static")+"/"
open(A+"img/nine-head-curious.svg","w").write(N.svg(N.VIEW["head"],N.head("curious")))  # the portrait next to AI-written words
_x,_y,LW,LH=map(float,open(A+"img/logo.svg").read().split('viewBox="')[1].split('"')[0].split()); W=round(1040*LH/LW)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        async def png(svg,w,h,out,bg="transparent",pad=0):
            pg=await b.new_page(viewport={"width":w,"height":h}); t=open(svg).read()
            await pg.set_content(f'<style>body{{margin:0;background:{bg};display:grid;place-items:center;height:100vh}}svg{{width:{w-2*pad}px;height:{h-2*pad}px}}</style>{t}'); await pg.screenshot(path=out,omit_background=True); await pg.close()
        await png(A+"img/logo.svg",1040,W,A+"img/logo.png"); await png(A+"img/logo_light.svg",1040,W,A+"img/logo_light.png")
        await png(A+"img/icon.svg",192,192,A+"img/favicon.png"); await png(A+"img/icon.svg",256,256,A+"description/icon.png")
        await png(A+"img/icon.svg",180,180,A+"img/apple-touch-icon.png")
        await b.close()
asyncio.run(main())
