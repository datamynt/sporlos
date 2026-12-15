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
else: at most two further events, each a page-load event THE OWNER HAS LISTED for that
site (SPORLOS_CRAWLER_LOAD_EVENTS; default none, so a cold visitor has a page view and
nothing else). Event names are never guessed from the data: an event most visitors of a
group fire may be a conversion (an RSVP, a purchase on a thank-you page), and timing
cannot tell the two apart (both fire in the same second as the page view). A visitor is
never cold when it has a revenue event, any event_items row, or an event or page that is
one of the site's goals or a funnel step after the first (funnel steps are parsed from
their JSON, so non-ASCII names match).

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
(.env, see .env.example): without all of them set (and valid) the filter is off. Nothing public tells
a crawler's author how many visitors, or how many different pages, stay under the line.

Days it touches
---------------
Only COMPLETED days (before today, UTC) that have no row in daily_rollups at all. The
nightly rollup is the moment a day's numbers are fixed and the anchor job seals them, so
the pass runs inside store.rollup_all just before compute_rollup of the same day, under
the same per-(site, day) lock (store.lock_day), and never afterwards: a day with a rollup
row, anchored or not, is left alone, so what the dashboard shows stays equal to what was
anchored. A rollup written early by hand therefore switches the filter off for that day.

Opt-in
------
The filter runs only for sites whose public id is listed in SPORLOS_CRAWLER_ON_SITES
(empty or unset: it runs nowhere). The rule cannot tell a catalogue walk from a crowd
that was sent per-recipient links with no utm: a personalised mail, SMS or QR code to a
country that is not the site's home market, a podcast with per-listener codes heard
abroad, a periodic newsletter to a foreign audience (the baseline is a median, so a
weekly spike is a spike every week), or domestic mail on a site whose audience is spread
so evenly that no country counts as home. Those people look exactly like the crawler.
A site owner therefore chooses the filter knowingly, for a site where that cannot happen.

What it cannot see (known limits)
---------------------------------
* A crawler under the floor of a cell, or one that sends two pages per visitor, is
  never moved. Because it is then not flagged, it also stays in the baselines, and a
  long-running one of that kind raises the bar for itself. Days the rule DID flag are left
  out of every later baseline, which keeps a flagged crawler from teaching the rule that
  crawling is normal, but this only works for what was flagged.
* Waves spread so thin over countries and browser combinations that no cell has a crowd.
* A crawler in a country that carries the site's ordinary audience.
* A crawler whose visitors fire an event the owner has not listed as a page-load event:
  they are not cold, so nothing is moved (the safe side).

Privacy. Nothing new is stored: no table, column or identifier. The group query reads
columns that already exist in `events` and returns counts; the member query returns
event ids and the daily visitor hashes of the cold visitors, in memory, only to delete
their rows and count them. No IP, UA string or fingerprint is read or written.
"""

from __future__ import annotations

import logging
import math
import os
import re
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
PASS_TIMEOUT_MS = 60_000    # statement timeout of one site-day pass (Postgres)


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


_ENV = {
    "min_cold": "SPORLOS_CRAWLER_MIN_COLD",
    "min_cold_new": "SPORLOS_CRAWLER_MIN_COLD_NEW",
    "min_share": "SPORLOS_CRAWLER_MIN_SHARE",
    "min_diversity": "SPORLOS_CRAWLER_MIN_DIVERSITY",
    "factor": "SPORLOS_CRAWLER_FACTOR",
    "ordinary_factor": "SPORLOS_CRAWLER_ORDINARY_FACTOR",
    "min_site_days": "SPORLOS_CRAWLER_MIN_SITE_DAYS",
    "min_cell_days": "SPORLOS_CRAWLER_MIN_CELL_DAYS",
    "home_share": "SPORLOS_CRAWLER_HOME_SHARE",
}

# Sanity range of every value, as (kind, low, high), both ends inclusive. A value outside
# it (or 0, negative, nan, inf, not a number) switches the filter OFF with one log line:
# a typo must never make the rule wider than intended.
_RANGE = {
    "min_cold": (int, 10, 1_000_000),
    "min_cold_new": (int, 10, 1_000_000),
    "min_share": (float, 0.5, 1.0),
    "min_diversity": (float, 0.5, 1.0),
    "factor": (float, 2.0, 1000.0),
    "ordinary_factor": (float, 1.0, 1000.0),
    "min_site_days": (int, 1, BASELINE_DAYS),
    "min_cell_days": (int, 1, BASELINE_DAYS),
    "home_share": (float, 0.01, 0.5),
}

_TOKEN = re.compile(r"^[A-Za-z0-9_.:\-]+$")   # public ids and event names in the config: nothing else
_seen: set[str] = set()


def _warn_once(msg: str) -> None:
    if msg not in _seen:
        _seen.add(msg)
        log.warning("crawlers: %s", msg)


def settings() -> Settings | None:
    """The thresholds from the environment, or None (then the filter does nothing) when any
    is missing, not a finite number or outside its sanity range. Read per call."""
    vals = {}
    for f in fields(Settings):
        name = _ENV[f.name]
        kind, lo, hi = _RANGE[f.name]
        raw = os.environ.get(name, "").strip()
        if not raw:
            return None                                  # not configured: silently off
        try:
            x = int(raw) if kind is int else float(raw)
        except ValueError:
            _warn_once(f"filter OFF: {name} is not a number")
            return None
        if kind is float and not math.isfinite(x):
            _warn_once(f"filter OFF: {name} is not a finite number")
            return None
        if not (lo <= x <= hi):
            _warn_once(f"filter OFF: {name} is outside its allowed range")
            return None
        vals[f.name] = x
    s = Settings(**vals)
    if s.min_cold_new < s.min_cold:
        _warn_once("filter OFF: SPORLOS_CRAWLER_MIN_COLD_NEW is lower than SPORLOS_CRAWLER_MIN_COLD")
        return None
    return s


def enabled() -> bool:
    """The global switch: SPORLOS_CRAWLER_FILTER unset, empty or 1/on/true/yes leaves the
    filter to the other settings; ANY other value (0, off, OFF, disabled, a typo) turns it
    off for every site. Without valid thresholds it is off as well."""
    raw = os.environ.get("SPORLOS_CRAWLER_FILTER", "").strip().lower()
    if raw not in ("", "1", "on", "true", "yes"):
        return False
    return settings() is not None


def _tokens(raw: str) -> list[str]:
    return [x.strip() for x in raw.split(",") if x.strip()]


def on_sites() -> frozenset[str]:
    """SPORLOS_CRAWLER_ON_SITES=<public_id>,<public_id>: the ONLY sites the filter runs
    for. Empty or unset: it runs nowhere. A site owner chooses it knowingly (see
    "What it cannot see")."""
    out = set()
    for t in _tokens(os.environ.get("SPORLOS_CRAWLER_ON_SITES", "")):
        if _TOKEN.match(t):
            out.add(t)
        else:
            _warn_once("SPORLOS_CRAWLER_ON_SITES: an entry with unsupported characters is ignored")
    return frozenset(out)


def load_events() -> dict[str, frozenset[str]]:
    """SPORLOS_CRAWLER_LOAD_EVENTS=<public_id>:<event>,<public_id>:<event>,...: the event
    names a site's own page code fires on page load (like a shop's checkout_start on an
    order page). Only these may sit next to a cold visitor's page view. List an event
    here only if it is NOT something a person does (a submit, a purchase, a sign-up): a
    listed event is invisible to the rule. Default for a site: none, so a cold visitor
    has a page view and nothing else."""
    out: dict[str, set[str]] = {}
    for t in _tokens(os.environ.get("SPORLOS_CRAWLER_LOAD_EVENTS", "")):
        pid, _, name = t.partition(":")
        if _TOKEN.match(pid) and name and _TOKEN.match(name) and name != "pageview":
            out.setdefault(pid, set()).add(name)
        else:
            _warn_once("SPORLOS_CRAWLER_LOAD_EVENTS: an entry that is not <public_id>:<event> is ignored")
    return {k: frozenset(v) for k, v in out.items()}


def applies(site_id: int) -> bool:
    """True when the filter is on AND this site is opted in: the only case in which the
    pass runs and the day lock is taken. With nothing configured no query is made."""
    return enabled() and site_enabled(site_id)


def site_enabled(site_id: int) -> bool:
    """True only for a site listed in SPORLOS_CRAWLER_ON_SITES (public ids already exist,
    so this needs no schema change)."""
    ids = on_sites()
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


def _lit(x: str) -> str:
    """A string literal for config tokens; they are validated to a safe alphabet already."""
    assert _TOKEN.match(x), x
    return "'" + x + "'"


def _load_pred(load: dict[str, frozenset[str]]) -> str:
    """SQL predicate on `s` (the site) and `events` (the event row): the event is
    one of the site's configured page-load events."""
    parts = [
        f"(s.public_id = {_lit(pid)} AND events.name IN ({', '.join(_lit(n) for n in sorted(names))}))"
        for pid, names in sorted(load.items()) if names
    ]
    return "(" + " OR ".join(parts) + ")" if parts else "(1 = 0)"


def _facts_cte(where: str, load: dict[str, frozenset[str]], pg: bool | None = None) -> str:
    """The CTEs shared by the group query and the member query. `where` is a predicate on
    `events` (the caller owns its parameters; it appears once). `vc` has one row per
    (site, day, visitor hash) with `is_cold` = 1 for a cold visitor. `load`: the per-site
    page-load events (load_events()); any other event next to the page view makes a
    visitor not cold.

    Built for the planner, not around its estimates: `ev` (one flagged row per event) and
    `v` (one row per visitor) are MATERIALIZED on Postgres, each aggregated ONCE, and
    nothing is correlated against a per-visitor set (the earlier NOT EXISTS over a derived
    "cold" relation was estimated at one row and nested-looped against every visitor).

    Goals and funnel steps come from `prot_keys`. Funnel steps are parsed as JSON, not
    substring-matched: create_funnel stores json.dumps(steps), which escapes non-ASCII names
    (\\u00e5). Anything that is not a JSON array of objects is ignored, the same on both
    databases (no step to protect, never an error)."""
    pg = store._USE_PG if pg is None else pg
    mat = "MATERIALIZED " if pg else ""
    if pg:
        steps = """SELECT f.site_id, e.step->>'type' AS kind, e.step->>'value' AS val
    FROM funnels f
    CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN pg_input_is_valid(f.steps, 'jsonb') AND jsonb_typeof(f.steps::jsonb) = 'array'
             THEN f.steps::jsonb ELSE '[]'::jsonb END) WITH ORDINALITY AS e(step, n)
    WHERE e.n > 1 AND jsonb_typeof(e.step) = 'object'"""
    else:
        steps = """SELECT f.site_id, CAST(json_extract(e.value, '$.type') AS TEXT) AS kind,
           CAST(json_extract(e.value, '$.value') AS TEXT) AS val
    FROM funnels f, json_each(CASE WHEN json_valid(f.steps) AND json_type(f.steps) = 'array'
                                   THEN f.steps ELSE '[]' END) e
    WHERE e.key > 0 AND e.type = 'object'"""
    return f"""
WITH prot_keys AS {mat}(
    SELECT g.site_id, g.match_type AS kind, g.match_value AS val FROM goals g
    UNION
    {steps}
), ev AS {mat}(
  SELECT events.id AS id, events.site_id AS site_id, {_day_expr(pg)} AS day, visitor_hash, name, path,
         referrer_src, COALESCE(country, '') AS country, COALESCE(device, '') AS device,
         COALESCE(browser, '') AS browser, COALESCE(os, '') AS os,
         utm_source, utm_medium, utm_campaign, revenue_cents,
         CASE WHEN EXISTS (SELECT 1 FROM event_items i WHERE i.event_id = events.id)
              THEN 1 ELSE 0 END AS items,
         CASE WHEN EXISTS (SELECT 1 FROM prot_keys k WHERE k.site_id = events.site_id AND (
                    (events.name <> 'pageview' AND k.kind = 'event' AND k.val = events.name)
                 OR (events.name = 'pageview' AND k.kind = 'path' AND k.val = events.path)))
              THEN 1 ELSE 0 END AS prot,
         CASE WHEN events.name <> 'pageview' AND NOT EXISTS (
                SELECT 1 FROM sites s WHERE s.id = events.site_id AND {_load_pred(load)})
              THEN 1 ELSE 0 END AS other
  FROM events WHERE {where}
), v AS {mat}(
  SELECT site_id, day, visitor_hash,
         MAX(country) AS country, MAX(device) AS device, MAX(browser) AS browser, MAX(os) AS os,
         SUM(CASE WHEN name = 'pageview' THEN 1 ELSE 0 END) AS pv,
         COUNT(*) AS evn,
         SUM(CASE WHEN referrer_src IS NOT NULL THEN 1 ELSE 0 END) AS refs,
         SUM(CASE WHEN utm_source IS NOT NULL OR utm_medium IS NOT NULL
                  OR utm_campaign IS NOT NULL THEN 1 ELSE 0 END) AS tagged,
         SUM(CASE WHEN revenue_cents IS NOT NULL THEN 1 ELSE 0 END) AS rev,
         SUM(items) AS items, SUM(prot) AS prot, SUM(other) AS other,
         MIN(CASE WHEN name = 'pageview' THEN path END) AS path
  FROM ev GROUP BY site_id, day, visitor_hash
), vc AS (
  SELECT v.*, CASE WHEN pv = 1 AND evn <= 3 AND refs = 0 AND tagged = 0 AND rev = 0
                        AND items = 0 AND prot = 0 AND other = 0 AND country <> '' AND path <> '/'
                   THEN 1 ELSE 0 END AS is_cold
  FROM v
)"""


def cells_sql(where: str, load: dict[str, frozenset[str]], pg: bool | None = None) -> str:
    """The group query: one row per cell with its counts. Shared by the nightly pass and
    the dry-run script, so what is reported is what would be moved."""
    return _facts_cte(where, load, pg) + """
SELECT site_id, day, country, device, browser, os,
       COUNT(*) AS visitors,
       SUM(is_cold) AS cold,
       COUNT(DISTINCT CASE WHEN is_cold = 1 THEN path END) AS paths
FROM vc
WHERE pv >= 1
GROUP BY site_id, day, country, device, browser, os"""


def members_sql(where: str, load: dict[str, frozenset[str]], pg: bool | None = None) -> str:
    """Every event of every cold visitor (id, daily hash, page, cell), in one statement.
    The deletes that follow are separate statements, but they are by id, inside the same
    transaction and under the day's lock; an event that arrives in between is simply left
    alone (the READ COMMITTED reading of 'when in doubt, count')."""
    return _facts_cte(where, load, pg) + """
SELECT ev.id AS id, c.visitor_hash AS visitor_hash, c.path AS path,
       c.country AS country, c.device AS device, c.browser AS browser, c.os AS os
FROM ev JOIN vc c ON c.site_id = ev.site_id AND c.day = ev.day AND c.visitor_hash = ev.visitor_hash
WHERE c.is_cold = 1"""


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
    sql = cells_sql(_WHERE, load_events())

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

    Returns None when the filter is off, the site is not opted in, the day is not over, the day
    already has a rollup row or nothing matches; else
    {"site_id", "day", "visitors", "events", "cells": [{country, device, browser, os,
    visitors, hits, pages}]}. With apply=False nothing is written and the same numbers are
    reported. Idempotent: a second run finds nothing left in the cells it moved.

    The check, the judgement and the delete run in ONE transaction that holds the day's
    lock, which compute_rollup takes too: the rollup either runs entirely before (and the
    day is left alone) or entirely after (and sees the clean day)."""
    cfg = cfg or settings()
    if cfg is None or not enabled() or not completed(day) or not site_enabled(site_id):
        return None
    start, end = _window(day, day)
    with store._cursor() as cur:
        store.lock_day(cur, site_id, day)
        if store._USE_PG:
            # Bounded: the pass runs inline before the later sites' rollups. On a timeout the
            # transaction rolls back, close_day_safely reports it, and the day is sealed
            # unfiltered by the rollup that follows.
            cur.execute(f"SET LOCAL statement_timeout = {int(PASS_TIMEOUT_MS)}")
        if not day_is_open(cur, site_id, day):
            return None
        _after_lock()
        cells = fetch_cells(site_id, _day_before(day, HISTORY_DAYS), day, cfg, cur)
        found = evaluate(cells, days=[day], cfg=cfg)
        if not found:
            return None
        keys = {c.key for c in found}
        cur.execute(members_sql(_WHERE, load_events()), (site_id, start, end))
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
    except store.DayLockBusy:
        log.warning("crawlers: day lock busy, pass skipped for site %s day %s", site_id, day)
        if report is not None:
            report.append(f"crawlers: SKIPPED site={site_id} day={day} (day lock busy)")
        return None
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "57014":      # query_canceled: the statement timeout
            log.warning("crawlers: pass timed out for site %s day %s; the day is sealed unfiltered", site_id, day)
            if report is not None:
                report.append(f"crawlers: SKIPPED site={site_id} day={day} (query timeout; the day is sealed unfiltered)")
            return None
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
