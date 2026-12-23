"""Load a roster from a CSV file (a Google Sheet or Excel export). Used by the staff app's import page."""
import csv
import io
import math
from datetime import date

from . import links

MOST = 2_147_483_000  # about what a whole number in the database can hold
PLATFORMS = ("instagram", "tiktok", "youtube", "facebook", "xhs")
ALIASES = {
    "kol": "name", "creator": "name", "full name": "name", "nama": "name", "e-mail": "email", "mail": "email",
    "phone number": "phone", "mobile": "phone", "whatsapp": "phone", "contact": "phone", "city": "location",
    "state": "location", "based in": "location", "niche": "niches", "category": "niches", "language": "languages",
    "ig": "instagram", "tt": "tiktok", "yt": "youtube", "fb": "facebook", "xiaohongshu": "xhs", "red": "xhs", "rednote": "xhs",
    "price": "rate", "fee": "rate", "rate (rm)": "rate", "format": "rate_format", "remarks": "notes", "note": "notes",
}
COLUMNS = ["name", "email", "phone", "location", "niches", "languages", "instagram", "tiktok", "youtube", "facebook", "xhs",
           "rate", "rate_platform", "rate_format", "instagram_followers", "instagram_views", "instagram_er",
           "tiktok_followers", "tiktok_views", "tiktok_er", "notes"]
EXAMPLE = ["Example Creator", "creator@example.com", "012-3456789", "Kuala Lumpur", "Beauty, Food", "Malay, English",
           "examplehandle", "examplehandle", "", "", "", "1500", "instagram", "Reel", "52000", "18000", "4.2",
           "80000", "30000", "6.1", "Delete this row"]


def template():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    writer.writerow(EXAMPLE)
    return "\ufeff" + out.getvalue()


def number(value):
    """'12.5k', 'RM 1,500', '3,200' -> a float; 0 when there is nothing usable."""
    text = str(value or "").lower().replace(",", "").replace("rm", "").replace("%", "").strip()
    factor = 1
    if text.endswith("k"):
        text, factor = text[:-1], 1_000
    elif text.endswith("m"):
        text, factor = text[:-1], 1_000_000
    try:
        value = float(text) * factor
    except ValueError:
        return 0.0
    return max(-MOST, min(value, MOST)) if math.isfinite(value) else 0.0


def ints(values):
    """The record numbers in what a form or an address sent. One that is too long for the database isn't a record."""
    return [int(v) for v in map(str, values) if v.isdecimal() and len(v) < 10]


def as_date(value):
    """A date typed in a form, or False when it isn't one."""
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError:
        return False


def _split(value):
    return [v.strip() for v in (value or "").replace(";", ",").replace("/", ",").split(",") if v.strip()]


def load(env, data):
    """Create or update KOLs from CSV bytes. A row matches an existing KOL by email, then by any handle."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    result = {"created": 0, "updated": 0, "skipped": [], "new_niches": [], "unknown_languages": set()}
    Partner, Account, Rate = env["res.partner"], env["kol.account"], env["kol.rate"]
    headers = [ALIASES.get((h or "").strip().lower(), (h or "").strip().lower()) for h in reader.fieldnames or []]
    if "name" not in headers:
        raise ValueError("The first row must hold the column names, including one called name.")
    lines = list(reader)
    opened = links.expand_all(m.group(0) for raw in lines for v in raw.values() if isinstance(v, str) for m in links.LINK.finditer(v))
    for line, raw in enumerate(lines, 2):
        row = {}
        for key, value in raw.items():
            key = (key or "").strip().lower()
            row[ALIASES.get(key, key)] = (value or "").strip() if isinstance(value, str) else ""
        if not row.get("name"):
            if any(row.values()):
                result["skipped"].append(f"row {line}: no name")
            continue
        if row.get("notes") == "Delete this row":
            continue
        handles = {}
        for platform in PLATFORMS:
            value = row.get(platform)
            if not value:
                continue
            link = links.find(value)
            found = links.profile(opened.get(link, link)) if link else None
            if found:
                handles[found[0]] = {"handle": found[1], "external_id": found[2], "profile_url": found[3]}
            elif "/" in value:
                result["skipped"].append(f"row {line}: {value[:40]} isn't a profile page")
            else:
                handles[platform] = {"handle": value.lstrip("@").strip("/ ")}
        partner = Partner
        if row.get("email"):
            partner = Partner.search([("is_kol", "=", True), ("email", "=ilike", row["email"])], limit=1)
        for platform, account in handles.items():
            partner = partner or Account.search(
                [("platform", "=", platform), ("handle", "=ilike", account["handle"])], limit=1).partner_id
        values = {"name": row["name"], "is_kol": True}
        for column, field in (("email", "email"), ("phone", "phone"), ("location", "kol_location"), ("notes", "kol_notes")):
            if row.get(column):
                values[field] = row[column]
        if row.get("niches"):
            niches = env["kol.niche"]
            for name in _split(row["niches"]):
                niche = niches.search([("name", "=ilike", name)], limit=1)
                if not niche:
                    niche = niches.sudo().create({"name": name[:1].upper() + name[1:]})
                    result["new_niches"].append(niche.name)
                niches |= niche
            values.update(kol_niche_ids=[(6, 0, niches.ids)], kol_niche_locked=True)
        if row.get("languages"):
            languages = env["kol.language"]
            for name in _split(row["languages"]):
                language = languages.search([("name", "=ilike", name)], limit=1)
                languages |= language
                if not language:
                    result["unknown_languages"].add(name)
            values["kol_language_ids"] = [(6, 0, languages.ids)]
        if partner:
            partner.write(values)
            result["updated"] += 1
        else:
            partner = Partner.create({**values, "kol_stage": "roster"})
            result["created"] += 1
        for platform, account in handles.items():
            numbers = {field: number(row.get(f"{platform}_{column}")) for column, field in
                       (("followers", "followers"), ("views", "median_views"), ("er", "engagement_rate"))}
            numbers = {k: (int(v) if k != "engagement_rate" else v) for k, v in numbers.items() if v}
            existing = Account.search([("platform", "=", platform), ("handle", "=ilike", account["handle"])], limit=1)
            if existing:
                if numbers:
                    existing.write(numbers)
            else:
                Account.create({"partner_id": partner.id, "platform": platform, **account, **numbers})
        price = number(row.get("rate"))
        if price:
            platform = row.get("rate_platform", "").lower()
            platform = platform if platform in PLATFORMS else next(iter(handles), partner.kol_account_ids[:1].platform)
            if platform:
                label = row.get("rate_format") or {"instagram": "Reel", "tiktok": "video", "youtube": "video",
                                                   "facebook": "post", "xhs": "note"}[platform]
                rate = Rate.search([("partner_id", "=", partner.id), ("platform", "=", platform),
                                    ("content_format", "=ilike", label)], limit=1)
                if rate:
                    rate.price = price
                else:
                    Rate.create({"partner_id": partner.id, "platform": platform, "content_format": label, "price": price})
    return result
