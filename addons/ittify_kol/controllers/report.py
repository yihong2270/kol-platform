"""The client report: a live, read-only page per campaign, opened with a secret link. No login."""

from odoo import fields, http
from odoo.http import request
from odoo.tools import format_date

from .portal import compact

REPORT_STATES = ("running", "insights", "reporting", "done")


class KolClientReport(http.Controller):

    @http.route("/ittify/logo/on-dark.png", type="http", auth="public", sitemap=False)
    def logo_on_dark(self, **kw):
        """The company logo in the version made for dark backgrounds (the KOL portal's top bar)."""
        import base64
        company = request.env["res.company"].sudo().search([], limit=1, order="id")
        data = company.appbar_image if "appbar_image" in company._fields else False
        if not data:
            return request.redirect("/ittify_kol/static/img/logo_light.png")
        return request.make_response(base64.b64decode(data), headers=[
            ("Content-Type", "image/png"), ("Cache-Control", "public, max-age=3600")])

    @http.route("/report/<string:token>", type="http", auth="public", sitemap=False)
    def client_report(self, token, **kw):
        campaign = request.env["kol.campaign"].sudo().search([("report_token", "=", token)], limit=1) \
            if len(token) >= 20 else None
        if not campaign or campaign.state not in REPORT_STATES:
            raise request.not_found()
        env = request.env
        bookings = campaign.booking_ids.filtered(lambda b: b.state not in ("cancelled", "shortlisted", "proposed"))
        posts = bookings.post_ids.sorted("views", reverse=True)
        labels = dict(env["kol.post"]._fields["platform"].selection)
        formats = dict(env["kol.post"]._fields["content_format"].selection)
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
                "rate": rate(sum(subset.mapped("engagements")), platform_views),
            })
        creators = []
        for booking in bookings.sorted(lambda b: -sum(b.post_ids.mapped("views"))):
            creator_views = sum(booking.post_ids.mapped("views"))
            creator_eng = sum(booking.post_ids.mapped("engagements"))
            creators.append({
                "name": booking.partner_id.name,
                "handle": booking.account_id.handle.lstrip("@") if booking.account_id else "",
                "platform": labels.get(booking.account_id.platform, "") if booking.account_id else "",
                "followers": compact(booking.account_id.followers) if booking.account_id.followers else "",
                "posts": len(booking.post_ids), "views": compact(creator_views) if creator_views else "0",
                "engagements": compact(creator_eng) if creator_eng else "0", "rate": rate(creator_eng, creator_views),
            })
        last = max(posts.filtered("last_tracked").mapped("last_tracked"), default=False)
        cost = campaign.total_client
        return request.render("ittify_kol.client_report", {
            "campaign": campaign,
            "company": env.company.sudo(),
            "dates": " to ".join(format_date(env, d, date_format="d MMM y") for d in (campaign.start_date, campaign.end_date) if d),
            "is_final": campaign.state in ("reporting", "done"),
            "creator_count": len(bookings), "post_count": len(posts),
            "views": views, "views_text": f"{views:,}", "target": campaign.target_views,
            "target_percent": round(100.0 * views / campaign.target_views) if campaign.target_views else 0,
            "figures": [f for f in (
                ("Views", compact(views), "public counts"),
                ("Reach", compact(reach), "accounts reached, from creators' insights") if reach else None,
                ("Engagements", compact(engagements), "likes, comments, shares, saves"),
                ("Engagement rate", rate(engagements, views), "engagements per view"),
            ) if f],
            "costs": [
                ("Campaign cost", money(cost)),
                ("Cost per view", money(cost / views, 3) if views else "n/a"),
                ("Cost per engagement", money(cost / engagements, 2) if engagements else "n/a"),
            ] if campaign.report_show_cost and cost else [],
            "platforms": platforms, "creators": creators,
            "posts": [{
                "url": p.url, "creator": p.partner_id.name, "platform": labels.get(p.platform), "code": p.platform,
                "format": formats.get(p.content_format),
                "date": format_date(env, p.posted_on, date_format="d MMM") if p.posted_on else "",
                "views": compact(p.views) if p.views else "0", "likes": compact(p.likes), "comments": compact(p.comments),
                "shares": compact(p.shares), "saves": compact(p.saves),
            } for p in posts[:20]],
            "updated": format_date(env, (last or fields.Datetime.now()).date(), date_format="d MMM y"),
        }, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "private, max-age=300"})
