"""Lists of creators to use again: saved from ticks or from a campaign, copied, shared by a link, and asked first in the next campaign.

A company's list holds creators it knows: its own (kol.brand.creator), and those from InstaKOL who said yes to one of its campaigns. The team's lists hold anybody. A list never holds
a fee: what a company typed about somebody stays on its own entry, and prices come with a plan.
"""
import secrets
from collections import Counter
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import hmac

from ..services import config, makes, mix
from .selfserve import ACCEPTED

MOST_LISTS, MOST_ON_ONE = 100, 500


class KolRoster(models.Model):
    _name = "kol.roster"
    _description = "A list of creators to use again"
    _order = "name, id"

    company_id = fields.Many2one("res.partner", "Company", ondelete="cascade", index=True, help="Empty: a list of the team.")
    name = fields.Char(required=True)
    partner_ids = fields.Many2many("res.partner", "kol_roster_partner_rel", string="Creators")
    token = fields.Char(copy=False, index=True, groups="base.group_system", help="Whoever has the link sees the list, without fees or contacts.")

    @api.model
    def _of(self, company=None):
        """The company's lists, or the team's. Somebody who only sees some of its brands gets the lists they made themselves."""
        found, user = self.sudo().search([("company_id", "=", company.id if company else False)]), self.env.user
        return found.filtered(lambda r: r.create_uid == user) if company and user.sudo().kol_house_ids else found

    @api.model
    def _worked_with(self, company, user=None):
        """InstaKOL creators who said yes to a campaign this company bought. It knows their names already."""
        jobs = self.env["kol.booking"].sudo().search([
            ("campaign_id.client_id.commercial_partner_id", "=", company.id), ("campaign_id.is_practice", "=", False), ("is_own", "=", False), ("state", "in", ACCEPTED),
            *([("campaign_id.house_id", "in", user.sudo().kol_house_ids.ids)] if user and user.sudo().kol_house_ids else [])])
        return jobs.partner_id.filtered(lambda p: p.active and not p.kol_closed_on)

    @api.model
    def _own(self, company):
        """{creator: the company's own entry for them}"""
        return {link.partner_id: link for link in self.env["kol.brand.creator"].sudo().search([("brand_id", "=", company.id)])}

    def _here(self):
        """Who is on it now. Somebody a company took off its own list, or who closed their account, isn't."""
        self.ensure_one()
        people = self.sudo().partner_ids.filtered(lambda p: p.active and not p.kol_closed_on)
        if not self.company_id:
            return people
        known = self._worked_with(self.company_id)
        for partner in self._own(self.company_id):
            known |= partner
        return people & known

    @api.model
    def _put(self, company, name, partners):
        """Add these to the company's list with that name, or start it. Gives (the list, how many are new on it)."""
        name, Roster = " ".join((name or "").split())[:60], self.sudo()
        if not name:
            raise UserError(_("Give the list a name."))
        lists = Roster._of(company)
        roster = lists.filtered(lambda r: (r.name or "").lower() == name.lower())[:1]
        if not roster and len(lists) >= MOST_LISTS:
            raise UserError(_("That's the most lists there can be. Delete one first."))
        if company:
            partners = partners.filtered(lambda p, known=set(Roster._own(company)) | set(Roster._worked_with(company)): p in known)
        partners = partners.filtered(lambda p: p.is_kol and not p.kol_sample)
        roster = roster or Roster.create({"company_id": company.id if company else False, "name": name})
        fresh = (partners - roster.partner_ids)[:max(0, MOST_ON_ONE - len(roster.partner_ids))]
        roster.partner_ids = [(4, p.id) for p in fresh]
        return roster, len(fresh)

    def _rename(self, name):
        self.ensure_one()
        name = " ".join((name or "").split())[:60]
        if not name:
            raise UserError(_("Give the list a name."))
        if name.lower() in [r.name.lower() for r in self._of(self.company_id) - self]:
            raise UserError(_("You already have a list called %s.", name))
        self.sudo().name = name

    def _twin(self):
        """A copy to change, under a name of its own."""
        self.ensure_one()
        names, n = {r.name.lower() for r in self._of(self.company_id)}, 2
        while f"{self.name[:52]} {n}".lower() in names:
            n += 1
        if len(names) >= MOST_LISTS:
            raise UserError(_("That's the most lists there can be. Delete one first."))
        return self.sudo().create({"company_id": self.company_id.id, "name": f"{self.name[:52]} {n}", "partner_ids": [(6, 0, self._here().ids)]})

    def _share(self, on=True):
        """The secret link, made or taken back. A new one never opens an old list."""
        self.ensure_one()
        me = self.sudo()
        me.token = (me.token or secrets.token_urlsafe(24)) if on else False
        return me.token

    def _rows(self):
        """Everyone on it with their public numbers, biggest first: {partner, link, name, own, accounts, followers}. Nothing here is a fee or a contact."""
        self.ensure_one()
        own, rows = self._own(self.company_id) if self.company_id else {}, []
        for partner in self._here():
            link = own.get(partner)
            accounts = (link.with_context(active_test=False).account_ids if link else partner.kol_account_ids).sorted("followers", reverse=True)
            rows.append({"partner": partner, "link": link, "own": bool(link), "name": link.name if link else partner.name, "accounts": accounts, "followers": sum(accounts.mapped("followers"))})
        return sorted(rows, key=lambda r: (-r["followers"], r["name"] or ""))

    def _alike(self):
        """What most of them have in common, to look for more like them: {niches, languages, platforms}."""
        self.ensure_one()
        people = self._here()

        def usual(records, most):
            seen = Counter(r for r in records)
            return [r.id for r, n in seen.most_common(most) if n * 3 >= len(people)]
        return {"niches": usual([n for p in people for n in p.kol_niche_ids], 3), "languages": usual([lang for p in people for lang in p.kol_language_ids], 2),
                "platforms": self.env["kol.platform"].sudo().search([("code", "in", [c for c, n in Counter(a.platform for p in people for a in p.kol_account_ids).most_common(3) if n * 3 >= len(people)])]).ids}


class KolCampaignFirst(models.Model):
    _inherit = "kol.campaign"

    first_ids = fields.Many2many("res.partner", "kol_campaign_first_rel", string="Asked first", help="Creators this company worked with before. They get the first places, at their own price.")
    only_first = fields.Boolean("Nobody else")

    # ------------------------------------------------------------ a brand that picks for itself

    def _others(self, group, most=30, everyone=True):
        """Everyone else who could do this group's work, the best for the money first, each in the one way that brings most. Without `everyone`: those
        this company knows or asked for, and those who make posts about its subject, when there are any."""
        self.ensure_one()
        best, score = {}, lambda option: option[mix.WORTH] / max(option[mix.PRICE], 1)
        for option in self._group_options(group, self.booking_ids.partner_id):
            if option[mix.WHO] not in best or score(option) > score(best[option[mix.WHO]]):
                best[option[mix.WHO]] = option
        known, People = (self.env["kol.roster"]._worked_with(self.client_id.commercial_partner_id) | self.first_ids).ids, self.env["res.partner"].sudo()
        close = [who for who in best if who in known or People.browse(who).kol_niche_ids & self.niche_ids] if self.niche_ids and not everyone else []
        return sorted([option for who, option in best.items() if not close or who in close], key=lambda option: (option[mix.WHO] not in known, -score(option)))[:most]

    def _choice(self, group, option):
        """What stands for one creator on the page where a brand picks. It says nothing about who that is, and is another one on every campaign."""
        return hmac(self.env(su=True), "kol-choose", f"{self.id}-{group.id}-{option[mix.WHO]}")[:24]

    def _choose(self, keep, choices):
        """The brand's own pick: `keep` stays on the plan, everybody else goes, and `choices` come on. The budget follows when that costs more."""
        self.ensure_one()
        here = self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.is_own)
        keep, groups = (here & keep)._packs_whole(), self.group_ids.filtered(lambda g: not g.is_own and g._open_stages())
        seen, fresh = set(keep.partner_id.ids), []
        for group in groups:
            for option in self._others(group, 10_000):
                if option[mix.WHO] not in seen and self._choice(group, option) in choices:
                    seen.add(option[mix.WHO])
                    fresh.append((group, option))
        most = config.get_int(self.env, "max_creators", 12)
        if not seen:
            raise UserError(_("Tick at least one creator."))
        if len(seen) > most:
            raise UserError(_("A plan holds %s creators. Take some off first.", most))
        (here - keep).unlink()
        for group, option in fresh:
            self._book_group(group, option)
        known = self.env["kol.roster"]._worked_with(self.client_id.commercial_partner_id)
        self.first_ids |= known.filtered(lambda p: p.id in {option[mix.WHO] for _group, option in fresh})
        for group in groups.filtered("wanted"):
            group.wanted = len(self.booking_ids.filtered(lambda b, me=group: b.group_id == me and b.state == "shortlisted").partner_id) or group.wanted
        cost = sum(self.booking_ids.filtered(lambda b: b.state == "shortlisted" and not b.is_own).mapped("client_price"))
        self.budget = max(self.budget, cost)
        self._settle_pitches()
        return len(fresh)

    def _known_already(self, partner):
        """Whether the brand put this creator on the campaign itself, so there is no name to hide."""
        self.ensure_one()
        return partner in self.first_ids

    def _filter_candidates(self):
        return super()._filter_candidates() | self.first_ids

    def _fitting(self, taken):
        """Whoever was asked for by name counts, whatever the brief says about topics. Only what they said themselves stops it."""
        found = super()._fitting(taken | self._said_no())
        if not (self.first_ids or self.only_first):  # whoever closed their account isn't among them any more, and that doesn't open it to others
            return found
        here, busy = {partner.id for partner, _weight in found}, self._busy_people()
        gone = self.pitch_ids.filtered("turned_down").partner_id
        more = [(p, 1.0) for p in self.first_ids - taken - gone - busy if p.id not in here and p.email and p.active and p.kol_stage != "prospect" and not self._clashes(p)]
        return [f for f in found if f[0] in self.first_ids or not self.only_first] + more

    def _said_no(self):
        """Who was asked alone for this product last month and took none of it: "Ask other creators" is about the others. Whoever the company asks for by name is asked again."""
        self.ensure_one()
        near = [("ended_how", "in", ("no", "late", "looked", "withdrew")), ("ended_at", ">", fields.Datetime.now() - timedelta(days=30)), ("campaign_id.only_first", "=", True),
                ("campaign_id.product_name", "=", self.product_name), ("campaign_id.client_id.commercial_partner_id", "=", self.client_id.commercial_partner_id.id)]
        asked = self.env["kol.booking"].sudo().search(near) if self.product_name else self.env["kol.booking"]
        return asked.filtered(lambda b: not b._mine().filtered(lambda job: job.state in ACCEPTED)).partner_id - self.first_ids

    def _only_one(self):
        """The one creator this is about, when nobody else may be asked."""
        self.ensure_one()
        alone = self.only_first and len(self.first_ids) == 1 and not any(self.group_ids.mapped("is_own"))
        return self.first_ids if alone and (self.state == "draft" or self.booking_ids.partner_id <= self.first_ids) else self.first_ids.browse()  # whoever closed their account isn't in `first_ids` any more, and was on it

    def _kinds_of_one(self):
        """What that creator can be booked for, the usual kind first: {make: what a brand pays}. Nothing for every other plan."""
        only = self._only_one()
        return dict(only._card_for("brand", only._page())) if only else {}

    def _theirs(self, hers, liked=(), at=""):
        """Which of that creator's kinds stands where a calendar would like one of `liked`: only what they have a price for, and on `at`, or where the brand wants it, if they can."""
        offered, wanted = [kind for kind in (*liked, *hers) if kind in hers], {at} if at else set(self.platform_ids.mapped("code"))
        return next((kind for kind in offered if makes.MAKES[kind][2] in wanted), offered[0])

    def _in_one_group(self, data):
        """That creator does all of it: a second group would stay empty, because nobody else is asked. So a shape, an older draft and what an app sends become one line,
        and a stage nobody gave a name is called what it is: a Reel that was a Story first doesn't keep that name."""
        if not data["rows"] or not self._only_one() or any(row["own"] for row in data["rows"]):
            return data
        mine = data["rows"][0]
        return {**data, "rows": [{**mine, "n": 0, "size": "any"}], "stages": [{**stage, "row": mine["id"], "name": makes.called(stage["make"]) if stage["name"] in makes.NAMELESS else stage["name"]} for stage in data["stages"]]}

    def _after_a_no(self):
        """What the payment page says about a creator who turns it down."""
        return "If the creator says no, the money comes back to you." if self._only_one() else "Creators who decline are replaced or refunded."

    def _row_name(self, group):
        """What a line of the calendar is called: its group, or the one creator all of it is about."""
        return self._only_one()._first() or group.name

    def _did_one(self):
        """The creator who did one thing for a brief that was about them alone: the short brief can hold all of it again."""
        return self._only_one() & self.booking_ids.filtered(lambda b: b.state in ACCEPTED).partner_id if self._one_stage().qty == 1 else self.first_ids.browse()

    def _left_out(self):
        """Those the brand asked for by name, when none of them is on its plan: {who, price, can}. `price`: when that's what is in the way. `can`: the brand took them off itself. Otherwise they can't do it, and why is theirs to say."""
        self.ensure_one()
        if self.state != "draft" or self.ask_only or not (self.first_ids or self.only_first) or self.first_ids & self.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id:
            return None
        costs = self._first_costs()
        return {"who": self.first_ids._first() if len(self.first_ids) == 1 else "", "price": costs if costs > self.budget else 0, "can": 0 < costs <= self.budget}

    def _first_costs(self):
        """What one of those the brand asked for by name costs at least, for everything the plan has them do. 0 when none of them can."""
        self.ensure_one()
        return min([option[mix.PRICE] for group in self.group_ids for option in self._group_options(group, self.first_ids.browse()) if option[mix.WHO] in self.first_ids.ids], default=0)

    def _budget_for_one(self):
        """A plan about one creator has no budget of its own: it's what they cost for everything they're asked to do. Only where that's one
        amount: when they may post anywhere, each of their accounts has another price, and the budget stays the most the brand wants to spend."""
        for campaign in self.sudo().filtered(lambda c: c._only_one() and c.stage_ids and "any" not in c.stage_ids.mapped("make")):
            costs = campaign._first_costs()
            if costs:
                campaign.budget = max(costs, float(config.get(self.env, "min_budget") or 0))

    def _calendar_save(self, clean):
        result = super()._calendar_save(clean)
        self._budget_for_one()
        return result

    def _cast(self, keep):
        """The first places go to those the brand asked for: as many of them as the money reaches."""
        booked = self.booking_ids.browse()
        if self.first_ids:
            most, money = config.get_int(self.env, "max_creators", 12), self.budget - sum(keep.mapped("client_price"))
            taken = self.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id
            for group in self.group_ids.filtered(lambda g: not g.is_own and g._open_stages()):
                places = (min(group.wanted, most) if group.wanted else most) - len(keep.filtered(lambda b, me=group: b.group_id == me).partner_id)
                best = {}
                for option in self._group_options(group, taken):
                    if option[mix.WHO] in self.first_ids.ids and (option[mix.WHO] not in best or option[mix.WORTH] / option[mix.PRICE] > best[option[mix.WHO]][mix.WORTH] / best[option[mix.WHO]][mix.PRICE]):
                        best[option[mix.WHO]] = option
                for option in sorted(best.values(), key=lambda o: o[mix.PRICE])[:max(places, 0)]:
                    if option[mix.PRICE] <= money:
                        money -= option[mix.PRICE]
                        booked |= self._book_group(group, option)
                taken |= booked.partner_id
        return len(booked.partner_id) + super()._cast(keep | booked)


class KolBrandCreatorLists(models.Model):
    _inherit = "kol.brand.creator"

    def _lists(self):
        """The company's lists this creator is on."""
        self.ensure_one()
        return self.env["kol.roster"]._of(self.brand_id).filtered(lambda r: self.partner_id in r.partner_ids)
