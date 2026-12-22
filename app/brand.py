"""Brand profile per host: one engine, one database, two fronts.

sporlos.no        → Sporløs, Norwegian (the original site)
trackless.digital → Trackless, English (the international site)

The Host header picks the profile. A leading ``www.`` is ignored, and any other
host (localhost, testserver, a self-hoster's own domain) falls back to Sporløs so
existing installs and tests behave exactly as before.

The middleware in app/main.py sets the brand of the current request here, so that
helpers deep down (formatting, summary, mail texts) need no extra argument. Outside a
request the current brand is Sporløs; background jobs set it from the account with ``use``.
"""

from __future__ import annotations

import contextlib
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
    slug: str
    name: str
    domain: str
    lang: str          # "no" | "en" — picks the i18n catalog
    og_locale: str     # Open Graph locale, e.g. nb_NO / en_US
    contact_email: str


SPORLOS = Brand(
    slug="sporlos",
    name="Sporløs",
    domain="sporlos.no",
    lang="no",
    og_locale="nb_NO",
    contact_email="post@sporlos.no",
)

# The mailbox on trackless.digital is not set up yet, so both fronts share the
# working address until DNS mail for the new domain exists.
TRACKLESS = Brand(
    slug="trackless",
    name="Trackless",
    domain="trackless.digital",
    lang="en",
    og_locale="en_US",
    contact_email="post@sporlos.no",
)

BRANDS_BY_HOST = {
    SPORLOS.domain: SPORLOS,
    TRACKLESS.domain: TRACKLESS,
}


def host_brand(host: str | None) -> Brand:
    """The brand for a Host header value (with or without a port)."""
    h = (host or "").strip().lower()
    if h.startswith("["):            # IPv6 literal, e.g. [::1]:8000
        h = h.split("]", 1)[0] + "]"
    else:
        h = h.split(":", 1)[0]
    h = h.strip(".").removeprefix("www.")
    return BRANDS_BY_HOST.get(h, SPORLOS)


def brand_for(request) -> Brand:
    """The brand for a Starlette request (falls back to Sporløs)."""
    return host_brand(request.headers.get("host"))


_CURRENT: ContextVar[Brand] = ContextVar("brand", default=SPORLOS)


def current() -> Brand:
    """The brand of the request (or background job) being handled."""
    return _CURRENT.get()


@contextlib.contextmanager
def use(brand: Brand):
    token = _CURRENT.set(brand)
    try:
        yield brand
    finally:
        _CURRENT.reset(token)


def by_slug(slug: str | None) -> Brand:
    """The brand stored on an account (tenants.brand). NULL means Sporløs."""
    return TRACKLESS if slug == TRACKLESS.slug else SPORLOS


def base_url(default: str) -> str:
    """Public address for links in the current brand. `default` is the instance's own
    (SPORLOS_DOMAIN) address, which only the Sporløs front uses."""
    brand = current()
    return default if brand is SPORLOS else f"https://{brand.domain}"
