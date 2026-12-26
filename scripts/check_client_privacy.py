#!/usr/bin/env python3
"""Check that nothing a client or a KOL can open shows InstaKOL's costs or margin.

Run against any instance:
    python3 scripts/check_client_privacy.py --url https://<site> --db ittify --user staff@instakol.my --password ... \
        [--kol-user kol@example.com --kol-password ...]

For every campaign it reads the KOL fees, margins and totals as staff, then fetches what outsiders get
(the client report page and the proposal Excel) and fails if any of those figures or words appear.
"""
import argparse
import io
import re
import sys
import time

import requests

WORDS = re.compile(r"margin|mark-?up|kol fee|agreed fee|proposed rate", re.IGNORECASE)


def figures(amount):
    """The ways an amount could be printed: 6600, 6,600, 6600.00, 6,600.00."""
    if not amount:
        return set()
    whole = f"{amount:,.0f}"
    return {whole, whole.replace(",", ""), f"{amount:,.2f}", f"{amount:.2f}"}


BROWSER = "Mozilla/5.0 (privacy check) Chrome/140 Safari/537.36"


class Patient(requests.Session):
    """The site slows down anyone who opens 600 pages a minute. Wait for the next minute and carry on."""

    def request(self, *args, **kw):
        reply = super().request(*args, **kw)
        while reply.status_code == 429:
            time.sleep(61 - time.time() % 60)
            reply = super().request(*args, **kw)
        return reply


def people(page, outsider, base, problems, priced=True):
    """The creators' pages that this one leads to, [(address, words)]. Public numbers and what a brand pays: no way to reach anybody, and none of our words. `priced`: not so on a list that a company passes on."""
    found = []
    for link in sorted(set(re.findall(r'"(/shortlist/(?:list/)?[\w-]{20,}/[\w-]{20,})"', page.text))):
        reply = outsider.get(base + link)
        seen = re.sub(r"<[^>]+>", " ", reply.text)
        if reply.status_code != 200:
            problems.append(f"{link} is on a page and answers {reply.status_code}")
        if WORDS.search(seen) or re.search(r"[\w.]+@[\w-]+\.\w+|\+?60\d{8,}|\b01\d-?\d{3} ?\d{4}", seen):
            problems.append(f"{link} shows a way to reach somebody, or what is ours alone")
        if not priced and "kv-card" in reply.text:
            problems.append(f"{link} is on a company's own list and shows prices")
        found.append((link, seen))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--brand-user")
    ap.add_argument("--brand-password")
    ap.add_argument("--kol-user")
    ap.add_argument("--kol-password")
    args = ap.parse_args()
    base = args.url.rstrip("/")

    def login(user, password, door="team", lands="/app"):
        session = Patient()
        session.headers["User-Agent"] = BROWSER
        session.get(f"{base}/web/login", params={"db": args.db})
        token = re.search(r'name="csrf_token" value="([^"]+)"', session.get(f"{base}/{door}/login").text).group(1)
        page = session.post(f"{base}/{door}/login", data={"csrf_token": token, "login": user, "password": password})
        if lands not in page.url or "/login" in page.url:
            sys.exit(f"Could not sign in as {user}")
        return session

    def call(session, model, method, *a, **kw):
        reply = session.post(f"{base}/web/dataset/call_kw/{model}/{method}", json={"params": {
            "model": model, "method": method, "args": list(a), "kwargs": kw}}).json()
        return reply.get("result"), (reply.get("error") or {}).get("data", {}).get("message") or (reply.get("error") or {}).get("message")

    staff = login(args.user, args.password)
    outsider = Patient()
    outsider.headers["User-Agent"] = BROWSER
    outsider.get(f"{base}/web/login?db={args.db}")
    problems, checked = [], 0
    campaigns, error = call(staff, "kol.campaign", "search_read", [], fields=[
        "name", "state", "total_fees", "margin", "total_client", "report_url", "shortlist_url"])
    if error:
        sys.exit(f"Could not read campaigns as staff: {error}")
    for campaign in campaigns or []:
        bookings, _err = call(staff, "kol.booking", "search_read", [["campaign_id", "=", campaign["id"]]],
                              fields=["proposed_rate", "agreed_fee", "margin", "client_price", "state"])
        if _err:
            sys.exit(f"Could not read the bookings of {campaign['name']} as staff: {_err}")
        client_prices = set().union(*(figures(b["client_price"]) for b in bookings)) | figures(campaign["total_client"])
        secret = set().union(*(figures(b["proposed_rate"]) | figures(b["agreed_fee"]) | figures(b["margin"]) for b in bookings))
        secret |= figures(campaign["total_fees"]) | figures(campaign["margin"])
        secret -= client_prices  # a KOL fee can equal another KOL's client price by coincidence

        def scan(what, text):
            nonlocal checked
            checked += 1
            text = re.sub(r"\b[A-Z]{2,4}\d{4}-\d+", "", text)  # campaign number 1000 isn't a fee of 1000
            if WORDS.search(text):
                problems.append(f"{campaign['name']}: {what} contains the word '{WORDS.search(text).group(0)}'")
            for figure in secret:
                if len(figure) >= 4 and re.search(rf"(?<![\d,.]){re.escape(figure)}(?![\d,])", text):
                    problems.append(f"{campaign['name']}: {what} contains the internal figure {figure}")

        if campaign["report_url"]:
            page = outsider.get(base + "/report/" + campaign["report_url"].rsplit("/", 1)[1])
            if page.status_code == 200:
                scan("client report", re.sub(r"<[^>]+>", " ", page.text))
        if campaign["shortlist_url"]:
            page = outsider.get(base + "/shortlist/" + campaign["shortlist_url"].rsplit("/", 1)[1])
            if page.status_code == 200:
                scan("client shortlist page", re.sub(r"<[^>]+>", " ", page.text))
                for link, seen in people(page, outsider, base, problems):
                    scan(f"creator's page {link}", seen)
        sheet = staff.get(f"{base}/instakol/campaign/{campaign['id']}/proposal.xlsx")
        if sheet.status_code == 200:
            import openpyxl
            book = openpyxl.load_workbook(io.BytesIO(sheet.content))
            cells = " | ".join(str(c) for ws in book.worksheets for row in ws.iter_rows(values_only=True) for c in row if c is not None)
            if len(book.worksheets) != 1:
                problems.append(f"{campaign['name']}: proposal has {len(book.worksheets)} sheets, expected 1")
            scan("proposal Excel", cells)

    # Nobody without a staff login reaches staff data.
    for path in ("/instakol/payments.xlsx", "/instakol/campaign/1/proposal.xlsx", "/instakol/backup/latest", "/instakol/backup/uploads"):
        reply = outsider.get(base + path, allow_redirects=False)
        checked += 1
        if reply.status_code == 200:
            problems.append(f"{path} opens without a login")
    _res, err = call(outsider, "kol.booking", "search_read", [], fields=["margin"])
    if not err:
        problems.append("kol.booking is readable without a login")

    # What a budget buys is for brands only, and in totals: whoever may try every budget knows what one creator costs.
    checked += 2
    if outsider.get(f"{base}/brand/estimate?budget=20000").status_code != 404:
        problems.append("/brand/estimate answers somebody without a login")
    if args.brand_user:
        estimate = login(args.brand_user, args.brand_password, "brand", "/brand").get(f"{base}/brand/estimate?budget=20000").json()
        if set(estimate) - {"creators", "views", "views_text", "mix", "open", "spent"}:
            problems.append(f"/brand/estimate gives more than totals: {sorted(estimate)}")

    if args.kol_user:
        kol = login(args.kol_user, args.kol_password, "creator", "/my/kol")
        for model, fields in (("kol.booking", ["client_price", "margin"]), ("kol.campaign", ["margin", "total_fees"])):
            res, err = call(kol, model, "search_read", [], fields=fields)
            checked += 1
            if not err:
                problems.append(f"A KOL login can read {model} {fields}")
        jobs = set()
        for path in ("/my/kol", "/my/kol/money", "/my/kol/campaigns"):
            page = kol.get(base + path).text
            jobs |= set(re.findall(r"/my/kol/booking/(\d+)", page))
            text = re.sub(r"<[^>]+>", " ", page)
            checked += 1
            if WORDS.search(text) or re.search(r"client price", text, re.IGNORECASE):
                problems.append(f"KOL portal page {path} mentions margin or client price")
        for job in sorted(jobs, key=int):  # one page holds every stage they do in that campaign
            page = kol.get(f"{base}/my/kol/booking/{job}").text
            papers = [kol.get(base + path).text for path in sorted(set(re.findall(r'"(/my/kol/agreement/\d+|/my/kol/booking/\d+/talk)[#"]', page)))]  # what they agreed to, and what was written
            text = re.sub(r"<[^>]+>", " ", " ".join([page, *papers]))
            checked += len(papers)
            here, _err = call(staff, "kol.booking", "search_read", [["id", "=", int(job)]], fields=["campaign_id", "partner_id"])
            mine, _err = call(staff, "kol.booking", "search_read", [["campaign_id", "=", here[0]["campaign_id"][0]], ["partner_id", "=", here[0]["partner_id"][0]]],
                              fields=["proposed_rate", "agreed_fee", "client_price"]) if here else ([], None)
            theirs = set().union(*(figures(b["proposed_rate"]) | figures(b["agreed_fee"]) for b in mine), figures(sum(b["agreed_fee"] for b in mine)), figures(sum(b["proposed_rate"] for b in mine))) if mine else set()
            checked += 1
            for figure in set().union(*(figures(b["client_price"]) for b in mine), figures(sum(b["client_price"] for b in mine))) - theirs if mine else ():
                if len(figure) >= 4 and re.search(rf"(?<![\d,.]){re.escape(figure)}(?![\d,])", text):
                    problems.append(f"The creator's page for booking {job} shows what the client pays ({figure})")
            if WORDS.search(text):
                problems.append(f"The creator's page for booking {job} mentions '{WORDS.search(text).group(0)}'")

        # Before their yes a creator never reads who a job is for: not on the job, a deal, or a list.
        me = here[0]["partner_id"][0] if jobs and here else 0

        # Their price card: the creator reads what they get, a brand what it pays, and whoever has the link without a login neither.
        fees, _err = call(staff, "kol.rate", "search_read", [["partner_id", "=", me]], fields=["price"])
        pays = set(re.findall(r"Brands pay RM[\s\u00a0]([\d,.]*\d)", re.sub(r"<[^>]+>", "", staff.get(f"{base}/app/k/{me}").text)))
        own = set().union(*(figures(f["price"]) for f in fees or [])) if fees else set()
        has = lambda page, amounts: sorted(a for a in amounts if len(a) >= 3 and re.search(rf"RM[\s\u00a0]?{re.escape(a)}(?![\d,])", re.sub(r"<[^>]+>", " ", page.text)))  # noqa: E731
        page = kol.get(base + "/my/kol/page")
        before = re.search(r'id="ko-link"[^>]*value="[^"]*?(/card/[\w-]+)"', page.text)
        if not before:
            page = kol.post(base + "/my/kol/page", data={"csrf_token": re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1), "action": "on"})
        link = (before or re.search(r'id="ko-link"[^>]*value="[^"]*?(/card/[\w-]+)"', page.text) or [0, ""])[1]
        checked += 4
        if not fees or not pays or not link:
            problems.append(f"The price card couldn't be checked: fees {bool(fees)}, what brands pay {bool(pays)}, link {bool(link)}")
        if has(page, pays - own) or not has(page, own):
            problems.append(f"The creator's own page shows what a brand pays, or not what they get: {has(page, pays - own)}")
        if kol.get(f"{base}/brand/estimate?budget=20000").status_code != 404:
            problems.append("/brand/estimate answers a creator")
        for who, seen in (("the creator", kol.get(base + link)), ("somebody without a login", outsider.get(base + link))):
            if has(seen, pays | own) or WORDS.search(re.sub(r"<[^>]+>", " ", seen.text)):
                problems.append(f"{link} shows {who} a price: {has(seen, pays | own)}")
        if args.brand_user:
            seen = login(args.brand_user, args.brand_password, "brand", "/brand").get(base + link)
            checked += 1
            if has(seen, own - pays) or not has(seen, pays) or WORDS.search(re.sub(r"<[^>]+>", " ", seen.text)):
                problems.append(f"{link} shows a brand a fee, or not what it pays: {has(seen, own - pays)}")
        if not before:
            kol.post(base + "/my/kol/page", data={"csrf_token": re.search(r'name="csrf_token" value="([^"]+)"', kol.get(base + "/my/kol/page").text).group(1), "action": "off"})
        said_yes, _err = call(staff, "kol.booking", "search_read", [["partner_id", "=", me], "|", ["is_own", "=", True], ["state", "not in", ["offered", "declined", "cancelled", "shortlisted", "proposed"]]], fields=["campaign_id"])
        known = {b["campaign_id"][0] for b in said_yes or []}
        open_book, _err = call(staff, "kol.campaign", "search_read", [["id", "in", list(known)]], fields=["name", "product_name", "client_id"])
        hidden, _err = call(staff, "kol.campaign", "search_read", [["hide_brand", "=", True], ["is_own", "=", False], ["is_practice", "=", False]], fields=["name", "product_name", "client_id"])
        board = kol.get(base + "/my/kol/deals").text
        pages = {path: kol.get(base + path).text for path in ["/my/kol", "/my/kol/deals", "/my/kol/campaigns", *sorted(set(re.findall(r'"(/my/kol/deals/\d+)"', board)))]}
        pages.update({f"/my/kol/booking/{job}": kol.get(f"{base}/my/kol/booking/{job}").text for job in jobs})
        names = {name for c in hidden or [] if c["id"] not in known for name in (c["name"], c["product_name"], c["client_id"][1].split(",")[0]) if name and len(name) > 4}
        read = " | ".join(str(name) for c in open_book or [] for name in (c["name"], c["product_name"], c["client_id"][1].split(",")[0]))
        names = {name for name in names if name not in read}  # the same brand or product on a job they did say yes to
        for path, page in pages.items():
            checked += 1
            text = re.sub(r"<[^>]+>", " ", page.split('id="main"')[-1])
            for name in names:
                if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text):
                    problems.append(f"{path} names {name} before the creator said yes")

    if args.brand_user:
        brand = login(args.brand_user, args.brand_password, "brand", "/brand")
        home = brand.get(base + "/brand").text
        everyone, _err = call(staff, "res.partner", "search_read", [["is_kol", "=", True]], fields=["name"])
        ours = sorted(set(int(x) for x in re.findall(r"/brand/c/(\d+)", home)))
        worked, _err = call(staff, "kol.booking", "search_read", [["campaign_id", "in", ours], "|", ["is_own", "=", True], ["state", "in", ["approved", "posted", "insights_due", "insights_ok", "billed", "paid"]]], fields=["partner_id"])
        friends = {b["partner_id"][0] for b in worked or []}

        def strangers(text, what, more=()):
            """A page may name creators who said yes to this company, or are on its own list, and nobody else."""
            mine = {p["name"] for p in everyone or [] if p["id"] in friends} | set(more)
            for name in {p["name"] for p in everyone or [] if p["id"] not in friends and len(p["name"] or "") > 5} - mine:
                if name in text and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text):
                    problems.append(f"{what} names {name}, whom this company doesn't know")

        plain = lambda page: re.sub(r"<[^>]+>", " ", page.text)  # noqa: E731
        lists = brand.get(base + "/brand/creators/lists")
        own_list = plain(brand.get(base + "/brand/creators"))
        for path in ["/brand/creators/lists", "/brand/creators/worked", *sorted(set(re.findall(r'"(/brand/creators/lists/\d+)"', lists.text)))]:
            page = brand.get(base + path)
            checked += 1
            if WORDS.search(plain(page)):
                problems.append(f"{path} mentions '{WORDS.search(plain(page)).group(0)}'")
            strangers(plain(page), path, [p["name"] for p in everyone or [] if p["name"] and p["name"] in own_list])
            for link in re.findall(r'id="list-link"[^>]*value="[^"]*?(/shortlist/list/[^"]+)"', page.text):
                seen = plain(outsider.get(base + link))
                checked += 1
                if WORDS.search(seen) or re.search(r"[\w.]+@[\w-]+\.\w+|\bRM\s?\d|\+?60\d{8,}", seen):
                    problems.append(f"{link} shows a price or a way to reach somebody")
                checked += len(people(outsider.get(base + link), outsider, base, problems, priced=False))
        for cid in ours:
            mine = [c for c in campaigns or [] if c["id"] == cid]
            first, _err = call(staff, "kol.campaign", "read", [cid], ["first_ids"])
            asked_first = set(first[0]["first_ids"]) if first else set()
            bookings, _err = call(staff, "kol.booking", "search_read", [["campaign_id", "=", cid]],
                                  fields=["proposed_rate", "agreed_fee", "margin", "client_price", "state", "partner_id", "is_own"])
            pages = [brand.get(f"{base}/brand/c/{cid}{part}") for part in ("", "/calendar", "/add")]  # the calendar page also carries its numbers as data
            pages += [brand.get(base + path) for path in sorted(set(re.findall(rf'"(/brand/c/{cid}/(?:agreement|talk)/\d+)[#"]', pages[0].text)))]
            text = " ".join(re.sub(r"<[^>]+>", " ", page.text) for page in pages if page.status_code == 200)
            text = re.sub(r'"minimum": [\d.]+', "", text)  # the smallest budget a brand can have, which may equal a fee
            checked += len(pages)
            prices = set().union(*(figures(b["client_price"]) for b in bookings)) if bookings else set()
            for b in bookings or []:
                for figure in (figures(b["proposed_rate"]) | figures(b["agreed_fee"]) | figures(b["margin"])) - prices:
                    if len(figure) >= 4 and re.search(rf"(?<![\d,.]){re.escape(figure)}(?![\d,])", text):
                        problems.append(f"Brand page for campaign {cid} shows the internal figure {figure}")
                known = any(o["partner_id"] == b["partner_id"] and o["state"] not in ("proposed", "shortlisted", "offered", "declined", "cancelled") for o in bookings)  # said yes to another stage
                known = known or b["partner_id"][0] in asked_first  # it asked for them by name, because they worked together or it came from their own page
                if b["state"] in ("shortlisted", "offered", "declined") and not known and not b["is_own"] and b["partner_id"][1] in text:  # its own people it knows
                    problems.append(f"Brand page for campaign {cid} names {b['partner_id'][1]} before they accepted")
            if WORDS.search(text):
                problems.append(f"Brand page for campaign {cid} mentions '{WORDS.search(text).group(0)}'")
            choose = brand.get(f"{base}/brand/c/{cid}/choose")
            if choose.url.endswith("/choose"):
                checked += 1
                strangers(plain(choose), f"/brand/c/{cid}/choose", [p["name"] for p in everyone or [] if p["id"] in asked_first])  # it asked for them by name
                if WORDS.search(plain(choose)):
                    problems.append(f"/brand/c/{cid}/choose mentions '{WORDS.search(plain(choose)).group(0)}'")
        others = [c for c in campaigns or [] if str(c["id"]) not in re.findall(r"/brand/c/(\d+)", home)]
        for c in others[:5]:
            checked += 1
            if brand.get(f"{base}/brand/c/{c['id']}", allow_redirects=False).status_code == 200:
                problems.append(f"Brand login can open another campaign ({c['id']})")

    print(f"{checked} checks on {len(campaigns or [])} campaigns")
    for problem in problems:
        print("PROBLEM:", problem)
    print("OK: no costs or margins visible to clients or KOLs" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
