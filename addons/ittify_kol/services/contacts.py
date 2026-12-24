"""How to reach somebody, read from what they show everybody: the words of their bio, the link under it and the contact buttons of a business profile.

Nothing is looked up anywhere else, no page behind a link is opened, and nothing is guessed. Who may be written to, and how often, is in models/reach.py.
"""
import re
from urllib.parse import unquote

MAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9][\w.+-]{0,63}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,12}(?![\w-])")
BIG = r"gmail|googlemail|yahoo|hotmail|outlook|icloud|live|proton"
SPELT = (  # people write their address so that robots miss it: hello(at)gmail(dot)com
    (re.compile(r"\s*[(\[{]\s*at\s*[)\]}]\s*", re.I), "@"), (re.compile(r"\s*[(\[{]\s*dot\s*[)\]}]\s*", re.I), "."),
    (re.compile(rf"\s+at\s+(?=(?:{BIG})\b)", re.I), "@"), (re.compile(rf"@({BIG})\s+dot\s+(?=\w)", re.I), r"@\1."))
MOBILE = re.compile(r"(?<![\d+])(?:\+\s?6\s?0|60|0)[\s\-.]?1\d(?:[\s\-.]?\d){7,8}(?!\d)")  # Malaysian, however it is spaced
ABROAD = re.compile(r"(?<!\d)\+\s?(?!60)[1-9]\d{0,2}(?:[\s\-.()]{0,2}\d){7,12}(?!\d)")  # anywhere else, only with its country code
WHATSAPP = re.compile(r"(?:wa\.me|wasap\.my|(?:api\.|web\.)?whatsapp\.com/send/?\?phone=)/?\+?(\d{8,15})", re.I)
WHATSAPP_SHORT = re.compile(r"(?:https?://)?(wa\.link/\w{4,12})", re.I)
TELEGRAM = re.compile(r"(?:t|telegram)\.me/(?!joinchat|share|addstickers|s/)([A-Za-z]\w{3,31})", re.I)
INSTAGRAM = re.compile(r"instagram\.com/(?!p/|reel/|stories/|explore/|accounts/)([\w.]{2,30})|(?<![\w@])(?:ig|insta|instagram)\s*[:：=|@\-]\s*@?([\w.]{3,30})", re.I)
PAGES = ("linktr.ee", "beacons.ai", "bio.link", "bio.site", "lnk.bio", "linkin.bio", "linkbio.co", "campsite.bio", "solo.to", "carrd.co", "taplink.cc", "msha.ke", "allmylinks.com", "hoo.be", "stan.store",
         "komi.io", "snipfeed.co", "liinks.co", "many.link", "heylink.me", "milkshake.app", "bento.me", "shor.by", "linkpop.com")
PAGE = re.compile(r"(?:https?://)?((?:www\.)?(?:[\w-]+\.)?(?:" + "|".join(map(re.escape, PAGES)) + r")/?[\w@./-]{0,80})", re.I)


def number(text):
    """Digits with the country in front, or nothing when this can't be a phone number."""
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("0"):
        digits = "6" + digits
    if digits.startswith("60"):
        return digits if re.fullmatch(r"601\d{8,9}", digits) else ""
    return digits if 9 <= len(digits) <= 15 else ""


def said(digits):
    """A number the way people here read it."""
    return f"0{digits[2:4]}-{digits[4:7]} {digits[7:]}" if digits.startswith("601") else f"+{digits}"


def read(bio="", links=(), email="", phone=""):
    """[{how, value, url}] in the order to try them, each only once. `how` is email, whatsapp, instagram, telegram or page."""
    words = unquote("\n".join([bio or "", *(str(link) for link in links or () if link)]))
    plain = words
    for pattern, put in SPELT:
        plain = pattern.sub(put, plain)
    found, seen = [], set()

    def add(how, value, url):
        key = (how, value.lower())
        if value and key not in seen:
            seen.add(key)
            found.append({"how": how, "value": value, "url": url})

    for address in [*MAIL.findall(email or ""), *MAIL.findall(plain)]:
        if not address.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            add("email", address.rstrip(".").lower(), f"mailto:{address.rstrip('.').lower()}")
    for digits in [number(phone), *map(number, WHATSAPP.findall(words)), *(number(m) for m in [*MOBILE.findall(words), *ABROAD.findall(words)])]:
        if digits:
            add("whatsapp", said(digits), f"https://wa.me/{digits}")
    for short in WHATSAPP_SHORT.findall(words):
        add("whatsapp", short.lower(), f"https://{short}")
    for a, b in INSTAGRAM.findall(words):
        name = (a or b).strip(".").lower()
        if len(name) > 2:
            add("instagram", f"@{name}", f"https://www.instagram.com/{name}/")
    for name in TELEGRAM.findall(words):
        add("telegram", f"@{name}", f"https://t.me/{name}")
    for page in PAGE.findall(words):
        page = page.rstrip("./-")
        if "/" in page or page.count(".") > 1:
            add("page", page, f"https://{page}")
    return found


def inbox(platform, handle, url=""):
    """The place on the platform itself where a person can write to them. No platform lets a machine start a conversation, so this only opens it. For Instagram that is the profile, with
    its Message button: Meta's own short link to a conversation (ig.me) doesn't open on a laptop."""
    name = (handle or "").lstrip("@")
    return {"instagram": f"https://www.instagram.com/{name}/", "tiktok": url or f"https://www.tiktok.com/@{name}", "youtube": url or f"https://www.youtube.com/@{name}/about",
            "facebook": f"https://m.me/{name}" if re.fullmatch(r"[\w.]+", name) else url, "xhs": url or f"https://www.xiaohongshu.com/user/profile/{name}"}.get(platform) or url
