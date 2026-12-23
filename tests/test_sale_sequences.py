"""Random sequences of buying, paying, cancelling and late messages, on both fronts and with every
way to pay. After each step:

  1. at most one thing can charge the account, or be paid or approved by the buyer;
  2. a purchase that is paid, and that we have been told about, has given its plan;
  3. a paid plan is there because something was paid, or because it was given by hand;
  4. a plan given by hand stays until a paid purchase takes its place;
  5. a subscription of another app on the same Stripe account changes nothing, and gives no mail;
  6. a plan paid with Vipps stays when Vipps does not have the agreement any more (404).

What is true is read from the fakes of Stripe and Vipps (as strict as their documentation) and from
what the machine did, never from what the app says. A failure prints the seed and the steps.

    .venv/bin/python3 -m unittest tests.test_sale_sequences
    SALE_SEQUENCES=20000 .venv/bin/python3 -m unittest tests.test_sale_sequences   # many more
"""

from __future__ import annotations

import os
import random
import types
import unittest
from datetime import date

from starlette.testclient import TestClient

from app import main, sales, store, vipps
from app import trackless_billing as tb
from tests import test_trackless_checkout as T

SEQUENCES, STEPS = int(os.environ.get("SALE_SEQUENCES", "50")), 25
FIRST_SEED = int(os.environ.get("SALE_SEED", "1"))
PLANS = ("liten", "vekst", "pro")
NOW_DOWN = ("Customer.retrieve", "Customer.create", "Customer.modify", "Subscription.retrieve", "Subscription.list",
            "Invoice.list", "Session.list", "Session.expire", "Session.create", "vipps")


def tearDownModule():
    T.tearDownModule()


def setUpModule():
    T.setUpModule()
    sales.LOCK_WAIT = 0.5  # nothing here runs at the same time: a wait is a lock that was not given back

    async def no_wait(_):
        pass
    main.asyncio = types.SimpleNamespace(**{**vars(main.asyncio), "sleep": no_wait})


class Machine(T._BothFronts):
    """One account that lives through one sequence after another."""

    def begin(self, seed: int):
        self.rnd = random.Random(seed)
        self.s = main.stripe = T.FakeStripe()
        tb.forget()
        for x in (main._vat_checks, T.VIPPS, T.MAILS):
            x.clear()
        with store._cursor() as cur:
            cur.execute(
                "UPDATE tenants SET plan = 'trial', stripe_customer_id = NULL, stripe_subscription_id = NULL, "
                "stripe_checkout_customer_id = NULL, plan_ends_at = NULL, vipps_agreement_id = NULL, "
                "vipps_pending_plan = NULL, vipps_charged_through = NULL, invoice_details = NULL, "
                "invoice_paid_through = NULL, cancelled_at = NULL")
        self.comp = None          # the plan given by hand
        self.invoice_plan = None  # a year on invoice
        self.events = []          # not delivered yet: (type, object as it was then)
        self.sent = []            # delivered, can come again
        self.plans = {}           # subscription -> every plan it has had
        self.foreign = {}         # subscriptions of another app on the same Stripe account
        self.agreements = {}      # agreement -> {"plan", "known", "paid_until_over"}
        self.log = []
        self.down = False
        vipps.get_agreement, vipps.create_agreement = self.get_agreement, self.create_agreement
        vipps.stop_agreement, vipps.create_charge = self.stop_agreement, self.create_charge
        self.between = None       # runs once, after the next answer from Vipps

    # ── Vipps, as documented: only an ACTIVE agreement can be stopped or charged
    def vipps_up(self):
        if "vipps" in self.s.fail:
            raise RuntimeError("503 from Vipps")

    def get_agreement(self, a):
        self.vipps_up()
        if T.VIPPS[a] == "GONE":
            raise T.vipps_error(a)
        started = self.agreements[a].get("started")
        answer = {"id": a, "status": T.VIPPS[a], "productName": T.VIPPS[a + ":name"],
                  "start": "2027-01-01T00:00:00Z" if started else None, "history": []}
        if T.VIPPS[a] == "PENDING":
            answer["vippsConfirmationUrl"] = f"https://vipps.test/{a}"
        between, self.between = self.between, None
        if between:
            between()
        return answer

    def create_agreement(self, plan, base):
        self.vipps_up()
        made = T._new_agreement(plan, base)
        self.agreements[made["agreementId"]] = {"plan": plan, "known": False}
        return made

    def stop_agreement(self, a):
        self.vipps_up()
        T._stop_agreement(a)

    def create_charge(self, tid, a, plan, due):
        self.vipps_up()
        assert T.VIPPS[a] == "ACTIVE", "a charge needs an active agreement"

    # ── steps. Each returns False when it does not apply now
    def start(self):
        kind, plan = self.rnd.choice(self.STARTS), self.rnd.choice(PLANS)
        self.log.append(f"{kind} {plan}")
        if kind == "euro_card":
            r = self.c.post("/betal/company", data={**T.buyer(plan=plan), "step": "review"})
            if '<form method=post action="/betal/' in r.text:
                r = self.c.post("/betal/company", data={**self.fields(r.text), "step": "pay"})
        elif kind == "invoice":
            r = self.invoice(plan=plan)
            if r.headers.get("location") == "/takk":
                self.invoice_plan = plan
        else:
            c, path = {"krone_card": (self.c, "/billing/checkout"), "krone_vipps": (self.c, "/billing/vipps/start"),
                       "sporlos_card": (self.no, "/billing/checkout"),
                       "sporlos_vipps": (self.no, "/billing/vipps/start")}[kind]
            if c is self.c:
                self.norwegian()
            r = c.get(f"{path}?plan={plan}")
        self.log.append(f"  -> {r.status_code} {r.headers.get('location', '')}")
        assert r.status_code in (200, 302, 303) or (self.down and r.status_code == 503), r.status_code

    def pick(self, objects, **want):
        found = [x for x in objects if all(x.get(k) == v for k, v in want.items())]
        return self.rnd.choice(found) if found else None

    def event(self, typ, obj):
        self.events.append((typ, tb.plain(T.json.loads(T.json.dumps(obj)))))

    def pay(self):
        s = self.pick(self.s.sessions.values(), status="open")
        if not s:
            return False
        delayed = self.rnd.random() < 0.4
        event = self.s.pay(s["id"], delayed)
        sub = self.s.subs[event["subscription"]]
        self.log.append(f"  {'bank debit' if delayed else 'card'} {s['id']} {sub['id']}")
        self.plans[sub["id"]] = [self.plan_of(sub)]
        self.event("checkout.session.completed", event)
        self.event("customer.subscription.updated", sub)

    @staticmethod
    def plan_of(sub):
        return sub["items"]["data"][0]["price"]["id"].rsplit("_", 1)[1]

    def page_times_out(self):
        s = self.pick(self.s.sessions.values(), status="open")
        if not s:
            return False
        s["status"] = "expired"

    def running(self):
        return [x for x in self.s.subs.values() if x["status"] != "canceled" and x["id"] not in self.foreign]

    def first_debit(self):
        """The bank debit of a new subscription goes through, or not."""
        sub = self.pick([x for x in self.running() if x["id"] in self.s.unpaid], status="active")
        if not sub:
            return False
        session = next(x for x in self.s.sessions.values() if x.get("subscription") == sub["id"])
        if self.rnd.random() < 0.5:
            self.s.unpaid.discard(sub["id"])
            session["payment_status"] = "paid"
            self.event("checkout.session.async_payment_succeeded", self.s.checkout_event(session))
        else:
            sub["status"] = "past_due"
            self.event("checkout.session.async_payment_failed", self.s.checkout_event(session))
            self.event("customer.subscription.updated", sub)
        self.log.append(f"  {sub['id']} {sub['status']}")

    def renewal(self):
        """A renewal fails, or a failed payment is tried again and goes through."""
        sub = self.pick([x for x in self.running() if x["id"] not in self.s.unpaid or x["status"] == "past_due"])
        if not sub:
            return False
        sub["status"] = "active" if sub["status"] == "past_due" else "past_due"
        if sub["status"] == "active":
            self.s.unpaid.discard(sub["id"])
        self.log.append(f"  {sub['id']} {sub['status']}")
        self.event("customer.subscription.updated", sub)

    def portal(self):
        """Another plan, cancel, or take the cancellation back."""
        sub = self.pick(self.running())
        if not sub or self.tenant()["stripe_customer_id"] != sub["customer"]:
            return False
        if self.rnd.random() < 0.5:
            currency = "eur" if sub["currency"] == "eur" else "nok"
            sub["items"]["data"][0]["price"] = self.s.prices[f"price_{currency}_{self.rnd.choice(PLANS)}"]
            self.plans[sub["id"]].append(self.plan_of(sub))
        else:
            sub["cancel_at"] = None if sub.get("cancel_at") else 1900000000
        self.log.append(f"  {sub['id']} {self.plan_of(sub)} cancel_at {sub.get('cancel_at')}")
        self.event("customer.subscription.updated", sub)
        if self.rnd.random() < 0.5:
            self.no.get("/app?fra=stripe")

    def subscription_ends(self):
        sub = self.pick([x for x in self.running() if x.get("cancel_at") or x["status"] == "past_due"])
        if not sub:
            return False
        sub["status"] = "canceled"
        self.log.append(f"  {sub['id']}")
        self.event("customer.subscription.deleted", sub)

    def deliver(self, index=None):
        """Any of the waiting events, not the oldest. Stripe sends it again if we do not say 200."""
        if not self.events:
            return False
        typ, obj = self.events.pop(self.rnd.randrange(len(self.events)) if index is None else index)
        code = self.post_event(typ, obj)
        self.log.append(f"  {typ} {obj.get('id') or obj.get('subscription')} {code}")
        (self.sent if code == 200 else self.events).append((typ, obj))
        assert code == 200 or self.down or self.waiting_vipps(), code

    def deliver_again(self):
        if not self.sent:
            return False
        typ, obj = self.rnd.choice(self.sent)
        self.log.append(f"  {typ} {obj.get('id') or obj.get('subscription')} {self.post_event(typ, obj)}")

    def post_event(self, typ, obj):
        return TestClient(main.app).post("/webhooks/stripe", headers={"stripe-signature": "t"}, content=T.json.dumps(
            {"type": typ, "data": {"object": obj}})).status_code

    def waiting_vipps(self):
        return [a for a in self.agreements if T.VIPPS[a] == "PENDING"]

    def answer_in_vipps(self):
        a = self.rnd.choice(self.waiting_vipps() or [None])
        if not a:
            return False
        T.VIPPS[a] = self.rnd.choice(("ACTIVE", "ACTIVE", "ACTIVE", "STOPPED", "EXPIRED"))
        self.agreements[a]["started"] = T.VIPPS[a] == "ACTIVE"
        self.log.append(f"  {a} {T.VIPPS[a]}")

    def stop_vipps(self):
        """On our page, or in the Vipps app."""
        a = next((a for a in self.agreements if T.VIPPS[a] == "ACTIVE"), None)
        if not a:
            return False
        if self.rnd.random() < 0.5:
            self.no.get("/app")
            self.no.post("/billing/vipps/avslutt")
        else:
            T.VIPPS[a] = "STOPPED"
        self.log.append(f"  {a} {T.VIPPS[a]}")

    def vipps_page(self):
        if not self.tenant()["vipps_agreement_id"]:
            return False
        r = self.rnd.choice((self.c, self.no)).get("/billing/vipps/retur")
        self.log.append(f"  -> {r.headers['location']}")
        if not self.down:
            self.told_by_vipps()

    def told_by_vipps(self):
        for a in self.agreements:
            if T.VIPPS[a] != "GONE":  # a 404 says nothing about what was paid
                self.agreements[a]["known"] |= bool(self.agreements[a].get("started"))

    def stripe_page(self):
        self.rnd.choice((self.c, self.no)).get("/app?fra=stripe")

    def nightly(self):
        if not self.tenant()["vipps_agreement_id"]:
            return False
        through = self.tenant()["vipps_charged_through"]
        due = through and str(through)[:10] <= date.today().isoformat()
        known = {a for a, x in self.agreements.items() if x["known"]}  # the date is about these
        vipps.sweep()
        if not self.down:
            self.told_by_vipps()
            if due and not self.waiting_vipps():
                for a, x in self.agreements.items():
                    x["over"] = a in known and T.VIPPS[a] not in ("ACTIVE", "GONE")

    def month_passes(self):
        if not self.tenant()["vipps_charged_through"]:
            return False
        with store._cursor() as cur:
            cur.execute(f"UPDATE tenants SET vipps_charged_through = {store.P} WHERE id = {store.P} "
                        "AND vipps_charged_through IS NOT NULL", (date.today().isoformat(), self.tid))

    def something_in_between(self):
        """The buyer does something while the nightly job, or the return page, has an answer from
        Vipps but has not written it down."""
        if not self.tenant()["vipps_agreement_id"]:
            return False
        inner = self.rnd.choice((self.start, self.pay, self.deliver, self.answer_in_vipps, self.vipps_page))

        def between():
            self.log.append(f"  [ {inner.__name__}")
            inner()
            self.log.append("  ]")
        outer = self.rnd.choice((self.nightly, self.vipps_page))
        self.log.append(f"  {outer.__name__}")
        known = {a: dict(x) for a, x in self.agreements.items()}
        self.between = between
        outer()
        self.between = None
        for a, x in known.items():  # what happened in between, it was not told
            self.agreements[a].update(known=x["known"], over=x.get("over", False))

    def outage(self):
        down = self.rnd.sample(NOW_DOWN, self.rnd.randint(1, 3))
        lost = {x for x in down if x != "vipps" and self.rnd.random() < 0.5}  # done, but no answer
        self.s.lost.update(lost)
        self.s.fail.update(set(down) - lost)
        self.log.append(f"  fail {sorted(self.s.fail)} lost {sorted(lost)}")
        self.down = True
        self.rnd.choice((self.start, self.start, self.deliver, self.vipps_page, self.nightly, self.stripe_page))()
        self.s.fail.clear()
        self.s.lost.clear()
        self.down = False

    def another_app(self):
        """Another app on the same Stripe account sells something, with the same metadata."""
        sub, session = T.WebhookTest.foreign(self)
        sub["metadata"]["plan"] = self.rnd.choice(PLANS)
        self.foreign[sub["id"]] = sub["customer"]
        self.log.append(f"  {sub['id']}")
        self.event("checkout.session.completed", session)
        self.event("customer.subscription.updated", sub)
        if self.rnd.random() < 0.5:
            sub["status"] = "canceled"
            self.event("customer.subscription.deleted", sub)

    def vipps_forgets(self):
        """Vipps answers 404 for an agreement from now on."""
        a = self.rnd.choice([a for a in self.agreements if T.VIPPS[a] in ("PENDING", "ACTIVE", "STOPPED")] or [None])
        if not a:
            return False
        self.log.append(f"  {a} was {T.VIPPS[a]}")
        T.VIPPS[a] = "GONE"

    def by_hand(self):
        """We give a plan to an account that has none, or end a year on invoice."""
        if self.invoice_plan:
            store.set_tenant_plan(self.tid, "cancelled")
            self.invoice_plan = None
        elif self.tenant()["plan"] in ("trial", "cancelled") and not self.can_charge() and not self.events:
            self.comp = self.rnd.choice(PLANS)
            store.set_tenant_plan(self.tid, self.comp)
        else:
            return False
        self.log.append(f"  plan {self.tenant()['plan']}")

    # ── what must hold
    def can_charge(self):
        return ([x["id"] for x in self.running()]
                + [x["id"] for x in self.s.sessions.values() if x["status"] == "open"]
                + [a for a in self.agreements if T.VIPPS[a] in ("PENDING", "ACTIVE")]
                + (["invoice"] if self.invoice_plan else []))

    def check(self):
        t, plan = self.tenant(), self.tenant()["plan"]
        self.assertLessEqual(len(self.can_charge()), 1, "more than one thing can charge")
        about = {o.get("id") or o.get("subscription") for _, o in self.events}
        may, must = set(), None
        self.assertFalse({t["stripe_customer_id"], t["stripe_checkout_customer_id"]} & set(self.foreign.values()))
        self.assertFalse([m for m in T.MAILS for sub in self.foreign if sub in m[2]])
        for sub in (x for x in self.s.subs.values() if x["id"] not in self.foreign):
            paid = sub["id"] not in self.s.unpaid
            if paid and sub["status"] != "canceled":
                may |= set(self.plans[sub["id"]]) if sub["id"] in about else {self.plan_of(sub)}
                if sub["id"] not in about:
                    must = self.plan_of(sub)
                    self.assertEqual(t["stripe_subscription_id"], sub["id"])
            elif paid and sub["id"] in about:
                may |= set(self.plans[sub["id"]])
        # While Vipps does not have the stored agreement, the nightly job fails and ends nothing, not
        # even an earlier paid period that is over. A person has to look.
        stuck = T.VIPPS.get(t["vipps_agreement_id"]) == "GONE"
        for a, x in self.agreements.items():
            if x.get("started"):
                if T.VIPPS[a] == "ACTIVE" or not x.get("over") or stuck and x["known"]:
                    may.add(x["plan"])
                stored = a == t["vipps_agreement_id"] and not t["vipps_pending_plan"]
                if x["known"] and (T.VIPPS[a] == "ACTIVE" or T.VIPPS[a] == "GONE" and stored and not x.get("over")):
                    must = x["plan"]
        if self.invoice_plan:
            may.add(self.invoice_plan)
            must = self.invoice_plan
        if must:
            self.assertEqual(plan, must, "a paid purchase did not give its plan")
        if self.comp:
            if t["stripe_subscription_id"] or t["vipps_charged_through"] or self.invoice_plan:
                self.comp = None  # a paid purchase has taken its place
            else:
                self.assertEqual(plan, self.comp, "a plan given by hand was lost")
                may.add(self.comp)
        if plan in PLANS:
            self.assertIn(plan, may, "a plan that nobody has paid for")

    def play(self, seed: int):
        self.begin(seed)
        steps = [self.start] * 6 + [self.pay] * 6 + [self.deliver] * 5 + [
            self.answer_in_vipps, self.first_debit, self.portal, self.subscription_ends, self.stop_vipps, self.nightly,
            self.something_in_between, self.by_hand] * 3 + [
            self.renewal, self.deliver_again, self.vipps_page, self.month_passes, self.outage, self.another_app,
            self.vipps_forgets] * 2 + [
            self.stripe_page, self.page_times_out]
        try:
            done = 0
            while done < STEPS:
                step = self.rnd.choice(steps)
                self.log.append(step.__name__)
                if step() is False:
                    self.log.pop()
                    continue
                done += 1
                self.check()
            self.log.append("everything arrives")
            while self.events:
                self.deliver(0)
                if self.waiting_vipps():
                    break
            self.nightly()
            self.check()
        except Exception as e:
            raise AssertionError(f"seed {seed}: {type(e).__name__}: {e}\n" + "\n".join(self.log)) from e

    def invoice(self, plan="liten"):
        return self.no.post("/betal/faktura", data={
            "plan": plan, "company": "Fjord AS", "org_nr": "936017207", "address": "Gata 1", "postal": "0461 Oslo",
            "invoice_email": f"faktura{next(T._emails)}@example.no"})


class SequencesTest(unittest.TestCase):
    def test_random_sequences(self):
        main.INVOICES_PER_ACCOUNT_HOURLY = 10 ** 9
        m, failed = Machine("setUp"), []  # any method name will do, play() is what runs
        m.setUp()
        self.addCleanup(m.doCleanups)
        for seed in range(FIRST_SEED, FIRST_SEED + SEQUENCES):
            try:
                m.play(seed)
            except AssertionError as e:
                failed.append(str(e))
        self.assertEqual(failed[:3], [], f"{len(failed)} of {SEQUENCES} sequences failed\n" + "\n\n".join(
            sorted(failed, key=len)[:3]))


if __name__ == "__main__":
    unittest.main()
