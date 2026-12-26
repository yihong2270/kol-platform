"""A small copy of a picture that everybody can see on a platform: the cover of a post, or the photo on a profile.

A platform's own address for it stops working after hours or days, and doesn't open on another site. So it's fetched once, right after an account was read (models/covers.py),
the same careful way as a link somebody pasted (shop.py), made small, and written again from its pixels: whatever else was in the file, like where a photo was taken, is gone.
"""
import io
import warnings

from PIL import Image, ImageOps, WebPImagePlugin  # noqa: F401  Odoo keeps Pillow from looking for more formats than it needs itself

from . import shop

WIDE = 480  # pixels: sharp where three stand next to each other on a phone
LARGE = 720  # and where one hangs as large as four
TALL = 2.2  # times as high as wide at most: the rest of a long screenshot isn't a cover
BYTES, PIXELS = 8_000_000, 40_000_000
FORMATS = ("JPEG", "PNG", "WEBP")
LOOK = {"User-Agent": "Mozilla/5.0 (compatible; InstaKOL/1.0; keeps a small copy of a creator's cover)", "Accept": "image/webp,image/jpeg,image/png;q=0.9,image/*;q=0.5"}


def _whole(data):
    """Whether the end of the file is there. Odoo tells Pillow to open half a picture too, with grey for the rest."""
    if data[:2] == b"\xff\xd8":
        return b"\xff\xd9" in data[-2000:]
    if data[:4] == b"RIFF":
        return int.from_bytes(data[4:8], "little") + 8 <= len(data)
    return data[:4] == b"\x89PNG" and b"IEND" in data[-2000:]


def small(data, wide=WIDE):
    """(the picture as WebP, how wide, how high), or None when it isn't one we can open."""
    if not _whole(data):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            found = Image.open(io.BytesIO(data), formats=FORMATS)
            if found.width * found.height > PIXELS or min(found.size) < 40:
                return None
            found.draft("RGB", (2 * wide, 2 * wide))  # a JPEG can be opened small, which takes a tenth of the time
            found = ImageOps.exif_transpose(found)
            if found.mode in ("RGBA", "LA", "P", "PA"):
                seen = found.convert("RGBA")
                found = Image.new("RGB", seen.size, "white")
                found.paste(seen, mask=seen.getchannel("A"))
            found = found.convert("RGB")
            if found.height > TALL * found.width:
                found = found.crop((0, 0, found.width, int(TALL * found.width)))
            if found.width > wide:
                found = found.resize((wide, max(1, round(found.height * wide / found.width))), Image.LANCZOS)
            out = io.BytesIO()
            found.save(out, "WEBP", quality=72, method=4)
            return out.getvalue(), found.width, found.height
    except (OSError, ValueError, SyntaxError, MemoryError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return None  # cut off, broken, or something else that calls itself a picture


def fetch(links, wide=WIDE):
    """The first of these addresses that gives a picture, made small: (WebP, wide, high), or None."""
    for link in links:
        try:
            _kind, data = shop.get(link, BYTES, LOOK)
        except shop.NotRead:
            continue
        found = small(data, wide)
        if found:
            return found
    return None
