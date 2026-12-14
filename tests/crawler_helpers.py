"""Shared fixtures for the catalogue-crawler suites (SQLite: tests/test_crawlers.py,
Postgres: tests/test_crawlers_pg.py). No environment is touched at import time: each suite
chooses its backend before it imports app.store.

The thresholds below are TEST values, small so a fixture stays small. They are not the
numbers a deployment uses (those live in its .env, see .env.example)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta
from unittest import mock

TEST_ENV = {
    "SPORLOS_CRAWLER_MIN_COLD": "30",
    "SPORLOS_CRAWLER_MIN_COLD_NEW": "50",
    "SPORLOS_CRAWLER_MIN_SHARE": "0.55",
    "SPORLOS_CRAWLER_MIN_DIVERSITY": "0.7",
    "SPORLOS_CRAWLER_FACTOR": "4",
    "SPORLOS_CRAWLER_ORDINARY_FACTOR": "3",
    "SPORLOS_CRAWLER_MIN_SITE_DAYS": "3",
    "SPORLOS_CRAWLER_MIN_CELL_DAYS": "2",
    "SPORLOS_CRAWLER_HOME_SHARE": "0.2",
}

DAY = "2026-12-10"
CHROME = ("desktop", "Chrome", "Windows")
IPHONE = ("mobil", "Safari", "iOS")


def day_before(day: str, back: int) -> str:
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=back)).strftime("%Y-%m-%d")


def make_case(store, crawlers):
    """The base test case, bound to the already-imported store and crawlers modules."""
    P = store.P

    class CrawlerCase(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            store.init_db()

        def setUp(self):
            tenant = store.create_tenant("Crawler test")
            self.site = store.create_site(tenant, f"shop-{os.urandom(4).hex()}.example")
            self.sid = self.site["id"]
            pid = self.site["public_id"]
            patcher = mock.patch.dict(os.environ, {
                **TEST_ENV,
                "SPORLOS_CRAWLER_ON_SITES": pid,                         # opted in
                "SPORLOS_CRAWLER_LOAD_EVENTS": f"{pid}:checkout_start",  # the shop's page-load event
            })
            patcher.start()
            self.addCleanup(patcher.stop)

        # -- data helpers ----------------------------------------------------------

        def event(self, day, vh, name="pageview", path="/", country="China", ua=CHROME, ref=None,
                  utm=None, utm_medium=None, utm_campaign=None, revenue=None, at="10:00:00", items=0):
            with store._cursor() as cur:
                cur.execute(
                    "INSERT INTO events (site_id, ts, name, path, referrer_src, country, device, browser, os, "
                    "utm_source, utm_medium, utm_campaign, visitor_hash, revenue_cents) "
                    f"VALUES ({', '.join([P] * 14)})",
                    (self.sid, f"{day} {at}", name, path, ref, country, ua[0], ua[1], ua[2],
                     utm, utm_medium, utm_campaign, vh, revenue),
                )
                if items:
                    cur.execute(
                        f"SELECT MAX(id) AS id FROM events WHERE site_id = {P} AND visitor_hash = {P}",
                        (self.sid, vh),
                    )
                    eid = cur.fetchone()["id"]
                    for k in range(items):
                        cur.execute(
                            f"INSERT INTO event_items (site_id, event_id, name, qty, unit_price_cents) "
                            f"VALUES ({P}, {P}, {P}, 1, 100)",
                            (self.sid, eid, f"vare-{k}"),
                        )

        def crawl(self, day, n, country="China", ua=CHROME, prefix="c", start=0):
            """n crawler visitors: one deep page + a page-load event, no referrer."""
            for i in range(start, start + n):
                vh = f"{prefix}{day}-{country}-{i}"
                self.event(day, vh, path=f"/bestill/PKG_{i}", country=country, ua=ua)
                self.event(day, vh, name="checkout_start", path=f"/bestill/PKG_{i}", country=country, ua=ua)

        def ordinary(self, day, n, country="Norway", ua=CHROME, prefix="o"):
            """n ordinary visitors: home page, a second page, a search-engine referrer."""
            for i in range(n):
                vh = f"{prefix}{day}-{country}-{i}"
                self.event(day, vh, path="/", country=country, ua=ua, ref="www.google.com")
                self.event(day, vh, path="/priser", country=country, ua=ua, at="10:01:00")

        def history(self, day, days=6, per_day=8, country="Norway", ua=CHROME):
            """A site that has been alive: ordinary visitors on the days before `day`."""
            for b in range(1, days + 1):
                self.ordinary(day_before(day, b), per_day, country=country, ua=ua)

        def big_home(self, day):
            """Norway is plainly where the ordinary audience is: 12 days of 30 visitors."""
            self.history(day, days=12, per_day=30)

        def _window(self, day):
            return f"{day} 00:00:00", f"{day_before(day, -1)} 00:00:00"

        def count(self, table="events", **where):
            sql = f"SELECT COUNT(*) AS n FROM {table} WHERE site_id = {P}"
            args = [self.sid]
            for k, v in where.items():
                sql += f" AND {k} = {P}"
                args.append(v)
            with store._cursor() as cur:
                cur.execute(sql, args)
                return cur.fetchone()["n"]

        def visitors(self, day, country=None):
            a, b = self._window(day)
            sql = (f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE site_id = {P} "
                   f"AND name = 'pageview' AND ts >= {P} AND ts < {P}")
            args = [self.sid, a, b]
            if country:
                sql += f" AND country = {P}"
                args.append(country)
            with store._cursor() as cur:
                cur.execute(sql, args)
                return cur.fetchone()["n"]

        def bot_n(self, day=DAY):
            with store._cursor() as cur:
                cur.execute(
                    f"SELECT bot_class, agent, n FROM bot_daily WHERE site_id = {P} AND day = {P}",
                    (self.sid, day),
                )
                return [(r["bot_class"], r["agent"], r["n"]) for r in cur.fetchall()]

        def close(self, day=DAY, **kw):
            return crawlers.close_day(self.sid, day, **kw)

        def seal(self, day, anchored):
            with store._cursor() as cur:
                cur.execute(
                    "INSERT INTO daily_rollups (site_id, day, pageviews, visitors, sessions, bounce_rate, "
                    f"rollup_hash, txid) VALUES ({P}, {P}, 1, 1, 1, 0, 'h', {P})",
                    (self.sid, day, "tx1" if anchored else None),
                )

    return CrawlerCase
