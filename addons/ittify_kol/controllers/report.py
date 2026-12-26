"""The client report: a live, read-only page per campaign, opened with a secret link. No login."""

import time

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_date

from ..models.guard import visitor
from ..models.reference import day_of
from ..services import makes, words
from .excel import client_safe
from .portal import compact

REPORT_STATES = ("running", "insights", "reporting", "done")
MOST_POSTS = 100


class KolClientReport(http.Controller):

    def _slow(self):
        request.env["kol.security.event"].sudo()._limit("secret links", 40, 60)

    def _lost(self):
        """A wrong link. A dozen of them is someone guessing."""
        log = request.env["kol.security.event"].sudo()
        if not log._hit("guess", visitor(), 12, 600):
            log._block("Guessed secret links")
        raise request.not_found()

    @http.route(["/instakol/logo.png", "/kolab/logo.png", "/ittify/logo/on-dark.png"], type="http", auth="public", sitemap=False)
    def logo_on_dark(self, **kw):
        """The company logo in the version made for dark backgrounds (the KOL portal's top bar)."""
        import base64
        company = request.env["res.company"].sudo().search([], limit=1, order="id")
        data = company.appbar_image if "appbar_image" in company._fields else False
        if not data:
            return request.redirect("/ittify_kol/static/img/logo.png")
        return request.make_response(base64.b64decode(data), headers=[
            ("Content-Type", "image/png"), ("Cache-Control", "public, max-age=3600")])

    @http.route("/shortlist/<string:token>", type="http", auth="public", methods=["GET", "POST"], sitemap=False)
    def client_shortlist(self, token, who="", note="", tick="", **kw):
        """The client's page of a campaign the team runs: who we propose, their numbers, what they'd deliver, the client price. It ticks who it wants. `tick`: whose own page it comes from, where it pressed "Tick Aisyah"."""
        self._slow()
        if request.env.user._kol_door() == "creator":  # it's for the client: what it pays stands there
            return request.redirect("/my/kol")
        campaign = request.env["kol.campaign"].sudo().search([("shortlist_token", "=", token)], limit=1) \
            if len(token) >= 20 else None
        if not campaign:
            self._lost()
        env, ticked, error = request.env, None, ""
        if request.httprequest.method == "POST":
            ticked = set(request.httprequest.form.getlist("yes")[:200])
            try:
                campaign._client_says(ticked, who, note)
                return request.redirect(f"/shortlist/{token}?answered={int(time.time())}")  # another address, or the browser shows the page it kept
            except UserError as exc:
                error = str(exc)
        labels = dict(env["kol.account"]._fields["platform"].selection)
        currency, asked = campaign.currency_id, campaign._client_asked()
        now = campaign._client_now() if asked else {}
        again = asked and campaign.client_answered_on and now["left"]  # somebody new, or another price, since its answer
        bookings = campaign._on_client_page().sorted(lambda b: (bool(again) and b not in again, -b.match_score, b.partner_id.name or ""))
        rows, pages = [], campaign._pages()
        for booking in bookings:
            partner = booking.partner_id
            accounts = partner.kol_account_ids.sorted("followers", reverse=True)
            key = campaign._client_key(booking) if asked else ""
            at = pages.get(partner, "")
            rows.append({
                "key": key, "open": booking.state in ("shortlisted", "proposed"), "cost": booking.client_price or 0,
                "said": booking.client_said == "yes", "yes": key in ticked if ticked is not None else booking.client_said == "yes" or bool(at) and at == tick, "fresh": again and booking in again,
                "name": partner.name, "at": at, "page": f"/shortlist/{token}/{at}" if at else "", "location": partner.kol_location or "",
                "approved": booking.state not in ("shortlisted", "proposed"),
                "accounts": [{"code": a.platform, "name": labels.get(a.platform), "handle": a._shown(instead=""),
                              "url": a.profile_url or "", "followers": compact(a.followers) if a.followers else "",
                              "views": compact(a.median_views) if a.median_views else "",
                              "rate": f"{a.engagement_rate:.1f}%" if a.engagement_rate else ""} for a in accounts[:3]],
                "niches": partner.kol_niche_ids.mapped("name"), "languages": partner.kol_language_ids.mapped("name"),
                "deliverables": booking.deliverables or "", "work": f"{booking.deliverables or ''}|{booking.posts_expected}",
                "price": f"{currency.symbol} {booking.client_price:,.0f}" if booking.client_price else "",
                "why": client_safe(booking.match_reason),
            })
        total, money = sum(bookings.mapped("client_price")), lambda amount: f"{currency.symbol} {amount:,.0f}"
        chosen, saved = ([r for r in rows if r[what] or not r["open"]] for what in ("yes", "said"))  # what is ticked now, and what it told us before
        return request.render("ittify_kol.client_shortlist", {
            "campaign": campaign, "company": env.company.sudo(), "rows": rows, "asked": asked, "error": error,
            "answered": asked and not error and not again and campaign.client_answered_on, "again": again, "chosen": len(chosen), "chosen_total": money(sum(r["cost"] for r in chosen)), "said": len(saved), "said_total": money(sum(r["cost"] for r in saved)), "symbol": currency.symbol,
            "who": who or campaign.client_answered_by or "", "note": note if ticked is not None else campaign.client_note or "",
            "dates": " to ".join(format_date(env, d, date_format="d MMM y") for d in (campaign.start_date, campaign.end_date) if d),
            "total": f"{currency.symbol} {total:,.0f}" if total else "",
            "decided": campaign.state not in ("draft", "proposed"),
        }, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, no-store" if asked else "private, max-age=120"})

    @staticmethod
    def _stages(campaign, bookings, rate):
        """Every stage next to the others. Their posts are all measured the same number of days after they went up, so a stage that ran first
        doesn't look better only because it has been up for longer."""
        found = campaign.stage_ids.filtered(lambda s: s.sold and not s.removed_on and s.make != "clip").sorted(lambda s: (s.start_date, s.id))  # a video the brand posts itself has no numbers here
        if len(found) < 2:
            return []
        rows = []
        for stage in found:
            here = bookings.filtered(lambda b, s=stage: b.stage_id == s)
            made = here.post_ids
            done = made.filtered("asked_on")
            views, eng = sum(done.mapped("at_views")), sum(done.mapped("at_engagements"))
            rows.append({
                "name": stage.name, "who": stage.group_id.name, "dates": campaign._dates_text(stage.start_date, stage.end_date), "made": makes.says(stage.make, stage.qty), "creators": len(here.partner_id),
                "posts": len(made), "owed": sum(here.mapped("posts_expected")), "after": stage.after_days, "counted": len(done), "views": views, "views_text": compact(views) if views else "0",
                "each": compact(round(views / len(done))) if done and views else "", "rate": rate(eng, views) if eng and views else ""})
        most = max((r["views"] for r in rows), default=0)
        for row in rows:
            row["share"] = round(100.0 * row["views"] / most) if most else 0
        return rows if any(r["posts"] for r in rows) else []

    @http.route("/report/<string:token>", type="http", auth="public", sitemap=False)
    def client_report(self, token, **kw):
        self._slow()
        Campaign = request.env["kol.campaign"].sudo().with_context(active_test=False)  # a practice report opens too
        campaign = Campaign.search([("report_token", "=", token)], limit=1) if len(token) >= 20 else None
        if not campaign or campaign.state not in REPORT_STATES:
            self._lost()
        env = request.env
        bookings = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined", "shortlisted", "proposed", "offered"))
        posts = bookings.post_ids.sorted("views", reverse=True)
        labels = dict(env["kol.post"]._fields["platform"].selection)
        views, reach = sum(posts.mapped("views")), sum(posts.mapped("reach"))
        engagements = sum(posts.mapped("engagements"))
        currency = campaign.currency_id

        def money(amount, digits=0):
            return f"{currency.symbol} {amount:,.{digits}f}"

        def rate(part, whole):
            return f"{100.0 * part / whole:.1f}%" if whole else "n/a"

        platforms = []
        for code in sorted(set(posts.mapped("platform")), key=lambda c: -sum(posts.filtered(lambda p: p.platform == c).mapped("views"))):
            subset = posts.filtered(lambda p: p.platform == code)
            platform_views = sum(subset.mapped("views"))
            platforms.append({
                "code": code, "name": labels.get(code, code), "posts": len(subset), "views": compact(platform_views),
                "share": round(100.0 * platform_views / views) if views else 0,
                "rate": rate(sum(subset.mapped("engagements")), platform_views) if platform_views and any(subset.mapped("engagements")) else "",
            })
        creators = []
        for pack in sorted(bookings._packs(), key=lambda p: -sum(p.post_ids.mapped("views"))):  # one row for each creator, however many stages
            creator_views, creator_eng = sum(pack.post_ids.mapped("views")), sum(pack.post_ids.mapped("engagements"))
            creators.append({
                "name": pack.partner_id.name,
                "accounts": [{"handle": a._shown(instead=""), "platform": labels.get(a.platform, "")} for a in pack.account_id],
                "followers": compact(max(pack.account_id.mapped("followers"))) if any(pack.account_id.mapped("followers")) else "",
                "posts": len(pack.post_ids), "views": compact(creator_views) if creator_views else "0",
                "engagements": compact(creator_eng) if creator_eng else "0", "rate": rate(creator_eng, creator_views),
            })
        stages, sold = self._stages(campaign, bookings, rate), campaign._picks()
        by_name = {r["name"]: r["sold"] for r in sold}
        for creator in creators:
            creator["sold"] = money(by_name[creator["name"]]) if by_name.get(creator["name"]) else "-"
        numbers = [(label, f) for label, f in (("Likes", "likes"), ("Comments", "comments"), ("Shares", "shares"), ("Saves", "saves")) if any(posts.mapped(f))]  # a column with nothing in it is left out
        last = max(posts.filtered("last_tracked").mapped("last_tracked"), default=False)
        cost, paid_for = campaign.total_client, campaign._counted().post_ids  # a company's own creators on a campaign it bought cost it something else
        cost_views = sum(paid_for.mapped("views"))
        return request.render("ittify_kol.client_report", {
            "campaign": campaign,
            "company": env.company.sudo(),
            "dates": " to ".join(format_date(env, d, date_format="d MMM y") for d in (campaign.start_date, campaign.end_date) if d),
            "is_final": campaign.state in ("reporting", "done"),
            "creator_count": len(posts.partner_id), "to_come": len(bookings.partner_id - posts.partner_id) if campaign.state == "running" else 0, "post_count": len(posts), "stages": stages, "numbers": numbers,
            "pile": words.pile(campaign._picture(), next((n for n in (9, 6, 4, 3, 2, 1) if len(posts) >= n), 0)),  # full rows only
            "views": views, "views_text": f"{views:,}", "target": campaign.target_views,
            "target_percent": round(100.0 * views / campaign.target_views) if campaign.target_views else 0,
            "figures": [f for f in (
                ("Reach", compact(reach), "accounts, from creators' insights") if reach else None,
                ("Engagements", compact(engagements), "likes, comments, shares, saves"),
                ("Engagement rate", rate(engagements, views), "for each view"),
                ("Sold", money(sum(by_name.values())), "with the creators' codes") if any(by_name.values()) else None,
                ("Cost per view", money(cost / cost_views, 3), money(cost) + " in all") if campaign.report_show_cost and cost and cost_views else None,
            ) if f],
            "platforms": platforms, "creators": [c for c in creators if c["posts"]], "with_sales": any(by_name.values()),
            "posts": [{
                "url": p.url, "creator": p.partner_id.name, "platform": labels.get(p.platform), "code": p.platform,
                "format": p._kind(), "stage": p.booking_id.stage_id.name or "",
                "date": format_date(env, p.posted_on, date_format="d MMM") if p.posted_on else "",
                "views": compact(p.views) if p.views else "-", **{f: compact(p[f]) if p[f] else "-" for _label, f in numbers},
            } for p in posts[:MOST_POSTS]], "more": max(0, len(posts) - MOST_POSTS),
            "updated": format_date(env, day_of(last or fields.Datetime.now()), date_format="d MMM y"),
        }, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=300"})
