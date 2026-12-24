"""Help with writing.

A brief can start from whatever a brand has (`kol.paste`): the link to its product, an old brief, notes. It's read in a job and fills in the form. Nothing is made from it before
somebody looked at it.

Scripts (`kol.script`) are something to start from, for each stage. A brand writes some and gives creators one: they read it after their yes, next to the brief. It isn't part of what they
agreed to. A creator can write their own, which nobody else sees. With a Claude key they're written from the brief, in a job; without one services/writer.py says what to show and when.
"""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import ai, config, links, makes, pasted, shop, words, writer
from .talk import tidy

LANGS = [("en_US", "English"), ("ms_MY", "Malay"), ("zh_CN", "Chinese")]
MOST = 10  # scripts for one stage, from one side
LONGEST = 4000


class KolPaste(models.Model):
    _name = "kol.paste"
    _description = "What a brand pasted to start a brief from"
    _order = "id desc"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    text = fields.Text(readonly=True)
    link = fields.Char(readonly=True)
    state = fields.Selection([("reading", "Reading it"), ("ready", "Read"), ("failed", "Couldn't be read")], default="reading", required=True)
    found = fields.Json(readonly=True)

    @api.model
    def _start(self, user, text):
        """Keep what they pasted, and read it: a link in a job, notes at once when Claude isn't there to make a brief of them."""
        text = (text or "").replace("\r", "").strip()[:12000]
        if len(text) < 5:
            raise UserError(_("Paste a link or a few sentences first."))
        alone = links.web(text) if not re.search(r"\s", text) else ""
        first = alone or links.web(pasted.link(text))
        paste = self.sudo().create({"user_id": user.id, "text": "" if alone else text, "link": first})
        if alone or config.get(self.env, "anthropic_api_key"):
            paste.with_delay(priority=1, max_retries=1, description="Read what a brand pasted")._read_it()
        else:
            paste._as_typed()
        return paste

    def _as_typed(self):
        """Notes without Claude: what has a label goes where it belongs, a short first line is the product, and the rest is what it is."""
        for paste in self:
            paste.write({"state": "ready", "found": pasted.sort(paste.text, fields.Date.context_today(paste))})

    def _read_it(self):
        """In a job: a page takes a few seconds, Claude too."""
        for paste in self.sudo().exists().filtered(lambda p: p.state == "reading"):
            page = {}
            if paste.link:
                try:
                    page = shop.look(paste.link)
                except shop.NotRead as exc:
                    if not paste.text:
                        paste.write({"state": "failed", "found": {"why": str(exc)}})
                        continue
            found = pasted.sort(paste.text, fields.Date.context_today(paste)) if paste.text else {}
            found.update({k: v for k, v in (("product", page.get("product")), ("description", page.get("about"))) if v and not found.get(k)})
            if config.get(self.env, "anthropic_api_key"):
                try:
                    said = ai.write_brief(self.env, "\n\n".join(filter(None, [paste.text, page.get("text")])))
                    found.update({k: v for k, v in {**said, "product": said["product"][:120], "description": pasted.clean(said["description"])[:4000], "must_do": said["must_do"][:1500],
                                                    "must_not": said["must_not"][:1000], "teaser": said["teaser"][:90]}.items() if v})
                except ai.AIError:
                    pass
            paste.write({"state": "ready", "found": found})

    def _form(self):
        """What goes into the brief's form."""
        self.ensure_one()
        found = self.found if isinstance(self.found, dict) else {}
        return {**{k: found.get(k) or "" for k in ("product", "description", "must_do", "must_not", "teaser", "avoid", "objective", "start_date", "end_date", "brand")},
                "budget": f"{found['budget']:.0f}" if found.get("budget") else "", "product_url": self.link or ""}

    def _ticks(self):
        """The platforms and languages it names, as record numbers."""
        found = self.found if isinstance(self.found, dict) else {}
        return {"platforms": self.env["kol.platform"].sudo().search([("code", "in", found.get("platforms") or [])]).ids, "niches": [],
                "languages": self.env["kol.language"].sudo().search([("name", "in", found.get("languages") or [])]).ids}

    def _waits(self):
        """Still being read. After a while nobody waits for it any more."""
        self.ensure_one()
        return self.state == "reading" and self.create_date > fields.Datetime.now() - timedelta(seconds=45)

    @api.autovacuum
    def _gc(self):
        self.sudo().search([("create_date", "<", fields.Datetime.now() - timedelta(days=1))]).unlink()


class KolScript(models.Model):
    _name = "kol.script"
    _description = "A script to start from"
    _order = "id"

    campaign_id = fields.Many2one("kol.campaign", required=True, ondelete="cascade", index=True)
    stage_id = fields.Many2one("kol.stage", ondelete="cascade", index=True)
    partner_id = fields.Many2one("res.partner", "Creator", ondelete="cascade", index=True, help="Whose own it is. Empty: the brand's.")
    user_id = fields.Many2one("res.users", ondelete="set null")
    lang = fields.Selection(LANGS, default="en_US", required=True)
    idea = fields.Char("What they had in mind")
    title = fields.Char()
    text = fields.Text()
    state = fields.Selection([("writing", "Being written"), ("ready", "Ready")], default="writing", required=True)
    by = fields.Selection([("claude", "Claude"), ("outline", "InstaKOL, by itself"), ("hand", "By hand")])
    given = fields.Boolean("Creators start from this one")

    def _parts(self):
        self.ensure_one()
        return writer.parts(self.text)

    def _facts(self):
        """What Claude reads: the brief and what is made. No price, no fee, no name of anybody."""
        self.ensure_one()
        campaign, stage = self.campaign_id.with_context(lang="en_US"), self.stage_id.with_context(lang="en_US")
        before = self.search([("campaign_id", "=", campaign.id), ("stage_id", "=", stage.id), ("partner_id", "=", self.partner_id.id), ("state", "=", "ready"), ("id", "!=", self.id)], limit=MOST)
        facts = {
            "what_is_made": makes.says(stage.make, stage.qty) if stage else "1 post", "length": makes.LENGTHS.get(stage.length) or (None if stage.make == "story" else "30 to 60 seconds, unless it's made of photos"),
            "stage": stage.name or None, "product": campaign.product_name or campaign.name, "brief": (campaign.brief or "")[:4000], "every_post_needs": campaign.must_do or None, "leave_out": campaign.must_not or None,
            "to_say_in_this_stage": stage.words or None, "what_the_brand_wants_most": dict(campaign._fields["objective"].selection).get(campaign.objective), "their_own_idea": self.idea or None,
            "written_before": [s.title or (s._parts() or [("", "")])[0][1][:120] for s in before] or None}
        if self.partner_id:
            who = self.partner_id.sudo().with_context(lang="en_US")
            facts["the_creator"] = {"posts_about": who.kol_niche_ids.mapped("name"), "speaks": who.kol_language_ids.mapped("name")}
        return {k: v for k, v in facts.items() if v}

    def _outline(self):
        """Without Claude, or when it can't: what to show and when."""
        for script in self:
            campaign, stage = script.campaign_id, script.stage_id
            turn = self.search_count([("campaign_id", "=", campaign.id), ("stage_id", "=", stage.id), ("partner_id", "=", script.partner_id.id), ("id", "<", script.id)])
            name = " ".join(words._SIZE.sub(" ", campaign.product_name or campaign.name or "").split()) or campaign.name
            script.write({"state": "ready", "by": "outline", "text": writer.outline(
                stage.make or "any", stage.length, script.lang, name, campaign.niche_ids[:1].with_context(lang="en_US").name or "", campaign.objective, campaign.must_do, campaign.must_not, turn, stage.qty or 1, script.idea or "")})

    def _write_it(self):
        """In a job."""
        for script in self.sudo().exists().filtered(lambda s: s.state == "writing"):
            try:
                said = writer.from_claude(ai.write_script(self.env, script._facts(), script.lang, "creator" if script.partner_id else "brand"), script.lang)
                if not said["text"]:
                    raise ai.AIError("An empty script.")
                script.write({"state": "ready", "by": "claude", "title": said["title"], "text": script._tidied(said["text"])})
            except ai.AIError:
                script._outline()

    def _tidied(self, text):
        """A brand's script is read by creators, so what is taken out of messages is taken out here too."""
        campaign = self.campaign_id.sudo()
        text = "\n".join(line.rstrip() for line in (text or "").replace("\r", "").strip().split("\n"))[:LONGEST]
        return text if self.partner_id or campaign.is_own else tidy(text, {v for v in campaign.booking_ids.mapped("client_price") if v})[0]

    def _waits(self):
        self.ensure_one()
        return self.state == "writing"

    def _change(self, text):
        self.ensure_one()
        text = self._tidied(text)
        if len(text) < 10:
            raise UserError(_("Write a few words first."))
        self.write({"text": text, "state": "ready", "by": self.by or "hand"})

    def _give(self, on=True):
        """The one creators start from: one for each stage and language."""
        for script in self.filtered(lambda s: not s.partner_id):
            if on:
                script.campaign_id.script_ids.filtered(lambda s: s.given and s.stage_id == script.stage_id and s.lang == script.lang and s != script).write({"given": False})
            script.given = on


class KolCampaignScripts(models.Model):
    _inherit = "kol.campaign"

    script_ids = fields.One2many("kol.script", "campaign_id")

    def _script_stages(self):
        """What a script can be for: the stages that aren't over, or the campaign itself when it has none."""
        self.ensure_one()
        return self.stage_ids.filtered(lambda s: not s.removed_on).sorted(lambda s: (s.start_date, s.id))

    def _scripts(self, stage, partner=None):
        """Those of the brand, or a creator's own."""
        self.ensure_one()
        return self.sudo().script_ids.filtered(lambda s: s.stage_id == stage and (s.partner_id == partner if partner else not s.partner_id))

    def _given(self, stage):
        """What the brand gave creators to start from, for somebody who said yes: in their language first."""
        self.ensure_one()
        return self._scripts(stage).filtered(lambda s: s.given and s.state == "ready").sorted(lambda s: (s.lang != self.env.lang, s.id))

    def _new_script(self, stage, lang, idea="", partner=None):
        """Start one. Without Claude it's there at once."""
        self.ensure_one()
        campaign, partner = self.sudo(), partner or self.env["res.partner"]
        if len(campaign._scripts(stage, partner)) >= MOST:
            raise UserError(_("That's enough to choose from. Delete one to write another."))
        idea = " ".join((idea or "").split())[:200]
        script = self.env["kol.script"].sudo().create({"campaign_id": campaign.id, "stage_id": stage.id, "partner_id": partner.id, "user_id": self.env.uid, "lang": lang if lang in dict(LANGS) else "en_US",
                                                       "idea": idea if partner or campaign.is_own else tidy(idea)[0]})
        if config.get(self.env, "anthropic_api_key") and not self.env.context.get("kol_no_ai"):
            script.with_delay(priority=2, max_retries=2, description=f"A script for {campaign.code}")._write_it()
        else:
            script._outline()
        return script

    def _own_script(self, stage, lang, text, title=""):
        """One that somebody wrote elsewhere, given to creators straight away."""
        self.ensure_one()
        script = self.env["kol.script"].sudo().create({"campaign_id": self.id, "stage_id": stage.id, "user_id": self.env.uid, "lang": lang if lang in dict(LANGS) else "en_US", "by": "hand", "title": " ".join((title or "").split())[:80]})
        script._change(text)
        script._give()
        return script
