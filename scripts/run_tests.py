#!/usr/bin/env python3
"""Run the whole test suite. There is no CI, so this is the one command to run before a PR:

    .venv/bin/python3 scripts/run_tests.py            # both passes below
    .venv/bin/python3 scripts/run_tests.py --per-file # only the first pass
    .venv/bin/python3 scripts/run_tests.py --single   # only the second pass

Pass 1, one process per tests/test_*.py file. This is what each file documents ("run ONE
FILE PER PROCESS": the storage backend is chosen at import) and the reference result.
Pass 2, every file in ONE process (`unittest discover -s tests`). It proves the files do not
leak state into each other (module patches, the shared SQLite file, env vars, caches).

Needs no database or network. Set SPORLOS_TEST_PG to a throwaway Postgres to run the
PG-only tests as well (see tests/test_pg_pool.py). Exits non-zero if any pass fails.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 600  # seconds per process


def _run(args: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, "-m", "unittest", *args], cwd=ROOT,
                           capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {TIMEOUT}s"
    return p.returncode, p.stderr + p.stdout


def _summary(out: str) -> str:
    ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
    tail = re.findall(r"^(OK.*|FAILED.*)$", out, re.M)
    return f"{ran[-1] if ran else '?'} tests, {tail[-1] if tail else 'no result line'}"


def per_file() -> bool:
    print("== pass 1: one process per test file")
    bad = 0
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        t0 = time.time()
        code, out = _run([f"tests.{path.stem}"])
        status = "ok  " if code == 0 else "FAIL"
        print(f"  {status} {path.stem:34s} {_summary(out)} ({time.time() - t0:.1f}s)")
        if code != 0:
            bad += 1
            print("\n".join("      " + ln for ln in out.splitlines()[-25:]))
    print(f"   -> {bad} file(s) failing")
    return bad == 0


def single() -> bool:
    print("== pass 2: every file in one process")
    code, out = _run(["discover", "-s", "tests"])
    print("  " + _summary(out))
    if code != 0:
        print("\n".join(ln for ln in out.splitlines() if re.match(r"^(ERROR|FAIL):", ln)))
    return code == 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--per-file", action="store_true", help="only pass 1")
    g.add_argument("--single", action="store_true", help="only pass 2")
    a = ap.parse_args()
    ok = True
    if not a.single:
        ok = per_file() and ok
    if not a.per_file:
        ok = single() and ok
    print("ALL GREEN" if ok else "FAILURES (see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
