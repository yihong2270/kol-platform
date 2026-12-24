"""Days a brand plans around in Malaysia, shown on the campaign calendar, and the fixed days creators are paid on. Days that move with the moon
have to be added every year, once the government has published them (last checked for 2027)."""
import calendar
import re
from datetime import date, timedelta

EVERY_YEAR = [(1, 1, "New Year"), (5, 1, "Labour Day"), (8, 31, "Merdeka"), (9, 9, "9.9"), (9, 16, "Malaysia Day"), (10, 10, "10.10"), (11, 11, "11.11"), (12, 12, "12.12"), (12, 25, "Christmas")]
MOVING = [(date(2027, 1, 22), 1, "Thaipusam"), (date(2027, 2, 6), 2, "Chinese New Year"), (date(2027, 3, 10), 2, "Hari Raya"), (date(2027, 5, 17), 1, "Hari Raya Haji"), (date(2027, 10, 28), 1, "Deepavali")]
# Banks in Kuala Lumpur are shut on these too: smaller holidays, and the Mondays that make up for one on a Sunday.
SHUT = {date(2027, 2, 1), date(2027, 2, 8), date(2027, 5, 20), date(2027, 6, 7), date(2027, 6, 8), date(2027, 8, 16)}


def named(first, last):
    """[(day, how many days, name)] between two dates, in order."""
    found = [(date(year, month, day), 1, name) for year in range(first.year, last.year + 1) for month, day, name in EVERY_YEAR] + MOVING
    return sorted((day, days, name) for day, days, name in found if day <= last and day + timedelta(days=days) > first)


def far(day, today):
    """Whether a date needs its year said: 4 Jan is clear in December, 4 Jan of the year after next isn't."""
    return day.year != today.year and abs((day - today).days) > 180


# ------------------------------------------------------------ pay days

def month_days(text):
    """The fixed pay days of a month from what was typed in Settings: '14, 28' is [14, 28]. 31 means the last day, whatever the month."""
    return sorted({int(n) for n in re.findall(r"\d+", str(text or "")) if 1 <= int(n) <= 31})


def working(day):
    """This day, or the last one before it that banks move money on."""
    holidays = {first + timedelta(days=i) for first, days, name in named(day - timedelta(days=20), day) for i in range(days) if not name[0].isdigit()} | SHUT  # 11.11 is a sale, not a holiday
    while day.weekday() > 4 or day in holidays:
        day -= timedelta(days=1)
    return day


def pay_days(after, until, days):
    """Every pay day later than `after`, up to `until`."""
    found, year, month = [], after.year, after.month
    while date(year, month, 1) <= until + timedelta(days=10):  # the 1st can fall on a holiday, and then it's paid in the month before
        last = calendar.monthrange(year, month)[1]
        found += [working(date(year, month, min(day, last))) for day in days]
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return sorted({day for day in found if after < day <= until})


def pay_day(ready, term, days):
    """The day a payment goes out: the last fixed pay day within `term` days of the day its results were approved. Without fixed days, the
    last day of the term itself."""
    limit = ready + timedelta(days=term)
    if not days:
        return limit
    inside = pay_days(ready, limit, days)
    return inside[-1] if inside else pay_days(ready, ready + timedelta(days=70), days)[0]
