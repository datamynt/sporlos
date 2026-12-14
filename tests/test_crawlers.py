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
from datetime import datetime, timezone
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
        self.crawl(DAY, 100, country="Sweden")        # over three times as many as usual, but not 5x
        self.assertIsNone(self.close())
        self.crawl(DAY, 60, country="Sweden", prefix="more", start=200)   # 160: 5x and more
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

    def test_kill_switch_and_missing_thresholds(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_FILTER": "0"}):
            self.assertIsNone(self.close())
        env = {k: v for k, v in os.environ.items() if k != "SPORLOS_CRAWLER_FACTOR"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(crawlers.settings())
            self.assertFalse(crawlers.enabled())
            self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 60)

    def test_one_site_can_be_switched_off(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_OFF_SITES": f"other, {self.site['public_id']}"}):
            self.assertIsNone(self.close())
        self.assertEqual(self.visitors(DAY, "China"), 60)
        with mock.patch.dict(os.environ, {"SPORLOS_CRAWLER_OFF_SITES": "someone-else"}):
            self.assertEqual(self.close()["visitors"], 60)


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
        self.assertEqual(moved(self.day_cells(DAY, cold=60, visitors=101, paths=60)), [])               # < 60 % of the cell
        self.assertEqual(len(moved(self.day_cells(DAY, cold=60, visitors=100, paths=60))), 1)
        self.assertEqual(moved(self.day_cells(DAY, cold=100, visitors=110, paths=74)), [])              # pages
        self.assertEqual(len(moved(self.day_cells(DAY, cold=100, visitors=110, paths=75))), 1)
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
        self.assertEqual(evaluate(site + hist + [today(39)], days=[DAY], cfg=c), [])       # 5 x 8 = 40
        self.assertEqual(len(evaluate(site + hist + [today(40)], days=[DAY], cfg=c)), 1)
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
        self.assertEqual(evaluate(self.big_home() + hist + [self.china(0, 120, 4)], days=[DAY], cfg=cfg()), [])   # 5 x 25
        self.assertEqual(len(evaluate(self.big_home() + hist + [self.china(0, 125, 4)], days=[DAY], cfg=cfg())), 1)

    def test_two_page_residue_raises_the_ordinary_bar_by_the_ordinary_factor_only(self):
        hist = [Cell(1, _d(DAY, b), "China", "desktop", "Chrome", "Windows", 30, 0, 0) for b in range(1, 12)]
        today = lambda cold: Cell(1, DAY, "China", "desktop", "Chrome", "Windows", cold, cold, cold)  # noqa: E731
        self.assertEqual(evaluate(self.big_home() + hist + [today(59)], days=[DAY], cfg=cfg()), [])    # 2 x 30
        self.assertEqual(len(evaluate(self.big_home() + hist + [today(60)], days=[DAY], cfg=cfg())), 1)

    def test_a_busy_cell_is_judged_against_its_ordinary_crowd(self):
        busy = [Cell(1, _d(DAY, b), "Sweden", "desktop", "Chrome", "Windows", 60, 0, 0) for b in range(1, 9)]
        home = self.big_home(per_day=600)
        today = lambda cold, vis: Cell(1, DAY, "Sweden", "desktop", "Chrome", "Windows", vis, cold, cold)  # noqa: E731
        self.assertEqual(evaluate(home + busy + [today(70, 130)], days=[DAY], cfg=cfg()), [])
        self.assertEqual(len(evaluate(home + busy + [today(130, 190)], days=[DAY], cfg=cfg())), 1)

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
            cur.execute(crawlers.cells_sql(where, c.load_share))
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
        self.assertIn("strpos(", sql)                       # the Postgres dialect, not SQLite's instr()
        for word in ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE", "TEMP"):
            self.assertNotIn(word, sql.upper())
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit):
                dry.build_sql(21)

    def test_goals_and_funnels_are_read_the_same_way_in_both_dialects(self):
        # the funnel step text the SQL looks for is what store.create_funnel writes
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"}, {"type": "event", "value": "pay"}])
        with store._cursor() as cur:
            cur.execute(f"SELECT steps FROM funnels WHERE site_id = {store.P}", (self.sid,))
            steps = cur.fetchone()["steps"]
        self.assertIn('"type": "event", "value": "pay"', steps)
        self.assertEqual(json.loads(steps)[1]["value"], "pay")


class LabelTest(unittest.TestCase):
    def test_dashboard_names_the_agent(self):
        self.assertIn("katalog", main._bot_name("catalogue", "script"))


if __name__ == "__main__":
    unittest.main()
