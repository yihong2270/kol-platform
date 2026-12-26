"""Lets Claude, or any app that speaks MCP, work in InstaKOL as the person who connected it.

Sign-in is OAuth 2.1 (controllers/mcp.py). Here: who is connected, and what each kind of login may do. Every tool runs as
that person and checks what is theirs again. Fees, markup, IC and bank details follow the same rules as the pages:
a company never sees InstaKOL's cost, and IC and bank details aren't available here to anyone.
"""
import hashlib
import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services import config, makes, words
from ..services import links as link_reader
from ..services.roster_csv import as_date
from .reference import TIMEZONE, day_of
from .selfserve import ACCEPTED

PLATFORM_CODES = ["instagram", "tiktok", "youtube", "facebook", "xhs"]
ACCESS_SECONDS, REFRESH_DAYS, TOKEN_DAYS = 3600, 60, 180


def digest(token):
    return hashlib.sha256((token or "").encode()).hexdigest()


class KolMcpClient(models.Model):
    """An app that registered itself. Its name is only what it says about itself."""

    _name = "kol.mcp.client"
    _description = "Connected app"

    key = fields.Char(required=True, index=True, default=lambda self: "ik_app_" + secrets.token_urlsafe(18))
    name = fields.Char(required=True)
    redirects = fields.Text(required=True)
    grant_ids = fields.One2many("kol.mcp.grant", "client_id")

    @api.model
    def _cron_tidy(self):
        now = fields.Datetime.now()
        self.env["kol.mcp.grant"].search([("ends", "<", now)]).unlink()
        self.env["kol.mcp.code"].search([("ends", "<", now)]).unlink()
        self.search([("grant_ids", "=", False), ("create_date", "<", now - timedelta(days=2))]).unlink()


class KolMcpCode(models.Model):
    _name = "kol.mcp.code"
    _description = "One-time sign-in code for an app"

    code = fields.Char(required=True, index=True)
    client_id = fields.Many2one("kol.mcp.client", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", required=True, ondelete="cascade")
    redirect = fields.Char(required=True)
    challenge = fields.Char(required=True)
    resource = fields.Char()
    can_write = fields.Boolean()
    ends = fields.Datetime(required=True)


class KolMcpGrant(models.Model):
    """One connection: an app signed in as one person. Only fingerprints of its keys are kept."""

    _name = "kol.mcp.grant"
    _description = "Connection of an app to a login"
    _order = "id desc"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    client_id = fields.Many2one("kol.mcp.client", ondelete="cascade")
    name = fields.Char(required=True)
    resource = fields.Char()
    can_write = fields.Boolean()
    access = fields.Char(index=True)
    access_ends = fields.Datetime()
    refresh = fields.Char(index=True)
    old_refresh = fields.Char(index=True)
    turned_at = fields.Datetime()
    ends = fields.Datetime(required=True)
    used_at = fields.Datetime()
    calls = fields.Integer()

    def _turn(self):
        """New keys: (access, refresh). The old ones stop working."""
        self.ensure_one()
        now = fields.Datetime.now()
        access, refresh = "ik_at_" + secrets.token_urlsafe(32), "ik_rt_" + secrets.token_urlsafe(32)
        self.write({"access": digest(access), "access_ends": now + timedelta(seconds=ACCESS_SECONDS), "old_refresh": self.refresh, "refresh": digest(refresh),
                    "turned_at": now, "ends": now + timedelta(days=REFRESH_DAYS)})
        return access, refresh

    @api.model
    def _personal(self, user, name, can_write):
        """A key typed into an app that can't sign in by itself."""
        token = "ik_pat_" + secrets.token_urlsafe(32)
        ends = fields.Datetime.now() + timedelta(days=TOKEN_DAYS)
        self.create({"user_id": user.id, "name": name[:60], "can_write": can_write, "access": digest(token), "access_ends": ends, "ends": ends})
        return token

    @api.model
    def _who(self, token, resource):
        """The live connection behind a key, or nothing."""
        if not (token or "").startswith("ik_"):
            return self.browse()
        now = fields.Datetime.now()
        grant = self.search([("access", "=", digest(token)), ("access_ends", ">", now)], limit=1)
        if not grant or not grant.user_id.active or (grant.resource and grant.resource != resource):
            return self.browse()
        if not grant.used_at or grant.used_at < now - timedelta(minutes=5):
            grant.used_at = now
        grant.calls += 1
        return grant


class ResUsersMcp(models.Model):
    _inherit = "res.users"

    def write(self, vals):
        result = super().write(vals)
        if vals.get("password") or vals.get("active") is False:  # a changed password signs connected apps out too
            self.env["kol.mcp.grant"].sudo().search([("user_id", "in", self.ids)]).unlink()
        return result


def text(about, **extra):
    return {"type": "string", "description": about, **extra}


def whole(about, **extra):
    return {"type": "integer", "description": about, **extra}


def amount(about):
    return {"type": "number", "description": about}


def several(about, kind="string", **extra):
    return {"type": "array", "items": {"type": kind, **({"additionalProperties": True} if kind == "object" else {}), **extra}, "description": about}


PLATFORM = text("Platform", enum=PLATFORM_CODES)
DATE = "Date as YYYY-MM-DD"
SHAPE = text("How it runs. once: everyone posts once between the two dates. launch: a teaser, the launch and a last call by the same creators, with reviewers in between. same: the same creators from teaser to "
             "last call. waves: new creators each week. day: one big name and a crowd on one day. live: a TikTok LIVE by each creator. clip: they film, and the company posts the videos itself", enum=["once", "launch", "same", "waves", "day", "live", "clip"])
AFTER = whole("Ask creators for their results this many days after each post, 1 to 30. Usual: 1 for Stories and LIVEs, 7 for short videos, 14 for YouTube")
ADS = whole("The company may run the posts as ads for this many days: 30 or 60. It adds to each creator's price, except for Stories and LIVEs", enum=[30, 60])
STAY = whole("Posts stay up for at least this many days. Usual: 30", enum=[30, 90, 365])
QUIET = whole("Creators promote no competitor until this many days after their last post. It adds to each creator's price", enum=[14, 30, 60])
SHARE = whole("A commission on top of the price: % of what is sold with each creator's own code. The brand gives the codes, types what was sold and pays it on the campaign's page", enum=[5, 10, 15, 20])
LONG = {"15-30s": "s15", "30-60s": "s30", "1-3min": "s60", "3-8min": "l3", "8-15min": "l8", "over 15min": "l15", "1 photo": "p1", "3-5 photos": "p3", "6-10 photos": "p6", "1 hour": "h1", "2 hours": "h2", "3 hours": "h3"}
TALK = [
    ("messages", "Read messages", "What the company and the creators wrote to each other. Reading them here doesn't mark them as read.", {"campaign_id": whole("From list_campaigns")}, ["campaign_id"], False),
    ("send_message", "Send a message", "Writes to the other side of a conversation. They get it straight away, so confirm the words with the person first. Phone numbers, emails and fees are taken out.",
     {"conversation_id": whole("From messages"), "text": text("The message")}, ["conversation_id", "text"], True),
]
TO_ALL = [
    ("message_everyone", "Write to all creators of a campaign", "Sends the same message to every creator who said yes, each in their own conversation. They get it straight away, so confirm the words with the person first. Phone numbers, emails and prices are taken out.",
     {"campaign_id": whole("From list_campaigns"), "text": text("The message"), "stage": text("Only creators on this stage, by its name in get_campaign")}, ["campaign_id", "text"], True),
    ("answer_question", "Answer a creator's question", "Answers something a creator asked before saying yes. Everybody who is deciding about the same job reads the answer, so confirm the words with the person first. get_campaign has the questions.",
     {"question_id": whole("From get_campaign"), "text": text("The answer")}, ["question_id", "text"], True),
]
DRAFT = {"type": "boolean", "description": "The company sees each post before it goes up and can ask for one change. The first post can go up a week later"}

# (name, title, description, properties, required, changes something)
BRAND_TOOLS = [
    ("list_campaigns", "List campaigns", "All campaigns of this company, newest first: those bought from InstaKOL and those run with the company's own creators.", {}, [], False),
    ("get_campaign", "Open a campaign", "One campaign: dates, status, its stages and how far each one is, drafts waiting for an answer, creators, posts with their likes, comments, shares, saves and views, and the report link. "
     "Creators in a plan that hasn't been confirmed have a letter instead of a name.", {"campaign_id": whole("From list_campaigns")}, ["campaign_id"], False),
    ("estimate_budget", "Estimate a budget", "Roughly how many creators and views a budget in ringgit buys.",
     {"budget": amount("Budget in RM"), "platforms": several("Only these platforms", enum=PLATFORM_CODES)}, ["budget"], False),
    ("make_plan", "Make a campaign plan", "Builds a draft plan of creators for a product and a budget. Nothing is booked or charged: the person reviews and pays it on the page this returns.",
     {"product": text("Product name"), "description": text("What it is and who it's for, in a few sentences"), "budget": amount("Budget in RM"), "start_date": text(DATE + ". At least 3 days from today"),
      "end_date": text(DATE), "platforms": several("Where to post", enum=PLATFORM_CODES), "objective": text("What matters most", enum=["awareness", "engagement", "traffic"]), "location": text("Where the customers are"),
      "niches": several("Kinds of creators that fit, for example Beauty or Food"), "must_include": text("Tags, hashtags or words every post needs"), "must_avoid": text("What creators should not say or show"),
      "delivery": text("How creators get the product", enum=["none", "ship", "visit"]), "delivery_note": text("Where to come and when, or what is in the parcel"),
      "shape": SHAPE, "results_after_days": AFTER, "draft_first": DRAFT, "run_as_ads_days": ADS, "stay_up_days": STAY, "no_competitors_days": QUIET,
      "commission_percent": SHARE,
      "pay_by_views": {"type": "boolean", "description": "Each creator promises a share of their usual views, and what is missing comes off the price. Otherwise the price is fixed"},
      "for_brand": text("For an agency, or a company with several brands: the name of the brand it's for. list_campaigns has them; a new name makes a new one"),
      "teaser": text("What creators read before they say yes: the product in one line, without its name or the company's. Example: A vitamin C serum for dull skin"),
      "ask_first": text("The name of a list from my_lists. The InstaKOL creators on it get the first places"), "only_them": {"type": "boolean", "description": "With ask_first: nobody else is picked"},
      "groups": several("Only for a calendar of your own, instead of shape: groups of creators who do the same stages. Each: name, creators (how many), size (any, small under 20K followers, mid 20K to 100K, big over 100K)", "object"),
      "stages": several("With groups: what each group posts and when. Each: group (its name), name, make (any, tiktok, reel, photo, story, note, youtube, short, facebook, live: a TikTok LIVE of 1 to 3 hours, clip: a video they film and the company posts itself), length (one of " + ", ".join(LONG) + "; leave it out when the creator decides), posts (from each creator), from and to (YYYY-MM-DD), "
                        "results_after_days, draft_first, say (what to say in it). Stages may overlap, and the same group can do several", "object")},
     ["product", "description", "budget", "start_date", "end_date", "platforms"], True),
    ("ask_for_creator", "Ask for a creator by name", "Somebody the company has in mind for a campaign it hasn't paid yet. InstaKOL asks them; their price shows up in get_campaign once they want to. The answer never says whether they are on InstaKOL already.",
     {"campaign_id": whole("From list_campaigns"), "link": text("Full link to their profile")}, ["campaign_id", "link"], True),
    ("list_creators", "List my creators", "The company's own creators with live numbers: followers, growth, usual views, likes, comments, shares and saves a post, engagement, fee and tags.",
     {"search": text("Name, handle or note"), "platform": PLATFORM, "tag": text("Only this tag"), "status": text("Only these", enum=["listed", "invited", "joined"]),
      "sort": text("Order by", enum=["followers", "growth", "views", "likes", "comments", "shares", "saves", "engagement"]), "limit": whole("At most this many, up to 200")}, [], False),
    ("my_lists", "My lists of creators", "Lists the company saved to book the same creators again: who is on each, with public numbers. No fees.", {}, [], False),
    ("save_list", "Save a list of creators", "Puts the creators of a campaign, or creators from the company's own list, on a list with this name. A new name starts a new list.",
     {"name": text("Name of the list"), "campaign_id": whole("From list_campaigns: everyone who said yes to it"), "creator_ids": several("From list_creators", "integer")}, ["name"], True),
    ("get_creator", "Open one of my creators", "One creator on the company's list: every account, their latest posts with numbers, notes, and the invitation link.", {"creator_id": whole("From list_creators")}, ["creator_id"], False),
    ("add_creators", "Add creators to my list", "Puts creators on the company's list from their profile links and starts tracking them.", {"links": several("Full links to profile pages, up to 50")}, ["links"], True),
    ("start_own_campaign", "Start a campaign with my creators", "Makes a campaign with creators from the company's own list. When everyone posts once, creators who already joined are sent the offer straight away, so confirm with the "
     "person first. With any other shape nothing is sent: the person checks the calendar and the fees on the page this returns, and sends it there.",
     {"name": text("Campaign or product name"), "brief": text("What creators should show and say"), "start_date": text(DATE), "end_date": text(DATE), "creator_ids": several("From list_creators", "integer"),
      "deliverables": text("What each one makes, for example 1 TikTok video"), "posts_each": whole("Posts from each creator"), "must_include": text("Tags, hashtags or words every post needs"),
      "must_avoid": text("What creators should not say or show"), "delivery": text("How creators get the product", enum=["none", "ship", "visit"]), "delivery_note": text("Where to come and when, or what is in the parcel"),
      "shape": SHAPE, "results_after_days": AFTER, "draft_first": DRAFT, "run_as_ads_days": ADS, "stay_up_days": STAY, "no_competitors_days": QUIET, "for_brand": text("For an agency, or a company with several brands: the name of the brand it's for")}, ["name", "brief", "start_date", "end_date", "creator_ids"], True),
    ("add_post", "Add a post link", "Adds a creator's post to one of the company's own campaigns so its numbers are tracked.",
     {"campaign_id": whole("From list_campaigns"), "creator_id": whole("From list_creators"), "url": text("Full link to the post"), "stage": text("The stage it belongs to, when the campaign has several")}, ["campaign_id", "creator_id", "url"], True),
    ("save_script", "Give creators a script", "Something for creators to start from in one stage, read by those who said yes, next to the brief. Paragraphs with an empty line between them, each with its moment on the first line, like 0 to 3 s. "
     "Only say what the brief says. Phone numbers, emails and prices are taken out. A new one takes the place of the one before in the same language.",
     {"campaign_id": whole("From list_campaigns"), "text": text("The script"), "stage": text("Its name in get_campaign, when there are several"), "language": text("What it's written in", enum=["English", "Malay", "Chinese"]), "title": text("The idea in a few words")}, ["campaign_id", "text"], True),
    *TALK, *TO_ALL,
]
TEAM_TOOLS = [
    ("what_needs_me", "What needs attention", "What is waiting for the InstaKOL team right now, with counts and links.", {}, [], False),
    ("list_campaigns", "List campaigns", "All campaigns with client, dates, status, client total, creator fees and margin.", {"status": text("Only this stage", enum=["draft", "proposed", "approved", "running", "insights", "reporting", "done"]),
     "search": text("Campaign or client name"), "limit": whole("At most this many, up to 100")}, [], False),
    ("get_campaign", "Open a campaign", "One campaign: brief, creators with fee and client price, posts with their numbers.", {"campaign_id": whole("From list_campaigns")}, ["campaign_id"], False),
    ("search_creators", "Search the roster", "Creators on file with live numbers on each platform.", {"search": text("Name or handle"), "platform": PLATFORM, "niche": text("For example Beauty"), "minimum_followers": whole("At least this many followers"),
     "sort": text("Order by", enum=["followers", "growth", "views", "likes", "comments", "shares", "saves", "engagement"]), "flagged": {"type": "boolean", "description": "Only accounts whose numbers look odd"}, "limit": whole("At most this many, up to 100")}, [], False),
    ("get_creator", "Open a creator", "One creator: accounts, latest posts with numbers, rates, niches, languages and past campaigns.", {"creator_id": whole("From search_creators")}, ["creator_id"], False),
    ("find_new_talent", "Find new creators", "Searches a platform for creators who aren't on file yet. Uses paid searches, so prefer one good set of words.",
     {"platform": text("Where to look", enum=["instagram", "tiktok", "youtube", "xhs"]), "words": text("What they post about, as people type it there, for example makan johor"), "minimum_followers": whole("At least this many followers")}, ["platform", "words"], False),
    ("add_prospects", "Keep creators as prospects", "Puts creators on file as prospects from their profile links and starts tracking them.", {"links": several("Full links to profile pages, up to 50"), "source": text("Where they were found")}, ["links"], True),
    *TALK, *TO_ALL,
]
CREATOR_TOOLS = [
    ("my_offers", "My offers and jobs", "Offers to answer and running jobs, with the brief, dates and fee.", {}, [], False),
    ("open_deals", "Open deals", "Campaigns looking for creators that suit my accounts.", {}, [], False),
    ("my_numbers", "My numbers", "Followers, growth and usual likes, comments, shares, saves and views on each of my accounts.", {}, [], False),
    ("messages", "My messages", "What the brands I work for wrote to me, and what I answered. Reading them here doesn't mark them as read.", {}, [], False), TALK[1],
    ("ask_before_yes", "Ask about a job", "Asks something about an offer that waits for an answer, or about an open deal. What the record says comes back at once; anything else goes to the brand, without the creator's name.",
     {"question": text("The question"), "offer_id": whole("From my_offers"), "deal_id": whole("From open_deals")}, ["question"], True),
]


class KolMcp(models.AbstractModel):
    _name = "kol.mcp"
    _description = "What a connected app can do"

    @api.model
    def _tools(self, can_write):
        door = self.env.user._kol_door()
        rows = {"brand": BRAND_TOOLS, "team": TEAM_TOOLS, "creator": CREATOR_TOOLS}.get(door, [])
        return [{"name": name, "title": title, "description": about, "inputSchema": {"type": "object", "properties": props, "required": needed, "additionalProperties": False},
                 "annotations": {"title": title, "readOnlyHint": not changes, "destructiveHint": name == "start_own_campaign", "idempotentHint": not changes, "openWorldHint": name in ("find_new_talent", "start_own_campaign")}}
                for name, title, about, props, needed, changes in rows if can_write or not changes]

    @api.model
    def _call(self, name, args, can_write):
        """The answer as plain data. UserError for anything the person can fix."""
        tool = next((t for t in self._tools(can_write) if t["name"] == name), None)
        if not tool:
            raise KeyError(name)
        schema = tool["inputSchema"]
        args = {k: v for k, v in (args or {}).items() if k in schema["properties"] and v not in (None, "")}
        missing = [k for k in schema["required"] if k not in args]
        if missing:
            raise UserError(_("Missing: %s", ", ".join(missing)))
        for key, value in args.items():
            kind = schema["properties"][key]["type"]
            good = {"string": isinstance(value, str), "integer": isinstance(value, int) and not isinstance(value, bool), "number": isinstance(value, (int, float)) and not isinstance(value, bool),
                    "boolean": isinstance(value, bool), "array": isinstance(value, list) and len(value) <= 200}[kind]
            if not good or (schema["properties"][key].get("enum") and value not in schema["properties"][key]["enum"]):
                raise UserError(_("%s isn't right.", key))
        return getattr(self, f"_{self.env.user._kol_door()}_{name}")(**args)

    # ------------------------------------------------------------ shared shapes

    def _url(self, path):
        return (self.env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/") + path

    @staticmethod
    def _day(value):
        return fields.Date.to_string(value) if value else None

    def _account(self, a):
        return {"platform": a.platform, "handle": a.handle.lstrip("@"), "url": a.profile_url or None, "verified": bool(a.verified_by), "followers": a.followers, "growth_30_days_percent": round(a.growth_30d, 1),
                "views_a_post": a.median_views, "likes_a_post": a.avg_likes, "comments_a_post": a.avg_comments, "shares_a_post": a.avg_shares, "saves_a_post": a.avg_saves,
                "engagement_percent": round(a.engagement_rate, 2), "posts_in_30_days": a.posts_30d, "last_post": self._day(day_of(a.last_post_at)),
                "read_on": self._day(day_of(a.last_tracked)), "worth_a_look": a.flag or None}

    def _posts_of(self, account, limit=8):
        return [{"url": c.url, "caption": (c.caption or "")[:140], "posted": self._day(day_of(c.posted_at)), "views": c.views, "likes": c.likes, "comments": c.comments, "shares": c.shares, "saves": c.saves}
                for c in self.env["kol.content"].sudo().search([("account_id", "=", account.id)], limit=limit)]

    def _post(self, p):
        return {"url": p.url, "platform": p.platform, "posted": self._day(p.posted_on), "views": p.views, "likes": p.likes, "comments": p.comments, "shares": p.shares, "saves": p.saves, "reach": p.reach or None,
                **({"ad_code": "accepted in YouTube Studio" if p.ad_code == "ok" else p.ad_code, "may_run_as_an_ad_until": self._day(p.ad_until)} if p.ad_code else {})}

    # ------------------------------------------------------------ a company

    def _company(self):
        user = self.env.user
        brand = user.partner_id.commercial_partner_id.sudo()
        if not user.share or not brand.is_brand:
            raise AccessError(_("This login isn't a company."))
        return brand

    def _company_campaign(self, campaign_id):
        campaign = self.env["kol.campaign"].sudo().browse(campaign_id).exists()
        if not campaign or campaign.is_practice or not campaign.is_self_serve or campaign.client_id.commercial_partner_id != self._company() or not self.env.user._kol_sees(campaign):
            raise UserError(_("There's no campaign with that number."))
        return campaign

    def _company_link(self, link_id):
        link = self.env["kol.brand.creator"].sudo().search([("id", "=", link_id), ("brand_id", "=", self._company().id)])
        if not link:
            raise UserError(_("There's no creator with that number on your list."))
        return link

    STAGE = {"draft": "plan to review", "approved": "creators are answering", "running": "live", "insights": "results coming in", "reporting": "report ready", "done": "finished", "proposed": "plan to review"}

    def _where(self, campaign):
        if campaign.state == "draft":
            return "calendar to finish" if campaign.designing else "ready to send" if campaign.is_own else "plan to review"
        if campaign.state == "done" and campaign.payment_state == "refunded":
            return "over, everything refunded"
        return self.STAGE.get(campaign.state, campaign.state)

    def _brand_list_campaigns(self):
        rows = self.env["kol.campaign"].sudo().search([("is_self_serve", "=", True), ("client_id.commercial_partner_id", "=", self._company().id), *self.env.user._kol_seen()], order="id desc", limit=100)
        return {"brands": self.env["kol.house"]._of(self._company(), self.env.user).mapped("name"), "campaigns": [{"campaign_id": c.id, "name": c.name, "for_brand": c.house_id.name or None, "kind": "own creators" if c.is_own else "InstaKOL creators", "status": self._where(c), "start": self._day(c.start_date),
                               "end": self._day(c.end_date), "price_rm": c.amount_paid or c.total_client, "views": c.total_views, "page": self._url(f"/brand/c/{c.id}")} for c in rows]}

    def _brand_get_campaign(self, campaign_id):
        campaign = self._company_campaign(campaign_id)
        people, known, several_stages = [], {link.partner_id.id: link for link in self.env["kol.brand.creator"].sudo().search([("brand_id", "=", self._company().id)])}, len(campaign.stage_ids) > 1
        status = {"shortlisted": "in the plan", "proposed": "waiting to join", "offered": "waiting for an answer", "declined": "out", "approved": "booked", "posted": "posted", "insights_due": "sending results"}
        for pack in campaign.booking_ids.filtered(lambda b: b.state != "cancelled").sorted("id")._packs():
            here = pack.filtered(lambda b: b.state != "declined") or pack
            booking, own = here[:1], here[:1].is_own
            shown = own or campaign._known_already(booking.partner_id) or bool(here.filtered(lambda b: b.state in ("approved", "posted", "insights_due", "insights_ok", "billed", "paid")))
            link, parcel = known.get(booking.partner_id.id) if own else None, booking._parcel_booking()
            row = {"creator": (link.name if link else booking.partner_id.name) if shown else f"Creator {campaign._brand_letter(booking)}", **({"creator_id": link.id} if link else {}),
                   "accounts": [{"platform": a.platform, **({"handle": a.handle} if shown else {})} for a in here.account_id], "status": status.get(here._next_job().state, "done"),
                   **({"product": dict(parcel._fields["ship_state"].selection).get(parcel.ship_state)} if parcel.ship_state and shown else {}), "price_rm": sum(here.mapped("client_price")), "deliverables": ", ".join(b.deliverables or "" for b in here)}
            if several_stages:
                row["stages"] = [{"stage": b.stage_id.name, "status": status.get(b.state, "done"), "price_rm": b.client_price, "posts": [self._post(p) for p in b.post_ids] if shown else [],
                                  **({"video_handed_over_on": self._day(b.handed_on)} if b.handed_on else {})} for b in pack]
            else:
                row["posts"] = [self._post(p) for p in here.post_ids] if shown else []
                if booking.handed_on:
                    row["video_handed_over_on"] = self._day(booking.handed_on)
            people.append(row)
        live, stages = campaign.state != "draft", []
        for stage in campaign.stage_ids.filtered(lambda s: not s.removed_on).sorted(lambda s: (s.start_date, s.id)):
            tally = stage._tally()
            stages.append({"stage": stage.name, "group": stage.group_id.name, "each_creator_makes": makes.says(stage.make, stage.qty), "length": makes.LENGTHS.get(stage.length), "from": self._day(stage.start_date), "to": self._day(stage.end_date), "results_after_days": stage.after_days,
                           "draft_first": stage.draft, **({"creators": tally["all"], "posted": tally["posted"], "results_in": tally["results"]} if live else {})})
        drafts = [{"creator": d.partner_id.name, "stage": d.booking_id.stage_id.name, "caption": d.words or None, "link": d.link or None, "answer_by": self._day(d.answer_by)}
                  for d in campaign.booking_ids.draft_ids.filtered(lambda d: d.state == "sent" and d.booking_id.state == "approved")]
        report = None
        if campaign.post_ids:
            campaign._ensure_report_token()
            report = self._url(f"/report/{campaign.report_token}")
        return {"campaign_id": campaign.id, "name": campaign.name, "status": self._where(campaign), "brief": campaign.brief, "start": self._day(campaign.start_date), "end": self._day(campaign.end_date),
                "deal": {"posts_stay_up_days": campaign.stay_days or 30, "no_competitors_days": campaign.quiet_days or None, "run_as_ads_days": campaign.ad_days or None,
                         "paid_by_views": {"views_promised": campaign._promised(), "never_under_percent_of_the_price": campaign.views_floor} if campaign.pay_by == "views" else None},
                "questions_to_answer": self._to_answer(campaign), "problems": self._problems(campaign, "brand"),
                "asked_for": [{"creator": f"@{w.handle.lstrip('@')}", "platform": w.platform, "status": self._wish_says(w)} for w in campaign.wish_ids.sorted("id")] or None,
                "sales": {"commission_percent": campaign.sales_percent, "codes_count_until": self._day(campaign._sales_until()), "creators": [{"creator": r["name"], "code": r["code"] or None, "sold_rm": r["sold"]} for r in campaign._picks()]} if campaign._sells() else None,
                "stages": stages, "drafts_to_answer_on_the_page": drafts, "views": campaign.total_views, "engagements": campaign.total_engagements, "creators": people, "report": report, "page": self._url(f"/brand/c/{campaign.id}")}

    def _brand_estimate_budget(self, budget, platforms=None):
        self._company()
        found = self.env["kol.campaign"].sudo()._brand_estimate(min(max(budget, 0), 1_000_000), platforms or [])
        return {"budget_rm": budget, "creators": found["creators"], "views": found["views"], "note": None if found["open"] else "Creators are still joining, so there is no estimate yet."}

    @staticmethod
    def _extras(must_include, must_avoid, delivery, delivery_note):
        return {"must_do": must_include.strip()[:1500] or False, "must_not": must_avoid.strip()[:1000] or False, "delivery": delivery, "delivery_note": delivery_note.strip()[:1000] or False}

    def _for_brand(self, company, name):
        """Which of the company's brands it's for. Someone who only sees some of them can't name another."""
        House, mine = self.env["kol.house"], self.env.user.sudo().kol_house_ids
        known = House._of(company, self.env.user).filtered(lambda h: h.name.lower() == name.strip().lower())
        if known or not name.strip() and not mine and company.kol_client_kind != "agency":
            return known
        if mine or not name.strip():
            raise UserError(_("Say which brand it's for: %s.", ", ".join(House._of(company, self.env.user).mapped("name")) or _("its name")))
        return House._named(company, name)

    def _brand_make_plan(self, product, description, budget, start_date, end_date, platforms, objective="awareness", location="", niches=None, must_include="", must_avoid="", delivery="none",
                         delivery_note="", shape="once", results_after_days=0, draft_first=False, run_as_ads_days=0, stay_up_days=30, no_competitors_days=0, pay_by_views=False, commission_percent=0, teaser="", for_brand="", groups=None, stages=None, ask_first="", only_them=False):
        brand = self._company()
        start, end = as_date(start_date), as_date(end_date)
        minimum = float(config.get(self.env, "min_budget") or 0)
        if budget < minimum:
            raise UserError(_("The smallest budget is RM %s.", f"{minimum:,.0f}"))
        days = (7 if delivery == "ship" else 3) + (0 if stages else makes.ahead(makes.ONCE.get(shape, "any"), draft_first))
        if not start or not end or end < start or start < fields.Date.add(fields.Date.context_today(self), days=days):
            raise UserError(_("Start at least %s days from today, and end after that.", days))
        if len(description.strip()) < 30:
            raise UserError(_("Describe the product in a few sentences."))
        reach = words.contact(f"{product}\n{description}")
        if reach:
            raise UserError(_("Creators read the description, so leave %s out of it. What every post needs goes into must_include.", reach))
        teaser = words.nameless(teaser.strip()[:90], [brand.name, for_brand], product)
        if words.GAP in teaser:
            raise UserError(_("The line creators read before their yes can't name your brand, the product or a website."))
        self.env["kol.security.event"].sudo()._limit("new plans", 15, 86400, f"brand{brand.id}")
        Campaign = self.env["kol.campaign"].sudo()
        values = {
            **Campaign._deal_choice({"stay": stay_up_days, "quiet": no_competitors_days, "pay_by": "views" if pay_by_views else "post", "sales": commission_percent}), "teaser": teaser or False, "touchy_ids": [(6, 0, Campaign._touchy_in(product, description).ids)],
            "name": product.strip()[:80], "product_name": product.strip()[:120], "brief": description.strip()[:4000], "objective": objective, "budget": min(budget, 1_000_000), "start_date": start, "end_date": end,
            "platform_ids": [(6, 0, self.env["kol.platform"].sudo().search([("code", "in", platforms)]).ids)], "target_location": location.strip()[:80] or False,
            **self._extras(must_include, must_avoid, delivery, delivery_note), "niche_ids": [(6, 0, self.env["kol.niche"].sudo().search([("name", "in", niches or [])]).ids)], "niches_by": "brand" if niches else False,
            "client_id": self.env.user.partner_id.id, "is_self_serve": True, "open_deal": False, "user_id": self.env.ref("base.user_admin").id, **self.env["kol.campaign"]._ad_choice(run_as_ads_days)}
        if ask_first.strip():
            roster = self._list_named(brand, ask_first)
            people = roster._here() & roster._worked_with(brand)
            if not people:
                raise UserError(_("Nobody on that list has worked with you through InstaKOL yet. Use start_own_campaign for your own creators."))
            values.update(first_ids=[(6, 0, people.ids)], only_first=bool(only_them))
        house = self._for_brand(brand, for_brand)
        campaign = Campaign.create(house._into(values) if house else values)
        campaign._lay_out(shape, start, end, max(0, min(results_after_days, 30)), bool(draft_first))
        if groups or stages:
            clean, wrong = campaign._calendar_read(self._drawing(groups or [], stages or [], budget))
            if wrong:
                raise UserError(" ".join(dict.fromkeys(wrong)))
            campaign._calendar_save(clean)
        elif draft_first:
            campaign.stage_ids.write({"draft": True})
            for stage, _soonest in campaign._too_soon():
                stage.draft = False  # there's no time for one in this stage
        campaign.with_context(kol_no_ai=True).action_brand_plan()  # the app that asks is an AI already, and it's waiting
        campaign._reasons_soon()
        return {**self._brand_get_campaign(campaign.id), "expected_views": campaign.est_views, "total_rm": campaign.total_client,
                "next": "Nothing is booked yet. The person reviews and pays the plan on this page: " + self._url(f"/brand/c/{campaign.id}")}

    @staticmethod
    def _drawing(groups, stages, budget):
        """What an app sent, in the shape of the calendar page. models/layout.py checks every part of it."""
        groups, stages = [g for g in groups if isinstance(g, dict)], [s for s in stages if isinstance(s, dict)]
        names = {str(g.get("name") or f"Group {i + 1}").strip().lower(): f"g{i}" for i, g in enumerate(groups)} or {"creators": "g0"}
        rows = [{"id": f"g{i}", "name": g.get("name") or f"Group {i + 1}", "n": g.get("creators", 3), "size": g.get("size") or "any"} for i, g in enumerate(groups)] or [{"id": "g0", "name": "Creators", "n": 0, "size": "any"}]
        first = rows[0]["id"]
        return {"budget": budget, "rows": rows, "stages": [{
            "id": f"n{i}", "row": names.get(str(s.get("group") or "").strip().lower(), first), "name": s.get("name"), "make": s.get("make"), "qty": s.get("posts", 1), "from": s.get("from"), "to": s.get("to") or s.get("from"),
            "after": s.get("results_after_days"), "draft": s.get("draft_first"), "words": s.get("say"), "long": LONG.get(str(s.get("length") or "").strip().lower(), "")} for i, s in enumerate(stages)]}

    def _brand_list_creators(self, search="", platform="", tag="", status="", sort="followers", limit=50):
        rows = self.env["kol.brand.creator"].sudo()._board(self._company(), search[:60], platform, tag[:40], status, sort)
        return {"total": len(rows), "creators": [{"creator_id": r["link"].id, "name": r["link"].name, "status": {"listed": "not invited", "invited": "invited", "joined": "joined"}[r["link"].state],
                                                  "fee_rm": r["link"].fee or None, "tags": r["link"]._tag_list(), "accounts": [self._account(a) for a in r["accounts"]]} for r in rows[:max(1, min(limit, 200))]]}

    def _brand_ask_for_creator(self, campaign_id, link):
        campaign = self._company_campaign(campaign_id)
        if campaign.is_own:
            raise UserError(_("That campaign runs with your own creators. Add them to your list instead."))
        self.env["kol.security.event"].sudo()._limit("asking for creators", 20, 86400, f"wish{self._company().id}")
        wish = campaign._wish(link)
        return {"asked_for": f"@{wish.handle.lstrip('@')}", "status": self._wish_says(wish), "page": self._url(f"/brand/c/{campaign.id}#wish")}

    @staticmethod
    def _wish_says(wish):
        return {"asking": "asked, no answer yet", "yes": "wants to do it", "no": "not this time", "late": "too late"}[wish.state]

    def _list_named(self, company, name):
        found = self.env["kol.roster"]._of(company).filtered(lambda r: r.name.lower() == name.strip().lower())
        if not found:
            raise UserError(_("There is no list with that name. my_lists has them."))
        return found[:1]

    def _brand_my_lists(self):
        return {"lists": [{"name": roster.name, "page": self._url(f"/brand/creators/lists/{roster.id}"), "creators": [
            {"name": row["name"], "creator_id": row["link"].id if row["own"] else None, "from": "own list" if row["own"] else "InstaKOL", "accounts": [self._account(a) for a in row["accounts"]]} for row in roster._rows()]}
            for roster in self.env["kol.roster"]._of(self._company())[:50]]}

    def _brand_save_list(self, name, campaign_id=0, creator_ids=None):
        company, people = self._company(), self.env["res.partner"].sudo()
        if campaign_id:
            campaign = self._company_campaign(campaign_id)
            people |= campaign.booking_ids.filtered(lambda b: b.is_own or b.state in ACCEPTED).partner_id
        for one in (creator_ids or [])[:200]:
            people |= self._company_link(one).partner_id
        if not people:
            raise UserError(_("Say who goes on it: a campaign, or creators from list_creators."))
        roster, fresh = self.env["kol.roster"]._put(company, name, people)
        return {"list": roster.name, "added": fresh, "on_it_now": len(roster._here()), "page": self._url(f"/brand/creators/lists/{roster.id}")}

    def _brand_get_creator(self, creator_id):
        link = self._company_link(creator_id).with_context(active_test=False)
        return {"creator_id": link.id, "name": link.name, "status": link.state, "email": link.email or None, "phone": link.phone or None, "fee_rm": link.fee or None, "tags": link._tag_list(), "note": link.note or None,
                "invitation_link": link._invite_url() if link.state != "joined" else None, "accounts": [{**self._account(a), "latest_posts": self._posts_of(a)} for a in link.account_ids], "page": self._url(f"/brand/creators/{link.id}")}

    def _brand_add_creators(self, links):
        brand, Link, added, wrong = self._company(), self.env["kol.brand.creator"].sudo(), [], []
        self.env["kol.security.event"].sudo()._limit("adding creators", 60, 3600, f"brand{brand.id}")
        for one, found in link_reader.profiles([str(x) for x in links][:50]):
            if not found:
                wrong.append(one[:120])
            elif Link._room(brand):
                link, _new = Link._put(brand, {"name": found[1], "accounts": [found], "followers": {}, "views": {}}, "Added through an app")
                added.append({"creator_id": link.id, "name": link.name})
        return {"on_the_list": added, "not_a_profile_link": wrong, "note": "Their numbers are being read now and show up in a few minutes."}

    def _brand_start_own_campaign(self, name, brief, start_date, end_date, creator_ids, deliverables="", posts_each=1, must_include="", must_avoid="", delivery="none", delivery_note="",
                                  shape="once", results_after_days=0, draft_first=False, run_as_ads_days=0, stay_up_days=30, no_competitors_days=0, for_brand=""):
        brand = self._company()
        start, end = as_date(start_date), as_date(end_date)
        if not start or not end or end < start or end < fields.Date.context_today(self):
            raise UserError(_("Choose a first and last post date."))
        if len(brief.strip()) < 20:
            raise UserError(_("Write a short brief. Your creators read it before they say yes."))
        links = self.env["kol.brand.creator"].sudo().search([("brand_id", "=", brand.id), ("id", "in", [i for i in creator_ids if isinstance(i, int)])])
        self.env["kol.security.event"].sudo()._limit("new campaigns", 40, 86400, f"brand{brand.id}")
        house, values = self._for_brand(brand, for_brand), {
            "name": name.strip()[:80], "product_name": name.strip()[:120], "brief": brief.strip()[:4000], "start_date": start, "end_date": end,
            **self._extras(must_include, must_avoid, delivery, delivery_note), **self.env["kol.campaign"]._ad_choice(run_as_ads_days, own=True), **self.env["kol.campaign"]._deal_choice({"stay": stay_up_days, "quiet": no_competitors_days}, own=True), "own_deliverables": deliverables.strip()[:120] or _("1 post"), "own_posts": max(1, min(posts_each, 20))}
        campaign = self.env["kol.campaign"].sudo()._own_start(brand, self.env.user.partner_id.sudo(), house._into(values) if house else values, links, {}, shape, max(0, min(results_after_days, 30)), bool(draft_first))
        campaign.designing = False
        page = self._url(f"/brand/c/{campaign.id}")
        return {**self._brand_get_campaign(campaign.id), "next": f"Nothing is sent yet. The person checks the calendar and the fees, then sends it on this page: {page}" if campaign.state == "draft" else f"Creators who joined have the offer. The rest get it once they accept their invitation. {page}"}

    def _brand_add_post(self, campaign_id, creator_id, url, stage=""):
        campaign, link = self._company_campaign(campaign_id), self._company_link(creator_id)
        mine = campaign.booking_ids.filtered(lambda b: b.is_own and b.partner_id == link.partner_id and b.state not in ("cancelled", "declined"))._by_date()
        if stage:
            mine = mine.filtered(lambda b: stage.strip().lower() in (b.stage_id.name or "").lower())
        booking = (mine.filtered(lambda b: b._missing() and (not b.stage_id or b.stage_id._begun())) or mine)[:1]
        if not booking:
            raise UserError(_("That creator isn't on one of your own campaigns with that number."))
        booking._brand_post(url)
        return self._brand_get_campaign(campaign.id)

    # ------------------------------------------------------------ messages, for all three

    def _conversations(self, bookings, side):
        found = []
        for pack in bookings._packs():
            talk = pack[:1]._talk(side)
            if talk["any"] or talk["open"]:
                found.append({"conversation_id": pack[:1].id, "with": talk["who"], "campaign": pack.campaign_id.name, "may_write": talk["open"], "unread": talk["new"], "messages": [
                    {"from": "you" if m.side == side else m._whose(), "at": fields.Datetime.to_string(fields.Datetime.context_timestamp(m.with_context(tz=TIMEZONE), m.create_date))[:16], "text": m.text} for m in talk["thread"][-40:]]})
        return {"conversations": found}

    def _answer(self, booking, side, text):
        if not booking or booking.campaign_id.is_practice or not booking._talk(side)["open"]:
            raise UserError(_("There's no open conversation with that number."))
        self.env["kol.security.event"].sudo()._limit("messages", 40, 3600, f"talk{self.env.uid}")
        said = booking.with_env(self.env(su=True))._say(side, text)
        helped = booking._talk(side)["thread"].filtered(lambda m: m.id > said.id and m.side == "helper")[-1:]
        return {"sent": said.text, "note": "A phone number, email or price was taken out." if said.tidied else None, "answer_from_the_record": helped.text or None}

    def _shout(self, campaign, side, text, stage):
        """The same to everyone, or to everyone on one stage."""
        only = campaign.stage_ids.filtered(lambda s: not s.removed_on and s.name.lower() == stage.strip().lower())[:1] if stage else campaign.stage_ids.browse()
        if stage and not only:
            raise UserError(_("There is no stage with that name."))
        self.env["kol.security.event"].sudo()._limit("messages to all", 10, 3600, f"shout{self.env.uid}")
        sent, took = campaign.with_env(self.env(su=True))._say_all(side, text, only)
        return {"sent_to_creators": sent, "note": "A phone number, email or price was taken out." if took else None}

    def _brand_save_script(self, campaign_id, text, stage="", language="English", title=""):
        campaign = self._company_campaign(campaign_id)
        if campaign.is_practice or campaign.cancelled_on or campaign.state in ("reporting", "done"):
            raise UserError(_("This campaign is over."))
        stages = campaign._script_stages()
        found = stages.filtered(lambda s: s.name.lower() == stage.strip().lower())[:1] if stage else stages if len(stages) < 2 else stages.browse()
        if stages and not found:
            raise UserError(_("Say which stage it's for: %s.", ", ".join(stages.mapped("name"))))
        self.env["kol.security.event"].sudo()._limit("scripts", 25, 86400, f"script{self.env.uid}")
        script = campaign._own_script(found, {"Malay": "ms_MY", "Chinese": "zh_CN"}.get(language, "en_US"), text, title)
        return {"saved": script.text, "stage": found.name or None, "page": self._url(f"/brand/c/{campaign.id}/scripts" + (f"?s={found.id}" if found else ""))}

    @staticmethod
    def _to_answer(campaign):
        return [{"question_id": q.id, "asked": q.text} for q in campaign._open_questions()] or None

    def _problems(self, campaign, side):
        """What is open between them, and where it stands. What is decided is decided on the page."""
        states = {"open": "waiting for the other side", "team": "InstaKOL decides", "fixing": "being put right"}
        return [{"number": c.name, "creator": c.partner_id.name, "about": c._about_says(), "status": "waiting for your side of it" if c.state == "open" and c._other() == side else states[c.state], "answer_by": self._day(c.answer_by) if c.state == "open" else None,
                 "page": self._url(f"/app/cases/{c.id}" if side == "team" else f"/brand/c/{campaign.id}/problem/{c.booking_ids[:1].id}")} for c in (campaign.sudo().case_ids.filtered(lambda c: c.state != "closed") if side == "team" else campaign._cases_for(side))] or None

    def _brand_message_everyone(self, campaign_id, text, stage=""):
        campaign = self._company_campaign(campaign_id)
        if campaign.is_practice:
            raise UserError(_("There's nobody to write to yet."))
        return self._shout(campaign, "brand", text, stage)

    def _brand_answer_question(self, question_id, text):
        question = self.env["kol.question"].sudo().search([("id", "=", question_id), ("campaign_id.is_self_serve", "=", True), ("campaign_id.client_id.commercial_partner_id", "=", self._company().id)])
        if not question or not self.env.user._kol_sees(question.campaign_id):
            raise UserError(_("There's no question with that number."))
        took = question.with_env(self.env(su=True))._reply("brand", text)
        return {"answered": question.answer, "note": "A phone number, email or price was taken out." if took else None}

    def _team_message_everyone(self, campaign_id, text, stage=""):
        campaign = self.env["kol.campaign"].search([("id", "=", campaign_id), ("is_own", "=", False), ("is_practice", "=", False)])
        if not campaign:
            raise UserError(_("There's no campaign with that number."))
        return self._shout(campaign, "team", text, stage)

    def _team_answer_question(self, question_id, text):
        question = self.env["kol.question"].search([("id", "=", question_id), ("campaign_id.is_own", "=", False)])
        if not question:
            raise UserError(_("There's no question with that number."))
        question.with_env(self.env(su=True))._reply("team", text)
        return {"answered": question.answer}

    def _creator_ask_before_yes(self, question, offer_id=0, deal_id=0):
        me = self._me()
        if offer_id:
            campaign = self.env["kol.booking"].sudo().search([("id", "=", offer_id), ("partner_id", "=", me.id), ("state", "=", "offered")]).campaign_id
        else:
            campaign = self.env["kol.campaign"].sudo().browse(deal_id).exists() if deal_id else self.env["kol.campaign"]
        if not campaign or not campaign._may_ask(me):
            raise UserError(_("This job isn't open any more."))
        self.env["kol.security.event"].sudo()._limit("questions", 20, 86400, f"ask{self.env.uid}")
        asked = campaign._ask(me, question)
        return {"asked": asked.text, "answer": asked._answer_for(me) or None, "note": None if asked.answer else "It's with the brand now. The answer comes by email, and shows on the job's page."}

    def _asked_about(self, campaign):
        """What was asked and answered about a job, as this creator may read it."""
        return [{"question": q["text"], "answer": q["answer"] or None} for q in campaign._questions_for(self._me())] or None

    def _brand_messages(self, campaign_id):
        return self._conversations(self._company_campaign(campaign_id).booking_ids.filtered(lambda b: b.state in ACCEPTED), "brand")

    def _brand_send_message(self, conversation_id, text):
        booking = self.env["kol.booking"].sudo().search([("id", "=", conversation_id), ("campaign_id.is_self_serve", "=", True), ("campaign_id.client_id.commercial_partner_id", "=", self._company().id), ("state", "in", ACCEPTED)])
        return self._answer(booking.filtered(lambda b: self.env.user._kol_sees(b.campaign_id)), "brand", text)

    def _creator_messages(self):
        return self._conversations(self.env["kol.booking"].sudo().search([("partner_id", "=", self._me().id), ("state", "in", ACCEPTED), ("campaign_id.is_practice", "=", False)], order="id desc", limit=100), "creator")

    def _creator_send_message(self, conversation_id, text):
        return self._answer(self.env["kol.booking"].sudo().search([("id", "=", conversation_id), ("partner_id", "=", self._me().id), ("state", "in", ACCEPTED)]), "creator", text)

    def _team_messages(self, campaign_id):
        return self._conversations(self.env["kol.booking"].search([("campaign_id", "=", campaign_id), ("campaign_id.is_own", "=", False), ("state", "in", ACCEPTED)]), "team")

    def _team_send_message(self, conversation_id, text):
        return self._answer(self.env["kol.booking"].search([("id", "=", conversation_id), ("campaign_id.is_own", "=", False), ("state", "in", ACCEPTED)]), "team", text)

    # ------------------------------------------------------------ the team: their own access rights apply, no sudo

    def _team_what_needs_me(self):
        rows = []
        for queue in self.env["kol.queue"].search([]):
            if queue.count:
                rows.append({"what": queue.name, "count": queue.count})
        return {"waiting": rows, "page": self._url("/app")}

    def _team_list_campaigns(self, status="", search="", limit=50):
        domain = ([("state", "=", status)] if status else []) + (["|", ("name", "ilike", search), ("client_id.name", "ilike", search)] if search else [])
        return {"campaigns": [{"campaign_id": c.id, "name": c.name, "client": c.client_id.commercial_partner_id.name, "kind": "company's own creators" if c.is_own else "bought online" if c.is_self_serve else "managed",
                               "status": c.state, "start": self._day(c.start_date), "end": self._day(c.end_date), "creators": c.booking_count, "client_total_rm": c.total_client, "creator_fees_rm": c.total_fees,
                               "margin_rm": c.margin, "views": c.total_views, "page": self._url(f"/app/c/{c.id}")} for c in self.env["kol.campaign"].search(domain, limit=max(1, min(limit, 100)))]}

    def _team_get_campaign(self, campaign_id):
        c = self.env["kol.campaign"].browse(campaign_id).exists()
        if not c:
            raise UserError(_("There's no campaign with that number."))
        return {"campaign_id": c.id, "name": c.name, "client": c.client_id.commercial_partner_id.name, "status": c.state, "brief": c.brief, "budget_rm": c.budget, "client_total_rm": c.total_client, "creator_fees_rm": c.total_fees,
                "margin_rm": c.margin, "start": self._day(c.start_date), "end": self._day(c.end_date), "views": c.total_views, "questions_to_answer": self._to_answer(c), "problems": self._problems(c, "team"),
                "creators": [{"creator_id": b.partner_id.id, "name": b.partner_id.name, **({"group": b.group_id.name, "stage": b.stage_id.name, "from": self._day(b._from()), "to": self._day(b._by())} if b.stage_id else {}), "platform": b.account_id.platform or None, "handle": b.account_id.handle or None, "status": b.state, "deliverables": b.deliverables,
                              "fee_rm": b.agreed_fee if b.fee_locked else b.proposed_rate, "client_price_rm": b.client_price, "posts": [self._post(p) for p in b.post_ids], **({"what": "commission on sales"} if b.is_sales else {})} for b in c.booking_ids],
                "sales": [{"creator": r["name"], "code": r["code"] or None, "sold_rm": r["sold"]} for r in c._picks()] or None,
                "page": self._url(f"/app/c/{c.id}")}

    def _team_search_creators(self, search="", platform="", niche="", minimum_followers=0, sort="followers", flagged=False, limit=30):
        accounts, _trends, total = self.env["kol.account"]._board(platform, sort, flagged, search[:60], limit=1000 if niche or minimum_followers else max(1, min(limit, 100)))
        if niche:
            accounts = accounts.filtered(lambda a: niche.lower() in ", ".join(a.partner_id.kol_niche_ids.mapped("name")).lower())
        if minimum_followers:
            accounts = accounts.filtered(lambda a: a.followers >= minimum_followers)
        return {"total": len(accounts) if niche or minimum_followers else total, "creators": [{
            "creator_id": a.partner_id.id, "name": a.partner_id.name, "on_roster": a.partner_id.kol_stage != "prospect", "city": a.partner_id.kol_location or None, "niches": a.partner_id.kol_niche_ids.mapped("name"),
            "languages": a.partner_id.kol_language_ids.mapped("name"), **self._account(a)} for a in accounts[:max(1, min(limit, 100))]]}

    def _team_get_creator(self, creator_id):
        k = self.env["res.partner"].browse(creator_id).exists()
        if not k or not k.is_kol:
            raise UserError(_("There's no creator with that number."))
        return {"creator_id": k.id, "name": k.name, "on_roster": k.kol_stage != "prospect", "city": k.kol_location or None, "niches": k.kol_niche_ids.mapped("name"), "languages": k.kol_language_ids.mapped("name"),
                "rates": [{"platform": r.platform, "format": r.content_format, "price_rm": r.price} for r in k.kol_rate_ids], "accounts": [{**self._account(a), "latest_posts": self._posts_of(a)} for a in k.kol_account_ids],
                "campaigns": [{"campaign": b._job_name(), "status": b.state, "views": b.total_views} for b in k.kol_booking_ids[:20]], "page": self._url(f"/app/k/{k.id}"),
                **({"ways_to_reach_them": [{"how": w["how"], "to": w["value"], "found": w["where"]} for w in k._ways()], "what_to_write": k._reach_words(), "already_written": [f"{a.how}, {self._day(day_of(a.sent_at))}, {a.state}" for a in k.kol_approach_ids]} if k._may_write() else {})}

    def _team_find_new_talent(self, platform, words, minimum_followers=0):
        self.env["kol.security.event"].sudo()._limit("talent searches", 120, 3600, f"user{self.env.uid}")
        rows = self.env["kol.talent.search"]._look(platform, words, minimum_followers)
        return {"found": [{"name": r["name"], "handle": r["handle"], "url": r["url"], "followers": r["followers"], "bio": r["bio"], "already_on_file": bool(known)} for r, known in rows[:40]]}

    def _team_add_prospects(self, links, source=""):
        Search, added, skipped, wrong = self.env["kol.talent.search"], [], [], []
        for one, found in link_reader.profiles([str(x) for x in links][:50]):
            if not found:
                wrong.append(one[:120])
                continue
            platform, handle, external, link = found
            partner = Search._add({"platform": platform, "handle": handle, "external_id": external, "name": handle, "url": link}, source or "Added through an app")
            (added if partner else skipped).append({"creator_id": partner.id, "handle": handle} if partner else handle)
        return {"added": added, "already_on_file": skipped, "not_a_profile_link": wrong}

    # ------------------------------------------------------------ a creator

    def _me(self):
        partner = self.env.user.partner_id.sudo()
        if not self.env.user.share or not partner.is_kol:
            raise AccessError(_("This login isn't a creator."))
        return partner

    def _creator_my_offers(self):
        rows = self.env["kol.booking"].sudo().search([("partner_id", "=", self._me().id), ("state", "in", ("offered", "approved", "posted", "insights_due", "insights_ok", "billed"))], order="id desc")
        return {"note": "Until the creator says yes to an offer, it doesn't say who the brand is.", "jobs": [{**({"offer_id": b.id, "questions": self._asked_about(b.campaign_id)} if b.state == "offered" else {}), "campaign": b._job_name() if b._known() else b._title(), "brand": b._brand(), "good_to_know": b.campaign_id.touchy_ids.mapped("name") or None, "status": {"offered": "waiting for your answer", "approved": {"none": "send a draft first", "sent": "the brand is looking at your draft", "change": "one change asked, then post it"}.get(b._draft_now(), "post it"), "posted": "posted",
                                     "insights_due": "send your insights"}.get(b.state, "payment on the way"),
                          "you_make": b._you_make(), "length": b.stage_id._how_long() or None, "stays_up_days": None if b.stage_id.make in ("story", "live", "clip") else b.campaign_id.stay_days or 30, "the_brand_posts_it_itself": b._is_clip() or None, "commission": {"your_code": b._sale()["code"] or None, "percent_of_sales": b._sale()["percent"], "sold_rm": b._sale()["sold"]} if b._sale() else None, "no_competitors_days_after": b.campaign_id.quiet_days or None, "views_promised": b._promise() or None, "fee_rm": b.agreed_fee or b.proposed_rate, "brief": (b.campaign_id.brief or "")[:1500] if b._known() else None, "say": (b.stage_id.words or None) if b._known() else None, "script_to_start_from": b.campaign_id._given(b.stage_id)[:1].text or None if b.state in ACCEPTED else None, "post_from": self._day(b._from()), "post_by": self._day(b._by()),
                          "draft_by": self._day(b._draft_due()) if b._draft_now() == "none" else None, "may_run_as_an_ad_days": b.campaign_id.ad_days if b._for_ads() else None,
                          "ad_code_needed": bool(b.post_ids.filtered(lambda p: p._wants_code())), "pay_day": self._day(b._paid_on()) if not b.is_own else None, "page": self._url(f"/my/kol/booking/{b.id}")} for b in rows]}

    def _creator_open_deals(self):
        partner = self._me()
        found = self.env["kol.campaign"].sudo()._deals_for(partner)[:30]
        return {"note": "The brand and its brief show once it picks the creator and the creator says yes.", "deals": [{"deal_id": c.id, "questions": self._asked_about(c), "what": c._title_for(partner), "brand": c._brand_for(partner), "good_to_know": c.touchy_ids.mapped("name") or None, "fits_you": good, "they_asked_for_you": c._wishes(partner), "paid_by_views": c.pay_by == "views", "no_competitors_days_after": c.quiet_days or None,
                           "work": [p["stages"]._all_say() for p in c._deal_parts(partner)], "brief": (c.brief or "")[:800] if c._known_to(partner) else None, "post_from": self._day(c.start_date), "post_by": self._day(c.end_date),
                           "platforms": c.platform_ids.mapped("name"), "page": self._url(f"/my/kol/deals/{c.id}")} for c, good in found]}

    def _creator_my_numbers(self):
        return {"accounts": [{**self._account(a), "latest_posts": self._posts_of(a)} for a in self._me().with_context(active_test=False).kol_account_ids]}


class KolBookingPost(models.Model):
    _inherit = "kol.booking"

    def _brand_post(self, url):
        """The company adds a creator's post itself. Agreeing comes with it: the post is already up."""
        self.ensure_one()
        if self.campaign_id.state not in ("approved", "running", "insights"):
            raise UserError(_("This campaign is over."))
        self._mine()._brand_agree()
        return self._add_post(url)
