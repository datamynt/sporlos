"""The full data export (app/export.py) in English, for the Trackless front.

The export is built once, with Norwegian names. This module translates the result: file
names, column names, the values the store writes itself, and the README. Values that are the
customer's own (paths, event names, company name) are never changed.
"""

from __future__ import annotations

from datetime import datetime

# Norwegian file name -> (English file name, what it holds). Same order as SITE_FILES.
SITE_FILES: dict[str, tuple[str, str]] = {
    "nettsted.csv": ("site.csv", "The site: domain, site ID and when it was created."),
    "tidsserie.csv": ("timeseries.csv", "Page views and unique visitors per day, from the raw events that are still stored (at most 90 days)."),
    "daglige_tall.csv": ("daily_totals.csv", "Daily totals for the WHOLE history: page views, unique visitors, visits and bounce rate per day, with fingerprint (rollup_hash) and BSV anchoring (txid, merkle_root, merkle_proof). See “Proof”."),
    "daglige_fordelinger.csv": ("daily_breakdowns.csv", "Breakdowns per day for the WHOLE history, also after the raw events are deleted: one row per day, dimension (page, source, country, device, campaign, event, purchase and so on) and value, with count, unique visitors that day and revenue if any. Without the visit code. Up to 500 values per dimension per day."),
    "sider.csv": ("pages.csv", "Pages: page views and unique visitors per page (raw events, at most 90 days)."),
    "inngangssider.csv": ("entry_pages.csv", "Entry pages: first page of a visit, with the number of visits."),
    "utgangssider.csv": ("exit_pages.csv", "Exit pages: last page of a visit, with the number of visits."),
    "kilder.csv": ("sources.csv", "Traffic sources (the referring site, “direct” when there is none)."),
    "land.csv": ("countries.csv", "Countries."),
    "regioner.csv": ("regions.csv", "Regions."),
    "enheter.csv": ("devices.csv", "Device type (desktop, mobile, tablet)."),
    "nettlesere.csv": ("browsers.csv", "Browsers."),
    "operativsystemer.csv": ("operating_systems.csv", "Operating systems."),
    "kampanjer.csv": ("campaigns.csv", "UTM campaigns (source, medium, campaign)."),
    "egendefinerte_hendelser.csv": ("custom_events.csv", "Custom events (everything that is not a page view): count and unique visitors."),
    "maal.csv": ("goals.csv", "Your goals, with the number of unique visitors who completed them and the conversion rate."),
    "trakter.csv": ("funnels.csv", "Your funnels: each step, and how many visitors reached it."),
    "ehandel_oppsummering.csv": ("ecommerce_summary.csv", "E-commerce: orders and revenue per currency."),
    "ehandel_kilder.csv": ("ecommerce_sources.csv", "E-commerce: orders and revenue per traffic source."),
    "ehandel_betalingsmaater.csv": ("ecommerce_payment_methods.csv", "E-commerce: orders and revenue per payment method."),
    "ehandel_produkter.csv": ("ecommerce_products.csv", "E-commerce: quantity sold and revenue per product."),
    "roboter.csv": ("robots.csv", "Robots and AI agents, counted on their own (never mixed with visitors): day, class, agent, page, count."),
    "sokestatistikk.csv": ("search_statistics.csv", "Search data from Google Search Console and Bing, if you have connected them: clicks, impressions and position."),
    "forankringer.csv": ("anchors.csv", "Anchorings of the daily totals on the BSV chain (only fingerprints, never data), where we have them."),
    "raadata_hendelser.csv": ("raw_events.csv", "The raw events that are still stored (at most 90 days): time (UTC), name, page, source, country, region, device, browser, OS, UTM and revenue if any. WITHOUT the visit code (visitor_hash)."),
    "raadata_varelinjer.csv": ("raw_order_lines.csv", "The order lines of the purchases in raw_events.csv (join on event_id)."),
}

ACCOUNT_FILES: dict[str, tuple[str, str]] = {
    "konto.csv": ("account.csv", "The account: company name, plan, trial period and when it was created."),
    "brukere.csv": ("users.csv", "The users of the account (e-mail address, confirmed, created). Passwords are never included."),
}

COLUMNS = {
    "domene": "domain", "nettsted_id": "site_id", "opprettet": "created", "offentlig_dashboard": "public_dashboard",
    "dag": "date", "sidevisninger": "page_views", "unike_besoekende": "unique_visitors", "okter": "visits",
    "fluktfrekvens_prosent": "bounce_rate_percent", "forankret": "anchored", "dimensjon": "dimension",
    "verdi": "value", "valuta": "currency", "antall": "count", "omsetning": "revenue", "side": "page",
    "kilde": "source", "land": "country", "lagret_verdi": "stored_value", "region": "region", "enhet": "device",
    "nettleser": "browser", "operativsystem": "operating_system", "hendelse": "event", "trakt": "funnel",
    "steg": "step", "type": "type", "besoekende": "visitors", "andel_av_foerste_steg_prosent": "share_of_first_step_percent",
    "maal": "goal", "unike_fullforinger": "unique_completions", "konverteringsrate_prosent": "conversion_rate_percent",
    "ordrer": "orders", "betalingsmaate": "payment_method", "produkt": "product", "klasse": "class",
    "agent": "agent", "noekkel": "key", "klikk": "clicks", "visninger": "impressions", "posisjon": "position",
    "periode": "period", "hendelse_id": "event_id", "tidspunkt_utc": "time_utc", "varelinje_id": "line_id",
    "omsetning_minste_enhet": "revenue_minor_units", "enhetspris_minste_enhet": "unit_price_minor_units",
    "firmanavn": "company", "plan": "plan", "proveperiode_slutt": "trial_ends", "abonnement_gjelder_til": "subscription_ends",
    "avsluttet": "ended", "epost": "email", "bekreftet": "confirmed",
}

# Values the store writes itself.
STORED = {"direkte": "direct", "ukjent": "unknown", "Annet": "Other", "mobil": "mobile"}
_PLANS = {"liten": "small", "vekst": "growth"}
_DIMENSIONS = {
    "totalt": "total", "side": "page", "kilde": "source", "land": "country", "region": "region", "enhet": "device",
    "nettleser": "browser", "operativsystem": "operating_system", "kampanje": "campaign",
    "inngangsside": "entry_page", "utgangsside": "exit_page", "hendelse": "event", "ki_assistent": "ai_assistant",
    "ki_assistenter_totalt": "ai_assistants_total", "ehandel": "ecommerce", "ehandel_kilde": "ecommerce_source",
    "ehandel_betalingsmaate": "ecommerce_payment_method", "ehandel_produkt": "ecommerce_product",
    "robot": "robot", "ki_crawler_side": "ai_crawler_page",
}
_KPI = {"sidevisninger": "page_views", "unike_besoekende": "unique_visitors", "okter": "visits",
        "okter_med_en_sidevisning": "visits_with_one_page_view"}
_STORED_DIMS = {"source", "country", "region", "device", "browser", "operating_system",
                "ecommerce_source", "ecommerce_payment_method"}

# file -> the columns (Norwegian names) that hold stored values
_STORED_COLUMNS = {
    "kilder.csv": ("kilde",), "regioner.csv": ("region",), "enheter.csv": ("enhet",),
    "nettlesere.csv": ("nettleser",), "operativsystemer.csv": ("operativsystem",),
    "ehandel_kilder.csv": ("kilde",), "ehandel_betalingsmaater.csv": ("betalingsmaate",),
    "raadata_hendelser.csv": ("kilde", "land", "region", "enhet", "nettleser", "operativsystem"),
}


def table(name: str, header: list[str], rows):
    """(header, rows) of one Norwegian file in English. `name` is the Norwegian file name."""
    stored = [header.index(c) for c in _STORED_COLUMNS.get(name, ()) if c in header]
    revenue = header.index("omsetning") if "omsetning" in header else None

    def one(row):
        row = list(row)
        for i in stored:
            row[i] = STORED.get(row[i], row[i])
        if name == "daglige_fordelinger.csv":
            dim = row[1] = _DIMENSIONS.get(row[1], row[1])
            if dim == "total":
                row[2] = _KPI.get(row[2], row[2])
            elif dim in _STORED_DIMS:
                row[2] = STORED.get(row[2], row[2])
        elif name == "land.csv":  # countries are stored in English
            row[0] = row[1] = STORED.get(row[1], row[1])
        elif name == "konto.csv":
            i = header.index("plan")
            row[i] = _PLANS.get(row[i], row[i])
        if revenue is not None and isinstance(row[revenue], str):
            row[revenue] = row[revenue].replace(",", ".")  # decimal point
        return row

    return [COLUMNS.get(h, h) for h in header], (one(r) for r in rows)


def readme_text(scope: str, label: str, now: datetime, site_folders: dict[str, str] | None = None) -> str:
    lines = [
        "TRACKLESS - ALL DATA",
        "",
        f"{'Account' if scope == 'account' else 'Site'}: {label}",
        f"Made: {now.strftime('%Y-%m-%d %H:%M')} UTC",
        "",
        "This is everything Trackless has stored about "
        + ("your account and the sites on it." if scope == "account" else "your site."),
        "",
        "How to open the files",
        "- The files are CSV with a comma between the columns, in UTF-8. Excel and other spreadsheets",
        "  open them.",
        "- Decimals use a point. Revenue is given in whole currency units (123.45), and in the raw",
        "  files in minor units (øre/cent: 12345).",
        "- All times and dates are UTC.",
        "- A cell that would have started with = + - or @ has an apostrophe in front, so the spreadsheet",
        "  does not run it as a formula.",
        "",
        "What is included, and what is not",
        "- Raw events are stored for 90 days. Older rows are added up into daily totals, which are in",
        "  daily_totals.csv for the whole history. The breakdowns per day (pages, sources, countries and",
        "  so on) are in daily_breakdowns.csv for the whole history. The other breakdown files",
        "  (pages.csv, sources.csv and so on) are computed from the raw events, so they cover the",
        "  last 90 days.",
        "- The visit code (visitor_hash) is NOT included. It is a one-way hash that changes every day",
        "  and that we use to count unique visitors. You get the events without it.",
        "- Passwords, API keys and connections to your Google account are not included.",
        "",
    ]
    if scope == "account":
        lines += ["Files for the account"]
        lines += [f"- {n}: {d}" for n, d in ACCOUNT_FILES.values()]
        lines += ["", "Sites: one folder per site, with the files below."]
        for pid, folder in (site_folders or {}).items():
            lines.append(f"- {folder}/  ({pid})")
        lines.append("")
    lines += ["Files for each site"]
    lines += [f"- {n}: {d}" for n, d in SITE_FILES.values()]
    lines += [
        "",
        "Proof (daily_totals.csv)",
        "Each day gets a fingerprint (rollup_hash, sha256 of the daily totals). The fingerprints are",
        "collected in a Merkle tree, and the root (merkle_root) is anchored in a transaction on the BSV",
        "chain (txid). The chain never holds data, only the fingerprint. With merkle_proof and txid you",
        "can show yourself that the numbers have not been changed after the anchoring. The proof for one",
        "day can be downloaded from the dashboard.",
        "",
        "Questions about the data? Write to post@trackless.digital.",
        "",
    ]
    return "\n".join(lines)
