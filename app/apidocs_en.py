"""The API documentation in English, for the Trackless front (/utviklere).

Markup only. app/main.py adds the head, the shared header and the footer. The Norwegian
page sits with its markup in ``utviklere`` there. Keep the two in step.
"""

from __future__ import annotations

from html import escape

from app.i18n import T
from app.snippet import QUEUE_STUB

TITLE = "API — Trackless"
DESCRIPTION = "Read your numbers through the API, for reports, spreadsheets and AI tools. The API only returns totals."


def body(base: str) -> str:
    """`base` is the public address of the front, without a trailing slash."""
    return f"""<div class=content>
<h1>API for developers and AI tools</h1>
<p>Trackless has a read-only API, so you can pull your numbers into reports, spreadsheets
and AI tools. It is safe to share a key with an AI assistant: the API only returns
<b>totals</b>, never single records. There are no IP addresses or cookies to look up,
and the visit hash changes every night, so nobody can be followed over time
(<a href="/personvern">see the privacy notice</a>).</p>

<h2>Get started</h2>
<p>Create a key under “API access” on the <a href="/app">dashboard</a>, and send it as a Bearer token:</p>
<pre>curl -H "Authorization: Bearer sl_..." \\
  "{base}/api/v1/stats?site=YOUR_SITE_ID&amp;period=7"</pre>
<p class=muted><code>site</code> is the public ID of the site (the same as in the tracking code,
or fetch them all with <code>/api/v1/sites</code>). <code>period</code> is 1, 7, 30, 90, 180 or 365 days.
<code>/stats</code> and <code>/breakdown</code> also take <code>month=YYYY-MM</code> (a calendar month in UTC)
instead of <code>period</code>, also for months further back than 90 days.</p>
<p class=muted>Single events are deleted after 90 days. Older days are read from the daily totals we
keep per page, source, country, region, device, browser, operating system, campaign, event and purchase.
Each day holds the 500 largest values per dimension, and the totals are always complete. Unique visitors are
the unique visitors of each day added together. The daily totals exist from 90 days before the feature
was switched on. For days before that there are only the totals (page views, visitors, visits and bounce rate).</p>

<h2>Endpoints</h2>
<table>
<tr><td><code>GET /api/v1/sites</code></td><td>your sites (domain and site ID)</td></tr>
<tr><td><code>POST /api/v1/sites</code></td><td>create one site: <code>{{"domain": "yourdomain.com"}}</code>. Idempotent: the same domain gives the same site ID (200) instead of a duplicate (201 = new)</td></tr>
<tr><td><code>GET /api/v1/stats</code></td><td>key numbers (unique visitors, page views, visits, bounce rate) and top lists, with the previous period for comparison</td></tr>
<tr><td><code>GET /api/v1/timeseries</code></td><td>per day (per hour when period=1, per week from period=90)</td></tr>
<tr><td><code>GET /api/v1/breakdown</code></td><td>the full list per dimension: <code>prop=pages|sources|countries|regions|devices|browsers|os</code> (+ <code>limit</code>, at most 1000)</td></tr>
<tr><td><code>GET /api/v1/goals</code></td><td>goals with conversion rate</td></tr>
<tr><td><code>GET /api/v1/events</code></td><td>your own events</td></tr>
<tr><td><code>GET /api/v1/ecommerce</code></td><td>e-commerce: orders and revenue per currency, best-selling products, revenue per source and per payment method (amounts in hundredths, øre for NOK)</td></tr>
<tr><td><code>GET /api/v1/bots</code></td><td>robots, AI crawlers and AI agents, counted on their own and never in the visitor numbers: hits per class, a top list of robots and the pages AI crawlers read</td></tr>
<tr><td><code>GET /api/v1/anchors</code></td><td>sealed daily totals: sha256 hash and blockchain txid, which show that past numbers have not been changed afterwards</td></tr>
</table>
<p class=muted>All answers are JSON. Countries are returned as English names. A visit with no referrer has the
source <code>direct</code>, a value we could not tell is <code>unknown</code> or <code>Other</code>, and the
devices are <code>desktop</code>, <code>mobile</code> and <code>tablet</code>. Errors give
<code>{{"error": "..."}}</code> with 400/401/403/404. <code>POST /api/v1/sites</code> is the only
call that writes. It only creates an empty site under your own account, and never changes
measured data. Keys can be withdrawn on the dashboard at any time.</p>

<h2>E-commerce: send purchases</h2>
<p>Call <code>sporlos('purchase', …)</code> from the order confirmation, and you get revenue,
orders, average order, best-selling products and revenue per source on the dashboard:</p>
<pre>sporlos('purchase', {{
  revenue: 1198,           // order total
  currency: 'NOK',         // optional, NOK is the default
  payment: 'vipps',        // optional payment method slug, e.g. vipps/stripe_card/klarna
  items: [
    {{ name: 'Coffee beans 1 kg', qty: 2, price: 599 }}
  ]
}});</pre>
<p class=muted>Only amount, currency, product name, quantity and, if you want, payment method (a short
code like “vipps”, free text is rejected) are sent. We <b>never ask for an order ID or customer
data</b>, and there are no fields for them. Do not send order numbers or personalised product names
(engravings and the like) in the name field. Make the call once per completed order, for example only
when the payment sends the customer back with a confirmation, not every time the receipt page is shown.
The numbers come from the customer’s browser and are a guide. Use your order system, not the
analytics, as the basis for your accounts.</p>
{T('api.stub', stub=escape(QUEUE_STUB))}

<h2>Example: ask an AI about your numbers</h2>
<p>Paste this page and your key into Claude or ChatGPT, and ask it for example to
“fetch the last 30 days for my site and explain what drives the traffic”.
Tools that can make HTTP calls need nothing more than this.</p>
</div>"""
