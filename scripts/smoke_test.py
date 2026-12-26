#!/usr/bin/env python3
"""Walk one managed campaign through the staff app, the creator portal and the client pages, over HTTP.

It creates data, so run it against a TEST database, never the live site:
    python3 scripts/smoke_test.py --url http://localhost:8069 --db test \
        --staff staff@x:pass --manager boss@x:pass --admin admin:admin --kol creator@example.com:pass

Start the server with TEAM_TWO_STEP=0. The creator must have accounts, a rate and payment details. Exits with an error at the first thing that is wrong.
"""
import argparse
import datetime
import html
import html.parser
import io
import json
import re
import sys
import tarfile
import time

import requests
from PIL import Image

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cfc0f01f000500"
                    "01ff5cd2e5a90000000049454e44ae426082")


class Person:
    def __init__(self, base, db, login=None, door="team"):
        self.base, self.s = base, requests.Session()
        self.s.request = self.patient(self.s.request)
        self.s.headers["User-Agent"] = "Mozilla/5.0 (smoke test) Chrome/140 Safari/537.36"
        if not login:
            self.s.get(f"{base}/web/login", params={"db": db})
            return
        user, password = login.split(":", 1)
        self.s.get(f"{base}/web/login", params={"db": db})
        page = self.s.get(f"{base}/{door}/login")
        self.landing = self.s.post(f"{base}/{door}/login", data={
            "csrf_token": self.token(page.text), "login": user, "password": password}).url.replace(base, "")

    @staticmethod
    def patient(ask):
        """This test opens more pages than one visitor may: when the site says "too fast", wait for the next minute and ask again."""
        def request(*args, **kw):
            reply = ask(*args, **kw)
            while reply.status_code == 429:
                time.sleep(61 - time.time() % 60)
                reply = ask("GET", reply.url) if reply.history else ask(*args, **kw)  # what was sent already did its work
            return reply
        return request

    @staticmethod
    def token(text):
        found = re.search(r'name="csrf_token"\s+value="([^"]+)"', text)
        return found.group(1) if found else ""

    def get(self, path, **kw):
        return self.s.get(self.base + path, **kw)

    def post(self, page, path, data=None, files=None):
        token = self.token(self.get(page).text)
        pairs = list(data.items()) if isinstance(data, dict) else list(data or [])
        return self.s.post(self.base + path, data=[("csrf_token", token)] + pairs, files=files)


def flash(response):
    found = re.search(r'class="kp-flash[^"]*"[^>]*>([^<]+)<', response.text)
    return html.unescape(found.group(1).strip()) if found else ""


def words_in(page):
    """What somebody reads on it."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page.text.split('id="main"')[-1])))


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        sys.exit(1)


def other_brand_blocked(base, db, stamp, link):
    rival = Person(base, db)
    rival.post("/brand/signup", "/brand/signup", {"company": f"Rival {stamp}", "name": "R", "email": f"rival{stamp}@example.com", "password": f"pass-{stamp}-z", "terms": "1"})
    r = rival.get(f"/brand/creators/{link}")
    return r.url.endswith("/brand/creators") and "0777" not in r.text


def drawing(page):
    """What the calendar page gives its script: today, the prices, and `state`, which is the calendar as it goes back."""
    return json.loads(re.search(r'id="kc-data">(.*?)</script>', page.text, re.S).group(1))


class Calm(html.parser.HTMLParser):
    """What a page asks of a person before they open anything: its questions, its main (lime) buttons, and the words it explains itself with
    (paragraphs, not the rows of a list). A form in steps is counted step by step."""
    VOID = {"area", "br", "hr", "img", "input", "link", "meta", "col", "source", "path"}

    def __init__(self, text):
        super().__init__()
        self.open, self.asks, self.main, self.step, self.label, self.help, self.words = [], {0: set()}, set(), 0, None, 0, 0
        self.feed(text)

    def handle_starttag(self, tag, pairs):
        a = dict(pairs)
        kind = a.get("class") or ""
        shut = tag == "details" and "open" not in a or tag in ("head", "noscript", "script", "style", "footer") or tag == "header" and "ka-side" not in kind or "kj-trap" in kind or a.get("hidden") is not None or a.get("aria-hidden") == "true"
        if "st-part" in kind.split():
            self.step += 1
            self.asks[self.step] = set()
        folded = self.folded() and not (tag == "summary" and self.open and self.open[-1][0] == "details" and not any(s for _t, s in self.open[:-1]))
        if not folded and not shut:
            if tag in ("input", "select", "textarea") and a.get("name") and a.get("type") not in ("hidden", "submit") and a.get("tabindex") != "-1" and "readonly" not in a:
                self.asks[self.step].add(re.sub(r"\d+", "", a["name"]))
            if "kp-btn-hot" in kind:
                self.label = ""
        if tag not in self.VOID:
            self.open.append((tag, shut))

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                break
        if tag in ("a", "button") and self.label is not None:
            self.main.add(re.sub(r"\d+|\s+", " ", self.label).strip())
            self.label = None

    def folded(self):
        return any(s and "summary" not in [t for t, _s in self.open[i + 1:]] for i, (_t, s) in enumerate(self.open))

    def handle_data(self, data):
        if self.label is not None:
            self.label += data
        if data.strip() and not self.folded():
            tags, count = [t for t, _s in self.open], len(data.split())
            self.words += count
            self.help += count if "p" in tags and not {"table", "ul"} & set(tags) else 0


def calm(name, page, fields=7, help=60, words=0):
    """The rule in CLAUDE.md: one main button, no more than about seven things to fill in at a time, and few words. `words` is the most a whole page may say."""
    seen = Calm(page.text)
    most = max(map(len, seen.asks.values()))
    fine = len(seen.main) <= 1 and most <= fields and seen.help <= help and (not words or seen.words <= words)
    check(f"{name}: one main button, {most} to fill in, {seen.help} words of help, {seen.words} in all", fine, "" if fine else f"{seen.main} {seen.asks}")


def main():
    ap = argparse.ArgumentParser()
    for name in ("url", "db", "staff", "manager", "admin", "kol"):
        ap.add_argument(f"--{name}", required=True)
    args = ap.parse_args()
    base, stamp = args.url.rstrip("/"), str(int(time.time()))
    staff, manager, admin = (Person(base, args.db, getattr(args, n)) for n in ("staff", "manager", "admin"))
    kol = Person(base, args.db, args.kol, "creator")

    def rpc(model, method, *what, **more):
        """Straight to the database as the administrator, for what only an email or a platform could do."""
        return admin.s.post(f"{base}/web/dataset/call_kw/{model}/{method}", json={"jsonrpc": "2.0", "method": "call", "params": {"model": model, "method": method, "args": list(what), "kwargs": more}}).json().get("result")

    print("The look")
    visitor = Person(base, args.db)
    page, theirs = visitor.get("/brand"), visitor.get("/creator")
    styles = [visitor.get(html.unescape(link)).text for link in re.findall(r'<link[^>]+href="([^"]+\.css[^"]*)"', page.text)]
    check("the stylesheet is whole", styles and all("css error" not in s.lower() for s in styles) and any(".kb-tab" in s and ".ia-loaf" in s and ".lm-pick" in s for s in styles), f"{len(styles)} sheets")
    for name, front, own in (("the brands' front page", page, "landing"), ("the creators' front page", theirs, "creators")):
        pictures = set(re.findall(r'/ittify_kol/static/img/art/[a-z0-9-]+\.svg', front.text))
        check(f"{name}: its pictures are there", len(pictures) > 8 and all(visitor.get(p).status_code == 200 for p in pictures), f"{len(pictures)} pictures")
        calm(name, front, words=170)
        film = [visitor.get(html.unescape(src)) for src in re.findall(rf'<script[^>]+src="([^"]+(?:film|{own})\.js[^"]*)"', front.text)]
        check(f"{name}: its film is there", len(film) == 2 and all(f.status_code == 200 for f in film) and "data-lp-film" in front.text)
        check(f"{name}: whoever has animations switched off can play it", 'class="lp-motion" hidden' in front.text)
        who = re.search(r'<nav class="lp-who".*?</nav>', front.text, re.S)
        check(f"{name}: brand or creator, one press apart", who and 'href="/brand"' in who.group(0) and 'href="/creator"' in who.group(0) and who.group(0).count("aria-current") == 1)
    check("and nowhere else", not any(f in visitor.get("/brand/signup").text + visitor.get("/join").text for f in ("film.js", "landing.js", "creators.js")))
    check("creators read theirs in three languages", "Tawaran cari anda." in visitor.get("/creator?lang=ms_MY").text and "想接就接。" in visitor.get("/creator?lang=zh_CN").text and "Offers come to you." in theirs.text)
    phone = {code: Person(base, args.db).get("/creator", headers={"Accept-Language": f"{code},en;q=0.8"}).text for code in ("ms-MY", "zh-TW", "fr-FR")}
    check("and in the language of their phone", "Tawaran cari anda." in phone["ms-MY"] and "想接就接。" in phone["zh-TW"] and "Offers come to you." in phone["fr-FR"])
    malay = {path: [html.unescape(re.sub(r"<[^>]+>", " ", Person(base, args.db).get(path, headers={"Accept-Language": code}).text.partition("<body")[2])).split() for code in ("en", "ms-MY")]
             for path in ("/brand", "/brand/signup", "/brand/login", "/team/login", "/brand/terms", "/brand/nothing-here")}
    check("brands and the team read English, whatever their phone says", all(a == b for a, b in malay.values()), [path for path, (a, b) in malay.items() if a != b])
    form = Person(base, args.db).get("/join?handle=%40mei.eats&price=1500").text
    check("a name and a price typed there go along to the form", 'value="tiktok.com/@mei.eats"' in form and 'value="1,500"' in form)
    check("a creator who is signed in goes to her jobs", kol.get("/creator").url.endswith("/my/kol"), kol.get("/creator").url)
    late = [path for who, path in ((visitor, "/brand"), (visitor, "/creator"), (visitor, "/join"), (visitor, "/brand/signup"), (kol, "/my/kol"), (staff, "/app"))
            for tag in re.findall(r'<script[^>]+src="/ittify_kol/[^>]*>', who.get(path).text.partition("</head>")[2] or "<script src=\"/ittify_kol/no head\">")]
    check("nothing is drawn before the scripts that change it", not late and 'blocking="render"' in page.text, late)
    fonts = set(re.findall(r'url\("?(/ittify_kol/static/fonts/[^")]+)', "".join(styles)))
    check("the fonts are there", len(fonts) == 3 and all(visitor.get(f).status_code == 200 for f in fonts), sorted(fonts))
    for name, path, words in (("choosing a door", "/login", 30), ("the brands' door", "/brand/login", 40), ("the creators' door", "/creator/login", 40), ("the team's door", "/team/login", 30),
                              ("signing up", "/brand/signup?product=Glow+Serum&budget=5000", 60), ("bringing a list", "/brand/signup?then=creators", 50), ("joining, all three steps", "/join", 190)):
        calm(name, visitor.get(path), words=words)

    print("Help")
    doors = {"brand": (visitor, "/brand/help", ""), "creator": (visitor, "/creator/help", "?lang=en_US"), "team": (staff, "/app/help", "")}
    for side, (who, at, lang) in doors.items():
        index = who.get(at + lang)
        there = list(dict.fromkeys(re.findall(rf'href="({at}/[a-z]+)"', index.text)))
        pages = {path: who.get(path + lang) for path in there}
        pictures = {html.unescape(p) for page in pages.values() for p in re.findall(r'<img[^>]+src="([^"]+)"', page.text)}
        broken = [p for p in pictures if who.get(p).status_code != 200]
        check(f"{side}: every subject opens, with all its pictures", len(there) > 20 and all(r.status_code == 200 and "hp-head" in r.text for r in pages.values()) and not broken, (len(there), broken[:5]))
        check(f"{side}: a drawing and a few words for each", index.text.count("/img/help/art/") == len(there) and len(words_in(index).split()) < 6 * len(there) + 40, len(words_in(index).split()))
        found = re.findall(rf'href="({at}/[a-z]+)"', who.get(f"{at}?q=draft").text)
        check(f"{side}: the search finds what fits, without a script", 0 < len(found) < len(there) / 2, len(found))
        check(f"{side}: nothing by that name, back to all of it", who.get(f"{at}/nosuchthing").url.endswith(at))
        book = who.get(f"{at}/handbook.pdf")
        check(f"{side}: all of it as a PDF", book.content[:5] == b"%PDF-" and len(book.content) > 1_000_000, book.url)
    check("creators read it in their own language", "Jawab tawaran" in visitor.get("/creator/help?lang=ms_MY").text and "回复邀约" in visitor.get("/creator/help?lang=zh_CN").text and "Terima kerja ini" in visitor.get("/creator/help/offer?lang=ms_MY").text)
    shared = visitor.get("/creator/help/offer?lang=ms_MY")
    check("a link to it says what it's about, and may be found", 'property="og:title" content="Jawab tawaran | InstaKOL"' in shared.text and "48 jam" in shared.text.split("og:description", 1)[1][:200] and "noindex" not in shared.headers.get("X-Robots-Tag", "") and "noindex" in staff.get("/app/help").headers.get("X-Robots-Tag", ""))
    visitor.get("/creator/help?lang=en_US")
    outside = [path for path in ("/app/help", "/app/help/pay", "/app/help/handbook.pdf", "/app/help/pic/t-topay.webp") for who in (visitor, kol) if (r := who.get(path)).status_code == 200 and "/app/help" in r.url]
    check("the team's part is for the team", not outside and staff.get("/app/help/pic/..%2f..%2fREADME.webp").status_code == 404, outside)
    check("Help leads to the subject of the page", 'href="/creator/help/money"' in kol.get("/my/kol/money").text and 'href="/app/help/campaign"' in staff.get("/app/campaigns").text)
    app = visitor.get("/instakol/app/creator.webmanifest")
    icons = [visitor.get(icon["src"]).status_code for icon in app.json()["icons"]]
    check("a phone can put it on its home screen", app.headers["Content-Type"].startswith("application/manifest+json") and app.json()["start_url"] == "/my/kol" and icons == [200] * 3 and "/instakol/app/creator.webmanifest" in kol.get("/my/kol").text, app.text[:200])
    check("and brands and the team too", all(visitor.get(f"/instakol/app/{d}.webmanifest").json()["start_url"] == s for d, s in (("brand", "/brand"), ("team", "/app"))) and visitor.get("/instakol/app/nobody.webmanifest").status_code == 404)
    shared = kol.get("/my/kol/shared", params={"text": "Look at this https://www.tiktok.com/@someone/video/7301234567890123456"})  # no job waits for a post, one does, or she chooses
    check("a post shared from another app goes to its job", "/my/kol?error=" in shared.url or "/my/kol/booking/" in shared.url or "/my/kol/booking/" in shared.text and "?link=https%3A%2F%2Fwww.tiktok.com" in shared.text, shared.url)
    check("and words without a link go nowhere", "/my/kol?error=" in kol.get("/my/kol/shared", params={"text": "Look at this"}).url)

    print("Where each login lands")
    check("staff", staff.landing.startswith("/app"), staff.landing)
    check("manager", manager.landing.startswith("/app"), manager.landing)
    check("admin", admin.landing.startswith("/app"), admin.landing)
    check("creator", kol.landing.startswith("/my/kol"), kol.landing)
    check("creator can't open the staff app", kol.get("/app/creators").status_code == 404)
    check("staff can't open payouts", staff.get("/app/payouts").url.startswith(f"{base}/app?error"))
    check("staff can't open settings", manager.get("/app/settings").url.startswith(f"{base}/app?error"))
    check("staff are kept out of Odoo", staff.get("/odoo").url.startswith(f"{base}/app"))

    print("Every staff page opens")
    for who, paths in ((staff, ["/app", "/app/campaigns", "/app/campaigns?stage=all", "/app/campaigns/new", "/app/creators",
                                "/app/creators/add", "/app/creators?flag=errors", "/app/review", "/app/queue/not_posted",
                                "/app/queue/insights_overdue", "/app/queue/tracking_errors", "/app/queue/details_missing",
                                "/app/queue/odd_posts", "/app/queue/gone_posts"]),
                       (manager, ["/app/payouts", "/app/payouts?show=paid", "/app/numbers"]), (admin, ["/app/settings", "/app/settings/whatsapp"])):
        for path in paths:
            check(path, who.get(path).status_code == 200)
    check("the numbers, as Excel", manager.get("/app/numbers.xlsx").content[:2] == b"PK")
    check("staff see no margins there", staff.get("/app/numbers").url.startswith(f"{base}/app?error") and staff.get("/app/numbers.xlsx").content[:2] != b"PK")

    print("What people agree to")
    for path, words in (("/brand/terms", "Terms for brands"), ("/creator/terms", "Terms for creators"), ("/creator/terms?lang=ms_MY", "Terma untuk pencipta"), ("/creator/terms?lang=zh_CN", "创作者条款"),
                        ("/privacy", "Privacy notice"), ("/privacy?lang=ms_MY", "Notis privasi"), ("/privacy?lang=zh_CN", "隐私声明")):
        check(path, words in Person(base, args.db).get(path).text and "noindex" not in visitor.get(path).headers.get("X-Robots-Tag", ""))

    print("Load creators")
    csv = ("name,email,phone,ig,niche,languages,rate,instagram_followers,instagram_views\n"
           f"Import {stamp},import{stamp}@example.com,012-3456789,@import{stamp},Beauty,Malay,\"1,200\",52k,18k\n,,,,,,,,\n")
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("roster.csv", io.BytesIO(csv.encode()), "text/csv")})
    check("CSV import", "1 added" in flash(r), flash(r))
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("roster.csv", io.BytesIO(csv.encode()), "text/csv")})
    check("same file again updates", "0 added, 1 updated" in flash(r), flash(r))
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("x.csv", io.BytesIO(b"a,b\n1,2"), "text/csv")})
    check("a file without names is refused", "column names" in flash(r), flash(r))
    head = "name,email,ig,tiktok,xhs,niche,languages,instagram_followers,instagram_views,tiktok_followers,tiktok_views,xhs_followers,xhs_views,rate,rate_platform,rate_format\n"
    for where, kind, rate in (("instagram", "Reel", 420), ("tiktok", "Video", 380), ("xhs", "Note", 300)):  # enough people for a launch, on any database
        crowd = head + "".join(f"Crowd {n} {stamp},crowd{n}x{stamp}@example.com" + f",@crowd{n}x{stamp}" * 3 + ",Beauty,Malay" + f",{9 + n}k,{4 + n}k" * 3 + f",{rate},{where},{kind}\n" for n in range(10))
        r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("crowd.csv", io.BytesIO(crowd.encode()), "text/csv")})
    check("ten more, with a price on each of their platforms", "10 updated" in flash(r), flash(r))
    page = staff.get(f"/app/creators?filtered=1&q=Import {stamp}").text
    imported = re.search(r"/app/k/(\d+)", page).group(1)
    page = staff.get(f"/app/k/{imported}").text
    check("imported creator is bookable", "Brands can book them online" in page)
    check("staff see no IC or bank fields", "IC number" not in page)
    r = staff.post("/app/creators/add", "/app/creators/links", {"links": f"https://www.tiktok.com/@link{stamp}", "source": "ZXKOL"})
    check("pasted link becomes a prospect", f"link{stamp}" in staff.get("/app/creators?stage=prospect").text, flash(r))
    r = staff.post(f"/app/k/{imported}", f"/app/k/{imported}/do", {"action": "invite"})
    check("invite link", "/web/signup" in r.text and "wa.me" in r.text, flash(r))
    r = staff.post(f"/app/k/{imported}", f"/app/k/{imported}/do", {"action": "rate_add", "platform": "tiktok", "content_format": "video", "price": "RM 900"})
    check("add a rate", "RM 900" in r.text, flash(r))

    print("A creator's own page")
    own = f"/app/k/{imported}"
    check("on top of the team's page: what kind of creator it is", "kv-team" in r.text and re.search(r"(?:Nano|Micro|Mid-tier|Macro) creator for \w", r.text), re.findall(r'class="kv-kind">([^<]*)', r.text))
    r = staff.post(own, f"{own}/do", {"action": "page_on"})
    link = (re.search(r'id="page-link"[^>]*value="[^"]*?(/shortlist/creator/[\w-]+)"', r.text) or [0, "/shortlist/creator/none"])[1]
    seen = visitor.get(link)
    check("whoever has the link reads it without a login", seen.status_code == 200 and f"Import {stamp}" in seen.text and "noindex" in seen.text, (link, seen.status_code))
    check("no fee, no email, no way back into the app", not re.search(r"RM ?900|@example\.com|/app/", seen.text) and "argin" not in seen.text)
    pays = re.findall(r"Brands pay (RM [\d,.]+)", words_in(r))
    check("but what a brand pays, the same as the team reads next to the fee, for the account that's there", len(pays) == 2 and pays[0] in words_in(seen) and pays[1] not in words_in(seen) and "RM 900" not in pays, (pays, words_in(seen)[-300:]))
    door = visitor.get(f"/brand/card/{link.rsplit('/', 1)[1]}?book=1")
    check("its button leads a brand to an account first, by name", "/brand/signup?card=" in door.url and "One step to book" in words_in(door) or "One step to book" in door.text, door.url)
    their = rpc("kol.account", "search", [["partner_id", "=", int(imported)], ["platform", "=", "instagram"]])[0]
    up = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    rpc("kol.content", "create", [{"account_id": their, "external_id": f"{kind}{n}x{stamp}", "url": f"https://www.instagram.com/{'reel' if kind == 'reel' else 'p'}/{kind}{n}x{stamp}/", "kind": kind, "caption": f"Raya look {n}", "views": (9_000 + 700 * n) * (kind == "reel"), "likes": 800 + n,
                                   "posted_at": str(up - datetime.timedelta(days=2 * n + 5))[:19]} for kind, many in (("reel", 16), ("photo", 6)) for n in range(many)])
    full = visitor.get(link)
    hangs = lambda page: re.findall(r"<li.*?</li>", (re.findall(r'<ol class="kv-grid.*?</ol>', page.text, re.S) or [""])[0], re.S)  # noqa: E731
    tiles = hangs(full)
    check("then their best Reels and photo posts hang there, and each opens the post itself", len(tiles) == 4 and all(re.search(r'target="_blank" rel="noopener noreferrer" href="https://www\.instagram\.com/', t) for t in tiles) and all(f"{kind}</span></a>" in "".join(tiles) for kind in ("Reel", "Photo")), (len(tiles), tiles[:1]))
    check("the team has the same on top of its page", len(hangs(staff.get(own))) == len(tiles))
    calm("somebody new", seen, words=40)
    calm("somebody with 22 posts", full, words=80)
    check("an address like it opens nothing", visitor.get(link[:-1] + ("a" if link[-1] != "a" else "b")).status_code == 404 and visitor.get("/shortlist/creator/" + "é" * 24).status_code == 404)
    r = staff.post(own, f"{own}/do", {"action": "page_off"})
    check("taken back, it opens nothing either", visitor.get(link).status_code == 404 and "page-link" not in r.text and "page_on" in r.text, flash(r))

    print("The creator's own price card")
    mine = kol.get("/my/kol/page")
    if 'value="off"' in mine.text:
        mine = kol.post("/my/kol/page", "/my/kol/page", {"action": "off"})
    fees = re.findall(r"<dd>(RM [\d,.]+)</dd>", mine.text)
    check("she sees what she gets for each kind of work, and one button for a link", fees and 'value="on"' in mine.text and "Get my link" in mine.text, (fees, mine.url))
    calm("her page before there's a link", mine)
    mine = kol.post("/my/kol/page", "/my/kol/page", {"action": "on"})
    calm("her page", mine)
    card = (re.search(r'id="ko-link"[^>]*value="[^"]*?(/card/[\w-]+)"', mine.text) or [0, "/card/none"])[1]
    seen = visitor.get(card)
    price = lambda page: re.findall(r"<dd>(RM [\d,.]+)</dd>", (re.findall(r'<section class="kv-card">.*?</section>', page.text, re.S) or [""])[0])  # noqa: E731
    check("whoever has it sees the page and what there's a price for, not the prices", seen.status_code == 200 and "See prices" in seen.text and "kv-card" in seen.text and not price(seen), (card, seen.status_code, price(seen)))
    calm("her page for somebody without a login", seen, words=130)
    check("she sees the same, and never what a brand pays", not price(kol.get(card)) and kol.get(card).status_code == 200)
    fresh = Person(base, args.db)
    r = fresh.post(f"/brand/signup?card={card[6:]}", "/brand/signup", {"company": f"Card {stamp}", "name": "Mei Tan", "email": f"card{stamp}@example.com", "password": f"pass-{stamp}-x", "terms": "1", "card": card[6:]})
    check("a brand makes an account there and is back on the page, with prices of its own", r.url.endswith(card) and len(price(r)) == (len(fees) if len(fees) < 8 else 6) and not set(price(r)) & set(fees) and "Book " in r.text, (r.url, price(r), fees))
    calm("her page for a brand", r, words=130)
    r = fresh.get(f"/brand/card/{card[6:]}?book=1")
    check("one press further is a brief about her", "/brand/new?who=" in r.url and "New campaign with" in r.text and 'name="who"' in r.text, r.url)
    calm("that brief", r)
    asked = re.findall(r'name="shape" value="(\w+)"[^>]*>\s*<span>[^<]*?(RM [\d,.]+)', html.unescape(r.text).replace("\xa0", " "))
    check("which asks what she should make, with the prices from her page", [much for _make, much in asked[:len(price(fresh.get(card)))]] == [p.replace("\xa0", " ") for p in price(fresh.get(card))], (asked, price(fresh.get(card))))
    make, much = asked[-1]
    soon = [(datetime.date.today() + datetime.timedelta(days=n)).isoformat() for n in (14, 28)]
    r = fresh.post(r.url.replace(base, ""), "/brand/new", {"who": card[6:], "first": "only", "product": f"Card serum {stamp}", "description": "A vitamin C serum for women 20 to 35 with dull skin, sold in pharmacies.", "delivery": "none", "shape": make, "start_date": soon[0], "end_date": soon[1], "hide_brand": "1"})
    check("the plan is her and nobody else, at that price", "Your creator" in r.text and much in words_in(r).replace("\xa0", " ") and "for your budget" not in r.text, (r.url, flash(r), make, much))
    calm("the plan with one creator", r)
    r = kol.post("/my/kol/page", "/my/kol/page", {"action": "off"})
    check("she takes it back: it opens nothing, for nobody", visitor.get(card).status_code == 404 and fresh.get(card).status_code == 404 and card not in r.text and visitor.get(f"/brand/card/{card[6:]}").status_code == 404, flash(r))

    print("Who a creator is")
    me = (re.search(r'/app/k/(\d+)', manager.get("/app/creators", params={"q": args.kol.split(":")[0]}).text) or [0, "0"])[1]

    def met(day):
        return manager.post(f"/app/k/{me}", f"/app/k/{me}/do", {"action": "met", "met_name": "Aina binti Test", "met_number": f"9001{day:02d}{str(stamp)[-6:]}", "met_how": "Video call, she held her IC next to her face"})
    if kol.get("/my/kol/identity/state").json()["state"] not in ("", "passed"):  # an earlier run stopped halfway
        met(29)
    page = kol.get("/my/kol/identity?anew=1")
    check("they read what happens with their IC and their face before the first picture", 'name="consent"' in page.text and "What happens with them" in page.text and "seven years" in page.text, page.url)
    calm("showing who you are", page, words=110)
    r = kol.post("/my/kol/identity?anew=1", "/my/kol/identity/begin", {"kind": "ic"})
    check("nothing starts without a yes", "Say yes to it first" in flash(r), flash(r))
    r = kol.post("/my/kol/identity?anew=1", "/my/kol/identity/begin", {"kind": "ic", "consent": "1"})
    check("then the camera, or three photos without one", "Open the camera" in r.text and r.text.count('type="file"') == 3 and "identity.js" in r.text.partition("</head>")[0], flash(r))
    calm("the camera", r)
    rules = {path: kol.get(path).headers for path in ("/my/kol/identity", "/my/kol")}
    check("only that page may use a camera, and nothing from elsewhere", "camera=(self)" in rules["/my/kol/identity"]["Permissions-Policy"] and "camera=()" in rules["/my/kol"]["Permissions-Policy"]
          and "wasm-unsafe-eval" in rules["/my/kol/identity"]["Content-Security-Policy"] and "wasm" not in rules["/my/kol"]["Content-Security-Policy"])
    parts = {p: kol.get(f"/ittify_kol/static/lib/vision/{p}", stream=True) for p in ("vision_bundle.mjs", "vision_wasm_internal.js", "vision_wasm_internal.wasm", "face_landmarker.task")}
    check("what looks at the face comes from here", all(p.status_code == 200 for p in parts.values()) and "javascript" in parts["vision_bundle.mjs"].headers["Content-Type"] and "wasm" in parts["vision_wasm_internal.wasm"].headers["Content-Type"],
          {p: (r.status_code, r.headers.get("Content-Type")) for p, r in parts.items()})
    photo = io.BytesIO()
    Image.effect_noise((900, 600), 60).convert("RGB").save(photo, "JPEG")
    r = kol.s.post(base + "/my/kol/identity/look", data={"csrf_token": Person.token(kol.get("/my/kol/identity").text)}).json()
    check("the first look is straight ahead, and the rest isn't told", r == {"next": "straight", "of": 5}, r)
    r = kol.s.post(base + "/my/kol/identity/look", data={"csrf_token": Person.token(kol.get("/my/kol/identity").text), "step": "up"}, files={"frame": ("a.jpg", photo.getvalue(), "image/jpeg")}).json()
    check("another one than asked is refused", "start this step again" in r.get("error", ""), r)
    r = kol.post("/my/kol/identity", "/my/kol/identity/send", {"name": "Aina", "number": "900101-14-5678"}, files={"front": ("x.jpg", b"%PDF-1.4 not a photo", "image/jpeg")})
    check("a file that isn't a photo is refused", "JPG or PNG" in flash(r), flash(r))
    r = kol.post("/my/kol/identity", "/my/kol/identity/send", {"name": "Aina", "number": "900101-14-5678"}, files={k: ("x.jpg", photo.getvalue(), "image/jpeg") for k in ("front", "back_side", "selfie")})
    check("three photos are in", "/my/kol/identity" in r.url and "error" not in r.url, flash(r))
    for _i in range(60):  # its job reads them: nobody is on them, so they're asked for again, or a person looks when there is no engine here
        state = kol.get("/my/kol/identity/state").json()["state"]
        if state != "checking":
            break
        time.sleep(1)
    check("noise doesn't pass", state in ("again", "review"), state)
    r = admin.get("/instakol/backup/uploads")
    with tarfile.open(fileobj=io.BytesIO(r.content)) as tar:
        begins = [tar.extractfile(one).read(4) for one in tar.getmembers()]
    check("an administrator can take the uploads home, with ICs and faces still locked", r.headers["Content-Type"] == "application/x-tar" and b"IKP1" in begins, (r.status_code, len(begins)))
    check("and nobody else", manager.get("/instakol/backup/uploads").status_code == 404)
    look = manager.get("/app/identity")
    check("the team has its list", "Identities" in look.text and look.url.endswith("/app/identity"), look.url)
    check("staff who aren't managers don't", not staff.get("/app/identity").url.split("?")[0].endswith("/app/identity") if args.staff != args.manager else True)
    r = met(int(stamp) % 28 + 1)
    check("a manager can check it another way", "is checked" in flash(r), (me, flash(r)))
    check("and the creator reads that it's done", "That's you" in html.unescape(kol.get("/my/kol/identity").text))
    check("a stranger gets nowhere near", all(not Person(base, args.db).get(p).url.endswith(p) for p in ("/my/kol/identity", "/app/identity")))

    print("Run a campaign")
    today = datetime.date.today()
    r = staff.post("/app/campaigns/new", "/app/campaigns/new", {
        "name": f"Smoke {stamp}", "client": "Smoke Client Sdn Bhd", "brief": "Test brief", "budget": "20,000",
        "start_date": str(today), "end_date": str(today + datetime.timedelta(days=10))})
    cid = re.search(r"campaign=(\d+)", r.url).group(1)
    check("created, creators ranked", "Who fits" in r.text and "Budget left" in r.text, flash(r))
    login = args.kol.split(":")[0]
    kid = re.search(r"/app/k/(\d+)", staff.get("/app/creators", params={"filtered": 1, "q": login}).text).group(1)
    r = staff.post(f"/app/creators?campaign={cid}", "/app/creators/shortlist", [("campaign_id", cid), ("ids", kid), ("ids", imported)])
    check("shortlist", "shortlist: 2" in flash(r), flash(r))
    bids = re.findall(r'name="fee_(\d+)"', r.text)
    check("fees can be edited", len(bids) == 2)
    data = {f"fee_{b}": "2,000" for b in bids}
    data.update({f"price_{b}": re.search(rf'name="price_{b}"[^>]*value="([^"]*)"|value="([^"]*)"[^>]*name="price_{b}"', r.text).group(1) or "0" for b in bids})
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/sheet", data)
    check("price follows the fee with markup", r.text.count('value="2600"') == 2, flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "start"})
    check("steps can't be skipped", "doesn't apply" in flash(r), flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "propose"})
    check("sent to client", "With client" in r.text, flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "shortlist"})
    client = re.sub(r"<[^>]+>", " ", r.text)
    check("client page shows the price, not the fee", "/shortlist/" in r.url and "2,600" in client and "2,000" not in client and "argin" not in client)
    theirs, client = r.url.replace(base, "").split("?")[0], Person(base, args.db)
    people = list(dict.fromkeys(re.findall(rf'href="({re.escape(theirs)}/[\w-]+)"', r.text)))
    about = [client.get(p) for p in people]
    check("a name there opens the page about them, and leads back", about and all(p.status_code == 200 and f'href="{theirs}"' in p.text for p in about), [(p.url, p.status_code) for p in about])
    check("with the price that stood here, and never the fee", any("2,600" in p.text for p in about) and not any("2,000" in p.text for p in about), [re.findall(r"RM [\d,.]+", p.text) for p in about])
    keys = re.findall(r'name="yes" value="(\w+)"', client.get(theirs).text)
    r = client.post(theirs, theirs, {"who": "Pick Tan"})
    check("the client has to choose somebody", "Tick who you want" in r.text and len(keys) == 2 and not set(keys) & set(bids), keys)
    r = client.post(theirs, theirs, {"who": "Pick Tan", "yes": keys[0], "note": "Can they come by on Friday?"})
    check("and can answer on its page, without a login", "Thank you, Pick Tan" in r.text and "1 of 2" in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", r.text)), r.url)
    ways = [m[1] for m in (re.search(r'class="kp-btn kp-btn-hot" href="([^"]+\?tick=[^"]+)"', client.get(p).text) for p in people) if m]
    ticked = client.get(ways[0].partition("#")[0]).text if ways else ""
    check("whoever it didn't choose has a button for that on their own page: it ticks them, and sends nothing yet", len(ways) == len(people) - 1 and ticked.count('checked="checked"') == 2 and "1 of 2" in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", ticked)) and f'id="{ways[0].partition("#")[2]}"' in ticked, (len(people), ways))
    r = staff.get(f"/app/c/{cid}")
    check("the team reads who it wants", "The client answered" in r.text and "Friday?" in r.text and r.text.count("Client: yes") == 1 and r.text.count("Client: no") == 1 and "Clients who answered" in staff.get("/app").text)
    changed = bids[r.text.split("Client: yes")[0].count('name="fee_') - 1]
    data = {f"fee_{b}": "2,000" for b in bids} | {f"price_{b}": "2,700" if b == changed else "2,600" for b in bids}
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/sheet", data)
    check("another price needs another yes", "Client: yes" not in r.text and r.text.count("Client: no") == 1 and "Waiting for the client again" in r.text and ">Copy the client's link<" in r.text)
    again = client.get(theirs).text
    check("the client reads which one", again.count("New or changed") == 1 and "since your answer" in again and "Thank you" not in again)
    r = client.post(theirs, theirs, [("who", "Pick Tan"), ("yes", keys[0]), ("yes", keys[1])])
    check("it can change its answer until the team confirms", "2 of 2" in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", r.text)) and staff.get(f"/app/c/{cid}").text.count("Client: yes") == 2)
    client.post(theirs, theirs, {"who": "Pick Tan", "note": "Somebody from Penang, please"})
    r = staff.get(f"/app/c/{cid}")
    check("none of them is an answer too", "wants none of these" in r.text and "from Penang" in r.text and ">Rank the roster<" in r.text and ">Confirm campaign<" not in r.text)
    client.post(theirs, theirs, [("who", "Pick Tan"), ("yes", keys[0]), ("yes", keys[1])])
    old_tab = {"csrf_token": client.token(client.get(theirs).text), "who": "Pick Tan", "yes": keys[0]}
    for action, word in (("client_approved", "Confirmed"), ("start", "Live")):
        r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": action})
        check(action, word in r.text, flash(r))
    r = client.s.post(base + theirs, data=old_tab)
    check("nobody changes it afterwards", "confirmed already" in r.text and "Thank you" not in r.text and "confirmed for this campaign" in r.text and 'id="kr-pick"' not in r.text)

    home = kol.get("/my/kol").text
    booking = next(b for b in bids if f"/my/kol/booking/{b}" in home or kol.get(f"/my/kol/booking/{b}").url.endswith(b))
    other = next(b for b in bids if b != booking)
    check("creator sees the job", f"Smoke {stamp}" in kol.get(f"/my/kol/booking/{booking}").text)
    check("creator can't open someone else's", not kol.get(f"/my/kol/booking/{other}").url.endswith(other))
    check("booked by the team, so they're asked for their own yes", "Is this what we agreed?" in kol.get(f"/my/kol/booking/{booking}").text and "Yes to come" in staff.get(f"/app/c/{cid}").text)
    r = kol.post(f"/my/kol/booking/{booking}", f"/my/kol/booking/{booking}/confirm")
    paper = re.search(r"/my/kol/agreement/(\d+)", r.text)
    check("a yes makes an agreement", bool(paper) and "2,000.00" in kol.get(paper.group(0)).text, flash(r))
    check("the team can open it", "2,000.00" in staff.get(f"/app/agreement/{paper.group(1)}").text)
    r = kol.post(f"/my/kol/booking/{booking}/talk", f"/my/kol/booking/{booking}/talk", {"text": f"Which day is best {stamp}? Call 012-345 6789"})
    check("a message, without the phone number", "without the phone number" in flash(r) and "Call •••" in r.text, flash(r))
    check("the team sees that someone waits", "Messages to answer" in staff.get("/app").text)
    r = staff.post(f"/app/c/{cid}/talk/{booking}", f"/app/c/{cid}/talk/{booking}", {"text": f"Friday {stamp}"})
    check("and answers", f"Which day is best {stamp}" in r.text and f"Friday {stamp}" in kol.get(f"/my/kol/booking/{booking}/talk").text)
    r = kol.post(f"/my/kol/booking/{booking}/talk", f"/my/kol/booking/{booking}/talk", {"text": "How long do I have to keep the post?"})
    check("what the record says is answered at once, for whoever asked", "Only you see this" in r.text and "at least 30 days" in r.text and "How long do I have to keep" in staff.get(f"/app/c/{cid}/talk").text, flash(r))
    r = staff.post(f"/app/c/{cid}/talk", f"/app/c/{cid}/talk", {"text": f"The shop opens at ten {stamp}"})
    check("one message to everyone", flash(r).startswith("Sent to") and f"opens at ten {stamp}" in kol.get(f"/my/kol/booking/{booking}/talk").text, flash(r))
    ideas = f"/app/c/{cid}/scripts"
    r = staff.post(ideas, ideas, {"do": "write", "lang": "en_US", "idea": f"A rainy day {stamp}"})
    r = staff.post(ideas, ideas, {"do": "give:" + re.search(r'value="give:(\d+)"', r.text)[1]})
    check("the team gives creators a script", "said yes" in flash(r), flash(r))
    check("and they have it next to the job", "A script to start from" in kol.get(f"/my/kol/booking/{booking}").text and f"A rainy day {stamp}" in kol.get(f"/my/kol/booking/{booking}/script").text)
    r = kol.post(f"/my/kol/booking/{booking}", f"/my/kol/booking/{booking}/post", {"url": f"https://www.instagram.com/reel/S{stamp}/"})
    check("creator adds the post", "instagram" in r.text.lower(), flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/post", {"booking_id": other, "url": f"https://www.tiktok.com/@x/video/7{stamp}"})
    check("staff add a post", "Post added" in flash(r), flash(r))
    wrong = f"/app/c/{cid}/problem/{booking}"
    calm("saying what's wrong", staff.get(wrong))
    r = staff.post(wrong, wrong, {"about": "wrong", "words": f"The logo is missing {stamp}, says the client."})
    case = re.search(r"/app/cases/(\d+)", r.url)
    check("a problem gets a number, and a page for the team", bool(case) and "Waiting" in r.text, flash(r))
    check("the creator reads it, and what they can do", f"The logo is missing {stamp}" in kol.get(f"/my/kol/booking/{booking}/problem").text and "Say your side" in words_in(kol.get("/my/kol")) + words_in(kol.get(f"/my/kol/booking/{booking}/problem")))
    r = kol.post(f"/my/kol/booking/{booking}/problem", f"/my/kol/booking/{booking}/problem", {"do": "answer", "words": f"It is, from second 9 {stamp}."}, files=[("files", ("proof.png", PNG, "image/png"))])
    check("and answers with a picture", "We look at both sides" in flash(r), flash(r))
    desk = f"/app/cases/{case[1]}"
    check("the team has both sides and the picture", f"from second 9 {stamp}" in staff.get(desk).text and staff.get(f"/app/problem/{case[1]}/0").headers["Content-Type"] == "image/png" and "Problems" in staff.get("/app").text)
    check("nobody else opens the picture", Person(base, args.db).get(f"/my/kol/problem/{case[1]}/0").headers["Content-Type"] != "image/png")
    r = staff.post(f"/app/c/{cid}", desk, {"verdict": "pay", "said": "The logo is there from second 9."})
    check("staff don't decide", "Only a campaign manager" in flash(r) and 'name="verdict"' not in r.text, flash(r))
    r = manager.post(desk, desk, {"verdict": "pay", "said": f"The logo is there from second 9 {stamp}."})
    check("a manager does", "Decided" in flash(r), flash(r))
    check("and the creator reads the same words", f"The logo is there from second 9 {stamp}" in kol.get(f"/my/kol/booking/{booking}/problem").text)
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "end"})
    check("posting closed, insights asked for", "Collecting insights" in r.text, flash(r))

    page = kol.get(f"/my/kol/booking/{booking}").text
    post_id = re.search(r'name="post_id"[^>]*value="(\d+)"', page).group(1)
    r = kol.post(f"/my/kol/booking/{booking}", f"/my/kol/booking/{booking}/upload", {"post_id": post_id, "consent": "1"},
                 files={"screenshots": ("insights.png", io.BytesIO(PNG), "image/png")})
    check("creator sends a screenshot", "received" in flash(r), flash(r))
    sid = None
    for _try in range(30):
        found = re.findall(r"/app/review/(\d+)", staff.get("/app/review").text)
        for candidate in dict.fromkeys(found):
            if f'/app/c/{cid}"' in staff.get(f"/app/review/{candidate}").text:
                sid = candidate
        if sid:
            break
        time.sleep(2)
    check("it reaches the review desk", bool(sid))
    image = re.search(r'src="(/web/image/\d+)"', staff.get(f"/app/review/{sid}").text)
    image = staff.get(image.group(1)) if image else None
    check("staff can open the screenshot", image is not None and image.content == PNG,
          image.headers.get("Content-Type", "") if image is not None else f"no image on /app/review/{sid}")
    r = staff.post(f"/app/review/{sid}", f"/app/review/{sid}/decide", {"decision": "reject", "reason": ""})
    check("sending back needs a reason", "reason" in flash(r).lower(), flash(r))
    r = staff.post(f"/app/review/{sid}", f"/app/review/{sid}/decide", {"decision": "approve", "views": "12,000", "reach": "9k"})
    check("numbers corrected and approved", "Approved" in flash(r), flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "reported"})
    check("reported", "Reported" in r.text, flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": "report"})
    client = re.sub(r"<[^>]+>", " ", r.text)
    check("client report has the numbers and no fees", "/report/" in r.url and "9K" in client and not re.search(r"(?<![\d,])2,000", client) and "argin" not in client)

    print("Pay")
    page = manager.get("/app/payouts").text
    check("payout is waiting, with the account number cut short", f'value="{booking}"' in page and "ends " in page)
    r = staff.post("/app", "/app/payouts/do", {"action": "run", "ids": booking})
    check("staff can't make a payment run", f'value="{booking}"' in manager.get("/app/payouts").text)
    r = manager.post("/app/payouts", "/app/payouts/do", {"action": "run", "ids": booking})
    run = r.url.split("?")[0].rsplit("/", 1)[-1]
    check("payment run made", run.isdigit() and "is ready to approve" in flash(r), flash(r))
    r = manager.get(f"/instakol/payments.xlsx?run={run}")
    check("finance gets nothing before it's approved", r.content[:2] != b"PK", r.url)
    r = manager.post(f"/app/payouts/{run}", f"/app/payouts/{run}", {"action": "approve"})
    check("the person who made it can't approve it", "Someone else" in flash(r), flash(r))
    r = manager.post(f"/app/payouts/{run}", f"/app/payouts/{run}", {"action": "paid"})
    check("and it can't be marked paid yet", "Approve the run first" in flash(r), flash(r))
    r = admin.post(f"/app/payouts/{run}", f"/app/payouts/{run}", {"action": "approve"})
    check("a second manager approves", "Approved" in flash(r), flash(r))
    r = manager.get(f"/instakol/payments.xlsx?run={run}")
    check("Excel for finance", r.content[:2] == b"PK", r.headers.get("Content-Disposition", ""))
    r = manager.post(f"/app/payouts/{run}", f"/app/payouts/{run}", {"action": "paid", "bank_ref": f"BANK{stamp}"})
    check("marked as paid", "Marked as paid: 1" in flash(r), flash(r))

    print("A company with its own creators")
    boss = Person(base, args.db)
    email = f"boss{stamp}@example.com"
    r = boss.post("/brand/signup?then=creators", "/brand/signup", {"company": f"Own Co {stamp}", "name": "Boss", "email": email, "password": f"pass-{stamp}-x", "terms": "1", "then": "creators"})
    check("signed up", r.url.endswith("/brand/creators"), r.url)
    sheet = (f"Our KOL list\n\nNama KOL,Akaun TikTok,IG,Pengikut,Harga,Emel,Catatan\nPuteri {stamp},@puteri{stamp},https://www.instagram.com/puteri{stamp}/,\"45,000\",RM 777,puteri{stamp}@example.com,Cepat balas\n"
             f"Kumar {stamp},https://www.tiktok.com/@kumar{stamp},,12k,350,,\nNo Link,,,,100,,\n")
    r = boss.post("/brand/creators", "/brand/creators/upload", files={"sheet": ("kol.csv", sheet.encode(), "text/csv")})
    check("list read, nothing saved yet", "Did we read it right" in r.text and "2 creators" in re.sub(r"<[^>]+>", "", r.text), flash(r) or r.url)
    picks = [(name, (re.search(r'value="(\w+)" selected', body) or [0, "skip"])[1]) for name, body in re.findall(r'<select name="(c_\d+_\d+)"(.*?)</select>', r.text, re.S)]
    page = r.url.replace(base, "")
    r = boss.post(page, page, picks + [("action", "add")])
    check("creators added", "2 creators added" in flash(r), flash(r))
    links = dict((n, i) for i, n in re.findall(r'/brand/creators/(\d+)"><strong>([^<]+)', r.text))
    puteri, kumar = links[f"Puteri {stamp}"], links[f"Kumar {stamp}"]
    page = boss.get(f"/brand/creators/{puteri}").text
    check("fee, email and note kept", "777" in page and f"puteri{stamp}@example.com" in page and "Cepat balas" in page)
    check("another company can't open them", other_brand_blocked(base, args.db, stamp, puteri))
    invite = re.search(r'id="w-invite"[^>]*value="[^"]*(/join/[^"]+)"', page).group(1)
    today = datetime.date.today()
    r = boss.post("/brand/own/new", "/brand/own/new", [("product", f"Own {stamp}"), ("description", "Open the box on camera and say what you like about it."), ("start_date", today.isoformat()),
                  ("end_date", (today + datetime.timedelta(days=9)).isoformat()), ("deliverables", "1 TikTok video"), ("posts", "1"), ("ads", "30"), ("pick", puteri), ("pick", kumar), (f"fee_{puteri}", "777")])
    own = r.url.split("?")[0].rsplit("/", 1)[-1]
    check("campaign made", "Campaign made" in flash(r), flash(r))
    girl = Person(base, args.db)
    check("invitation opens without a login", f"Own Co {stamp}" in girl.get(invite).text)
    r = girl.post(invite, invite, {"name": f"Puteri {stamp}", "email": f"puteri{stamp}@example.com", "phone": "012-345 6789", "password": f"pass-{stamp}-y", "terms": "1"})
    check("joined, and the offer is there", r.url.split("?")[0].endswith("/my/kol") and f"Own {stamp}" in r.text, flash(r))
    job = re.search(r"/my/kol/booking/(\d+)", r.text).group(1)
    check("it says who pays, and that it may run as an ad", all(w in girl.get(f"/my/kol/booking/{job}").text for w in ("Directly, not through InstaKOL", "They may run your post as an ad")))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/answer", {"answer": "accept"})
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/post", {"url": f"https://www.tiktok.com/@puteri{stamp}/video/73{stamp}", "content_format": "reel"})
    check("she adds her post", "saved" in flash(r), flash(r))
    page = boss.get(f"/brand/c/{own}").text
    check("the company sees it", f"/video/73{stamp}" in page and "Posted" in page)
    post_id = re.search(r'name="post_id" value="(\d+)"', girl.get(f"/my/kol/booking/{job}").text)
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/ads", {"action": "code", "post_id": post_id.group(1), "code": f"#v2{stamp}=="})
    check("she gives the code to run it as an ad", "have the code" in flash(r) and f"#v2{stamp}==" in boss.get(f"/brand/c/{own}").text, flash(r))
    paper = re.search(r"/my/kol/agreement/(\d+)", girl.get(f"/my/kol/booking/{job}").text).group(1)
    check("both can read what she agreed to", "777.00" in girl.get(f"/my/kol/agreement/{paper}").text and "777.00" in boss.get(f"/brand/c/{own}/agreement/{paper}").text)
    talk = f"/brand/c/{own}/talk/{job}"
    r = boss.post(talk, talk, {"text": f"Well done {stamp}! Call me: 012-999 8888"})
    check("between a company and its own creator nothing is taken out", "012-999 8888" in girl.get(f"/my/kol/booking/{job}/talk").text and "without" not in flash(r), flash(r))
    girl.post(f"/my/kol/booking/{job}/talk", f"/my/kol/booking/{job}/talk", {"text": f"Thank you {stamp}"})
    check("her answer is on top of the campaign", f"Puteri {stamp} wrote to you" in boss.get(f"/brand/c/{own}").text and boss.get(f"{talk}?since=1").json()["new"])
    early = boss.s.get(base + talk, headers={"Sec-Purpose": "prefetch"})
    check("a browser that fetches ahead doesn't read it for them", early.status_code == 503 and f"Puteri {stamp} wrote to you" in boss.get(f"/brand/c/{own}").text)
    check("nobody else reads along", all(stamp not in who.get(path).text.replace(f"Own {stamp}", "") or path not in who.get(path).url for who, path in ((kol, f"/my/kol/booking/{job}/talk"), (kol, f"/my/kol/agreement/{paper}"), (staff, f"/app/c/{own}/talk/{job}")))
          and not Person(base, args.db).get(talk).url.endswith(talk))
    ideas, mine = f"/brand/c/{own}/scripts", f"/my/kol/booking/{job}/script"
    r = boss.get(ideas)
    calm("scripts", r)
    part = re.search(r'name="s" value="(\d*)"', r.text)[1]
    r = boss.post(ideas, ideas, {"do": "write", "lang": "ms_MY", "idea": f"Pagi {stamp}", "s": part})
    r = boss.post(ideas, ideas, {"do": "give:" + re.search(r'value="give:(\d+)"', r.text)[1], "s": part})
    check("a script for its creators", "said yes" in flash(r) and f"Pagi {stamp}" in girl.get(mine).text, flash(r))
    r = girl.post(mine, mine, {"do": "write", "lang": "zh_CN", "idea": f"My car {stamp}"})
    calm("a creator's scripts", r)
    check("she writes her own, which stays hers", f"My car {stamp}" in r.text and f"My car {stamp}" not in boss.get(ideas).text)
    check("nobody else opens them", not kol.get(mine).url.endswith("/script") and not staff.get(f"/app/c/{own}/scripts").url.endswith("/scripts"))
    r = boss.post("/brand/new", "/brand/new/from", {"text": f"Kopi {stamp}\nCold brew with Sarawak palm sugar, for people who buy coffee every day."})
    check("a brief starts from notes", f'value="Kopi {stamp}"' in r.text and "Cold brew with Sarawak" in r.text and "Filled in" in r.text, r.url)
    kid = re.search(r'name="action" value="agree:(\d+)"', page).group(1)
    r = boss.post(f"/brand/c/{own}", f"/brand/c/{own}/own", {"action": f"post:{kid}", f"url_{kid}": f"https://www.tiktok.com/@kumar{stamp}/video/74{stamp}"})
    check("and adds one for a creator who hasn't joined", "Post added" in flash(r), flash(r))
    check("staff totals and payouts leave it out", f"Own {stamp}" not in manager.get("/app/payouts").text and f"Own {stamp}" in staff.get("/app/campaigns?kind=own").text)
    token = Person.token(boss.get("/account").text)
    page = boss.s.post(base + "/account/apps", data={"csrf_token": token, "action": "key", "name": "Smoke", "password": f"pass-{stamp}-x"}).text
    key = re.search(r"ik_pat_[\w-]+", page).group(0)
    r = requests.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_creators", "arguments": {}}}, headers={"Authorization": f"Bearer {key}"})
    check("a connected app sees the same list", r.json()["result"]["structuredContent"]["total"] == 2)

    print("Sending the product, and changing your mind")
    more = [("description", "Open the box on camera and say what you like about it."), ("start_date", today.isoformat()), ("end_date", (today + datetime.timedelta(days=9)).isoformat()),
            ("deliverables", "1 TikTok video"), ("posts", "1"), ("pick", puteri), (f"fee_{puteri}", "500")]
    r = boss.post("/brand/own/new", "/brand/own/new", [("product", f"Parcel {stamp}"), ("delivery", "ship"), ("delivery_note", "One gift box"), ("must_do", "Tag @own.my"), ("must_not", "Other brands")] + more)
    parcel = r.url.split("?")[0].rsplit("/", 1)[-1]
    job = max(re.findall(r"/my/kol/booking/(\d+)", girl.get("/my/kol").text), key=int)
    page = girl.get(f"/my/kol/booking/{job}").text
    check("the offer says what to do, what to avoid and that a parcel comes", all(w in page for w in ("Tag @own.my", "Other brands", "One gift box")))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/answer", {"answer": "accept", "ship_to": "KL"})
    check("no yes without an address", "Add the address" in flash(r), flash(r))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/answer", {"answer": "accept", "ship_to": f"1 Jalan {stamp}, 50450 Kuala Lumpur"})
    check("with one, she's booked", "You're booked" in flash(r), flash(r))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/product", {"action": "address", "ship_to": f"12 Jalan {stamp}, 50450 Kuala Lumpur"})
    page = boss.get(f"/brand/c/{parcel}").text
    check("the company sees where to send it", f"12 Jalan {stamp}" in page, flash(r))
    check("and gets the addresses as Excel", boss.get(f"/brand/c/{parcel}/addresses.xlsx").content[:2] == b"PK")
    rival = Person(base, args.db)
    rival.post("/brand/signup", "/brand/signup", {"company": f"Nosy {stamp}", "name": "N", "email": f"nosy{stamp}@example.com", "password": f"pass-{stamp}-n", "terms": "1"})
    check("nor what another company's creators write or agreed to", not any(rival.get(p).url.endswith(p) for p in (talk, ideas, f"/brand/c/{own}/agreement/{paper}")))
    check("another company gets neither", stamp not in rival.get(f"/brand/c/{parcel}").text.replace(f"Nosy {stamp}", "").replace(f"nosy{stamp}", "") and rival.get(f"/brand/c/{parcel}/addresses.xlsx").content[:2] != b"PK")
    r = boss.post(f"/brand/c/{parcel}", f"/brand/c/{parcel}/ship/{job}", {"courier": "J&T", "ref": f"JT{stamp}"})
    check("the creator sees it coming", f"JT{stamp}" in girl.get(f"/my/kol/booking/{job}").text, flash(r))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/product", {"action": "got"})
    check("and says it arrived", "make your post" in flash(r), flash(r))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/post", {"url": f"look https://www.tiktok.com/@puteri{stamp}/video/75{stamp}?is_from_webapp=1&sender_device=pc nice"})
    check("a link shared with words around it works", "saved" in flash(r), flash(r))
    wrong = re.search(r'name="take_off" value="(\d+)"', r.text).group(1)
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/post", {"take_off": wrong})
    check("a wrong link can be taken off again", f"/video/75{stamp}" not in r.text, flash(r))
    r = girl.post(f"/my/kol/booking/{job}", f"/my/kol/booking/{job}/withdraw", {"reason": "Down with flu"})
    check("she hands the job back", "handed back" in flash(r), flash(r))
    check("and the company knows why", "Down with flu" in boss.get(f"/brand/c/{parcel}").text)

    print("One thing at a time")
    for name, who, path in (("the brief", boss, "/brand/new"), ("a campaign with their own creators", boss, "/brand/own/new"), ("that campaign", boss, f"/brand/c/{own}"), ("their creators", boss, "/brand/creators"),
                            ("one of them", boss, f"/brand/creators/{kumar}"), ("their company", boss, "/brand/company"), ("password and security", boss, "/account"),
                            ("a creator's home", kol, "/my/kol"), ("their profile", kol, "/my/kol/me"), ("a job", girl, f"/my/kol/booking/{job}"), ("the team's home", staff, "/app"), ("the settings", admin, "/app/settings"),
                            ("adding creators", staff, "/app/creators/add"), ("a campaign by hand", staff, "/app/campaigns/new")):
        calm(name, who.get(path))

    print("A brand's brief before it pays")
    names = dict((n, i) for i, n in re.findall(r'<input type="checkbox" name="platform" value="(\d+)"[^>]*/><span>([^<]+)', boss.get("/brand/new").text))
    soon = today + datetime.timedelta(days=8)
    brief = [("product", f"Serum {stamp}"), ("description", "A vitamin C serum for women 20 to 35 with dull skin."), ("objective", "awareness"), ("start_date", soon.isoformat()), ("end_date", (soon + datetime.timedelta(days=9)).isoformat())]
    brief += [("platform", i) for i in names.values()]
    r = boss.post("/brand/new", "/brand/new", brief + [("budget", "9000")])
    plan = r.url.split("?")[0].rsplit("/", 1)[-1]
    check("plan made, no names in it", plan.isdigit() and "Creator A" in r.text, r.url)
    calm("the plan", r)
    calm("changing the brief", boss.get(f"/brand/c/{plan}/edit"))
    r = boss.post(f"/brand/c/{plan}/edit", f"/brand/c/{plan}/edit", brief[1:] + [("product", f"Better serum {stamp}"), ("budget", "3000"), ("must_do", "Say SPF 30")])
    check("the brief can be changed", f"Better serum {stamp}" in r.text and "Say SPF 30" in r.text, flash(r))
    check("an address that only takes a form shows the page it's on", boss.get(f"/brand/c/{plan}/delete").url.endswith(f"/brand/c/{plan}"))
    r = boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/delete")
    check("and thrown away", f"/brand/c/{plan}" not in boss.get("/brand").text, flash(r))

    print("Who picks, and what stays secret")
    secret = [("product", f"Zelora Serum {stamp}")] + brief[1:] + [("budget", "9000"), ("casting", "ask"), ("hide_brand", "1")]
    r = boss.post("/brand/new", "/brand/new", secret + [("teaser", "Zelora for dull skin")])
    check("a line that names the product is refused, and nothing typed is lost", "can&#39;t name your brand" in r.text and f"Zelora Serum {stamp}" in r.text, flash(r))
    hint = f"A serum for dull skin, {stamp[-4:]}"
    r = boss.post("/brand/new", "/brand/new", secret + [("teaser", hint)])
    ask = r.url.split("?")[0].rsplit("/", 1)[-1]
    check("a brand that picks itself waits for who asks", ask.isdigit() and "Creators can ask for this now" in r.text and "Creator A" not in r.text, r.url)
    calm("waiting for who asks", r)
    seen = kol.get(f"/my/kol/deals/{ask}")
    check("a creator it suits finds it", "Ask for this deal" in seen.text, seen.url)
    check("and reads what it is, not whose it is", hint in seen.text and "Zelora" not in seen.text and "Own Co" not in seen.text, words_in(seen)[:200])
    calm("a deal", seen)
    r = kol.post(f"/my/kol/deals/{ask}", f"/my/kol/deals/{ask}", {"price": "800", "note": "I made a video about serum. Call me on 012-7654321, RM 800"})
    check("asks for it at her own price", "RM 800" in r.text and hint in r.text, flash(r))
    r = boss.get(f"/brand/c/{ask}")
    check("the brand reads why, without a number or a fee", "I made a video about serum" in r.text and "7654321" not in r.text and "RM 800" not in words_in(r), words_in(r)[:300])
    check("and that InstaKOL has checked who she is, nothing more", "ID checked" in r.text and "IC number" not in r.text and "/identity" not in r.text, words_in(r)[:300])
    calm("choosing from who asked", r)
    pitch = (re.search(rf"/brand/c/{ask}/pick/(\d+)", r.text) or [0, "0"])[1]
    r = boss.post(f"/brand/c/{ask}", f"/brand/c/{ask}/pick/{pitch}")
    check("adds her, still without a name", "Creator A" in r.text and "1 picked" in words_in(r) and "ID checked" in r.text, flash(r))
    off = re.search(rf"/brand/c/{ask}/remove/(\d+)", r.text)
    r = boss.post(f"/brand/c/{ask}", f"/brand/c/{ask}/remove/{off[1]}") if off else r
    r = boss.post(f"/brand/c/{ask}", f"/brand/c/{ask}/pass/{pitch}")
    check("and can still say no", f"/pick/{pitch}" not in r.text and "Noted" in flash(r), flash(r))
    check("which she hears", "Not this time" in kol.get("/my/kol/deals").text)
    boss.post(f"/brand/c/{ask}", f"/brand/c/{ask}/delete")
    me = kol.get("/my/kol/me").text
    never = re.findall(r'name="never" value="(\d+)"[^>]*/><span>([^<]+)', me)
    check("a creator can say what she never promotes", len(never) == 6, never)

    print("Lists, and choosing creators yourself")
    r = boss.post("/brand/creators", "/brand/creators/lists", [("name", f"Regulars {stamp}"), ("pick", puteri), ("pick", kumar)])
    where = r.url.split("?")[0].split(base)[-1]
    check("ticked creators go on a list", re.fullmatch(r"/brand/creators/lists/\d+", where) and f"Puteri {stamp}" in r.text and "2 creators" in words_in(r), flash(r))
    calm("a list", r)
    r = boss.post(where, where, {"do": "share"})
    link = "/" + html.unescape(re.search(r'id="list-link"[^>]*value="([^"]+)"', r.text)[1]).split("://", 1)[1].split("/", 1)[1]
    seen = Person(base, args.db).get(link)
    check("whoever has its link sees who is on it", f"Puteri {stamp}" in seen.text and "noindex" in seen.text, seen.status_code)
    check("without a fee or a way to reach them", not any(w in seen.text for w in ("0777", "@example.com", "wa.me")))
    check("another company can't open it", not rival.get(where).url.endswith(where) and not kol.get(where).url.endswith(where))
    boss.post(where, where, {"do": "unshare"})
    check("a link taken back is gone", Person(base, args.db).get(link).status_code == 404)
    page = boss.get(f"/brand/own/new?list={where.rsplit('/', 1)[-1]}").text
    check("a campaign from a list has them ticked", len(re.findall(r'name="pick" value="\d+"[^>]*checked', page) + re.findall(r'checked="checked"[^>]*name="pick"|name="pick"[^>]*checked="checked"', page)) >= 2)
    twin = boss.post(where, where, {"do": "copy"}).url.split("?")[0].split(base)[-1]
    check("and it can be copied", twin != where and f"Regulars {stamp} 2" in boss.get("/brand/creators/lists").text)
    for one in (where, twin):
        boss.post(one, one, {"do": "delete"})
    check("and thrown away", f"Regulars {stamp}" not in boss.get("/brand/creators/lists").text)
    r = boss.post("/brand/new", "/brand/new", brief + [("budget", "9000")])
    plan = r.url.split("?")[0].rsplit("/", 1)[-1]
    page = boss.get(f"/brand/c/{plan}/choose")
    on, add = re.findall(r'name="on"[^>]*value="(\d+)"', page.text), re.findall(r'name="add"[^>]*value="(\w+)"', page.text)
    check("a brand can choose its creators itself", on and add, page.url)
    calm("choosing them", page)
    r = boss.post(f"/brand/c/{plan}/choose", f"/brand/c/{plan}/choose", [("on", on[0]), ("add", add[-1]), ("add", "nonsense")])
    check("and gets those, and no others", "This is your plan now" in flash(r) and "2 creators for your budget" in words_in(r), flash(r))
    check("another company can't", not rival.get(f"/brand/c/{plan}/choose").url.endswith("/choose") and not kol.get(f"/brand/c/{plan}/choose").url.endswith("/choose"))
    boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/delete")
    ids = re.findall(r'name="ids"[^>]*value="(\d+)"', staff.get("/app/creators").text)[:2]
    r = staff.post("/app/creators", "/app/lists", [("name", f"Team list {stamp}")] + [("ids", i) for i in ids])
    where = r.url.split("?")[0].split(base)[-1]
    check("the team has lists of its own", re.fullmatch(r"/app/lists/\d+", where) and f"Team list {stamp}" in r.text and f"Team list {stamp}" not in kol.get("/app/lists").text + boss.get("/app/lists").text, flash(r) or r.url)
    staff.post(where, where, {"do": "delete"})

    print("An agency and its brands")
    agency = Person(base, args.db)
    r = agency.post("/brand/signup", "/brand/signup", {"company": f"Agency {stamp}", "kind": "agency", "name": "Mei", "email": f"ag{stamp}@example.com", "password": f"pass-{stamp}-a", "terms": "1"})
    check("an agency signs up", r.url.split("?")[0].endswith("/brand/new") and "Which brand is it for?" in r.text, r.url)
    calm("an agency's first brief", r)
    r = agency.post("/brand/new", "/brand/new", secret + [("teaser", hint)])
    check("it has to say for whom", "Say which brand" in r.text, flash(r))
    r = agency.post("/brand/new", "/brand/new", secret + [("teaser", hint), ("house_new", f"Kita {stamp}")])
    first = r.url.split("?")[0].rsplit("/", 1)[-1]
    check("a campaign for a client", first.isdigit() and f"Kita {stamp}" in r.text, r.url)
    r = agency.post("/brand/company", "/brand/company/brands", {"name": f"Zel {stamp}"})
    house = r.url.split("?")[0].rsplit("/", 1)[-1]
    r = agency.post(f"/brand/company/brands/{house}", f"/brand/company/brands/{house}", {"name": f"Zel {stamp}", "must_do": "Tag @zel.my", "avoid": "Rival Co", "do": "save"})
    check("rules for a brand", "Saved" in flash(r), flash(r))
    calm("one brand", r)
    r = agency.post("/brand/new", "/brand/new", secret + [("teaser", hint), ("house", house)])
    check("go into its briefs", "Tag @zel.my" in r.text and f"Zel {stamp}" in r.text, r.url)
    second = r.url.split("?")[0].rsplit("/", 1)[-1]
    calm("an agency's campaigns", agency.get("/brand"))
    check("one brand at a time", f"/brand/c/{second}" in agency.get(f"/brand?for={house}").text and f"/brand/c/{first}" not in agency.get(f"/brand?for={house}").text)
    rpc("res.users", "write", rpc("res.users", "search", [["login", "=", f"ag{stamp}@example.com"]]), {"kol_email_unsure": False})
    agency.post("/brand/company", "/brand/company/do", {"action": "invite", "name": "Adam", "email": f"adam{stamp}@example.com"})
    r = agency.get("/brand/company")
    calm("an agency's company page", r)
    person, link = re.search(r"/brand/company/people/(\d+)", r.text), re.search(r'id="inv_\d+" value="([^"]+)"', r.text)
    r = agency.post(f"/brand/company/people/{person[1]}", f"/brand/company/people/{person[1]}", {"sees": "some", "house": house})
    check("a colleague sees one brand only", f"sees Zel {stamp}" in flash(r), flash(r))
    adam = Person(base, args.db)
    where = html.unescape(link[1]).split("://", 1)[1].split("/", 1)[1]
    r = adam.post(f"/{where}", "/web/signup", {**dict(re.findall(r'<input type="hidden" name="(token|redirect)"[^>]*value="([^"]*)"', adam.get(f"/{where}").text)), "login": f"adam{stamp}@example.com", "name": "Adam", "password": f"pass-{stamp}-q", "confirm_password": f"pass-{stamp}-q"})
    seen = adam.get("/brand").text
    check("signs in", "/brand" in r.url or f"/brand/c/{second}" in seen, r.url)
    check("finds that brand's campaign and no other", f"/brand/c/{second}" in seen and f"/brand/c/{first}" not in seen)
    check("can't open the other one", adam.get(f"/brand/c/{first}").url.rstrip("/").endswith("/brand"), adam.get(f"/brand/c/{first}").url)
    agency.post("/brand/creators/worked", "/brand/creators/lists", {"name": "Hers", "who": "1"})
    check("or see other people's lists", "Nobody on it yet" not in adam.get("/brand/creators/lists").text and "Hers" not in adam.get("/brand/creators/lists").text)
    r = adam.get("/brand/company")
    check("or see payments and people", "Payments" not in r.text and "Invite a colleague" not in r.text and "Your login" in r.text)
    check("or change the company", adam.post("/brand/new", "/brand/company/do", {"action": "save", "name": "Hacked"}).url.rstrip("/").endswith("/brand") and "Hacked" not in agency.get("/brand/company").text)
    check("the team sees it's an agency", f"Agency {stamp}" in staff.get("/app/brands?show=agency").text)
    for one in (first, second):
        agency.post(f"/brand/c/{one}", f"/brand/c/{one}/delete")

    print("Stages on a calendar")
    day = lambda n: (today + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    r = boss.post("/brand/new", "/brand/new", brief + [("budget", "12000"), ("shape", "launch")])
    plan = r.url.split("?")[0].split("/")[-2]
    where, seen = f"/brand/c/{plan}/calendar", drawing(r)
    check("a launch opens on its calendar", r.url.split("?")[0].endswith("/calendar") and [s["name"] for s in seen["state"]["stages"]][:2] == ["Teaser", "Launch"], r.url)
    state = seen["state"]
    check("with somewhere to type it when there's no script", all(f'name="s_{s["id"]}_from"' in r.text for s in state["stages"]))
    wrong = {**state, "stages": [{**state["stages"][0], "from": day(1), "to": day(2)}]}
    r = boss.post(where, where, {"calendar": json.dumps(wrong), "do": "save"})
    check("a stage that starts too soon is refused, and what was drawn stays", "at the earliest" in r.text and drawing(r)["state"]["stages"][0]["from"] == day(1))
    r = boss.post(where, where, {"calendar": "{{{", "do": "save"})
    check("nonsense is refused", r.status_code == 200 and "kp-flash-bad" in r.text)
    typed = [("budget", "12000")]
    for row in state["rows"]:
        typed += [(f"r_{row['id']}_name", row["name"]), (f"r_{row['id']}_n", str(row["n"])), (f"r_{row['id']}_size", row["size"])]
    for s in state["stages"]:
        typed += [(f"s_{s['id']}_{k}", str(s[f] or "")) for k, f in (("row", "row"), ("name", "name"), ("make", "make"), ("qty", "qty"), ("from", "from"), ("to", "to"), ("after", "after"), ("send", "send"), ("words", "words"))]
    r = boss.post(where, where, typed + [("do", f"cut:{state['stages'][-1]['id']}")])
    check("typed: taking a stage out draws it again without it", len(drawing(r)["state"]["stages"]) == len(state["stages"]) - 1)
    r = boss.post(where, where, typed + [("do", "save")])
    text = re.sub(r"<[^>]+>|\s+", " ", r.text)
    check("saved, and creators are found for every group", r.url.split("?")[0].endswith(f"/brand/c/{plan}") and "Main creators" in text and "Reviewers" in text and "Creator A" in text, flash(r) or r.url)
    for path in (where, f"/brand/c/{plan}/add"):
        check(f"another company can't open {path.rsplit('/', 1)[-1]}", not rival.get(path).url.split("?")[0].endswith(path) and not kol.get(path).url.split("?")[0].endswith(path))
    boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/delete")

    r = boss.post("/brand/own/new", "/brand/own/new", [("product", f"Launch {stamp}"), ("description", "Open the box on camera and say what you like about it."), ("start_date", day(9)), ("end_date", day(40)),
                  ("shape", "same"), ("pick", puteri), ("pick", kumar), (f"fee_{puteri}", "150")])
    staged = r.url.split("?")[0].split("/")[-2]
    where, state = f"/brand/c/{staged}/calendar", drawing(r)["state"]
    check("with their own creators too", len(state["stages"]) == 4 and f"Launch {stamp}" not in girl.get("/my/kol").text, r.url)
    for s in state["stages"]:
        if s["name"] == "Teaser":
            s.update({"from": day(0), "to": day(3), "after": 2, "qty": 1})
        if s["name"] == "Launch":
            s.update({"draft": True, "words": "First use, on camera."})
    r = boss.post(where, where, {"calendar": json.dumps(state), "do": "save"})
    check("the calendar is saved", "Calendar saved" in flash(r) and "Send it to my creators" in r.text, flash(r))
    fee = re.search(r'name="(fee_\d+)"', boss.get(f"/brand/c/{staged}").text).group(1)
    r = boss.post(f"/brand/c/{staged}", f"/brand/c/{staged}/go", {fee: "432"})
    check("and sent, with the fee that was typed last", flash(r).startswith("Sent.") and "432" in re.sub(r"<[^>]+>", " ", r.text) + " ".join(re.findall(r'value="(\d+)"', r.text)), flash(r))
    jobs = [i for i in re.findall(r"/my/kol/booking/(\d+)", girl.get("/my/kol").text) if f"Launch {stamp}" in girl.get(f"/my/kol/booking/{i}").text]
    page = girl.get(f"/my/kol/booking/{jobs[0]}").text
    check("she gets one offer with every stage in it", all(w in page for w in ("Teaser", "Launch", "Tutorial", "Last call", "First use, on camera.")))
    r = girl.post(f"/my/kol/booking/{jobs[0]}", f"/my/kol/booking/{jobs[0]}/answer", {"answer": "accept"})
    ids = sorted(set(re.findall(r'id="s(\d+)"', r.text)), key=int)
    check("one yes books all of it", "booked" in flash(r) and len(ids) == 4, (flash(r), ids))
    asks = re.findall(r'action="(/my/kol/booking/\d+/draft)"', r.text)
    check("a draft is asked for one stage only", len(set(asks)) == 1, asks)
    r = girl.s.post(base + asks[0], data={"csrf_token": Person.token(r.text), "words": f"Caption {stamp}"}, files=[("files", ("look.png", PNG, "image/png"))])
    check("she sends it", "We tell you as soon as they answer" in flash(r), flash(r))
    page = boss.get(f"/brand/c/{staged}").text
    shown, answer = re.search(r'src="(/brand/draft/(\d+)/0)"', page), re.search(r'action="(/brand/c/\d+/draft/\d+)"', page)
    check("the company sees it", bool(shown and answer) and f"Caption {stamp}" in page and boss.get(shown.group(1)).content[:4] == b"\x89PNG")
    check("nobody else does", all(who.get(path).content[:4] != b"\x89PNG" for who in (rival, kol, Person(base, args.db)) for path in (shown.group(1), f"/my/kol/draft/{shown.group(2)}/0")))
    r = rival.post("/brand", answer.group(1), {"answer": "yes"})
    check("or answers it", f'action="{answer.group(1)}"' in boss.get(f"/brand/c/{staged}").text)
    r = boss.post(f"/brand/c/{staged}", answer.group(1), {"answer": "change", "said": "Show the box first."})
    check("one change is asked for", "has your change" in flash(r) and "Show the box first." in girl.get(f"/my/kol/booking/{jobs[0]}").text, flash(r))
    first = re.search(r'action="/my/kol/booking/(\d+)/post"', girl.get(f"/my/kol/booking/{jobs[0]}").text).group(1)
    r = girl.post(f"/my/kol/booking/{jobs[0]}", f"/my/kol/booking/{first}/post", {"url": f"https://www.tiktok.com/@puteri{stamp}/video/76{stamp}"})
    check("her first post is in", "saved" in flash(r), flash(r))
    page = boss.get(f"/brand/c/{staged}").text
    move, late = re.search(r'action="(/brand/c/\d+/stage/\d+)"[^>]*>(?:(?!</form>).)*?name="start"[^>]*?max="([\d-]+)"', page, re.S).groups()
    r = boss.post(f"/brand/c/{staged}", move, {"action": "move", "start": late})
    asked = re.search(r'action="(/my/kol/booking/\d+/move)"', girl.get(f"/my/kol/booking/{jobs[0]}").text)
    check("moving a stage asks her first", bool(asked) and "says yes" in flash(r), flash(r))
    r = girl.post(f"/my/kol/booking/{jobs[0]}", asked.group(1), {"answer": "yes"})
    check("and she says yes", not re.search(r"/my/kol/booking/\d+/move", r.text), flash(r))
    r = boss.post(f"/brand/c/{staged}/add", f"/brand/c/{staged}/add", [("name", "Follow-up"), ("who", re.search(r'name="who" value="(\d+)"', boss.get(f"/brand/c/{staged}/add").text).group(1)), ("make", "any"), ("qty", "1"), ("start_date", day(45)), ("end_date", day(50))])
    check("one more stage", "Follow-up is added" in flash(r) and "Follow-up" in girl.get("/my/kol").text, flash(r))
    r = boss.post(f"/brand/c/{staged}", f"/brand/c/{staged}/own", {"action": "end"})
    check("ended today: the report has the stage that ran", "/report/" in r.text, flash(r))
    again = re.search(r'href="(/brand/own/new\?like=\d+)"', r.text)
    page = boss.get(again.group(1)).text if again else ""
    check("it can run again: the brief, the people and their fees are filled in", bool(again) and re.search(r'name="fee_\d+" value="432"', page) and re.search(r'name="pick" value="\d+" checked', page) and re.search(r'name="start_date"[^>]*value="20', page), again and again.group(1))
    check("not by another company", "432" not in rival.get(again.group(1) if again else "/brand").text)

    print("Brands, for the team")
    found = re.search(rf'/app/brands/(\d+)"><strong>Own Co {stamp}', staff.get(f"/app/brands?show=new&q=Own Co {stamp}").text)
    check("a new company shows up", bool(found))
    page = f"/app/brands/{found.group(1)}"
    r = staff.post(page, page + "/do", {"action": "note", "note": f"Spoke to Boss {stamp}"})
    check("a note is kept, and it counts as contacted", f"Spoke to Boss {stamp}" in r.text and "Contacted. Undo" in r.text and "Down with flu" not in r.text, flash(r))
    check("the company never sees the note", f"Spoke to Boss {stamp}" not in boss.get("/brand/company").text + boss.get("/brand").text)
    who = re.search(r'value="link:(\d+)"', r.text).group(1)
    r = staff.post(page, page + "/do", {"action": f"link:{who}"})
    link = html.unescape(re.search(r'id="b-link"[^>]*value="([^"]+)"', r.text).group(1))
    lost = Person(base, args.db)
    where = link.split("://", 1)[1].split("/", 1)[1]
    r = lost.get(f"/{where}")
    page = r.text
    check("a password link for someone without email", "Choose a password" in page and "Sign in | InstaKOL" not in page, words_in(r)[:80])
    form = [(k, html.unescape(v)) for k, v in re.findall(r'<input type="hidden" name="(token|redirect)"[^>]*value="([^"]*)"', page)] + [("login", f"boss{stamp}@example.com"), ("name", "Boss")]
    r = lost.post(f"/{where}", f"/{where}", form + [("password", f"pass-{stamp}-x"), ("confirm_password", f"pass-{stamp}-y")])
    check("two different ones are refused", "aren&#39;t the same" in r.text or "aren't the same" in r.text, r.url)
    r = lost.post(f"/{where}", f"/{where}", form + [("password", f"pass-{stamp}-x"), ("confirm_password", f"pass-{stamp}-x")])
    check("choosing one signs them in", f"Own Co {stamp}" in r.text, r.url)
    boss = Person(base, args.db, f"boss{stamp}@example.com:pass-{stamp}-x", "brand")  # everybody who was in with the old one is out
    for what, path in (("a link that was used", f"/{where}"), ("a made-up one", "/web/reset_password?token=nonsense"), ("a made-up invitation", "/web/signup?token=nonsense")):
        r = Person(base, args.db).get(path)
        check(f"{what} says so", "This link doesn't work any more" in html.unescape(r.text) and "too old" in r.text, words_in(r)[:80])
    r = manager.get(f"/app/payouts/sales.xlsx?month={today:%Y-%m}")
    check("sales for the books", r.content[:2] == b"PK", r.headers.get("Content-Disposition", ""))
    check("staff can't take it", staff.get(f"/app/payouts/sales.xlsx?month={today:%Y-%m}").content[:2] != b"PK")

    print("Creators sign themselves up")
    new = Person(base, args.db)
    form = {"name": f"Join {stamp}", "email": f"join{stamp}@example.com", "phone": "012-345 6789", "password": f"pass-{stamp}-x", "terms": "1",
            "link_1": f"tiktok.com/@join{stamp}", "followers_1": "120k", "views_1": "45k", "price_1": "1,200"}
    check("a half-filled form is refused", "/join" in new.post("/join", "/join", {**form, "price_1": ""}).url)
    r = new.post("/join", "/join", form)
    check("joined, with a login", r.url.endswith("/my/kol") and "checking your accounts" in r.text)
    check("the same account can't join twice", "already with us" in Person(base, args.db).post("/join", "/join", {**form, "email": "other@example.com"}).text)
    found = re.search(rf'/app/k/(\d+)"><strong>Join {stamp}', staff.get("/app/creators?flag=applied").text)
    check("staff see who to check", bool(found))
    page = f"/app/k/{found.group(1)}"
    check("not bookable before that", "Not bookable online yet" in staff.get(page).text)
    r = staff.post(page, page + "/do", {"action": "to_roster"})
    check("said yes, now bookable", "Brands can book them online" in r.text, flash(r))
    r = new.post("/my/kol/me", "/my/kol/accounts", {"action": "add", "link_1": f"instagram.com/join{stamp}", "followers_1": "9m", "views_1": "9m", "price_1": "500"})
    check("an account added later waits to be checked", "To check" in staff.get(page).text and "9M" not in boss.get("/brand/estimate?budget=1000&platforms=instagram").text and "creators" in boss.get("/brand/estimate?budget=1000").text)

    print("Somebody a brand has in mind, who isn't here yet")
    r = boss.post("/brand/new", "/brand/new", brief + [("budget", "9000"), ("hide_brand", "1")])
    plan = r.url.split("?")[0].rsplit("/", 1)[-1]
    r = boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/wish", {"link": f"https://www.tiktok.com/@wish{stamp}?_t=abc"})
    check("a brand asks for them by their link", f"@wish{stamp}" in r.text and "no answer yet" in r.text, flash(r))
    found = re.search(rf'/app/k/(\d+)"><strong>wish{stamp}', staff.get("/app/creators?flag=wished").text)
    check("the team sees who to write to", bool(found))
    page = f"/app/k/{found.group(1)}"
    r = staff.get(page)
    calm("writing to somebody", r, fields=8)
    link = html.unescape(re.search(r"https?://[^/\s]+(/join/[\w-]{20,})", r.text)[1])
    check("with the words and their own link", "asked for you" in r.text and "Write to them" in r.text)
    r = staff.post(page, page + "/reach", {"do": "sent:tiktok"})
    check("what was sent is written down", "Noted" in flash(r) and "Sent" in r.text, flash(r))
    girl2 = Person(base, args.db)
    r = girl2.get(link)
    check("their link opens the form with what we know", f"@wish{stamp}" in r.text and "We filled in" in r.text, r.url)
    r = girl2.post(link, "/join", {**form, "for": link.rsplit("/", 1)[-1], "name": f"Wish {stamp}", "email": f"wish{stamp}@example.com", "link_1": f"tiktok.com/@wish{stamp}"})
    check("they join", r.url.endswith("/my/kol"), r.url)
    who = re.search(rf'/app/k/(\d+)"><strong>Wish {stamp}', staff.get("/app/creators?flag=applied").text)
    staff.post(f"/app/k/{who[1]}", f"/app/k/{who[1]}/do", {"action": "to_roster"})
    r = girl2.get("/my/kol/deals")
    check("and find that somebody asked for them, not who", f"/my/kol/deals/{plan}" in r.text and "They asked for you" in r.text and "Own Co" not in r.text and f"Serum {stamp}" not in r.text)
    r = girl2.post(f"/my/kol/deals/{plan}", f"/my/kol/deals/{plan}/ask", {"text": "When do I get paid for it?"})
    check("a question the record answers is answered at once", "pay day" in words_in(r) and "question" not in words_in(boss.get(f"/brand/c/{plan}")), flash(r))
    r = girl2.post(f"/my/kol/deals/{plan}", f"/my/kol/deals/{plan}/ask", {"text": f"Can my cat {stamp} be in it? Call 012-345 6789"})
    check("another one goes to the brand, without a number", "We asked them" in words_in(r) and "345 6789" not in r.text, flash(r))
    r = boss.get(f"/brand/c/{plan}")
    todo = re.search(rf"/brand/c/{plan}/answer/\d+", r.text)
    check("the brand has it on its list and on the campaign", bool(todo) and f"my cat {stamp}" in r.text and f"Wish {stamp}" not in r.text and "1 question to answer" in boss.get("/brand").text)
    r = boss.post(f"/brand/c/{plan}", todo[0], {"text": f"Yes, everybody at Own Co {stamp} likes cats."})
    seen = words_in(girl2.get(f"/my/kol/deals/{plan}"))
    check("and its answer comes without its name", "likes cats" in seen and "Own Co" not in seen, flash(r))
    r = girl2.post(f"/my/kol/deals/{plan}", f"/my/kol/deals/{plan}", {"price": "650"})
    check("they say their price", "Sent" in flash(r), flash(r))
    r = boss.get(f"/brand/c/{plan}")
    check("the brand sees who it is and what it costs", f"@wish{stamp}" in r.text and "You asked for them" in r.text and "RM 650" not in words_in(r), words_in(r)[:200])
    r = boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/pick/" + re.search(rf"/brand/c/{plan}/pick/(\d+)", r.text)[1])
    check("and adds them, by name", f"Wish {stamp}" in r.text, flash(r))
    boss.post(f"/brand/c/{plan}", f"/brand/c/{plan}/delete")
    staff.post("/app/creators/add", "/app/creators/links", {"links": f"https://www.tiktok.com/@never{stamp}", "source": "Smoke"})
    page = "/app/k/" + re.search(rf'/app/k/(\d+)"><strong>never{stamp}', staff.get("/app/creators?stage=prospect").text)[1]
    token = re.search(r"/join/([\w-]{20,})", staff.get(page).text)[1]
    out = Person(base, args.db)
    check("opening the link in an email changes nothing", "write to me again" in out.get(f"/join/no/{token}").text and f"never{stamp}" in staff.get(page).text)
    r = out.s.post(f"{base}/join/no/{token}")
    check("pressing its button does", "hear from us again" in r.text and f"never{stamp}" not in staff.get(page).text, r.status_code)
    r = staff.post("/app/creators/add", "/app/creators/links", {"links": f"https://www.tiktok.com/@never{stamp}", "source": "Smoke"})
    check("and nobody can add them again", f"<strong>never{stamp}" not in staff.get("/app/creators?stage=prospect").text, flash(r))

    print("Closing an account")
    token = Person.token(new.get("/account").text)
    r = new.s.post(base + "/account", data={"csrf_token": token, "action": "copy", "password": "wrong-password"})
    check("a copy needs the password", r.content[:2] != b"PK" and "current password" in r.text)
    r = new.post("/account", "/account", {"action": "copy", "password": f"pass-{stamp}-x"})
    check("everything we keep, as Excel", r.content[:2] == b"PK", r.headers.get("Content-Disposition", ""))
    r = new.post("/account", "/account", {"action": "close", "password": f"pass-{stamp}-x"})
    check("closed, and signed out", "/login?closed=1" in r.url and "Your account is closed" in r.text, r.url)
    check("nobody signs in with it again", not Person(base, args.db, f"join{stamp}@example.com:pass-{stamp}-x", "creator").landing.startswith("/my/kol"))
    check("and nothing is left of it", f"Join {stamp}" not in staff.get(page).text and "Closed account" in staff.get(page).text and f"Join {stamp}" not in staff.get(f"/app/search?q=Join+{stamp}").text)
    r = staff.post(page, page + "/do", {"action": "forget"})
    check("staff can't delete people", "Only a campaign manager" in flash(r) or "Unknown" in flash(r), flash(r))

    print("Practice campaign")
    before = re.findall(r"<dd>(.*?)</dd>", staff.get("/app").text)
    for shape in ("once", "launch", "live", "clip"):
        r = staff.post("/app/practice", "/app/practice", {"product": "Practice serum", "budget": "8000", "shape": shape})
        pid = re.search(r"/brand/c/(\d+)", r.url).group(1)
        if shape == "launch":
            r = staff.post(f"/brand/c/{pid}/calendar", f"/brand/c/{pid}/calendar", {"calendar": json.dumps(drawing(r)["state"]), "do": "save"})
        check(f"{shape}: the plan is ready", "creators for your budget" in re.sub(r"<[^>]+>|\s+", " ", r.text).replace("  ", " "), r.url)
        check("a creator can't open it", f"/brand/c/{pid}" not in kol.get(f"/brand/c/{pid}").url)
        for steps in range(40):
            page = staff.get(f"/brand/c/{pid}").text
            if "Finished. Start another" in page:
                break
            r = staff.post(f"/brand/c/{pid}", f"/app/practice/{pid}/next")
            if not flash(r).startswith("Done"):
                check(f"step {steps}", False, flash(r))
        if shape == "clip":  # nothing went up, so there is no report: the brand has the videos
            check(f"finished in {steps} steps, with videos to post", "Finished. Start another" in page and "to post yourself" in page and "/report/" not in page)
        else:
            report = staff.get(re.search(r'href="(/report/[^"]+)"', page).group(1))
            check(f"finished in {steps} steps, with a report", "Finished. Start another" in page and report.status_code == 200 and ("Stage by stage" in report.text) == (shape == "launch"))
        check("nothing of it in the real totals", re.findall(r"<dd>(.*?)</dd>", staff.get("/app").text) == before and "Practice serum" not in staff.get("/app/campaigns?stage=all").text)
        staff.post("/app/practice", f"/app/practice/{pid}/end")
        check("deleted", f"/brand/c/{pid}" not in staff.get("/app/practice").text)

    print("Settings")
    r = admin.post("/app/settings", "/app/settings/do", {"action": "team_add", "name": "Smoke Person", "email": f"smoke{stamp}@example.com", "role": "staff"})
    check("add a teammate with an invite link", "/web/signup" in r.text, flash(r))
    kept = re.findall(r'name="(legal|reg|email|whatsapp|address|sst)"[^>]*?value="([^"]*)"', admin.get("/app/settings").text)
    r = admin.post("/app/settings", "/app/settings/do", {"action": "company", "legal": f"Legal {stamp}", "email": f"help{stamp}@example.com", "whatsapp": "012-345 6789", "team_mail": "1"})
    page = Person(base, args.db).get("/brand").text
    check("ways to reach us show on every page", f"Legal {stamp}" in page and f"help{stamp}@example.com" in page and "wa.me/60123456789" in page, flash(r))
    admin.post("/app/settings", "/app/settings/do", [("action", "company"), ("team_mail", "1")] + [(k, html.unescape(v)) for k, v in dict(kept).items()])
    r = admin.post("/app/settings", "/app/settings/do", {"action": "rules", "default_markup": "30", "min_budget": "1000", "offer_hours": "0", "max_creators": "12"})
    check("bad rules are refused", "must be between" in flash(r), flash(r))
    for typed in ("", "abc"):
        r = admin.post("/app/settings", "/app/settings/do", {"action": "rules", "default_markup": typed, "min_budget": "1000", "offer_hours": "48", "max_creators": "12"})
        check(f"a markup of {typed!r} isn't a markup of 0", "default markup must be between" in flash(r), flash(r))
    print("All good.")


if __name__ == "__main__":
    main()
