"""Postgres-only tests for the catalogue-crawler pass: the delete path with real types, and
the per-(site, day) advisory lock that keeps a rollup and a reclassification apart.

Skipped unless SPORLOS_TEST_PG points at a throwaway database. The rest of the suite is
SQLite, so without this variable CI does NOT cover these two things. Run it by hand:

    docker run -d --rm --name sporlos-test-pg -e POSTGRES_PASSWORD=t \\
        -e POSTGRES_USER=sporlos -e POSTGRES_DB=sporlos -p 127.0.0.1:55439:5432 postgres:16
    SPORLOS_TEST_PG=postgresql://sporlos:t@127.0.0.1:55439/sporlos \\
        .venv/bin/python3 -m unittest tests.test_crawlers_pg -v < /dev/null

Must run in its own process: store.py picks its backend at import time.
"""

from __future__ import annotations

import os
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

_PG = os.environ.get("SPORLOS_TEST_PG")
if _PG:
    os.environ["DATABASE_URL"] = _PG
    from app import crawlers, store  # noqa: E402
    from tests.crawler_helpers import DAY, make_case  # noqa: E402

    _Base = make_case(store, crawlers)
else:  # pragma: no cover
    _Base = unittest.TestCase


@unittest.skipUnless(_PG, "SPORLOS_TEST_PG not set")
class PostgresDeletePathTest(_Base):
    def test_the_nightly_pass_on_postgres(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 70)
        self.event(DAY, "cart", path="/bestill/C1", items=2)
        self.event(DAY, "cart", name="checkout_start", path="/bestill/C1")
        dry = self.close(apply=False)
        self.assertEqual((dry["visitors"], dry["events"]), (70, 140))
        self.assertEqual(self.count(), 6 * 16 + 12 + 140 + 2)
        res = self.close()
        self.assertEqual((res["visitors"], res["events"]), (70, 140))
        self.assertEqual(self.bot_n(), [("script", "catalogue", 140)])
        self.assertEqual(self.count("event_items"), 2)
        self.assertIsNone(self.close())
        lines: list[str] = []
        store.rollup_all(DAY, lines)
        self.assertEqual(store.get_rollup(self.sid, DAY)["visitors"], 7)
        self.assertIsNone(self.close())             # the row exists now

    def test_goal_and_funnel_protection_in_postgres_sql(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"},
                                            {"type": "event", "value": "checkout_start"}])
        self.assertIsNone(self.close())

    def test_the_first_funnel_step_does_not_protect_on_postgres(self):
        store.create_funnel(self.sid, "f", [{"type": "event", "value": "checkout_start"},
                                            {"type": "event", "value": "purchase"}])
        self.history(DAY)
        self.crawl(DAY, 60)
        self.assertEqual(self.close()["visitors"], 60)

    def test_every_row_of_a_moved_visitor_goes_even_one_without_a_country(self):
        self.history(DAY)
        self.crawl(DAY, 60)
        self.event(DAY, "partial", path="/bestill/PARTIAL")
        self.event(DAY, "partial", name="checkout_start", path="/bestill/PARTIAL", country=None)
        res = self.close()
        self.assertEqual((res["visitors"], res["events"]), (61, 122))
        self.assertEqual(self.count(visitor_hash="partial"), 0)

    def test_a_number_valued_funnel_step_protects_like_text_on_postgres(self):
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
        self.assertEqual(sealed, rollup_rows() - before)

    def test_non_ascii_funnel_steps_are_parsed_on_postgres(self):
        store.create_funnel(self.sid, "f", [{"type": "path", "value": "/"}, {"type": "path", "value": "/påmelding"}])
        self.history(DAY)
        self.crawl(DAY, 60)
        for i in range(5):
            self.event(DAY, f"q{i}", path="/påmelding")
        self.assertEqual(self.close()["visitors"], 60)
        self.assertEqual(self.visitors(DAY, "China"), 5)


@unittest.skipUnless(_PG, "SPORLOS_TEST_PG not set")
class PostgresLockTest(_Base):
    """The race the review reproduced: a second connection commits compute_rollup (and an
    anchor) between close_day's check and its delete, leaving an anchored row that counts
    the crawlers twice. With the lock, the rollup waits for the whole pass (and sees the
    clean day), or the pass finds the row and leaves the day alone."""

    def test_rollup_started_during_the_pass_waits_and_sees_the_clean_day(self):
        self.history(DAY)
        self.ordinary(DAY, 6)
        self.crawl(DAY, 70)
        inside, release = threading.Event(), threading.Event()
        order: list[str] = []

        def hold():
            inside.set()
            order.append("pass holds the lock")
            release.wait(20)

        def run_pass():
            with mock.patch.object(crawlers, "_after_lock", hold):
                crawlers.close_day(self.sid, DAY)
            order.append("pass committed")

        def run_rollup():
            store.compute_rollup(self.sid, DAY)
            order.append("rollup committed")

        a = threading.Thread(target=run_pass)
        a.start()
        self.assertTrue(inside.wait(20))
        b = threading.Thread(target=run_rollup)
        b.start()
        b.join(1.5)
        self.assertTrue(b.is_alive(), "compute_rollup must wait for the day's lock")
        self.assertIsNone(store.get_rollup(self.sid, DAY))
        release.set()
        a.join(20)
        b.join(20)
        self.assertEqual(order, ["pass holds the lock", "pass committed", "rollup committed"])
        r = store.get_rollup(self.sid, DAY)
        self.assertEqual(r["visitors"], 6)
        self.assertEqual(r["pageviews"], 12)

    def test_a_rollup_that_committed_first_is_respected(self):
        self.history(DAY)
        self.crawl(DAY, 70)
        store.compute_rollup(self.sid, DAY)
        with store._cursor() as cur:               # and the anchor job ran
            cur.execute("UPDATE daily_rollups SET txid = 'tx1' WHERE site_id = %s", (self.sid,))
        before = store.get_rollup(self.sid, DAY)
        self.assertIsNone(self.close())
        self.assertEqual(self.count(name="checkout_start"), 70)
        self.assertEqual(store.get_rollup(self.sid, DAY)["rollup_hash"], before["rollup_hash"])

    def test_a_busy_lock_is_waited_for_only_a_bounded_time(self):
        held, release = threading.Event(), threading.Event()

        def holder():
            with store._cursor() as cur:
                store.lock_day(cur, self.sid, DAY)
                held.set()
                release.wait(30)

        t = threading.Thread(target=holder)
        t.start()
        self.assertTrue(held.wait(20))
        try:
            with mock.patch.object(store, "LOCK_WAIT_SECONDS", 1.0):
                t0 = time.monotonic()
                with self.assertRaises(store.DayLockBusy):
                    store.compute_rollup(self.sid, DAY)
                self.assertLess(time.monotonic() - t0, 10)
                lines: list[str] = []
                store.rollup_all(DAY, lines)         # does not raise: the busy site is skipped, visibly
                self.assertTrue(any(ln.startswith(f"rollup: SKIPPED site={self.sid} day={DAY} (day lock busy") for ln in lines))
        finally:
            release.set()
            t.join(20)
        self.assertIsNone(store.get_rollup(self.sid, DAY))
        store.compute_rollup(self.sid, DAY)          # free again
        self.assertIsNotNone(store.get_rollup(self.sid, DAY))

    def hold(self, day=None):
        day = day or DAY
        held, release = threading.Event(), threading.Event()

        def holder():
            with store._cursor() as cur:
                store.lock_day(cur, self.sid, day)
                held.set()
                release.wait(60)

        t = threading.Thread(target=holder)
        t.start()
        self.assertTrue(held.wait(20))
        return t, release

    def test_a_site_that_is_not_listed_is_never_held_up_by_the_day_lock(self):
        """The inert path: with the site not opted in (or nothing configured), another
        session holding the (site, day) lock changes nothing, as on master."""
        self.history(DAY)
        self.crawl(DAY, 60)
        for env in ({"SPORLOS_CRAWLER_ON_SITES": "someone-else"}, {"SPORLOS_CRAWLER_ON_SITES": ""}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env):
                t, release = self.hold()
                try:
                    t0 = time.monotonic()
                    lines: list[str] = []
                    store.compute_rollup(self.sid, DAY)
                    store.rollup_all(DAY, lines)
                    self.assertLess(time.monotonic() - t0, 5)
                    self.assertEqual([ln for ln in lines if str(self.sid) in ln], [])
                finally:
                    release.set()
                    t.join(20)
                self.assertIsNotNone(store.get_rollup(self.sid, DAY))
                with store._cursor() as cur:
                    cur.execute(f"DELETE FROM daily_rollups WHERE site_id = {store.P}", (self.sid,))
        self.assertEqual(self.visitors(DAY, "China"), 60)              # and nothing was moved

    def test_retention_deletes_nothing_while_an_opted_in_day_is_busy(self):
        old = (datetime.now(timezone.utc) - timedelta(days=100)).strftime("%Y-%m-%d")
        self.event(old, "r1", path="/gammel")
        t, release = self.hold(old)
        try:
            with mock.patch.object(store, "LOCK_WAIT_SECONDS", 1.0):
                deleted, _ = store.retention_sweep(90)
            self.assertEqual(deleted, 0)
            self.assertEqual(self.count(), 1)
        finally:
            release.set()
            t.join(20)
        deleted, _ = store.retention_sweep(90)
        self.assertGreaterEqual(deleted, 1)

    def test_a_pass_that_times_out_is_reported_and_the_rollup_still_happens(self):
        self.history(DAY)
        self.crawl(DAY, 60)

        def slow(site_id, first, last, cfg=None, cur=None):
            cur.execute("SELECT pg_sleep(5)")
            return []

        lines: list[str] = []
        with mock.patch.object(crawlers, "PASS_TIMEOUT_MS", 300), mock.patch.object(crawlers, "fetch_cells", slow):
            t0 = time.monotonic()
            store.rollup_all(DAY, lines)
            self.assertLess(time.monotonic() - t0, 4)
        self.assertIn(f"crawlers: SKIPPED site={self.sid} day={DAY} (query timeout; the day is sealed unfiltered)", lines)
        self.assertEqual(store.get_rollup(self.sid, DAY)["visitors"], 60)     # sealed unfiltered

    def test_the_lock_is_per_site_and_day(self):
        with store._cursor() as cur_a:
            store.lock_day(cur_a, self.sid, DAY)
            done = []

            def other():
                store.compute_rollup(self.sid, "2026-12-09")        # another day of the same site
                done.append(1)

            t = threading.Thread(target=other)
            t.start()
            t.join(10)
            self.assertEqual(done, [1])


if __name__ == "__main__":
    unittest.main()
