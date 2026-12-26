"""The links people paste, the way phones share them: profile pages and posts on the five platforms.

A phone's Share button mostly gives a short link (vt.tiktok.com, xhslink.com, instagram.com/share ...). expand() opens it to see where it
leads. It only ever visits the platforms' own addresses, so nobody can use it to reach anything else.
"""
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import requests

_logger = logging.getLogger(__name__)
HOSTS = {"instagram": ("instagram.com", "instagr.am"), "tiktok": ("tiktok.com",), "youtube": ("youtube.com", "youtu.be"), "facebook": ("facebook.com", "fb.com", "fb.watch", "fb.me"),
         "xhs": ("xiaohongshu.com", "xhslink.com", "rednote.com")}
ANY = r"(?:instagram\.com|instagr\.am|tiktok\.com|youtube\.com|youtu\.be|facebook\.com|fb\.com|fb\.watch|fb\.me|xiaohongshu\.com|xhslink\.com|rednote\.com)"
LINK = re.compile(rf"(?:https?://)?(?:[\w-]+\.)*{ANY}/[^\s,;|<>\"'，。！；、）)】]+", re.I)
PHONE = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"}
XHS_ID = r"[0-9a-fA-F]{24}"
# First words of an address that are pages of the platform itself, never a person.
NOT_A_PERSON = {
    "instagram": {"p", "reel", "reels", "tv", "stories", "share", "explore", "accounts", "direct", "about", "legal", "web", "developer", "s", "ar", "challenge"},
    "tiktok": {"t", "v", "video", "tag", "music", "discover", "foryou", "following", "live", "explore", "login", "upload", "search", "share", "embed", "business", "about"},
    "youtube": {"watch", "shorts", "live", "playlist", "results", "feed", "embed", "hashtag", "post", "gaming", "premium", "clip", "redirect", "about", "c", "user", "channel", "v"},
    "facebook": {"share", "groups", "watch", "reel", "reels", "events", "story.php", "photo", "photo.php", "photos", "permalink.php", "login", "login.php", "marketplace", "hashtag", "gaming",
                 "videos", "stories", "media", "search", "help", "policies", "sharer", "sharer.php", "dialog", "public", "profile.php", "people", "pages", "p", "l.php"},
}


def _split(link):
    """(platform, host, [path parts], {query}) or None when it isn't one of our platforms."""
    link = (link or "").strip()
    if not link:
        return None
    if not re.match(r"https?://", link, re.I):
        link = "https://" + link
    try:
        parts = urlsplit(link)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    platform = next((p for p, hosts in HOSTS.items() if any(host == h or host.endswith("." + h) for h in hosts)), None)
    if not platform:
        return None
    return platform, host, [p for p in parts.path.split("/") if p], {k: v[0] for k, v in parse_qs(parts.query).items()}


def find(text):
    """The first platform link in what somebody pasted. XiaoHongShu's Share puts a whole sentence around it."""
    hit = LINK.search(text or "")
    return hit.group(0) if hit else ""


def is_short(link):
    """A link that hides where it goes."""
    found = _split(link)
    if not found:
        return False
    platform, host, path, _query = found
    if platform == "tiktok":
        return host in ("vt.tiktok.com", "vm.tiktok.com") or path[:1] == ["t"]
    if platform == "xhs":
        return host.endswith("xhslink.com")
    return host in ("fb.watch", "fb.me") or (platform in ("instagram", "facebook") and path[:1] == ["share"])


def expand(link, hops=5, seconds=10):
    """Where a short link leads, or the link itself when it isn't short or can't be opened."""
    link = link if re.match(r"https?://", link or "", re.I) else f"https://{link}"
    start, until = link, time.monotonic() + seconds
    for _hop in range(hops):
        if not is_short(link):
            return link
        if time.monotonic() > until:
            return start
        try:
            with requests.get(link, headers=PHONE, timeout=(4, 6), allow_redirects=False, stream=True) as answer:
                target = answer.headers.get("Location")
                if not target and answer.status_code == 200:  # some pages send people on with a line of script or a canonical link
                    page = answer.raw.read(60_000, decode_content=True).decode("utf-8", "replace")
                    hit = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', page) or re.search(r'property="og:url"[^>]+content="([^"]+)"', page)
                    target = hit.group(1).replace("&amp;", "&") if hit else None
        except (requests.RequestException, OSError, ValueError) as exc:
            _logger.info("Short link not opened: %s", type(exc).__name__)
            return start
        if not target:
            return start
        link = urljoin(link, target)
        found = _split(link)
        if found and found[2][:1] in (["login"], ["accounts"]) and found[3].get("next"):  # sent to a sign-in page: what we want is after it
            link = urljoin(link, found[3]["next"])
        if not _split(link):
            return start
    return link


def expand_all(links, most=200):
    """{short link: where it leads} for a whole list at once."""
    short = list(dict.fromkeys(x for x in links if is_short(x)))[:most]
    if not short:
        return {}
    with ThreadPoolExecutor(8) as pool:
        return {a: b for a, b in zip(short, pool.map(expand, short)) if b != a}


# ---------------------------------------------------------------- people

def page_of(platform, handle):
    base = {"instagram": "https://www.instagram.com/%s/", "tiktok": "https://www.tiktok.com/@%s", "youtube": "https://www.youtube.com/@%s",
            "facebook": "https://www.facebook.com/%s", "xhs": "https://www.xiaohongshu.com/user/profile/%s"}
    if platform == "youtube" and re.fullmatch(r"UC[\w-]{22}", handle):
        return f"https://www.youtube.com/channel/{handle}"
    return base[platform] % handle


def called(platform, handle, at="@"):
    """What people call an account. The address of a XiaoHongShu profile only holds a long number: then it's the platform's name."""
    name = (handle or "").lstrip("@")
    return "XiaoHongShu" if platform == "xhs" and re.fullmatch(r"[0-9a-fA-F]{20,}", name) else at + name


def profile(link):
    """(platform, handle, the platform's own id or False, tidy link) of a person's page, or None when the link is something else."""
    found = _split(link)
    if not found or is_short(link) or not (found[2] or found[3]):
        return None
    platform, host, path, query = found
    first = path[0] if path else ""
    handle, external = "", False
    if platform == "xhs":
        hit = re.fullmatch(XHS_ID, path[2]) if path[:2] == ["user", "profile"] and len(path) > 2 else None
        handle = external = hit.group(0) if hit else ""
    elif platform == "facebook":
        if first == "profile.php":
            handle = external = query.get("id", "") if query.get("id", "").isdecimal() else ""
        elif first in ("people", "pages", "p"):  # /people/Name/1000..., /pages/Name/123, /p/Name-1000...
            hit = re.search(r"(\d{5,})$", path[-1])
            handle = external = hit.group(1) if hit else ""
        else:
            handle = first
    elif platform == "youtube":
        if host.endswith("youtu.be"):
            return None
        if first == "channel" and len(path) > 1:
            handle = external = path[1]
        elif first in ("c", "user") and len(path) > 1:
            handle = path[1]
        else:
            handle = first
    elif platform == "instagram" and first == "stories" and len(path) > 1:
        handle = path[1]
    elif platform == "tiktok" and first.startswith("@") and len(path) > 1 and path[1] in ("video", "photo"):
        return None  # a post, not a page
    else:
        handle = first
    if not external and first.lower() in NOT_A_PERSON.get(platform, ()) and handle == first:
        return None
    handle = handle.lstrip("@")
    if not re.fullmatch(r"[\w.\-]{2,80}", handle):
        return None
    return platform, handle, external or False, page_of(platform, handle)


def profiles(texts):
    """[(what was typed, profile or None)] for several at once, short links opened together."""
    texts = [t.strip() for t in texts if (t or "").strip()]
    typed = [find(t) or t for t in texts]
    opened = expand_all(typed)
    return [(text, profile(opened.get(link, link))) for text, link in zip(texts, typed)]


# ---------------------------------------------------------------- posts

def live(link):
    """A LIVE has no page of its own to keep: while it runs it's at /@name/live, and afterwards all that is left is who did it. {platform, id, who, url, kind} or None."""
    found = _split(link)
    if not found or found[0] != "tiktok":
        return None
    if is_short(link):
        return {"platform": "tiktok", "id": "", "who": "", "url": link, "kind": "live", "short": True}
    hit = re.match(r"/@([\w.\-]{2,80})(?:/|$)", "/" + "/".join(found[2]))
    return {"platform": "tiktok", "id": "", "who": hit.group(1), "url": f"https://www.tiktok.com/@{hit.group(1)}/live", "kind": "live", "short": False} if hit else None


def post(link):
    """What a post link says: {platform, id, who, url, kind}. None when it isn't a post. `who` is the handle, when the link carries it."""
    found = _split(link)
    if not found:
        return None
    platform, host, path, query = found
    if is_short(link):
        return {"platform": platform, "id": "", "who": "", "url": link, "kind": {"tiktok": "reel", "instagram": "reel", "facebook": "post", "xhs": "note"}[platform], "short": True}
    first = path[0] if path else ""

    def made(ident, url, kind, who=""):
        return {"platform": platform, "id": ident, "who": who.lstrip("@"), "url": url, "kind": kind, "short": False}
    if platform == "instagram":
        if first == "stories" and len(path) > 2:
            return made(path[2], f"https://www.instagram.com/stories/{path[1]}/{path[2]}/", "story", path[1])
        for i in (0, 1):
            if len(path) > i + 1 and path[i] in ("p", "reel", "reels", "tv") and re.fullmatch(r"[\w-]{5,40}", path[i + 1]):
                kind = "post" if path[i] == "p" else "reel"
                return made(path[i + 1], f"https://www.instagram.com/{'p' if kind == 'post' else 'reel'}/{path[i + 1]}/", kind, path[0] if i else "")
    elif platform == "tiktok":
        hit = re.search(r"/@([\w.\-]+)/(video|photo)/(\d+)", "/" + "/".join(path))
        if hit:
            return made(hit.group(3), f"https://www.tiktok.com/@{hit.group(1)}/{hit.group(2)}/{hit.group(3)}", "reel", hit.group(1))
        hit = re.search(r"/(?:v|video|embed)/(\d+)", "/" + "/".join(path))
        if hit:
            return made(hit.group(1), f"https://www.tiktok.com/video/{hit.group(1)}", "reel")
    elif platform == "youtube":
        ident = first if host.endswith("youtu.be") else query.get("v", "") if first == "watch" else path[1] if first in ("shorts", "live", "embed", "v") and len(path) > 1 else ""
        if re.fullmatch(r"[\w-]{11}", ident):
            return made(ident, f"https://www.youtube.com/shorts/{ident}" if first == "shorts" else f"https://www.youtube.com/watch?v={ident}", "reel" if first == "shorts" else "video")
    elif platform == "xhs":
        hit = re.fullmatch(XHS_ID, path[-1]) if len(path) > 1 and (path[0] in ("explore", "discovery") or path[:2] == ["user", "profile"] and len(path) > 3) else None
        if hit:
            keep = {k: query[k] for k in ("xsec_token", "xsec_source") if query.get(k)}  # without these the page doesn't open for others
            return made(hit.group(0), f"https://www.xiaohongshu.com/explore/{hit.group(0)}" + (f"?{urlencode(keep)}" if keep else ""), "note", path[2] if path[0] == "user" else "")
    elif platform == "facebook":
        ident = query.get("v") or query.get("story_fbid") or query.get("fbid") or ""
        hit = re.search(r"(\d{8,})", path[-1]) if path else None
        named = any(p in ("posts", "videos", "reel", "reels", "photos", "permalink") for p in path)
        if ident or (named and len(path) > 1):
            keep = {k: query[k] for k in ("v", "story_fbid", "fbid", "id") if query.get(k)}
            who = first if first.lower() not in NOT_A_PERSON["facebook"] else ""
            return made(ident or (hit.group(1) if hit else ""), f"https://www.facebook.com/{'/'.join(path)}" + (f"?{urlencode(keep)}" if keep else ""), "post", who)
    return None


def web(link):
    """A product or shop address somebody typed, made safe to click, or nothing."""
    link = (link or "").strip()[:300]
    if link and not re.match(r"[a-z][a-z0-9+.-]*:", link, re.I):
        link = "https://" + link
    try:
        parts = urlsplit(link)
        good = parts.scheme.lower() in ("http", "https") and "." in (parts.hostname or "") and not re.search(r"[\s<>\"]", link)
    except ValueError:
        good = False
    return link if good else ""
