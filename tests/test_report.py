"""Owner-facing UI for the insight layer: Sammendrag / Hva endret seg? /
goal conversion the dashboard, the printable report page, and the upgraded
weekly summary email.

All data is synthetic. Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m pytest -q tests/test_report.py < /dev/null
"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import main, notify, store  # noqa: E402
from app.auth import hash_password  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

N = [0]


def setUpModule():
    isolate_module(own_db=True)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_db = store._DB_PATH
        self._prev_env = os.environ.get("SPORLOS_DB")
        os.environ["SPORLOS_DB"] = os.path.join(self._tmp.name, "test.db")
        store._DB_PATH = os.environ["SPORLOS_DB"]
        for k, v in list(vars(store).items()):
            if k.startswith("_") and k.endswith("_ready") and isinstance(v, bool):
                setattr(store, k, False)
        if hasattr(store, "_site_cache"):
            store._site_cache.clear()
        store.init_db()
        self.addCleanup(self._tear_down)

    def _tear_down(self):
        store._DB_PATH = self._prev_db
        if self._prev_env is None:
            os.environ.pop("SPORLOS_DB", None)
        else:
            os.environ["SPORLOS_DB"] = self._prev_env
        self._tmp.cleanup()

    def account(self, domain: str | None = None) -> dict:
        N[0] += 1
        email = f"u{N[0]}@example.no"
        tid, uid = store.create_account(f"Firma {N[0]}", email, hash_password("passord-123"))
        store.set_email_verified(uid)
        site = store.create_site(tid, domain or f"rapport{N[0]}.example")
        return {"tid": tid, "uid": uid, "email": email, "site": site}

    def client(self, email: str) -> TestClient:
        c = TestClient(main.app)
        c.post("/login", data={"email": email, "password": "passord-123"})
        return c


def day(ago: int) -> str:
    return (datetime.now(timezone.utc).date() - timedelta(days=ago)).isoformat()


def ev(sid: int, when: str, name: str = "pageview", path: str = "/", vh: str = "v",
       **cols) -> None:
    P = store.P
    keys = ["site_id", "ts", "name", "path", "visitor_hash", *cols]
    vals = [sid, when, name, path, vh, *cols.values()]
    with store._cursor() as cur:
        cur.execute(
            f"INSERT INTO events ({', '.join(keys)}) VALUES ({', '.join([P] * len(keys))})",
            vals,
        )


def seed_traffic(site: dict) -> None:
    sid = site["id"]
    # Current week: google.com visitors landing on /priser; one converts via signup.
    for i in range(4):
        ev(sid, f"{day(1)} 10:0{i}:00", path="/priser", vh=f"g{i}",
           referrer_src="google.com", device="desktop")
    ev(sid, f"{day(1)} 10:10:00", name="signup", path="/priser", vh="g0")
    # Previous week: two visitors.
    for i in range(2):
        ev(sid, f"{day(8)} 10:0{i}:00", path="/", vh=f"p{i}",
           referrer_src="google.com", device="mobil")


class DashboardSectionsTest(Base):
    def test_dashboard_shows_summary_changes_notes_and_conversion(self):
        acct = self.account()
        site = acct["site"]
        seed_traffic(site)
        store.create_goal(site["id"], "Påmelding", "event", "signup")
        store.add_note(site["id"], day(1), "Kampanje i nyhetsbrev")
        c = self.client(acct["email"])
        html = c.get(f"/app?site={site['public_id']}&period=7").text
        self.assertIn("<h3>Sammendrag</h3>", html)
        self.assertIn("Unike besøkende (summert per dag)", html)
        self.assertIn("<h3>Hva endret seg?</h3>", html)
        # New summary card: fact tiles with micro-graphs and structured movers.
        self.assertIn('class="mg"', html)
        self.assertIn('class="mg-strip"', html)
        self.assertIn('class="mg-mv-row"', html)
        self.assertIn("/priser", html)
        self.assertIn("▲ +4", html)
        self.assertIn("Merknader i perioden", html)
        self.assertIn("Merknader på tidslinjen", html)
        self.assertIn("Kampanje i nyhetsbrev", html)
        self.assertIn("Konvertering per kilde", html)
        self.assertIn("Besøkende", html)
        self.assertIn("25,0", html)  # 1 of 4 google visitors completed
        self.assertIn(f'/app/rapport?site={site["public_id"]}&period=7', html)

    def test_conversion_dimension_tabs(self):
        acct = self.account()
        site = acct["site"]
        seed_traffic(site)
        store.create_goal(site["id"], "Påmelding", "event", "signup")
        c = self.client(acct["email"])
        for dim, label in (("device", "enhet"), ("landing", "landingsside")):
            with self.subTest(dim=dim):
                html = c.get(
                    f"/app?site={site['public_id']}&period=7&conv={dim}"
                ).text
                self.assertIn(f"Konvertering per {label}", html)
                self.assertIn(f"conv={dim}\" class=\"on\"", html)
        # Unknown conv value falls back to source without error.
        html = c.get(f"/app?site={site['public_id']}&period=7&conv=???").text
        self.assertIn("Konvertering per kilde", html)
        self.assertEqual(
            c.get(f"/app?site={site['public_id']}&period=7&conv=bogus").status_code, 200
        )

    def test_no_summary_card_without_traffic_but_notes_card_is_there(self):
        acct = self.account()
        c = self.client(acct["email"])
        html = c.get(f"/app?site={acct['site']['public_id']}&period=7").text
        self.assertNotIn("id=sammendrag", html)
        self.assertIn("Merknader på tidslinjen", html)

    def test_long_period_conversion_notes_the_clamp(self):
        acct = self.account()
        site = acct["site"]
        seed_traffic(site)
        store.create_goal(site["id"], "Påmelding", "event", "signup")
        c = self.client(acct["email"])
        html = c.get(f"/app?site={site['public_id']}&period=180").text
        self.assertIn(f"dekker siste {store.RAW_DAYS} dager", html)


class ReportPageTest(Base):
    def _report_site(self):
        acct = self.account("kunde.example")
        site = acct["site"]
        seed_traffic(site)
        store.create_goal(site["id"], "Påmelding", "event", "signup")
        # A purchase so the E-handel section exists in the report.
        ev(site["id"], f"{day(1)} 10:30:00", name="purchase", path="/takk", vh="g1",
           revenue_cents=25000, currency="NOK", payment_method="vipps")
        # A last-night rollup so the verifiable-numbers table appears.
        store.compute_rollup(site["id"], day(1))
        return acct

    def test_report_renders_the_full_document(self):
        acct = self._report_site()
        c = self.client(acct["email"])
        r = c.get(f"/app/rapport?site={acct['site']['public_id']}&period=30")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("kunde.example", html)
        self.assertIn("Rapport · 30 dager", html)
        self.assertIn("Skriv ut / lagre som PDF", html)
        self.assertIn("<h3>Sammendrag</h3>", html)
        self.assertIn("<h3>Hva endret seg?</h3>", html)
        self.assertIn("Verifiserbare tall", html)
        self.assertIn("Topp sider", html)
        self.assertIn("<h3>Mål</h3>", html)
        self.assertIn("Konvertering per kilde", html)
        self.assertIn("<h3>E-handel</h3>", html)
        self.assertIn("250", html)  # 250 kr order
        self.assertIn("@media print", html)

    def test_report_period_falls_back_to_30_for_bad_values(self):
        acct = self._report_site()
        c = self.client(acct["email"])
        for bad in ("1", "999", "abc"):
            with self.subTest(period=bad):
                html = c.get(
                    f"/app/rapport?site={acct['site']['public_id']}&period={bad}"
                ).text
                self.assertIn("Rapport · 30 dager", html)

    def test_report_is_tenant_isolated_and_requires_login(self):
        acct = self._report_site()
        other = self.account()
        pid = acct["site"]["public_id"]
        # Not logged in → login.
        r = TestClient(main.app).get(f"/app/rapport?site={pid}", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["location"], "/login")
        # Another tenant cannot see the report.
        c = self.client(other["email"])
        for params in ({"site": pid}, {"site": "finnes-ikke"}, {}):
            with self.subTest(params=params):
                r = c.get("/app/rapport", params=params, follow_redirects=False)
                self.assertEqual(r.status_code, 302)
                self.assertEqual(r.headers["location"], "/app")
        self.assertNotIn("kunde.example", c.get("/app/rapport", params={"site": pid}).text)

    def test_report_searches_and_escapes_user_content(self):
        acct = self._report_site()
        store.add_note(acct["site"]["id"], day(1), '<script>alert("x")</script>')
        c = self.client(acct["email"])
        html = c.get(f"/app/rapport?site={acct['site']['public_id']}&period=30").text
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;alert", html)


class WeeklyEmailTest(Base):
    def _acct_with_traffic(self, domain: str) -> dict:
        acct = self.account(domain)
        seed_traffic(acct["site"])
        return acct

    def test_weekly_email_uses_the_summary_and_links_to_the_site(self):
        acct = self._acct_with_traffic("uke.example")
        sent = []
        with mock.patch.object(notify.mailer, "send",
                               side_effect=lambda to, subj, body: sent.append((to, subj, body)) or True):
            n = notify.send_weekly_reports(7)
        self.assertEqual(n, 1)
        self.assertEqual(len(sent), 1)
        to, subject, body = sent[0]
        self.assertEqual(to, acct["email"])
        self.assertEqual(subject, "Din uke på Sporløs")
        self.assertIn("Sporløs-sammendrag for uke.example (siste 7 dager):", body)
        self.assertIn("• Unike besøkende (summert per dag): 4", body)
        self.assertIn("Hva endret seg?", body)
        self.assertIn("/priser +4", body)
        self.assertIn(f"Se tallene: https://sporlos.no/app?site={acct['site']['public_id']}", body)
        self.assertIn("Meld av her", body)
        self.assertIn("/unsubscribe?tid=", body)

    def test_optout_tenants_get_nothing(self):
        acct = self._acct_with_traffic("avmeld.example")
        store.set_email_optout(acct["tid"], True)
        sent = []
        with mock.patch.object(notify.mailer, "send",
                               side_effect=lambda *a: sent.append(a) or True):
            n = notify.send_weekly_reports(7)
        self.assertEqual(n, 0)
        self.assertEqual(sent, [])

    def test_zero_traffic_tenant_gets_nothing(self):
        acct = self.account("stille.example")
        sent = []
        with mock.patch.object(notify.mailer, "send",
                               side_effect=lambda *a: sent.append(a) or True):
            n = notify.send_weekly_reports(7)
        self.assertEqual(n, 0)
        self.assertEqual(sent, [])
        self.assertEqual(store.weekly_report_data(7), [])  # no traffic anywhere

    def test_multiple_sites_get_one_section_each(self):
        acct = self._acct_with_traffic("en.example")
        site2 = store.create_site(acct["tid"], "to.example")
        ev(site2["id"], f"{day(1)} 10:00:00", path="/", vh="x1", referrer_src="google.com")
        sent = []
        with mock.patch.object(notify.mailer, "send",
                               side_effect=lambda to, subj, body: sent.append(body) or True):
            n = notify.send_weekly_reports(7)
        self.assertEqual(n, 1)
        body = sent[0]
        self.assertIn("Sporløs-sammendrag for en.example", body)
        self.assertIn("Sporløs-sammendrag for to.example", body)
        self.assertEqual(body.count("Sporløs-sammendrag for"), 2)


if __name__ == "__main__":
    unittest.main()
