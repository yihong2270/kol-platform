"""Writing to creators who aren't here yet, and asking for somebody a brand has in mind.

What we know about how to reach them is only what their own profile shows everybody (services/contacts.py). An email goes out from here, with a personal link to join and a way to say
"never again" on it. Everything else (WhatsApp, a message on Instagram, TikTok or XiaoHongShu) is opened and sent by a person on the team, because no platform lets a machine start a
conversation; the text is ready to paste and what was sent is written down.

The rules: one message and one reminder, never to somebody who said no, never more emails a day than the setting allows, and what we kept about people who never answered goes after a year.
"""
import json
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import config, contacts, links, makes, notes, words
from .deals import PLANNING
from .reference import PLATFORMS

HOWS = [("email", "Email"), ("whatsapp", "WhatsApp"), ("instagram", "Instagram"), ("tiktok", "TikTok"), ("xhs", "XiaoHongShu"), ("youtube", "YouTube"), ("facebook", "Facebook"), ("telegram", "Telegram"),
        ("page", "Their link page")]
REMIND, SILENT, KEEP = 3, 14, 365  # days: until the reminder, until we stop waiting, until what we kept about somebody who never answered goes


class KolApproach(models.Model):
    _name = "kol.approach"
    _description = "A creator we wrote to"
    _order = "id desc"

    partner_id = fields.Many2one("res.partner", "Creator", required=True, ondelete="cascade", index=True)
    how = fields.Selection(HOWS, required=True)
    to = fields.Char(help="The address or name it went to.")
    user_id = fields.Many2one("res.users", "Written by", default=lambda self: self.env.user)
    campaign_id = fields.Many2one("kol.campaign", "About", ondelete="set null")
    lang = fields.Char()
    sent_at = fields.Datetime(default=fields.Datetime.now, required=True)
    again_at = fields.Datetime("Reminded")
    state = fields.Selection([("sent", "No answer yet"), ("joined", "Joined"), ("no", "Said no"), ("quiet", "Never answered")], default="sent", required=True, index=True)

    @api.model
    def _cron_reach(self):
        """Every day: one reminder for emails nobody answered, stop waiting after a while, and forget people who never came."""
        now, Each = fields.Datetime.now(), self.env["kol.campaign"]._each
        self.env["kol.wish"]._close()
        waiting = self.sudo().search([("state", "=", "sent")])
        left = self._left_today() if self.env["res.users"]._kol_mail_on() else 0
        for approach in waiting.filtered(lambda a: a.how == "email" and not a.again_at and a.sent_at < now - timedelta(days=REMIND))[:max(left, 0)]:
            Each(approach, lambda a: a._remind())
        waiting.filtered(lambda a: max(a.sent_at, a.again_at or a.sent_at) < now - timedelta(days=SILENT)).write({"state": "quiet"})
        old = self.env["res.partner"].sudo().search([("is_kol", "=", True), ("kol_stage", "=", "prospect"), ("kol_application", "=", False), ("create_date", "<", now - timedelta(days=KEEP)), ("kol_brand_link_ids", "=", False)], limit=200)
        for partner in old.filtered(lambda p: p._kol_claimable() and not p.kol_wish_ids.filtered(lambda w: w.state == "asking") and not self.env["kol.booking"].sudo().with_context(active_test=False).search_count([("partner_id", "=", p.id)], limit=1)):
            Each(partner, lambda p: p.unlink())

    def _remind(self):
        self.ensure_one()
        partner = self.partner_id
        if self.state != "sent" or not partner._may_write():
            return
        self.again_at = fields.Datetime.now()
        partner._reach_mail(self, again=True)

    @api.model
    def _left_today(self):
        """How many emails may still go out today. A new sender that writes to many strangers at once ends up in everybody's spam."""
        start = fields.Datetime.now() - timedelta(hours=24)
        return config.get_int(self.env, "reach_daily", 40) - self.sudo().search_count([("how", "=", "email"), "|", ("sent_at", ">", start), ("again_at", ">", start)])


class KolAccountReach(models.Model):
    _inherit = "kol.account"

    bio = fields.Text(prefetch=False)
    contacts = fields.Text("Ways to reach them, from their profile", prefetch=False)

    def _keep_about(self, about):
        """Only for people who aren't here yet: whoever joined gave us their own number and address."""
        for account in self:
            if account.partner_id._may_write():
                account.write({"bio": (about.get("bio") or "")[:2000], "contacts": json.dumps(contacts.read(about.get("bio"), about.get("links"), about.get("email"), about.get("phone"))[:12])})

    def _learn(self, data):
        super()._learn(data)
        if data.get("about"):
            self._keep_about(data["about"])


class ResPartnerReach(models.Model):
    _inherit = "res.partner"

    kol_approach_ids = fields.One2many("kol.approach", "partner_id")
    kol_wish_ids = fields.One2many("kol.wish", "partner_id")
    kol_reach_token = fields.Char(copy=False, index=True, groups="base.group_system", help="The personal link in what we write to them.")
    kol_reach_no = fields.Boolean("Doesn't want to hear from us", copy=False)

    # ------------------------------------------------------------ how to reach them

    def _ways(self):
        """[{how, value, url, where}] the surest first: what the team typed, what their profiles say, and the inbox of each platform."""
        self.ensure_one()
        partner, names, found = self.sudo(), dict(PLATFORMS), []

        def add(way, where):
            if (way["how"], way["value"].lower()) not in [(w["how"], w["value"].lower()) for w in found]:
                found.append({**way, "where": where})
        for way in contacts.read(email=partner.email or "", phone=partner.phone or ""):
            add(way, _("typed by the team"))
        accounts = partner.kol_account_ids.sorted("followers", reverse=True)
        for account in accounts:
            for way in json.loads(account.contacts or "[]"):
                add({**way, "platform": account.platform}, _("on their %s", names.get(account.platform)))
        for account in accounts:
            add({"how": account.platform, "value": account._shown("@"), "url": contacts.inbox(account.platform, account.handle, account.profile_url or "")}, _("their inbox there"))
        order = [how for how, _label in HOWS]
        return sorted(found, key=lambda w: order.index(w["how"]))

    def _may_write(self):
        """Somebody who isn't here yet, who hasn't said no."""
        self.ensure_one()
        partner = self.sudo()
        return bool(partner.is_kol and partner.active and partner.kol_stage == "prospect" and partner.kol_application != "new" and not partner.kol_sample and not partner.kol_reach_no and not partner.kol_closed_on
                    and not partner.with_context(active_test=False).user_ids)

    def _reach_url(self, no=False):
        """Their own link to join, or to never hear from us again."""
        self.ensure_one()
        me = self.sudo()
        me.kol_reach_token = me.kol_reach_token or secrets.token_urlsafe(18)
        base = (self.env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/")
        return f"{base}/join/{'no/' if no else ''}{me.kol_reach_token}"

    def _reach_wish(self):
        """The newest campaign a brand asked for them on, while it can still book them."""
        self.ensure_one()
        return self.sudo().kol_wish_ids.filtered(lambda w: w.state == "asking" and w.campaign_id.state in PLANNING).sorted("id")[-1:].campaign_id

    def _reach_lang(self):
        """The language they post in, as far as we know."""
        self.ensure_one()
        known = [name.lower() for name in self.sudo().kol_language_ids.mapped("name")]
        if known and "english" not in known:
            return "zh_CN" if "chinese" in known else "ms_MY" if "malay" in known else "en_US"
        return "zh_CN" if not known and set(self.sudo().kol_account_ids.mapped("platform")) == {"xhs"} else "en_US"

    def _reach_words(self, lang=None, me=None, link=True):
        """The message to paste: short, says who writes, why them, and how to say no."""
        self.ensure_one()
        return self.with_context(lang=lang or self._reach_lang())._reach_said(me or self.env.user, self._reach_url() if link else "")

    def _reach_said(self, me, link):
        self.ensure_one()
        campaign = self._reach_wish()
        parts = [_("Hi %(name)s, this is %(me)s from InstaKOL in Kuala Lumpur.", name=(self.name or "").split("|")[0].strip()[:40], me=words.first_name(me.name)) + " "
                 + (_("%s asked for you.", campaign._brand_for(self)) if campaign else _("Brands book creators like you through us.")),
                 _("You set your price, see every job before you say yes, and get paid on fixed days."), _("Join here, it takes three minutes: %s", link) if link else "",
                 _("Not for you? Tell me and I won't write again.")]
        return "\n\n".join(part for part in parts if part)

    @api.model
    def _reach_person(self, token):
        """Whose personal link this is, while they can still use it."""
        found = self.sudo().search([("kol_reach_token", "=", token)], limit=1) if len(token or "") >= 20 else self.browse()
        return found if found and found._may_write() else self.browse()

    # ------------------------------------------------------------ writing

    def _reach(self, how, to="", by_hand=True, lang=None):
        """Write down that we wrote to them, and send it when it's an email."""
        self.ensure_one()
        partner, Approach = self.sudo(), self.env["kol.approach"].sudo()
        if not partner._may_write():
            raise UserError(_("They're here already, or asked us not to write."))
        wish, before = partner._reach_wish(), partner.kol_approach_ids
        way = next((w for w in partner._ways() if w["how"] == how and (not to or w["value"] == to)), None)
        if not way:
            raise UserError(_("There's no such way to reach them."))
        if how == "email":
            if not self.env["res.users"]._kol_mail_on():
                raise UserError(_("Email isn't connected yet, so nothing would go out. Write to them on their profile."))
            if before.filtered(lambda a: a.how == "email" and (not wish or a.campaign_id == wish)):
                raise UserError(_("They have an email from us. They get one reminder after %s days, and then no more.", REMIND))
            if Approach._left_today() <= 0:
                raise UserError(_("That's enough emails to strangers for one day. Go on tomorrow, or write by hand."))
        same = before.filtered(lambda a: a.how == how and a.state == "sent" and a.campaign_id == wish)[:1]
        if same:  # by hand, once more
            same.again_at = fields.Datetime.now()
            return same
        approach = Approach.create({"partner_id": partner.id, "how": how, "to": way["value"], "user_id": self.env.uid, "campaign_id": wish.id, "lang": lang or partner._reach_lang()})
        if how == "email":
            partner._reach_mail(approach)
        notes.post(partner, _("%(who)s wrote to them: %(how)s.", who=self.env.user.name, how=dict(HOWS)[how]))
        return approach

    def _reach_mail(self, approach, again=False):
        self.ensure_one()
        template = self.env.ref("ittify_kol.mail_template_kol_reach", raise_if_not_found=False)
        if not template:
            return
        where = self.with_context(lang=approach.lang)._reach_found(approach.to)
        no = self._reach_url(no=True)
        wish = approach.campaign_id.with_context(lang=approach.lang)
        template.sudo().with_context(lang=approach.lang, reach_lang=approach.lang, again=again, me=approach.user_id.name, link=self._reach_url(), no=no, where=where, brand=wish._brand_for(self) if wish else "").send_mail(
            self.id, force_send=False, email_values={"email_to": approach.to, "recipient_ids": [], "headers": json.dumps({"List-Unsubscribe": f"<{no}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})})

    def _reach_found(self, address):
        """Where an address comes from, for the email that goes to it."""
        self.ensure_one()
        platform = next((w.get("platform") for w in self._ways() if w["how"] == "email" and w["value"] == address), "")
        return _("on your %s", dict(PLATFORMS).get(platform)) if platform else _("while looking for creators in Malaysia")

    def _reach_stop(self):
        """They don't want to hear from us. What we have goes, unless a company they work with put them on its own list: that is between the two of them."""
        self.ensure_one()
        partner = self.sudo().with_context(active_test=False)
        partner.kol_approach_ids.write({"state": "no", "to": False})
        partner.kol_wish_ids.filtered(lambda w: w.state == "asking").write({"state": "no"})
        partner.kol_reach_no = True
        partner.kol_account_ids.write({"contacts": False, "bio": False})
        if not partner.kol_brand_link_ids and partner._kol_claimable():
            partner._leave()

    # ------------------------------------------------------------ when they come

    def _reached(self):
        """They joined: what we wrote worked, and the brand that asked for them can have them once staff say yes."""
        for partner in self.sudo():
            partner.kol_approach_ids.filtered(lambda a: a.state in ("sent", "quiet")).write({"state": "joined"})
            partner.with_context(active_test=False).kol_account_ids.write({"contacts": False, "bio": False})

    def _kol_absorb(self, other):
        super()._kol_absorb(other)
        old = other.sudo().with_context(active_test=False)
        old.kol_approach_ids.write({"partner_id": self.id})
        for wish in old.kol_wish_ids:
            if self.sudo().kol_wish_ids.filtered(lambda w: w.campaign_id == wish.campaign_id):
                wish.unlink()
            else:
                wish.partner_id = self.id
        self._reached()

    def action_kol_to_roster(self):
        result = super().action_kol_to_roster()
        self.sudo().kol_wish_ids._tell()
        return result

    def _creator_leaves(self):
        self.sudo().kol_approach_ids.write({"to": False})
        self.sudo().kol_wish_ids.filtered(lambda w: w.state == "asking").write({"state": "no"})
        self.sudo().kol_wish_ids.write({"url": False, "handle": "-"})
        self.sudo().write({"kol_reach_token": False})
        return super()._creator_leaves()


class KolWish(models.Model):
    """Somebody a brand asked for by name. It never learns whether they were here already: only whether they want to."""

    _name = "kol.wish"
    _description = "A creator a brand asked for"
    _order = "id desc"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", "Creator", ondelete="set null", index=True)
    platform = fields.Selection(PLATFORMS, required=True)
    handle = fields.Char(required=True)
    url = fields.Char()
    told_at = fields.Datetime("They were asked")
    state = fields.Selection([("asking", "Asked"), ("yes", "Wants to do it"), ("no", "Said no"), ("late", "Too late")], default="asking", required=True, index=True)

    def _tell(self):
        """Ask the creator. Only those on the roster get this email; the others hear from the team first."""
        template = self.env.ref("ittify_kol.mail_template_kol_wished", raise_if_not_found=False)
        for wish in self.sudo().filtered(lambda w: w.state == "asking" and not w.told_at and w.campaign_id.state in PLANNING):
            partner = wish.partner_id
            if partner.kol_stage != "roster" or not partner.active or not partner.email or partner.kol_sample:
                continue
            campaign = wish.campaign_id.with_context(lang=partner.lang or "en_US")
            wish.told_at = fields.Datetime.now()
            if template:
                template.sudo().with_context(title=campaign._title_for(partner), brand=campaign._brand_for(partner), deal=campaign.id).send_mail(partner.id, force_send=False)

    @api.model
    def _close(self):
        """What a campaign that is paid, cancelled or over still waited for."""
        waiting = self.sudo().search([("state", "=", "asking")])
        for wish in waiting.filtered(lambda w: w.campaign_id.state not in PLANNING):
            states = set(wish.campaign_id.booking_ids.filtered(lambda b, w=wish: b.partner_id == w.partner_id).mapped("state"))
            if "offered" not in states:
                wish.state = "yes" if states & {"approved", "posted", "insights_due", "insights_ok", "billed", "paid"} else "late"


class KolCampaignWishes(models.Model):
    _inherit = "kol.campaign"

    wish_ids = fields.One2many("kol.wish", "campaign_id")

    def _wishes(self, partner):
        """Whether the brand asked for this creator by name and still waits for them."""
        self.ensure_one()
        return bool(self.sudo().wish_ids.filtered(lambda w: w.partner_id == partner and w.state in ("asking", "yes")))

    def _hears(self, partner):
        return super()._hears(partner) or self._wishes(partner)

    def _known_already(self, partner):
        """It named them itself. Until they said they want to, it isn't told that this is who is on its plan."""
        return super()._known_already(partner) or bool(self.sudo().wish_ids.filtered(lambda w: w.partner_id == partner and w.state == "yes"))

    def _wish(self, text):
        """Ask for somebody by their profile link."""
        self.ensure_one()
        self._require_state(*PLANNING)
        found = links.profiles([(text or "").strip()[:300]])
        found = found[0][1] if found else None
        if not found:
            raise UserError(_("That isn't a link to a profile. Open it in the app, tap Share profile, then Copy link."))
        platform, handle, external, url = found
        if len(self.wish_ids) >= 5:
            raise UserError(_("Five for one campaign is the most."))
        if self.wish_ids.filtered(lambda w: w.platform == platform and w.handle.lower() == handle.lower()):
            raise UserError(_("You asked for them already."))
        Account = self.env["kol.account"].sudo().with_context(active_test=False)
        account = Account.search([("platform", "=", platform), "|", ("handle", "=ilike", handle), ("handle", "=ilike", f"@{handle}")], limit=1)
        partner, gone = account.partner_id, self.env["kol.forgotten"]._asked(platform, handle)
        if not partner and not gone:
            partner = self.env["kol.talent.search"].sudo()._add({"platform": platform, "handle": handle, "external_id": external, "name": handle, "url": url}, _("Asked for by %s", self.client_id.commercial_partner_id.name))
        wish = self.env["kol.wish"].sudo().create({"campaign_id": self.id, "partner_id": partner.id, "platform": platform, "handle": handle, "url": url, "state": "no" if gone or partner.kol_reach_no else "asking"})
        wish._tell()
        return wish

    # ------------------------------------------------------------ the creator's side of it

    @api.model
    def _deals_for(self, partner):
        """What a brand asked them for by name comes first, whether it is open to others or not."""
        found = super()._deals_for(partner)
        if partner.kol_stage == "prospect" or not partner.kol_account_ids:
            return found
        asked = self.env["kol.wish"].sudo().search([("partner_id", "=", partner.id), ("state", "in", ("asking", "yes"))]).campaign_id
        asked = asked.filtered_domain([leaf for leaf in self._deals_domain() if leaf[0] != "open_deal"])
        # on a plan nobody told them about yet doesn't count: they can still say what they want for it
        asked -= self.env["kol.booking"].sudo().search([("partner_id", "=", partner.id), ("campaign_id", "in", asked.ids), ("state", "!=", "shortlisted")]).campaign_id
        asked -= self.env["kol.pitch"].sudo().search([("partner_id", "=", partner.id), ("campaign_id", "in", asked.ids), ("state", "!=", "changed")]).campaign_id
        return [(campaign, True) for campaign in asked] + [(campaign, good) for campaign, good in found if campaign not in asked]

    def _parts_for(self, partner):
        """Asked for by name: then their size doesn't matter."""
        found = super()._parts_for(partner)
        if found or not self._wishes(partner):
            return found
        mine, wanted = set(partner.kol_account_ids.mapped("platform")), set(self.platform_ids.mapped("code"))
        anywhere = bool(mine & wanted) if wanted else bool(mine)
        return self.group_ids.filtered(lambda g: not g.is_own and g._open_stages() and all(makes.MAKES[s.make][2] in mine if s.make not in makes.ANYWHERE else anywhere for s in g._open_stages()))

    def _pitch(self, partner, price, note="", group_id=0):
        pitch = super()._pitch(partner, price, note, group_id)
        wish = self.sudo().wish_ids.filtered(lambda w: w.partner_id == partner and w.state == "asking")
        if wish:
            wish.write({"state": "yes"})
            planned = self.sudo().booking_ids.filtered(lambda b: b.partner_id == partner and b.state == "shortlisted")
            if planned:  # they were on the plan without a name: now they stand there with it, at the price they asked for
                planned.unlink()
                self.sudo()._pick(pitch)
            self.client_id._brand_tell(_("@%s wants to do it", wish[:1].handle.lstrip("@")), _("You asked for them on %s. Their price is there now.", self.name), f"/brand/c/{self.id}#asked")
        return pitch

    def _wish_no(self, partner):
        """The creator doesn't want this one."""
        self.sudo().wish_ids.filtered(lambda w: w.partner_id == partner and w.state in ("asking", "yes")).write({"state": "no"})
        self.sudo().pitch_ids.filtered(lambda p: p.partner_id == partner and p.state == "new").write({"state": "withdrawn"})


class KolPitchWish(models.Model):
    _inherit = "kol.pitch"

    def _wished(self):
        """"@name" when the brand asked for this creator itself, else nothing."""
        self.ensure_one()
        wish = self.campaign_id.sudo().wish_ids.filtered(lambda w: w.partner_id == self.partner_id and w.state == "yes")[:1]
        return f"@{wish.handle.lstrip('@')}" if wish else ""


class KolTalentReach(models.Model):
    _inherit = "kol.talent.search"

    def _add(self, row, source):
        """What the search showed already says how to reach them."""
        partner = super()._add(row, source)
        if partner and row.get("bio"):
            partner.kol_account_ids._keep_about({"bio": row["bio"]})
        return partner
