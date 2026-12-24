"""The English legal pages on Trackless say the same facts as the code and the Norwegian ones.

Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m unittest tests.test_legal_en
"""

from __future__ import annotations

import inspect
import json
import os
import re
import tempfile
import unittest
from html import unescape
from unittest import mock

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import brand, dpa, legal_en, main, store  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

PATHS = ("/vilkar", "/personvern", "/databehandleravtale")


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()


def tearDownModule():
    os.unlink(_TMP_DB.name)


def _get(path, host="trackless.digital"):
    r = TestClient(main.app, base_url=f"https://{host}").get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r.text


class LegalEnTest(unittest.TestCase):
    def test_pages_are_english_with_their_own_address(self):
        for path in PATHS:
            html = _get(path)
            self.assertRegex(html, r'<html lang="?en', path)
            self.assertIn(f'href="https://trackless.digital{path}"', html)
            text = re.sub(r"(?s)<(style|script|svg)\b.*?</\1>|<[^>]+>", " ", html)
            self.assertNotRegex(text, r"(?i)\b(ikke|personvern|vilkår|nettsted|og|deg)\b", path)
            self.assertIn(brand.TRACKLESS.contact_email, text)

    def test_the_questions_page_is_english_and_matches_its_search_data(self):
        html = _get("/sporsmal")
        self.assertRegex(html, r'<html lang="?en')
        self.assertIn('href="https://trackless.digital/sporsmal"', html)
        ld = json.loads(re.search(r'(?s)<script type="application/ld\+json">(.*?)</script>', html).group(1))
        visible = unescape(re.sub(r"(?s)<(style|script|svg)\b.*?</\1>|<[^>]+>", " ", html))
        self.assertGreaterEqual(len(ld["mainEntity"]), 5)
        for q in ld["mainEntity"]:
            self.assertIn(q["name"], visible)
            self.assertIn(q["acceptedAnswer"]["text"], visible)
        self.assertNotRegex(visible, r"(?i)[æøå]|\b(ikke|personvern|vilkår|nettsted|og|deg)\b")
        self.assertIn("deleted after 90 days", visible)
        self.assertIn("/sporsmal", _get("/sitemap.xml"))
        self.assertIn("/sporsmal", _get("/llms.txt"))

    def test_sporlos_keeps_its_norwegian_questions(self):
        html = _get("/sporsmal", "sporlos.no")
        self.assertIn("<h1>Spørsmål og svar</h1>", html)
        self.assertNotIn("Trackless", html)

    def test_sporlos_keeps_the_norwegian_pages(self):
        for path, title in zip(PATHS, ("Salgsbetingelser", "Personvernerklæring", "Databehandleravtale")):
            html = _get(path, "sporlos.no")
            self.assertIn(f"<h1>{title}</h1>", html)
            self.assertNotIn("Trackless", html)

    def test_the_agreement_follows_the_norwegian_version(self):
        # The account stores only dpa.VERSION, so both languages must have the same one.
        self.assertEqual(legal_en.DPA_VERSION, dpa.VERSION)
        en = legal_en.dpa("x@example.no")
        for tag in ("<h2>", "<li>", "<tr>"):
            self.assertEqual(en.count(tag), dpa.HTML.count(tag), tag)

    def test_retention_matches_the_code(self):
        days = inspect.signature(store.retention_sweep).parameters["days"].default
        for path in PATHS:
            self.assertIn(f"{days} days", _get(path), path)
        self.assertIn(f"{store.RETENTION_ENDED_DAYS} days", _get("/personvern"))

    def test_the_privacy_notice_only_claims_own_measurement_when_it_is_on(self):
        with mock.patch.dict(os.environ, {"TRACKLESS_SITE_ID": ""}):
            self.assertIn("We do not measure visits", _get("/personvern"))
        with mock.patch.dict(os.environ, {"TRACKLESS_SITE_ID": "abc123"}):
            html = _get("/personvern")
            self.assertIn("We measure our own site", html)
            self.assertNotIn("We do not measure visits", html)

    def test_no_flat_consent_claim(self):
        for path in PATHS:
            self.assertNotRegex(_get(path), r"(?i)no (cookie )?(banner|consent) (is )?(needed|required)|consent-free")


if __name__ == "__main__":
    unittest.main()
