"""First contact: the login page points new people to the free trial, a new account
is welcomed and says how it was created, an empty account gets a «Kom i gang» card,
and upgrading shows one card per plan instead of a grid of plan × payment buttons.

Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m pytest -q tests/test_onboarding.py < /dev/null
"""

from __future__ import annotations

import os
import re
import tempfile
import time
import unittest
from html import unescape
from pathlib import Path

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)
os.environ["DATAMYNT_LOGIN_PAT"] = "test-pat"
os.environ["IDP_GOOGLE_ID"] = "idp-google"
os.environ["IDP_MICROSOFT_ID"] = "idp-microsoft"

from starlette.testclient import TestClient  # noqa: E402

from app import mailer, main, snippet, store  # noqa: E402
from app.auth import hash_password  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()
    mailer.send = lambda *a, **k: True


def tearDownModule():
    os.unlink(_TMP_DB.name)


class LoginPageTest(unittest.TestCase):
    def test_new_people_are_pointed_to_the_trial(self):
        html = TestClient(main.app).get("/login").text
        self.assertIn('class=btn-sec href="/signup">Prøv gratis i 30 dager', html)
        self.assertIn('href="/forgot"', html)
        self.assertIn("Første gang med Google eller Microsoft?", html)
        self.assertNotIn("Ny her?", html)


class WelcomeTest(unittest.TestCase):
    def test_password_signup_is_welcomed_with_a_start_card(self):
        c = TestClient(main.app)
        r = c.post("/signup", data={"company": "Ny AS", "email": "ny@example.no",
                                    "password": "passord-123",
                                    "t": main._signup_stamp(time.time() - 10)}, follow_redirects=False)
        # Reported once from the tracked /takk, which then carries on to the welcome page.
        self.assertEqual(r.headers["location"], "/takk")
        self.assertIn('href="/app?ny=1"', c.get("/takk").text)
        html = c.get("/app?ny=1").text
        self.assertIn("Velkommen til Sporløs!", html)
        self.assertIn("Kom i gang på tre minutter", html)
        self.assertIn('action="/app/sites"', html)
        self.assertNotIn("Det fantes ingen konto", html)

    def test_account_with_a_site_gets_the_table_not_the_start_card(self):
        tid, uid = store.create_account("Med AS", "med@example.no", hash_password("passord-123"))
        store.create_site(tid, "med.example.no")
        c = TestClient(main.app)
        c.post("/login", data={"email": "med@example.no", "password": "passord-123"})
        html = c.get("/app").text
        self.assertNotIn("Kom i gang på tre minutter", html)
        self.assertIn("med.example.no", html)


class UpgradeTest(unittest.TestCase):
    def test_one_card_per_plan_payment_method_chosen_later(self):
        tid, uid = store.create_account("Trial AS", "trial@example.no", hash_password("passord-123"))
        c = TestClient(main.app)
        c.post("/login", data={"email": "trial@example.no", "password": "passord-123"})
        html = c.get("/app").text
        for plan in ("liten", "vekst", "pro"):
            self.assertEqual(html.count(f'href="/betal?plan={plan}"'), 1)
        self.assertIn("123,75 kr inkl. mva", html)
        self.assertNotIn("/billing/checkout?plan=", html)
        self.assertNotIn("/billing/vipps/start?plan=", html)
        self.assertNotIn("Faktura/EHF for byrå", html)


class InstallCodeTest(unittest.TestCase):
    """Every place that hands out the tracking code hands out the same one."""

    def test_new_code_is_async_everywhere(self):
        client = TestClient(main.app)
        root = Path(main.__file__).resolve().parent.parent
        places = {
            "guide": unescape(client.get("/integrasjoner/wix").text),
            "english front": re.sub(r"</?u>", "", unescape(client.get("/", headers={"Host": "trackless.digital"}).text)),
            "README": re.sub(r"\s+", " ", (root / "README.md").read_text()),
            "DEPLOY": re.sub(r"\s+", " ", (root / "DEPLOY.md").read_text()),
        }
        for place, text in places.items():
            with self.subTest(place=place):
                self.assertRegex(text, r'<script async data-site="[A-Z_]+"')
                self.assertNotRegex(text, r'<script defer data-site="(?!6LIACtOSP-S7)')

    def test_the_wordpress_plugin_uses_the_same_queue(self):
        php = (Path(main.__file__).resolve().parent.parent
               / "integrations/wordpress/sporlos-analytics/sporlos-analytics.php").read_text()
        self.assertIn(re.sub(r"</?script>", "", snippet.QUEUE_STUB), php)
        self.assertIn("'strategy' => 'async'", php)


if __name__ == "__main__":
    unittest.main()
