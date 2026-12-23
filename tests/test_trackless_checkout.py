"""The Trackless checkout from end to end: what the buyer sees, and what Stripe is told.

Stripe is a small in-memory copy, VIES a table, Vipps and mail are off. No network, no money.
Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m unittest tests.test_trackless_checkout
"""

from __future__ import annotations

import itertools
import json
import os
import re
import tempfile
import threading
import time
import unittest
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from html import unescape

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_checkout_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

import httpx  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from app import auth, brand, mailer, main, pricing, sales, store, vat, vipps  # noqa: E402
from app import trackless_billing as tb  # noqa: E402
from app.auth import hash_password  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

DE_ID, GB_ID = "DE811569869", "GB980780684"
NOK_PRICES = {"liten": "price_nok_liten", "vekst": "price_nok_vekst", "pro": "price_nok_pro"}


_ids = itertools.count(1)


class Missing(Exception):
    code = "resource_missing"


def _known(objects, i):
    if i not in objects:
        raise Missing(i)
    return objects[i]


class _Session(dict):
    url = property(lambda self: self["url"])


class FakeStripe:
    """Keeps customers, subscriptions and so on, and does the sums the way Stripe describes."""

    def __init__(self):
        self.customers, self.tax_ids, self.subs, self.sessions = {}, {}, {}, {}
        self.rates = {"txr_no": {"id": "txr_no", "percentage": 25.0, "country": "NO", "metadata": {}}}
        self.portal_configs, self.portals, self.idempotency = {}, [], {}
        self.drafts = {}        # customer -> auto_advance of a draft invoice
        self.unpaid = set()     # subscriptions that no money has come in for
        self.card_country = {}  # customer -> country of the card, when it is not the billing country
        self.prices = {f"price_eur_{p}": {
            "id": f"price_eur_{p}", "lookup_key": f"trackless_{p}_eur_month", "currency": "eur",
            "unit_amount": c, "recurring": {"interval": "month", "interval_count": 1},
            "tax_behavior": "exclusive", "product": f"prod_eur_{p}"}
            for p, c in {"liten": 900, "vekst": 1900, "pro": 4900}.items()}
        self.prices |= {pid: {"id": pid, "lookup_key": None, "currency": "nok", "unit_amount": pricing.PLAN_ORE[p],
                              "product": f"prod_nok_{p}"} for p, pid in NOK_PRICES.items()}
        self.fail = set()       # names of calls that raise
        self.lost = set()       # names of calls that are done, but whose answer never comes
        self.half_even = False  # round half a cent down where the last digit is even
        s = self

        def call(name, fn):
            def run(*a, **kw):
                if name in s.fail:
                    raise RuntimeError(name)
                answer = fn(*a, **kw)
                if name in s.lost:
                    raise RuntimeError(f"timeout, but {name} was done")
                return answer
            return staticmethod(run)

        def ns(name, **fns):
            return type(name, (), {k: call(f"{name}.{k}", v) for k, v in fns.items()})

        self.Price = ns("Price", list=lambda lookup_keys, active, limit: {
            "data": [p for p in s.prices.values() if p["lookup_key"] in lookup_keys]},
            retrieve=lambda pid: s.prices[pid])
        self.TaxRate = ns("TaxRate", list=lambda **kw: {"data": list(s.rates.values())}, create=s._new_rate)
        self.Customer = ns("Customer", create=s._new_customer, modify=s._modify_customer,
                           retrieve=lambda c: _known(s.customers, c),
                           list_tax_ids=lambda c, limit: {"data": list(s.tax_ids.get(c, []))},
                           create_tax_id=s._new_tax_id, delete_tax_id=s._drop_tax_id)
        self.Subscription = ns("Subscription", retrieve=lambda i, **kw: _known(s.subs, i), modify=s._modify_sub, list=lambda **kw: {
            "data": [x for x in s.subs.values() if x["customer"] == kw["customer"]]})
        self.checkout = type("checkout", (), {"Session": ns(
            "Session", create=s._new_session, retrieve=lambda i: s.sessions[i],
            expire=s._expire,
            list=lambda **kw: {"data": [x for x in s.sessions.values()
                                        if x["customer"] == kw["customer"] and x["status"] == kw["status"]]})})
        self.billing_portal = type("billing_portal", (), {
            "Configuration": ns("Configuration", list=lambda **kw: {"data": list(s.portal_configs.values())},
                                create=s._new_portal_config),
            "Session": ns("PortalSession", create=lambda **kw: s.portals.append(kw) or _Session(url="https://portal.test"))})
        self.Invoice = ns("Invoice", list=s._invoices)
        self.Webhook = ns("Webhook", construct_event=lambda *a: None)

    def _invoices(self, *, status, limit, customer=None, subscription=None):
        if status == "draft":
            return {"data": [{"id": "in_1", "auto_advance": self.drafts[customer]}] if customer in self.drafts else []}
        assert (status, customer) == ("paid", None)
        return {"data": [{"id": "in_2"}] if subscription in self.subs and subscription not in self.unpaid else []}

    def _id(self, prefix):
        return f"{prefix}{next(_ids):08d}"

    def _new_rate(self, idempotency_key, **kw):
        if idempotency_key not in self.idempotency:
            r = {**kw, "id": self._id("txr_")}
            self.rates[r["id"]] = self.idempotency[idempotency_key] = r
        return self.idempotency[idempotency_key]

    def _new_customer(self, **kw):
        c = {**kw, "id": self._id("cus_")}
        self.customers[c["id"]] = c
        return c

    def _modify_customer(self, c, **kw):
        meta = {**(self.customers[c].get("metadata") or {}), **kw.pop("metadata", {})}
        self.customers[c].update(kw, metadata={k: v for k, v in meta.items() if v != ""})
        return self.customers[c]

    def _new_tax_id(self, c, type, value):
        self.tax_ids.setdefault(c, []).append({"id": self._id("txi_"), "type": type, "value": value})

    def _drop_tax_id(self, c, i):
        self.tax_ids[c] = [t for t in self.tax_ids[c] if t["id"] != i]

    def _modify_sub(self, i, **kw):
        meta = {**(self.subs[i].get("metadata") or {}), **kw.pop("metadata", {})}
        self.subs[i].update(kw, metadata={k: v for k, v in meta.items() if v != ""})

    def _expire(self, i):
        if self.sessions[i]["status"] != "open":
            raise RuntimeError("only an open session can be expired")
        self.sessions[i]["status"] = "expired"

    def _new_portal_config(self, **kw):
        c = {**kw, "id": self._id("bpc_")}
        self.portal_configs[c["id"]] = c
        return c

    def tax(self, customer, net, rates):
        """What an invoice made now would add: nothing for exempt or reverse, else the rates."""
        if self.customers[customer].get("tax_exempt") in ("reverse", "exempt"):
            return 0
        pct = sum(Decimal(str(self.rates[r]["percentage"])) for r in rates or []) + Decimal(0)
        return int((net * pct / 100).quantize(Decimal(1), "ROUND_HALF_EVEN" if self.half_even else ROUND_HALF_UP))

    def _new_session(self, **kw):
        assert "payment_method_types" not in kw, "removed in API version 2026-09-30"
        assert self.customers[kw["customer"]]
        price = self.prices[kw["line_items"][0]["price"]]
        tax = self.tax(kw["customer"], price["unit_amount"], kw["subscription_data"].get("default_tax_rates"))
        i = self._id("cs_test_")
        self.sessions[i] = _Session({**kw, "id": i, "status": "open", "currency": price["currency"],
                            "amount_total": price["unit_amount"] + tax, "total_details": {"amount_tax": tax},
                            "payment_status": "unpaid", "url": f"https://pay.test/{i}"})
        return self.sessions[i]

    def pay(self, sid, delayed=False):
        """The buyer pays: a subscription and the event that Stripe sends. With a delayed payment
        method (SEPA) the subscription is active at once, before any money has come."""
        s = self.sessions[sid]
        assert s["status"] == "open", s["status"]
        home = (self.customers[s["customer"]].get("address") or {}).get("country", "NO")
        sub = {"id": self._id("sub_"), "customer": s["customer"], "status": "active", "currency": s["currency"],
               "items": {"data": [{"price": self.prices[s["line_items"][0]["price"]],
                                   "current_period_end": int(time.time()) + 30 * 86400}]},
               "default_payment_method": {"type": "card", "card": {
                   "country": self.card_country.get(s["customer"], home)}},
               **s["subscription_data"]}
        self.subs[sub["id"]] = sub
        if delayed:
            self.unpaid.add(sub["id"])
        s.update(status="complete", payment_status="unpaid" if delayed else "paid", subscription=sub["id"])
        return self.checkout_event(s)

    @staticmethod
    def checkout_event(s):
        return {k: s[k] for k in ("client_reference_id", "metadata", "customer", "subscription", "payment_status")}

    def next_invoice(self, sub_id):
        """(country, tax id, currency, net, VAT, reverse charge) of an invoice made now."""
        sub = self.subs[sub_id]
        c, price = self.customers[sub["customer"]], sub["items"]["data"][0]["price"]
        ids = [t["value"] for t in self.tax_ids.get(sub["customer"], [])]
        return (c["address"]["country"], ids, sub["currency"], price["unit_amount"],
                self.tax(sub["customer"], price["unit_amount"], sub.get("default_tax_rates") or []),
                c["tax_exempt"] == "reverse")


VIES: dict[str, vat.ViesAnswer] = {}
VIPPS: dict[str, str] = {}   # agreement -> status
MAILS: list[tuple] = []
TODAY = [date(2027, 1, 1)]
_emails = itertools.count(1)


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()
    auth._ITERATIONS = 1000  # several hundred logins in this file
    mailer.send = lambda *a: MAILS.append(a) or True
    os.environ["SPORLOS_ADMIN_EMAIL"] = "admin@example.com"
    vipps.get_agreement = _get_agreement
    vipps.stop_agreement = _stop_agreement
    vipps.create_agreement = _new_agreement
    main.STRIPE_PRICES = dict(NOK_PRICES)
    main.STRIPE_TAX_RATE = "txr_no"
    main.STRIPE_WEBHOOK_SECRET = "whsec_test"
    vat.check_vies = lambda number: VIES.get(number.text, vat.ViesAnswer(vat.NO_ANSWER))
    vat.today = lambda: TODAY[0]
    vipps.configured = lambda: True


def vipps_error(a, status=404, problem="resource-not-found"):
    """What httpx raises for an answer from Vipps that is not 2xx."""
    asked = httpx.Request("GET", f"{vipps.BASE}/recurring/v3/agreements/{a}")
    answer = httpx.Response(status, request=asked, json={
        "type": f"https://developer.vippsmobilepay.com/docs/APIs/recurring-api/recurring-api-problems#{problem}"})
    return httpx.HTTPStatusError(str(status), request=asked, response=answer)


def _get_agreement(a):
    if VIPPS[a] == "GONE":  # Vipps does not have it
        raise vipps_error(a)
    return {"status": VIPPS[a], "productName": VIPPS.get(a + ":name", ""),
            "vippsConfirmationUrl": f"https://vipps.test/{a}"}


def _new_agreement(plan, base):
    a = f"agr_{next(_ids)}"
    VIPPS.update({a: "PENDING", a + ":name": vipps.plan_name(plan)})
    return {"agreementId": a, "vippsConfirmationUrl": f"https://vipps.test/{a}"}


def _stop_agreement(a):
    if VIPPS[a] != "ACTIVE":  # Vipps' documentation: «Might be stopped or pending»
        raise RuntimeError("illegal-agreement-update")
    VIPPS[a] = "STOPPED"


def tearDownModule():
    os.unlink(_TMP_DB.name)


def buyer(**over):
    return {"company": "Beispiel GmbH", "address": "Musterweg 1", "postcode": "10115", "city": "Berlin",
            "region": "", "country": "DE", "vat_id": "", "plan": "liten", **over}


UK = dict(country="GB", postcode="SW1A 1AA", city="London")
US = dict(country="US", postcode="10001", city="New York", region="NY")
NO = dict(country="NO", postcode="0461", city="Oslo", company="Fjord AS")


class _Base(unittest.TestCase):
    def setUp(self):
        self.s = main.stripe = FakeStripe()
        tb.forget()
        main._vat_checks.clear()
        TODAY[0] = date(2027, 1, 1)
        VIES.clear()
        VIPPS.clear()
        MAILS.clear()
        VIES[DE_ID] = vat.ViesAnswer(vat.CONFIRMED, "BEISPIEL GMBH")
        self.tid, self.c = self.account("trackless")

    def account(self, front, base="https://trackless.digital"):
        email = f"buyer{next(_emails)}@example.com"
        tid, uid = store.create_account("Beispiel GmbH", email, hash_password("password-123"), brand=front)
        store.set_email_verified(uid)
        c = TestClient(main.app, base_url=base, follow_redirects=False)
        c.post("/login", data={"email": email, "password": "password-123"})
        return tid, c

    def review(self, path="/betal/company", **over):
        r = self.c.post(path, data={**buyer(**over), "step": over.get("step", "review")})
        self.assertEqual(r.status_code, 200, r.text[:300])
        return r.text

    @staticmethod
    def fields(html):
        form = html[html.index("<form method=post action=\"/betal/"):]
        return {k: unescape(v) for k, v in re.findall(r'<input type=hidden name=(\w+) value="([^"]*)"', form)}

    @staticmethod
    def error(html):
        m = re.search(r"<div class=err role=alert>(.*?)</div>", html, re.S)
        return m[1] if m else ""

    def buy(self, **over):
        """All the way to the payment page. Returns the Checkout session."""
        r = self.c.post("/betal/company", data={**self.fields(self.review(**over)), "step": "pay"})
        self.assertEqual(r.status_code, 303, r.text[-1500:])
        return self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]

    def hook(self, typ, obj):
        r = TestClient(main.app).post("/webhooks/stripe", content=json.dumps({"type": typ, "data": {"object": obj}}),
                                      headers={"stripe-signature": "t"})
        self.assertEqual(r.status_code, 200)

    def subscribe(self, **over):
        s = self.buy(**over)
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        return s["subscription"]


class WhatTheBuyerSeesTest(_Base):
    def test_the_form_comes_first_and_nothing_is_sold_from_it(self):
        html = self.c.get("/betal?plan=vekst").text
        self.assertIn("€19/month excl. VAT", html)
        self.assertNotIn("/billing/checkout", html)
        self.assertNotIn("/billing/vipps", html)

    def test_the_total_in_each_case(self):
        for over, lines in (
            (dict(vat_id=DE_ID), ("VAT, reverse charge<td>€0.00", "per month<td>€9.00", "VIES confirms")),
            ({}, ("VAT, 19%<td>€1.71", "per month<td>€10.71", "VAT of your country, Germany")),
            (dict(UK, vat_id=GB_ID), ("VAT<td>€0.00", "per month<td>€9.00", "UK VAT")),
            (US, ("VAT<td>€0.00", "per month<td>€9.00", "We add no VAT")),
            (dict(country="FI", postcode="00100"), ("VAT, 25.5%<td>€2.30", "per month<td>€11.30")),
        ):
            with self.subTest(over=over):
                html = self.review(**over)
                for line in lines:
                    self.assertIn(line, html)
        self.assertEqual(self.s.sessions, {})

    def test_refusals_say_why_and_sell_nothing(self):
        VIES["DE123456789"] = vat.ViesAnswer(vat.UNKNOWN_NUMBER)
        mail = brand.TRACKLESS.contact_email
        for over, text in (
            (UK, "need a VAT number"), (dict(UK, vat_id="GB123456789"), "digits must add up"),
            (dict(vat_id="DE123456789"), "does not know this VAT number"),
            (dict(vat_id="DE999999999"), "did not answer"), (dict(vat_id="hello"), "does not look like"),
            (dict(country="ES", postcode="35001"), mail), (dict(country="MC"), mail), (dict(country="RU"), mail),
            (dict(country="FR", postcode="75001", vat_id=DE_ID), "another country"), (dict(country="ZZ"), "country"),
            (dict(company=" "), "Fill in"), (dict(postcode="1"), "postcode"),
        ):
            for step in ("review", "pay"):
                with self.subTest(over=over, step=step):
                    self.assertIn(text, self.error(self.review(**over, step=step)))
        self.assertEqual((self.s.sessions, self.s.customers), ({}, {}))

    def test_before_2027_a_buyer_without_a_number_is_refused(self):
        TODAY[0] = date(2026, 12, 31)
        self.assertIn("from 1 January 2027", self.error(self.review(step="pay")))
        html = self.review(vat_id="DE999999999")
        self.assertIn("did not answer", self.error(html))
        self.assertNotIn("without_number", html)
        self.assertIn("reverse charge", self.review(vat_id=DE_ID))

    def test_vies_down_offers_the_vat_of_the_country(self):
        html = self.review(vat_id="DE999999999")
        self.assertIn("Go on without the number, with 19% VAT", html)
        html = self.review(vat_id="DE999999999", step="without_number")
        self.assertIn("VAT, 19%", html)
        self.assertEqual(self.fields(html)["vat_id"], "")

    def test_what_the_buyer_typed_is_escaped(self):
        html = self.review(company="<script>x</script>", city='"><b>')
        self.assertNotIn("<script>x", html)
        self.assertNotIn('"><b>', html)

    def test_vat_checks_are_capped(self):
        for _ in range(main._VAT_CHECKS_HOURLY):
            self.review()
        self.assertIn("Too many tries", self.error(self.review()))

    def test_pages_need_a_login_and_only_exist_on_trackless(self):
        anon = TestClient(main.app, base_url="https://trackless.digital", follow_redirects=False)
        self.assertEqual(anon.post("/betal/company", data=buyer()).headers["location"], "/login")
        self.assertEqual(anon.get("/betal/details").headers["location"], "/login")
        _, no = self.account(None, "https://sporlos.no")
        for path in ("/betal/company", "/betal/details"):
            self.assertEqual(no.get(path).status_code, 404)
            self.assertEqual(no.post(path, data=buyer()).status_code, 404)


class WhatStripeIsToldTest(_Base):
    def test_the_invoice_has_the_country_that_decided_the_vat(self):
        for over, want in (
            (dict(vat_id="811 569 869"), ("DE", [DE_ID], "eur", 900, 0, True)),
            ({}, ("DE", [], "eur", 900, 171, False)),
            (dict(UK, vat_id=GB_ID, plan="pro"), ("GB", [GB_ID], "eur", 4900, 0, False)),
            (dict(US, plan="vekst"), ("US", [], "eur", 1900, 0, False)),
        ):
            with self.subTest(over=over):
                self.tid, self.c = self.account("trackless")
                sub = self.subscribe(**over)
                self.assertEqual(self.s.next_invoice(sub), want)
                self.assertEqual(self.s.subs[sub]["metadata"]["vat_country"], want[0])

    def test_checkout_cannot_change_the_customer(self):
        s = self.buy(vat_id=DE_ID)
        for name in ("customer_update", "tax_id_collection", "billing_address_collection", "automatic_tax"):
            self.assertNotIn(name, s)
        self.assertEqual(s["adaptive_pricing"], {"enabled": False})
        self.assertEqual(s["branding_settings"], {"display_name": "Trackless"})
        self.assertEqual(self.s.customers[s["customer"]]["name"], "Beispiel GmbH")
        self.assertRegex(self.s.customers[s["customer"]]["invoice_settings"]["footer"],
                         r"^Trackless \(trackless\.digital\) is a service from Datamynt AS .*Foretaksregisteret")
        self.assertIn("trackless.digital/billing/checkout/retur", s["success_url"])

    def test_tampering_with_the_form_changes_neither_price_nor_rate(self):
        good = self.fields(self.review())
        for over in (dict(shown="reverse:DE:0:900:"), dict(country="US"), dict(vat_id=DE_ID), dict(plan="pro"),
                     dict(shown="")):
            with self.subTest(over=over):
                r = self.c.post("/betal/company", data={**good, "step": "pay", **over})
                self.assertEqual(r.status_code, 200)  # the summary again, with the real total
                self.assertIn("The VAT is not the same as before", r.text)
        extra = dict(price="price_nok_liten", rate="0", tax_exempt="reverse", net="1", kind="outside", market=tb.NOK)
        r = self.c.post("/betal/company", data={**good, **extra, "step": "pay"})
        s = self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]
        self.assertEqual((s["amount_total"], s["currency"], s["line_items"]),
                         (1071, "eur", [{"price": "price_eur_liten", "quantity": 1}]))
        for plan in ("byra", "trial", "", "price_eur_pro"):
            self.assertEqual(self.c.post("/betal/company", data={**good, "step": "pay", "plan": plan})
                             .headers["location"], "/app")
        self.assertEqual(len(self.s.sessions), 1)

    def test_a_vies_answer_that_changes_stops_the_payment(self):
        good = self.fields(self.review(vat_id=DE_ID))
        VIES.clear()
        r = self.c.post("/betal/company", data={**good, "step": "pay"})
        self.assertIn("did not answer", self.error(r.text))
        self.assertEqual(self.s.sessions, {})

    def test_a_price_in_stripe_that_is_not_ours_sells_nothing(self):
        for change in (dict(unit_amount=800), dict(currency="usd"), dict(tax_behavior="inclusive"),
                       dict(recurring={"interval": "year", "interval_count": 1}), dict(lookup_key=None)):
            with self.subTest(change=change):
                tb.forget()
                self.s = main.stripe = FakeStripe()
                self.s.prices["price_eur_liten"].update(change)
                r = self.c.post("/betal/company", data={**self.fields(self.review()), "step": "pay"})
                self.assertEqual(r.status_code, 503)
                self.assertIn("Nothing is charged", r.text)
                self.assertEqual(self.s.sessions, {})

    def test_a_total_that_is_not_what_we_showed_is_closed(self):
        self.s.tax = lambda *a: 0
        r = self.c.post("/betal/company", data={**self.fields(self.review()), "step": "pay"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual([s["status"] for s in self.s.sessions.values()], ["expired"])

    def test_one_cent_of_rounding_is_accepted(self):
        self.s.half_even = True
        self.assertEqual(self.buy(country="FI", postcode="00100", plan="vekst")["amount_total"], 2384)

    def test_a_tax_rate_is_made_once_and_reused(self):
        self.buy()
        tb.forget()  # another process
        self.tid, self.c = self.account("trackless")
        self.buy()
        oss = [r for r in self.s.rates.values() if r["country"] == "DE"]
        self.assertEqual([(r["percentage"], r["inclusive"], r["tax_type"]) for r in oss], [(19.0, False, "vat")])

    def test_a_number_stripe_refuses_stops_the_sale(self):
        self.s.fail.add("Customer.create_tax_id")
        r = self.c.post("/betal/company", data={**self.fields(self.review(vat_id=DE_ID)), "step": "pay"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.s.sessions, {})

    def test_changing_the_details_before_paying_leaves_nothing_behind(self):
        first = self.buy(vat_id=DE_ID)
        second = self.buy()
        self.assertEqual(first["customer"], second["customer"])
        self.assertEqual(first["status"], "expired")  # nobody pays 0 % VAT on the old page
        self.assertEqual(second["amount_total"], 1071)
        self.hook("checkout.session.completed", self.s.pay(second["id"]))
        self.assertEqual(self.s.next_invoice(second["subscription"]), ("DE", [], "eur", 900, 171, False))
        self.assertNotIn("vies_name", self.s.customers[second["customer"]]["metadata"])

    def test_back_after_a_cancelled_subscription_from_another_country(self):
        sub = self.subscribe(vat_id=DE_ID)
        self.s.subs[sub]["status"] = "canceled"
        self.hook("customer.subscription.deleted", self.s.subs[sub])
        again = self.subscribe(country="FR", postcode="75001", city="Paris")
        self.assertEqual(self.s.next_invoice(again), ("FR", [], "eur", 900, 180, False))

    def test_no_second_subscription(self):
        self.subscribe()
        self.assertIn("You already have a plan", self.c.get("/betal?plan=pro").text)
        self.assertIn("You already have a plan", self.review())
        store.set_tenant_plan(self.tid, "trial")  # paid, but the webhook has not arrived
        r = self.c.post("/betal/company", data={**self.fields(self.review()), "step": "pay"})
        self.assertIn("You already have a plan", r.text)
        self.assertEqual(store.get_tenant(self.tid)["plan"], "liten")  # Stripe was asked, so we know now
        self.assertEqual(len(self.s.sessions), 1)


class NorwayOnTracklessTest(_Base):
    def norway(self, **over):
        r = self.c.post("/betal/company", data={**buyer(**{**NO, **over}), "step": "review"})
        self.assertEqual((r.status_code, r.headers.get("location")), (303, "/betal?plan=liten"), r.text[:200])
        return self.c.get("/betal?plan=liten").text

    def test_norway_gets_the_krone_page_in_english(self):
        html = self.norway(vat_id="936017207")
        for part in ("99 NOK/month excl. VAT", "123.75 NOK/month incl. VAT", "/billing/checkout?plan=liten",
                     "/billing/vipps/start?plan=liten", "/betal/faktura?plan=liten", "Fjord AS", "936017207MVA"):
            self.assertIn(part, html)

    def test_card_in_kroner_with_norwegian_vat_and_the_norwegian_address(self):
        self.norway(vat_id="NO936017207MVA")
        r = self.c.get("/billing/checkout?plan=liten")
        s = self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]
        self.assertEqual((s["currency"], s["amount_total"]), ("nok", 12375))
        self.assertNotIn("customer_update", s)
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        self.assertEqual(self.s.next_invoice(s["subscription"]), ("NO", ["936017207MVA"], "nok", 9900, 2475, False))

    def test_the_krone_ways_to_pay_are_closed_to_others(self):
        for before in (None, buyer(), buyer(**US)):
            if before:
                self.c.post("/betal/company", data=before)
            for path in ("/billing/checkout?plan=liten", "/billing/vipps/start?plan=liten"):
                self.assertEqual(self.c.get(path).headers["location"], "/betal?plan=liten")
        self.assertEqual(self.s.sessions, {})

    def test_leaving_norway_closes_the_krone_page(self):
        self.norway()
        self.assertIn("Choose", self.c.get("/betal?plan=liten&change=1").text)
        self.review(**US)
        self.assertEqual(self.c.get("/billing/checkout?plan=liten").headers["location"], "/betal?plan=liten")

    def test_a_euro_customer_is_not_reused_for_kroner(self):
        euro = self.buy(vat_id=DE_ID)
        self.norway()
        r = self.c.get("/billing/checkout?plan=liten")
        s = self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]
        self.assertNotEqual(s["customer"], euro["customer"])
        self.assertEqual((euro["status"], s["amount_total"]), ("expired", 12375))

    def test_an_abandoned_vipps_agreement_does_not_block_the_card(self):
        self.norway()
        VIPPS["agr_1"] = "PENDING"
        store.set_vipps_pending(self.tid, "agr_1", "liten")
        self.assertIn("/billing/checkout?plan=liten", self.c.get("/betal?plan=liten").text)


class ChangeDetailsTest(_Base):
    def change(self, **over):
        html = self.review("/betal/details", **over)
        r = self.c.post("/betal/details", data={**self.fields(html), "step": "pay"})
        self.assertIn("The details are saved", r.text)

    def test_every_change_replaces_the_whole_treatment(self):
        sub = self.subscribe(vat_id=DE_ID)
        self.assertIn('href="/betal/details"', self.c.get("/app").text)
        html = self.c.get("/betal/details").text
        self.assertIn(f'value="{DE_ID}"', html)
        self.assertIn("<option value=DE selected>", html)
        steps = (
            ({}, ("DE", [], "eur", 900, 171, False)),
            (dict(country="FR", postcode="75001"), ("FR", [], "eur", 900, 180, False)),
            (dict(UK, vat_id=GB_ID), ("GB", [GB_ID], "eur", 900, 0, False)),
            (dict(vat_id=DE_ID), ("DE", [DE_ID], "eur", 900, 0, True)),
            (US, ("US", [], "eur", 900, 0, False)),
            ({}, ("DE", [], "eur", 900, 171, False)),
        )
        for over, want in steps:
            with self.subTest(over=over):
                self.change(**over)
                self.assertEqual(self.s.next_invoice(sub), want)

    def test_a_refused_change_leaves_the_old_details(self):
        sub = self.subscribe(vat_id=DE_ID)
        before = self.s.next_invoice(sub)
        for over in (UK, NO, dict(vat_id="DE999999999"), dict(country="ES", postcode="35001")):
            self.assertTrue(self.error(self.review("/betal/details", **over, step="pay")))
        self.assertEqual(self.s.next_invoice(sub), before)

    def test_half_a_change_never_drops_vat_that_is_due(self):
        for broken in ("Customer.modify", "Subscription.modify", "Customer.delete_tax_id"):
            with self.subTest(broken=broken):
                self.tid, self.c = self.account("trackless")
                sub = self.subscribe()
                self.s.fail.add(broken)
                data = {**self.fields(self.review("/betal/details", vat_id=DE_ID)), "step": "pay"}
                r = self.c.post("/betal/details", data=data)
                self.s.fail.clear()
                country, ids, _, _, tax, reverse = self.s.next_invoice(sub)
                self.assertTrue(tax == 171 or (reverse and ids == [DE_ID]), (country, ids, tax, reverse))
                if broken != "Customer.delete_tax_id":
                    self.assertEqual(r.status_code, 503)
                self.c.post("/betal/details", data=data)  # again: repaired
                self.assertEqual(self.s.next_invoice(sub), ("DE", [DE_ID], "eur", 900, 0, True))

    def test_not_without_a_card_subscription(self):
        self.assertEqual(self.c.get("/betal/details").headers["location"], "/app")
        self.assertNotIn("/betal/details", self.c.get("/app").text)


class AfterThePurchaseTest(_Base):
    def test_the_purchase_event_is_in_euro_without_vat(self):
        s = self.buy(plan="vekst")
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        self.assertEqual(self.c.get(f"/billing/checkout/retur?session_id={s['id']}").headers["location"], "/takk")
        html = self.c.get("/takk").text
        self.assertIn('{"revenue": 19, "currency": "EUR", "payment": "stripe_card", "items": '
                      '[{"name": "Trackless Growth", "qty": 1, "price": 19}]}', html)
        self.assertNotIn("NOK", html)
        self.assertEqual(self.c.get(f"/billing/checkout/retur?session_id={s['id']}").headers["location"], "/app")

    def test_the_event_is_still_in_euro_when_stripe_leaves_out_the_amounts(self):
        s = self.buy(plan="pro")
        self.s.pay(s["id"])
        for k in ("amount_total", "currency", "total_details"):
            s[k] = None
        self.c.get(f"/billing/checkout/retur?session_id={s['id']}")
        self.assertIn('"revenue": 49, "currency": "EUR"', self.c.get("/takk").text)

    def test_the_webhook_maps_euro_prices_also_after_a_plan_change(self):
        sub = self.subscribe()
        self.assertEqual(store.get_tenant(self.tid)["plan"], "liten")
        tb.forget()  # a process that has never looked the prices up
        self.s.fail.add("Price.list")
        for plan in ("pro", "vekst", "liten"):
            self.s.subs[sub]["items"] = {"data": [{"price": self.s.prices[f"price_eur_{plan}"]}]}
            self.hook("customer.subscription.updated", self.s.subs[sub])
            self.assertEqual(store.get_tenant(self.tid)["plan"], plan)
        self.s.subs[sub]["items"] = {"data": [{"price": {"id": "price_other", "lookup_key": "something_else"}}]}
        self.hook("customer.subscription.updated", self.s.subs[sub])
        self.assertEqual(store.get_tenant(self.tid)["plan"], "liten")

    def test_the_portal_never_lets_the_customer_edit_what_decides_the_vat(self):
        self.subscribe()
        for _ in range(2):
            tb.forget()
            self.assertEqual(self.c.get("/billing/portal").headers["location"], "https://portal.test")
        [config] = self.s.portal_configs.values()  # found again, not made twice
        self.assertEqual(self.s.portals[-1]["configuration"], config["id"])
        f = config["features"]
        self.assertEqual(f["customer_update"]["allowed_updates"], ["email"])
        self.assertTrue(f["subscription_cancel"]["enabled"])
        self.assertIn("https://trackless.digital/", config["business_profile"]["terms_of_service_url"])
        self.assertEqual(f["subscription_update"]["proration_behavior"], "always_invoice")
        self.assertEqual(sorted(p for x in f["subscription_update"]["products"] for p in x["prices"]),
                         ["price_eur_liten", "price_eur_pro", "price_eur_vekst"])

    def test_a_portal_with_the_old_settings_is_not_used_again(self):
        self.subscribe()
        self.c.get("/billing/portal")
        [old] = self.s.portal_configs.values()
        old["metadata"] = {**old["metadata"], "version": "1"}
        tb.forget()
        self.c.get("/billing/portal")
        self.assertNotEqual(self.s.portals[-1]["configuration"], old["id"])

    def test_plans_on_one_product_still_open_the_portal(self):
        self.subscribe()
        for p in self.s.prices.values():
            p["product"] = "prod_one"
        self.c.get("/billing/portal")
        [config] = self.s.portal_configs.values()
        self.assertEqual(config["features"]["subscription_update"], {"enabled": False})
        self.assertTrue(config["features"]["subscription_cancel"]["enabled"])

    def test_no_default_portal_when_ours_cannot_be_made(self):
        self.subscribe()
        self.s.fail.add("Configuration.create")
        r = self.c.get("/billing/portal")
        self.assertEqual((r.status_code, self.s.portals), (503, []))
        self.assertIn("If you want to cancel", r.text)


class _BothFronts(_Base):
    """One account, logged in on both fronts."""

    def setUp(self):
        super().setUp()
        self.no = self.other_front("https://sporlos.no")

    def other_front(self, base):
        c = TestClient(main.app, base_url=base, follow_redirects=False)
        c.post("/login", data={"email": store.tenant_emails(self.tid)[0], "password": "password-123"})
        return c

    def tenant(self):
        return store.get_tenant(self.tid)

    def session(self, r):
        self.assertIn("pay.test", r.headers.get("location", ""), r.text[:200])
        return self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]

    def norwegian(self):
        r = self.c.post("/betal/company", data={**buyer(**NO), "step": "review"})
        self.assertIn(r.status_code, (200, 303))

    # the ways to start a sale
    def euro_card(self, **over):
        html = self.c.post("/betal/company", data={**buyer(**over), "step": "review"}).text
        if "<form method=post action=\"/betal/" not in html:
            return None
        return self.c.post("/betal/company", data={**self.fields(html), "step": "pay"})

    def krone_card(self):
        self.norwegian()
        return self.c.get("/billing/checkout?plan=liten")

    def krone_vipps(self):
        self.norwegian()
        return self.c.get("/billing/vipps/start?plan=liten")

    def sporlos_card(self):
        return self.no.get("/billing/checkout?plan=liten")

    def sporlos_vipps(self):
        return self.no.get("/billing/vipps/start?plan=liten")

    def invoice(self, c=None):
        return (c or self.no).post("/betal/faktura", data={
            "plan": "liten", "company": "Fjord AS", "org_nr": "936017207", "address": "Gata 1", "postal": "0461 Oslo",
            "invoice_email": f"faktura{next(_emails)}@example.no"})  # one address may only order a few times

    STARTS = ("euro_card", "krone_card", "krone_vipps", "sporlos_card", "sporlos_vipps", "invoice")

    def can_be_charged(self):
        """Everything that takes money now, or that the buyer could still pay or approve."""
        t = self.tenant()
        return ([x["id"] for x in self.s.subs.values() if x["status"] != "canceled"]
                + [x["id"] for x in self.s.sessions.values() if x["status"] == "open"]
                + [a for a, status in VIPPS.items() if status in ("PENDING", "ACTIVE")]
                + (["invoice"] if sales.invoice_runs(t) else []))


class OneSaleTest(_BothFronts):
    """Whatever is started first and whatever comes after, at most one thing can be charged."""

    def open_page(self, start):
        return self.session(getattr(self, start)())

    def paid_webhook_late(self, start):
        return self.s.pay(self.open_page(start)["id"])

    def vipps_running(self):
        self.sporlos_vipps()
        agreement = self.tenant()["vipps_agreement_id"]
        VIPPS[agreement] = "ACTIVE"
        self.no.get("/billing/vipps/retur")
        self.assertEqual(self.tenant()["plan"], "liten")
        return agreement

    def vipps_stopped_but_paid(self):
        self.vipps_running()
        self.no.post("/billing/vipps/avslutt")

    def vipps_approved_not_returned(self):
        self.sporlos_vipps()
        VIPPS[self.tenant()["vipps_agreement_id"]] = "ACTIVE"

    BEFORE = {
        "euro page open": lambda s: s.open_page("euro_card"),
        "krone page open": lambda s: s.open_page("krone_card"),
        "sporlos page open": lambda s: s.open_page("sporlos_card"),
        "euro paid, webhook late": lambda s: s.paid_webhook_late("euro_card"),
        "krone paid, webhook late": lambda s: s.paid_webhook_late("krone_card"),
        "sporlos paid, webhook late": lambda s: s.paid_webhook_late("sporlos_card"),
        "vipps waiting": lambda s: s.sporlos_vipps(),
        "vipps approved, not returned": lambda s: s.vipps_approved_not_returned(),
        "euro bank debit under way": lambda s: s.s.pay(s.open_page("euro_card")["id"], delayed=True),
        "sporlos bank debit under way": lambda s: s.s.pay(s.open_page("sporlos_card")["id"], delayed=True),
        "vipps running": lambda s: s.vipps_running(),
        "vipps stopped, paid period not over": lambda s: s.vipps_stopped_but_paid(),
        "invoice year running": lambda s: s.invoice(),
        "euro and krone pages were open": lambda s: (s.open_page("euro_card"), s.open_page("sporlos_card")),
    }

    def test_every_pair(self):
        for name, before in self.BEFORE.items():
            for start in self.STARTS:
                with self.subTest(before=name, then=start):
                    self.setUp()
                    first = before(self)
                    getattr(self, start)()
                    left = self.can_be_charged()
                    self.assertEqual(len(left), 1, left)
                    if name.endswith("open"):  # nothing stands in the way, so the new one wins
                        self.assertNotIn(first["id"] if isinstance(first, dict) else "-", left)

    def test_a_waiting_vipps_payment_blocks_the_others_until_it_is_over(self):
        self.sporlos_vipps()
        agreement = self.tenant()["vipps_agreement_id"]
        self.assertEqual(self.sporlos_card().headers["location"], "/app?vipps=opptatt")
        self.assertIn("A Vipps payment is waiting", self.euro_card().text)
        self.assertEqual(self.s.sessions, {})
        VIPPS[agreement] = "EXPIRED"
        self.session(self.sporlos_card())
        self.assertIsNone(self.tenant()["vipps_agreement_id"])

    def test_vipps_started_twice_is_one_agreement(self):
        first = self.sporlos_vipps().headers["location"]
        self.assertEqual(self.sporlos_vipps().headers["location"], first)  # the same page again
        for r in (self.no.get("/billing/vipps/start?plan=pro"), self.krone_vipps()):  # not the same purchase
            self.assertNotIn("vipps.test", r.headers.get("location", ""))
        self.assertEqual(len(self.can_be_charged()), 1)
        real = vipps.get_agreement
        self.addCleanup(setattr, vipps, "get_agreement", real)
        vipps.get_agreement = lambda a: {k: v for k, v in real(a).items() if k != "vippsConfirmationUrl"}
        self.assertEqual(self.sporlos_vipps().headers["location"], "/app?vipps=opptatt")

    def test_the_text_about_a_waiting_payment_is_true_when_the_page_is_loaded_again(self):
        busy, waiting = "Avslå den i Vipps-appen", "Venter på bekreftelse fra Vipps"
        for end, then in (("EXPIRED", "ble avbrutt"), ("STOPPED", "ble avbrutt"), ("ACTIVE", "Vipps-avtalen er aktiv"),
                          ("GONE", "")):
            with self.subTest(end=end):
                self.setUp()
                self.sporlos_vipps()
                page = self.sporlos_card().headers["location"]
                html = self.no.get(page).text
                self.assertIn(busy, html)
                self.assertNotIn(waiting, html)
                back = self.no.get("/billing/vipps/retur").headers["location"]  # and came back without an answer
                self.assertIn(waiting, self.no.get(back).text)
                self.assertIn("Waiting for confirmation", self.c.get(back).text)
                VIPPS[self.tenant()["vipps_agreement_id"]] = end
                for url in (page, back):
                    r = self.no.get(url, follow_redirects=True)
                    self.assertNotIn(busy, r.text)
                    self.assertNotIn(waiting, r.text)
                    if url == page:
                        r = self.no.get(r.url) if "/takk" not in str(r.url) else self.no.get("/app?vipps=ok")
                        self.assertIn(then, r.text)
                    self.assertNotIn("Waiting for confirmation", self.c.get(url, follow_redirects=True).text)
                self.assertEqual(self.tenant()["plan"], "liten" if end == "ACTIVE" else "trial")

    def test_the_trackless_page_about_a_waiting_payment_goes_on_when_it_is_loaded_again(self):
        self.sporlos_vipps()
        self.assertIn("A Vipps payment is waiting", self.krone_card().text)
        VIPPS[self.tenant()["vipps_agreement_id"]] = "EXPIRED"
        self.session(self.c.get("/billing/checkout?plan=liten"))  # the same address

    def test_vipps_down_keeps_the_text(self):
        self.sporlos_vipps()
        page = self.sporlos_card().headers["location"]
        vipps.get_agreement = lambda a: (_ for _ in ()).throw(vipps_error(a, 503, "operation-failed"))
        self.addCleanup(setattr, vipps, "get_agreement", _get_agreement)
        self.assertIn("Avslå den i Vipps-appen", self.no.get(page).text)

    def test_an_agreement_that_vipps_does_not_have_does_not_close_the_shop(self):
        for before in (self.sporlos_vipps, self.vipps_running):
            for start in self.STARTS:
                with self.subTest(before=before.__name__, start=start):
                    self.setUp()
                    before()
                    gone = self.tenant()["vipps_agreement_id"]
                    VIPPS[gone] = "GONE"
                    with self.assertLogs("sporlos", "CRITICAL") as logs:
                        r = getattr(self, start)()
                    self.assertIn(gone, "".join(logs.output))
                    self.assertEqual(len(self.can_be_charged()), 1)
                    if "card" in start:
                        self.hook("checkout.session.completed", self.s.pay(self.session(r)["id"]))
                        self.assertEqual((self.tenant()["plan"], self.tenant()["vipps_agreement_id"]), ("liten", None))

    def test_a_card_sale_is_completed_when_vipps_does_not_have_the_old_agreement(self):
        self.vipps_stopped_but_paid()
        s = self.session(self.sporlos_card())
        VIPPS[self.tenant()["vipps_agreement_id"]] = "GONE"
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        self.assertEqual(self.tenant()["stripe_subscription_id"], s["subscription"])

    def test_only_a_404_about_the_agreement_opens_it_again(self):
        def token_404(a):  # a 404 from another address
            raise httpx.HTTPStatusError("404", request=httpx.Request("POST", f"{vipps.BASE}/accesstoken/get"),
                                        response=vipps_error(a).response)

        def no_problem_type(a):  # a gateway that does not know the address
            e = vipps_error(a)
            raise httpx.HTTPStatusError("404", request=e.request, response=httpx.Response(404, text="<h1>Not found"))

        def timeout(a):
            raise httpx.ReadTimeout("timeout")

        def answer(status, problem):
            def run(a):
                raise vipps_error(a, status, problem)
            return run
        self.addCleanup(setattr, vipps, "get_agreement", _get_agreement)
        for fail in (token_404, no_problem_type, timeout, answer(401, "not-authorized"), answer(500, "operation-failed"),
                     answer(403, "invalid-sale-unit"), answer(403, "resource-not-found")):
            vipps.get_agreement = _get_agreement
            self.setUp()
            agreement = self.vipps_running()
            vipps.get_agreement = fail
            for start in self.STARTS:
                with self.subTest(fail=fail.__name__, start=start):
                    getattr(self, start)()
                    self.assertEqual((self.can_be_charged(), self.tenant()["vipps_agreement_id"]), ([agreement], agreement))

    def test_wrong_vipps_settings_do_not_take_a_paid_plan(self):
        """Test instead of live: Vipps does not have any of the agreements. When it is put right,
        everything is as before."""
        agreement = self.vipps_running()
        store.set_vipps_charged_through(self.tid, agreement, date.today().isoformat())
        VIPPS[agreement] = "GONE"
        self.assertGreater(vipps.sweep()[1], 0)  # systemd tells us
        for path in ("/app", "/app?vipps=venter", "/billing/vipps/retur"):
            self.no.get(path)
        self.no.post("/billing/vipps/avslutt")
        self.assertEqual((self.tenant()["plan"], self.tenant()["vipps_agreement_id"]), ("liten", agreement))

    def test_after_stopping_vipps_trackless_sells_again_and_the_paid_time_stays(self):
        for start in ("euro_card", "krone_card", "krone_vipps"):
            with self.subTest(start=start):
                self.setUp()
                agreement = self.vipps_running()
                self.assertIn("You pay with Vipps", getattr(self, start)().text)  # it runs
                through = self.tenant()["vipps_charged_through"]
                self.no.post("/billing/vipps/avslutt")
                self.assertIn(getattr(self, start)().status_code, (302, 303))
                self.assertEqual(len(self.can_be_charged()), 1)
                if start == "krone_vipps":
                    VIPPS[self.tenant()["vipps_agreement_id"]] = "EXPIRED"  # and never paid
                vipps.sweep()
                self.assertEqual((self.tenant()["plan"], self.tenant()["vipps_charged_through"]), ("liten", through))
                store.set_vipps_charged_through(self.tid, self.tenant()["vipps_agreement_id"], date.today().isoformat())
                vipps.sweep()
                self.assertEqual(self.tenant()["plan"], "cancelled")
                self.assertEqual(VIPPS[agreement], "STOPPED")

    def test_a_payment_in_vipps_is_never_stopped_by_another_purchase(self):
        """The buyer approves at the moment we would have stopped the agreement."""
        self.sporlos_vipps()
        agreement = self.tenant()["vipps_agreement_id"]
        real = vipps.stop_agreement
        self.addCleanup(setattr, vipps, "stop_agreement", real)

        def stop(a):
            VIPPS[a] = "ACTIVE"
            real(a)
        vipps.stop_agreement = stop
        for start in self.STARTS:
            getattr(self, start)()
        VIPPS[agreement] = "ACTIVE"
        self.no.get("/billing/vipps/retur")
        self.assertEqual((VIPPS[agreement], self.tenant()["plan"]), ("ACTIVE", "liten"))

    def test_an_invoice_year_stops_other_purchases_until_it_is_over(self):
        self.invoice()
        self.assertEqual(self.sporlos_card().headers["location"], "/app")
        self.assertEqual(self.sporlos_vipps().headers["location"], "/app")
        self.assertIn("You pay by annual invoice", self.c.post("/betal/company", data={**buyer(), "step": "pay"}).text)
        with store._cursor() as cur:
            cur.execute(f"UPDATE tenants SET invoice_paid_through = '2020-01-01' WHERE id = {self.tid}")
        self.hook("checkout.session.completed", self.s.pay(self.session(self.sporlos_card())["id"]))
        self.assertEqual(main._running_subscription(self.tenant()), "stripe")  # card counts, not the old invoice
        self.assertIn('href="/betal/details"', self.c.get("/app").text)

    def test_a_second_invoice_order_says_so(self):
        self.invoice()
        self.assertNotIn("allerede en faktura", MAILS[-2][2])
        self.invoice()
        self.assertIn("kontoen har allerede en faktura", MAILS[-2][2])

    def test_a_customer_stripe_does_not_know_is_no_customer(self):
        for start in self.STARTS:
            with self.subTest(start=start):
                self.setUp()
                store.set_tenant_plan(self.tid, "cancelled", customer_id="cus_testmode", sub_id="sub_testmode")
                getattr(self, start)()
                self.assertEqual(len(self.can_be_charged()), 1)

    def test_approved_vipps_is_finished_instead(self):
        self.vipps_approved_not_returned()
        self.assertEqual(self.sporlos_card().headers["location"], "/billing/vipps/retur")

    def test_nothing_is_sold_when_stripe_or_vipps_cannot_be_asked(self):
        for broken in ("Customer.retrieve", "Session.list", "Session.expire", "Subscription.list"):
            for start in self.STARTS:
                with self.subTest(broken=broken, then=start):
                    self.setUp()
                    self.open_page("euro_card")
                    self.s.fail.add(broken)
                    r = getattr(self, start)()
                    self.assertNotIn("pay.test", r.headers.get("location", ""))
                    self.assertEqual((len(self.s.sessions), VIPPS, self.tenant()["plan"]), (1, {}, "trial"))
        self.setUp()
        self.sporlos_vipps()
        VIPPS.clear()  # asking raises
        self.assertEqual(self.sporlos_card().headers["location"], "/app")
        self.assertEqual(self.s.sessions, {})

    def test_a_late_webhook_is_made_up_for(self):
        paid = self.paid_webhook_late("euro_card")
        self.assertEqual(self.sporlos_card().headers["location"], "/app")
        t = self.tenant()
        self.assertEqual((t["plan"], t["stripe_subscription_id"]), ("liten", paid["subscription"]))

    def test_two_that_run_anyway_are_reported_and_the_first_is_kept(self):
        first = self.subscribe()
        cust = self.s._new_customer(metadata={"market": tb.EUR}, address={"country": "US"}, tax_exempt="none")["id"]
        self.s.subs["sub_2"] = {**self.s.subs[first], "id": "sub_2", "customer": cust}
        with self.assertLogs("sporlos", "CRITICAL"):
            self.hook("checkout.session.completed", {"client_reference_id": str(self.tid), "customer": cust,
                                                     "subscription": "sub_2", "payment_status": "paid"})
        self.assertEqual(self.tenant()["stripe_subscription_id"], first)
        self.assertIn("To abonnementer", MAILS[-1][1])


class VippsWritesTest(_BothFronts):
    """The return page and the nightly job ask Vipps first and write afterwards. The buyer may have
    bought something else in between."""

    def between(self, step):
        """`step` runs after the next answer from Vipps, before it is used."""
        real = vipps.get_agreement

        def get(a):
            answer = real(a)
            vipps.get_agreement = real
            step()
            return answer
        vipps.get_agreement = get
        self.addCleanup(setattr, vipps, "get_agreement", real)

    def approved(self, start="sporlos_vipps"):
        getattr(self, start)()
        agreement = self.tenant()["vipps_agreement_id"]
        VIPPS[agreement] = "ACTIVE"
        return agreement

    def test_an_old_draft_does_not_take_the_new_one(self):
        for page in (lambda: self.no.get("/billing/vipps/retur"), vipps.sweep):
            with self.subTest(page=page):
                self.setUp()
                self.sporlos_vipps()
                old = self.tenant()["vipps_agreement_id"]
                VIPPS[old] = "EXPIRED"
                self.between(self.sporlos_vipps)
                page()
                new = self.tenant()["vipps_agreement_id"]
                self.assertNotIn(new, (old, None))
                VIPPS[new] = "ACTIVE"
                vipps.sweep()
                self.assertEqual(self.tenant()["plan"], "liten")

    def test_the_nightly_job_does_not_cancel_a_newer_purchase(self):
        for name in ("sporlos_card", "invoice"):
            with self.subTest(then=name):
                self.setUp()
                agreement = self.approved()
                self.no.get("/billing/vipps/retur")
                self.no.post("/billing/vipps/avslutt")
                store.set_vipps_charged_through(self.tid, agreement, date.today().isoformat())

                def buy():
                    r = getattr(self, name)()
                    if name != "invoice":
                        self.hook("checkout.session.completed", self.s.pay(self.session(r)["id"]))
                self.between(buy)
                vipps.sweep()
                vipps.sweep()
                self.assertEqual(self.tenant()["plan"], "liten")
                self.assertIsNone(self.tenant()["vipps_agreement_id"])

    def test_an_agreement_that_can_still_charge_is_never_forgotten(self):
        agreement = self.approved()
        self.no.get("/billing/vipps/retur")
        for write in (lambda: store.set_invoice_billing(self.tid, "pro", {}, "2030-01-01"),
                      lambda: store.set_invoice_billing(self.tid, "pro", {}, "2030-01-01", "agr_other"),
                      lambda: store.complete_card_sale(self.tid, "pro", "cus_1", "sub_1", None),
                      lambda: store.set_vipps_pending(self.tid, "agr_other", "pro")):
            self.assertFalse(write())
        self.assertEqual((self.tenant()["vipps_agreement_id"], self.tenant()["plan"]), (agreement, "liten"))

    def test_the_return_page_activates_once(self):
        agreement = self.approved()
        self.assertEqual(self.no.get("/billing/vipps/retur").headers["location"], "/takk")
        store.set_vipps_charged_through(self.tid, agreement, "2030-01-01")
        self.between(lambda: None)
        self.no.get("/billing/vipps/retur")
        self.assertFalse(store.activate_vipps(self.tid, agreement, "pro", "2027-02-01"))
        self.assertEqual(str(self.tenant()["vipps_charged_through"])[:10], "2030-01-01")

    def test_paid_and_stopped_before_we_saw_it_active(self):
        for page in (lambda: self.no.get("/billing/vipps/retur"), vipps.sweep):
            with self.subTest(page=page):
                self.setUp()
                VIPPS[self.approved()] = "STOPPED"
                real = vipps.get_agreement
                self.addCleanup(setattr, vipps, "get_agreement", real)
                vipps.get_agreement = lambda a: {**real(a), "start": "2027-01-01T10:00:00Z"}
                page()
                vipps.sweep()  # and the month they paid for is not taken away the next night
                self.assertEqual(self.tenant()["plan"], "liten")
                vipps.get_agreement = real

    def test_a_new_draft_that_is_not_approved_does_not_extend_the_old_plan(self):
        agreement = self.approved()
        self.no.get("/billing/vipps/retur")
        self.no.post("/billing/vipps/avslutt")
        store.set_vipps_charged_through(self.tid, agreement, date.today().isoformat())
        self.sporlos_vipps()
        VIPPS[self.tenant()["vipps_agreement_id"]] = "EXPIRED"
        self.no.get("/billing/vipps/retur")
        self.assertEqual(self.tenant()["plan"], "liten")
        vipps.sweep()
        self.assertEqual((self.tenant()["plan"], self.tenant()["vipps_agreement_id"]), ("cancelled", None))


class DelayedPaymentTest(_BothFronts):
    """A bank debit: the subscription is active for days before any money has come. Trackless asks for
    cards only, but sporlos.no shows what is switched on in Stripe, and that can change."""

    def debit(self, start):
        s = self.session(getattr(self, start)())
        event = self.s.pay(s["id"], delayed=True)
        self.hook("checkout.session.completed", event)
        return s, event, self.s.subs[event["subscription"]]

    def test_one_paid_invoice_is_enough_to_know(self):
        class Listing(dict):
            def auto_paging_iter(self):
                raise AssertionError("reads every paid invoice")
        self.s.Invoice.list = staticmethod(lambda **kw: Listing(data=[{"id": "in_1"}], has_more=True))
        self.assertTrue(tb.was_paid(self.s, "sub_1"))
        self.s.Invoice.list = staticmethod(lambda **kw: Listing(data=[], has_more=False))
        self.assertFalse(tb.was_paid(self.s, "sub_1"))

    def test_trackless_asks_for_cards_only(self):
        for start in ("euro_card", "krone_card"):
            self.setUp()
            self.assertEqual(self.session(getattr(self, start)())["allowed_payment_method_types"], ["card"])
        self.assertNotIn("allowed_payment_method_types", self.session(self.sporlos_card()))

    def test_no_plan_before_the_money(self):
        for start in ("euro_card", "sporlos_card"):
            with self.subTest(start=start):
                self.setUp()
                s, event, sub = self.debit(start)
                self.hook("customer.subscription.updated", sub)
                self.sporlos_card()
                r = self.c.post("/betal/company", data={**self.fields(self.review()), "step": "pay"})
                self.assertIn("Your payment is on its way", r.text)
                self.assertEqual(self.tenant()["plan"], "trial")
                sub["status"] = "past_due"  # the debit fails
                self.hook("checkout.session.async_payment_failed", event)
                self.hook("customer.subscription.updated", sub)
                self.assertEqual(self.tenant()["plan"], "trial")
                sub["status"] = "active"  # and goes through when Stripe tries again, with no Checkout event
                self.s.unpaid.clear()
                self.hook("customer.subscription.updated", sub)
                self.assertEqual((self.tenant()["plan"], self.tenant()["stripe_subscription_id"]), ("liten", sub["id"]))

    def test_a_plan_given_by_hand_stays(self):
        store.set_tenant_plan(self.tid, "pro")
        s, event, sub = self.debit("euro_card")
        for status, typ in (("active", "updated"), ("past_due", "updated"), ("canceled", "deleted")):
            sub["status"] = status
            self.hook(f"customer.subscription.{typ}", sub)
            self.assertEqual(self.tenant()["plan"], "pro")

    def test_a_plan_given_after_a_card_subscription_stays(self):
        sub = self.s.subs[self.subscribe()]
        old = json.loads(json.dumps(sub))
        sub["status"] = "canceled"
        self.hook("customer.subscription.deleted", sub)
        store.set_tenant_plan(self.tid, "pro")
        for typ, obj in (("deleted", sub), ("updated", old)):
            self.hook(f"customer.subscription.{typ}", obj)
            self.assertEqual(self.tenant()["plan"], "pro")


class TwoTabsTest(_BothFronts):
    """A second request comes in while the first is in the middle of its calls to Stripe."""

    def both(self, namespace, name, first, second):
        """Run `first`, and start `second` when `first` makes the call `name`."""
        real, started = getattr(namespace, name), []

        def call(*a, **kw):
            if not started:
                started.append(threading.Thread(target=second))
                started[0].start()
                time.sleep(0.3)  # without the lock, the second one runs through here
            return real(*a, **kw)
        setattr(namespace, name, staticmethod(call))
        first()
        started[0].join(10)

    def pay_post(self, c, path, **over):
        data = {**self.fields(self.review(path, **over)), "step": "pay"}
        return lambda: c.post(path, data=data)

    def test_buying(self):
        for existing in (False, True):
            with self.subTest(existing_customer=existing):
                self.setUp()
                if existing:
                    self.buy(**US)
                reverse = self.pay_post(self.c, "/betal/company", vat_id=DE_ID)
                plain = self.pay_post(self.other_front("https://trackless.digital"), "/betal/company")
                self.both(self.s.checkout.Session if existing else self.s.Customer, "create", reverse, plain)
                [left] = [x for x in self.s.sessions.values() if x["status"] == "open"]
                self.hook("checkout.session.completed", self.s.pay(left["id"]))
                self.assertEqual(self.s.next_invoice(left["subscription"]), ("DE", [], "eur", 900, 171, False))

    def test_changing_details(self):
        sub = self.subscribe()
        reverse = self.pay_post(self.c, "/betal/details", vat_id=DE_ID)
        french = self.pay_post(self.other_front("https://trackless.digital"), "/betal/details", country="FR",
                               postcode="75001", city="Paris")
        self.both(self.s.Subscription, "modify", reverse, french)
        self.assertEqual(self.s.next_invoice(sub), ("FR", [], "eur", 900, 180, False))

    def test_a_lock_that_never_comes_free_stops_the_sale(self):
        real, sales.LOCK_WAIT = sales.LOCK_WAIT, 0.05
        self.addCleanup(setattr, sales, "LOCK_WAIT", real)
        with sales.lock(self.tid):
            r = self.euro_card()
        self.assertEqual((r.status_code, self.s.sessions), (503, {}))
        self.session(self.euro_card())  # free again


class RenewalTest(_BothFronts):
    def test_details_stand_still_while_the_next_invoice_is_made(self):
        sub = self.subscribe(vat_id=DE_ID)
        before = self.s.next_invoice(sub)
        data = {**self.fields(self.review("/betal/details", country="FR", postcode="75001")), "step": "pay"}
        self.s.drafts[self.s.subs[sub]["customer"]] = True
        r = self.c.post("/betal/details", data=data)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Try again in an hour", r.text)
        self.assertEqual(self.s.next_invoice(sub), before)
        self.s.drafts.clear()
        self.s.subs[sub]["items"]["data"][0]["current_period_end"] = int(time.time()) + 60  # the draft is a minute away
        self.assertEqual(self.c.post("/betal/details", data=data).status_code, 409)
        self.s.subs[sub]["items"]["data"][0]["current_period_end"] = int(time.time()) + 86400
        self.assertIn("The details are saved", self.c.post("/betal/details", data=data).text)

    def test_one_failure_is_tried_again(self):
        sub = self.subscribe()
        real, calls = self.s.Subscription.modify, []

        def once(*a, **kw):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("timeout")
            return real(*a, **kw)
        self.s.Subscription.modify = staticmethod(once)
        data = {**self.fields(self.review("/betal/details", **US)), "step": "pay"}
        self.assertIn("The details are saved", self.c.post("/betal/details", data=data).text)
        self.assertEqual(self.s.next_invoice(sub), ("US", [], "eur", 900, 0, False))
        self.s.fail.add("Subscription.modify")
        data = {**self.fields(self.review("/betal/details")), "step": "pay"}
        with self.assertLogs("sporlos", "CRITICAL"):
            self.assertEqual(self.c.post("/betal/details", data=data).status_code, 503)


    def save(self, **over):
        data = {**self.fields(self.review("/betal/details", **over)), "step": "pay"}
        return lambda: self.c.post("/betal/details", data=data)

    def test_a_draft_that_nobody_will_send_does_not_lock_the_customer_out(self):
        sub = self.s.subs[self.subscribe()]
        sub["status"] = "canceled"
        self.hook("customer.subscription.deleted", sub)
        self.s.drafts[sub["customer"]] = False  # Stripe turns auto_advance off when it cancels
        again = self.session(self.euro_card())
        self.assertEqual(again["customer"], sub["customer"])
        self.hook("checkout.session.completed", self.s.pay(again["id"]))
        self.assertIn("The details are saved", self.save(**US)().text)

    def test_stopped_by_the_renewal_after_the_first_write_is_half_changed(self):
        sub = self.s.subs[self.subscribe()]
        save = self.save(vat_id=DE_ID)

        def draft_is_made(*a, **kw):
            self.s.drafts[sub["customer"]] = True
            raise RuntimeError("timeout")
        self.s.Subscription.modify = staticmethod(draft_is_made)
        MAILS.clear()
        with self.assertLogs("sporlos", "CRITICAL"):
            r = save()
        self.assertEqual(r.status_code, 503)
        self.assertIn("Not everything was saved", r.text)
        [(to, _, text)] = MAILS
        self.assertEqual(to, "admin@example.com")
        self.assertIn(sub["id"], text)
        self.assertIn("land DE, momssats 0 %, tax_exempt reverse", text)

    def test_a_vat_number_stripe_refuses_is_not_half_changed(self):
        class Refused(Exception):
            http_status, code = 400, "tax_id_invalid"

        def refuse(*a, **kw):
            raise Refused
        sub = self.subscribe()
        before, save = self.s.next_invoice(sub), self.save(vat_id=DE_ID)
        self.s.Customer.create_tax_id = staticmethod(refuse)
        MAILS.clear()
        with self.assertNoLogs("sporlos", "CRITICAL"):
            r = save()
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("Not everything was saved", r.text)
        self.assertEqual((MAILS, self.s.next_invoice(sub)), ([], before))

    def test_no_answer_about_the_vat_number_may_be_half_changed(self):
        self.subscribe()
        save = self.save(vat_id=DE_ID)
        self.s.fail.add("Customer.create_tax_id")
        MAILS.clear()
        self.assertIn("Not everything was saved", save().text)
        self.assertEqual(len(MAILS), 1)

    def test_a_failure_before_anything_is_written_is_not_half_changed(self):
        self.subscribe()
        save = self.save(**US)
        MAILS.clear()
        self.s.fail.add("Invoice.list")
        self.assertIn("We could not reach your subscription", save().text)
        self.assertEqual(MAILS, [])

    def test_a_stop_half_way_never_loses_vat(self):
        """Every change, stopped for good at either of the two calls. The invoice is then still the old one
        in full, or has at least the VAT it should have. From reverse charge to VAT neither order of
        the calls gives VAT before both are done, so there it must be the old one."""
        FR = dict(country="FR", postcode="75001", city="Paris")
        kinds = {"DE": {}, "DE reverse": dict(vat_id=DE_ID), "FR": FR, "US": US, "GB": dict(UK, vat_id=GB_ID)}
        for a, old in kinds.items():
            for b, new in kinds.items():
                for stop in ("Subscription.modify", "Customer.modify"):
                    if a == b:
                        continue
                    with self.subTest(old=a, new=b, stop=stop):
                        self.setUp()
                        sub = self.subscribe(**old)
                        before, save = self.s.next_invoice(sub), self.save(**new)
                        self.s.fail.add(stop)
                        MAILS.clear()
                        self.assertEqual(save().status_code, 503)
                        self.assertEqual(len(MAILS), 1)
                        half = self.s.next_invoice(sub)
                        self.s.fail.clear()
                        self.save(**new)()
                        after = self.s.next_invoice(sub)
                        if half != before:
                            self.assertFalse(a == "DE reverse" and after[4])
                            self.assertGreaterEqual(half[4], after[4])


class CustomerTest(_BothFronts):
    def test_a_reverse_charge_customer_never_pays_in_kroner(self):
        euro = self.buy(vat_id=DE_ID)
        self.s.fail.add("Customer.modify")
        s = self.session(self.sporlos_card())
        self.assertNotEqual(s["customer"], euro["customer"])
        self.assertEqual((s["currency"], s["amount_total"]), ("nok", 12375))

    def test_a_footer_that_fails_does_not_stop_a_sale_on_sporlos(self):
        first = self.session(self.sporlos_card())
        self.s.fail.add("Customer.modify")
        self.assertEqual(self.session(self.sporlos_card())["customer"], first["customer"])

    def test_looking_at_a_euro_page_does_not_replace_the_old_customer(self):
        self.hook("checkout.session.completed", self.s.pay(self.session(self.sporlos_card())["id"]))
        old = self.tenant()["stripe_customer_id"]
        sub = self.s.subs[self.tenant()["stripe_subscription_id"]]
        sub["status"] = "canceled"
        self.hook("customer.subscription.deleted", sub)
        euro = self.session(self.euro_card())
        self.assertEqual(self.tenant()["stripe_customer_id"], old)
        self.no.get("/billing/portal")
        self.assertEqual(self.s.portals[-1]["customer"], old)
        self.assertEqual(self.session(self.sporlos_card())["customer"], old)
        self.assertEqual(self.session(self.euro_card())["customer"], euro["customer"])  # and it is remembered
        paid = [x for x in self.s.sessions.values() if x["status"] == "open"][0]
        self.hook("checkout.session.completed", self.s.pay(paid["id"]))
        t = self.tenant()
        self.assertEqual((t["stripe_customer_id"], t["stripe_checkout_customer_id"]), (euro["customer"], None))

    def test_the_account_follows_the_latest_purchase(self):
        def end():
            sub = self.s.subs[self.tenant()["stripe_subscription_id"]]
            sub["status"] = "canceled"
            self.hook("customer.subscription.deleted", sub)
        front = lambda: brand.by_slug(store.tenant_brand(self.tid)).slug  # noqa: E731
        for start, want in (("sporlos_card", "sporlos"), ("euro_card", "trackless"), ("sporlos_card", "sporlos"),
                            ("krone_card", "trackless")):
            self.hook("checkout.session.completed", self.s.pay(self.session(getattr(self, start)())["id"]))
            self.assertEqual(front(), want, start)
            end()
        self.invoice()
        self.assertEqual(front(), "sporlos")

    def test_the_account_follows_a_vipps_purchase(self):
        for start, c, want in (("krone_vipps", self.c, "trackless"), ("sporlos_vipps", self.no, "sporlos")):
            getattr(self, start)()
            agreement = self.tenant()["vipps_agreement_id"]
            VIPPS[agreement] = "ACTIVE"
            c.get("/billing/vipps/retur")
            self.assertEqual(brand.by_slug(store.tenant_brand(self.tid)).slug, want)
            store.end_vipps(self.tid, agreement)
            VIPPS[agreement] = "STOPPED"
        self.krone_vipps()  # approved, and the browser never came back: the nightly job
        agreement = self.tenant()["vipps_agreement_id"]
        VIPPS.update({agreement: "ACTIVE", agreement + ":name": "Trackless Small"})
        vipps.sweep()
        self.assertEqual((self.tenant()["plan"], store.tenant_brand(self.tid)), ("liten", "trackless"))


class WebhookTest(_BothFronts):
    def test_no_plan_before_the_money_is_there(self):
        s = self.buy()
        event = {**self.s.pay(s["id"]), "payment_status": "unpaid"}
        self.hook("checkout.session.completed", event)
        self.assertEqual(self.tenant()["plan"], "trial")
        self.hook("checkout.session.async_payment_failed", event)
        self.assertEqual(self.tenant()["plan"], "trial")
        self.hook("checkout.session.async_payment_succeeded", {**event, "payment_status": "paid"})
        self.assertEqual(self.tenant()["plan"], "liten")

    def test_a_repeated_event_changes_nothing(self):
        for start in ("euro_card", "sporlos_card"):
            with self.subTest(start=start):
                self.setUp()
                s = self.session(getattr(self, start)())
                event = self.s.pay(s["id"])
                self.hook("checkout.session.completed", event)
                sub = self.s.subs[s["subscription"]]
                pro = "price_eur_pro" if start == "euro_card" else "price_nok_pro"
                sub["items"]["data"][0]["price"] = self.s.prices[pro]
                self.hook("customer.subscription.updated", sub)
                self.hook("checkout.session.completed", event)
                self.assertEqual(self.tenant()["plan"], "pro")
                sub["status"] = "canceled"
                self.hook("customer.subscription.deleted", sub)
                self.hook("checkout.session.completed", event)
                self.assertEqual(self.tenant()["plan"], "cancelled")

    def test_events_in_the_wrong_order(self):
        for start in ("euro_card", "sporlos_card"):
            with self.subTest(start=start):
                self.setUp()
                self.hook("checkout.session.completed", self.s.pay(self.session(getattr(self, start)())["id"]))
                sub = self.s.subs[self.tenant()["stripe_subscription_id"]]
                old = json.loads(json.dumps(sub))
                sub["items"]["data"][0]["price"] = self.s.prices["price_eur_pro" if start == "euro_card" else "price_nok_pro"]
                self.hook("customer.subscription.updated", old)  # what it says is old, so it is not used
                self.assertEqual(self.tenant()["plan"], "pro")
                sub["status"] = "canceled"
                self.hook("customer.subscription.updated", old)
                self.assertEqual(self.tenant()["plan"], "cancelled")
                self.hook("customer.subscription.deleted", sub)
                self.hook("customer.subscription.updated", old)
                self.assertEqual(self.tenant()["plan"], "cancelled")

    def test_stripe_is_told_to_come_back_when_it_cannot_be_asked(self):
        event = self.s.pay(self.buy()["id"])
        self.s.fail.add("Subscription.retrieve")
        body = json.dumps({"type": "checkout.session.completed", "data": {"object": event}})
        post = lambda: TestClient(main.app).post("/webhooks/stripe", content=body,  # noqa: E731
                                                 headers={"stripe-signature": "t"}).status_code
        self.assertEqual((post(), self.tenant()["plan"]), (503, "trial"))
        self.s.fail.clear()
        self.assertEqual((post(), self.tenant()["plan"]), (200, "liten"))

    def foreign(self, tid=None):
        """A subscription of another app on the same Stripe account. It writes the same metadata."""
        cust, sub = self.s._id("cus_"), self.s._id("sub_")
        about = {"tenant_id": str(tid or self.tid), "plan": "pro"}
        self.s.customers[cust] = {"id": cust, "metadata": {}}
        self.s.subs[sub] = {"id": sub, "customer": cust, "status": "active", "currency": "nok", "metadata": about,
                            "items": {"data": [{"price": {"id": "price_other_app", "lookup_key": None}}]}}
        return self.s.subs[sub], {"client_reference_id": about["tenant_id"], "metadata": about, "customer": cust,
                                  "subscription": sub, "payment_status": "paid"}

    def test_another_app_on_the_same_stripe_account_changes_nothing(self):
        def paying():
            self.hook("checkout.session.completed", self.s.pay(self.session(self.sporlos_card())["id"]))
        for before in (lambda: None, paying, lambda: store.set_tenant_plan(self.tid, "vekst"), self.sporlos_vipps):
            self.setUp()
            before()
            account = self.tenant()
            MAILS.clear()
            sub, session = self.foreign()
            self.hook("checkout.session.completed", session)
            self.hook("checkout.session.async_payment_succeeded", session)
            for status in ("active", "past_due", "canceled"):
                sub["status"] = status
                self.hook("customer.subscription.updated", sub)
            self.hook("customer.subscription.deleted", sub)
            self.assertEqual((self.tenant(), MAILS), (account, []))
        sub, session = self.foreign(tid=99999999)  # an account that only the other app has
        self.hook("checkout.session.completed", session)
        self.hook("customer.subscription.updated", sub)
        self.assertEqual(MAILS, [])

    def test_a_price_of_ours_that_is_not_recognised_is_loud(self):
        """Wrong settings: the krone price ids are missing, or a lookup key has been moved."""
        for start in ("sporlos_card", "euro_card"):
            with self.subTest(start=start):
                self.setUp()
                event = self.s.pay(self.session(getattr(self, start)())["id"])
                self.addCleanup(setattr, main, "STRIPE_PRICES", dict(NOK_PRICES))
                price = self.s.prices["price_eur_liten"]
                main.STRIPE_PRICES = dict.fromkeys(NOK_PRICES)
                price["lookup_key"] = None
                self.s.subs[event["subscription"]]["items"]["data"][0]["price"]["lookup_key"] = None
                tb.forget()
                MAILS.clear()

                def post():
                    return TestClient(main.app).post(
                        "/webhooks/stripe", headers={"stripe-signature": "t"}, content=json.dumps(
                            {"type": "checkout.session.completed", "data": {"object": event}})).status_code
                self.assertEqual(post(), 503)
                [(to, subject, text)] = MAILS
                self.assertEqual((to, subject), ("admin@example.com", "Ukjent pris i Stripe"))
                self.assertIn(event["subscription"], text)
                self.assertEqual(self.tenant()["plan"], "trial")
                main.STRIPE_PRICES = dict(NOK_PRICES)  # put right: Stripe sends the event again
                self.s.subs[event["subscription"]]["items"]["data"][0]["price"]["lookup_key"] = \
                    "trackless_liten_eur_month" if start == "euro_card" else None
                self.assertEqual(post(), 200)
                self.assertEqual(self.tenant()["plan"], "liten")

    def test_a_running_subscription_on_an_unknown_price_keeps_its_plan_and_we_are_told(self):
        sub = self.s.subs[self.subscribe()]
        sub["items"]["data"][0]["price"] = {"id": "price_old", "lookup_key": None}
        MAILS.clear()
        self.hook("customer.subscription.updated", sub)
        self.assertEqual((self.tenant()["plan"], [m[1] for m in MAILS]), ("liten", ["Ukjent pris i Stripe"]))

    def test_from_card_to_vipps(self):
        for front, start in (("trackless", "euro_card"), ("sporlos", "sporlos_card")):
            for stale in (False, True):  # stale: an account that changed before this was fixed
                with self.subTest(front=front, stale=stale):
                    self.setUp()
                    self.hook("checkout.session.completed", self.s.pay(self.session(getattr(self, start)())["id"]))
                    old = self.s.subs[self.tenant()["stripe_subscription_id"]]
                    old["status"] = "canceled"
                    self.hook("customer.subscription.deleted", old)
                    self.sporlos_vipps()
                    VIPPS[self.tenant()["vipps_agreement_id"]] = "ACTIVE"
                    self.no.get("/billing/vipps/retur")
                    if stale:
                        store.set_tenant_plan(self.tid, "liten", sub_id=old["id"])
                    html = self.no.get("/app").text
                    self.assertIn("/billing/vipps/avslutt", html)
                    self.assertNotIn('href="/billing/portal"', html)
                    self.assertIn("You pay with Vipps", self.krone_card().text)
                    self.no.get("/app?fra=stripe")
                    self.hook("customer.subscription.deleted", old)
                    self.assertEqual(self.tenant()["plan"], "liten")

    def test_a_page_that_was_only_opened_is_not_how_you_pay(self):
        self.buy()
        self.sporlos_vipps()
        VIPPS[self.tenant()["vipps_agreement_id"]] = "ACTIVE"
        self.no.get("/billing/vipps/retur")
        self.assertIn("/billing/vipps/avslutt", self.no.get("/app").text)

    def test_a_card_sale_ends_a_stopped_vipps_agreement(self):
        self.sporlos_vipps()
        agreement = self.tenant()["vipps_agreement_id"]
        VIPPS[agreement] = "ACTIVE"
        self.no.get("/billing/vipps/retur")
        VIPPS[agreement] = "STOPPED"
        store.set_vipps_charged_through(self.tid, agreement, date.today().isoformat())
        self.hook("checkout.session.completed", self.s.pay(self.session(self.sporlos_card())["id"]))
        vipps.sweep()  # used to cancel the plan the card had just paid
        self.assertEqual(self.tenant()["plan"], "liten")


class LocationTest(_BothFronts):
    def sale(self, card=None):
        s = self.buy()
        if card is not None:
            self.s.card_country[s["customer"]] = card
        MAILS.clear()
        event = self.s.pay(s["id"])
        with self.assertLogs("sporlos") as logs:
            main.log.warning("anchor")
            self.hook("checkout.session.completed", event)
            self.hook("checkout.session.completed", event)
        self.assertEqual(self.tenant()["plan"], "liten")
        meta = self.s.subs[s["subscription"]]["metadata"]
        return (meta.get("sale_billing_country"), meta.get("sale_card_country")), " ".join(logs.output)

    def test_both_countries_are_kept_in_stripe(self):
        self.assertEqual(self.sale()[0], ("DE", "DE"))
        self.assertEqual(MAILS, [])

    def test_a_mismatch_is_mailed_once_and_blocks_nothing(self):
        noted, logged = self.sale("FR")
        self.assertEqual(noted, ("DE", "FR"))
        [(to, subject, text)] = MAILS
        self.assertEqual(to, "admin@example.com")
        self.assertIn("oppgitt DE som land, men kortet er fra FR", text)
        self.assertNotRegex(logged, r"\b(DE|FR)\b")

    def test_a_payment_method_without_a_country(self):
        self.assertEqual(self.sale("")[0], ("DE", "unknown"))
        self.assertEqual(MAILS, [])

    def test_failing_to_note_it_does_not_take_the_plan(self):
        event = self.s.pay(self.buy()["id"])
        self.s.fail.add("Subscription.modify")
        with self.assertLogs("sporlos", "CRITICAL"):
            self.hook("checkout.session.completed", event)
        self.assertEqual(self.tenant()["plan"], "liten")

    def test_not_for_kroner(self):
        s = self.session(self.sporlos_card())
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        self.assertNotIn("sale_card_country", self.s.subs[s["subscription"]]["metadata"])


class SporlosTest(_Base):
    """sporlos.no sells in kroner with the same calls to Stripe as before."""

    def setUp(self):
        super().setUp()
        self.tid, self.c = self.account(None, "https://sporlos.no")

    def test_prices_checkout_and_portal(self):
        self.assertIn('"priceCurrency": "NOK", "lowPrice": "99", "highPrice": "599"', self.c.get("/").text)
        self.assertNotIn("€", self.c.get("/").text + self.c.get("/app").text)
        self.assertIn("123,75 kr/mnd inkl. mva", self.c.get("/betal?plan=liten").text)
        r = self.c.get("/billing/checkout?plan=liten")
        s = self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]
        self.assertEqual({k: s[k] for k in ("customer_update", "tax_id_collection", "billing_address_collection",
                                            "locale")},
                         {"customer_update": {"name": "auto", "address": "auto"},
                          "tax_id_collection": {"enabled": True}, "billing_address_collection": "required",
                          "locale": "nb"})
        self.assertEqual((s["currency"], s["amount_total"]), ("nok", 12375))
        self.assertNotIn("adaptive_pricing", s)
        self.assertNotIn("branding_settings", s)
        self.hook("checkout.session.completed", self.s.pay(s["id"]))
        self.assertIsNone(store.tenant_brand(self.tid))
        self.c.get("/billing/portal")
        self.assertEqual(set(self.s.portals[-1]), {"customer", "locale", "return_url"})
        self.assertNotIn("/betal/details", self.c.get("/app").text)

    def test_a_new_buyer_gives_the_same_two_calls_to_stripe_as_before(self):
        calls = []
        for ns, name in ((self.s.Customer, "Customer"), (self.s.Subscription, "Subscription"), (self.s.Invoice, "Invoice"),
                         (self.s.checkout.Session, "Session"), (self.s.Price, "Price"), (self.s.TaxRate, "TaxRate")):
            for fn in [k for k in vars(ns) if not k.startswith("_")]:
                real = getattr(ns, fn)
                setattr(ns, fn, staticmethod(lambda *a, _r=real, _n=f"{name}.{fn}", **kw: calls.append(_n) or _r(*a, **kw)))
        self.assertEqual(self.c.get("/billing/checkout?plan=liten").status_code, 303)
        self.assertEqual(calls, ["Customer.create", "Session.create"])

    def test_a_euro_customer_with_reverse_charge_still_pays_norwegian_vat_here(self):
        en = TestClient(main.app, base_url="https://trackless.digital", follow_redirects=False)
        no, self.c = self.c, en
        email = store.tenant_emails(self.tid)[0]
        en.post("/login", data={"email": email, "password": "password-123"})
        euro = self.buy(vat_id=DE_ID)
        r = no.get("/billing/checkout?plan=liten")
        s = self.s.sessions[r.headers["location"].rsplit("/", 1)[1]]
        self.assertNotEqual(s["customer"], euro["customer"])
        self.assertEqual(s["amount_total"], 12375)

    def test_a_sporlos_account_that_buys_in_euro_becomes_a_trackless_customer(self):
        no = self.c
        self.c = TestClient(main.app, base_url="https://trackless.digital", follow_redirects=False)
        self.c.post("/login", data={"email": store.tenant_emails(self.tid)[0], "password": "password-123"})
        self.subscribe()
        self.assertEqual(store.tenant_brand(self.tid), "trackless")
        no.get("/billing/portal")  # also from sporlos.no: the portal where the address is locked
        self.assertIn("configuration", self.s.portals[-1])


if __name__ == "__main__":
    unittest.main()
