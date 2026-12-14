"""Catalogue crawlers (app/crawlers.py): a crowd of cold visitors, each on a different deep
page, that is moved to the robot count when the day closes, and ONLY then, and never on a
day whose numbers are already fixed.

Synthetic data only. Run ONE FILE PER PROCESS (the suite owns its SQLite file):
    .venv/bin/python3 -m unittest tests.test_crawlers -v < /dev/null
"""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ.setdefault("SPORLOS_DB", _TMP_DB.name)
os.environ.pop("DATABASE_URL", None)

from app import crawlers, main, store  # noqa: E402
from app.crawlers import Cell, Settings, evaluate, is_crawl  # noqa: E402

DAY = "2026-12-10"
CHROME = ("desktop", "Chrome", "Windows")
IPHONE = ("mobil", "Safari", "iOS")


def _d(day: str, back: int) -> str:
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=back)).strftime("%Y-%m-%d")


class CrawlerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.init_db()

    def setUp(self):
        tenant = store.create_tenant("Crawler test")
        self.site = store.create_site(tenant, f"shop-{os.urandom(4).hex()}.example")
        self.sid = self.site["id"]
        self._n = 0

    # -- data helpers ------------------------------------------------------------------

    def event(self, day, vh, name="pageview", path="/", country="China", ua=CHROME, ref=None,
              utm=None, revenue=None, at="10:00:00"):
        with store._cursor() as cur:
            cur.execute(
                "INSERT INTO events (site_id, ts, name, path, referrer_src, country, device, browser, os, "
                "utm_source, visitor_hash, revenue_cents) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (self.sid, f"{day} {at}", name, path, ref, country, ua[0], ua[1], ua[2], utm, vh, revenue),
            )

    def crawl(self, day, n, country="China", ua=CHROME, prefix="c", start=0):
        """n crawler visitors: pageview on its own deep page + a load-time event, no referrer."""
        for i in range(start, start + n):
            vh = f"{prefix}{day}-{country}-{i}"
            self.event(day, vh, path=f"/bestill/PKG_{i}", country=country, ua=ua)
            self.event(day, vh, name="checkout_start", path=f"/bestill/PKG_{i}", country=country, ua=ua)

    def ordinary(self, day, n, country="Norway", ua=CHROME, prefix="o"):
        """n ordinary visitors: home page, then a second page, referrer from a search engine."""
        for i in range(n):
            vh = f"{prefix}{day}-{country}-{i}"
            self.event(day, vh, path="/", country=country, ua=ua, ref="www.google.com")
            self.event(day, vh, path="/priser", country=country, ua=ua, at="10:01:00")

    def history(self, day, days=6, per_day=8):
        """A site that has been alive: ordinary visitors on the days before `day`."""
        for b in range(1, days + 1):
            self.ordinary(_d(day, b), per_day)

    def count(self, table="events", **where):
        sql = f"SELECT COUNT(*) AS n FROM {table} WHERE site_id = ?"
        args = [self.sid]
        for k, v in where.items():
            sql += f" AND {k} = ?"
            args.append(v)
        with store._cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()["n"]

    def visitors(self, day, country=None):
        sql = ("SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE site_id = ? AND name = 'pageview' "
               "AND substr(ts, 1, 10) = ?")
        args = [self.sid, day]
        if country:
            sql += " AND country = ?"
            args.append(country)
        with store._cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()["n"]

    def bot_n(self, day=DAY):
        with store._cursor() as cur:
            cur.execute(
                "SELECT bot_class, agent, n FROM bot_daily WHERE site_id = ? AND day = ?", (self.sid, day)
            )
            return [(r["bot_class"], r["agent"], r["n"]) for r in cur.fetchall()]

    def close(self, day=DAY, **kw):
        return crawlers.close_day(self.sid, day, **kw)


class CaughtTest(CrawlerCase):
    def test_the_observed_pattern_is_moved_with_all_its_events(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 120)
        self.assertEqual(self.visitors(DAY, "China"), 120)
        res = self.close()
        self.assertEqual(res["visitors"], 120)
        self.assertEqual(res["events"], 240)           # pageview + checkout_start each
        self.assertEqual(self.visitors(DAY, "China"), 0)
        self.assertEqual(self.visitors(DAY, "Norway"), 6)  # the home market is untouched
        self.assertEqual(self.bot_n(), [("script", "catalogue", 240)])

    def test_visitors_pageviews_and_funnel_events_no_longer_count_the_crawler(self):
        self.history(DAY)
        self.crawl(DAY, 50)
        self.close()
        self.assertEqual(self.count(name="checkout_start"), 0)
        store.rollup_all(DAY)
        self.assertEqual(store.get_rollup(self.sid, DAY)["visitors"], 0)

    def test_second_run_moves_nothing(self):
        self.history(DAY)
        self.crawl(DAY, 30)
        self.assertIsNotNone(self.close())
        self.assertIsNone(self.close())
        self.assertEqual(self.bot_n(), [("script", "catalogue", 60)])

    def test_dry_run_reports_the_same_and_writes_nothing(self):
        self.history(DAY)
        self.crawl(DAY, 30)
        res = self.close(apply=False)
        self.assertEqual((res["visitors"], res["events"]), (30, 60))
        self.assertEqual(self.count(), 6 * 16 + 60)
        self.assertEqual(self.bot_n(), [])

    def test_a_few_visitors_share_a_page_and_are_still_caught(self):
        # 12 shared pages out of 100 members: diversity 0.94
        self.history(DAY)
        self.crawl(DAY, 88)
        for i in range(12):
            self.event(DAY, f"dup{i}", path="/bestill/PKG_0")
        self.assertEqual(self.close()["visitors"], 100)


class NotCaughtTest(CrawlerCase):
    def test_campaign_spike_with_referrer(self):
        self.history(DAY)
        for i in range(120):
            self.event(DAY, f"r{i}", path=f"/produkt/{i}", country="Norway", ref="l.facebook.com")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "Norway"), 120)

    def test_campaign_spike_with_utm_and_no_referrer(self):
        self.history(DAY)
        for i in range(120):
            self.event(DAY, f"u{i}", path=f"/produkt/{i}", country="Norway", utm="nyhetsbrev")
        self.assertIsNone(self.close())

    def test_spike_on_one_landing_page(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"l{i}", path="/tilbud", country="Norway")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "Norway"), 200)

    def test_spike_on_few_pages(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"f{i}", path=f"/tilbud-{i % 6}", country="Norway")
        self.assertIsNone(self.close())

    def test_spike_on_the_home_page(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"h{i}", path="/", country="Norway")
        self.assertIsNone(self.close())

    def test_small_site_five_visitors_a_day(self):
        for b in range(0, 8):
            self.crawl(_d(DAY, b), 5)
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 5)

    def test_just_under_the_minimum(self):
        self.history(DAY)
        self.crawl(DAY, 9)
        self.assertIsNone(self.close())

    def test_new_site_without_history(self):
        self.crawl(DAY, 80)
        self.assertIsNone(self.close())

    def test_ordinary_market_with_many_direct_deep_visitors(self):
        # A site whose Norwegian desktop crowd is normally 60 a day and who today also has 70
        # cold deep-page visitors: 70 is the majority of 130 but not 5x the usual 60.
        for b in range(1, 8):
            self.ordinary(_d(DAY, b), 60)
        self.ordinary(DAY, 60)
        for i in range(70):
            self.event(DAY, f"d{i}", path=f"/artikkel/{i}", country="Norway")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "Norway"), 130)

    def test_other_device_cells_do_not_pool(self):
        # 6 + 6 cold visitors in two different cells: neither reaches 10.
        self.history(DAY)
        self.crawl(DAY, 6, ua=CHROME, prefix="a")
        self.crawl(DAY, 6, ua=IPHONE, prefix="b")
        self.assertIsNone(self.close())

    def test_no_country_means_no_rule(self):
        self.history(DAY)
        self.crawl(DAY, 40, country=None)
        self.assertIsNone(self.close())

    def test_kill_switch(self):
        self.history(DAY)
        self.crawl(DAY, 40)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_FILTER": "0"}):
            self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 40)


class MixedCellTest(CrawlerCase):
    def test_real_visitors_in_the_same_cell_stay(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        # the real ones, same country and browser combination:
        self.event(DAY, "buyer", path="/", ref="www.google.com")               # came from a search
        self.event(DAY, "buyer", name="checkout_start", path="/bestill/AB_1", ref="www.google.com")
        self.event(DAY, "browser", path="/priser")                             # cold, but a second page
        self.event(DAY, "browser", path="/pakker")
        self.event(DAY, "paid", path="/bestill/ZZ_9")                          # cold, but bought
        self.event(DAY, "paid", name="purchase", path="/takk", revenue=19900)
        self.event(DAY, "ad", path="/bestill/XY_3", utm="google")              # tagged
        self.event(DAY, "bigday", path="/a")                                   # 4 events: not "one page, nothing else"
        for k in range(3):
            self.event(DAY, "bigday", name=f"click{k}", path="/a")
        self.event(DAY, "root", path="/")                                      # the home page
        res = self.close()
        self.assertEqual(res["visitors"], 60)
        self.assertEqual(self.visitors(DAY, "China"), 6)
        self.assertEqual(self.count(revenue_cents=19900), 1)


class SealedDayTest(CrawlerCase):
    def seal(self, day, anchored):
        with store._cursor() as cur:
            cur.execute(
                "INSERT INTO daily_rollups (site_id, day, pageviews, visitors, sessions, bounce_rate, rollup_hash, txid) "
                "VALUES (?, ?, 1, 1, 1, 0, 'h', ?)",
                (self.sid, day, "tx1" if anchored else None),
            )

    def test_an_anchored_day_is_never_touched(self):
        self.history(DAY)
        self.crawl(DAY, 80)
        self.seal(DAY, anchored=True)
        before = self.count()
        self.assertIsNone(self.close())
        self.assertEqual(self.count(), before)
        self.assertEqual(self.bot_n(), [])

    def test_a_day_with_a_rollup_row_is_not_touched_even_before_it_is_anchored(self):
        self.history(DAY)
        self.crawl(DAY, 80)
        self.seal(DAY, anchored=False)
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 80)

    def test_rollup_all_classifies_before_the_rollup_and_never_after(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 70)
        store.rollup_all(DAY)
        r = store.get_rollup(self.sid, DAY)
        self.assertEqual(r["visitors"], 6)            # the sealed number is the clean one
        with store._cursor() as cur:                  # the anchor job runs
            cur.execute("UPDATE daily_rollups SET txid = 'tx1' WHERE site_id = ? AND day = ?", (self.sid, DAY))
        # a straggler arrives after the day was closed, and the job runs again:
        self.crawl(DAY, 40, prefix="late")
        store.rollup_all(DAY)
        self.assertEqual(store.get_rollup(self.sid, DAY)["rollup_hash"], r["rollup_hash"])
        self.assertEqual(self.visitors(DAY, "China"), 40)  # left alone: the day is sealed

    def test_other_days_are_not_judged_by_this_day(self):
        self.history(DAY)
        self.crawl(_d(DAY, 2), 80)           # yesterday-but-one, open, also a crawl on its own day
        self.crawl(DAY, 80)
        self.assertEqual(self.close()["visitors"], 80)
        self.assertEqual(self.visitors(_d(DAY, 2), "China"), 80)


class BaselineTest(CrawlerCase):
    def test_a_crawler_that_ran_for_days_does_not_become_the_baseline(self):
        # Ten days of the same crawl already in the table (nothing was moved, e.g. sealed days):
        for b in range(1, 11):
            self.ordinary(_d(DAY, b), 8)
            self.crawl(_d(DAY, b), 60)
        self.crawl(DAY, 60)
        self.assertEqual(self.close()["visitors"], 60)

    def test_baseline_counts_only_ordinary_visitors_of_the_same_cell(self):
        # China desktop is normally 30 ordinary a day: a 60-strong crawl is not 5x that.
        for b in range(1, 8):
            self.ordinary(_d(DAY, b), 30, country="China")
        self.crawl(DAY, 60)
        self.assertIsNone(self.close())
        self.crawl(DAY, 100, prefix="more", start=60)   # 160 cold >= 5 x 30
        self.assertEqual(self.close()["visitors"], 160)


class RuleUnitTest(unittest.TestCase):
    def cell(self, visitors=100, cold=60, paths=60):
        return Cell(1, DAY, "China", "desktop", "Chrome", "Windows", visitors, cold, paths)

    def test_each_condition_alone_blocks(self):
        cfg = Settings()
        self.assertTrue(is_crawl(self.cell(), 0.0, cfg))
        self.assertFalse(is_crawl(self.cell(cold=9, paths=9, visitors=10), 0.0, cfg))       # too few
        self.assertTrue(is_crawl(self.cell(cold=10, paths=10, visitors=10), 0.0, cfg))      # exactly the minimum
        self.assertFalse(is_crawl(self.cell(visitors=121), 0.0, cfg))                      # 60 < 50 % of 121
        self.assertTrue(is_crawl(self.cell(visitors=120), 0.0, cfg))                       # exactly 50 %
        self.assertFalse(is_crawl(self.cell(paths=41), 0.0, cfg))                          # 41/60 < 0.7
        self.assertTrue(is_crawl(self.cell(paths=42), 0.0, cfg))                           # exactly 0.7
        self.assertFalse(is_crawl(self.cell(), 12.5, cfg))                                 # 60 < 5 x 12.5
        self.assertTrue(is_crawl(self.cell(), 12.0, cfg))

    def test_history_guard_and_judged_days(self):
        cells = [self.cell(), Cell(1, _d(DAY, 1), "Norway", "desktop", "Chrome", "Windows", 5, 0, 0)]
        self.assertEqual(evaluate(cells, days=[DAY]), [])          # one active day before: too young
        more = cells + [Cell(1, _d(DAY, b), "Norway", "desktop", "Chrome", "Windows", 5, 0, 0) for b in (2, 3)]
        self.assertEqual(len(evaluate(more, days=[DAY])), 1)
        self.assertEqual(evaluate(more, days=[_d(DAY, 1)]), [])    # history days are not judged

    def test_thresholds_can_be_overridden_from_the_environment(self):
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_MIN_VISITORS": "25", "SPORLOS_CRAWLER_FACTOR": "bad"}):
            s = crawlers.settings()
        self.assertEqual((s.min_visitors, s.factor), (25, 5.0))


class DryRunMatchesTheAppTest(CrawlerCase):
    """The dry-run script emits the app's own group query; the same fixture must give the
    same cells whether it runs with parameters (the nightly pass) or with literals (the
    script), and the script's parser must read what psql would print."""

    def test_same_cells_and_same_verdict(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 40)
        self.crawl(DAY, 12, country="Brazil")
        via_app = crawlers.fetch_cells(self.sid, _d(DAY, 14), DAY)
        where = f"site_id = {self.sid} AND ts >= '{_d(DAY, 14)} 00:00:00' AND ts < '{_d(DAY, -1)} 00:00:00'"
        with store._cursor() as cur:
            cur.execute(crawlers.cells_sql(where))
            via_literal = [crawlers.cell_from_row(r) for r in cur.fetchall()]
        self.assertEqual(sorted(via_app, key=repr), sorted(via_literal, key=repr))

        spec = importlib.util.spec_from_file_location(
            "crawler_dryrun", os.path.join(os.path.dirname(__file__), "..", "scripts", "crawler_dryrun.py")
        )
        dry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dry)
        lines = [f"S|{self.sid}|{self.site['public_id']}"] + [
            "|".join(["C", str(c.site_id), c.day, c.country or "", c.device or "", c.browser or "", c.os or "",
                      str(c.visitors), str(c.cold), str(c.paths)])
            for c in via_literal
        ]
        _public, _rollups, parsed = dry.parse(lines)
        self.assertEqual(sorted(parsed, key=repr), sorted(via_literal, key=repr))
        found = evaluate(parsed, days=[DAY])
        moved = crawlers.close_day(self.sid, DAY, apply=False)
        self.assertEqual(sum(c.cold for c in found), moved["visitors"])
        self.assertEqual(moved["visitors"], 52)

    def test_the_script_sql_is_the_apps_query_and_select_only(self):
        spec = importlib.util.spec_from_file_location(
            "crawler_dryrun2", os.path.join(os.path.dirname(__file__), "..", "scripts", "crawler_dryrun.py")
        )
        dry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dry)
        sql = dry.build_sql(21)
        self.assertIn(crawlers._visitor_days_cte("x", pg=True).split("FROM events WHERE")[0], sql)
        self.assertIn("to_char(ts AT TIME ZONE 'UTC'", sql)
        for word in ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE"):
            self.assertNotIn(word, sql.upper())


class LabelTest(unittest.TestCase):
    def test_dashboard_names_the_agent(self):
        self.assertIn("katalog", main._bot_name("catalogue", "script"))


if __name__ == "__main__":
    unittest.main()
