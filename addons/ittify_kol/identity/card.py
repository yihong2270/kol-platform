"""An IC or a passport on a photo: which one it is, what stands on it, whether it holds together, and the portrait.

Only the name, the number, the sex and the day of birth are read out. The address isn't, and the line with somebody's faith is covered on the picture
before anything is kept: Malaysian law counts it as sensitive, and nobody needs it here.
"""
import re
from datetime import date

import cv2
import numpy as np

NUMBER = re.compile(r"(?<!\d)(\d{6})\s*[-–.]?\s*(\d{2})\s*[-–.]?\s*(\d{4})(?!\d)")
BACK = re.compile(r"(?<!\d)(\d{6})\s*[-–.]?\s*(\d{2})\s*[-–.]?\s*(\d{4})\s*[-–.]?\s*(\d{2})\s*[-–.]?\s*(\d{2})(?!\d)")
PLACES = {*range(1, 17), *range(21, 60), 60, 61, 62, 63, 64, 65, 66, 67, 68, 71, 72, 74, 75, 76, 77, 78, 79, *range(82, 94), 98, 99}  # of birth, the 7th and 8th digit
HEADS = ("KAD PENGENALAN", "IDENTITY CARD", "MALAYSIA", "MYKAD", "MYPR", "MYKAS", "PENGENALAN", "TEST CARD", "MYTEST")
SAID = ("WARGANEGARA", "WARGA", "LELAKI", "PEREMPUAN", "PEMASTAUTIN", "TETAP", "SEMENTARA", "BUKAN")
FAITH = ("ISLAM", "KRISTIAN", "KRISTIANITI", "BUDDHA", "HINDU", "SIKH", "TAO", "KONFUSIANISME")
STREET = re.compile(r"^(NO|LOT|BLOK|BLK|JALAN|JLN|LORONG|LRG|TAMAN|TMN|KAMPUNG|KG|KPG|BANDAR|DESA|FELDA|PANGSAPURI|APARTMENT|FLAT|KONDOMINIUM|RUMAH|RH|BATU|BT|PERSIARAN|LEBUH|SEKSYEN|PPR|KUARTERS|D/A|PETI|P\.?O|LADANG|LDG|SUNGAI|SG|PULAU|SIMPANG)\b")
LATIN = str.maketrans({"’": "'", "‘": "'", "`": "'"})
DIGITS = str.maketrans("OQDILZSBG", "000112586")
WORDS = str.maketrans("012568", "OIZSGB")


def plain(text):
    return re.sub(r"\s+", " ", text.translate(LATIN).upper()).strip()


def born(number, today=None):
    """The day of birth in the first six digits, or None when there is no such day."""
    today = today or date.today()
    y, m, d = int(number[:2]), int(number[2:4]), int(number[4:6])
    for year in (2000 + y, 1900 + y):
        try:
            day = date(year, m, d)
        except ValueError:
            continue
        if day <= today:
            return day
    return None


# ---------------------------------------------------------------- the machine-readable lines of a passport

def check(text):
    """The check digit of ICAO 9303."""
    value = lambda c: int(c) if c.isdigit() else 0 if c == "<" else ord(c) - 55  # noqa: E731
    return str(sum(value(c) * (7, 3, 1)[i % 3] for i, c in enumerate(text)) % 10)


def passport(lines):
    """What the two lines at the bottom say, with `good` when all their check digits fit. None when there are no such lines."""
    rows = [re.sub(r"[^A-Z0-9<]", "", plain(x.text).replace("«", "<<").replace(" ", "")) for x in lines]
    first = next((r for r in rows if len(r) >= 18 and r.count("<") >= 3 and re.match(r"^P[A-Z<][A-Z0<]{3}[A-Z]", r)), "")
    second = next((r for r in reversed(rows) if len(r) >= 28 and re.match(r"^[A-Z0-9<]{9}[\dOQDILZSBG][A-Z0<]{3}[\dOQDILZSBG]{6}", r)), "")
    if not first or not second:
        return None
    second = (second + "<" * 44)[:44]
    num = lambda a, b: second[a:b].translate(DIGITS)  # noqa: E731 - places where only digits can stand
    number, day, until, extra = second[:9], num(13, 19), num(21, 27), second[28:42]
    good = check(number) == num(9, 10) and check(day) == num(19, 20) and check(until) == num(27, 28)
    extra_fits = not extra.strip("<") or check(extra) == num(42, 43) or check(extra.translate(DIGITS)) == num(42, 43)
    names = first[5:].translate(WORDS).split("<<")
    try:
        yy, now = int(day[:2]), date.today().year % 100
        birth = date((2000 if yy <= now else 1900) + yy, int(day[2:4]), int(day[4:6]))
        ends = date(2000 + int(until[:2]), int(until[2:4]), int(until[4:6]))
    except ValueError:
        birth = ends = None
        good = False
    ic = re.sub(r"\D", "", extra.translate(DIGITS)) if second[10:13].translate(WORDS) == "MYS" else ""
    return {"kind": "passport", "number": number.replace("<", ""), "from": second[10:13].translate(WORDS).replace("<", ""), "sex": {"M": "M", "F": "F"}.get(second[20], ""), "born": birth, "until": ends,
            "name": re.sub(r"\s+", " ", " ".join(reversed([n.replace("<", " ") for n in names[:2]]))).strip(), "good": good and extra_fits, "ic": ic if len(ic) == 12 else ""}


# ---------------------------------------------------------------- an IC

def front(lines):
    """{kind, number, name, sex, born, fits: [what doesn't hold together]}"""
    texts = [plain(x.text) for x in lines]
    whole = " ".join(texts)
    kind = "mypr" if "TETAP" in whole or "MYPR" in whole else "mykas" if "SEMENTARA" in whole or "MYKAS" in whole else "mykad"
    at = next((i for i, t in enumerate(texts) if NUMBER.search(t)), None)
    if at is None:  # an O for a 0, an I for a 1
        at = next((i for i, t in enumerate(texts) if NUMBER.search(t.translate(DIGITS)) and sum(c.isdigit() for c in t) >= 8), None)
        if at is not None:
            texts[at] = texts[at].translate(DIGITS)
    number = "".join(NUMBER.search(texts[at]).groups()) if at is not None else ""
    found = {"kind": kind, "number": number, "sure": lines[at].sure if at is not None else 0.0, "name": "", "sex": "", "born": None, "odd": [],
             "heads": sum(h in whole for h in ("KAD PENGENALAN", "MALAYSIA", "IDENTITY CARD")), "said": any(s in whole for s in SAID)}
    if at is not None:
        line, rows = lines[at], []
        for x, t in zip(lines, texts):
            if x is line or x.top < line.top or any(h in t for h in HEADS) or any(t.startswith(s) for s in SAID) or t in FAITH:
                continue
            if x.right < line.left - line.high or x.left > line.right + 2 * line.high:
                continue  # another column
            if re.search(r"\d", t) or STREET.match(t):
                if x.top > line.bottom:
                    break  # the address begins
                continue
            letters = re.sub(r"[^A-Z@/.,'() -]", "", t).strip()
            if len(re.sub(r"[^A-Z]", "", letters)) >= 2 and x.high > 0.42 * line.high:
                rows.append((letters, x.sure))
            if len(rows) == 4:
                break
        name = re.sub(r"\bBINTI(?=[A-Z]{2})", "BINTI ", re.sub(r"\s*@\s*", " @ ", " ".join(r[0] for r in rows)))
        found["name"], found["name_sure"] = re.sub(r"\s+", " ", name).strip(), min((r[1] for r in rows), default=0.0)
    read = "F" if "PEREMPUAN" in whole else "M" if "LELAKI" in whole else ""
    if number:
        found["born"], found["sex"] = born(number), "M" if int(number[-1]) % 2 else "F"
        if not found["born"]:
            found["odd"].append("day")
        if int(number[6:8]) not in PLACES:
            found["odd"].append("place")
        if read and read != found["sex"]:
            found["odd"].append("sex")
    return found


def back(lines):
    """The number on the back, with four more digits behind it."""
    whole = " ".join(plain(x.text) for x in lines)
    for text in (whole, whole.translate(DIGITS)):
        hit = BACK.search(text) or NUMBER.search(text)
        if hit:
            return "".join(hit.groups()[:3])
    return ""


def same_name(a, b):
    """How much of the shorter name stands in the other one, 0 to 1. The little words of Malaysian names and their order don't count."""
    small = {"BIN", "BINTI", "BT", "BTE", "B", "A/L", "A/P", "AL", "AP", "S/O", "D/O", "ANAK", "AK", "HAJI", "HJ", "HAJJAH", "HJH", "@"}
    bag = lambda t: [w for w in re.sub(r"[^A-Z/@ ]", " ", plain(t)).split() if w not in small]  # noqa: E731
    one, two = sorted((bag(a), bag(b)), key=lambda w: len("".join(w)))
    if not one:
        return 0.0
    whole = [re.sub(r"[^A-Z]", "", plain(t)) for t in (a, b)]  # a space that was read over says nothing about the name
    if 1 - far(*whole) / max(map(len, whole)) > 0.9:
        return 1 - far(*whole) / max(map(len, whole))
    total = hit = 0
    for word in one:
        total += len(word)
        hit += len(word) * max((1 - far(word, other) / max(len(word), len(other)) for other in two), default=0)
    return hit / total


def far(a, b):
    """How many letters have to change."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (x != y))
    return row[-1]


# ---------------------------------------------------------------- the picture itself

def outline(image):
    """The four corners of the card, or None."""
    h, w = image.shape[:2]
    small = cv2.resize(image, None, fx=640 / max(h, w), fy=640 / max(h, w), interpolation=cv2.INTER_AREA)
    grey = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    best, area = None, 0.22 * small.shape[0] * small.shape[1]
    middle = float(np.median(grey))
    for low, high in ((0.66 * middle, 1.33 * middle), (30, 90), (60, 160)):
        edges = cv2.dilate(cv2.Canny(grey, low, high), np.ones((3, 3), np.uint8), iterations=2)
        for shape in sorted(cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea, reverse=True)[:6]:
            shape = cv2.convexHull(shape)
            four = cv2.approxPolyDP(shape, 0.03 * cv2.arcLength(shape, True), True)
            if len(four) != 4 or cv2.contourArea(four) < area or cv2.contourArea(four) > 0.96 * small.shape[0] * small.shape[1]:
                continue
            (_, sides, _) = cv2.minAreaRect(four)
            if 1.25 < max(sides) / max(min(sides), 1) < 1.95:
                best, area = four.reshape(4, 2).astype(np.float32), cv2.contourArea(four)
    return None if best is None else best * (max(h, w) / 640)


def looks(image, corners):
    """How good the photo is, in numbers: how much of it the card fills, the light, the shine, colour, and the dots of a screen."""
    h, w = image.shape[:2]
    if corners is not None:
        order = corners[np.argsort(corners.sum(1))]
        a, c = order[0], order[-1]
        b, d = sorted(order[1:3], key=lambda p: p[1] - p[0])
        flat = cv2.warpPerspective(image, cv2.getPerspectiveTransform(np.float32([a, b, c, d]), np.float32([[0, 0], [1011, 0], [1011, 637], [0, 637]])), (1012, 638))
        if np.linalg.norm(a - b) < np.linalg.norm(a - d):  # held upright
            flat = cv2.resize(cv2.rotate(flat, cv2.ROTATE_90_CLOCKWISE), (1012, 638))
    else:
        flat = image[h // 10:h - h // 10, w // 14:w - w // 14]
    hsv = cv2.cvtColor(flat, cv2.COLOR_BGR2HSV)
    return {"fills": round(float(cv2.contourArea(corners)) / (h * w), 2) if corners is not None else None, "light": round(float(hsv[..., 2].mean())), "shine": round(float((flat.min(2) > 250).mean()), 3),
            "colour": round(float(hsv[..., 1].mean())), "dots": round(dots(image, corners), 1), "wide": w}


def dots(image, corners=None):
    """How much one fine, regular pattern stands out: a screen, or a printed copy, photographed again has one. Around 4 for a card, 15 and far more for a screen."""
    size, (h, w) = 512, image.shape[:2]
    if min(h, w) < size:
        return 0.0
    grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    low, high = (corners.min(0), corners.max(0)) if corners is not None else (np.float32([w * 0.07, h * 0.1]), np.float32([w * 0.93, h * 0.9]))
    yy, xx = np.mgrid[:size, :size] - size // 2
    away = np.hypot(yy, xx)
    ring = (away > 0.13 * size) & (away < 0.49 * size) & (np.abs(yy) > 5) & (np.abs(xx) > 5)
    ring &= ~((np.abs((yy + 32) % 64 - 32) < 3) & (np.abs((xx + 32) % 64 - 32) < 3))  # JPEG has squares of its own
    window, found = np.outer(np.hanning(size), np.hanning(size)).astype(np.float32), []
    for fy, fx in ((0.3, 0.3), (0.3, 0.7), (0.7, 0.3), (0.7, 0.7), (0.5, 0.5)):
        x, y = (int(np.clip(low[i] + (high[i] - low[i]) * f - size / 2, 0, (w, h)[i] - size)) for i, f in ((0, fx), (1, fy)))
        part = grey[y:y + size, x:x + size]
        power = np.abs(np.fft.fftshift(np.fft.fft2((part - cv2.GaussianBlur(part, (0, 0), 3)) * window))).astype(np.float32) ** 2
        found.append(float((cv2.blur(power, (3, 3)) / (cv2.blur(power, (41, 41)) + 1e-6))[ring].max()))
    return float(np.median(found))


def cover(image, lines):
    """The picture without the line that says somebody's faith."""
    out = image.copy()
    for x in lines:
        words = plain(x.text).split()
        if len(words) <= 3 and any(far(w, f) <= (1 if len(f) > 4 else 0) for w in words for f in FAITH):
            middle = x.box.mean(0)
            grown = (x.box - middle) * [1.12, 1.35] + middle
            cv2.fillPoly(out, [grown.astype(np.int32)], (60, 60, 60))
    return out
