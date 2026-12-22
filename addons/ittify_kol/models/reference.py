from odoo import fields, models

TIMEZONE = "Asia/Kuala_Lumpur"  # everyone here lives on Malaysian time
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
