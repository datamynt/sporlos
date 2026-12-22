"""Stats-API v1 — read-only programmatisk tilgang for AI-verktøy og integrasjoner.

Auth: `Authorization: Bearer sl_...` (nøkkel lages under «API-tilgang» i /app).
Alt er aggregater — det finnes ingen rådata å hente, by design (se app/privacy.py).

Designvalg:
  - site identifiseres med public_id (samme som i tracker-snippet)
  - period = 1 | 7 | 30 | 90 | 180 | 365 (kalenderdager t.o.m. i dag, UTC — samme som
    dashboardet)
  - month = YYYY-MM (UTC-kalendermåned) i stedet for period, på /stats og /breakdown;
    brukes av tilse sin månedlige driftsrapport. Rådata holdes i 90 dager; eldre dager
    leses fra de lagrede dagssummene (daily_breakdowns, app/history.py), så også
    eldre måneder gir hele tall.
  - land returneres som ISO-koder (maskinvennlig; dashboardet oversetter til norsk)
  - /bots: robot traffic is counted on its own (bot_daily), never in the other numbers
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from starlette.responses import JSONResponse

from app import botcount, export_en, i18n, store
from app.useragent import BOT_CLASSES, BOT_CLASSES_EN

_PERIOD_DAYS = {"1": 1, "7": 7, "30": 30, "90": 90, "180": 180, "365": 365}
_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")

# Tak på body — domenet er en kort streng; alt større er søppel eller misbruk.
_MAX_BODY = 8192


def _err(msg: str, status: int) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=status)


def _en(rows: list[dict], field: str) -> list[dict]:
    """Trackless answers in English: the placeholders the store writes itself (direkte, ukjent,
    Annet, mobil) are translated in this one field. sporlos.no returns them as stored."""
    if not i18n.english():
        return rows
    return [{**r, field: export_en.STORED.get(r[field], r[field])} for r in rows]


def _en_stats(s: dict) -> dict:
    """`_en` for the lists of /stats. Paths and campaign tags are the customer's own words."""
    fields = {"top_sources": "src", "devices": "k", "browsers": "k", "os": "k", "countries": "k", "regions": "k"}
    return {**s, **{name: _en(s[name], field) for name, field in fields.items() if name in s}}


def _auth(request) -> dict | None:
    """API-nøkkel fra Authorization-header → {id, tenant_id}, eller None."""
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        return None
    return store.resolve_api_key(h[7:].strip())


def _site_and_days(request, key) -> tuple[dict | None, int, JSONResponse | None]:
    """Felles parsing: ?site=<public_id> (må tilhøre nøkkelens tenant) + ?period=."""
    public_id = request.query_params.get("site") or ""
    site = store.resolve_site(public_id) if public_id else None
    if not site or site["tenant_id"] != key["tenant_id"]:
        return None, 0, _err(i18n.T("api.unknown_site_list"), 404)
    period = request.query_params.get("period", "7")
    if period not in _PERIOD_DAYS:
        return None, 0, _err(i18n.T("api.period"), 400)
    return site, _PERIOD_DAYS[period], None


def _month(request) -> tuple[str | None, JSONResponse | None]:
    """?month=YYYY-MM → label, or (None, None) when absent. Rejects future months.
    Months older than the raw-data window are read from the stored daily breakdowns."""
    label = request.query_params.get("month")
    if label is None:
        return None, None
    if not _MONTH_RE.match(label):
        return None, _err(i18n.T("api.month"), 400)
    now = datetime.now(timezone.utc)
    if label > now.strftime("%Y-%m"):
        return None, _err(i18n.T("api.month_future"), 400)
    return label, None


def sites(request):
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    out = [
        {"domain": s["domain"], "site": s["public_id"]}
        for s in store.list_sites(key["tenant_id"])
    ]
    return JSONResponse({"sites": out})


async def create_site(request):
    """Opprett (eller hent) ett nettsted for nøkkelens tenant — idempotent.

    Samme domene to ganger gir samme public_id (200 fra andre kall), så en
    bygger som publiserer en side om gangen kan kalle dette fritt uten å
    etterlate duplikater. Krever Bearer-nøkkel (samme som resten av API-et);
    nøkkelen er tenant-scopet, så en kaller kan aldri røre andres sites.

    Status: 201 ny, 200 fantes, 400 ugyldig domene/kropp, 401 ugyldig nøkkel,
    403 planens nettsted-grense nådd.
    """
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    body = await request.body()
    if len(body) > _MAX_BODY:
        return _err(i18n.T("api.too_big"), 400)
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return _err(i18n.T("api.bad_json"), 400)
    domain = store.normalize_domain(data.get("domain")) if isinstance(data, dict) else ""
    if not domain:
        return _err(i18n.T("api.domain"), 400)
    tenant_id = key["tenant_id"]
    existing = store.get_site_by_domain(tenant_id, domain)
    if existing:
        # Allerede registrert under denne kontoen — returner den, ikke en kopi.
        return JSONResponse(
            {"public_id": existing["public_id"], "domain": existing["domain"], "created": False}
        )
    tenant = store.get_tenant(tenant_id) or {}
    _, site_lim = store.plan_limits(tenant.get("plan") or "trial")
    if site_lim is not None and store.monthly_usage(tenant_id)["sites"] >= site_lim:
        # Samme grense og samme norske ordlyd som dashbordet (/app?limit=sites).
        return _err(
            i18n.T("app.site_limit_one" if site_lim == 1 else "app.site_limit", n=site_lim),
            403,
        )
    try:
        site = store.create_site(tenant_id, domain)
    except Exception:
        # Tapt kappløp (to samtidige kall med samme domene): raden finnes nå —
        # hent den i stedet for å svare 500 på noe som faktisk lyktes.
        raced = store.get_site_by_domain(tenant_id, domain)
        if raced:
            return JSONResponse(
                {"public_id": raced["public_id"], "domain": raced["domain"], "created": False}
            )
        raise
    return JSONResponse(
        {"public_id": site["public_id"], "domain": site["domain"], "created": True},
        status_code=201,
    )


def stats(request):
    """KPI-er + topp-lister for perioden, med forrige periode til sammenligning."""
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    month, err = _month(request)
    if err:
        return err
    if month:
        s = store.stats(site["id"], window=store.month_window(month))
        prev = store.kpis(site["id"], window=store.month_window(month, offset=1))
        return JSONResponse(
            {"site": request.query_params.get("site"), "month": month,
             "stats": _en_stats(s), "previous_period": prev}
        )
    s = store.stats(site["id"], days)
    prev = store.kpis(site["id"], days, offset=1)
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days,
         "stats": _en_stats(s), "previous_period": prev}
    )


def timeseries(request):
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days,
         "timeseries": store.timeseries(site["id"], days)}
    )


def breakdown(request):
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    prop = request.query_params.get("prop", "pages")
    if prop not in store._API_DIMS:
        return _err(i18n.T("api.prop", values=", ".join(store._API_DIMS)), 400)
    try:
        limit = min(1000, max(1, int(request.query_params.get("limit", "100"))))
    except ValueError:
        return _err(i18n.T("api.limit"), 400)
    month, err = _month(request)
    if err:
        return err

    def values(rows: list[dict]) -> list[dict]:
        return rows if prop == "pages" else _en(rows, "value")  # a path is the customer's own

    if month:
        return JSONResponse(
            {"site": request.query_params.get("site"), "month": month, "prop": prop,
             "breakdown": values(store.api_breakdown(site["id"], 0, prop, limit,
                                                     window=store.month_window(month)))}
        )
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days, "prop": prop,
         "breakdown": values(store.api_breakdown(site["id"], days, prop, limit))}
    )


def goals(request):
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days,
         "goals": store.goal_stats(site["id"], days)}
    )


def events(request):
    """Egendefinerte hendelser (alt som ikke er pageview)."""
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    out = [
        {"name": e["k"], "total": e["n"], "visitors": e["u"]}
        for e in store.top_events(site["id"], days)
    ]
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days, "events": out}
    )


def ecommerce(request):
    """E-handel: ordrer/omsetning per valuta + toppprodukter + kilde + betalingsmåte.

    Beløp i øre (heltall). products/sources/payment_methods gjelder dominerende valuta
    (flest ordrer); kilde = besøkerens første kilde samme dag (hashen roterer daglig);
    betalingsmåte = slug butikken selv sendte i purchase-kallet ('ukjent' når utelatt)."""
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    try:
        limit = min(1000, max(1, int(request.query_params.get("limit", "100"))))
    except ValueError:
        return _err(i18n.T("api.limit"), 400)
    ec = store.ecommerce_stats(site["id"], days)
    dom = ec["by_currency"][0]["currency"] if ec["by_currency"] else "NOK"
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days,
         "orders": ec["orders"], "revenue": ec["by_currency"], "currency": dom,
         "products": store.top_products(site["id"], days, dom, limit),
         "sources": _en(store.revenue_by_source(site["id"], days, dom, limit), "src"),
         "payment_methods": _en(store.revenue_by_payment(site["id"], days, dom, limit), "method")}
    )


def anchors(request):
    """Dags-aggregater m/ sha256 + ev. BSV-txid — bevis på at tallene ikke er etterjustert."""
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, _, err = _site_and_days(request, key)
    if err:
        return err
    out = [
        {"day": str(r["day"]), "pageviews": r["pageviews"], "visitors": r["visitors"],
         "rollup_hash": r["rollup_hash"], "txid": r["txid"]}
        for r in store.recent_rollups(site["id"], limit=30)
    ]
    return JSONResponse({"site": request.query_params.get("site"), "anchors": out})


def bots(request):
    """Robots, AI crawlers and AI agents, counted apart from people (bot_daily).

    The unit is hits (pageviews/events), not unique visitors: robots get no visitor
    hash. classes = every class seen in the period; agents = top list (canonical name
    or generic token); ai_paths = the masked paths AI crawlers fetched."""
    key = _auth(request)
    if not key:
        return _err(i18n.T("api.bad_key"), 401)
    site, days, err = _site_and_days(request, key)
    if err:
        return err
    try:
        limit = min(100, max(1, int(request.query_params.get("limit", "20"))))
    except ValueError:
        return _err(i18n.T("api.limit"), 400)
    botcount.flush()
    b = store.bot_summary(site["id"], days, limit)
    return JSONResponse(
        {"site": request.query_params.get("site"), "period_days": days, "unit": "hits",
         "total": b["total"],
         "classes": [{"class": c["class"], "label": (BOT_CLASSES_EN if i18n.english() else BOT_CLASSES).get(c["class"], c["class"]),
                      "hits": c["n"]} for c in b["classes"]],
         "agents": [{"agent": a["agent"], "class": a["class"], "hits": a["n"]}
                    for a in b["agents"]],
         "ai_paths": [{"path": p["path"], "hits": p["n"]} for p in b["ai_paths"]],
         # The tracker is JavaScript, and most AI crawlers do not run it.
         "note": i18n.T("api.bots_note")}
    )
