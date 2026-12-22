from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from ..services import ai, notes

SIZES = {"nano": (0, 10_000), "micro": (10_000, 100_000), "mid": (100_000, 500_000), "macro": (500_000, 10 ** 12)}
ACTIVE_BOOKING = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")


def compact(number):
    number = number or 0
    for limit, suffix in ((1_000_000, "M"), (1_000, "K")):
        if number >= limit:
            value = number / limit
            return (f"{value:.0f}" if value >= 100 else f"{value:.1f}".rstrip("0").rstrip(".")) + suffix
    return str(int(number))


class KolExplore(models.AbstractModel):
    """Data for the Explore panel: search and compare the roster, see one KOL in depth, build a shortlist."""

    _name = "kol.explore"
    _description = "KOL explorer"

    def _check(self):
        if not self.env.user.has_group("ittify_kol.group_kol_staff"):
            raise AccessError(_("Explore is for campaign staff."))

    def _money(self, amount):
        return f"{self.env.company.currency_id.symbol} {amount:,.0f}"

    @api.model
    def options(self, campaign_id=None):
        self._check()
        env = self.env
        campaigns = env["kol.campaign"].search([("state", "in", ("draft", "proposed"))], order="id desc", limit=40)
        result = {
            "niches": [{"id": n.id, "name": n.name} for n in env["kol.niche"].search([])],
            "languages": [{"id": l.id, "name": l.name} for l in env["kol.language"].search([])],
            "platforms": [{"code": c, "name": n} for c, n in env["kol.account"]._fields["platform"]._description_selection(env)],
            "campaigns": [{"id": c.id, "name": c.display_name} for c in campaigns],
            "campaign": False,
        }
        if campaign_id:
            campaign = env["kol.campaign"].browse(campaign_id).exists()
            if campaign:
                result["campaign"] = {
                    "id": campaign.id, "name": campaign.display_name, "ranked": bool(campaign.match_cache),
                    "platforms": campaign.platform_ids.mapped("code"), "languages": campaign.language_ids.ids,
                    "niches": campaign.niche_ids.ids,
                    "brief": ", ".join(filter(None, [
                        ", ".join(campaign.platform_ids.mapped("name")), ", ".join(campaign.language_ids.mapped("name")),
                        ", ".join(campaign.niche_ids.mapped("name")), campaign.target_location])),
                }
        return result

    @api.model
    def search_kols(self, filters=None, campaign_id=None, limit=90):
        self._check()
        filters = filters or {}
        domain = [("is_kol", "=", True)]
        if filters.get("q"):
            q = filters["q"]
            domain += ["|", "|", ("name", "ilike", q), ("kol_account_ids.handle", "ilike", q), ("kol_location", "ilike", q)]
        if filters.get("platforms"):
            domain.append(("kol_account_ids.platform", "in", filters["platforms"]))
        if filters.get("niches"):
            domain.append(("kol_niche_ids", "in", filters["niches"]))
        if filters.get("languages"):
            domain.append(("kol_language_ids", "in", filters["languages"]))
        if filters.get("size") in SIZES:
            low, high = SIZES[filters["size"]]
            domain += [("kol_total_followers", ">=", low), ("kol_total_followers", "<", high)]
        if filters.get("stage") in ("prospect", "roster"):
            domain.append(("kol_stage", "=", filters["stage"]))
        if filters.get("reliable"):
            domain.append(("kol_reliability", "in", ("4", "5")))
        partners = self.env["res.partner"].search(domain, limit=600)
        campaign = self.env["kol.campaign"].browse(campaign_id).exists() if campaign_id else self.env["kol.campaign"]
        rows = [self._card(partner, campaign) for partner in partners]
        if filters.get("min_er"):
            rows = [r for r in rows if r["best_er"] >= float(filters["min_er"])]
        if filters.get("max_rate"):
            rows = [r for r in rows if not r["rate"] or r["rate"] <= float(filters["max_rate"])]
        keys = {
            "fit": lambda r: (-(r["fit"] or 0), -r["total_followers"]),
            "followers": lambda r: -r["total_followers"],
            "views": lambda r: -r["best_views"],
            "engagement": lambda r: -r["best_er"],
            "rate": lambda r: (r["rate"] or 10 ** 9),
            "value": lambda r: -(r["best_views"] / r["rate"] if r["rate"] else 0),
        }
        rows.sort(key=keys.get(filters.get("sort") or ("fit" if campaign else "followers"), keys["followers"]))
        return {"total": len(rows), "rows": rows[:limit]}

    def _card(self, partner, campaign):
        labels = dict(self.env["kol.account"]._fields["platform"]._description_selection(self.env))
        accounts = partner.kol_account_ids.sorted("followers", reverse=True)
        rates = partner.kol_rate_ids.sorted("price")
        cache = (campaign.match_cache or {}).get(str(partner.id), {}) if campaign else {}
        booking = campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state != "cancelled")[:1] \
            if campaign else self.env["kol.booking"]
        states = dict(self.env["kol.booking"]._fields["state"]._description_selection(self.env))
        return {
            "id": partner.id, "name": partner.name, "location": partner.kol_location or "",
            "avatar": f"/web/image/res.partner/{partner.id}/avatar_128",
            "reliability": int(partner.kol_reliability or 0),
            "niches": partner.kol_niche_ids.mapped("name"), "languages": partner.kol_language_ids.mapped("name"),
            "accounts": [{
                "platform": a.platform, "label": labels.get(a.platform), "handle": (a.handle or "").lstrip("@"),
                "url": a.profile_url or "", "followers": compact(a.followers), "views": compact(a.median_views),
                "er": round(a.engagement_rate or 0.0, 1), "error": bool(a.last_error),
            } for a in accounts],
            "total_followers": partner.kol_total_followers, "followers_text": compact(partner.kol_total_followers),
            "best_views": partner.kol_best_median_views, "views_text": compact(partner.kol_best_median_views),
            "best_er": max(accounts.mapped("engagement_rate") or [0.0]),
            "rate": rates[:1].price or 0.0, "rate_text": self._money(rates[:1].price) if rates else "",
            "campaigns": len(partner.kol_booking_ids.filtered(lambda b: b.state in ACTIVE_BOOKING)),
            "details": partner.kol_details_received, "prospect": partner.kol_stage == "prospect",
            "fit": cache.get("score"), "reason": cache.get("reason") or "", "concerns": cache.get("concerns") or "",
            "in_campaign": states.get(booking.state) if booking else False,
        }

    @api.model
    def detail(self, partner_id, campaign_id=None):
        self._check()
        partner = self.env["res.partner"].browse(partner_id).exists()
        if not partner or not partner.is_kol:
            return False
        campaign = self.env["kol.campaign"].browse(campaign_id).exists() if campaign_id else self.env["kol.campaign"]
        card = self._card(partner, campaign)
        env = self.env
        labels = dict(env["kol.account"]._fields["platform"]._description_selection(env))
        states = dict(env["kol.booking"]._fields["state"]._description_selection(env))
        main = partner.kol_account_ids.sorted("followers", reverse=True)[:1]
        snapshots = env["kol.metric.snapshot"].search(
            [("account_id", "=", main.id), ("followers", ">", 0)], order="captured_at desc", limit=24).sorted("captured_at")
        card.update({
            "bio": partner.kol_bio or "", "notes": partner.kol_notes or "",
            "phone": partner.phone or "", "email": partner.email or "",
            "manager": partner.kol_manager_id.name or "",
            "rates": [{"platform": labels.get(r.platform), "format": r.content_format or "", "price": self._money(r.price)}
                      for r in partner.kol_rate_ids],
            "history": [{
                "id": b.id, "campaign": b.campaign_id.name, "client": b.campaign_id.client_id.commercial_partner_id.name,
                "state": states.get(b.state), "fee": self._money(b.agreed_fee or b.proposed_rate),
                "views": compact(sum(b.post_ids.mapped("views"))),
            } for b in partner.kol_booking_ids.filtered(lambda b: b.state in ACTIVE_BOOKING)[:8]],
            "trend": [{"date": fields.Date.to_string(s.captured_at.date()), "followers": s.followers} for s in snapshots],
            "trend_account": f"{labels.get(main.platform)} @{(main.handle or '').lstrip('@')}" if main else "",
            "posts": [{
                "url": c.url or "", "date": fields.Date.to_string(c.posted_at.date()) if c.posted_at else "",
                "caption": (c.caption or "")[:140], "platform": labels.get(c.platform),
                "views": compact(c.views), "likes": compact(c.likes), "comments": compact(c.comments),
            } for c in partner.kol_content_ids[:6]],
            "captions": [c for c in (main.recent_captions or "").splitlines() if c.strip()][:4],
            "source": partner.kol_source or "", "invite_state": partner.kol_portal_state,
            "tracked": fields.Date.to_string(main.last_tracked.date()) if main.last_tracked else "",
        })
        return card

    @api.model
    def add_to_campaign(self, campaign_id, partner_ids):
        """Put the picked KOLs on the campaign sheet as a shortlist. Skips anyone already there."""
        self._check()
        campaign = self.env["kol.campaign"].browse(campaign_id).exists()
        if not campaign:
            return {"added": 0}
        campaign._require_state("draft", "proposed")
        Booking = self.env["kol.booking"]
        existing = campaign.booking_ids.filtered(lambda b: b.state != "cancelled").partner_id
        cache = campaign.match_cache or {}
        added = 0
        for partner in self.env["res.partner"].browse(partner_ids).exists().filtered("is_kol") - existing:
            rate = campaign._usual_rate(partner)
            hit = cache.get(str(partner.id), {})
            Booking.create({
                "campaign_id": campaign.id, "partner_id": partner.id, "account_id": campaign._main_account(partner).id,
                "proposed_rate": rate, "client_price": Booking._with_markup(rate) if rate else 0.0,
                "match_score": hit.get("score") or campaign._score(partner),
                "match_reason": hit.get("reason") or "", "match_concerns": hit.get("concerns") or "",
                "state": "shortlisted" if campaign.state == "draft" else "proposed",
            })
            added += 1
        return {"added": added, "campaign": campaign.display_name}


class KolCampaignRanking(models.Model):
    _inherit = "kol.campaign"

    match_cache = fields.Json("Ranking for this brief", copy=False,
                              help="Fit score and AI reason per KOL, kept so the Explore panel opens instantly.")

    def _rank_roster(self):
        """Score every KOL who passes the brief's hard filters; AI explains the top 50. Nothing is added to the sheet."""
        self.ensure_one()
        scored = sorted(((self._score(p), p) for p in self._filter_candidates()), key=lambda x: x[0], reverse=True)
        cache = {str(p.id): {"score": score} for score, p in scored}
        try:
            explained = ai.explain_matches(self.env, self._brief_text(), [
                self._candidate_profile(partner, score) for score, partner in scored[:50]]) if scored else {}
        except ai.AIError as exc:
            explained = {}
            notes.post(self, _("AI explanations unavailable: %s. Rule-based scores were used.", exc))
        for score, partner in scored[:50]:
            note = explained.get(partner.id, {})
            entry = cache[str(partner.id)]
            if isinstance(note.get("fit"), (int, float)):
                entry["score"] = round(0.6 * score + 0.4 * note["fit"], 1)
            entry["reason"] = note.get("reason") or ""
            entry["concerns"] = note.get("concerns") or ""
        self.match_cache = cache
        return len(scored)

    def action_match_roster(self):
        """Rank the roster for this brief, then open Explore so staff pick the shortlist themselves."""
        self.ensure_one()
        self._require_state("draft", "proposed")
        self._rank_roster()
        return self.action_explore()

    def action_explore(self):
        self.ensure_one()
        return {"type": "ir.actions.client", "tag": "ittify_kol.explore", "name": _("Pick KOLs: %s", self.name),
                "params": {"campaign_id": self.id}, "context": {"active_id": self.id}}
