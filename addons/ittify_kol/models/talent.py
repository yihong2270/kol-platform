"""Finding creators who aren't on the roster yet: search the platforms, keep the ones worth talking to as prospects."""
import json
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, platforms

# What people here call each niche. Used when Claude isn't connected to think of better words.
WORDS = {
    "Beauty": ("beauty malaysia", "kecantikan", "美妆博主 马来西亚"), "Fashion": ("fashion malaysia", "ootd malaysia", "穿搭 马来西亚"),
    "Food": ("food malaysia", "makan sedap", "马来西亚美食"), "Parenting": ("mommy malaysia", "ibu anak", "马来西亚妈妈"),
    "Fitness": ("fitness malaysia", "gym malaysia", "健身 马来西亚"), "Travel": ("travel malaysia", "jalan jalan malaysia", "马来西亚旅游"),
    "Tech": ("tech review malaysia", "gadget malaysia", "马来西亚 数码"), "Lifestyle": ("lifestyle malaysia", "vlog malaysia", "马来西亚生活"),
    "Gaming": ("gamer malaysia", "gaming malaysia", "马来西亚 游戏"), "Finance": ("kewangan malaysia", "personal finance malaysia", "马来西亚 理财"),
    "Automotive": ("kereta malaysia", "car review malaysia", "马来西亚 汽车"), "Home and living": ("deko rumah", "home decor malaysia", "马来西亚 家居"),
}


class KolTalentSearch(models.Model):
    """One search and its answer, kept a day: asking again costs nothing."""

    _name = "kol.talent.search"
    _description = "Talent search"
    _order = "id desc"

    platform = fields.Char(required=True, index=True)
    words = fields.Char(required=True, index=True)
    answer = fields.Text()
    total = fields.Integer()

    @api.model
    def _look(self, platform, words, minimum=0):
        """[(profile dict, partner already on file or empty)], biggest first."""
        words = " ".join((words or "").split())[:80].lower()
        if len(words) < 2:
            raise UserError(_("Type what they post about, for example \"makan johor\"."))
        if not platforms.can_search(self.env, platform):
            raise UserError(_("%s search isn't connected yet.", dict(self.env["kol.account"]._fields["platform"].selection).get(platform, platform)))
        kept = self.search([("platform", "=", platform), ("words", "=", words), ("create_date", ">", fields.Datetime.now() - timedelta(days=1))], limit=1)
        if not kept:
            try:
                rows = platforms.search_talent(self.env, platform, words)
            except platforms.PlatformError as exc:
                raise UserError(str(exc)) from exc
            kept = self.create({"platform": platform, "words": words, "answer": json.dumps(rows), "total": len(rows)})
        rows = [r for r in json.loads(kept.answer or "[]") if not minimum or not r["followers"] or r["followers"] >= minimum]
        known = {a.handle.lstrip("@").lower(): a.partner_id for a in self.env["kol.account"].with_context(active_test=False).search(
            [("platform", "=", platform), ("handle", "in", [r["handle"] for r in rows] + [f"@{r['handle']}" for r in rows])])}
        return [(r, known.get(r["handle"].lower(), self.env["res.partner"])) for r in rows]

    @api.model
    def _add(self, row, source):
        """Keep someone as a prospect, and read their numbers."""
        Account = self.env["kol.account"]
        if Account.with_context(active_test=False).search_count([("platform", "=", row["platform"]), ("handle", "=ilike", row["handle"])]):
            return self.env["res.partner"]
        partner = self.env["res.partner"].create({
            "name": row["name"] or row["handle"], "is_kol": True, "kol_stage": "prospect", "kol_source": source[:120], "kol_bio": row.get("bio") or False})
        account = Account.create({"partner_id": partner.id, "platform": row["platform"], "handle": row["handle"], "external_id": row.get("external_id") or False,
                                  "profile_url": row.get("url") or False, "followers": row.get("followers") or 0})
        account.with_delay(priority=10, description=f"First read of {row['handle']}")._track()
        return partner

    @api.model
    def _words_for(self, campaign):
        """Search words for a brief: Claude's if it's connected, otherwise what each niche is called here."""
        if config.get(self.env, "anthropic_api_key"):
            try:
                words = ai.search_words(self.env, campaign._brief_text())
                if words:
                    return words[:6]
            except ai.AIError:
                pass
        words = [w for niche in campaign.niche_ids.mapped("name") for w in WORDS.get(niche, (f"{niche} malaysia",))]
        return words[:6] or [f"{(campaign.product_name or campaign.name).lower()} malaysia"[:60]]

    @api.model
    def _cron_scout(self):
        """Each night, for briefs nobody fits: look for people and leave the best as prospects for staff to contact."""
        for campaign in self.env["kol.campaign"].search([("plan_waiting", "=", True), ("only_first", "=", False), ("state", "=", "draft")], limit=10):
            added = 0
            for platform in campaign.platform_ids.mapped("code"):
                if not platforms.can_search(self.env, platform):
                    continue
                for words in self._words_for(campaign)[:2]:
                    try:
                        found = self._look(platform, words, 3000)
                    except UserError:
                        continue
                    for row, known in found[:5]:
                        if not known and added < 12:
                            added += bool(self._add(row, f"Found for {campaign.name}"))
            self.env.cr.commit()
        self.search([("create_date", "<", fields.Datetime.now() - timedelta(days=30))]).unlink()
