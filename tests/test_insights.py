"""Deterministic summary facts (app/insights.py) and their Norwegian rendering
(app/summary.py).

Covers: KPI math and previous-period comparison; honest daily-unique semantics;
best day without counting custom events as pageviews; top page/source shares;
"hva endret seg" movers + thresholds (pages, sources, campaigns, devices, queries);
goals, e-commerce and search facts; goal conversion per first-touch dimension
(source / device / landing) including unattributed completions; notes in the window;
HTML escaping; long-window summaries reading stored daily breakdowns.

All data is synthetic. Run ONE FILE PER PROCESS (the backend is chosen at import).
SQLite by default; against a throwaway Postgres with SPORLOS_TEST_PG (see
tests/test_pg_pool.py):
    .venv/bin/python3 -m pytest -q tests/test_insights.py < /dev/null
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

_PG = os.environ.get("SPORLOS_TEST_PG")
_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
if _PG:
    os.environ["DATABASE_URL"] = _PG
else:
    os.environ.pop("DATABASE_URL", None)
    os.environ["SPORLOS_DB"] = _TMP_DB.name

from app import history, insights, store, summary  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

P = store.P
COUNT = [0]


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()


def tearDownModule():
    os.unlink(_TMP_DB.name)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def day(ago: int) -> str:
    return (_today() - timedelta(days=ago)).isoformat()


def ts(ago: int, hour: int = 10, minute: int = 0) -> str:
    return f"{day(ago)} {hour:02d}:{minute:02d}:00"


def make_site(domain: str | None = None) -> dict:
    COUNT[0] += 1
    tid = store.create_tenant(f"T {COUNT[0]}")
    site = store.create_site(tid, domain or f"site{COUNT[0]}.example")
    return {**site, "tid": tid}


def ev(site_id: int, when: str, name: str = "pageview", path: str = "/", vh: str = "v",
       **cols) -> None:
    keys = ["site_id", "ts", "name", "path", "visitor_hash", *cols]
    vals = [site_id, when, name, path, vh, *cols.values()]
    with store._cursor() as cur:
        cur.execute(
            f"INSERT INTO events ({', '.join(keys)}) VALUES ({', '.join([P] * len(keys))})",
            vals,
        )


def purchase(site_id: int, when: str, vh: str, cents: int, currency: str = "NOK",
             payment: str | None = None, items: list[tuple] | None = None) -> None:
    ev(site_id, when, "purchase", "/takk", vh, revenue_cents=cents, currency=currency,
       payment_method=payment)
    if items:
        with store._cursor() as cur:
            cur.execute(
                f"SELECT id FROM events WHERE site_id = {P} AND visitor_hash = {P} "
                f"AND name = 'purchase' ORDER BY id DESC LIMIT 1", (site_id, vh))
            eid = cur.fetchone()["id"]
            for name, qty, unit in items:
                cur.execute(
                    f"INSERT INTO event_items (site_id, event_id, ts, name, qty, "
                    f"unit_price_cents, currency) VALUES ({P}, {P}, {P}, {P}, {P}, {P}, {P})",
                    (site_id, eid, when, name, qty, unit, currency),
                )


class Base(unittest.TestCase):
    def setUp(self):
        self.site = make_site()
        self.sid = self.site["id"]


class SummaryTest(Base):
    def test_kpis_deltas_and_top_lists(self):
        # Current window (days ago 1 and 2): 3 visitors on day 1, 2 on day 2.
        ev(self.sid, ts(1, 10), path="/nyheter", vh="a1", referrer_src="google.com")
        ev(self.sid, ts(1, 10, 1), path="/priser", vh="a1", referrer_src="google.com")
        ev(self.sid, ts(1, 11), path="/", vh="a2", referrer_src="direkte.no")
        ev(self.sid, ts(1, 12), path="/", vh="a3")
        ev(self.sid, ts(2, 9), path="/nyheter", vh="b1", referrer_src="google.com")
        ev(self.sid, ts(2, 9, 1), path="/nyheter", vh="b2", referrer_src="google.com")
        # Previous window (day ago 8): 2 visitors, 2 pageviews.
        ev(self.sid, ts(8, 10), path="/", vh="p1", referrer_src="google.com")
        ev(self.sid, ts(8, 10, 1), path="/", vh="p2", referrer_src="duckduckgo.com")

        facts = insights.summary(self.sid, 7)
        k = facts["kpis"]
        self.assertEqual(k["visitors"]["now"], 5)
        self.assertEqual(k["visitors"]["prev"], 2)
        self.assertEqual(k["visitors"]["diff"], 3)
        self.assertEqual(k["visitors"]["pct"], 150.0)
        self.assertEqual(k["pageviews"]["now"], 6)
        self.assertEqual(k["pageviews"]["prev"], 2)
        self.assertEqual(k["sessions"]["now"], 5)
        self.assertEqual(k["bounce_rate"]["now"], 80)  # only a1 viewed two pages
        self.assertEqual(facts["best_day"], {
            "day": day(1), "visitors": 3, "pageviews": 4,
        })
        self.assertEqual(facts["top_page"], {
            "path": "/nyheter", "pageviews": 3, "share": 50.0,
        })
        # google.com has 4 pageviews of 6; self-referrals are not a source.
        self.assertEqual(facts["top_source"], {
            "src": "google.com", "pageviews": 4, "share": round(4 / 6 * 100, 1),
        })
        self.assertEqual(facts["health"]["has_data"], True)
        self.assertFalse(facts["health"]["has_goals"])

    def test_custom_events_are_not_counted_as_pageviews(self):
        """Regression: _raw_series (and therefore the chart / best day) counts
        pageviews only, like every other traffic number."""
        ev(self.sid, ts(1, 10), path="/", vh="a1")
        ev(self.sid, ts(1, 10, 1), path="/takk", vh="a1")
        ev(self.sid, ts(1, 10, 2), name="signup", path="/takk", vh="a1")
        ev(self.sid, ts(1, 11), name="purchase", path="/takk", vh="a2", revenue_cents=1000,
           currency="NOK")
        facts = insights.summary(self.sid, 7)
        self.assertEqual(facts["kpis"]["pageviews"]["now"], 2)
        self.assertEqual(facts["best_day"]["pageviews"], 2)
        series = store.timeseries(self.sid, 7, unit="day")
        self.assertEqual(sum(b["pageviews"] for b in series), 2)

    def test_single_day_uses_day_wording(self):
        ev(self.sid, ts(0, 0, 5), path="/", vh="t1")
        facts = insights.summary(self.sid, 1)
        text = "\n".join(summary.bullets(facts))
        self.assertIn("Unike besøkende: 1", text)
        self.assertNotIn("summert per dag", text)
        self.assertNotIn("Travleste dag", text)

    def test_multiday_summary_says_summed_per_day(self):
        ev(self.sid, ts(1), path="/", vh="a")
        facts = insights.summary(self.sid, 7)
        text = "\n".join(summary.bullets(facts))
        self.assertIn("Unike besøkende (summert per dag)", text)
        self.assertIn("vi følger ingen på tvers av dager", summary.render_text("x.no", facts))

    def test_empty_site_summary(self):
        facts = insights.summary(self.sid, 7)
        self.assertEqual(facts["kpis"]["pageviews"]["now"], 0)
        self.assertIsNone(facts["best_day"])
        self.assertIsNone(facts["top_page"])
        self.assertFalse(facts["health"]["has_data"])
        self.assertIn("Ingen besøk målt i siste 7 dager.", summary.bullets(facts)[0])


class ChangesTest(Base):
    def test_movers_by_page_source_campaign_device(self):
        # Previous week: /priser 2 visitors, /gammel 5 visitors, google 3, direkte 4.
        for i in range(2):
            ev(self.sid, ts(8), path="/priser", vh=f"p{i}", referrer_src="google.com",
               device="desktop")  # noqa: E501
        for i in range(5):
            ev(self.sid, ts(8, 11), path="/gammel", vh=f"g{i}", referrer_src="nyhetsbrev.no",
               utm_source="nyhetsbrev", utm_medium="epost", utm_campaign="desember",
               device="mobil")
        # Current week: /priser 12 visitors (2 -> 12 = +10), /nyhet 6 new,
        # /gammel 0 (-5), /uendret 1 -> 1 (noise, below threshold), /liten 2 -> 3 (below %).
        for i in range(12):
            ev(self.sid, ts(1), path="/priser", vh=f"c{i}", referrer_src="google.com",
               device="desktop")
        for i in range(6):
            ev(self.sid, ts(2), path="/nyhet", vh=f"n{i}", referrer_src="direkte.no",
               device="mobil")
        ev(self.sid, ts(1), path="/uendret", vh="u1")
        ev(self.sid, ts(8), path="/uendret", vh="u0")
        for i in range(3):
            ev(self.sid, ts(1, 12), path="/liten", vh=f"l{i}")
        for i in range(2):
            ev(self.sid, ts(8, 12), path="/liten", vh=f"lp{i}")
        # A campaign in the current week that was not there before.
        for i in range(4):
            ev(self.sid, ts(1, 13), path="/kampanje", vh=f"k{i}", utm_source="meta",
               utm_medium="cpc", utm_campaign="vinter", device="mobil")

        ch = insights.changes(self.sid, 7)
        pages = {r["key"]: r for r in ch["page"]}
        self.assertEqual(pages["/priser"]["now"], 12)
        self.assertEqual(pages["/priser"]["prev"], 2)
        self.assertEqual(pages["/priser"]["diff"], 10)
        self.assertEqual(pages["/nyhet"]["prev"], 0)
        self.assertEqual(pages["/nyhet"]["diff"], 6)
        self.assertEqual(pages["/gammel"]["now"], 0)
        self.assertEqual(pages["/gammel"]["diff"], -5)
        self.assertNotIn("/uendret", pages)
        self.assertNotIn("/liten", pages)  # +1 is below MOVER_MIN_ABS
        # Sorted by absolute change.
        self.assertEqual([r["key"] for r in ch["page"][:2]], ["/priser", "/nyhet"])
        # Sources: google +10, nyhetsbrev.no -5, direkte.no +6.
        src = {r["key"]: r for r in ch["source"]}
        self.assertEqual(src["google.com"]["diff"], 10)
        self.assertEqual(src["nyhetsbrev.no"]["diff"], -5)
        self.assertEqual(src["direkte.no"]["diff"], 6)
        # Campaign key is the canonical JSON triple; device is canonical English value.
        camps = {json.loads(r["key"])[0]: r for r in ch["campaign"]}
        self.assertEqual(camps["meta"]["diff"], 4)
        self.assertEqual(camps["nyhetsbrev"]["diff"], -5)
        dev = {r["key"]: r for r in ch["device"]}
        self.assertEqual(dev["desktop"]["now"], 12)
        self.assertEqual(dev["desktop"]["prev"], 2)
        self.assertEqual(dev["desktop"]["diff"], 10)
        self.assertEqual(dev["mobil"]["now"], 10)
        self.assertEqual(dev["mobil"]["prev"], 5)
        self.assertEqual(dev["mobil"]["diff"], 5)

    def test_change_threshold_requires_percentage_when_previous_is_nonzero(self):
        # 10 -> 14 is +4 (>= 3) but only +40 % -> shown; 100 -> 104 is +4 but 4 % -> hidden.
        for i in range(10):
            ev(self.sid, ts(8), path="/a", vh=f"a{i}")
        for i in range(14):
            ev(self.sid, ts(1), path="/a", vh=f"an{i}")
        for i in range(100):
            ev(self.sid, ts(8, 11), path="/b", vh=f"b{i}")
        for i in range(104):
            ev(self.sid, ts(1, 11), path="/b", vh=f"bn{i}")
        pages = {r["key"]: r for r in insights.changes(self.sid, 7)["page"]}
        self.assertIn("/a", pages)
        self.assertNotIn("/b", pages)

    def test_search_query_movers(self):
        store.ensure_search_schema()
        cur_start, cur_end = store._search_days(7)
        prev_start, prev_end = store._search_days(7, 1)
        rows = [
            # (site_id, day, source, dim, key, clicks, impressions, position)
            (self.sid, cur_end, "google", "total", "", 15, 500, 8.0),
            (self.sid, cur_end, "google", "query", "turkort", 12, 200, 5.0),
            (self.sid, cur_end, "google", "query", "gammel sak", 2, 100, 12.0),
            (self.sid, cur_end, "google", "query", "stabil", 10, 100, 4.0),
            (self.sid, prev_end, "google", "total", "", 10, 400, 9.0),
            (self.sid, prev_end, "google", "query", "turkort", 3, 90, 11.0),
            (self.sid, prev_end, "google", "query", "gammel sak", 9, 150, 6.0),
            (self.sid, prev_end, "google", "query", "stabil", 10, 100, 4.0),
        ]
        store.upsert_search_rows(rows)
        ch = insights.changes(self.sid, 7)
        q = {r["k"]: r for r in ch["queries"]}
        self.assertEqual(q["turkort"]["diff"], 9)
        self.assertEqual(q["gammel sak"]["diff"], -7)
        self.assertNotIn("stabil", q)  # zero change
        facts = insights.summary(self.sid, 7)
        se = facts["search"]
        self.assertTrue(se["has_search"])
        self.assertEqual(se["google"]["clicks"]["now"], 15)
        self.assertEqual(se["google"]["clicks"]["prev"], 10)
        self.assertEqual(se["google"]["position"]["now"], 8.0)
        self.assertEqual(se["google"]["position"]["prev"], 9.0)
        self.assertEqual(se["top_queries"][0]["k"], "turkort")


class GoalsAndEcomTest(Base):
    def test_goal_facts_include_previous_period(self):
        store.create_goal(self.sid, "Påmelding", "event", "signup")
        store.create_goal(self.sid, "Takk", "path", "/takk")
        for i in range(3):
            ev(self.sid, ts(1), name="signup", path="/", vh=f"a{i}")
            ev(self.sid, ts(1), path="/takk", vh=f"a{i}")
            ev(self.sid, ts(1), path="/", vh=f"a{i}",)
        ev(self.sid, ts(8), name="signup", path="/", vh="p0")
        ev(self.sid, ts(8), path="/", vh="p0")
        facts = insights.summary(self.sid, 7)
        goals = {g["name"]: g for g in facts["goals"]}
        self.assertEqual(goals["Påmelding"]["completions"], 3)
        self.assertEqual(goals["Påmelding"]["prev"], 1)
        self.assertEqual(goals["Påmelding"]["diff"], 2)
        self.assertEqual(goals["Takk"]["completions"], 3)
        self.assertEqual(goals["Takk"]["prev"], 0)
        self.assertEqual(goals["Påmelding"]["rate"], store.goal_stats(self.sid, 7)[0]["rate"])
        self.assertTrue(facts["health"]["has_goals"])

    def test_ecommerce_facts(self):
        purchase(self.sid, ts(1), "a1", 12500, items=[("Produkt A", 2, 6250)])
        purchase(self.sid, ts(1, 11), "a2", 5000, items=[("Produkt B", 1, 5000)])
        purchase(self.sid, ts(8), "p1", 9900, items=[("Produkt A", 1, 9900)])
        self.assertTrue(store.has_ecommerce(self.sid))
        facts = insights.summary(self.sid, 7)
        ec = facts["ecommerce"]
        self.assertIsNotNone(ec)
        self.assertEqual(ec["currency"], "NOK")
        self.assertEqual(ec["orders"]["now"], 2)
        self.assertEqual(ec["orders"]["prev"], 1)
        self.assertEqual(ec["revenue_cents"]["now"], 17500)
        self.assertEqual(ec["revenue_cents"]["prev"], 9900)
        self.assertEqual(ec["aov_cents"]["now"], 8750)
        self.assertEqual(ec["top_product"]["name"], "Produkt A")
        text = "\n".join(summary.bullets(facts))
        self.assertIn("E-handel: 2 ordrer", text)
        self.assertIn("175", text)  # 175,00 kr -> 175 kr (display rounds to kroner)

    def test_ai_referrals_and_search_facts(self):
        ev(self.sid, ts(1), path="/", vh="ai1", referrer_src="chatgpt.com")
        ev(self.sid, ts(1, 11), path="/", vh="ai2", referrer_src="claude.ai")
        ev(self.sid, ts(8), path="/", vh="old", referrer_src="chatgpt.com")
        facts = insights.summary(self.sid, 7)
        se = facts["search"]
        self.assertIsNotNone(se)
        self.assertFalse(se["has_search"])
        self.assertEqual(se["ai"]["now"], 2)
        self.assertEqual(se["ai"]["prev"], 1)
        self.assertEqual(se["ai"]["diff"], 1)
        self.assertIn("KI-assistenter: 2 (+100", "\n".join(summary.bullets(facts)))


class GoalConversionTest(Base):
    def _seed(self):
        # google.com: desktop visitors landing on / (2 complete signup, 1 does not)
        for i in range(3):
            ev(self.sid, ts(1, 10, i), path="/", vh=f"g{i}", referrer_src="google.com",
               device="desktop")
            ev(self.sid, ts(1, 10, i), path="/priser", vh=f"g{i}", referrer_src="google.com",
               device="desktop")
        for i in range(2):
            ev(self.sid, ts(1, 11, i), name="signup", path="/priser", vh=f"g{i}")
        # direkte: mobil visitors landing on /priser (1 completes signup)
        for i in range(2):
            ev(self.sid, ts(1, 12, i), path="/priser", vh=f"d{i}", device="mobil")
        ev(self.sid, ts(1, 12, 5), name="signup", path="/priser", vh="d0")
        # A signup event with no pageview at all → unattributed, never an invented source.
        ev(self.sid, ts(1, 13), name="signup", path="/priser", vh="ghost")
        store.create_goal(self.sid, "Påmelding", "event", "signup")
        store.create_goal(self.sid, "Takk", "path", "/takk")

    def test_source_breakdown(self):
        self._seed()
        conv = store.goal_conversion(self.sid, 7, "source")
        g = next(x for x in conv if x["name"] == "Påmelding")
        rows = {r["k"]: r for r in g["rows"]}
        self.assertEqual(g["total"], 4)  # 2 google + 1 direkte + 1 ghost
        self.assertEqual(g["unattributed"], 1)
        self.assertEqual(rows["google.com"]["visitors"], 3)
        self.assertEqual(rows["google.com"]["completions"], 2)
        self.assertEqual(rows["google.com"]["rate"], 66.7)
        self.assertEqual(rows["direkte"]["visitors"], 2)
        self.assertEqual(rows["direkte"]["completions"], 1)
        self.assertEqual(rows["direkte"]["rate"], 50.0)
        self.assertNotIn("ghost", rows)
        self.assertEqual(sum(r["completions"] for r in g["rows"]), 3)
        # Totals match goal_stats for the same window.
        gs = next(x for x in store.goal_stats(self.sid, 7) if x["name"] == "Påmelding")
        self.assertEqual(g["total"], gs["completions"])

    def test_device_and_landing_breakdown(self):
        self._seed()
        dev = next(x for x in store.goal_conversion(self.sid, 7, "device")
                   if x["name"] == "Påmelding")
        d = {r["k"]: r for r in dev["rows"]}
        self.assertEqual(d["desktop"]["visitors"], 3)
        self.assertEqual(d["desktop"]["completions"], 2)
        self.assertEqual(d["mobil"]["visitors"], 2)
        self.assertEqual(d["mobil"]["completions"], 1)

        land = next(x for x in store.goal_conversion(self.sid, 7, "landing")
                    if x["name"] == "Påmelding")
        l = {r["k"]: r for r in land["rows"]}
        self.assertEqual(l["/"]["visitors"], 3)
        self.assertEqual(l["/"]["completions"], 2)
        self.assertEqual(l["/priser"]["visitors"], 2)
        self.assertEqual(l["/priser"]["completions"], 1)

    def test_rejects_unknown_dimension(self):
        with self.assertRaises(ValueError):
            store.goal_conversion(self.sid, 7, "nope")

    def test_second_goal_with_zero_completions_appears(self):
        self._seed()
        conv = store.goal_conversion(self.sid, 7, "source")
        takk = next(x for x in conv if x["name"] == "Takk")
        self.assertEqual(takk["total"], 0)
        self.assertTrue(takk["rows"])  # visitors are still shown as the denominator


class NotesFactsTest(Base):
    def test_notes_in_window_and_best_day_note(self):
        ev(self.sid, ts(1), path="/", vh="a")
        store.add_note(self.sid, day(1), "Nyhetsbrev sendt")
        store.add_note(self.sid, day(30), "Utenfor vinduet")
        facts = insights.summary(self.sid, 7)
        self.assertEqual([n["text"] for n in facts["notes"]], ["Nyhetsbrev sendt"])
        text = "\n".join(summary.bullets(facts))
        self.assertIn(f"Travleste dag:", text)
        self.assertIn("Merknad samme dag: «Nyhetsbrev sendt»", text)
        self.assertIn("Merknader i perioden:", text)

    def test_notes_html_escapes(self):
        html = summary.notes_html([
            {"day": day(1), "text": '<img src=x onerror="alert(1)">'}
        ])
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)


class LongWindowTest(Base):
    def test_summary_reads_old_days_from_stored_breakdowns(self):
        """A 180-day window reaches before the raw-data horizon; the old day still
        contributes from daily_breakdowns, and changes() handles both windows."""
        old = day(100)
        ev(self.sid, f"{old} 10:00:00", path="/gammel", vh="o1", referrer_src="google.com")
        ev(self.sid, f"{old} 10:00:01", path="/gammel", vh="o2", referrer_src="google.com")
        with store._cursor() as cur:
            history.write_day(cur, self.sid, old)
        ev(self.sid, ts(1), path="/ny", vh="n1")
        facts = insights.summary(self.sid, 180)
        self.assertEqual(facts["kpis"]["pageviews"]["now"], 3)
        self.assertEqual(facts["kpis"]["visitors"]["now"], 3)
        # changes() must not choke on the stored half of either window.
        self.assertIn("page", facts["changes"])
        self.assertIsInstance(facts["changes"]["page"], list)


class WordingTest(Base):
    def test_render_inner_escapes_paths(self):
        ev(self.sid, ts(1), path="/<script>alert(1)</script>", vh="x")
        facts = insights.summary(self.sid, 7)
        html = summary.render_inner(facts)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_threshold_note_matches_constants(self):
        facts = insights.summary(self.sid, 7)
        html = summary.render_inner(facts)
        self.assertIn(f"minst {insights.MOVER_MIN_ABS} besøkende", html)
        self.assertIn("vi følger ingen på tvers av dager", html)

    def test_render_inner_shows_micrographs_and_notes(self):
        for i in range(4):
            ev(self.sid, ts(1), path="/ny", vh=f"n{i}", referrer_src="google.com", device="mobil")
        ev(self.sid, ts(1, 11), name="signup", path="/takk", vh="n0")
        purchase(self.sid, ts(1, 12), "n1", 25000, items=[("Vinterpakke", 1, 25000)])
        ev(self.sid, ts(8), path="/", vh="o1", referrer_src="google.com")
        store.create_goal(self.sid, "Påmelding", "event", "signup")
        store.add_note(self.sid, day(1), "Nyhetsbrev sendt")
        facts = insights.summary(self.sid, 7)
        html = summary.render_inner(facts)
        for cls in (
            'class="mg"', 'class="mg-tile mg-span2"', 'class="mg-strip"',
            'class="mg-b peak"', 'class="mg-nd"', 'class="mg-track"',
            'class="mg-goal"', 'class="mg-facts"', 'class="mg-mv-row"', 'class="mg-movers"',
        ):
            self.assertIn(cls, html)
        self.assertIn("Travleste dag", html)
        self.assertIn("Mest besøkte side", html)
        self.assertIn("Største kilde", html)
        self.assertIn("<div class=\"mg-k\">Mål</div>", html)
        self.assertIn("E-handel", html)
        self.assertIn("Merknader i perioden", html)
        self.assertIn("Merknad samme dag: «Nyhetsbrev sendt»", html)
        self.assertIn("Hver søyle = én dag · prikk = merknad", html)
        self.assertIn("Vinterpakke", html)
        self.assertIn("▲ +", html)  # arrow and sign, never colour alone
        self.assertIn("minst 3 besøkende", html)
        self.assertIn("vi følger ingen på tvers av dager", html)
        self.assertIn("siste 7 dager · mot forrige periode", html)

    def test_render_inner_empty_changes_line(self):
        # 2 visitors now vs 1 previous: below the 3-visitor mover threshold.
        ev(self.sid, ts(1), path="/", vh="a")
        ev(self.sid, ts(1, 11), path="/", vh="b")
        ev(self.sid, ts(8), path="/", vh="c")
        html = summary.render_inner(insights.summary(self.sid, 7))
        self.assertNotIn('class="mg-mv-row"', html)
        self.assertIn("Ingen sider, kilder, kampanjer eller enheter endret seg over terskelen", html)
        self.assertIn("minst 3 besøkende", html)

    def test_render_inner_escapes_note_goal_and_path(self):
        ev(self.sid, ts(1), path="/<script>x</script>", vh="a")
        store.create_goal(self.sid, "<img src=x onerror=1>", "event", "signup")
        store.add_note(self.sid, day(1), "<b>x</b>")
        html = summary.render_inner(insights.summary(self.sid, 7))
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img src=x onerror=1&gt;", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)

    def test_render_inner_single_day_has_no_best_day_tile(self):
        ev(self.sid, ts(0, 5), path="/", vh="a")
        html = summary.render_inner(insights.summary(self.sid, 1))
        self.assertNotIn("Travleste dag", html)
        self.assertNotIn('class="mg-strip"', html)
        self.assertIn("Mest besøkte side", html)
        self.assertIn("i dag · mot forrige periode", html)

    def test_render_inner_empty_site_keeps_text_summary(self):
        html = summary.render_inner(insights.summary(self.sid, 7))
        self.assertIn("Ingen besøk målt i siste 7 dager.", html)
        self.assertNotIn("mg-grid", html)
        self.assertIn("minst 3 besøkende", html)

    def test_email_text_contains_summary_and_changes(self):
        for i in range(8):
            ev(self.sid, ts(1), path="/ny", vh=f"n{i}")
        for i in range(2):
            ev(self.sid, ts(8), path="/gammel", vh=f"o{i}")
        facts = insights.summary(self.sid, 7)
        text = summary.render_text("test.no", facts)
        self.assertTrue(text.startswith("Sporløs-sammendrag for test.no (siste 7 dager):"))
        self.assertIn("• Unike besøkende (summert per dag): 8", text)
        self.assertIn("Hva endret seg?", text)
        self.assertIn("/ny +8", text)
        self.assertIn("Sider:", text)
        self.assertNotIn("Summert per dag", text)


if __name__ == "__main__":
    unittest.main()
