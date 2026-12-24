"""A brand and a creator write to each other here, from the creator's yes until a month after the campaign. On campaigns the team runs, the team is the
other side.

InstaKOL stands between them, so on its own campaigns phone numbers, emails, links to other chat apps and what the job costs are taken out of what they
write: a creator's fee is not the brand's price, and neither should learn the other's. A company and its own creators have nothing between them.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .selfserve import ACCEPTED

SIDES = [("brand", "The brand"), ("creator", "The creator"), ("team", "InstaKOL"), ("helper", "InstaKOL, by itself")]
STAYS = 30  # days after the campaign that they can still write
LONGEST = 2000
GAP = "•••"
CONTACT = [re.compile(words, re.I) for words in (
    r"[\w.+-]+\s?(?:@|\(at\)|\[at\])\s?[\w-]+(?:\s?(?:\.|\(dot\)|\[dot\])\s?[a-z]{2,})+",
    r"(?:https?://)?(?:www\.)?(?:wa\.me|(?:api|chat|web)\.whatsapp\.com|t\.me|telegram\.me|line\.me|m\.me|ig\.me|signal\.me|u\.wechat\.com)(?:/\S*)?",
    r"(?<!\d)(?:\+?6\s?)?0\s?1\d[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)",       # 012-345 6789, +6012 345 6789
    r"(?<!\d)(?:\+?6\s?)?0[3-9][\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)",            # 03-1234 5678
    r"\+\d{1,3}(?:[\s().-]{0,2}\d){7,12}(?!\d)", r"(?<!\d)\+?60\s?1\d[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)",
    r"(?<!\d)0(?:[\s.,-]\d){8,10}(?!\d)",                                      # 0 1 2 3 ...
)]
MONEY = re.compile(r"((?:RM|MYR|US\$|S\$|USD|SGD|\$)\s*)?(\d{1,3}(?:[, ]\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d+)?)(\s?k\b)?(\s*(?:ringgit|rm\b|myr\b|usd\b|sgd\b|令吉|块|元))?", re.I)
PAY = re.compile(r"\b(?:fees?|pay|pays|paid|payment|rates?|price|charged?|cost|offer(?:ed)?|get|got|earn|budget|bayar\w*|dibayar|upah|harga|kos|caj|dapat|gaji)\b|[费付价钱酬收给]", re.I)


def tidy(text, sums=()):
    """(the words, whether something was taken out): ways to reach each other outside, and any amount that comes close to one of `sums`."""
    out = text
    for pattern in CONTACT:
        out = pattern.sub(GAP, out)

    def amount(found):
        before, digits, thousand, after = found.groups()
        value = float(re.sub(r"[, ]", "", digits)) * (1000 if thousand else 1)
        around = out[max(0, found.start() - 30):found.end() + 30]
        if (before or after) and any(abs(value - s) <= s * 0.1 for s in sums) or PAY.search(around) and any(abs(value - s) <= 1 for s in sums):
            return GAP
        return found.group(0)
    if sums:
        out = MONEY.sub(amount, out)
    return out, out != text


class KolMessage(models.Model):
    _name = "kol.message"
    _description = "A message between a brand and a creator"
    _order = "id"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", "Creator", required=True, ondelete="cascade", index=True)
    side = fields.Selection(SIDES, required=True, readonly=True)
    user_id = fields.Many2one("res.users", readonly=True, ondelete="set null")
    text = fields.Text(required=True, readonly=True)
    tidied = fields.Boolean("Something was taken out", readonly=True)
    seen_brand = fields.Datetime(readonly=True)
    seen_creator = fields.Datetime(readonly=True)
    seen_team = fields.Datetime(readonly=True)
    told = fields.Datetime("Emailed about", readonly=True)
    shout = fields.Boolean("To everyone", readonly=True, help="The brand wrote the same to all its creators here at once.")
    only = fields.Selection([("brand", "The brand"), ("creator", "The creator")], "Only shown to", readonly=True, help="An answer from the record, for whoever asked (models/helper.py).")
    held = fields.Boolean("Answered by itself", readonly=True, help="The other side sees it here but gets no email, until whoever asked wants them to answer.")

    def _tell(self):
        """A few minutes later, for whoever hasn't read it: one email about everything that waits, and no more until they look or a day goes by."""
        for message in self.sudo().exists().filtered(lambda m: not m.told and not m.held and not m.only):
            campaign, creator, now = message.campaign_id, message.partner_id, fields.Datetime.now()
            thread = self.sudo().search([("campaign_id", "=", campaign.id), ("partner_id", "=", creator.id), ("only", "=", False), ("held", "=", False)])
            for side in ("brand", "creator"):
                waiting = thread.filtered(lambda m, s=side: m.side != s and not m[f"seen_{s}"])
                if message not in waiting or waiting.filtered(lambda m: m.told and m.told > now - timedelta(days=1)):
                    continue
                last, booking = waiting[-1:], campaign.booking_ids.filtered(lambda b: b.partner_id == creator)[:1]
                words = last.text if len(last.text) <= 400 else last.text[:400].rsplit(" ", 1)[0] + "..."
                if side == "creator":
                    booking._write_to("mail_template_kol_message", who=last._whose(), words=words)
                elif campaign.is_self_serve:
                    campaign.client_id._brand_tell(_("%s wrote to you", last._whose()), words, f"/brand/c/{campaign.id}/talk/{booking.id}#last")
            message.told = now

    def _whose(self):
        """Whose words they are, for the other side."""
        self.ensure_one()
        return {"brand": self.campaign_id._house(), "creator": self.partner_id.name}.get(self.side) or "InstaKOL"


class KolBookingTalk(models.Model):
    _inherit = "kol.booking"

    def _talk(self, side):
        """How these two stand: {"open": may they write, "any": is there something to read, "new": how much `side` hasn't read, "who": the other one}."""
        self.ensure_one()
        campaign, creator = self.campaign_id, self.partner_id
        thread = self.env["kol.message"].sudo().search([("campaign_id", "=", campaign.id), ("partner_id", "=", creator.id), *([] if side == "team" else [("only", "in", (False, side))])])
        going = self._mine().filtered(lambda b: b.state in ACCEPTED) and not campaign.is_practice and not campaign.cancelled_on and creator.sudo().user_ids
        until = campaign.end_date and campaign.end_date + timedelta(days=STAYS)
        brand = campaign._house() if campaign.is_self_serve else "InstaKOL"
        return {"open": bool(going and (not until or fields.Date.context_today(self) <= until)), "any": bool(thread), "thread": thread, "new": len(thread.filtered(lambda m: m.side != side and not m[f"seen_{side}"])),
                "last": thread.filtered(lambda m: m.side != "helper")[-1:], "who": brand if side == "creator" else creator.name, "id": self.id}

    def _read_talk(self, side):
        """Someone opened it."""
        self._talk(side)["thread"].filtered(lambda m: not m[f"seen_{side}"]).write({f"seen_{side}": fields.Datetime.now()})

    def _say(self, side, text, shout=False):
        """Send it. Gives back the message, with `tidied` when something was taken out. `shout`: the same words go to everyone on the campaign."""
        self.ensure_one()
        text = "\n".join(line.rstrip() for line in (text or "").replace("\r", "").strip().split("\n"))[:LONGEST]
        if not text:
            raise UserError(_("Write something first."))
        if not self._talk(side)["open"]:
            raise UserError(_("This conversation is closed."))
        jobs, tidied = self.sudo()._mine().filtered(lambda b: b.state in ACCEPTED), False
        if side != "team" and not self.is_own:
            field = "client_price" if side == "brand" else "agreed_fee"
            sums = {v for v in jobs.mapped(field) + [sum(jobs.mapped(field))] if v}
            text, tidied = tidy(text, sums)
        message = self.env["kol.message"].sudo().create({
            "campaign_id": self.campaign_id.id, "partner_id": self.partner_id.id, "side": side, "user_id": self.env.user.id, "text": text, "tidied": tidied, "shout": shout, f"seen_{side}": fields.Datetime.now()})
        message.with_delay(priority=6, eta=300, description=f"Tell the other side about a message on {self.campaign_id.code}")._tell()
        return message


class KolCampaignTalk(models.Model):
    _inherit = "kol.campaign"

    message_talk_ids = fields.One2many("kol.message", "campaign_id")

    def _talks(self, side):
        """Creators whose words `side` hasn't read yet on this campaign: [(their booking, how many, the last one)]."""
        self.ensure_one()
        fresh = self.sudo().message_talk_ids.filtered(lambda m: m.side not in (side, "helper") and not m[f"seen_{side}"])
        found = []
        for creator, waiting in fresh.grouped("partner_id").items():
            booking = self.booking_ids.filtered(lambda b, p=creator: b.partner_id == p)[:1]
            if booking:
                found.append((booking, len(waiting), waiting.sorted("id")[-1:]))
        return sorted(found, key=lambda t: t[2].id)

    def _heard(self, stage=None):
        """Everybody the brand (or the team) can write to now, one booking for each. Only those on one stage when `stage` is given."""
        self.ensure_one()
        packs = self.booking_ids.filtered(lambda b: b.state in ACCEPTED and (not stage or b.stage_id == stage))._packs()
        return [pack[:1] for pack in packs if pack[:1]._talk("brand")["open"]]

    def _say_all(self, side, text, stage=None):
        """The same words to everyone, each in their own conversation, so every answer comes back to one place. Gives (how many got it, whether something was taken out)."""
        self.ensure_one()
        people = self._heard(stage)
        if not people:
            raise UserError(_("There's nobody to write to yet."))
        sent = [booking._say(side, text, shout=len(people) > 1) for booking in people]
        return len(sent), any(m.tidied for m in sent)

    @api.model
    def _team_talks(self):
        """Campaigns the team runs by hand where a creator waits for an answer."""
        return [("is_self_serve", "=", False), ("message_talk_ids", "any", [("side", "=", "creator"), ("seen_team", "=", False)])]
