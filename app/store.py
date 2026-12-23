"""Lagringslag — Postgres (prod/lokal Docker) + SQLite (null-avhengighets-fallback).

Backend velges av DATABASE_URL:
  - satt  → Postgres/Cloud SQL via psycopg2 (db/schema.sql er kilden til sannhet)
  - tom   → SQLite på SPORLOS_DB (default ./sporlos.db) for rask lokal kjøring

Lokal Postgres som matcher prod:
    docker compose up -d
    export DATABASE_URL=postgresql://sporlos:sporlos@localhost:5432/sporlos
    .venv/bin/python3 -m app.manage init  < /dev/null
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

_DSN = os.environ.get("DATABASE_URL")
_DB_PATH = os.environ.get("SPORLOS_DB", "sporlos.db")
_USE_PG = bool(_DSN)

# Parameter-plassholder: psycopg2 bruker %s, sqlite3 bruker ?.
P = "%s" if _USE_PG else "?"

if _USE_PG:
    import psycopg2
    import psycopg2.extras
    import psycopg2.pool
else:
    import sqlite3

# SQLite-speil av db/schema.sql (samme form, SQLite-dialekt).
_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'trial',
    trial_ends_at TEXT,
    trial_reminded_at TEXT,
    email_optout INTEGER NOT NULL DEFAULT 0,
    overage_notified_month TEXT,
    stripe_customer_id TEXT,
    stripe_subscription_id TEXT,
    vipps_agreement_id TEXT,
    vipps_pending_plan TEXT,
    vipps_charged_through TEXT,
    cancelled_at TEXT,
    deletion_warned_at TEXT,
    brand TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    email_verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    domain TEXT NOT NULL,
    public_id TEXT NOT NULL UNIQUE,
    public_dash INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, domain)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    name TEXT NOT NULL DEFAULT 'pageview',
    path TEXT NOT NULL,
    referrer_src TEXT,
    country TEXT,
    region TEXT,
    device TEXT,
    browser TEXT,
    os TEXT,
    utm_source TEXT,
    utm_medium TEXT,
    utm_campaign TEXT,
    visitor_hash TEXT NOT NULL,
    session_id TEXT,
    revenue_cents INTEGER,
    currency TEXT,
    payment_method TEXT
);
CREATE INDEX IF NOT EXISTS events_site_ts ON events (site_id, ts);
CREATE INDEX IF NOT EXISTS events_site_visitor_ts ON events (site_id, visitor_hash, ts);
CREATE TABLE IF NOT EXISTS event_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    event_id INTEGER REFERENCES events(id) ON DELETE CASCADE,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    name TEXT NOT NULL,
    qty INTEGER NOT NULL DEFAULT 1,
    unit_price_cents INTEGER NOT NULL DEFAULT 0,
    currency TEXT
);
CREATE INDEX IF NOT EXISTS event_items_site_ts ON event_items (site_id, ts);
CREATE INDEX IF NOT EXISTS event_items_event_id ON event_items (event_id);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    name TEXT NOT NULL,
    match_type TEXT NOT NULL,
    match_value TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS site_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    day TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS site_notes_site_day ON site_notes (site_id, day);
CREATE TABLE IF NOT EXISTS funnels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    name TEXT NOT NULL,
    steps TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS reset_tokens (
    token TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_identities (
    idp_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (idp_id, subject)
);
CREATE TABLE IF NOT EXISTS daily_rollups (
    site_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    pageviews INTEGER NOT NULL DEFAULT 0,
    visitors INTEGER NOT NULL DEFAULT 0,
    sessions INTEGER NOT NULL DEFAULT 0,
    bounce_rate REAL,
    rollup_hash TEXT,
    merkle_root TEXT,
    merkle_proof TEXT,
    txid TEXT,
    anchored_at TEXT,
    PRIMARY KEY (site_id, day)
);
CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    label TEXT NOT NULL,
    prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_used_at TEXT,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS assist_pages (
    path TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS assist_usage (
    day TEXT NOT NULL,
    visitor TEXT NOT NULL,
    n INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, visitor)
);
CREATE TABLE IF NOT EXISTS search_stats (
    site_id INTEGER NOT NULL REFERENCES sites(id),
    day DATE NOT NULL,
    source TEXT NOT NULL,
    dim TEXT NOT NULL,
    key TEXT NOT NULL DEFAULT '',
    clicks INTEGER NOT NULL DEFAULT 0,
    impressions INTEGER NOT NULL DEFAULT 0,
    position REAL,
    PRIMARY KEY (site_id, day, source, dim, key)
);
CREATE TABLE IF NOT EXISTS bot_daily (
    site_id INTEGER NOT NULL REFERENCES sites(id),
    day TEXT NOT NULL,
    bot_class TEXT NOT NULL,
    agent TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    n INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (site_id, day, bot_class, agent, path)
);
CREATE TABLE IF NOT EXISTS daily_breakdowns (
    site_id INTEGER NOT NULL REFERENCES sites(id),
    day TEXT NOT NULL,
    dim TEXT NOT NULL,
    key TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT '',
    n INTEGER NOT NULL DEFAULT 0,
    visitors INTEGER,
    revenue_cents INTEGER,
    PRIMARY KEY (site_id, day, dim, key, currency)
);
CREATE INDEX IF NOT EXISTS daily_breakdowns_ecom ON daily_breakdowns (site_id) WHERE dim = 'ecom';
CREATE TABLE IF NOT EXISTS invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    email TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    invited_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL,
    UNIQUE (tenant_id, email)
);
"""


# Plan-grenser: (visninger/mnd, antall nettsteder). None = ubegrenset.
# Filosofi: vi KASTER ALDRI kundens data — over grensen vises varsel og
# oppgraderings-nudge, men målingen fortsetter. Hard grense kun på å legge
# til flere nettsteder. Trial får Vekst-nivå (raus prøve).
# (Bor her så både web (main) og varsler (notify) leser samme sannhet.)
PLAN_LIMITS = {
    "trial": (100_000, 5),
    "liten": (10_000, 1),
    "vekst": (100_000, 10),
    "pro": (1_000_000, 15),
    "byra": (None, None),
    "owner": (None, None),
    "cancelled": (0, 0),
}


def plan_limits(plan: str) -> tuple[int | None, int | None]:
    return PLAN_LIMITS.get(plan or "trial", PLAN_LIMITS["trial"])


# Lengste lovlige vertsnavn+DNS-navn (RFC 1035). Domenet er en visningsetikett
# uten teknisk grensesnitt, men vi vil ikke ha søppel inn i sites.domain.
MAX_DOMAIN_LEN = 253


def normalize_domain(raw: object) -> str:
    """Rens et brukerangitt domene til det vi lagrer i sites.domain.

    Speiler normaliseringen i dashbordets /app/sites (main.create_site_post):
    trim + lowercase, dropp scheme (http/https) og eventuell sti/query, og
    dropp innledende «www.». Verten beholdes — den er alltid sikker å slå opp
    i, og for en fler-leietaker-installasjon (bygger) ville vi aldri vist den.

    Speiler den IKKE på én detalj: dashbordet kaster stien (split('/')[0]),
    bevisst — der er ikke stien et gyldig domene. Her er den det: flere sites
    kan dele vert og skilles på stien (f.eks. «bygger.no/s/kunde»), derfor
    returneres «host/path». Dashbordet kaller denne og kaster stien selv, så
    scheme/lowercase/www-reglene finnes på ett sted.

    Avvises med "" når den er tom eller lengre enn MAX_DOMAIN_LEN.
    """
    if not isinstance(raw, str):
        return ""
    d = raw.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("?", 1)[0].strip("/")
    if d.startswith("www."):
        d = d[4:]
    if not d or len(d) > MAX_DOMAIN_LEN:
        return ""
    return d


# Postgres connections are pooled. Opening one per query (TCP + auth + backend
# fork) cost more than most of the queries themselves, and ingest paid it twice
# per pageview. Threaded, because page handlers run in Starlette's threadpool.
_POOL_MAX = int(os.environ.get("SPORLOS_DB_POOL_MAX", "20"))
_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = psycopg2.pool.ThreadedConnectionPool(1, _POOL_MAX, _DSN)
    return _pool


def _checkout():
    """A live connection as (conn, pooled).

    `SET TIME ZONE` doubles as the liveness check: a pooled connection that died
    while idle (Postgres restarted, which b550 does after every reboot) fails
    here, is thrown away, and the next one is tried. Without this, every
    connection in the pool would fail one request each after a restart.
    Pool exhausted => a one-off connection, never an error."""
    pool = _get_pool()
    for _ in range(_POOL_MAX + 1):
        try:
            conn = pool.getconn()
        except psycopg2.pool.PoolError:
            break
        try:
            with conn.cursor() as cur:
                # Naive UTC-strenger tolkes som UTC => dag-grenser blir riktige.
                cur.execute("SET TIME ZONE 'UTC'")
            return conn, True
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            pool.putconn(conn, close=True)
    conn = psycopg2.connect(_DSN)
    with conn.cursor() as cur:
        cur.execute("SET TIME ZONE 'UTC'")
    return conn, False


@contextlib.contextmanager
def _cursor():
    """Uniform markør for begge backends. Committer ved exit, ruller tilbake ved feil.

    Gir dict-aktige rader (dict(row) virker for både sqlite3.Row og RealDictRow).
    """
    if _USE_PG:
        conn, pooled = _checkout()
        broken = False
        try:
            with conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    yield cur
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            broken = True  # do not hand a dead connection back to the pool
            raise
        finally:
            if pooled:
                _get_pool().putconn(conn, close=broken)
            else:
                conn.close()
    else:
        conn = sqlite3.connect(_DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn.cursor()
        finally:
            conn.close()


def init_db() -> None:
    if _USE_PG:
        schema = (Path(__file__).resolve().parent.parent / "db" / "schema.sql").read_text()
        with _cursor() as cur:
            cur.execute(schema)
            # Idempotent migrering for eksisterende DB-er
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS region TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS plan TEXT NOT NULL DEFAULT 'trial'")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS trial_ends_at TIMESTAMPTZ")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS trial_reminded_at TIMESTAMPTZ")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS email_optout INTEGER NOT NULL DEFAULT 0")
            cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified INTEGER NOT NULL DEFAULT 0")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS stripe_customer_id TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS stripe_subscription_id TEXT")
            cur.execute("ALTER TABLE daily_rollups ADD COLUMN IF NOT EXISTS merkle_root TEXT")
            cur.execute("ALTER TABLE daily_rollups ADD COLUMN IF NOT EXISTS merkle_proof TEXT")
            cur.execute("ALTER TABLE daily_rollups ADD COLUMN IF NOT EXISTS txid TEXT")
            cur.execute("ALTER TABLE daily_rollups ADD COLUMN IF NOT EXISTS anchored_at TIMESTAMPTZ")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS utm_source TEXT")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS utm_medium TEXT")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS utm_campaign TEXT")
            cur.execute(
                "ALTER TABLE sites ADD COLUMN IF NOT EXISTS public_dash INTEGER NOT NULL DEFAULT 0"
            )
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS overage_notified_month TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS vipps_agreement_id TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS vipps_pending_plan TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS vipps_charged_through TEXT")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS revenue_cents BIGINT")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS currency TEXT")
            cur.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS payment_method TEXT")
            cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS dpa_version TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS dpa_accepted_at TIMESTAMPTZ")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS invoice_details TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS invoice_paid_through TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS plan_ends_at TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS cancelled_at TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS deletion_warned_at TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS brand TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS stripe_checkout_customer_id TEXT")
            # New tables (invites, ...) need no line here: the schema file above is all
            # CREATE ... IF NOT EXISTS and runs on every start, which creates them on an
            # existing database too. Same for _SQLITE_SCHEMA below.
            # Etter kolonne-migreringen over — kan ikke stå i schema.sql (se merknad der).
            cur.execute(
                "CREATE INDEX IF NOT EXISTS events_site_ecom ON events (site_id) "
                "WHERE revenue_cents IS NOT NULL"
            )
    else:
        with _cursor() as cur:
            cur.executescript(_SQLITE_SCHEMA)
            for ddl in (  # SQLite mangler ADD COLUMN IF NOT EXISTS
                "ALTER TABLE events ADD COLUMN region TEXT",
                "ALTER TABLE tenants ADD COLUMN plan TEXT NOT NULL DEFAULT 'trial'",
                "ALTER TABLE tenants ADD COLUMN trial_ends_at TEXT",
                "ALTER TABLE tenants ADD COLUMN trial_reminded_at TEXT",
                "ALTER TABLE tenants ADD COLUMN email_optout INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE tenants ADD COLUMN stripe_customer_id TEXT",
                "ALTER TABLE tenants ADD COLUMN stripe_subscription_id TEXT",
                "ALTER TABLE events ADD COLUMN utm_source TEXT",
                "ALTER TABLE events ADD COLUMN utm_medium TEXT",
                "ALTER TABLE events ADD COLUMN utm_campaign TEXT",
                "ALTER TABLE sites ADD COLUMN public_dash INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE tenants ADD COLUMN overage_notified_month TEXT",
                "ALTER TABLE tenants ADD COLUMN vipps_agreement_id TEXT",
                "ALTER TABLE tenants ADD COLUMN vipps_pending_plan TEXT",
                "ALTER TABLE tenants ADD COLUMN vipps_charged_through TEXT",
                "ALTER TABLE events ADD COLUMN revenue_cents INTEGER",
                "ALTER TABLE events ADD COLUMN currency TEXT",
                "ALTER TABLE events ADD COLUMN payment_method TEXT",
                "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE tenants ADD COLUMN dpa_version TEXT",
                "ALTER TABLE tenants ADD COLUMN dpa_accepted_at TEXT",
                "ALTER TABLE tenants ADD COLUMN invoice_details TEXT",
                "ALTER TABLE tenants ADD COLUMN invoice_paid_through TEXT",
                "ALTER TABLE tenants ADD COLUMN plan_ends_at TEXT",
                "ALTER TABLE tenants ADD COLUMN cancelled_at TEXT",
                "ALTER TABLE tenants ADD COLUMN deletion_warned_at TEXT",
                "ALTER TABLE tenants ADD COLUMN brand TEXT",
                "ALTER TABLE tenants ADD COLUMN stripe_checkout_customer_id TEXT",
                # Etter kolonne-migreringene — samme grunn som i PG-grenen over.
                "CREATE INDEX IF NOT EXISTS events_site_ecom ON events (site_id) "
                "WHERE revenue_cents IS NOT NULL",
            ):
                try:
                    cur.execute(ddl)
                except Exception:
                    pass
    # Reset links issued before tokens were hashed at rest are plaintext rows; drop them.
    with _cursor() as cur:
        cur.execute("DELETE FROM reset_tokens WHERE length(token) <> 64")


def ping() -> bool:
    """Lever databasen? Brukes av /healthz/db (overvåkes eksternt)."""
    try:
        with _cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return True
    except Exception:
        return False


def create_tenant(name: str) -> int:
    with _cursor() as cur:
        if _USE_PG:
            cur.execute(f"INSERT INTO tenants (name) VALUES ({P}) RETURNING id", (name,))
            return cur.fetchone()["id"]
        cur.execute(f"INSERT INTO tenants (name) VALUES ({P})", (name,))
        return cur.lastrowid


def create_site(tenant_id: int, domain: str) -> dict:
    public_id = secrets.token_urlsafe(9)
    with _cursor() as cur:
        sql = f"INSERT INTO sites (tenant_id, domain, public_id) VALUES ({P}, {P}, {P})"
        if _USE_PG:
            cur.execute(sql + " RETURNING id", (tenant_id, domain, public_id))
            site_id = cur.fetchone()["id"]
        else:
            cur.execute(sql, (tenant_id, domain, public_id))
            site_id = cur.lastrowid
    return {"id": site_id, "domain": domain, "public_id": public_id}


def get_site_by_domain(tenant_id: int, domain: str) -> dict | None:
    """Slå opp ÉN site på (tenant_id, domain) — samme unikhetsnøkkel som
    create_site håndhever. Brukes for idempotent oppretting (API/import):
    samme domene skal gi samme public_id, ikke en duplikat-rad."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, domain, public_id FROM sites "
            f"WHERE tenant_id = {P} AND domain = {P}",
            (tenant_id, domain),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def list_sites(tenant_id: int) -> list[dict]:
    """Sites for ÉN tenant m/ dagens pv + unike — driver konto-oversikten (isolert)."""
    now = datetime.now(timezone.utc)
    day_start = now.strftime("%Y-%m-%d 00:00:00")
    day_end = (now + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    with _cursor() as cur:
        cur.execute(
            f"""SELECT s.public_id, s.domain, t.name AS tenant,
                       COUNT(e.id) AS pv,
                       COUNT(DISTINCT e.visitor_hash) AS visitors,
                       (SELECT MAX(ts) FROM events WHERE site_id = s.id) AS last_ts
                FROM sites s
                JOIN tenants t ON t.id = s.tenant_id
                LEFT JOIN events e
                       ON e.site_id = s.id AND e.ts >= {P} AND e.ts < {P}
                WHERE s.tenant_id = {P}
                GROUP BY s.id, s.public_id, s.domain, t.name
                ORDER BY pv DESC, s.domain""",
            (day_start, day_end, tenant_id),
        )
        return [dict(r) for r in cur.fetchall()]


def overview_stats(tenant_id: int, days: int = 7) -> list[dict]:
    """Alle sites for ÉN tenant med aggregater over et periodevindu — driver
    portefølje-oversikten på /app (sammenlign sites mot hverandre over tid,
    ikke bare «tall for i dag» som nullstilles ved midnatt).

    Speiler stats()/kpis()-semantikken (samme events-kilde, samme
    'pageview'-filter, samme daglig-roterende unike) så tallene her stemmer
    NØYAKTIG med hver sites egen dashboard-side. Tre grupperte spørringer totalt
    (nåværende vindu, forrige vindu for delta, per-dag-serie for sparkline),
    uavhengig av antall sites — hver treffer events_site_ts_visitor-indeksen.

    Unike over flere dager = sum av dags-unike: visitor_hash roterer daglig, så
    COUNT(DISTINCT ...) over vinduet gir samme tall som summen (jf. stats())."""
    with _cursor() as cur:
        cur.execute(
            f"""SELECT s.id, s.public_id, s.domain,
                       (SELECT MAX(ts) FROM events WHERE site_id = s.id) AS last_ts
                FROM sites s WHERE s.tenant_id = {P} ORDER BY s.domain""",
            (tenant_id,),
        )
        sites = [dict(r) for r in cur.fetchall()]
        if not sites:
            return []
        ids = [s["id"] for s in sites]
        ph = ",".join([P] * len(ids))

        def _window_map(offset: int) -> dict:
            start, end = _period_window(days, offset)
            cur.execute(
                f"""SELECT site_id, COUNT(*) AS pv,
                           COUNT(DISTINCT visitor_hash) AS vis
                    FROM events
                    WHERE site_id IN ({ph}) AND ts >= {P} AND ts < {P}
                          AND name = 'pageview'
                    GROUP BY site_id""",
                (*ids, start, end),
            )
            return {r["site_id"]: dict(r) for r in cur.fetchall()}

        cur_map = _window_map(0)
        prev_map = _window_map(1)

        # Per-dag unike per site → sparkline. Dagsbøtter uansett periodelengde
        # (mange tynne punkter i en liten sparkline er greit — og ærligere enn
        # uke-snitt for et trend-blikk).
        start, end = _period_window(days)
        bucket = _bucket_expr("day")
        cur.execute(
            f"""SELECT site_id, {bucket} AS bucket,
                       COUNT(DISTINCT visitor_hash) AS vis
                FROM events
                WHERE site_id IN ({ph}) AND ts >= {P} AND ts < {P}
                      AND name = 'pageview'
                GROUP BY site_id, bucket""",
            (*ids, start, end),
        )
        series: dict[int, dict[str, int]] = {}
        for r in cur.fetchall():
            series.setdefault(r["site_id"], {})[r["bucket"]] = r["vis"]

    labels = _bucket_labels(days, "day")
    out = []
    for s in sites:
        c = cur_map.get(s["id"]) or {}
        p = prev_map.get(s["id"]) or {}
        sp = series.get(s["id"], {})
        out.append(
            {
                "public_id": s["public_id"],
                "domain": s["domain"],
                "last_ts": s["last_ts"],
                "visitors": c.get("vis", 0) or 0,
                "pageviews": c.get("pv", 0) or 0,
                "prev_visitors": p.get("vis", 0) or 0,
                "prev_pageviews": p.get("pv", 0) or 0,
                "spark": [sp.get(lbl, 0) for lbl in labels],
            }
        )
    # Rangér etter unike i perioden (synkende) så oversikten faktisk sammenligner
    # — mest trafikk øverst, domene som stabil sekundærsortering.
    out.sort(key=lambda r: (-r["visitors"], r["domain"]))
    return out


def create_account(company: str, email: str, password_hash: str, trial_days: int = 30,
                   dpa_version: str | None = None, brand: str | None = None) -> tuple[int, int]:
    """Opprett tenant (trial) + første bruker. (tenant_id, user_id). Reiser ved dup epost.
    dpa_version: the databehandleravtale version accepted at signup (app/dpa.py).
    brand: slug of the front the account was made on (app/brand.py), for mails sent later."""
    trial_ends = (datetime.now(timezone.utc) + timedelta(days=trial_days)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    with _cursor() as cur:
        if _USE_PG:
            cur.execute(
                f"INSERT INTO tenants (name, plan, trial_ends_at) VALUES ({P}, {P}, {P}) RETURNING id",
                (company, "trial", trial_ends),
            )
            tid = cur.fetchone()["id"]
            if dpa_version:
                cur.execute(
                    f"UPDATE tenants SET dpa_version = {P}, dpa_accepted_at = {P} WHERE id = {P}",
                    (dpa_version, _now_str(), tid),
                )
            cur.execute(
                f"INSERT INTO users (tenant_id, email, password_hash) VALUES ({P}, {P}, {P}) RETURNING id",
                (tid, email.strip().lower(), password_hash),
            )
            uid = cur.fetchone()["id"]
        else:
            cur.execute(
                f"INSERT INTO tenants (name, plan, trial_ends_at) VALUES ({P}, {P}, {P})",
                (company, "trial", trial_ends),
            )
            tid = cur.lastrowid
            if dpa_version:
                cur.execute(
                    f"UPDATE tenants SET dpa_version = {P}, dpa_accepted_at = {P} WHERE id = {P}",
                    (dpa_version, _now_str(), tid),
                )
            cur.execute(
                f"INSERT INTO users (tenant_id, email, password_hash) VALUES ({P}, {P}, {P})",
                (tid, email.strip().lower(), password_hash),
            )
            uid = cur.lastrowid
        if brand:
            cur.execute(f"UPDATE tenants SET brand = {P} WHERE id = {P}", (brand, tid))
    return tid, uid


def get_user_by_email(email: str) -> dict | None:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, email, password_hash FROM users WHERE email = {P}",
            (email.strip().lower(),),
        )
        r = cur.fetchone()
        return dict(r) if r else None


def get_user(uid: int) -> dict | None:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, email, email_verified FROM users WHERE id = {P}", (uid,)
        )
        r = cur.fetchone()
        return dict(r) if r else None


def session_version(uid: int) -> int | None:
    """Current session version, or None if the user no longer exists. A session
    carries the version it was issued with; bumping it logs out every session."""
    with _cursor() as cur:
        cur.execute(f"SELECT session_version FROM users WHERE id = {P}", (uid,))
        r = cur.fetchone()
        return int(r["session_version"] or 0) if r else None


def bump_session_version(uid: int) -> int:
    with _cursor() as cur:
        cur.execute(
            f"UPDATE users SET session_version = session_version + 1 WHERE id = {P}", (uid,)
        )
    return session_version(uid) or 0


def user_by_identity(idp_id: str, subject: str) -> dict | None:
    """The user a Google/Microsoft login is bound to, or None."""
    with _cursor() as cur:
        cur.execute(
            "SELECT u.id, u.tenant_id, u.email FROM user_identities i "
            f"JOIN users u ON u.id = i.user_id WHERE i.idp_id = {P} AND i.subject = {P}",
            (idp_id, subject),
        )
        r = cur.fetchone()
        return dict(r) if r else None


def link_identity(user_id: int, idp_id: str, subject: str, email: str | None) -> bool:
    """Bind a provider login to a user. False if it is already bound to someone."""
    existing = user_by_identity(idp_id, subject)
    if existing:
        return existing["id"] == user_id
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO user_identities (idp_id, subject, user_id, email) "
            f"VALUES ({P}, {P}, {P}, {P})",
            (idp_id, subject, user_id, email),
        )
    return True


def identities_for_user(user_id: int) -> list[str]:
    """IdP ids this user can log in with."""
    with _cursor() as cur:
        cur.execute(f"SELECT idp_id FROM user_identities WHERE user_id = {P}", (user_id,))
        return [r["idp_id"] for r in cur.fetchall()]


def _now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def set_invoice_billing(tenant_id: int, plan: str, details: dict, paid_through: str,
                        ended_vipps: str | None = None) -> bool:
    """Annual invoice: the plan starts now; details (JSON) are what the invoice needs.
    paid_through is the end of the invoiced year, for the renewal. From now on it is the only
    thing this account pays with. False: see _NO_OTHER_VIPPS."""
    ensure_retention_schema()
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET plan = {P}, invoice_details = {P}, invoice_paid_through = {P}, "
            f"cancelled_at = NULL, deletion_warned_at = NULL, "
            f"stripe_subscription_id = NULL, plan_ends_at = NULL, {_VIPPS_GONE} "
            f"WHERE id = {P} AND {_NO_OTHER_VIPPS}",
            (plan, json.dumps(details, ensure_ascii=False), paid_through, tenant_id, ended_vipps or ""),
        )
        return cur.rowcount > 0


def accept_dpa(tenant_id: int, version: str) -> None:
    """Record that the tenant accepted this databehandleravtale version (now)."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET dpa_version = {P}, dpa_accepted_at = {P} WHERE id = {P}",
            (version, _now_str(), tenant_id),
        )


def dpa_status(tenant_id: int) -> dict:
    with _cursor() as cur:
        cur.execute(f"SELECT dpa_version, dpa_accepted_at FROM tenants WHERE id = {P}", (tenant_id,))
        r = cur.fetchone()
        return dict(r) if r else {}


def set_email_verified(uid: int) -> None:
    with _cursor() as cur:
        cur.execute(f"UPDATE users SET email_verified = 1 WHERE id = {P}", (uid,))


def set_password(email: str, password_hash: str) -> None:
    with _cursor() as cur:
        cur.execute(
            f"UPDATE users SET password_hash = {P} WHERE email = {P}",
            (password_hash, email.strip().lower()),
        )


def _reset_token_key(token: str) -> str:
    """The DB stores sha256(token), never the token itself: a leaked row or backup
    must not be usable as a reset link. 64 hex chars, which also tells a hashed row
    apart from a legacy plaintext one (token_urlsafe(32) is 43 chars)."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_reset_token(email: str) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"DELETE FROM reset_tokens WHERE expires_at <= {P}",
            (now.strftime("%Y-%m-%d %H:%M:%S"),),
        )
        cur.execute(
            f"INSERT INTO reset_tokens (token, email, expires_at) VALUES ({P}, {P}, {P})",
            (_reset_token_key(token), email.strip().lower(), expires),
        )
    return token


def pop_reset_token(token: str) -> str | None:
    """Returner e-post hvis token er gyldig + ikke utløpt, og forbruk den (engangs)."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    key = _reset_token_key(token)
    with _cursor() as cur:
        cur.execute(
            f"SELECT email FROM reset_tokens WHERE token = {P} AND expires_at > {P}", (key, now)
        )
        r = cur.fetchone()
        cur.execute(f"DELETE FROM reset_tokens WHERE token = {P}", (key,))
        return r["email"] if r else None


def invalidate_reset_tokens(email: str) -> None:
    """Drop every outstanding reset link for this address (after a password change)."""
    with _cursor() as cur:
        cur.execute(f"DELETE FROM reset_tokens WHERE email = {P}", (email.strip().lower(),))


def trial_ending_tenants(within_days: int = 3) -> list[dict]:
    """Trial-tenants som utløper innen `within_days` og ikke er varslet. Med én bruker-epost."""
    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    cutoff = (now + timedelta(days=within_days)).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"SELECT t.id, t.trial_ends_at, "
            f"(SELECT email FROM users WHERE tenant_id = t.id ORDER BY id LIMIT 1) AS email "
            f"FROM tenants t WHERE t.plan = 'trial' AND t.trial_ends_at IS NOT NULL "
            f"AND t.trial_ends_at > {P} AND t.trial_ends_at <= {P} "
            f"AND t.trial_reminded_at IS NULL",
            (now_str, cutoff),
        )
        return [dict(r) for r in cur.fetchall()]


def mark_trial_reminded(tenant_id: int) -> None:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET trial_reminded_at = {P} WHERE id = {P}", (now_str, tenant_id)
        )


def set_email_optout(tenant_id: int, optout: bool = True) -> None:
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET email_optout = {P} WHERE id = {P}",
            (1 if optout else 0, tenant_id),
        )


def weekly_report_data(days: int = 7) -> list[dict]:
    """Per tenant m/ epost: pv + unike per site siste `days`. Kun tenants med trafikk."""
    start, end = _period_window(days)
    with _cursor() as cur:
        cur.execute(
            "SELECT t.id, "
            "(SELECT email FROM users WHERE tenant_id = t.id ORDER BY id LIMIT 1) AS email "
            "FROM tenants t WHERE COALESCE(t.email_optout, 0) = 0"
        )
        tenants = [dict(r) for r in cur.fetchall()]
        out = []
        for t in tenants:
            if not t["email"]:
                continue
            cur.execute(f"SELECT id, public_id, domain FROM sites WHERE tenant_id = {P}", (t["id"],))
            sites = [dict(r) for r in cur.fetchall()]
            site_stats, total = [], 0
            for s in sites:
                cur.execute(
                    f"SELECT COUNT(*) AS pv, COUNT(DISTINCT visitor_hash) AS uv FROM events "
                    f"WHERE site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'",
                    (s["id"], start, end),
                )
                r = cur.fetchone()
                pv, uv = r["pv"], r["uv"]
                total += pv
                site_stats.append({"id": s["id"], "public_id": s["public_id"],
                                   "domain": s["domain"], "pv": pv, "uv": uv})
            if total > 0:
                out.append({"tenant_id": t["id"], "email": t["email"], "sites": site_stats})
    return out


def overage_candidates() -> list[dict]:
    """Tenants som ikke er varslet om grense-passering DENNE måneden (og ikke optout).
    Forbrukssjekken gjøres av kalleren (notify) — én e-post per kalendermåned."""
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    with _cursor() as cur:
        cur.execute(
            f"SELECT t.id, t.plan, "
            f"(SELECT email FROM users WHERE tenant_id = t.id ORDER BY id LIMIT 1) AS email "
            f"FROM tenants t WHERE COALESCE(t.email_optout, 0) = 0 "
            f"AND (t.overage_notified_month IS NULL OR t.overage_notified_month <> {P})",
            (month,),
        )
        return [dict(r) for r in cur.fetchall()]


def mark_overage_notified(tenant_id: int) -> None:
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET overage_notified_month = {P} WHERE id = {P}", (month, tenant_id)
        )


def monthly_usage(tenant_id: int) -> dict:
    """Forbruk mot plan-grensene: visninger denne kalendermåneden + antall nettsteder."""
    start = datetime.now(timezone.utc).strftime("%Y-%m-01 00:00:00")
    with _cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) AS n FROM events e JOIN sites s ON s.id = e.site_id "
            f"WHERE s.tenant_id = {P} AND e.ts >= {P} AND e.name = 'pageview'",
            (tenant_id, start),
        )
        pv = cur.fetchone()["n"]
        cur.execute(f"SELECT COUNT(*) AS n FROM sites WHERE tenant_id = {P}", (tenant_id,))
        sites = cur.fetchone()["n"]
    return {"pageviews": pv, "sites": sites}


def get_tenant(tenant_id: int) -> dict | None:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, name, plan, trial_ends_at, stripe_customer_id, stripe_subscription_id, "
            f"stripe_checkout_customer_id, "
            f"vipps_agreement_id, vipps_pending_plan, vipps_charged_through, "
            f"invoice_details, invoice_paid_through, plan_ends_at "
            f"FROM tenants WHERE id = {P}",
            (tenant_id,),
        )
        r = cur.fetchone()
        return dict(r) if r else None


def set_stripe_customer(tenant_id: int, customer_id: str) -> None:
    """Link a Stripe customer before Checkout (the plan is set by the webhook)."""
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET stripe_customer_id = {P} WHERE id = {P}", (customer_id, tenant_id))


def set_checkout_customer(tenant_id: int, customer_id: str) -> None:
    """A customer made for a payment page that is not paid yet (see app/sales.py)."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET stripe_checkout_customer_id = {P} WHERE id = {P}", (customer_id, tenant_id))


# What a new purchase does with the last Vipps agreement. It is only forgotten when Vipps has
# said that THIS one is over (`ended_vipps`). If another one has been stored meanwhile, the update
# matches no row: an agreement that can still charge is never forgotten.
_VIPPS_GONE = "vipps_agreement_id = NULL, vipps_pending_plan = NULL, vipps_charged_through = NULL"
_NO_OTHER_VIPPS = f"(vipps_agreement_id IS NULL OR vipps_agreement_id = {P})"


def complete_card_sale(tenant_id: int, plan: str, customer_id: str, sub_id: str, ends: str | None,
                       ended_vipps: str | None = None) -> bool:
    """A card subscription runs: from now on it is the only thing this account pays with. An
    invoice year that was ended by hand is over for good. False: see _NO_OTHER_VIPPS."""
    ensure_retention_schema()
    cancelled_sql, cancelled_args = _cancelled_at_sql(plan)
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET plan = {P}, {cancelled_sql}, stripe_customer_id = {P}, "
            f"stripe_subscription_id = {P}, stripe_checkout_customer_id = NULL, plan_ends_at = {P}, "
            f"invoice_paid_through = NULL, {_VIPPS_GONE} WHERE id = {P} AND {_NO_OTHER_VIPPS}",
            (plan, *cancelled_args, customer_id, sub_id, ends, tenant_id, ended_vipps or ""),
        )
        return cur.rowcount > 0


def follow_card_subscription(tenant_id: int, sub_id: str, plan: str | None, ends: str | None) -> None:
    """The plan (None: unknown, keep it) and end date of the stored card subscription."""
    ensure_retention_schema()
    clock, _ = _cancelled_at_sql(plan)
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET plan = COALESCE({P}, plan), {clock}, plan_ends_at = {P} "
                    f"WHERE id = {P} AND stripe_subscription_id = {P}", (plan, ends, tenant_id, sub_id))


def end_card_subscription(tenant_id: int, sub_id: str, keep_plan: bool = False) -> None:
    """The stored card subscription is over. Its id is forgotten, so a late or repeated event about
    it can never touch what the account gets afterwards, such as a plan set by hand."""
    ensure_retention_schema()
    cancelled_sql, args = ("plan = plan", []) if keep_plan else _cancelled_at_sql("cancelled")
    plan = "" if keep_plan else "plan = 'cancelled', "
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET {plan}{cancelled_sql}, stripe_subscription_id = NULL, plan_ends_at = NULL "
                    f"WHERE id = {P} AND stripe_subscription_id = {P}", (*args, tenant_id, sub_id))


def set_tenant_plan(
    tenant_id: int, plan: str, customer_id: str | None = None, sub_id: str | None = None
) -> None:
    """Sett plan (og ev. Stripe-id-er) på en tenant — kalles fra webhook/checkout."""
    ensure_retention_schema()
    cancelled_sql, cancelled_args = _cancelled_at_sql(plan)
    sets, args = [f"plan = {P}", cancelled_sql], [plan, *cancelled_args]
    if customer_id is not None:
        sets.append(f"stripe_customer_id = {P}")
        args.append(customer_id)
    if sub_id is not None:
        sets.append(f"stripe_subscription_id = {P}")
        args.append(sub_id)
    args.append(tenant_id)
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET {', '.join(sets)} WHERE id = {P}", tuple(args))


def set_plan_ends_at(tenant_id: int, ends: str | None) -> None:
    """Date (YYYY-MM-DD) a cancelled card subscription runs out, or None while it renews."""
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET plan_ends_at = {P} WHERE id = {P}", (ends, tenant_id))


def get_tenant_by_customer(customer_id: str) -> dict | None:
    with _cursor() as cur:
        cur.execute(f"SELECT id FROM tenants WHERE stripe_customer_id = {P}", (customer_id,))
        r = cur.fetchone()
        return dict(r) if r else None


# Everything below that changes a Vipps agreement names the agreement it is about. The return page
# and the nightly job first ask Vipps and then write, and the buyer may have bought something else
# in between. True: it was still that agreement.

def set_vipps_pending(tenant_id: int, agreement_id: str, plan: str, ended_vipps: str | None = None) -> bool:
    """Bruker har startet Vipps-flyt — avtale opprettet, venter på godkjenning i appen.
    vipps_charged_through is kept: an earlier agreement that was stopped has paid until then."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET vipps_agreement_id = {P}, vipps_pending_plan = {P} "
            f"WHERE id = {P} AND {_NO_OTHER_VIPPS}",
            (agreement_id, plan, tenant_id, ended_vipps or ""),
        )
        return cur.rowcount > 0


def activate_vipps(tenant_id: int, agreement_id: str, plan: str, charged_through: str) -> bool:
    """Avtalen ble ACTIVE — sett plan og neste forfallsdato (første mnd er trukket).
    Only once: a second visit to the return page finds nothing pending. Vipps is what the account
    pays with now, so an ended card subscription or invoice year is forgotten."""
    ensure_retention_schema()
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET plan = {P}, vipps_pending_plan = NULL, cancelled_at = NULL, "
            f"deletion_warned_at = NULL, vipps_charged_through = {P}, invoice_paid_through = NULL, "
            f"stripe_subscription_id = NULL, plan_ends_at = NULL "
            f"WHERE id = {P} AND vipps_agreement_id = {P} AND vipps_pending_plan IS NOT NULL",
            (plan, charged_through, tenant_id, agreement_id),
        )
        return cur.rowcount > 0


def set_vipps_charged_through(tenant_id: int, agreement_id: str, charged_through: str) -> bool:
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET vipps_charged_through = {P} WHERE id = {P} AND vipps_agreement_id = {P}",
            (charged_through, tenant_id, agreement_id),
        )
        return cur.rowcount > 0


def drop_vipps_draft(tenant_id: int, agreement_id: str) -> bool:
    """The agreement ended without being approved. The plan is not touched. If an earlier agreement
    has paid for a period, the nightly job must still end the plan after it, so the (ended)
    agreement and the date stay until then."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET vipps_pending_plan = NULL, vipps_agreement_id = "
            f"CASE WHEN vipps_charged_through IS NULL THEN NULL ELSE vipps_agreement_id END "
            f"WHERE id = {P} AND vipps_agreement_id = {P} AND vipps_pending_plan IS NOT NULL",
            (tenant_id, agreement_id),
        )
        return cur.rowcount > 0


def end_vipps(tenant_id: int, agreement_id: str) -> bool:
    """A stopped agreement whose paid period is over: the plan ends."""
    ensure_retention_schema()
    cancelled_sql, args = _cancelled_at_sql("cancelled")
    with _cursor() as cur:
        cur.execute(
            f"UPDATE tenants SET {_VIPPS_GONE}, plan = 'cancelled', {cancelled_sql} "
            f"WHERE id = {P} AND vipps_agreement_id = {P} AND vipps_pending_plan IS NULL",
            (*args, tenant_id, agreement_id),
        )
        return cur.rowcount > 0


def vipps_tenants() -> list[dict]:
    """Alle tenants med Vipps-avtale — grunnlaget for nattlig trekk/avstemming."""
    with _cursor() as cur:
        cur.execute(
            "SELECT id, plan, vipps_agreement_id, vipps_pending_plan, vipps_charged_through "
            "FROM tenants WHERE vipps_agreement_id IS NOT NULL"
        )
        return [dict(r) for r in cur.fetchall()]


def reassign_site(public_id: str, tenant_id: int) -> None:
    """Flytt en site til en annen tenant (brukt for migrering av Thomas' sites)."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE sites SET tenant_id = {P} WHERE public_id = {P}", (tenant_id, public_id)
        )


def top_events(site_id: int, days: int = 7) -> list[dict]:
    """Egendefinerte hendelser (ikke pageview) — antall + unike, for å se hva som fyrer."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.top_events(site_id, start, end)
    with _cursor() as cur:
        cur.execute(
            f"SELECT name AS k, COUNT(*) AS n, COUNT(DISTINCT visitor_hash) AS u "
            f"FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} AND name <> 'pageview' "
            "GROUP BY name ORDER BY n DESC LIMIT 10",
            (site_id, start, end),
        )
        return [dict(r) for r in cur.fetchall()]


def has_ecommerce(site_id: int) -> bool:
    """Har siten noen gang målt kjøp? Styrer om E-handel-seksjonen vises i det hele tatt."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT 1 FROM events WHERE site_id = {P} AND revenue_cents IS NOT NULL LIMIT 1",
            (site_id,),
        )
        if cur.fetchone() is not None:
            return True
    from app import history  # purchases older than the raw window
    return history.has_ecommerce(site_id)


def ecommerce_stats(site_id: int, days: int = 7, offset: int = 0) -> dict:
    """Ordrer + omsetning per valuta i vinduet. En «ordre» = hendelse med revenue_cents.

    by_currency er sortert på antall ordrer — første rad er sitens dominerende valuta,
    og det er den produkt-/kilde-tabellene filtreres på (blander aldri valutaer)."""
    start, end = _period_window(days, offset)
    if _long(start):
        from app import history
        return history.ecommerce_stats(site_id, start, end)
    with _cursor() as cur:
        cur.execute(
            f"SELECT COALESCE(currency, 'NOK') AS currency, COUNT(*) AS orders, "
            f"SUM(revenue_cents) AS revenue_cents "
            f"FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} "
            f"AND revenue_cents IS NOT NULL "
            "GROUP BY COALESCE(currency, 'NOK') ORDER BY orders DESC",
            (site_id, start, end),
        )
        # int(): PG returnerer SUM(bigint) som Decimal — JSONResponse kaster på den.
        by_currency = [
            {"currency": r["currency"], "orders": int(r["orders"]),
             "revenue_cents": int(r["revenue_cents"] or 0)}
            for r in cur.fetchall()
        ]
    return {
        "orders": sum(r["orders"] for r in by_currency),
        "by_currency": by_currency,
    }


def top_products(site_id: int, days: int = 7, currency: str = "NOK", limit: int = 10) -> list[dict]:
    """Toppprodukter etter omsetning (antall × enhetspris) i én valuta."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.top_products(site_id, start, end, currency, limit)
    with _cursor() as cur:
        cur.execute(
            f"SELECT name, SUM(qty) AS qty, SUM(qty * unit_price_cents) AS revenue_cents "
            f"FROM event_items WHERE site_id = {P} AND ts >= {P} AND ts < {P} "
            f"AND COALESCE(currency, 'NOK') = {P} "
            f"GROUP BY name ORDER BY revenue_cents DESC LIMIT {P}",
            (site_id, start, end, currency, limit),
        )
        # int(): PG-SUM gir Decimal (se ecommerce_stats).
        return [
            {"name": r["name"], "qty": int(r["qty"] or 0),
             "revenue_cents": int(r["revenue_cents"] or 0)}
            for r in cur.fetchall()
        ]


_PSP_SOURCES = {
    # Betalings-redirects er aldri en trafikk-kilde. Rammer kjøp som krysser
    # UTC-midnatt: «første pageview i døgnet» kan da være returen fra PSP-en.
    "checkout.vipps.no", "pay.vipps.no", "api.vipps.no",
    "checkout.stripe.com", "pay.stripe.com", "hooks.stripe.com",
    "checkout.klarna.com", "pay.klarna.com",
    "www.paypal.com", "paypal.com",
}


def revenue_by_source(site_id: int, days: int = 7, currency: str = "NOK", limit: int = 10) -> list[dict]:
    """Omsetning per trafikk-kilde: førstekontakt i samme UTC-DØGN som kjøpet.

    Kjøps-hendelsens egen referrer er ubrukelig (betalings-redirect → PSP-domenet),
    så kilden slås opp som besøkerens første pageview før kjøpet i vinduet. Siden
    visitor-hashen roterer ved UTC-midnatt er dette i praksis samme-døgns-attribusjon —
    en ærlig personvern-begrensning, ikke en bug. Kjente PSP-hosts normaliseres til
    'direkte' (kjøp som krysser midnatt får ellers PSP-returen som «første» kilde)."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.revenue_by_source(site_id, start, end, currency, limit)
    with _cursor() as cur:
        cur.execute(
            f"""SELECT e.revenue_cents,
                   COALESCE(
                       (SELECT COALESCE(p.utm_source, p.referrer_src, 'direkte')
                          FROM events p
                         WHERE p.site_id = e.site_id AND p.visitor_hash = e.visitor_hash
                           AND p.name = 'pageview' AND p.ts >= {P} AND p.ts <= e.ts
                         ORDER BY p.ts LIMIT 1),
                       'direkte') AS src
              FROM events e
             WHERE e.site_id = {P} AND e.ts >= {P} AND e.ts < {P}
               AND e.revenue_cents IS NOT NULL AND COALESCE(e.currency, 'NOK') = {P}""",
            (start, site_id, start, end, currency),
        )
        rows = cur.fetchall()
    agg: dict[str, dict] = {}
    for r in rows:
        src = "direkte" if r["src"] in _PSP_SOURCES else r["src"]
        a = agg.setdefault(src, {"src": src, "orders": 0, "revenue_cents": 0})
        a["orders"] += 1
        a["revenue_cents"] += int(r["revenue_cents"])
    return sorted(agg.values(), key=lambda a: -a["revenue_cents"])[:limit]


def revenue_by_payment(site_id: int, days: int = 7, currency: str = "NOK", limit: int = 10) -> list[dict]:
    """Ordrer + omsetning per betalingsmåte i én valuta. Kjøp uten oppgitt
    betalingsmåte (eldre hendelser, butikker som ikke sender feltet) grupperes
    som 'ukjent' — ærligere enn å late som de ikke finnes."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.revenue_by_payment(site_id, start, end, currency, limit)
    with _cursor() as cur:
        cur.execute(
            f"SELECT COALESCE(payment_method, 'ukjent') AS method, COUNT(*) AS orders, "
            f"SUM(revenue_cents) AS revenue_cents "
            f"FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} "
            f"AND revenue_cents IS NOT NULL AND COALESCE(currency, 'NOK') = {P} "
            f"GROUP BY COALESCE(payment_method, 'ukjent') "
            f"ORDER BY revenue_cents DESC LIMIT {P}",
            (site_id, start, end, currency, limit),
        )
        # int(): PG-SUM gir Decimal (se ecommerce_stats).
        return [
            {"method": r["method"], "orders": int(r["orders"] or 0),
             "revenue_cents": int(r["revenue_cents"] or 0)}
            for r in cur.fetchall()
        ]


def create_goal(site_id: int, name: str, match_type: str, match_value: str) -> None:
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO goals (site_id, name, match_type, match_value) "
            f"VALUES ({P}, {P}, {P}, {P})",
            (site_id, name, match_type, match_value),
        )


def delete_goal(goal_id: int, site_id: int) -> None:
    with _cursor() as cur:
        cur.execute(
            f"DELETE FROM goals WHERE id = {P} AND site_id = {P}", (goal_id, site_id)
        )


# --- Merknader på tidslinjen (eierens egne notater, aldri besøkendes data) ---------
MAX_NOTE_LEN = 200


def _note_row(r) -> dict:
    return {
        "id": int(r["id"]),
        "site_id": int(r["site_id"]),
        "day": str(r["day"])[:10],
        "text": str(r["text"]),
        "created_at": str(r["created_at"] or ""),
    }


def add_note(site_id: int, day: str, text: str) -> dict:
    """Lagre én merknad for (site, UTC-dag). Teksten kuttes til MAX_NOTE_LEN tegn;
    validering av dag/tekst gjøres av kalleren (route/CLI)."""
    with _cursor() as cur:
        if _USE_PG:
            cur.execute(
                f"INSERT INTO site_notes (site_id, day, text) VALUES ({P}, {P}, {P}) "
                "RETURNING id, site_id, day, text, created_at",
                (site_id, day, text[:MAX_NOTE_LEN]),
            )
            return _note_row(cur.fetchone())
        cur.execute(
            "INSERT INTO site_notes (site_id, day, text) VALUES (?, ?, ?)",
            (site_id, day, text[:MAX_NOTE_LEN]),
        )
        nid = cur.lastrowid
        cur.execute(
            "SELECT id, site_id, day, text, created_at FROM site_notes WHERE id = ?", (nid,)
        )
        return _note_row(cur.fetchone())


def notes_in_range(site_id: int, start_day: str, end_day: str) -> list[dict]:
    """Merknader for [start_day, end_day] (begge inklusive, 'YYYY-MM-DD'), eldst først."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, site_id, day, text, created_at FROM site_notes "
            f"WHERE site_id = {P} AND day >= {P} AND day <= {P} ORDER BY day, id",
            (site_id, start_day[:10], end_day[:10]),
        )
        return [_note_row(r) for r in cur.fetchall()]


def delete_note(note_id: int, site_id: int) -> bool:
    """Slett én merknad som hører til denne siten. False hvis den ikke fantes."""
    with _cursor() as cur:
        cur.execute(
            f"DELETE FROM site_notes WHERE id = {P} AND site_id = {P}", (note_id, site_id)
        )
        return cur.rowcount > 0


def goal_stats(site_id: int, days: int = 7, offset: int = 0) -> list[dict]:
    """Hvert mål m/ unike fullføringer + konverteringsrate (av unike besøkende).
    offset=1 gir forrige like lange vindu (for periodesammenligning)."""
    start, end = _period_window(days, offset)
    if _long(start):
        from app import history
        with _cursor() as cur:
            cur.execute(
                f"SELECT id, name, match_type, match_value FROM goals WHERE site_id = {P} ORDER BY id",
                (site_id,),
            )
            goals = [dict(r) for r in cur.fetchall()]
        return history.goal_stats(site_id, start, end, goals)
    base = f"site_id = {P} AND ts >= {P} AND ts < {P}"
    with _cursor() as cur:
        cur.execute(
            f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events "
            f"WHERE {base} AND name = 'pageview'",
            (site_id, start, end),
        )
        total = cur.fetchone()["n"] or 0
        cur.execute(
            f"SELECT id, name, match_type, match_value FROM goals WHERE site_id = {P} ORDER BY id",
            (site_id,),
        )
        goals = [dict(r) for r in cur.fetchall()]
        out = []
        for g in goals:
            if g["match_type"] == "event":
                cond, mv = f"name = {P}", g["match_value"]
            else:
                cond, mv = f"name = 'pageview' AND path = {P}", g["match_value"]
            cur.execute(
                f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE {base} AND {cond}",
                (site_id, start, end, mv),
            )
            comp = cur.fetchone()["n"] or 0
            out.append({**g, "completions": comp, "rate": round(comp / total * 100, 1) if total else 0.0})
    return out


# Første-touch-dimensjoner for mål-konvertering. `source` bruker samme uttrykk som
# omsetning per kilde (utm_source før referrer); `landing` er første side i døgnet.
_GOAL_CONV_DIMS = {
    "source": "COALESCE(utm_source, referrer_src, 'direkte')",
    "device": "COALESCE(device, 'ukjent')",
    "landing": "path",
}


def goal_conversion(site_id: int, days: int = 7, dim: str = "source", limit: int = 10) -> list[dict]:
    """Mål-konvertering splittet på første-touch-dimensjon (source/device/landing).

    For hvert mål: total fullføringer (samme som goal_stats), og per dimensjonsverdi
    `{k, visitors, completions, rate}`. `visitors` er antallet unike besøkende (summert
    per dag) i den gruppen; `rate` = fullføringer / besøkende i samme gruppe.
    Attribusjon: besøkendes første sidevisning i vinduet (samme UTC-døgn — hashen
    roterer ved midnatt, så ingen identitet brukes på tvers av dager).

    Krever rå events; vinduer lengre enn RAW_DAYS kuttes til siste RAW_DAYS dager.
    Fullføringer uten en sidevisning i vinduet telles i `unattributed`, aldri som en
    oppdiktet kilde."""
    if dim not in _GOAL_CONV_DIMS:
        raise ValueError(f"ukjent dimensjon: {dim}")
    days = min(int(days), RAW_DAYS)
    start, end = _period_window(days)
    expr = _GOAL_CONV_DIMS[dim]
    base_w = f"site_id = {P} AND ts >= {P} AND ts < {P}"
    pv_w = f"{base_w} AND name = 'pageview'"
    firsts = (
        f"WITH firsts AS (SELECT visitor_hash, {expr} AS k, "
        f"ROW_NUMBER() OVER (PARTITION BY visitor_hash ORDER BY ts, id) AS rn "
        f"FROM events WHERE {pv_w})"
    )
    with _cursor() as cur:
        cur.execute(
            f"{firsts} SELECT k, COUNT(*) AS v FROM firsts WHERE rn = 1 GROUP BY k",
            (site_id, start, end),
        )
        base: dict[str, int] = {}
        for r in cur.fetchall():
            k = r["k"]
            if dim == "source" and k in _PSP_SOURCES:
                k = "direkte"
            base[k] = base.get(k, 0) + int(r["v"] or 0)
        cur.execute(
            f"SELECT id, name, match_type, match_value FROM goals WHERE site_id = {P} ORDER BY id",
            (site_id,),
        )
        goals = [dict(r) for r in cur.fetchall()]
        out = []
        for g in goals:
            if g["match_type"] == "event":
                cond, mv = f"name = {P}", g["match_value"]
            else:
                cond, mv = f"name = 'pageview' AND path = {P}", g["match_value"]
            cur.execute(
                f"{firsts}, done AS (SELECT DISTINCT visitor_hash FROM events "
                f"WHERE {base_w} AND {cond}) "
                "SELECT f.k AS k, COUNT(*) AS n FROM firsts f "
                "JOIN done d ON d.visitor_hash = f.visitor_hash "
                "WHERE f.rn = 1 GROUP BY f.k",
                (site_id, start, end, site_id, start, end, mv),
            )
            comp: dict[str, int] = {}
            for r in cur.fetchall():
                k = r["k"]
                if dim == "source" and k in _PSP_SOURCES:
                    k = "direkte"
                comp[k] = comp.get(k, 0) + int(r["n"] or 0)
            cur.execute(
                f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE {base_w} AND {cond}",
                (site_id, start, end, mv),
            )
            total = int(cur.fetchone()["n"] or 0)
            rows = []
            for k in set(base) | set(comp):
                c = comp.get(k, 0)
                v = base.get(k, 0)
                rows.append({
                    "k": k,
                    "visitors": v,
                    "completions": c,
                    "rate": round(c / v * 100, 1) if v else None,
                })
            rows.sort(key=lambda r: (-r["completions"], -r["visitors"], str(r["k"])))
            out.append({
                **g,
                "total": total,
                "unattributed": max(0, total - sum(comp.values())),
                "rows": rows[: int(limit)],
            })
    return out


def flow_stats(site_id: int, days: int = 7) -> dict:
    """Inngangs- og utgangssider (aggregat fra økter). Første side i en økt = inngang,
    siste = utgang. 30-min gap definerer økt (samme som sesjonisering). Ingen ny data."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.flow_stats(site_id, start, end)
    with _cursor() as cur:
        cur.execute(
            f"SELECT visitor_hash, ts, path FROM events WHERE site_id = {P} AND ts >= {P} "
            f"AND ts < {P} AND name = 'pageview' ORDER BY visitor_hash, ts",
            (site_id, start, end),
        )
        rows = cur.fetchall()
    entries, exits = {}, {}
    prev_v, prev_e, last_path = None, 0.0, None
    for r in rows:
        v, e, p = r["visitor_hash"], _epoch(r["ts"]), r["path"]
        if v != prev_v or (e - prev_e) > _SESSION_GAP:
            if last_path is not None:
                exits[last_path] = exits.get(last_path, 0) + 1
            entries[p] = entries.get(p, 0) + 1
        last_path = p
        prev_v, prev_e = v, e
    if last_path is not None:
        exits[last_path] = exits.get(last_path, 0) + 1

    def top(d):
        return [
            {"path": k, "n": n}
            for k, n in sorted(d.items(), key=lambda x: -x[1])[:10]
        ]

    return {"entries": top(entries), "exits": top(exits)}


def path_transitions(site_id: int, days: int = 7, limit: int = 12) -> list[dict]:
    """Vanligste side→side-overganger innen økter (navigasjonsstier). Hopper over
    selv-overganger (samme side på rad, f.eks. refresh). Aggregat, ingen ny data.
    Needs raw events, so a longer window is clamped to the last RAW_DAYS days."""
    start, end = _period_window(min(days, RAW_DAYS))
    with _cursor() as cur:
        cur.execute(
            f"SELECT visitor_hash, ts, path FROM events WHERE site_id = {P} AND ts >= {P} "
            f"AND ts < {P} AND name = 'pageview' ORDER BY visitor_hash, ts",
            (site_id, start, end),
        )
        rows = cur.fetchall()
    trans = {}
    prev_v, prev_e, prev_p = None, 0.0, None
    for r in rows:
        v, e, p = r["visitor_hash"], _epoch(r["ts"]), r["path"]
        same_session = v == prev_v and (e - prev_e) <= _SESSION_GAP
        if same_session and prev_p is not None and prev_p != p:
            key = (prev_p, p)
            trans[key] = trans.get(key, 0) + 1
        prev_v, prev_e, prev_p = v, e, p
    return [
        {"from": k[0], "to": k[1], "n": n}
        for k, n in sorted(trans.items(), key=lambda x: -x[1])[:limit]
    ]


def create_funnel(site_id: int, name: str, steps: list[dict]) -> None:
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO funnels (site_id, name, steps) VALUES ({P}, {P}, {P})",
            (site_id, name, json.dumps(steps)),
        )


def delete_funnel(funnel_id: int, site_id: int) -> None:
    with _cursor() as cur:
        cur.execute(
            f"DELETE FROM funnels WHERE id = {P} AND site_id = {P}", (funnel_id, site_id)
        )


def funnel_stats(site_id: int, days: int = 7) -> list[dict]:
    """For hver funnel: antall unike besøkende som nådde hvert steg (i rekkefølge) + rate.
    Per besøkende (daglig-hash), steg matches sekvensielt i tidsorden.
    Needs raw events, so a longer window is clamped to the last RAW_DAYS days."""
    start, end = _period_window(min(days, RAW_DAYS))
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, name, steps FROM funnels WHERE site_id = {P} ORDER BY id", (site_id,)
        )
        funnels = [dict(r) for r in cur.fetchall()]
        if not funnels:
            return []
        cur.execute(
            f"SELECT visitor_hash, name, path FROM events WHERE site_id = {P} AND ts >= {P} "
            f"AND ts < {P} ORDER BY visitor_hash, ts",
            (site_id, start, end),
        )
        rows = cur.fetchall()
    visitors = {}
    for r in rows:
        visitors.setdefault(r["visitor_hash"], []).append(r)

    def matches(ev, st):
        if st["type"] == "event":
            return ev["name"] == st["value"]
        return ev["name"] == "pageview" and ev["path"] == st["value"]

    out = []
    for f in funnels:
        steps = json.loads(f["steps"])
        counts = [0] * len(steps)
        for evs in visitors.values():
            idx = 0
            for ev in evs:
                if idx >= len(steps):
                    break
                if matches(ev, steps[idx]):
                    idx += 1
            for i in range(idx):
                counts[i] += 1
        base = counts[0] if counts else 0
        step_out = [
            {
                "value": st["value"],
                "type": st["type"],
                "count": counts[i],
                "rate": round(counts[i] / base * 100) if base else 0,
            }
            for i, st in enumerate(steps)
        ]
        out.append({"id": f["id"], "name": f["name"], "steps": step_out})
    return out


log = logging.getLogger("sporlos")


class DayLockBusy(Exception):
    """The (site, day) lock was not free within LOCK_WAIT_SECONDS."""


LOCK_WAIT_SECONDS = 60.0


def lock_day(cur, site_id: int, day: str) -> None:
    """Postgres: a transaction-scoped advisory lock on (site, day), held until the
    caller's transaction ends. compute_rollup and app.crawlers.close_day both take it, so
    a day's events are never reclassified while its rollup is being written, and a rollup
    never sees a half-reclassified day. The wait is bounded (LOCK_WAIT_SECONDS, polled):
    after that DayLockBusy is raised instead of a rollup job hanging behind another one.
    SQLite has one writer at a time: nothing to do."""
    if not _USE_PG:
        return
    args = (int(site_id), datetime.strptime(day, "%Y-%m-%d").toordinal())
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        cur.execute("SELECT pg_try_advisory_xact_lock(%s, %s) AS ok", args)
        if cur.fetchone()["ok"]:
            return
        if time.monotonic() >= deadline:
            raise DayLockBusy(f"site {site_id} day {day}")
        time.sleep(0.2)


def compute_rollup(site_id: int, day: str) -> dict:
    """Beregn + lagre dags-aggregat for én site/dag, med sha256 av kanonisk JSON.
    Hashen er det som forankres on-chain (B2) for å gjøre tallene uforanderlige."""
    d = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start, end = f"{day} 00:00:00", (d + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    base = f"site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'"
    a = (site_id, start, end)
    # The day's lock is taken ONLY for a site the crawler filter runs for (enabled and listed
    # in SPORLOS_CRAWLER_ON_SITES): for every other site this is exactly the path it always
    # had, with no lock and no new way to fail.
    from app import crawlers
    guarded = crawlers.applies(site_id)
    with _cursor() as cur:
        if guarded:
            lock_day(cur, site_id, day)
        cur.execute(f"SELECT COUNT(*) AS n FROM events WHERE {base}", a)
        pv = cur.fetchone()["n"]
        cur.execute(f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE {base}", a)
        vis = cur.fetchone()["n"]
        cur.execute(f"SELECT visitor_hash, ts FROM events WHERE {base} ORDER BY visitor_hash, ts", a)
        sessions, bounces = _sessionize(cur.fetchall())
        br = round(bounces / sessions * 100) if sessions else 0
        payload = {
            "site_id": site_id, "day": day, "pageviews": pv,
            "visitors": vis, "sessions": sessions, "bounce_rate": br,
        }
        h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        cur.execute(
            f"""INSERT INTO daily_rollups
                    (site_id, day, pageviews, visitors, sessions, bounce_rate, rollup_hash)
                VALUES ({P}, {P}, {P}, {P}, {P}, {P}, {P})
                ON CONFLICT (site_id, day) DO UPDATE SET
                    pageviews = excluded.pageviews, visitors = excluded.visitors,
                    sessions = excluded.sessions, bounce_rate = excluded.bounce_rate,
                    rollup_hash = excluded.rollup_hash
                WHERE daily_rollups.txid IS NULL""",
            (site_id, day, pv, vis, sessions, br, h),
        )
        # Per-day breakdowns kept after the raw events are gone (app/history.py).
        # Same transaction: the day's totals and its breakdowns commit together.
        from app import history
        history.write_day(cur, site_id, day)
    return {**payload, "rollup_hash": h}


CATCH_UP_DAYS = 7


def _day_has_events(site_id: int, day: str) -> bool:
    d = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start, end = f"{day} 00:00:00", (d + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    with _cursor() as cur:
        cur.execute(
            f"SELECT 1 AS x FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} LIMIT 1",
            (site_id, start, end),
        )
        if cur.fetchone() is None:
            return False
        cur.execute(f"SELECT 1 AS x FROM daily_rollups WHERE site_id = {P} AND day = {P}", (site_id, day))
        return cur.fetchone() is None


def _rollup_one(sid: int, day: str, report: list[str] | None, caught_up: bool = False) -> None:
    """The crawler pass (opted-in sites only, a no-op otherwise), then the rollup. A site
    whose (site, day) lock stays busy is skipped visibly, not waited for forever."""
    from app import crawlers
    crawlers.close_day_safely(sid, day, report)
    try:
        compute_rollup(sid, day)
    except DayLockBusy:
        log.warning("rollup: day lock busy, skipped site=%s day=%s", sid, day)
        if report is not None:
            report.append(f"rollup: SKIPPED site={sid} day={day} (day lock busy; the nightly run "
                          f"retries it for {CATCH_UP_DAYS} days, or run manage rollup {day})")
    else:
        if caught_up and report is not None:
            report.append(f"rollup: CAUGHT UP site={sid} day={day}")


def rollup_all(day: str | None = None, report: list[str] | None = None) -> tuple[int, str]:
    """Rollup for alle sites for en dag (default i går, UTC). Kjøres nattlig via cron.
    `report`: collects one line per cell the crawler pass moved (manage rollup prints them).

    Nightly run (no day given): for the sites the crawler filter runs for, any of the last
    CATCH_UP_DAYS completed days that has events but no rollup row is rolled up too, so a
    day skipped on a busy lock is not lost. Other sites are untouched by this."""
    nightly = day is None
    if day is None:
        day = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    with _cursor() as cur:
        cur.execute("SELECT id FROM sites")
        ids = [r["id"] for r in cur.fetchall()]
    from app import crawlers
    for sid in ids:
        # Before the day's numbers are fixed (and anchored): browser-like catalogue
        # crawlers go to the robot count. Skips a day that already has a rollup row.
        _rollup_one(sid, day, report)
    if nightly:
        for sid in ids:
            if not crawlers.applies(sid):
                continue
            for back in range(1, CATCH_UP_DAYS + 1):
                past = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=back)).strftime("%Y-%m-%d")
                if _day_has_events(sid, past):
                    _rollup_one(sid, past, report, caught_up=True)
    return len(ids), day


def last_event_at(site_id: int):
    """Tidspunkt for siste registrerte hendelse (UTC-naiv) — driver «scriptet
    lytter, siste livstegn»-tomtilstanden. None hvis aldri noe er målt."""
    with _cursor() as cur:
        cur.execute(f"SELECT MAX(ts) AS t FROM events WHERE site_id = {P}", (site_id,))
        r = cur.fetchone()
    t = r["t"] if r else None
    if not t:
        return None
    if isinstance(t, str):  # SQLite lagrer ts som tekst
        try:
            return datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def stalled_sites(quiet_hours: int = 30, active_days: int = 9) -> list[dict]:
    """Sites som HADDE trafikk nylig, men er stille nå — «sporingen sluttet å virke».
    Definisjon: minst ett event i [now-active_days, now-quiet_hours), men NULL i de
    siste quiet_hours. Returnerer site_id, domain, tenant_id, last_ts."""
    now = datetime.now(timezone.utc)
    quiet_since = (now - timedelta(hours=quiet_hours)).strftime("%Y-%m-%d %H:%M:%S")
    active_since = (now - timedelta(days=active_days)).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"""SELECT s.id, s.domain, s.tenant_id,
                       (SELECT MAX(ts) FROM events WHERE site_id = s.id) AS last_ts
                FROM sites s
                WHERE EXISTS (SELECT 1 FROM events e WHERE e.site_id = s.id
                              AND e.ts >= {P} AND e.ts < {P})
                  AND NOT EXISTS (SELECT 1 FROM events e WHERE e.site_id = s.id
                              AND e.ts >= {P})""",
            (active_since, quiet_since, quiet_since),
        )
        return [dict(r) for r in cur.fetchall()]


def recent_rollups(site_id: int, limit: int = 14) -> list[dict]:
    with _cursor() as cur:
        cur.execute(
            f"SELECT day, pageviews, visitors, rollup_hash, txid FROM daily_rollups "
            f"WHERE site_id = {P} ORDER BY day DESC LIMIT {int(limit)}",
            (site_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def get_rollup(site_id: int, day: str) -> dict | None:
    """Full rollup for én dag inkl. Merkle-bevis — grunnlaget for nedlastbart
    verifiserings-bevis (/proof)."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT site_id, day, pageviews, visitors, sessions, bounce_rate, "
            f"rollup_hash, merkle_root, merkle_proof, txid, anchored_at "
            f"FROM daily_rollups WHERE site_id = {P} AND day = {P}",
            (site_id, day),
        )
        r = cur.fetchone()
        return dict(r) if r else None


def pending_rollups() -> list[dict]:
    """Alle forseglede, men ikke-forankrede rollups — bladene i neste Merkle-batch.
    Deterministisk rekkefølge (site_id, day) så roten er reproduserbar."""
    with _cursor() as cur:
        cur.execute(
            "SELECT site_id, day, rollup_hash FROM daily_rollups "
            "WHERE txid IS NULL AND rollup_hash IS NOT NULL ORDER BY site_id, day"
        )
        return [dict(r) for r in cur.fetchall()]


def record_anchor(items: list[dict]) -> None:
    """Lagre rot + inklusjons-bevis + txid på hver forankret rollup."""
    with _cursor() as cur:
        for it in items:
            cur.execute(
                f"UPDATE daily_rollups SET merkle_root = {P}, merkle_proof = {P}, "
                f"txid = {P}, anchored_at = {P} WHERE site_id = {P} AND day = {P}",
                (it["root"], it["proof"], it["txid"], it["anchored_at"], it["site_id"], it["day"]),
            )


def create_api_key(tenant_id: int, label: str) -> dict:
    """Lag read-only API-nøkkel. Returnerer hele nøkkelen ÉN gang — kun sha256 lagres."""
    raw = "sl_" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    prefix = raw[:11]
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO api_keys (tenant_id, label, prefix, key_hash) "
            f"VALUES ({P}, {P}, {P}, {P})",
            (tenant_id, label, prefix, key_hash),
        )
    return {"key": raw, "prefix": prefix, "label": label}


def list_api_keys(tenant_id: int) -> list[dict]:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, label, prefix, created_at, last_used_at FROM api_keys "
            f"WHERE tenant_id = {P} AND revoked_at IS NULL ORDER BY id",
            (tenant_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def revoke_all_api_keys(tenant_id: int) -> None:
    """Revoke every API key of a tenant (e.g. when the address owner takes over an
    unverified account someone else may have created)."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"UPDATE api_keys SET revoked_at = {P} WHERE tenant_id = {P} AND revoked_at IS NULL",
            (now_str, tenant_id),
        )


def revoke_api_key(key_id: int, tenant_id: int) -> None:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"UPDATE api_keys SET revoked_at = {P} WHERE id = {P} AND tenant_id = {P}",
            (now_str, key_id, tenant_id),
        )


def resolve_api_key(raw: str) -> dict | None:
    """Slå opp nøkkel via sha256, oppdater last_used_at. None hvis ukjent/revokert."""
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id FROM api_keys WHERE key_hash = {P} AND revoked_at IS NULL",
            (key_hash,),
        )
        r = cur.fetchone()
        if not r:
            return None
        key = dict(r)
        cur.execute(f"UPDATE api_keys SET last_used_at = {P} WHERE id = {P}", (now_str, key["id"]))
        return key


# A click from one page to the next on the same site arrives with the site's own
# host as referrer. That is navigation, not a traffic source: it used to put the
# customer's own domain in their "top sources" (sporlos.no showed up as a source
# of sporlos.no on the public demo). Applied when reading, so stored history is
# corrected too. Pageview totals are never filtered, only the source breakdowns.
_NOT_SELF_REFERRAL = (
    " AND (referrer_src IS NULL OR referrer_src NOT IN ("
    "SELECT domain FROM sites WHERE id = events.site_id "
    "UNION ALL SELECT 'www.' || domain FROM sites WHERE id = events.site_id))"
)

# Breakdowns API-et kan be om — hvitlistet dimensjon → SQL-uttrykk.
_API_DIMS = {
    "pages": "path",
    "sources": "COALESCE(referrer_src, 'direkte')",
    "countries": "COALESCE(country, 'ukjent')",
    "regions": "COALESCE(region, 'ukjent')",
    "devices": "COALESCE(device, 'ukjent')",
    "browsers": "COALESCE(browser, 'ukjent')",
    "os": "COALESCE(os, 'ukjent')",
}


def api_breakdown(
    site_id: int, days: int, prop: str, limit: int = 100, window: tuple[str, str] | None = None
) -> list[dict]:
    """Full breakdown for Stats-API-et. `prop` må finnes i _API_DIMS (hvitlistet)."""
    dim = _API_DIMS[prop]
    start, end = window or _period_window(days)
    if _long(start):
        from app import history
        return history.api_breakdown(site_id, start, end, prop, limit)
    with _cursor() as cur:
        cur.execute(
            f"SELECT {dim} AS k, COUNT(*) AS n, COUNT(DISTINCT visitor_hash) AS u "
            f"FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'"
            f"{_NOT_SELF_REFERRAL if prop == 'sources' else ''} "
            f"GROUP BY k ORDER BY n DESC LIMIT {int(limit)}",
            (site_id, start, end),
        )
        return [
            {"value": r["k"], "pageviews": r["n"], "visitors": r["u"]} for r in cur.fetchall()
        ]


def retention_sweep(days: int = 90) -> tuple[int, int]:
    """Slett rå-events eldre enn `days` dager — løftet i vilkårene (§10).

    Dags-aggregatene (daily_rollups, daily_breakdowns) beholdes, så historikken i
    dashbordet lever videre. Dager som mangler rollup forsegles FØRST, slik at ingen
    tall går tapt ved sletting. Returnerer (slettede events, forseglede dager)."""
    cutoff_day = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    cutoff = f"{cutoff_day} 00:00:00"
    day_expr = "to_char(ts, 'YYYY-MM-DD')" if _USE_PG else "substr(ts, 1, 10)"
    with _cursor() as cur:
        cur.execute(
            f"SELECT DISTINCT site_id, {day_expr} AS day FROM events WHERE ts < {P}",
            (cutoff,),
        )
        candidates = [(r["site_id"], r["day"]) for r in cur.fetchall()]
        cur.execute("SELECT site_id, day FROM daily_rollups")
        have = {(r["site_id"], str(r["day"])) for r in cur.fetchall()}
    missing = [c for c in candidates if c not in have]
    busy = False
    sealed = 0
    for site_id, day in missing:
        try:
            compute_rollup(site_id, day)  # writes the day's breakdowns too
            sealed += 1
        except DayLockBusy:               # only a site the crawler filter runs for can be busy
            log.warning("retention: day lock busy for site=%s day=%s; deleting nothing tonight", site_id, day)
            busy = True
    if busy:
        return 0, sealed                  # nothing is deleted before every old day is sealed; retried tomorrow
    # The per-day breakdowns (app/history.py) outlive the raw rows. Any day about to
    # lose its events or robot rows without them (missed nightly runs, data from
    # before the table existed) gets them now. Not counted in the return value.
    from app import history
    with _cursor() as cur:
        doomed = history._source_days(cur, before=cutoff_day)
        have_bd = history.days_with_breakdowns(cur, doomed[0][1], cutoff_day) if doomed else set()
    for site_id, day in doomed:
        if (site_id, day) not in have_bd and (site_id, day) not in missing:
            history.compute_breakdowns(site_id, day)
    with _cursor() as cur:
        # Produktlinjer først — FK peker på events (SQLite håndhever ikke cascade her).
        cur.execute(f"DELETE FROM event_items WHERE ts < {P}", (cutoff,))
        cur.execute(f"DELETE FROM events WHERE ts < {P}", (cutoff,))
        deleted = cur.rowcount
        # Robot counts are aggregates (no personal data), pruned on the same clock so
        # the table stays bounded; dashboard and API read at most 30 days back.
        cur.execute(f"DELETE FROM bot_daily WHERE day < {P}", (cutoff_day,))
    return deleted, sealed


def resolve_site(public_id: str) -> dict | None:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, domain FROM sites WHERE public_id = {P}",
            (public_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


# Ingest resolves the same handful of public ids on every single pageview.
# Short TTL, so a new site starts counting within a minute of being created.
# Unknown ids are cached too (a stale snippet on a busy page would otherwise
# query per hit); the size cap keeps random ids from growing the dict.
# NOT for authorization: ownership checks keep using resolve_site, which always
# reads the row (reassign_site changes tenant_id).
_SITE_CACHE_TTL = 60.0
_SITE_CACHE_MAX = 5000
_site_cache: dict[str, tuple[float, dict | None]] = {}


def resolve_site_cached(public_id: str) -> dict | None:
    now = time.monotonic()
    hit = _site_cache.get(public_id)
    if hit and now - hit[0] < _SITE_CACHE_TTL:
        return hit[1]
    site = resolve_site(public_id)
    if len(_site_cache) >= _SITE_CACHE_MAX:
        _site_cache.clear()
    _site_cache[public_id] = (now, site)
    return site


def get_public_site(public_id: str) -> dict | None:
    """Som resolve_site, men med public_dash-flagget. Egen funksjon så
    resolve_site (hot path i ingest) er uavhengig av kolonne-migreringen."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, domain, public_dash FROM sites WHERE public_id = {P}",
            (public_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def set_public_dash(public_id: str, tenant_id: int, on: bool) -> None:
    """Slå opt-in offentlig dashboard av/på — kun for egen tenant."""
    with _cursor() as cur:
        cur.execute(
            f"UPDATE sites SET public_dash = {P} WHERE public_id = {P} AND tenant_id = {P}",
            (1 if on else 0, public_id, tenant_id),
        )


def insert_event(site_id: int, ev: dict, items: list[dict] | None = None) -> None:
    """Lagre ett event. INGEN IP, INGEN cookie i `ev` — kun grove kategorier.

    `items` = ferdig-validerte produktlinjer (e-handel): name/qty/unit_price_cents.
    Beløp i øre. Vi ber aldri om ordre-ID eller kundedata, og lagrer ingen
    identifikatorer (ikke engang sku — ubrukte fritekstfelt er der ordre-ID-er havner)."""
    sql = (
        f"""INSERT INTO events
            (site_id, name, path, referrer_src, country, region, device, browser, os,
             utm_source, utm_medium, utm_campaign, visitor_hash, session_id,
             revenue_cents, currency, payment_method)
            VALUES ({P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P}, {P})"""
    )
    args = (
        site_id,
        ev.get("name", "pageview"),
        ev.get("path", "/"),
        ev.get("referrer_src"),
        ev.get("country"),
        ev.get("region"),
        ev.get("device"),
        ev.get("browser"),
        ev.get("os"),
        ev.get("utm_source"),
        ev.get("utm_medium"),
        ev.get("utm_campaign"),
        ev["visitor_hash"],
        ev.get("session_id"),
        ev.get("revenue_cents"),
        ev.get("currency"),
        ev.get("payment_method"),
    )
    with _cursor() as cur:
        if not items:
            cur.execute(sql, args)
            return
        if _USE_PG:
            cur.execute(sql + " RETURNING id", args)
            event_id = cur.fetchone()["id"]
        else:
            cur.execute(sql, args)
            event_id = cur.lastrowid
        cur.executemany(
            f"""INSERT INTO event_items
                (site_id, event_id, name, qty, unit_price_cents, currency)
                VALUES ({P}, {P}, {P}, {P}, {P}, {P})""",
            [
                (site_id, event_id, it["name"], it.get("qty", 1),
                 it.get("unit_price_cents", 0), ev.get("currency"))
                for it in items
            ],
        )


# Raw events are kept this many days (retention_sweep). A window that starts before
# the first day of the RAW_DAYS window is read from daily_breakdowns for its older
# days (app/history.py); every other window reads events exactly as before.
RAW_DAYS = 90


def _long(start: str) -> bool:
    return start < _period_window(RAW_DAYS)[0]


def _period_window(days: int, offset: int = 0) -> tuple[str, str]:
    """[start, end)-vindu (UTC) som dekker `days` kalenderdager t.o.m. i dag.
    offset=1 gir det FORRIGE like lange vinduet (for periodesammenligning).

    Naive UTC-strenger → samme SQL kjører identisk på Postgres og SQLite.
    """
    now = datetime.now(timezone.utc) - timedelta(days=days * offset)
    start = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d 00:00:00")
    end = (now + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
    return start, end


def month_window(label: str, offset: int = 0) -> tuple[str, str]:
    """[start, end)-vindu (UTC) for kalendermåneden "YYYY-MM"; offset=1 gir måneden før.

    UTC on purpose: tilse's monthly operations report uses the same UTC month, so
    the traffic numbers line up with the uptime numbers in the same report."""
    y, m = int(label[:4]), int(label[5:7]) - offset
    while m < 1:
        y, m = y - 1, m + 12
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01 00:00:00", f"{ny:04d}-{nm:02d}-01 00:00:00"


def kpis(
    site_id: int, days: int = 7, offset: int = 0, window: tuple[str, str] | None = None
) -> dict:
    """Lett KPI-sett (pv/unike/økter/flukt) for et vindu — brukes til
    forrige-periode-sammenligning uten å dra hele stats(). `window` overstyrer days/offset."""
    start, end = window or _period_window(days, offset)
    if _long(start):
        from app import history
        return history.kpis(site_id, start, end)
    where = f"site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'"
    args = (site_id, start, end)
    with _cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM events WHERE {where}", args)
        pv = cur.fetchone()["n"]
        cur.execute(f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE {where}", args)
        vis = cur.fetchone()["n"]
        cur.execute(
            f"SELECT visitor_hash, ts FROM events WHERE {where} ORDER BY visitor_hash, ts", args
        )
        sessions, bounces = _sessionize(cur.fetchall())
    return {
        "pageviews": pv,
        "visitors": vis,
        "sessions": sessions,
        "bounce_rate": round(bounces / sessions * 100) if sessions else 0,
    }


def _bucket_expr(unit: str) -> str:
    """SQL-uttrykk som trunkerer ts til dag/time, per backend."""
    if _USE_PG:
        fmt = "YYYY-MM-DD" if unit == "day" else "YYYY-MM-DD HH24"
        return f"to_char(ts, '{fmt}')"
    return f"substr(ts, 1, {10 if unit == 'day' else 13})"


def _bucket_labels(days: int, unit: str) -> list[str]:
    """Full liste over buckets (også tomme), så grafen blir sammenhengende."""
    now = datetime.now(timezone.utc)
    if unit == "hour":
        d = now.strftime("%Y-%m-%d")
        return [f"{d} {h:02d}" for h in range(now.hour + 1)]
    return [(now - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d") for i in range(days)]


_SESSION_GAP = 30 * 60  # 30 min inaktivitet = ny sesjon (analytics-standard)


def _epoch(ts) -> float:
    """ts er datetime (Postgres) eller str (SQLite) — normaliser til epoch-sekunder.
    Kun differanser brukes, så absolutt tidssone er likegyldig."""
    if isinstance(ts, str):
        return datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        ).timestamp()
    return ts.timestamp()


def _sessionize(rows) -> tuple[int, int]:
    """Tell sesjoner + bounces fra (visitor_hash, ts)-rader sortert på (visitor_hash, ts).

    En bounce = sesjon med nøyaktig én sidevisning. MERK: visitor_hash roterer
    daglig, så sesjoner krysser ikke midnatt (akseptabelt — intradag uansett)."""
    sessions = bounces = n_in = 0
    prev_v, prev_e = None, 0.0
    for r in rows:
        v, e = r["visitor_hash"], _epoch(r["ts"])
        if v != prev_v or (e - prev_e) > _SESSION_GAP:
            if n_in == 1:
                bounces += 1
            sessions += 1
            n_in = 1
        else:
            n_in += 1
        prev_v, prev_e = v, e
    if n_in == 1:
        bounces += 1
    return sessions, bounces


def stats(site_id: int, days: int = 7, window: tuple[str, str] | None = None) -> dict:
    """KPI-er + topp sider/kilder for et periodevindu.

    MERK: unike besøkende telles via daglig-roterende hash, så over flere dager
    summeres daglige unike (en gjenganger teller én gang per dag) — samme
    personvern-bevarende oppførsel som Plausible.
    `window` ([start, end) UTC) overstyrer days, f.eks. month_window("2026-09").
    A window reaching past the raw-data horizon reads its older days from
    daily_breakdowns (app/history.py).
    """
    start, end = window or _period_window(days)
    if _long(start):
        from app import history
        return history.stats(site_id, start, end)
    # Traffic-metrikk teller KUN sidevisninger — egendefinerte hendelser holdes utenfor.
    where = f"site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'"
    args = (site_id, start, end)
    with _cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM events WHERE {where}", args)
        pv = cur.fetchone()["n"]
        cur.execute(f"SELECT COUNT(DISTINCT visitor_hash) AS n FROM events WHERE {where}", args)
        vis = cur.fetchone()["n"]
        cur.execute(
            f"SELECT path, COUNT(*) AS n FROM events WHERE {where} "
            "GROUP BY path ORDER BY n DESC LIMIT 10",
            args,
        )
        top_paths = [dict(r) for r in cur.fetchall()]
        cur.execute(
            f"SELECT COALESCE(referrer_src, 'direkte') AS src, COUNT(*) AS n "
            f"FROM events WHERE {where}{_NOT_SELF_REFERRAL} GROUP BY src ORDER BY n DESC LIMIT 10",
            args,
        )
        top_src = [dict(r) for r in cur.fetchall()]

        # Breakdowns på enhet/nettleser/OS (kategorier fra UA, UA-en selv lagres ikke)
        breakdowns = {}
        for col in ("device", "browser", "os", "country", "region"):
            cur.execute(
                f"SELECT COALESCE({col}, 'ukjent') AS k, COUNT(*) AS n "
                f"FROM events WHERE {where} GROUP BY k ORDER BY n DESC LIMIT 10",
                args,
            )
            breakdowns[col] = [dict(r) for r in cur.fetchall()]

        # Kampanjer: kun events som faktisk har UTM-parametre
        cur.execute(
            f"SELECT COALESCE(utm_source,'') AS source, COALESCE(utm_medium,'') AS medium, "
            f"COALESCE(utm_campaign,'') AS campaign, COUNT(*) AS n, "
            f"COUNT(DISTINCT visitor_hash) AS visitors "
            f"FROM events WHERE {where} AND (utm_source IS NOT NULL OR utm_campaign IS NOT NULL) "
            "GROUP BY source, medium, campaign ORDER BY n DESC LIMIT 10",
            args,
        )
        campaigns = [dict(r) for r in cur.fetchall()]

        # Rader for sessionisering (visitor_hash + tid)
        cur.execute(
            f"SELECT visitor_hash, ts FROM events WHERE {where} ORDER BY visitor_hash, ts",
            args,
        )
        sess_rows = cur.fetchall()

    sessions, bounces = _sessionize(sess_rows)
    bounce_rate = round(bounces / sessions * 100) if sessions else 0
    views_per = round(pv / sessions, 1) if sessions else 0.0

    return {
        "pageviews": pv,
        "visitors": vis,
        "sessions": sessions,
        "bounce_rate": bounce_rate,
        "views_per_session": views_per,
        "top_paths": top_paths,
        "top_sources": top_src,
        "campaigns": campaigns,
        "devices": breakdowns["device"],
        "browsers": breakdowns["browser"],
        "os": breakdowns["os"],
        "countries": breakdowns["country"],
        "regions": breakdowns["region"],
    }


_EXPORT_DIMS = {
    "sider": "path",
    "kilder": "COALESCE(referrer_src, 'direkte')",
    "land": "COALESCE(country, 'ukjent')",
}


def export_breakdown(site_id: int, days: int, what: str) -> list[dict]:
    """Full (ulimitert) breakdown for CSV-eksport. `what` er hvitlistet."""
    dim = _EXPORT_DIMS[what]
    start, end = _period_window(days)
    with _cursor() as cur:
        cur.execute(
            f"SELECT {dim} AS k, COUNT(*) AS n, COUNT(DISTINCT visitor_hash) AS u "
            f"FROM events WHERE site_id = {P} AND ts >= {P} AND ts < {P} AND name = 'pageview'"
            f"{_NOT_SELF_REFERRAL if what == 'kilder' else ''} "
            "GROUP BY k ORDER BY n DESC",
            (site_id, start, end),
        )
        return [dict(r) for r in cur.fetchall()]


def _raw_series(site_id: int, days: int, unit: str, start: str, end: str) -> list[dict]:
    b = _bucket_expr(unit)
    where = (f"site_id = {P} AND ts >= {P} AND ts < {P} "
             "AND name = 'pageview'")
    with _cursor() as cur:
        cur.execute(
            f"SELECT {b} AS bucket, COUNT(*) AS pv, COUNT(DISTINCT visitor_hash) AS vis "
            f"FROM events WHERE {where} GROUP BY bucket ORDER BY bucket",
            (site_id, start, end),
        )
        found = {r["bucket"]: r for r in cur.fetchall()}
    out = []
    for label in _bucket_labels(days, unit):
        r = found.get(label)
        out.append(
            {
                "bucket": label,
                "pageviews": r["pv"] if r else 0,
                "visitors": r["vis"] if r else 0,
            }
        )
    return out


def timeseries(site_id: int, days: int = 7, unit: str | None = None) -> list[dict]:
    """Buckets med pv + unike, oppløsning etter vinduslengde: time (days=1),
    dag, eller uke (days >= 60). Tomme buckets fylles med 0.
    Eksplisitt unit="day" overstyrer uke-aggregeringen (CSV-eksport vil ha
    dagsoppløsning uansett periodelengde).

    Uke-unike = sum av dags-unike — EKSAKT, ikke tilnærmet: visitor_hash roterer
    daglig, så samme person har ulik hash hver dag og DISTINCT over uka gir
    samme tall som summen (jf. stats()-docstringen)."""
    forced = unit is not None
    unit = unit or ("hour" if days == 1 else "day")
    start, end = _period_window(days)
    if unit == "day" and _long(start):
        # Older days from the stored per-day totals; pageviews only (app/history.py).
        from app import history
        out = history.daily_series(site_id, days)
    else:
        out = _raw_series(site_id, days, unit, start, end)
    if days >= 60 and not forced:  # uke-buckets: bucket = mandagen i uka
        weeks: dict[str, dict] = {}
        for b_ in out:
            d = datetime.strptime(b_["bucket"], "%Y-%m-%d")
            monday = (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")
            w = weeks.setdefault(monday, {"bucket": monday, "pageviews": 0, "visitors": 0})
            w["pageviews"] += b_["pageviews"]
            w["visitors"] += b_["visitors"]
        return [weeks[k] for k in sorted(weeks)]
    return out


# ---------------------------------------------------------------- assistent
def assist_upsert_page(path: str, title: str, content: str) -> None:
    with _cursor() as cur:
        if _USE_PG:
            cur.execute(
                f"INSERT INTO assist_pages (path, title, content, fetched_at) "
                f"VALUES ({P}, {P}, {P}, now()) ON CONFLICT (path) DO UPDATE SET "
                f"title = EXCLUDED.title, content = EXCLUDED.content, fetched_at = now()",
                (path, title, content),
            )
        else:
            cur.execute(
                f"INSERT INTO assist_pages (path, title, content) VALUES ({P}, {P}, {P}) "
                f"ON CONFLICT (path) DO UPDATE SET title = excluded.title, "
                f"content = excluded.content, fetched_at = datetime('now')",
                (path, title, content),
            )


def assist_pages() -> list[dict]:
    with _cursor() as cur:
        cur.execute("SELECT path, title, content FROM assist_pages")
        return [dict(r) for r in cur.fetchall()]


def _assist_day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def assist_count(visitor: str) -> tuple[int, int]:
    """(meldinger fra denne besøkende i dag, totalt i dag). Gamle dager ryddes."""
    day = _assist_day()
    with _cursor() as cur:
        cur.execute(f"DELETE FROM assist_usage WHERE day < {P}", (day,))
        cur.execute(f"SELECT n FROM assist_usage WHERE day = {P} AND visitor = {P}", (day, visitor))
        r = cur.fetchone()
        used = r["n"] if r else 0
        cur.execute(f"SELECT COALESCE(SUM(n), 0) AS t FROM assist_usage WHERE day = {P}", (day,))
        total = int(cur.fetchone()["t"])
    return used, total


def assist_bump(visitor: str) -> None:
    day = _assist_day()
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO assist_usage (day, visitor, n) VALUES ({P}, {P}, 1) "
            f"ON CONFLICT (day, visitor) DO UPDATE SET n = assist_usage.n + 1",
            (day, visitor),
        )


# The random part of the daily visitor salt (see app/privacy.py). One row per UTC
# day; every row that is not today's is deleted the moment a new day's salt is
# made, and again by the daily `rollup` job in case a quiet night delayed that.
# Once the row is gone, that day's visitor hashes can no longer be recomputed by
# anyone, including us. Lazy schema like the throttle tables below.
_DAILY_SALTS_SCHEMA = """CREATE TABLE IF NOT EXISTS daily_salts (
    day  TEXT PRIMARY KEY,
    salt TEXT NOT NULL
)"""

_daily_salts_ready = False
_salt_cache: dict[str, str] = {}


def _ensure_daily_salts() -> None:
    global _daily_salts_ready
    if _daily_salts_ready:
        return
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _cursor() as cur:
        cur.execute(_DAILY_SALTS_SCHEMA)
        cur.execute("SELECT COUNT(*) AS n FROM daily_salts")
        if cur.fetchone()["n"] == 0:
            # Day of the switch only: events already stored today were hashed with
            # the legacy derived salt. Seeding today's row with the date string makes
            # privacy._effective_salt return that same value, so today's visitors are
            # not counted twice. The row is deleted tomorrow like any other.
            cur.execute(
                f"SELECT 1 AS x FROM events WHERE ts >= {P} LIMIT 1", (f"{today} 00:00:00",)
            )
            if cur.fetchone():
                cur.execute(
                    f"INSERT INTO daily_salts (day, salt) VALUES ({P}, {P}) "
                    "ON CONFLICT (day) DO NOTHING",
                    (today, today),
                )
    _daily_salts_ready = True


def daily_salt(now: datetime | None = None) -> str:
    """Today's random salt, created on first use. Cached per process, so the hot
    path (ingest) touches the table once a day."""
    day = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    cached = _salt_cache.get(day)
    if cached:
        return cached
    _ensure_daily_salts()
    with _cursor() as cur:
        # Two workers racing at midnight: one insert wins, both read the same row.
        cur.execute(
            f"INSERT INTO daily_salts (day, salt) VALUES ({P}, {P}) ON CONFLICT (day) DO NOTHING",
            (day, secrets.token_hex(32)),
        )
        cur.execute(f"SELECT salt FROM daily_salts WHERE day = {P}", (day,))
        salt = cur.fetchone()["salt"]
        cur.execute(f"DELETE FROM daily_salts WHERE day <> {P}", (day,))
    _salt_cache.clear()  # yesterday's salt must not linger in memory either
    _salt_cache[day] = salt
    return salt


def purge_old_salts() -> int:
    """Delete every salt that is not today's. Returns rows deleted."""
    _ensure_daily_salts()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _cursor() as cur:
        cur.execute(f"DELETE FROM daily_salts WHERE day <> {P}", (today,))
        n = cur.rowcount
    for day in [d for d in _salt_cache if d != today]:
        del _salt_cache[day]
    return n


def blind_legacy_hashes(apply: bool = False) -> dict:
    """One-off: cut the link between stored visitor hashes and the legacy salt.

    Hashes written before the random salt existed can still be recomputed from
    SPORLOS_SALT_SECRET + the date. This replaces each of them with
    sha256(throwaway_key + hash), one UTC day per transaction. The key lives only
    in this call and is never stored, so the result cannot be recomputed from
    anything. Equal hashes stay equal within a day, so visitor counts, sessions
    and bounce rates read exactly as before; sealed rollups hold counts only and
    are not touched.

    Only days BEFORE today are processed: blinding half a day would split that
    day's visitors in two. Dry run unless `apply`. Returns {days, events}."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    day_expr = "to_char(ts, 'YYYY-MM-DD')" if _USE_PG else "substr(ts, 1, 10)"
    with _cursor() as cur:
        cur.execute(
            f"SELECT {day_expr} AS day, COUNT(*) AS n FROM events WHERE ts < {P} "
            "GROUP BY 1 ORDER BY 1",
            (f"{today} 00:00:00",),
        )
        days = [(r["day"], r["n"]) for r in cur.fetchall()]
    total = sum(n for _, n in days)
    if not apply:
        return {"days": len(days), "events": total, "applied": False}
    key = secrets.token_hex(32)
    for day, _ in days:
        d = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        start, end = f"{day} 00:00:00", (d + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
        with _cursor() as cur:
            if _USE_PG:
                cur.execute(
                    "UPDATE events SET visitor_hash = "
                    "encode(sha256(convert_to(%s || visitor_hash, 'UTF8')), 'hex') "
                    "WHERE ts >= %s AND ts < %s",
                    (key, start, end),
                )
            else:
                cur.execute(
                    "SELECT DISTINCT visitor_hash FROM events WHERE ts >= ? AND ts < ?",
                    (start, end),
                )
                for r in cur.fetchall():
                    old = r["visitor_hash"]
                    new = hashlib.sha256(f"{key}{old}".encode()).hexdigest()
                    cur.execute(
                        "UPDATE events SET visitor_hash = ? "
                        "WHERE visitor_hash = ? AND ts >= ? AND ts < ?",
                        (new, old, start, end),
                    )
    return {"days": len(days), "events": total, "applied": True}


def _ip_key(ip: str) -> str:
    """Throttle bucket key for an IP. The raw address is never written to the
    database: "never stores IP addresses" has to hold for our own signup and
    password-reset forms too, not only for customers' visitors."""
    pepper = os.environ.get("SPORLOS_SALT_SECRET", "")
    return hashlib.sha256(f"{daily_salt()}|{pepper}|throttle|{ip}".encode()).hexdigest()


# /signup sender bekreftelses-e-post til hvilken som helst adresse innsenderen
# oppgir. Uten tak er ruta en gratis e-postkanon mot fremmede — misbrukt 20.–21.07.2026
# (12 bounces fra Workspace-relayet, ukjent antall levert). Lazy skjema som resten:
# deploy kjører ikke `manage init`.
_SIGNUP_THROTTLE_SCHEMA = """CREATE TABLE IF NOT EXISTS signup_throttle (
    hour TEXT NOT NULL,
    ip   TEXT NOT NULL,
    n    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (hour, ip)
)"""

_signup_throttle_ready = False


def _signup_hour() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")


def _ensure_signup_throttle() -> None:
    global _signup_throttle_ready
    if _signup_throttle_ready:
        return
    with _cursor() as cur:
        cur.execute(_SIGNUP_THROTTLE_SCHEMA)
        # Rows written before keys were hashed hold raw addresses (a key is 64 hex chars).
        cur.execute("DELETE FROM signup_throttle WHERE length(ip) < 64")
    _signup_throttle_ready = True


def signup_attempts(ip: str) -> tuple[int, int]:
    """(e-poster utløst fra denne IP-en denne timen, totalt denne timen). Rydder gamle timer."""
    _ensure_signup_throttle()
    hour = _signup_hour()
    ip = _ip_key(ip)
    with _cursor() as cur:
        cur.execute(f"DELETE FROM signup_throttle WHERE hour < {P}", (hour,))
        cur.execute(f"SELECT n FROM signup_throttle WHERE hour = {P} AND ip = {P}", (hour, ip))
        r = cur.fetchone()
        used = r["n"] if r else 0
        cur.execute(f"SELECT COALESCE(SUM(n), 0) AS t FROM signup_throttle WHERE hour = {P}", (hour,))
        total = int(cur.fetchone()["t"])
    return used, total


def signup_bump(ip: str) -> None:
    _ensure_signup_throttle()
    hour = _signup_hour()
    ip = _ip_key(ip)
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO signup_throttle (hour, ip, n) VALUES ({P}, {P}, 1) "
            f"ON CONFLICT (hour, ip) DO UPDATE SET n = signup_throttle.n + 1",
            (hour, ip),
        )


# /forgot svarer likt uansett om kontoen finnes (ingen e-post-enumerering), men
# uten tak kan ruta brukes til å spamme en vilkårlig ekte innboks med
# tilbakestillings-e-poster, eller som samme type gratis utgående kanal mot
# Workspace-relayet som /signup ble misbrukt til 20.–21.07.2026. Egen tabell
# (ikke gjenbruk av signup_throttle): /forgot trenger i tillegg et
# per-mål-e-post-tak, som signup ikke har bruk for — `kind` skiller
# IP-bøtta fra e-post-bøtta i samme lille tabell. Lazy skjema som resten.
_FORGOT_THROTTLE_SCHEMA = """CREATE TABLE IF NOT EXISTS forgot_throttle (
    hour TEXT NOT NULL,
    kind TEXT NOT NULL,
    key  TEXT NOT NULL,
    n    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (hour, kind, key)
)"""

_forgot_throttle_ready = False


def _forgot_hour() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")


def _ensure_forgot_throttle() -> None:
    global _forgot_throttle_ready
    if _forgot_throttle_ready:
        return
    with _cursor() as cur:
        cur.execute(_FORGOT_THROTTLE_SCHEMA)
        # Same cleanup as signup_throttle: raw addresses from before keys were hashed.
        cur.execute("DELETE FROM forgot_throttle WHERE kind = 'ip' AND length(key) < 64")
    _forgot_throttle_ready = True


def forgot_email_hash(email: str) -> str:
    """sha256 av mål-e-posten — aldri lagre eller logge den rå, samme idiom som api_keys."""
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def forgot_attempts(ip: str, email: str) -> tuple[int, int, int]:
    """(forsøk fra denne IP-en, forsøk mot denne e-posten, totalt) denne timen.

    Rydder gamle timer. Rent lesende — teller bumpes separat i forgot_bump,
    kun for forsøk som faktisk sender en e-post (se kaller i main.forgot)."""
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    ip = _ip_key(ip)
    email_key = forgot_email_hash(email)
    with _cursor() as cur:
        cur.execute(f"DELETE FROM forgot_throttle WHERE hour < {P}", (hour,))
        cur.execute(
            f"SELECT n FROM forgot_throttle WHERE hour = {P} AND kind = 'ip' AND key = {P}",
            (hour, ip),
        )
        r = cur.fetchone()
        used_ip = r["n"] if r else 0
        cur.execute(
            f"SELECT n FROM forgot_throttle WHERE hour = {P} AND kind = 'email' AND key = {P}",
            (hour, email_key),
        )
        r = cur.fetchone()
        used_email = r["n"] if r else 0
        cur.execute(
            f"SELECT COALESCE(SUM(n), 0) AS t FROM forgot_throttle WHERE hour = {P} AND kind = 'ip'",
            (hour,),
        )
        total = int(cur.fetchone()["t"])
    return used_ip, used_email, total


def forgot_bump(ip: str, email: str) -> None:
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    ip = _ip_key(ip)
    email_key = forgot_email_hash(email)
    with _cursor() as cur:
        for kind, key in (("ip", ip), ("email", email_key)):
            cur.execute(
                f"INSERT INTO forgot_throttle (hour, kind, key, n) VALUES ({P}, {P}, {P}, 1) "
                f"ON CONFLICT (hour, kind, key) DO UPDATE SET n = forgot_throttle.n + 1",
                (hour, kind, key),
            )



# Failed logins share the forgot_throttle table (same hourly buckets and hashed
# keys) under their own kinds, so /forgot's global 'ip' total is unaffected.
def login_failures(ip: str, email: str) -> tuple[int, int]:
    """(failed logins from this IP, failed logins against this address) this hour."""
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    keys = (("login_ip", _ip_key(ip)), ("login_email", forgot_email_hash(email)))  # before the cursor: _ip_key reads the DB
    out = []
    with _cursor() as cur:
        cur.execute(f"DELETE FROM forgot_throttle WHERE hour < {P}", (hour,))
        for kind, key in keys:
            cur.execute(
                f"SELECT n FROM forgot_throttle WHERE hour = {P} AND kind = {P} AND key = {P}",
                (hour, kind, key),
            )
            r = cur.fetchone()
            out.append(r["n"] if r else 0)
    return out[0], out[1]


def login_fail_bump(ip: str, email: str) -> None:
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    keys = (("login_ip", _ip_key(ip)), ("login_email", forgot_email_hash(email)))
    with _cursor() as cur:
        for kind, key in keys:
            cur.execute(
                f"INSERT INTO forgot_throttle (hour, kind, key, n) VALUES ({P}, {P}, {P}, 1) "
                f"ON CONFLICT (hour, kind, key) DO UPDATE SET n = forgot_throttle.n + 1",
                (hour, kind, key),
            )

def sites_by_domains(domains: list[str]) -> list[dict]:
    """id+domene for et sett domener — brukes av forsidens «måler allerede»-chips."""
    if not domains:
        return []
    ph = ",".join([P] * len(domains))
    with _cursor() as cur:
        cur.execute(f"SELECT id, domain FROM sites WHERE domain IN ({ph})", tuple(domains))
        return [dict(r) for r in cur.fetchall()]


# --- Søk (SEO/GEO): GSC/Bing-aggregater + AI-henvisninger --------------------

# GSC leverer tall 1–2 døgn på etterskudd — søke-vinduer slutter derfor i
# forgårs, ellers blir «siste 7 dager» systematisk 2 tomme dager kortere enn
# forrige vindu og hver delta lyver.
SEARCH_LAG_DAYS = 2

# AI-assistenter som sender henvisningstrafikk (GEO-signalet). referrer_src er
# normalisert til ren host ved ingest; www-varianter genereres i _ai_hosts().
AI_SOURCES = (
    "chatgpt.com", "chat.openai.com", "perplexity.ai", "claude.ai",
    "gemini.google.com", "bard.google.com", "copilot.microsoft.com",
    "you.com", "poe.com", "phind.com", "chat.mistral.ai", "grok.com",
    "chat.deepseek.com",
)

# The assistants tag outbound links with utm_source and often send NO referrer
# (native apps, rel=noreferrer) — measured 2026-09-18: ~2/3 of AI visits arrived
# that way and showed up only under Campaigns. utm_source is matched against the
# hosts above plus these short forms, mapped to the canonical host for display.
AI_UTM_ALIASES = {
    "chatgpt": "chatgpt.com", "openai": "chatgpt.com",
    "perplexity": "perplexity.ai", "claude": "claude.ai",
    "gemini": "gemini.google.com", "copilot": "copilot.microsoft.com",
    "copilot.com": "copilot.microsoft.com", "grok": "grok.com",
    "deepseek": "chat.deepseek.com", "mistral": "chat.mistral.ai",
    "phind": "phind.com", "poe": "poe.com",
}

# Én DDL for begge backends: BIGINT/DATE/REAL har riktig affinity i SQLite,
# og composite PK + REFERENCES er felles dialekt.
_SEARCH_SCHEMA = """CREATE TABLE IF NOT EXISTS search_stats (
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    day         DATE NOT NULL,
    source      TEXT NOT NULL,
    dim         TEXT NOT NULL,
    key         TEXT NOT NULL DEFAULT '',
    clicks      BIGINT NOT NULL DEFAULT 0,
    impressions BIGINT NOT NULL DEFAULT 0,
    position    REAL,
    PRIMARY KEY (site_id, day, source, dim, key)
)"""

# Per-site GSC-kobling via kundens egen Google-konto («Koble til Search
# Console»-knappen). refresh_token lagres Fernet-kryptert (app/seo.py).
_SEARCH_CONN_SCHEMA = """CREATE TABLE IF NOT EXISTS search_connections (
    site_id       BIGINT PRIMARY KEY REFERENCES sites(id),
    provider      TEXT NOT NULL DEFAULT 'google',
    refresh_token TEXT NOT NULL,
    gsc_property  TEXT,
    connected_email TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""

# IndexNow: hvilke sitemap-URL-er vi allerede har pinget (app/indexnow.py).
_INDEXNOW_SCHEMA = """CREATE TABLE IF NOT EXISTS indexnow_seen (
    url     TEXT PRIMARY KEY,
    seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""

_search_ready = False


def ensure_search_schema() -> None:
    """Selvhelende: deploy kjører ikke `manage init`, så tabellene opprettes lazily
    ved første lesning/synk i stedet for å 500-e dashbordet etter merge."""
    global _search_ready
    if _search_ready:
        return
    with _cursor() as cur:
        cur.execute(_SEARCH_SCHEMA)
        cur.execute(_SEARCH_CONN_SCHEMA)
        cur.execute(_INDEXNOW_SCHEMA)
    _search_ready = True


def _search_days(days: int, offset: int = 0) -> tuple[str, str]:
    """Inklusivt [start, end]-vindu av hele dager, forskjøvet SEARCH_LAG_DAYS bakover."""
    end = datetime.now(timezone.utc).date() - timedelta(days=SEARCH_LAG_DAYS + days * offset)
    start = end - timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def _ai_hosts() -> tuple[str, ...]:
    return AI_SOURCES + tuple("www." + s for s in AI_SOURCES)


def seo_sites() -> list[dict]:
    """Alle sites i instansen for seo-sync. The instance-wide GSC/Bing/GMC keys may
    only be used for the operator's tenants: seo.sync filters on tenant_id."""
    with _cursor() as cur:
        cur.execute("SELECT id, tenant_id, domain FROM sites ORDER BY domain")
        return [dict(r) for r in cur.fetchall()]


def upsert_search_rows(rows: list[tuple]) -> None:
    """Rader: (site_id, day, source, dim, key, clicks, impressions, position).
    Idempotent — GSC etterjusterer ferske dager, så synk overskriver alltid."""
    if not rows:
        return
    ensure_search_schema()
    with _cursor() as cur:
        cur.executemany(
            f"""INSERT INTO search_stats
                  (site_id, day, source, dim, key, clicks, impressions, position)
                VALUES ({P}, {P}, {P}, {P}, {P}, {P}, {P}, {P})
                ON CONFLICT (site_id, day, source, dim, key) DO UPDATE SET
                  clicks = excluded.clicks, impressions = excluded.impressions,
                  position = excluded.position""",
            rows,
        )


def set_search_connection(site_id: int, refresh_token_enc: str,
                          gsc_property: str | None, email: str | None) -> None:
    """Lagre/erstatt OAuth-kobling for en site. Token er ferdig kryptert."""
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute(
            f"""INSERT INTO search_connections (site_id, refresh_token, gsc_property, connected_email)
                VALUES ({P}, {P}, {P}, {P})
                ON CONFLICT (site_id) DO UPDATE SET
                  refresh_token = excluded.refresh_token,
                  gsc_property = excluded.gsc_property,
                  connected_email = excluded.connected_email""",
            (site_id, refresh_token_enc, gsc_property, email),
        )


def get_search_connection(site_id: int) -> dict | None:
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute(f"SELECT * FROM search_connections WHERE site_id = {P}", (site_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def delete_search_connection(site_id: int) -> None:
    """Tenant-sjekken gjøres av kalleren (site er alt resolvet mot innlogget tenant)."""
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute(f"DELETE FROM search_connections WHERE site_id = {P}", (site_id,))


def search_connections_all() -> list[dict]:
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute("SELECT * FROM search_connections")
        return [dict(r) for r in cur.fetchall()]


def indexnow_filter_new(urls: list[str]) -> list[str]:
    """Returner URL-ene vi IKKE har pinget før, og marker dem som sett.
    Kalles ETTER vellykket ping? Nei — vi markerer optimistisk her; en feilet
    ping fanges av neste sitemap-endring. Enkelt > perfekt for dette formålet."""
    if not urls:
        return []
    ensure_search_schema()
    fresh = []
    with _cursor() as cur:
        for u in urls:
            cur.execute(f"SELECT 1 FROM indexnow_seen WHERE url = {P}", (u,))
            if cur.fetchone() is None:
                fresh.append(u)
                cur.execute(f"INSERT INTO indexnow_seen (url) VALUES ({P})", (u,))
    return fresh


def has_search(site_id: int) -> bool:
    """Har siten noen gang fått søkedata? Styrer om Søk-seksjonen vises (all-time,
    samme gate-filosofi som has_ecommerce)."""
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute(f"SELECT 1 FROM search_stats WHERE site_id = {P} LIMIT 1", (site_id,))
        return cur.fetchone() is not None


def search_kpis(site_id: int, days: int = 7, offset: int = 0) -> dict:
    """Sum per kilde over lag-justert vindu. position = visnings-vektet snitt (google)."""
    ensure_search_schema()
    start, end = _search_days(days, offset)
    out = {"google": {"clicks": 0, "impressions": 0, "position": None},
           "bing": {"clicks": 0, "impressions": 0},
           "gmc": {"clicks": 0, "impressions": 0}}
    with _cursor() as cur:
        cur.execute(
            f"""SELECT source, SUM(clicks) AS c, SUM(impressions) AS i,
                       SUM(position * impressions) AS pw
                FROM search_stats
                WHERE site_id = {P} AND dim = 'total' AND day >= {P} AND day <= {P}
                GROUP BY source""",
            (site_id, start, end),
        )
        for r in cur.fetchall():
            s = out.get(r["source"])
            if s is None:
                continue
            s["clicks"], s["impressions"] = int(r["c"] or 0), int(r["i"] or 0)
            if r["source"] == "google" and s["impressions"] and r["pw"]:
                s["position"] = round(float(r["pw"]) / s["impressions"], 1)
    return out


def search_top(site_id: int, days: int, dim: str, limit: int = 10, offset: int = 0) -> list[dict]:
    """Topp søkeord ('query') eller sider ('page') fra Google over lag-justert vindu.
    offset=1 gir forrige like lange vindu (for endringssammenligning)."""
    ensure_search_schema()
    start, end = _search_days(days, offset)
    with _cursor() as cur:
        cur.execute(
            f"""SELECT key AS k, SUM(clicks) AS c, SUM(impressions) AS i,
                       SUM(position * impressions) AS pw
                FROM search_stats
                WHERE site_id = {P} AND source = 'google' AND dim = {P}
                  AND day >= {P} AND day <= {P}
                GROUP BY key ORDER BY c DESC, i DESC LIMIT {int(limit)}""",
            (site_id, dim, start, end),
        )
        rows = []
        for r in cur.fetchall():
            imp = int(r["i"] or 0)
            rows.append({
                "k": r["k"], "clicks": int(r["c"] or 0), "impressions": imp,
                "position": round(float(r["pw"]) / imp, 1) if imp and r["pw"] else None,
            })
        return rows


def _ai_where() -> tuple[str, tuple]:
    """SQL predicate + params for «this pageview came from an AI assistant»:
    referrer host OR utm_source (see AI_UTM_ALIASES for why both)."""
    hosts = _ai_hosts()
    utms = hosts + tuple(AI_UTM_ALIASES)
    return (
        f"(referrer_src IN ({','.join([P] * len(hosts))})"
        f" OR LOWER(utm_source) IN ({','.join([P] * len(utms))}))",
        hosts + utms,
    )


def _ai_key(referrer_src: str | None, utm_source: str | None) -> str:
    """Canonical AI host (no www.) for display. Referrer wins over utm_source."""
    if referrer_src and referrer_src in _ai_hosts():
        return referrer_src.removeprefix("www.")
    utm = (utm_source or "").lower().removeprefix("www.")
    return AI_UTM_ALIASES.get(utm, utm)


def ai_referrals(site_id: int, days: int = 7, offset: int = 0) -> dict:
    """Besøk henvist fra AI-assistenter — live events-vindu (ingen GSC-lag her)."""
    start, end = _period_window(days, offset)
    if _long(start):
        from app import history
        return history.ai_referrals(site_id, start, end)
    pred, params = _ai_where()
    with _cursor() as cur:
        cur.execute(
            f"""SELECT COUNT(DISTINCT visitor_hash) AS u, COUNT(*) AS n
                FROM events
                WHERE site_id = {P} AND ts >= {P} AND ts < {P}
                  AND name = 'pageview' AND {pred}""",
            (site_id, start, end, *params),
        )
        r = cur.fetchone()
        return {"visitors": int(r["u"] or 0), "views": int(r["n"] or 0)}


def ai_referral_sources(site_id: int, days: int = 7, limit: int = 8) -> list[dict]:
    """Hvilke AI-assistenter som sender trafikken — for Søk-seksjonen på site-siden."""
    start, end = _period_window(days)
    if _long(start):
        from app import history
        return history.ai_referral_sources(site_id, start, end, limit)
    pred, params = _ai_where()
    with _cursor() as cur:
        cur.execute(
            f"""SELECT referrer_src AS r, LOWER(utm_source) AS s, visitor_hash AS v,
                       COUNT(*) AS n
                FROM events
                WHERE site_id = {P} AND ts >= {P} AND ts < {P}
                  AND name = 'pageview' AND {pred}
                GROUP BY referrer_src, LOWER(utm_source), visitor_hash""",
            (site_id, start, end, *params),
        )
        # Referrer and utm spellings of one assistant fold into one row; merged here
        # (not in SQL) so a visitor seen under both is still counted once.
        seen: dict[str, set] = {}
        views: dict[str, int] = {}
        for row in cur.fetchall():
            k = _ai_key(row["r"], row["s"])
            seen.setdefault(k, set()).add(row["v"])
            views[k] = views.get(k, 0) + int(row["n"] or 0)
    out = [{"k": k, "u": len(v), "n": views[k]} for k, v in seen.items()]
    out.sort(key=lambda a: (-a["u"], -a["n"], a["k"]))
    return out[: int(limit)]


def seo_overview(tenant_id: int, days: int = 7) -> list[dict]:
    """Én rad per site for flåtesiden /app/seo: Google-klikk (m/ forrige vindu for
    delta), visninger, vektet posisjon, Bing-klikk og AI-besøk. Grupperte spørringer
    uavhengig av antall sites, samme filosofi som overview_stats()."""
    ensure_search_schema()
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, public_id, domain FROM sites WHERE tenant_id = {P} ORDER BY domain",
            (tenant_id,),
        )
        sites = {
            r["id"]: {**dict(r), "clicks": 0, "impressions": 0, "position": None,
                      "prev_clicks": 0, "bing_clicks": 0, "ai": 0, "prev_ai": 0}
            for r in cur.fetchall()
        }
        if not sites:
            return []
        ids = tuple(sites)
        idph = ",".join([P] * len(ids))
        for off, ckey in ((0, "clicks"), (1, "prev_clicks")):
            start, end = _search_days(days, off)
            cur.execute(
                f"""SELECT site_id, source, SUM(clicks) AS c, SUM(impressions) AS i,
                           SUM(position * impressions) AS pw
                    FROM search_stats
                    WHERE site_id IN ({idph}) AND dim = 'total'
                      AND day >= {P} AND day <= {P}
                    GROUP BY site_id, source""",
                (*ids, start, end),
            )
            for r in cur.fetchall():
                s = sites[r["site_id"]]
                if r["source"] == "google":
                    s[ckey] = int(r["c"] or 0)
                    if off == 0:
                        s["impressions"] = int(r["i"] or 0)
                        if s["impressions"] and r["pw"]:
                            s["position"] = round(float(r["pw"]) / s["impressions"], 1)
                elif off == 0 and r["source"] == "bing":
                    s["bing_clicks"] = int(r["c"] or 0)
        ai_pred, ai_params = _ai_where()
        for off, akey in ((0, "ai"), (1, "prev_ai")):
            start, end = _period_window(days, off)
            cur.execute(
                f"""SELECT site_id, COUNT(DISTINCT visitor_hash) AS u
                    FROM events
                    WHERE site_id IN ({idph}) AND ts >= {P} AND ts < {P}
                      AND name = 'pageview' AND {ai_pred}
                    GROUP BY site_id""",
                (*ids, start, end, *ai_params),
            )
            for r in cur.fetchall():
                sites[r["site_id"]][akey] = int(r["u"] or 0)
    out = list(sites.values())
    out.sort(key=lambda s: (-s["clicks"], -s["ai"], s["domain"]))
    return out


# --- Self-serve deletion (a site, or the whole account) ------------------------

# Every table that holds rows for one site, children before parents (event_items
# points at events). search_stats and search_connections are created lazily and
# `anchors` is unused schema that exists only in Postgres (see
# scripts/purge_bot_signups.py), so tables missing from this database are skipped:
# the list names everything that could ever hold a site's rows.
# On-chain anchors hold only Merkle roots over many sites' daily rollup hashes, and
# every rollup row stores its own inclusion proof (app/anchor.py), so deleting one
# site's rollups breaks no other site's proof and leaves nothing on chain to delete.
SITE_TABLES = (
    "event_items",
    "events",
    "goals",
    "site_notes",
    "funnels",
    "daily_rollups",
    "daily_breakdowns",
    "search_stats",
    "search_connections",
    "anchors",
    "bot_daily",
)


def _table_exists(cur, name: str) -> bool:
    if _USE_PG:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL AS x", (name,))
        return bool(cur.fetchone()["x"])
    cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,))
    return cur.fetchone() is not None


def _delete_sites(cur, site_ids: list[int]) -> dict[str, int]:
    """Delete these sites and all their rows on the caller's cursor (one transaction).
    Returns rows deleted per table."""
    counts: dict[str, int] = {}
    if not site_ids:
        return counts
    ph = ",".join([P] * len(site_ids))
    for table in SITE_TABLES:
        if _table_exists(cur, table):
            cur.execute(f"DELETE FROM {table} WHERE site_id IN ({ph})", tuple(site_ids))
            counts[table] = cur.rowcount
    cur.execute(f"DELETE FROM sites WHERE id IN ({ph})", tuple(site_ids))
    counts["sites"] = cur.rowcount
    return counts


def delete_site(site_id: int, tenant_id: int) -> dict[str, int] | None:
    """Delete one site and everything stored for it, in one transaction. The tenant
    check is part of the same transaction, so another tenant's site is never
    touched. None if the site isn't this tenant's; else rows deleted per table."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, public_id FROM sites WHERE id = {P} AND tenant_id = {P}",
            (site_id, tenant_id),
        )
        row = cur.fetchone()
        if not row:
            return None
        row = dict(row)
        counts = _delete_sites(cur, [row["id"]])
    _site_cache.pop(row["public_id"], None)  # ingest stops counting it right away
    return counts


def tenant_brand(tenant_id: int) -> str | None:
    """Slug of the front the account was made on. None (older accounts) means Sporløs."""
    with _cursor() as cur:
        cur.execute(f"SELECT brand FROM tenants WHERE id = {P}", (tenant_id,))
        row = cur.fetchone()
    return row["brand"] if row else None


def set_tenant_brand(tenant_id: int, brand: str) -> None:
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET brand = {P} WHERE id = {P}", (brand, tenant_id))


def tenant_emails(tenant_id: int) -> list[str]:
    with _cursor() as cur:
        cur.execute(f"SELECT email FROM users WHERE tenant_id = {P} ORDER BY id", (tenant_id,))
        return [r["email"] for r in cur.fetchall()]


def delete_tenant(tenant_id: int) -> dict[str, int]:
    """Delete a whole account in one transaction: every site with all its rows (as
    delete_site), the API keys, open invites, the users with their Google/Microsoft
    logins and outstanding reset links, and the tenant row. Returns rows deleted per table.

    Nothing here touches Stripe or Vipps: the caller refuses while a paid
    subscription runs, and invoices live with Stripe/Vipps/Fiken, not here."""
    with _cursor() as cur:
        counts, sites = _delete_tenant(cur, tenant_id)
    for s in sites:
        _site_cache.pop(s["public_id"], None)
    return counts


def _delete_tenant(cur, tenant_id: int) -> tuple[dict[str, int], list[dict]]:
    """The body of delete_tenant on the caller's cursor (one transaction). Returns rows
    deleted per table and the deleted sites (the caller drops them from the cache)."""
    cur.execute(f"SELECT id, public_id FROM sites WHERE tenant_id = {P}", (tenant_id,))
    sites = [dict(r) for r in cur.fetchall()]
    counts = _delete_sites(cur, [s["id"] for s in sites])
    cur.execute(f"SELECT id, email FROM users WHERE tenant_id = {P}", (tenant_id,))
    users = [dict(r) for r in cur.fetchall()]
    uids = [u["id"] for u in users]
    emails = [u["email"] for u in users]
    if uids:
        ph = ",".join([P] * len(uids))
        # Explicit: SQLite runs without foreign_keys=ON, so ON DELETE CASCADE is not enforced there.
        cur.execute(f"DELETE FROM user_identities WHERE user_id IN ({ph})", tuple(uids))
        counts["user_identities"] = cur.rowcount
        cur.execute(f"DELETE FROM reset_tokens WHERE email IN ({ph})", tuple(emails))
        counts["reset_tokens"] = cur.rowcount
    cur.execute(f"DELETE FROM api_keys WHERE tenant_id = {P}", (tenant_id,))
    counts["api_keys"] = cur.rowcount
    cur.execute(f"DELETE FROM invites WHERE tenant_id = {P}", (tenant_id,))
    counts["invites"] = cur.rowcount
    cur.execute(f"DELETE FROM users WHERE tenant_id = {P}", (tenant_id,))
    counts["users"] = cur.rowcount
    cur.execute(f"DELETE FROM tenants WHERE id = {P}", (tenant_id,))
    counts["tenants"] = cur.rowcount
    return counts, sites



# --- Robots and AI agents (bot_daily) -------------------------------------------------
# Ingest never stores a non-human hit in `events`; it adds one to an aggregate row here
# instead. See db/schema.sql for the table and app/useragent.BOT_CLASSES for classes.
BOT_PATH_CLASSES = frozenset({"ai", "search", "agent"})
# Distinct non-empty paths per site per day. Beyond it a hit on a NEW path counts under
# path '' (the class/agent total stays right; only the page breakdown stops growing),
# so nobody can grow the table without bound by posting random paths.
BOT_PATH_CAP = 200


def add_bot_counts(counts: dict[tuple, int]) -> None:
    """Add buffered robot hits: {(site_id, 'YYYY-MM-DD', class, agent, path): n}.

    Additive (upsert-increment), so several processes or a re-flush after a crash
    never overwrite each other. Keys are sorted so concurrent flushes lock rows in the
    same order on Postgres."""
    if not counts:
        return
    paths_today: dict[tuple, int] = {}
    with _cursor() as cur:
        for (site_id, day, cls, agent, path), n in sorted(counts.items()):
            if path and cls not in BOT_PATH_CLASSES:
                path = ""
            if path:
                cur.execute(
                    f"""UPDATE bot_daily SET n = n + {P} WHERE site_id = {P} AND day = {P}
                          AND bot_class = {P} AND agent = {P} AND path = {P}""",
                    (n, site_id, day, cls, agent, path),
                )
                if cur.rowcount:
                    continue
                key = (site_id, day)
                if key not in paths_today:
                    cur.execute(
                        f"""SELECT COUNT(*) AS c FROM bot_daily
                            WHERE site_id = {P} AND day = {P} AND path <> ''""",
                        (site_id, day),
                    )
                    paths_today[key] = int(cur.fetchone()["c"])
                if paths_today[key] >= BOT_PATH_CAP:
                    path = ""
                else:
                    paths_today[key] += 1
            cur.execute(
                f"""INSERT INTO bot_daily (site_id, day, bot_class, agent, path, n)
                    VALUES ({P}, {P}, {P}, {P}, {P}, {P})
                    ON CONFLICT (site_id, day, bot_class, agent, path)
                    DO UPDATE SET n = bot_daily.n + excluded.n""",
                (site_id, day, cls, agent, path, n),
            )


def _bot_days(days: int) -> tuple[str, str]:
    """Inclusive [first, last] day (UTC) for the last `days` calendar days incl. today,
    the same window as _period_window."""
    today = datetime.now(timezone.utc).date()
    return (today - timedelta(days=days - 1)).isoformat(), today.isoformat()


def first_bot_day(site_id: int) -> str | None:
    """First day (YYYY-MM-DD) a robot was counted for this site, or None if never.
    Gates the dashboard section and tells it when counting started."""
    with _cursor() as cur:
        cur.execute(f"SELECT MIN(day) AS d FROM bot_daily WHERE site_id = {P}", (site_id,))
        row = cur.fetchone()
        # Postgres returns a date (day is DATE there), SQLite a string: normalise.
        return str(row["d"])[:10] if row and row["d"] else None


def bot_summary(site_id: int, days: int = 7, limit: int = 10) -> dict:
    """Robot hits for the period: total, per class, top agents, and the pages AI
    crawlers fetched. `n` counts hits (beacons), not visitors: robots get no hash."""
    first, last = _bot_days(days)
    if _long(f"{first} 00:00:00"):
        from app import history
        start, end = _period_window(days)
        return history.bot_summary(site_id, start, end, limit)
    where = f"site_id = {P} AND day >= {P} AND day <= {P}"
    args = (site_id, first, last)
    limit = int(limit)
    with _cursor() as cur:
        cur.execute(
            f"""SELECT bot_class AS c, SUM(n) AS n FROM bot_daily WHERE {where}
                GROUP BY bot_class ORDER BY SUM(n) DESC, bot_class""",
            args,
        )
        classes = [{"class": r["c"], "n": int(r["n"])} for r in cur.fetchall()]
        cur.execute(
            f"""SELECT bot_class AS c, agent AS a, SUM(n) AS n FROM bot_daily WHERE {where}
                GROUP BY bot_class, agent ORDER BY SUM(n) DESC, agent LIMIT {limit}""",
            args,
        )
        agents = [{"agent": r["a"], "class": r["c"], "n": int(r["n"])} for r in cur.fetchall()]
        cur.execute(
            f"""SELECT path AS p, SUM(n) AS n FROM bot_daily
                WHERE {where} AND bot_class = 'ai' AND path <> ''
                GROUP BY path ORDER BY SUM(n) DESC, path LIMIT {limit}""",
            args,
        )
        ai_paths = [{"path": r["p"], "n": int(r["n"])} for r in cur.fetchall()]
    return {
        "total": sum(c["n"] for c in classes),
        "classes": classes,
        "agents": agents,
        "ai_paths": ai_paths,
    }


# --- Retention: dormant accounts (terms §10, DPA §8) -----------------------------
# The terms and the DPA promise that an account's data is deleted within 90 days after
# the customer relationship ends. Three kinds of account have ended without the customer
# deleting it themselves:
#   unverified     never confirmed the e-mail, never recorded a single event, and older
#                  than RETENTION_UNVERIFIED_DAYS (sign-up bots, typos, abandoned tries);
#   trial_expired  the free trial ran out RETENTION_ENDED_DAYS ago and no plan was bought;
#   cancelled      the subscription ended (tenants.cancelled_at) RETENTION_ENDED_DAYS ago.
# RETENTION_ENDED_DAYS is below 90 so a missed daily run or two still keeps the promise.
# An account with a Vipps agreement (running or awaiting approval) or an annual invoice is
# never touched here, nor any paid, owner or agency plan. Deleting an account is
# delete_tenant: nothing at Stripe, Vipps or Fiken is touched, and invoices (the
# bookkeeping record) live there, not here. On-chain anchors hold only Merkle roots over
# daily aggregates (see SITE_TABLES), so there is nothing on chain to delete.
RETENTION_ENDED_DAYS = 84
RETENTION_UNVERIFIED_DAYS = 14
RETENTION_BATCH = 200  # accounts deleted per run at most; the rest wait for the next run
# Warning before deletion. A customer who leaves keeps the right to take their data with
# them, so an ended account (trial_expired, cancelled) gets one mail DELETION_WARN_DAYS
# before it becomes deletable, with a link to download everything. Deletion then waits for
# that warning: at least DELETION_MIN_NOTICE_DAYS after the mail was sent, and an account
# nobody could warn (SMTP down) is deleted anyway from RETENTION_HARD_DAYS, because the
# terms promise deletion within 90 days. Unverified sign-ups have no data and an address
# nobody confirmed, so they get no warning.
DELETION_WARN_DAYS = 14
DELETION_MIN_NOTICE_DAYS = 7
RETENTION_HARD_DAYS = 89
WARNED_CATEGORIES = ("trial_expired", "cancelled")

_RETENTION_RUNS_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS retention_runs ("
    + ("id BIGSERIAL PRIMARY KEY, " if _USE_PG else "id INTEGER PRIMARY KEY AUTOINCREMENT, ")
    + "ran_at TEXT NOT NULL, enforce INTEGER NOT NULL, cutoffs TEXT NOT NULL, "
    "counts TEXT NOT NULL)"
)

_retention_ready = False


def ensure_retention_schema() -> None:
    """Self-healing like ensure_search_schema: deploy runs no `manage init`. Adds
    tenants.cancelled_at and the retention_runs audit table, and starts the clock for
    accounts cancelled before the column existed (at the paid-through date when known,
    else now, so nobody is deleted earlier than the promise allows)."""
    global _retention_ready
    if _retention_ready:
        return
    with _cursor() as cur:
        if _USE_PG:
            cur.execute(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'tenants' AND column_name = 'cancelled_at'"
            )
            if not cur.fetchone():
                cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS cancelled_at TEXT")
            cur.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS deletion_warned_at TEXT")
        else:
            cur.execute("PRAGMA table_info(tenants)")
            cols = {r["name"] for r in cur.fetchall()}
            if "cancelled_at" not in cols:
                cur.execute("ALTER TABLE tenants ADD COLUMN cancelled_at TEXT")
            if "deletion_warned_at" not in cols:
                cur.execute("ALTER TABLE tenants ADD COLUMN deletion_warned_at TEXT")
        cur.execute(_RETENTION_RUNS_SCHEMA)
        cur.execute(
            f"UPDATE tenants SET cancelled_at = COALESCE(plan_ends_at, {P}) "
            f"WHERE plan = 'cancelled' AND cancelled_at IS NULL",
            (_now_str(),),
        )
    _retention_ready = True


def _cancelled_at_sql(plan: str | None) -> tuple[str, list]:
    """SET fragment that keeps tenants.cancelled_at in step with the plan: stamped the
    first time the plan becomes 'cancelled', cleared when a plan is bought again."""
    if plan == "cancelled":
        return f"cancelled_at = COALESCE(cancelled_at, {P})", [_now_str()]
    # A new plan also resets the deletion warning: the next time the account ends it
    # gets its own warning (deletion_warned_at, see "Warning before deletion" below).
    return "cancelled_at = NULL, deletion_warned_at = NULL", []


# Conditions per category, on alias t. No money may be moving for any of them.
_NO_MONEY = (
    "t.vipps_agreement_id IS NULL AND t.vipps_pending_plan IS NULL "
    "AND t.invoice_details IS NULL"
)


def _dormant_conditions() -> dict[str, str]:
    return {
        "unverified": (
            f"t.plan = 'trial' AND t.stripe_subscription_id IS NULL AND {_NO_MONEY} "
            f"AND t.created_at < {P} "
            # A sign-up always creates a user; tenants made by `manage create-site` have none.
            "AND EXISTS (SELECT 1 FROM users u WHERE u.tenant_id = t.id) "
            "AND NOT EXISTS (SELECT 1 FROM users u WHERE u.tenant_id = t.id "
            "AND u.email_verified = 1) "
            "AND NOT EXISTS (SELECT 1 FROM sites s JOIN events e ON e.site_id = s.id "
            "WHERE s.tenant_id = t.id) "
            "AND NOT EXISTS (SELECT 1 FROM sites s JOIN daily_rollups r ON r.site_id = s.id "
            "WHERE s.tenant_id = t.id)"
        ),
        "trial_expired": (
            f"t.plan = 'trial' AND t.stripe_subscription_id IS NULL AND {_NO_MONEY} "
            f"AND t.trial_ends_at IS NOT NULL AND t.trial_ends_at < {P}"
        ),
        "cancelled": (
            f"t.plan = 'cancelled' AND {_NO_MONEY} "
            f"AND t.cancelled_at IS NOT NULL AND t.cancelled_at < {P}"
        ),
    }


def _fmt_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def retention_cutoffs(now: datetime | None = None) -> dict[str, str]:
    now = now or datetime.now(timezone.utc)
    ended = _fmt_ts(now - timedelta(days=RETENTION_ENDED_DAYS))
    return {
        "unverified": _fmt_ts(now - timedelta(days=RETENTION_UNVERIFIED_DAYS)),
        "trial_expired": ended,
        "cancelled": ended,
        "expired_links": _fmt_ts(now),
    }


def dormant_tenant_ids(now: datetime | None = None) -> dict[str, list[int]]:
    """Accounts per category that the retention promise says must go now. An account
    that fits several categories is listed once, under the first."""
    ensure_retention_schema()
    cutoffs = retention_cutoffs(now)
    out: dict[str, list[int]] = {}
    seen: set[int] = set()
    with _cursor() as cur:
        for cat, cond in _dormant_conditions().items():
            cur.execute(f"SELECT t.id FROM tenants t WHERE {cond} ORDER BY t.id", (cutoffs[cat],))
            ids = [int(r["id"]) for r in cur.fetchall() if int(r["id"]) not in seen]
            seen.update(ids)
            out[cat] = ids
    return out


# --- Warning before deletion ------------------------------------------------------

def _as_dt(v) -> datetime | None:
    """A timestamp column as an aware UTC datetime: str (SQLite, TEXT columns) or
    datetime (Postgres TIMESTAMPTZ), None when empty or unreadable."""
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        return datetime.strptime(str(v)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return None


def deletion_date(ended_at: datetime, now: datetime, warned_at: datetime | None = None) -> datetime:
    """When an ended account will be deleted, as far as the schedule can tell today: the
    cutoff (RETENTION_ENDED_DAYS after the end), but not sooner than the minimum notice
    after the warning (or after now, when the warning goes out today), and never later
    than RETENTION_HARD_DAYS after the end."""
    eligible = ended_at + timedelta(days=RETENTION_ENDED_DAYS)
    notice = (warned_at or now) + timedelta(days=DELETION_MIN_NOTICE_DAYS)
    return min(max(eligible, notice), ended_at + timedelta(days=RETENTION_HARD_DAYS))


def _ended_at(cat: str, row: dict) -> datetime | None:
    return _as_dt(row["trial_ends_at"] if cat == "trial_expired" else row["cancelled_at"])


def _warned_in_cycle(row: dict, ended_at: datetime) -> datetime | None:
    """The warning timestamp if it belongs to this ending (sent after the account ended);
    a warning from an earlier ending, before the account was reactivated, does not count."""
    w = _as_dt(row.get("deletion_warned_at"))
    return w if w and w >= ended_at else None


_WARN_SELECT = (
    "SELECT t.id, t.name, t.trial_ends_at, t.cancelled_at, t.deletion_warned_at, "
    "(SELECT email FROM users WHERE tenant_id = t.id ORDER BY id LIMIT 1) AS email "
    "FROM tenants t WHERE "
)


def deletion_warning_candidates(now: datetime | None = None) -> list[dict]:
    """Ended accounts that are within DELETION_WARN_DAYS of becoming deletable (or past
    it) and have not been warned for this ending. Each: id, name, email, category,
    ended_at (datetime), delete_on (datetime). Accounts nobody could be mailed at are left out."""
    ensure_retention_schema()
    now = now or datetime.now(timezone.utc)
    cutoff = _fmt_ts(now - timedelta(days=RETENTION_ENDED_DAYS - DELETION_WARN_DAYS))
    conds = _dormant_conditions()
    out: list[dict] = []
    with _cursor() as cur:
        for cat in WARNED_CATEGORIES:
            cur.execute(f"{_WARN_SELECT}{conds[cat]} ORDER BY t.id", (cutoff,))
            for r in cur.fetchall():
                r = dict(r)
                ended = _ended_at(cat, r)
                if ended is None or not r["email"] or _warned_in_cycle(r, ended):
                    continue
                out.append({"id": int(r["id"]), "name": r["name"], "email": r["email"],
                            "category": cat, "ended_at": ended,
                            "delete_on": deletion_date(ended, now)})
    return out


def mark_deletion_warned(tenant_id: int, now: datetime | None = None) -> None:
    ensure_retention_schema()
    with _cursor() as cur:
        cur.execute(f"UPDATE tenants SET deletion_warned_at = {P} WHERE id = {P}",
                    (_fmt_ts(now or datetime.now(timezone.utc)), tenant_id))


def _awaiting_notice(cur, cat: str, tid: int, now: datetime) -> bool:
    """True while deletion must wait for the warning (see DELETION_MIN_NOTICE_DAYS)."""
    if cat not in WARNED_CATEGORIES:
        return False
    cur.execute(f"{_WARN_SELECT}t.id = {P}", (tid,))
    r = cur.fetchone()
    if not r:
        return False
    r = dict(r)
    ended = _ended_at(cat, r)
    if ended is None or not r["email"]:
        return False  # nobody to warn
    if now >= ended + timedelta(days=RETENTION_HARD_DAYS):
        return False
    warned = _warned_in_cycle(r, ended)
    return not (warned and now >= warned + timedelta(days=DELETION_MIN_NOTICE_DAYS))


def deletion_notice(tenant_id: int, now: datetime | None = None) -> dict | None:
    """For the account page: {"category", "ended_at", "delete_on"} when this account has
    ended and will be deleted by the retention job, else None."""
    ensure_retention_schema()
    now = now or datetime.now(timezone.utc)
    conds = _dormant_conditions()
    with _cursor() as cur:
        for cat in WARNED_CATEGORIES:
            # "Ended" here, not "deletable": the cutoff is now, so every ended account matches.
            cur.execute(f"{_WARN_SELECT}t.id = {P} AND {conds[cat]}", (tenant_id, _fmt_ts(now)))
            r = cur.fetchone()
            if r:
                r = dict(r)
                ended = _ended_at(cat, r)
                if ended:
                    return {"category": cat, "ended_at": ended,
                            "delete_on": deletion_date(ended, now, _warned_in_cycle(r, ended))}
    return None


def purge_dormant(enforce: bool = False, now: datetime | None = None,
                  batch: int = RETENTION_BATCH) -> dict:
    """The retention job. Dry run unless enforce: then counts only, nothing changes.

    With enforce, each account is re-checked and deleted in its own transaction (row
    locked on Postgres), so an account that bought a plan since the selection survives
    and a crash leaves every account either whole or gone. At most `batch` accounts per
    run; re-running is safe (what is gone is no longer selected). Expired reset links
    and invitations (they hold an e-mail address) go too.

    Returns counts only, never ids, names or addresses. One audit row per run in
    retention_runs (also for a dry run)."""
    now = now or datetime.now(timezone.utc)
    cutoffs = retention_cutoffs(now)
    cands = dormant_tenant_ids(now)
    conds = _dormant_conditions()
    counts: dict = {"accounts": {k: len(v) for k, v in cands.items()}}
    with _cursor() as cur:
        # Accounts whose warning mail has not gone out long enough ago wait (see above).
        held = {tid for cat, ids in cands.items() for tid in ids
                if _awaiting_notice(cur, cat, tid, now)}
    counts["held_for_notice"] = len(held)
    with _cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM reset_tokens WHERE expires_at <= {P}",
                    (cutoffs["expired_links"],))
        links = {"reset_tokens": int(cur.fetchone()["n"])}
        cur.execute(f"SELECT COUNT(*) AS n FROM invites WHERE expires_at <= {P}",
                    (cutoffs["expired_links"],))
        links["invites"] = int(cur.fetchone()["n"])
    counts["expired_links"] = links
    deleted_rows: dict[str, int] = {}
    deleted_accounts = 0
    if enforce:
        lock = " FOR UPDATE" if _USE_PG else ""
        for cat, ids in cands.items():
            for tid in ids:
                if deleted_accounts >= batch:
                    break
                if tid in held:
                    continue
                with _cursor() as cur:
                    cur.execute(
                        f"SELECT t.id FROM tenants t WHERE t.id = {P} AND {conds[cat]}{lock}",
                        (tid, cutoffs[cat]),
                    )
                    if not cur.fetchone():
                        continue
                    rows, sites = _delete_tenant(cur, tid)
                for s in sites:
                    _site_cache.pop(s["public_id"], None)
                for table, n in rows.items():
                    deleted_rows[table] = deleted_rows.get(table, 0) + max(int(n or 0), 0)
                deleted_accounts += 1
        with _cursor() as cur:
            cur.execute(f"DELETE FROM reset_tokens WHERE expires_at <= {P}",
                        (cutoffs["expired_links"],))
            deleted_rows["expired_reset_tokens"] = cur.rowcount
            cur.execute(f"DELETE FROM invites WHERE expires_at <= {P}",
                        (cutoffs["expired_links"],))
            deleted_rows["expired_invites"] = cur.rowcount
    counts["deleted_accounts"] = deleted_accounts
    counts["deleted_rows"] = deleted_rows
    counts["remaining_accounts"] = sum(len(v) for v in cands.values()) - deleted_accounts \
        if enforce else sum(len(v) for v in cands.values())
    with _cursor() as cur:
        cur.execute(
            f"INSERT INTO retention_runs (ran_at, enforce, cutoffs, counts) "
            f"VALUES ({P}, {P}, {P}, {P})",
            (_fmt_ts(now), 1 if enforce else 0, json.dumps(cutoffs, sort_keys=True),
             json.dumps(counts, sort_keys=True)),
        )
    return {"enforce": enforce, "cutoffs": cutoffs, "counts": counts}


# --- Users of an account, and invitations to join one ---------------------------

INVITE_TTL_DAYS = 7


def _now_str(delta: timedelta = timedelta()) -> str:
    return (datetime.now(timezone.utc) + delta).strftime("%Y-%m-%d %H:%M:%S")


def _invite_key(token: str) -> str:
    """Stored instead of the token, like reset tokens: a leaked row or backup must not
    work as an invitation link."""
    return hashlib.sha256(token.encode()).hexdigest()


def list_users(tenant_id: int) -> list[dict]:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, email, created_at FROM users WHERE tenant_id = {P} ORDER BY id", (tenant_id,)
        )
        return [dict(r) for r in cur.fetchall()]


def account_owner_id(tenant_id: int) -> int | None:
    """The user who created the account (the first user). Only the owner may delete the
    account, and the owner can't be removed by a colleague."""
    with _cursor() as cur:
        cur.execute(f"SELECT MIN(id) AS id FROM users WHERE tenant_id = {P}", (tenant_id,))
        r = cur.fetchone()
        return int(r["id"]) if r and r["id"] is not None else None


def remove_user(user_id: int, tenant_id: int) -> bool:
    """Remove one user from an account: the user row, their Google/Microsoft logins,
    reset links and the invites they sent, in one transaction. Only within the given
    tenant; False if the user isn't in it.

    This also ends every session of theirs: _user() requires the session version
    stored on the user row, which no longer exists (ids are never reused)."""
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, email FROM users WHERE id = {P} AND tenant_id = {P}", (user_id, tenant_id)
        )
        row = cur.fetchone()
        if not row:
            return False
        cur.execute(f"DELETE FROM user_identities WHERE user_id = {P}", (user_id,))
        cur.execute(f"DELETE FROM reset_tokens WHERE email = {P}", (row["email"],))
        cur.execute(f"DELETE FROM invites WHERE invited_by = {P}", (user_id,))
        cur.execute(f"DELETE FROM users WHERE id = {P} AND tenant_id = {P}", (user_id, tenant_id))
    return True


def create_invite(tenant_id: int, email: str, invited_by: int) -> dict:
    """Invite an address to an account, replacing any open invite for the same address
    there. Returns {id, token}; the token exists only in the mail we send."""
    token = secrets.token_urlsafe(32)
    email = email.strip().lower()
    with _cursor() as cur:
        cur.execute(f"DELETE FROM invites WHERE expires_at <= {P}", (_now_str(),))
        cur.execute(f"DELETE FROM invites WHERE tenant_id = {P} AND email = {P}", (tenant_id, email))
        sql = (
            "INSERT INTO invites (tenant_id, email, token_hash, invited_by, created_at, expires_at) "
            f"VALUES ({P}, {P}, {P}, {P}, {P}, {P})"
        )
        args = (tenant_id, email, _invite_key(token), invited_by, _now_str(),
                _now_str(timedelta(days=INVITE_TTL_DAYS)))
        if _USE_PG:
            cur.execute(sql + " RETURNING id", args)
            invite_id = cur.fetchone()["id"]
        else:
            cur.execute(sql, args)
            invite_id = cur.lastrowid
    return {"id": invite_id, "token": token}


_INVITE_SELECT = (
    "SELECT i.id, i.tenant_id, i.email, i.expires_at, t.name AS company, u.email AS inviter "
    "FROM invites i JOIN tenants t ON t.id = i.tenant_id JOIN users u ON u.id = i.invited_by "
)


def get_invite(token: str) -> dict | None:
    """The open, unexpired invite for this link, with the company and inviter, or None."""
    if not token:
        return None
    with _cursor() as cur:
        cur.execute(
            _INVITE_SELECT + f"WHERE i.token_hash = {P} AND i.expires_at > {P}",
            (_invite_key(token), _now_str()),
        )
        r = cur.fetchone()
        return dict(r) if r else None


def get_invite_by_id(invite_id: int) -> dict | None:
    with _cursor() as cur:
        cur.execute(
            _INVITE_SELECT + f"WHERE i.id = {P} AND i.expires_at > {P}", (invite_id, _now_str())
        )
        r = cur.fetchone()
        return dict(r) if r else None


def list_invites(tenant_id: int) -> list[dict]:
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, email, expires_at FROM invites WHERE tenant_id = {P} AND expires_at > {P} "
            "ORDER BY id",
            (tenant_id, _now_str()),
        )
        return [dict(r) for r in cur.fetchall()]


def delete_invite(invite_id: int, tenant_id: int) -> bool:
    with _cursor() as cur:
        cur.execute(
            f"DELETE FROM invites WHERE id = {P} AND tenant_id = {P}", (invite_id, tenant_id)
        )
        return cur.rowcount > 0


def accept_invite(invite_id: int, password_hash: str,
                  identity: tuple[str, str, str | None] | None = None) -> dict | str | None:
    """Turn an invite into a user of the invite's account, in one transaction: the invite
    is consumed (single use), the user gets the invited address, verified (the link
    proves it), and optionally a Google/Microsoft login (idp_id, subject, email) bound.

    The invite alone decides the account and the address. Returns {uid, tid, email};
    "exists" if the address already has a Sporløs account; "taken" if the login is
    already bound to someone; None if the invite is gone or expired. A concurrent
    accept loses on the DELETE, or on a unique key: that rolls the whole transaction
    back (the invite stays) and reads as "exists"."""
    try:
        return _accept_invite(invite_id, password_hash, identity)
    except (psycopg2.IntegrityError if _USE_PG else sqlite3.IntegrityError):
        return "exists"


def _accept_invite(invite_id, password_hash, identity):
    with _cursor() as cur:
        cur.execute(
            f"SELECT id, tenant_id, email FROM invites WHERE id = {P} AND expires_at > {P}",
            (invite_id, _now_str()),
        )
        inv = cur.fetchone()
        if not inv:
            return None
        inv = dict(inv)
        cur.execute(f"SELECT 1 AS x FROM users WHERE email = {P}", (inv["email"],))
        if cur.fetchone():
            return "exists"
        if identity:
            cur.execute(
                f"SELECT 1 AS x FROM user_identities WHERE idp_id = {P} AND subject = {P}",
                identity[:2],
            )
            if cur.fetchone():
                return "taken"
        cur.execute(f"DELETE FROM invites WHERE id = {P}", (inv["id"],))
        if cur.rowcount != 1:
            return None
        sql = (
            "INSERT INTO users (tenant_id, email, password_hash, email_verified) "
            f"VALUES ({P}, {P}, {P}, 1)"
        )
        args = (inv["tenant_id"], inv["email"], password_hash)
        if _USE_PG:
            cur.execute(sql + " RETURNING id", args)
            uid = cur.fetchone()["id"]
        else:
            cur.execute(sql, args)
            uid = cur.lastrowid
        if identity:
            cur.execute(
                "INSERT INTO user_identities (idp_id, subject, user_id, email) "
                f"VALUES ({P}, {P}, {P}, {P})",
                (identity[0], identity[1], uid, identity[2]),
            )
    return {"uid": uid, "tid": inv["tenant_id"], "email": inv["email"]}


# Invite mails go to addresses the inviter chooses, so they get the same kind of cap
# as /forgot, in the same hashed hourly buckets: per account, and per target address
# (re-inviting one address over and over must not flood that inbox).
def _tenant_key(tenant_id: int) -> str:
    return hashlib.sha256(f"tenant|{tenant_id}".encode()).hexdigest()


def invite_attempts(tenant_id: int, email: str) -> tuple[int, int]:
    """(invite mails from this account, invite mails to this address) this hour."""
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    keys = (("invite_tenant", _tenant_key(tenant_id)), ("invite_email", forgot_email_hash(email)))
    out = []
    with _cursor() as cur:
        cur.execute(f"DELETE FROM forgot_throttle WHERE hour < {P}", (hour,))
        for kind, key in keys:
            cur.execute(
                f"SELECT n FROM forgot_throttle WHERE hour = {P} AND kind = {P} AND key = {P}",
                (hour, kind, key),
            )
            r = cur.fetchone()
            out.append(r["n"] if r else 0)
    return out[0], out[1]


def invite_bump(tenant_id: int, email: str) -> None:
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    with _cursor() as cur:
        for kind, key in (("invite_tenant", _tenant_key(tenant_id)),
                          ("invite_email", forgot_email_hash(email))):
            cur.execute(
                f"INSERT INTO forgot_throttle (hour, kind, key, n) VALUES ({P}, {P}, {P}, 1) "
                f"ON CONFLICT (hour, kind, key) DO UPDATE SET n = forgot_throttle.n + 1",
                (hour, kind, key),
            )


# The annual-invoice order (POST /betal/faktura) mails a confirmation to an address the
# customer types. Same idea as invites: a cap per account and per target address, in the
# same hashed hourly buckets.
def invoice_attempts(tenant_id: int, email: str) -> tuple[int, int]:
    """(invoice orders from this account, invoice mails to this address) this hour."""
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    keys = (("invoice_tenant", _tenant_key(tenant_id)), ("invoice_email", forgot_email_hash(email)))
    out = []
    with _cursor() as cur:
        cur.execute(f"DELETE FROM forgot_throttle WHERE hour < {P}", (hour,))
        for kind, key in keys:
            cur.execute(
                f"SELECT n FROM forgot_throttle WHERE hour = {P} AND kind = {P} AND key = {P}",
                (hour, kind, key),
            )
            r = cur.fetchone()
            out.append(r["n"] if r else 0)
    return out[0], out[1]


def invoice_bump(tenant_id: int, email: str) -> None:
    _ensure_forgot_throttle()
    hour = _forgot_hour()
    with _cursor() as cur:
        for kind, key in (("invoice_tenant", _tenant_key(tenant_id)),
                          ("invoice_email", forgot_email_hash(email))):
            cur.execute(
                f"INSERT INTO forgot_throttle (hour, kind, key, n) VALUES ({P}, {P}, {P}, 1) "
                f"ON CONFLICT (hour, kind, key) DO UPDATE SET n = forgot_throttle.n + 1",
                (hour, kind, key),
            )
