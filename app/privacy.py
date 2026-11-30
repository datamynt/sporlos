"""Cookieløs, samtykke-fri besøkende-identifikasjon.

Dette er kjernen i hele personvern-løftet. Vi lagrer ALDRI rå-IP — kun en
enveis-hash som inkluderer en server-side hemmelighet og et salt som roterer
DAGLIG. Når dagen er omme er gårsdagens salt forkastet, så hashene kan verken
reverseres eller lenkes på tvers av dager. Det er dette som gjør at data ikke
er re-identifiserbar => ingen samtykke-banner trengs under GDPR/ePrivacy.

`site_id` inngår i hashen med vilje: samme besøkende på to ulike byrå-kunder
gir to ulike hasher (cross-site non-linkability), viktig for multi-tenant.

The daily salt is RANDOM and lives in the `daily_salts` table (store.daily_salt),
which deletes every row that is not today's. It used to be derived as
sha256(secret:date) — that value can be recomputed for any past date by whoever
holds the secret, so nothing was ever discarded and stored hashes stayed
testable ("was IP x here on day d?") for the whole retention window. The secret
is still mixed in as a pepper: a leaked database alone is not enough.
"""

from __future__ import annotations

import hashlib
import ipaddress


def _effective_salt(day_salt: str, secret: str) -> str:
    """Mix the day's random salt with the server-side secret (pepper).

    With `day_salt` set to the date string this equals the legacy derived salt,
    which store.daily_salt uses once, on the day of the switch, so that day's
    visitors are not counted twice.
    """
    return hashlib.sha256(f"{secret}:{day_salt}".encode()).hexdigest()


def visitor_hash(
    ip: str,
    user_agent: str,
    site_id: str,
    *,
    secret: str,
    day_salt: str,
) -> str:
    """Stabil-innen-dagen, ikke-reversibel besøkende-identifikator.

    Samme (ip, ua, site) gir samme hash gjennom hele dagen (slik at vi kan
    telle unike og sesjoner), men en helt ny hash neste dag.

    `day_salt` is required on purpose: there is no fallback that could quietly
    bring back a salt derivable from the secret.
    """
    if not day_salt:
        raise ValueError("visitor_hash requires the day's random salt")
    salt = _effective_salt(day_salt, secret)
    raw = f"{salt}|{ip}|{user_agent}|{site_id}"
    return hashlib.sha256(raw.encode()).hexdigest()


def truncate_ip(ip: str) -> str:
    """The network part of `ip`: IPv4 cut to its /24 (last octet zeroed), IPv6 to
    its /48. Used only for the value that goes into the visitor hash, and only when
    SPORLOS_IP_TRUNCATE is on (off by default).

    Why: the French regulator's (CNIL) July 2025 self-assessment tool for
    consent-exempt audience measurement lets the IP address be used for
    geolocation and then requires it to be pseudonymised by removing at least the
    last octet. It gives no figure for IPv6; /48 follows the common convention of
    Google Analytics and Matomo. Geolocation and the bot, datacenter and
    private-address checks still use the full address, in memory only.

    An IPv4-mapped IPv6 address (::ffff:a.b.c.d) is treated as the IPv4 inside it.
    Anything that is not an IP address (empty, garbage) is returned unchanged and
    never raises; the error is not logged either, since it would carry the input.
    """
    try:
        addr = ipaddress.ip_address(ip.strip())
    except (AttributeError, TypeError, ValueError):
        return ip
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if addr.version == 4:
        return str(ipaddress.IPv4Address(int(addr) & 0xFFFFFF00))
    # From the integer, so a zone id (fe80::1%eth0) is dropped as well.
    return str(ipaddress.IPv6Address(int(addr) >> 80 << 80))


def client_ip(headers: dict, fallback: str = "") -> str:
    """Hent klient-IP fra proxy-headere. Brukes KUN til hashing, lagres aldri.

    Only the RIGHTMOST X-Forwarded-For entry is trusted: it is the one our own proxy
    (Caddy, the only way in, the app binds 127.0.0.1) appended. Anything to its left
    is whatever the client sent and can be forged to dodge the signup/forgot/assist
    throttles or to pick a visitor hash. X-Real-IP is never set by Caddy, so a value
    there could only come from the client; it is ignored."""
    xff = headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[-1].strip()
    return fallback
