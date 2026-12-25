import pytz

from odoo import fields, models

TIMEZONE = "Asia/Kuala_Lumpur"  # everyone here lives on Malaysian time
LANGUAGES = (("en_US", "EN"), ("ms_MY", "BM"), ("zh_CN", "中文"))  # what creators can read our pages in. Brands and the team have English


def day_of(moment):
    """The day it was in Malaysia. A moment is kept in UTC, where it's still yesterday until 8 in the morning."""
    return pytz.utc.localize(moment).astimezone(pytz.timezone(TIMEZONE)).date() if moment else None


PLATFORMS = [
    ("instagram", "Instagram"),
    ("tiktok", "TikTok"),
    ("youtube", "YouTube"),
    ("facebook", "Facebook"),
    ("xhs", "XiaoHongShu"),
]


class KolNiche(models.Model):
    _name = "kol.niche"
    _description = "KOL niche"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [("name_unique", "unique(name)", "This niche already exists.")]


class KolLanguage(models.Model):
    _name = "kol.language"
    _description = "Content language"
    _order = "name"

    name = fields.Char(required=True)
    code = fields.Char()

    _sql_constraints = [("name_unique", "unique(name)", "This language already exists.")]


class KolPlatform(models.Model):
    _name = "kol.platform"
    _description = "Social platform"
    _order = "sequence, name"

    name = fields.Char(required=True)
    code = fields.Selection(PLATFORMS, required=True)
    sequence = fields.Integer(default=10)

    _sql_constraints = [("code_unique", "unique(code)", "This platform already exists.")]
