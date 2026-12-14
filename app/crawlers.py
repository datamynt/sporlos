"""Catalogue crawlers: browser-like robots that walk a site's deep pages, one per visitor.

Why this exists. On 14.12.2026 a crawler that runs JavaScript and presents as an
ordinary desktop browser was counted as real visitors on a shop: hundreds of "visitors"
a day from a few countries, each requesting a DIFFERENT deep page once and never coming
back. It rotates through a pool of addresses, so every request gets a new daily visitor
hash and no single hash looks odd. The user-agent list, the datacenter ASN list
(app/datacenter.py) and the seconds-scale burst filter (app/burst.py) cannot see it: each
hit alone is a normal first page view, and the wave is spread over a whole day.

The shape is only visible in a GROUP of visitors, so this works on groups, once a day,
when the day's numbers are closed (store.rollup_all), not at ingestion.

What it does
------------
A visitor (one hash on one UTC day) is COLD when it came with no referrer and no utm
parameter, viewed exactly one page (not the home page), has a country, and did nothing
else: its only other events are page-load events that nearly every cold visitor of the
same group also fires. It is never cold when it has a revenue event, any event_items
row, an event that is rare in its group, or an event or page that is one of the site's
goals or a funnel step after the first.

A CELL is one site, one day, one country and one device + browser + OS combination. A
cell is a catalogue crawl when its cold visitors
  * are a crowd, and a bigger one when the cell has no usable history of its own;
  * are most of the cell's visitors, and spread over many different pages;
  * are a spike against the cell's OWN history of cold visitors and of ordinary visitors
    (the median over the days before on which the cell had visitors), not just against
    its ordinary visitors;
and the site is old enough to have a history, and the country is not one that carries the
site's ordinary audience. The cell's cold visitors are then moved out of `events` into
bot_daily as class "script", agent "catalogue", in one transaction. Everyone else in the
cell stays.

The numbers are NOT in this file. Like the sign-up guard they live in the environment
(.env, see .env.example): without all of them set the filter is off. Nothing public tells
a crawler's author how many visitors, or how many different pages, stay under the line.

Days it touches
---------------
Only COMPLETED days (before today, UTC) that have no row in daily_rollups at all. The
nightly rollup is the moment a day's numbers are fixed and the anchor job seals them, so
the pass runs inside store.rollup_all just before compute_rollup of the same day, under
the same per-(site, day) lock (store.lock_day), and never afterwards: a day with a rollup
row, anchored or not, is left alone, so what the dashboard shows stays equal to what was
anchored. A rollup written early by hand therefore switches the filter off for that day.

What it cannot see (known limits)
---------------------------------
* A crawler under the floor of a cell, or one that sends two pages per visitor, is
  never moved. Because it is then not flagged, it also stays in the baselines, and a
  long-running one of that kind raises the bar for itself. Days the rule DID flag are left
  out of every later baseline, which keeps a flagged crawler from teaching the rule that
  crawling is normal, but this only works for what was flagged.
* Waves spread so thin over countries and browser combinations that no cell has a crowd.
* A crawler in a country that carries the site's ordinary audience.

Privacy. Nothing new is stored: no table, column or identifier. The group query reads
columns that already exist in `events` and returns counts; the member query returns
event ids and the daily visitor hashes of the cold visitors, in memory, only to delete
their rows and count them. No IP, UA string or fingerprint is read or written.
"""

from __future__ import annotations

import logging
import os
import statistics
from collections import defaultdict
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone

from app import store

log = logging.getLogger("sporlos")

AGENT = "catalogue"      # bot_daily.agent for what this module moves
BOT_CLASS = "script"     # same class as the burst filter: "Skript og verktøy"
BASELINE_DAYS = 14       # how far back the baselines look
HISTORY_DAYS = 2 * BASELINE_DAYS  # fetched, so the baseline days can be judged themselves
_CHUNK = 500


# --- Settings ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Settings:
    """All thresholds. No defaults on purpose: they come from the environment."""
    min_cold: int           # floor for a cell that has history of its own
    min_cold_new: int       # higher floor for a cell without usable history
    min_share: float        # cold / visitors of the cell
    min_diversity: float    # distinct pages / cold
    factor: float           # x the cell's usual number of cold visitors
    ordinary_factor: float  # x the cell's usual number of ordinary visitors
    min_site_days: int      # days with traffic on the site among the baseline days
    min_cell_days: int      # days with traffic in the cell for its history to count as usable
    home_share: float       # a country with at least this share of the site's ordinary visitors is exempt
    load_share: float       # an event carried by at least this share of a group is a page-load event


_ENV = {
    "min_cold": ("SPORLOS_CRAWLER_MIN_COLD", int),
    "min_cold_new": ("SPORLOS_CRAWLER_MIN_COLD_NEW", int),
    "min_share": ("SPORLOS_CRAWLER_MIN_SHARE", float),
    "min_diversity": ("SPORLOS_CRAWLER_MIN_DIVERSITY", float),
    "factor": ("SPORLOS_CRAWLER_FACTOR", float),
    "ordinary_factor": ("SPORLOS_CRAWLER_ORDINARY_FACTOR", float),
    "min_site_days": ("SPORLOS_CRAWLER_MIN_SITE_DAYS", int),
    "min_cell_days": ("SPORLOS_CRAWLER_MIN_CELL_DAYS", int),
    "home_share": ("SPORLOS_CRAWLER_HOME_SHARE", float),
    "load_share": ("SPORLOS_CRAWLER_LOAD_SHARE", float),
}


def settings() -> Settings | None:
    """The thresholds from the environment, or None when any of them is missing or not a
    number (then the filter does nothing). Read per call."""
    vals = {}
    for f in fields(Settings):
        name, cast = _ENV[f.name]
        raw = os.environ.get(name, "").strip()
        if not raw:
            return None
        try:
            vals[f.name] = cast(raw)
        except ValueError:
            return None
    s = Settings(**vals)
    if not (0 < s.load_share <= 1) or s.min_cold < 1:
        return None
    return s


def enabled() -> bool:
    """SPORLOS_CRAWLER_FILTER=0 turns it off for every site; no thresholds also means off."""
    off = os.environ.get("SPORLOS_CRAWLER_FILTER", "1").strip().lower() in ("0", "false", "no")
    return not off and settings() is not None


def site_exempt(site_id: int) -> bool:
    """SPORLOS_CRAWLER_OFF_SITES=<public_id>,<public_id>: sites the filter skips. A site's
    public_id already exists, so this needs no schema change."""
    raw = os.environ.get("SPORLOS_CRAWLER_OFF_SITES", "")
    ids = {x.strip() for x in raw.split(",") if x.strip()}
    if not ids:
        return False
    with store._cursor() as cur:
        cur.execute(f"SELECT public_id FROM sites WHERE id = {store.P}", (site_id,))
        row = cur.fetchone()
    return bool(row) and row["public_id"] in ids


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


def _day_before(day: str, n: int) -> str:
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=n)).strftime("%Y-%m-%d")


def _median(values: list[int]) -> float:
    return float(statistics.median(values)) if values else 0.0


def evaluate(cells: list[Cell], days: list[str] | None = None, cfg: Settings | None = None) -> list[Cell]:
    """The cells that are catalogue crawls, among `cells` (any mix of sites and days).

    The days are walked in order and each is judged against the BASELINE_DAYS before it,
    taken from the same list, WITHOUT the cell-days this very function flagged earlier:
    a crawler already recognised never becomes "the usual". `days`: return only the
    flags of these days (the rest of the list is history). Default: every day."""
    cfg = cfg or settings()
    if cfg is None:
        return []
    series: dict[tuple, dict[str, Cell]] = defaultdict(dict)
    site_days: dict[int, set[str]] = defaultdict(set)
    by_day: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        series[c.key][c.day] = c
        by_day[c.day].append(c)
        if c.visitors:
            site_days[c.site_id].add(c.day)
    judged = set(days) if days is not None else None
    flagged: set[tuple] = set()          # (cell key, day)
    out: list[Cell] = []
    for day in sorted(by_day):
        window = [_day_before(day, i) for i in range(1, BASELINE_DAYS + 1)]
        home_cache: dict[int, set] = {}
        for c in by_day[day]:
            if c.cold < cfg.min_cold or not c.country:
                continue
            if len(site_days[c.site_id] & set(window)) < cfg.min_site_days:
                continue
            if c.site_id not in home_cache:
                home_cache[c.site_id] = _home_countries(c.site_id, window, series, flagged, cfg)
            if c.country in home_cache[c.site_id]:
                continue
            slots = [w for w in window if (c.key, w) not in flagged]
            present = [series[c.key][w] for w in slots if w in series[c.key] and series[c.key][w].visitors]
            usable = len(present) >= cfg.min_cell_days
            floor = cfg.min_cold if usable else cfg.min_cold_new
            usual_cold = _median([x.cold for x in present])
            usual_ord = _median([x.ordinary for x in present])
            need = max(float(floor), cfg.factor * usual_cold, cfg.ordinary_factor * usual_ord)
            if (c.cold >= need and c.cold >= cfg.min_share * c.visitors
                    and c.paths >= cfg.min_diversity * c.cold):
                flagged.add((c.key, day))
                if judged is None or day in judged:
                    out.append(c)
    return out


def _home_countries(site_id: int, window: list[str], series: dict, flagged: set, cfg: Settings) -> set:
    """Countries that carry the site's ordinary audience over the window: those whose
    share of the site's ordinary (non-cold) visitors is at least home_share. Cells already
    flagged as a crawl count for nothing, so a crawler's own two-page visitors cannot make
    its country look like a home market."""
    per_country: dict[str | None, int] = defaultdict(int)
    for key, by_d in series.items():
        if key[0] != site_id:
            continue
        for w in window:
            c = by_d.get(w)
            if c is not None and (key, w) not in flagged:
                per_country[c.country] += c.ordinary
    total = sum(per_country.values())
    if total <= 0:
        return set()
    return {k for k, v in per_country.items() if k and v >= cfg.home_share * total}


# --- Database side ----------------------------------------------------------------------

def _day_expr(pg: bool | None = None) -> str:
    pg = store._USE_PG if pg is None else pg
    return "to_char(ts AT TIME ZONE 'UTC', 'YYYY-MM-DD')" if pg else "substr(ts, 1, 10)"


def _facts_cte(where: str, load_share: float, pg: bool | None = None) -> str:
    """The CTEs shared by the group query and the member query. `where` is a predicate on
    `events` (the caller owns its parameters; it appears once). `cold` has one row per
    (site, day, visitor hash) that is a cold visitor."""
    pg = store._USE_PG if pg is None else pg
    rest = "substr(f.steps, strpos(f.steps, '}'))" if pg else "substr(f.steps, instr(f.steps, '}'))"
    find = "strpos" if pg else "instr"
    return f"""
WITH ev AS (
  SELECT id, site_id, {_day_expr(pg)} AS day, visitor_hash, name, path, referrer_src,
         COALESCE(country, '') AS country, COALESCE(device, '') AS device,
         COALESCE(browser, '') AS browser, COALESCE(os, '') AS os,
         utm_source, utm_medium, utm_campaign, revenue_cents,
         CASE WHEN EXISTS (SELECT 1 FROM event_items i WHERE i.event_id = events.id)
              THEN 1 ELSE 0 END AS items,
         CASE WHEN EXISTS (SELECT 1 FROM goals g WHERE g.site_id = events.site_id AND (
                    (g.match_type = 'event' AND events.name <> 'pageview' AND g.match_value = events.name)
                 OR (g.match_type = 'path' AND events.name = 'pageview' AND g.match_value = events.path)))
                OR EXISTS (SELECT 1 FROM funnels f WHERE f.site_id = events.site_id AND (
                    (events.name <> 'pageview'
                       AND {find}({rest}, '"type": "event", "value": "' || events.name || '"') > 0)
                 OR (events.name = 'pageview'
                       AND {find}({rest}, '"type": "path", "value": "' || events.path || '"') > 0)))
              THEN 1 ELSE 0 END AS prot
  FROM events WHERE {where}
), v AS (
  SELECT site_id, day, visitor_hash,
         MAX(country) AS country, MAX(device) AS device, MAX(browser) AS browser, MAX(os) AS os,
         SUM(CASE WHEN name = 'pageview' THEN 1 ELSE 0 END) AS pv,
         COUNT(*) AS evn,
         SUM(CASE WHEN referrer_src IS NOT NULL THEN 1 ELSE 0 END) AS refs,
         SUM(CASE WHEN utm_source IS NOT NULL OR utm_medium IS NOT NULL
                  OR utm_campaign IS NOT NULL THEN 1 ELSE 0 END) AS tagged,
         SUM(CASE WHEN revenue_cents IS NOT NULL THEN 1 ELSE 0 END) AS rev,
         SUM(items) AS items, SUM(prot) AS prot,
         MIN(CASE WHEN name = 'pageview' THEN path END) AS path
  FROM ev GROUP BY site_id, day, visitor_hash
), cand AS (
  SELECT * FROM v WHERE pv = 1 AND evn <= 3 AND refs = 0 AND tagged = 0 AND rev = 0
                    AND items = 0 AND prot = 0 AND country <> '' AND path <> '/'
), vn AS (
  SELECT DISTINCT site_id, day, visitor_hash, name FROM ev WHERE name <> 'pageview'
), cc AS (
  SELECT site_id, day, country, device, browser, os, COUNT(*) AS n
  FROM cand GROUP BY site_id, day, country, device, browser, os
), cn AS (
  SELECT c.site_id, c.day, c.country, c.device, c.browser, c.os, vn.name, COUNT(*) AS n
  FROM cand c JOIN vn ON vn.site_id = c.site_id AND vn.day = c.day AND vn.visitor_hash = c.visitor_hash
  GROUP BY c.site_id, c.day, c.country, c.device, c.browser, c.os, vn.name
), ld AS (
  SELECT cn.* FROM cn JOIN cc ON cc.site_id = cn.site_id AND cc.day = cn.day AND cc.country = cn.country
    AND cc.device = cn.device AND cc.browser = cn.browser AND cc.os = cn.os
  WHERE cn.n >= {float(load_share)!r} * cc.n
), cold AS (
  SELECT c.* FROM cand c WHERE NOT EXISTS (
    SELECT 1 FROM vn WHERE vn.site_id = c.site_id AND vn.day = c.day AND vn.visitor_hash = c.visitor_hash
      AND NOT EXISTS (SELECT 1 FROM ld WHERE ld.site_id = c.site_id AND ld.day = c.day
        AND ld.country = c.country AND ld.device = c.device AND ld.browser = c.browser
        AND ld.os = c.os AND ld.name = vn.name))
)"""


def cells_sql(where: str, load_share: float, pg: bool | None = None) -> str:
    """The group query: one row per cell with its counts. Shared by the nightly pass and
    the dry-run script, so what is reported is what would be moved."""
    return _facts_cte(where, load_share, pg) + """
SELECT v.site_id, v.day, v.country, v.device, v.browser, v.os,
       COUNT(*) AS visitors,
       SUM(CASE WHEN cold.visitor_hash IS NOT NULL THEN 1 ELSE 0 END) AS cold,
       COUNT(DISTINCT cold.path) AS paths
FROM v LEFT JOIN cold ON cold.site_id = v.site_id AND cold.day = v.day AND cold.visitor_hash = v.visitor_hash
WHERE v.pv >= 1
GROUP BY v.site_id, v.day, v.country, v.device, v.browser, v.os"""


def members_sql(where: str, load_share: float, pg: bool | None = None) -> str:
    """Every event of every cold visitor (id, daily hash, page, cell): one statement, so
    what is counted and what is deleted come from the same snapshot."""
    return _facts_cte(where, load_share, pg) + """
SELECT ev.id AS id, c.visitor_hash AS visitor_hash, c.path AS path,
       c.country AS country, c.device AS device, c.browser AS browser, c.os AS os
FROM ev JOIN cold c ON c.site_id = ev.site_id AND c.day = ev.day AND c.visitor_hash = ev.visitor_hash"""


def cell_from_row(r) -> Cell:
    """A Cell from a row of cells_sql() (a dict-like database row)."""
    return Cell(int(r["site_id"]), str(r["day"])[:10], r["country"] or None, r["device"] or None,
                r["browser"] or None, r["os"] or None,
                int(r["visitors"] or 0), int(r["cold"] or 0), int(r["paths"] or 0))


def _window(first_day: str, last_day: str) -> tuple[str, str]:
    end = (datetime.strptime(last_day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    return f"{first_day} 00:00:00", f"{end} 00:00:00"


_WHERE = f"site_id = {store.P} AND ts >= {store.P} AND ts < {store.P}"


def fetch_cells(site_id: int, first_day: str, last_day: str, cfg: Settings | None = None, cur=None) -> list[Cell]:
    """Cells of one site for the days first_day..last_day inclusive (UTC)."""
    cfg = cfg or settings()
    start, end = _window(first_day, last_day)
    sql = cells_sql(_WHERE, cfg.load_share)

    def run(c):
        c.execute(sql, (site_id, start, end))
        return [cell_from_row(r) for r in c.fetchall()]

    if cur is not None:
        return run(cur)
    with store._cursor() as c:
        return run(c)


def day_is_open(cur, site_id: int, day: str) -> bool:
    """True while the day has no daily_rollups row (the numbers are not fixed yet)."""
    cur.execute(
        f"SELECT 1 AS x FROM daily_rollups WHERE site_id = {store.P} AND day = {store.P}",
        (site_id, day),
    )
    return cur.fetchone() is None


def completed(day: str) -> bool:
    """True for a UTC day that is over. A partial day is never judged."""
    return day < datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _after_lock() -> None:
    """Test hook: runs after the day's lock is taken and the day is known to be open."""


def close_day(site_id: int, day: str, *, apply: bool = True, cfg: Settings | None = None) -> dict | None:
    """Move one completed day's catalogue crawlers to the robot count, if the day is open.

    Returns None when the filter is off, the site is exempt, the day is not over, the day
    already has a rollup row or nothing matches; else
    {"site_id", "day", "visitors", "events", "cells": [{country, device, browser, os,
    visitors, hits, pages}]}. With apply=False nothing is written and the same numbers are
    reported. Idempotent: a second run finds nothing left in the cells it moved.

    The check, the judgement and the delete run in ONE transaction that holds the day's
    lock, which compute_rollup takes too: the rollup either runs entirely before (and the
    day is left alone) or entirely after (and sees the clean day)."""
    cfg = cfg or settings()
    if cfg is None or not enabled() or not completed(day) or site_exempt(site_id):
        return None
    start, end = _window(day, day)
    with store._cursor() as cur:
        store.lock_day(cur, site_id, day)
        if not day_is_open(cur, site_id, day):
            return None
        _after_lock()
        cells = fetch_cells(site_id, _day_before(day, HISTORY_DAYS), day, cfg, cur)
        found = evaluate(cells, days=[day], cfg=cfg)
        if not found:
            return None
        keys = {c.key for c in found}
        cur.execute(members_sql(_WHERE, cfg.load_share), (site_id, start, end))
        rows = [r for r in cur.fetchall()
                if (site_id, r["country"] or None, r["device"] or None, r["browser"] or None, r["os"] or None) in keys]
        if not rows:
            return None
        per_cell: dict[tuple, dict] = {}
        for r in rows:
            k = (r["country"], r["device"], r["browser"], r["os"])
            d = per_cell.setdefault(k, {"hashes": set(), "pages": set(), "hits": 0})
            d["hashes"].add(r["visitor_hash"])
            d["pages"].add(r["path"])
            d["hits"] += 1
        ids = [r["id"] for r in rows]
        moved = len(ids)
        if apply:
            moved = 0
            for i in range(0, len(ids), _CHUNK):
                chunk = ids[i:i + _CHUNK]
                marks = ",".join([store.P] * len(chunk))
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
    return {
        "site_id": site_id, "day": day,
        "visitors": sum(len(d["hashes"]) for d in per_cell.values()), "events": moved,
        "cells": [
            {"country": k[0], "device": k[1], "browser": k[2], "os": k[3],
             "visitors": len(d["hashes"]), "hits": d["hits"], "pages": len(d["pages"])}
            for k, d in sorted(per_cell.items(), key=lambda kv: -len(kv[1]["hashes"]))
        ],
    }


def report_lines(res: dict) -> list[str]:
    """One line per moved cell: what the owner reads later in the cron log. Counts and the
    coarse categories already stored per event; never a hash or a page."""
    return [
        "crawlers: moved site={site} day={day} country={country} cell={device}/{browser}/{os} "
        "visitors={visitors} hits={hits} pages={pages}".format(
            site=res["site_id"], day=res["day"], country=c["country"], device=c["device"],
            browser=c["browser"], os=c["os"], visitors=c["visitors"], hits=c["hits"], pages=c["pages"],
        )
        for c in res["cells"]
    ]


def close_day_safely(site_id: int, day: str, report: list[str] | None = None) -> dict | None:
    """close_day for the nightly job: a failure here must never stop the rollup. The
    lines of what was moved go to `report` when given, else to the log."""
    try:
        res = close_day(site_id, day)
    except Exception as exc:
        log.exception("crawlers: close_day failed for site %s day %s", site_id, day)
        if report is not None:     # so a day sealed unfiltered after an error is visible in the cron log
            report.append(f"crawlers: FAILED site={site_id} day={day} error={type(exc).__name__}")
        return None
    if res:
        lines = report_lines(res)
        if report is not None:
            report.extend(lines)     # the caller prints them (manage rollup -> the cron log)
        else:
            for line in lines:
                log.warning(line)
    return res
