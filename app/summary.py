"""Wording for the deterministic summary (app/insights.py), in the current brand's language.

One place for the text shared by the dashboard card, the report page and the weekly
email. Every number comes from `insights.summary`; nothing here queries the database.
Honesty rules in the wording:
  - Unike besøkende over flere dager is always labelled «summert per dag».
  - Search figures carry the 1–2 day Search Console lag.
  - Correlation is never written as causation; a note is quoted as the owner's note.
"""

from __future__ import annotations

import json
from datetime import date
from html import escape

from app import i18n
from app.insights import MOVER_MIN_ABS, MOVER_MIN_PCT, QUERY_MIN_ABS

T = i18n.T
TN = i18n.TN

def _period_phrase(days: int) -> str:
    if days in (1, 7, 30, 90, 180, 365):
        return T(f"period.phrase.{days}")
    return T("sum.last_days", n=days)


_DIM_ORDER = ("page", "source", "campaign", "device")

_NO_WEEKDAYS = ("mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag")
_NO_MONTHS = (
    "januar", "februar", "mars", "april", "mai", "juni",
    "juli", "august", "september", "oktober", "november", "desember",
)


def _n(n) -> str:
    num = f"{int(n or 0):,}"
    return num if i18n.english() else num.replace(",", "\u00a0")


def _dec(x, places: int = 1) -> str:
    num = f"{float(x or 0):.{places}f}"
    return num if i18n.english() else num.replace(".", ",")


def _pct(x, places: int = 1) -> str:
    return T("fmt.percent", n=_dec(x, places))


def _kr(cents, currency: str = "NOK") -> str:
    cents = cents or 0
    # The same rule as _fmt_kr in app/main.py: English pages keep the cents when there are any.
    amount = f"{cents / 100:,.2f}" if i18n.english() and round(cents) % 100 else _n(round(cents / 100))
    return f"{amount} {T('fmt.kr') if currency == 'NOK' else currency}"


def _dmy(iso: str) -> str:
    d = str(iso or "")[:10]
    if i18n.english() and len(d) == 10:
        return escape(i18n.en_date(d))
    return f"{d[8:10]}.{d[5:7]}.{d[0:4]}" if len(d) == 10 else escape(d)


def _long_date(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return escape(str(iso))
    if i18n.english():
        return f"{i18n.EN_WEEKDAYS[d.weekday()]} {d.day} {i18n.EN_MONTHS[d.month - 1]}"
    return f"{_NO_WEEKDAYS[d.weekday()]} {d.day}. {_NO_MONTHS[d.month - 1]}"


def _signed(diff: int) -> str:
    return f"+{_n(diff)}" if diff > 0 else f"−{_n(abs(diff))}"


def _change_phrase(stat: dict) -> str:
    """«+12 %», «−3 %», «ny» when there was nothing before, «» when not comparable."""
    now, prev = int(stat.get("now") or 0), int(stat.get("prev") or 0)
    if now == prev:
        return T('sum.unchanged') if now else ""
    if prev == 0:
        return T("sum.new")
    pct = stat.get("pct")
    if pct is None:
        return f"{_signed(now - prev)}"
    if abs(pct) >= 1000:  # tiny previous base: absolute delta says more than %.
        return _signed(now - prev)
    return ("+" if pct > 0 else "−") + _pct(abs(pct), 0 if abs(pct) >= 10 else 1)


def _with_change(label: str, stat: dict) -> str:
    phrase = _change_phrase(stat)
    return f"{label}: {_n(stat['now'])}" + (f" ({phrase})" if phrase else "")


def _campaign_label(key: str) -> str:
    try:
        parts = json.loads(key)
        if isinstance(parts, list):
            return " · ".join(str(p) for p in parts if p) or T("common.unknown")
    except (ValueError, TypeError):
        pass
    return str(key)


def _shown(value) -> str:
    """Values the store writes itself are Norwegian; the English front translates them."""
    v = str(value)
    return {"direkte": "direct", "ukjent": "unknown", "Annet": "Other"}.get(v, v) if i18n.english() else v


def _mover_label(dim: str, key: str) -> str:
    if dim == "campaign":
        return _campaign_label(key)
    if dim == "source" and key == "direkte":
        return T("conv.direct")
    if dim == "device":
        return T(f"device.{key}") if key in ("desktop", "mobil", "tablet") else _shown(key)
    return _shown(key)


def _join(parts: list[str]) -> str:
    """A list inside one sentence. English uses commas, Norwegian keeps its semicolons."""
    return (", " if i18n.english() else "; ").join(parts)


def _notes_phrase(notes: list[dict], limit: int = 3) -> str:
    bits = [T("sum.note_bit", date=_dmy(n["day"]), text=n["text"]) for n in notes[:limit]]
    if len(notes) > limit:
        bits.append(T('sum.more', a=len(notes) - limit))
    return _join(bits)


def bullets(facts: dict) -> list[str]:
    """The summary as plain Norwegian sentences (no bullet prefix, no HTML)."""
    days = int(facts.get("days") or 7)
    k = facts["kpis"]
    pv = k["pageviews"]
    out: list[str] = []

    if pv["now"] == 0:
        line = T("sum.no_visits", period=_period_phrase(days))
        if pv["prev"]:
            line += TN('sum.prev_views', pv['prev'], a=_n(pv['prev']))
        out.append(line)
    else:
        vis_label = T("sum.visitors") if days == 1 else T("sum.visitors_summed")
        traffic = (
            _with_change(vis_label, k["visitors"]) + ". "
            + _with_change(T("sum.pageviews"), pv) + ". "
            + _with_change(T("sum.visits"), k["sessions"]) + "."
        )
        out.append(traffic)
        b = k["bounce_rate"]
        if k["sessions"]["now"] or k["sessions"]["prev"]:
            eng = T('sum.bounce', a=_pct(b['now'], 0))
            if k["sessions"]["prev"]:
                eng += T('sum.bounce_prev', a=_pct(b['prev'], 0))
            eng += T('sum.depth', a=_dec(k['views_per_session']['now'], 1))
            out.append(eng)

    best = facts.get("best_day")
    if days > 1 and best:
        line = (
            T("sum.best_day_one" if best['pageviews'] == 1 else "sum.best_day",
              day=_long_date(best['day']), views=_n(best['pageviews']),
              visitors=_n(best['visitors']))
        )
        same_day = [n for n in (facts.get("notes") or []) if n["day"] == best["day"]]
        if same_day:
            line += T('sum.same_day', a=same_day[0]["text"])
        out.append(line)

    top_page = facts.get("top_page")
    if pv["now"] and top_page:
        share = _pct(top_page["share"], 0) if top_page["share"] else ""
        out.append(
            TN("sum.top_page", top_page['pageviews'], path=top_page['path'], views=_n(top_page['pageviews']))
            + (T("sum.of_traffic_paren", share=share) if share else "") + "."
        )
    top_src = facts.get("top_source")
    if pv["now"] and top_src:
        label = T("conv.direct") if top_src["src"] == "direkte" else _shown(top_src["src"])
        share = _pct(top_src["share"], 0) if top_src["share"] else ""
        out.append(
            T("sum.top_source", source=label)
            + (T("sum.of_views_dash", share=share) if share else "") + "."
        )

    for g in (facts.get("goals") or [])[:5]:
        line = T("sum.goal", name=g["name"], n=_n(g["completions"]), rate=_pct(g['rate'], 1))
        if g["prev"] or g["completions"]:
            line += T("sum.goal_diff", diff=_signed(g['diff'])) if g["diff"] else ", " + T("sum.unchanged")
        out.append(line + ".")

    ec = facts.get("ecommerce")
    if ec:
        orders, rev = ec["orders"], ec["revenue_cents"]
        if orders["now"] == 0 and orders["prev"] > 0:
            line = T('sum.ecom_none', a=_n(orders['prev']))
        else:
            o_phrase, r_phrase = _change_phrase(orders), _change_phrase(rev)
            word = T("sum.order") if orders["now"] == 1 else T("sum.orders")
            line = (
                T("sum.ecom", n=_n(orders['now']), word=word)
                + (f" ({o_phrase})" if o_phrase else "")
                + T("sum.revenue", amount=_kr(rev['now'], ec['currency']))
                + (f" ({r_phrase})" if r_phrase else "")
            )
            if orders["now"]:
                line += T('sum.aov', a=_kr(ec['aov_cents']['now'], ec['currency']))
            line += "."
            if ec.get("top_product") and orders["now"]:
                tp = ec["top_product"]
                line += (
                    TN("sum.best_seller", tp['qty'], name=tp['name'], qty=_n(tp['qty']),
                      amount=_kr(tp['revenue_cents'], ec['currency']))
                )
        out.append(line)

    se = facts.get("search")
    if se:
        if se.get("has_search"):
            g = se["google"]
            impressions = _with_change(T("sum.views"), g["impressions"])
            if not i18n.english():  # Norwegian gives the second number without a label
                impressions = impressions.replace(T("sum.views") + ": ", "")
            line = T("sum.google") + _with_change(T("sum.clicks"), g["clicks"]) + ", " + impressions
            pos = g["position"]["now"]
            if pos is not None:
                line += T("sum.position", pos=_dec(pos, 1))
                if g["position"]["prev"] is not None:
                    line += T("sum.against", value=_dec(g['position']['prev'], 1))
            line += "."
            extras = []
            if se["bing"]["clicks"]["now"] or se["bing"]["impressions"]["now"]:
                extras.append(f"Bing: {_n(se['bing']['clicks']['now'])} " + TN("sum.clicks", se['bing']['clicks']['now']))
            if se["gmc"]["clicks"]["now"] or se["gmc"]["impressions"]["now"]:
                extras.append(f"Google Shopping: {_n(se['gmc']['clicks']['now'])} " + TN("sum.clicks", se['gmc']['clicks']['now']))
            if extras:
                line += " " + " · ".join(extras) + "."
            out.append(line)
        ai = se["ai"]
        if ai["now"] or ai["prev"]:
            out.append(
                _with_change(T("sum.ai_visits"), ai) + "."
            )

    notes = facts.get("notes") or []
    if notes:
        out.append(T("sum.notes", notes=_notes_phrase(notes)))

    return out


def change_bullets(changes: dict, limit: int = 3) -> list[str]:
    """«Hva endret seg?» as plain sentences per dimension that has movers."""
    out = []
    for dim in _DIM_ORDER:
        rows = (changes.get(dim) or [])[:limit]
        if not rows:
            continue
        parts = [
            f"{_mover_label(dim, r['key'])} {_signed(r['diff'])} "
            f"({_n(r['prev'])} → {_n(r['now'])})"
            for r in rows
        ]
        out.append(T(f"sum.dims.{dim}") + ": " + _join(parts) + ".")
    qrows = (changes.get("queries") or [])[:limit]
    if qrows:
        parts = [
            TN("sum.query_move", abs(r['diff']), query=r['k'], diff=_signed(r['diff']), prev=_n(r['prev_clicks']),
              now=_n(r['clicks']))
            for r in qrows
        ]
        out.append(T("sum.queries") + _join(parts) + ".")
    return out


def _threshold_core() -> str:
    return T("sum.threshold", visitors=MOVER_MIN_ABS, pct=round(MOVER_MIN_PCT))


def _threshold_note() -> str:
    return _threshold_core() + T("sum.threshold_queries", clicks=QUERY_MIN_ABS)


def render_inner(facts: dict) -> str:
    """Summary + changes as escaped HTML for the dashboard card and the report.

    The same deterministic facts as `bullets`/`change_bullets`, laid out as small
    fact tiles with micro-graphs: a day strip for the best day (peak highlighted,
    note days marked), share bars for the top page/source, progress lines for
    goals, key figures for e-commerce and move bars for «Hva endret seg?».
    No JavaScript and no new numbers: everything is the same facts dict.
    """
    k = facts.get("kpis") or {}
    kpv = k.get("pageviews") or {}
    kvis = k.get("visitors") or {}
    if not int(kpv.get("now") or 0) and not int(kvis.get("now") or 0):
        # Empty period keeps the plain sentences (the dashboard hides the card,
        # the report still shows it).
        items = "".join(f"<li>{escape(b)}</li>" for b in bullets(facts))
        return (
            f"<h3>{T('sum.h')}</h3>"
            f'<ul class=sumlist style="margin:.4rem 0 .6rem;padding-left:1.2rem;font-size:.92rem;line-height:1.55">{items}</ul>'
            f"<h3>{T('sum.changed_h')}</h3>"
            '<ul class=sumlist style="margin:.4rem 0 .6rem;padding-left:1.2rem;font-size:.92rem;line-height:1.55">'
            f"<li>{escape(_threshold_core())}</li></ul>"
            f'<p class=hint style="margin:.4rem 0 0">{escape(_threshold_note())} {escape(T("sum.count_note"))}</p>'
        )

    days = int(facts.get("days") or 7)
    period = _period_phrase(days)
    series = facts.get("series") or []
    notes = facts.get("notes") or []
    blocks: list[str] = []
    singles: list[str] = []

    best = facts.get("best_day")
    if days > 1 and best:
        same_day = [n for n in notes if n["day"] == best["day"]]
        note_html = (
            '<div class="mg-samenote"><span class="mg-ndot"></span><span>'
            f"{T('sum.same_day_tile', text=escape(str(same_day[0]['text'])))}</span></div>"
            if same_day
            else ""
        )
        note_hint = T("sum.dot_note") if notes else ""
        blocks.append(
            '<div class="mg-tile mg-span2">'
            f'<div class="mg-k">{T("sum.k.best_day")}</div>'
            '<div class="mg-besttop">'
            f'<span class="mg-date">{escape(_long_date(best["day"]))}</span>'
            f'<span class="mg-nums"><b>{_n(best["pageviews"])}</b> {TN("sum.u.pageviews", best["pageviews"])} · '
            f'<b>{_n(best["visitors"])}</b> {T("sum.u.unique")}</span>'
            "</div>"
            f"{_day_strip(series, notes, best['day'])}"
            f'<div class="mg-striphint">{T("sum.bar_is_day")}{escape(note_hint)}</div>'
            f"{note_html}"
            "</div>"
        )

    top_page = facts.get("top_page")
    if top_page:
        share_n = round(float(top_page.get("share") or 0), 1)
        share_pct = _pct(share_n, 0)
        blocks.append(
            '<div class="mg-tile">'
            f'<div class="mg-k">{T("sum.k.top_page")}</div>'
            f'<div class="mg-title">{escape(str(top_page["path"]))}</div>'
            f'<div class="mg-stat"><b>{_n(top_page["pageviews"])}</b> {TN("sum.u.pageviews", top_page["pageviews"])}</div>'
            '<div class="mg-share">'
            f'<div class="mg-track" role="img" aria-label="{escape(T("sum.of_traffic", share=share_pct))}">'
            f'<span style="width:{max(2.0, min(share_n, 100)):.1f}%"></span></div>'
            f'<span class="mg-share-val">{escape(T("sum.of_traffic", share=share_pct))}</span>'
            "</div></div>"
        )

    top_src = facts.get("top_source")
    if top_src:
        label = T("conv.direct") if top_src["src"] == "direkte" else _shown(top_src["src"])
        share_n = round(float(top_src.get("share") or 0), 1)
        share_pct = _pct(share_n, 0)
        blocks.append(
            '<div class="mg-tile">'
            f'<div class="mg-k">{T("sum.k.top_source")}</div>'
            f'<div class="mg-title">{escape(label)}</div>'
            f'<div class="mg-stat"><b>{_n(top_src["pageviews"])}</b> {TN("sum.u.pageviews", top_src["pageviews"])}</div>'
            '<div class="mg-share">'
            f'<div class="mg-track" role="img" aria-label="{escape(T("sum.of_views", share=share_pct))}">'
            f'<span style="width:{max(2.0, min(share_n, 100)):.1f}%"></span></div>'
            f'<span class="mg-share-val">{escape(T("sum.of_views", share=share_pct))}</span>'
            "</div></div>"
        )

    goals = (facts.get("goals") or [])[:5]
    if goals:
        rows = []
        for g in goals:
            rate = float(g.get("rate") or 0)
            width = max(0.0, min(rate, 100.0))
            chip = ""
            if g.get("prev") or g.get("completions"):
                chip = _chip_from_diff(int(g.get("diff") or 0), int(g.get("prev") or 0))
            zero = " mg-zero" if not g.get("completions") else ""
            rows.append(
                f'<div class="mg-goal{zero}">'
                '<div class="mg-goal-head">'
                f'<span class="mg-goal-name">{escape(str(g["name"]))}</span>{chip}</div>'
                f'<div class="mg-goal-meta"><b>{_n(g["completions"])}</b> {T("sum.completed")} · '
                f"{escape(T('sum.of_visitors', share=_pct(rate, 1)))}</div>"
                f'<div class="mg-track"><span style="width:{width:.1f}%"></span></div>'
                "</div>"
            )
        singles.append(
            f'<div class="mg-tile"><div class="mg-k">{T("sum.k.goals")}</div>' + "".join(rows) + "</div>"
        )

    ec = facts.get("ecommerce")
    if ec:
        cur = ec.get("currency") or "NOK"
        orders, rev, aov = ec["orders"], ec["revenue_cents"], ec["aov_cents"]
        now_orders = int(orders.get("now") or 0)
        if now_orders == 0 and int(orders.get("prev") or 0) > 0:
            body = (
                f'<div class="mg-empty">{T("sum.no_orders", n=_n(orders["prev"]))}</div>'
            )
        else:
            word = T("sum.order_cap") if now_orders == 1 else T("sum.orders_cap")
            top_p = ""
            if ec.get("top_product") and now_orders:
                tp = ec["top_product"]
                top_p = (
                    f'<div class="mg-sub">{T("sum.best_seller_label")} <b>'
                    f'{escape(str(tp["name"]))}</b> · {_n(tp["qty"])} {TN("sum.pcs", tp["qty"])} · '
                    f'{escape(_kr(tp["revenue_cents"], cur))}</div>'
                )
            body = (
                '<div class="mg-facts">'
                f'<div class="mg-fact"><span>{word}</span><b>{_n(now_orders)}</b>'
                f"{_chip_from_stat(orders)}</div>"
                f'<div class="mg-fact"><span>{T("sum.k.revenue")}</span><b>{escape(_kr(rev["now"], cur))}</b>'
                f"{_chip_from_stat(rev)}</div>"
                f'<div class="mg-fact"><span>{T("sum.k.aov")}</span><b>{escape(_kr(aov["now"], cur))}</b>'
                f"{_chip_from_stat(aov)}</div>"
                "</div>"
                f"{top_p}"
            )
        singles.append(
            f'<div class="mg-tile"><div class="mg-k">{T("sum.k.ecom")}</div>' + body + "</div>"
        )

    se = facts.get("search")
    if se:
        srows = []
        if se.get("has_search"):
            g = se["google"]
            pos = g["position"]["now"]
            pos_html = ""
            if pos is not None:
                pos_html = f'<div class="mg-sub">{T("sum.avg_position")} {escape(_dec(pos, 1))}'
                if g["position"]["prev"] is not None:
                    pos_html += (
                        f' <span class="mg-muted">{T("sum.against", value=escape(_dec(g["position"]["prev"], 1))).strip()}</span>'
                    )
                pos_html += "</div>"
            extras = []
            if se["bing"]["clicks"]["now"] or se["bing"]["impressions"]["now"]:
                extras.append(f'Bing: {_n(se["bing"]["clicks"]["now"])} {TN("sum.clicks", se["bing"]["clicks"]["now"])}')
            if se["gmc"]["clicks"]["now"] or se["gmc"]["impressions"]["now"]:
                extras.append(f'Google Shopping: {_n(se["gmc"]["clicks"]["now"])} {TN("sum.clicks", se["gmc"]["clicks"]["now"])}')
            extra_html = (
                f'<div class="mg-sub mg-muted">{escape(" · ".join(extras))}</div>'
                if extras
                else ""
            )
            srows.append(
                f'<div class="mg-srow"><div class="mg-srow-l">{T("sum.google_tile")} '
                f'<span class="mg-muted">{T("sum.until")}</span></div>'
                '<div class="mg-srow-f">'
                f'<span><b>{_n(g["clicks"]["now"])}</b> {TN("sum.clicks", g["clicks"]["now"])} {_chip_from_stat(g["clicks"])}</span>'
                f'<span><b>{_n(g["impressions"]["now"])}</b> {TN("sum.views", g["impressions"]["now"])} {_chip_from_stat(g["impressions"])}</span>'
                f"</div>{pos_html}{extra_html}</div>"
            )
        ai = se["ai"]
        if int(ai.get("now") or 0) or int(ai.get("prev") or 0):
            srows.append(
                f'<div class="mg-srow"><div class="mg-srow-l">{T("sum.ai_visits")}</div>'
                '<div class="mg-srow-f">'
                f'<span><b>{_n(ai["now"])}</b> {TN("sum.u.visitors", ai["now"])} {_chip_from_stat(ai)}</span>'
                "</div></div>"
            )
        if srows:
            singles.append(
                f'<div class="mg-tile"><div class="mg-k">{T("search.h3")}</div>'
                + "".join(srows)
                + "</div>"
            )

    if notes:
        nrows = "".join(
            f'<div class="mg-nrow"><span class="mg-ndate">{escape(_dmy(n["day"]))}</span>'
            f'<span>{escape(str(n["text"]))}</span></div>'
            for n in notes[:3]
        )
        more = (
            f'<div class="mg-sub mg-muted">{T("sum.more", a=len(notes) - 3)}</div>' if len(notes) > 3 else ""
        )
        singles.append(
            f'<div class="mg-tile"><div class="mg-k">{T("sum.k.notes")}</div>'
            + nrows
            + more
            + "</div>"
        )

    # Pair the 1-span tiles; a lone last tile spans both columns.
    for i in range(0, len(singles), 2):
        if i + 1 < len(singles):
            blocks.append(singles[i])
            blocks.append(singles[i + 1])
        else:
            blocks.append(singles[i].replace('class="mg-tile"', 'class="mg-tile mg-span2"', 1))

    changes = facts.get("changes") or {}
    dim_names = {d: T(f"sum.dim.{d}") for d in _DIM_ORDER}
    movers: list[dict] = []
    for dim in _DIM_ORDER:
        for r in (changes.get(dim) or [])[:3]:
            movers.append({
                "dim": dim_names[dim],
                "label": _mover_label(dim, r["key"]),
                "num": f"{_n(r['prev'])} → {_n(r['now'])}",
                "diff": int(r["diff"]),
                "prev": int(r["prev"]),
                "unit": "",
            })
    for r in (changes.get("queries") or [])[:3]:
        movers.append({
            "dim": T("sum.dim_query"),
            "label": T("sum.quoted", text=r["k"]),
            "num": f"{_n(r['prev_clicks'])} → {_n(r['clicks'])} " + TN("sum.clicks", r["clicks"]),
            "diff": int(r["diff"]),
            "prev": int(r["prev_clicks"]),
            "unit": TN("sum.clicks", abs(int(r["diff"]))),
        })
    if movers:
        max_abs = max(abs(m["diff"]) for m in movers) or 1
        mrows = []
        for m in movers:
            w = max(8.0, abs(m["diff"]) / max_abs * 100.0)
            cls = "pos" if m["diff"] > 0 else "neg"
            mrows.append(
                '<div class="mg-mv-row">'
                f'<span class="mg-mv-dim">{escape(m["dim"])}</span>'
                f'<span class="mg-mv-key" title="{escape(m["label"])}">{escape(m["label"])}</span>'
                f'<span class="mg-mv-num">{escape(m["num"])}</span>'
                f'{_chip_from_diff(m["diff"], m["prev"], m["unit"])}'
                f'<span class="mg-mv-bar" title="{T("sum.change_title", diff=escape(_signed(m["diff"])))}">'
                f'<i class="{cls}" style="width:{w:.1f}%"></i></span>'
                "</div>"
            )
        changes_html = '<div class="mg-movers">' + "".join(mrows) + "</div>"
    else:
        changes_html = (
            f"<p class=\"mg-empty-line\">{T('sum.nothing_moved', visitors=MOVER_MIN_ABS, pct=round(MOVER_MIN_PCT))}</p>"
        )

    return (
        '<div class="mg">'
        f'<div class="mg-head"><h3>{T("sum.h")}</h3>'
        f'<span class="mg-period">{escape(period)} · {T("delta.vs")}</span></div>'
        f'<div class="mg-grid">{"".join(blocks)}</div>'
        f'<div class="mg-changes"><h3>{T("sum.changed_h")}</h3>'
        f"{changes_html}</div>"
        f'<p class="hint" style="margin:.65rem 0 0">{escape(_threshold_note())} {escape(T("sum.count_note"))}</p>'
        "</div>"
    )


def _chip_from_stat(stat: dict) -> str:
    """Delta chip for a {now, prev, diff, pct} stat: arrow + sign, not colour alone."""
    phrase = _change_phrase(stat)
    if not phrase:
        return ""
    if phrase == T("sum.unchanged"):
        return f'<span class="chip flat">{phrase}</span>'
    if phrase == T("sum.new"):
        return f'<span class="chip up" title="{T("sum.no_prev_traffic")}">▲ {phrase}</span>'
    up = not phrase.startswith("−") and not phrase.startswith("-")
    cls, arrow = ("up", "▲") if up else ("down", "▼")
    return (
        f'<span class="chip {cls}" title="{T("delta.vs")}: {int(stat.get("prev") or 0)}">'
        f"{arrow} {escape(phrase)}</span>"
    )


def _chip_from_diff(diff: int, prev: int, unit: str = "") -> str:
    if diff == 0:
        return f'<span class="chip flat">{T("sum.unchanged")}</span>'
    up = diff > 0
    cls, arrow = ("up", "▲") if up else ("down", "▼")
    tail = f" {escape(unit)}" if unit else ""
    return (
        f'<span class="chip {cls}" title="{T("delta.vs")}: {int(prev)}">'
        f"{arrow} {escape(_signed(diff))}{tail}</span>"
    )


def _day_strip(series: list[dict], notes: list[dict], peak_day: str | None) -> str:
    """Small day strip for «Travleste dag»: one bar per day from the same daily
    series as the main chart, peak highlighted, a dot under note days."""
    if not series:
        return ""
    W, H = 1000, 54
    base, top = H - 13, 6
    n = len(series)
    slot = (W - 8) / n
    bw = max(2.0, slot * 0.62)
    peak_val = max((int(b.get("visitors") or 0) for b in series), default=0) or 1
    note_days = {str(x.get("day"))[:10]: x for x in (notes or [])}
    peak_idx = max(
        range(n),
        key=lambda i: (
            str(series[i].get("day"))[:10] == str(peak_day or "")[:10],
            int(series[i].get("visitors") or 0),
        ),
    )
    parts = [
        f'<svg class="mg-strip" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="{T("sum.strip_aria")}">'
    ]
    for i, b in enumerate(series):
        v = int(b.get("visitors") or 0)
        d = str(b.get("day") or "")[:10]
        h = (base - top) * (v / peak_val) if v else 0.0
        x = 4 + i * slot + (slot - bw) / 2
        y = base - h
        label = TN("sum.day_label", v, date=_dmy(d), n=_n(v))
        if i == peak_idx or v:
            cls = "mg-b peak" if i == peak_idx else "mg-b"
            parts.append(
                f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" '
                f'height="{max(h, 2.0):.1f}" rx="{min(2.2, bw / 2):.1f}">'
                f"<title>{escape(label)}</title></rect>"
            )
        if d in note_days:
            note = note_days[d]
            parts.append(
                f'<circle class="mg-nd" cx="{x + bw / 2:.1f}" cy="{H - 4.2}" r="2.4">'
                f"<title>{T('sum.note_title', date=escape(_dmy(d)), text=escape(str(note.get('text') or '')))}</title>"
                "</circle>"
            )
    parts.append("</svg>")
    return "".join(parts)


def render_text(domain: str, facts: dict) -> str:
    """Plain-text version for the weekly email / report text."""
    phrase = _period_phrase(int(facts.get("days") or 7))
    lines = [T("sum.mail_head", domain=domain, period=phrase)]
    lines += [f"• {b}" for b in bullets(facts)]
    ch = change_bullets(facts.get("changes") or {})
    if ch:
        lines.append(T("sum.changed_h"))
        lines += [f"• {b}" for b in ch]
        lines.append(_threshold_note())
    lines.append(T("sum.count_note"))
    return "\n".join(lines)


def notes_html(notes: list[dict]) -> str:
    """Escaped HTML list of notes (empty string when there are none)."""
    if not notes:
        return ""
    rows = "".join(
        f'<tr><td style="width:6.5rem;white-space:nowrap">{_dmy(n["day"])}</td>'
        f"<td>{escape(n['text'])}</td></tr>"
        for n in notes
    )
    return f"<table class=notes>{rows}</table>"
