"""A company's own creators: upload the list they already keep, track everyone on it, invite them, and run campaigns with them.

What the company typed (fees, contacts, notes) stays on its own link to the creator, kol.brand.creator. Only the public
accounts are shared, so the same person on five companies' lists is read once and each company sees its own notes.
In these campaigns the company pays its creators itself: InstaKOL takes no money, so there is no markup and no payout.
"""
import json
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, links, notes, sheet_reader
from .tracking import line

JOINED = ("joined",)
AGREED = ("approved", "posted", "insights_due", "insights_ok", "paid")


class KolBrandSheet(models.Model):
    """An uploaded list, kept only until the company has checked how it was read."""

    _name = "kol.brand.sheet"
    _description = "A company's uploaded creator list"
    _order = "id desc"

    brand_id = fields.Many2one("res.partner", required=True, ondelete="cascade", index=True)
    name = fields.Char("File", required=True)
    tables = fields.Text(help="JSON: what the file held.")
    mapping = fields.Text(help="JSON: what each column holds.")
    by_ai = fields.Boolean()
    state = fields.Selection([("check", "To check"), ("done", "Added")], default="check", required=True)
    added = fields.Integer("New")
    known = fields.Integer("Already on the list")

    @api.model
    def _open(self, brand, name, data):
        """Read a file and guess its columns. Raises SheetError when it isn't a list."""
        tables = sheet_reader.read(data, name)
        mapping, by_ai = [sheet_reader.guess(t) for t in tables], False
        if config.get(self.env, "anthropic_api_key"):
            try:
                mapping, by_ai = ai.map_columns(self.env, tables, sheet_reader.FIELDS), True
            except ai.AIError:
                pass  # the guess stands, and the company checks it either way
        return self.create({"brand_id": brand.id, "name": (name or "List")[:120], "tables": json.dumps(tables, ensure_ascii=False),
                            "mapping": json.dumps(mapping), "by_ai": by_ai})

    def _read(self):
        """(tables, mapping, people, reasons rows were left out)"""
        self.ensure_one()
        tables, mapping = json.loads(self.tables or "[]"), json.loads(self.mapping or "[]")
        found, skipped = sheet_reader.people(tables, mapping)
        return tables, mapping, found, skipped

    def _add_all(self):
        """Put everyone on the company's list and start reading their accounts."""
        self.ensure_one()
        if self.state == "done":
            return 0
        _tables, _mapping, found, _skipped = self._read()
        Link = self.env["kol.brand.creator"]
        room = Link._room(self.brand_id)
        added = known = 0
        for person in found:
            if added >= room:
                break
            _link, new = Link._put(self.brand_id, person, self.name)
            added += new
            known += not new
        self.write({"state": "done", "tables": False, "mapping": False, "added": added, "known": known})  # nothing of the file is kept
        return added

    @api.model
    def _cron_forget(self):
        self.search([("state", "=", "check"), ("create_date", "<", fields.Datetime.now() - timedelta(days=7))]).unlink()


class KolBrandCreator(models.Model):
    """One creator on one company's list, with what that company knows about them. Never shown to another company."""

    _name = "kol.brand.creator"
    _description = "A company's own creator"
    _order = "name"

    brand_id = fields.Many2one("res.partner", string="Company", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", string="Creator", required=True, ondelete="cascade", index=True)
    account_ids = fields.Many2many("kol.account", string="Accounts the company listed")
    name = fields.Char("What the company calls them", required=True)
    email = fields.Char()
    phone = fields.Char()
    fee = fields.Float("What they charge the company")
    niche = fields.Char()
    location = fields.Char()
    language = fields.Char()
    tags = fields.Char(help="Comma-separated.")
    note = fields.Text()
    source = fields.Char()
    token = fields.Char(required=True, copy=False, index=True, default=lambda self: secrets.token_urlsafe(18))
    state = fields.Selection([("listed", "Not invited"), ("invited", "Invited"), ("joined", "Joined")], default="listed", required=True, index=True)
    invited_at = fields.Datetime()
    mailed_at = fields.Datetime("Last emailed")
    joined_at = fields.Datetime()

    _sql_constraints = [("once", "unique(brand_id, partner_id)", "This creator is already on the list.")]

    # ------------------------------------------------------------ putting people on the list

    @api.model
    def _room(self, brand):
        limit = config.get_int(self.env, "brand_track_limit", 300)
        return max(0, limit - self.search_count([("brand_id", "=", brand.id)]))

    @api.model
    def _put(self, brand, person, source=""):
        """(link, whether it is new). `person` is what sheet_reader.people() returns."""
        Account = self.env["kol.account"].with_context(active_test=False)
        Partner = self.env["res.partner"]
        accounts = Account.browse()
        for platform, handle, _external, _link in person["accounts"]:
            hit = Account.search([("platform", "=", platform), "|", ("handle", "=ilike", handle), ("handle", "=ilike", f"@{handle}")], limit=1)
            accounts |= hit.filtered(lambda a: not a.partner_id.kol_sample)
        partner = accounts[:1].partner_id
        if not partner:
            niches = self.env["kol.niche"].search([]).filtered(lambda n: n.name.lower() in (person.get("niche") or "").lower())
            partner = Partner.create({
                "name": person["name"][:80], "is_kol": True, "kol_stage": "prospect", "kol_source": f"On {brand.name}'s list"[:120],
                "kol_niche_ids": [(6, 0, niches.ids)], "kol_deal_mail": False})
        have = {(a.platform, a.handle.lstrip("@").lower()) for a in accounts}
        for platform, handle, external, link in person["accounts"]:
            if (platform, handle.lower()) in have:
                continue
            account = Account.create({
                "partner_id": partner.id, "platform": platform, "handle": handle, "external_id": external or False, "profile_url": link or links.page_of(platform, handle),
                "followers": int(min(person["followers"].get(platform) or 0, 500_000_000)), "median_views": int(min(person["views"].get(platform) or 0, 500_000_000))})
            accounts |= account
            if platform != "facebook":
                account.with_delay(priority=15, description=f"First read of {handle}")._track()
        link = self.search([("brand_id", "=", brand.id), ("partner_id", "=", partner.id)], limit=1)
        details = {"email": person.get("email", "")[:120], "phone": person.get("phone", "")[:40], "fee": min(person.get("fee") or 0, 10_000_000),
                   "niche": person.get("niche", "")[:120], "location": person.get("location", "")[:80], "language": person.get("language", "")[:80],
                   "tags": ", ".join(person.get("tags") or [])[:200], "note": "\n".join(person.get("note") or [])[:2000]}
        if link:
            link.write({**{k: v for k, v in details.items() if v}, "account_ids": [(4, a.id) for a in accounts]})
            return link, False
        return self.create({**details, "brand_id": brand.id, "partner_id": partner.id, "name": person["name"][:80], "source": (source or "")[:120],
                            "account_ids": [(6, 0, accounts.ids)], "state": "joined" if self._same_people(brand, partner) else "listed"}), True

    @api.model
    def _same_people(self, brand, partner):
        """They already accepted an earlier invitation from this company."""
        return bool(self.env["kol.booking"].sudo().search_count([
            ("partner_id", "=", partner.id), ("campaign_id.client_id.commercial_partner_id", "=", brand.id), ("is_own", "=", True), ("state", "in", AGREED)]))

    # ------------------------------------------------------------ the board

    def _tag_list(self):
        return [t.strip() for t in (self.tags or "").split(",") if t.strip()]

    @api.model
    def _board(self, brand, q="", platform="", tag="", state="", sort="followers"):
        """[{link, accounts, best}] for the company's table, best first."""
        domain = [("brand_id", "=", brand.id)]
        if state in dict(self._fields["state"].selection):
            domain.append(("state", "=", state))
        if q:
            domain += ["|", "|", ("name", "ilike", q), ("account_ids.handle", "ilike", q), ("note", "ilike", q)]
        if tag:
            domain.append(("tags", "ilike", tag))
        key = {"followers": "followers", "growth": "growth_30d", "views": "median_views", "likes": "avg_likes", "comments": "avg_comments",
               "shares": "avg_shares", "saves": "avg_saves", "engagement": "engagement_rate"}.get(sort, "followers")
        rows = []
        for link in self.search(domain, limit=1000).with_context(active_test=False):
            accounts = link.account_ids.filtered(lambda a: not platform or a.platform == platform).sorted(lambda a: -(a[key] or 0))
            if accounts or not platform:
                rows.append({"link": link, "accounts": accounts, "best": max(accounts.mapped(key) or [0])})
        rows.sort(key=(lambda r: r["link"].name.lower()) if sort == "name" else (lambda r: -(r["best"] or 0)))
        return rows

    @api.model
    def _trends(self, accounts):
        trends = {}
        if accounts:
            self.env.cr.execute("""SELECT account_id, followers FROM (SELECT account_id, followers, captured_at,
                row_number() OVER (PARTITION BY account_id ORDER BY captured_at DESC) AS n FROM kol_metric_snapshot
                WHERE account_id = ANY(%s) AND followers > 0) s WHERE n <= 14 ORDER BY account_id, captured_at""", (accounts.ids,))
            for account_id, followers in self.env.cr.fetchall():
                trends.setdefault(account_id, []).append(followers)
        return {k: line(v, 84, 24) for k, v in trends.items()}

    # ------------------------------------------------------------ inviting

    def _invite_url(self):
        self.ensure_one()
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        return f"{base}/join/{self.token}"

    def _invited(self):
        self.filtered(lambda l: l.state == "listed").write({"state": "invited", "invited_at": fields.Datetime.now()})

    def _mail_invite(self):
        """Email the invitation to everyone here who has an address. Returns how many went out."""
        if not self.env["res.users"]._kol_mail_on():
            return 0
        template = self.env.ref("ittify_kol.mail_template_kol_brand_invite", raise_if_not_found=False)
        sent = 0
        today = {}
        cap = config.get_int(self.env, "invite_mail_cap", 50)  # a stranger who signs up can't use us to write to thousands of people
        for link in self.filtered(lambda l: l.email and l.state != "joined"):
            brand = link.brand_id.id
            if brand not in today:
                today[brand] = self.search_count([("brand_id", "=", brand), ("mailed_at", ">", fields.Datetime.now() - timedelta(days=1))])
            if today[brand] >= cap:
                self.env["kol.security.event"]._note("too_fast", f"{link.brand_id.name}: over {cap} invitations in a day", alert=True)
                break
            if template:
                template.sudo().send_mail(link.id, force_send=False)
                sent += 1
                today[brand] += 1
                link.mailed_at = fields.Datetime.now()
                link._invited()
        return sent

    def _accept(self, partner):
        """The creator said yes to this company: they can be booked for its campaigns."""
        self.ensure_one()
        if partner != self.partner_id:
            partner._kol_absorb(self.partner_id)
            link = self.exists() or self.search([("brand_id", "=", self.brand_id.id), ("partner_id", "=", partner.id)], limit=1)
        else:
            link = self
        link.write({"state": "joined", "joined_at": fields.Datetime.now()})
        waiting = self.env["kol.booking"].sudo().search([
            ("partner_id", "=", partner.id), ("state", "=", "proposed"), ("is_own", "=", True),
            ("campaign_id.client_id.commercial_partner_id", "=", link.brand_id.id), ("campaign_id.state", "in", ("approved", "running"))])
        waiting._send_offer()
        link.brand_id._brand_tell(_("%s joined", link.name), _("%s accepted your invitation. You can book them for your campaigns.", link.name), "/brand/creators")
        return link


class ResPartnerWorkspace(models.Model):
    _inherit = "res.partner"

    kol_brand_link_ids = fields.One2many("kol.brand.creator", "partner_id", string="On these companies' lists")

    def _kol_claimable(self):
        """Nobody has ever signed in as this person, been paid, or been taken on: a company or a search put them here."""
        self.ensure_one()
        partner = self.sudo().with_context(active_test=False)
        return bool(partner.is_kol and partner.kol_stage == "prospect" and not partner.kol_sample and not partner.user_ids and not partner.bank_ids
                    and not partner.kol_ic_locked and not partner.kol_account_ids.filtered("verified_by"))

    def _kol_absorb(self, other):
        """The same person was on file twice: move the empty copy's accounts, lists and bookings here."""
        self.ensure_one()
        if other == self or not other.exists():
            return
        if not other._kol_claimable():
            raise UserError(_("That profile already belongs to someone. Write to us and we'll sort it out."))
        other = other.sudo().with_context(active_test=False)
        for link in other.kol_brand_link_ids:
            mine = self.sudo().kol_brand_link_ids.filtered(lambda l: l.brand_id == link.brand_id)
            if mine:
                mine.write({"account_ids": [(4, a.id) for a in link.account_ids], "fee": mine.fee or link.fee, "email": mine.email or link.email, "phone": mine.phone or link.phone})
                link.unlink()
            else:
                link.partner_id = self.id
        for roster in self.env["kol.roster"].sudo().search([("partner_ids", "in", other.id)]):
            roster.partner_ids = [(3, other.id), (4, self.id)]
        other.kol_account_ids.write({"partner_id": self.id})
        other.kol_booking_ids.write({"partner_id": self.id})
        notes.post(self.sudo(), _("Joined with a profile kept from %s.", other.kol_source or _("an earlier search")))
        other.write({"active": False, "is_kol": False})

    def _brand_tell(self, title, text, url):
        """A short email to a company, or to the person there who made the campaign it's about. When they have left, the company gets it."""
        template = self.env.ref("ittify_kol.mail_template_brand_note", raise_if_not_found=False)
        for brand in self.sudo():
            if not brand.email or not brand.is_company and not brand.user_ids and brand.with_context(active_test=False).user_ids:
                brand = brand.commercial_partner_id
            if template and brand.email:
                template.sudo().with_context(note_title=title, note_text=text, note_url=url).send_mail(brand.id, force_send=False)


class KolCampaignOwn(models.Model):
    _inherit = "kol.campaign"

    is_own = fields.Boolean("With the company's own creators", index=True, readonly=True,
                            help="The company books and pays its own creators. InstaKOL tracks and reports, and takes no money.")

    @api.model
    def _own_start(self, brand, person, values, links, fees, shape="once", after=0, draft=False, like=None):
        """A campaign with creators from the company's own list. When everyone posts once it starts now; any other shape goes to the calendar first,
        drawn as it was in `like` when it's that campaign again."""
        if not links:
            raise UserError(_("Tick at least one creator."))
        campaign = self.create({
            **values, "client_id": person.id, "is_self_serve": True, "is_own": True, "state": "draft", "budget": 0, "open_deal": False, "designing": shape != "once",
            "user_id": self.env.ref("base.user_admin").id, "platform_ids": [(6, 0, self.env["kol.platform"].search([("code", "in", links.account_ids.mapped("platform"))]).ids)]})
        if like and shape != "once" and not like._one_stage():
            campaign._lay_like(like, links)
        else:
            campaign._lay_out(shape, campaign.start_date, campaign.end_date, after, draft, links)
        for link in links.filtered(lambda l: not l.fee and fees.get(l.id)):  # the first fee typed for someone is worth keeping on the list
            link.fee = max(0.0, min(fees[link.id], 10_000_000))
        if shape == "once":
            campaign.stage_ids.qty = max(1, min(campaign.own_posts or 1, 20))
        campaign._match_own()
        for booking in campaign.booking_ids:
            campaign._own_fee(booking, links, fees, 1 if shape == "once" else booking.stage_id.qty)
        if shape == "once":
            campaign._own_go()
        return campaign

    @staticmethod
    def _own_fee(booking, links, fees, times=1):
        """The fee typed for this person, instead of the usual one from the list. With several stages it is for one post, so it counts that many times."""
        link = links.filtered(lambda l: l.partner_id == booking.partner_id)[:1]
        if link:
            fee = max(0.0, min((fees.get(link.id, link.fee) or 0.0) * times, 10_000_000))
            booking.write({"proposed_rate": fee, "client_price": fee})

    def _own_go(self):
        """The calendar is ready: creators who joined get their offer now, the rest once they accept the invitation."""
        self.ensure_one()
        self._require_state("draft")
        if not self.booking_ids:
            raise UserError(_("Tick at least one creator."))
        self.write({"state": "approved", "designing": False})
        self._sell()
        self._offer_own()
        if self.start_date <= fields.Date.context_today(self):
            self.action_start()

    def _offer_own(self):
        """Send the company's own creators on this campaign their offer. Whoever hasn't accepted its invitation gets it when they do."""
        for campaign in self:
            campaign.booking_ids.filtered(lambda b, c=campaign: b.is_own and b.state == "proposed" and c._joined(b.partner_id))._send_offer()

    def _own_add(self, links, fees, group=None):
        """More of its own creators on a campaign that is running."""
        self.ensure_one()
        on = self.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id
        links = links.filtered(lambda l: l.partner_id not in on)
        added = self.env["kol.booking"].sudo()
        if self.group_ids:
            group = group or self.group_ids.filtered("is_own")[:1]
            group.link_ids |= links
            self._match_own()
            added = self.booking_ids.filtered(lambda b: b.partner_id in links.partner_id and b.state == "proposed")
            if len(group._open_stages()) == 1:
                for booking in added:
                    self._own_fee(booking, links, fees)
        else:
            for link in links:
                account = link.account_ids.sorted("followers", reverse=True)[:1]
                added |= added.create({"campaign_id": self.id, "partner_id": link.partner_id.id, "account_id": account.id, "deliverables": self.own_deliverables or _("1 post"),
                                       "posts_expected": max(1, self.own_posts or 1), "state": "proposed"})
                self._own_fee(added[-1:], links, fees)
        joined = links.filtered(lambda l: l.state == "joined").partner_id
        added.filtered(lambda b: b.partner_id in joined)._send_offer()
        return added.partner_id

    def _own_drop(self, partner):
        """Take someone off: before it's sent they leave the calendar, after that only what they haven't posted."""
        self.ensure_one()
        mine = self.sudo().booking_ids.filtered(lambda b: b.is_own and b.partner_id == partner and b.state not in ("cancelled", "declined"))
        if self.state == "draft":
            for group in self.sudo().group_ids.filtered("is_own"):
                group.link_ids = group.link_ids.filtered(lambda l: l.partner_id != partner)
            mine.unlink()
            return
        if mine.post_ids or mine.filtered(lambda b: b.state not in ("proposed", "offered", "approved")):
            raise UserError(_("They've already posted, so they stay on the campaign."))
        told = mine.filtered(lambda b: b.state in ("offered", "approved") and b.partner_id.user_ids)
        mine.write({"state": "cancelled"})
        for pack in told._packs():
            pack[:1]._write_to("mail_template_kol_cancelled", stage="", rest=False)

    def _own_end(self):
        """The company stops it today: stages nobody has posted for are dropped, and what is up is measured now instead of in a few days."""
        self.ensure_one()
        campaign, today = self.sudo(), fields.Date.context_today(self)
        campaign._require_state("running")
        later = campaign.stage_ids.filtered(lambda s: s.sold and not s.removed_on and s.start_date > today and not s._here().post_ids)
        gone = later._here()
        told = gone.filtered(lambda b: b.state in ("offered", "approved") and b.partner_id.user_ids)
        gone._keep_parcel()
        gone.write({"state": "cancelled"})
        later.write({"removed_on": today, "move_to": False, "move_by": False})
        for pack in told._packs():
            rest = pack[:1]._mine().filtered(lambda b: b.state in ("offered", "approved", "posted", "insights_due"))
            pack[:1]._write_to("mail_template_kol_cancelled", stage=", ".join(pack.stage_id.mapped("name")) if rest else "", rest=bool(rest))
        for stage in campaign.stage_ids.filtered(lambda s: s.sold and not s.removed_on and s.end_date > today):
            stage.end_date = max(today, stage.start_date)
        campaign.end_date = today
        campaign.action_end()
        for post in campaign.booking_ids.post_ids.filtered(lambda p: p.booking_id.stage_id and not p.asked_on):
            post.write({"asked_on": today, "due_on": today + timedelta(days=post.booking_id.stage_id.send_days)})
            post.with_delay(priority=8, description=f"Results day of {post.url}")._results_day()

    own_deliverables = fields.Char("What each creator posts")
    own_posts = fields.Integer("Posts each", default=1)

    @api.model
    def _cron_own(self):
        """Own campaigns follow their dates too, whoever has answered."""
        today = fields.Date.context_today(self)
        for campaign in self.sudo().search([("is_own", "=", True), ("state", "=", "approved"), ("start_date", "<=", today)]):
            campaign.action_start()


class KolBookingOwn(models.Model):
    _inherit = "kol.booking"

    own_paid_on = fields.Date("Paid by the company on", readonly=True, copy=False)

    def _brand_agree(self):
        """The company settled it with the creator outside InstaKOL."""
        for booking in self.sudo().filtered(lambda b: b.is_own and b.state in ("proposed", "offered")):
            booking.write({"agreed_fee": booking.proposed_rate, "fee_locked": True, "state": "approved"})
            notes.post(booking, _("Marked as agreed by the company."))

    def _brand_has(self):
        """A company got a video straight from one of its own creators, not through these pages."""
        self.ensure_one()
        if not self.is_own or not self._is_clip() or self.state != "approved" or self.handed_on:
            raise UserError(_("There's no video to wait for here."))
        self.sudo()._hand_over()

    def _brand_paid(self):
        ready = self.sudo().filtered(lambda b: b.is_own and b.state in AGREED and not b.own_paid_on)
        if not ready:
            raise UserError(_("They haven't agreed yet."))
        for booking in ready:
            booking.own_paid_on = fields.Date.context_today(booking)
            if booking.state == "insights_ok":
                booking.write({"state": "paid", "paid_on": booking.own_paid_on})
            notes.post(booking, _("Marked as paid by the company."))
