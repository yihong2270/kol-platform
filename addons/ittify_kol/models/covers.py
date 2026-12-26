"""The pictures on a creator's page: the photo on their profile and the covers of their posts, as small copies of what everybody can see on the platform.

A platform's own address for a picture works for hours or days. So a copy is made right after a read, of what the page shows and nothing else: the best posts of each kind, and the photo.
Only of creators who are on the roster or asked to join. Somebody we only found, or that a company follows, has none. What no page needs any more goes at night (`_tidy()`).
"""
import base64
import logging
import secrets
import time
from datetime import timedelta
from urllib.parse import urlsplit

from odoo import api, fields, models

from ..services import pictures, platforms
from .creator_page import FACE, KEPT, same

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
    came_from = fields.Char(help="The name of the file we asked for last, for the photo on a profile: another name is another photo.")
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
            needed = {FACE, *account._needs()} if account._pictured() and account._in_sight() else ()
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
        """What stands for each post whose picture a page can show: the best of every kind of work, with a few more that move up when one of those is taken down. `best`: when they were only just counted."""
        self.ensure_one()
        rows = self._rows()
        return list(dict.fromkeys(same(r["url"]) for kind in self._kinds(rows, best) for r in self._best(rows, kind, KEPT, best)[0] if r["url"]))

    def _disk_full(self):
        """The disk is almost full: that room is for drafts and backups, and a post without a picture has its words."""
        return self.env["kol.setup"].sudo()._storage()["low"]

    def _bare(self):
        """Those whose best posts of all time have no picture, though they were counted: before our yes, or while the disk was full. Where a picture is comes with another count only."""
        def bare(account):
            rows, fresh = account._rows(), fields.Datetime.now() - AGAIN
            have = {c.post for c in account.cover_ids if c.wide or c.tried_on > fresh}
            ever = {same(old["url"]) for old in account._ever(rows)}
            return any(same(r["url"]) in ever - have for kind in account._kinds(rows) for r in account._best(rows, kind)[0])
        counted = self._pictured().filtered("reels_best")
        return counted.filtered(bare) if counted and not self._disk_full() else counted.browse()

    def _ask_covers(self, posts, portrait=(), best=None):
        """Right after a read or a count, while the addresses in its answer work: get what is missing, in the background. `posts` and `portrait` as services/platforms.py gives them."""
        self.ensure_one()
        have, now = {c.post: c for c in self.sudo().cover_ids}, fields.Datetime.now()
        links, needs = {same(p.get("url")): p["cover"] for p in posts if p.get("cover")}, self._needs(best)
        wanted = {post: links.get(post) or [] for post in needs if (post in links or best is not None and post not in have) and not (post in have and (have[post].wide or have[post].tried_on > now - AGAIN))}
        face = have.get(FACE)
        if best is None and (not face or (portrait and file_name(portrait[0]) != face.came_from) or face.tried_on < now - FACE_AGAIN):
            wanted[FACE] = list(portrait)
        if wanted:
            self.with_delay(priority=11, channel="root.count", identity_key=f"kol-covers-{self.id}-{'latest' if best is None else 'best'}", description=f"Pictures of {self.display_name}")._get_covers(wanted, counted=best is not None)

    def _get_covers(self, wanted, counted=False):
        """Get them, one after the other: {what stands for a post: [where its picture may be]}. When the account changed meanwhile, this runs again from here: somebody who left in that minute has none.
        `counted`: their addresses came with a count, and the next one may be a month away. So what didn't come is written down too, or `_bare()` would have everything counted again tomorrow."""
        self.ensure_one()
        self = self.sudo()
        if not self.exists() or not self._pictured():
            return
        came = {c.post for c in self.cover_ids if c.wide} - {FACE}  # a read and a count can ask for the same ones. Another copy would only have another address, and pages that are open would lose theirs
        wanted = {post: links for post, links in wanted.items() if post not in came}
        start, found, tried = time.monotonic(), {}, 0
        for post, links in sorted(wanted.items(), key=lambda row: row[0] != FACE):
            if time.monotonic() - start > LONG or tried >= STOP and not any(found.values()):
                break
            links = links or (platforms.portrait(self.env, self) if post == FACE else [])
            found[post] = pictures.fetch(links)
            wanted[post], tried = links, tried + bool(links)
        self.env.cr.execute("SELECT 1 FROM kol_account WHERE id = %s FOR SHARE", [self.id])
        have, left = {c.post: c for c in self.cover_ids}, {post: links for post, links in wanted.items() if post not in found}
        goes_on = left and any(found.values())
        for post, picture in {**found, **dict.fromkeys(left if counted and not goes_on else ())}.items():
            values = {"tried_on": fields.Datetime.now(), "came_from": file_name(wanted[post][0]) if post == FACE and wanted[post] else False}
            if picture:
                values.update(picture=base64.b64encode(picture[0]), wide=picture[1], high=picture[2], key=secrets.token_urlsafe(18))
            if post in have:
                have[post].write(values)
            else:
                self.env["kol.cover"].create({"account_id": self.id, "post": post, **values})
        if goes_on:
            self.with_delay(priority=11, channel="root.count", description=f"More pictures of {self.display_name}")._get_covers(left, counted)
        elif not any(found.values()):
            _logger.info("No pictures of %s: none of %s came.", self.display_name, tried)

    def _learn(self, data):
        super()._learn(data)
        if self._pictured() and not self._disk_full():
            self.covers_on = fields.Date.context_today(self)
            self._ask_covers(data.get("posts") or [], data.get("portrait") or [])

    def _due_for_tracking(self, limit):
        """Creators on the roster whose pictures nobody asked for yet are read tonight, not next month."""
        due = super()._due_for_tracking(limit)
        if len(due) < limit and not self._disk_full():
            ready = [p for p in ("instagram", "tiktok", "youtube", "xhs") if platforms.can_read(self.env, p)]
            due |= self.search([("platform", "in", ready), ("covers_on", "=", False), ("last_error", "in", (False, "")), ("last_tracked", "<", fields.Datetime.now() - timedelta(hours=20)),
                                ("partner_id.is_kol", "=", True), ("partner_id.active", "=", True), ("partner_id.kol_stage", "=", "roster"), ("partner_id.kol_sample", "=", False)])._pictured()[:limit - len(due)]
        return due

    def _shown_as(self):
        """{(account id, what stands for a post): its picture, for a page}. The photo on the profile stands under FACE."""
        return {(c.account_id.id, c.post): {"src": f"/shortlist/picture/{c.key}", "wide": c.wide, "high": c.high} for c in self.env["kol.cover"].sudo().search([("account_id", "in", self.ids), ("wide", ">", 0)])}


class ResPartnerCovers(models.Model):
    _inherit = "res.partner"

    def _page_ready(self, first=False):
        """Somebody outside is about to see their pages: whoever has no pictures yet is read again now, because the addresses of the last read may have stopped working."""
        accounts = self.filtered(lambda p: p._page_open())._page_accounts()
        for account in accounts.filtered(lambda a: not a.covers_on and not a.last_error and platforms.can_read(self.env, a.platform)) if not accounts._disk_full() else ():
            account.with_delay(priority=10 if first else 12, identity_key=f"kol-first-look-{account.id}", description=f"Read {account.display_name} for its pictures")._track()
        return super()._page_ready(first)
