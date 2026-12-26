"""Leaving. People can close their account, and anyone we follow can ask us to stop: Malaysia's data protection law gives them that right.

Nothing leaves while a job or a payment is open: then it closes by itself once that is settled. What tax law wants kept stays for seven years: names and IC
numbers of people we paid, payments, receipts and agreements. Everything else about them goes for good, and a company can't put them back on its list.
"""
import hashlib
import secrets

from dateutil.relativedelta import relativedelta

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError

from ..services import notes
from .reference import TIMEZONE
from .cases import TO_TEAM
from .selfserve import ACCEPTED

GONE_NAME = "Closed account"
HOMES = {"instagram": "https://www.instagram.com/", "tiktok": "https://www.tiktok.com/", "youtube": "https://www.youtube.com/", "facebook": "https://www.facebook.com/", "xhs": "https://www.xiaohongshu.com/"}
KEEP_YEARS = 7


class KolForgotten(models.Model):
    """Profiles of people who asked us to stop. Only a fingerprint, so this list says nothing about them either."""

    _name = "kol.forgotten"
    _description = "Asked us not to follow them"

    digest = fields.Char(required=True, index=True)

    def _mark(self, platform, handle):
        salt = self.env["ir.config_parameter"].sudo().get_param("database.uuid") or ""
        return hashlib.sha256(f"{salt}|{platform}|{(handle or '').lstrip('@').strip().lower()}".encode()).hexdigest()

    @api.model
    def _asked(self, platform, handle):
        return bool(self.sudo().search_count([("digest", "=", self._mark(platform, handle))], limit=1))

    @api.model
    def _remember(self, accounts):
        marks = {self._mark(a.platform, a.handle) for a in accounts}
        known = set(self.sudo().search([("digest", "in", list(marks))]).mapped("digest"))
        self.sudo().create([{"digest": mark} for mark in marks - known])

    @api.model
    def _back(self, platform, handle):
        """They joined by themselves, so they changed their mind."""
        self.sudo().search([("digest", "=", self._mark(platform, handle))]).unlink()


class ResPartnerLeaving(models.Model):
    _inherit = "res.partner"

    kol_closing = fields.Datetime("Asked to close the account", readonly=True, copy=False, index=True)
    kol_closed_on = fields.Date("Closed on", readonly=True, copy=False, index=True)

    # ------------------------------------------------------------ may they go?

    def _open_ends(self):
        """What has to be settled first, in words. Nothing: they can go now."""
        self.ensure_one()
        partner = self.sudo().with_context(active_test=False)
        if partner.is_kol:
            jobs = self.env["kol.booking"].sudo().search([("partner_id", "=", partner.id), ("state", "in", ACCEPTED), ("state", "!=", "paid"), ("is_own", "=", False), ("campaign_id.is_practice", "=", False)])
            campaigns = len(jobs.campaign_id)
            return [_("1 job that isn't finished and paid yet") if campaigns == 1 else _("%s jobs that aren't finished and paid yet", campaigns)] if jobs else []
        company, found = partner.commercial_partner_id, []
        if self._colleagues():
            return []  # the company goes on without them
        mine = self.env["kol.campaign"].sudo().search([("client_id.commercial_partner_id", "=", company.id), ("is_practice", "=", False)])
        running = mine.filtered(lambda c: not c.is_own and c.state in ("approved", "running", "insights") or c.is_own and c.state == "running")
        if running:
            found.append(_("1 campaign that's still running") if len(running) == 1 else _("%s campaigns that are still running", len(running)))
        if mine.refund_ids.filtered(lambda r: r.state != "sent" and not r.again):
            found.append(_("a refund that's on its way to you"))
        return found

    def _colleagues(self):
        """Others with a login at the same company."""
        self.ensure_one()
        company = self.sudo().commercial_partner_id
        return self.env["res.users"].sudo().search([("partner_id.commercial_partner_id", "=", company.id), ("partner_id", "!=", self.id), ("share", "=", True)]) if company.is_brand and company != self else self.env["res.users"]

    # ------------------------------------------------------------ going

    def _ask_to_leave(self):
        """Now, or as soon as what is open is settled. True when it's done."""
        self.ensure_one()
        partner = self.sudo()
        if partner._open_ends():
            partner.kol_closing = fields.Datetime.now()
            notes.post(partner, _("Asked to close the account. It closes by itself once everything is settled."))
            return False
        partner._leave()
        return True

    @api.model
    def _cron_leaving(self):
        """Every night: whoever asked and has nothing open any more, and records older than the law asks for."""
        for partner in self.sudo().search([("kol_closing", "!=", False), ("kol_closed_on", "=", False)]):
            if not partner._open_ends():
                self.env["kol.campaign"]._each(partner, lambda p: p._leave())
        old = fields.Date.context_today(self) - relativedelta(years=KEEP_YEARS)
        self.env["kol.agreement"].sudo().search([("signed_at", "<", old)]).unlink()
        gone = self.sudo().with_context(active_test=False).search([("kol_closed_on", "<", old), ("name", "!=", GONE_NAME)])
        gone.kol_identity_ids.unlink()
        gone.write({"name": GONE_NAME, "kol_legal_name": False, "kol_ic_locked": False, "kol_ic_mark": False, "vat": False, "street": False, "kol_tin": False, "kol_sst": False})

    def _leave(self):
        """Take out everything about them. There is no way back."""
        self.ensure_one()
        partner = self.with_user(SUPERUSER_ID).with_context(active_test=False)  # nobody can switch off the login they're using
        if partner.user_ids.filtered(lambda u: not u.share):
            raise UserError(_("This is someone on the team."))
        waits = partner._open_ends()
        if waits:
            raise UserError(_("Not yet: %s.", ", ".join(waits)))
        if partner.is_kol:
            partner._creator_leaves()
        elif partner.commercial_partner_id.is_brand:
            others, company = partner._colleagues(), partner.commercial_partner_id
            if others:
                self.env["kol.campaign"].sudo().with_context(active_test=False).search([("client_id", "=", partner.id)]).write({"client_id": others[:1].partner_id.id})
                partner._person_goes()
            else:
                company._company_leaves()
        return True

    # ------------------------------------------------------------ a copy to take along

    def _my_copy(self, user):
        """Everything we keep about this person: [(sheet, [headings], [[cells]])]."""
        self.ensure_one()
        partner, company = self.sudo().with_context(active_test=False), self.sudo().commercial_partner_id
        when = lambda at: fields.Datetime.to_string(fields.Datetime.context_timestamp(self.with_context(tz=TIMEZONE), at))[:16] if at else ""  # noqa: E731
        platforms = dict(self.env["kol.account"]._fields["platform"].selection)
        me = [["Name", partner.name], ["Email", partner.email], ["Phone", partner.phone]]
        if partner.is_kol:
            Booking = self.env["kol.booking"].sudo()
            jobs = Booking.search([("partner_id", "=", partner.id), ("campaign_id.is_practice", "=", False), ("state", "not in", ("shortlisted", "proposed", "cancelled"))], order="id")
            bank = partner.bank_ids.filtered("active")[:1]
            me += [["City", partner.kol_location], ["Languages", ", ".join(partner.kol_language_ids.mapped("name"))], ["Niches", ", ".join(partner.kol_niche_ids.mapped("name"))], ["Doesn't promote", ", ".join(partner.kol_never_ids.mapped("name"))],
                   ["Under contract for", ", ".join(partner.kol_tied_ids.mapped("name")) + (f", until {partner.kol_tied_until}" if partner.kol_tied_until else "")], ["Delivery address", partner.kol_ship_to],
                   ["Name as in IC", partner.kol_legal_name], ["IC number", partner.kol_ic_number], *self._identity_copy(), ["Bank", bank.bank_id.name], ["Account number", bank.acc_number], ["Account holder", bank.acc_holder_name],
                   ["Joined", when(partner.create_date)], ["Privacy consent for payment details", when(partner.kol_privacy_consent_at)], ["Email about deals", "on" if partner.kol_deal_mail else "off"], ["WhatsApp about jobs", "on" if partner.kol_whatsapp else "off"],
                   ["Link to your page that we send to brands", "yes" if partner.kol_page_token else "no"], ["Link to your page that you hand out", "yes" if partner.kol_card_token else "no"], ["Pictures of your profile and posts, copied small from the platforms", len(partner.kol_account_ids.cover_ids.filtered("wide")) or "none"]]
            states = {"offered": "Offer", "declined": "Ended", "approved": "Booked", "posted": "Posted", "insights_due": "Insights due", "insights_ok": "Results in", "billed": "To be paid", "paid": "Paid"}
            sheets = [
                ("Accounts", ["Platform", "Name", "Link", "Followers", "Usual views", "Reels or Shorts", "Views of them all", "The first one", "Your prices"], [
                    [platforms.get(a.platform), a._shown(), a.profile_url, a.followers, a.median_views, a.reels or "", a.reels_views or "", str(a.reels_since or ""), ", ".join(f"{r.content_format}: {r.price:,.0f}" for r in partner.kol_rate_ids if r.platform == a.platform)] for a in partner.kol_account_ids]),
                ("Your public posts", ["Platform", "Link", "Posted", "What it says", "Views", "Likes", "Comments"], [
                    [platforms.get(a.platform), row["url"], str(row["on"] or ""), row["caption"], row["views"], row["likes"], row["comments"]] for a in partner.kol_account_ids for row in a._all_kept()]),
                ("Jobs", ["Campaign", "For", "What", "From", "To", "Status", "Fee", "Paid on", "Your code", "Sold with it"], [
                    [b._title(), b._brand(), b.deliverables, str(b._from() or ""), str(b._by() or ""), states.get(b.state, b.state), b.agreed_fee or b.proposed_rate, str(b.paid_on or ""), b.sales_code or "", b.sold or ""] for b in jobs]),
                ("Your scripts", ["Campaign", "Script"], [[s.campaign_id.name, s.text] for s in self.env["kol.script"].sudo().search([("partner_id", "=", partner.id), ("state", "=", "ready")])]),
                ("Posts", ["Campaign", "Link", "Posted on", "Views", "Likes", "Comments", "Reach"], [[p.campaign_id.name, p.url, str(p.posted_on or ""), p.views, p.likes, p.comments, p.reach] for p in jobs.post_ids]),
            ]
            thread = self.env["kol.message"].sudo().search([("partner_id", "=", partner.id), ("only", "in", (False, "creator"))])
            asked = [[when(q.create_date), q.campaign_id._title_for(partner), q.text, q._answer_for(partner)] for q in self.env["kol.question"].sudo().search([("partner_id", "=", partner.id)])]
            cases = self.env["kol.case"].sudo().search([("partner_id", "=", partner.id)])
            signed = self.env["kol.agreement"].sudo().search([("partner_id", "=", partner.id)])
        else:
            campaigns = self.env["kol.campaign"].sudo().search([("client_id.commercial_partner_id", "=", company.id), ("is_practice", "=", False)], order="id")
            me += [["Company", company.name], ["Registration number", company.vat], ["TIN", company.kol_tin], ["SST number", company.kol_sst], ["Address", company.street], ["Company phone", company.phone], ["Joined", when(partner.create_date)]]
            sheets = [
                ("Campaigns", ["Number", "Name", "Brief", "From", "To", "Budget", "Paid", "Refunded"], [[c.code, c.name, c.brief, str(c.start_date or ""), str(c.end_date or ""), c.budget, c.amount_paid, c.amount_refunded] for c in campaigns]),
                ("Your answers", ["Campaign", "When", "Who", "Yes to", "Words"], [[c.name, when(c.client_answered_on), c.client_answered_by, ", ".join(c.booking_ids.filtered(lambda b: b.client_said == "yes").partner_id.mapped("name")), c.client_note]
                                                                                  for c in campaigns.filtered("client_answered_on")]),
                ("Your scripts", ["Campaign", "Stage", "Script"], [[s.campaign_id.name, s.stage_id.name, s.text] for s in campaigns.script_ids.filtered(lambda s: not s.partner_id and s.state == "ready")]),
                ("Your brands", ["Name", "Website", "In every post", "To avoid", "Competitors"], [[h.name, h.website, h.must_do, h.must_not, h.avoid_brands] for h in self.env["kol.house"]._of(company)]),
                ("Your creators", ["Name", "Email", "Phone", "Fee", "Tags", "Notes"], [[link.name, link.email, link.phone, link.fee, link.tags, link.note] for link in self.env["kol.brand.creator"].sudo().search([("brand_id", "=", company.id)])]),
                ("Your lists", ["Name", "Creators"], [[r.name, ", ".join(r._here().mapped("name"))] for r in self.env["kol.roster"]._of(company)]),
            ]
            thread = self.env["kol.message"].sudo().search([("campaign_id", "in", campaigns.ids), ("only", "in", (False, "brand"))])
            asked = [[when(q.create_date), q.campaign_id.name, q.text, q.answer] for q in campaigns.question_ids.filtered(lambda q: q.by == "brand")]
            cases = campaigns.case_ids.filtered(lambda c: c.side == "brand" or c.about not in TO_TEAM)
            signed = self.env["kol.agreement"].sudo().search([("partner_id.commercial_partner_id", "=", company.id)])
        log = self.env["kol.security.event"].sudo()
        kinds = dict(log._fields["kind"].selection)
        return [("You", ["What", "Kept as"], [[k, v or "-"] for k, v in me]), *sheets,
                ("Messages", ["When", "Campaign", "Who", "Message"], [[when(m.create_date), m.campaign_id.name, m._whose(), m.text] for m in thread]),
                ("Questions", ["When", "Campaign", "Question", "Answer"], asked),
                ("Problems", ["Number", "When", "Campaign", "Reported by", "What happened", "The other side", "What we decided"], [
                    [c.name, when(c.create_date), c._campaign_for("creator" if partner.is_kol else "brand"), dict(c._fields["side"].selection)[c.side], c.words, c.answer, f"{c._verdict_says()} {c.said or ''}".strip() if c.verdict else ""] for c in cases]),
                ("Agreements", ["Number", "When", "For", "Agreed by"], [[a.name, when(a.signed_at), a.title, a.who] for a in signed]),
                ("Sign-ins", ["When", "What", "Address"], [[when(e.at), kinds.get(e.kind), e.ip] for e in log.search([("who", "=", user.login)], limit=1000)])]

    def _person_goes(self, keep=()):
        """The login, and what a contact card holds."""
        for partner in self:
            for user in partner.user_ids:
                user._kol_goodbye()
                self.env["kol.mcp.grant"].sudo().search([("user_id", "=", user.id)]).unlink()
                self.env["kol.security.event"].sudo().search([("who", "=", user.login)]).write({"who": GONE_NAME, "ip": False})
                user.with_context(kol_trusted_password=True, kol_quiet=True).write({"active": False, "login": f"closed-{user.id}", "password": secrets.token_urlsafe(24), "totp_secret": False, "kol_backup_codes": False, "kol_session_salt": secrets.token_hex(8), "signature": False})
            partner.message_follower_ids.unlink()
            self.env["mail.message"].sudo().search([("model", "=", "res.partner"), ("res_id", "=", partner.id)]).unlink()
            self.env["ir.attachment"].sudo().search([("res_model", "=", "res.partner"), ("res_id", "=", partner.id), ("res_field", "=", False)]).unlink()
            gone = {"email": False, "phone": False, "mobile": False, "comment": False, "image_1920": False, "function": False, "website": False, "street": False, "street2": False, "city": False, "zip": False,
                    "vat": False, "kol_tin": False, "kol_sst": False, "kol_brand_note": False, "kol_ship_to": False, "kol_invite_url": False, "signup_type": False, "kol_never_ids": [(5,)], "kol_tied_ids": [(5,)], "kol_tied_until": False}
            partner.write({**{k: v for k, v in gone.items() if k in partner._fields and k not in keep}, **({} if "name" in keep else {"name": GONE_NAME}), "kol_closing": False, "kol_closed_on": fields.Date.context_today(self)})
            partner.with_context(active_test=True).active = False  # Odoo looks for logins that still work, and with that context it would find the closed one

    def _creator_leaves(self):
        self.ensure_one()
        Booking = self.env["kol.booking"].sudo().with_context(active_test=False)
        bookings = Booking.search([("partner_id", "=", self.id)])
        for pack in bookings.filtered(lambda b: b.state == "offered")._packs():
            pack[:1].action_kol_decline(_("Account closed"))
        for pack in bookings.filtered(lambda b: b.is_own and b.state == "approved" and not b.post_ids)._packs():
            pack[:1]._withdraw(_("Account closed"))
        paid = bookings.filtered(lambda b: b.state == "paid" and not b.is_own)

        # what they sent: screenshots, drafts, messages, addresses, reasons
        bookings.submission_ids.attachment_ids.sudo().unlink()
        bookings.submission_ids.write({"ai_raw": False, "audience_json": False, "check_notes": False})
        bookings.draft_ids.file_ids.sudo().unlink()
        bookings.draft_ids.write({"link": False, "words": False})
        self.env["kol.message"].sudo().search([("partner_id", "=", self.id)]).unlink()
        self.env["kol.pitch"].sudo().search([("partner_id", "=", self.id)]).unlink()
        self.env["kol.question"].sudo().search([("partner_id", "=", self.id)]).unlink()
        self.env["kol.case"].sudo().search([("partner_id", "=", self.id)])._forget_words()
        self.env["kol.script"].sudo().search([("partner_id", "=", self.id)]).unlink()
        bookings.write({"ship_to": False, "ship_with": False, "ship_ref": False, "sales_code": False, "match_reason": False, "match_concerns": False, "decline_reason": False})
        for model, records in (("kol.booking", bookings), ("kol.submission", bookings.submission_ids), ("kol.account", self.kol_account_ids)):
            self.env["mail.message"].sudo().search([("model", "=", model), ("res_id", "in", records.ids)]).unlink()
        bookings.activity_ids.unlink()

        # companies that had them on a list, and their profiles
        for roster in self.env["kol.roster"].sudo().search([("partner_ids", "in", self.id)]):
            roster.partner_ids = [(3, self.id)]
        links = self.env["kol.brand.creator"].sudo().search([("partner_id", "=", self.id)])
        for link in links:
            link.brand_id._brand_tell(_("%s is off your list", link.name), _("They asked us to stop following them, so we deleted what we had."), "/brand/creators")
        links.unlink()
        accounts = self.kol_account_ids
        self.env["kol.forgotten"]._remember(accounts)
        self.env["kol.content"].sudo().search([("account_id", "in", accounts.ids)]).unlink()
        accounts.sudo().cover_ids.unlink()
        self.env["kol.metric.snapshot"].sudo().search([("account_id", "in", accounts.ids), ("post_id", "=", False)]).unlink()
        used = bookings.account_id
        (accounts - used).unlink()
        for account in accounts & used:
            account.write({"handle": f"closed-{account.id}", "profile_url": False, "external_id": False, "recent_captions": False, "followers": 0, "median_views": 0, "engagement_rate": 0, "link_access": False,
                           "reels": 0, "reels_more": False, "reels_since": False, "reels_views": 0, "reels_best": False, "reels_upto": False, "reels_last": False, "kept_since": False, "reels_on": False, "reels_error": False, "covers_on": False,
                           "link_refresh": False, "link_until": False, "link_id": False, "link_error": False, "verify_code": False, "verify_asked": False, "active": False})
        for post in bookings.post_ids:  # its numbers belong to the brand's report, the way to the person doesn't
            post.write({"url": HOMES.get(post.platform, "https://instagram.com/"), "external_id": False, "last_error": False, "ad_code": False})
        self.kol_rate_ids.unlink()
        for bank in self.bank_ids:
            bank.write({"acc_number": f"closed {bank.id}", "acc_holder_name": False, "active": False})
        self.write({"kol_niche_ids": [(5,)], "kol_language_ids": [(5,)], "kol_bio": False, "kol_location": False, "kol_notes": False, "kol_source": False, "kol_stage": "prospect", "kol_application": False, "kol_reliability": False,
                    "kol_details_received_at": False, "kol_deal_mail": False, "kol_whatsapp": False, "kol_page_token": False, "kol_card_token": False, **({} if paid else {"kol_legal_name": False, "kol_ic_locked": False, "kol_ic_mark": False})})
        self.env["kol.identity"]._forget(self, keep_card=paid)
        self._person_goes()

    def _company_leaves(self):
        """The last person of a company goes, so the company does too."""
        self.ensure_one()
        campaigns = self.env["kol.campaign"].sudo().with_context(active_test=False).search([("client_id.commercial_partner_id", "=", self.id)])
        for campaign in campaigns.filtered(lambda c: c.state in ("draft", "proposed", "approved") and not c.amount_paid):
            campaign._close_payment_page()
            if campaign.state == "approved":
                campaign._cancel(_("The company closed its account"))
            else:
                campaign.unlink()
        campaigns = campaigns.exists()
        self.env["kol.message"].sudo().search([("campaign_id", "in", campaigns.ids)]).unlink()
        campaigns.question_ids.unlink()
        campaigns.case_ids._forget_words()
        campaigns.script_ids.unlink()
        campaigns.write({"report_token": False, "shortlist_token": False, "client_answered_by": False, "client_note": False})
        bought = bool(campaigns.filtered("amount_paid"))
        links = self.env["kol.brand.creator"].sudo().search([("brand_id", "=", self.id)])
        listed = links.partner_id
        links.unlink()
        self.env["kol.brand.sheet"].sudo().search([("brand_id", "=", self.id)]).unlink()
        self.env["kol.house"].sudo().with_context(active_test=False).search([("company_id", "=", self.id)]).unlink()
        self.env["kol.roster"].sudo().search([("company_id", "=", self.id)]).unlink()
        for person in listed.filtered(lambda p: p._kol_claimable() and not p.kol_brand_link_ids and not self.env["kol.booking"].sudo().with_context(active_test=False).search_count([("partner_id", "=", p.id)])):
            person.kol_account_ids.unlink()  # only this company followed them
            person.unlink()
        (self.with_context(active_test=False).child_ids)._person_goes()
        self._person_goes(keep=("name", "vat", "street", "street2", "city", "zip", "kol_tin", "kol_sst") if bought else ())


class ResUsersLeaving(models.Model):
    _inherit = "res.users"

    def _kol_goodbye(self):
        """The last email, to the address that is about to be deleted."""
        template = self.env.ref("ittify_kol.mail_template_closed", raise_if_not_found=False)
        for user in self.sudo().filtered(lambda u: u.login_date and u.partner_id.email):
            if template and user._kol_mail_on():
                template.send_mail(user.id, force_send=False, email_values={"email_to": user.partner_id.email, "recipient_ids": []})


class KolBrandCreatorLeaving(models.Model):
    _inherit = "kol.brand.creator"

    @api.model
    def _put(self, brand, person, source=""):
        """Someone who asked not to be followed isn't, whoever's list they are on. Joining by themselves is the only way back."""
        Forgotten = self.env["kol.forgotten"]
        accounts = [a for a in person["accounts"] if not Forgotten._asked(a[0], a[1])]
        if person["accounts"] and not accounts:
            return self.browse(), False
        return super()._put(brand, {**person, "accounts": accounts}, source)


class KolTalentLeaving(models.Model):
    _inherit = "kol.talent.search"

    def _add(self, row, source):
        if self.env["kol.forgotten"]._asked(row["platform"], row["handle"]):
            return self.env["res.partner"]
        return super()._add(row, source)
