#!/usr/bin/env python3
"""Import the existing Google Sheet roster into Odoo.

1. In Google Sheets: File > Download > Comma-separated values (.csv).
2. Rename the columns to the ones below (extra columns are ignored):
     name, email, phone, location, niches, languages, instagram, tiktok, youtube, facebook, xhs, notes
   niches and languages: separated by commas, e.g. "Beauty, Food". Handles: without @.
3. Run:  python3 import_roster.py roster.csv --url https://kol.example.com --db ittify --user you@instakol.my
   It asks for your password. Run with --dry-run first to see what would change.

Duplicates: a KOL whose email or any handle already exists is updated, not created twice.
Uses only Python's standard library (xmlrpc), so no installs are needed.
"""
import argparse
import csv
import getpass
import sys
import xmlrpc.client

PLATFORMS = ("instagram", "tiktok", "youtube", "facebook", "xhs")


def split(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file")
    parser.add_argument("--url", required=True)
    parser.add_argument("--db", default="ittify")
    parser.add_argument("--user", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    password = getpass.getpass("Odoo password: ")
    common = xmlrpc.client.ServerProxy(f"{args.url}/xmlrpc/2/common")
    uid = common.authenticate(args.db, args.user, password, {})
    if not uid:
        sys.exit("Login failed.")
    models = xmlrpc.client.ServerProxy(f"{args.url}/xmlrpc/2/object", allow_none=True)

    def call(model, method, *params, **kw):
        return models.execute_kw(args.db, uid, password, model, method, list(params), kw)

    def ids_by_name(model, names):
        ids = []
        for name in names:
            found = call(model, "search", [("name", "=ilike", name)], limit=1)
            if found:
                ids.append(found[0])
            else:
                print(f"  ! unknown {model} '{name}' (add it in Odoo first)")
        return ids

    created = updated = 0
    with open(args.csv_file, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if not row.get("name"):
                continue
            handles = {p: row[p].lstrip("@") for p in PLATFORMS if row.get(p)}
            partner_id = None
            if row.get("email"):
                found = call("res.partner", "search", [("is_kol", "=", True), ("email", "=ilike", row["email"])], limit=1)
                partner_id = found[0] if found else None
            for platform, handle_name in handles.items():
                if partner_id:
                    break
                found = call("kol.account", "search_read", [("platform", "=", platform), ("handle", "=", handle_name)],
                             fields=["partner_id"], limit=1)
                partner_id = found[0]["partner_id"][0] if found else None

            values = {
                "name": row["name"], "is_kol": True, "is_company": False,
                "email": row.get("email") or False, "phone": row.get("phone") or False,
                "kol_location": row.get("location") or False, "kol_notes": row.get("notes") or False,
            }
            if row.get("niches"):
                values["kol_niche_ids"] = [(6, 0, ids_by_name("kol.niche", split(row["niches"])))]
                values["kol_niche_locked"] = True  # tags typed by staff are kept
            if row.get("languages"):
                values["kol_language_ids"] = [(6, 0, ids_by_name("kol.language", split(row["languages"])))]

            action = "update" if partner_id else "create"
            print(f"{action}: {row['name']} {handles}")
            if args.dry_run:
                continue
            if partner_id:
                call("res.partner", "write", [partner_id], values)
                updated += 1
            else:
                partner_id = call("res.partner", "create", values)
                created += 1
            for platform, handle_name in handles.items():
                exists = call("kol.account", "search", [("platform", "=", platform), ("handle", "=", handle_name)], limit=1)
                if not exists:
                    call("kol.account", "create", {"partner_id": partner_id, "platform": platform, "handle": handle_name})
    print(f"Done: {created} created, {updated} updated." + (" (dry run, nothing saved)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
