"""What a creator can be asked to make in a stage: its name, where it goes, how long to wait for its results, and what it usually costs.

No database here. Words creators read in their own language are in models/stages.py.
"""

# key: (one, several, platform, days until its results are asked, the longest wait)
MAKES = {
    "any": ("post", "posts", "", 7, 30),  # one post wherever each creator does best
    "tiktok": ("TikTok video", "TikTok videos", "tiktok", 7, 30),
    "reel": ("Instagram Reel", "Instagram Reels", "instagram", 7, 30),
    "story": ("Instagram Story", "Instagram Stories", "instagram", 1, 4),  # over in a day, and Instagram doesn't keep its numbers for long
    "note": ("XiaoHongShu note", "XiaoHongShu notes", "xhs", 7, 30),
    "youtube": ("YouTube video", "YouTube videos", "youtube", 14, 30),
    "facebook": ("Facebook post", "Facebook posts", "facebook", 7, 30),
}
SIZES = {"any": (0, 0), "small": (0, 20_000), "mid": (20_000, 100_000), "big": (100_000, 0)}  # followers: from, up to (0: no end)
MADE, LOOK, FIX = 3, 3, 1  # days: to make a draft, for the brand to answer it, for the one change
MOST_POSTS, MOST_STAGES, MOST_GROUPS = 5, 20, 8
STORY_SHARE = 0.3   # of the creator's other Instagram price, when they never gave one for a Story. They see the sum before they say yes
STORY_SEEN = 0.04   # of the followers see a Story. Only for choosing between creators; brands are never shown it as expected views

# What one costs a brand and how many views it gets, until enough creators on the roster can answer that: (price, views) by size
TYPICAL = {
    "any": {"small": (450, 9_000), "mid": (1_300, 30_000), "big": (5_200, 130_000)},
    "tiktok": {"small": (450, 9_000), "mid": (1_300, 30_000), "big": (5_200, 130_000)},
    "reel": {"small": (500, 8_000), "mid": (1_500, 26_000), "big": (6_000, 110_000)},
    "story": {"small": (150, 0), "mid": (400, 0), "big": (1_500, 0)},
    "note": {"small": (400, 0), "mid": (1_100, 0), "big": (4_200, 0)},
    "youtube": {"small": (1_200, 6_000), "mid": (3_500, 30_000), "big": (12_000, 150_000)},
    "facebook": {"small": (350, 4_000), "mid": (900, 15_000), "big": (3_800, 70_000)},
}


def says(make, qty=1):
    """'1 TikTok video', '2 Instagram Stories'"""
    one, several = MAKES[make][:2]
    return f"{qty} {one if qty == 1 else several}"


def kind(platform, text):
    """Which of these a creator's own price is for. Prices are typed by people, so anything that isn't clearly something else counts as the usual."""
    low = (text or "").lower()
    if "story" in low or "stories" in low:
        return "story" if platform == "instagram" else ""
    if platform == "youtube" and "short" in low:
        return ""  # a Short costs a fraction of a video
    return {"tiktok": "tiktok", "instagram": "reel", "xhs": "note", "youtube": "youtube", "facebook": "facebook"}.get(platform, "")


def story_guess(reel):
    """What a Story from someone costs who only gave a price for their other Instagram posts."""
    return max(50.0, round(reel * STORY_SHARE / 10) * 10)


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
}


def pick(liked, platforms):
    """The first kind of post on this list that goes to a platform the brand wants."""
    return next((make for make in liked if not platforms or MAKES[make][2] in platforms), "any")
