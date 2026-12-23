"""The payment pages of the Trackless front: company details, the VAT that follows, and why a
sale is refused. English only, because sporlos.no has its own page (betal in app/main.py).

Returns the inner HTML. app/main.py adds the frame, decides the VAT and talks to Stripe.
"""

from __future__ import annotations

from html import escape

from app import pricing, vat

CSS = """<style>
.auth{max-width:460px}
.auth select{width:100%;padding:.6rem;border:1px solid var(--line);border-radius:8px;box-sizing:border-box;
background:var(--card);color:var(--ink);font:inherit}
.auth .two{display:grid;grid-template-columns:9rem 1fr;gap:0 .8rem}
.auth .hint{font-size:.85rem;color:var(--muted);margin:.3rem 0 0}
.auth button.sec{background:none;color:var(--accent);border:1.5px solid var(--accent);margin-top:.7rem}
.auth button.link{background:none;color:var(--accent);border:0;padding:.4rem;margin-top:.4rem;font-weight:400;text-decoration:underline}
.auth .who{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;margin:1rem 0;line-height:1.5}
.auth .sum{width:100%;border-collapse:collapse;margin:1rem 0 .6rem}
.auth .sum td{padding:.55rem 0;border-bottom:1px solid var(--line)}
.auth .sum td:last-child{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.auth .sum tr:last-child td{font-weight:700;border-bottom:0}
@media(max-width:420px){.auth .two{grid-template-columns:7rem 1fr}}
</style>"""

_REFUSED = {
    "country": "Choose your country.",
    "postcode": "Check the postcode. It does not look like one from {country}.",
    "territory": "This place has VAT rules of its own, so we cannot sell to it automatically. {write}",
    "restricted": "We cannot sell to {country} automatically. {write}",
    "norwegian_number": "Check the VAT number. A Norwegian one has 9 digits and may end with MVA.",
    "northern_ireland": "Write your VAT number with GB, not XI. For services like this one, Northern Ireland "
                        "follows the UK rules.",
    "other_country": "The VAT number is from another country than the address. Use the address where the number "
                     "is registered, and write the number with its country letters first. If that is not "
                     "possible: {write}",
    "uk_needs_number": "We need a VAT number to sell to a business in the United Kingdom. {write_no_number}",
    "uk_number": "Check the VAT number. A UK one is GB and 9 digits, and the digits must add up.",
    "format": "Check the VAT number. It does not look like one from {country}.",
    "vies_invalid": "The EU register (VIES) does not know this VAT number. Check it. If your number is new, or "
                    "not opened for trade between EU countries, ask your tax office.",
    "vies_down": "The EU register (VIES) did not answer, so we could not check your VAT number. Nothing is wrong "
                 "with what you typed. Try again in a few minutes.",
    "oss_not_yet": "We can sell to EU companies without a VAT number from 1 January 2027. If you have a VAT number, "
                   "fill it in. Otherwise you can use the free trial until then.",
}


def refusal(d: vat.Decision, email: str) -> str:
    """Why there is no sale, as HTML."""
    mail = f'<a href="mailto:{escape(email)}">{escape(email)}</a>'
    text = _REFUSED.get(d.reason, "We cannot sell to this address automatically. {write}").format(
        country=escape(vat.COUNTRIES.get(d.country, "this country")),
        write=f"Write to {mail} and we will find out.",
        write_no_number=f"If you do not have one, write to {mail}.")
    if d.reason in ("format", "vies_invalid") and d.rate_without_number is not None:
        text += f" You can also leave the number out and pay {d.rate_without_number}% VAT."
    return text


def _hidden(values: dict) -> str:
    return "".join(f'<input type=hidden name={k} value="{escape(str(v))}">' for k, v in values.items())


def form(*, action: str, plan: str, buyer: vat.Buyer, error: str = "", change: bool = False,
         rate_without_number=None) -> str:
    """`change`: the details of a running subscription, not a new purchase."""
    val = lambda k: f'value="{escape(getattr(buyer, k))}"'  # noqa: E731
    options = "".join(
        f'<option value={c}{" selected" if c == buyer.country else ""}>{escape(n)}</option>'
        for c, n in sorted(vat.COUNTRIES.items(), key=lambda x: x[1]))
    without = (f'<button class=sec name=step value=without_number>Go on without the number, with '
               f"{rate_without_number}% VAT</button>" if rate_without_number is not None else "")
    if change:
        head = """<h1>Company and VAT details</h1>
<p class=muted>These details are on your invoices, and the country and VAT number decide the VAT.
A change applies from your next invoice.</p>"""
        foot = '<p class=muted><a href="/app">Back to your account</a></p>'
    else:
        head = f"""<h1>Almost there</h1>
<p class=muted>You chose <b>{escape(_name(plan))}</b>: {pricing.eur(pricing.PLAN_EUR_CENTS[plan])}/month excl. VAT.
Your country decides the VAT. You see the total before you pay.</p>
<p class=muted>Companies in Norway pay in NOK, by card, Vipps or annual invoice.</p>"""
        foot = """<p class=muted>We sell to businesses and other organisations only.</p>
<p class=muted><a href="/app">Or try it free for 30 days first →</a></p>"""
    return f"""{CSS}{head}
{f'<div class=err role=alert>{error}</div>' if error else ''}
<form method=post action="{action}">
{_hidden({} if change else {'plan': plan})}
<label for=company>Company name</label><input id=company name=company required maxlength=120 autocomplete=organization {val('company')}>
<label for=country>Country</label><select id=country name=country required autocomplete=country>
<option value="">Choose</option>{options}</select>
<label for=address>Street and number</label><input id=address name=address required maxlength=120 autocomplete=address-line1 {val('address')}>
<div class=two><div><label for=postcode>Postcode</label><input id=postcode name=postcode maxlength=20 autocomplete=postal-code {val('postcode')}></div>
<div><label for=city>City</label><input id=city name=city required maxlength=120 autocomplete=address-level2 {val('city')}></div></div>
<label for=region>State or region (optional)</label><input id=region name=region maxlength=120 autocomplete=address-level1 {val('region')}>
<label for=vat_id>VAT number</label><input id=vat_id name=vat_id maxlength=30 autocomplete=off {val('vat_id')}>
<p class=hint>Required in the United Kingdom. In the EU, a valid number means that we add no VAT. Elsewhere, leave it empty.</p>
<button name=step value=review>Show the total</button>{without}
</form>
{foot}"""


def _name(plan: str) -> str:
    return {"liten": "Small", "vekst": "Growth", "pro": "Pro"}[plan]


def company(buyer: vat.Buyer, d: vat.Decision) -> str:
    """The buyer as it will stand on the invoice."""
    place = " ".join(x for x in (buyer.postcode, buyer.city) if x)
    lines = [f"<b>{escape(buyer.company)}</b>", escape(buyer.address),
             escape(", ".join(x for x in (place, buyer.region) if x)), escape(vat.COUNTRIES[d.country])]
    if d.vat_id:
        lines.append(f"VAT number: {escape(d.vat_id)}")
    if d.registered_name:
        lines.append(f"<span class=hint>Registered in VIES as {escape(d.registered_name)}</span>")
    return f"<div class=who>{'<br>'.join(lines)}</div>"


def _why(buyer: vat.Buyer, d: vat.Decision) -> str:
    country = escape(vat.COUNTRIES[d.country])
    text = {
        vat.REVERSE: "VIES confirms your VAT number, so we add no VAT. You report the VAT yourself in your own "
                     "country (reverse charge).",
        vat.OSS: f"You gave no VAT number, so we add the VAT of your country, {country}, and pay it there for you.",
        vat.UK: "We add no VAT. You may have to report UK VAT on this purchase yourself.",
        vat.OUTSIDE: "We add no VAT. If your country requires you to report VAT or a similar tax on this purchase, "
                     "you do that yourself.",
        vat.NORWAY: "We add 25% Norwegian VAT.",
    }[d.kind]
    if d.kind == vat.OUTSIDE and buyer.vat_id:
        text += " We only use VAT numbers from the EU and the United Kingdom, so yours is not on the invoice."
    return text


def shown(d: vat.Decision, net: int) -> str:
    """What the buyer saw. The payment step stops if a new decision gives something else."""
    return f"{d.kind}:{d.country}:{d.rate}:{d.total(net)}:{d.vat_id}"


def _money(cents: int, norway: bool) -> str:
    return f"{cents / 100:,.2f} NOK" if norway else f"€{cents / 100:,.2f}"


def review(*, action: str, plan: str, buyer: vat.Buyer, d: vat.Decision, net: int, onclick: str = "",
           notice: str = "", change: bool = False) -> str:
    norway = d.kind == vat.NORWAY
    vat_label = "VAT, reverse charge" if d.kind == vat.REVERSE else f"VAT, {d.rate}%" if d.rate else "VAT"
    keep = _hidden({**buyer.as_dict(), "shown": shown(d, net), **({} if change else {"plan": plan})})
    title, go, after = (
        ("Check the new details", "Save", "This applies from your next invoice. Invoices you already have do not change.")
        if change else
        ("Check and pay", "Continue to payment", "You pay by card on the next page. The subscription renews every "
                                                 "month, and you can cancel at any time."))
    return f"""{CSS}<h1>{title}</h1>
{f'<div class=err role=alert>{notice}</div>' if notice else ''}
{company(buyer, d)}
<table class=sum>
<tr><td>Trackless {escape(_name(plan))}, per month<td>{_money(net, norway)}</tr>
<tr><td>{vat_label}<td>{_money(d.vat(net), norway)}</tr>
<tr><td>Total per month<td>{_money(d.total(net), norway)}</tr>
</table>
<p class=hint>{_why(buyer, d)}</p>
<form method=post action="{action}">{keep}
<button name=step value=pay{onclick}>{go}</button>
<button name=step value=edit class=link>Change the details</button>
</form>
<p class=muted>{after}</p>"""


def message(title: str, body: str) -> str:
    return f'<h1>{title}</h1><p>{body}</p><p class=muted><a href="/app">Back to your account</a></p>'
