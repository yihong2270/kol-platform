"""Roster upkeep: prospects found outside the roster, posts seen while tracking, niche suggestions to confirm,
and portal invite links that can be sent over WhatsApp."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import links, notes, platforms

KEEP_POSTS = 40


def profile_from_link(link):
    """(platform, handle, external id, tidy link) from a profile link, or None if it isn't a profile on a platform we track.
    Short links are read by links.profiles(), which opens them first."""
    return links.profile(links.find(link) or link)


class KolContent(models.Model):
    """A post on a KOL's own account, seen while tracking. Shows what they post and how it performs."""

    _name = "kol.content"
    _description = "KOL post seen while tracking"
    _order = "posted_at desc, id desc"

    account_id = fields.Many2one("kol.account", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one(related="account_id.partner_id", store=True, index=True, string="KOL")
    platform = fields.Selection(related="account_id.platform", store=True)
    external_id = fields.Char(index=True)
    url = fields.Char("Link")
    posted_at = fields.Datetime("Posted")
    kind = fields.Selection([("reel", "Reel, Short or TikTok video"), ("video", "Longer video"), ("photo", "Pictures")], "What it is", index=True)
    caption = fields.Text()
    views = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    missed = fields.Boolean("Not in the last answer", help="Taken down, or only out of sight for a while. The creator's page leaves it out until an answer has it again. If the next one hasn't got it either, it's deleted.")
    engagements = fields.Integer(compute="_compute_engagements", store=True)

    _sql_constraints = [("account_post_unique", "unique(account_id, external_id)", "This post is already recorded.")]

    @api.depends("likes", "comments", "shares", "saves")
    def _compute_engagements(self):
        for post in self:
            post.engagements = (post.likes or 0) + (post.comments or 0) + (post.shares or 0) + (post.saves or 0)

    @api.model
    def _store(self, account, posts, ever=None):
        """Save or refresh the posts a tracking run returned; keep the newest KEEP_POSTS per account, and none that were taken down. `ever`: how many there are in all, where the platform says it."""
        mine, here = self.search([("account_id", "=", account.id)]), self.browse()
        before, newest = {p: p.views for p in mine}, max(filter(None, mine.mapped("posted_at")), default=False)
        known = {p.external_id: p for p in mine}
        links = {code: p for p in mine if (code := platforms._instagram_shortcode(p.url))}  # Instagram's own number for a post isn't the one others go by: once the creator signs in, the same post comes with the other
        for post in posts:
            key = str(post.get("external_id") or post.get("url") or "")
            if not key:
                continue
            values = {k: post[k] for k in ("views", "likes", "comments", "shares", "saves") if post.get(k) is not None}  # what an answer doesn't say isn't a zero: another one said it before
            values.update(url=post.get("url") or False, caption=(post.get("caption") or "")[:2000],
                          posted_at=platforms.parse_time(post.get("posted_at")) or False, missed=False)
            if post.get("kind"):
                values["kind"] = post["kind"]
            old = known.get(key) or links.get(platforms._instagram_shortcode(post.get("url")))
            if old:
                old.write(values)
            here |= old or self.create({"account_id": account.id, "external_id": key, **values})
        row = posts if ever and len(posts) >= ever else posts[platforms.PINNED:]  # an answer is the latest in a row, below some old ones that are pinned to the top
        since = min(filter(None, (platforms.parse_time(p.get("posted_at")) for p in row)), default=False)
        if since:
            account.kept_since = min(account.kept_since, since) if account.kept_since and newest and since <= newest else since  # further back when it goes on where the last answer ended
        codes, last = {platforms._instagram_shortcode(p.url) for p in here} - {None}, max(filter(None, here.mapped("posted_at")), default=False)
        twice = (mine - here).filtered(lambda p: platforms._instagram_shortcode(p.url) in codes)  # from before we knew it by its link
        missed = (mine - here - twice).filtered(lambda p: since and p.posted_at and since <= p.posted_at < last)  # what is newer than this answer isn't missing from it: some are a few days old
        twice.unlink()
        account._seen_again({p: p.views - n for p, n in before.items() if p in here}, missed.filtered("missed"))
        missed.exists().missed = True
        self.search([("account_id", "=", account.id)], offset=KEEP_POSTS).unlink()
        self._give_kinds(account)

    @api.model
    def _give_kinds(self, account=None):
        """What a post is, where the platform didn't say or nobody asked yet (setup.py runs it on every start). Everything on TikTok is a video.
        On Instagram only Reels show how often they were watched, unless its owner signed in: then the link says it."""
        self.env.flush_all()
        self.env.cr.execute("""UPDATE kol_content SET kind = CASE
            WHEN platform = 'tiktok' OR url LIKE '%%/reel/%%' THEN 'reel' WHEN external_id ~ '^[0-9]{12,}$' THEN 'photo' WHEN views > 0 THEN 'reel' ELSE 'photo' END
            WHERE kind IS NULL AND platform IN ('tiktok', 'instagram')""" + (" AND account_id = %s" if account else ""), (account.id,) if account else None)
        if self.env.cr.rowcount:
            self.invalidate_model(["kind"])

    @api.model
    def _give_since(self):
        """Posts from before `kept_since` was kept (setup.py runs it on every start). The last answer says it, as in _store(): its posts were written at the same moment, and the oldest three of them may be pinned to the top.
        Whoever has no more posts than we keep has nothing in between."""
        self.env.flush_all()
        self.env.cr.execute("""UPDATE kol_account a SET kept_since = (
                SELECT c.posted_at FROM kol_content c WHERE c.account_id = a.id AND c.posted_at IS NOT NULL AND c.write_date = (SELECT max(write_date) FROM kol_content WHERE account_id = a.id) ORDER BY c.posted_at OFFSET %s LIMIT 1)
            WHERE a.kept_since IS NULL AND COALESCE(a.posts_count, 0) NOT BETWEEN 1 AND (SELECT count(*) FROM kol_content c WHERE c.account_id = a.id)""", (platforms.PINNED,))
        if self.env.cr.rowcount:
            self.env["kol.account"].invalidate_model(["kept_since"])


class KolAccountContent(models.Model):
    _inherit = "kol.account"

    content_ids = fields.One2many("kol.content", "account_id", string="Recent posts")
    kept_since = fields.Datetime("We have every post since", readonly=True, copy=False, help="What we keep from before that is pinned to the top of the profile, or from a time with gaps.")

    def _seen_again(self, more, gone):
        """After every answer: how much more the posts we had were watched ({post: views}), and which were missing for the second time. We don't keep those. models/creator_page.py takes it over into the count."""
        gone.unlink()


class ResPartnerRoster(models.Model):
    _inherit = "res.partner"

    kol_stage = fields.Selection(
        [("prospect", "Prospect"), ("roster", "On the roster")], string="Roster status", default="roster", index=True,
        help="A prospect is someone staff found but InstaKOL hasn't worked with or signed up yet.")
    kol_source = fields.Char("Found through", help="For example ZXKOL, a client suggestion, or a hashtag search.")
    kol_content_ids = fields.One2many("kol.content", "partner_id", string="Recent posts")

    # Niche tags the AI wasn't sure about: staff confirm or dismiss them.
    kol_niche_pending = fields.Boolean("Niche tags to confirm", index=True, copy=False)
    kol_niche_suggested_ids = fields.Many2many(
        "kol.niche", "kol_partner_niche_suggested_rel", "partner_id", "niche_id", string="Suggested niches", copy=False)
    kol_niche_evidence = fields.Char("Why the AI suggests them", copy=False)

    kol_invite_url = fields.Char("Portal invite link", copy=False, groups="ittify_kol.group_kol_staff",
                                 help="A personal link for this KOL to set a password and open the KOL portal. "
                                      "Send it by WhatsApp or email. It works until they have set a password.")

    def action_kol_accept_niches(self):
        for partner in self.filtered("kol_niche_pending"):
            if partner.kol_niche_suggested_ids:
                partner.kol_niche_ids = [(6, 0, partner.kol_niche_suggested_ids.ids)]
            partner.write({"kol_niche_pending": False, "kol_niche_locked": True,
                           "kol_niche_suggested_ids": [(5, 0, 0)]})

    def action_kol_dismiss_niches(self):
        self.write({"kol_niche_pending": False, "kol_niche_suggested_ids": [(5, 0, 0)], "kol_niche_evidence": False})

    def action_kol_to_roster(self):
        self.filtered(lambda p: p.kol_stage == "prospect").write({"kol_stage": "roster"})

    def action_kol_invite_link(self):
        """Make the KOL a portal login (if they have none) and a personal link to set their password.
        The link is for sending by WhatsApp, so the invite never depends on email delivery."""
        self.ensure_one()
        if not self.is_kol:
            raise UserError(_("Only KOLs can be invited to the KOL portal."))
        if not self.email:
            raise UserError(_("Add this KOL's email first: it becomes their login."))
        partner = self.sudo()
        users = partner.with_context(active_test=False).user_ids
        if users.filtered(lambda u: not u.share):
            raise UserError(_("This contact is a staff user, not a KOL."))
        if not users:
            if self.env["res.users"].sudo().search_count([("login", "=", self.email.strip().lower())]):
                raise UserError(_("Another login already uses %s.", self.email))
            self.env["res.users"].sudo().with_context(no_reset_password=True).create({
                "name": self.name, "login": self.email.strip().lower(), "partner_id": self.id,
                "groups_id": [(6, 0, [self.env.ref("base.group_portal").id])],
            })
        partner.signup_prepare()
        self.kol_invite_url = partner._get_signup_url_for_action(url="/my/kol")[self.id]
        if self.kol_stage == "prospect":
            self.kol_stage = "roster"
        notes.post(self, _("Portal invite link created by %s.", self.env.user.name))
        return True

    def _kol_first_link(self):
        """The link to choose a first password, made anew each time it's shown or sent: one that was kept is too old by the next offer.
        Nothing for somebody who has signed in before."""
        self.ensure_one()
        partner = self.sudo()
        if partner.kol_portal_state != "invited":
            return ""
        if partner.signup_type != "signup":
            partner.signup_prepare()
        return partner._get_signup_url_for_action(url="/my/kol")[partner.id]


class KolProspectWizard(models.TransientModel):
    """Paste profile links found anywhere (ZXKOL, a hashtag search, a client's wish list) to add them as prospects."""

    _name = "kol.prospect.wizard"
    _description = "Add prospects from profile links"

    links = fields.Text("Profile links", required=True,
                        help="One link per line: Instagram, TikTok, YouTube, Facebook or XiaoHongShu profiles.")
    source = fields.Char("Found through", default="ZXKOL")
    niche_ids = fields.Many2many("kol.niche", string="Niches (optional)")
    language_ids = fields.Many2many("kol.language", string="Languages (optional)")
    result = fields.Text(readonly=True)

    def action_add(self):
        self.ensure_one()
        Account = self.env["kol.account"]
        created, skipped, bad, left = self.env["res.partner"], [], [], []
        for line, found in links.profiles((self.links or "").splitlines()[:200]):
            if not found:
                bad.append(line.strip())
                continue
            platform, handle, external, link = found
            if Account.search_count([("platform", "=", platform), ("handle", "=ilike", handle)]):
                skipped.append(f"{handle} ({platform})")
                continue
            if self.env["kol.forgotten"]._asked(platform, handle):
                left.append(f"{handle} ({platform})")
                continue
            partner = self.env["res.partner"].create({
                "name": handle, "is_kol": True, "kol_stage": "prospect", "kol_source": self.source,
                "kol_niche_ids": [(6, 0, self.niche_ids.ids)], "kol_language_ids": [(6, 0, self.language_ids.ids)],
            })
            account = Account.create({"partner_id": partner.id, "platform": platform, "handle": handle,
                                      "profile_url": link, "external_id": external})
            if platform != "facebook":
                account.with_delay(priority=10, description=f"First read of {handle}")._track()
            created |= partner
        message = _("Prospects added: %s.", len(created))
        if skipped:
            message += " " + _("Already on file: %s.", ", ".join(skipped))
        if left:
            message += " " + _("Asked us not to follow them: %s.", ", ".join(left))
        if bad:
            message += " " + _("Not a profile link we recognise: %s.", ", ".join(bad))
        if not created:
            raise UserError(message)
        return {
            "type": "ir.actions.act_window", "name": message, "res_model": "res.partner", "view_mode": "list,form",
            "domain": [("id", "in", created.ids)],
            "views": [(self.env.ref("ittify_kol.view_partner_kol_list").id, "list"),
                      (self.env.ref("ittify_kol.view_partner_kol_form").id, "form")],
        }
