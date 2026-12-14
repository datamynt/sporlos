"""Catalogue crawlers: browser-like robots that walk a site's deep pages, one per visitor.

Why this exists. On 14.12.2026 a crawler that runs JavaScript and presents as an
ordinary desktop Chrome on Windows was counted as real visitors on a shop: several
hundred "visitors" a day from China, the US and a long tail of other countries, each
requesting a DIFFERENT deep page once (the order page of one package after the other)
and then never coming back. It rotates through a pool of addresses, so every request
gets a new daily visitor hash and no single hash looks odd. The user-agent list, the
datacenter ASN list (app/datacenter.py) and the seconds-scale burst filter
(app/burst.py) cannot see it: each hit alone is a normal first page view, and the wave
is spread over a whole day.

The shape is only visible in a GROUP of visitors, so this rule works on groups, once a
day, when the day's numbers are closed (store.rollup_all), not at ingestion.

The rule (every number is an env-overridable default, see settings())
----------------------------------------------------------------------
A visitor (one hash on one UTC day) is COLD when it
  * has exactly one page view and at most 3 events in total,
  * came with no referrer and no utm parameter,
  * has no revenue event,
  * viewed a page that is not "/" and has a country.
A CELL is one site, one day, one country and one device + browser + OS combination.
A cell is a catalogue crawl when ALL of these hold:

  1. at least MIN_VISITORS (10) cold visitors in the cell;
  2. cold visitors are at least MIN_SHARE (50 %) of the cell's visitors;
  3. they are spread over many pages: distinct pages / cold visitors >= MIN_DIVERSITY (0.7);
  4. they are at least FACTOR (5) times the cell's usual number of ORDINARY visitors,
     i.e. not cold, as the median over the 14 days before (days without traffic count 0);
  5. the site has had visitors on at least MIN_HISTORY_DAYS (3) of those 14 days.

The cell's cold visitors are then moved out of `events` (and `event_items`) into
bot_daily as class "script", agent "catalogue", in one transaction. Everyone else in
the cell (a visitor with a referrer, a second page view, a purchase) stays.

Why a real spike is not caught
* a newsletter, ad or social campaign carries a referrer or utm parameters: not cold;
* a TV or podcast mention sends people to one page or to "/": not diverse (3), and "/" is
  never cold;
* a busy shop or news site whose Norwegian desktop visitors are mostly ordinary: the
  cold ones are not the majority (2) and not five times the usual crowd (4);
* a small site: fewer than 10 cold visitors in one cell never counts, however odd;
* a country the site normally has visitors from does not change the baseline: the baseline
  counts only ordinary visitors, so a crawler that has run for weeks cannot teach the
  rule that crawling is normal.
A real person who arrives with no referrer on a page nobody else opened that day, from a
cell that is otherwise a crawl, is moved with it. That is one stray visitor in a day
already dominated by a robot, and it is counted as a robot hit, not lost.

Anchoring. A day is only touched while it has no row in daily_rollups at all: the
nightly rollup (03:12) is the moment the day's numbers are fixed and the anchor job
(03:18) seals them on chain, so classification runs just before the rollup of the same
call and never after. A day with a rollup row (anchored or not yet) is left alone: the
events behind a sealed number are never changed, which keeps what the dashboard shows
equal to what was anchored.

Privacy. Nothing new is stored. The group query reads columns that already exist in
`events` and returns counts; the member query returns the daily visitor hashes of the
cold visitors, in memory, only to delete their rows. No IP, UA string or identifier is
read or written, and no table or column is added.
"""

from __future__ import annotations

import logging
import os
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app import store

log = logging.getLogger("sporlos")

AGENT = "catalogue"      # bot_daily.agent for what this module moves
BOT_CLASS = "script"     # same class as the burst filter: "Skript og verktøy"
BASELINE_DAYS = 14
_CHUNK = 500


# --- Settings ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Settings:
    min_visitors: int = 10
    min_share: float = 0.5
    min_diversity: float = 0.7
    factor: float = 5.0
    min_history_days: int = 3


def enabled() -> bool:
    """SPORLOS_CRAWLER_FILTER=0 turns the whole thing off. Read per call."""
    return os.environ.get("SPORLOS_CRAWLER_FILTER", "1").strip().lower() not in ("0", "false", "no")


def _env(name: str, default, cast):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return cast(raw)
    except ValueError:
        return default


def settings() -> Settings:
    """Thresholds, overridable from the environment (the repo carries the mechanism,
    the numbers can be tuned in .env without a release)."""
    d = Settings()
    return Settings(
        min_visitors=_env("SPORLOS_CRAWLER_MIN_VISITORS", d.min_visitors, int),
        min_share=_env("SPORLOS_CRAWLER_MIN_SHARE", d.min_share, float),
        min_diversity=_env("SPORLOS_CRAWLER_MIN_DIVERSITY", d.min_diversity, float),
        factor=_env("SPORLOS_CRAWLER_FACTOR", d.factor, float),
        min_history_days=_env("SPORLOS_CRAWLER_MIN_HISTORY_DAYS", d.min_history_days, int),
    )


# --- The rule, on plain data ------------------------------------------------------------

@dataclass(frozen=True)
class Cell:
    """One site, one UTC day, one country and device/browser/OS combination. Counts only."""
    site_id: int
    day: str
    country: str | None
    device: str | None
    browser: str | None
    os: str | None
    visitors: int   # distinct visitor hashes with a page view
    cold: int       # of those, cold visitors (see module doc)
    paths: int      # distinct pages the cold visitors viewed

    @property
    def key(self) -> tuple:
        return (self.site_id, self.country, self.device, self.browser, self.os)

    @property
    def ordinary(self) -> int:
        return self.visitors - self.cold


def _usual(history: list[int]) -> float:
    """Median of the ordinary-visitor counts over the baseline window. `history` holds
    one value per day that HAD traffic in this cell; the other days count as 0."""
    padded = (history + [0] * BASELINE_DAYS)[:BASELINE_DAYS] if len(history) < BASELINE_DAYS else history
    return float(statistics.median(padded))


def is_crawl(cell: Cell, usual_ordinary: float, cfg: Settings | None = None) -> bool:
    """Conditions 1-4 of the module doc for one cell and its baseline."""
    cfg = cfg or settings()
    if cell.cold < cfg.min_visitors:
        return False
    if cell.cold < cfg.min_share * cell.visitors:
        return False
    if cell.paths < cfg.min_diversity * cell.cold:
        return False
    return cell.cold >= cfg.factor * max(1.0, usual_ordinary)


def _day_before(day: str, n: int) -> str:
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=n)).strftime("%Y-%m-%d")


def evaluate(cells: list[Cell], days: list[str] | None = None, cfg: Settings | None = None) -> list[Cell]:
    """The cells that are catalogue crawls, among `cells` (any mix of sites and days; each
    day is judged against the BASELINE_DAYS before it, taken from the same list).

    `days`: judge only these days (the rest of the list is history). Default: every day.
    Cells are the product of one SQL query, so the history is exactly what the app has."""
    cfg = cfg or settings()
    ordinary: dict[tuple, dict[str, int]] = defaultdict(dict)    # cell key -> day -> ordinary
    active_days: dict[int, set[str]] = defaultdict(set)         # site -> days with visitors
    for c in cells:
        ordinary[c.key][c.day] = ordinary[c.key].get(c.day, 0) + c.ordinary
        if c.visitors:
            active_days[c.site_id].add(c.day)
    judged = set(days) if days is not None else {c.day for c in cells}
    out: list[Cell] = []
    for c in cells:
        if c.day not in judged or c.cold < cfg.min_visitors:
            continue
        window = {_day_before(c.day, i) for i in range(1, BASELINE_DAYS + 1)}
        if len(window & active_days[c.site_id]) < cfg.min_history_days:
            continue
        hist = [v for d, v in ordinary[c.key].items() if d in window]
        if is_crawl(c, _usual(hist), cfg):
            out.append(c)
    return out


# --- Database side ----------------------------------------------------------------------

def _day_expr(pg: bool | None = None) -> str:
    pg = store._USE_PG if pg is None else pg
    return "to_char(ts AT TIME ZONE 'UTC', 'YYYY-MM-DD')" if pg else "substr(ts, 1, 10)"


def _visitor_days_cte(where: str, pg: bool | None = None) -> str:
    """One row per (site, day, visitor hash): the facts the rule needs, plus `cold`.
    `where` is a predicate on `events` (the caller owns its parameters)."""
    return f"""
WITH v AS (
  SELECT site_id, {_day_expr(pg)} AS day, visitor_hash,
         MAX(country) AS country, MAX(device) AS device, MAX(browser) AS browser, MAX(os) AS os,
         SUM(CASE WHEN name = 'pageview' THEN 1 ELSE 0 END) AS pv,
         COUNT(*) AS ev,
         SUM(CASE WHEN referrer_src IS NOT NULL THEN 1 ELSE 0 END) AS refs,
         SUM(CASE WHEN utm_source IS NOT NULL OR utm_medium IS NOT NULL
                  OR utm_campaign IS NOT NULL THEN 1 ELSE 0 END) AS tagged,
         SUM(CASE WHEN revenue_cents IS NOT NULL THEN 1 ELSE 0 END) AS rev,
         MIN(CASE WHEN name = 'pageview' THEN path END) AS path
  FROM events WHERE {where}
  GROUP BY site_id, {_day_expr(pg)}, visitor_hash
), w AS (
  SELECT *, CASE WHEN pv = 1 AND ev <= 3 AND refs = 0 AND tagged = 0 AND rev = 0
                  AND country IS NOT NULL AND path <> '/' THEN 1 ELSE 0 END AS cold
  FROM v WHERE pv >= 1
)"""


def cells_sql(where: str, pg: bool | None = None) -> str:
    """The group query: one row per cell with its counts. Shared by the nightly pass and
    the dry-run script, so what is reported is what would be moved."""
    return _visitor_days_cte(where, pg) + """
SELECT site_id, day, country, device, browser, os,
       COUNT(*) AS visitors, SUM(cold) AS cold,
       COUNT(DISTINCT CASE WHEN cold = 1 THEN path END) AS paths
FROM w GROUP BY site_id, day, country, device, browser, os"""


def members_sql(where: str, pg: bool | None = None) -> str:
    """The cold visitors themselves (daily hash + cell), for the cells found to be crawls."""
    return _visitor_days_cte(where, pg) + """
SELECT visitor_hash, country, device, browser, os FROM w WHERE cold = 1"""


def cell_from_row(r) -> Cell:
    """A Cell from a row of cells_sql() (a dict-like database row)."""
    return Cell(int(r["site_id"]), str(r["day"])[:10], r["country"] or None, r["device"] or None,
                r["browser"] or None, r["os"] or None,
                int(r["visitors"] or 0), int(r["cold"] or 0), int(r["paths"] or 0))


def fetch_cells(site_id: int, first_day: str, last_day: str) -> list[Cell]:
    """Cells of one site for the days first_day..last_day inclusive (UTC)."""
    end = (datetime.strptime(last_day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    where = f"site_id = {store.P} AND ts >= {store.P} AND ts < {store.P}"
    with store._cursor() as cur:
        cur.execute(cells_sql(where), (site_id, f"{first_day} 00:00:00", f"{end} 00:00:00"))
        return [cell_from_row(r) for r in cur.fetchall()]


def day_is_open(cur, site_id: int, day: str) -> bool:
    """True while the day has no daily_rollups row (the numbers are not fixed yet)."""
    cur.execute(
        f"SELECT 1 AS x FROM daily_rollups WHERE site_id = {store.P} AND day = {store.P}",
        (site_id, day),
    )
    return cur.fetchone() is None


def find_for_day(site_id: int, day: str, cfg: Settings | None = None) -> list[Cell]:
    """The crawl cells of one site and day (read only; ignores whether the day is open)."""
    cells = fetch_cells(site_id, _day_before(day, BASELINE_DAYS), day)
    return evaluate(cells, days=[day], cfg=cfg)


def close_day(site_id: int, day: str, *, apply: bool = True, cfg: Settings | None = None) -> dict | None:
    """Move one day's catalogue crawlers to the robot count, if the day is still open.

    Returns None when the filter is off, the day is sealed or nothing matches, else
    {"site_id", "day", "visitors", "events", "cells": [(country, device, browser, os, n)]}.
    With apply=False nothing is written and the same numbers are reported. Idempotent: a
    second run finds nothing left in the cells it moved."""
    if not enabled():
        return None
    cfg = cfg or settings()
    with store._cursor() as cur:
        if not day_is_open(cur, site_id, day):
            return None
    found = find_for_day(site_id, day, cfg)
    if not found:
        return None
    keys = {c.key for c in found}
    d0 = datetime.strptime(day, "%Y-%m-%d")
    start, end = f"{day} 00:00:00", (d0 + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    where = f"site_id = {store.P} AND ts >= {store.P} AND ts < {store.P}"
    with store._cursor() as cur:
        # Re-check inside the transaction that deletes: a rollup row that appeared in the
        # meantime means the day was sealed, and then nothing is touched.
        if not day_is_open(cur, site_id, day):
            return None
        cur.execute(members_sql(where), (site_id, start, end))
        members = [r for r in cur.fetchall() if (site_id, r["country"], r["device"], r["browser"], r["os"]) in keys]
        if not members:
            return None
        per_cell: dict[tuple, int] = defaultdict(int)
        for r in members:
            per_cell[(r["country"], r["device"], r["browser"], r["os"])] += 1
        hashes = sorted({r["visitor_hash"] for r in members})
        moved = 0
        ids: list[int] = []
        for i in range(0, len(hashes), _CHUNK):
            chunk = hashes[i:i + _CHUNK]
            marks = ",".join([store.P] * len(chunk))
            cur.execute(
                f"SELECT id FROM events WHERE site_id = {store.P} AND ts >= {store.P} "
                f"AND ts < {store.P} AND visitor_hash IN ({marks})",
                [site_id, start, end, *chunk],
            )
            ids.extend(r["id"] for r in cur.fetchall())
        if apply and ids:
            for i in range(0, len(ids), _CHUNK):
                chunk = ids[i:i + _CHUNK]
                marks = ",".join([store.P] * len(chunk))
                cur.execute(f"DELETE FROM event_items WHERE event_id IN ({marks})", chunk)
                cur.execute(f"DELETE FROM events WHERE id IN ({marks})", chunk)
                moved += cur.rowcount
            if moved:
                cur.execute(
                    f"""INSERT INTO bot_daily (site_id, day, bot_class, agent, path, n)
                        VALUES ({store.P}, {store.P}, {store.P}, {store.P}, '', {store.P})
                        ON CONFLICT (site_id, day, bot_class, agent, path)
                        DO UPDATE SET n = bot_daily.n + excluded.n""",
                    (site_id, day, BOT_CLASS, AGENT, moved),
                )
        elif not apply:
            moved = len(ids)
    return {
        "site_id": site_id, "day": day, "visitors": len(hashes), "events": moved,
        "cells": sorted((*k, n) for k, n in per_cell.items()),
    }


def close_day_safely(site_id: int, day: str) -> dict | None:
    """close_day for the nightly job: a failure here must never stop the rollup."""
    try:
        res = close_day(site_id, day)
    except Exception:
        log.exception("crawlers: close_day failed for site %s day %s", site_id, day)
        return None
    if res:
        log.warning(
            "crawlers: moved %s events (%s visitors, %s cells) of site %s on %s to the robot count",
            res["events"], res["visitors"], len(res["cells"]), site_id, day,
        )
    return res
