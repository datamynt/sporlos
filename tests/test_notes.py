"""Timeline notes (Merknader): store CRUD, ownership checks, dashboard form,
report inclusion, escaping and deletion with the site.

All data is synthetic. Run ONE FILE PER PROCESS (the backend is chosen at import).
SQLite by default; against a throwaway Postgres with SPORLOS_TEST_PG (see
tests/test_pg_pool.py):
    .venv/bin/python3 -m pytest -q tests/test_notes.py < /dev/null
"""

from __future__ import annotations

import os
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_PG = os.environ.get("SPORLOS_TEST_PG")
_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_test_", suffix=".db", delete=False)
_TMP_DB.close()
if _PG:
    os.environ["DATABASE_URL"] = _PG
else:
    os.environ.pop("DATABASE_URL", None)
    os.environ["SPORLOS_DB"] = _TMP_DB.name

from starlette.testclient import TestClient  # noqa: E402

from app import main, store  # noqa: E402
from app.auth import hash_password  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

N = [0]
_SUF = secrets.token_hex(3)


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()


def tearDownModule():
    os.unlink(_TMP_DB.name)


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def account() -> tuple[dict, dict]:
    N[0] += 1
    tid, uid = store.create_account(f"Firma {N[0]}", f"u{N[0]}-{_SUF}@example.no",
                                    hash_password("passord-123"))
    store.set_email_verified(uid)
    site = store.create_site(tid, f"notes{N[0]}-{_SUF}.example")
    return {"tid": tid, "uid": uid, "email": f"u{N[0]}-{_SUF}@example.no", "site": site}


def logged_in(email: str) -> TestClient:
    c = TestClient(main.app)
    r = c.post("/login", data={"email": email, "password": "passord-123"})
    assert r.status_code in (200, 302, 303), r.status_code
    return c


class StoreNotesTest(unittest.TestCase):
    def setUp(self):
        self.acct = account()
        self.sid = self.acct["site"]["id"]

    def test_add_list_order_and_delete(self):
        a = store.add_note(self.sid, "2026-12-10", "Nyhetsbrev")
        b = store.add_note(self.sid, "2026-12-05", "Lansering")
        self.assertIsInstance(a["id"], int)
        self.assertEqual(a["day"], "2026-12-10")
        notes = store.notes_in_range(self.sid, "2026-12-01", "2026-12-31")
        self.assertEqual([n["text"] for n in notes], ["Lansering", "Nyhetsbrev"])
        # Inclusive boundaries.
        self.assertEqual(len(store.notes_in_range(self.sid, "2026-12-10", "2026-12-10")), 1)
        self.assertEqual(store.notes_in_range(self.sid, "2026-12-11", "2026-12-31"), [])
        self.assertTrue(store.delete_note(a["id"], self.sid))
        self.assertFalse(store.delete_note(a["id"], self.sid))
        self.assertEqual([n["id"] for n in store.notes_in_range(
            self.sid, "2026-12-01", "2026-12-31")], [b["id"]])

    def test_text_is_capped_at_max_note_len(self):
        note = store.add_note(self.sid, "2026-12-10", "x" * (store.MAX_NOTE_LEN + 50))
        self.assertEqual(len(note["text"]), store.MAX_NOTE_LEN)

    def test_delete_note_requires_the_right_site(self):
        other = account()["site"]["id"]
        note = store.add_note(self.sid, "2026-12-10", "Min")
        self.assertFalse(store.delete_note(note["id"], other))
        self.assertEqual(len(store.notes_in_range(self.sid, "2026-12-01", "2026-12-31")), 1)

    def test_deleting_site_deletes_its_notes(self):
        store.add_note(self.sid, today(), "Før sletting")
        counts = store.delete_site(self.sid, self.acct["tid"])
        self.assertIsNotNone(counts)
        self.assertEqual(counts.get("site_notes"), 1)
        self.assertEqual(store.notes_in_range(self.sid, "2000-01-01", "2100-01-01"), [])


class NoteRoutesTest(unittest.TestCase):
    def setUp(self):
        self.acct = account()
        self.pid = self.acct["site"]["public_id"]
        self.sid = self.acct["site"]["id"]

    def test_add_note_then_it_appears_on_dashboard_and_in_summary(self):
        c = logged_in(self.acct["email"])
        r = c.post("/app/notes", data={
            "site": self.pid, "period": "7", "day": today(),
            "text": "Nyhetsbrev sendt til 4 000",
        }, follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("note=ok", r.headers["location"])
        self.assertIn("#merknader", r.headers["location"])
        # Give the site one pageview so the summary card is shown too.
        with store._cursor() as cur:
            cur.execute(
                f"INSERT INTO events (site_id, ts, name, path, visitor_hash, referrer_src) "
                f"VALUES ({store.P}, {store.P}, 'pageview', '/', 'v1', 'google.com')",
                (self.sid, f"{today()} 10:00:00"),
            )
        html = c.get(r.headers["location"].split("#")[0]).text
        self.assertIn("Merknader på tidslinjen", html)
        self.assertIn("Nyhetsbrev sendt til 4 000", html)
        self.assertIn("Merknaden er lagt til.", html)
        # Also in the Sammendrag card (same period).
        self.assertIn("Merknader i perioden:", html)

    def test_note_is_escaped_in_html(self):
        store.add_note(self.sid, today(), '<img src=x onerror="alert(1)">')
        c = logged_in(self.acct["email"])
        html = c.get(f"/app?site={self.pid}&period=7").text
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x", html)

    def test_invalid_inputs_store_nothing(self):
        c = logged_in(self.acct["email"])
        cases = [
            ({"day": "2026-13-40", "text": "x"}, "date"),
            ({"day": "16.12.2026", "text": "x"}, "date"),
            ({"day": today(), "text": "   "}, "empty"),
            ({"day": today(), "text": "x" * (store.MAX_NOTE_LEN + 1)}, "lang"),
        ]
        for data, code in cases:
            with self.subTest(code=code):
                r = c.post("/app/notes", data={"site": self.pid, "period": "7", **data},
                           follow_redirects=False)
                self.assertEqual(r.status_code, 302)
                self.assertIn(f"note={code}", r.headers["location"])
        self.assertEqual(store.notes_in_range(self.sid, "2000-01-01", "2100-01-01"), [])

    def test_cannot_note_another_tenants_site(self):
        other = account()
        c = logged_in(other["email"])
        r = c.post("/app/notes", data={
            "site": self.pid, "period": "7", "day": today(), "text": "snike",
        }, follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["location"], "/app")
        self.assertEqual(store.notes_in_range(self.sid, "2000-01-01", "2100-01-01"), [])

    def test_delete_route_is_scoped_to_own_site(self):
        note = store.add_note(self.sid, today(), "Min merknad")
        other = account()
        c = logged_in(other["email"])
        c.post("/app/notes/delete", data={
            "site": self.pid, "period": "7", "note_id": note["id"],
        }, follow_redirects=False)
        self.assertEqual(len(store.notes_in_range(self.sid, "2000-01-01", "2100-01-01")), 1)

        owner = logged_in(self.acct["email"])
        r = owner.post("/app/notes/delete", data={
            "site": self.pid, "period": "7", "note_id": note["id"],
        }, follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("note=slettet", r.headers["location"])
        self.assertEqual(store.notes_in_range(self.sid, "2000-01-01", "2100-01-01"), [])
        # Deleting the same (now missing) note again reports it honestly.
        r = owner.post("/app/notes/delete", data={
            "site": self.pid, "period": "7", "note_id": note["id"],
        }, follow_redirects=False)
        self.assertIn("note=mangler", r.headers["location"])
        self.assertIn(
            "Fant ikke merknaden.",
            owner.get(r.headers["location"]).text,
        )

    def test_report_includes_notes_in_period(self):
        store.add_note(self.sid, today(), "Lansering av ny forside")
        c = logged_in(self.acct["email"])
        html = c.get(f"/app/rapport?site={self.pid}&period=30").text
        self.assertIn("Lansering av ny forside", html)
        self.assertIn("<h3>Merknader</h3>", html)


if __name__ == "__main__":
    unittest.main()
