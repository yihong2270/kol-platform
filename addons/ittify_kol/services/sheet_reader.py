"""Reads a company's own creator list, however it was typed: Excel or CSV, several sheets, titles above the headings,
links hidden behind words, two platforms in one cell. Gives back rows plus a guess at what each column holds.
Claude makes a better guess when it's connected (services/ai.py); this one works without it."""
import csv
import io
import re
import zipfile

from . import links

MAX_ROWS, MAX_COLS, MAX_SHEETS, MAX_UNPACKED = 3000, 60, 20, 80 * 1024 * 1024
PLATFORM_WORDS = {
    "instagram": ("instagram", "insta", "ig"), "tiktok": ("tiktok", "tik tok", "tt", "douyin"), "youtube": ("youtube", "yt", "youtuber"),
    "facebook": ("facebook", "fb"), "xhs": ("xhs", "xiaohongshu", "xiao hong shu", "red", "rednote", "little red book", "小红书", "小红书号"),
}
HOSTS = links.HOSTS
FIELD_WORDS = [  # first match wins, so the more specific ones come first
    ("email", ("email", "e-mail", "emel", "邮箱", "电邮")), ("phone", ("phone", "mobile", "whatsapp", "contact no", "contact number", "no tel", "tel", "hp", "h/p", "wechat", "电话", "联系")),
    ("followers", ("follower", "followers", "subs", "subscriber", "pengikut", "粉丝", "fans", "following size", "reach size")),
    ("views", ("avg view", "average view", "views", "tontonan", "浏览", "观看", "avg reach")), ("er", ("engagement", "er", "互动率")),
    ("fee", ("rate", "fee", "price", "cost", "quotation", "quote", "budget", "harga", "bayaran", "rm", "报价", "价格", "费用")),
    ("niche", ("niche", "category", "categories", "genre", "content type", "vertical", "kategori", "类别", "领域")),
    ("location", ("location", "city", "state", "based", "area", "lokasi", "bandar", "地区", "城市")), ("language", ("language", "lang", "bahasa", "语言")),
    ("tags", ("tag", "tier", "campaign", "status", "group", "batch", "标签")), ("note", ("note", "remark", "comment", "catatan", "备注", "feedback", "pic", "manager")),
    ("handle", ("handle", "username", "user name", "account", "social", "link", "url", "profile", "id", "akaun", "账号", "链接")),
    ("name", ("name", "kol", "influencer", "creator", "talent", "nama", "名字", "姓名", "昵称", "博主", "达人")),
]
FIELDS = ("name", "handle", "instagram", "tiktok", "youtube", "facebook", "xhs", "followers", "views", "er", "fee", "email", "phone", "niche", "location",
          "language", "tags", "note", "skip")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LINK = links.LINK


class SheetError(Exception):
    pass


def amount(text):
    """The first number in a cell: "RM 1,200", "2.5k", "1.2万", "800-1000 per post"."""
    hit = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(万|[kKmM](?![a-zA-Z]))?", text or "")
    if not hit:
        return 0.0
    return float(hit.group(1).replace(",", "")) * {"万": 10_000, "k": 1000, "m": 1_000_000}.get((hit.group(2) or "").lower(), 1)


def _clean(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\s+", " ", str(value).replace("\u200b", "").replace("\xa0", " ")).strip()[:600]


def _excel(data):
    import openpyxl
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as box:  # a small file that unpacks into gigabytes is an attack
            if sum(i.file_size for i in box.infolist()) > MAX_UNPACKED:
                raise SheetError("That file is too big to open.")
        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except SheetError:
        raise
    except Exception as exc:
        raise SheetError("That file couldn't be opened. Save it as .xlsx or .csv and try again.") from exc
    sheets = []
    for sheet in book.worksheets[:MAX_SHEETS]:
        if sheet.sheet_state != "visible":
            continue
        rows = []
        for row in sheet.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS):
            cells = []
            for cell in row:
                text = _clean(cell.value)
                target = getattr(cell.hyperlink, "target", None) if cell.hyperlink else None
                if target and LINK.search(target) and not LINK.search(text):
                    text = f"{text} {target}".strip()
                cells.append(text)
            rows.append(cells)
        sheets.append((sheet.title, rows))
    return sheets


def _old_excel(data):
    try:
        import xlrd
        book = xlrd.open_workbook(file_contents=data)
        return [(s.name, [[_clean(v) for v in s.row_values(r)[:MAX_COLS]] for r in range(min(s.nrows, MAX_ROWS))]) for s in book.sheets()[:MAX_SHEETS]]
    except Exception as exc:
        raise SheetError("That old Excel file couldn't be opened. Save it as .xlsx and try again.") from exc


def _csv(data):
    for encoding in ("utf-8-sig", "utf-16", "gb18030", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:6000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [("List", [[_clean(v) for v in row[:MAX_COLS]] for _i, row in zip(range(MAX_ROWS), csv.reader(io.StringIO(text), dialect))])]


def read(data, filename=""):
    """[{sheet, columns: [heading], rows: [[text]]}] for every sheet that holds a table."""
    if data[:4] == b"PK\x03\x04":
        sheets = _excel(data)
    elif data[:4] == b"\xd0\xcf\x11\xe0":
        sheets = _old_excel(data)
    elif b"\x00" in data[:2000] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise SheetError("Upload an Excel (.xlsx) or CSV file.")
    else:
        sheets = _csv(data)
    tables = []
    for title, rows in sheets:
        table = _table(title, rows)
        if table:
            tables.append(table)
    if not tables:
        raise SheetError("No list was found in that file. It needs a row of headings with people under it.")
    opened = links.expand_all(m.group(0) for t in tables for r in t["rows"] for c in r for m in LINK.finditer(c))
    if opened:
        for table in tables:
            table["rows"] = [[LINK.sub(lambda m: opened.get(m.group(0), m.group(0)), c) for c in r] for r in table["rows"]]
    return tables


def _table(title, rows):
    rows = [r for r in rows if any(r)]
    if len(rows) < 1:
        return None
    best, at = -1.0, 0
    for i, row in enumerate(rows[:15]):
        filled = [c for c in row if c]
        if len(filled) < 2 and not (i == 0 and len(rows[1:2]) and guess_heading(filled[0]) != "skip"):
            continue  # one lonely cell is a title, unless the whole list is one column
        known = sum(1 for c in filled if len(c) < 60 and not LINK.search(c) and guess_heading(c) != "skip")
        score = known * 2 + min(len(filled), 8) * 0.2 - i * 0.05 - (3 if any(LINK.search(c) or EMAIL.search(c) for c in filled) else 0)
        if score > best:
            best, at = score, i
    has_heads = best >= 2 or (at == 0 and best >= 1.5)
    body = rows[at + 1:] if has_heads else rows
    width = max((max((n for n, c in enumerate(r, 1) if c), default=0) for r in rows), default=0)
    if not body or not width:
        return None
    heads = [(rows[at][n] if has_heads and n < len(rows[at]) else "") or f"Column {n + 1}" for n in range(width)]
    return {"sheet": title[:60], "columns": heads, "rows": [(r + [""] * width)[:width] for r in body]}


def platform_of(text):
    plain = f" {re.sub(r'[^a-z0-9 ]+', ' ', (text or '').lower())} "
    for platform, words in PLATFORM_WORDS.items():
        if any((f" {w} " in plain) if w.isascii() else (w in (text or "")) for w in words):
            return platform
    return ""


def _is_platform_word(text):
    return any(text.lower() in words for words in PLATFORM_WORDS.values()) or text.lower() in ("link", "here", "profile", "yes", "no")


def _said(word, heading):
    """Whether a heading has this word. A word counts from where it begins, or "Instagram" would be a column of tags, and one of three letters or fewer stands alone, or "Influencer" would be an ER."""
    if not word.isascii():
        return word in heading
    return bool(re.search(rf"(?<![a-z]){re.escape(word)}" + (r"s?(?![a-z])" if len(word) < 4 else ""), heading))


def guess_heading(text):
    low = (text or "").lower()
    for field, words in FIELD_WORDS:
        if any(_said(w, low) for w in words):
            platform = platform_of(text)
            if platform and field in ("handle", "name"):
                return platform
            return field
    return platform_of(text) or "skip"


def guess(table):
    """What each column holds: [field]. Looks at the heading first, then at what's inside."""
    fields = []
    for n, head in enumerate(table["columns"]):
        cells = [r[n] for r in table["rows"][:60] if r[n]]
        field = guess_heading(head)
        if cells:
            hits = [LINK.search(c) for c in cells]
            if sum(bool(m) for m in hits) > len(cells) * 0.5:
                hosts = {p for p in HOSTS for m in hits if m and any(h in m.group(0).lower() for h in HOSTS[p])}
                field = hosts.pop() if len(hosts) == 1 else "handle"
            elif sum(bool(EMAIL.fullmatch(c)) for c in cells) > len(cells) * 0.5:
                field = "email"
            elif field == "skip" and sum(bool(re.fullmatch(r"\+?6?0[\d\s-]{8,13}", c)) for c in cells) > len(cells) * 0.5:
                field = "phone"
            elif field == "skip" and sum(c.startswith("@") for c in cells) > len(cells) * 0.5:
                field = "handle"
            elif field in ("followers", "views", "fee", "er") and not any(amount(c) for c in cells):
                field = "note"
        fields.append(field)
    if "name" not in fields:
        for n, head in enumerate(table["columns"]):
            cells = [r[n] for r in table["rows"][:60] if r[n]]
            if fields[n] == "skip" and cells and sum(bool(re.search(r"[^\W\d]", c)) and len(c) < 40 for c in cells) > len(cells) * 0.7 and len(set(cells)) > len(cells) * 0.6:
                fields[n] = "name"
                break
    for single in ("name", "email", "phone", "fee", "niche", "location", "language"):  # a second one becomes a note
        seen = False
        for n, field in enumerate(fields):
            if field == single:
                if seen:
                    fields[n] = "note"
                seen = True
    return fields


def people(tables, mapping):
    """[{name, accounts: [(platform, handle, external, link)], followers: {platform: n}, views, fee, email ...}] and [why a row was left out]."""
    found, order, skipped = {}, [], []
    for t, table in enumerate(tables):
        fields = mapping[t]
        sheet_platform = platform_of(table["sheet"])
        heads = [platform_of(h) for h in table["columns"]]
        for r, row in enumerate(table["rows"]):
            person = {"name": "", "accounts": [], "followers": {}, "views": {}, "er": {}, "fee": 0.0, "email": "", "phone": "", "niche": "", "location": "", "language": "",
                      "tags": [], "note": []}
            current = sheet_platform
            loose = []
            for n, cell in enumerate(row):
                field = fields[n] if n < len(fields) else "skip"
                if not cell or field == "skip" or cell.lower() in ("-", "n/a", "na", "nil", "tbc", "none"):
                    continue
                if field in PLATFORM_WORDS or field == "handle":
                    pages = [x for x in (links.profile(m.group(0)) for m in LINK.finditer(cell)) if x]
                    if pages:
                        person["accounts"] += pages
                        current = pages[-1][0]
                    elif not LINK.search(cell):
                        platform = field if field != "handle" else heads[n] or sheet_platform or platform_of(cell)
                        for word in re.split(r"[\s,;/|]+", cell):
                            handle = word.strip("@()").strip()
                            if re.fullmatch(r"[\w.\-]{2,40}", handle) and (platform and platform != "facebook" or word.startswith("@")) and not _is_platform_word(handle) and not handle.isdecimal():
                                if platform:
                                    person["accounts"].append((platform, handle, False, ""))
                                    current = platform
                                else:
                                    loose.append(handle)
                                break
                elif field in ("followers", "views", "er"):
                    value = amount(cell)
                    if value:
                        person[field][heads[n] or current or ""] = value
                elif field == "fee":
                    person["fee"] = person["fee"] or amount(cell)
                elif field == "email":
                    hit = EMAIL.search(cell)
                    person["email"] = hit.group(0).lower() if hit else ""
                elif field in ("tags", "note"):
                    head = table["columns"][n]
                    person[field].append(cell if field == "tags" else (f"{head}: {cell}" if not head.startswith("Column ") else cell))
                else:
                    person[field] = person[field] or cell
            if not person["accounts"] and loose:
                person["accounts"] = [("instagram", loose[0], False, "")]  # a bare @name is Instagram more often than not
                person["guessed"] = True
            if not person["accounts"]:
                if person["name"]:
                    skipped.append(f"{table['sheet']}, row {r + 1}: {person['name'][:40]} has no profile link or handle")
                continue
            person["name"] = person["name"] or person["accounts"][0][1]
            keys = [f"{p}:{h.lower()}" for p, h, _e, _l in person["accounts"]]
            home = next((found[k] for k in keys if k in found), None)
            if home is None:
                order.append(person)
                home = person
            else:
                _merge(home, person)
            for key in keys:
                found[key] = home
    return order, skipped


def _merge(home, extra):
    """The same person on two rows or two sheets becomes one."""
    known = {(p, h.lower()) for p, h, _e, _l in home["accounts"]}
    home["accounts"] += [a for a in extra["accounts"] if (a[0], a[1].lower()) not in known]
    for key in ("followers", "views", "er"):
        home[key] = {**extra[key], **home[key]}
    for key in ("fee", "email", "phone", "niche", "location", "language"):
        home[key] = home[key] or extra[key]
    home["tags"] = list(dict.fromkeys(home["tags"] + extra["tags"]))
    home["note"] = list(dict.fromkeys(home["note"] + extra["note"]))
