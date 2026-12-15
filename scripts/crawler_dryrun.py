#!/usr/bin/env python3
"""Dry run of the catalogue-crawler rule (app/crawlers.py) against a live database,
read only, counts only.

Two steps, because the production database is reached with psql over ssh and nothing
here may write to it:

    # 0. the thresholds come from the environment (the same SPORLOS_CRAWLER_* as .env);
    #    without them the script stops, like the filter itself
    #    (SPORLOS_CRAWLER_ON_SITES decides which sites `report` judges; --all-sites ignores it)
    set -a; . /path/to/the/crawler/env/file; set +a
    # 1. emit SELECT-only SQL (same group query the nightly pass runs: crawlers.cells_sql)
    .venv/bin/python3 scripts/crawler_dryrun.py sql --days 21 > /var/tmp/q.sql

    # 2. run it with psql (-At -F '|'), save the output, then evaluate the rule on it
    ... psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F '|' -f - < /var/tmp/q.sql > /var/tmp/out.txt
    .venv/bin/python3 scripts/crawler_dryrun.py report --days 21 [--site PUBLIC_ID] [--country Norway] /var/tmp/out.txt

`report` prints, per site and day, the visitors the rule WOULD reclassify, and whether
the day is sealed (has a daily_rollups row, so the nightly pass would leave it alone).
Sites are shown by numeric id; the optional --site PUBLIC_ID adds a per-day table for
that one site (visitors before, reclassified, and the visitors of --country before and
after). The query returns cell counts only: no visitor hash, no per-visitor row.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.pop("DATABASE_URL", None)  # never open a connection from here

from app import crawlers  # noqa: E402


def _days(n: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def build_sql(n_days: int) -> str:
    """SELECT-only statements: site ids, which days have a rollup (and an anchor), and the
    cells for the judged days plus the baseline window before them."""
    cfg = crawlers.settings()
    if cfg is None:
        raise SystemExit("crawler_dryrun: the SPORLOS_CRAWLER_* thresholds are not set in the environment")
    first = (datetime.now(timezone.utc).date() - timedelta(days=n_days - 1 + crawlers.HISTORY_DAYS)).isoformat()
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    where = f"ts >= '{first} 00:00:00+00' AND ts < '{tomorrow} 00:00:00+00'"
    judged_from = _days(n_days)[0]
    return (
        "SELECT 'S', id, public_id FROM sites;\n"
        "SELECT 'R', site_id, day, CASE WHEN txid IS NOT NULL THEN 1 ELSE 0 END "
        f"FROM daily_rollups WHERE day >= '{judged_from}';\n"
        f"SELECT 'C', t.* FROM ({crawlers.cells_sql(where, crawlers.load_events(), pg=True)}) t;\n"
    )


def parse(lines) -> tuple[dict[int, str], dict[tuple[int, str], bool], list[crawlers.Cell]]:
    public: dict[int, str] = {}
    rollups: dict[tuple[int, str], bool] = {}
    cells: list[crawlers.Cell] = []
    for line in lines:
        f = line.rstrip("\n").split("|")
        if f[0] == "S":
            public[int(f[1])] = f[2]
        elif f[0] == "R":
            rollups[(int(f[1]), f[2][:10])] = f[3] == "1"
        elif f[0] == "C" and len(f) >= 10:
            cells.append(crawlers.Cell(int(f[1]), f[2][:10], f[3] or None, f[4] or None, f[5] or None,
                                       f[6] or None, int(f[7] or 0), int(f[8] or 0), int(f[9] or 0)))
    return public, rollups, cells


def report(lines, n_days: int, site: str | None, country: str, explain: bool = False,
           all_sites: bool = False) -> None:
    """By default only the sites listed in SPORLOS_CRAWLER_ON_SITES are judged, exactly as
    the nightly pass would; all_sites=True judges every site (to see what opting in would do)."""
    public, rollups, cells = parse(lines)
    days = _days(n_days)
    if crawlers.settings() is None:
        raise SystemExit("crawler_dryrun: the SPORLOS_CRAWLER_* thresholds are not set in the environment")
    opted = crawlers.on_sites()
    judged_sites = {i for i, p in public.items() if all_sites or p in opted}
    found = crawlers.evaluate([c for c in cells if c.site_id in judged_sites], days=days)
    print(f"judged sites: {'ALL (--all-sites)' if all_sites else str(len(judged_sites)) + ' opted in via SPORLOS_CRAWLER_ON_SITES'}")
    moved: dict[tuple[int, str], int] = defaultdict(int)
    moved_country: dict[tuple[int, str, str], int] = defaultdict(int)
    for c in found:
        moved[(c.site_id, c.day)] += c.cold
        moved_country[(c.site_id, c.day, c.country or "")] += c.cold
    visitors: dict[tuple[int, str], int] = defaultdict(int)
    by_country: dict[tuple[int, str, str], int] = defaultdict(int)
    for c in cells:
        if c.day in days:
            visitors[(c.site_id, c.day)] += c.visitors
            by_country[(c.site_id, c.day, c.country or "")] += c.visitors

    print(f"== per site, last {n_days} days (UTC)")
    print("site_id | visitors | would reclassify | of which on sealed days | days hit")
    for sid in sorted({k[0] for k in visitors}):
        tot = sum(v for (s, _d), v in visitors.items() if s == sid)
        hit = {d: m for (s, d), m in moved.items() if s == sid}
        sealed = sum(m for d, m in hit.items() if (sid, d) in rollups)
        print(f"{sid:>7} | {tot:>8} | {sum(hit.values()):>16} | {sealed:>23} | {len(hit)}")

    if explain:
        print("\n== every (site, day, cell) the rule would move")
        print("site | day | state | country | cell | visitors in cell | cold | cold share | pages per cold")
        for c in sorted(found, key=lambda c: (c.site_id, c.day, -c.cold)):
            st = "open" if (c.site_id, c.day) not in rollups else ("anchored" if rollups[(c.site_id, c.day)] else "rollup")
            print(f"{c.site_id} | {c.day} | {st} | {c.country} | {c.device}/{c.browser}/{c.os} | "
                  f"{c.visitors} | {c.cold} | {c.cold / c.visitors:.0%} | {c.paths / c.cold:.2f}")

    if site:
        sid = next((i for i, p in public.items() if p == site), None)
        if sid is None:
            print(f"no site with public_id {site}")
            return
        print(f"\n== site {sid}: per day ({country} = the home market to check)")
        print("day        | visitors | reclassified | sealed | "
              f"{country} before | {country} after | countries moved")
        for d in days:
            v = visitors.get((sid, d), 0)
            m = moved.get((sid, d), 0)
            n_before = by_country.get((sid, d, country), 0)
            n_after = n_before - moved_country.get((sid, d, country), 0)
            where = sorted((c.country or "?", c.cold) for c in found if c.site_id == sid and c.day == d)
            agg: dict[str, int] = defaultdict(int)
            for k, n in where:
                agg[k] += n
            state = "no (open)" if (sid, d) not in rollups else ("anchored" if rollups[(sid, d)] else "rollup, not anchored")
            print(f"{d} | {v:>8} | {m:>12} | {state:<9} | {n_before:>13} | {n_after:>12} | "
                  + ", ".join(f"{k} {n}" for k, n in sorted(agg.items(), key=lambda kv: -kv[1])))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("sql", "report"))
    ap.add_argument("file", nargs="?", help="psql output (report mode); default stdin")
    ap.add_argument("--days", type=int, default=21)
    ap.add_argument("--site", help="public_id: add a per-day table for this site")
    ap.add_argument("--country", default="Norway")
    ap.add_argument("--explain", action="store_true", help="list every cell the rule would move")
    ap.add_argument("--all-sites", action="store_true",
                    help="judge every site, not only those in SPORLOS_CRAWLER_ON_SITES")
    a = ap.parse_args()
    if a.mode == "sql":
        sys.stdout.write(build_sql(a.days))
        return 0
    lines = open(a.file).readlines() if a.file else sys.stdin.readlines()
    report(lines, a.days, a.site, a.country, a.explain, a.all_sites)
    return 0


if __name__ == "__main__":
    sys.exit(main())
