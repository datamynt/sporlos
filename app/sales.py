"""One sale at a time: the guard every new subscription passes, whatever front it starts on
and however it is paid.

An account can be sold to in four ways: a krone card on sporlos.no, a krone or euro card on
Trackless, Vipps, and annual invoice. Each start of a sale is wrapped in ``only_sale``:

  1. it holds the account's lock, so two tabs or a double click take turns;
  2. it closes every Checkout page that is still open, so an old page cannot be paid later;
  3. it asks Stripe for a running subscription on every customer the account has. Stripe is
     asked and not our database, because the webhook about a payment may still be on its way;
  4. it asks Vipps about an agreement that is waiting for approval or was approved without the
     buyer coming back.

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

from app import store, vipps
from app import trackless_billing as tb

log = logging.getLogger("sporlos")

# Why a sale did not start.
RUNNING = "running"                # a subscription runs. `subscription` is set when it is Stripe's
VIPPS_APPROVED = "vipps_approved"  # approved in the app, not picked up by us yet
VIPPS_WAITING = "vipps_waiting"    # can still be approved in the app
UNKNOWN = "unknown"                # Stripe or Vipps could not be asked
BUSY = "busy"                      # the account's lock was not free in time

_OVER = ("canceled", "incomplete", "incomplete_expired")


class Refused(Exception):
    def __init__(self, reason: str, subscription: dict | None = None):
        super().__init__(reason)
        self.reason, self.subscription = reason, subscription


# ASSUMPTION: the app runs as ONE process (the Dockerfile starts uvicorn without --workers), so
# a lock in memory is enough. With more workers or containers this must become a lock in
# Postgres (pg_advisory_lock on the tenant id). The nightly Vipps job is a process of its own.
# It never starts a sale, it only activates an agreement that the buyer approved.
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
        for cust in (tenant.get("stripe_customer_id"), tenant.get("stripe_checkout_customer_id")):
            if cust and cust not in way.customers:
                obj = _clear_customer(stripe, cust)
                if obj:
                    way.customers[cust] = obj
        _clear_vipps(tenant, method)
        yield way


def _clear_customer(stripe, cust: str) -> dict | None:
    """Close the customer's open pages and check that nothing runs. None: deleted in Stripe."""
    try:
        obj = tb.plain(stripe.Customer.retrieve(cust))
        if obj.get("deleted"):
            return None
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
    return obj


def _clear_vipps(tenant: dict, method: str) -> None:
    agreement, pending = tenant.get("vipps_agreement_id"), tenant.get("vipps_pending_plan")
    if not agreement:
        return
    try:
        status = vipps.get_agreement(agreement).get("status", "")
        if status == "PENDING":
            # The buyer chose another way to pay. Vipps does not document whether a draft can be
            # stopped, so the answer afterwards decides, not the attempt.
            try:
                vipps.stop_agreement(agreement)
            except Exception as e:
                log.warning("vipps: a waiting agreement was not stopped: %s", type(e).__name__)
            status = vipps.get_agreement(agreement).get("status", "")
    except Exception as e:
        log.error("sale stopped, Vipps could not be asked: %s", type(e).__name__)
        raise Refused(UNKNOWN) from e
    if status == "ACTIVE":
        raise Refused(VIPPS_APPROVED if pending else RUNNING)
    if status in ("STOPPED", "EXPIRED"):
        if pending:
            store.clear_vipps(tenant["id"])
        return
    if method != "vipps":  # it lives for ten minutes. A new Vipps page takes its place, as before
        raise Refused(VIPPS_WAITING)
