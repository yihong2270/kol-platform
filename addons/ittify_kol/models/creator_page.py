"""A creator's own page: what kind of creator they are, and for each kind of work (Reels, photos, TikTok) how many there are, what a usual one gets, and the best of them. The team has it on top of /app/k/<id>, and
whoever gets its secret link sees the same.

Reels are counted one by one, once somebody wants to know: that takes a paid call for every 50 (`_count_reels()`). From then on every read adds the new ones, and takes off what was taken down. It never starts from the beginning by itself.
Nothing here is an estimate. What a platform doesn't say is left out, and so is what only its creator can see.
"""
import logging
import re
import secrets
from collections import Counter
from datetime import timedelta
from urllib.parse import quote

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import consteq, hmac

from ..services import links, makes, platforms, words
from .explore import SIZES
from .reference import PLATFORMS, day_of

_logger = logging.getLogger(__name__)
FACE = "profile"  # what stands for the photo on a profile, among the pictures of posts (models/covers.py)
BEST = 8  # of a kind at most hang on a page
KEPT = 10  # and so many are kept with the count, because posts older than the last 40 aren't (KEEP_POSTS). When one is taken down the next one takes its place, and has its picture already
COUNT_AGAIN = 30  # days, when somebody asks for fresh numbers
ENOUGH = 5  # posts, before one of them can be called a usual one
HARDLY = 3  # with fewer than this a kind isn't worth a place of its own
KNOWN = 50  # of the newest that were counted, by their link: more than one answer holds
LATEST = 24  # posts say what a usual one is
NOTES = 1 / 3  # of its followers count when we choose what the page is about: a brand asks first how often something is watched, and nobody outside can see that on XiaoHongShu or Facebook
LOST = timedelta(days=45)  # nobody could read an account for that long, though we tried: it's private now, or gone
MONTH, WEEK = timedelta(days=30), timedelta(days=7)
YOUNG = timedelta(days=3)  # a post that was read this soon after it went up isn't done yet

# What a creator of that size is called, and what it means
SIZE_WORDS = {"nano": ("Nano", "under 10K followers"), "micro": ("Micro", "10K to 100K followers"), "mid": ("Mid-tier", "100K to 500K followers"), "macro": ("Macro", "500K followers and up")}
# (platform, kind): what one and several are called there
CALLED = {
    ("instagram", "reel"): ("Reel", "Reels"), ("instagram", "video"): ("video", "videos"), ("instagram", "photo"): ("photo post", "photo posts"),
    ("tiktok", "reel"): ("video", "videos"), ("tiktok", "photo"): ("photo post", "photo posts"), ("tiktok", ""): ("TikTok", "TikToks"),  # it counts both together
    ("youtube", "reel"): ("Short", "Shorts"), ("youtube", "video"): ("long video", "long videos"), ("youtube", ""): ("video", "videos"),
    ("xhs", "photo"): ("picture note", "picture notes"), ("xhs", "video"): ("video note", "video notes"), ("xhs", ""): ("note", "notes"),
}
# Besides an email, a phone number or a chat link (`words.contact`): a name to write to, an address without https, a chat's name with a colon behind it, "hello at aina dot my"
REACH = re.compile(r"@[\w.]{2,}|\b[\w-]+\.(?:com|net|org|my|co|io|me|ee|bio|link|shop|store|asia|biz|info|xyz)\b|\b(?:vx|wx|we\s?chat|whats?app|wasap|telegram|line\s?id)\W{0,3}(?:id|no)?\s*[:：]"
                   r"|\b[\w-]+\.[a-z]{2,6}/\w|(?:微信|薇信)\W{0,3}号?\W{0,3}(?:[:：]|[\w-]{0,3}[a-z\d][\w-]{4,})|\bat\s+[\w-]+\s+dot\s+(?:com|my|net|co)\b", re.I)
A_DAY, BETWEEN = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]20\d\d\b"), re.compile(r"[\s().\-–—/|_·•\ufe0f\u20e3]")  # what people put between the digits of a number, the little boxes around them too


def reaches(line):
    """Whether a line has a way to reach somebody in it. Eight digits in a row aren't a price or a day."""
    return bool(words.contact(line) or REACH.search(line) or re.search(r"\d{8}", BETWEEN.sub("", A_DAY.sub(" x ", line))))


def called(platform, kind, several=True):
    return CALLED.get((platform, kind), ("post", "posts"))[bool(several)]


def middle(values):
    """The one in the middle, so a single post that everybody saw doesn't bend it."""
    values = sorted(v for v in values if v)
    half = len(values) // 2
    return 0 if not values else values[half] if len(values) % 2 else (values[half - 1] + values[half]) // 2


def round_down(n):
    """The round number just below: 23,400 is 20,000, and 17,000 is 15,000."""
    if n < 10:
        return int(n)
    size = 10 ** (len(str(int(n))) - 1)
    return 3 * size // 2 if size * 1.5 <= n < size * 2 else int(n) // size * size


def same(url):
    """What stands for a post, however it's linked: on Instagram one has an address with /p/ and one with /reel/, and what XiaoHongShu puts behind the one of a note is another one every time."""
    url = url or ""
    return platforms._instagram_shortcode(url) or (url.split("?")[0] if "xiaohongshu.com/" in url else url)


class KolAccountReels(models.Model):
    _inherit = "kol.account"

    reels = fields.Integer("Reels ever", readonly=True, copy=False, help="Reels or Shorts, counted one by one. On TikTok every video, as TikTok says it.")
    reels_more = fields.Boolean("There are more", readonly=True, copy=False)
    reels_since = fields.Date("First Reel", readonly=True, copy=False)
    reels_views = fields.Float("Views of all Reels", digits=(16, 0), readonly=True, copy=False)
    reels_best = fields.Json("Best Reels", readonly=True, copy=False)
    reels_upto = fields.Datetime("Newest post when they were counted", readonly=True, copy=False)
    reels_last = fields.Json("The newest ones that were counted", readonly=True, copy=False, help="By their link: see _had().")
    reels_on = fields.Date("Reels counted on", readonly=True, copy=False)
    reels_error = fields.Char("Why they couldn't be counted", readonly=True, copy=False)

    # ------------------------------------------------------------ what the page says about one account

    def _reads(self):
        """{account: when its numbers were read last}. `last_tracked` is also the last time it didn't work."""
        return dict(self.env["kol.metric.snapshot"].sudo()._read_group([("account_id", "in", self.ids), ("post_id", "=", False), ("source", "=", "public")], ["account_id"], ["captured_at:max"]))

    def _in_sight(self):
        """Without those that nobody outside could read for a while: private by now, or gone. When it was us who couldn't look, that says nothing about them."""
        reads = self._reads()
        return self.filtered(lambda a: not reads.get(a) or not a.last_error or platforms.our_side(a.last_error) or not a.last_tracked or a.last_tracked < reads[a] + LOST)

    def _live(self):
        """Where their profile is. The address we were given, or the one their name makes. A XiaoHongShu profile has a long number in its address: without that nobody can say where it is."""
        self.ensure_one()
        if (self.profile_url or "").startswith("http"):
            return self.profile_url
        name = self.external_id or self.handle if self.platform == "xhs" else self.handle
        name = (name or "").strip().lstrip("@")
        return links.page_of(self.platform, quote(name)) if name and (self.platform != "xhs" or re.fullmatch(r"[0-9a-f]{20,}", name)) else ""

    def _made(self):
        """How many they ever made here: [{n, what, more, kind, every}]. Only what was counted one by one, or what the platform says itself, which is `every` post, whatever it is."""
        self.ensure_one()

        def row(n, kind, more=False, every=False):
            return {"n": n, "what": called(self.platform, kind, n != 1), "more": more, "kind": kind, "every": every}
        if self.platform in ("tiktok", "xhs"):
            return [row(self.posts_count, "", every=True)] if self.posts_count else []
        if self.platform not in ("instagram", "youtube"):
            return []
        whole = {**row(self.posts_count, "video" if self.platform == "youtube" else "photo", every=True), "what": called(self.platform, "", self.posts_count != 1)}
        if not self.reels_on:
            return [whole] if self.platform == "youtube" and self.posts_count else []
        if not self.reels:
            return [whole] if self.posts_count else []
        longer = self.posts_count - self.reels if self.platform == "youtube" and not self.reels_more else 0
        return [row(self.reels, "reel", self.reels_more)] + ([row(longer, "video")] if longer > 0 else [])

    def _rows(self):
        """The posts a page can speak of, the newest first: every one since `kept_since`, and none that was missing from the last answer."""
        self.ensure_one()
        return [self._row(p) for p in self.env["kol.content"].sudo().search([("account_id", "=", self.id), ("missed", "=", False), ("posted_at", ">=" if self.kept_since else "!=", self.kept_since)])]

    def _row(self, post):
        """One post, for the page. `views` only where everybody sees them."""
        kind = post.kind or ""  # a live video, or one from before anybody asked YouTube what it is
        return {"url": post.url or "", "at": post.posted_at, "kind": kind, "words": self._words(post.caption), "views": post.views if makes.in_public(self.platform, kind) else 0, "likes": post.likes}

    def _shows(self, rows):
        """The kind of post their page is about: Reels where there are any, on YouTube what they make most, videos on TikTok unless there are hardly any, and "" for notes."""
        self.ensure_one()
        if self.platform == "tiktok" and rows and len([r for r in rows[:LATEST] if r["kind"] != "photo"]) < ENOUGH:
            return ""
        if self.platform == "youtube":
            kinds = Counter(r["kind"] for r in rows[:LATEST])
            return max(("reel", "video", ""), key=lambda kind: kinds[kind])
        if self.platform == "instagram" and not self.reels and rows and all(r["kind"] != "reel" for r in rows):
            return "photo"
        return "" if self.platform in ("xhs", "facebook") else "reel"

    def _kinds(self, rows, ever=None):
        """The kinds of work a page can show of this account, as the platform itself keeps them apart: photo posts next to Reels, long videos next to Shorts. TikTok and XiaoHongShu have all of it in one place ("").
        What it's about comes first. A few of something else aren't worth a place, and a few of what it's about come last."""
        self.ensure_one()
        about, many = self._shows(rows), Counter(r["kind"] for r in rows)
        for old in self._ever(rows, ever):
            many[old["kind"]] += 1
        if about == "" or self.platform == "tiktok":
            return [""] if rows else []
        return sorted([about] * bool(many[about]) + [kind for kind, n in many.most_common() if kind and kind != about and n >= HARDLY], key=lambda kind: many[kind] < HARDLY)

    def _shelf(self, rows, kind):
        """One kind of their work here: how many of it there are, what a usual one gets, and the best of it, out of so many that we `know`. A number of every post is only said where nothing else is among them."""
        self.ensure_one()
        alone = not kind or all(r["kind"] in (kind, "") for r in rows)
        made = next((m for m in self._made() if (alone if m["every"] else m["kind"] == kind)), None)
        best, know = self._best(rows, kind)
        if made and made["n"] < len(best):  # "2 notes" above three of them: the platform's number is of another day than its posts
            made = None
        return {"kind": kind, "made": made, "usual": self._usual_one(rows, kind or self._shows(rows)), "best": best, "know": know}

    def _views_of(self, text):
        """How often one of these is usually watched. On YouTube a Short and a long video are two different things, and the account's own number is of both."""
        rows = self._rows() if self.platform == "youtube" else []
        usual = rows and self._usual_one(rows, "reel" if makes.kind("youtube", text) == "short" else "video")
        return (usual["n"] if usual and usual["of"] == "views" else 0) if rows else self.median_views

    def _usual_one(self, rows, kind):
        """What a usual post of a kind gets: {n, of, what}. The same number of views as on every other page, unless other kinds are in that one. Likes where nobody outside can see how often something was watched.
        Somebody with two Reels has no usual one yet, and three photos haven't either. Where we never read a post, it's what stands on the account."""
        self.ensure_one()
        mine, others = ([r for r in rows[:LATEST] if (kind in ("", r["kind"])) == ours] for ours in (True, False))
        name = called(self.platform, kind if others or self.platform != "tiktok" else "", False)  # a video there is a TikTok, unless they post pictures as well
        views, likes = ([r[of] for r in mine if r[of]] for of in ("views", "likes"))
        if len(views) >= ENOUGH or not rows and self.median_views and makes.in_public(self.platform, kind):
            same_as_there = self.median_views and kind == self._shows(rows) and not any(r["views"] for r in others)
            return {"n": self.median_views if same_as_there else middle(views), "of": "views", "what": name}
        n = middle(likes) if len(likes) >= ENOUGH else 0 if rows else self.avg_likes
        return {"n": n, "of": "likes", "what": name if rows or kind != "reel" else "post"} if n else None

    def _pace(self, rows, read):
        """How often: {n: 3, what: "Reels", per: "week"}. In the last month, or since the twelfth newest where that's longer ago: one busy afternoon isn't a habit. Never from less than a week, and nothing about somebody who stopped."""
        self.ensure_one()
        kind, newest = self._shows(rows), rows[:12]
        if not read or len(newest) < 4 or newest[0]["at"] < read - LOST:
            return None
        start = min(max(min(newest[-1]["at"], read - MONTH), rows[-1]["at"]), read - WEEK)  # `rows` has every post since its last one
        each = len([r for r in rows if r["at"] > start and kind in ("", r["kind"])]) / ((read - start).total_seconds() / 86400)
        n, per = next(((max(round(each * long), 1), per) for per, long in (("week", 7), ("month", 30)) if each * long >= 0.75), (0, ""))
        return {"n": n, "what": called(self.platform, kind, n != 1), "per": per} if n else None

    def _steady(self, rows, read):
        """{n, of, over}: "9 of the last 10 got over 20,000 views", with the highest round number that at least eight in ten passed. Without those that were only just up when we read them."""
        self.ensure_one()
        kind = self._shows(rows)
        old = [r["views"] for r in rows if r["kind"] == kind and r["views"] and read and r["at"] <= read - YOUNG][:10]
        if len(old) < ENOUGH:
            return None
        over = round_down(sorted(old, reverse=True)[-(-len(old) * 8 // 10) - 1] - 1)
        return {"n": len([v for v in old if v > over]), "of": len(old), "over": over} if over else None

    def _ever(self, rows, best=None):
        """The best ones of all that were counted, without those that are among `rows` already. `best`: when they were only just counted and nobody has kept that yet."""
        self.ensure_one()
        here = {same(r["url"]) for r in rows} | {same(p.url) for p in self.content_ids.filtered("missed")}
        return [{"url": old["url"], "at": platforms.parse_time(old["on"]), "kind": old["kind"], "words": self._words(old["caption"]), "views": old["views"] if makes.in_public(self.platform, old["kind"]) else 0, "likes": old["likes"]}
                for old in (self.reels_best if best is None else best) or [] if same(old["url"]) not in here]

    def _best(self, rows, kind, most=BEST, ever=None):
        """(the best of a kind, out of how many): the best ever where all of them were counted, together with what came since. Otherwise the best of those we keep."""
        self.ensure_one()
        mine = [r for r in rows + self._ever(rows, ever) if kind in ("", r["kind"])]
        return sorted(mine, key=lambda r: (-r["views"], -r["likes"]))[:most], len(mine)

    def _counted(self):
        """What a count goes through: on YouTube everything, on Instagram the Reels."""
        return ("reel", "video", "") if self.platform == "youtube" else ("reel",)

    @staticmethod
    def _words(caption, most=90):
        """The first line somebody wrote under a post, without its hashtags. A line with a way to reach them is left out altogether: who works with InstaKOL is booked here."""
        for part in (caption or "").splitlines():
            part = " ".join(w for w in part.split() if not w.startswith("#"))
            if any(c.isalnum() for c in part) and not reaches(part):
                return part if len(part) <= most else part[:most].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"
        return ""

    def _all_kept(self):
        """Every post of theirs that we keep, word for word: for the copy of their own details."""
        self.ensure_one()
        rows = [{"url": p.url or "", "on": day_of(p.posted_at or None), "caption": p.caption or "", "views": p.views, "likes": p.likes, "comments": p.comments} for p in self.content_ids]
        here = {same(r["url"]) for r in rows}
        return rows + [{**old, "on": day_of(platforms.parse_time(old["on"]) or None)} for old in self.reels_best or [] if same(old["url"]) not in here]

    # ------------------------------------------------------------ how many Reels

    def _brought(self):
        """Those that a company added to somebody who was here already, with whatever number it typed. Until one of us has checked them, or their owner proved them, that is its word alone.
        What it added together with the person is what we said yes to: nobody has a page before that."""
        return self.sudo().filtered(lambda a: not a.verified_by and a.create_uid.partner_id.commercial_partner_id.is_brand and a.create_date != a.partner_id.create_date)

    def _ask_count(self, again=0, first=False):
        """Go through all their Reels in the background, unless that was done less than `again` days ago. Where the pictures of the best ones are missing it's done again tomorrow, and right away if they were counted before
        our yes, when nobody kept any (`covers_on`). True when it's on its way.
        One account after the other, in a line of its own (odoo/start.sh): a list of five hundred creators can take hours, and nobody's ID or plan waits for that. `first`: before all of those, because somebody waits for this one."""
        bare, today = self._bare(), fields.Date.context_today(self)
        asked = self.sudo().filtered(lambda a: platforms.can_count(self.env, a.platform) and not a.partner_id.kol_sample and (
            not a.reels_on or a.reels_error or (today - a.reels_on).days >= (min(again, bool(a.covers_on)) if a in bare else again)))
        if first:
            asked._count_jobs().filtered(lambda j: j.state == "pending").write({"priority": 10})
        for account in asked - asked._counting():
            account.with_delay(priority=10 if first else 12, channel="root.count", identity_key=f"kol-reels-{account.id}", description=f"Count the Reels of {account.display_name}")._count_reels()
        return bool(asked)

    def _count_jobs(self):
        return self.env["queue.job"].sudo().search([("identity_key", "in", [f"kol-reels-{a.id}" for a in self]), ("state", "in", ("wait_dependencies", "pending", "enqueued", "started"))])

    def _counting(self):
        """Those whose Reels are being counted right now, or soon."""
        return self.browse({int(key.rsplit("-", 1)[1]) for key in self._count_jobs().mapped("identity_key")})

    def _count_reels(self):
        """Go through all of them. What they say is kept by a job of its own, done in a moment: when somebody else writes to the account right then, that one is tried again, and nothing is paid for twice."""
        self.ensure_one()
        me = self.sudo()
        if not me.exists() or me.partner_id.kol_closed_on:
            return False
        try:
            posts, whole = platforms.everything(self.env, me)
            if not posts and "reel" in me.content_ids.mapped("kind"):
                raise platforms.PlatformError(_("Nothing came back, though there are some."))
            said = me._sum_up(posts, whole)
            if me._pictured() and not me._disk_full():
                me._ask_covers(posts, best=said["values"]["reels_best"])
        except platforms.PlatformError as exc:
            said = {"values": {"reels_error": str(exc)[:250]}}  # the number from before stays
        me.with_delay(priority=1, identity_key=f"kol-reels-{self.id}", description=f"Keep the count of {self.display_name}")._keep_count(**said)
        return not said["values"]["reels_error"]

    def _count_in(self, posts, whole=True, kinds=("reel",)):
        self._keep_count(**self._sum_up(posts, whole, kinds))

    def _keep_count(self, values, numbers=(), gone=()):
        if not self.exists() or self.partner_id.kol_closed_on:
            return  # they left while we were counting
        Content = self.env["kol.content"]
        Content.browse(gone).exists().unlink()
        for ident, found in numbers:
            Content.browse(ident).exists().write(found)
        self.write(values)

    def _sum_up(self, posts, whole=True, kinds=("reel",)):
        """What all their posts together say: the `values` of the account, today's `numbers` for the posts we have, and which of those are `gone`: a post of these `kinds` that we have and this list hasn't was taken down."""
        here, when = {same(p.get("url")): p for p in posts}, {id(p): platforms.parse_time(p.get("posted_at")) for p in posts}
        stopped = not whole and posts and when[id(posts[-1])]  # what is pinned to the top is older than that
        gone = self.content_ids.filtered(lambda p: p.kind in kinds and same(p.url) not in here and (whole or stopped and p.posted_at and p.posted_at > stopped))
        numbers = [[p.id, {"missed": False, **{k: here[same(p.url)][k] for k in ("views", "likes", "comments", "kind") if here[same(p.url)].get(k) is not None}}] for p in self.content_ids if same(p.url) in here]
        reels = [(when[id(p)], p) for p in posts if p.get("kind") == "reel"]
        times, newest = sorted(at for at, _p in reels if at), sorted(((at, same(p.get("url"))) for at, p in reels if at), reverse=True)[:KNOWN]
        return {"gone": gone.ids, "numbers": numbers, "values": {
            "reels": len(reels), "reels_more": not whole, "reels_since": day_of(times[0]) if times else False, "reels_views": sum(p.get("views") or 0 for _at, p in reels),
            "reels_upto": times[-1] if times else self.last_post_at or fields.Datetime.now(), "reels_last": [link for _at, link in newest], "reels_on": fields.Date.context_today(self), "reels_error": False,
            "reels_best": self._top([], posts)}}

    def _top(self, before, posts):
        """The best ones of every kind that is counted, for as long as we keep the count: those from `before`, and these, with what they have now."""
        found, kinds = {same(old["url"]): old for old in before}, self._counted()
        for p in posts:
            old = found.get(same(p.get("url")), {})
            found[same(p.get("url"))] = {"url": p.get("url") or "", "on": p.get("posted_at") or "", "caption": (p.get("caption") or "")[:300], "kind": p.get("kind") or old.get("kind") or "",
                                         **{k: old.get(k, 0) if p.get(k) is None else p[k] for k in ("views", "likes", "comments")}}
        ranked = sorted(found.values(), key=lambda p: (p["views"] if makes.in_public(self.platform, p["kind"]) else 0, p["likes"]), reverse=True)
        return [p for kind in kinds for p in [p for p in ranked if p["kind"] == kind][:KEPT]]

    def _had(self, url, at):
        """Whether the count has this one already. The newest are known by their link: a list of Reels has the moment one was uploaded, a list of posts the moment it went up, and that can be days later."""
        return at <= self.reels_upto or same(url) in (self.reels_last or [])

    def _seen_again(self, more, gone):
        """What was watched more since they were counted counts too. What isn't up any more doesn't, and isn't among their best."""
        def counted(p):
            return p.kind == "reel" and p.posted_at and self._had(p.url, p.posted_at)
        if self.reels_upto and self.platform != "tiktok":  # TikTok says how many there are by itself
            links, lost = {same(p.url) for p in gone}, gone.filtered(counted)
            self.write({"reels": max(self.reels - len(lost), 0), "reels_views": max(self.reels_views + sum(n for p, n in more.items() if counted(p)) - sum(lost.mapped("views")), 0),
                        "reels_best": [b for b in self.reels_best or [] if same(b["url"]) not in links]})
        return super()._seen_again(more, gone)

    def _learn(self, data):
        """After every read: the Reels that came since they were counted. Whoever has only a few posts is counted right here, because one answer holds them all.
        Where nearly all of them are new there may be more than an answer holds: then the pages are turned back to the last one we know, mostly one more call, and no further."""
        super()._learn(data)
        posts, ever = data.get("posts") or [], data.get("posts_count")
        if self.platform == "tiktok":
            if ever:
                self.write({"reels": ever, "reels_on": fields.Date.context_today(self)})
            return
        if posts and ever and len(posts) >= ever and all(p.get("kind") for p in posts):
            self._count_in(posts, kinds=("reel", "video", "photo"))
            return
        if not self.reels_upto:
            return

        def came(posts):
            return [(at, p) for p in posts if (at := platforms.parse_time(p.get("posted_at"))) and not self._had(p.get("url"), at)]
        newer = came(posts)
        if len(newer) > max(len(posts) - platforms.PINNED - 1, 8):
            if not platforms.can_count(self.env, self.platform):  # they were few enough for one answer once, and there is no other way to count them
                self.write({"reels_best": False, "reels_upto": False, "reels_last": False, "reels_on": False})
                return
            try:
                data["posts"] = posts = list({same(p.get("url")): p for p in platforms.everything(self.env, self, since=self.reels_upto)[0] + posts}.values())
            except platforms.PlatformError as exc:
                _logger.info("The new Reels of %s wait for the next read: %s", self.display_name, exc)
                return
            newer = came(posts)
        self.reels_best = self._top(self.reels_best or [], [p for p in posts if p.get("kind")])
        if newer:
            fresh = [p for _at, p in newer if p.get("kind") == "reel"]
            self.write({"reels": self.reels + len(fresh), "reels_views": self.reels_views + sum(p.get("views") or 0 for p in fresh), "reels_upto": max(at for at, _p in newer),
                        "reels_last": ([same(p.get("url")) for _at, p in sorted(newer, key=lambda row: row[0], reverse=True)] + (self.reels_last or []))[:KNOWN]})


def behind(pages, key):
    """Whose page a key opens. `pages`: what `_pages()` of a list or a campaign gives."""
    return next((partner for partner, mine in pages.items() if consteq(mine, key)), None) if key.isascii() else None


class KolRosterPages(models.Model):
    _inherit = "kol.roster"

    def _pages(self):
        """{creator: the key of their page below this list's link}. Nobody a company brought itself: what it calls them, and whether they are here too, is between it and them."""
        self.ensure_one()
        own = self._own(self.company_id) if self.company_id else {}
        return self._here().filtered(lambda p: p not in own)._page_keys(self)


class KolCampaignPages(models.Model):
    _inherit = "kol.campaign"

    def _pages(self):
        """The same for everybody the team proposes to a client, who picks from names. Never on a campaign a brand bought itself: there they are Creator A and B until they say yes."""
        self.ensure_one()
        return {} if self.is_self_serve or self.is_own else self._on_client_page().partner_id._page_keys(self)


class ResPartnerPage(models.Model):
    _inherit = "res.partner"

    kol_page_token = fields.Char(copy=False, index=True, groups="base.group_system", help="The team's link to this creator's page, for brands: public numbers and what a brand pays, never a fee or a contact.")
    kol_card_token = fields.Char(copy=False, index=True, groups="base.group_system", help="The link they hand out themselves. The same page, and its prices open for a brand that is signed in.")

    def _page_open(self):
        """Whether somebody outside may see it: they're on the roster. An account they add later waits for our yes by itself (it isn't active until then), so a link that was sent goes on working."""
        self.ensure_one()
        me = self.sudo()
        return bool(me.is_kol and me.active and me.kol_stage == "roster" and not me.kol_closed_on and not me.kol_closing and not me.kol_sample)

    def _page_accounts(self):
        """Where they post, biggest first. Without what has no number, what nobody of us has looked at yet, what only a company says is theirs, and what nobody outside could read for a while."""
        accounts = self.sudo().with_context(active_test=True).kol_account_ids.filtered(lambda a: a.followers or a.median_views or a.posts_count)
        return (accounts - accounts._brought())._in_sight().sorted("followers", reverse=True)

    def _page_keys(self, place):
        """{creator: what stands for them in an address below the link of `place`}. No record number, and another one in every place. Only those who may be seen, and have something to show."""
        seen = self.filtered(lambda p: p._page_open())
        return {p: hmac(self.env(su=True), "kol-page", f"{place._name}-{place.id}-{p.id}")[:24] for p in seen & seen._page_accounts().partner_id}

    def _page_share(self, on=True, own=False):
        """The secret link, made or taken back. A new one never opens the old one's page. `own`: the one a creator hands out. The team's stays as it is then."""
        self.ensure_one()
        me, link = self.sudo(), "kol_card_token" if own else "kol_page_token"
        if on and not me._page_open():
            raise UserError(_("Brands can't see this creator yet. Say yes to them first."))
        if on and not me._page_accounts():
            raise UserError(_("There is nothing to show yet. Add an account, then refresh the numbers."))
        me[link] = (me[link] or secrets.token_urlsafe(16 if own else 24)) if on else False  # theirs stands in a profile or a chat, so it's as short as it can be
        if on:
            me._page_ready(first=not own)
        return me[link]

    def _page_ready(self, first=False):
        """Somebody outside is about to get links to their pages: count every Reel, unless that was done in the last month. It stops at half of what may be asked for in a month (`_all_from_tikhub`)."""
        return self.filtered(lambda p: p._page_open())._page_accounts()._ask_count(again=COUNT_AGAIN, first=first)

    @api.model
    def _by_link(self, token):
        """Whose page a link opens: the team's or their own. Nobody's when it was taken back, or when they aren't on the roster any more."""
        found = self.sudo().search(["|", ("kol_page_token", "=", token), ("kol_card_token", "=", token)], limit=1) if len(token or "") >= 20 and token.isascii() else self.browse()
        return found if found and found._page_open() else found.browse()

    # ------------------------------------------------------------ what it costs

    def _card_for(self, side, page):
        """What they have a price for, as one side may read it: [(make, how much)]. The "brand" reads what it pays, with everything in it. The "creator" reads what they get.
        Neither reads the other's, and whoever is neither reads what there is a price for, with a 0 where it stood. `page`: what `_page()` gave. Its first account comes first, and on each one what they usually make: a brief about them starts with that.
        Only prices they named, and in plain words (`odd`): what somebody typed for a case of its own can have a fee in it. A plan guesses the others, and they see those before they say yes. Where there are two for the same thing it's the lower one, as in a plan."""
        self.ensure_one()
        marked = {"brand": self.env["kol.booking"].sudo()._with_markup, "creator": lambda fee: fee}.get(side, lambda fee: 0.0)
        places, rows = [a["platform"] for a in page["accounts"]] if page else [], {}
        for rate in self.sudo().kol_rate_ids.filtered(lambda r: r.price > 0 and not r.odd and r.platform in places):
            make = makes.kind(rate.platform, rate.content_format)
            at = (make == "clip", 0 if make == "clip" else places.index(rate.platform), rate.apart, rate.light, make)
            if at not in rows or rate.price < rows[at]:
                rows[at] = rate.price
        first = min(rows, key=lambda at: (at[2], at), default=None)  # a post before a Story, wherever it goes
        return [(at[-1], marked(rows[at])) for at in sorted(rows, key=lambda at: (at != first, at))]

    def _can_book(self, page):
        """Whether a brand can book them from their page: an email for the offer, and a price that stands there."""
        self.ensure_one()
        return bool(self.sudo().email and self._page_open() and self._card_for("anybody", page))

    # ------------------------------------------------------------ what it says

    def _page(self):
        """Everything their page says, the same for the team and for whoever has the link: what kind of creator, and for each account its kinds of work with what they do there.
        What everybody can see and nothing else: no fee, no price, no contact, no note, no warning. None when there is nothing to show."""
        self.ensure_one()
        me, accounts = self.sudo().with_context(active_test=True), self._page_accounts()
        if not accounts:
            return None
        reads, pictures, names = accounts._reads(), accounts._shown_as(), dict(PLATFORMS)
        rows, urls = {a: a._rows() for a in accounts}, {a: a._live() for a in accounts}
        main = max((a for a in accounts if rows[a]), key=lambda a: a.followers * (1 if makes.in_public(a.platform, "reel") else NOTES), default=accounts[:1])
        size, read, face_of = next((key for key, (low, high) in SIZES.items() if low <= main.followers < high), "") if main.followers else "", reads.get(main), next((a for a in accounts if (a.id, FACE) in pictures), main)
        found = []
        for a in main | accounts:
            shelves = [a._shelf(rows[a], kind) for kind in (a._kinds(rows[a]) if a == main else a._kinds(rows[a])[:1]) or [a._shows(rows[a])]]
            for r in (r for shelf in shelves for r in shelf["best"]):
                r["pic"] = pictures.get((a.id, same(r["url"])))
            found.append({"platform": a.platform, "platform_name": names.get(a.platform, ""), "at": a._shown(at="@", instead=""), "url": urls[a], "main": a == main, "followers": a.followers, "engagement": a.engagement_rate,
                          "read": a in reads, "shelves": shelves})
        whole = main.reels_on and main.reels_since and main.reels_views and not main.reels_more and main._shows(rows[main]) == "reel"  # every one of them, so we know when the first was
        return {
            "name": me.name, "first": me._first(), "city": "" if reaches(me.kol_location or "") else me.kol_location or "", "niches": me.kol_niche_ids.mapped("name"), "languages": me.kol_language_ids.mapped("name"),
            "size": SIZE_WORDS[size][0] if size else "", "means": SIZE_WORDS[size][1] if size else "", "checked": bool(me.kol_known_on), "accounts": found,
            "ever": {"views": main.reels_views, "what": called(main.platform, "reel"), "since": main.reels_since} if whole else None,
            "pace": main._pace(rows[main], read), "steady": main._steady(rows[main], read), "work": self._page_work(), "read_on": day_of(read),
            "face": {"pic": pictures.get((face_of.id, FACE)), "url": urls[face_of], "platform_name": names.get(face_of.platform, "")},
        }

    def _page_work(self):
        """What they finished through InstaKOL: {campaigns, views}. No brand's name, and nothing a company did with its own creators.
        The views of those posts where everybody sees them: of every one or of none, and only when that's most of them. The rest is what a creator sent us, and nobody else's."""
        jobs = self.sudo().kol_booking_ids.filtered(lambda b: b.state in ("insights_ok", "billed", "paid") and not b.is_own and not b.is_sales and not b.campaign_id.is_practice)
        if not jobs:
            return None
        views = [p.views for p in jobs.post_ids if makes.in_public(p.platform, p.content_format)]
        return {"campaigns": len(jobs.campaign_id), "views": sum(views) if all(views) and 2 * len(views) > len(jobs.post_ids) else 0}
