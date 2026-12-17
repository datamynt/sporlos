"""Deterministic insight layer: period summary facts + change decomposition.

Everything here is computed from the aggregates the dashboard already shows
(store.kpis / store.stats / history breakdowns / search_stats) — no new data is
collected, and no LLM decides what the numbers are. The wording lives in
app/summary.py.

Privacy rules carried through:
  - Unike besøkende over flere dager = summen av unike per dag (the hash rotates
    at UTC midnight). Never presented as "unique people this week".
  - Change attribution is based on visitor_hash within its own UTC day only.
  - Goal conversion (store.goal_conversion) attributes a completion to the
    completing hash's first pageview in the window — same day by construction.
  - Notes are the owner's own text, never visitor data.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app import store

# Thresholds for "hva endret seg": low enough for a small site, strict enough
# that ordinary week-to-week noise does not read as a finding.
MOVER_MIN_ABS = 3           # besøkende
MOVER_MIN_PCT = 25.0        # % når forrige verdi var > 0
QUERY_MIN_ABS = 2           # klikk
QUERY_MIN_PCT = 25.0

CHANGE_DIMS = ("page", "source", "campaign", "device")

_DIM_LABELS = {
    "page": "Sider",
    "source": "Kilder",
    "campaign": "Kampanjer",
    "device": "Enheter",
}


def _pct(now: int, prev: int) -> float | None:
    if not prev:
        return None
    return round((now - prev) / prev * 100, 1)


def _stat(now, prev) -> dict:
    now, prev = int(now or 0), int(prev or 0)
    return {"now": now, "prev": prev, "diff": now - prev, "pct": _pct(now, prev)}


def _pos_stat(now, prev) -> dict:
    diff = round(float(now) - float(prev), 1) if now is not None and prev is not None else None
    return {"now": now, "prev": prev, "diff": diff}


def _last_day(end: str) -> str:
    """Inclusive last calendar day of a half-open [start, end) window."""
    return (datetime.strptime(end[:10], "%Y-%m-%d").date() - timedelta(days=1)).isoformat()


def _breakdown(site_id: int, start: str, end: str, dims, cap: int = 500) -> dict:
    """Breakdowns for [start, end) in the history shape: dim -> {(key, ''): [n, u, rev]}.
    Uses history.event_dims on raw events for recent windows and history.merged (stored
    daily breakdowns + recent raw days) once the window reaches past the 90-day horizon."""
    from app import history

    if store._long(start):
        return history.merged(site_id, start, end, dims)
    with store._cursor() as cur:
        return history.event_dims(cur, site_id, start, end, dims, cap=cap)


def _pairs(d: dict, dim: str) -> dict[str, tuple[int, int]]:
    """dim rows -> {key: (pageviews, visitors)}."""
    out: dict[str, tuple[int, int]] = {}
    for (key, _currency), vals in (d.get(dim) or {}).items():
        out[str(key)] = (int(vals[0] or 0), int(vals[1] or 0))
    return out


def _movers(
    now: dict[str, tuple[int, int]],
    prev: dict[str, tuple[int, int]],
    limit: int,
    min_abs: int = MOVER_MIN_ABS,
    min_pct: float = MOVER_MIN_PCT,
) -> list[dict]:
    """Keys whose visitor change (daily-unique sum) passes the noise threshold."""
    rows = []
    for key in set(now) | set(prev):
        n_now, u_now = now.get(key, (0, 0))
        n_prev, u_prev = prev.get(key, (0, 0))
        diff = u_now - u_prev
        pct = _pct(u_now, u_prev)
        if abs(diff) < min_abs:
            continue
        if u_prev and (pct is None or abs(pct) < min_pct):
            continue
        rows.append({
            "key": key,
            "now": u_now,
            "prev": u_prev,
            "diff": diff,
            "pct": pct,
            "pageviews_now": n_now,
            "pageviews_prev": n_prev,
        })
    rows.sort(key=lambda r: (-abs(r["diff"]), r["key"]))
    return rows[:limit]


def _query_movers(site_id: int, days: int, limit: int) -> list[dict]:
    """Search Console query clicks now vs the previous like-length window."""
    cur = {q["k"]: q for q in store.search_top(site_id, days, "query", limit=200)}
    prev = {q["k"]: q for q in store.search_top(site_id, days, "query", limit=200, offset=1)}
    rows = []
    for key in set(cur) | set(prev):
        c, p = cur.get(key) or {}, prev.get(key) or {}
        now, before = int(c.get("clicks") or 0), int(p.get("clicks") or 0)
        diff = now - before
        pct = _pct(now, before)
        if abs(diff) < QUERY_MIN_ABS:
            continue
        if before and (pct is None or abs(pct) < QUERY_MIN_PCT):
            continue
        rows.append({
            "k": key,
            "clicks": now,
            "prev_clicks": before,
            "diff": diff,
            "pct": pct,
            "impressions": int(c.get("impressions") or 0),
            "position": c.get("position"),
        })
    rows.sort(key=lambda r: (-abs(r["diff"]), r["k"]))
    return rows[:limit]


def changes(site_id: int, days: int, limit: int = 5) -> dict:
    """What moved between this window and the previous one of equal length.

    Returns `{dimension: [{key, now, prev, diff, pct, ...}]}` for pages, sources,
    campaigns and devices, plus `queries` from Search Console (when connected).
    Deltas are in daily-unique visitors (page-level: a visitor counts once per day
    per page), matching the dashboard's "summert per dag" semantics."""
    start, end = store._period_window(days)
    pstart, pend = store._period_window(days, offset=1)
    cur_b = _breakdown(site_id, start, end, CHANGE_DIMS)
    prev_b = _breakdown(site_id, pstart, pend, CHANGE_DIMS)
    out = {
        dim: _movers(_pairs(cur_b, dim), _pairs(prev_b, dim), limit)
        for dim in CHANGE_DIMS
    }
    out["queries"] = (
        _query_movers(site_id, days, limit) if store.has_search(site_id) else []
    )
    return out


def _best_day(series: list[dict]) -> dict | None:
    days_with_data = [b for b in series if b["pageviews"] or b["visitors"]]
    if not days_with_data:
        return None
    best = max(days_with_data, key=lambda b: (b["visitors"], b["pageviews"], b["day"]))
    return {
        "day": str(best["day"]),
        "visitors": int(best["visitors"] or 0),
        "pageviews": int(best["pageviews"] or 0),
    }


def _top_item(items: list[dict], key_field: str, total: int) -> dict | None:
    if not items:
        return None
    top = items[0]
    n = int(top["n"] or 0)
    return {
        key_field: top[key_field],
        "pageviews": n,
        "share": round(n / total * 100, 1) if total else 0.0,
    }


def _goal_facts(site_id: int, days: int) -> list[dict]:
    cur = store.goal_stats(site_id, days)
    prev = {g["id"]: g for g in store.goal_stats(site_id, days, offset=1)}
    out = []
    for g in cur:
        p = prev.get(g["id"]) or {}
        before = int(p.get("completions") or 0)
        now = int(g["completions"] or 0)
        out.append({
            "id": g["id"],
            "name": g["name"],
            "match_type": g["match_type"],
            "match_value": g["match_value"],
            "completions": now,
            "prev": before,
            "diff": now - before,
            "rate": g["rate"],
            "prev_rate": p.get("rate"),
        })
    return out


def _ecom_facts(site_id: int, days: int) -> dict | None:
    if not store.has_ecommerce(site_id):
        return None
    ec = store.ecommerce_stats(site_id, days)
    prev = store.ecommerce_stats(site_id, days, offset=1)
    if ec["orders"] == 0 and prev["orders"] == 0:
        return None
    dom = (
        ec["by_currency"][0]["currency"]
        if ec["by_currency"]
        else prev["by_currency"][0]["currency"]
    )
    row = next((r for r in ec["by_currency"] if r["currency"] == dom), None)
    prow = next((r for r in prev["by_currency"] if r["currency"] == dom), None)
    orders, prev_orders = (row["orders"] if row else 0), (prow["orders"] if prow else 0)
    rev, prev_rev = (row["revenue_cents"] if row else 0), (prow["revenue_cents"] if prow else 0)
    aov = round(rev / orders) if orders else 0
    prev_aov = round(prev_rev / prev_orders) if prev_orders else 0
    top = store.top_products(site_id, days, dom, limit=1)
    return {
        "currency": dom,
        "orders": _stat(orders, prev_orders),
        "revenue_cents": _stat(rev, prev_rev),
        "aov_cents": _stat(aov, prev_aov),
        "top_product": top[0] if top else None,
    }


def _search_facts(site_id: int, days: int) -> dict | None:
    has_search = store.has_search(site_id)
    ai = store.ai_referrals(site_id, days)
    aip = store.ai_referrals(site_id, days, offset=1)
    if not has_search and ai["visitors"] == 0 and aip["visitors"] == 0:
        return None
    out = {
        "has_search": has_search,
        "ai": _stat(ai["visitors"], aip["visitors"]),
        "ai_views": _stat(ai["views"], aip["views"]),
    }
    if has_search:
        sk = store.search_kpis(site_id, days)
        skp = store.search_kpis(site_id, days, offset=1)
        out["google"] = {
            "clicks": _stat(sk["google"]["clicks"], skp["google"]["clicks"]),
            "impressions": _stat(sk["google"]["impressions"], skp["google"]["impressions"]),
            "position": _pos_stat(sk["google"]["position"], skp["google"]["position"]),
        }
        out["bing"] = {
            "clicks": _stat(sk["bing"]["clicks"], skp["bing"]["clicks"]),
            "impressions": _stat(sk["bing"]["impressions"], skp["bing"]["impressions"]),
        }
        out["gmc"] = {
            "clicks": _stat(sk["gmc"]["clicks"], skp["gmc"]["clicks"]),
            "impressions": _stat(sk["gmc"]["impressions"], skp["gmc"]["impressions"]),
        }
        out["top_queries"] = store.search_top(site_id, days, "query", limit=3)
        out["top_pages"] = store.search_top(site_id, days, "page", limit=3)
    return out


def health(site_id: int, goals: list | None = None) -> dict:
    last = store.last_event_at(site_id)
    return {
        "has_data": last is not None,
        "last_event_at": last.isoformat() if last else None,
        "has_goals": bool(goals),
        "search_connected": store.get_search_connection(site_id) is not None,
        "has_search": store.has_search(site_id),
    }


def summary(site_id: int, days: int = 7) -> dict:
    """Structured summary facts for one site and period.

    Keys are deliberately plain data (numbers, lists, dicts) so app/summary.py can
    render them, the email can use the same facts, and tests can check the math
    without scraping HTML."""
    start, end = store._period_window(days)
    cur_k = store.kpis(site_id, days)
    prev_k = store.kpis(site_id, days, offset=1)
    s = store.stats(site_id, days)
    total_pv = int(cur_k["pageviews"] or 0)
    sessions, prev_sessions = int(cur_k["sessions"] or 0), int(prev_k["sessions"] or 0)
    vps = round(total_pv / sessions, 1) if sessions else 0.0
    prev_vps = round((prev_k["pageviews"] or 0) / prev_sessions, 1) if prev_sessions else 0.0

    goals = _goal_facts(site_id, days)
    # One daily series feeds both the best-day fact and the small day strip on
    # the summary card (same query the best day already needed).
    series = [
        {
            "day": str(b["bucket"])[:10],
            "pageviews": int(b["pageviews"] or 0),
            "visitors": int(b["visitors"] or 0),
        }
        for b in store.timeseries(site_id, days, unit="day")
    ]
    notes = store.notes_in_range(site_id, start[:10], _last_day(end))
    facts = {
        "days": days,
        "start": start[:10],
        "end": _last_day(end),
        "kpis": {
            "visitors": _stat(cur_k["visitors"], prev_k["visitors"]),
            "pageviews": _stat(total_pv, prev_k["pageviews"]),
            "sessions": _stat(sessions, prev_sessions),
            "bounce_rate": {
                "now": cur_k["bounce_rate"],
                "prev": prev_k["bounce_rate"],
                "diff": round(cur_k["bounce_rate"] - prev_k["bounce_rate"]),
            },
            "views_per_session": {
                "now": vps,
                "prev": prev_vps,
                "diff": round(vps - prev_vps, 1),
            },
        },
        "best_day": _best_day(series),
        "series": series,
        "top_page": _top_item(s.get("top_paths") or [], "path", total_pv),
        "top_source": _top_item(s.get("top_sources") or [], "src", total_pv),
        "changes": changes(site_id, days),
        "goals": goals,
        "ecommerce": _ecom_facts(site_id, days),
        "search": _search_facts(site_id, days),
        "notes": notes,
        "health": health(site_id, goals),
    }
    return facts
