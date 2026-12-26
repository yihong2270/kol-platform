"""What a product's own page says about it, from a link somebody pasted: its name, a few sentences, and the text for Claude to read.

The link comes from a stranger, so nothing but the public internet is opened: every address a name leads to is looked at first and then used as it is (a second look could give another
one), each hop of a redirect again. A few seconds, the first megabyte, no cookies. Shops that only draw their page with a script (Shopee, Lazada) have nothing to read.
"""
import html
import ipaddress
import json
import re
import socket
import time
import zlib
from urllib.parse import urljoin, urlsplit

import certifi
import urllib3

MOST, SECONDS, HOPS = 1_000_000, 8, 4
LOOK = {"User-Agent": "Mozilla/5.0 (compatible; InstaKOL/1.0; reads one product page its owner pasted)", "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-MY,en;q=0.9,ms;q=0.8,zh;q=0.7", "Accept-Encoding": "gzip, identity"}


class NotRead(Exception):
    """In words for whoever pasted it."""


def _private(ip):
    """Ours, or somebody's own network. An old address can hide inside a new one."""
    one = ipaddress.ip_address(ip)
    inner = one.version == 6 and (one.ipv4_mapped or one.sixtofour or (ipaddress.ip_address(int(one) & 0xFFFFFFFF) if one in ipaddress.ip_network("64:ff9b::/96") else None))
    return not one.is_global or one.is_multicast or bool(inner) and not inner.is_global


def _public(host, port):
    """One address of this name. None of them may be private."""
    try:
        found = {info[4][0].split("%")[0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError) as exc:
        raise NotRead("no such address") from exc
    if not found or any(_private(ip) for ip in found):
        raise NotRead("not a public address")
    return sorted(found, key=lambda ip: ":" in ip)[0]


def _open(link, until, most=MOST, look=LOOK):
    """(status, where to next, kind, the first `most` bytes) of one address."""
    found = urlsplit(link)
    host, port = found.hostname, found.port or (443 if found.scheme == "https" else 80)
    if found.scheme not in ("http", "https") or not host or port not in (80, 443) or found.username:
        raise NotRead("not a web address")
    address, left = _public(host, port), max(1.0, until - time.monotonic())
    wait = urllib3.Timeout(connect=min(3.0, left), read=min(5.0, left))
    name = host.encode("idna").decode()
    if found.scheme == "https":
        pool = urllib3.HTTPSConnectionPool(address, port, timeout=wait, retries=False, server_hostname=name, assert_hostname=name, cert_reqs="CERT_REQUIRED", ca_certs=certifi.where())
    else:
        pool = urllib3.HTTPConnectionPool(address, port, timeout=wait, retries=False)
    answer = pool.request("GET", (found.path or "/") + (f"?{found.query}" if found.query else ""), headers={**look, "Host": name}, redirect=False, preload_content=False, decode_content=False)
    try:
        data = b""
        while len(data) < most and time.monotonic() < until:
            piece = answer.read(65_536, decode_content=False)
            if not piece:
                break
            data += piece
        if (answer.headers.get("Content-Encoding") or "").lower() == "gzip":
            data = zlib.decompressobj(31).decompress(data, most)  # never more than that, whatever was packed in it
        return answer.status, answer.headers.get("Location"), (answer.headers.get("Content-Type") or "").lower(), data[:most]
    finally:
        answer.close()
        pool.close()


def get(link, most=MOST, look=LOOK):
    """(kind, the first `most` bytes) of what is behind a link, after its redirects. services/pictures.py gets covers with it."""
    until = time.monotonic() + SECONDS
    for _hop in range(HOPS):
        try:
            status, target, kind, data = _open(link, until, most, look)
        except (urllib3.exceptions.HTTPError, OSError, ValueError, zlib.error) as exc:
            raise NotRead("didn't answer") from exc
        if status in (301, 302, 303, 307, 308) and target:
            link = urljoin(link, target)
            continue
        if status != 200:
            raise NotRead(f"answered {status}")
        return kind, data
    raise NotRead("sent us in circles")


def fetch(link):
    """The page as text."""
    kind, data = get(link if re.match(r"https?://", link, re.I) else f"https://{link}")
    if "html" not in kind:
        raise NotRead("isn't a web page")
    said = re.search(r"charset=[\"']?([\w-]+)", kind) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:3000], re.I)
    code = said.group(1) if said else "utf-8"
    try:
        return data.decode(code if isinstance(code, str) else code.decode("ascii"), "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


def _clean(text, most=2000):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).split())[:most]


def _products(page):
    """What shops tell search engines about a product (schema.org, in JSON)."""
    for block in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I)[:12]:
        try:
            found = json.loads(block.strip())
        except (ValueError, RecursionError):
            continue
        waiting = [found]
        for _look in range(60):
            if not waiting:
                break
            one = waiting.pop(0)
            if isinstance(one, list):
                waiting += one[:20]
            elif isinstance(one, dict):
                kinds = one.get("@type")
                if "Product" in (kinds if isinstance(kinds, list) else [kinds]):
                    yield one
                waiting += [one[k] for k in ("@graph", "mainEntity", "itemListElement") if k in one]


def _meta(page):
    """{name: what it says} of the page's meta tags."""
    found = {}
    for tag in re.findall(r"<meta\s[^>]*>", page, re.I)[:200]:
        key, value = re.search(r"\b(?:property|name)\s*=\s*[\"']([^\"']+)", tag, re.I), re.search(r"\bcontent\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I | re.S)
        if key and value:
            found.setdefault(key.group(1).lower(), value.group(1) if value.group(1) is not None else value.group(2))
    return found


def read(page, link=""):
    """{"product", "about", "text"} from a page's source: its name, what it says about itself, and all of its words for Claude."""
    meta, product = _meta(page), next(_products(page), {})
    shop = _clean(meta.get("og:site_name"), 80)
    title = _clean(product.get("name") if isinstance(product.get("name"), str) else "", 160) or _clean(meta.get("og:title"), 160) or _clean((re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I) or [None, ""])[1], 160)
    for sign in (" | ", " – ", " — ", " · ", " - "):  # 'Glow Serum 30ml | Lumi Beauty'
        head, _sep, tail = title.rpartition(sign)
        if head and (not shop or shop.lower() in tail.lower() or len(tail) <= 40):
            title = head
            break
    about = _clean(product.get("description") if isinstance(product.get("description"), str) else "") or _clean(meta.get("og:description")) or _clean(meta.get("description"))
    body = re.sub(r"<(script|style|noscript|svg|nav|footer|header|form)\b.*?</\1>", " ", page, flags=re.S | re.I)
    main = re.search(r"<main\b.*?</main>", body, re.S | re.I)
    text = _clean(re.sub(r"</(p|li|h\d|div|tr)>", ". ", main.group(0) if main else body, flags=re.I), 8000)
    if not title or not about and len(text) < 80:
        raise NotRead("has nothing to read")
    return {"product": title[:120], "about": about, "text": f"{title}. {about} {text}"[:8000]}


def look(link):
    """The product behind a link. NotRead when it can't be read."""
    return read(fetch(link), link)
