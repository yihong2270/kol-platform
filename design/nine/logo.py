"""Draws the InstaKOL wordmark (Nine's head is the O) and the app icon. Needs fonttools and brotli. Run before export.py."""
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
import nine_parts as N, sys
from pathlib import Path
STATIC=Path(__file__).resolve().parents[2]/"addons/ittify_kol/static"
SRC=str(STATIC/"fonts/bricolage-grotesque-latin-standard-normal.woff2")
f=TTFont(SRC); print({a.axisTag:(a.minValue,a.maxValue) for a in f["fvar"].axes})
def inst(**ax): return instantiateVariableFont(TTFont(SRC),ax)
def run(font,text,x,scale,y,track=0):
    gs=font.getGlyphSet(); cmap=font.getBestCmap(); out=""
    for ch in text:
        g=cmap[ord(ch)]; p=SVGPathPen(gs,ntos=lambda v:f"{v:.1f}".rstrip("0").rstrip(".")); gs[g].draw(TransformPen(p,(scale,0,0,-scale,x,y))); out+=p.getCommands(); x+=gs[g].width*scale+track
    return out,x
def build(color,wght=800,light=600,size=100,face="curious",ring=True):
    a,b=inst(wght=light,wdth=100,opsz=96),inst(wght=wght,wdth=100,opsz=96)
    s=size/1000*(1000/a["head"].unitsPerEm); base=88
    d1,x=run(a,"insta",0,s,base,-1.6)
    d2,x=run(b,"K",x+0.5,s,base,-1)
    r=43 if ring else 37.5; cx=x+r+(2.5 if ring else 1.5); cy=base-(36 if ring else 34.5)   # the O
    hs=0.232 if ring else 0.262
    o=(f'<circle cx="{cx:.1f}" cy="{cy}" r="{r}" fill="#c8f250"/>' if ring else "")+f'<g transform="translate({cx-200*hs:.2f} {cy-(143 if ring else 150)*hs:.2f}) scale({hs})">{N.head(face)}</g>'
    d3,x3=run(b,"L",cx+r+3.5,s,base,0)
    return N.svg(f"-2 4 {x3+3:.0f} 94", f'<path d="{d1}{d2}{d3}" fill="{color}"/>{o}')
if __name__=="__main__":
    for n,c,r in (("logo","#1a1918",False),("logo_light","#ffffff",True)):
        open(STATIC/f"img/{n}.svg","w").write(build(c,ring=r))
    icon=N.svg("0 0 512 512",f'<rect width="512" height="512" rx="116" fill="#c8f250"/><g transform="translate({256-200*1.32:.1f} {262-142*1.32:.1f}) scale(1.32)">{N.head("curious")}</g>')
    open(STATIC/"img/icon.svg","w").write(icon)
