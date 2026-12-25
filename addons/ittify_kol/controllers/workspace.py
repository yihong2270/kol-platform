"""A company's own creators, at /brand/creators: upload the list they keep, track it, invite people, run campaigns with them.

Every route takes the company from the signed-in user (_brand) and only opens records that belong to it.
"""
import json
from datetime import timedelta
from urllib.parse import quote, urlencode

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.layout import between
from ..models.life import DELIVERY
from ..models.reference import day_of
from ..services import config, sheet_reader, words
from ..services import links as link_reader
from ..services.roster_csv import as_date, number, unread
from . import steps
from .brand import EMAIL, PLATFORM_NAMES, BrandChannel, _brand, ints
from .excel import _Book, _filename

MAX_SHEET = 8 * 1024 * 1024
SORTS = [("followers", "Followers"), ("growth", "30 days"), ("views", "Views"), ("likes", "Likes"), ("comments", "Comments"), ("shares", "Shares"),
         ("saves", "Saves"), ("engagement", "Engagement")]
FIELD_LABELS = [("name", "Name"), ("handle", "Profile link or handle"), ("instagram", "Instagram"), ("tiktok", "TikTok"), ("youtube", "YouTube"), ("facebook", "Facebook"),
                ("xhs", "XiaoHongShu"), ("followers", "Followers"), ("views", "Usual views"), ("er", "Engagement"), ("fee", "Fee"), ("email", "Email"), ("phone", "Phone"),
                ("niche", "Niche"), ("location", "City"), ("language", "Language"), ("tags", "Tag"), ("note", "Note"), ("skip", "Leave out")]
LINK_STATES = {"listed": "Not invited", "invited": "Invited", "joined": "Joined"}


def whatsapp(phone, text):
    digits = "".join(c for c in (phone or "") if c.isdecimal())
    if digits.startswith("0"):
        digits = "6" + digits
    return f"https://wa.me/{digits if len(digits) > 8 else ''}?text={quote(text)}"


class Workspace(BrandChannel):

    def _links(self):
        return request.env["kol.brand.creator"].sudo()

    def _mine(self, ids):
        """Only this company's own entries, whatever ids were sent."""
        brand = _brand()
        return self._links().search([("id", "in", ids), ("brand_id", "=", brand.id)]) if brand and ids else self._links()

    def _back(self, url, message="", error=""):
        extra = {k: v for k, v in (("message", message), ("error", error)) if v}
        path, _h, anchor = url.partition("#")
        return request.redirect(path + (("&" if "?" in path else "?") + urlencode(extra) if extra else "") + (f"#{anchor}" if anchor else ""))

    # ------------------------------------------------------------ the list

    @http.route("/brand/creators", type="http", auth="user")
    def creators(self, q="", platform="", tag="", state="", sort="followers", **kw):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        Link = self._links()
        platform = platform if platform in PLATFORM_NAMES else ""
        rows = Link._board(brand, q[:60], platform, tag[:40], state, sort)
        everyone = Link.search([("brand_id", "=", brand.id)])
        accounts = request.env["kol.account"].sudo().with_context(active_test=False).browse([a.id for r in rows for a in r["accounts"]])
        fields_of = {"growth": "growth_30d", "views": "median_views", "likes": "avg_likes", "comments": "avg_comments", "shares": "avg_shares", "saves": "avg_saves", "engagement": "engagement_rate"}
        known = [s for s in SORTS if s[0] not in fields_of or any(accounts.mapped(fields_of[s[0]]))]  # a column nobody has a number for is left out
        tags = sorted({t for link in everyone for t in link._tag_list()}, key=str.lower)[:20]
        keep = {"q": q, "platform": platform, "tag": tag, "state": state}
        return self._render("ittify_kol.brand_creators", {
            "lists": request.env["kol.roster"]._of(brand), "has_worked": bool(request.env["kol.roster"]._worked_with(brand, request.env.user)),
            "rows": rows, "total": len(everyone), "trends": Link._trends(accounts), "sorts": known, "known": {s[0] for s in known}, "sort": sort, "q": q, "platform": platform, "tag": tag, "state": state,
            "tags": tags, "link_states": LINK_STATES, "room": Link._room(brand), "limit": config.get_int(request.env, "brand_track_limit", 300),
            "sheets": request.env["kol.brand.sheet"].sudo().search([("brand_id", "=", brand.id), ("state", "=", "check")], limit=3),
            "url": lambda **change: "/brand/creators?" + urlencode({k: v for k, v in {**keep, "sort": sort, **change}.items() if v}),
            "count": {s: len(everyone.filtered(lambda l: l.state == s)) for s in LINK_STATES}, "reading": len(accounts.filtered(lambda a: not a.last_tracked and a.platform != "facebook")),
            "used": {p: len([1 for link in everyone if p in link.with_context(active_test=False).account_ids.mapped("platform")]) for p in PLATFORM_NAMES}})

    @http.route("/brand/creators.xlsx", type="http", auth="user")
    def creators_excel(self, **kw):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("downloads", 30, 3600, f"user{request.env.uid}")
        x = _Book()
        sheet = x.book.add_worksheet("Creators")
        heads = [("Creator", 26), ("Platform", 13), ("Handle", 24), ("Followers", 12), ("30 days %", 10), ("Views a post", 12), ("Likes", 10), ("Comments", 11), ("Shares", 10),
                 ("Saves", 10), ("Engagement %", 12), ("Last post", 13), ("Your fee", 12), ("Email", 26), ("Phone", 16), ("Tags", 20), ("Note", 40), ("Status", 13)]
        x.table(sheet, 0, heads)
        line = 1
        for row in self._links()._board(brand):
            link = row["link"]
            for a in row["accounts"] or [None]:
                values = [(link.name, x.cell)] + ([
                    (PLATFORM_NAMES.get(a.platform), x.cell), (a.handle.lstrip("@"), x.text), (a.followers, x.int), (a.growth_30d, x.money), (a.median_views, x.int), (a.avg_likes, x.int),
                    (a.avg_comments, x.int), (a.avg_shares, x.int), (a.avg_saves, x.int), (a.engagement_rate, x.money), (day_of(a.last_post_at) or "", x.date)]
                    if a else [("", x.cell)] * 11) + [
                    (link.fee or "", x.money), (link.email or "", x.cell), (link.phone or "", x.text), (link.tags or "", x.cell), (link.note or "", x.cell), (LINK_STATES[link.state], x.cell)]
                for col, (value, look) in enumerate(values):
                    sheet.write(line, col, value, look)
                line += 1
        return x.response(_filename(f"{brand.name} creators") + ".xlsx")

    # ------------------------------------------------------------ uploading a list

    @http.route("/brand/creators/upload", type="http", auth="user", methods=["POST"])
    def upload(self, sheet=None, **kw):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("list uploads", 20, 3600, f"brand{brand.id}")
        if not sheet or not getattr(sheet, "filename", ""):
            return self._back("/brand/creators", error=_("Choose an Excel or CSV file first."))
        data = sheet.read(MAX_SHEET + 1)
        if len(data) > MAX_SHEET:
            return self._back("/brand/creators", error=_("That file is over 8 MB. Remove pictures from it, or save it as CSV."))
        try:
            opened = request.env["kol.brand.sheet"].sudo()._open(brand, sheet.filename, data)
        except sheet_reader.SheetError as exc:
            return self._back("/brand/creators", error=str(exc))
        return request.redirect(f"/brand/creators/import/{opened.id}")

    @http.route("/brand/creators/import/<int:sheet_id>", type="http", auth="user", methods=["GET", "POST"])
    def check_sheet(self, sheet_id, action="", **post):
        brand = _brand()
        opened = request.env["kol.brand.sheet"].sudo().search([("id", "=", sheet_id), ("brand_id", "=", brand.id if brand else 0), ("state", "=", "check")], limit=1)
        if not opened:
            return request.redirect("/brand/creators")
        if request.httprequest.method == "POST":
            if action == "cancel":
                opened.unlink()
                return self._back("/brand/creators", message=_("List thrown away. Nothing was added."))
            tables = json.loads(opened.tables)
            opened.mapping = json.dumps([[post.get(f"c_{t}_{c}") if post.get(f"c_{t}_{c}") in sheet_reader.FIELDS else "skip" for c in range(len(table["columns"]))]
                                         for t, table in enumerate(tables)])
            if action == "add":
                room = self._links()._room(brand)
                added = opened._add_all()
                message = _("%s creators added. We're reading their numbers now, which takes a few minutes.", added)
                if opened.known:
                    message = _("%(new)s creators added, %(old)s were already on your list. We're reading their numbers now.", new=added, old=opened.known)
                if added and added >= room:
                    message += " " + _("Your list is full.")
                return self._back("/brand/creators", message=message)
            return request.redirect(f"/brand/creators/import/{opened.id}")
        tables, mapping, found, skipped = opened._read()
        return self._render("ittify_kol.brand_sheet", {
            "sheet": opened, "tables": [{**t, "fields": mapping[i], "sample": t["rows"][:4], "count": len(t["rows"])} for i, t in enumerate(tables)], "labels": FIELD_LABELS,
            "found": found[:8], "total": len(found), "skipped": skipped, "accounts": sum(len(p["accounts"]) for p in found), "room": self._links()._room(brand),
            "names": PLATFORM_NAMES})

    @http.route("/brand/creators/add", type="http", auth="user", methods=["POST"])
    def add(self, links="", **kw):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        request.env["kol.security.event"].sudo()._limit("adding creators", 60, 3600, f"brand{brand.id}")
        Link, added, bad = self._links(), 0, 0
        for _text, found in link_reader.profiles((links or "").splitlines()[:50]):
            if not found:
                bad += 1
            elif Link._room(brand):
                added += Link._put(brand, {"name": found[1], "accounts": [found], "followers": {}, "views": {}}, "Added by hand")[1]
        if not added:
            return self._back("/brand/creators", error=_("Paste full links to profile pages.") if bad else _("They're already on your list, or your list is full."))
        return self._back("/brand/creators", message=_("%s added. We're reading their numbers now.", added))

    # ------------------------------------------------------------ several at once

    @http.route("/brand/creators/do", type="http", auth="user", methods=["POST"])
    def creators_do(self, action="", **post):
        links = self._mine(ints(request.httprequest.form.getlist("pick")))
        campaign = self._campaign((ints([post.get("campaign")]) or [0])[0]) if post.get("campaign") else None
        here = f"/brand/c/{campaign.id}" if campaign else "/brand/creators"
        if not links:
            return self._back(here, error=_("Tick at least one creator."))
        if action == "campaign":
            return request.redirect("/brand/own/new?k=" + ",".join(map(str, links.ids[:200])))
        if action == "invite" and request.env.user._kol_must_confirm():
            return self._back(here, error=_("Confirm your own email first. We sent a link to %s.", request.env.user.login))
        if action == "invite":
            request.env["kol.security.event"].sudo()._limit("invitations", 10, 3600, f"brand{_brand().id}")
            ready = links.filtered(lambda l: l.email and l.state != "joined" and (not l.mailed_at or l.mailed_at < fields.Datetime.now() - timedelta(days=2)))[:100]
            sent = ready._mail_invite()
            if not request.env["res.users"]._kol_mail_on():
                return self._back(here, error=_("We can't send emails right now. Open a creator to copy their link instead."))
            if not sent:
                return self._back(here, error=_("None of them has an email we can write to today. Open a creator to copy their link instead."))
            left = len(links) - sent  # no address, written to already, or over today's limit
            return self._back(here, message=_("%s invited by email.", sent) + (" " + _("%s weren't emailed: no address, invited already, or today's limit. Send them their link.", left) if left else ""))
        if action == "remove":
            busy = request.env["kol.booking"].sudo().search([("partner_id", "in", links.partner_id.ids), ("is_own", "=", True), ("campaign_id.state", "in", ("approved", "running", "insights")),
                                                             ("campaign_id.client_id.commercial_partner_id", "=", _brand().id), ("state", "not in", ("cancelled", "declined"))]).partner_id
            gone = links.filtered(lambda l: l.partner_id not in busy)
            count = len(gone)
            gone.unlink()
            return self._back("/brand/creators", message=_("%s taken off your list.", count) + (" " + _("The rest are in a campaign.") if busy else ""))
        return request.redirect("/brand/creators")

    # ------------------------------------------------------------ one creator

    @http.route("/brand/creators/<int:link_id>", type="http", auth="user", methods=["GET", "POST"])
    def creator(self, link_id, action="", **post):
        link = self._mine([link_id])
        if not link:
            return request.redirect("/brand/creators")
        here = f"/brand/creators/{link.id}"
        if request.httprequest.method == "POST":
            if action == "save":
                email = (post.get("email") or "").strip().lower()[:120]
                if email and not EMAIL.match(email):
                    return self._back(here, error=_("That email doesn't look right."))
                link.write({"name": (post.get("name") or link.name).strip()[:80] or link.name, "email": email, "phone": (post.get("phone") or "").strip()[:40],
                            "fee": min(max(number(post.get("fee")), 0), 10_000_000), "tags": (post.get("tags") or "").strip()[:200], "note": (post.get("note") or "").strip()[:2000]})
                return self._back(here, message=_("Saved."))
            if action == "invited":
                link._invited()
                return self._back(here, message=_("Marked as invited."))
            if action == "mail" and request.env.user._kol_must_confirm():
                return self._back(here, error=_("Confirm your own email first. We sent a link to %s.", request.env.user.login))
            if action == "mail":
                request.env["kol.security.event"].sudo()._limit("invitations", 30, 3600, f"brand{_brand().id}")
                if link.mailed_at and link.mailed_at > fields.Datetime.now() - timedelta(hours=20):
                    return self._back(here, error=_("You emailed them less than a day ago."))
                if not link.email:
                    return self._back(here, error=_("Add their email first."))
                if not request.env["res.users"]._kol_mail_on():
                    return self._back(here, error=_("We can't send emails right now. Copy their link and send it yourself."))
                return self._back(here, message=_("Invitation sent to %s.", link.email)) if link._mail_invite() else self._back(here, error=_("That's all the invitations for today. Copy their link and send it yourself."))
            if action == "account":
                found = next((page for _text, page in link_reader.profiles([post.get("link") or ""])), None)
                if not found:
                    return self._back(here, error=_("Paste a full link to a profile page."))
                hit = request.env["kol.account"].sudo().with_context(active_test=False).search([("platform", "=", found[0]), ("handle", "=ilike", found[1])], limit=1)
                if hit and hit.partner_id != link.partner_id and not hit.partner_id.kol_sample:
                    link.account_ids = [(4, hit.id)]
                elif not hit:
                    self._links()._put(_brand(), {"name": link.name, "accounts": [(a.platform, a.handle.lstrip("@"), False, "") for a in link.account_ids[:1]] + [found], "followers": {}, "views": {}})
                return self._back(here, message=_("Account added."))
        accounts = link.with_context(active_test=False).account_ids
        bookings = request.env["kol.booking"].sudo().search([("partner_id", "=", link.partner_id.id), ("is_own", "=", True),
                                                             ("campaign_id.client_id.commercial_partner_id", "=", _brand().id)], order="id desc")
        url = link._invite_url()
        text = _("Hi %(name)s, %(brand)s would like to work with you. Join us on InstaKOL here: %(url)s", name=words.first_name(link.name), brand=_brand().name, url=url)
        return self._render("ittify_kol.brand_creator", {
            "link": link, "stories": [a._story() for a in accounts], "bookings": [{"b": pack._next_job(), "fee": sum(b.agreed_fee or b.proposed_rate for b in pack)} for pack in bookings._packs()], "invite": url, "wa": whatsapp(link.phone, text), "link_states": LINK_STATES,
            "booking_label": self._own_label})

    # ------------------------------------------------------------ campaigns with their own creators

    @http.route("/brand/own/new", type="http", auth="user", methods=["GET", "POST"])
    def own_new(self, k="", **post):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        today = fields.Date.context_today(request.env.user)
        Link = self._links()
        everyone = Link.search([("brand_id", "=", brand.id)], order="name")
        errors = []
        form = request.httprequest.form
        picked = ints(form.getlist("pick")) if request.httprequest.method == "POST" else ints(k.split(","))
        if post.get("list") and not picked:  # everyone on one of its lists who is its own
            people = request.env["kol.roster"]._of(brand).filtered(lambda r: str(r.id) == post["list"]).partner_ids
            picked = everyone.filtered(lambda l: l.partner_id in people).ids
        if request.httprequest.method == "POST":
            start, end = as_date(post.get("start_date")), as_date(post.get("end_date"))
            product = (post.get("product") or "").strip()
            if not product:
                errors.append(_("Give the campaign a name."))
            if len((post.get("description") or "").strip()) < 20:
                errors.append(_("Write a short brief. Your creators read it before they say yes."))
            if not start or not end or end < start:
                errors.append(steps.on(1, _("Choose a first and last post date.")))
            elif end < today:
                errors.append(steps.on(1, _("The last post date has passed.")))
            links = everyone.filtered(lambda l: l.id in picked)
            if not links:
                errors.append(steps.on(2, _("Tick at least one creator.")))
            house = self._for_house(post, errors)
            if not errors:
                request.env["kol.security.event"].sudo()._limit("new campaigns", 40, 86400, f"brand{brand.id}")
                values = {
                    "name": product[:80], "product_name": product[:120], "product_url": link_reader.web(post.get("product_url")) or False,
                    **self._brief_extra(post, post.get("delivery") if post.get("delivery") in dict(DELIVERY) else "none"), **request.env["kol.campaign"].sudo()._ad_choice(post.get("ads"), own=True), **request.env["kol.campaign"].sudo()._deal_choice(post, own=True),
                    "brief": post["description"].strip()[:4000], "start_date": start, "end_date": end,
                    "own_deliverables": (post.get("deliverables") or "").strip()[:120] or _("1 post"), "own_posts": int(min(max(number(post.get("posts")), 1), 20)),
                }
                campaign = request.env["kol.campaign"].sudo()._own_start(brand, request.env.user.partner_id.sudo(), house._into(values) if house else values, links, {link.id: number(post.get(f"fee_{link.id}")) for link in links}, self._drawn(post), between(post.get("after"), 1, 30, 7) if self._drawn(post) == "once" else 0, bool(post.get("draft")), self._own_like(post))
                if campaign.designing:
                    return request.redirect(f"/brand/c/{campaign.id}/calendar")
                waiting = len(links.filtered(lambda l: l.state != "joined"))
                return self._back(f"/brand/c/{campaign.id}", message=_("Campaign made. %s of them still need an invitation.", waiting) if waiting else _("Campaign made. Your creators have the offer now."))
        elif like := self._own_like(post):  # the same again, with the same people for the same fees
            jobs = like.booking_ids.filtered(lambda b: b.state not in ("declined", "cancelled"))
            again, once = everyone.filtered(lambda l: l.partner_id in jobs.partner_id), like._one_stage()
            picked = again.ids
            post = {**self._like_form(like), "deliverables": like.own_deliverables or "", "posts": like.own_posts or 1}
            for link in again:
                job = jobs.filtered(lambda b, p=link.partner_id: b.partner_id == p)[:1]
                post[f"fee_{link.id}"] = f"{job.client_price / (1 if once else job.stage_id.qty or 1):,.0f}"
        return self._render("ittify_kol.brand_own_new", {
            "errors": errors, "st_at": steps.first(errors), "form": post, "deliveries": DELIVERY, "everyone": everyone, "picked": picked, "link_states": LINK_STATES, "today": fields.Date.to_string(today),
            **self._house_choices(), "shapes": self._shape_cards(own=True), "drawn": self._drawn(post) if self._drawn(post) not in ("live", "clip") else "launch", **self._deal_choices(own=True)})

    def _own_like(self, post):
        like = self._like(post)
        return like if like and like.is_own else None

    @staticmethod
    def _own_label(booking, link=None):
        """Where one creator is with one job, in the company's words."""
        if booking.own_paid_on:
            return _("Paid by you")
        if booking.state == "proposed":
            return _("Joined") if link and link.state == "joined" else _("Invited") if link and link.state == "invited" else _("Not invited yet")
        now = booking._draft_now() if booking.state == "approved" else ""
        if booking.handed_on:
            return _("You have it")
        if now in ("none", "sent", "change") and (booking.partner_id.user_ids or booking._is_clip()):
            return {"none": _("Video to come") if booking._is_clip() else _("Draft to come"), "sent": _("Video to answer") if booking._is_clip() else _("Draft to answer"), "change": _("Making your change")}[now]
        if booking.state == "approved" and booking.stage_id and booking.stage_id._begun() and not booking.post_ids:
            return _("Post to come")
        return {"offered": _("Reading your offer"), "approved": _("Agreed"), "posted": _("Posted"), "insights_due": _("Results coming in"), "insights_ok": _("Finished"),
                "paid": _("Paid by you"), "declined": _("Said no"), "cancelled": _("Taken off")}.get(booking.state, booking.state)

    def _own_rows(self, campaign):
        """One row for each creator, with everything they do on it."""
        brand, going, soon = _brand(), campaign.state in ("approved", "running", "insights"), fields.Date.context_today(campaign) + timedelta(days=2)
        links = {link.partner_id.id: link for link in self._links().search([("brand_id", "=", brand.id), ("partner_id", "in", campaign.booking_ids.partner_id.ids)])}
        rows = []
        for pack in campaign.booking_ids.filtered(lambda b: b.state != "cancelled").sorted("id")._packs():
            here, link = pack.filtered(lambda b: b.state != "declined"), links.get(pack.partner_id.id)
            jobs = [{"b": b, "stage": b.stage_id.name or "", "label": self._own_label(b, link), "fee": b.agreed_fee if b.fee_locked else b.proposed_rate, "views": sum(b.post_ids.mapped("views")),
                     "when": campaign._dates_text(b._from(), b._by()) if b.stage_id else "", "made": b._you_make(), "open": going and b.state not in ("declined", "paid"),
                     "clip": b._is_clip() and b.state == "approved", "room": not b._is_clip() and len(b.post_ids) < (max(b.posts_expected, 1) if b.stage_id and b.partner_id.user_ids else 20) and (not b.stage_id or b._from() <= soon)} for b in pack]
            show, same = here._next_job() or pack[:1], len({j["label"] for j in jobs}) == 1
            rows.append({
                "id": pack[:1].id, "jobs": jobs, "alone": len(pack) == 1, "link": link, "name": link.name if link else pack.partner_id.name, "accounts": here.account_id or pack.account_id, "out": not here,
                "label": self._own_label(show, link) if same or not here else "", "ok": show.state in ("approved", "posted", "insights_ok", "paid"), "no": next((b.decline_reason for b in pack if b.decline_reason), ""),
                "talk": pack[:1]._talk("brand") if here else None, "joined": bool(link and link.state == "joined"), "wait": bool(here.filtered(lambda b: b.state == "proposed")), "fee": sum(j["fee"] for j in jobs if j["b"] in here),
                "paid": sum(j["fee"] for j in jobs if j["b"].own_paid_on), "posted": bool(here.post_ids),
                "views": sum(pack.post_ids.mapped("views")), "likes": sum(pack.post_ids.mapped("likes")), "comments": sum(pack.post_ids.mapped("comments")),
                "ship": self._parcel(pack[:1]._parcel_booking()) if going else None, "may_agree": going and bool(here.filtered(lambda b: b.state in ("proposed", "offered"))),
                "may_drop": bool(here) and not here.post_ids and not here.filtered(lambda b: b.state not in ("proposed", "offered", "approved")) and (going or campaign.state == "draft")})
        return sorted(rows, key=lambda r: (r["out"], r["id"]))

    def _own_page(self, campaign):
        rows, draft = self._own_rows(campaign), campaign.state == "draft"
        live = [r for r in rows if not r["out"]]
        report = False
        if campaign.post_ids and not draft:
            campaign._ensure_report_token()
            report = f"/report/{campaign.report_token}"
        on = campaign.booking_ids.filtered(lambda b: b.state != "cancelled").partner_id
        return self._render("ittify_kol.brand_own", {
            "campaign": campaign, "talks": campaign._talks("brand"), "ads": self._ads(campaign), "agreements": campaign.agreement_ids.sorted("id"), "delivery": dict(DELIVERY).get(campaign.delivery), "rows": rows, "stage": 0 if draft else 1 if campaign.state == "approved" else 2 if campaign.state == "running" else 3,
            "stages": (_("Set up"), _("Creators agree"), _("Live"), _("Results")), "draft": draft, "one": campaign._one_stage(), "board": campaign._board(live=not draft), "drafts": [] if draft else self._drafts(campaign), "clips": self._clips(campaign),
            "stage_rows": [] if draft else self._stage_rows(campaign), "plan_rows": self._plan_rows(campaign) if draft else [], "extra": None, "may_add": campaign._may_add(), "groups": campaign.group_ids.filtered("is_own"),
            "report": report, "fees": sum(r["fee"] for r in live), "paid": sum(r["paid"] for r in live), "posted": len([r for r in live if r["posted"]]), "live": live,
            "views": sum(r["views"] for r in live), "uninvited": [r for r in live if r["wait"] and not r["joined"]],
            "to_mail": [r["link"].id for r in live if r["wait"] and r["link"] and r["link"].email and not r["joined"] and not r["link"].mailed_at],
            "open_fees": (draft or campaign.state in ("approved", "running")) and any(not j["b"].fee_locked and j["b"].state in ("proposed", "offered") for r in live for j in r["jobs"]),
            "more": self._links().search([("brand_id", "=", _brand().id), ("partner_id", "not in", on.ids)], order="name", limit=300), "editable": campaign.state in ("approved", "running")})

    @staticmethod
    def _own_fees(campaign, post):
        """Every button on the list sends the whole list, so a fee that was typed is kept whichever one is pressed."""
        for one in campaign.booking_ids.filtered(lambda b: not b.fee_locked and b.state in ("proposed", "offered") and f"fee_{b.id}" in post):
            fee = min(max(number(post[f"fee_{one.id}"]), 0), 10_000_000)
            if fee != one.proposed_rate:
                one.write({"proposed_rate": fee, "client_price": fee})

    @http.route("/brand/c/<int:campaign_id>/own", type="http", auth="user", methods=["POST"])
    def own_do(self, campaign_id, action="", url="", **post):
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign.is_own:
            return request.redirect("/brand")
        here = f"/brand/c/{campaign.id}"
        verb, _sep, target = action.partition(":")
        booking = campaign.booking_ids.filtered(lambda b: str(b.id) == target)
        try:
            if unread(post, "fee_"):
                raise UserError(_('"%s" doesn\'t work here. Type a number, like 1,200.', unread(post, "fee_")))
            self._own_fees(campaign, post)
            if verb == "add":
                links = self._mine(ints(request.httprequest.form.getlist("pick")))
                if not links:
                    raise UserError(_("Tick at least one creator."))
                if campaign.state not in ("approved", "running"):
                    raise UserError(_("This campaign is over."))
                group = campaign.group_ids.filtered(lambda g: g.is_own and str(g.id) == post.get("group"))
                return self._back(here, message=_("%s added.", len(campaign._own_add(links, {}, group or None))))
            if verb == "end" and campaign.state == "running":
                if campaign.group_ids:
                    campaign._own_end()
                else:
                    campaign.end_date = fields.Date.context_today(campaign)
                    campaign.action_end()
                return self._back(here, message=_("Campaign ended. Results are coming in."))
            if verb == "unpost":
                campaign.post_ids.filtered(lambda p: str(p.id) == target)._take_off()
                return self._back(here, message=_("Link removed."))
            if verb == "save":  # every link that was typed, at once. The fees are saved above
                typed = campaign.booking_ids.filtered(lambda b: (post.get(f"url_{b.id}") or "").strip())
                for one in typed:
                    one._brand_post(post[f"url_{one.id}"])
                return self._back(here, message=_("Post added. Its numbers show up in a minute.") if typed else _("Fees saved."))
            if not booking:
                return request.redirect(here)
            if verb == "ship":
                booking._parcel_booking()._ship(post.get(f"courier_{target}"), post.get(f"ref_{target}"))
                return self._back(here, message=_("Marked as sent. %s has been told.", booking.partner_id.name))
            if verb == "agree":
                booking._mine()._brand_agree()
                return self._back(here, message=_("Marked as agreed."))
            if verb == "paid":
                booking._brand_paid()
                return self._back(here, message=_("Marked as paid."))
            if verb == "have":
                booking._brand_has()
                return self._back(here, message=_("Marked as received."))
            if verb == "drop":
                campaign._own_drop(booking.partner_id)
                return self._back(here, message=_("Taken off this campaign."))
            if verb == "post":
                booking._brand_post(post.get(f"url_{target}"))
                return self._back(here, message=_("Post added. Its numbers show up in a minute."))
        except UserError as exc:
            return self._back(here, error=exc.args[0])
        return request.redirect(here)
