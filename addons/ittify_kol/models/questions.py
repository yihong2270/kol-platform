"""Questions before a yes. A creator who has an offer, or looks at a deal, can ask something first. What the record says is answered straight away, for them only
(models/helper.py); anything else goes to the brand, and its answer is there for everybody who is deciding about the same job.

Nobody learns who anybody is from it: the question goes without a name, a number or a price, and the answer reaches those who haven't said yes without the brand's name.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, dates, helper, notes, words
from .talk import tidy

LONG = 500
MOST = 5  # from one creator on one campaign
AMOUNT = re.compile(r"(?:RM|MYR)\s?\d(?:[\d.,]*\d)?(?:\s?k\b)?|\d(?:[\d.,]*\d)?(?:\s?k)?\s?(?:ringgit|令吉)", re.I)


class KolQuestion(models.Model):
    _name = "kol.question"
    _description = "A creator's question before saying yes"
    _order = "id"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", "Asked by", required=True, ondelete="cascade", index=True)
    text = fields.Text(required=True, readonly=True)
    answer = fields.Text(readonly=True)
    by = fields.Selection([("helper", "InstaKOL, by itself"), ("brand", "The brand"), ("team", "InstaKOL")], readonly=True)
    state = fields.Selection([("looking", "Looking it up"), ("asked", "Waiting for an answer"), ("answered", "Answered")], default="asked", required=True, index=True)
    answered_at = fields.Datetime(readonly=True)
    answered_by = fields.Many2one("res.users", readonly=True, ondelete="set null")

    def _look_up(self):
        """Claude reads the brief for them, in a job. Not sure means the brand is asked."""
        for question in self.sudo().exists().filtered(lambda q: q.state == "looking"):
            said = question.campaign_id._help_deciding(question.partner_id, question.text)
            if said:
                question._answered("helper", said)
            else:
                question._pass_on()

    def _pass_on(self):
        """To the brand, or to the team when it runs the campaign."""
        for question in self.sudo().filtered(lambda q: q.state != "answered"):
            question.state = "asked"
            campaign = question.campaign_id
            if campaign.is_self_serve:
                campaign.client_id._brand_tell(_("A creator has a question"), _("Before saying yes to %(name)s: \"%(text)s\"", name=campaign.name, text=question.text[:300]), f"/brand/c/{campaign.id}#questions")

    def _answered(self, by, text):
        self.write({"state": "answered", "by": by, "answer": text, "answered_at": fields.Datetime.now(), "answered_by": self.env.uid if by != "helper" else False})

    def _reply(self, side, text):
        """The brand's answer (or the team's). Whoever asked hears it at once, and gets the time to decide with it."""
        self.ensure_one()
        question, campaign = self.sudo(), self.campaign_id.sudo()
        text = "\n".join(line.rstrip() for line in (text or "").replace("\r", "").strip().split("\n"))[:LONG * 2]
        if question.state == "answered" and question.by != "helper":
            raise UserError(_("This question was answered already."))
        if not text:
            raise UserError(_("Write an answer first."))
        took = False
        if side == "brand":
            text, took = tidy(text, {v for v in campaign.booking_ids.mapped("client_price") if v})
        question._answered(side, text)
        soon, partner = fields.Datetime.now() + timedelta(hours=12), question.partner_id
        waiting = campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state == "offered")
        for booking in waiting.filtered(lambda b: b.offer_deadline and b.offer_deadline < soon):
            booking.offer_deadline = soon
        template = self.env.ref("ittify_kol.mail_template_kol_answer", raise_if_not_found=False)
        if template and partner.email and partner.active:
            here = campaign.with_context(lang=partner.lang or "en_US")
            template.sudo().with_context(title=here._title_for(partner), asked=question.text, said=question._answer_for(partner), link=f"/my/kol/booking/{waiting[:1].id}#ask" if waiting else f"/my/kol/deals/{campaign.id}#ask").send_mail(partner.id, force_send=False)
        notes.post(campaign, _("A creator's question was answered: %s", question.text[:200]))
        return took

    def _answer_for(self, partner):
        """The answer as this creator may read it."""
        self.ensure_one()
        campaign = self.campaign_id.sudo()
        return (self.answer or "") if self.by == "helper" or campaign._known_to(partner) else campaign._nameless(self.answer or "")


class KolCampaignQuestions(models.Model):
    _inherit = "kol.campaign"

    question_ids = fields.One2many("kol.question", "campaign_id")

    def _may_ask(self, partner):
        """Whoever has an offer that waits, or could ask for this deal."""
        self.ensure_one()
        campaign = self.sudo()
        if campaign.is_practice:
            return False
        return bool(campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state == "offered")) or campaign in [c for c, _good in campaign._deals_for(partner)]

    def _ask(self, partner, text):
        self.ensure_one()
        campaign = self.sudo()
        text = " ".join((text or "").split())[:LONG]
        if len(text) < 5:
            raise UserError(_("Write your question first."))
        if not campaign._may_ask(partner):
            raise UserError(_("This job isn't open any more."))
        offer = campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state == "offered")[:1]
        fees = {v for v in campaign.booking_ids.filtered(lambda b: b.partner_id == partner).mapped("proposed_rate") if v}
        plain = words.nameless(AMOUNT.sub(words.GAP, tidy(text, fees)[0]), [partner.name, *(a.handle.lstrip("@") for a in partner.kol_account_ids if a.handle)])
        same = campaign.question_ids.filtered(lambda q: q.partner_id == partner and q.text.lower() == plain.lower())[:1]
        if same:
            return same
        if len(campaign.question_ids.filtered(lambda q: q.partner_id == partner)) >= MOST:
            raise UserError(_("That's the most questions for one job. Say yes or no, and write to them after."))
        question = self.env["kol.question"].sudo().create({"campaign_id": campaign.id, "partner_id": partner.id, "text": plain, "state": "looking"})
        said = offer._help("creator", text) if offer else campaign._help_deal(partner, text)
        if said:
            question._answered("helper", said)
        elif config.get(self.env, "anthropic_api_key") and not campaign.is_own:
            question.with_delay(priority=2, description=f"Look up a question on {campaign.code}")._look_up()
        else:
            question._pass_on()
        return question

    def _questions_for(self, partner):
        """[{q, mine, text, answer, by, state}]: their own, and what others were told by the brand."""
        self.ensure_one()
        found = self.sudo().question_ids.filtered(lambda q: q.partner_id == partner or q.state == "answered" and q.by != "helper")
        known = self.sudo()._known_to(partner)
        return [{"q": q, "mine": q.partner_id == partner, "text": q.text if known or q.partner_id == partner else self.sudo()._nameless(q.text), "answer": q._answer_for(partner), "by": q.by, "state": q.state} for q in found]

    def _open_questions(self):
        """What the brand has to answer."""
        return self.sudo().question_ids.filtered(lambda q: q.state == "asked")

    # ------------------------------------------------------------ what the record says about a deal nobody was booked for yet

    def _help_deal(self, partner, text):
        self.ensure_one()
        about, lang = helper.topics("creator", text)
        if not about:
            return ""
        said = [self.with_context(lang=lang)._knows_deal(topic, partner) for topic in about]
        return " ".join(said) if all(said) else ""

    def _knows_deal(self, topic, partner):
        self.ensure_one()
        campaign = self.sudo()
        booking = self.env["kol.booking"].with_context(self.env.context)
        parts = campaign._deal_parts(partner)
        stages = parts[0]["stages"] if parts else self.env["kol.stage"]
        film = stages._clip_says(topic)
        if film:
            return film
        if topic == "paid_when":
            days = dates.month_days(config.get(self.env, "pay_days"))
            return _("On a fixed pay day (%(days)s), within %(most)s days of your results.", days=", ".join(map(str, days)), most=int(campaign.payment_term_days or 30))
        if topic == "paid_how":
            return _("By bank transfer, to the account in your profile.")
        if topic == "paid_much":
            return _("You say what you want to be paid.")
        if topic == "dates":
            return _("Between %(first)s and %(last)s.", first=booking._day(campaign.start_date), last=booking._day(campaign.end_date))
        if topic == "make" and stages:
            return stages._all_say() + "."
        if topic == "draft":
            return _("Yes, they look at a draft before you post.") if stages.filtered("draft") else _("No draft needed. Post it when its day comes.")
        if topic == "who":
            return _("You see who it is right after your yes.")
        if topic == "results":
            return _("We ask you for screenshots %s days after your post. The job's page shows which ones.", stages[:1].after_days or 7)
        if topic == "ads":
            return _("Yes, they may run it as an ad for %s days. Count that in your price.", campaign.ad_days) if campaign.ad_days else _("No, they haven't asked to run your post as an ad.")
        if topic == "quiet":
            return _("No competitor of theirs until %s days after your last post. Any other brand is fine.", campaign.quiet_days) if campaign.quiet_days else _("Yes. This job doesn't keep you from working with others.")
        if topic == "stay":
            return _("Keep it up for at least %s days. After that it's yours to decide.", campaign.stay_days or 30)
        if topic == "product":
            return {"ship": _("They send it to you once you've said yes. You see it on the job's page when it's on its way."), "visit": _("You go to them: %s", campaign.visit_area) if campaign.visit_area else "",
                    "none": _("There's nothing to send for this one.")}.get(campaign.delivery, "")
        if topic == "cancel":
            return _("Asking doesn't bind you. If they pick you, you can still say no.")
        if topic == "views":
            return _("You promise %s%% of what you usually get. With fewer, your fee goes down with them.", f"{campaign.views_share:g}") if campaign.pay_by == "views" else _("No number of views is promised. Your fee stays the same.")
        return ""

    def _help_deciding(self, partner, text):
        """With Claude, for somebody who hasn't said yes."""
        self.ensure_one()
        campaign = self.sudo()
        offer = campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state == "offered")[:1]
        if offer:
            return offer._help_thinking("creator", text)
        facts = {topic: words_ for topic, *_p in helper.CREATOR if (words_ := campaign.with_context(lang="en_US")._knows_deal(topic, partner))}
        brief = "\n".join(filter(None, [campaign.teaser, campaign.brief, campaign.must_do, campaign.must_not]))
        try:
            said = ai.help_out(self.env, "creator", text, facts, brief if campaign._known_to(partner) else campaign._nameless(brief))
        except ai.AIError:
            return ""
        answer = tidy((said.get("answer") or "").strip()[:700])[0] if said.get("sure") else ""
        return answer if campaign._known_to(partner) else campaign._nameless(answer)

    @api.model
    def _team_questions(self):
        """Questions the team has to look at: on campaigns it runs, and those a brand left for a day."""
        late = fields.Datetime.now() - timedelta(hours=20)
        return [("question_ids", "any", [("state", "=", "asked"), "|", ("campaign_id.is_self_serve", "=", False), ("create_date", "<", late)])]
