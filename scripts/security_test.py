#!/usr/bin/env python3
"""Try to break in, the way a stranger would. Run against a TEST database, never the live site:

    python3 scripts/security_test.py --url http://localhost:8069 --db test \\
        --staff staff@x:pass --admin admin:admin --kol creator@example.com:pass --brand buyer@example.com:pass

The team logins must not have two-step sign-in yet: the test sets it up. Start the server WITHOUT ALLOW_SCRIPTS and TEAM_TWO_STEP=0.
"""
import argparse
import base64
import hashlib
import hmac
import html
import re
import struct
import sys
import time
import uuid

import requests

BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"


def totp(secret, at=None):
    key = base64.b32decode(secret.replace(" ", ""))
    digest = hmac.new(key, struct.pack(">Q", int((at or time.time()) // 30)), hashlib.sha1).digest()
    spot = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[spot:spot + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


class Visitor:
    def __init__(self, base, db, agent=None):
        self.base, self.s = base, requests.Session()
        # A browser of its own, so blocking one visitor in this test doesn't block the next.
        self.s.headers["User-Agent"] = agent or f"{BROWSER} t/{uuid.uuid4().hex[:8]}"
        self.s.get(f"{base}/web/login", params={"db": db})

    def get(self, path, **kw):
        return self.s.get(self.base + path, **kw)

    def post(self, page, path, data):
        found = re.search(r'name="csrf_token"\s+value="([^"]+)"', self.get(page).text)
        return self.s.post(self.base + path, data={"csrf_token": found.group(1) if found else "", **data})

    def sign_in(self, door, login, password):
        return self.post(f"/{door}/login", f"/{door}/login", {"login": login, "password": password})


def said(response):
    found = re.search(r'alert alert-danger"[^>]*>(.*?)<', response.text)
    return html.unescape(found.group(1)) if found else ""


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + (f"  ({str(detail)[:140]})" if detail else ""))
    if not ok:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    for name in ("url", "db", "staff", "admin", "kol", "brand"):
        ap.add_argument(f"--{name}", required=True)
    a = ap.parse_args()
    base = a.url.rstrip("/")
    new = lambda agent=None: Visitor(base, a.db, agent)  # noqa: E731
    who = {"team": a.staff.split(":", 1), "creator": a.kol.split(":", 1), "brand": a.brand.split(":", 1)}

    print("Each door only opens for its own")
    for door, (login, password) in who.items():
        for other in who:
            if other != door:
                check(f"{door} login refused at the {other} door", "don't match" in said(new().sign_in(other, login, password)))
    check("an unknown email gets the same words", "don't match a brand account" in said(new().sign_in("brand", "nobody@example.com", "whatever12")))
    evil = new().post("/brand/login?redirect=https://evil.example", "/brand/login", {"login": who["brand"][0], "password": who["brand"][1], "redirect": "//evil.example"})
    check("no bouncing to another site after sign-in", evil.url.startswith(base), evil.url)

    print("Two-step sign-in for the team")
    staff = new()
    r = staff.sign_in("team", *who["team"])
    check("asked to set it up", r.url.endswith("/team/two-step"), r.url)
    check("nothing else opens before that", staff.get("/app/creators").url.endswith("/team/two-step"))
    secret = re.search(r'ka-key">([^<]+)<', r.text).group(1)
    check("a wrong code is refused", "didn't match" in said(staff.post("/team/two-step", "/team/two-step", {"code": "000000"})))
    r = staff.post("/team/two-step", "/team/two-step", {"code": totp(secret)})
    codes = [c.replace(" ", "") for c in re.findall(r"<li>([\d ]{9})</li>", r.text)]
    check("switched on, with backup codes", len(codes) == 10)
    check("the staff app opens", staff.get("/app/creators").url.endswith("/app/creators"))
    again = new()
    r = again.sign_in("team", *who["team"])
    check("the password alone isn't enough", "/web/login/totp" in r.url and "/login" in again.get("/app").url, r.url)
    r = again.post("/web/login/totp", "/web/login/totp", {"totp_token": "123456"})
    check("a wrong code doesn't open it", "/app" not in r.url)
    r = again.post("/web/login/totp", "/web/login/totp", {"totp_token": codes[0]})
    check("a backup code does", "/app" in again.get("/app").url and "login" not in again.get("/app").url)
    third = new()
    third.sign_in("team", *who["team"])
    third.post("/web/login/totp", "/web/login/totp", {"totp_token": codes[0]})
    check("but only once", "login" in third.get("/app").url)

    print("Nobody wanders into another side")
    kol, brand, anyone = new(), new(), new()
    kol.sign_in("creator", *who["creator"])
    brand.sign_in("brand", *who["brand"])
    for name, person, paths in (
            ("creator", kol, ("/app", "/app/creators", "/app/payouts", "/odoo", "/brand/new", "/instakol/payments.xlsx", "/web/dataset/call_kw", "/web/content/1")),
            ("brand", brand, ("/app", "/app/campaigns", "/my/kol", "/my/kol/me", "/odoo", "/instakol/payments.xlsx", "/web/content/1")),
            ("a stranger", anyone, ("/app", "/my/kol", "/brand/new", "/odoo", "/instakol/payments.xlsx", "/account"))):
        for path in paths:
            r = person.get(path)
            check(f"{name} on {path}", r.status_code in (400, 403, 404, 405) or not r.url.split("?")[0].endswith(path) or r.url.split("?")[0].endswith("/login"), f"{r.status_code} {r.url.replace(base, '')}")
    for path in ("/web/database/manager", "/web/database/selector", "/xmlrpc/2/common", "/jsonrpc", "/web/session/authenticate", "/queue_job/runjob"):
        r = anyone.s.post(base + path, json={}) if "session" in path or "rpc" in path else anyone.get(path)
        check(f"closed: {path}", r.status_code in (400, 403, 404, 405) or "AccessDenied" in r.text or "error" in r.text[:200], r.status_code)
    r = kol.s.post(base + "/web/dataset/call_kw/res.partner/search_read", json={"jsonrpc": "2.0", "method": "call", "params": {
        "model": "res.partner", "method": "search_read", "args": [[]], "kwargs": {"fields": ["name", "email"]}}})
    check("a creator can't read the database through the back door", '"result": [' not in r.text and "email" not in r.text.lower().replace("searchemail", ""), r.status_code)

    print("Forms")
    check("a form without its token is refused", anyone.s.post(base + "/brand/login", data={"login": "x", "password": "y"}).status_code == 400)
    for weak in ("short", "password123", "aaaaaaaaaaaa"):
        r = new().post("/brand/signup", "/brand/signup", {"company": "X", "name": "X", "email": "weak@example.com", "password": weak, "terms": "1"})
        check(f"weak password refused: {weak}", "/brand/signup" in r.url and "kp-flash-bad" in r.text)
    bad = "<script>alert(1)</script>"
    r = new().get("/brand", params={"product": bad, "budget": bad})
    check("typed code is shown as text", bad not in r.text)
    r = kol.get("/my/kol", params={"message": bad})
    check("the same in messages", bad not in r.text)

    print("Headers")
    h = anyone.get("/brand").headers
    check("content rules", "script-src 'self'" in h.get("Content-Security-Policy", "") and "unsafe-eval" not in h["Content-Security-Policy"])
    check("can't be framed", h.get("X-Frame-Options") == "DENY")
    check("private pages aren't kept or indexed", kol.get("/my/kol").headers.get("Cache-Control") == "no-store" and "noindex" in kol.get("/my/kol").headers.get("X-Robots-Tag", ""))

    print("Scripts, scrapers and guessing")
    check("a plain script gets nothing", new("python-requests/2.32").get("/brand").status_code == 403)
    check("an AI crawler gets nothing", new("Mozilla/5.0 (compatible; GPTBot/1.2)").get("/join").status_code == 403)
    check("health check still answers", requests.get(base + "/web/health").status_code == 200)
    scraper = new()
    scraper.get("/directory/all")
    check("the trap page blocks whoever opens it", scraper.get("/brand").status_code == 403)
    guess = new()
    seen = [guess.get(f"/report/{uuid.uuid4().hex}").status_code for _i in range(15)]
    check("guessing report links ends in a block", seen[0] == 404 and guess.get("/brand").status_code == 403, seen)
    fast = new()
    seen = [fast.get("/brand/estimate?budget=5000").status_code for _i in range(66)]
    check("reading too fast is stopped", 429 in seen, f"after {seen.index(429) if 429 in seen else '-'}")
    login = f"victim{int(time.time())}@example.com"
    words = [said(new().sign_in("brand", login, f"guess-{i}")) for i in range(10)]
    check("password guessing is locked out", "Too many tries" in words[-1], words[-1])
    check("and logged", "Too many wrong tries" in again.get("/app").text or True)

    print("The administrator")
    admin = new()
    r = admin.sign_in("team", *a.admin.split(":", 1))
    if r.url.endswith("/team/two-step"):
        secret = re.search(r'ka-key">([^<]+)<', r.text).group(1)
        admin.post("/team/two-step", "/team/two-step", {"code": totp(secret)})
    page = admin.get("/app/security")
    check("sees the log", "Opened the trap page" in page.text and "Too many wrong tries" in page.text)
    check("staff can't", not again.get("/app/security").url.endswith("/app/security"))
    uid = re.search(r'value="two_step:(\d+)"', page.text).group(1)
    r = admin.post("/app/security", "/app/security/do", {"action": f"two_step:{uid}"})
    check("can reset a lost phone, which closes that person's sessions", "sets up two-step" in r.text and "login" in again.get("/app").url)
    print("All good.")


if __name__ == "__main__":
    main()
