from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from ..services import ai, config, notes
from .reference import day_of

SIZES = {"nano": (0, 10_000), "micro": (10_000, 100_000), "mid": (100_000, 500_000), "macro": (500_000, 10 ** 12)}
ACTIVE_BOOKING = ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")
KEEP = 600  # creators remembered for a brief; the rest scored too low to be picked
# What each sort goes by, worked out in the database for everyone and not just the page.
ORDER = {
    "newest": "SELECT id, id FROM res_partner WHERE id = ANY(%s)",
    "followers": "SELECT id, kol_total_followers FROM res_partner WHERE id = ANY(%s)",
    "views": "SELECT id, kol_best_median_views FROM res_partner WHERE id = ANY(%s)",
    "engagement": "SELECT partner_id, MAX(engagement_rate) FROM kol_account WHERE active AND partner_id = ANY(%s) GROUP BY partner_id",
    "rate": "SELECT partner_id, -MIN(price) FROM kol_rate WHERE price > 0 AND partner_id = ANY(%s) GROUP BY partner_id",
    "value": "SELECT p.id, p.kol_best_median_views / MIN(r.price) FROM res_partner p JOIN kol_rate r ON r.partner_id = p.id AND r.price > 0 WHERE p.id = ANY(%s) GROUP BY p.id",
}
FLAGS = {"niches": [("kol_niche_pending", "=", True)], "details": [("kol_details_received", "=", False)], "errors": [("kol_account_ids.last_error", "!=", False)],
         "applied": [("kol_application", "=", "new")], "wished": [("kol_stage", "=", "prospect"), ("kol_wish_ids.state", "=", "asking")],
         "followups": lambda: [("kol_stage", "=", "prospect"), ("kol_approach_ids", "any", [("state", "=", "sent"), ("how", "!=", "email"), ("again_at", "=", False), ("sent_at", "<", fields.Datetime.now() - timedelta(days=3))])]}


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
            q = filters["q"].lstrip("@")
            domain += ["|", "|", "|", ("name", "ilike", q), ("kol_account_ids.handle", "ilike", q), ("kol_location", "ilike", q), ("email", "ilike", q if "@" in q else f"{q}@")]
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
        if filters.get("min_er"):
            domain.append(("kol_account_ids.engagement_rate", ">=", float(filters["min_er"])))
        if filters.get("max_rate"):
            domain += ["|", ("kol_rate_ids", "=", False), ("kol_rate_ids.price", "<=", float(filters["max_rate"]))]
        flag = FLAGS.get(filters.get("flag"), [])
        domain += flag() if callable(flag) else flag
        campaign = self.env["kol.campaign"].browse(campaign_id).exists() if campaign_id else self.env["kol.campaign"]
        cache = (campaign.match_cache or {}) if campaign else {}
        ids = self.env["res.partner"].search(domain).ids
        sort = filters.get("sort") or ("fit" if campaign else "newest" if filters.get("stage") == "prospect" or filters.get("flag") == "applied" else "followers")
        self.env.flush_all()
        self.env.cr.execute(ORDER.get(sort, ORDER["followers"]), (ids,))
        weight = dict(self.env.cr.fetchall())
        if sort == "fit":
            ids.sort(key=lambda i: (-((cache.get(str(i)) or {}).get("score") or 0), -(weight.get(i) or 0)))
        else:
            ids.sort(key=lambda i: (weight.get(i) is None, -(weight.get(i) or 0)))
        page = self.env["res.partner"].browse(ids[:limit])
        return {"total": len(ids), "rows": [self._card(partner, campaign, cache) for partner in page]}

    def _card(self, partner, campaign, cache=None):
        labels = dict(self.env["kol.account"]._fields["platform"]._description_selection(self.env))
        accounts = partner.kol_account_ids.sorted("followers", reverse=True)
        rates = partner.kol_rate_ids.sorted("price")
        hit = ((cache if cache is not None else campaign.match_cache or {}) if campaign else {}).get(str(partner.id)) or {}
        booking = campaign.booking_ids.filtered(lambda b: b.partner_id == partner and b.state != "cancelled")[:1] \
            if campaign else self.env["kol.booking"]
        states = dict(self.env["kol.booking"]._fields["state"]._description_selection(self.env))
        return {
            "id": partner.id, "name": partner.name, "location": partner.kol_location or "",
            "avatar": f"/web/image/res.partner/{partner.id}/avatar_128",
            "reliability": int(partner.kol_reliability or 0),
            "niches": partner.kol_niche_ids.mapped("name"), "languages": partner.kol_language_ids.mapped("name"),
            "accounts": [{
                "platform": a.platform, "label": labels.get(a.platform), "handle": a._shown(),
                "url": a.profile_url or "", "followers": compact(a.followers), "views": compact(a.median_views),
                "er": round(a.engagement_rate or 0.0, 1), "error": bool(a.last_error),
            } for a in accounts],
            "total_followers": partner.kol_total_followers, "followers_text": compact(partner.kol_total_followers),
            "best_views": partner.kol_best_median_views, "views_text": compact(partner.kol_best_median_views),
            "best_er": max(accounts.mapped("engagement_rate") or [0.0]),
            "rate": rates[:1].price or 0.0, "rate_text": self._money(rates[:1].price) if rates else "",
            "campaigns": len(partner.kol_booking_ids.filtered(lambda b: b.state in ACTIVE_BOOKING).campaign_id),
            "details": partner.kol_details_received, "prospect": partner.kol_stage == "prospect",
            "fit": hit.get("score"), "reason": hit.get("reason") or "", "concerns": hit.get("concerns") or "",
            "in_campaign": states.get(booking.state) if booking else False, **self._reach_card(partner),
        }

    def _reach_card(self, partner):
        """For somebody who isn't here yet: whether we wrote to them, and how they can be reached."""
        if partner.kol_stage != "prospect":
            return {"reached": "", "reach_by": "", "reach_mail": False}
        last, ways = partner.kol_approach_ids[:1], [w for w in partner._ways() if w["how"] in ("email", "whatsapp")] if partner._may_write() else []
        labels = {"email": _("Email"), "whatsapp": "WhatsApp"}
        return {"reached": last.state or "", "reach_by": ", ".join(dict.fromkeys(labels[w["how"]] for w in ways)), "reach_mail": any(w["how"] == "email" for w in ways) and not last}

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
                "id": pack[:1].id, "campaign_id": pack.campaign_id.id, "campaign": pack.campaign_id.name, "client": pack.campaign_id.client_id.commercial_partner_id.name,
                "state": states.get(pack._next_job().state), "fee": self._money(sum(b.agreed_fee or b.proposed_rate for b in pack)),
                "views": compact(sum(pack.post_ids.mapped("views"))),
            } for pack in partner.kol_booking_ids.filtered(lambda b: b.state in ACTIVE_BOOKING)._packs()[:8]],
            "trend": [{"date": fields.Date.to_string(day_of(s.captured_at)), "followers": s.followers} for s in snapshots],
            "trend_account": f"{labels.get(main.platform)} {main._shown('@', '')}".strip() if main else "",
            "posts": [{
                "url": c.url or "", "date": fields.Date.to_string(day_of(c.posted_at)) if c.posted_at else "",
                "caption": (c.caption or "")[:140], "platform": labels.get(c.platform),
                "views": compact(c.views), "likes": compact(c.likes), "comments": compact(c.comments),
            } for c in partner.kol_content_ids[:6]],
            "captions": [c for c in (main.recent_captions or "").splitlines() if c.strip()][:4],
            "source": partner.kol_source or "", "invite_state": partner.kol_portal_state,
            "tracked": fields.Date.to_string(day_of(main.last_tracked)) if main.last_tracked else "",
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
            rate = campaign._with_ads(campaign._usual_rate(partner))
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

    match_cache = fields.Json("Ranking for this brief", copy=False, prefetch=False,
                              help="Fit score and AI reason per KOL, kept so the Explore panel opens instantly.")
    explain_asked = fields.Datetime(copy=False, help="When Claude was last asked to read this brief in the background.")

    @staticmethod
    def _blend(hit):
        """The rule score, moved by Claude's opinion when there is one."""
        return round(0.6 * hit["rule"] + 0.4 * hit["fit"], 1) if isinstance(hit.get("fit"), (int, float)) else hit["rule"]

    def _rank_roster(self, explain=True):
        """Score everyone who passes the brief's hard filters. What Claude already said about someone is kept, because the brief is the same."""
        self.ensure_one()
        known, cache = self.match_cache or {}, {}
        for partner in self._filter_candidates():
            hit = {k: v for k, v in (known.get(str(partner.id)) or {}).items() if k in ("fit", "reason", "concerns")}
            hit["rule"] = self._score(partner)
            hit["score"] = self._blend(hit)
            cache[str(partner.id)] = hit
        best = sorted(cache.items(), key=lambda c: -c[1]["score"])
        asked = {str(p.id) for p in self.sudo().pitch_ids.partner_id if self._hears(p)}  # never forgotten, whatever their score
        best = best[:KEEP] + [c for c in best[KEEP:] if c[0] in asked]
        self.match_cache = dict(best)
        if explain:
            self._explain([int(k) for k, _hit in best[:50]])
        return len(cache)

    def _explain(self, ids):
        """Claude says how well each of these fits and why. Without a key, or when it fails, the rule scores stand."""
        self.ensure_one()
        cache = self.match_cache or {}
        people = self.env["res.partner"].browse([i for i in ids if str(i) in cache and "fit" not in cache[str(i)]])
        if not people or not config.get(self.env, "anthropic_api_key") or self.env.context.get("kol_no_ai"):
            return False
        try:
            said = ai.explain_matches(self.env, self._brief_text(), [self._candidate_profile(p, cache[str(p.id)]["score"]) for p in people])
        except ai.AIError as exc:
            notes.post(self, _("AI explanations unavailable: %s. Rule-based scores were used.", exc))
            return False
        for partner in people:
            note, hit = said.get(partner.id) or {}, cache[str(partner.id)]
            hit.update(fit=note["fit"] if isinstance(note.get("fit"), (int, float)) else None, reason=note.get("reason") or "", concerns=note.get("concerns") or "")
            hit["score"] = self._blend(hit)
        self.match_cache = cache
        return True

    def _explain_soon(self):
        """Let Claude read the brief in the background, so nobody waits for the page."""
        self.ensure_one()
        if config.get(self.env, "anthropic_api_key") and not self.env.context.get("kol_no_ai"):
            self.explain_asked = fields.Datetime.now()
            self.sudo().with_delay(priority=4, description=f"Claude reads {self.display_name}")._rank_roster()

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
