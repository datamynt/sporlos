"""The legal pages in English, for the Trackless front: terms, privacy notice and data
processing agreement (the Norwegian ones are in app/main.py and app/dpa.py).

Not a word-for-word translation. Trackless is sold to businesses only, so the consumer
clauses are left out, and trackless.digital has no chat assistant. The facts about the
processing must be the same in both languages: change them together.

The agreement has the same version number as app/dpa.py, because the account stores only
that number. A new version there needs its English text here (tests/test_legal_en.py).
"""

from __future__ import annotations

UPDATED = "23 December 2026"
PRIVACY_UPDATED = "4 January 2027"

DPA_VERSION = "4"
DPA_VALID_FROM = "4 January 2027"


def terms(email: str) -> str:
    return f"""<h1>Terms of service</h1>
<p>These terms apply to subscriptions to the web analytics service Trackless.
<b>Trackless is sold to businesses and other organisations, not to consumers.</b> By creating an
account you confirm that you act for a business or organisation and may enter into agreements for it.</p>

<h2>1. Seller</h2>
<p><b>Datamynt AS</b>, a Norwegian company, org. no. 936 017 207<br>Maridalsveien 163, 0461 Oslo, Norway<br>
E-mail: <a href="mailto:{email}">{email}</a></p>

<h2>2. The service and prices</h2>
<p>Trackless is privacy-friendly web analytics. The plans and prices are listed on the
<a href="/#pricing">front page</a>, excluding VAT.</p>
<p><b>VAT</b> depends on where your business is:</p>
<ul>
<li><b>Norway:</b> we add 25% Norwegian VAT.</li>
<li><b>EU, with a valid VAT number:</b> we add no VAT. You report it yourself in your own country (reverse charge).</li>
<li><b>EU, without a VAT number:</b> we add the VAT of your country and pay it there for you.</li>
<li><b>Other countries:</b> we add no Norwegian VAT. If your country requires the buyer to report VAT or a similar
tax, you are responsible for that. Businesses in the United Kingdom need a VAT number to buy a plan.</li>
</ul>
<p>We need your business name and address to issue a correct invoice.</p>

<h2>3. The agreement</h2>
<p>The agreement is binding when you have created an account and accepted these terms. A paid subscription
starts when you have chosen a plan and the payment is confirmed.</p>

<h2>4. Payment</h2>
<p>You pay by card, in advance for each month. Companies in Norway can also pay with Vipps, or once a year
by invoice with 14 days to pay. Receipts and invoices are sent by e-mail.</p>

<h2>5. Free trial</h2>
<p>New customers get 30 days free, without a payment card. The trial does not turn into a paid
subscription unless you choose a plan.</p>

<h2>6. Renewal and cancellation</h2>
<p><b>There is no minimum term.</b> The subscription renews for a new period at the current price until you
cancel it. <b>You can cancel at any time</b>, with effect from the end of the period you have paid for.</p>
<p>You cancel in the service, or by writing to <a href="mailto:{email}">{email}</a>. We do not refund a period
that is already paid, and we do not charge you again.</p>
<p>We tell you about <b>price changes</b> by e-mail at least 30 days before they apply, and they only apply from
your next period. If you do not agree, you can cancel before then.</p>

<h2>7. Your data</h2>
<p>Trackless is built to collect as little as possible about your visitors: no IP addresses are stored, no
cookies are set, and no ID can be linked from one day to the next. See the
<a href="/personvern">privacy notice</a>. When we process data for you, the
<a href="/databehandleravtale">data processing agreement</a> applies. You accept it when you create an account.</p>
<p><b>The statistics for your site are yours.</b> You can download everything we have stored at any time, as a ZIP
of CSV files, for one site or for the whole account. We never sell the data or share it with third parties.</p>
<p>Single records (page views and events) are deleted after 90 days. After that only daily totals remain, without
the visit hash. The daily totals are kept for as long as the account exists, and are deleted when you delete the
site or the account.</p>
<p>When the customer relationship ends, we delete the account and the statistics within 90 days. We send
one e-mail 14 days before, with a link to download everything.</p>

<h2>8. Your responsibility</h2>
<p>You decide which sites you measure, and you are responsible for having the right to do so and for telling
your visitors about it where the law requires it. The rules on consent for web analytics differ between
countries. We do not give legal advice.</p>

<h2>9. Availability and liability</h2>
<p>We aim for high uptime and make backups every night. We tell you in advance about planned maintenance that
affects the service. If the tracking script is unavailable, your site keeps working as normal.</p>
<p>The service is provided “as is”. Our total liability is limited to what you have paid us in the
last 12 months. We are not liable for indirect losses, such as lost profit. These limits do not apply to
damage caused by intent or gross negligence, or where mandatory law says otherwise.</p>

<h2>10. Changes to the terms</h2>
<p>We tell you about important changes to these terms by e-mail, in reasonable time before they apply. If you
keep using the service after that date, you accept the changes. You can always cancel instead.</p>

<h2>11. Governing law</h2>
<p>Please contact us first at <a href="mailto:{email}">{email}</a> if something is wrong. Norwegian law
applies to the agreement, and disputes are settled by Oslo District Court (Oslo tingrett).</p>"""


def privacy(email: str, measured: bool) -> str:
    """`measured`: trackless.digital counts its own visitors (TRACKLESS_SITE_ID is set)."""
    own = """<p>We measure our own site with Trackless, without cookies and without storing IP addresses. For each page
view we store the page, the source, country and region, device type, browser, operating system, any UTM campaign
values and a visit hash. The hash is made from the IP address and the browser together with a salt that is replaced
and deleted every night, so visits cannot be linked from one day to the next. The IP address is only used
for this and to look up country and region, and it is never stored. This is pseudonymous data. We keep it to
a minimum and only use it for statistics. We do not count robots or traffic from data centres and private
networks as visitors.</p>
<p>Our legal basis is our legitimate interest in knowing how the site is used (GDPR Art. 6(1)(f)).</p>""" if measured else """<p>We do not measure visits to trackless.digital.</p>"""
    return f"""<h1>Privacy notice</h1>
<p>This notice explains how Datamynt AS handles personal data as the controller for customers of Trackless and
visitors to trackless.digital.</p>

<h2>1. Customers</h2>
<p>When you create an account, we store your e-mail address, company name and a hash of your password. Our payment
partners (Stripe and, in Norway, Vipps) handle the payment details. We do not store card numbers.</p>
<p>When you buy a plan, you give us your company name, address and, if you have one, your VAT number. Stripe keeps
them for your invoices. We check an EU VAT number with the European Commission’s register (VIES). If you pay in
euro, we also note which country your card is from, as documentation for the VAT.</p>
<p>If you invite a colleague, we store their e-mail address until the invitation is used or expires (up to 7
days). If you connect a site to Google Search Console, we store the Google address you connected with and an
encrypted access key until you disconnect.</p>
<p>If you choose to log in with Google or Microsoft, the login goes through Datamynt ID, our own login service on the
same server in Oslo. We then store the provider’s user ID and your e-mail address, so that we recognise you
next time. We never see your password, and the page loads nothing from Google or Microsoft until you press the
button yourself.</p>
<p>When you sign up or log in, we set one <b>necessary login cookie</b>. It keeps you logged in and is not
shared with anyone. It is the only cookie we set.</p>
<p>Your browser also remembers choices you make on the pages, such as a light or dark theme. They are stored only
in your browser (localStorage) and are never sent to us.</p>

<h2>2. Visitors to trackless.digital</h2>
{own}
<p>We use no tracking or analytics tools from others, and our public pages load no fonts or scripts from
third parties.</p>
<p><b>Opting out:</b> if your browser sends Global Privacy Control or Do Not Track, the Trackless script
sends nothing and the visit is not counted. This applies to our own site and to our customers’ sites.</p>

<h2>3. Purpose and legal basis</h2>
<p>We use account data to deliver and invoice the service and to give support (the agreement with you, GDPR Art.
6(1)(b)). We send no marketing without consent.</p>

<h2>4. Who handles the data, and where</h2>
<table>
<tr><td><b>Datamynt AS</b></td><td>Runs the service on its own server in Oslo, Norway. No external hosting provider. Nightly backups are kept on two of our own machines, both at our office in Oslo. There is no copy at another address.</td></tr>
<tr><td><b>Stripe / Vipps</b></td><td>Payment</td></tr>
<tr><td><b>Google Workspace</b></td><td>E-mail (support and service messages to customers)</td></tr>
<tr><td><b>Google / Microsoft</b></td><td>Only if you choose to log in with them</td></tr>
</table>

<h2>5. How long we keep it</h2>
<p>We keep account data for as long as you are a customer, and delete it within a reasonable time after that.
Accounting law may require us to keep invoice data for longer.</p>
<p>Single records from the analytics (page views and events, with the visit hash) are deleted after 90 days.
After that only daily totals remain, without the hash: per site, and split by page, entry and exit page, source, UTM
campaign, country, region, device type, browser, operating system, custom event and purchase. Visitors are
only a number per day. The daily totals are kept for as long as the account exists. They can be sealed with a
cryptographic hash in a public blockchain. Only the hash of the totals is published.</p>
<p>When a trial or a subscription ends, we delete the account and the statistics 84 days later. We send the
owner of the account one e-mail 14 days before, with a link to download everything. If you choose a plan before
that, nothing is deleted.</p>
<p>If you delete a site or the whole account yourself, the data is gone from the service at once. Copies in the
nightly backups disappear when the backups expire, after 35 days at the latest.</p>

<h2>6. Your rights</h2>
<p>You have the right to access, correct, delete and move your data, and to object to how we use it. When you are
logged in, you can download everything we have stored as a ZIP of CSV files, and delete sites or the whole account
yourself. For anything else, write to <a href="mailto:{email}">{email}</a>.</p>
<p>You can complain to the data protection authority in your country, or to the Norwegian one, Datatilsynet
(<a href="https://www.datatilsynet.no/en/">datatilsynet.no</a>).</p>

<h2>7. Analytics on behalf of customers</h2>
<p>When a business uses Trackless on its own site, that business is the controller and we are the processor. The
<a href="/databehandleravtale">data processing agreement</a> applies then, not this notice. If you visited such a
site and have questions, please contact the business that runs it.</p>"""


def dpa(email: str) -> str:
    return f"""<h1>Data processing agreement</h1>
<p class=muted>Version {DPA_VERSION} · valid from {DPA_VALID_FROM} · <a href="#" onclick="window.print();return false">Print or save as PDF</a></p>

<p>This data processing agreement (the “Agreement”) governs how Datamynt processes personal data on behalf of
the Customer when the Customer uses the web analytics service Trackless. Trackless is the same service as
Sporløs, its Norwegian name.</p>

<h2>1. Parties</h2>
<ul>
<li><b>Controller:</b> the business that created the account in Trackless, as registered in the account (the “Customer”).</li>
<li><b>Processor:</b> Datamynt AS, org. no. 936 017 207, Maridalsveien 163, 0461 Oslo, Norway (“Datamynt”).</li>
</ul>

<h2>2. Entering into the Agreement</h2>
<p>The Agreement is entered into electronically when the Customer creates an account and accepts the terms, see GDPR
Art. 28(9). Datamynt stores the time and the version that was accepted. The Customer can ask for a signed copy at
<a href="mailto:{email}">{email}</a>.</p>
<p>If the parties have signed a separate data processing agreement, it takes precedence over this one.</p>
<p>The Agreement also exists in Norwegian with the same content. For accounts created on trackless.digital, this
English text applies.</p>

<h2>3. Background and purpose</h2>
<p>Trackless is made to <b>collect as little personal data as possible</b>: the service uses no cookies, does not store
IP addresses and uses no lasting identifiers (the visit hash is only valid for one day). The event data that is
stored is pseudonymous personal data. The Agreement gives the Customer the guarantees required by GDPR Art. 28 for
this processing (see Appendix A), so that the Customer can document compliance.</p>

<h2>4. Datamynt’s obligations (GDPR Art. 28(3))</h2>
<p>Datamynt shall:</p>
<ol type=a>
<li><b>Only process</b> personal data on documented instructions from the Customer, including what follows from the
Agreement and the configuration of the service. Datamynt notifies the Customer if it considers that an instruction
infringes data protection law.</li>
<li><b>Ensure confidentiality:</b> only staff who need access for their work get it, and they are bound by a duty of
confidentiality.</li>
<li><b>Implement security measures</b> in accordance with GDPR Art. 32 (see Appendix B).</li>
<li><b>Only use the sub-processors in Appendix C.</b> The Customer is notified of planned changes by e-mail at least 30
days in advance. The Customer can object to the change and terminate the service with effect before the change
applies.</li>
<li><b>Assist the Customer</b> with appropriate technical and organisational measures in responding to requests about
the rights of data subjects (access, rectification, erasure and so on).</li>
<li><b>Assist the Customer</b> in meeting its obligations under Art. 32–36 (security, breach notification, data
protection impact assessment and prior consultation), taking into account the nature of the processing and the
information available to Datamynt.</li>
<li>On termination, <b>delete</b> the personal data, unless storage is required by law (see section 8).</li>
<li><b>Make available</b> the information needed to show compliance with the obligations in Art. 28, and allow for
audits (see section 9).</li>
</ol>

<h2>5. Personal data breaches</h2>
<p>Datamynt notifies the Customer <b>without undue delay</b> after becoming aware of a breach, with enough information
for the Customer to meet its duty to notify the supervisory authority (Art. 33) and, where relevant, the data
subjects (Art. 34).</p>

<h2>6. Transfers to third countries</h2>
<p>Personal data is processed and stored <b>in Norway</b> (see Appendix C). There is <b>no transfer out of the EEA</b>. Any
change requires notice under section 4 d and a valid basis for the transfer under GDPR Chapter V.</p>

<h2>7. Rights of data subjects</h2>
<p>Datamynt forwards requests it receives directly from data subjects to the Customer without undue delay. Datamynt does
not answer data subjects on its own without instructions.</p>

<h2>8. Deletion</h2>
<p>The Customer can have one site or the whole account deleted, in the service or by writing to
<a href="mailto:{email}">{email}</a>. The data is then deleted from the service immediately. Copies in nightly backups
are deleted automatically, within 35 days.</p>
<p>If the customer relationship ends and the Customer has not deleted the data itself, the data is deleted within 90 days
of the end of the agreement, as the terms of service say. The Customer can download its data as CSV before then.</p>

<h2>9. Audits and documentation</h2>
<p>Datamynt gives the Customer the information needed to document compliance, and allows audits (by the Customer or an
independent auditor) with reasonable notice, up to once a year or when a breach is suspected. Trackless is open source,
so the nature of the processing can be verified directly.</p>

<h2>10. Duration</h2>
<p>The Agreement applies for as long as Datamynt processes personal data on behalf of the Customer, and in any case for as
long as the service agreement runs.</p>

<h2>11. Changes</h2>
<p>Datamynt can publish new versions of the Agreement. Changes that weaken the Customer’s protection are notified at least
30 days in advance, and the Customer can terminate before they apply. Earlier versions are provided on request.</p>

<h2>12. Governing law and venue</h2>
<p>Norwegian law. The venue is Oslo District Court (Oslo tingrett).</p>

<h2>Appendix A — Nature, purpose and scope of the processing</h2>
<table>
<tr><td><b>Purpose</b></td><td>Web analytics (visitor statistics as totals and shares) for the Customer’s site(s)</td></tr>
<tr><td><b>Nature of the processing</b></td><td>Collection and storage of pseudonymous event data, one row per page view or
event. The IP address and browser information (User-Agent) are used only at that moment for a) a one-way hash with a random
daily salt, to count unique visitors and visits, b) looking up country and region, c) broad device, browser and OS type, and
d) separating out robots and traffic from data centres, which are not recorded as visits. The IP address and User-Agent are
<b>never stored</b>. The tracking script sends nothing when the browser sends Do Not Track or Global Privacy Control.</td></tr>
<tr><td><b>Data subjects</b></td><td>Visitors to the Customer’s site</td></tr>
<tr><td><b>Data</b></td><td>Per event: time, event name, page (path without query string), referrer (host name), UTM campaign
values (source, medium, campaign), broad device, browser and OS type, country and region, and the visit hash of the day.
For purchases, when the Customer sends it: amount, currency, payment method and product lines (name, quantity, unit
price). <b>No direct identifiers, no cookies, no location below region level, no order ID or customer data.</b></td></tr>
<tr><td><b>Duration</b></td><td>The single records, with the visit hash, are deleted automatically after 90 days. After that only
daily totals per site are kept, without the hash: page views, visitors, visits and bounce rate, and counts per page,
source, country and region, device, browser and OS type, campaign, event and purchase. Each breakdown is summed on its own,
never combined with another, so a row cannot be linked to one visitor. The daily totals are kept for as long as the service
agreement runs, and are deleted together with the site or the account. The hash is made with a random salt that is replaced
and deleted every day, so visits cannot be linked from one day to the next.</td></tr>
</table>

<h2>Appendix B — Security measures (GDPR Art. 32)</h2>
<ul>
<li>No storage of IP addresses. The daily salt is random and is deleted after the day.</li>
<li>Single records are deleted automatically after 90 days. Only daily totals without the hash are kept, each breakdown summed on its own.</li>
<li>No cookies, lasting identifiers or fingerprinting of visitors.</li>
<li>Location is deliberately limited to country and region, not city, to prevent re-identification.</li>
<li>All traffic over TLS (HTTPS). The database is not exposed to the internet.</li>
<li>Login with a password (stored as a hash) or Google/Microsoft. Logins can be revoked, failed attempts are throttled, and
no session lasts more than 30 days.</li>
<li>Run on Datamynt’s own server in Oslo, without an external hosting provider.</li>
<li>Nightly backups on two of Datamynt’s own machines, both at its office in Oslo. The newest copy is test-restored
automatically, normally every night. There is no copy at another address, so a fire or a break-in at the office can
affect both the service and the backups.</li>
<li>Open source, so that all of the above can be verified.</li>
</ul>

<h2>Appendix C — Sub-processors</h2>
<p>None. The service and the backups run on Datamynt’s own machines in Oslo.</p>
<p>The daily totals can be sealed by publishing a cryptographic hash of them in a public blockchain. The hash contains no
personal data, and no single records are published.</p>
<p>The chat assistant on sporlos.no is not part of the service under this Agreement. It is only used on sporlos.no and
processes no data about visitors to the Customer’s site.</p>"""
