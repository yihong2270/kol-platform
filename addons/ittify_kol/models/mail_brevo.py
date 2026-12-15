"""Send email through Brevo's HTTPS API when a key is set.

Some hosts (Railway's Hobby plan among them) block outgoing SMTP. The API goes over ordinary HTTPS, so portal
invites and reminders still get out. Set BREVO_API_KEY (and EMAIL_FROM, a sender verified in Brevo) on the host,
or the same values in KOL > Configuration > Settings. Without a key, Odoo's normal SMTP sending is used.
"""
import base64
import logging
import os
from email.utils import getaddresses, parseaddr

import requests

from odoo import api, models
from odoo.addons.base.models.ir_mail_server import MailDeliveryException

_logger = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class _NoSmtpSession:
    """Stands in for the SMTP connection Odoo opens before sending; the API needs none."""
    from_filter = False
    smtp_from = False

    def quit(self):
        return None

    close = quit


class IrMailServer(models.Model):
    _inherit = "ir.mail_server"

    @api.model
    def _brevo_key(self):
        params = self.env["ir.config_parameter"].sudo()
        return (params.get_param("ittify_kol.brevo_api_key") or os.environ.get("BREVO_API_KEY") or "").strip()

    @api.model
    def _brevo_sender(self):
        params = self.env["ir.config_parameter"].sudo()
        return (params.get_param("ittify_kol.email_from") or os.environ.get("EMAIL_FROM") or "").strip()

    def connect(self, *args, **kwargs):
        if self._brevo_key() and not self.env.registry.in_test_mode():
            return _NoSmtpSession()
        return super().connect(*args, **kwargs)

    @api.model
    def send_email(self, message, *args, **kwargs):
        key = self._brevo_key()
        if not key or self.env.registry.in_test_mode():
            return super().send_email(message, *args, **kwargs)
        name, address = parseaddr(message.get("From", ""))
        sender = self._brevo_sender() or address
        payload = {
            "sender": {"email": sender, "name": self.env.company.sudo().name if name in ("", "OdooBot") else name},
            "to": [{"email": a, **({"name": n} if n else {})} for n, a in getaddresses(message.get_all("To", [])) if a],
            "subject": message.get("Subject", ""),
        }
        if not payload["to"]:
            raise MailDeliveryException("No recipient")
        for header, field in (("Cc", "cc"), ("Bcc", "bcc")):
            people = [{"email": a} for _n, a in getaddresses(message.get_all(header, [])) if a]
            if people:
                payload[field] = people
        reply_to = parseaddr(message.get("Reply-To", ""))[1]
        if reply_to:
            payload["replyTo"] = {"email": reply_to}
        html = message.get_body(preferencelist=("html",))
        text = message.get_body(preferencelist=("plain",))
        if html is not None:
            payload["htmlContent"] = html.get_content()
        if text is not None or html is None:
            payload["textContent"] = text.get_content() if text is not None else ""
        attachments = [{"name": part.get_filename() or "attachment",
                        "content": base64.b64encode(part.get_payload(decode=True) or b"").decode()}
                       for part in message.iter_attachments()]
        if attachments:
            payload["attachment"] = attachments
        try:
            response = requests.post(BREVO_URL, json=payload, headers={"api-key": key}, timeout=30)
        except requests.RequestException as exc:
            raise MailDeliveryException(f"Brevo could not be reached: {exc}") from exc
        if response.status_code >= 300:
            raise MailDeliveryException(f"Brevo refused the email ({response.status_code}): {response.text[:300]}")
        _logger.info("Email to %s sent through Brevo", ", ".join(p["email"] for p in payload["to"]))
        return message.get("Message-Id")
