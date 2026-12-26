"""The campaign calendar: the first drawing from a shape, reading back what a brand dragged or typed, and drawing it as bars."""
import itertools
import json
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from ..services import config, dates, makes
from ..services.roster_csv import as_date, number
from ..services.words import contact
from .selfserve import ACCEPTED
from .stages import SIZES

SHORT_SIZE = {"any": "", "small": "small", "mid": "mid size", "big": "big"}
PER_DAY = 14  # pixels a day gets at least; the board scrolls sideways when that is wider than the screen


def between(value, low, high, default):
    """A whole number from a form or an app, kept inside its limits."""
    try:
        return max(low, min(high, int(float(str(value).strip()))))
    except (TypeError, ValueError, OverflowError):
        return default


class KolCampaignLayout(models.Model):
    _inherit = "kol.campaign"

    # ------------------------------------------------------------ the first drawing

    def _shape(self, shape, start, end, after=0, draft=False, links=None):
        """One of the shapes to start from, stretched to fit these dates: the same rows and stages as _calendar(). `links`: the company's own
        creators who do it, shared out over the rows, the biggest names first."""
        self.ensure_one()
        rows, wanted, today = makes.SHAPES.get(shape, makes.SHAPES["once"])[1], set(self.platform_ids.mapped("code")), fields.Date.context_today(self)
        only = makes.ONCE.get(shape) or (shape if shape in makes.MAKES else "" if shape in makes.SHAPES else "any")  # one stage: whatever suits everyone, or the one thing it says
        if only:
            rows = [("Creators", 0, "any", [({"live": "LIVE", "clip": "Videos", "story": "Story"}.get(only, "Post"), 0, 0, (only,), 1, draft, "")])]
        length = max((stage[2] for row in rows for stage in row[3]), default=0)
        window, seats, given = (end - start).days, sum(row[1] for row in rows) or 1, 0
        links = links.sorted(lambda l: -max(l.account_ids.mapped("followers") or [0])) if links else None
        drawn, stages, hers = [], [], {} if only else self._kinds_of_one()
        for order, (name, count, size, posts) in enumerate(rows):
            who = []
            if links:
                who = links[round(len(links) * given / seats):len(links) if order == len(rows) - 1 else round(len(links) * (given + count) / seats)].ids
                given += count
            drawn.append({"id": f"r{order}", "name": name, "n": count, "size": size, "own": bool(links), "who": who})
            for title, first, last, liked, qty, sees, words in posts:
                make = self._theirs(hers, liked) if hers else liked[0] if len(liked) == 1 else makes.pick(liked, wanted)
                stretch = window / length if length > 1 else 1
                begins = start + timedelta(days=round(first * stretch))
                ends = end if length == 0 else min(max(begins, start + timedelta(days=round(last * stretch))), max(end, begins))
                ready = today + timedelta(days=self._lead_days() + makes.MADE + makes.LOOK + makes.FIX)
                stages.append({"id": f"s{len(stages)}", "row": f"r{order}", "name": title, "make": make, "qty": qty if make == "story" else 1, "from": fields.Date.to_string(begins), "to": fields.Date.to_string(ends),
                               "after": max(1, min(after, makes.MAKES[make][4])) if after else makes.MAKES[make][3], "send": 3, "draft": sees and (bool(only) or begins >= ready), "words": words, "long": "h1" if make == "live" else ""})
        self._fit_counts(drawn, stages)
        return self._in_one_group({"rows": drawn, "stages": stages})

    def _fit_counts(self, rows, stages):
        """Fewer creators in a ready-made calendar when the budget doesn't reach, so the first thing a brand sees is what it can buy, not how far over it
        is. Every group keeps its share as well as it can, and small creators come in when that keeps more than half of the people."""
        budget, typical = self.budget or 0, self._typical_prices()
        mine = [row for row in rows if row["n"] and not row["own"]]

        def each(row, size):
            return sum((typical.get(s["make"]) or typical["any"]).get(size, [0])[0] * s["qty"] * makes.hours(s["make"], s["long"]) for s in stages if s["row"] == row["id"])
        if not budget or not mine or sum(each(row, row["size"]) * row["n"] for row in mine) <= budget:
            return
        found = []
        for small in (False, True):
            costs = [each(row, "small" if small else row["size"]) for row in mine]
            for counts in itertools.product(*(range(1, row["n"] + 1) for row in mine)):
                share, cost = min(n / row["n"] for n, row in zip(counts, mine)), sum(n * price for n, price in zip(counts, costs))
                if cost <= budget:
                    found.append(((min(share, 0.5), not small, share, cost), small, counts))  # half of every group is enough to keep the size it was drawn with
        _score, small, counts = max(found) if found else (None, True, [1] * len(mine))
        for row, n in zip(mine, counts):
            row.update(n=n, size="small" if small else row["size"])

    def _lay_out(self, shape, start, end, after=0, draft=False, links=None):
        """Put the first calendar on a campaign."""
        self.ensure_one()
        campaign, drawn = self.sudo(), self._shape(shape, start, end, after, draft, links)
        campaign.group_ids.unlink()
        for order, row in enumerate(drawn["rows"]):
            group = self.env["kol.group"].sudo().create({"campaign_id": campaign.id, "sequence": order, "name": row["name"], "wanted": row["n"], "size": row["size"], "is_own": row["own"], "link_ids": [(6, 0, row["who"])]})
            for s in [s for s in drawn["stages"] if s["row"] == row["id"]]:
                self.env["kol.stage"].sudo().create({
                    "group_id": group.id, "name": s["name"], "make": s["make"], "qty": s["qty"], "start_date": s["from"], "end_date": s["to"], "after_days": s["after"], "send_days": s["send"],
                    "draft": s["draft"], "words": s["words"] or False, "length": s["long"] or False})
        campaign._sync_dates()

    def _again(self, today):
        """The days to suggest for running this once more: as long as it was, and late enough for everything it needs."""
        self.ensure_one()
        stages = self.stage_ids.filtered(lambda s: not s.removed_on)
        first, last = min(stages.mapped("start_date") or [self.start_date]), max(stages.mapped("end_date") or [self.end_date])
        start = today + timedelta(days=max(7, self._lead_days() + max([makes.ahead(s.make, s.draft) for s in stages], default=0) + 1))
        return start, start + (last - first)

    def _lay_like(self, like, links=None):
        """The calendar of an earlier campaign, stretched to fit this one's dates: the same groups and stages. `links`: the company's own creators
        who do it this time. Someone new goes in the first group."""
        self.ensure_one()
        campaign, old_stages, start = self.sudo(), like.sudo().stage_ids.filtered(lambda s: not s.removed_on), self.start_date
        if not old_stages:
            return self._lay_out("launch", start, self.end_date, links=links)
        first, length = min(old_stages.mapped("start_date")), (max(old_stages.mapped("end_date")) - min(old_stages.mapped("start_date"))).days
        stretch = (self.end_date - start).days / length if length else 1

        def moved(day):
            return start + timedelta(days=round((day - first).days * stretch))
        campaign.group_ids.unlink()
        mine = self.env["kol.brand.creator"].sudo().search([("brand_id", "=", self.client_id.commercial_partner_id.id)]) if links is None else links
        new = mine - like.sudo().group_ids.link_ids if links is not None else mine.browse()
        for order, old in enumerate(like.sudo().group_ids):
            stages, who = old.stage_ids.filtered(lambda s: not s.removed_on), (old.link_ids & mine) | new
            if not stages or (old.is_own and not who):
                continue
            new = mine.browse()
            group = self.env["kol.group"].sudo().create({"campaign_id": campaign.id, "sequence": order, "name": old.name, "wanted": old.wanted, "size": old.size, "is_own": old.is_own, "link_ids": [(6, 0, who.ids if old.is_own else [])]})
            for s in stages:
                self.env["kol.stage"].sudo().create({
                    "group_id": group.id, "name": s.name, "make": s.make, "qty": s.qty, "start_date": moved(s.start_date), "end_date": moved(s.end_date), "after_days": s.after_days, "send_days": s.send_days,
                    "draft": s.draft, "words": s.words, "length": s.length})
        campaign._sync_dates()

    def _one_stage(self):
        """The only stage of a campaign where everyone posts once, or nothing."""
        self.ensure_one()
        stages = self.stage_ids.filtered(lambda s: not s.removed_on)
        return stages if len(stages) == 1 and len(self.group_ids) == 1 else stages.browse()

    def _plain(self):
        """The same, when the brief form can hold all of it: one post wherever each creator does best, a LIVE, or a video the brand posts itself."""
        stage = self._one_stage()
        return stage if stage.make in makes.ONCE.values() and stage.qty == 1 and not stage.group_id.is_own else stage.browse()

    @api.model
    def _give_stages(self):
        """Plans made before there were stages get the one they always had."""
        for campaign in self.sudo().search([("is_self_serve", "=", True), ("is_own", "=", False), ("state", "=", "draft"), ("group_ids", "=", False), ("start_date", "!=", False), ("end_date", "!=", False)]):
            campaign._lay_out("once", campaign.start_date, campaign.end_date)
            stage = campaign.stage_ids
            campaign.booking_ids.filtered(lambda b: b.state == "shortlisted").write({"stage_id": stage.id, "group_id": stage.group_id.id})

    # ------------------------------------------------------------ out to the page, and back

    def _calendar(self):
        """What the page needs to draw it: rows, stages and the day it is."""
        self.ensure_one()
        day, hers = fields.Date.to_string, self._kinds_of_one()

        def named(s):
            """What it makes. For one creator that's always something they have a price for: a post that was left to them goes by what they're booked for, and an older calendar can have what only others made."""
            make = s.make if not hers or s.make in hers else self._theirs(hers, at=s.booking_ids[:1].account_id.platform)
            return {"make": make, "qty": s.qty if s.make in (make, "any") else 1}
        return self._in_one_group({
            "budget": int(self.budget or 0),
            "rows": [{"id": str(g.id), "name": g.name, "n": g.wanted, "size": g.size, "own": g.is_own, "who": g.link_ids.ids} for g in self.group_ids],
            "stages": [{"id": str(s.id), "row": str(s.group_id.id), "name": s.name, **named(s), "from": day(s.start_date), "to": day(s.end_date), "after": s.after_days,
                        "send": s.send_days, "draft": s.draft and s.make != "clip", "words": s.words or "", "long": s.length or ""} for s in self.stage_ids.filtered(lambda s: not s.removed_on)]})  # every video for the brand is looked at first: nobody ticked that

    @api.model
    def _calendar_typed(self, form):
        """The same, from the fields of the page without its script: r_12_name, s_40_from and so on."""
        def keys(letter):
            return list(dict.fromkeys(name.split("_")[1] for name in form if name.startswith(f"{letter}_") and name.count("_") >= 2))

        def get(letter, key, field, default=""):
            return form.get(f"{letter}_{key}_{field}", default)
        rows = [{"id": k, "name": get("r", k, "name"), "n": get("r", k, "n", "3"), "size": get("r", k, "size", "any"), "own": get("r", k, "own") == "1", "who": form.getlist(f"r_{k}_who")} for k in keys("r")]
        stages = [{"id": k, **{f: get("s", k, f) for f in ("row", "name", "make", "qty", "from", "to", "after", "send", "words", "long")}, "draft": get("s", k, "draft") == "1"} for k in keys("s")]
        return {"budget": form.get("budget") or "", "rows": rows, "stages": stages}

    @api.model
    def _calendar_tidy(self, data):
        """What a browser or an app sent, in the form of _calendar(): every field is there, and is what it should be. What it says isn't checked yet."""
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (ValueError, RecursionError):
                data = {}
        data = data if isinstance(data, dict) else {}

        def text(value, most=60):
            return str(value).replace("\x00", "").strip()[:most] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""

        def every(name, most):
            return [x for x in data.get(name) if isinstance(x, dict)][:most] if isinstance(data.get(name), list) else []
        return {
            "budget": int(min(number(text(data.get("budget"))), 1_000_000)) if text(data.get("budget")) else None,
            "rows": [{"id": text(r.get("id")), "name": text(r.get("name")), "n": between(r.get("n"), 0, 99, 3), "size": text(r.get("size")) or "any", "own": r.get("own") is True,
                      "who": [int(w) for w in map(text, r["who"] if isinstance(r.get("who"), list) else []) if w.isdecimal()][:400]} for r in every("rows", makes.MOST_GROUPS)],
            "stages": [{"id": text(s.get("id")), "row": text(s.get("row")), "name": text(s.get("name")), "make": text(s.get("make")) or "any", "qty": between(s.get("qty"), 1, 99, 1), "from": text(s.get("from")),
                        "to": text(s.get("to")), "after": between(s.get("after"), 1, 99, makes.MAKES.get(text(s.get("make")), makes.MAKES["any"])[3]), "send": between(s.get("send"), 1, 99, 3), "draft": s.get("draft") is True, "words": text(s.get("words"), 600), "long": text(s.get("long"))}
                       for s in every("stages", makes.MOST_STAGES)]}

    def _calendar_read(self, data):
        """Check what came back. (clean data, what is wrong): the same whether it was dragged, typed or sent by an app."""
        self.ensure_one()
        data = self._in_one_group(self._calendar_tidy(data))
        today, wrong, most = fields.Date.context_today(self), [], config.get_int(self.env, "max_creators", 12)
        mine = {link.id: link for link in self.env["kol.brand.creator"].sudo().search([("brand_id", "=", self.client_id.commercial_partner_id.id)])}
        rows, known, taken = [], set(), {}
        for row in data["rows"]:
            key, own = row["id"], row["own"] or self.is_own
            if not key or key in known:
                continue
            known.add(key)
            name = " ".join(row["name"].split())[:40] or _("Creators")
            who = [w for w in row["who"] if w in mine] if own else []
            for link in who:
                if link in taken:
                    wrong.append(_("%(who)s is in both %(one)s and %(two)s. Everyone can only be in one group.", who=mine[link].name, one=taken[link], two=name))
                taken[link] = name
            rows.append({"id": key, "name": name, "n": min(row["n"], most), "size": row["size"] if row["size"] in dict(SIZES) else "any", "own": own, "who": list(dict.fromkeys(who))[:200]})
        found = [r for r in rows if not r["own"]]
        for row in found:
            if not row["n"] and len(found) > 1:
                row["n"] = 3  # "as many as the budget buys" only means something for one group
        stages = []
        for s in data["stages"]:
            if s["row"] not in known:
                continue
            name, make = " ".join(s["name"].split())[:40] or _("Stage"), s["make"] if s["make"] in makes.MAKES else "any"
            start, end, draft = as_date(s["from"]), as_date(s["to"]), s["draft"]
            if not start or not end:
                wrong.append(_("%s needs a first and a last day.", name))
                continue
            end = max(start, end)
            soonest = today + timedelta(days=self._lead_days() + makes.ahead(make, draft))
            if start < soonest and not self.is_own:  # a company may have agreed everything with its own people already
                wrong.append(_("%(name)s can start on %(day)s at the earliest, so %(why)s.", name=name, day=format_date(self.env, soonest, date_format="d MMM"),
                               why=_("the video can be made") if make == "clip" else _("a draft can be made and answered") if draft else _("the parcel can arrive") if self.delivery == "ship" else _("there's time to answer")))
            if end > today + timedelta(days=400):
                wrong.append(_("%s ends more than a year from now.", name))
            reach = "" if any(r["own"] for r in rows if r["id"] == s["row"]) else contact(f"{name}\n{s['words']}", self.must_do or "")
            if reach:
                wrong.append(_("Creators read what to say in %(stage)s, so leave %(what)s out of it.", stage=name, what=reach))
            stages.append({"id": s["id"], "row": s["row"], "name": name, "make": make, "qty": min(s["qty"], makes.MOST_POSTS), "from": start, "to": end,
                           "after": min(s["after"], makes.MAKES[make][4]), "send": min(s["send"], 7), "draft": draft, "words": s["words"], "long": s["long"] if s["long"] in makes.LONG[make] else ""})
        if not stages:
            wrong.append(_("Put at least one stage on the calendar."))
        rows = [r for r in rows if any(s["row"] == r["id"] for s in stages)] or rows[:1]
        for row in rows:
            if row["own"] and not row["who"]:
                wrong.append(_("Tick who is in %s.", row["name"]))
        budget = self.budget if data["budget"] is None else data["budget"]
        least = float(config.get(self.env, "min_budget") or 0)
        if any(not r["own"] for r in rows) and budget < least:
            wrong.append(_("The minimum budget is %s.", f"{self.env.company.currency_id.symbol} {least:,.0f}"))
        return {"budget": budget, "rows": rows, "stages": stages}, wrong

    def _calendar_save(self, clean):
        """Make the calendar what the brand drew. Creators already on the plan stay as long as their group's work is the same."""
        self.ensure_one()
        self._require_state("draft")
        campaign = self.sudo()
        campaign._close_payment_page()
        work = {g: g._work() for g in campaign.group_ids}
        groups, kept = {}, self.env["kol.stage"].sudo()
        for order, row in enumerate(clean["rows"]):
            values = {"name": row["name"], "wanted": row["n"], "size": row["size"], "is_own": row["own"], "sequence": order, "link_ids": [(6, 0, row["who"])]}
            group = campaign.group_ids.filtered(lambda g, key=row["id"]: str(g.id) == key)
            group.write(values) if group else None
            groups[row["id"]] = group or self.env["kol.group"].sudo().create({**values, "campaign_id": campaign.id})
        for s in clean["stages"]:
            values = {"group_id": groups[s["row"]].id, "name": s["name"], "make": s["make"], "qty": s["qty"], "start_date": s["from"], "end_date": s["to"], "after_days": s["after"], "send_days": s["send"],
                      "draft": s["draft"], "words": s["words"] or False, "length": s["long"] or False}
            stage = campaign.stage_ids.filtered(lambda x, key=s["id"]: str(x.id) == key)
            stage.write(values) if stage else None
            kept |= stage or self.env["kol.stage"].sudo().create(values)
        gone, left = campaign.stage_ids - kept, campaign.group_ids - self.env["kol.group"].sudo().concat(*groups.values())
        asks = {g: campaign.pitch_ids.filtered(lambda p, g=g: (p.group_id or campaign.group_ids[:1]) == g) for g in work}
        self.env["kol.pitch"].sudo().concat(*(asks[g] for g in left if g in asks))._work_changed()
        campaign.booking_ids.filtered(lambda b: b.stage_id in gone or b.group_id in left).unlink()
        gone.unlink()
        left.unlink()
        for group in campaign.group_ids:
            on_plan = campaign.booking_ids.filtered(lambda b, g=group: b.group_id == g and b.state == "shortlisted")
            if group in work and work[group][2] != group._work()[2]:
                asks[group]._work_changed()
            if work.get(group) != group._work():
                on_plan.unlink()
            elif group.wanted and len(on_plan.partner_id) > group.wanted:  # fewer places now: the weakest matches go
                people = on_plan.partner_id.sorted(lambda p, plan=on_plan: -max(plan.filtered(lambda b: b.partner_id == p).mapped("match_score") or [0]))
                on_plan.filtered(lambda b, out=people[group.wanted:]: b.partner_id in out).unlink()
        used = {makes.MAKES[s.make][2] for s in campaign.stage_ids if s.make not in makes.ANYWHERE}
        if used and not campaign.stage_ids.filtered(lambda s: s.make == "any"):
            campaign.platform_ids = self.env["kol.platform"].sudo().search([("code", "in", list(used))])
        elif used - set(campaign.platform_ids.mapped("code")):
            campaign.platform_ids |= self.env["kol.platform"].sudo().search([("code", "in", list(used))])
        campaign.budget = clean["budget"]
        campaign._sync_dates()
        campaign._settle_pitches()

    # ------------------------------------------------------------ dates that have become too soon

    def _too_soon(self):
        """Stages that start before anyone could be ready, with the first day they could."""
        self.ensure_one()
        return [(s, s._soonest()) for s in self.stage_ids.filtered(lambda s: not s.removed_on and not s.sold) if s.start_date < s._soonest()] if not self.is_own else []

    def _push_back(self):
        """Move the whole calendar later by as many days as the most urgent stage needs."""
        late = self._too_soon()
        if not late:
            raise UserError(_("The dates are fine as they are."))
        days = timedelta(days=max((day - stage.start_date).days for stage, day in late))
        for stage in self.stage_ids.filtered(lambda s: not s.removed_on and not s.sold):
            stage.write({"start_date": stage.start_date + days, "end_date": stage.end_date + days})
        self._sync_dates()
        return days.days

    # ------------------------------------------------------------ the drawing

    def _board(self, live=False):
        """This campaign's calendar as bars. `live`: with how many have posted. A plan stands next to its price, so it gets less room."""
        self.ensure_one()
        stages, size = self.stage_ids.filtered(lambda s: not s.removed_on and (not live or s.sold)), {} if live else {"room": 540, "least": 10}
        return self._draw([{"name": self._row_name(group), "note": "" if self._only_one() else group._note(live), "stages": [
            {"name": s.name, "make": s.make, "qty": s.qty, "from": s.start_date, "to": s.end_date, "after": s.after_days, "send": s.send_days, "tally": s._tally() if live else {}}
            for s in stages.filtered(lambda s, g=group: s.group_id == g).sorted(lambda s: (s.start_date, s.end_date))]} for group in self.group_ids], **size)

    @api.model
    def _draw(self, groups, room=620, least=PER_DAY):
        """Rows of stages as bars, every position in hundredths of the calendar's width. `room`: the pixels there are for all days on a small laptop.
        `least`: what a day gets at least; it scrolls sideways when that doesn't fit."""
        stages = [s for group in groups for s in group["stages"]]
        if not stages:
            return None

        def results(s):
            return s["to"] + timedelta(days=s["after"] + s["send"])
        today, begins, ends = fields.Date.context_today(self), min(s["from"] for s in stages), max(results(s) for s in stages)
        first = min(begins - timedelta(days=2), max(today, begins - timedelta(days=21)))
        last = max(ends + timedelta(days=3), first + timedelta(days=27))

        def words(s):
            """The days a name takes beside its block."""
            return timedelta(days=-(-(len(s["name"]) * 8 + 14) // wide))

        def before(s):
            """At the far end the name of a short block stands in front of it."""
            return results(s) + words(s) > last and s["from"] - words(s) >= first
        for _again in range(3):  # a short block has its name after it, and that needs room too
            count = (last - first).days + 1
            wide = max(least, room // count)
            last = max([last] + [results(s) + timedelta(days=1) + words(s) for s in stages if ((s["to"] - s["from"]).days + 1) * wide <= 24 + len(s["name"]) * 7.7 and not before(s)])
        count = (last - first).days + 1

        def at(day):
            return round(100.0 * (day - first).days / count, 3)

        def say(day):
            return format_date(self.env, day, date_format="d MMM")
        named, free = [], first
        for day, days, name in dates.named(first, last):  # a name that would touch the one before it is left out; at the far end it stands before its last day
            long, end = timedelta(days=-(-(len(name) * 8 + 14) // wide)), day + timedelta(days=days)
            over = day + long > last + timedelta(days=1)
            fits = (end - long if over else day) >= free
            free = day + long if fits else free
            named.append({"at": at(max(day, first)), "width": round(100.0 * days / count, 3), "text": name if fits else "", "place": f"right:{round(max(0, 100 - at(end)), 3)}%" if over else f"left:{at(max(day, first))}%"})
        rows = []
        for group in groups:
            bars, lines = [], []
            for s in group["stages"]:
                name, days, tally, wait = s["name"], (s["to"] - s["from"]).days + 1, s["tally"], s["after"] + s["send"]
                made = f"{tally['posted']} of {tally['all']} {'in' if s['make'] == 'clip' else 'posted'}" if tally.get("all") else makes.says(s["make"], s["qty"])
                inside, both = days * wide > 24 + len(name) * 7.7, days * wide > 34 + (len(name) + len(made)) * 7.4
                done, ahead = results(s) + timedelta(days=1), not inside and before(s)
                until = done if inside or ahead else done + words(s)
                line = next((i for i, busy in enumerate(lines) if busy <= (s["from"] - words(s) if ahead else s["from"])), len(lines))
                lines[line:line + 1] = [until]
                tail = wait * wide
                bars.append({
                    "name": name, "made": made, "inside": inside, "both": both, "line": line, "left": at(s["from"]), "width": round(100.0 * days / count, 3), "tail": at(s["to"] + timedelta(days=1)),
                    "tail_width": round(100.0 * wait / count, 3), "beside": f"right:calc({round(100 - at(s['from']), 3)}% + 7px)" if ahead else f"left:calc({at(done)}% + 7px)", "done": round(100.0 * tally["posted"] / tally["all"]) if tally.get("all") else 0,
                    "tail_text": (f"{tally['results']} of {tally['all']} results in" if tail > 150 else f"{tally['results']} in" if tail > 60 else "") if tally.get("results") else "" if s["make"] == "clip" else "Results" if tail > 72 else "",
                    "title": f"{name}: {makes.says(s['make'], s['qty'])}, {self._dates_text(s['from'], s['to'])}." + ("" if s["make"] == "clip" else f" Results {s['after']} {'day' if s['after'] == 1 else 'days'} after each post.")})
            if bars:
                rows.append({"name": group["name"], "note": group["note"], "lines": len(lines), "bars": bars})
        return {
            "rows": rows, "count": count, "wide": wide, "now": at(today) + round(50.0 / count, 3) if first <= today <= last else None, "today": say(today),
            "weeks": [{"at": at(day), "text": "" if abs((day - today).days) * wide < 62 or (last - day).days * wide < 40 else say(day)} for day in (first + timedelta(days=7 * i) for i in range(-(-count // 7)))],
            "named": named}

    # ------------------------------------------------------------ prices to design with

    @api.model
    def _typical_prices(self):
        """{what: {size: [price, views]}}: what one post usually costs a brand. Halfway values, rounded, and only from five creators or more, so nobody's
        own price can be read from it. Until there are that many, the numbers in services/makes.py."""
        def middle(values):
            values = sorted(values)
            return values[len(values) // 2]

        def tidy(value):
            step = 10 ** max(len(str(int(value))) - 2, 1)
            return int(round(value / step) * step)

        def work():
            self.env.flush_all()
            marked, found = self.env["kol.booking"].sudo()._with_markup, {}
            self.env.cr.execute("""
                SELECT a.partner_id, a.platform, a.followers, a.median_views, r.price, r.content_format, COALESCE(r.odd, FALSE) FROM kol_account a
                  JOIN res_partner p ON p.id = a.partner_id AND p.active AND p.is_kol AND p.kol_stage != 'prospect' AND COALESCE(p.email, '') != ''
                  JOIN kol_rate r ON r.partner_id = a.partner_id AND r.platform = a.platform AND r.price > 0 WHERE a.active""")
            best = {}
            for who, platform, followers, views, price, text, _odd in sorted(self.env.cr.fetchall(), key=lambda row: (row[6], row[4])):
                kind = makes.kind(platform, text)
                if kind and (who, kind) not in best:
                    best[who, kind] = (float(price), followers or 0, 0 if kind in makes.SEEN else views or 0)
            lowest = {}  # a video the brand posts itself costs a part of somebody's lowest price, whatever that is for
            for (who, kind), (price, followers, _views) in best.items():
                if kind not in makes.GUESSED and (who not in lowest or price < lowest[who][0]):
                    lowest[who] = (price, followers)
            for who, (price, followers) in lowest.items():
                best.setdefault((who, "clip"), (makes.guess("clip", price), followers, 0))
            for (who, kind), (price, followers, views) in list(best.items()):
                for make, (usual, _share) in makes.GUESSED.items():
                    if kind == usual and (who, make) not in best:
                        best[who, make] = (makes.guess(make, price), followers, 0 if make in makes.SEEN else views)
                if kind not in makes.GUESSED:
                    best[who, f"any {kind}"] = (price, followers, views)
            for (_who, kind), (price, followers, views) in best.items():
                size = next((s for s in ("small", "mid", "big") if makes.fits(s, followers)), "small")
                for key in (size, "any"):
                    found.setdefault((kind.split(" ")[0], key), []).append((marked(price), views))
            answer = {}
            for make, usual in makes.TYPICAL.items():
                answer[make] = {}
                for size in ("any", "small", "mid", "big"):
                    seen, (price, views) = found.get((make, size)) or [], usual["mid" if size == "any" else size]
                    if len(seen) >= 5:
                        shown = [v for _p, v in seen if v]
                        price, views = tidy(middle([p for p, _v in seen])), tidy(middle(shown)) if shown else 0
                    answer[make][size] = [price, views]
            return answer
        return self._remember("typical prices", work)


class KolGroupLayout(models.Model):
    _inherit = "kol.group"

    def _work(self):
        """What someone in this group is asked to do. When it changes, the people picked for it have to be picked again."""
        self.ensure_one()
        return self.size, self.is_own, tuple(sorted((s.id, s.make, s.qty * makes.hours(s.make, s.length)) for s in self._open_stages()))

    def _note(self, live=False):
        """The line under a group's name: how many, and who."""
        self.ensure_one()
        own = ", your own" if self.is_own and not self.campaign_id.is_own else ""
        if live:
            here = self.campaign_id._all("booking_ids").filtered(lambda b: b.group_id == self and b.state not in ("cancelled", "declined", "shortlisted"))
            yes, everyone = len(here.filtered(lambda b: b.state in ACCEPTED).partner_id), len(here.partner_id)
            return (f"{yes} of {everyone} said yes" if yes < everyone else "1 creator" if yes == 1 else f"{yes} creators") + own
        if self.is_own:
            return ("1 creator" if len(self.link_ids) == 1 else f"{len(self.link_ids)} creators") + own
        size = SHORT_SIZE[self.size]
        if not self.wanted:
            return "As many as fit"
        return f"{self.wanted} {size}" if size else "1 creator" if self.wanted == 1 else f"{self.wanted} creators"

    def _simple(self):
        """One stage, on whichever platform each creator does best."""
        stages = self._open_stages()
        return len(stages) == 1 and stages.make == "any"

    def _promise(self):
        """'2 Instagram Stories and 1 TikTok video': everything one creator in this group makes."""
        self.ensure_one()
        stages, parts = self._open_stages(), []
        for stage in stages:
            same = stages.filtered(lambda s: s.make == stage.make)
            if stage == same[0]:
                parts.append(stage._says(sum(same.mapped("qty"))))
        return " and ".join(filter(None, [", ".join(parts[:-1]), parts[-1]])) if parts else ""

