"""What a creator can be asked to make in a stage: its name, where it goes, how long to wait for its results, and what it usually costs.

No database here. Words creators read in their own language are in models/stages.py.
"""
import re

# key: (one, several, platform, days until its results are asked, the longest wait)
MAKES = {
    "any": ("post", "posts", "", 7, 30),  # one post wherever each creator does best
    "tiktok": ("TikTok video", "TikTok videos", "tiktok", 7, 30),
    "reel": ("Instagram Reel", "Instagram Reels", "instagram", 7, 30),
    "photo": ("Instagram photo post", "Instagram photo posts", "instagram", 7, 30),
    "story": ("Instagram Story", "Instagram Stories", "instagram", 1, 4),  # over in a day, and Instagram doesn't keep its numbers for long
    "note": ("XiaoHongShu note", "XiaoHongShu notes", "xhs", 7, 30),
    "youtube": ("YouTube video", "YouTube videos", "youtube", 14, 30),
    "short": ("YouTube Short", "YouTube Shorts", "youtube", 7, 30),
    "facebook": ("Facebook post", "Facebook posts", "facebook", 7, 30),
    "live": ("TikTok LIVE", "TikTok LIVEs", "tiktok", 1, 4),  # over when it's over, and only its creator sees how many watched
    "clip": ("video for you to post", "videos for you to post", "", 1, 1),  # handed over as a file: its creator posts nothing
}
ANYWHERE = ("any", "clip")  # whatever account they have will do
OVER = ("story", "live")  # gone afterwards: it can't stay up and nobody outside can count it
NO_ADS = OVER + ("clip",)  # a video that was handed over can be an ad without a code
ONCE = {"once": "any", "live": "live", "clip": "clip"}  # the campaigns with a single stage, and what is made in it
LENGTHS = {"s15": "15 to 30 seconds", "s30": "30 to 60 seconds", "s60": "1 to 3 minutes", "l3": "3 to 8 minutes", "l8": "8 to 15 minutes", "l15": "Over 15 minutes",
           "p1": "1 photo", "p3": "3 to 5 photos", "p6": "6 to 10 photos", "h1": "1 hour", "h2": "2 hours", "h3": "3 hours"}
_SHORT, _LONG, _PHOTOS = ("s15", "s30", "s60"), ("l3", "l8", "l15"), ("p1", "p3", "p6")
LONG = {"any": _SHORT, "tiktok": _SHORT, "reel": _SHORT, "short": _SHORT, "youtube": _LONG, "photo": _PHOTOS, "note": _PHOTOS + _SHORT, "facebook": _PHOTOS + _SHORT, "story": (), "live": ("h1", "h2", "h3"), "clip": _SHORT}  # what can be asked for each
SIZES = {"any": (0, 0), "small": (0, 20_000), "mid": (20_000, 100_000), "big": (100_000, 0)}  # followers: from, up to (0: no end)
MADE, LOOK, FIX = 3, 3, 1  # days: to make a draft, for the brand to answer it, for the one change
MOST_POSTS, MOST_STAGES, MOST_GROUPS = 5, 20, 8
# What a price is guessed from when a creator never gave one for this: their usual one on that platform. They see the sum before they say yes
GUESSED = {"story": ("reel", 0.3), "photo": ("reel", 0.7), "short": ("youtube", 0.4), "live": ("tiktok", 1.0), "clip": ("any", 0.6)}  # a LIVE: for an hour
SEEN = {"story": 0.04, "photo": 0.08, "live": 0.03, "clip": 0.04}  # the share of followers who see one. Nobody outside can count that, so it's only for choosing between creators: brands are never shown it as expected views

# What one costs a brand and how many views it gets, until enough creators on the roster can answer that: (price, views) by size
TYPICAL = {
    "any": {"small": (450, 9_000), "mid": (1_300, 30_000), "big": (5_200, 130_000)},
    "tiktok": {"small": (450, 9_000), "mid": (1_300, 30_000), "big": (5_200, 130_000)},
    "reel": {"small": (500, 8_000), "mid": (1_500, 26_000), "big": (6_000, 110_000)},
    "photo": {"small": (350, 0), "mid": (1_050, 0), "big": (4_200, 0)},
    "story": {"small": (150, 0), "mid": (400, 0), "big": (1_500, 0)},
    "note": {"small": (400, 0), "mid": (1_100, 0), "big": (4_200, 0)},
    "youtube": {"small": (1_200, 6_000), "mid": (3_500, 30_000), "big": (12_000, 150_000)},
    "short": {"small": (500, 3_000), "mid": (1_400, 14_000), "big": (4_800, 70_000)},
    "facebook": {"small": (350, 4_000), "mid": (900, 15_000), "big": (3_800, 70_000)},
    "live": {"small": (450, 0), "mid": (1_300, 0), "big": (5_200, 0)},
    "clip": {"small": (300, 0), "mid": (800, 0), "big": (3_100, 0)},
}


def says(make, qty=1):
    """'1 TikTok video', '2 Instagram Stories'"""
    one, several = MAKES[make][:2]
    return f"{qty} {one if qty == 1 else several}"


def hours(make, length):
    """How often a LIVE's price counts: it is for one hour."""
    return {"h2": 2, "h3": 3}.get(length, 1) if make == "live" else 1


def ahead(make, draft):
    """Days a stage needs before it starts: for a draft to be made, looked at and changed. A video that is handed over only has to be made."""
    return MADE if make == "clip" else MADE + LOOK + FIX if draft else 0


PICTURES = ("photo", "picture", "carousel", "static", "gambar", "foto", "图")
HANDED = ("for the brand", "for you to post", "brand to post", "ugc")


def kind(platform, text):
    """Which of these a creator's own price is for. Prices are typed by people, so anything that isn't clearly something else counts as the usual."""
    low = (text or "").lower()
    if "story" in low or "stories" in low:
        return "story" if platform == "instagram" else ""
    if any(w in low for w in HANDED):
        return "clip"
    if re.search(r"\blives?\b|livestream|直播", low):
        return "live" if platform == "tiktok" else ""
    if platform == "youtube" and "short" in low:
        return "short"
    if platform == "instagram" and any(w in low for w in PICTURES) and "reel" not in low and "video" not in low:
        return "photo"
    return {"tiktok": "tiktok", "instagram": "reel", "xhs": "note", "youtube": "youtube", "facebook": "facebook"}.get(platform, "")


# What one of these is called where its price stands. Somebody who has an account in two places reads which one it is
PRICED = {"reel": "Reel", "photo": "Photo post", "story": "Story", "tiktok": "TikTok video", "live": "TikTok LIVE, one hour", "note": "XiaoHongShu note", "youtube": "YouTube video", "short": "YouTube Short",
          "facebook": "Facebook post", "clip": "Video for you to post"}
NAMELESS = {"Post", "Story", "LIVE", "Videos", "New stage"} | {name.split(",")[0] for name in PRICED.values()}  # names a stage came with: they say what is made, or nothing


def called(make):
    """One of these in a word or two: Reel, Story, TikTok video."""
    return PRICED.get(make, "Post").split(",")[0]


# The words a price can be named with, by what they stand for
THINGS = ({"reel", "reels", "video", "videos", "short", "shorts", "视频"}, {"story", "stories"}, {"photo", "photos", "picture", "pictures", "carousel", "static", "gambar", "foto", "图文"}, {"live", "lives", "livestream", "hour"})
PLACES = {"instagram": {"instagram", "ig", "insta"}, "tiktok": {"tiktok", "tt"}, "youtube": {"youtube", "yt"}, "facebook": {"facebook", "fb"}, "xhs": {"xiaohongshu", "xhs", "rednote", "小红书"}}
HAN = re.compile("(小红书|笔记|图文|视频)")
LASTS = re.compile(r"\b(?:(?:max|up to) )?\d+(?: ?(?:-|to) ?\d+)? ?(?:s|sec|secs|seconds?|min|mins|minutes?)\b")  # Reel 60s, Video (1-3 min)
AN_HOUR = re.compile(r"\b(?:(?:1|one|an?|per) ?(?:h|hr|hour)|60 ?(?:min|mins|minutes?))\b")  # a LIVE is priced by the hour, so half an hour is something else
JOINS = {"+", "&", ",", "/", "and", "with", "plus", "dan", "和"}
NAMED = {"post", "posts", "note", "notes", "笔记", "图文"}.union(*THINGS, *PLACES.values()) - {"hour"}
TIMES = ((re.compile(r"\b(\d{1,2}) ?[x×] ?(?=[^\W\d_])", re.I), r"\1 "), (re.compile(rf"\b((?:(?:{'|'.join(sorted(NAMED, key=len, reverse=True))})[^\w+&,/]{{0,2}})+)[x×] ?(\d{{1,2}})\b", re.I), r"\2 \1"))  # 2x Reels, IG Story x3


def spaced(text):
    """Chinese is written without spaces: 小红书视频笔记 is three of these words."""
    return " ".join(HAN.sub(r" \1 ", text or "").split())


def plain(platform, text):
    """Whether a price says what it's for in words everybody uses, and for one of it: Reel, 1 IG Story, TikTok video (max 60 sec). What else is in a name was typed for a case of its own: 2 Stories, a Reel with a Story, a price for friends.
    Only whoever typed it knows what that one is for, so no brand reads it, and a plan takes it only when there's no other."""
    low, what = spaced(text).lower(), kind(platform, text)
    for said in HANDED:
        low = low.replace(said, " ")
    named = re.findall(r"[^\W_]+", (AN_HOUR if what == "live" else LASTS).sub(" ", low))
    named = named[1:] if named[:1] in (["1"], ["1x"]) else named
    if THINGS[2] & set(named) and what not in ("photo", "note", "facebook"):  # photos on TikTok, or for the brand: not the video that would stand on their page
        return False
    return bool(what) and not re.search(r"[+&/]", low) and sum(bool(words & set(named)) for words in THINGS) < 2 and set(named) <= {"post", "posts", "note", "notes", "笔记", "图文", "a", "one", "to"}.union(PLACES.get(platform, ()), *THINGS)


def told(text):
    """What is made, out of a name with more in it: "Reel with 2 Stories, nett 800" is Reel + 2 Stories. The rest can be a fee, a brand or a phone number, and a brand reads what stands on its plan."""
    text = re.sub(r"\d+(?:[.:/-]\d+)+", " ", spaced(text))  # a sale day, a shape or a range isn't how many: 11.11 Reel, 9:16 video
    for often, said in TIMES:
        text = often.sub(said, text)
    bits, kept, joined = re.findall(r"\d+|[^\W\d_]+|[+&,/]", text), [], False
    for bit, after in zip(bits, [*bits[1:], ""]):
        if bit.lower() in NAMED or bit.isdecimal() and 0 < int(bit) <= 20 and after.lower() in NAMED:
            kept += ["+", bit] if joined and kept else [bit]
            joined = False
        elif bit.lower() in JOINS:
            joined = True
    return " ".join(kept)


def apart(platform, text):
    """A Story, a LIVE or a video the brand posts itself. None of them is a post people find later, so this price is only for that."""
    return kind(platform, text) in ("", "story", "live", "clip")


def light(platform, text):
    """A smaller kind of post than what this account usually gets its views from: its price says little about those."""
    return kind(platform, text) in ("", *GUESSED)


def guess(make, usual):
    """What one of these costs from someone who only gave their usual price on that platform."""
    return max(50.0, round(usual * GUESSED[make][1] / 10) * 10)


def in_public(platform, what):
    """Whether everybody can see how often this was watched. `what`: how a post stands in a campaign (`content_format`), or what one is on somebody's account (`kind` of kol.content).
    Everything else only its creator knows: from a screenshot, or because they signed in with the platform."""
    return what not in OVER and (platform in ("tiktok", "youtube") or platform == "instagram" and what in ("reel", "video"))


def story_guess(reel):
    return guess("story", reel)


def fits(size, followers):
    low, high = SIZES.get(size) or (0, 0)
    return low <= (followers or 0) and (not high or (followers or 0) < high)


# ------------------------------------------------------------ campaigns to start from

# (name, [(group, creators, size, [(stage, day it starts, day it ends, what in order of liking, how many, draft, words)])]), on a scale of days
STORY, VIDEO, REVIEW, FEED = ("story", "tiktok", "reel", "note", "facebook", "youtube"), ("tiktok", "reel", "youtube", "note", "facebook"), \
    ("note", "reel", "tiktok", "facebook", "youtube"), ("reel", "tiktok", "note", "facebook", "youtube")
SHAPES = {
    "once": ("Everyone posts once", []),
    "launch": ("Launch with reviews", [
        ("Main creators", 3, "any", [("Teaser", 0, 4, STORY, 2, False, "Show the box, not the product. Say when it's out."), ("Launch", 7, 13, VIDEO, 1, True, "First use, on camera."), ("Last call", 28, 30, STORY, 1, False, "")]),
        ("Reviewers", 6, "small", [("Reviews", 11, 25, REVIEW, 1, False, "An honest review after a week of use.")])]),
    "same": ("Same creators throughout", [
        ("Main creators", 4, "any", [("Teaser", 0, 3, STORY, 2, False, ""), ("Launch", 6, 10, VIDEO, 1, False, ""), ("Tutorial", 18, 23, FEED, 1, False, ""), ("Last call", 32, 34, STORY, 1, False, "")])]),
    "waves": ("New creators each wave", [
        ("First wave", 4, "any", [("Wave 1", 0, 6, VIDEO, 1, False, "")]), ("Second wave", 4, "any", [("Wave 2", 5, 12, VIDEO, 1, False, "")]), ("Third wave", 3, "any", [("Wave 3", 11, 18, FEED, 1, False, "")])]),
    "day": ("Everyone on one day", [("Big name", 1, "big", [("Sale day", 0, 0, FEED, 1, False, "")]), ("The crowd", 8, "small", [("Sale day", 0, 1, VIDEO, 1, False, "")])]),
    "blank": ("An empty calendar", [("Main creators", 3, "any", [])]),
    "live": ("They go live", []),
    "clip": ("Videos for you", []),
}


def pick(liked, platforms):
    """The first kind of post on this list that goes to a platform the brand wants."""
    return next((make for make in liked if not platforms or MAKES[make][2] in platforms), "any")
