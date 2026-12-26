"""Who does which stages. Creators are picked for a whole group: someone counts only when they can do everything the group does, at one price for
all of it. When somebody drops out, their unfinished stages go to one other person, or the money goes back.
"""
from odoo import _, fields, models

from ..services import config, makes, mix, notes


class KolCampaignCasting(models.Model):
    _inherit = "kol.campaign"

    # ------------------------------------------------------------ what one creator would cost

    def _price_for(self, partner, make):
        """(account, fee for one, what they call it) for this creator, or None when they can't make it."""
        if make == "any":
            offers = self._offers(partner)
            return max(offers, key=lambda o: self._worth(partner, o[0]) / o[1]) if offers else None
        if make == "clip":
            return self._price_for_clip(partner)
        platform = makes.MAKES[make][2]
        account = partner.kol_account_ids.filtered(lambda a: a.platform == platform).sorted("followers", reverse=True)[:1]
        prices = {}
        for rate in partner.kol_rate_ids.filtered(lambda r: r.platform == platform and r.price > 0).sorted("odd"):  # the one brands read on their page comes first
            kind = makes.kind(platform, rate.content_format)
            if kind and (kind not in prices or rate.odd == prices[kind][2] and rate.price < prices[kind][0]):
                prices[kind] = (rate.price, rate.content_format or "", rate.odd)
        if account and make in prices:
            return account, self._with_ads(prices[make][0], make), prices[make][1]
        usual = makes.GUESSED.get(make, ("",))[0]
        if account and usual in prices:  # no price for this yet: a share of their usual one, which they see before they say yes
            return account, self._with_ads(makes.guess(make, prices[usual][0]), make), makes.MAKES[make][0].split(" ", 1)[-1].capitalize()
        return None

    def _price_for_clip(self, partner):
        """A video they film and the brand posts. No audience comes with it, so it's a part of their lowest usual price, unless they named one."""
        rates, wanted = partner.kol_rate_ids.filtered(lambda r: r.price > 0), set(self.platform_ids.mapped("code"))
        named = rates.filtered(lambda r: makes.kind(r.platform, r.content_format) == "clip").sorted(lambda r: (r.odd, r.price))[:1]
        usual = rates.filtered(lambda r: not r.apart).sorted(lambda r: (r.light, r.odd, r.price))[:1]
        accounts = partner.kol_account_ids.sorted("followers", reverse=True)
        account = accounts.filtered(lambda a: a.platform in wanted)[:1] or accounts[:1]
        if not account or not (named or usual):
            return None
        return account, self._with_ads(named.price or makes.guess("clip", usual.price), "clip"), "Video for the brand"

    def _group_offer(self, partner, stages, total=0):
        """[(stage, account, fee, what they call it)] for this creator doing all of these stages, or None. `total` is a price they asked for
        everything: it is spread over the stages the way their usual prices would be."""
        parts = []
        for stage in stages:
            found = self._price_for(partner, stage.make)
            if not found and total and stage.make != "any":  # they named one price for all of it, so what each part costs doesn't matter much
                account = partner.kol_account_ids.filtered(lambda a, on=makes.MAKES[stage.make][2]: not on or a.platform == on).sorted("followers", reverse=True)[:1]
                found = (account, makes.TYPICAL[stage.make]["mid"][0], "") if account else None
            if not found:
                return None
            parts.append((stage, found[0], found[1] * stage.qty * makes.hours(stage.make, stage.length), found[2]))
        if total and parts:
            usual, left, spread = sum(p[2] for p in parts), total, []
            for i, (stage, account, fee, kind) in enumerate(parts):
                part = left if i == len(parts) - 1 else round(total * fee / usual)
                spread.append((stage, account, part, kind))
                left -= part
            parts = spread
        return parts

    def _group_options(self, group, taken, stages=None):
        """Everyone who could do this group's work, the way services/mix.py wants them: (worth, price, who, parts)."""
        marked, stages, found = self.env["kol.booking"]._with_markup, stages or group._open_stages(), []
        if not stages:
            return []
        simple = len(stages) == 1 and stages.make == "any"  # each of their accounts is a separate way to do it
        for partner, weight in self._fitting(taken):
            asked = self._asked(partner) if self._hears(partner) else None
            if asked and asked.group_id and asked.group_id != group:
                continue  # they asked for something else on this campaign
            if simple:
                ways = [[(stages, account, fee * (1 if asked else stages.qty), kind)] for account, fee, kind in self._offers(partner)]
            else:
                parts = self._group_offer(partner, stages, asked.price if asked else 0)
                ways = [parts] if parts else []
            for parts in ways:
                if not makes.fits(group.size, max(account.followers or 0 for _stage, account, _fee, _kind in parts)):
                    continue
                worth = weight * sum(stage.qty * self._worth(partner, account, stage.make) for stage, account, _fee, _kind in parts)
                if worth > 0 or partner in self.first_ids:  # somebody asked for by name counts too when nobody knows yet how often they're watched
                    found.append((worth, sum(marked(fee) for _stage, _account, fee, _kind in parts), partner.id, parts))
        return found

    def _book_group(self, group, option):
        """Put a creator on every stage of a group. Nothing is offered yet."""
        _worth, _price, partner_id, parts = option
        Booking, Rate = self.env["kol.booking"].sudo(), self.env["kol.rate"]
        hit = (self.match_cache or {}).get(str(partner_id)) or {}
        booked = Booking.browse()
        for stage, account, fee, kind in parts:
            made = Rate._one(account.platform, kind) if stage.make == "any" and stage.qty == 1 else makes.says(stage.make, stage.qty)
            booked |= Booking.create({
                "campaign_id": self.id, "group_id": group.id, "stage_id": stage.id, "partner_id": partner_id, "account_id": account.id, "proposed_rate": fee,
                "client_price": Booking._with_markup(fee), "deliverables": made, "posts_expected": stage.qty, "match_score": hit.get("score") or 0,
                "match_reason": hit.get("reason") or "", "match_concerns": hit.get("concerns") or "", "state": "shortlisted"})
        return booked

    # ------------------------------------------------------------ the plan

    def _cast(self, keep):
        """Fill every group from the budget, keeping whoever is on the plan already. Returns how many creators were added."""
        self.ensure_one()
        self._match_own()
        groups = self.group_ids.filtered(lambda g: not g.is_own and g._open_stages())
        taken, most = self.booking_ids.filtered(lambda b: b.state not in ("cancelled", "declined")).partner_id, config.get_int(self.env, "max_creators", 12)
        money = self.budget - sum(keep.mapped("client_price"))
        if not groups:
            return 0

        def look():
            return {g: self._group_options(g, taken) for g in groups}
        options, open_places = look(), {}
        if len(groups) == 1 and not groups.wanted:  # as many as the budget buys
            open_places[groups] = most - len(keep.partner_id)
            if self._explain(mix.closest(options[groups], money, open_places[groups], 50)):
                options = look()
            chosen = [mix.choose(options[groups], money, open_places[groups])]
        else:
            for g in groups:
                open_places[g] = min(g.wanted or 3, most) - len(keep.filtered(lambda b, me=g: b.group_id == me).partner_id)
            first = mix.share([(options[g], open_places[g]) for g in groups], money)
            each = max(4, 50 // len(groups))
            near = [o[mix.WHO] for row in first for o in row] + [who for g in groups for who in mix.closest(options[g], money / len(groups), max(open_places[g], 1), each)]
            if self._explain(list(dict.fromkeys(near))[:50]):
                options = look()
                first = mix.share([(options[g], open_places[g]) for g in groups], money)
            chosen = first
        for group, plan in zip(groups, chosen):
            for option in plan:
                self._book_group(group, option)
        return sum(len(plan) for plan in chosen)

    def _match_own(self):
        """The company's own creators on this calendar: one booking for each of their stages, at the fee on its list. They aren't InstaKOL's to pick
        or to price."""
        self.ensure_one()
        Booking, today = self.env["kol.booking"].sudo(), fields.Date.context_today(self)
        for group in self.group_ids.filtered("is_own"):
            stages, mine = group._open_stages(), self.booking_ids.filtered(lambda b, me=group: b.group_id == me)
            if self.state == "draft":
                mine.filtered(lambda b: b.partner_id not in group.link_ids.partner_id or b.stage_id not in stages).unlink()
                mine = mine.exists()
            for link in group.link_ids:
                for stage in stages.filtered(lambda s: self.state == "draft" or s.end_date >= today):
                    known = mine.filtered(lambda b, s=stage, p=link.partner_id: b.stage_id == s and b.partner_id == p)
                    others = mine.filtered(lambda b, p=link.partner_id: b.partner_id == p and b.proposed_rate and b.posts_expected)[:1]  # what they get here for one post, when that was typed
                    fee, account = round((others.proposed_rate / others.posts_expected if others else link.fee or 0.0) * stage.qty, 2), self._own_account(link, stage.make)
                    made = {"account_id": account.id, "deliverables": self.own_deliverables if stage.make == "any" and self.own_deliverables else makes.says(stage.make, stage.qty), "posts_expected": stage.qty}
                    if known:
                        known.filtered(lambda b: b.state == "proposed" and b.posts_expected != stage.qty).write({"proposed_rate": fee, "client_price": fee})
                        known.filtered(lambda b: b.state == "proposed").write(made)
                    else:
                        Booking.create({"campaign_id": self.id, "group_id": group.id, "stage_id": stage.id, "partner_id": link.partner_id.id, "proposed_rate": fee, "client_price": fee, "state": "proposed", **made})

    @staticmethod
    def _own_account(link, make):
        platform, accounts = makes.MAKES[make][2], link.account_ids.sorted("followers", reverse=True)
        return accounts.filtered(lambda a: a.platform == platform)[:1] or accounts[:1]

    # ------------------------------------------------------------ when someone drops out

    def _recast(self):
        """Give the places that came free to other creators: one person for everything the one who left still had to do."""
        self.ensure_one()
        if self.cancelled_on or self.state not in ("approved", "running"):
            return
        for group in self.group_ids.filtered(lambda g: not g.is_own):
            for _i in range(20):
                short = group._open_stages().filtered(lambda s: s.sold and s._still_time() and len(s._here()) < s.places)
                everyone = self._all("booking_ids").partner_id
                found = mix.choose(self._group_options(group, everyone, short), self.amount_free, 1) if short else []
                if not found:
                    break
                booked = self._book_group(group, found[0])
                booked._send_offer()
                self._join_extra(group, booked.partner_id)
                notes.post(self, _("%s offered as a replacement.", booked.partner_id.name))
        self._settle_pitches()

    def _sell(self):
        """The campaign is paid (or its own creators can start): what is on the calendar now is what was agreed."""
        today = fields.Date.context_today(self)
        for campaign in self._staged():
            for stage in campaign.stage_ids.filtered(lambda s: not s.sold and not s.removed_on):
                here = stage._here()
                stage.write({"sold": True, "places": len(here.partner_id), "first_start": stage.start_date} if here else {"removed_on": today})
            campaign._sync_dates()
