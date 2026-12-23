"""Vipps MobilePay Recurring API v3 — abonnementsbetaling («Faste betalinger»).

Mode-bevisst som Stripe: VIPPS_MODE=test|live velger _TEST/_LIVE-suffiksede
env-vars (fallback til usuffikset). Aktiveres kun når alle nøkler er satt —
uten nøkler er hele modulen no-op og knappene vises ikke.

Flyt (ingen webhooks — polling + nattlig cron er nok for månedsabonnement):
  1. create_agreement(): trekning av første måned bakes inn som initialCharge,
     bruker godkjenner i Vipps-appen via vippsConfirmationUrl.
  2. /billing/vipps/retur poller get_agreement() til ACTIVE → plan settes.
  3. `manage.py vipps-charges` (cron, daglig): lager neste månedstrekk minst
     2 dager før forfall (Vipps-krav: minst 1 dag), og fanger opp avtaler
     brukeren har stoppet i Vipps-appen (STOPPED → plan cancelled).

Idempotens: Idempotency-Key + externalId = "sporlos-<tenant>-<YYYY-MM>" gjør
re-kjøringer av cron trygge — samme måned kan aldri trekkes dobbelt.
"""

from __future__ import annotations

import datetime as dt
import logging
import os
import time
import uuid

import httpx

from app import brand as brands
from app import i18n, pricing

log = logging.getLogger("sporlos")

VIPPS_MODE = os.environ.get("VIPPS_MODE", "test").lower()


def _env(base: str) -> str:
    return os.environ.get(f"{base}_{VIPPS_MODE.upper()}") or os.environ.get(base, "")


CLIENT_ID = _env("VIPPS_CLIENT_ID")
CLIENT_SECRET = _env("VIPPS_CLIENT_SECRET")
SUBSCRIPTION_KEY = _env("VIPPS_SUBSCRIPTION_KEY")
MSN = _env("VIPPS_MSN")

BASE = "https://api.vipps.no" if VIPPS_MODE == "live" else "https://apitest.vipps.no"

# Prices live in app/pricing.py (øre/month excluding VAT). Vipps charges exactly the
# amount we send, so every agreement and charge sends the total INCLUDING 25 % MVA.
PLAN_ORE = pricing.PLAN_ORE


def plan_name(plan: str) -> str:
    """What the customer reads in Vipps, in the current brand."""
    return f"{brands.current().name} {i18n.T(f'plan.{plan}')}"


def charge_ore(plan: str) -> int:
    """What Vipps actually draws per month: the plan price including VAT."""
    return pricing.incl(PLAN_ORE[plan])

_token_cache: dict = {"token": None, "exp": 0.0}


def configured() -> bool:
    return bool(CLIENT_ID and CLIENT_SECRET and SUBSCRIPTION_KEY and MSN)


def _token() -> str:
    """Access token (cache til utløp, med 60s margin)."""
    if _token_cache["token"] and time.time() < _token_cache["exp"] - 60:
        return _token_cache["token"]
    r = httpx.post(
        f"{BASE}/accesstoken/get",
        headers={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "Ocp-Apim-Subscription-Key": SUBSCRIPTION_KEY,
        },
        timeout=20,
    )
    r.raise_for_status()
    data = r.json()
    _token_cache["token"] = data["access_token"]
    _token_cache["exp"] = time.time() + int(data.get("expires_in", 3600))
    return _token_cache["token"]


def _headers(idempotency_key: str | None = None) -> dict:
    h = {
        "Authorization": f"Bearer {_token()}",
        "Ocp-Apim-Subscription-Key": SUBSCRIPTION_KEY,
        "Merchant-Serial-Number": MSN,
        "Content-Type": "application/json",
        "Vipps-System-Name": "sporlos",
        "Vipps-System-Version": "1.0",
    }
    if idempotency_key:
        h["Idempotency-Key"] = idempotency_key
    return h


def create_agreement(plan: str, base_url: str) -> dict:
    """Opprett avtaleutkast m/ første måned som initialCharge.

    Returnerer {"agreementId": ..., "vippsConfirmationUrl": ...}.
    """
    amount = charge_ore(plan)
    name = plan_name(plan)
    body = {
        "interval": {"unit": "MONTH", "count": 1},
        "pricing": {"type": "LEGACY", "amount": amount, "currency": "NOK"},
        "productName": name,
        "productDescription": i18n.T("vipps.description"),
        "merchantRedirectUrl": f"{base_url}/billing/vipps/retur",
        "merchantAgreementUrl": f"{base_url}/app",
        "initialCharge": {
            "amount": amount,
            "description": i18n.T("vipps.first_month", name=name),
            "transactionType": "DIRECT_CAPTURE",
        },
    }
    r = httpx.post(
        f"{BASE}/recurring/v3/agreements",
        json=body,
        headers=_headers(idempotency_key=str(uuid.uuid4())),
        timeout=20,
    )
    r.raise_for_status()
    return r.json()


def get_agreement(agreement_id: str) -> dict:
    r = httpx.get(
        f"{BASE}/recurring/v3/agreements/{agreement_id}", headers=_headers(), timeout=20
    )
    r.raise_for_status()
    return r.json()


GONE = "GONE"  # ours: Vipps has no such agreement
ENDED = ("STOPPED", "EXPIRED", GONE)


def agreement_or_gone(agreement_id: str) -> dict:
    """get_agreement for the start of a new sale, where an agreement that Vipps does not have must
    not stand in the way for ever. Only Vipps' own answer about this agreement counts: a 404 with
    the documented problem type. Anything else is raised, also a 404 from a wrong address.

    Wrong settings (another sales unit, or test instead of live) can give the same answer, so it
    is logged, and nobody takes a paid plan away because of it: the nightly job uses get_agreement."""
    try:
        return get_agreement(agreement_id)
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 404 or not str(e.request.url).endswith(f"/agreements/{agreement_id}"):
            raise
        try:
            problem = str(e.response.json().get("type"))
        except (ValueError, AttributeError):
            problem = ""
        if not problem.endswith("resource-not-found"):
            raise
        log.critical("vipps: no agreement %s, it counts as ended for a new sale. If more accounts get this, check "
                     "VIPPS_MODE and VIPPS_MSN", agreement_id)
        return {"status": GONE}


def was_approved(agreement: dict) -> bool:
    """Active, or stopped after it was: the first month is paid either way, since an agreement with
    an initial charge only becomes active when that charge goes through. STOPPED alone does not
    say, it is also the status of one the buyer declined."""
    if agreement.get("status") == "STOPPED":
        return bool(agreement.get("start")) or any(
            e.get("event") == "ACTIVATE" for e in agreement.get("history") or [])
    return agreement.get("status") == "ACTIVE"


def stop_agreement(agreement_id: str) -> None:
    r = httpx.patch(
        f"{BASE}/recurring/v3/agreements/{agreement_id}",
        json={"status": "STOPPED"},
        headers=_headers(idempotency_key=str(uuid.uuid4())),
        timeout=20,
    )
    r.raise_for_status()


def create_charge(tenant_id: int, agreement_id: str, plan: str, due: dt.date) -> str:
    """Månedstrekk på aktiv avtale. Idempotent per tenant+måned."""
    ext = f"sporlos-{tenant_id}-{due:%Y-%m}"
    month = f"{i18n.EN_MONTHS[due.month - 1]} {due.year}" if i18n.english() else f"{due:%B %Y}"
    body = {
        "amount": charge_ore(plan),
        "transactionType": "DIRECT_CAPTURE",
        "type": "RECURRING",
        "description": f"{plan_name(plan)} — {month}"[:45],
        "due": due.isoformat(),
        "retryDays": 7,
        "externalId": ext,
    }
    r = httpx.post(
        f"{BASE}/recurring/v3/agreements/{agreement_id}/charges",
        json=body,
        headers=_headers(idempotency_key=ext),
        timeout=20,
    )
    r.raise_for_status()
    return r.json().get("chargeId", "")


def next_month(d: dt.date) -> dt.date:
    """Neste forfallsdato: +1 måned, dag klemt til 28 (unngår 29/30/31-trøbbel)."""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return dt.date(y, m, min(d.day, 28))


def sweep() -> tuple[str, int]:
    """Nattlig avstemming + månedstrekk (cron). Trygg å kjøre flere ganger.

    Returns (summary, failures). A tenant that fails is logged and skipped so the
    others still run; manage.py exits non-zero when failures > 0 so systemd alerts.

    - pending-avtaler: aktiver hvis bruker godkjente uten å komme tilbake,
      rydd hvis avtalen utløp uten godkjenning (plan røres ikke).
    - STOPPED (bruker stoppet i Vipps-appen, eller vi stoppet): planen løper
      ut betalt periode, deretter cancelled.
    - ACTIVE: opprett neste månedstrekk senest 2 dager før forfall
      (Vipps-krav: minst 1 dag før).
    """
    from app import store  # her for å holde API-klienten import-lett

    if not configured():
        return "vipps ikke konfigurert — hopper over", 0
    today = dt.date.today()
    charged = activated = stopped = failed = 0
    for t in store.vipps_tenants():
        agid = t["vipps_agreement_id"]
        try:
            agreement = get_agreement(agid)
            status = agreement.get("status", "")
        except Exception as e:
            print(f"  tenant {t['id']}: klarte ikke hente avtale {agid}: {e}")
            failed += 1
            continue
        if t["vipps_pending_plan"]:
            if was_approved(agreement):
                if not store.activate_vipps(
                    t["id"], agid, t["vipps_pending_plan"], next_month(today).isoformat()
                ):
                    continue  # the buyer came back and was faster
                # The account belongs to the front it bought on last. The name in the agreement
                # says which (see plan_name): nobody came back to tell us.
                bought_on = str(agreement.get("productName") or "")
                front = brands.TRACKLESS if bought_on.startswith(brands.TRACKLESS.name) else brands.SPORLOS
                if brands.by_slug(store.tenant_brand(t["id"])) is not front:
                    store.set_tenant_brand(t["id"], front.slug)
                activated += 1
                continue
            elif status in ("STOPPED", "EXPIRED"):
                store.drop_vipps_draft(t["id"], agid)  # aldri aktivert — plan røres ikke
            if status not in ("STOPPED", "EXPIRED"):
                continue
            # An earlier, stopped agreement may have paid for a period that ends today: go on.
        if status in ("STOPPED", "EXPIRED"):
            due = str(t["vipps_charged_through"] or "")[:10]
            if not due or due <= today.isoformat():
                stopped += store.end_vipps(t["id"], agid)
            continue
        if status != "ACTIVE" or t["plan"] not in PLAN_ORE or not t["vipps_charged_through"]:
            continue
        due = dt.date.fromisoformat(str(t["vipps_charged_through"])[:10])
        if (due - today).days <= 2:
            if due <= today:  # forfall rukket å passere (nedetid e.l.) → skyv frem
                due = today + dt.timedelta(days=2)
            try:
                with brands.use(brands.by_slug(store.tenant_brand(t["id"]))):
                    create_charge(t["id"], agid, t["plan"], due)
            except Exception as e:
                print(f"  tenant {t['id']}: trekk feilet for {due}: {e}")
                failed += 1
                continue
            store.set_vipps_charged_through(t["id"], agid, next_month(due).isoformat())
            charged += 1
    summary = f"vipps-sweep: {charged} trekk opprettet, {activated} aktivert, {stopped} avsluttet"
    if failed:
        summary += f", {failed} FEILET"
    return summary, failed
