"""Catalogue crawlers (app/crawlers.py): a crowd of cold visitors, each on a different deep
page, that is moved to the robot count when a COMPLETED day closes, and ONLY then, never on
a day whose numbers are already fixed, and never someone who did something.

Synthetic data only. SQLite. The delete path and the lock are also tested on Postgres in
tests/test_crawlers_pg.py (skipped unless SPORLOS_TEST_PG is set; see its docstring); CI
without that variable does not cover them.

Run ONE FILE PER PROCESS (the suite owns its SQLite file):
    .venv/bin/python3 -m unittest tests.test_crawlers -v < /dev/null
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ.setdefault("SPORLOS_DB", _TMP_DB.name)
os.environ.pop("DATABASE_URL", None)

from app import crawlers, main, store  # noqa: E402
from app.crawlers import Cell, Settings, evaluate  # noqa: E402
from tests.crawler_helpers import CHROME, DAY, IPHONE, TEST_ENV, day_before as _d, make_case  # noqa: E402

CrawlerCase = make_case(store, crawlers)


def cfg() -> Settings:
    with mock.patch.dict(os.environ, TEST_ENV):
        return crawlers.settings()


class CaughtTest(CrawlerCase):
    def test_the_observed_pattern_is_moved_with_all_its_events(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 120)
        self.assertEqual(self.visitors(DAY, "China"), 120)
        res = self.close()
        self.assertEqual(res["visitors"], 120)
        self.assertEqual(res["events"], 240)           # pageview + page-load event each
        self.assertEqual(res["cells"], [{"country": "China", "device": "desktop", "browser": "Chrome",
                                         "os": "Windows", "visitors": 120, "hits": 240, "pages": 120}])
        self.assertEqual(self.visitors(DAY, "China"), 0)
        self.assertEqual(self.visitors(DAY, "Norway"), 6)  # the home market is untouched
        self.assertEqual(self.bot_n(), [("script", "catalogue", 240)])

    def test_the_report_lines_carry_counts_and_categories_only(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        lines = crawlers.report_lines(self.close())
        self.assertEqual(lines, [f"crawlers: moved site={self.sid} day={DAY} country=China "
                                 "cell=desktop/Chrome/Windows visitors=60 hits=120 pages=60"])

    def test_visitors_pageviews_and_funnel_events_no_longer_count_the_crawler(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        self.close()
        self.assertEqual(self.count(name="checkout_start"), 0)
        store.rollup_all(DAY)
        self.assertEqual(store.get_rollup(self.sid, DAY)["visitors"], 0)

    def test_second_run_moves_nothing(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        self.assertIsNotNone(self.close())
        self.assertIsNone(self.close())
        self.assertEqual(self.bot_n(), [("script", "catalogue", 120)])

    def test_dry_run_reports_the_same_and_writes_nothing(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        res = self.close(apply=False)
        self.assertEqual((res["visitors"], res["events"]), (60, 120))
        self.assertEqual(self.count(), 6 * 16 + 120)
        self.assertEqual(self.bot_n(), [])

    def test_a_few_visitors_share_a_page_and_are_still_caught(self):
        self.history(DAY)
        self.crawl(DAY, 88)
        for i in range(12):
            self.event(DAY, f"dup{i}", path="/bestill/PKG_0")
        self.assertEqual(self.close()["visitors"], 100)

    def test_every_row_of_a_moved_visitor_goes_even_one_without_a_country(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        self.event(DAY, "partial", path="/bestill/PARTIAL")
        self.event(DAY, "partial", name="checkout_start", path="/bestill/PARTIAL", country=None)
        self.assertEqual(self.count(visitor_hash="partial"), 2)
        res = self.close()
        self.assertEqual((res["visitors"], res["events"]), (61, 122))
        self.assertEqual(self.count(visitor_hash="partial"), 0)
        self.assertEqual(self.bot_n(), [("script", "catalogue", 122)])

    def test_the_cell_key_decides_not_the_whole_country(self):
        self.history(DAY)
        self.crawl(DAY, 60, ua=CHROME, prefix="a")
        self.crawl(DAY, 8, ua=IPHONE, prefix="b")      # same country, other cell, too few
        self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.visitors(DAY, "China"), 8)


class NotMovedTest(CrawlerCase):
    """Anything that can be explained without a robot."""

    def test_campaign_spike_with_referrer(self):
        self.history(DAY)
        for i in range(120):
            self.event(DAY, f"r{i}", path=f"/produkt/{i}", country="Sweden", ref="l.facebook.com")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "Sweden"), 120)

    def test_each_utm_field_alone_keeps_a_visitor_out(self):
        for field in ("utm", "utm_medium", "utm_campaign"):
            with self.subTest(field=field):
                self.setUp()
                self.history(DAY)
                self.crawl(DAY, 60)                                       # the crowd that IS caught
                self.event(DAY, "t1", path="/bestill/T1", **{field: "x"})  # one tagged visitor in it
                self.event(DAY, "t1", name="checkout_start", path="/bestill/T1", **{field: "x"})
                res = self.close()
                self.assertEqual(res["visitors"], 60)
                self.assertEqual(self.visitors(DAY, "China"), 1)
        # and without the tag the same visitor goes with the others
        self.setUp()
        self.history(DAY)
        self.crawl(DAY, 60)
        self.event(DAY, "t1", path="/bestill/T1")
        self.event(DAY, "t1", name="checkout_start", path="/bestill/T1")
        self.assertEqual(self.close()["visitors"], 61)

    def test_spike_on_one_landing_page(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"l{i}", path="/tilbud", country="Sweden")
        self.assertIsNone(self.close())

    def test_spike_on_few_pages(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"f{i}", path=f"/tilbud-{i % 6}", country="Sweden")
        self.assertIsNone(self.close())

    def test_spike_on_the_home_page(self):
        self.history(DAY)
        for i in range(200):
            self.event(DAY, f"h{i}", path="/", country="Sweden")
        self.assertIsNone(self.close())

    def test_small_site_five_visitors_a_day(self):
        for b in range(0, 8):
            self.crawl(_d(DAY, b), 5)
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 5)

    def test_under_the_floor_of_a_cell_without_history(self):
        self.history(DAY)
        self.crawl(DAY, 49)
        self.assertIsNone(self.close())
        self.crawl(DAY, 1, prefix="x", start=500)
        self.assertEqual(self.close()["visitors"], 50)

    def test_new_site_without_history(self):
        self.crawl(DAY, 80)
        self.assertIsNone(self.close())

    def test_home_market_is_exempt(self):
        self.history(DAY)                    # Norway is where the ordinary audience is
        self.crawl(DAY, 80, country="Norway")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "Norway"), 80)

    def test_a_country_with_a_real_audience_share_is_exempt_too(self):
        self.history(DAY, per_day=8)
        self.history(DAY, per_day=3, country="Denmark")     # 3 of 11 a day: over the home share
        self.crawl(DAY, 80, country="Denmark")
        self.assertIsNone(self.close())

    def test_a_steadily_cold_audience_is_not_a_spike(self):
        # An app webview or a help centre linked from mails: 30 cold visitors a day, every
        # day, in the same cell, each on a different page, next to a couple of ordinary ones.
        self.big_home(DAY)
        for b in range(1, 12):
            self.ordinary(_d(DAY, b), 2, country="Sweden")
            self.crawl(_d(DAY, b), 30, country="Sweden")
        self.crawl(DAY, 100, country="Sweden")        # well above usual, but below the factor
        self.assertIsNone(self.close())
        self.crawl(DAY, 60, country="Sweden", prefix="more", start=200)   # 160: above the factor
        self.assertEqual(self.close()["visitors"], 160)

    def test_other_device_cells_do_not_pool(self):
        self.history(DAY)
        self.crawl(DAY, 45, ua=CHROME, prefix="a")
        self.crawl(DAY, 45, ua=IPHONE, prefix="b")
        self.assertIsNone(self.close())

    def test_no_country_means_no_rule(self):
        self.history(DAY)
        self.crawl(DAY, 40, country=None)
        self.assertIsNone(self.close())

    def test_the_mail_campaign_from_the_review(self):
        """Review-request mails without utm: 22 iPhone users each open a different product
        page, no referrer, one page; the cell usually has 4 ordinary visitors. One of them
        submits a review, another buys (a purchase event without a revenue figure). Once in
        the home market and once in a country that is not."""
        self.big_home(DAY)
        for country in ("Norway", "Sweden"):
            for b in range(1, 12):
                self.ordinary(_d(DAY, b), 4, ua=IPHONE, country=country)
            self.ordinary(DAY, 6, ua=IPHONE, country=country)
            for i in range(22):
                self.event(DAY, f"m{country}{i}", path=f"/produkt/{i}", country=country, ua=IPHONE)
            self.event(DAY, f"m{country}3", name="review_submit", path="/produkt/3", country=country, ua=IPHONE)
            self.event(DAY, f"m{country}4", name="purchase", path="/produkt/4", country=country, ua=IPHONE)
        self.assertIsNone(self.close())
        self.assertEqual(self.count(name="review_submit"), 2)
        self.assertEqual(self.count(name="purchase"), 2)

    def test_it_runs_only_for_sites_that_are_opted_in(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        pid = self.site["public_id"]
        for value in ("", "someone-else", f"other,{pid}x"):
            with self.subTest(on_sites=value), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": value}):
                self.assertIsNone(self.close())
        env = {k: v for k, v in os.environ.items() if k != "SPORLOS_CRAWLER_ON_SITES"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(self.close())                       # unset: it runs nowhere
        self.assertEqual(self.visitors(DAY, "China"), 60)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": f"someone-else, {pid}"}):
            self.assertEqual(self.close()["visitors"], 60)

    def test_global_switch_values(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        for value in ("0", "off", "OFF", "Off", "disabled", "false", "no", "nope", "2", " x "):
            with self.subTest(filter=value), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_FILTER": value}):
                self.assertFalse(crawlers.enabled())
                self.assertIsNone(self.close(apply=False))
        for value in ("", "1", "on", "ON", "true", "yes"):
            with self.subTest(filter=value), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_FILTER": value}):
                self.assertTrue(crawlers.enabled())
        self.assertEqual(self.visitors(DAY, "China"), 60)

    def test_missing_threshold_means_off(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        for name in TEST_ENV:
            with self.subTest(missing=name):
                env = {k: v for k, v in os.environ.items() if k != name}
                with mock.patch.dict(os.environ, env, clear=True):
                    self.assertIsNone(crawlers.settings())
                    self.assertIsNone(self.close())

    def test_every_threshold_rejects_zero_negative_nan_inf_and_out_of_range(self):
        bad = {
            "SPORLOS_CRAWLER_MIN_COLD": ["0", "-5", "nan", "inf", "9", "2.5", "x", "1e999"],
            "SPORLOS_CRAWLER_MIN_COLD_NEW": ["0", "-5", "nan", "inf", "29", "x"],      # below MIN_COLD too
            "SPORLOS_CRAWLER_MIN_SHARE": ["0", "-0.1", "nan", "inf", "0.2", "1.5", "x"],
            "SPORLOS_CRAWLER_MIN_DIVERSITY": ["0", "-0.1", "nan", "inf", "0.2", "1.5", "x"],
            "SPORLOS_CRAWLER_FACTOR": ["0", "-4", "nan", "inf", "-inf", "1", "x"],
            "SPORLOS_CRAWLER_ORDINARY_FACTOR": ["0", "-3", "nan", "inf", "0.5", "x"],
            "SPORLOS_CRAWLER_MIN_SITE_DAYS": ["0", "-1", "nan", "inf", "15", "x"],
            "SPORLOS_CRAWLER_MIN_CELL_DAYS": ["0", "-1", "nan", "inf", "15", "x"],
            "SPORLOS_CRAWLER_HOME_SHARE": ["0", "-0.2", "nan", "inf", "0.9", "1", "x"],
        }
        self.assertEqual(set(bad), set(TEST_ENV))
        self.assertIsNotNone(crawlers.settings())
        for name, values in bad.items():
            for v in values:
                with self.subTest(name=name, value=v), mock.patch.dict(os.environ, {name: v}):
                    self.assertIsNone(crawlers.settings())
                    self.assertFalse(crawlers.enabled())

    def test_a_bad_value_is_logged_once_in_one_clear_line(self):
        crawlers._seen.clear()
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_HOME_SHARE": "nan"}):
            with self.assertLogs("sporlos", level="WARNING") as cm:
                crawlers.settings()
                crawlers.settings()
        self.assertEqual(cm.output, ["WARNING:sporlos:crawlers: filter OFF: SPORLOS_CRAWLER_HOME_SHARE is not a finite number"])

    def test_nan_home_share_cannot_make_a_campaign_cold_and_moved(self):
        self.big_home(DAY)
        for i in range(120):
            self.event(DAY, f"n{i}", path=f"/kampanje/{i}", country="Norway")
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_HOME_SHARE": "nan"}):
            self.assertIsNone(self.close())

    def test_zero_diversity_cannot_move_a_landing_page_crowd(self):
        self.history(DAY)
        for i in range(80):
            self.event(DAY, f"z{i}", path="/tilbud", country="Sweden")
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_MIN_DIVERSITY": "0"}):
            self.assertIsNone(self.close())


class LoadEventTest(CrawlerCase):
    """Which events may sit next to a cold visitor's page view: only those the owner lists."""

    def pid(self):
        return self.site["public_id"]

    def test_without_a_configured_load_event_a_visitor_with_any_event_is_not_cold(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        for value in ("", f"{self.pid()}:something_else", "other:checkout_start"):
            with self.subTest(load=value), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_LOAD_EVENTS": value}):
                self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 60)

    def test_a_pageview_only_crowd_needs_no_configuration(self):
        self.history(DAY)
        for i in range(60):
            self.event(DAY, f"p{i}", path=f"/bestill/P{i}")
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_LOAD_EVENTS": ""}):
            self.assertEqual(self.close()["visitors"], 60)

    def test_a_conversion_fired_by_most_of_a_cell_is_never_taken_for_a_page_load(self):
        # An RSVP mail: nearly everyone who lands submits. No config names it: nobody moves.
        self.history(DAY)
        for i in range(78):
            self.event(DAY, f"r{i}", path=f"/rsvp/{i}", country="Sweden")
            if i < 70:
                self.event(DAY, f"r{i}", name="rsvp_submit", path=f"/rsvp/{i}", country="Sweden")
        self.assertIsNone(self.close())
        self.assertEqual(self.count(name="rsvp_submit"), 70)

    def test_a_purchase_without_revenue_on_a_thank_you_page_stays(self):
        self.history(DAY)
        for i in range(75):
            self.event(DAY, f"t{i}", path=f"/takk/{i}", country="Sweden")
            self.event(DAY, f"t{i}", name="purchase", path=f"/takk/{i}", country="Sweden")
        self.assertIsNone(self.close())
        self.assertEqual(self.count(name="purchase"), 75)

    def test_only_the_listed_event_is_forgiven(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        self.event(DAY, "x", path="/bestill/X")
        self.event(DAY, "x", name="checkout_start", path="/bestill/X")
        self.event(DAY, "x", name="review_submit", path="/bestill/X")
        self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.count(name="review_submit"), 1)

    def test_load_event_config_is_parsed_defensively(self):
        pid = self.pid()
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_LOAD_EVENTS":
                                          f"{pid}:a, {pid}:b,bad,:c,d:,x'y:z,{pid}:pageview, w:q%"}):
            self.assertEqual(crawlers.load_events(), {pid: frozenset({"a", "b"})})

    def test_a_load_event_and_an_action_share_the_second_so_timing_cannot_separate_them(self):
        """Why the list is explicit. Measured on the real crawler and on real visitors alike:
        the page-load event fires in the same second as the page view, and a purchase on a
        thank-you page fires on load too."""
        self.history(DAY)
        self.crawl(DAY, 3)
        with store._cursor() as cur:
            cur.execute(f"SELECT COUNT(DISTINCT ts) AS n FROM events WHERE site_id = {store.P} AND visitor_hash = {store.P}",
                        (self.sid, f"c{DAY}-China-0"))
            self.assertEqual(cur.fetchone()["n"], 1)


class OptInBoundaryTest(CrawlerCase):
    """The filter, and everything it brought (the day lock, the catch-up), exists only for
    an opted-in site. For every other site the rollup is exactly what it always was."""

    def test_an_id_that_is_a_prefix_of_the_listed_one_is_not_judged_either_way(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        pid = self.site["public_id"]
        for listed in (pid[:-1], pid + "x", pid[:3], pid.lower() + "_"):
            with self.subTest(listed=listed), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": listed}):
                self.assertFalse(crawlers.site_enabled(self.sid))
                self.assertIsNone(self.close())
        for listed in (pid[:-1], pid + "x"):          # the same for the page-load list
            with self.subTest(load=listed), mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_LOAD_EVENTS": f"{listed}:checkout_start"}):
                self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 60)

    def test_without_configuration_the_rollup_takes_no_lock_and_runs_no_filter_query(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        clean = {k: v for k, v in os.environ.items() if not k.startswith("SPORLOS_CRAWLER_")}
        with mock.patch.dict(os.environ, clean, clear=True), \
                mock.patch.object(store, "lock_day") as lock, \
                mock.patch.object(crawlers, "site_enabled") as enabled:
            store.compute_rollup(self.sid, DAY)
            lock.assert_not_called()
            enabled.assert_not_called()               # not even the site lookup
            lines: list[str] = []
            store.rollup_all(None, lines)
            lock.assert_not_called()
            self.assertEqual(lines, [])
        self.assertEqual(store.get_rollup(self.sid, DAY)["visitors"], 60)

    def test_a_site_that_is_not_listed_takes_no_lock_even_when_others_are(self):
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": "someone-else"}), \
                mock.patch.object(store, "lock_day") as lock:
            store.compute_rollup(self.sid, DAY)
            lock.assert_not_called()

    def test_a_listed_site_does_take_the_lock(self):
        with mock.patch.object(store, "lock_day") as lock:
            store.compute_rollup(self.sid, DAY)
            lock.assert_called_once()
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_FILTER": "off"}), mock.patch.object(store, "lock_day") as lock:
            store.compute_rollup(self.sid, DAY)       # listed, but the filter is switched off
            lock.assert_not_called()

    def test_retention_counts_only_the_days_it_really_sealed(self):
        old = (datetime.now(timezone.utc) - timedelta(days=100)).strftime("%Y-%m-%d")
        older = (datetime.now(timezone.utc) - timedelta(days=101)).strftime("%Y-%m-%d")
        self.event(old, "r1", path="/gammel")
        self.event(older, "r2", path="/eldre")
        real = store.compute_rollup

        def busy_for_one(sid, day):
            if sid == self.sid and day == older:
                raise store.DayLockBusy("x")
            return real(sid, day)

        def rollup_rows():
            with store._cursor() as cur:
                cur.execute("SELECT COUNT(*) AS n FROM daily_rollups")
                return cur.fetchone()["n"]

        before = rollup_rows()
        with mock.patch.object(store, "compute_rollup", side_effect=busy_for_one):
            deleted, sealed = store.retention_sweep(90)
        self.assertEqual(deleted, 0)
        self.assertEqual(sealed, rollup_rows() - before)       # what was reported is what was sealed
        self.assertGreaterEqual(sealed, 1)
        with store._cursor() as cur:
            cur.execute("SELECT 1 AS x FROM daily_rollups WHERE site_id = " + store.P + " AND day = " + store.P, (self.sid, older))
            self.assertIsNone(cur.fetchone())                   # the busy one is not sealed
        before = rollup_rows()
        deleted, sealed = store.retention_sweep(90)             # free again: the rest is sealed, then deleted
        self.assertEqual(sealed, rollup_rows() - before)
        self.assertGreaterEqual(sealed, 1)
        self.assertGreaterEqual(deleted, 2)

    def test_retention_and_burst_survive_a_busy_day(self):
        old = (datetime.now(timezone.utc) - timedelta(days=100)).strftime("%Y-%m-%d")
        self.event(old, "r1", path="/gammel")
        with mock.patch.object(store, "compute_rollup", side_effect=store.DayLockBusy("x")):
            deleted, sealed = store.retention_sweep(90)
        self.assertEqual(deleted, 0)                  # nothing deleted before every old day is sealed
        self.assertEqual(self.count(), 1)
        deleted, _ = store.retention_sweep(90)        # free again: sealed, then deleted
        self.assertGreaterEqual(deleted, 1)
        self.assertEqual(self.count(), 0)
        from app import burst
        res = [{"site_id": self.sid, "days": [DAY]}]
        with mock.patch.object(burst, "fetch_landings", return_value=[]), \
                mock.patch.object(burst, "find_bursts", return_value=[]), \
                mock.patch.object(burst, "apply_bursts", return_value=res), \
                mock.patch.object(store, "compute_rollup", side_effect=store.DayLockBusy("x")):
            self.assertEqual(burst.backfill(self.sid, datetime(2026, 12, 1), datetime(2026, 12, 11), apply=True), res)


class CatchUpTest(CrawlerCase):
    """A day skipped (lock busy) is not lost: the nightly run rolls up any of the last
    CATCH_UP_DAYS completed days that has events but no rollup row, for opted-in sites."""

    def setUp(self):
        super().setUp()
        self.yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
        self.missed = _d(self.yesterday, 3)

    def rollup_row(self, day):
        with store._cursor() as cur:
            cur.execute(f"SELECT 1 AS x FROM daily_rollups WHERE site_id = {store.P} AND day = {store.P}", (self.sid, day))
            return cur.fetchone() is not None

    def test_a_missed_day_is_rolled_up_and_judged_like_any_completed_day(self):
        self.history(self.missed)
        self.ordinary(self.missed, 5)
        self.crawl(self.missed, 60)
        self.assertFalse(self.rollup_row(self.missed))
        lines: list[str] = []
        store.rollup_all(None, lines)
        self.assertTrue(self.rollup_row(self.missed))
        self.assertIn(f"rollup: CAUGHT UP site={self.sid} day={self.missed}", lines)
        self.assertTrue(any(f"site={self.sid} day={self.missed} country=China" in ln for ln in lines))
        self.assertEqual(store.get_rollup(self.sid, self.missed)["visitors"], 5)
        lines2: list[str] = []
        store.rollup_all(None, lines2)                # and it is done: nothing more tomorrow
        self.assertNotIn(f"rollup: CAUGHT UP site={self.sid} day={self.missed}", lines2)

    def test_a_site_that_is_not_listed_is_not_caught_up(self):
        self.history(self.missed)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": "someone-else"}):
            store.rollup_all(None, [])
        self.assertFalse(self.rollup_row(self.missed))

    def test_only_the_last_seven_days_and_only_days_with_events(self):
        last_in, first_out = _d(self.yesterday, store.CATCH_UP_DAYS), _d(self.yesterday, store.CATCH_UP_DAYS + 1)
        for d in (last_in, first_out, self.missed):
            self.event(d, "x", path="/a", country="Norway")
        store.rollup_all(None, [])
        self.assertTrue(self.rollup_row(last_in))
        self.assertFalse(self.rollup_row(first_out))
        self.assertTrue(self.rollup_row(self.missed))
        self.assertFalse(self.rollup_row(_d(self.yesterday, 5)))      # no events: no row invented

    def test_a_day_with_a_row_is_left_alone_and_a_manual_day_catches_nothing_up(self):
        self.event(self.missed, "x", path="/a", country="Norway")
        store.rollup_all(self.yesterday, [])
        self.assertFalse(self.rollup_row(self.missed))                # an explicit day is just that day
        self.seal(self.missed, anchored=True)
        before = store.get_rollup(self.sid, self.missed)["rollup_hash"]
        store.rollup_all(None, [])
        self.assertEqual(store.get_rollup(self.sid, self.missed)["rollup_hash"], before)

    def test_a_busy_day_is_skipped_visibly_and_retried_the_next_night(self):
        self.event(self.missed, "x", path="/a", country="Norway")
        real = store.compute_rollup

        def busy(sid, day):
            if sid == self.sid and day == self.missed:
                raise store.DayLockBusy("x")
            return real(sid, day)

        lines: list[str] = []
        with mock.patch.object(store, "compute_rollup", side_effect=busy):
            store.rollup_all(None, lines)
        self.assertTrue(any(ln.startswith(f"rollup: SKIPPED site={self.sid} day={self.missed}") for ln in lines))
        self.assertFalse(self.rollup_row(self.missed))
        store.rollup_all(None, [])                                    # next night
        self.assertTrue(self.rollup_row(self.missed))


class MalformedFunnelTest(CrawlerCase):
    """Funnel steps that are not a JSON array of objects are ignored, the same on both
    databases, and never make the pass fail."""

    def put(self, steps_text):
        with store._cursor() as cur:
            cur.execute(f"INSERT INTO funnels (site_id, name, steps) VALUES ({store.P}, 'x', {store.P})",
                        (self.sid, steps_text))

    def test_malformed_steps_are_ignored(self):
        bad = ['[{"type":"path","value":"/"}, 5, "x", null, [1], {"type":"event"}, {"value":"v"}]',
               '{"a": 1}', '"just a string"', "5", "null", "not json at all", "", "[",
               '{"a": {"type": "event", "value": "checkout_start"}, "b": {"type": "event", "value": "checkout_start"}}', '[{"type": "event", "value": {"n": 1}}]']
        self.history(DAY)
        self.crawl(DAY, 60)
        for text in bad:
            with self.subTest(steps=text):
                self.put(text)
                self.assertEqual(self.close(apply=False)["visitors"], 60)     # no error, nothing protected by garbage
        found = crawlers.fetch_cells(self.sid, DAY, DAY, cfg())
        self.assertEqual(sum(c.cold for c in found), 60)

    def test_a_valid_step_next_to_garbage_still_protects(self):
        self.put('[{"type":"path","value":"/"}, 5, {"type":"path","value":"/bestill/PKG_3"}, null]')
        self.history(DAY)
        self.crawl(DAY, 60)
        self.assertEqual(self.close()["visitors"], 59)


class WhoStaysTest(CrawlerCase):
    """In a cell that is a crawl, the one who did something stays."""

    def crowd(self, n=60):
        self.history(DAY)
        self.crawl(DAY, n)

    def test_real_visitors_in_the_same_cell_stay(self):
        self.crowd()
        self.event(DAY, "buyer", path="/", ref="www.google.com")               # came from a search
        self.event(DAY, "buyer", name="checkout_start", path="/bestill/AB_1", ref="www.google.com")
        self.event(DAY, "browser", path="/priser")                             # cold, but a second page
        self.event(DAY, "browser", path="/pakker")
        self.event(DAY, "paid", path="/bestill/ZZ_9")                          # cold, but bought
        self.event(DAY, "paid", name="purchase", path="/takk", revenue=19900)
        self.event(DAY, "ad", path="/bestill/XY_3", utm="google")              # tagged
        self.event(DAY, "bigday", path="/a")                                   # 4 events
        for k in range(3):
            self.event(DAY, "bigday", name=f"click{k}", path="/a")
        self.event(DAY, "root", path="/")                                      # the home page
        self.event(DAY, "money", path="/bestill/Q1")                           # revenue on the page-load event
        self.event(DAY, "money", name="checkout_start", path="/bestill/Q1", revenue=500)
        self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.visitors(DAY, "China"), 7)
        self.assertEqual(self.count(revenue_cents=19900), 1)
        self.assertEqual(self.count(revenue_cents=500), 1)

    def test_an_event_that_is_rare_in_the_cell_is_a_conversion_and_stays(self):
        self.crowd()
        self.event(DAY, "review", path="/bestill/R1")
        self.event(DAY, "review", name="review_submit", path="/bestill/R1")
        self.event(DAY, "bought", path="/bestill/R2")
        self.event(DAY, "bought", name="purchase", path="/bestill/R2")        # no revenue figure
        res = self.close()
        self.assertEqual(res["visitors"], 60)
        self.assertEqual(self.count(name="review_submit"), 1)
        self.assertEqual(self.count(name="purchase"), 1)

    def test_an_event_everyone_in_the_cell_fires_is_a_page_load_event(self):
        self.crowd()
        self.assertEqual(self.count(name="checkout_start"), 60)
        self.assertEqual(self.close()["events"], 120)

    def test_a_visitor_with_an_item_row_is_never_moved(self):
        self.crowd()
        self.event(DAY, "cart", path="/bestill/C1", items=2)
        self.event(DAY, "cart", name="checkout_start", path="/bestill/C1")
        self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.count("event_items"), 2)
        self.assertEqual(self.visitors(DAY, "China"), 1)

    def test_a_goal_event_is_never_moved_even_when_everyone_fires_it(self):
        self.crowd()
        store.create_goal(self.sid, "Start", "event", "checkout_start")
        self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 60)

    def test_a_goal_page_stays(self):
        self.crowd()
        store.create_goal(self.sid, "Order", "path", "/bestill/PKG_5")
        self.assertEqual(self.close()["visitors"], 59)
        self.assertEqual(self.visitors(DAY, "China"), 1)

    def test_funnel_steps_after_the_first_stay_but_the_first_does_not(self):
        self.crowd()
        steps = [{"type": "event", "value": "checkout_start"}, {"type": "event", "value": "purchase"}]
        store.create_funnel(self.sid, "Kjøp", steps)
        self.event(DAY, "bought", path="/bestill/R2")
        self.event(DAY, "bought", name="purchase", path="/bestill/R2")
        res = self.close()                       # checkout_start is step one: not protected
        self.assertEqual(res["visitors"], 60)
        self.assertEqual(self.count(name="purchase"), 1)
        # a funnel that has checkout_start AFTER its first step protects every one of them
        self.setUp()
        self.crowd()
        store.create_funnel(self.sid, "Kjøp", [{"type": "path", "value": "/"}] + steps)
        self.assertIsNone(self.close())

    def test_an_item_row_alone_protects_in_the_group_query(self):
        self.crowd()
        self.event(DAY, "cart", path="/bestill/C1", items=1)
        self.event(DAY, "cart", name="checkout_start", path="/bestill/C1")
        found = crawlers.fetch_cells(self.sid, DAY, DAY, cfg())
        china = [c for c in found if c.country == "China"][0]
        self.assertEqual((china.visitors, china.cold), (61, 60))


class ClosedDaysOnlyTest(CrawlerCase):
    def seal_and_check(self, anchored):
        self.history(DAY)
        self.crawl(DAY, 80)
        self.seal(DAY, anchored=anchored)
        before = self.count()
        self.assertIsNone(self.close())
        self.assertEqual(self.count(), before)
        self.assertEqual(self.bot_n(), [])

    def test_an_anchored_day_is_never_touched(self):
        self.seal_and_check(True)

    def test_a_day_with_a_rollup_row_is_not_touched_even_before_it_is_anchored(self):
        self.seal_and_check(False)

    def test_the_guard_inside_the_transaction_holds_on_its_own(self):
        # The row is written between the caller's decision and the delete: the only check
        # that can see it is the one under the lock.
        self.history(DAY)
        self.crawl(DAY, 80)
        self.seal(DAY, anchored=False)
        self.assertIsNone(self.close())

    def test_today_is_not_a_completed_day(self):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.history(today)
        self.crawl(today, 80)
        self.assertIsNone(crawlers.close_day(self.sid, today))
        self.assertEqual(self.visitors(today, "China"), 80)
        self.assertTrue(crawlers.completed(_d(today, 1)))
        self.assertFalse(crawlers.completed(today))

    def test_a_manual_rollup_of_today_does_not_judge_a_partial_day(self):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.history(today)
        self.crawl(today, 80)
        store.rollup_all(today)
        self.assertEqual(self.visitors(today, "China"), 80)

    def test_rollup_all_classifies_before_the_rollup_and_never_after(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 70)
        lines: list[str] = []
        store.rollup_all(DAY, lines)
        self.assertTrue(any(f"site={self.sid} day={DAY} country=China" in ln for ln in lines))
        r = store.get_rollup(self.sid, DAY)
        self.assertEqual(r["visitors"], 6)            # the sealed number is the clean one
        with store._cursor() as cur:                  # the anchor job runs
            cur.execute("UPDATE daily_rollups SET txid = 'tx1' WHERE site_id = ? AND day = ?", (self.sid, DAY))
        self.crawl(DAY, 40, prefix="late")            # a straggler, and the job runs again
        store.rollup_all(DAY)
        self.assertEqual(store.get_rollup(self.sid, DAY)["rollup_hash"], r["rollup_hash"])
        self.assertEqual(self.visitors(DAY, "China"), 40)

    def test_a_failing_pass_is_reported_and_does_not_stop_the_rollup(self):
        self.history(DAY)
        self.crawl(DAY, 70)
        lines: list[str] = []
        with mock.patch.object(crawlers, "close_day", side_effect=RuntimeError("boom")):
            store.rollup_all(DAY, lines)
        self.assertIn(f"crawlers: FAILED site={self.sid} day={DAY} error=RuntimeError", lines)
        self.assertIsNotNone(store.get_rollup(self.sid, DAY))     # sealed unfiltered, but visibly

    def test_other_days_are_not_judged_by_this_day(self):
        self.history(DAY)
        self.crawl(_d(DAY, 2), 80)
        self.crawl(DAY, 80)
        self.assertEqual(self.close()["visitors"], 80)
        self.assertEqual(self.visitors(_d(DAY, 2), "China"), 80)


class RuleUnitTest(unittest.TestCase):
    def day_cells(self, day, cold=100, visitors=110, paths=95, country="China", site=1):
        return Cell(site, day, country, "desktop", "Chrome", "Windows", visitors, cold, paths)

    def old_site(self, site=1, n=9):
        return [Cell(site, _d(DAY, b), "Norway", "desktop", "Chrome", "Windows", 20, 0, 0) for b in range(1, n + 1)]

    def test_each_condition_alone_blocks(self):
        c = cfg()
        base = self.old_site()

        def moved(cell):
            return evaluate(base + [cell], days=[DAY], cfg=c)

        self.assertEqual(len(moved(self.day_cells(DAY))), 1)
        self.assertEqual(moved(self.day_cells(DAY, cold=49, visitors=50, paths=49)), [])                # floor, no history
        self.assertEqual(len(moved(self.day_cells(DAY, cold=50, visitors=50, paths=50))), 1)
        self.assertEqual(moved(self.day_cells(DAY, cold=60, visitors=110, paths=60)), [])               # not most of the cell
        self.assertEqual(len(moved(self.day_cells(DAY, cold=60, visitors=109, paths=60))), 1)
        self.assertEqual(moved(self.day_cells(DAY, cold=100, visitors=110, paths=69)), [])              # pages
        self.assertEqual(len(moved(self.day_cells(DAY, cold=100, visitors=110, paths=70))), 1)
        self.assertEqual(moved(self.day_cells(DAY, country="Norway")), [])                              # home market
        self.assertEqual(moved(self.day_cells(DAY, site=2)), [])                                        # no history for site 2

    def test_history_guard_and_judged_days(self):
        cells = [self.day_cells(DAY)] + self.old_site(n=2)
        self.assertEqual(evaluate(cells, days=[DAY], cfg=cfg()), [])           # two active days: too young
        more = [self.day_cells(DAY)] + self.old_site(n=3)
        self.assertEqual(len(evaluate(more, days=[DAY], cfg=cfg())), 1)
        self.assertEqual(evaluate(more, days=[_d(DAY, 1)], cfg=cfg()), [])     # history days are not judged

    def test_cold_history_and_floor_with_usable_history(self):
        c = cfg()
        hist = [Cell(1, _d(DAY, b), "Sweden", "desktop", "Chrome", "Windows", 10, 8, 8) for b in range(1, 9)]
        today = lambda cold: Cell(1, DAY, "Sweden", "desktop", "Chrome", "Windows", cold + 2, cold, cold)  # noqa: E731
        site = self.old_site()
        self.assertEqual(evaluate(site + hist + [today(31)], days=[DAY], cfg=c), [])       # factor x 8 = 32
        self.assertEqual(len(evaluate(site + hist + [today(32)], days=[DAY], cfg=c)), 1)
        # with only a day or two of history the cell is "new": the higher floor applies
        thin = hist[:1]
        self.assertEqual(evaluate(site + thin + [today(49)], days=[DAY], cfg=c), [])
        self.assertEqual(len(evaluate(site + thin + [today(50)], days=[DAY], cfg=c)), 1)

    def big_home(self, n=14, per_day=200):
        return [Cell(1, _d(DAY, b), "Norway", "desktop", "Chrome", "Windows", per_day, 0, 0) for b in range(1, n + 1)]

    def china(self, back, cold, ordinary=0):
        return Cell(1, _d(DAY, back), "China", "desktop", "Chrome", "Windows", cold + ordinary, cold, cold)

    def test_a_crawler_already_recognised_does_not_become_the_baseline(self):
        hist = [self.china(b, 60, 6) for b in range(1, 11)]
        self.assertEqual(len(evaluate(self.big_home() + hist + [self.china(0, 60, 6)], days=[DAY], cfg=cfg())), 1)

    def test_a_crawler_under_the_floor_does_raise_the_bar_for_itself(self):
        # The known limit: what was never flagged stays in the baseline.
        hist = [self.china(b, 25, 4) for b in range(1, 12)]       # under the floor every day
        self.assertEqual(evaluate(self.big_home() + hist + [self.china(0, 99, 4)], days=[DAY], cfg=cfg()), [])    # factor x 25
        self.assertEqual(len(evaluate(self.big_home() + hist + [self.china(0, 100, 4)], days=[DAY], cfg=cfg())), 1)

    def test_two_page_residue_raises_the_ordinary_bar_by_the_ordinary_factor_only(self):
        hist = [Cell(1, _d(DAY, b), "China", "desktop", "Chrome", "Windows", 30, 0, 0) for b in range(1, 12)]
        today = lambda cold: Cell(1, DAY, "China", "desktop", "Chrome", "Windows", cold, cold, cold)  # noqa: E731
        self.assertEqual(evaluate(self.big_home() + hist + [today(89)], days=[DAY], cfg=cfg()), [])    # ordinary factor x 30
        self.assertEqual(len(evaluate(self.big_home() + hist + [today(90)], days=[DAY], cfg=cfg())), 1)

    def test_a_busy_cell_is_judged_against_its_ordinary_crowd(self):
        busy = [Cell(1, _d(DAY, b), "Sweden", "desktop", "Chrome", "Windows", 60, 0, 0) for b in range(1, 9)]
        home = self.big_home(per_day=600)
        today = lambda cold, vis: Cell(1, DAY, "Sweden", "desktop", "Chrome", "Windows", vis, cold, cold)  # noqa: E731
        self.assertEqual(evaluate(home + busy + [today(170, 230)], days=[DAY], cfg=cfg()), [])
        self.assertEqual(len(evaluate(home + busy + [today(180, 240)], days=[DAY], cfg=cfg())), 1)

    def test_a_crawlers_own_country_does_not_become_a_home_market(self):
        # China's two-page visitors would make it 30 % of the ordinary audience, but those
        # were crawl days: flagged cells count for nothing towards a home market.
        hist = [Cell(1, _d(DAY, b), "China", "desktop", "Chrome", "Windows", 240, 200, 200) for b in range(1, 11)]
        self.assertEqual(len(evaluate(self.big_home(per_day=50) + hist + [self.china(0, 200, 5)], days=[DAY], cfg=cfg())), 1)

    def test_settings_come_from_the_environment_only(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(crawlers.settings())
        with mock.patch.dict(os.environ, {**TEST_ENV, "SPORLOS_CRAWLER_FACTOR": "bad"}):
            self.assertIsNone(crawlers.settings())
        with mock.patch.dict(os.environ, {**TEST_ENV, "SPORLOS_CRAWLER_MIN_COLD": "25"}):
            self.assertEqual(crawlers.settings().min_cold, 25)
        for f in dataclasses.fields(Settings):          # no number is hidden in the class
            self.assertIs(f.default, dataclasses.MISSING)


class DryRunMatchesTheAppTest(CrawlerCase):
    """The dry-run script emits the app's own group query; the same fixture must give the
    same cells whether it runs with parameters (the nightly pass) or with literals (the
    script), and the script's parser must read what psql would print."""

    def script(self, name):
        spec = importlib.util.spec_from_file_location(
            name, os.path.join(os.path.dirname(__file__), "..", "scripts", "crawler_dryrun.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_same_cells_and_same_verdict(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 60)
        self.crawl(DAY, 55, country="Brazil")
        c = cfg()
        via_app = crawlers.fetch_cells(self.sid, _d(DAY, 28), DAY, c)
        where = f"site_id = {self.sid} AND ts >= '{_d(DAY, 28)} 00:00:00' AND ts < '{_d(DAY, -1)} 00:00:00'"
        with store._cursor() as cur:
            cur.execute(crawlers.cells_sql(where, crawlers.load_events()))
            via_literal = [crawlers.cell_from_row(r) for r in cur.fetchall()]
        self.assertEqual(sorted(via_app, key=repr), sorted(via_literal, key=repr))
        dry = self.script("crawler_dryrun")
        lines = [f"S|{self.sid}|{self.site['public_id']}"] + [
            "|".join(["C", str(x.site_id), x.day, x.country or "", x.device or "", x.browser or "", x.os or "",
                      str(x.visitors), str(x.cold), str(x.paths)])
            for x in via_literal
        ]
        _public, _rollups, parsed = dry.parse(lines)
        self.assertEqual(sorted(parsed, key=repr), sorted(via_literal, key=repr))
        found = evaluate(parsed, days=[DAY], cfg=c)
        moved = crawlers.close_day(self.sid, DAY, apply=False)
        self.assertEqual(sum(x.cold for x in found), moved["visitors"])
        self.assertEqual(moved["visitors"], 115)

    def test_the_script_sql_is_the_apps_query_and_select_only(self):
        dry = self.script("crawler_dryrun2")
        sql = dry.build_sql(21)
        self.assertIn("to_char(ts AT TIME ZONE 'UTC'", sql)
        self.assertIn("jsonb_array_elements(", sql)         # the Postgres dialect, not SQLite's json_each()
        self.assertNotIn("json_each", sql)
        for word in ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE", "TEMP"):
            self.assertNotIn(word, sql.upper())
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit):
                dry.build_sql(21)

    def test_report_judges_only_opted_in_sites_unless_asked(self):
        import contextlib
        import io
        self.history(DAY)
        self.crawl(DAY, 60)
        dry = self.script("crawler_dryrun3")
        c = cfg()
        with store._cursor() as cur:
            cur.execute(crawlers.cells_sql(f"site_id = {self.sid}", crawlers.load_events()))
            cells = [crawlers.cell_from_row(r) for r in cur.fetchall()]
        lines = [f"S|{self.sid}|{self.site['public_id']}"] + [
            "|".join(["C", str(x.site_id), x.day, x.country or "", x.device or "", x.browser or "", x.os or "",
                      str(x.visitors), str(x.cold), str(x.paths)]) for x in cells]

        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.strptime("2026-12-12", "%Y-%m-%d").replace(tzinfo=tz)

        def run(**kw):
            out = io.StringIO()
            with mock.patch.object(dry, "datetime", Fixed), contextlib.redirect_stdout(out):
                dry.report(lines, 5, None, "Norway", **kw)
            return out.getvalue()

        opted = run()
        self.assertIn(f"{self.sid:>7} | ", opted)
        self.assertIn("60 |", opted.replace("  ", " "))                 # judged: would reclassify 60
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_ON_SITES": "someone-else"}):
            not_opted = run()
            self.assertIn("0 opted in", not_opted)
            self.assertNotIn("60 |", not_opted.replace("  ", " "))
            self.assertIn("ALL", run(all_sites=True))
        self.assertIsNotNone(c)

    def test_the_funnel_step_is_parsed_not_substring_matched(self):
        # create_funnel stores json.dumps(steps): non-ASCII text is escaped as \\uXXXX, so a
        # substring match on the raw JSON would never find "/påmelding".
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"}, {"type": "path", "value": "/påmelding"}])
        with store._cursor() as cur:
            cur.execute(f"SELECT steps FROM funnels WHERE site_id = {store.P}", (self.sid,))
            steps = cur.fetchone()["steps"]
        self.assertIn("\\u00e5", steps)
        self.assertNotIn("påmelding", steps)
        self.history(DAY)
        self.crawl(DAY, 60)
        for i in range(5):                                            # cold in every other respect
            self.event(DAY, f"q{i}", path="/påmelding")
        res = self.close()
        self.assertEqual(res["visitors"], 60)
        self.assertEqual(self.visitors(DAY, "China"), 5)

    def test_a_number_valued_funnel_step_protects_like_text(self):
        # json_extract returns an INTEGER for {"value": 5} on SQLite; Postgres' ->> gives text.
        pid = self.site["public_id"]
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"}, {"type": "event", "value": 5}])
        self.history(DAY)
        self.crawl(DAY, 60)
        for i in range(4):
            self.event(DAY, f"n{i}", path=f"/n/{i}")
            self.event(DAY, f"n{i}", name="5", path=f"/n/{i}")
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_LOAD_EVENTS": f"{pid}:checkout_start,{pid}:5"}):
            self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.count(name="5"), 4)

    def test_a_non_ascii_funnel_event_step_is_matched_too(self):
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"}, {"type": "event", "value": "påmelding"}])
        self.history(DAY)
        self.crawl(DAY, 60)
        with store._cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS n FROM ({crawlers._facts_cte('site_id = ' + str(self.sid), crawlers.load_events())} "
                        "SELECT id FROM ev WHERE prot = 1) t")
            self.assertEqual(cur.fetchone()["n"], 0)
        self.event(DAY, "s", name="påmelding", path="/arr/1")
        with store._cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS n FROM ({crawlers._facts_cte('site_id = ' + str(self.sid), crawlers.load_events())} "
                        "SELECT id FROM ev WHERE prot = 1) t")
            self.assertEqual(cur.fetchone()["n"], 1)


class LabelTest(unittest.TestCase):
    def test_dashboard_names_the_agent(self):
        self.assertIn("katalog", main._bot_name("catalogue", "script"))


if __name__ == "__main__":
    unittest.main()
