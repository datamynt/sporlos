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
import unittest
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from html import unescape

_TMP_DB = tempfile.NamedTemporaryFile(prefix="sporlos_checkout_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["SPORLOS_DB"] = _TMP_DB.name
os.environ.pop("DATABASE_URL", None)

from starlette.testclient import TestClient  # noqa: E402

from app import brand, mailer, main, pricing, store, vat, vipps  # noqa: E402
from app import trackless_billing as tb  # noqa: E402
from app.auth import hash_password  # noqa: E402
from tests.isolation import isolate_module  # noqa: E402

DE_ID, GB_ID = "DE811569869", "GB980780684"
NOK_PRICES = {"liten": "price_nok_liten", "vekst": "price_nok_vekst", "pro": "price_nok_pro"}


_ids = itertools.count(1)


class _Session(dict):
    url = property(lambda self: self["url"])


class FakeStripe:
    """Keeps customers, subscriptions and so on, and does the sums the way Stripe describes."""

    def __init__(self):
        self.customers, self.tax_ids, self.subs, self.sessions = {}, {}, {}, {}
        self.rates = {"txr_no": {"id": "txr_no", "percentage": 25.0, "country": "NO", "metadata": {}}}
        self.portal_configs, self.portals, self.idempotency = {}, [], {}
        self.prices = {f"price_eur_{p}": {
            "id": f"price_eur_{p}", "lookup_key": f"trackless_{p}_eur_month", "currency": "eur",
            "unit_amount": c, "recurring": {"interval": "month", "interval_count": 1},
            "tax_behavior": "exclusive", "product": f"prod_eur_{p}"}
            for p, c in {"liten": 900, "vekst": 1900, "pro": 4900}.items()}
        self.prices |= {pid: {"id": pid, "lookup_key": None, "currency": "nok", "unit_amount": pricing.PLAN_ORE[p],
                              "product": f"prod_nok_{p}"} for p, pid in NOK_PRICES.items()}
        self.fail = set()       # names of calls that raise
        self.half_even = False  # round half a cent down where the last digit is even
        s = self

        def call(name, fn):
            def run(*a, **kw):
                if name in s.fail:
                    raise RuntimeError(name)
                return fn(*a, **kw)
            return staticmethod(run)

        def ns(name, **fns):
            return type(name, (), {k: call(f"{name}.{k}", v) for k, v in fns.items()})

        self.Price = ns("Price", list=lambda lookup_keys, active, limit: {
            "data": [p for p in s.prices.values() if p["lookup_key"] in lookup_keys]},
            retrieve=lambda pid: s.prices[pid])
        self.TaxRate = ns("TaxRate", list=lambda **kw: {"data": list(s.rates.values())}, create=s._new_rate)
        self.Customer = ns("Customer", create=s._new_customer, modify=s._modify_customer,
                           retrieve=lambda c: s.customers.get(c) or {"id": c, "deleted": True},
                           list_tax_ids=lambda c, limit: {"data": list(s.tax_ids.get(c, []))},
                           create_tax_id=s._new_tax_id, delete_tax_id=s._drop_tax_id)
        self.Subscription = ns("Subscription", retrieve=lambda i: s.subs[i], modify=s._modify_sub, list=lambda **kw: {
            "data": [x for x in s.subs.values() if x["customer"] == kw["customer"]]})
        self.checkout = type("checkout", (), {"Session": ns(
            "Session", create=s._new_session, retrieve=lambda i: s.sessions[i],
            expire=lambda i: s.sessions[i].update(status="expired"),
            list=lambda **kw: {"data": [x for x in s.sessions.values()
                                        if x["customer"] == kw["customer"] and x["status"] == kw["status"]]})})
        self.billing_portal = type("billing_portal", (), {
            "Configuration": ns("Configuration", list=lambda **kw: {"data": list(s.portal_configs.values())},
                                create=s._new_portal_config),
            "Session": ns("PortalSession", create=lambda **kw: s.portals.append(kw) or _Session(url="https://portal.test"))})
        self.Webhook = ns("Webhook", construct_event=lambda *a: None)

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
        self.subs[i].update(kw)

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
        price = self.prices[kw["line_items"][0]["price"]]
        tax = self.tax(kw["customer"], price["unit_amount"], kw["subscription_data"].get("default_tax_rates"))
        i = self._id("cs_test_")
        self.sessions[i] = _Session({**kw, "id": i, "status": "open", "currency": price["currency"],
                            "amount_total": price["unit_amount"] + tax, "total_details": {"amount_tax": tax},
                            "payment_status": "unpaid", "url": f"https://pay.test/{i}"})
        return self.sessions[i]

    def pay(self, sid):
        """The buyer pays: a subscription and the event that Stripe sends."""
        s = self.sessions[sid]
        assert s["status"] == "open", s["status"]
        sub = {"id": self._id("sub_"), "customer": s["customer"], "status": "active", "currency": s["currency"],
               "items": {"data": [{"price": self.prices[s["line_items"][0]["price"]]}]},
               **s["subscription_data"]}
        self.subs[sub["id"]] = sub
        s.update(status="complete", payment_status="paid", subscription=sub["id"])
        return {k: s[k] for k in ("client_reference_id", "metadata", "customer", "subscription")}

    def next_invoice(self, sub_id):
        """(country, tax id, currency, net, VAT, reverse charge) of an invoice made now."""
        sub = self.subs[sub_id]
        c, price = self.customers[sub["customer"]], sub["items"]["data"][0]["price"]
        ids = [t["value"] for t in self.tax_ids.get(sub["customer"], [])]
        return (c["address"]["country"], ids, sub["currency"], price["unit_amount"],
                self.tax(sub["customer"], price["unit_amount"], sub.get("default_tax_rates") or []),
                c["tax_exempt"] == "reverse")


VIES: dict[str, vat.ViesAnswer] = {}
TODAY = [date(2027, 1, 1)]
_emails = itertools.count(1)


def setUpModule():
    isolate_module(_TMP_DB.name)
    store.init_db()
    mailer.send = lambda *a: True
    main.STRIPE_PRICES = dict(NOK_PRICES)
    main.STRIPE_TAX_RATE = "txr_no"
    main.STRIPE_WEBHOOK_SECRET = "whsec_test"
    vat.check_vies = lambda number: VIES.get(number.text, vat.ViesAnswer(vat.NO_ANSWER))
    vat.today = lambda: TODAY[0]
    vipps.configured = lambda: True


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
        self.assertIn("You already have a subscription", r.text)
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
        self.assertEqual(sorted(p for x in f["subscription_update"]["products"] for p in x["prices"]),
                         ["price_eur_liten", "price_eur_pro", "price_eur_vekst"])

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
