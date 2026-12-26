"""The code customers paste, in a real Chrome: no early event is lost, none is counted twice.

Every combination of old code (`defer`) and new code (`async`), with and without the queue stub,
is loaded with the script arriving at once, late, and not at all. The page reports events at four
moments; a small local server stands in for the customer's site and for Sporløs, and counts what
arrives.

Needs Google Chrome or Chromium (CHROME=/path to choose one), and is skipped without it.

    .venv/bin/python3 -m unittest tests.test_snippet_browser -v < /dev/null
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from app.snippet import QUEUE_STUB, install_snippet
from tests.isolation import isolate_module

ROOT = Path(__file__).resolve().parent.parent
TRACKER = (ROOT / "tracker" / "sporlos.min.js").read_bytes()
CHROME = os.environ.get("CHROME") or next(
    (p for p in map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")) if p), None)
LATE = 1.2  # seconds the server holds the script back in the "late" runs

# What the page does. `call` skips the event when sporlos() does not exist, like most sites do.
PAGE = """<!doctype html><meta charset=utf-8><title>shop</title>
%(code)s
<script>
var T0 = performance.now(), dcl = 0;
function call(n, d) { if (window.sporlos) window.sporlos(n, d); }
call("inline", {revenue: 49.5, currency: "EUR"});
document.addEventListener("DOMContentLoaded", function () { dcl = performance.now() - T0; call("ready"); });
addEventListener("load", function () {
  call("loaded");
  setTimeout(function () {
    document.querySelector("button").click();
    setTimeout(function () { fetch("/done?dcl=" + Math.round(dcl) + location.search.replace("?", "&")); }, 250);
  }, 50);
});
</script>
<button data-sporlos-event="clicked">Buy</button>"""


class Site(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server_address[1]}"
        self.got: dict[str, list[dict]] = {}
        self.dcl: dict[str, int] = {}
        self.finished = threading.Event()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, kind: str, status: int = 200):
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        srv: Site = self.server
        if url.path == "/shop":
            attr, stub, speed = q["run"].split("-")
            code = install_snippet("SITE", f"{srv.base}/{speed}/{q['run']}")
            if attr == "defer":
                code = code.replace("<script async ", "<script defer ")
            if stub == "stub":
                code = QUEUE_STUB + "\n" + code
            self._send((PAGE % {"code": code}).encode(), "text/html; charset=utf-8")
        elif url.path.endswith("/sporlos.js"):
            speed = url.path.split("/")[1]
            if speed == "late":
                time.sleep(LATE)
            if speed == "gone":
                self._send(b"", "text/plain", 503)
            else:
                self._send(TRACKER, "application/javascript")
        elif url.path == "/done":
            srv.dcl[q["run"]] = int(q["dcl"])
            self._send(b"", "text/plain")
            srv.finished.set()
        else:
            self._send(b"", "text/plain", 404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["content-length"]))
        self.server.got.setdefault(self.path.split("/")[2], []).append(json.loads(body))
        self._send(b"", "text/plain", 204)


ATTRS, STUBS, SPEEDS = ("defer", "async"), ("stub", "plain"), ("fast", "late", "gone")


def setUpModule():
    isolate_module(own_db=False)


@unittest.skipUnless(CHROME, "no Chrome on this machine")
class SnippetInChromeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = site = Site()
        threading.Thread(target=site.serve_forever, daemon=True).start()
        profile = tempfile.TemporaryDirectory(prefix="sporlos_chrome_", ignore_cleanup_errors=True)
        cls.addClassCleanup(profile.cleanup)
        cls.addClassCleanup(site.shutdown)
        for run in (f"{a}-{s}-{v}" for a in ATTRS for s in STUBS for v in SPEEDS):
            site.finished.clear()
            chrome = subprocess.Popen(
                [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
                 "--disable-dev-shm-usage", f"--user-data-dir={profile.name}/{run}", f"{site.base}/shop?run={run}"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                if not site.finished.wait(60):
                    raise AssertionError(f"Chrome did not finish {run}")
            finally:
                chrome.terminate()
                chrome.wait(20)

    def names(self, attr, stub, speed) -> list[str]:
        return [e["n"] for e in self.site.got.get(f"{attr}-{stub}-{speed}", [])]

    def test_nothing_is_counted_twice(self):
        for attr in ATTRS:
            for stub in STUBS:
                for speed in ("fast", "late"):
                    with self.subTest(attr=attr, stub=stub, speed=speed):
                        got = Counter(self.names(attr, stub, speed))
                        self.assertEqual(got["pageview"], 1)
                        self.assertEqual({n: c for n, c in got.items() if c > 1}, {})

    def test_with_the_stub_every_event_arrives(self):
        for attr in ATTRS:
            for speed in ("fast", "late"):
                with self.subTest(attr=attr, speed=speed):
                    self.assertEqual(sorted(self.names(attr, "stub", speed)),
                                     ["clicked", "inline", "loaded", "pageview", "ready"])
                    inline = next(e for e in self.site.got[f"{attr}-stub-{speed}"] if e["n"] == "inline")
                    self.assertEqual((inline["rv"], inline["cur"]), (4950, "EUR"))

    def test_without_the_stub(self):
        """The old code has never kept a call made while the page is parsed. It does keep one made on
        DOMContentLoaded, which waits for `defer`. `async` does not promise that, hence the stub."""
        for speed in ("fast", "late"):
            with self.subTest(speed=speed):
                self.assertEqual(sorted(self.names("defer", "plain", speed)), ["clicked", "loaded", "pageview", "ready"])
                self.assertLessEqual({"clicked", "loaded", "pageview"}, set(self.names("async", "plain", speed)))
        self.assertNotIn("ready", self.names("async", "plain", "late"))

    def test_a_script_that_never_comes_sends_nothing_and_breaks_nothing(self):
        for attr in ATTRS:
            for stub in STUBS:
                self.assertEqual(self.names(attr, stub, "gone"), [])

    def test_a_slow_server_holds_up_the_old_code_but_not_the_new(self):
        for stub in STUBS:
            self.assertGreater(self.site.dcl[f"defer-{stub}-late"], LATE * 1000 * 0.8)
            self.assertLess(self.site.dcl[f"async-{stub}-late"], LATE * 1000 * 0.5)


if __name__ == "__main__":
    unittest.main()
