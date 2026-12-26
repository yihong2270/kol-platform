"""The pictures on a creator's page: the photo on their profile and the covers of their posts, as small copies of what everybody can see on the platform.

A platform's own address for a picture works for hours or days. So a copy is made right after a read, of what the page shows and nothing else: the latest posts, the best ones, and the photo.
Only of creators who are on the roster or asked to join. Somebody we only found, or that a company follows, has none. What no page needs any more goes at night (`_tidy()`).
"""
import base64
import logging
import secrets
import time
from datetime import timedelta
from urllib.parse import urlsplit

from odoo import api, fields, models

from ..services import makes, pictures, platforms
from .creator_page import BEST, FACE, LATEST, same

_logger = logging.getLogger(__name__)
AGAIN = timedelta(days=7)  # a cover that didn't come isn't asked for again before that
FACE_AGAIN = timedelta(days=30)  # where nothing says that it's another one now
LONG = 45  # seconds for one job. What is left is a job of its own, so a count somebody waits for comes in between
STOP = 4  # this many in a row and not one came: the platform doesn't give them to us today


def file_name(link):
    """What a photo is called where it comes from. The rest of its address is another one every time."""
    return urlsplit(link).path.rsplit("/", 1)[-1][:200]


class KolCover(models.Model):
    _name = "kol.cover"
    _description = "Small copy of a public picture"
    _order = "id"

    account_id = fields.Many2one("kol.account", required=True, ondelete="cascade", index=True)
    post = fields.Char(required=True, help="What stands for the post: see same() in creator_page.py. The photo on the profile has a word of its own.")
    picture = fields.Binary(attachment=True)
    wide = fields.Integer(help="In pixels. 0: it didn't come.")
    high = fields.Integer()
    large = fields.Boolean(help="Asked for at the size of one that hangs as large as four.")
    came_from = fields.Char(help="The name of its file, for the photo on a profile: another name is another photo.")
    key = fields.Char(required=True, index=True, copy=False, default=lambda self: secrets.token_urlsafe(18), help="What stands for it in an address. A new picture has a new one, so nobody's browser shows the old.")
    tried_on = fields.Datetime(required=True, default=fields.Datetime.now)

    _sql_constraints = [("one_each", "unique(account_id, post)", "There is one of this already.")]

    def _open_to(self, user):
        """Whoever may see the page may see its pictures: our team, and everybody else once the creator is on the roster."""
        self.ensure_one()
        account = self.sudo().account_id
        return bool(self.sudo().wide and (user._is_internal() or account.active and account.partner_id._page_open()))

    @api.model
    def _tidy(self):
        """Every night: what isn't on a page any more, and what belonged to somebody who isn't with us."""
        me = self.sudo().with_context(active_test=False)
        for account, covers in me._read_group([], ["account_id"], ["id:recordset"]):
            needed = {FACE, *account._needs()} if account._pictured() else ()
            covers.filtered(lambda c: c.post not in needed).unlink()
            if not needed:
                account.covers_on = False  # should they come back
        self.env.cr.execute("SELECT id FROM ir_attachment a WHERE res_model = 'kol.cover' AND NOT EXISTS (SELECT 1 FROM kol_cover c WHERE c.id = a.res_id)")  # its account went, and the database took the cover with it
        self.env["ir.attachment"].sudo().browse([ident for ident, in self.env.cr.fetchall()]).unlink()


class KolAccountCovers(models.Model):
    _inherit = "kol.account"

    cover_ids = fields.One2many("kol.cover", "account_id", string="Pictures")
    covers_on = fields.Date("Pictures asked for on", readonly=True, copy=False)

    def unlink(self):
        self.sudo().cover_ids.unlink()  # the database would only take the rows, and leave the files
        return super().unlink()

    def _pictured(self):
        """Those whose pictures we keep."""
        def ours(account):
            person = account.partner_id
            return person.is_kol and person.active and not person.kol_closed_on and not person.kol_sample and (person.kol_application == "new" or account.active and person.kol_stage == "roster")
        mine = self.sudo().filtered(ours)
        return mine - mine._brought()

    def _needs(self, best=None):
        """{what stands for a post a page can show: whether it hangs large there}. The best ever (`best`, when they were only just counted), the best of those we keep, and the latest.
        Large are the very best one and, among the long videos of a channel, the best of the latest."""
        self.ensure_one()
        posts = self.env["kol.content"].sudo().search([("account_id", "=", self.id), ("missed", "=", False)])
        ranked = posts.sorted(lambda p: (p.views if makes.in_public(self.platform, p.kind or "") else 0, p.likes), reverse=True)
        ever, top, latest = [b["url"] for b in (self.reels_best if best is None else best) or []], ranked[:BEST].mapped("url"), posts[:LATEST]
        long = ranked.filtered(lambda p: p.kind == "video" and p in latest)[:1].mapped("url") if self.platform == "youtube" else []
        large = {same(link) for link in [*ever[:1], *top[:1], *long] if link}
        return {same(link): same(link) in large for link in [*ever, *top, *latest.mapped("url")] if link}

    def _ask_covers(self, posts, portrait=(), best=None):
        """Right after a read or a count, while the addresses in its answer work: get what is missing, in the background. `posts` and `portrait` as services/platforms.py gives them.
        None while the disk is almost full: that room is for drafts and backups, and a post without a picture has its words."""
        self.ensure_one()
        have, now = {c.post: c for c in self.sudo().cover_ids}, fields.Datetime.now()
        links, needs = {same(p.get("url")): p["cover"] for p in posts if p.get("cover")}, self._needs(best)

        def done(cover, large):
            return cover and (cover.large or not large if cover.wide else cover.tried_on > now - AGAIN)
        wanted = {post: links[post] for post, large in needs.items() if post in links and not done(have.get(post), large)}
        face = have.get(FACE)
        if best is None and (not face or (portrait and file_name(portrait[0]) != face.came_from) or face.tried_on < now - FACE_AGAIN):
            wanted[FACE] = list(portrait)
        if wanted and not self.env["kol.setup"].sudo()._storage()["low"]:
            self.with_delay(priority=11, channel="root.count", identity_key=f"kol-covers-{self.id}-{'latest' if best is None else 'best'}", description=f"Pictures of {self.display_name}")._get_covers(wanted, [post for post in wanted if needs.get(post)])

    def _get_covers(self, wanted, large=()):
        """Get them, one after the other: {what stands for a post: [where its picture may be]}, and which of them hang large. When the account changed meanwhile, this runs again from here: somebody who left in that minute has none."""
        self.ensure_one()
        self = self.sudo()
        if not self.exists() or not self._pictured():
            return
        start, found, tried = time.monotonic(), {}, 0
        for post, links in sorted(wanted.items(), key=lambda row: row[0] != FACE):
            if time.monotonic() - start > LONG or tried >= STOP and not any(found.values()):
                break
            links = links or platforms.portrait(self.env, self)
            found[post] = pictures.fetch(links, pictures.LARGE if post in large else pictures.WIDE)
            wanted[post], tried = links, tried + bool(links)
        self.env.cr.execute("SELECT 1 FROM kol_account WHERE id = %s FOR SHARE", [self.id])
        have = {c.post: c for c in self.cover_ids}
        for post, picture in found.items():
            values = {"tried_on": fields.Datetime.now(), "large": post in large}
            if picture:
                values.update(picture=base64.b64encode(picture[0]), wide=picture[1], high=picture[2], key=secrets.token_urlsafe(18), came_from=file_name(wanted[post][0]) if post == FACE else False)
            if post in have:
                have[post].write(values)
            else:
                self.env["kol.cover"].create({"account_id": self.id, "post": post, **values})
        left = {post: links for post, links in wanted.items() if post not in found}
        if left and any(found.values()):
            self.with_delay(priority=11, channel="root.count", description=f"More pictures of {self.display_name}")._get_covers(left, [post for post in left if post in large])
        elif not any(found.values()):
            _logger.info("No pictures of %s: none of %s came.", self.display_name, tried)

    def _learn(self, data):
        super()._learn(data)
        if self._pictured():
            self.covers_on = fields.Date.context_today(self)
            self._ask_covers(data.get("posts") or [], data.get("portrait") or [])

    def _due_for_tracking(self, limit):
        """Creators on the roster whose pictures nobody asked for yet are read tonight, not next month."""
        due = super()._due_for_tracking(limit)
        if len(due) < limit:
            ready = [p for p in ("instagram", "tiktok", "youtube", "xhs") if platforms.can_read(self.env, p)]
            due |= self.search([("platform", "in", ready), ("covers_on", "=", False), ("last_error", "in", (False, "")), ("last_tracked", "<", fields.Datetime.now() - timedelta(hours=20)),
                                ("partner_id.is_kol", "=", True), ("partner_id.kol_stage", "=", "roster"), ("partner_id.kol_sample", "=", False)], limit=limit - len(due))
        return due

    def _shown_as(self):
        """{(account id, what stands for a post): its picture, for a page}. The photo on the profile stands under FACE."""
        return {(c.account_id.id, c.post): {"src": f"/shortlist/picture/{c.key}", "wide": c.wide, "high": c.high} for c in self.env["kol.cover"].sudo().search([("account_id", "in", self.ids), ("wide", ">", 0)])}


class ResPartnerCovers(models.Model):
    _inherit = "res.partner"

    def _page_ready(self, first=False):
        """Somebody outside is about to see their pages: whoever has no pictures yet is read again now, because the addresses of the last read may have stopped working."""
        bare = self.filtered(lambda p: p._page_open())._page_accounts().filtered(lambda a: not a.covers_on and not a.last_error and platforms.can_read(self.env, a.platform))
        for account in bare:
            account.with_delay(priority=10 if first else 12, identity_key=f"kol-first-look-{account.id}", description=f"Read {account.display_name} for its pictures")._track()
        return super()._page_ready(first)
