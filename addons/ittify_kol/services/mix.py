"""Which creators together bring the most for a budget. No database here, so scripts/mix_test.py can check it against every possible plan.

A plan has two limits: the money, and how many creators one campaign can hold. Taking the best value per ringgit first works until the second
limit bites. Then the plan fills up with the cheapest creators and most of the budget stays unused. So the question asked here is what a
ringgit has to bring to be worth spending. A high bar lets in bargains only, a low one lets bigger names replace them. The search finds the
lowest bar this budget can pay for, then spends the change. Below FLOOR the money stays with the brand: it would bring next to nothing.
"""
from bisect import bisect_right
from heapq import nlargest, nsmallest
from itertools import combinations, permutations

FLOOR = 0.25  # a ringgit must bring at least this share of what an average ringgit in a plan of bargains brings
WORTH, PRICE, WHO = 0, 1, 2


def _people(options, budget):
    """{who: [their options]}, without what costs nothing, brings nothing or doesn't fit the budget."""
    people = {}
    for option in options:
        if option[WORTH] > 0 and 0 < option[PRICE] <= budget:
            people.setdefault(option[WHO], []).append(option)
    return people


def _bargains(people, budget, slots):
    """Best value per ringgit first, skipping what no longer fits."""
    chosen, spent = [], 0
    for option in sorted((max(own, key=lambda o: o[WORTH] / o[PRICE]) for own in people.values()), key=lambda o: -o[WORTH] / o[PRICE]):
        if len(chosen) == slots:
            break
        if spent + option[PRICE] <= budget:
            chosen.append(option)
            spent += option[PRICE]
    return chosen


def _over(people, bar, slots):
    """The best people when every ringgit has to bring `bar`."""
    found = []
    for own in people:
        best = own[0] if len(own) == 1 else max(own, key=lambda o: o[WORTH] - bar * o[PRICE])
        gain = best[WORTH] - bar * best[PRICE]
        if gain > 0:
            found.append((gain, best))
    return [option for _gain, option in nlargest(slots, found, key=lambda f: f[0])]


def _cost(chosen):
    return sum(option[PRICE] for option in chosen)


def _search(options, budget, slots):
    """(the plan, everyone's options, the bar the budget could pay for)"""
    people = _people(options, budget)
    if not people or slots <= 0:
        return [], [], 0
    chosen, groups = _bargains(people, budget, slots), list(people.values())
    floor = FLOOR * sum(o[WORTH] for o in chosen) / _cost(chosen)

    def total(plan):
        return sum(o[WORTH] - floor * o[PRICE] for o in plan)

    bar, high = floor, max(o[WORTH] / o[PRICE] for own in groups for o in own)
    found = _over(groups, bar, slots)
    if _cost(found) > budget:
        low = bar
        for _i in range(28):
            bar = (low * high) ** 0.5
            low, high = (low, bar) if _cost(_over(groups, bar, slots)) <= budget else (bar, high)
        bar = high
        found = _over(groups, bar, slots)
    # Three places to start from, because each is best for a different kind of roster: bargains, the bar, and the biggest name the money buys.
    starts = [chosen, [max((o for own in groups for o in own), key=lambda o: o[WORTH] - floor * o[PRICE])]] + ([found] if _cost(found) <= budget else [])
    plan = max((_spend_the_change(people, start, budget, slots, floor) for start in starts), key=total)
    return sorted(plan, key=lambda o: -o[WORTH] / o[PRICE]), groups, bar


def choose(options, budget, slots):
    """The plan, best buy first. Options are tuples that start with (worth, price, who). Someone may have several, one per account, and gets
    one place at most."""
    return _search(options, budget, slots)[0]


def closest(options, budget, slots, count):
    """Who to look at more closely: the plan and the people who only just missed it."""
    plan, groups, bar = _search(options, budget, slots)
    who = dict.fromkeys(o[WHO] for o in plan)
    while groups and len(who) < min(count, len(groups)):  # lower the bar a little until enough people are over it
        who.update(dict.fromkeys(o[WHO] for o in _over(groups, bar, count)))
        bar = bar * 0.7 if bar > 1e-12 else -1
    return list(who)[:count]


def useful(options, slots, bars=16, sizes=8):
    """The few options that any budget could ever pick, so many budgets can be tried quickly: the best at every size and every bar."""
    everyone = [o for own in _people(options, float("inf")).values() for o in own]
    if not everyone:
        return []
    top, least, most, keep = max(o[WORTH] / o[PRICE] for o in everyone), min(o[PRICE] for o in everyone), max(o[PRICE] for o in everyone), {}
    for size in range(1, sizes + 1):
        groups = list(_people(everyone, least * (most / least) ** (size / sizes) * 1.0001).values())
        for i in range(bars):
            for option in _over(groups, top * 0.75 ** i, slots):
                keep[id(option)] = option
    return list(keep.values())


def _spend_the_change(people, chosen, budget, slots, floor):
    """Add someone, or swap one or two people for a better one, for as long as the money left allows it."""
    rows = sorted((o for own in people.values() for o in own), key=lambda o: o[PRICE])
    for _round in range(4 * slots):
        left, inside = budget - _cost(chosen), {o[WHO] for o in chosen}
        prices, best, top = [], [], None  # for every price: the best person outside the plan who costs that or less
        for option in rows:
            if option[WHO] in inside:
                continue
            gain = option[WORTH] - floor * option[PRICE]
            if top is None or gain > top[0]:
                top = (gain, option)
            prices.append(option[PRICE])
            best.append(top)
        step = None
        for out in [()] * (len(chosen) < slots) + [(o,) for o in chosen] + list(combinations(chosen, 2)):
            at = bisect_right(prices, left + _cost(out)) - 1
            if at < 0:
                continue
            gain = best[at][0] - sum(o[WORTH] - floor * o[PRICE] for o in out)
            if gain > 1e-9 and (step is None or gain > step[0]):
                step = (gain, out, best[at][1])
        if not step:
            break
        chosen = [o for o in chosen if o not in step[1]] + [step[2]]
    return chosen


# ------------------------------------------------------------ several groups at once

def share(groups, budget):
    """Fill the places of several groups from one budget. groups: [(options, places)], where an option is one person doing everything their group
    does. Nobody gets two places. Filling places comes first, evenly when the money is short, and then what the people bring. Returns the
    chosen options of each group, in the same order."""
    places, seats = [max(0, count) for _options, count in groups], sum(max(0, count) for _options, count in groups)
    rows = [_shorter([o for o in options if o[WORTH] > 0 and 0 < o[PRICE] <= budget], seats) if count > 0 else [] for options, count in groups]
    plain = _evenly(rows, places, budget)
    taken = [o for row in plain for o in row]
    if not taken:
        return [[] for _row in rows]
    places = [len(row) for row in plain]  # what this budget can fill at all
    bargains = _under_bar(rows, places, 0, by=lambda o: o[WORTH] / o[PRICE])
    floor = FLOOR * sum(o[WORTH] for row in bargains for o in row) / sum(_cost(row) for row in bargains)

    def cost(plan):
        return sum(_cost(row) for row in plan)

    def total(plan):
        return (sum(len(row) for row in plan), sum(o[WORTH] - floor * o[PRICE] for row in plan for o in row))

    found = _under_bar(rows, places, floor)
    if cost(found) > budget:
        low, high = floor, max(o[WORTH] / o[PRICE] for row in rows for o in row) * 1000
        for _i in range(40):
            bar = (low * high) ** 0.5
            low, high = (low, bar) if cost(_under_bar(rows, places, bar)) <= budget else (bar, high)
        found = _under_bar(rows, places, high)
    starts = [plain] + [plan for plan in (found, bargains) if cost(plan) <= budget]
    best = max((_trade(rows, plan, budget, floor) for plan in starts), key=total)
    return [sorted(row, key=lambda o: -o[WORTH] / o[PRICE]) for row in best]


def _shorter(options, seats):
    """Only the options some budget could pick, and the cheapest ones, so trying swaps stays quick."""
    if len(options) <= 150:
        return options
    keep = {id(o): o for o in useful(options, seats)}
    keep.update((id(o), o) for o in nsmallest(3 * seats, options, key=lambda o: o[PRICE]))
    return list(keep.values())


def _evenly(rows, places, budget):
    """The cheapest people everywhere, the emptiest group first. A group with few people to choose from goes before one with many."""
    plan, used, left, order = [[] for _row in rows], set(), budget, [sorted(row, key=lambda o: o[PRICE]) for row in rows]
    choice = [len({o[WHO] for o in row}) for row in rows]
    while True:
        waiting = []
        for g, row in enumerate(order):
            if len(plan[g]) < places[g]:
                option = next((o for o in row if o[WHO] not in used), None)
                if option and option[PRICE] <= left:
                    waiting.append((len(plan[g]) / places[g], choice[g], g, option))
        if not waiting:
            return plan
        _ratio, _choice, g, option = min(waiting, key=lambda w: w[:3])
        plan[g].append(option)
        used.add(option[WHO])
        left -= option[PRICE]


def _under_bar(rows, places, bar, by=None):
    """The best people for every group when a ringgit has to bring `bar`. Someone two groups want goes where they matter most."""
    by = by or (lambda o: o[WORTH] - bar * o[PRICE])
    plan, used = [[] for _row in rows], set()
    for _gain, g, _i, option in sorted(((by(o), g, i, o) for g, row in enumerate(rows) for i, o in enumerate(row)), key=lambda r: (-r[0], r[1], r[2])):
        if len(plan[g]) < places[g] and option[WHO] not in used:
            plan[g].append(option)
            used.add(option[WHO])
    return plan


def _trade(rows, plan, budget, floor):
    """Swap one or two people for better ones, for as long as the money left allows it."""
    def gain(option):
        return option[WORTH] - floor * option[PRICE]

    plan = [list(row) for row in plan]
    for _round in range(6 * sum(len(row) for row in plan)):
        used, left = {o[WHO] for row in plan for o in row}, budget - sum(_cost(row) for row in plan)
        prices, best = [], []  # for every group and price: the best free person who costs that or less
        for row in rows:
            cheap, top = [], []
            for option in sorted((o for o in row if o[WHO] not in used), key=lambda o: o[PRICE]):
                cheap.append(option[PRICE])
                top.append(option if not top or gain(option) > gain(top[-1]) else top[-1])
            prices.append(cheap)
            best.append(top)

        def buy(g, money):
            at = bisect_right(prices[g], money) - 1
            return best[g][at] if at >= 0 else None

        seats, step = [(g, o) for g, row in enumerate(plan) for o in row], None
        for g, out in seats:
            new = buy(g, left + out[PRICE])
            if new and gain(new) - gain(out) > 1e-9 and (step is None or gain(new) - gain(out) > step[0]):
                step = (gain(new) - gain(out), [(g, out, new)])
        if not step:  # one alone doesn't help any more: look for a cheaper one here that pays for a better one there
            for (g, out), (h, other) in combinations(seats, 2):
                money, was = left + out[PRICE] + other[PRICE], gain(out) + gain(other)
                for price, _top in zip(prices[g], best[g]):
                    first = buy(g, price)
                    second = buy(h, money - price) if price <= money else None
                    if not second:
                        break
                    if first[WHO] != second[WHO] and gain(first) + gain(second) - was > 1e-9 and (step is None or gain(first) + gain(second) - was > step[0]):
                        step = (gain(first) + gain(second) - was, [(g, out, first), (h, other, second)])
            for (g, out), (h, other) in permutations(seats, 2):  # or someone moves to another group, and their place there goes to the best one left
                here = next((o for o in rows[g] if o[WHO] == other[WHO]), None) if g != h else None
                if not here:
                    continue
                money = left + out[PRICE] + other[PRICE] - here[PRICE]
                for there in (buy(h, money), next((o for o in rows[h] if o[WHO] == out[WHO] and o[PRICE] <= money), None)):
                    more = gain(here) + gain(there) - gain(out) - gain(other) if there else 0
                    if more > 1e-9 and (step is None or more > step[0]):
                        step = (more, [(g, out, here), (h, other, there)])
        if not step:
            break
        for g, out, new in step[1]:
            plan[g][plan[g].index(out)] = new
    return plan
