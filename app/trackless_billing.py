"""Stripe for the Trackless front: customers, tax rates, Checkout and the customer portal.

The buyer gives name, address, country and VAT number on our own page, app/vat.py decides the
VAT, and this module puts exactly those details on the Stripe customer. Nothing in Checkout
or in the portal can change them afterwards:

  * Checkout gets no ``customer_update``. Its default is "never", so an address typed there
    for the card stays on the card and does not reach the customer or the invoice.
  * ``tax_id_collection`` is left out. For an existing customer it needs
    ``customer_update[name]=auto``, which would let Checkout rename the customer.
  * the portal uses a configuration of our own, where only the e-mail address can be edited.
  * Checkout pages that are still open are closed before the customer changes (app/sales.py),
    so nobody can pay on a page that was made for another country.

A Trackless customer in Stripe is marked with ``metadata.market``. A customer without the
right mark (made on sporlos.no, or in the other currency) is never reused, because Stripe
ties a customer to one currency and because the tax settings of the one do not fit the other.

`stripe` is passed in by app/main.py, which owns the key and the mode. Whoever calls
start_checkout or change_details holds the account's lock from app/sales.py: both take several
calls to Stripe, and two at once would leave a mix of the two.
"""

from __future__ import annotations

import logging
import time

from app import brand as brands
from app import pricing, vat

log = logging.getLogger("sporlos")

EUR = "trackless_eur"    # outside Norway, euro
NOK = "trackless_nok"    # Norway, kroner
CURRENCY = {EUR: "eur", NOK: "nok"}


class BillingError(Exception):
    """Stripe could not do it, or answered something we will not charge. Nothing is sold."""


class RenewalNow(BillingError):
    """The next invoice is being made, so the VAT details must stand still. Nothing is changed."""


class HalfChanged(BillingError):
    """Some of the new details may be in Stripe and some not. A person must look at it."""


# Found once per process: price id, tax rate id and portal configuration id.
_prices: dict[str, dict] = {}
_tax_rates: dict[tuple[str, str], str] = {}
_portals: dict[tuple, str] = {}


def forget() -> None:
    """Look everything up again, after Stripe refused something we remembered."""
    _prices.clear()
    _tax_rates.clear()
    _portals.clear()


def plain(obj) -> dict:
    """A Stripe object as a dict."""
    if isinstance(obj, dict):
        return obj
    return obj.to_dict() if hasattr(obj, "to_dict") else {}


def rows(listing) -> list[dict]:
    """Every object in a Stripe list, as dicts."""
    found = listing.auto_paging_iter() if hasattr(listing, "auto_paging_iter") else plain(listing).get("data")
    return [plain(x) for x in found or []]


def is_missing(e: Exception) -> bool:
    """Stripe answered that there is no such object (it did answer, so it is not a failure)."""
    return getattr(e, "code", None) == "resource_missing"


def was_paid(stripe, sub_id: str) -> bool:
    """Has money (or a coupon for all of it) ever been received for this subscription? Its status
    does not say: with a delayed payment method a subscription is active while its first
    payment is still being processed, and past_due when that fails."""
    # Not rows(): it would go on and read every paid invoice, one page at a time.
    return bool(plain(stripe.Invoice.list(subscription=sub_id, status="paid", limit=1)).get("data"))


def market_of(customer) -> str:
    return (plain(customer).get("metadata") or {}).get("market") or ""


# ── prices ────────────────────────────────────────────────────────────────────
def euro_prices(stripe) -> dict[str, dict]:
    """{plan: price}. Every price must be the one on our pages, or none of them is used."""
    if _prices:
        return _prices
    plans = {key: plan for plan, key in pricing.EUR_LOOKUP_KEYS.items()}
    found = {}
    for p in rows(stripe.Price.list(lookup_keys=list(plans), active=True, limit=10)):
        plan = plans.get(p.get("lookup_key"))
        each = p.get("recurring") or {}
        if plan and (p.get("currency"), p.get("unit_amount"), each.get("interval"), each.get("interval_count"),
                     p.get("tax_behavior")) == ("eur", pricing.PLAN_EUR_CENTS[plan], "month", 1, "exclusive"):
            found[plan] = p
    if set(found) != set(pricing.PLAN_EUR_CENTS):
        log.critical("stripe: the euro prices do not match app/pricing.py, usable: %s", sorted(found))
        raise BillingError("prices")
    _prices.update(found)
    return _prices


def plan_of_price(price: dict | None, nok_prices: dict[str, str | None]) -> str | None:
    """The plan a subscription item is on. The lookup key is part of the price in every
    webhook, so this needs no call to Stripe."""
    price = price or {}
    for plan, key in pricing.EUR_LOOKUP_KEYS.items():
        if price.get("lookup_key") == key or (
                price.get("id") and price.get("id") == (_prices.get(plan) or {}).get("id")):
            return plan
    return next((plan for plan, pid in nok_prices.items() if pid and pid == price.get("id")), None)


# ── tax ───────────────────────────────────────────────────────────────────────
def tax_rates(stripe, d: vat.Decision, norwegian_rate: str | None) -> list[str]:
    """The TaxRate ids for a decision. A rate for an EU country is made the first time."""
    if d.kind == vat.NORWAY:
        if not norwegian_rate:
            log.critical("STRIPE_TAX_RATE is not set: no sale to Norway on Trackless")
            raise BillingError("norwegian tax rate")
        return [norwegian_rate]
    if d.kind != vat.OSS:
        return []
    key = (d.country, str(d.rate))
    if key not in _tax_rates:
        for r in rows(stripe.TaxRate.list(active=True, inclusive=False, limit=100)):
            if (r.get("metadata") or {}).get("use") == "trackless_oss" and r.get("country") == d.country \
                    and float(r.get("percentage") or 0) == float(d.rate):
                _tax_rates[key] = r["id"]
                break
        else:
            made = stripe.TaxRate.create(
                display_name="VAT", country=d.country, jurisdiction=vat.COUNTRIES[d.country],
                percentage=float(d.rate), inclusive=False, tax_type="vat", metadata={"use": "trackless_oss"},
                # Two buyers at the same moment must get the same rate, not one each.
                idempotency_key=f"trackless-oss-{d.country}-{d.rate}")
            _tax_rates[key] = plain(made)["id"]
    return [_tax_rates[key]]


def _tax_id(d: vat.Decision) -> tuple[str, str] | None:
    """(type, value) of the number Stripe prints on the invoice."""
    if not d.vat_id:
        return None
    return {vat.NORWAY: "no_vat", vat.UK: "gb_vat"}.get(d.kind, "eu_vat"), d.vat_id


def _record(d: vat.Decision, market: str, tid: int) -> dict:
    """What we decided, kept with the sale. In an update an empty value removes the old one."""
    return {"tenant_id": str(tid), "market": market, "vat_kind": d.kind, "vat_country": d.country,
            "vat_rate": str(d.rate), "vat_decided": vat.today().isoformat(),
            "vies_name": d.registered_name}


# ── the customer ──────────────────────────────────────────────────────────────
def _customer_fields(buyer: vat.Buyer, d: vat.Decision, market: str, tid: int, footer: str) -> dict:
    return dict(
        name=buyer.company,
        address={"line1": buyer.address, "line2": "", "postal_code": buyer.postcode, "city": buyer.city,
                 "state": buyer.region, "country": d.country},
        tax_exempt="reverse" if d.kind == vat.REVERSE else "none",
        invoice_settings={"footer": footer},
        preferred_locales=["en"],
        metadata=_record(d, market, tid),
    )


def _filled(d: dict) -> dict:
    """Without empty values, for new objects: there is nothing to remove yet."""
    return {k: _filled(v) if isinstance(v, dict) else v for k, v in d.items() if v != ""}


def _update_customer(stripe, cust: str, d: vat.Decision, *steps, written: list[bool] | None = None) -> None:
    """Runs `steps` with exactly the right VAT number on the customer afterwards. The new
    number goes in first (if Stripe refuses it, nothing has changed) and old ones out last.
    `written` gets an entry as soon as something may have changed."""
    written = [] if written is None else written
    want = _tax_id(d)
    old = rows(stripe.Customer.list_tax_ids(cust, limit=100))
    if want and want not in [(t.get("type"), t.get("value")) for t in old]:
        try:
            stripe.Customer.create_tax_id(cust, type=want[0], value=want[1])
        except Exception as e:
            if not 400 <= (getattr(e, "http_status", None) or 0) < 500:
                written.append(True)  # no answer: it may be there
            raise
    written.append(True)
    for step in steps:
        step()
    for t in old:
        if (t.get("type"), t.get("value")) != want:
            stripe.Customer.delete_tax_id(cust, t["id"])


def _customer(stripe, old: str | None, buyer: vat.Buyer, d: vat.Decision, *, market: str, tid: int,
              email: str | None, footer: str) -> str:
    fields = _customer_fields(buyer, d, market, tid, footer)
    if old:
        _no_draft(stripe, old)
        _update_customer(stripe, old, d, lambda: stripe.Customer.modify(old, **fields))
        return old
    cust = plain(stripe.Customer.create(email=email, **_filled(fields)))["id"]
    _update_customer(stripe, cust, d)
    return cust


def _no_draft(stripe, cust: str) -> None:
    """Only drafts that become final by themselves count (`auto_advance`). Stripe turns that off
    on the drafts of a subscription that is cancelled, and they stay as drafts for ever.

    Stripe makes a renewal invoice as a draft about an hour before it is final. The draft has
    its tax rates already but takes name, address and `tax_exempt` from the customer when it
    becomes final, so a change in that hour gives an invoice with the VAT of one country and the
    address of another."""
    if any(x.get("auto_advance") for x in rows(stripe.Invoice.list(customer=cust, status="draft", limit=100))):
        raise RenewalNow("draft invoice")


def period_end(sub: dict) -> int | None:
    """When the paid period is over. It sits on the item in newer API versions."""
    items = (sub.get("items") or {}).get("data") or [{}]
    return sub.get("current_period_end") or items[0].get("current_period_end")


# ── buying ────────────────────────────────────────────────────────────────────
def start_checkout(stripe, way, *, plan: str, buyer: vat.Buyer, decision: vat.Decision, tid: int,
                   email: str | None, footer: str, base: str, nok_prices: dict[str, str | None],
                   norwegian_rate: str | None) -> str:
    """The address of a Checkout page that charges what the buyer was shown, or BillingError.
    `way` comes from sales.only_sale: nothing else runs, and no other page is open."""
    if not decision.ok:
        raise BillingError(decision.reason)
    norway = decision.kind == vat.NORWAY
    market = NOK if norway else EUR
    net = (pricing.PLAN_ORE if norway else pricing.PLAN_EUR_CENTS)[plan]
    try:
        price = nok_prices.get(plan) if norway else euro_prices(stripe)[plan]["id"]
        if not price:
            raise BillingError("price")
        rates = tax_rates(stripe, decision, norwegian_rate)
        old = way.customer(lambda m: m == market)
        cust = _customer(stripe, old, buyer, decision, market=market, tid=tid, email=email, footer=footer)
        if cust != old:
            way.save(cust)
        about = _filled({**_record(decision, market, tid), "plan": plan})
        sub = {"metadata": about}
        if rates:
            sub["default_tax_rates"] = rates
        session = stripe.checkout.Session.create(
            mode="subscription",
            customer=cust,
            line_items=[{"price": price, "quantity": 1}],
            client_reference_id=str(tid),
            metadata=about,
            subscription_data=sub,
            # The charge must be in the currency and amount we showed, whatever the Dashboard says.
            adaptive_pricing={"enabled": False},
            # Cards only (with Apple Pay and Google Pay, which are cards). A bank debit is settled days
            # later. Stripe removed `payment_method_types` in API version 2026-09-30, and this is
            # what took its place: https://docs.stripe.com/changelog/endive/2026-09-30/
            # remove-payment-method-types-checkout-sessions
            allowed_payment_method_types=["card"],
            # Sporløs and Trackless share one Stripe account. This is the name at the top of the
            # page only: receipts, terms and invoices show the account's business name.
            branding_settings={"display_name": brands.TRACKLESS.name},
            allow_promotion_codes=True,
            locale="en",
            success_url=f"{base}/billing/checkout/retur?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{base}/betal?plan={plan}",
        )
        got = plain(session)
        # One cent of slack: Stripe does not say how it rounds half a cent with manual rates,
        # and 25.5 % of our prices ends on exactly half a cent.
        if got.get("currency") != CURRENCY[market] or not isinstance(got.get("amount_total"), int) \
                or abs(got["amount_total"] - decision.total(net)) > 1:
            log.critical("stripe checkout: total %s %s, expected %s %s", got.get("amount_total"),
                         got.get("currency"), decision.total(net), CURRENCY[market])
            stripe.checkout.Session.expire(got["id"])
            raise BillingError("total")
        return got["url"]
    except BillingError:
        raise
    except Exception as e:
        log.error("stripe trackless checkout: %s", type(e).__name__)
        forget()
        raise BillingError(type(e).__name__) from e


# ── changing company details on a running subscription ────────────────────────
def read_details(stripe, sub_id: str) -> tuple[str, vat.Buyer]:
    """(currency, buyer) as they stand in Stripe now."""
    try:
        sub = plain(stripe.Subscription.retrieve(sub_id))
        cust = plain(stripe.Customer.retrieve(sub["customer"]))
        ids = rows(stripe.Customer.list_tax_ids(sub["customer"], limit=100))
    except Exception as e:
        log.warning("stripe details: %s", type(e).__name__)
        raise BillingError(type(e).__name__) from e
    a = cust.get("address") or {}
    return sub.get("currency") or "", vat.Buyer.read({
        "company": cust.get("name"), "address": a.get("line1"), "postcode": a.get("postal_code"),
        "city": a.get("city"), "region": a.get("state"), "country": a.get("country"),
        "vat_id": ids[0].get("value") if ids else ""})


def change_details(stripe, sub_id: str, buyer: vat.Buyer, d: vat.Decision, *, tid: int, footer: str,
                   norwegian_rate: str | None) -> None:
    """New details and the VAT that follows from them, from the next invoice.

    An invoice has VAT when the customer is not exempt AND the subscription has a rate. The two
    sit on different objects, so they cannot change in one call, and a stop between the calls
    leaves this:

      * VAT to no VAT: the customer goes first. The invoice has the new address, and either no VAT
        (reverse charge) or, for a country outside the EU, still the old VAT: too much, never
        too little.
      * no VAT, or another rate, to VAT: the subscription goes first. The invoice has the new VAT with
        the old address, except when the old treatment was reverse charge.
      * reverse charge to VAT: no order is safe. Whichever goes first, the invoice has 0 % until the
        second call. With the subscription first it is at least the old invoice in full (old
        address, number and "Reverse charge"), as if nothing had been changed.

    So a failure is tried once more at once, and if something may have been written and not
    everything was, HalfChanged is raised and a person is told. That includes a second try that
    is stopped because the next invoice is being made. RenewalNow means that nothing was written."""
    if not d.ok:
        raise BillingError(d.reason)
    written: list[bool] = []  # not empty from the first call that changes something
    for last in (False, True):
        try:
            return _change(stripe, sub_id, buyer, d, tid, footer, norwegian_rate, written)
        except Exception as e:
            why = f"{type(e).__name__} {e}" if isinstance(e, BillingError) else type(e).__name__
            if written and (last or isinstance(e, BillingError)):
                log.critical("stripe details: %s for %s, the VAT may be half changed: check the customer and "
                             "the subscription before the next invoice", why, sub_id)
                raise HalfChanged(why) from e
            if isinstance(e, BillingError):
                raise
            forget()
            log.warning("stripe details: %s for %s", why, sub_id)
            if last:
                raise BillingError(why) from e
            time.sleep(0.5)


_RENEWAL_MARGIN = 600  # seconds before the period ends: the draft may be made while we write


def _change(stripe, sub_id: str, buyer: vat.Buyer, d: vat.Decision, tid: int, footer: str,
            norwegian_rate: str | None, written: list[bool]) -> None:
    sub = plain(stripe.Subscription.retrieve(sub_id))
    market = NOK if sub.get("currency") == "nok" else EUR
    if (market == NOK) != (d.kind == vat.NORWAY):
        raise BillingError("currency")
    cust, ends = sub["customer"], period_end(sub)
    if ends and ends - time.time() < _RENEWAL_MARGIN:
        raise RenewalNow("period ends")
    _no_draft(stripe, cust)
    rates = tax_rates(stripe, d, norwegian_rate)

    def subscription():
        stripe.Subscription.modify(sub_id, default_tax_rates=rates or "", proration_behavior="none",
                                   metadata=_record(d, market, tid))

    def customer():
        stripe.Customer.modify(cust, **_customer_fields(buyer, d, market, tid, footer))

    _update_customer(stripe, cust, d, *((subscription, customer) if rates else (customer, subscription)),
                     written=written)


# ── where the buyer is ────────────────────────────────────────────────────────
def note_location(stripe, sub: dict) -> tuple[str, str] | None:
    """Evidence for the One Stop Shop: the billing country and the country of the card, kept on
    the subscription in Stripe. Returns them, or None if they were noted before (Stripe sends
    an event more than once). A payment method that has no country is noted as "unknown"."""
    if (sub.get("metadata") or {}).get("sale_card_country"):
        return None
    cust = plain(stripe.Customer.retrieve(sub["customer"]))
    method = sub.get("default_payment_method") or (cust.get("invoice_settings") or {}).get("default_payment_method")
    if isinstance(method, str):
        method = plain(stripe.PaymentMethod.retrieve(method))
    method = method or {}
    billing = (cust.get("address") or {}).get("country") or "unknown"
    card = (method.get(method.get("type") or "") or {}).get("country") or "unknown"
    stripe.Subscription.modify(sub["id"], metadata={"sale_billing_country": billing, "sale_card_country": card})
    return billing, card


# ── the customer portal ───────────────────────────────────────────────────────
def _portal_configuration(stripe, market: str, nok_prices: dict[str, str | None]) -> str:
    """A portal where the plan, the card and the e-mail address can change, but not the name,
    address or VAT number: those decide the VAT, so they are changed on our own page."""
    if market == EUR:
        prices = list(euro_prices(stripe).values())
    else:
        prices = [plain(stripe.Price.retrieve(p)) for p in nok_prices.values() if p]
    ids = tuple(sorted(p["id"] for p in prices))
    key = (market, ids)
    if key in _portals:
        return _portals[key]
    products: dict[str, list[str]] = {}
    for p in prices:
        products.setdefault(p["product"], []).append(p["id"])
    # A plan change is settled at once. With "create_prorations" the difference waits for the next
    # invoice, and is still collected at the end from someone who has cancelled in the meantime.
    features = {
        "customer_update": {"enabled": True, "allowed_updates": ["email"]},
        "invoice_history": {"enabled": True},
        "payment_method_update": {"enabled": True},
        "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
        "subscription_update": {
            "enabled": True, "default_allowed_updates": ["price"], "proration_behavior": "always_invoice",
            "products": [{"product": k, "prices": v} for k, v in products.items()]},
    }
    # Stripe takes only one monthly price per product here. If the plans share a product, the
    # portal opens without plan changes: the customer must always be able to cancel.
    switch = all(len(v) == 1 for v in products.values())
    if not switch:
        log.critical("stripe portal: no plan changes, several plans share one product")
        features["subscription_update"] = {"enabled": False}
    # Count "version" up when the settings here change: an old configuration is then left alone
    # and a new one made.
    mark = {"use": market, "version": "2", "switch": str(switch), "prices": ",".join(ids)}
    for c in rows(stripe.billing_portal.Configuration.list(active=True, limit=100)):
        if {k: (c.get("metadata") or {}).get(k) for k in mark} == mark:
            _portals[key] = c["id"]
            break
    else:
        _portals[key] = plain(stripe.billing_portal.Configuration.create(
            name=f"Trackless {CURRENCY[market].upper()}", features=features, metadata=mark,
            business_profile={"headline": "Your Trackless subscription",
                              "privacy_policy_url": f"https://{brands.TRACKLESS.domain}/personvern",
                              "terms_of_service_url": f"https://{brands.TRACKLESS.domain}/vilkar"}))["id"]
    return _portals[key]


def open_portal(stripe, *, customer: str, sub_id: str | None, base: str,
                nok_prices: dict[str, str | None]) -> str:
    """The address of the portal. Never falls back to the account's default configuration,
    which may let the customer edit the address."""
    try:
        if sub_id:
            market = NOK if plain(stripe.Subscription.retrieve(sub_id)).get("currency") == "nok" else EUR
        else:
            market = market_of(stripe.Customer.retrieve(customer)) or NOK
        session = stripe.billing_portal.Session.create(
            customer=customer, configuration=_portal_configuration(stripe, market, nok_prices),
            locale="en", return_url=f"{base}/app?fra=stripe")
        return plain(session)["url"]
    except Exception as e:
        log.error("stripe portal: %s", type(e).__name__)
        forget()
        raise BillingError(type(e).__name__) from e
