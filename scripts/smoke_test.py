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
import io
import re
import sys
import time

import requests

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cfc0f01f000500"
                    "01ff5cd2e5a90000000049454e44ae426082")


class Person:
    def __init__(self, base, db, login=None, door="team"):
        self.base, self.s = base, requests.Session()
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


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    for name in ("url", "db", "staff", "manager", "admin", "kol"):
        ap.add_argument(f"--{name}", required=True)
    args = ap.parse_args()
    base, stamp = args.url.rstrip("/"), str(int(time.time()))
    staff, manager, admin = (Person(base, args.db, getattr(args, n)) for n in ("staff", "manager", "admin"))
    kol = Person(base, args.db, args.kol, "creator")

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
                                "/app/queue/insights_overdue", "/app/queue/tracking_errors", "/app/queue/details_missing"]),
                       (manager, ["/app/payouts", "/app/payouts?show=paid"]), (admin, ["/app/settings"])):
        for path in paths:
            check(path, who.get(path).status_code == 200)

    print("Load creators")
    csv = ("name,email,phone,ig,niche,languages,rate,instagram_followers,instagram_views\n"
           f"Import {stamp},import{stamp}@example.com,012-3456789,@import{stamp},Beauty,Malay,\"1,200\",52k,18k\n,,,,,,,,\n")
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("roster.csv", io.BytesIO(csv.encode()), "text/csv")})
    check("CSV import", "1 added" in flash(r), flash(r))
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("roster.csv", io.BytesIO(csv.encode()), "text/csv")})
    check("same file again updates", "0 added, 1 updated" in flash(r), flash(r))
    r = staff.post("/app/creators/add", "/app/creators/import", files={"file": ("x.csv", io.BytesIO(b"a,b\n1,2"), "text/csv")})
    check("a file without names is refused", "column names" in flash(r), flash(r))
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

    print("Run a campaign")
    today = datetime.date.today()
    r = staff.post("/app/campaigns/new", "/app/campaigns/new", {
        "name": f"Smoke {stamp}", "client": "Smoke Client Sdn Bhd", "brief": "Test brief", "budget": "20,000",
        "start_date": str(today), "end_date": str(today + datetime.timedelta(days=10))})
    cid = re.search(r"campaign=(\d+)", r.url).group(1)
    check("created, creators ranked", "Who fits" in r.text and "Budget left" in r.text, flash(r))
    login = args.kol.split(":")[0]
    kid = re.search(r"/app/k/(\d+)", staff.get("/app/creators", params={"filtered": 1, "q": login.split("@")[0]}).text).group(1)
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
    for bid in bids:
        r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/sheet", {"do": f"approve:{bid}"})
        check("approve", "locked" in flash(r), flash(r))
    for action, word in (("client_approved", "Confirmed"), ("start", "Live")):
        r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/do", {"action": action})
        check(action, word in r.text, flash(r))

    home = kol.get("/my/kol").text
    booking = next(b for b in bids if f"/my/kol/booking/{b}" in home or kol.get(f"/my/kol/booking/{b}").url.endswith(b))
    other = next(b for b in bids if b != booking)
    check("creator sees the job", f"Smoke {stamp}" in kol.get(f"/my/kol/booking/{booking}").text)
    check("creator can't open someone else's", not kol.get(f"/my/kol/booking/{other}").url.endswith(other))
    r = kol.post(f"/my/kol/booking/{booking}", f"/my/kol/booking/{booking}/post", {"url": f"https://www.instagram.com/reel/S{stamp}/"})
    check("creator adds the post", "instagram" in r.text.lower(), flash(r))
    r = staff.post(f"/app/c/{cid}", f"/app/c/{cid}/post", {"booking_id": other, "url": f"https://www.tiktok.com/@x/video/7{stamp}"})
    check("staff add a post", "Post added" in flash(r), flash(r))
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
    check("client report has the numbers and no fees", "/report/" in r.url and "9K" in client and "2,000" not in client and "argin" not in client)

    print("Pay")
    page = manager.get("/app/payouts").text
    check("payout is waiting with bank details", f'value="{booking}"' in page and "IC number" in page)
    r = manager.post("/app/payouts", "/app/payouts/do", {"action": "download", "ids": booking})
    check("Excel for finance", r.content[:2] == b"PK", r.headers.get("Content-Disposition", ""))
    r = staff.post("/app", "/app/payouts/do", {"action": "paid", "ids": booking})
    check("staff can't mark paid", f'value="{booking}"' in manager.get("/app/payouts").text)
    r = manager.post("/app/payouts", "/app/payouts/do", {"action": "paid", "ids": booking})
    check("marked as paid", "Marked as paid: 1" in flash(r), flash(r))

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
    r = new.post("/my/kol/me", "/my/kol/accounts", {"action": "add", "link_1": f"instagram.com/join{stamp}", "followers_1": "9m", "views_1": "9m", "price_1": "5"})
    check("an account added later waits to be checked", "To check" in staff.get(page).text and "9M" not in kol.get("/brand/estimate?budget=1000").text)

    print("Practice campaign")
    before = re.findall(r"<dd>(.*?)</dd>", staff.get("/app").text)
    r = staff.post("/app/practice", "/app/practice", {"product": "Practice serum", "budget": "8000"})
    pid = r.url.rsplit("/", 1)[-1]
    check("plan is ready", "creators for your budget" in re.sub(r"<[^>]+>|\s+", " ", r.text).replace("  ", " "), r.url)
    check("a creator can't open it", f"/brand/c/{pid}" not in kol.get(f"/brand/c/{pid}").url)
    for _step in range(12):
        page = staff.get(f"/brand/c/{pid}").text
        if "Finished. Start another" in page:
            break
        r = staff.post(f"/brand/c/{pid}", f"/app/practice/{pid}/next")
        check("step", flash(r).startswith("Done"), flash(r))
    check("finished with a report", "Finished. Start another" in page and staff.get(re.search(r'href="(/report/[^"]+)"', page).group(1)).status_code == 200)
    check("nothing of it in the real totals", re.findall(r"<dd>(.*?)</dd>", staff.get("/app").text) == before and "Practice serum" not in staff.get("/app/campaigns?stage=all").text)
    staff.post("/app/practice", f"/app/practice/{pid}/end")
    check("deleted", f"/brand/c/{pid}" not in staff.get("/app/practice").text)

    print("Settings")
    r = admin.post("/app/settings", "/app/settings/do", {"action": "team_add", "name": "Smoke Person", "email": f"smoke{stamp}@example.com", "role": "staff"})
    check("add a teammate with an invite link", "/web/signup" in r.text, flash(r))
    r = admin.post("/app/settings", "/app/settings/do", {"action": "rules", "default_markup": "30", "min_budget": "1000", "offer_hours": "0", "max_creators": "12"})
    check("bad rules are refused", "must be between" in flash(r), flash(r))
    print("All good.")


if __name__ == "__main__":
    main()
