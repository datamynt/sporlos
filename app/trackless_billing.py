"""Stripe for the Trackless front: customers, tax rates, Checkout and the customer portal.

The buyer gives name, address, country and VAT number on our own page, app/vat.py decides the
VAT, and this module puts exactly those details on the Stripe customer. Nothing in Checkout
or in the portal can change them afterwards:

  * Checkout gets no ``customer_update``. Its default is "never", so an address typed there
    for the card stays on the card and does not reach the customer or the invoice.
  * ``tax_id_collection`` is left out. For an existing customer it needs
    ``customer_update[name]=auto``, which would let Checkout rename the customer.
  * the portal uses a configuration of our own, where only the e-mail address can be edited.
  * Checkout pages that are still open are closed before the customer changes, so nobody can
    pay on a page that was made for another country.

A Trackless customer in Stripe is marked with ``metadata.market``. A customer without the
right mark (made on sporlos.no, or in the other currency) is never reused, because Stripe
ties a customer to one currency and because the tax settings of the one do not fit the other.

`stripe` is passed in by app/main.py, which owns the key and the mode.
"""

from __future__ import annotations

import logging

from app import brand as brands
from app import pricing, vat

log = logging.getLogger("sporlos")

EUR = "trackless_eur"    # outside Norway, euro
NOK = "trackless_nok"    # Norway, kroner
CURRENCY = {EUR: "eur", NOK: "nok"}


class BillingError(Exception):
    """Stripe could not do it, or answered something we will not charge. Nothing is sold."""


class AlreadySubscribed(BillingError):
    """The customer has a subscription that is not over."""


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


def _all(listing) -> list[dict]:
    rows = listing.auto_paging_iter() if hasattr(listing, "auto_paging_iter") else plain(listing).get("data")
    return [plain(x) for x in rows or []]


def market_of(customer) -> str:
    return (plain(customer).get("metadata") or {}).get("market") or ""


# ── prices ────────────────────────────────────────────────────────────────────
def euro_prices(stripe) -> dict[str, dict]:
    """{plan: price}. Every price must be the one on our pages, or none of them is used."""
    if _prices:
        return _prices
    plans = {key: plan for plan, key in pricing.EUR_LOOKUP_KEYS.items()}
    found = {}
    for p in _all(stripe.Price.list(lookup_keys=list(plans), active=True, limit=10)):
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
        for r in _all(stripe.TaxRate.list(active=True, inclusive=False, limit=100)):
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


def _update_customer(stripe, cust: str, d: vat.Decision, *steps) -> None:
    """Runs `steps` with exactly the right VAT number on the customer afterwards. The new
    number goes in first (if Stripe refuses it, nothing has changed) and old ones out last."""
    want = _tax_id(d)
    old = _all(stripe.Customer.list_tax_ids(cust, limit=100))
    if want and want not in [(t.get("type"), t.get("value")) for t in old]:
        stripe.Customer.create_tax_id(cust, type=want[0], value=want[1])
    for step in steps:
        step()
    for t in old:
        if (t.get("type"), t.get("value")) != want:
            stripe.Customer.delete_tax_id(cust, t["id"])


def _close_open_pages(stripe, cust: str) -> None:
    for s in _all(stripe.checkout.Session.list(customer=cust, status="open", limit=100)):
        stripe.checkout.Session.expire(s["id"])


def _customer(stripe, stored: str | None, buyer: vat.Buyer, d: vat.Decision, *, market: str, tid: int,
              email: str | None, footer: str) -> str:
    fields = _customer_fields(buyer, d, market, tid, footer)
    if stored:
        old = plain(stripe.Customer.retrieve(stored))
        if not old.get("deleted"):
            for s in _all(stripe.Subscription.list(customer=stored, status="all", limit=100)):
                if s.get("status") not in ("canceled", "incomplete", "incomplete_expired"):
                    raise AlreadySubscribed(s.get("status"))
            _close_open_pages(stripe, stored)
            if market_of(old) == market:
                _update_customer(stripe, stored, d, lambda: stripe.Customer.modify(stored, **fields))
                return stored
    cust = plain(stripe.Customer.create(email=email, **_filled(fields)))["id"]
    _update_customer(stripe, cust, d)
    return cust


# ── buying ────────────────────────────────────────────────────────────────────
def start_checkout(stripe, *, plan: str, buyer: vat.Buyer, decision: vat.Decision, tid: int,
                   stored_customer: str | None, email: str | None, footer: str, base: str,
                   nok_prices: dict[str, str | None], norwegian_rate: str | None,
                   save_customer) -> str:
    """The address of a Checkout page that charges what the buyer was shown, or BillingError."""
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
        cust = _customer(stripe, stored_customer, buyer, decision, market=market, tid=tid,
                         email=email, footer=footer)
        save_customer(cust)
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
        ids = _all(stripe.Customer.list_tax_ids(sub["customer"], limit=100))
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

    Both places that hold the VAT treatment are written every time: `tax_exempt` on the
    customer and `default_tax_rates` on the subscription (an empty string clears it). The
    order is chosen so that a failure half way never leaves an invoice without VAT that
    should have it. Doing it again repairs it."""
    if not d.ok:
        raise BillingError(d.reason)
    try:
        sub = plain(stripe.Subscription.retrieve(sub_id))
        market = NOK if sub.get("currency") == "nok" else EUR
        if (market == NOK) != (d.kind == vat.NORWAY):
            raise BillingError("currency")
        cust = sub["customer"]
        rates = tax_rates(stripe, d, norwegian_rate)

        def subscription():
            stripe.Subscription.modify(sub_id, default_tax_rates=rates or "", proration_behavior="none",
                                       metadata=_record(d, market, tid))

        def customer():
            stripe.Customer.modify(cust, **_customer_fields(buyer, d, market, tid, footer))

        _update_customer(stripe, cust, d, *((subscription, customer) if rates else (customer, subscription)))
    except BillingError:
        raise
    except Exception as e:
        log.critical("stripe details: %s for %s, details may be half changed", type(e).__name__, sub_id)
        forget()
        raise BillingError(type(e).__name__) from e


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
    features = {
        "customer_update": {"enabled": True, "allowed_updates": ["email"]},
        "invoice_history": {"enabled": True},
        "payment_method_update": {"enabled": True},
        "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
        "subscription_update": {
            "enabled": True, "default_allowed_updates": ["price"], "proration_behavior": "create_prorations",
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
    mark = {"use": market, "version": "1", "switch": str(switch), "prices": ",".join(ids)}
    for c in _all(stripe.billing_portal.Configuration.list(active=True, limit=100)):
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
