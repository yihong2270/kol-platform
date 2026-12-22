"""Encrypts IC numbers before they reach the database, so a leaked backup doesn't leak them. Key: DATA_KEY."""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

MARK = "enc1:"


def _box():
    key = os.environ.get("DATA_KEY", "").strip()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest())) if key else None


def ready():
    return bool(_box())


def lock(text):
    box = _box()
    return MARK + box.encrypt(text.encode()).decode() if box and text else text


def unlock(stored):
    if not stored or not stored.startswith(MARK):
        return stored
    box = _box()
    try:
        return box.decrypt(stored[len(MARK):].encode()).decode() if box else ""
    except InvalidToken:
        return ""
