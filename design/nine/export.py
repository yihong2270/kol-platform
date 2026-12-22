"""Writes the PNG logos and icons, Nine's portrait, and the picture WhatsApp shows next to a shared link. Needs playwright. Run logo.py first.
Artwork: nine_parts.py, taken unchanged from the "Catcha Group mascot" boards."""
import asyncio, base64, nine_parts as N
from playwright.async_api import async_playwright
from pathlib import Path
from PIL import Image
A=str(Path(__file__).resolve().parents[2]/"addons/ittify_kol/static")+"/"
open(A+"img/nine-head-curious.svg","w").write(N.svg(N.VIEW["head"],N.head("curious")))  # the portrait next to AI-written words
_x,_y,LW,LH=map(float,open(A+"img/logo.svg").read().split('viewBox="')[1].split('"')[0].split()); W=round(1040*LH/LW)
async def share(b, out, line, bars, under):
    """1200 by 630, the size every app asks for: a page's first line, and flat bars under it."""
    pg=await b.new_page(viewport={"width":1200,"height":630}); logo=open(A+"img/logo.svg").read()
    font=lambda name,file,w: f"@font-face{{font-family:'{name}';src:url(data:font/woff2;base64,{base64.b64encode(open(A+'fonts/'+file,'rb').read()).decode()});font-weight:{w}}}"
    row="".join(f'<i style="flex:{n}">{k}</i>' for k,n in bars)
    await pg.set_content(f"""<style>{font("Bricolage","bricolage-grotesque-latin-standard-normal.woff2","200 800")}{font("Instrument","instrument-sans-latin-wght-normal.woff2","400 700")}
        *{{margin:0;box-sizing:border-box}} body{{width:1200px;height:630px;background:#C8F250;color:#1A1918;padding:56px 64px;display:flex;flex-direction:column}} svg{{height:46px;width:auto;align-self:flex-start}}
        h1{{font:700 122px/.96 Bricolage;letter-spacing:-.038em;margin-top:44px}} .bar{{display:flex;gap:8px;margin-top:auto}} i{{height:62px;border-radius:9px;background:#1A1918;color:#fff;font:600 24px/62px Instrument;padding-left:20px}} p{{font:600 30px/1.2 Instrument;margin-top:22px}}</style>
        {logo}<h1>{line}</h1><div class="bar">{row}</div><p>{under}</p>""")
    await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(300); await pg.screenshot(path=A+"img/"+out); await pg.close()
    Image.open(A+"img/"+out).convert("RGB").quantize(64, dither=Image.Dither.NONE).save(A+"img/"+out)  # a third of the size
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        async def png(svg,w,h,out,bg="transparent",pad=0):
            pg=await b.new_page(viewport={"width":w,"height":h}); t=open(svg).read()
            await pg.set_content(f'<style>body{{margin:0;background:{bg};display:grid;place-items:center;height:100vh}}svg{{width:{w-2*pad}px;height:{h-2*pad}px}}</style>{t}'); await pg.screenshot(path=out,omit_background=True); await pg.close()
        await png(A+"img/logo.svg",1040,W,A+"img/logo.png"); await png(A+"img/logo_light.svg",1040,W,A+"img/logo_light.png")
        await png(A+"img/icon.svg",192,192,A+"img/favicon.png"); await png(A+"img/icon.svg",256,256,A+"description/icon.png")
        await png(A+"img/icon.svg",180,180,A+"img/apple-touch-icon.png")
        await share(b,"share.png","I have a product<br>and a budget.",(("A",38),("B",27),("C",19),("D",16)),"See the creators and the price before you pay.")
        await share(b,"share_join.png","Get paid<br>to post.",(("Offer",20),("Post",40),("Insights",22),("Paid",18)),"Set your price once. Offers come to your phone.")
        await b.close()
asyncio.run(main())
