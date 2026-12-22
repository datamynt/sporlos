-- Sporløs datamodell (PostgreSQL / Cloud SQL)
-- Multi-tenant fra dag én: tenant (byrå) -> sites -> events.

CREATE TABLE IF NOT EXISTS tenants (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    -- byrå eller direktekunde; white-label-felter kan legges til her
    plan          TEXT NOT NULL DEFAULT 'trial',
    trial_ends_at TIMESTAMPTZ,
    trial_reminded_at TIMESTAMPTZ,
    email_optout INTEGER NOT NULL DEFAULT 0,
    overage_notified_month TEXT,          -- 'YYYY-MM' sist varslet om grense-passering
    stripe_customer_id     TEXT,
    stripe_subscription_id TEXT,
    vipps_agreement_id     TEXT,           -- aktiv/påbegynt Vipps-avtale (Recurring v3)
    vipps_pending_plan     TEXT,           -- plan som venter på godkjenning i Vipps-appen
    vipps_charged_through  TEXT,           -- 'YYYY-MM-DD' neste forfall som IKKE er trukket ennå
    cancelled_at           TEXT,           -- 'YYYY-MM-DD HH:MM:SS' UTC the plan became 'cancelled' (retention clock)
    deletion_warned_at     TEXT,           -- 'YYYY-MM-DD HH:MM:SS' UTC the warning mail before deletion was sent (store.py)
    brand                  TEXT,           -- front the account was made on (app/brand.py slug); NULL = sporlos
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL PRIMARY KEY,
    tenant_id     BIGINT NOT NULL REFERENCES tenants(id),
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    email_verified INTEGER NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sites (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   BIGINT NOT NULL REFERENCES tenants(id),
    domain      TEXT NOT NULL,
    public_id   TEXT NOT NULL UNIQUE,      -- brukes i tracker-snippet
    public_dash INTEGER NOT NULL DEFAULT 0, -- opt-in: åpent dashboard på /p/<public_id>
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, domain)
);

-- Rå events. MERK: ingen IP, ingen cookie, ingen PII.
-- visitor_hash = daglig-saltet enveis-hash (se app/privacy.py).
CREATE TABLE IF NOT EXISTS events (
    id            BIGSERIAL PRIMARY KEY,
    site_id       BIGINT NOT NULL REFERENCES sites(id),
    ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
    name          TEXT NOT NULL DEFAULT 'pageview',
    path          TEXT NOT NULL,
    referrer_src  TEXT,                    -- normalisert kilde (ikke full URL m/ query)
    country       TEXT,                    -- land fra IP-geo, IP forkastes
    region        TEXT,                    -- fylke/subdivision (IKKE by — personvern-cap)
    device        TEXT,                    -- desktop/mobile/tablet
    browser       TEXT,
    os            TEXT,
    utm_source    TEXT,                    -- hvitlistede kampanjeparametre fra URL
    utm_medium    TEXT,                    -- (aldri hele query-strengen — PII-vern)
    utm_campaign  TEXT,
    visitor_hash  TEXT NOT NULL,           -- IKKE re-identifiserbar på tvers av dager
    session_id    TEXT,
    revenue_cents BIGINT,                  -- ordresum i øre på kjøps-hendelser (aldri ordre-ID)
    currency      TEXT,                    -- ISO 4217 (NOK når utelatt)
    payment_method TEXT                    -- slug fra butikken («vipps», «stripe_card» …), aldri fritekst
);
-- Dekker både tidsvindu-filteret og DISTINCT visitor_hash per site/dag.
CREATE INDEX IF NOT EXISTS events_site_ts_visitor ON events (site_id, ts, visitor_hash);
-- Kilde-attribusjon for kjøp: første pageview per visitor_hash (revenue_by_source).
CREATE INDEX IF NOT EXISTS events_site_visitor_ts ON events (site_id, visitor_hash, ts);
-- MERK: events_site_ecom (partiell indeks på revenue_cents, for has_ecommerce-proben)
-- opprettes i init_db ETTER kolonne-migreringene — den kan ikke stå her, for på en
-- eksisterende DB kjører denne fila FØR ALTER-en som legger til revenue_cents.

-- E-handel: produktlinjer på kjøps-hendelser. Kun produktnavn/antall/beløp —
-- vi ber aldri om ordre-ID eller kundedata, og lagrer ingen identifikatorer.
CREATE TABLE IF NOT EXISTS event_items (
    id               BIGSERIAL PRIMARY KEY,
    site_id          BIGINT NOT NULL REFERENCES sites(id),
    event_id         BIGINT REFERENCES events(id) ON DELETE CASCADE,
    ts               TIMESTAMPTZ NOT NULL DEFAULT now(),
    name             TEXT NOT NULL,
    qty              INTEGER NOT NULL DEFAULT 1,
    unit_price_cents BIGINT NOT NULL DEFAULT 0,
    currency         TEXT                  -- arver hendelsens valuta
);
CREATE INDEX IF NOT EXISTS event_items_site_ts ON event_items (site_id, ts);
-- FK-cascade fra events-slettinger (retention) trenger denne for å ikke seq-scanne.
CREATE INDEX IF NOT EXISTS event_items_event_id ON event_items (event_id);

-- Dags-aggregater. Disse hashes og anchres on-chain (aldri rådata).
CREATE TABLE IF NOT EXISTS daily_rollups (
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    day         DATE NOT NULL,
    pageviews   BIGINT NOT NULL DEFAULT 0,
    visitors    BIGINT NOT NULL DEFAULT 0,   -- distinct visitor_hash
    sessions    BIGINT NOT NULL DEFAULT 0,
    bounce_rate REAL,
    rollup_hash TEXT,                        -- sha256 av kanonisk JSON av raden
    merkle_root TEXT,                        -- roten denne raden ble batchet under
    merkle_proof TEXT,                       -- inklusjons-sti (JSON) til roten
    txid        TEXT,                        -- BSV-anchor av roten, NULL til forankret
    anchored_at TIMESTAMPTZ,
    PRIMARY KEY (site_id, day)
);

-- Funnels: ordnede steg (sti/hendelse) per site, lagret som JSON.
CREATE TABLE IF NOT EXISTS funnels (
    id          BIGSERIAL PRIMARY KEY,
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    name        TEXT NOT NULL,
    steps       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Passord-reset-tokens (engangs, utløper).
CREATE TABLE IF NOT EXISTS reset_tokens (
    token       TEXT PRIMARY KEY,
    email       TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL
);

-- Mål/konverteringer per site (egendefinert hendelse eller sti).
CREATE TABLE IF NOT EXISTS goals (
    id          BIGSERIAL PRIMARY KEY,
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    name        TEXT NOT NULL,
    match_type  TEXT NOT NULL,   -- 'event' | 'path'
    match_value TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Merknader på tidslinjen: eierens egne notater per UTC-dag (kampanje, lansering,
-- driftsbrudd). Brukertekst, aldri besøkendes data. Vises i dashbordet,
-- sammendraget og den månedlige rapporten; slettes med nettstedet/kontoen.
CREATE TABLE IF NOT EXISTS site_notes (
    id         BIGSERIAL PRIMARY KEY,
    site_id    BIGINT NOT NULL REFERENCES sites(id),
    day        DATE NOT NULL,
    text       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS site_notes_site_day ON site_notes (site_id, day);

-- API-nøkler: read-only programmatisk tilgang (AI-verktøy, integrasjoner, rapporter).
-- Selve nøkkelen lagres ALDRI — kun sha256. prefix vises i UI for gjenkjenning.
CREATE TABLE IF NOT EXISTS api_keys (
    id           BIGSERIAL PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES tenants(id),
    label        TEXT NOT NULL,
    prefix       TEXT NOT NULL,
    key_hash     TEXT NOT NULL UNIQUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ,
    revoked_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS api_keys_tenant ON api_keys (tenant_id);

-- Nettside-assistent: kunnskap (ingestet fra sitemap) + rate-limit-teller.
-- MERK: selve samtalene lagres ALDRI — kun en anonym dagsteller per visitor-hash.
CREATE TABLE IF NOT EXISTS assist_pages (
    path        TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    fetched_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS assist_usage (
    day     TEXT NOT NULL,
    visitor TEXT NOT NULL,
    n       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, visitor)
);

-- Søkedata fra Google Search Console / Bing Webmaster (app/seo.py).
-- dim: 'total' (key='') | 'query' | 'page'. Én rad per site/dag/kilde/dim/nøkkel.
-- Opprettes også lazily av store.ensure_search_schema() (deploy kjører ikke init).
CREATE TABLE IF NOT EXISTS search_stats (
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    day         DATE NOT NULL,
    source      TEXT NOT NULL,
    dim         TEXT NOT NULL,
    key         TEXT NOT NULL DEFAULT '',
    clicks      BIGINT NOT NULL DEFAULT 0,
    impressions BIGINT NOT NULL DEFAULT 0,
    position    REAL,
    PRIMARY KEY (site_id, day, source, dim, key)
);

-- Non-human traffic (robots, AI crawlers, AI agents), counted apart from people.
-- Aggregate only: no IP, no UA string, no hash. One row per site/day/class/agent/path;
-- ingest buffers hits in memory and adds them here (app/main.py _note_bot). `bot_class`
-- is one of app/useragent.BOT_CLASSES; `agent` a canonical name or a generic token;
-- `path` (masked) only for ai/search/agent, capped per site and day (store.BOT_PATH_CAP).
-- Nothing from here ever reaches `events`. Kept 90 days (store.retention_sweep).
CREATE TABLE IF NOT EXISTS bot_daily (
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    day         DATE NOT NULL,
    bot_class   TEXT NOT NULL,
    agent       TEXT NOT NULL DEFAULT '',
    path        TEXT NOT NULL DEFAULT '',
    n           BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (site_id, day, bot_class, agent, path)
);

-- Per-day breakdowns kept for the life of the account (app/history.py has the dims).
-- Counts only: no visitor hash, no per-visitor row. `visitors` = distinct hashes that
-- day. Written by the nightly rollup, never touched by retention_sweep; deleted with
-- the site or the account (store.SITE_TABLES). At most history.CAP keys per dim/day.
CREATE TABLE IF NOT EXISTS daily_breakdowns (
    site_id       BIGINT NOT NULL REFERENCES sites(id),
    day           DATE NOT NULL,
    dim           TEXT NOT NULL,
    key           TEXT NOT NULL DEFAULT '',
    currency      TEXT NOT NULL DEFAULT '',
    n             BIGINT NOT NULL DEFAULT 0,
    visitors      BIGINT,
    revenue_cents BIGINT,
    PRIMARY KEY (site_id, day, dim, key, currency)
);
-- Tiny partial index: has_ecommerce() asks whether a site ever had an order.
CREATE INDEX IF NOT EXISTS daily_breakdowns_ecom ON daily_breakdowns (site_id) WHERE dim = 'ecom';

-- BSV-anchre av rollups. Beviser at tallene ikke er etterjustert.
CREATE TABLE IF NOT EXISTS anchors (
    id          BIGSERIAL PRIMARY KEY,
    site_id     BIGINT NOT NULL REFERENCES sites(id),
    period      DATERANGE NOT NULL,
    rollup_hash TEXT NOT NULL,
    txid        TEXT,                        -- 1Sat / OP_RETURN PECKSTAT
    anchored_at TIMESTAMPTZ
);

-- Google/Microsoft logins (via Datamynt ID) bound to a user by the provider's own
-- id, never by e-mail alone. See app/innlogg.py.
CREATE TABLE IF NOT EXISTS user_identities (
    idp_id      TEXT NOT NULL,
    subject     TEXT NOT NULL,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (idp_id, subject)
);

-- Invitations to join an account («Brukere» on /app). The DB stores sha256 of the
-- token, never the token. One open invite per (account, address): a new one replaces
-- the old. Single use, 7 days. An invite dies with the user who sent it.
-- New tables need no ALTER: init_db runs this file (all IF NOT EXISTS) on every start.
CREATE TABLE IF NOT EXISTS invites (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   BIGINT NOT NULL REFERENCES tenants(id),
    email       TEXT NOT NULL,
    token_hash  TEXT NOT NULL UNIQUE,
    invited_by  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    UNIQUE (tenant_id, email)
);
