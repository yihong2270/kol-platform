"""The helper: answers what the record already says, straight away, to whoever asked. When it has nothing sure to say, a person answers.

It knows a job the way its page shows it: fees and pay days to the creator only, the brand's name only after the yes. Without a Claude key it answers the questions people ask most
(services/helper.py); with one it also reads the brief. It never promises, changes or decides anything.
"""
from odoo import _, fields, models

from ..services import ai, config, helper
from .selfserve import ACCEPTED
from .talk import tidy


class KolBookingHelper(models.Model):
    _inherit = "kol.booking"

    def _jobs(self):
        """What this creator does here, or was offered, in order."""
        mine = self.sudo()._mine()
        return (mine.filtered(lambda b: b.state in ACCEPTED + ("offered",)) or mine)._by_date()

    def _knows(self, topic):
        """One or two sentences for the creator about one topic, or nothing when the record doesn't say."""
        self.ensure_one()
        jobs, campaign = self._jobs(), self.campaign_id.sudo()
        main = jobs[:1]
        known, own = main._known(), main.is_own
        film = jobs.stage_id._clip_says(topic, main._day(main._draft_due())) if main._is_clip() else ""
        if film:
            return film
        if topic in ("paid_when", "paid_how") and own:
            return _("%s pays you itself, so ask them here.", main._brand())
        if topic == "paid_when":
            left = jobs.filtered(lambda b: b.state != "paid" and b._paid_on())
            if not left:
                return _("It was paid on %s.", main._day(max(jobs.mapped("paid_on")))) if all(jobs.mapped("paid_on")) and jobs else ""
            days = sorted(set(left.mapped(lambda b: b._paid_on())))
            return _("Your pay day is %s, once your results are in.", main._day(days[0])) if len(days) == 1 else _("Your pay days are %s, each once its results are in.", ", ".join(main._day(d) for d in days[:4]))
        if topic == "paid_how":
            return _("By bank transfer, to the account in your profile.") if main.partner_id.sudo().kol_details_received else _("By bank transfer. Add your bank details in your profile, so it isn't held up.")
        if topic == "paid_much":
            return _("RM %s for all of it.", f"{sum(b.agreed_fee or b.proposed_rate for b in jobs):,.0f}")
        if topic == "dates":
            days = []
            for b in jobs[:5]:  # not inside join(): there Odoo can't see which language is wanted
                days.append(_("%(what)s: between %(first)s and %(last)s.", what=b._you_make(), first=b._day(b._from()), last=b._day(b._by())) if b._from() != b._by() else _("%(what)s: on %(day)s.", what=b._you_make(), day=b._day(b._by())))
            return " ".join(days)
        if topic == "make":
            return ". ".join(b._you_make() + (f" ({b.stage_id._how_long()})" if b.stage_id.length else "") for b in jobs[:5]) + "."
        if topic == "draft":
            drafted = jobs.filtered(lambda b: b.stage_id.draft)
            if not drafted:
                return _("No draft needed. Post it when its day comes.")
            return _("Yes, they look at your draft first. Send it on the job's page by %s.", main._day(drafted[:1]._draft_due()))
        if topic == "who":
            hours = int(config.get(self.env, "look_hours") or 0)
            return _("It's for %s.", main._brand()) if known else _("You see who it is right after your yes.") + (" " + _("Then you have %s hours to hand it back, and that doesn't count against you.", hours) if hours else "")
        if topic == "results":
            if main.account_id.sudo().link_access:
                return _("Nothing to do: your account is connected, so we read them ourselves.")
            after = main.stage_id.after_days or 7
            return _("We ask you for screenshots %s days after your post. The job's page shows which ones.", after)
        if topic == "ads":
            return _("Yes, they may run it as an ad for %s days. Your price has that in it.", campaign.ad_days) if campaign.ad_days else _("No, they haven't asked to run your post as an ad.")
        if topic == "quiet":
            return _("No competitor of theirs until %s days after your last post. Any other brand is fine.", campaign.quiet_days) if campaign.quiet_days else _("Yes. This job doesn't keep you from working with others.")
        if topic == "stay":
            return _("Keep it up for at least %s days. After that it's yours to decide.", campaign.stay_days or 30)
        if topic == "product":
            return self._knows_product(jobs, campaign, known)
        if topic == "who_you_are" and not own:
            who = main.partner_id.sudo()
            if who._identity_when() == "off":
                return _("We need your IC number to pay you. Only our campaign managers can open it.")
            return (_("We know it's you already.") if who.kol_known_on else _("To be sure it's you, and that nobody else is paid in your name. It takes two minutes in your profile.")) + " " + _("Only our campaign managers can open the pictures, and you can delete them in your profile.")
        if topic == "cancel":
            return _("At the bottom of the job's page: I can't do this job any more. Say it as early as you can.") if main.state in ("approved",) else _("Say no on the job's page. It doesn't count against you.") if main.state == "offered" else ""
        if topic == "link":
            return _("On the job's page. Once your post is up, paste its link there.") if main.state in ACCEPTED else ""
        if topic == "say":
            must = campaign.must_do or ""
            words = "\n".join(filter(None, [must, *(b.stage_id.words for b in jobs)]))
            words = words if known else campaign._nameless(words)
            return _("From the brief: %s", " ".join(words.split())[:500]) if words.strip() else ""
        if topic == "views":
            goal = sum(b._promise() for b in jobs)
            return _("You promised at least %s views. With fewer, your fee goes down with them.", f"{goal:,}") if goal else _("No number of views was promised. Your fee stays the same.")
        return ""

    def _knows_product(self, jobs, campaign, known):
        if campaign.delivery == "ship":
            parcel = jobs[:1]._parcel_booking()
            if parcel.ship_state == "got":
                return _("It arrived, as you told us.")
            if parcel.sent_on:
                return _("It's on its way, sent on %s.", parcel._day(parcel.sent_on)) + (f" {parcel.ship_with or ''} {parcel.ship_ref or ''}".rstrip() + "." if parcel.ship_ref else "")
            return _("They send it to you once you've said yes. You see it on the job's page when it's on its way.")
        if campaign.delivery == "visit":
            where = campaign.delivery_note if known else campaign.visit_area
            return _("You go to them: %s", " ".join((where or "").split())[:300]) if where else ""
        return _("There's nothing to send for this one.")

    def _knows_for_brand(self, topic):
        """The same for the brand about this creator, from what its own page shows."""
        self.ensure_one()
        jobs, campaign = self._jobs(), self.campaign_id.sudo()
        main, posts = jobs[:1], jobs.post_ids.sorted("posted_on")
        if main._is_clip() and topic in ("their_dates", "their_link", "their_results", "their_draft"):
            now = main._draft_now()
            return _("You have it. It's on the campaign's page, to download.") if main.handed_on else _("It's in. You find it on the campaign's page.") if now == "sent" else \
                _("They're making the change you asked for.") if now == "change" else _("Their video is due by %s.", main._day(main._draft_due()))
        if topic in ("their_dates", "their_link"):
            left = jobs.filtered(lambda b: b.state == "approved" or b._missing())[:1]
            comes = _("The next one comes between %(first)s and %(last)s.", first=left._day(left._from()), last=left._day(left._by())) if left else ""
            if not posts:
                return _("Nothing is up yet.") + (" " + comes if comes else "")
            if topic == "their_link":
                return " ".join(posts.mapped("url")[:4])
            return _("%(n)s of %(all)s posted.", n=len(posts), all=sum(jobs.mapped("posts_expected"))) + (" " + comes if comes else "")
        if topic == "their_results":
            due = jobs.post_ids.filtered("due_on").sorted("due_on")[:1].due_on
            if posts and all(b.state in ("insights_ok", "billed", "paid") for b in jobs):
                return _("They're in. You find them on the campaign's page and in the report.")
            return _("Results come on %s. Views and likes are on the campaign's page every day.", main._day(due)) if due else _("Results come %s days after each post.", main.stage_id.after_days or 7)
        if topic == "their_draft":
            waits = {"none": _("Their draft isn't in yet. It's due by %s.", main._day(main._draft_due())) if main.stage_id.draft else "", "sent": _("It's in. You find it on the campaign's page."),
                     "change": _("They're making the change you asked for."), "ok": _("You said yes to it already.")}
            return waits.get(main._draft_now(), "") if main.stage_id.draft else _("This stage has no drafts.")
        if topic == "their_parcel" and campaign.delivery == "ship":
            parcel = main._parcel_booking()
            return {"got": _("Yes, they told us it arrived."), "sent": _("Not that they've told us. It was sent on %s.", parcel._day(parcel.sent_on)) if parcel.sent_on else ""}.get(parcel.ship_state, "")
        return ""

    def _facts(self, side):
        """Everything it may say, one line for each topic."""
        ask = self._knows if side == "creator" else self._knows_for_brand
        found = {topic: ask(topic) for topic, *_patterns in (helper.CREATOR if side == "creator" else helper.BRAND)}
        return {topic: words for topic, words in found.items() if words}

    def _help(self, side, text):
        """The answer from the record, or nothing."""
        self.ensure_one()
        about, lang = helper.topics(side, text)
        if not about:
            return ""
        here = self.with_context(lang=lang if side == "creator" else "en_US")
        said = [(here._knows if side == "creator" else here._knows_for_brand)(topic) for topic in about]
        return " ".join(said) if all(said) else ""

    def _help_thinking(self, side, text):
        """The same with Claude, which also reads the brief. In a job: it takes a few seconds."""
        self.ensure_one()
        campaign, main = self.campaign_id.sudo(), self._jobs()[:1]
        brief = campaign._brief_text() if main._known() or side == "brand" else campaign._nameless("\n".join(filter(None, [campaign.teaser, campaign.brief, campaign.must_do, campaign.must_not])))
        english = self.with_context(lang="en_US")
        try:
            said = ai.help_out(self.env, side, text, english._facts(side), brief)
        except ai.AIError:
            return ""
        words = (said.get("answer") or "").strip()[:700] if said.get("sure") else ""
        if not words:
            return ""
        words = tidy(words)[0]
        return words if main._known() or side == "brand" else campaign._nameless(words)


class KolMessageHelper(models.Model):
    _inherit = "kol.message"

    def _think(self):
        """Ask Claude, in a job. Without a sure answer the other side hears about it like always."""
        for message in self.sudo().exists():
            booking = message.campaign_id.booking_ids.filtered(lambda b, m=message: b.partner_id == m.partner_id)[:1]
            if booking and not message[f"seen_{'creator' if message.side == 'brand' else 'brand'}"]:
                said = booking._help_thinking(message.side, message.text)
                if said:
                    message._helped(said)

    def _helped(self, said):
        """The answer stands below the question, for whoever asked. The other side still finds the question, but isn't sent an email about it."""
        self.ensure_one()
        self.held = True
        return self.create({"campaign_id": self.campaign_id.id, "partner_id": self.partner_id.id, "side": "helper", "only": self.side, "text": said, f"seen_{self.side}": fields.Datetime.now()})

    def _ask_anyway(self):
        """Whoever asked wants the other person to answer."""
        held = self.filtered("held")
        held.write({"held": False})
        held._tell()


class KolBookingTalkHelper(models.Model):
    _inherit = "kol.booking"

    def _say(self, side, text, **more):
        message = super()._say(side, text, **more)
        if side == "team" or message.shout or self.campaign_id.is_practice:
            return message
        said = self._help(side, message.text)
        if said:
            message._helped(said)
        elif config.get(self.env, "anthropic_api_key") and helper.ASKS.search(message.text) and not self.is_own:
            message.with_delay(priority=2, description=f"See whether the record answers a question on {self.campaign_id.code}")._think()
        return message
