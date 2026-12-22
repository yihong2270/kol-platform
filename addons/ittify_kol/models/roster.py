"""Roster upkeep: prospects found outside the roster, posts seen while tracking, niche suggestions to confirm,
and portal invite links that can be sent over WhatsApp."""
import re
from urllib.parse import urlparse

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import notes, platforms

PLATFORM_HOSTS = {
    "instagram": ("instagram.com",), "tiktok": ("tiktok.com",), "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.com"), "xhs": ("xiaohongshu.com", "xhslink.com"),
}
KEEP_POSTS = 40


def profile_from_link(link):
    """(platform, handle, external id) from a profile link, or None if it isn't a profile on a platform we track."""
    link = link.strip()
    if not link:
        return None
    if not link.startswith(("http://", "https://")):
        link = "https://" + link
    parsed = urlparse(link)
    host = (parsed.hostname or "").lower()
    platform = next((p for p, hosts in PLATFORM_HOSTS.items() if any(host == h or host.endswith("." + h) for h in hosts)), None)
    parts = [p for p in parsed.path.split("/") if p]
    if not platform or not parts:
        return None
    external = False
    if platform == "xhs":
        # xiaohongshu.com/user/profile/<id>
        external = parts[-1]
        handle = external
    elif platform == "youtube" and parts[0] == "channel" and len(parts) > 1:
        external = parts[1]
        handle = external
    else:
        handle = parts[0].lstrip("@")
        if handle in ("p", "reel", "watch", "shorts", "video", "explore", "profile.php"):
            return None
    return platform, handle, external, link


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
    caption = fields.Text()
    views = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    engagements = fields.Integer(compute="_compute_engagements", store=True)

    _sql_constraints = [("account_post_unique", "unique(account_id, external_id)", "This post is already recorded.")]

    @api.depends("likes", "comments", "shares", "saves")
    def _compute_engagements(self):
        for post in self:
            post.engagements = (post.likes or 0) + (post.comments or 0) + (post.shares or 0) + (post.saves or 0)

    @api.model
    def _store(self, account, posts):
        """Save or refresh the posts a tracking run returned; keep the newest KEEP_POSTS per account."""
        known = {p.external_id: p for p in self.search([("account_id", "=", account.id)])}
        for post in posts:
            key = str(post.get("external_id") or post.get("url") or "")
            if not key:
                continue
            values = {k: post.get(k) or 0 for k in ("views", "likes", "comments", "shares", "saves")}
            values.update(url=post.get("url") or False, caption=(post.get("caption") or "")[:2000],
                          posted_at=platforms.parse_time(post.get("posted_at")) or False)
            if key in known:
                known[key].write(values)
            else:
                self.create({"account_id": account.id, "external_id": key, **values})
        self.search([("account_id", "=", account.id)], offset=KEEP_POSTS).unlink()


class KolAccountContent(models.Model):
    _inherit = "kol.account"

    content_ids = fields.One2many("kol.content", "account_id", string="Recent posts")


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
        created, skipped, bad = self.env["res.partner"], [], []
        for line in (self.links or "").splitlines():
            if not line.strip():
                continue
            found = profile_from_link(line)
            if not found:
                bad.append(line.strip())
                continue
            platform, handle, external, link = found
            if Account.search_count([("platform", "=", platform), ("handle", "=ilike", handle)]):
                skipped.append(f"{handle} ({platform})")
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
