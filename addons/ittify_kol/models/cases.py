"""When something goes wrong between a brand and a creator: one of them says what, the other has three days to answer, and then InstaKOL decides with everything that was written down
in front of it. Until then that creator isn't paid for the job. The decision goes to both, in the same words.

Only on InstaKOL's own campaigns. A company and its own creators have nobody between them, and no money here either.
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from ..services import notes
from .selfserve import ACCEPTED
from .talk import tidy

ANSWER, FIX, LATE = 3, 7, 60  # days: to answer, usual time to put it right, after the campaign that something can still be reported
MONEY = ("part", "none")
# (key, who can say it, the words for it). `team`: nobody else has to answer first.
ABOUT = [("wrong", "brand", "The post isn't what we agreed"), ("numbers", "brand", "The numbers don't look right"), ("absent", "brand", "Nothing was posted, or it's gone"), ("manner", "both", "How they behave towards us"),
         ("changed", "creator", "They ask for more than we agreed"), ("product", "creator", "The product didn't come, or isn't as described"), ("pay", "creator", "My payment"), ("other", "both", "Something else")]
TO_TEAM = ("pay",)


class KolCase(models.Model):
    _name = "kol.case"
    _description = "A problem on a job"
    _order = "id desc"

    name = fields.Char(readonly=True, copy=False, default="New", index=True)
    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True, readonly=True)
    partner_id = fields.Many2one("res.partner", "Creator", required=True, ondelete="restrict", index=True, readonly=True)
    booking_ids = fields.Many2many("kol.booking", readonly=True, help="What it is about.")
    side = fields.Selection([("brand", "The brand"), ("creator", "The creator"), ("team", "InstaKOL")], "Reported by", required=True, readonly=True)
    user_id = fields.Many2one("res.users", readonly=True, ondelete="set null")
    about = fields.Selection([(key, words) for key, _who, words in ABOUT], required=True, readonly=True)
    words = fields.Text(readonly=True)
    file_ids = fields.Many2many("ir.attachment", "kol_case_file_rel", string="Pictures", readonly=True)
    answer = fields.Text(readonly=True)
    answer_file_ids = fields.Many2many("ir.attachment", "kol_case_answer_file_rel", string="Pictures with the answer", readonly=True)
    answered_at = fields.Datetime(readonly=True)
    answer_by = fields.Date(readonly=True)
    state = fields.Selection([("open", "Waiting for the other side"), ("team", "With InstaKOL"), ("fixing", "Being put right"), ("closed", "Closed")], default="open", required=True, index=True, readonly=True)
    team_since = fields.Datetime(readonly=True)
    fix_by = fields.Date(readonly=True)
    fixed = fields.Text("What they did about it", readonly=True)
    verdict = fields.Selection([("pay", "Paid as agreed"), ("part", "Part of the price"), ("none", "Nothing is paid"), ("fix", "To be put right"), ("talk", "Settled between them")], readonly=True)
    share = fields.Float("Part that is paid (%)", readonly=True)
    rest = fields.Boolean("Some of it was paid before", readonly=True, help="The decision is only about what wasn't paid yet.")
    said = fields.Text("What we told both", readonly=True)
    decided_by = fields.Many2one("res.users", readonly=True, ondelete="set null")
    decided_on = fields.Datetime(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["name"] = self.env["ir.sequence"].sudo().next_by_code("kol.case") or "New"
        return super().create(vals_list)

    # ------------------------------------------------------------ what each side reads

    def _other(self):
        """Who has to answer."""
        self.ensure_one()
        return "brand" if self.side == "creator" else "creator"

    def _about_says(self):
        """What it is about, in the reader's language."""
        self.ensure_one()
        return {"wrong": _("The post isn't what we agreed"), "numbers": _("The numbers don't look right"), "absent": _("Nothing was posted, or it's gone"), "manner": _("How they behave towards us"),
                "changed": _("They ask for more than we agreed"), "product": _("The product didn't come, or isn't as described"), "pay": _("My payment"), "other": _("Something else")}[self.about]

    def _part_says(self):
        """The stage it is about, when the job has several."""
        self.ensure_one()
        return self.booking_ids.stage_id.name if len(self.booking_ids) == 1 and len(self.booking_ids.sudo()._parts()) > 1 else ""

    def _verdict_says(self):
        self.ensure_one()
        part, none = _("%s%% of the price is paid.", f"{self.share:g}"), _("Nothing is paid for this job.")
        if self.rest:
            part, none = _("%s%% of what wasn't paid yet is paid.", f"{self.share:g}"), _("Nothing more is paid for this job.")
        return {"pay": _("The job is paid as agreed."), "part": part, "none": none, "talk": _("Settled. Nothing changes about the price."),
                "fix": _("To be put right by %s.", format_date(self.env, self.fix_by, date_format="EEE d MMM")) if self.fix_by else ""}.get(self.verdict, "")

    def _files(self, answer=False):
        """[{n, name, kind}] for a page. The answer's files are counted on from the others."""
        self.ensure_one()
        first, second = self.sudo().file_ids.sorted("id"), self.sudo().answer_file_ids.sorted("id")
        return [{"n": i + (len(first) if answer else 0), "name": f.name, "kind": "image" if (f.mimetype or "").startswith("image/") else "file"} for i, f in enumerate(second if answer else first)]

    # ------------------------------------------------------------ from one step to the next

    def _tell(self, side, title, text):
        """An email to one of the two, about where it stands."""
        self.ensure_one()
        campaign, booking = self.campaign_id.sudo(), self.booking_ids.sudo()[:1]
        if campaign.is_practice:
            return
        if side == "creator":
            booking._write_to("mail_template_kol_case", case_title=title, case_text=text, case=self.id)
        elif campaign.is_self_serve:
            campaign.client_id._brand_tell(title, text, f"/brand/c/{campaign.id}/problem/{booking.id}")

    def _to_team(self, why=""):
        for case in self.sudo().filtered(lambda c: c.state in ("open", "fixing")):
            case.write({"state": "team", "team_since": fields.Datetime.now()})
            if why:
                notes.post(case.campaign_id, f"{case.name}: {why}")

    def _reply(self, side, text, files=None):
        """The other side's version. After that it's with the team."""
        self.ensure_one()
        case = self.sudo()
        text = "\n".join(line.rstrip() for line in (text or "").replace("\r", "").strip().split("\n"))[:2000]
        if case.state == "fixing" and side == "creator":
            if not text and not files:
                raise UserError(_("Say what you did, or add a link."))
            case.write({"fixed": tidy(text)[0]})
            case._keep_files("answer_file_ids", files)
            case._to_team(_("the creator says it's put right."))
            return
        if case.state != "open" or side != case._other():
            raise UserError(_("This can't be answered any more."))
        if not text:
            raise UserError(_("Write your side of it first."))
        case.write({"answer": tidy(text, case._sums(side))[0], "answered_at": fields.Datetime.now()})
        case._keep_files("answer_file_ids", files)
        case._to_team(_("both sides have said what happened."))

    def _take_back(self, side):
        """Whoever reported it says it's settled."""
        self.ensure_one()
        case = self.sudo()
        if side != case.side or case.state not in ("open", "team"):
            raise UserError(_("Only whoever reported it can close it."))
        case.write({"state": "closed", "verdict": "talk", "share": 100, "decided_on": fields.Datetime.now(), "decided_by": self.env.uid})
        notes.post(case.campaign_id, _("%s: settled between them.", case.name))
        if case._other() and case.about not in TO_TEAM:
            for one in case._in_their_language(case._other()):
                one._tell(case._other(), _("The problem on %s is settled", case._campaign_for(case._other())), _("They told us it's settled, so nothing changes."))

    def _decide(self, verdict, said, share=0.0, fix_by=None):
        """What InstaKOL makes of it. Both read the same words; the money follows by itself."""
        self.ensure_one()
        case, said = self.sudo(), (said or "").strip()[:2000]
        if case.state == "closed":
            raise UserError(_("This was decided already."))
        if verdict not in dict(case._fields["verdict"].selection):
            raise UserError(_("Choose what happens."))
        if len(said) < 10:
            raise UserError(_("Say why, in a sentence or two. Both of them read it."))
        jobs, today = case._cuttable(), fields.Date.context_today(self)
        if verdict in MONEY:
            if not jobs:
                raise UserError(_("They have been paid for this already, or the payment is on its way."))
            if verdict == "part" and not 0 < share < 100:
                raise UserError(_("Type how much is paid, between 1 and 99%."))
        if verdict == "fix" and (not fix_by or not today <= fix_by <= today + timedelta(days=30)):
            raise UserError(_("Choose a day within the next 30 days."))
        case.write({"verdict": verdict, "said": said, "share": {"part": share, "none": 0}.get(verdict, 100), "fix_by": fix_by if verdict == "fix" else False, "state": "fixing" if verdict == "fix" else "closed",
                    "rest": verdict in MONEY and bool(case.booking_ids - jobs), "fixed": False, "decided_on": fields.Datetime.now(), "decided_by": self.env.uid})
        if verdict in MONEY:
            jobs._cut_to(share / 100.0 if verdict == "part" else 0.0, _("Decided on %s", case.name))
        notes.post(case.campaign_id, _("%(case)s decided by %(who)s: %(what)s %(why)s", case=case.name, who=self.env.user.name, what=dict(case._fields["verdict"].selection)[verdict], why=said))
        for side in ("creator", "brand"):
            for one in case._in_their_language(side):
                one._tell(side, _("What we decided about %s", case._campaign_for(side)), f"{one._verdict_says()} {said}")

    def _in_their_language(self, side):
        lang = self.partner_id.lang or "en_US" if side == "creator" else "en_US"
        return self.with_context(lang=lang)

    def _campaign_for(self, side):
        return self.booking_ids[:1]._title() if side == "creator" else self.campaign_id.name

    def _sums(self, side):
        """What the job costs the one who writes, so it doesn't reach the other."""
        jobs = self.booking_ids.sudo()
        field = "client_price" if side == "brand" else "agreed_fee"
        return {v for v in jobs.mapped(field) + [sum(jobs.mapped(field))] if v}

    def _keep_files(self, field, files):
        if files:
            self[field] = [(4, a.id) for a in self.env["ir.attachment"].sudo().create([{"name": name, "raw": data, "mimetype": mimetype, "res_model": "kol.case", "res_id": self.id} for name, mimetype, data in files])]

    def _forget_words(self):
        """Somebody who took part closed their account: what was decided stays with the payment, what they wrote and sent doesn't."""
        (self.file_ids | self.answer_file_ids).sudo().unlink()
        self.sudo().write({"words": False, "answer": False, "fixed": False, "said": False})

    def _cuttable(self):
        """The jobs whose price can still change: not paid, and not in a payment run somebody approved."""
        return self.booking_ids.sudo().filtered(lambda b: b.state in ACCEPTED and b.state != "paid" and b.payout_id.state not in ("approved", "paid"))

    @api.model
    def _daily(self):
        """Nobody answered in time, or the day to put it right has gone by: the team looks at it with what there is."""
        today = fields.Date.context_today(self)
        self.sudo().search([("state", "=", "open"), ("answer_by", "<", today)])._to_team(_("no answer in three days."))
        self.sudo().search([("state", "=", "fixing"), ("fix_by", "<", today)])._to_team(_("the day to put it right has gone by."))

    # ------------------------------------------------------------ the record, for whoever decides

    def _record(self):
        """Everything that was written down about this job, oldest first: [(when, who, what, link)]."""
        self.ensure_one()
        jobs, campaign = self.booking_ids.sudo(), self.campaign_id.sudo()
        mine, name, brand = jobs[:1]._mine(), self.partner_id.name, campaign._house()
        found = [(a.signed_at, name if a.partner_id == self.partner_id else brand, _("Agreement %(number)s: %(title)s", number=a.name, title=a.title or ""), f"/app/agreement/{a.id}") for a in mine.agreement_ids]
        for booking in mine:
            what = booking.stage_id.name if len(mine) > 1 else ""  # with a single stage there's nothing to tell apart
            for draft in booking.draft_ids:
                found.append((draft.create_date, name, (_("Draft for %s", what) if what else _("Draft")) + (f": {draft.words[:200]}" if draft.words else ""), f"/app/draft/{draft.id}/0" if draft.file_ids else draft.link or ""))
                if draft.answered_on:
                    found.append((draft.answered_on, brand, {"yes": _("Said yes to the draft"), "silent": _("Didn't answer the draft, so it counted as yes")}.get(draft.state) or _("Asked for a change: %s", draft.said or ""), ""))
            if booking.handed_on:
                found.append((fields.Datetime.to_datetime(booking.handed_on), brand, _("Has the video"), ""))
            for post in booking.post_ids:
                seen = {"views": f"{post.views:,}", "likes": f"{post.likes:,}"}
                found.append((post.create_date, name, _("Post for %(what)s, %(views)s views and %(likes)s likes so far", what=what, **seen) if what else _("Post, %(views)s views and %(likes)s likes so far", **seen), post.url))
                if post.gone_on:
                    found.append((fields.Datetime.to_datetime(post.gone_on), "InstaKOL", _("The post wasn't up any more"), post.url))
            for sent in booking.submission_ids:
                found.append((sent.create_date, name, _("Sent screenshots: %s", dict(sent._fields["state"].selection).get(sent.state, "")), f"/app/review/{sent.id}"))
            if booking.sent_on:
                found.append((fields.Datetime.to_datetime(booking.sent_on), brand, _("Sent the product %s", f"{booking.ship_with or ''} {booking.ship_ref or ''}".strip()), ""))
            if booking.got_on:
                found.append((fields.Datetime.to_datetime(booking.got_on), name, _("Got the product"), ""))
        talk = self.env["kol.message"].sudo().search([("campaign_id", "=", campaign.id), ("partner_id", "=", self.partner_id.id), ("side", "!=", "helper")])
        found += [(m.create_date, m._whose(), m.text, "") for m in talk]
        return sorted(found, key=lambda line: line[0] or self.create_date)


class KolBookingCases(models.Model):
    _inherit = "kol.booking"

    ended_how = fields.Selection(selection_add=[("case", "Closed after a problem")])
    case_ids = fields.Many2many("kol.case")

    def _case(self):
        """The newest problem on this creator's job here."""
        self.ensure_one()
        return self.sudo()._mine().case_ids.sorted("id")[-1:]

    def _may_report(self, side):
        """Whether this side can still say that something is wrong."""
        self.ensure_one()
        booking, campaign = self.sudo(), self.campaign_id.sudo()
        jobs = booking._mine().filtered(lambda b: b.state in ACCEPTED or b.ended_how in ("missed", "case"))
        if not jobs or booking.is_own or campaign.is_practice or not campaign.is_self_serve and side == "brand" or booking._case().state in ("open", "team", "fixing"):
            return False
        end = campaign.end_date and campaign.end_date + timedelta(days=LATE)
        return not end or fields.Date.context_today(self) <= end

    def _parts(self):
        """The jobs a problem can be about: one line for each stage."""
        self.ensure_one()
        return self.sudo()._mine().filtered(lambda b: b.state in ACCEPTED or b.ended_how == "missed")._by_date()

    def _report(self, side, about, text, files=None, only=0):
        """Say that something is wrong, with all of the job or with one stage of it (`only`). The payment for that part waits from now on."""
        self.ensure_one()
        booking, text = self.sudo(), "\n".join(line.rstrip() for line in (text or "").replace("\r", "").strip().split("\n"))[:2000]
        if not booking._may_report(side):
            raise UserError(_("There's one open already, or it's too late for this job."))
        if about not in [key for key, who, _words in ABOUT if who in (side, "both") or side == "team"]:
            raise UserError(_("Choose what it's about."))
        if len(text) < 15:
            raise UserError(_("Say what happened, in a sentence or two."))
        jobs, Case = booking._parts(), self.env["kol.case"].sudo()
        jobs = jobs.filtered(lambda b: b.id == only) or jobs
        straight = about in TO_TEAM or side == "creator" and not booking.campaign_id.is_self_serve
        case = Case.create({"campaign_id": booking.campaign_id.id, "partner_id": booking.partner_id.id, "booking_ids": [(6, 0, jobs.ids)], "side": side, "user_id": self.env.uid, "about": about,
                            "answer_by": fields.Date.context_today(self) + timedelta(days=ANSWER)})
        case.write({"words": tidy(text, case._sums(side))[0]})
        case._keep_files("file_ids", files)
        for run in jobs.payout_id.filtered(lambda r: r.state == "ready"):  # nobody approved that payment yet
            run.booking_ids.filtered(lambda b: b in jobs).write({"payout_id": False})
        notes.post(case.campaign_id, _("%(case)s: %(who)s reported a problem with %(name)s. %(about)s.", case=case.name, who=dict(case._fields["side"].selection)[side], name=booking.partner_id.name, about=dict(case._fields["about"].selection)[about]))
        if straight:
            case._to_team()
        else:
            other = case._other()
            for one in case._in_their_language(other):
                who = one.campaign_id._house() if other == "creator" else one.partner_id.name
                one._tell(other, _("%s says something is wrong", who), _("%(about)s: \"%(words)s\" Write your side by %(day)s. Then we decide, with everything that was agreed in front of us.",
                                                                        about=one._about_says(), words=case.words[:600], day=format_date(one.env, case.answer_by, date_format="EEE d MMM")))
        return case

    def _cut_to(self, share, why):
        """The team decided that only part of the price is paid, or nothing: the fee and the brand's price go down by the same share, and the brand gets the rest back."""
        jobs, campaign = self.sudo().filtered(lambda b: b.state in ACCEPTED and b.state != "paid"), self.campaign_id.sudo()
        before = sum(jobs.mapped("client_price"))
        for job in jobs:
            if job.bill_id.state == "draft":
                job.bill_id.unlink()
            if not share:
                job.write({"state": "declined", "ended_how": "case", "decline_reason": why[:200], "payout_id": False})
                continue
            fee, price = round(job.agreed_fee * share, 2), round(job.client_price * share, 2)
            job.with_context(kol_unlock=True).write({"agreed_fee": fee, "proposed_rate": fee, "client_price": price, "views_done": True})
            if job.state == "billed":
                job.state = "insights_ok"
                job._create_bill()
            notes.post(job, _("%(why)s. The fee is %(fee)s now.", why=why, fee=f"{fee:,.2f}"))
        if campaign.is_practice or not jobs:
            return
        if campaign.is_self_serve:
            campaign._refund_free_money(why)
            campaign._over_without_anyone()
        else:
            campaign.activity_schedule("mail.mail_activity_data_todo", summary=why, user_id=(campaign.user_id or self.env.ref("base.user_admin")).id,
                                       note=_("The client pays RM %s less.", f"{before * (1 - share):,.2f}"))

    # ------------------------------------------------------------ nothing is paid while it's open

    def _payout_block(self):
        stop = super()._payout_block()
        if not stop and self.sudo().case_ids.filtered(lambda c: c.state != "closed"):
            return _("a problem on this job isn't settled yet.")
        return stop

    def _end(self, how, reason=""):
        """Whoever is out of a job has no problem open on it either, unless the problem is that they never posted."""
        result = super()._end(how, reason)
        if how in ("no", "late", "looked", "withdrew"):
            for case in self.sudo().case_ids.filtered(lambda c: c.state in ("open", "fixing") and not c.booking_ids.filtered(lambda b: b.state in ACCEPTED)):
                case._to_team(_("the creator is off the job."))
        return result

    @api.model
    def _daytime(self):
        result = super()._daytime()
        self.env["kol.case"]._daily()
        return result


class KolPayoutCases(models.Model):
    _inherit = "kol.payout"

    def action_paid(self, bank_ref=""):
        for run in self:
            stuck = run.booking_ids.filtered(lambda b: b.sudo().case_ids.filtered(lambda c: c.state != "closed"))
            if stuck:
                raise UserError(_("%s can't be paid yet: a problem on that job isn't settled.", stuck[0].partner_id.name))
        return super().action_paid(bank_ref)


class KolCampaignCases(models.Model):
    _inherit = "kol.campaign"

    case_ids = fields.One2many("kol.case", "campaign_id")

    def _cases_for(self, side):
        """Problems this side has to answer, or that came with an answer since: the open ones first."""
        self.ensure_one()
        return self.sudo().case_ids.filtered(lambda c: c.state != "closed" and (c.side == side or c.about not in TO_TEAM)).sorted(lambda c: (not (c.state == "open" and c._other() == side), -c.id))
