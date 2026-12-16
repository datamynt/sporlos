"""Norwegian wording for the deterministic summary (app/insights.py).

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

from app.insights import MOVER_MIN_ABS, MOVER_MIN_PCT, QUERY_MIN_ABS

PERIOD_PHRASE = {
    1: "i dag",
    7: "siste 7 dager",
    30: "siste 30 dager",
    90: "siste 90 dager",
    180: "siste 6 måneder",
    365: "siste 12 måneder",
}

DIM_LABELS = {
    "page": "Sider",
    "source": "Kilder",
    "campaign": "Kampanjer",
    "device": "Enheter",
}

_DIM_ORDER = ("page", "source", "campaign", "device")

_NO_WEEKDAYS = ("mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag")
_NO_MONTHS = (
    "januar", "februar", "mars", "april", "mai", "juni",
    "juli", "august", "september", "oktober", "november", "desember",
)


def _n(n) -> str:
    return f"{int(n or 0):,}".replace(",", " ")


def _dec(x, places: int = 1) -> str:
    return f"{float(x or 0):.{places}f}".replace(".", ",")


def _pct(x, places: int = 1) -> str:
    return f"{_dec(x, places)} %"


def _kr(cents, currency: str = "NOK") -> str:
    return f"{_n(round((cents or 0) / 100))} {'kr' if currency == 'NOK' else currency}"


def _dmy(iso: str) -> str:
    d = str(iso or "")[:10]
    return f"{d[8:10]}.{d[5:7]}.{d[0:4]}" if len(d) == 10 else escape(d)


def _long_date(iso: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return escape(str(iso))
    return f"{_NO_WEEKDAYS[d.weekday()]} {d.day}. {_NO_MONTHS[d.month - 1]}"


def _signed(diff: int) -> str:
    return f"+{_n(diff)}" if diff > 0 else f"−{_n(abs(diff))}"


def _change_phrase(stat: dict) -> str:
    """«+12 %», «−3 %», «ny» when there was nothing before, «» when not comparable."""
    now, prev = int(stat.get("now") or 0), int(stat.get("prev") or 0)
    if now == prev:
        return "uendret" if now else ""
    if prev == 0:
        return "ny"
    pct = stat.get("pct")
    if pct is None:
        return f"{_signed(now - prev)}"
    if abs(pct) >= 1000:  # tiny previous base: absolute delta says more than %.
        return _signed(now - prev)
    return f"{'+' if pct > 0 else '−'}{_dec(abs(pct), 0 if abs(pct) >= 10 else 1)} %"


def _with_change(label: str, stat: dict) -> str:
    phrase = _change_phrase(stat)
    return f"{label}: {_n(stat['now'])}" + (f" ({phrase})" if phrase else "")


def _campaign_label(key: str) -> str:
    try:
        parts = json.loads(key)
        if isinstance(parts, list):
            return " · ".join(str(p) for p in parts if p) or "ukjent"
    except (ValueError, TypeError):
        pass
    return str(key)


def _mover_label(dim: str, key: str) -> str:
    if dim == "campaign":
        return _campaign_label(key)
    if dim == "source" and key == "direkte":
        return "Direkte"
    if dim == "device":
        return {"desktop": "Datamaskin", "mobil": "Mobil", "tablet": "Nettbrett"}.get(key, key)
    return str(key)


def _notes_phrase(notes: list[dict], limit: int = 3) -> str:
    bits = [f'{_dmy(n["day"])} «{n["text"]}»' for n in notes[:limit]]
    if len(notes) > limit:
        bits.append(f"+{len(notes) - limit} til")
    return "; ".join(bits)


def bullets(facts: dict) -> list[str]:
    """The summary as plain Norwegian sentences (no bullet prefix, no HTML)."""
    days = int(facts.get("days") or 7)
    k = facts["kpis"]
    pv = k["pageviews"]
    out: list[str] = []

    if pv["now"] == 0:
        line = f"Ingen besøk målt i {PERIOD_PHRASE.get(days, f'siste {days} dager')}."
        if pv["prev"]:
            line += f" Forrige periode: {_n(pv['prev'])} sidevisninger."
        out.append(line)
    else:
        vis_label = "Unike besøkende" if days == 1 else "Unike besøkende (summert per dag)"
        traffic = (
            _with_change(vis_label, k["visitors"]) + ". "
            + _with_change("Sidevisninger", pv) + ". "
            + _with_change("Besøk", k["sessions"]) + "."
        )
        out.append(traffic)
        b = k["bounce_rate"]
        if k["sessions"]["now"] or k["sessions"]["prev"]:
            eng = f"Fluktfrekvens: {_pct(b['now'], 0)}"
            if k["sessions"]["prev"]:
                eng += f" (mot {_pct(b['prev'], 0)} forrige periode)"
            eng += f". Sider per besøk: {_dec(k['views_per_session']['now'], 1)}."
            out.append(eng)

    best = facts.get("best_day")
    if days > 1 and best:
        line = (
            f"Travleste dag: {_long_date(best['day'])} — "
            f"{_n(best['pageviews'])} sidevisninger, {_n(best['visitors'])} unike."
        )
        same_day = [n for n in (facts.get("notes") or []) if n["day"] == best["day"]]
        if same_day:
            line += f' Merknad samme dag: «{same_day[0]["text"]}».'
        out.append(line)

    top_page = facts.get("top_page")
    if pv["now"] and top_page:
        share = _pct(top_page["share"], 0) if top_page["share"] else ""
        out.append(
            f"Mest besøkte side: {top_page['path']} — {_n(top_page['pageviews'])} sidevisninger"
            + (f" ({share} av trafikken)" if share else "") + "."
        )
    top_src = facts.get("top_source")
    if pv["now"] and top_src:
        label = "Direkte" if top_src["src"] == "direkte" else top_src["src"]
        share = _pct(top_src["share"], 0) if top_src["share"] else ""
        out.append(
            f"Største kilde: {label}"
            + (f" — {share} av sidevisningene" if share else "") + "."
        )

    for g in (facts.get("goals") or [])[:5]:
        line = (
            f'Mål «{g["name"]}»: {_n(g["completions"])} fullført '
            f"({_pct(g['rate'], 1)} av besøkende)"
        )
        if g["prev"] or g["completions"]:
            line += f", {_signed(g['diff'])} mot forrige periode" if g["diff"] else ", uendret"
        out.append(line + ".")

    ec = facts.get("ecommerce")
    if ec:
        orders, rev = ec["orders"], ec["revenue_cents"]
        if orders["now"] == 0 and orders["prev"] > 0:
            line = f"E-handel: ingen ordrer (forrige periode: {_n(orders['prev'])})."
        else:
            o_phrase, r_phrase = _change_phrase(orders), _change_phrase(rev)
            word = "ordre" if orders["now"] == 1 else "ordrer"
            line = (
                f"E-handel: {_n(orders['now'])} {word}"
                + (f" ({o_phrase})" if o_phrase else "")
                + f", omsetning {_kr(rev['now'], ec['currency'])}"
                + (f" ({r_phrase})" if r_phrase else "")
            )
            if orders["now"]:
                line += f". Snittordre {_kr(ec['aov_cents']['now'], ec['currency'])}"
            line += "."
            if ec.get("top_product") and orders["now"]:
                tp = ec["top_product"]
                line += (
                    f" Mest solgte: {tp['name']} ({_n(tp['qty'])} stk, "
                    f"{_kr(tp['revenue_cents'], ec['currency'])})."
                )
        out.append(line)

    se = facts.get("search")
    if se:
        if se.get("has_search"):
            g = se["google"]
            line = (
                "Google-søk (t.o.m. i forgårs): "
                + _with_change("klikk", g["clicks"]) + ", "
                + _with_change("visninger", g["impressions"]).replace("visninger: ", "")
            )
            pos = g["position"]["now"]
            if pos is not None:
                line += f"; snittposisjon {_dec(pos, 1)}"
                if g["position"]["prev"] is not None:
                    line += f" (mot {_dec(g['position']['prev'], 1)})"
            line += "."
            extras = []
            if se["bing"]["clicks"]["now"] or se["bing"]["impressions"]["now"]:
                extras.append(f"Bing: {_n(se['bing']['clicks']['now'])} klikk")
            if se["gmc"]["clicks"]["now"] or se["gmc"]["impressions"]["now"]:
                extras.append(f"Google Shopping: {_n(se['gmc']['clicks']['now'])} klikk")
            if extras:
                line += " " + " · ".join(extras) + "."
            out.append(line)
        ai = se["ai"]
        if ai["now"] or ai["prev"]:
            out.append(
                _with_change("Besøk fra KI-assistenter", ai) + "."
            )

    notes = facts.get("notes") or []
    if notes:
        out.append(f"Merknader i perioden: {_notes_phrase(notes)}.")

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
        out.append(f"{DIM_LABELS[dim]}: " + "; ".join(parts) + ".")
    qrows = (changes.get("queries") or [])[:limit]
    if qrows:
        parts = [
            f"«{r['k']}» {_signed(r['diff'])} klikk ({_n(r['prev_clicks'])} → {_n(r['clicks'])})"
            for r in qrows
        ]
        out.append("Søkeord: " + "; ".join(parts) + ".")
    return out


_THRESHOLD_CORE = (
    f"Terskel for endringer: minst {MOVER_MIN_ABS} besøkende og {round(MOVER_MIN_PCT)} % endring."
)
_THRESHOLD_NOTE = _THRESHOLD_CORE + f" (Søkeord: minst {QUERY_MIN_ABS} klikk.)"
_COUNT_NOTE = (
    "Unike besøkende over flere dager er summen av unike per dag — vi følger ingen på tvers av dager."
)


def render_inner(facts: dict) -> str:
    """Summary + changes as escaped HTML fragments (headings + lists), for a card."""
    items = "".join(f"<li>{escape(b)}</li>" for b in bullets(facts))
    ch = change_bullets(facts.get("changes") or {})
    if ch:
        ch_html = "".join(f"<li>{escape(b)}</li>" for b in ch)
    else:
        ch_html = f"<li>{escape(_THRESHOLD_CORE)}</li>"
    return (
        "<h3>Sammendrag</h3>"
        f'<ul class=sumlist style="margin:.4rem 0 .6rem;padding-left:1.2rem;font-size:.92rem;line-height:1.55">{items}</ul>'
        '<h3>Hva endret seg?</h3>'
        f'<ul class=sumlist style="margin:.4rem 0 .6rem;padding-left:1.2rem;font-size:.92rem;line-height:1.55">{ch_html}</ul>'
        f'<p class=hint style="margin:.4rem 0 0">{escape(_THRESHOLD_NOTE)} {escape(_COUNT_NOTE)}</p>'
    )


def render_text(domain: str, facts: dict) -> str:
    """Plain-text version for the weekly email / report text."""
    phrase = PERIOD_PHRASE.get(int(facts.get("days") or 7), f"siste {facts.get('days')} dager")
    lines = [f"Sporløs-sammendrag for {domain} ({phrase}):"]
    lines += [f"• {b}" for b in bullets(facts)]
    ch = change_bullets(facts.get("changes") or {})
    if ch:
        lines.append("Hva endret seg?")
        lines += [f"• {b}" for b in ch]
        lines.append(_THRESHOLD_NOTE)
    lines.append(_COUNT_NOTE)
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
