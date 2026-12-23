"""One sale at a time: the guard every new subscription passes, whatever front it starts on
and however it is paid.

An account can be sold to in four ways: a krone card on sporlos.no, a krone or euro card on
Trackless, Vipps, and annual invoice. Each start of a sale is wrapped in ``only_sale``:

  1. it holds the account's lock, so two tabs or a double click take turns, and stops if a year
     on invoice is running;
  2. it closes every Checkout page that is still open, so an old page cannot be paid later;
  3. it asks Stripe for a running subscription on every customer the account has. Stripe is
     asked and not our database, because the webhook about a payment may still be on its way;
  4. it asks Vipps about an agreement that is waiting for approval or was approved without the
     buyer coming back. A waiting agreement always stops the sale: Vipps refuses to stop one
     (`illegal-agreement-update`), and the buyer may be paying it at this very moment. It ends by
     itself after ten minutes. One that Vipps does not have (404) counts as ended.

If something cannot be asked, nothing is sold: it could be the second subscription.

Two Stripe customers are remembered per account. ``stripe_customer_id`` is the one of the last
sale (or the first page opened), ``stripe_checkout_customer_id`` the one that was made for a page
in the other currency and has not bought anything yet. A completed sale moves it over. A
customer is only forgotten after steps 2 and 3, so there is never an open page or a
subscription on a customer that we do not know.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date

from app import pricing, store, vipps
from app import trackless_billing as tb

log = logging.getLogger("sporlos")

# Why a sale did not start.
RUNNING = "running"                # a subscription runs. `subscription` is set when it is Stripe's
VIPPS_APPROVED = "vipps_approved"  # approved in the app, not picked up by us yet
VIPPS_WAITING = "vipps_waiting"    # can still be approved in the app. `agreement` is Vipps' answer
INVOICE = "invoice"                # a year on invoice is running
UNKNOWN = "unknown"                # Stripe or Vipps could not be asked
BUSY = "busy"                      # the account's lock was not free in time

_OVER = ("canceled", "incomplete", "incomplete_expired")


class Refused(Exception):
    def __init__(self, reason: str, subscription: dict | None = None, agreement: dict | None = None):
        super().__init__(reason)
        self.reason, self.subscription, self.agreement = reason, subscription, agreement


# ASSUMPTION: the app runs as ONE process (the Dockerfile starts uvicorn without --workers), so
# a lock in memory is enough. With more workers or containers this must become a lock in
# Postgres (pg_advisory_lock on the tenant id). The nightly Vipps job is a process of its own.
# It never starts a sale, and everything it writes is conditional on the agreement it asked about.
LOCK_WAIT = 25.0  # seconds. A sale is up to ten calls to Stripe
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


@contextmanager
def lock(tid: int) -> Iterator[None]:
    """The account's lock. It is not re-entrant, and must not be taken on the event loop."""
    with _locks_guard:
        mine = _locks.setdefault(int(tid), threading.Lock())
    if not mine.acquire(timeout=LOCK_WAIT):
        raise Refused(BUSY)
    try:
        yield
    finally:
        mine.release()


@dataclass
class Way:
    """What a sale may use once the way is clear."""
    tenant: dict
    customers: dict[str, dict] = field(default_factory=dict)  # id -> the customer in Stripe
    ended_vipps: str | None = None  # the stored agreement, when Vipps says it is over

    def customer(self, fits: Callable[[str], bool]) -> str | None:
        """An earlier customer whose market `fits`, or None."""
        return next((c for c, obj in self.customers.items() if fits(tb.market_of(obj))), None)

    def save(self, customer: str) -> None:
        """Remember a new customer. It does not replace the one of an earlier sale until
        something is bought: the old invoices and the portal hang on that one."""
        if self.tenant.get("stripe_customer_id") in self.customers:
            store.set_checkout_customer(self.tenant["id"], customer)
        else:
            store.set_stripe_customer(self.tenant["id"], customer)


@contextmanager
def only_sale(tid: int, stripe, *, method: str) -> Iterator[Way]:
    """Wraps the start of a sale by `method` ("card", "vipps" or "invoice"), or raises Refused."""
    with lock(tid):
        tenant = store.get_tenant(tid) or {}
        way = Way(tenant)
        # A new invoice may replace the order for the last one: a person writes both.
        if method != "invoice" and invoice_runs(tenant):
            raise Refused(INVOICE)
        stored = tenant.get("stripe_subscription_id")
        for cust in (tenant.get("stripe_customer_id"), tenant.get("stripe_checkout_customer_id")):
            if cust and cust not in way.customers:
                obj, subs = _clear_customer(stripe, cust)
                if obj:
                    way.customers[cust] = obj
                stored = None if stored in subs else stored
        if stored:  # it should have been in one of the lists
            _clear_subscription(stripe, stored)
        way.ended_vipps = _clear_vipps(tenant)
        yield way


def invoice_runs(tenant: dict) -> bool:
    """A year on invoice that is not over. Nothing is charged by itself, but it is sold."""
    return bool(tenant.get("plan") in pricing.PLAN_ORE and tenant.get("invoice_details")
                and str(tenant.get("invoice_paid_through") or "")[:10] >= date.today().isoformat())


def _clear_customer(stripe, cust: str) -> tuple[dict | None, set[str]]:
    """Close the customer's open pages and check that nothing runs. Returns the customer (None: Stripe
    has no such customer, or it is deleted there) and the ids of its subscriptions."""
    try:
        try:
            obj = tb.plain(stripe.Customer.retrieve(cust))
        except Exception as e:
            if tb.is_missing(e):
                log.warning("stripe: the stored customer does not exist, going on without it")
                return None, set()
            raise
        if obj.get("deleted"):
            return None, set()
        # Pages first, subscriptions after: a page paid in between cannot be closed (Stripe
        # refuses, and so do we), and one paid before that shows up as a subscription.
        for s in tb.rows(stripe.checkout.Session.list(customer=cust, status="open", limit=100)):
            stripe.checkout.Session.expire(s["id"])
        subs = tb.rows(stripe.Subscription.list(customer=cust, status="all", limit=100))
    except Exception as e:
        log.error("sale stopped, Stripe could not be asked: %s", type(e).__name__)
        raise Refused(UNKNOWN) from e
    for sub in subs:
        if sub.get("status") not in _OVER:
            raise Refused(RUNNING, sub)
    return obj, {sub.get("id") for sub in subs}


def _clear_subscription(stripe, sub_id: str) -> None:
    try:
        sub = tb.plain(stripe.Subscription.retrieve(sub_id))
    except Exception as e:
        if tb.is_missing(e):
            return
        log.error("sale stopped, Stripe could not be asked: %s", type(e).__name__)
        raise Refused(UNKNOWN) from e
    if sub.get("status") not in _OVER:
        raise Refused(RUNNING, sub)


def _clear_vipps(tenant: dict) -> str | None:
    """The stored agreement if it is over, None if there is none, or Refused."""
    agreement, pending = tenant.get("vipps_agreement_id"), tenant.get("vipps_pending_plan")
    if not agreement:
        return None
    try:
        found = vipps.agreement_or_gone(agreement)
    except Exception as e:
        log.error("sale stopped, Vipps could not be asked: %s", type(e).__name__)
        raise Refused(UNKNOWN) from e
    status = found.get("status", "")
    if pending and vipps.was_approved(found):
        raise Refused(VIPPS_APPROVED)
    if status == "ACTIVE":
        raise Refused(RUNNING)
    if status not in vipps.ENDED:
        raise Refused(VIPPS_WAITING, agreement=found)
    if pending:
        store.drop_vipps_draft(tenant["id"], agreement)
    return agreement
