"""Days a brand plans around in Malaysia, shown on the campaign calendar. Days that move with the moon have to be added every year, once the
government has published them (last checked for 2027)."""
from datetime import date, timedelta

EVERY_YEAR = [(1, 1, "New Year"), (5, 1, "Labour Day"), (8, 31, "Merdeka"), (9, 9, "9.9"), (9, 16, "Malaysia Day"), (10, 10, "10.10"), (11, 11, "11.11"), (12, 12, "12.12"), (12, 25, "Christmas")]
MOVING = [(date(2027, 1, 22), 1, "Thaipusam"), (date(2027, 2, 6), 2, "Chinese New Year"), (date(2027, 3, 10), 2, "Hari Raya"), (date(2027, 5, 17), 1, "Hari Raya Haji"), (date(2027, 10, 28), 1, "Deepavali")]


def named(first, last):
    """[(day, how many days, name)] between two dates, in order."""
    found = [(date(year, month, day), 1, name) for year in range(first.year, last.year + 1) for month, day, name in EVERY_YEAR] + MOVING
    return sorted((day, days, name) for day, days, name in found if day <= last and day + timedelta(days=days) > first)


def far(day, today):
    """Whether a date needs its year said: 4 Jan is clear in December, 4 Jan of the year after next isn't."""
    return day.year != today.year and abs((day - today).days) > 180
