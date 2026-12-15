"""WhatsApp Cloud API (Meta) for reminders. Email goes through Odoo's own mail server (Brevo SMTP)."""
import logging
import re

import requests

from . import config

_logger = logging.getLogger(__name__)


def normalise_phone(phone):
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):  # Malaysian local format 012-3456789
        digits = "60" + digits[1:]
    return digits or None


def send_whatsapp_template(env, phone, template, params, language=None):
    """Send an approved WhatsApp template. Returns True on success; logs and returns False otherwise."""
    token = config.get(env, "whatsapp_token")
    phone_id = config.get(env, "whatsapp_phone_number_id")
    to = normalise_phone(phone)
    if not (token and phone_id and to):
        return False
    version = config.get(env, "whatsapp_graph_version")
    body = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": language or config.get(env, "whatsapp_template_language")},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": str(p)} for p in params],
            }],
        },
    }
    try:
        resp = requests.post(
            f"https://graph.facebook.com/{version}/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json=body,
            timeout=30,
        )
        if resp.status_code != 200:
            _logger.warning("WhatsApp send failed %s: %s", resp.status_code, resp.text[:300])
            return False
        return True
    except requests.RequestException as exc:
        _logger.warning("WhatsApp send error: %s", exc)
        return False
