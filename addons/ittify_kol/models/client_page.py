"""The client of a campaign the team runs has no login. It answers on the page behind its secret link (`/shortlist/<token>`): it ticks who it wants, and the team confirms."""
from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import hmac

from ..services import notes

OPEN = ("shortlisted", "proposed")  # nobody has said yes to them yet
SEEN = ("client_price", "deliverables", "posts_expected")  # what the client's answer is about


class KolCampaign(models.Model):
    _inherit = "kol.campaign"

    client_answered_on = fields.Datetime("The client answered on", copy=False, readonly=True)
    client_answered_by = fields.Char("Who answered for the client", copy=False, readonly=True)
    client_note = fields.Text("What the client wrote", copy=False, readonly=True)

    def _client_asked(self):
        """The client can answer on its page now: the list was sent, and nothing is confirmed."""
        return self.state == "proposed" and not self.is_self_serve and not self.is_own

    def _client_now(self):
        """Where its answer stands: who it wants, who it still has to answer about (new, or not what it said yes or no to any more), and who can't be on its page yet without a price."""
        here = self.booking_ids.filtered(lambda b: b.state in OPEN)
        return {"yes": self.booking_ids.filtered(lambda b: b.state == "approved") | here.filtered(lambda b: b.client_said == "yes"),
                "left": here.filtered(lambda b: b.client_price and not b.client_said), "bare": here.filtered(lambda b: not b.client_price)}

    def _on_client_page(self):
        """Who stands on it: everybody who is proposed or booked. While it's asked, only those with a price."""
        self.ensure_one()
        here = self.booking_ids - self._client_now()["bare"] if self._client_asked() else self.booking_ids
        return here.filtered(lambda b: b.state not in ("cancelled", "declined"))

    def _client_key(self, booking):
        """What stands for a creator in the form. Never a record number."""
        return hmac(self.env(su=True), "kol-client", f"{self.id}-{booking.id}")[:24]

    def _client_says(self, keys, who, note=""):
        """Who the client ticked. It can answer again until the team confirms, and nobody is booked by it."""
        self.ensure_one()
        who, note = " ".join((who or "").split())[:80], (note or "").replace("\r", "").strip()[:1000]
        if not self._client_asked():
            raise UserError(_("These creators are confirmed already. Write to us if something should change."))
        here = self.booking_ids.filtered(lambda b: b.state in OPEN and b.client_price)
        wanted = here.filtered(lambda b: self._client_key(b) in keys)
        if not wanted and not note:
            raise UserError(_("Tick who you want, or write what you're looking for instead."))
        if not who:
            raise UserError(_("Type your name, so we know who answered."))
        wanted.client_said = "yes"
        (here - wanted).client_said = "no"
        self.write({"client_answered_on": fields.Datetime.now(), "client_answered_by": who, "client_note": note})
        name = lambda jobs: ", ".join(jobs.partner_id.mapped("name")) or _("nobody")
        notes.post(self, _("The client answered on its page. Yes: %(yes)s. No: %(no)s.", yes=name(wanted), no=name(here - wanted)))

    def action_propose(self):
        """The page is ready the moment the list is, so its link can go to the client. Nobody stands on it without a price."""
        bare = self.filtered(lambda c: not c.is_self_serve and not c.is_own).booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.client_price)
        if bare:
            raise UserError(_("Type a fee and a price for %s first: the client reads the price.", ", ".join(bare.partner_id.mapped("name"))))
        result = super().action_propose()
        for campaign in self.filtered(lambda c: c._client_asked()):
            if not campaign.shortlist_token:
                campaign.action_open_shortlist()
            campaign._on_client_page().partner_id._page_ready()
        return result

    def action_client_approved(self):
        """What the client ticked is as good as pressing Approve on those rows."""
        for campaign in self.filtered("client_answered_on"):
            campaign.booking_ids.filtered(lambda b: b.state in OPEN and b.client_said == "yes").action_client_approve()
        return super().action_client_approved()


class KolBooking(models.Model):
    _inherit = "kol.booking"

    client_said = fields.Selection([("yes", "Yes"), ("no", "No")], "The client said", copy=False, readonly=True)

    def write(self, vals):
        """An answer is to what stood on the page. Another price or other work, and it's asked again."""
        if vals.keys() & set(SEEN) and "client_said" not in vals:
            again = self.filtered(lambda b: b.client_said and b.state in OPEN and any((b[f] or 0) != (vals[f] or 0) for f in SEEN if f in vals))
            if again:
                super(KolBooking, again).write({"client_said": False})
        return super().write(vals)
