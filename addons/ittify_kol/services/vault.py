"""Encrypts IC numbers, and pictures of ICs and faces, before they reach the database or the disk, so a leaked backup doesn't leak them. Key: DATA_KEY."""
import base64
import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MARK, SEALED = "enc1:", b"IKP1"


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


def _key(what):
    """A key of its own for each purpose, all from DATA_KEY."""
    key = os.environ.get("DATA_KEY", "").strip()
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=f"instakol {what}".encode()).derive(key.encode()) if key else None


def seal(data, belongs):
    """Encrypt a picture. `belongs` says whose it is and which one: a file that is put in another's place doesn't open."""
    key = _key("pictures")
    if not key:
        raise ValueError("DATA_KEY isn't set, so no picture of an IC or a face can be kept.")
    nonce = os.urandom(12)
    return SEALED + nonce + AESGCM(key).encrypt(nonce, data, belongs.encode())


def unseal(stored, belongs):
    """The picture, or nothing when the key or its place is another."""
    key = _key("pictures")
    if not key or not stored or not stored.startswith(SEALED):
        return b""
    try:
        return AESGCM(key).decrypt(stored[4:16], stored[16:], belongs.encode())
    except InvalidTag:
        return b""


def same(text):
    """A mark that is the same for the same number and says nothing about it: to find an IC that is used twice."""
    key = _key("same number")
    digits = "".join(c for c in (text or "").upper() if c.isalnum())
    return hmac.new(key, digits.encode(), hashlib.sha256).hexdigest()[:32] if key and digits else False
