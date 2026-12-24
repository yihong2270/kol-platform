"""Writes the PNG logos and icons, Nine's portrait, and the picture WhatsApp shows next to a shared link. Needs playwright. Run logo.py first.
Artwork: nine_parts.py, taken unchanged from the "Catcha Group mascot" boards."""
import asyncio, base64, os, nine_parts as N
from playwright.async_api import async_playwright
from pathlib import Path
from PIL import Image
A=str(Path(__file__).resolve().parents[2]/"addons/ittify_kol/static")+"/"
open(A+"img/nine-head-curious.svg","w").write(N.svg(N.VIEW["head"],N.head("curious")))  # the portrait next to AI-written words
_x,_y,LW,LH=map(float,open(A+"img/logo.svg").read().split('viewBox="')[1].split('"')[0].split()); W=round(1040*LH/LW)
ART=A+"img/art/"
def art(name, style): return f'<div style="position:absolute;{style}">{open(ART+name+".svg").read()}</div>'
def nine(style): return f'<div style="position:absolute;{style}">{N.svg(N.VIEW["sit"], N.BODY + N.head("curious"))}</div>'
# What a link to the front page shows: the pile a budget buys. What a link to the creators' page shows: an offer on a phone. The same drawings as the pages (run design/art/export.py first).
PILE = (art("holding","left:710px;bottom:52px;width:208px;border-radius:16px;overflow:hidden") + '<b style="position:absolute;left:751px;width:126px;bottom:67px;height:104px;display:grid;place-items:center;text-align:center;font:700 26px/1.04 Bricolage;letter-spacing:-.02em">Your<br>product</b>'
        + nine("left:722px;bottom:414px;width:170px") + "".join(art(f"post-{n}",f"left:{x}px;bottom:{y}px;width:101px;border-radius:11px;overflow:hidden") for n,x,y in ((1,930,243),(2,930,52),(9,1043,243),(3,1043,52))))
OFFER = (art("person-mei","left:560px;bottom:-4px;width:350px") + '<div class="phone"><div class="card"><small>New offer</small><b>Glow Serum 30ml</b><strong>RM 1,200</strong><p><i>Accept</i><em>Decline</em></p></div><div class="card"><small>Paid</small><b>RM 950</b></div></div>' + nine("left:986px;bottom:414px;width:150px"))
async def share(b, out, ground, line, picture):
    """1200 by 630, the size every app asks for: a page's first line and its picture."""
    pg=await b.new_page(viewport={"width":1200,"height":630}); logo=open(A+"img/logo.svg").read()
    font=lambda name,file,w: f"@font-face{{font-family:'{name}';src:url(data:font/woff2;base64,{base64.b64encode(open(A+'fonts/'+file,'rb').read()).decode()});font-weight:{w}}}"
    await pg.set_content(f"""<style>{font("Bricolage","bricolage-grotesque-latin-standard-normal.woff2","200 800")}{font("Instrument","instrument-sans-latin-wght-normal.woff2","400 700")}
        *{{margin:0;box-sizing:border-box}} body{{position:relative;width:1200px;height:630px;overflow:hidden;background:{ground};color:#1A1918}} .logo svg{{position:absolute;left:60px;top:54px;height:46px;width:auto}} div>svg{{display:block;width:100%;height:auto}}
        h1{{position:absolute;left:58px;bottom:52px;font:700 104px/.94 Bricolage;letter-spacing:-.045em}}
        .phone{{position:absolute;left:838px;bottom:0;width:316px;height:420px;padding:13px 13px 0;border-radius:36px 36px 0 0;background:#fff;display:grid;gap:11px;align-content:start}} .card{{padding:19px 20px;border-radius:24px;background:#F3F2EE;font:600 20px/1.25 Instrument}} small{{display:block;font:400 17px/1.2 Instrument;color:#67625B}} .card b{{display:block;font-weight:600}} strong{{display:block;margin-top:5px;font:700 40px/1 Bricolage;letter-spacing:-.03em}}
        p{{display:flex;gap:8px;margin-top:17px}} i,em{{padding:13px 0;border-radius:11px;text-align:center;font:600 18px/1.1 Instrument;font-style:normal}} i{{flex:1;background:#1A1918;color:#fff}} em{{padding-inline:15px;color:#67625B}}</style><div class="logo" style="position:static">{logo}</div><h1>{line}</h1>{picture}""")
    await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(300); await pg.screenshot(path=A+"img/"+out); await pg.close()
    Image.open(A+"img/"+out).convert("RGB").quantize(128, dither=Image.Dither.NONE).save(A+"img/"+out)  # a third of the size
async def icons(png):
    """What a phone puts on its home screen. iPhones and Android cut the corners off by themselves: those two are square to the edge."""
    square=A+"img/icon.svg.full"; open(square,"w").write(open(A+"img/icon.svg").read().replace(' rx="112"',""))
    await png(square,180,180,A+"img/apple-touch-icon.png"); await png(square,512,512,A+"img/app-full.png"); os.remove(square)
    for size in (192,512): await png(A+"img/icon.svg",size,size,A+f"img/app-{size}.png")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        async def png(svg,w,h,out,bg="transparent",pad=0):
            pg=await b.new_page(viewport={"width":w,"height":h}); t=open(svg).read()
            await pg.set_content(f'<style>body{{margin:0;background:{bg};display:grid;place-items:center;height:100vh}}svg{{width:{w-2*pad}px;height:{h-2*pad}px}}</style>{t}'); await pg.screenshot(path=out,omit_background=True); await pg.close()
        await png(A+"img/logo.svg",1040,W,A+"img/logo.png"); await png(A+"img/logo_light.svg",1040,W,A+"img/logo_light.png")
        await png(A+"img/icon.svg",192,192,A+"img/favicon.png"); await png(A+"img/icon.svg",256,256,A+"description/icon.png")
        await icons(png)
        await share(b,"share.png","#C8F250","I have<br>a product and<br>a budget.",PILE)
        await share(b,"share_join.png","#FF6A4D","Get paid<br>to post.",OFFER)
        await b.close()
asyncio.run(main())
