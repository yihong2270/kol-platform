"""Browsers keep files under /static for a week. This puts a version in their address, so a new logo or script shows at once.

In a page template write:  t-attf-src="/ittify_kol/static/img/logo.svg?v=#{static_v}"
"""
import hashlib
from pathlib import Path

from odoo import models

from ..services import config

_STATIC = Path(__file__).resolve().parents[1] / "static"


def _version():
    digest = hashlib.sha1()
    for path in sorted([*(_STATIC / "img").glob("**/*.*"), *(_STATIC / "src/portal").glob("*.js")]):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()[:8]


STATIC_VERSION = _version()


class IrQweb(models.AbstractModel):
    _inherit = "ir.qweb"

    def _prepare_environment(self, values):
        values.setdefault("static_v", STATIC_VERSION)
        values.setdefault("contact", config.contact(self.env))
        return super()._prepare_environment(values)
