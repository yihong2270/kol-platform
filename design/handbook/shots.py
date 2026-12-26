"""Every picture of a page in the handbooks and on the help pages, taken from the two sample worlds (sample.py says why there are two).

    python3 design/handbook/shots.py [key ...] [--side brand|creator|team] [--url http://localhost:8070] [--rest http://localhost:8072]

`--url` is the server of the brands' world, `--rest` the one for creators and the team.

The server needs TEAM_TWO_STEP=0 and any value for the Stripe, TikHub, TikTok, Meta (INSTAGRAM_CONFIG_ID too) and Google keys, so the pages look the way they do once those are in:
without them Find new says that it isn't connected. With ODOO_QUEUE_JOB_CHANNELS=root:0 nothing calls out. Look at the pictures that changed, and take back those that had no reason to.
Masters go to design/handbook/out/shots (not in git). The small ones the pages use go to static/img/help (brands, creators in three languages) and to
handbook/team (the team's: only somebody who is signed in for the team can open them). A dot is drawn on the page itself, next to what the step is about.
"""
import argparse
import base64
import datetime
import json
import os
import subprocess
import tempfile
from pathlib import Path

import openpyxl
from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1] / "addons/ittify_kol"
MASTERS, PUBLIC, TEAM = HERE / "out/shots", MODULE / "static/img/help", MODULE / "handbook/team"
LANGS = {"en": ("en_US", "en-GB"), "ms": ("ms_MY", "ms-MY"), "zh": ("zh_CN", "zh-CN")}
SHOTS = {"brand": [], "creator": [], "team": []}


def shot(side, key, who, url, first=None, last=None, **more):
    SHOTS[side].append({"key": key, "who": who, "url": url, "first": first, "last": last or first, **more})


def brand(key, url, first=None, last=None, who="farah", **more):
    shot("brand", key, who, url, first, last, **more)


def creator(key, who, url, first=None, **more):
    """A phone. `first` is what the screen is scrolled to."""
    shot("creator", key, who, url, first, **more)


def team(key, url, first=None, last=None, who="aina", **more):
    shot("team", key, who, url, first, last, **more)


# ================================================================ brands. Dots: (number, where, which side of it)
brand("b-front", "/brand", view=(1180, 700), who="none", dots=[(1, ".lp-ask input, .lp-form input", "tl"), (2, "t:Get my plan", "tr")])
brand("b-signup", "/brand/signup", view=(960, 700), who="none", fill={"[name=company]": "Lumi Beauty", "[name=name]": "Farah Aziz", "[name=email]": "farah@lumi.my"})
brand("b-login", "/brand/login", view=(960, 640), who="none")
brand("b-home", "/brand", "main h1", "main .kb-main > :last-child", cut=640, dots=[(1, "t:New campaign", "tl"), (2, "t:1 question to answer", "tl")])
NEW = {"[name=product]": "Glow Serum 30ml", "[name=description]": "A vitamin C serum for women 20 to 35 with dull skin. Halal certified, sold on Shopee and in Watsons."}
brand("b-new-1", "/brand/new", ".st-nav, main form.kb-brief", "main form.kb-brief", fill=NEW, dots=[(1, "[name=product]", "tl"), (2, "[name=description]", "tl"), (3, "aside.kb-buy", "tl")])
brand("b-rules", "/brand/new", "main section.is-on details", fill=NEW, open=["section.is-on details"])
NEXT = "aside.kb-buy button.kp-btn-hot"
brand("b-new-2", "/brand/new", "main form.kb-brief", fill=NEW, click=[NEXT], cut=640, hide=["main h1"], dots=[(n, f".kb-shapes label:nth-child({n})", "tl") for n in range(1, 5)])
brand("b-live-1", "/brand/new", "main form.kb-brief", fill=NEW, click=[NEXT, ".kb-shapes label:has([value=live])"], cut=640, hide=["main h1"])
brand("b-clip-1", "/brand/new", "main form.kb-brief", fill=NEW, click=[NEXT, ".kb-shapes label:has([value=clip])"], cut=640, hide=["main h1"])
brand("b-share", "/brand/new", "fieldset:has([name=sales])", "fieldset:has([name=ads])", fill=NEW, click=[NEXT], open=["section.is-on details"])
brand("b-length", "/brand/new", "main section.is-on details", fill=NEW, click=["aside.kb-buy button.kp-btn-hot"], open=["section.is-on details"])
brand("b-deal", "/brand/new", "t:What do you pay for?", "main section.is-on > :last-child", fill=NEW, click=["aside.kb-buy button.kp-btn-hot"], open=["section.is-on details"])
brand("b-new-3", "/brand/new", "main form.kb-brief", fill=NEW, then=[NEXT, "section.is-on label:has-text('Instagram')", "section.is-on label:has-text('TikTok')", ("[name=start_date]", 9), ("[name=end_date]", 20), NEXT], cut=660, hide=["main h1"])
brand("b-from", "/brand/new", "main h1", "details.kw-from", open=["details.kw-from"], fill={"details.kw-from textarea": "https://lumi.my/glow-serum"}, dots=[(1, "details.kw-from textarea", "tl"), (2, "details.kw-from button", "r")])
brand("b-plan", "/brand/c/{plan}", ".kb-two.is-plan", ".kc-group", cut=760, w=1180, hide=[".kb-paybar", ".kc-mine", "#stages"], dots=[(1, "aside.kb-buy h2", "tl"), (2, ".kc-group table tbody tr", "l"), (3, ".kc-group .kb-x, .kc-group [name=remove], .kc-group td:last-child button", "tr"), (4, "aside.kb-buy button", "tr")])
brand("b-pay", "/brand/c/{plan}", "aside#pay", w=1180, hide=[".kb-paybar"])
brand("b-asked", "/brand/c/{plan}", "#asked", dots=[(1, "#asked button", "tl")])
brand("b-choose", "/brand/c/{plan}/choose", "main h1", ".kb-choose section", hide=[".kb-paybar"], dots=[(1, ".is-choose tbody tr:nth-child(1) input", "tr"), (2, ".is-choose tbody tr:nth-child(4) input", "tr")])
brand("b-wish", "/brand/c/{plan}", "#wish", open=["#wish"])
brand("b-cal", "/brand/c/{plan}/calendar", "main h1", ".kc-board", hide=[".kb-paybar"], dots=[(1, "button.kc-bar", "tl"), (2, "button.kc-who", "tr"), (3, ".kc-parts button", "tr")])
brand("b-cal-stage", "/brand/c/{plan}/calendar", ".kc-work", hide=[".kb-paybar"])
brand("b-shapes", "/brand/c/{plan}/calendar", "details:has(.kc-shapes)", open=["details:has(.kc-shapes)"], hide=[".kb-paybar"])
brand("b-offers", "/brand/c/{lip}", ".kb-hello", ".kb-win")
brand("b-answers", "/brand/c/{lip}", "t:Your creators", "table.kb-tab")
brand("b-question", "/brand/c/{lip}", "#questions", fill={"#questions textarea": "Yes, please do! Two shades side by side would look great."}, dots=[(1, "#questions textarea", "tl"), (2, "#questions button", "r")])
brand("b-parcels", "/brand/c/{sun}", "#parcels", dots=[(1, "#parcels a", "tr"), (2, "#parcels input", "tl"), (3, "#parcels button", "tr")])
brand("b-draft", "/brand/c/{sun}", "#drafts", dots=[(1, "#drafts button.kp-btn-hot", "tl"), (2, "#drafts details, #drafts textarea", "tl")])
brand("b-talk", "/brand/c/{sun}/talk/{nurin_1}", "main h1", "main form")
brand("b-talk-all", "/brand/c/{sun}/talk", "main h1", "main .kb-main > :last-child", fill={"main textarea": "The sale starts at midnight. Please add the link in your bio before then."}, dots=[(1, "main textarea", "tl"), (2, "main select", "tl")])
brand("b-scripts", "/brand/c/{sun}/scripts?s=2", "main h1", "main .kb-main > :last-child", script=True)
brand("b-stages", "/brand/c/{sun}", ".kc-mine", "#stages", open=["#stages"])
brand("b-stage", "/brand/c/{sun}", "#stages li", open=["#stages", "#stages li details"])
brand("b-add", "/brand/c/{sun}/add", "main h1", "main .kb-main > :last-child")
brand("b-live", "/brand/c/{sun}", ".kb-now")
brand("b-posts", "/brand/c/{sale}", ".kb-now", "main .kb-main > :last-child", cut=470)
brand("b-creators", "/brand/c/{sun}", ".kc-group")
brand("b-ads", "/brand/c/{sun}", "#ads", open=["#ads details"], dots=[(1, "#ads button", "tr")])
brand("b-clips", "/brand/c/{clips}", "#videos")
brand("b-codes", "/brand/c/{live}", "#sales")
brand("b-sales", "/brand/c/{sale}", "#sales", open=["#sales"])
brand("b-done", "/brand/c/{balm}", ".kb-hello", "table.kb-tab", cut=600)
brand("b-says", "/brand/c/{balm}", "t:What the report says", open=["details:has(form.kp-form)"], up="details")
brand("b-report", "{report}", view=(960, 1100), who="none")
brand("b-problem", "/brand/c/{sun}/problem/{jasmine_2}", "main h1", "main form")
brand("b-problem-2", "/brand/c/{sun}/problem/{nurin_2}", "main h1", "main .kb-main > :last-child")
brand("b-own-add", "/brand/creators", "#add", open=["#add"])
brand("b-own", "/brand/creators", "main h1", "form.ws-list", dots=[(1, "t:Start a campaign", "tl"), (2, "form.ws-list tbody input", "tl")])
brand("b-own-1", "/brand/creators/{own}", "main h1", ".kb-two", open=[".ws-notes"])
brand("b-invite-one", "/brand/creators/{invited}", "main h1", "main .kb-main > :last-child", cut=520)
brand("b-own-new", "/brand/own/new", "main h1", "form.ws-own", fill={"[name=product]": "Raya gift box"}, click=["form.ws-own section.is-on ~ .kp-btn-hot, form.ws-own button.kp-btn-hot", "form.ws-own button.kp-btn-hot"])
brand("b-one", "{page}", view=(1280, 760), dots=[(1, ".kv-grid li", "tl"), (2, ".kv-card h2", "l"), (3, "#do", "l")])
brand("b-one-2", "{book}", "main form.kb-brief", fill=NEW, click=[NEXT], cut=560, hide=["main h1"], dots=[(1, ".kb-makes label", "bl"), (2, ".kb-costs h2", "l")])
brand("b-worked", "/brand/creators/worked", "main h1", "main .kb-main > :last-child", cut=560)
brand("b-list", "{list}", "main h1", "main .kb-main > :last-child")
brand("b-company", "/brand/company", "main h1", "main .kb-main > :last-child", cut=430)
brand("b-invite", "/brand/company", "t:People", "t:Details on your receipts", open=["details:has(input[type=email])"])
brand("b-brands", "/brand/company", "main h1", "main .ws-part", who="mei")
brand("b-brand", "/brand/company/brands/{zelora}", "main h1", "main .kb-main > :last-child", who="mei", open=["main details"])
brand("b-sees", "/brand/company/people/{adam}", "main h1", "main .kb-main > :last-child", who="mei")
brand("b-apps", "/account", "#apps", open=["#apps"])
brand("b-safe", "/account", view=(960, 820))

# ================================================================ creators, on a phone, in three languages. Nothing here may be found by its words
creator("c-front", "none", "/creator")
creator("c-join-1", "none", "/join")
creator("c-join-2", "none", "/join", click=[".st-nav ~ * button.kp-btn-hot, form button.kp-btn-hot"], fill={"[name=link], [name=tiktok], input[inputmode=url]": "https://www.tiktok.com/@alya.glow"}, maybe=True)
creator("c-wait", "new", "/my/kol")
creator("c-home", "nurin", "/my/kol")
creator("c-prove", "offer", "/my/kol/me", "#verify", open=["#verify"])
creator("c-me", "nurin", "/my/kol/me")
creator("c-page", "aisyah", "/my/kol/page")
creator("c-card", "none", "{card}", world="brand")  # the same creator as somebody without a login sees them, from the other world: there the link is made already. What a brand pays is on no picture for creators
creator("c-about", "nurin", "/my/kol/me", "#about", open=["#about"])
creator("c-bank", "nurin", "/my/kol/me", "#payment", open=["#payment"])
creator("c-who", "not_yet", "/my/kol/identity")
for step, words in (("card", "tiara-front"), ("face", "tiara-up"), ("check", "Tiara Zahra|900101-00-0016")):
    creator(f"c-who-{step}", "halfway", "/my/kol/identity", stage=(step, words))
creator("c-numbers", "nurin", "/my/kol/me", "#numbers", open=["#numbers"])
creator("c-offers", "offer", "/my/kol")
creator("c-offer", "offer", "/my/kol/booking/{offer}")
creator("c-offer-2", "offer", "/my/kol/booking/{offer}", "#offer form.kp-form", gap=330, open=["#offer details.kp-decline"])
creator("c-ask", "offer", "/my/kol/booking/{offer}", "#ask", gap=420, open=["#ask details"])
creator("c-yes", "yes", "/my/kol/booking/{yes}")
creator("c-steps", "yes", "/my/kol/booking/{yes}", "ol.kp-steps", gap=90)
creator("c-back", "yes", "/my/kol/booking/{yes}", ".kp-handback", gap=300, open=[".kp-handback"])
creator("c-deals", "dealer", "/my/kol/deals")
creator("c-deal", "dealer", "/my/kol/deals/{plan}")
creator("c-deal-2", "dealer", "/my/kol/deals/{plan}", "form.kp-form", gap=200)
creator("c-asked", "pitcher", "/my/kol/deals")
creator("c-agreement", "aisyah", "/my/kol/agreement/{agreement}")
creator("c-parcel", "parcel", "/my/kol/booking/{parcel}", "#product, .kp-parcel", gap=240)
creator("c-script", "yes", "/my/kol/booking/{yes}/script")
creator("c-draft", "draft", "/my/kol/booking/{draft}", "li.is-now", gap=90)
creator("c-post", "parcel", "/my/kol/booking/{parcel}", "li.is-now", gap=90)
creator("c-insights", "nurin", "/my/kol/booking/{nurin_1}", "li.is-now", gap=90)
creator("c-where", "nurin", "/my/kol/booking/{nurin_1}", "li.is-now details.kp-help", gap=110, open=["li.is-now details.kp-help"])
creator("c-live", "goes_live", "/my/kol/booking/{goes_live}", "ol.kp-steps", gap=90)
creator("c-clip", "film", "/my/kol/booking/{film}", "ol.kp-steps", gap=90)
creator("c-code", "seller", "/my/kol/booking/{seller}", "#sales", gap=200)
creator("c-ads", "nurin", "/my/kol/booking/{nurin_2}", "#ads{nurin_2}", gap=90, open=["#s{nurin_2}"])
creator("c-money", "nurin", "/my/kol/money")
creator("c-talk", "nurin", "/my/kol/booking/{nurin_1}/talk")
creator("c-problem", "nurin", "/my/kol/booking/{nurin_2}/problem")
creator("c-report", "yes", "/my/kol/booking/{yes}/problem")
creator("c-safe", "yes", "/account")
creator("c-phone", "nurin", "/my/kol/me", "#phone", open=["#phone"], gap=200)
creator("c-shared", "parcel", "/my/kol/shared?text=https://www.xiaohongshu.com/explore/6582a1b2000000003a0123ab", "li.is-now", gap=90)

# ================================================================ the team. No picture shows what is added to a creator's fee: these files are in the repository too
team("t-login", "/team/login", view=(960, 620), who="none")
team("t-home", "/app", ".ia-head", ".ia-cols.is-first", dots=[(1, ".ia-cols.is-first a", "l"), (2, "t:New campaign", "tl")])
team("t-board", "/app", ".ia-board")
team("t-queue", "/app/queue/insights_overdue", "main h1", "main form")
team("t-campaigns", "/app/campaigns", "main h1", "main > :last-child", cut=560, hide=["main table tr > :last-child"])
team("t-campaign", "/app/c/{sun}", "main h1", "main > section, main > .ia-block", cut=640)
team("t-posts", "/app/c/{sun}", "#posts", cut=420)
team("t-review", "/app/review", ".ia-desk", dots=[(1, ".ia-desk input[name=views]", "tl"), (2, "t:Approve these numbers", "tl")])
team("t-talk", "/app/c/{sun}/talk/{nurin_1}", "main h1", "main form")
team("t-cases", "/app/cases", "main h1", "main > :last-child")
team("t-case", "/app/cases/{case}", ".ia-head", ".kq-desk", cut=700, hide=[".kq-desk dl"])
team("t-creators", "/app/creators", "main h1", "main > :last-child", cut=560)
team("t-applied", "/app/creators?flag=applied", "main h1", "main > :last-child", cut=560)
team("t-add", "/app/creators/add", "main h1", "main > :last-child")
team("t-creator", "/app/k/{aisyah}", "main h1", ".kv-team", w=1240, dots=[(1, ".kv-face", "tl"), (2, ".kv-nums > :nth-child(1)", "t"), (3, ".kv-nums > :nth-child(2)", "t"), (4, ".kv-grid li", "tl")])
team("t-page", "{page}", view=(1280, 760), who="none")
team("t-identities", "/app/identity", "main h1", "main > :last-child", cut=560)
team("t-identity", "/app/identity/{looking}", ".ia-head", ".ki-desk", cut=880, dots=[(1, ".ki-two", "tl"), (2, ".ki-parts", "tl"), (3, "button[value=pass]", "tl")])
team("t-id-again", "/app/identity/{looking}", "details:has(#id-said)", open=["details:has(#id-said)"], fill={"#id-said": "Take your glasses off, and go where there's light on your face."})
team("t-id-rules", "/app/settings", "#identity", who="adm", open=["#identity details"])
team("t-reach", "/app/k/{nadia}", "main .ia-block h2", ".rc-ways", dots=[(1, ".rc-ways form button, .rc-ways button", "tl")])
team("t-find", "/app/find", "main h1", "main > :last-child")
team("t-lists", "/app/lists/{roster}", "main h1", "main > :last-child")
team("t-new", "/app/campaigns/new", "main h1", "main > :last-child", cut=760)
team("t-brands", "/app/brands", "main h1", "main > :last-child")
team("t-topay", "/app/payouts", ".ia-tabs", ".ia-stickybar", dots=[(1, "t:Make a payment run", "tl")])
team("t-run", "/app/payouts/{run}", ".ia-head", "form.ia-block", who="adm")
team("t-tracking", "/app/tracking", "main h1", "main .ia-scroll", cut=560, w=1320)
team("t-practice", "/app/practice", "main h1", "main > :last-child", cut=560)
team("t-company", "/app/settings", "#company", who="adm", open=["#company details"])
team("t-people", "/app/settings", "#team", who="adm", open=["#team details"])
team("t-services", "/app/settings", "#connections", who="adm", open=["#connections details"], cut=620)
team("t-security", "/app/security", "main h1", "main > :last-child", who="adm", cut=560)
MONEY = [".ia-totals", *(f"#sheet table tr > :nth-child({n})" for n in (4, 5, 6))]
team("t-crew", "/app/c/{sun}", "#sheet h2", "#sheet table", cut=470, hide=MONEY)
team("t-drafts", "/app/c/{sun}", "#drafts")
team("t-msgs", "/app/c/{sun}/talk", "main h1", "main > :last-child", cut=430)
team("t-off", "/app/c/{sun}", "details:has(button[value=cancel])", open=["details:has(button[value=cancel])"])
team("t-rank", "/app/creators?campaign={raya}", "main h1", "main > :last-child", cut=520, hide=["main table tr > :nth-child(8)", ".ia-stickybar"])
team("t-client", "{client}", ".kr-client", ".kr-people", who="none", w=960, cut=640)
team("t-answer", "/app/c/{raya}", ".ia-head", ".ia-next")
team("t-check", "/app/k/{applied}", "main h1", ".kv-team")
team("t-brand", "/app/brands/{brand}", "main h1", "main > :last-child", cut=520)
team("t-missing", "/app/payouts", ".ia-stuck", open=[".ia-stuck"])
team("t-books", "/app/payouts", "section:has(form[action*=sales])")
team("t-numbers", "/app/numbers", "t:Brands that signed up this year", "main > :last-child", cut=560)
team("t-rules", "/app/settings", "details:has(#default_markup)", who="adm", open=["details:has(#default_markup)"], hide=["details:has(#default_markup) summary small", ".kp-field:has(#default_markup)", ".kp-field:has(#sales_kept)"])
team("t-apps", "/account", "#apps", open=["#apps"])
for side_of, address in (("brand", "/brand/c/{practice}"), ("creator", "/app/practice/{practice}/creator"), ("team", "/app/c/{practice}")):  # the same moment, seen three times
    team(f"t-prac-{side_of}", address, view=(960, 720), hide=["#sheet"])
team("t-excel", "/app/payouts/{run}", who="adm", file="/instakol/payments.xlsx?run={run}")  # approves the run, so it's the last one: make the world again before taking t-run


def find(page, where):
    """The handle of the first thing that fits: a selector, or `t:` and how its text begins."""
    if ", t:" in where:  # a selector, or else the words
        first, words = where.split(", t:")
        return find(page, first) or find(page, f"t:{words}")
    if where.startswith("t:"):
        return page.evaluate_handle("""s=>[...document.querySelectorAll('body *')].filter(e=>e.offsetHeight&&(e.innerText||'').trim().startsWith(s)).sort((a,b)=>a.innerText.length-b.innerText.length)[0]||null""", where[2:]).as_element()
    return next((e for e in page.query_selector_all(where) if e.is_visible()), None)


DOT = """([e,n,at])=>{const r=e.getBoundingClientRect(),d=document.createElement('i');d.className='hb-dot';d.textContent=n;const c={tl:[r.left-4,r.top-4],tr:[r.right+4,r.top-4],l:[r.left-18,r.top+r.height/2],r:[r.right+18,r.top+r.height/2],bl:[r.left-4,r.bottom+4],br:[r.right+4,r.bottom+4],t:[r.left+11,r.top-15]}[at];
d.style.cssText=`position:absolute;left:${c[0]+scrollX-15}px;top:${c[1]+scrollY-15}px;width:30px;height:30px;border-radius:50%;background:#1A1918;color:#fff;border:2.5px solid #fff;box-sizing:border-box;font:600 14px/25px "Instrument Sans",sans-serif;text-align:center;z-index:9999;font-style:normal`;document.body.append(d)}"""


# The camera of /my/kol/identity without a camera: a drawn card or face where the film would be, and what the page says at that moment.
STAGE = """async([what,src])=>{const q=s=>document.querySelector('[data-ki] '+s),stage=q('[data-ki-stage]'),still=q('.ki-still'),word=k=>q('[data-w="'+k+'"]').textContent.trim(),title=document.querySelector('.ki-title');
if(title)title.hidden=true;const at={card:0,face:2,check:3}[what];[...q('.ki-bars').children].forEach((b,i)=>{b.className=i<at?'is-done':i===at?'is-now':''});
if(what==='check'){const f=q('[data-ki-check]'),[name,number]=src.split('|');stage.hidden=q('.ki-else').hidden=true;f.hidden=false;f.elements.name.value=name;f.elements.number.value=number;return}
stage.classList.remove('is-ready');stage.classList.add('is-'+what);still.hidden=false;
const s=stage.getBoundingClientRect(),box=(what==='card'?q('.ki-frame'):q('.ki-face')).getBoundingClientRect(),x=box.left-s.left+box.width/2,y=box.top-s.top+box.height/2,pen=still.getContext('2d');
still.width=s.width*3;still.height=s.height*3;const image=await createImageBitmap(new Blob([Uint8Array.from(atob(src),c=>c.charCodeAt(0))],{type:'image/png'}));
pen.scale(3,3);pen.fillStyle=what==='card'?'#B7B0A4':'#CBC6BC';pen.fillRect(0,0,s.width,s.height);
if(what==='card'){const w=box.width*.985,h=w*image.height/image.width;pen.translate(x,y);pen.rotate(-.008);pen.beginPath();pen.roundRect(-w/2,-h/2,w,h,13);pen.clip();pen.drawImage(image,-w/2,-h/2,w,h);
 q('.ki-say').textContent=word('still');document.querySelectorAll('.ki-frame i').forEach(i=>i.classList.add('is-on'));q('[data-ki-take]').hidden=false}
else{const h=box.height*1.6,w=h*image.width/image.height;pen.drawImage(image,x-w/2,y-h*.42,w,h);q('.ki-say').textContent=word('up');
 q('.ki-face svg').querySelectorAll('path').forEach((p,i)=>{const a=i*5,up=Math.min(a,360-a);p.setAttribute('class',Math.abs(a-180)<=48?'is-on':up<=33?'is-now':up<=48?'is-way':'')})}}"""


# addresses on a page are those of the server the picture was taken on: in a handbook they're InstaKOL's
HERE_IS = """()=>{const said=t=>t.replace(/(https?:\\/\\/)?localhost:\\d+/g,(all,scheme)=>(scheme?'https://':'')+'instakol.example'),walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let node,n=0;
while(node=walk.nextNode())if(/localhost:/.test(node.data)){node.data=said(node.data);n++}
document.querySelectorAll('input,textarea').forEach(e=>{if(/localhost:/.test(e.value)){e.value=said(e.value);n++}});return n}"""


def spreadsheet(page, s, base, ids, out):
    """A file, the way a spreadsheet shows it."""
    page.goto(base + s["url"].format(**ids))
    ready = page.query_selector("button:has-text('Approve this run')")
    if ready:
        ready.click()
        page.wait_for_timeout(700)
    with tempfile.TemporaryDirectory() as here:
        here = Path(here)
        answer = page.context.request.get(base + s["file"].format(**ids))
        (here / "file.xlsx").write_bytes(answer.body())
        book = openpyxl.load_workbook(here / "file.xlsx")
        for sheet in book:
            for column, wide in {"A": 5, "B": 13, "D": 17, "F": 15, "G": 12, "H": 16, "J": 13, "K": 16}.items():  # as many as can be read on paper
                sheet.column_dimensions[column].width = wide
            for column in "CEILMNO":
                sheet.column_dimensions[column].hidden = True
            sheet.print_options.gridLines = sheet.print_options.headings = True
            sheet.page_setup.orientation, sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight, sheet.sheet_properties.pageSetUpPr = "landscape", 1, 0, openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
        book.save(here / "file.xlsx")
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", here, here / "file.xlsx"], check=True, capture_output=True)
        subprocess.run(["pdftoppm", "-r", "210", "-f", "1", "-l", "1", "-png", here / "file.pdf", here / "page"], check=True)
        im = Image.open(next(here.glob("page*.png"))).convert("RGB")
    box = ImageOps.invert(im.convert("L")).point(lambda v: 255 if v > 12 else 0).getbbox()
    im.crop((box[0] - 6, box[1] - 6, box[2] + 6, box[3] + 6)).save(out)


def take(page, s, base, ids, lang, out):
    if s.get("file"):
        return spreadsheet(page, s, base, ids, out)
    s = {k: v.format(**ids) if k == "first" and v else [x.format(**ids) for x in v] if k == "open" else v for k, v in s.items()}
    width = (s.get("view") or (s.get("w") or (390 if s["phone"] else 1100 if s["side"] == "team" else 960), 844 if s["phone"] else 900))
    page.set_viewport_size({"width": width[0], "height": width[1]})
    page.goto("about:blank")  # or the same page with another step in its address would stay as it is
    page.goto(base + s["url"].format(**ids))
    page.add_style_tag(content="*{caret-color:transparent!important}.lp-motion{display:none!important}" + ("" if s["phone"] or s.get("view") else ".kp-back{visibility:hidden}") + "".join(f"{h}{{display:none!important}}" for h in s.get("hide", ())))
    page.wait_for_timeout(350)
    for where in s.get("open", ()):
        page.evaluate("s=>document.querySelectorAll(s).forEach(d=>d.open=true)", where)
    for where, words in s.get("fill", {}).items():
        page.fill(where, words)
    for where in s.get("click", ()):
        next(e for e in page.query_selector_all(where) if e.is_visible()).click()
        page.wait_for_timeout(350)
    for what in s.get("then", ()):  # in this order: something to press, or a date to fill in
        if isinstance(what, tuple):
            page.fill(what[0], str(datetime.date.today() + datetime.timedelta(days=what[1])))
        else:
            next(e for e in page.query_selector_all(what) if e.is_visible()).click()
        page.wait_for_timeout(250)
    for where in s.get("open", ()):
        page.evaluate("s=>document.querySelectorAll(s).forEach(d=>d.open=true)", where)
    for where in s.get("shut", ()):
        page.evaluate("s=>document.querySelectorAll(s).forEach(d=>d.open=false)", where)
    if s.get("stage"):
        step, what = s["stage"]
        page.evaluate(STAGE, [step, what if step == "check" else base64.b64encode((HERE / f"out/stills/{what}.png").read_bytes()).decode()])
    page.evaluate("document.activeElement&&document.activeElement.blur()")
    if page.evaluate(HERE_IS):
        print("     its address was changed", flush=True)
    page.mouse.move(0, 0)  # or the last button pressed stays lit
    page.wait_for_timeout(150)
    if s["phone"] and s.get("first") and not s.get("clip"):
        there = find(page, s["first"])
        assert there, f"{s['key']}: no {s['first']}"
        there.evaluate("(e,g)=>scrollTo({top:e.getBoundingClientRect().top+scrollY-g,behavior:'instant'})", s.get("gap", 76))
        page.wait_for_timeout(150)
    for n, where, at in s.get("dots", ()):
        there = find(page, where)
        assert there, f"{s['key']}: nothing for dot {n} ({where})"
        page.evaluate(DOT, [there, n, at])
    if s.get("view") or s["phone"] and not s.get("clip"):
        page.screenshot(path=out)
    else:
        a, b = find(page, s["first"]), find(page, s["last"])
        assert a and b, f"{s['key']}: no {s['first'] if not a else s['last']}"
        if s.get("up"):
            a = b = a.evaluate_handle("(e,s)=>e.closest(s)", s["up"]).as_element()
        r = page.evaluate("""([a,b])=>{const x=a.getBoundingClientRect(),y=b.getBoundingClientRect(),d=[...document.querySelectorAll('.hb-dot')].map(e=>e.getBoundingClientRect());
            const box=[Math.min(x.left,y.left,...d.map(r=>r.left+8)),Math.max(x.right,y.right,...d.map(r=>r.right-8))],all=document.querySelector('main .kb-main, main.ia-main');  // a button at the far end of the first line belongs to it
            if(all){const s=getComputedStyle(all),l=all.getBoundingClientRect().left+parseFloat(s.paddingLeft),w=all.getBoundingClientRect().right-parseFloat(s.paddingRight);if(box[1]-box[0]>.6*(w-l)){box[0]=Math.min(box[0],l);box[1]=Math.max(box[1],w)}}
            return [box[0]+scrollX,Math.min(x.top,y.top)+scrollY,box[1]+scrollX,Math.max(x.bottom,y.bottom)+scrollY]}""", [a, b])
        pad = s.get("pad", 16)
        top, height = max(0, r[1] - pad), min(r[3] - r[1], s.get("cut") or 10_000) + (pad if s.get("cut") else 2 * pad)
        page.screenshot(path=out, full_page=True, clip={"x": max(0, r[0] - pad), "y": top, "width": min(r[2] - r[0] + 2 * pad, width[0] - max(0, r[0] - pad)), "height": height})


def small(master, target, phone):
    im = Image.open(master).convert("RGB")
    wide = 640 if phone else 1500
    if im.width > wide:
        im = im.resize((wide, round(im.height * wide / im.width)), Image.LANCZOS)
    target.parent.mkdir(parents=True, exist_ok=True)
    im.save(target, "WEBP", quality=80, method=6)


def note_sizes():
    """How large every picture is on the page it was taken from: the help pages show it that large, and leave the place for it before it's there."""
    made = {}
    for file in sorted(MASTERS.glob("*.png")):
        with Image.open(file) as im:
            scale = 2.5 if file.stem.startswith("c-") else 2
            made[file.stem] = [round(im.width / scale), round(im.height / scale)]
    (PUBLIC / "sizes.json").write_text(json.dumps(made, separators=(",", ":")))


def main():
    parse = argparse.ArgumentParser()
    parse.add_argument("keys", nargs="*")
    parse.add_argument("--side")
    parse.add_argument("--url", default="http://localhost:8070")
    parse.add_argument("--rest", default="http://localhost:8072")
    parse.add_argument("--lang")
    ask = parse.parse_args()
    failed = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--lang=en-GB"], env={**os.environ, "LANG": "en_GB.UTF-8", "LANGUAGE": "en_GB"})  # days before months in date fields
        for side, shots in SHOTS.items():
            if ask.side and side != ask.side:
                continue
            worlds = {world: (at, json.loads((HERE / f"out/{name}.json").read_text())) for world, at, name in (("brand", ask.url, "ids"), ("rest", ask.rest, "ids-rest"))}
            url, ids = worlds["brand" if side == "brand" else "rest"]
            people = {"none": None, "farah": ("farah@lumi.my", "brand"), "mei": ("mei@northstar.example", "brand"), "aina": ("aina@instakol.example", "team"), "adm": ("admin", "team"), **{k: (v, "creator") for k, v in ids["logins"].items()}}
            phone, wanted = side == "creator", [s for s in shots if not ask.keys or s["key"] in ask.keys]
            langs = [lang for lang in (LANGS if phone else ("en",)) if not ask.lang or lang == ask.lang]
            for who in dict.fromkeys(s["who"] for s in wanted):  # everybody signs in once: InstaKOL stops a computer that does it all the time
                for spoken in ([langs] if people[who] else [[lang] for lang in langs]):
                    context = browser.new_context(device_scale_factor=2.5 if phone else 2, is_mobile=phone, has_touch=phone, reduced_motion="reduce", locale=LANGS[spoken[0]][1], timezone_id="Asia/Kuala_Lumpur",
                                                  user_agent="Mozilla/5.0 Chrome/140 Safari/537.36", viewport={"width": 390 if phone else 960, "height": 844 if phone else 900})
                    context.add_init_script("try{localStorage.clear();sessionStorage.clear()}catch(e){}")  # a brief remembers the step somebody was on
                    page = context.new_page()
                    page.on("dialog", lambda d: d.accept())
                    if people[who]:
                        login, door = people[who]
                        page.goto(f"{url}/{door}/login")
                        page.fill("input[name=login]", login)
                        page.fill("input[name=password]", "admin" if login == "admin" else "demo-pass-1234")
                        page.click("button.btn-primary")
                        page.wait_for_timeout(900)
                        assert "login" not in page.url, f"{login} couldn't sign in"
                    for lang in spoken:
                        if phone:
                            page.goto(f"{url}/my/kol/lang/{LANGS[lang][0]}")
                        for s in (s for s in wanted if s["who"] == who):
                            name = s["key"] + (f".{lang}" if phone else "")
                            out = MASTERS / f"{name}.png"
                            out.parent.mkdir(parents=True, exist_ok=True)
                            try:
                                take(page, {**s, "phone": phone, "side": side}, *(worlds[s["world"]] if s.get("world") else (url, ids)), lang, out)
                                small(out, (TEAM if side == "team" else PUBLIC) / f"{name}.webp", phone)
                                print("ok ", name, Image.open(out).size, flush=True)
                            except Exception as exc:  # noqa: BLE001 (say which, and take the rest)
                                failed.append(name)
                                print("BAD", name, str(exc).split("\n")[0][:200], flush=True)
                    context.close()
        browser.close()
    note_sizes()
    print("All there" if not failed else f"{len(failed)} missing: {' '.join(failed)}")


if __name__ == "__main__":
    main()
