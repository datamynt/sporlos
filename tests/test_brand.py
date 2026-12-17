"""One engine, two fronts: the Host header picks brand and language.

trackless.digital serves the English Trackless front; sporlos.no (and any
unknown host: localhost, testserver, a self-hoster's own domain) serves the
Norwegian Sporløs front exactly as before.

Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m pytest -q tests/test_brand.py < /dev/null
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from unittest import mock

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_brandtest_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import brand, i18n, main, store  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()


def tearDownModule():
    os.unlink(_TMP_DB.name)


class HostBrandTest(unittest.TestCase):
    def test_host_selects_brand(self):
        self.assertIs(brand.host_brand("trackless.digital"), brand.TRACKLESS)
        self.assertIs(brand.host_brand("WWW.Trackless.Digital:8443"), brand.TRACKLESS)
        self.assertIs(brand.host_brand("sporlos.no"), brand.SPORLOS)
        self.assertIs(brand.host_brand("www.sporlos.no"), brand.SPORLOS)

    def test_unknown_hosts_fall_back_to_norwegian(self):
        for h in ("localhost:8000", "testserver", "", None, "analytics.example.no"):
            with self.subTest(host=h):
                self.assertIs(brand.host_brand(h), brand.SPORLOS)

    def test_catalogs_have_the_same_keys(self):
        self.assertEqual(set(i18n.NO), set(i18n.EN))
        for k, v in i18n.EN.items():
            self.assertTrue(v.strip(), k)

    def test_unknown_language_falls_back_to_norwegian(self):
        self.assertEqual(i18n.t("de", "nav.login"), i18n.NO["nav.login"])
        self.assertEqual(i18n.t("en", "no.such.key"), "no.such.key")


class LandingBrandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        cls.no = cls.client.get("/", headers={"Host": "sporlos.no"})
        cls.en = cls.client.get("/", headers={"Host": "trackless.digital"})

    def test_both_fronts_render(self):
        self.assertEqual(self.no.status_code, 200)
        self.assertEqual(self.en.status_code, 200)

    def test_english_front(self):
        h = self.en.text
        self.assertIn('<html lang="en">', h)
        self.assertIn("<title>Trackless — web analytics without a cookie banner</title>", h)
        self.assertIn('<link rel="canonical" href="https://trackless.digital/">', h)
        self.assertIn('<meta property="og:url" content="https://trackless.digital/">', h)
        self.assertIn('content="en_US"', h)
        self.assertIn('data-api="https://trackless.digital/api/event"', h)
        self.assertIn(">trackless</a>", h)
        self.assertIn("Try free for 30 days", h)
        self.assertIn("Predictable pricing", h)
        self.assertIn(">Choose Growth</a>", h)
        self.assertIn("NOK incl. VAT", h)
        self.assertIn("aria-label=Main menu", h)
        # No Norwegian copy leaks into the English front (CSS/JS comments are not copy).
        visible = re.sub(r"<(style|script)\b.*?</\1>", "", h, flags=re.S)
        for leaked in ("Prøv gratis", "Priser", "Sporløs", "Velg ", "fluktfrekvens"):
            self.assertNotIn(leaked, visible)

    def test_english_front_does_not_overclaim_consent(self):
        # "no consent needed" is unsettled outside Norway; the law card says rules differ by country.
        h = self.en.text
        self.assertIn("Consent rules differ by country", h)
        self.assertNotIn("no consent", h.lower())
        self.assertNotIn("consent-free", h.lower())

    def test_norwegian_front_unchanged(self):
        h = self.no.text
        self.assertIn('<html lang="no">', h)
        self.assertIn("<title>Sporløs — webanalyse uten cookie-banner</title>", h)
        self.assertIn('<link rel="canonical" href="https://sporlos.no/">', h)
        self.assertIn("Prøv gratis i 30 dager", h)
        self.assertIn(">Velg Vekst</a>", h)
        self.assertNotIn("Trackless", h)

    def test_unknown_host_gets_norwegian(self):
        h = self.client.get("/", headers={"Host": "localhost:8000"}).text
        self.assertIn('<html lang="no">', h)
        self.assertIn("Sporløs", h)

    def test_other_norwegian_pages_stay_norwegian(self):
        for path in ("/personvern", "/vilkar", "/login"):
            with self.subTest(path=path):
                h = self.client.get(path, headers={"Host": "sporlos.no"}).text
                self.assertNotIn("Trackless", h)


class HeroMonthTest(unittest.TestCase):
    def test_month_name_follows_brand(self):
        tid = store.create_tenant("Demo AS")
        site = store.create_site(tid, "demo.example")
        store.insert_event(site["id"], {"name": "pageview", "path": "/", "visitor_hash": "v1"})
        with mock.patch.dict(os.environ, {"SPORLOS_DEMO_SITE": site["public_id"]}):
            c = TestClient(main.app)
            no = c.get("/api/hero", headers={"Host": "sporlos.no"}).json()
            en = c.get("/api/hero", headers={"Host": "trackless.digital"}).json()
        self.assertTrue(no["from"])
        self.assertRegex(no["from"], r"^\d+\. (januar|februar|mars|april|mai|juni|juli|august|september|"
                                   r"oktober|november|desember)$")
        self.assertRegex(en["from"], r"^\d+ (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)$")
