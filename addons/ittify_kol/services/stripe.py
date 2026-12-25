"""Stripe Checkout over its HTTPS API: no SDK needed.

Brands pay the whole campaign up front in MYR (card, FPX or whatever the Stripe account has switched on).
Money for creators who decline and can't be replaced is refunded to the same payment.
"""
import hashlib
import hmac
import time

import requests

from . import config


class StripeError(Exception):
    """`answered` is True when Stripe itself said no, and False when we don't know what happened. `gone`: it has never heard of it."""

    def __init__(self, message, answered=False, gone=False):
        super().__init__(message)
        self.answered, self.gone = answered, gone


def _key(env):
    key = config.get(env, "stripe_secret_key")
    if not key:
        raise StripeError("Online payment isn't switched on yet: set STRIPE_SECRET_KEY.")
    return key


def _request(env, method, path, data=None, key=""):
    """One call. `key` marks a call that must not happen twice: Stripe answers a repeat with the first result."""
    url = config.get(env, "stripe_api_base").rstrip("/") + path
    secret = _key(env)
    try:
        resp = requests.request(method, url, data=data, auth=(secret, ""), timeout=30, headers={"Idempotency-Key": key} if key else None)
        body = resp.json() if resp.content else {}
    except (requests.RequestException, ValueError) as exc:
        raise StripeError(f"Stripe could not be reached: {type(exc).__name__}") from exc
    if resp.status_code >= 300:
        raise StripeError((body.get("error") or {}).get("message") or f"Stripe error {resp.status_code}", answered=resp.status_code < 500 and resp.status_code != 429,
                          gone=resp.status_code == 404)
    return body


def enabled(env):
    return bool(config.get(env, "stripe_secret_key"))


def create_checkout(env, *, amount, currency, name, description, email, success_url, cancel_url, metadata, hours=3):
    data = {
        "expires_at": int(time.time()) + hours * 3600,
        "mode": "payment",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "customer_email": email or "",
        "line_items[0][quantity]": 1,
        "line_items[0][price_data][currency]": currency.lower(),
        "line_items[0][price_data][unit_amount]": int(round(amount * 100)),
        "line_items[0][price_data][product_data][name]": name[:250],
        "line_items[0][price_data][product_data][description]": (description or name)[:500],
        "payment_intent_data[description]": name[:250],
    }
    for key, value in metadata.items():
        data[f"metadata[{key}]"] = str(value)
        data[f"payment_intent_data[metadata][{key}]"] = str(value)
    return _request(env, "POST", "/v1/checkout/sessions", data)


def get_checkout(env, session_id):
    """A payment page as it stands. Empty when Stripe doesn't know it: opened with another key, like the test one before the real one."""
    try:
        return _request(env, "GET", f"/v1/checkout/sessions/{session_id}")
    except StripeError as exc:
        if exc.gone:
            return {}
        raise


def expire_checkout(env, session_id):
    """Close a payment page that is still open. Stripe refuses when it was paid or has run out."""
    return _request(env, "POST", f"/v1/checkout/sessions/{session_id}/expire")


def refund(env, payment_intent, amount, reason_note, key):
    return _request(env, "POST", "/v1/refunds", {
        "payment_intent": payment_intent, "amount": int(round(amount * 100)),
        "metadata[note]": reason_note[:450],
    }, key=key)


EVENTS = ("checkout.session.completed", "checkout.session.async_payment_succeeded", "checkout.session.async_payment_failed",
          "charge.dispute.created", "charge.dispute.closed", "charge.refunded", "refund.failed")


def check(env, address):
    """For the connection test: whether the key takes real money, and whether Stripe will tell us about payments."""
    live = _request(env, "GET", "/v1/balance").get("livemode")
    ours = [h for h in _request(env, "GET", "/v1/webhook_endpoints?limit=100").get("data") or [] if (h.get("url") or "").rstrip("/") == address]
    if not ours:
        return "part", f"The key is right, but Stripe can't tell us about payments yet: add a webhook to {address}"
    missing = [e for e in EVENTS if not any("*" in h.get("enabled_events", []) or e in h.get("enabled_events", []) for h in ours if h.get("status") == "enabled")]
    if missing:
        return "part", f"The key is right, but the webhook doesn't send {', '.join(missing)}."
    if not live:
        return "part", "It works, with a test key: no real money moves. Put in the live key before you open."
    return "ok", "It takes real money, and the webhook sends everything we need."


def verify_webhook(env, payload, header, tolerance=300):
    """Check Stripe's signature on a webhook call. Returns True only for a genuine, recent event."""
    secret = config.get(env, "stripe_webhook_secret")
    if not secret or not header:
        return False
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    signatures = [v for k, v in (p.split("=", 1) for p in header.split(",") if "=" in p) if k == "v1"]
    try:
        stamp = int(parts.get("t", "0"))
    except ValueError:
        return False
    if abs(time.time() - stamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)
