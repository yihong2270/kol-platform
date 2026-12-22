"""Cloudflare Turnstile: tells people from scripts on sign-in and sign-up forms. Off until both keys are set."""
import logging

import requests

from . import config

_logger = logging.getLogger(__name__)
VERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def site_key(env):
    return config.get(env, "turnstile_site_key") if config.get(env, "turnstile_secret_key") else ""


def passed(env, form, ip):
    """True when the visitor's token is good, or when Turnstile isn't set up. If Cloudflare can't be reached, let people in:
    the rate limits still apply."""
    secret = config.get(env, "turnstile_secret_key")
    if not secret or not config.get(env, "turnstile_site_key"):
        return True
    token = (form.get("cf-turnstile-response") or "").strip()
    if not token or len(token) > 2048:
        return False
    try:
        answer = requests.post(config.get(env, "turnstile_verify_url") or VERIFY, timeout=8,
                               data={"secret": secret, "response": token, "remoteip": ip}).json()
    except (requests.RequestException, ValueError) as exc:
        _logger.warning("Turnstile could not be reached: %s", exc)
        return True
    if not answer.get("success") and "invalid-input-secret" in (answer.get("error-codes") or []):
        _logger.error("Turnstile secret is wrong: visitors are let through until it is fixed.")
        return True
    return bool(answer.get("success"))
