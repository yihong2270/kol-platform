"""What people agreed to, kept in the words they saw.

`kol.agreement` is written when a creator says yes to a job or to other dates, when a brand pays, and when somebody signs up. It holds the text itself, so
nothing that changes later changes it. The creator's copy has the fee. A brand reads what its creators promised without it: those lines are left out when
it's written, not when it's shown.

`kol.terms` keeps every version of the terms and the privacy notice that somebody agreed to.
"""
import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, format_datetime

from ..services import config, dates, makes, notes
from .guard import address
from .life import DELIVERY
from .reference import TIMEZONE

KINDS = [("join", "Signed up"), ("yes", "Said yes to a job"), ("dates", "Said yes to other dates"), ("order", "Paid for a campaign"), ("identity", "Let us check who they are")]
DOCS = [("brand", "Terms for brands"), ("creator", "Terms for creators"), ("privacy", "Privacy notice")]


def mark(*parts):
    """A fingerprint: when one letter of an agreement changes, this does too."""
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


class KolTerms(models.Model):
    _name = "kol.terms"
    _description = "A version of the terms somebody agreed to"
    _order = "id desc"

    kind = fields.Selection(DOCS, required=True, readonly=True, index=True)
    lang = fields.Char(required=True, readonly=True)
    html = fields.Text(required=True, readonly=True)
    digest = fields.Char(required=True, readonly=True, index=True)

    @api.model
    def _text(self, kind, lang="en_US"):
        """The words as they are today: views/terms_templates.xml with the rules from Settings in them."""
        days = dates.month_days(config.get(self.env, "pay_days"))
        return str(self.env["ir.qweb"].sudo().with_context(lang=lang)._render(f"ittify_kol.terms_{kind}", {
            "contact": config.contact(self.env), "who": self.env["res.partner"]._identity_when(), "offer_hours": config.get_int(self.env, "offer_hours", 48), "grace": config.get_int(self.env, "post_grace_days", 3), "look_hours": config.get_int(self.env, "look_hours", 24),
            "pay_days": days, "tax": config.get_float(self.env, "service_tax")})).strip()

    @api.model
    def _now(self, *kinds, lang="en_US"):
        """The versions of today, kept from now on because somebody agrees to them."""
        found, me = self.sudo().browse(), self.sudo()
        for kind in kinds:
            html = me._text(kind, lang)
            digest = mark(kind, lang, html)
            found |= me.search([("digest", "=", digest)], limit=1) or me.create({"kind": kind, "lang": lang, "html": html, "digest": digest})
        return found


class KolAgreement(models.Model):
    _name = "kol.agreement"
    _description = "What somebody agreed to"
    _order = "id desc"

    name = fields.Char("Number", readonly=True, copy=False, default="New", index=True)
    kind = fields.Selection(KINDS, required=True, readonly=True, index=True)
    campaign_id = fields.Many2one("kol.campaign", readonly=True, ondelete="set null", index=True)
    partner_id = fields.Many2one("res.partner", "Who", required=True, readonly=True, ondelete="restrict", index=True)
    booking_ids = fields.Many2many("kol.booking", readonly=True)
    title = fields.Char(readonly=True)
    rows = fields.Json(readonly=True, help="[[what, the words]], as the person who agreed saw it.")
    shown = fields.Json(readonly=True, help="The same in English, without the lines about money. For the brand.")
    english = fields.Json(readonly=True, help="All of it in English, for the team.")
    who = fields.Char("Agreed by", readonly=True)
    lang = fields.Char(readonly=True)
    ip = fields.Char("Address", readonly=True)
    signed_at = fields.Datetime(readonly=True)
    terms_ids = fields.Many2many("kol.terms", readonly=True)
    digest = fields.Char(readonly=True)

    @api.model
    def _sign(self, kind, partner, title, rows, terms=None, shown=None, english=None, user=None, when=None, ip=None, **links):
        """Write one down. `rows` is [[what, the words]]."""
        user, me = user or self.env.user, self.sudo()
        who = f"{user.name} ({user.login})" if user and user.login not in ("__system__", "public") else partner.name or ""
        when, ip = when or fields.Datetime.now(), ip if ip is not None else address()
        terms = terms or self.env["kol.terms"].sudo()
        return me.create({
            "name": self.env["ir.sequence"].sudo().next_by_code("kol.agreement") or "New", "kind": kind, "partner_id": partner.id, "title": title, "rows": rows, "shown": shown, "english": english,
            "who": who, "lang": self.env.lang or "en_US", "ip": ip, "signed_at": when, "terms_ids": [(6, 0, terms.ids)],
            "digest": mark(kind, partner.id, title, rows, who, fields.Datetime.to_string(when), terms.mapped("digest")), **links})

    @api.model
    def _joined(self, user, *kinds):
        """Somebody signed up and ticked the box."""
        terms = self.env["kol.terms"]._now(*kinds, lang=self.env.lang or "en_US")
        names = dict(DOCS)
        return self._sign("join", user.partner_id, "InstaKOL", [[names[t.kind], format_date(self.env, t.create_date, date_format="d MMMM y")] for t in terms], terms, user=user)


class KolBookingAgreements(models.Model):
    _inherit = "kol.booking"

    agreement_ids = fields.Many2many("kol.agreement")
    yes_wanted = fields.Boolean("Hasn't said yes in the portal yet", readonly=True, copy=False, help="Booked by the team. The creator still has to say yes to it.")

    def _long_day(self, day):
        return format_date(self.env, day, date_format="y年M月d日 EEE" if (self.env.lang or "").startswith("zh") else "EEE d MMM y") if day else ""

    def _deal_rows(self):
        """[[what, the words, whether it's only between the creator and who pays]] for these bookings of one creator, in the language of the environment."""
        first, rows = self[:1], []
        campaign, partner = first.campaign_id, first.partner_id
        brand, contact, cur = campaign._house(), config.contact(self.env), campaign.currency_id.symbol or "RM"
        ours = f"{contact['legal']}{' (' + contact['reg'] + ')' if contact['reg'] else ''}, InstaKOL"

        def money(amount):
            return f"{cur} {amount:,.2f}"
        rows.append([_("Between"), _("%(creator)s and %(other)s", creator=partner.name, other=brand if first.is_own else ours), False])
        rows.append([_("Campaign"), _("%(name)s, for %(brand)s (%(code)s)", name=campaign.name, brand=brand, code=campaign.code), False])
        if campaign._through():
            rows.append([_("Run by"), _("%(agency)s, for %(brand)s", agency=campaign._through(), brand=brand), False])
        platforms = dict(self.env["kol.account"]._fields["platform"]._description_selection(self.env))
        for job in self:
            account, said = job.account_id, [job._you_make()]
            if account:
                said[0] = _("%(what)s, on %(platform)s %(name)s", what=said[0], platform=platforms.get(account.platform), name=account._shown("@"))
            start, end, make = job._from(), job._by(), job.stage_id.make
            if make == "clip":
                said += [_("Sent to %(brand)s by %(day)s. The creator doesn't post it.", brand=brand, day=self._long_day(job._draft_due())), _("%s can ask for one change.", brand)]
            elif start and end:
                days = (self._long_day(start), self._long_day(end))
                said.append((_("Live on %s.", days[0]) if make == "live" else _("Posted on %s.", days[0])) if start == end else
                            _("Live between %(first)s and %(last)s.", first=days[0], last=days[1]) if make == "live" else _("Posted between %(first)s and %(last)s.", first=days[0], last=days[1]))
            if job.stage_id.draft and make != "clip":
                said.append(_("%(brand)s sees a draft first, by %(day)s.", brand=brand, day=self._long_day(job._draft_due())))
            if make == "clip":
                pass  # nothing goes up, so there is nothing to measure
            elif job.stage_id:
                said.append(_("A screenshot of each post's insights the day after it went up, sent within %s days.", job.stage_id.send_days) if job.stage_id.after_days == 1 else
                            _("A screenshot of each post's insights %(after)s days after it went up, sent within %(days)s days.", after=job.stage_id.after_days, days=job.stage_id.send_days))
            else:
                said.append(_("A screenshot of each post's insights within 7 days of the campaign ending."))
            if job.stage_id._how_long():
                said.insert(1, f"{job.stage_id._how_long()}.")
            if job.stage_id.words:
                said.append(job.stage_id.words)
            rows.append([job.stage_id.name if job.stage_id and len(self) > 1 else _("The work"), "\n".join(said), False])
        fees = {job: job.agreed_fee if job.fee_locked else job.proposed_rate for job in self}
        fee = money(sum(fees.values()))
        if len(self) > 1:
            fee += "\n" + "\n".join(f"{job.stage_id.name or job._you_make()}: {money(fees[job])}" for job in self)
        rows.append([_("Fee"), fee, True])
        days = " / ".join(str(d) for d in dates.month_days(config.get(self.env, "pay_days")))
        rows.append([_("Payment"), _("%s pays the creator directly.", brand) if first.is_own else
                     _("By bank transfer within %(term)s days of the results being approved, on a fixed pay day (%(days)s of the month).", term=campaign.payment_term_days or "30", days=days) if days else
                     _("By bank transfer within %s days of the results being approved.", campaign.payment_term_days or "30"), True])
        goal = sum(job._promise() for job in self)
        if goal:
            rows.append([_("Views"), _("At least %(views)s, which is %(share)s%% of what these accounts usually get. A post that is short on its results day is counted again a week later, and the higher number counts. With fewer views the price "
                                       "goes down in proportion, never under %(floor)s%% of it.", views=f"{goal:,}", share=f"{campaign.views_share:g}", floor=f"{campaign.views_floor:g}"), False])
        if self.filtered(lambda b: b.stage_id.make not in (*makes.OVER, "clip")):
            rows.append([_("Stays up"), _("Every post stays up for %s days or longer. Stories and LIVEs aren't included.", campaign.stay_days or 30), False])
        if self.filtered(lambda b: b.stage_id.make == "clip"):
            rows.append([_("Whose video it is"), _("%s may post it on its own accounts and website and run it as an ad, for one year from the day it has the video. The creator made it themselves, with nothing in it that belongs to somebody else.", brand), False])
        if campaign.quiet_days:
            rows.append([_("No competitors"), _("The creator doesn't promote another brand of the same kind until %s days after the last post.", campaign.quiet_days), False])
        if self.filtered(lambda b: b._for_ads()):
            rows.append([_("As an ad"), _("%(brand)s may run these posts as ads for %(days)s days, counted from the day the creator gives the code. Stories and LIVEs aren't included.", brand=brand, days=campaign.ad_days), False])
            if sum(self.mapped("ad_fee")):
                rows.append([_("Part of the fee for that"), money(sum(self.mapped("ad_fee"))), True])
        sale = first._sale()
        if sale:
            rows.append([_("Commission"), _("On top of the fee, %(share)s%% of what is sold with the creator's own code, for sales until %(day)s. %(brand)s types what was sold. It's paid on a fixed pay day after %(brand)s has paid it.",
                                            share=f"{sale['percent']:g}", day=self._long_day(sale["until"]), brand=brand), True])
        if campaign.delivery == "ship":
            rows.append([_("The product"), _("%s sends it to the creator.", brand) + (f"\n{campaign.delivery_note}" if campaign.delivery_note else ""), False])
        elif campaign.delivery == "visit":
            rows.append([_("The product"), _("The creator goes to %s.", brand) + (f"\n{campaign.delivery_note}" if campaign.delivery_note else ""), False])
        for label, text in ((_("In every post"), campaign.must_do), (_("To avoid"), campaign.must_not), (_("The brief"), campaign.brief)):
            if text:
                rows.append([label, text, False])
        if first.knows:
            until = first.free_until and format_datetime(self.env, first.free_until, tz=TIMEZONE, dt_format="y年M月d日 HH:mm" if (self.env.lang or "").startswith("zh") else "EEE d MMM y, h:mm a")
            rows.append([_("The brand's name"), _("The creator read who the job is for, and the brief, right after saying yes, and can hand it back until %s without it counting against them.", until) if until
                         else _("The creator read who the job is for, and the brief, right after saying yes."), False])
            rows.append([_("Between us"), _("What the creator learned about this campaign stays between the people in this agreement until the posts are up, also when the job is handed back."), False])
        return rows

    def _write_agreement(self):
        """Keep what this creator just said yes to: their own copy, one without the fee for the brand, and all of it in English for the team."""
        jobs = self.sudo()._by_date()
        campaign, partner = jobs.campaign_id, jobs.partner_id
        lang = self.env.lang if self.env.user.partner_id == partner else partner.lang or "en_US"
        mine, english = jobs.with_context(lang=lang)._deal_rows(), jobs.with_context(lang="en_US")._deal_rows()
        Agreement, own = self.env["kol.agreement"].with_context(lang=lang), jobs[:1].is_own  # a company knows the fee it offered its own creator
        made = Agreement._sign(
            "yes", partner, campaign.name, [row[:2] for row in mine], self.env["kol.terms"]._now("creator", lang=lang), shown=[row[:2] for row in english if own or not row[2]],
            english=[row[:2] for row in english] if lang != "en_US" else None, campaign_id=campaign.id, booking_ids=[(6, 0, jobs.ids)])
        jobs.yes_wanted = False
        return made

    def action_kol_accept(self):
        offers = [pack[:1]._offer() for pack in self.sudo()._packs()]
        result = super().action_kol_accept()
        for offer in offers:
            if not offer.campaign_id.is_practice:
                offer.with_env(self.env)._write_agreement()
                offer[:1]._write_to("mail_template_kol_booked")
        return result

    def _answer_move(self, yes):
        job = self.sudo()
        rows = [[_("What"), job._job_name()], [_("Dates until now"), f"{self._long_day(job._from())} - {self._long_day(job._by())}"],
                [_("New dates"), f"{self._long_day(job.stage_id.move_to)} - {self._long_day(job.stage_id.move_to + (job.stage_id.end_date - job.stage_id.start_date))}"],
                [_("Fee"), _("Stays the same")]] if yes and job.stage_id.move_to else None
        result = super()._answer_move(yes)
        if rows and not job.campaign_id.is_practice:
            self.env["kol.agreement"]._sign("dates", job.partner_id, job.campaign_id.name, rows, shown=rows[:3], campaign_id=job.campaign_id.id, booking_ids=[(6, 0, job.ids)])
        return result

    def _ask_yes(self):
        """The team booked these creators for a client. They read the deal in the portal and say yes themselves, again when a fee changed."""
        jobs = self.sudo().filtered(lambda b: b.state == "approved" and not b.is_own and not b.campaign_id.is_self_serve and not b.campaign_id.is_practice)
        jobs.yes_wanted = True
        for pack in jobs._packs():
            partner = pack.partner_id
            if partner.email and not partner.user_ids.filtered("login_date") and not partner.kol_invite_url:
                try:
                    with self.env.cr.savepoint():
                        partner.with_user(self.env.ref("base.user_root")).action_kol_invite_link()
                except UserError:
                    continue  # their address belongs to another login: the team sees that nobody said yes yet
            pack[:1]._write_to("mail_template_kol_booked", asking=True)

    def action_client_approve(self):
        result = super().action_client_approve()
        self.filtered(lambda b: b.campaign_id.state in ("approved", "running"))._ask_yes()  # one more creator, or a fee that was opened again
        return result

    def _confirm_yes(self):
        """What the button on the job page does."""
        jobs = self.sudo().filtered(lambda b: b.yes_wanted and b.state in ("approved", "posted", "insights_due"))
        if not jobs:
            raise UserError(_("That's settled already."))
        jobs.with_env(self.env)._write_agreement()
        notes.post(jobs[:1], _("%s said yes in the portal.", jobs[:1].partner_id.name))


class KolCampaignAgreements(models.Model):
    _inherit = "kol.campaign"

    agreement_ids = fields.One2many("kol.agreement", "campaign_id")
    ordered = fields.Json(readonly=True, copy=False, help="Who pressed Pay, when, and which terms they ticked. It becomes an agreement once the money is in.")

    def action_client_approved(self):
        result = super().action_client_approved()
        self.booking_ids._ask_yes()
        return result

    def _press_pay(self):
        """The brand ticked the terms and went to the payment page."""
        self.ensure_one()
        user = self.env.user
        self.sudo().ordered = {"user": user.id, "at": fields.Datetime.to_string(fields.Datetime.now()), "ip": address(), "terms": self.env["kol.terms"]._now("brand", "privacy").ids}

    def _write_order(self, paid, note=""):
        """The money is in: keep what was bought, for how much, and who agreed to it."""
        self.ensure_one()
        campaign, pressed = self.sudo().with_context(lang="en_US"), self.sudo().ordered or {}
        jobs = campaign.booking_ids.filtered(lambda b: not b.is_own and b.state not in ("shortlisted", "cancelled", "declined"))
        stages, extra = campaign.stage_ids.filtered(lambda s: not s.removed_on and s._here()), f", {campaign.tax_percent:g}% service tax included" if campaign.tax_percent else ""
        rows = [["Between", f"{campaign.client_id.commercial_partner_id.name} and {config.contact(self.env)['legal']}, InstaKOL"], ["Campaign", f"{campaign.name} ({campaign.code}){f', for {campaign._house()}' if campaign._through() else ''}"]]
        if note:
            rows.append(["Added", note])
        rows += [["Creators", str(len(jobs.partner_id))], ["Price", f"{campaign.currency_id.symbol} {paid:,.2f}{extra}"]]
        rows += [[s.name, f"{s.group_id.name}: {s._says()}{f' ({s._how_long()})' if s.length else ''} from each, {campaign._dates_text(s.start_date, s.end_date)}. " + ("The brand sees each one and can ask for one change." if s.make == "clip" else f"Results {'the day' if s.after_days == 1 else f'{s.after_days} days'} after each post{', a draft first' if s.draft else ''}.")] for s in stages]
        goal = campaign._promised()
        if goal:
            rows.append(["Views", f"The creators promise {goal:,} views together, {campaign.views_share:g}% of what their accounts usually get. A post that is short on its results day is counted again a week later, and the higher number counts. What is missing comes "
                                  f"off that creator's price in proportion, down to {campaign.views_floor:g}% of it, and goes back to the brand."])
        if stages.filtered(lambda s: s.make not in (*makes.OVER, "clip")):
            rows.append(["Stays up", f"Every post stays up for {campaign.stay_days or 30} days or longer. Stories and LIVEs aren't included."])
        if stages.filtered(lambda s: s.make == "clip"):
            rows.append(["The videos", "The brand may post them on its own accounts and website and run them as ads, for one year from the day it has each video. The creators don't post them."])
        if campaign.quiet_days:
            rows.append(["No competitors", f"The creators don't promote another brand of the same kind until {campaign.quiet_days} days after their last post."])
        if campaign.ad_days and stages.filtered(lambda s: s.make not in makes.NO_ADS):
            rows.append(["As ads", f"The posts may run as ads for {campaign.ad_days} days, counted from the day each creator gives the code. Stories and LIVEs aren't included."])
        if campaign._sells():
            rows.append(["Commission", f"On top of the price, {campaign.sales_percent:g}% of what is sold with the creators' codes until {campaign._sales_until()}{', service tax included' if campaign.tax_percent else ''}. The brand gives each creator a code, types what was sold and pays it on the campaign's page."])
        rows += [[label, text] for label, text in (("In every post", campaign.must_do), ("To avoid", campaign.must_not), ("The product", dict(DELIVERY).get(campaign.delivery) if campaign.delivery != "none" else ""), ("The brief", campaign.brief)) if text]
        user = self.env["res.users"].sudo().browse(pressed.get("user") or 0).exists()
        self.env["kol.agreement"].with_context(lang="en_US")._sign(
            "order", campaign.client_id.commercial_partner_id, campaign.name, rows, self.env["kol.terms"].sudo().browse(pressed.get("terms") or []).exists() or self.env["kol.terms"]._now("brand", "privacy"),
            user=user or campaign.client_id.user_ids[:1], when=fields.Datetime.to_datetime(pressed.get("at")) if pressed.get("at") else None, ip=pressed.get("ip") or "", campaign_id=campaign.id)
        campaign.ordered = False

    def _brand_confirm_payment(self, session_id=None):
        before = self.sudo().payment_state
        done = super()._brand_confirm_payment(session_id)
        if done and before in ("unpaid", "pending") and self.sudo().payment_state == "paid" and not self.is_practice:
            self._write_order(self.sudo().amount_paid)
        return done


class KolPaymentAgreements(models.Model):
    _inherit = "kol.payment"

    def _confirm(self):
        before = self.sudo().state
        done = super()._confirm()
        if done and before == "open" and self.sudo().state == "paid" and self.kind == "stage":
            self.sudo().campaign_id._write_order(self.sudo().amount, self.sudo().note or "")
        return done
