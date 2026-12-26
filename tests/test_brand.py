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

from app import brand, i18n, landing, main, pricing, store  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()


def tearDownModule():
    os.unlink(_TMP_DB.name)


class SearchFilesTest(unittest.TestCase):
    """robots.txt, sitemap.xml and llms.txt describe the front they are served on."""

    def get(self, host, path):
        r = TestClient(main.app, base_url=f"https://{host}").get(path)
        self.assertEqual(r.status_code, 200, f"{host}{path}")
        return r.text

    def test_trackless_names_only_its_own_english_pages(self):
        self.assertIn("Sitemap: https://trackless.digital/sitemap.xml", self.get("trackless.digital", "/robots.txt"))
        for path in ("/robots.txt", "/sitemap.xml", "/llms.txt"):
            self.assertNotIn("sporlos.no", self.get("trackless.digital", path))
        for url in re.findall(r"<loc>https://trackless\.digital(.*?)</loc>", self.get("trackless.digital", "/sitemap.xml")):
            if url == "/demo":  # 404 until the instance has its own site to show
                continue
            self.assertRegex(self.get("trackless.digital", url), r"<html[^>]*lang=\"?en")

    def test_sporlos_is_unchanged(self):
        self.assertIn("Sitemap: https://sporlos.no/sitemap.xml", self.get("sporlos.no", "/robots.txt"))
        self.assertIn("<loc>https://sporlos.no/personvern</loc>", self.get("sporlos.no", "/sitemap.xml"))
        self.assertTrue(self.get("sporlos.no", "/llms.txt").startswith("# Sporløs"))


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

    def test_every_english_key_used_by_the_shell_exists(self):
        # A missing English key falls back to Norwegian silently, so look for the fallback itself.
        with mock.patch.dict(i18n.NO, {k: "@@FALLBACK@@" for k in i18n.NO}):
            html = main._site_footer(brand.TRACKLESS) + main._ld_landing(brand.TRACKLESS)
        self.assertNotIn("@@FALLBACK@@", html)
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
        self.assertIn("<title>Trackless: web analytics that leaves no tracks</title>", h)
        self.assertIn('<link rel="canonical" href="https://trackless.digital/">', h)
        self.assertIn('<meta property="og:url" content="https://trackless.digital/">', h)
        self.assertIn("https://trackless.digital/static/og-trackless.png", h)
        self.assertIn('content="en_US"', h)
        self.assertIn(">trackless</a>", h)
        self.assertIn('aria-label="Main menu"', h)
        self.assertIn("Every night, the snow covers the tracks", h)

    def test_no_norwegian_leaks_into_the_english_front(self):
        visible = re.sub(r"<(style|script)\b.*?</\1>", "", self.en.text, flags=re.S)
        for leaked in ("Prøv gratis", "Priser", "Sporløs", "Velg ", "fluktfrekvens", "DITT_SITE_ID"):
            self.assertNotIn(leaked, visible)
        text = re.sub(r"<[^>]+>", " ", visible)
        self.assertNotRegex(text, r"[æøåÆØÅ]")
        self.assertNotRegex(text, r"\d,\d{2}\b(?!\d)")  # Norwegian decimals, 123,75

    def test_install_snippet_points_at_trackless(self):
        h = self.en.text
        self.assertIn("YOUR_SITE_ID", h)
        self.assertIn("https://trackless.digital/api/event", h)
        self.assertNotIn("sporlos.no/api/event", h)

    def test_english_prices_come_from_the_price_table(self):
        for cents in pricing.PLAN_EUR_CENTS.values():
            self.assertIn(f"<b>{pricing.eur(cents)}</b>/month<small>excl. VAT</small>", self.en.text)
        self.assertNotRegex(self.en.text, r"\d NOK")  # the krone price is only on the krone checkout
        self.assertIn('"priceCurrency": "EUR", "lowPrice": "9", "highPrice": "49"', self.en.text)
        self.assertEqual(landing.money(12375), "123.75")
        self.assertEqual(landing.money(149000), "1,490")

    def test_english_links_resolve(self):
        h = self.en.text
        ids = set(re.findall(r'id="?([\w-]+)', h))
        for href in set(re.findall(r'(?:href|src)="(/[^"]*|#[^"]*)"', h)):
            path, _, frag = href.partition("#")
            with self.subTest(href=href):
                if frag:
                    self.assertIn(frag, ids)
                if path and path != "/":
                    self.assertEqual(self.client.get(path, headers={"Host": "trackless.digital"}).status_code, 200)

    def test_try_free_is_the_trial_and_not_a_purchase(self):
        # /signup?plan= says that payment comes right after sign-up.
        self.assertNotIn("/signup?plan=", self.en.text)
        self.assertEqual(len(re.findall(r'<a [^>]*href="/signup"[^>]*>Try free</a>', self.en.text)), 4)

    def test_norwegian_only_pages_leave_the_trackless_host(self):
        for path in ("/integrasjoner", "/integrasjoner/" + next(iter(main._GUIDES)), "/shopify", "/blogg", "/blogg/rss.xml",
                     "/google-analytics-alternativ"):
            with self.subTest(path=path):
                r = self.client.get(path, headers={"Host": "trackless.digital"}, follow_redirects=False)
                self.assertEqual((r.status_code, r.headers.get("location")), (302, "https://sporlos.no" + path))
                r = self.client.get(path, headers={"Host": "sporlos.no"}, follow_redirects=False)
                self.assertEqual(r.status_code, 200)

    def test_the_norwegian_status_page_is_only_linked_from_sporlos(self):
        self.assertNotIn("status.sporlos.no", self.en.text)
        self.assertIn("status.sporlos.no", self.no.text)

    def test_every_trackless_page_shares_one_frame(self):
        for path in ("/", "/login", "/signup"):
            h = self.client.get(path, headers={"Host": "trackless.digital"}).text
            self.assertIn("<style>.wrap{max-width:1160px}</style><nav class=site", h, path)
        self.assertNotIn("1160px", self.no.text)

    def test_drawings_are_served_as_webp(self):
        urls = re.findall(r'src="(/static/landing/[^"]+)"', self.en.text)
        self.assertEqual(len(urls), 4)
        for u in urls:
            self.assertEqual(self.client.get(u).headers["content-type"], "image/webp")

    def test_sample_figures_agree(self):
        self.assertIn(f"<b>{sum(landing.DAYS):,}</b>unique visitors", self.en.text)
        for rows in (landing.PAGES, landing.SOURCES, landing.COUNTRIES):
            self.assertLessEqual(sum(v for _, v in rows), landing.PV)
        sources, pages = dict(landing.SOURCES), dict(landing.PAGES)
        moved = re.findall(r"<div>([^<]+)</div><span>(\d+) → (\d+)</span><b[^>]*>([+−]\d+)%", self.en.text)
        self.assertEqual(len(moved), 4)
        for name, before, now, pct in moved:
            self.assertEqual(int(now), {**sources, **pages}[name])
            self.assertEqual(int(pct.replace("−", "-")), round((int(now) / int(before) - 1) * 100))

    def test_english_front_does_not_overclaim_consent(self):
        h = self.en.text.lower()
        self.assertIn("rules differ between countries", h)
        for claim in ("no consent", "consent-free", "no banner", "gdpr"):
            self.assertNotIn(claim, h)

    def test_trackless_never_measures_into_the_sporlos_site(self):
        self.assertNotIn("6LIACtOSP-S7", self.en.text)
        self.assertIn("6LIACtOSP-S7", self.no.text)
        with mock.patch.dict(os.environ, {"TRACKLESS_SITE_ID": "abc123"}):
            h = self.client.get("/", headers={"Host": "trackless.digital"}).text
        self.assertIn('data-site="abc123" data-api="https://trackless.digital/api/event"', h)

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

