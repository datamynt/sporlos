"""sporlos.no is the live front: its app texts and mails must not change by accident.

The first test keeps one fingerprint per group of Norwegian strings in app/i18n_app.py, the
first word of the key (mail., app., auth. and so on). The other two render the reset mail and
the account page for sporlos.no and check exact lines, which also catches the wrong language.

Changed a Norwegian string on purpose? Run this file and copy the new fingerprint from the
failure into FINGERPRINTS.

Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m pytest -q tests/test_norwegian_unchanged.py < /dev/null
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
import unittest

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_norwegian_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import i18n_app, mailer, main, store  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

FINGERPRINTS = {
    "account": "2f21614a3acca894",
    "ago": "da0c1f5a33bc8873",
    "api": "79d1de1d9263944b",
    "app": "d7eec36ddc564b80",
    "auth": "ec9db943dd0342b0",
    "bill": "c5ccf54de34dc786",
    "bots": "d616e2188966b09f",
    "chart": "e44dc335d1964192",
    "common": "f626c0b8fa0577d0",
    "conv": "7dd4498318c7cc2b",
    "csv": "f17c9b86b7e7c1aa",
    "dash": "2c32e89f33e26dfc",
    "delta": "c92ecc5122d02521",
    "device": "9d9a2ad59e016f71",
    "ecom": "5dfdd48a45297c28",
    "export": "bcb2562904610a3f",
    "fmt": "4989737569305858",
    "funnels": "abd5b23d56ab31ea",
    "goals": "0793dc67be756f0b",
    "gsc": "515f7ed4bb1a25ea",
    "kpi": "416ccd0969fee889",
    "mail": "5c1edb99332cf821",
    "notes": "2beb977ee2dedf8e",
    "period": "a3bd25f94facc384",
    "plan": "bab872cfc8ca8e05",
    "proof": "c06cae6e5e42b7f4",
    "public": "4f11bca0c568edf2",
    "report": "c6cad808307b83c3",
    "search": "b994189e27f1280c",
    "seo": "a77de8cd433cbe0f",
    "share": "e513598b267f33df",
    "shell": "abf3e29aa94e3552",
    "site": "2194f978eeef0419",
    "sum": "5e6f639d770495fe",
    "table": "abcb06acacf9dc33",
    "users": "154a586ffbc291af",
    "verify": "92f35f540ad85d8e",
    "vipps": "fc70c58ad96bc844",
}

SENT: list[tuple[str, str, str]] = []  # (to, subject, body)


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()
    main.PUBLIC_BASE = "https://sporlos.no"  # read once at import from SPORLOS_DOMAIN
    mailer.send = lambda to, subject, body: SENT.append((to, subject, body)) or True


def tearDownModule():
    os.unlink(_TMP_DB.name)


def _fingerprints() -> dict[str, str]:
    groups: dict[str, list[tuple[str, str]]] = {}
    for key, (no, _en) in sorted(i18n_app.TEXT.items()):
        groups.setdefault(key.split(".")[0], []).append((key, no))
    return {group: hashlib.sha256(json.dumps(pairs, ensure_ascii=False).encode()).hexdigest()[:16]
            for group, pairs in groups.items()}


class NorwegianUnchangedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(main.app, base_url="https://sporlos.no")
        data = {"company": "Havna Bakeri", "email": "eier@havna.example", "password": "passord-123",
                "t": main._signup_stamp(int(time.time()) - 100)}
        cls.c.post("/signup", data=data, follow_redirects=False)

    def test_the_norwegian_strings_are_the_recorded_ones(self):
        self.maxDiff = None  # the failure then shows the new fingerprint
        self.assertEqual(
            _fingerprints(), FINGERPRINTS,
            "Norwegian text in app/i18n_app.py changed. If you meant it, update FINGERPRINTS.")

    def test_the_reset_mail(self):
        SENT.clear()
        TestClient(main.app, base_url="https://sporlos.no").post("/forgot", data={"email": "eier@havna.example"})
        [(to, subject, body)] = SENT
        self.assertEqual(to, "eier@havna.example")
        self.assertEqual(subject, "Tilbakestill passordet ditt – Sporløs")
        self.assertEqual(
            re.sub(r"token=\S+", "token=TOKEN", body),
            "Hei,\n\nKlikk for å velge nytt passord (gyldig i 1 time):\nhttps://sporlos.no/reset?token=TOKEN\n\n"
            "Ba du ikke om dette, kan du se bort fra e-posten.\n\nSporløs")

    def test_the_account_page(self):
        html = self.c.get("/app").text
        for line in (
            "<title>Sporløs — mine nettsteder</title>",
            "<h1>Mine nettsteder</h1>",
            ", gratis og uten kort.</p>",
            "<b>Kom i gang på tre minutter</b>",
            "<h2 class=sec>Plan og forbruk</h2>",
            "Visninger denne måneden: ",
            "Priser eks. mva. Du velger kort, Vipps eller årlig faktura (2 måneder gratis) på neste side.",
            "<h2 class=sec>API-tilgang</h2>",
        ):
            with self.subTest(line=line):
                self.assertIn(line, html)


if __name__ == "__main__":
    unittest.main()
