"""The Trackless landing page: one idea, boot prints in snow that disappear.

Returns the <main> element and its CSS; app/main.py adds the shared head, header and footer.
All CSS is scoped to `main.lp`, so it cannot change the shared shell. The dashboard is drawn
in HTML with sample data (marked as such on the page). The drawings in static/landing/ are
transparent ink on no paper: `.ink` ones are dark lines that dark mode inverts, night.webp has
light lines because it always sits on the dark band.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

from app import pricing

# Older Python versions have no .webp type and would serve it as text/plain, which nosniff blocks.
mimetypes.add_type("image/webp", ".webp")

_DIR = Path(__file__).resolve().parent.parent / "static" / "landing"


def _plate_url(name: str) -> str:
    """Content-hashed address: a new drawing is never shown from an old cache."""
    v = hashlib.sha256((_DIR / f"{name}.webp").read_bytes()).hexdigest()[:8]
    return f"/static/landing/{name}.webp?v={v}"


_PLATES = {n: _plate_url(n) for n in ("walker", "gate", "night", "cairn")}
_plate = _PLATES.__getitem__

# ── Sample data ───────────────────────────────────────────────────────────────────────────
# Visitors per day, 21 Nov to 20 Dec. Every other figure on the page follows from these.
DAYS = [52, 58, 61, 55, 49, 38, 34, 57, 63, 66, 60, 54, 41, 37, 62, 70, 73, 68, 59, 45, 40, 71,
        96, 118, 92, 77, 58, 49, 81, 88]
V = sum(DAYS)
PV = 4306
PAGES = [("/", 1249), ("/coffee/winter-blend", 904), ("/subscriptions", 603), ("/guides/pour-over", 474),
         ("/about", 258)]
SOURCES = [("google.com", 1765), ("direct", 947), ("newsletter", 646), ("chatgpt.com", 344),
           ("instagram.com", 258)]
COUNTRIES = [("Norway", 1895), ("Germany", 818), ("United Kingdom", 560), ("Sweden", 431),
             ("United States", 258)]

W, H = 640, 170
_LINE = "M" + " L".join(f"{i * W / (len(DAYS) - 1):.1f} {H - v / (max(DAYS) * 1.12) * H:.1f}"
                        for i, v in enumerate(DAYS))


def _code(seed: str, n: int = 10) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()[:n]


def _bars(rows) -> str:
    top = max(v for _, v in rows)
    return "<ul class=bars>" + "".join(
        f'<li><i style="width:{v / top * 78:.0f}%"></i><span>{k}</span><b>{v:,}</b></li>' for k, v in rows
    ) + "</ul>"


_SEAL = "".join(
    f"<tr><td>{d}<td>{v}<td><code>{_code(d + str(v), 12)}</code></tr>"
    for d, v in zip(("18 Dec", "19 Dec", "20 Dec"), DAYS[-3:])
)


def money(ore: int) -> str:
    """English formatting of an amount in øre: 99, 1,490, 123.75."""
    return f"{ore // 100:,}" if ore % 100 == 0 else f"{ore / 100:,.2f}"


def _plans(brand) -> str:
    def row(name, cents, views, sites, href, cta):
        # Agency has no list price in euro.
        price = f"<b>{pricing.eur(cents)}</b>/month<small>excl. VAT</small>" if cents else "By agreement"
        return (f"<tr><th scope=row>{name}<td>{price}"
                f'<td>{views}<small>{sites}</small><td><a href="{href}" aria-label="{cta}: {name}">{cta}</a></tr>')
    p = pricing.PLAN_EUR_CENTS
    return (
        row("Small", p["liten"], "10,000 page views", "1 site", "/signup?plan=liten", "Try free")
        + row("Growth", p["vekst"], "100,000 page views", "10 sites", "/signup?plan=vekst", "Try free")
        + row("Pro", p["pro"], "1 million page views", "15 sites", "/signup?plan=pro", "Try free")
        + row("Agency", None, "Your volume", f"from {pricing.BYRA_FROM_SITES} sites",
              f"mailto:{brand.contact_email}?subject=Agency%20plan", "Contact us")
    )


CSS = """
main.lp h1,main.lp h2,main.lp h3{letter-spacing:-.022em;line-height:1.12;margin:0;text-wrap:balance}
main.lp h1{font-size:clamp(38px,5.2vw,60px);font-weight:700;line-height:1.04}
main.lp h2{font-size:clamp(28px,3.3vw,40px);font-weight:700}
main.lp h3{font-size:19px;font-weight:650}main.lp p{margin:0;text-wrap:pretty}main.lp .m{color:var(--muted)}
main.lp .hero{position:relative}
main.lp .hero .wrap{position:relative}
main.lp .hero img{position:absolute;right:max(-23vw,-330px);top:-62px;pointer-events:none;width:min(1040px,76vw);height:auto;max-width:none;z-index:0;
-webkit-mask:linear-gradient(90deg,transparent 0,#000 14%);mask:linear-gradient(90deg,transparent 0,#000 14%)}
main.lp .say{position:relative;z-index:1;max-width:545px;padding:76px 0 120px}
main.lp .say p{font-size:20px;line-height:1.5;margin:22px 0 30px;max-width:27em}
main.lp .go{display:flex;flex-wrap:wrap;gap:14px 24px;align-items:center}main.lp .say small{display:block;margin-top:18px;font-size:15px;color:var(--muted)}
main.lp .win{position:relative;z-index:2;background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:0 30px 60px -34px rgba(23,38,62,.42);overflow:hidden}
main.lp .top{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:18px 26px;border-bottom:1px solid var(--line)}
main.lp .top b{font-size:19px}main.lp .per{display:flex;gap:4px;font-size:14px;color:var(--muted)}main.lp .per span{padding:5px 11px;border-radius:99px;white-space:nowrap}main.lp .per .on{background:var(--btn-bg);color:#fff}
main.lp .kp{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid var(--line)}
main.lp .kp div{padding:18px 26px;border-left:1px solid var(--line);font-size:15px;color:var(--muted)}main.lp .kp div:first-child{border:0}
main.lp .kp b{display:block;color:var(--ink);font-size:30px;line-height:1.2;letter-spacing:-.02em}main.lp .kp em{font-style:normal;color:var(--ok);font-weight:600;margin-left:6px}
main.lp .ch{padding:22px 26px 14px;position:relative}main.lp .ch svg{display:block;width:100%;height:190px;overflow:visible}
main.lp .ax{display:flex;justify-content:space-between;font-size:14px;color:var(--muted);padding-top:8px}
main.lp .note{position:absolute;top:14px;right:calc(26px + (100% - 52px)*.235);transform:translateX(-14px);background:#17263e;color:#fff;box-shadow:0 0 0 1px rgba(154,166,191,.35);font-size:14px;padding:4px 10px;border-radius:6px;white-space:nowrap}
main.lp .g3{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid var(--line)}main.lp .g3>div{padding:20px 26px 24px;border-left:1px solid var(--line)}main.lp .g3>div:first-child{border:0}
main.lp .g3 h3,main.lp .pan h3{font-size:16px;margin-bottom:10px}
main.lp .bars{list-style:none;margin:0;padding:0;font-size:15px}main.lp .bars li{position:relative;display:flex;justify-content:space-between;gap:10px;padding:5px 9px;margin-bottom:3px}
main.lp .bars i{position:absolute;inset:0 auto 0 0;background:var(--bar);border-radius:4px}main.lp .bars span,main.lp .bars b{position:relative;font-weight:400}main.lp .bars span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}main.lp .bars b{color:var(--muted)}
main.lp .cap{font-size:15px;color:var(--muted);margin-top:14px}
main.lp .sec{padding:112px 0}main.lp .two{display:grid;grid-template-columns:1fr 1fr;gap:72px;align-items:center}
main.lp .two img{width:100%;height:auto;display:block}main.lp .two p.l{font-size:19px;margin-top:18px;color:var(--muted)}
main.lp dl{margin:30px 0 0}main.lp dt{font-weight:650;padding-top:14px;border-top:1px solid var(--line)}main.lp dd{margin:2px 0 14px;color:var(--muted)}
main.lp .dark{background:#121d31;color:#e2e9f5;}main.lp .dark .m,main.lp .dark .two p.l{color:#a9b6cb}
main.lp .days{margin-top:32px;border-top:1px solid #33425c}main.lp .days div{display:grid;grid-template-columns:7.5em 1fr auto;gap:14px;align-items:baseline;padding:13px 0;border-bottom:1px solid #33425c}
main.lp .days code{font-size:16px;color:#fff}main.lp .days span:last-child{color:#a9b6cb;font-size:15px;text-align:right}
main.lp code{font-family:ui-monospace,'SF Mono',Menlo,Consolas,monospace}
main.lp .pans{display:grid;grid-template-columns:7fr 5fr;gap:24px;margin-top:44px}
main.lp .pan{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:26px 28px}main.lp .pan>p{color:var(--muted);margin-bottom:20px}main.lp .pan h3{font-size:20px;margin-bottom:5px}
main.lp .chg{display:grid;grid-template-columns:1fr auto 4.6em;gap:4px 16px;font-size:16px}main.lp .chg>*{padding:9px 0;border-top:1px solid var(--line)}main.lp .chg span{color:var(--muted)}main.lp .chg b{text-align:right;color:var(--ok)}main.lp .chg b.d{color:var(--err)}
main.lp .fun{display:grid;gap:12px;font-size:16px}main.lp .fun div{display:grid;grid-template-columns:1fr auto;gap:3px 12px}main.lp .fun b{font-weight:600}main.lp .fun i{grid-column:1/-1;height:9px;border-radius:3px;background:var(--accent-fill);opacity:.35}main.lp .fun div:last-child i{opacity:1}
main.lp .wide{grid-column:1/-1;display:grid;grid-template-columns:repeat(3,1fr);gap:36px}main.lp .wide p{color:var(--muted);margin:0}
main.lp table{width:100%;border-collapse:collapse}main.lp .seal{margin-top:28px;font-size:16px}main.lp .seal th{font-weight:500;color:var(--muted);text-align:left;font-size:15px}main.lp .seal td,main.lp .seal th{padding:11px 0;border-bottom:1px solid var(--line)}
main.lp pre{border:1px solid #33425c;margin:26px 0 0;background:#121d31;color:#e2e9f5;border-radius:10px;padding:22px 24px;font-size:15px;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}main.lp pre u{text-decoration:none;color:#8fb3ff}
main.lp .pl{margin-top:40px}main.lp .pl td,main.lp .pl th{padding:19px 14px 19px 0;border-bottom:1px solid var(--line);text-align:left;font-weight:400;vertical-align:baseline}main.lp .pl th{font-weight:650;font-size:20px}main.lp .pl b{font-size:24px;letter-spacing:-.02em}main.lp .pl small{display:block;color:var(--muted);font-size:14px}main.lp .pl td:last-child{text-align:right;padding-right:0}
main.lp .end{text-align:center;padding:104px 0}main.lp .end p{margin:16px auto 28px;max-width:32em;color:#a9b6cb;font-size:19px}main.lp .dark .btn{background:#fff;color:#121d31}main.lp .end .go{justify-content:center}
@media(max-width:900px){main.lp .two{grid-template-columns:1fr;gap:36px}main.lp .pans,main.lp .wide{grid-template-columns:1fr}main.lp .wide{gap:22px}main.lp .sec{padding:76px 0}
main.lp .say{padding:34px 0 30px;max-width:none}main.lp .hero img{position:static;height:auto;width:calc(100% + 60px);margin:-8px 0 -26px -10px;-webkit-mask:none;mask:none}main.lp .flip>:first-child{order:2}}
@media(max-width:640px){main.lp .say p{font-size:18px}main.lp .top,main.lp .ch,main.lp .g3>div,main.lp .kp div{padding-left:16px;padding-right:16px}main.lp .per span:not(.on){display:none}
main.lp .kp{grid-template-columns:1fr 1fr}main.lp .kp div:nth-child(3){border-left:0}main.lp .kp div:nth-child(n+3){border-top:1px solid var(--line)}main.lp .kp b{font-size:25px}
main.lp .g3{grid-template-columns:1fr}main.lp .g3>div{border-left:0;border-top:1px solid var(--line)}main.lp .g3>div:first-child{border-top:0}main.lp .note{right:auto;left:16px;transform:none;top:8px}main.lp .ch{padding-top:44px}main.lp .ch svg{height:130px}
main.lp .pan{padding:20px 18px}main.lp .days div{grid-template-columns:5.6em 1fr}main.lp .days span:last-child{display:none}
main.lp .pl tr{display:grid;grid-template-columns:1fr auto;padding:16px 0;border-bottom:1px solid var(--line)}main.lp .pl td,main.lp .pl th{border:0;padding:3px 0}main.lp .pl td:nth-child(2){text-align:right}main.lp .pl td:last-child{text-align:right}}
main.lp a{text-underline-offset:.2em}main.lp a:not(.btn){color:inherit}
:root[data-theme="dark"] main.lp .ink{filter:invert(1) hue-rotate(180deg)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) main.lp .ink{filter:invert(1) hue-rotate(180deg)}}
footer.site{margin-top:0}
"""


def main_html(brand) -> str:
    return f"""<main class=lp><header class=hero><div class=wrap>
<img class=ink src="{_plate("walker")}" width=1376 height=768 alt="Ink drawing of a hiker crossing a snowfield. The boot prints fade away behind them.">
<div class=say><h1>Web analytics that leaves no tracks</h1>
<p>See what people read, where they came from and what they bought. No cookies, and no IP addresses stored.</p>
<div class=go><a class=btn href="/signup">Try free for 30 days</a><a href="#product">See the dashboard</a></div><small>No card needed. Open source.</small></div>
<div class=win id=product>
<div class=top><b>fjordcoffee.example</b><div class=per><span>Today</span><span>7 days</span><span class=on>30 days</span><span>90 days</span><span>12 months</span></div></div>
<div class=kp><div><b>{V:,}</b>unique visitors<em>↑ 14%</em></div><div><b>{PV:,}</b>page views<em>↑ 11%</em></div><div><b>38%</b>bounce rate</div><div><b>{PV / V:.1f}</b>pages per visit</div></div>
<div class=ch><span class=note>13 Dec: Newsletter sent</span><svg viewBox="0 0 {W} {H}" preserveAspectRatio=none role=img aria-label="Visitors per day over 30 days, with a peak of {max(DAYS)} on 14 December"><path d="{_LINE} L{W} {H} L0 {H}Z" style="fill:var(--bar)"/><path d="{_LINE}" fill=none style="stroke:var(--accent)" stroke-width=2.5 vector-effect=non-scaling-stroke stroke-linejoin=round /></svg><div class=ax><span>21 Nov</span><span>20 Dec</span></div></div>
<div class=g3><div><h3>Top pages</h3>{_bars(PAGES)}</div><div><h3>Sources</h3>{_bars(SOURCES)}</div><div><h3>Countries</h3>{_bars(COUNTRIES)}</div></div>
</div><p class=cap>Sample data. Unique visitors are added up per day, because nobody is followed from one day to the next.</p>
</div></header>

<section class=sec id=privacy><div class="wrap two"><img class=ink src="{_plate("gate")}" width=1164 height=547 loading=lazy alt="Ink drawing of an open farm gate with boot prints passing through."><div>
<h2>Nothing to click before the page opens</h2>
<p class=l>Trackless sets no cookies and saves nothing in the browser, so it gives you no cookies to ask about.</p>
<dl><dt>People who would click “reject” are counted too</dt><dd>Visitors who send Do Not Track or Global Privacy Control are left out.</dd>
<dt>Location stops at the region</dt><dd>City is never stored. On a small site, a city can point to one person.</dd>
<dt>Rules differ between countries</dt><dd>The script is <a href="/sporlos.src.js">open for anyone to read</a>, so you can check it against the rules where you are.</dd></dl></div></div></section>

<section class="dark sec"><div class="wrap two flip"><div><h2>Every night, the snow covers the tracks</h2>
<p class=l>To avoid counting the same person twice, we turn the visit into a code that lasts one day. At midnight the key behind it is deleted. The next day the same person gets a new code, and nobody can connect the two. Not even us.</p>
<div class=days><div><span>Thursday</span><code>{_code('thu')}</code><span>one visitor</span></div><div><span>Friday</span><code>{_code('fri')}</code><span>the same person, a new code</span></div><div><span>Saturday</span><code>{_code('sat')}</code><span>and a new one again</span></div></div></div>
<img src="{_plate("night")}" width=908 height=729 loading=lazy alt="Ink drawing of a snow-covered log cabin with boot prints fading in falling snow."></div></section>

<section class=sec><div class=wrap><h2>It tells you what changed</h2><div class=pans>
<div class=pan><h3>This month against last month</h3><p>The pages and sources that moved most, in page views.</p><div class=chg><div>newsletter</div><span>298 → 646</span><b>+117%</b><div>/coffee/winter-blend</div><span>402 → 904</span><b>+125%</b><div>chatgpt.com</div><span>214 → 344</span><b>+61%</b><div>instagram.com</div><span>371 → 258</span><b class=d>−30%</b></div></div>
<div class=pan><h3>Where buyers drop off</h3><p>Follow the steps up to an order.</p><div class=fun><div><span>Product page</span><b>612</b><i style="width:100%"></i></div><div><span>Basket</span><b>214</b><i style="width:35%"></i></div><div><span>Checkout</span><b>131</b><i style="width:21%"></i></div><div><span>Order</span><b>96</b><i style="width:16%"></i></div></div></div>
<div class="pan wide"><div><h3>Sales by source</h3><p>Orders and revenue, without order numbers or customer details.</p></div><div><h3>Notes on the timeline</h3><p>Write down the campaign or the outage, and see it next to the numbers.</p></div><div><h3>Ask your AI assistant</h3><p>Connect an assistant such as Claude to your statistics. Access is read-only.</p></div></div>
</div></div></section>

<section class=sec style="padding-top:0"><div class="wrap two flip"><div><h2>Numbers nobody can quietly change</h2>
<p class=l>Each night we seal the daily totals with a digital fingerprint and publish the proof on a public blockchain. If a sealed number is changed later, it no longer matches. That applies to us as well.</p>
<table class=seal><tr><th>Day<th>Visitors<th>Fingerprint</tr>{_SEAL}</table><p class=cap>Useful when you report to a client, a sponsor or a board. Only the proof is public, never your numbers.</p></div>
<img class=ink src="{_plate("cairn")}" width=1224 height=570 loading=lazy alt="Ink drawing of a tall stone cairn beside boot prints in the snow."></div></section>

<section class=sec style="padding-top:0"><div class=wrap><h2>One line, and you are measuring</h2><p class=m style="margin-top:14px;max-width:42em">Paste it into the head of your site. The script is about 1 kB. It works with WordPress, Shopify, Wix, Squarespace, Webflow, Ghost and Framer.</p>
<pre><code>&lt;script async data-site="<u>YOUR_SITE_ID</u>" data-api="https://{brand.domain}/api/event" src="https://{brand.domain}/sporlos.js"&gt;&lt;/script&gt;</code></pre></div></section>

<section class=sec id=pricing style="padding-top:0"><div class=wrap><h2>Every plan has every feature</h2><p class=m style="margin-top:14px;max-width:42em">You pay for page views and number of sites. If you go over, we keep measuring and tell you. You never get a surprise bill.</p>
<table class=pl>{_plans(brand)}</table>
<p class=cap>For businesses and other organisations. Your country decides the VAT, and you see the total before you pay. Companies in Norway pay in NOK.</p>
<p class=cap>Prefer to run it yourself? The whole service is <a href="https://github.com/datamynt/sporlos">open source</a> under AGPL, and free on your own server.</p></div></section>

<section class="dark end"><div class=wrap><h2>See your visitors. Leave them alone.</h2><p>Built in Oslo and run on our own server there. Try it for 30 days without a card.</p><div class=go><a class=btn href="/signup">Try free for 30 days</a></div></div></section>
</main>"""
