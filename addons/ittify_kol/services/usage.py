"""Counts what we ask paid services for, so spending can't run away and the settings page can show it.

Counted in a transaction of its own: an error elsewhere can't undo it, and jobs running side by side don't get in each other's way.
"""
from datetime import date

TABLE = "CREATE TABLE IF NOT EXISTS kol_api_use (month text, service text, calls bigint NOT NULL DEFAULT 0, units bigint NOT NULL DEFAULT 0, PRIMARY KEY (month, service))"


def add(env, service, calls=1, units=0):
    """Count it. Returns how many calls this month has seen, so `calls=0` only asks."""
    with env.registry.cursor() as cr:
        cr.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")  # two at the same moment wait for each other. Otherwise one of them fails, and its job starts again with everything it had paid for
        cr.execute("INSERT INTO kol_api_use VALUES (%s, %s, %s, %s) ON CONFLICT (month, service) DO UPDATE SET calls = kol_api_use.calls + excluded.calls, "
                   "units = kol_api_use.units + excluded.units RETURNING calls", (f"{date.today():%Y-%m}", service, calls, units))
        return cr.fetchone()[0]


def this_month(env):
    """{service: (calls, units)}"""
    env.cr.execute("SELECT service, calls, units FROM kol_api_use WHERE month = %s", (f"{date.today():%Y-%m}",))
    return {service: (calls, units) for service, calls, units in env.cr.fetchall()}
