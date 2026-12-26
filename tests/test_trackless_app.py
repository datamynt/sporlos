"""The logged-in part of the Trackless front is English: pages, mails, API and export.

Each page and mail is rendered for the trackless.digital host and searched for Norwegian.
The same app serves sporlos.no in Norwegian, so the last tests check that the brand of one
request or account never carries over to another.

Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m pytest -q tests/test_trackless_app.py < /dev/null
"""

from __future__ import annotations

import io
import os
import re
import tempfile
import time
import unittest
import zipfile
from html import unescape
from unittest import mock

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_trackless_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import brand, i18n, i18n_app, mailer, main, notify, store, summary  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

SENT: list[tuple[str, str, str, str]] = []  # (brand name, to, subject, body)

# Words that are Norwegian and not also English. Company names, domains and paths in the
# test data are English, so any hit is a string that was not translated.
_NORWEGIAN = re.compile(
    r"(?<![\w\-/.@=?&#])("
    "og|ikke|eller|med|uten|din|ditt|dine|deg|jeg|vi|nettsted|nettsteder|konto|kontoen|passord|e-post|"
    "logg|lag|legg|slett|avbryt|lagre|skjul|velg|send inn|prøv|gratis|måned|måneden|dager|besøk|besøkende|"
    "visninger|sidevisninger|kilder|enheter|nettlesere|hendelser|mål|trakter|omsetning|faktura|mva|avtale|"
    "oppgrader|nøkkel|bruker|brukere|inviter|takk|klikk|lenke|lenken|siden|betaling|ukjent|direkte|annet|"
    "samtykke|sporingskoden|forankret|Sporløs"
    r")(?![\w\-/(=])", re.I)
_LETTERS = re.compile(r"\S*[æøåÆØÅ]\S*")
_PLACEHOLDER = re.compile(r"(?<!\{)\{(\w+)[^{}]*\}(?!\})")
# «øre» is the name of the minor unit of NOK.
_ALLOWED_LETTERS = {"øre", "øre/cent:"}


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()
    mailer.send = lambda to, subject, body: SENT.append((brand.current().name, to, subject, body)) or True


def tearDownModule():
    os.unlink(_TMP_DB.name)


def _visible(html: str) -> str:
    html = re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S)
    attrs = re.findall(r'(?:title|alt|aria-label|placeholder|content)="([^"]*)"', html)
    attrs += re.findall(r"confirm\('([^']*)'\)", html)
    return unescape(" ".join(attrs) + " " + re.sub(r"<[^>]*>", " ", html))


class _Norwegian(unittest.TestCase):
    def assert_english(self, text: str, where: str):
        hits = [m.group(0) for m in _NORWEGIAN.finditer(text)]
        hits += [w for w in _LETTERS.findall(text) if w.strip(".,()«»“”") not in _ALLOWED_LETTERS
                 and w not in _ALLOWED_LETTERS]
        self.assertEqual(hits, [], f"Norwegian on {where}")

    def assert_page(self, client, path: str, status: int = 200) -> str:
        r = client.get(path, follow_redirects=False)
        self.assertEqual(r.status_code, status, path)
        self.assertRegex(r.text, r'<html lang="?en"?', path)
        self.assert_english(_visible(r.text), path)
        return r.text


class TracklessAccountTest(_Norwegian):
    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(main.app, base_url="https://trackless.digital")
        data = {"company": "Harbour Bakery", "email": "owner@harbour.example", "password": "password-123",
                "t": main._signup_stamp(int(time.time()) - 100)}
        cls.signed_up = cls.c.post("/signup", data=data, follow_redirects=False)
        cls.tid = store.get_user_by_email("owner@harbour.example")["tenant_id"]
        store.set_email_verified(store.get_user_by_email("owner@harbour.example")["id"])
        cls.site = store.create_site(cls.tid, "harbour.example")["public_id"]
        for i in range(4):
            r = cls.c.post("/api/event", json={"s": cls.site, "n": "pageview", "p": "/bread"},
                           headers={"User-Agent": f"Mozilla/5.0 (Windows NT 10.0) Chrome/130.0.{i}.0 Safari/537.36",
                                    "Origin": "https://harbour.example"})
            assert r.status_code < 300, r.status_code

    def test_the_account_remembers_its_front(self):
        self.assertLess(self.signed_up.status_code, 400)
        self.assertEqual(store.tenant_brand(self.tid), "trackless")

    def test_signup_and_login_pages(self):
        anon = TestClient(main.app, base_url="https://trackless.digital")
        for path in ("/signup", "/signup?plan=vekst", "/login", "/login?sso=avbrutt", "/forgot"):
            with self.subTest(path=path):
                self.assert_page(anon, path)
        r = anon.post("/login", data={"email": "owner@harbour.example", "password": "wrong-password"})
        self.assertIn("Wrong e-mail or password.", r.text)
        self.assert_english(_visible(r.text), "failed login")

    def test_logged_in_pages(self):
        for path in ("/app", f"/app?site={self.site}", f"/app?site={self.site}&days=1",
                     f"/app?site={self.site}&days=365", f"/app/rapport?site={self.site}", "/app/seo",
                     "/betal?plan=vekst", "/betal/faktura?plan=vekst", "/utviklere"):
            with self.subTest(path=path):
                self.assert_page(self.c, path)

    def test_amounts_keep_their_cents_in_english_only(self):
        # Three orders of 49.50 were shown as 148 EUR.
        for host, want in (("trackless.digital", ["148.50 EUR", "1,198 EUR", "0 EUR"]),
                           ("sporlos.no", ["148 EUR", "1\u00a0198 EUR", "0 EUR"])):
            with self.subTest(host=host), brand.use(brand.host_brand(host)):
                self.assertEqual([main._fmt_kr(c, "EUR") for c in (14850, 119800, 0)], want)
                self.assertEqual([summary._kr(c, "EUR") for c in (14850, 119800, 0)], want)

    def test_nobody_is_sent_to_a_connect_button_that_is_not_there(self):
        with mock.patch.object(main, "_HAS_GOOGLE", False):
            html = self.c.get("/app/seo").text
        self.assertIn("Search data is not connected", html)
        self.assertNotIn("connect Google Search Console", html)
        with mock.patch.object(main, "_HAS_GOOGLE", True):
            self.assertIn("connect Google Search Console", self.c.get("/app/seo").text)

    def test_api_docs_do_not_assume_kroner(self):
        html = self.c.get("/utviklere").text
        self.assertIn("currency: 'EUR'", html)
        self.assertIn("Always send the currency", html)
        self.assertNotIn("currency: 'NOK'", html)

    def test_robot_section_has_its_heading_in_both_fronts(self):
        for host, heading in (("trackless.digital", "Robots and AI agents"), ("sporlos.no", "Roboter og KI-agenter")):
            with self.subTest(host=host), brand.use(brand.host_brand(host)):
                self.assertIn(f"<h3 id=roboter>{heading}</h3>", i18n.T("bots.hint", a=i18n.T("bots.h3"), b=""))

    def test_both_languages_fill_the_same_placeholders(self):
        # A placeholder missing from one language drops a heading or a number without an error.
        # The English sentence says «this period», and euro prices have no total: it depends on the country.
        drops_on_purpose = {"bots.none", "site.no_visits", "app.price_incl"}
        for key, (no, en) in i18n_app.TEXT.items():
            if key not in drops_on_purpose:
                with self.subTest(key=key):
                    self.assertEqual(sorted(_PLACEHOLDER.findall(no)), sorted(_PLACEHOLDER.findall(en)))

    def test_install_snippet_points_to_trackless(self):
        html = self.c.get(f"/app?site={self.site}").text
        self.assertIn("https://trackless.digital/sporlos.js", unescape(html))
        self.assertNotIn("https://sporlos.no/sporlos.js", unescape(html))

    def test_password_reset_mail(self):
        SENT.clear()
        anon = TestClient(main.app, base_url="https://trackless.digital")
        r = anon.post("/forgot", data={"email": "owner@harbour.example"})
        self.assert_english(_visible(r.text), "check your mail")
        front, to, subject, body = SENT[-1]
        self.assertEqual((front, to), ("Trackless", "owner@harbour.example"))
        self.assert_english(subject + "\n" + body, "reset mail")
        self.assertIn("https://trackless.digital/reset?token=", body)
        self.assertNotIn("https://sporlos.no", body)

    def test_cron_mail_uses_the_front_the_account_signed_up_on(self):
        SENT.clear()
        notify.send_weekly_reports()
        front, _to, subject, body = next(m for m in SENT if m[1] == "owner@harbour.example")
        self.assertEqual(front, "Trackless")
        self.assert_english(subject + "\n" + body, "weekly report")
        self.assertIn("https://trackless.digital/app", body)
        self.assertNotIn("https://sporlos.no", body)
        self.assertIs(brand.current(), brand.SPORLOS)  # restored after the run

    def test_export(self):
        r = self.c.get("/app/export/konto")
        self.assertEqual(r.status_code, 200)
        self.assertIn("trackless-", r.headers["content-disposition"])
        z = zipfile.ZipFile(io.BytesIO(r.content))
        for name in z.namelist():
            text = z.read(name).decode("utf-8-sig")
            with self.subTest(file=name):
                self.assert_english(name + "\n" + text, name)
        readme = z.read("README.txt").decode()
        for name in z.namelist():
            self.assertIn(name.rsplit("/", 1)[-1], readme + "README.txt")

    def test_api_values(self):
        key = store.create_api_key(self.tid, "test")["key"]
        auth = {"Authorization": f"Bearer {key}"}
        url = f"/api/v1/breakdown?site={self.site}&prop=sources"
        self.assertEqual([r["value"] for r in self.c.get(url, headers=auth).json()["breakdown"]], ["direct"])
        stats = self.c.get(f"/api/v1/stats?site={self.site}", headers=auth).json()["stats"]
        self.assertEqual([r["src"] for r in stats["top_sources"]], ["direct"])
        # sporlos.no answers with the values it has always had.
        no = TestClient(main.app, base_url="https://sporlos.no")
        self.assertEqual([r["value"] for r in no.get(url, headers=auth).json()["breakdown"]], ["direkte"])
        stats = no.get(f"/api/v1/stats?site={self.site}", headers=auth).json()["stats"]
        self.assertEqual([r["src"] for r in stats["top_sources"]], ["direkte"])

    def test_api_errors(self):
        r = self.c.get("/api/v1/sites")
        self.assertEqual(r.json(), {"error": "invalid or missing API key"})


class TwoFrontsTest(unittest.TestCase):
    def test_the_brand_of_one_request_does_not_carry_over(self):
        c = TestClient(main.app)
        en = c.get("/login", headers={"Host": "trackless.digital"}).text
        no = c.get("/login", headers={"Host": "sporlos.no"}).text
        self.assertIn("Log in", en)
        self.assertIn("Logg inn", no)
        self.assertNotIn("Trackless", no)

    def test_an_account_without_a_stored_front_is_norwegian(self):
        tid, _uid = store.create_account("Gammel AS", "gammel@example.no", "x")
        self.assertIsNone(store.tenant_brand(tid))
        self.assertIs(brand.by_slug(store.tenant_brand(tid)), brand.SPORLOS)

    def test_a_count_of_one_is_singular_in_english_only(self):
        with brand.use(brand.TRACKLESS):
            self.assertEqual(i18n.TN("kpi.visits", 1), "visit")
            self.assertEqual(i18n.TN("kpi.visits", 2), "visits")
            self.assertEqual(i18n.TN("chart.peak", 1, n="1"), "peak: 1 visitor")
        with brand.use(brand.SPORLOS):
            self.assertEqual(i18n.TN("kpi.visits", 1), i18n.T("kpi.visits"))

    def test_lists_in_the_weekly_mail_use_commas_in_english_only(self):
        notes = [{"day": "2026-12-01", "text": "one"}, {"day": "2026-12-02", "text": "two"}]
        with brand.use(brand.TRACKLESS):
            self.assertNotIn(";", summary._notes_phrase(notes))
        with brand.use(brand.SPORLOS):
            self.assertIn("; ", summary._notes_phrase(notes))

    def test_mail_sender_follows_the_front(self):
        os.environ["MAIL_FROM"] = "Sporløs <post@example.no>"
        with brand.use(brand.SPORLOS):
            self.assertEqual(mailer._sender(), mailer._from())
        with brand.use(brand.TRACKLESS):
            self.assertEqual(mailer._sender(), "Trackless <post@trackless.digital>")

    def test_english_texts_never_send_people_to_the_norwegian_mailbox(self):
        self.assertEqual(brand.TRACKLESS.contact_email, "post@trackless.digital")
        from app import export_en
        for key, en in {**i18n.EN, **{k: v[1] for k, v in i18n_app.TEXT.items()}}.items():
            self.assertNotIn("post@sporlos.no", str(en), key)
        with open(export_en.__file__, encoding="utf-8") as f:
            self.assertNotIn("post@sporlos.no", f.read())


if __name__ == "__main__":
    unittest.main()
