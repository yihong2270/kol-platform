"""Which creators together bring the most for a budget. No database here, so scripts/mix_test.py can check it against every possible plan.

A plan has two limits: the money, and how many creators one campaign can hold. Taking the best value per ringgit first works until the second
limit bites. Then the plan fills up with the cheapest creators and most of the budget stays unused. So the question asked here is what a
ringgit has to bring to be worth spending. A high bar lets in bargains only, a low one lets bigger names replace them. The search finds the
lowest bar this budget can pay for, then spends the change. Below FLOOR the money stays with the brand: it would bring next to nothing.
"""
from bisect import bisect_right
from heapq import nlargest
from itertools import combinations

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
