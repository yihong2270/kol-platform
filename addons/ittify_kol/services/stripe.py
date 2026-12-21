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
    pass


def _key(env):
    key = config.get(env, "stripe_secret_key")
    if not key:
        raise StripeError("Online payment isn't switched on yet: set STRIPE_SECRET_KEY.")
    return key


def _request(env, method, path, data=None):
    url = config.get(env, "stripe_api_base").rstrip("/") + path
    try:
        resp = requests.request(method, url, data=data, auth=(_key(env), ""), timeout=30)
    except requests.RequestException as exc:
        raise StripeError(f"Stripe could not be reached: {exc}") from exc
    body = resp.json() if resp.content else {}
    if resp.status_code >= 300:
        raise StripeError((body.get("error") or {}).get("message") or f"Stripe error {resp.status_code}")
    return body


def enabled(env):
    return bool(config.get(env, "stripe_secret_key"))


def create_checkout(env, *, amount, currency, name, description, email, success_url, cancel_url, metadata):
    data = {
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
    return _request(env, "GET", f"/v1/checkout/sessions/{session_id}")


def refund(env, payment_intent, amount, reason_note):
    return _request(env, "POST", "/v1/refunds", {
        "payment_intent": payment_intent, "amount": int(round(amount * 100)),
        "metadata[note]": reason_note[:450],
    })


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
