"""Which VAT a Trackless sale gets, decided from the buyer's country, postcode and VAT number.

The policy is section 2 of the terms in app/legal_en.py. In short: Norway 25 %, a business
in the EU with a VAT number that VIES confirms gets the reverse charge, one without a number
pays the standard rate of its own country (reported through the One Stop Shop), a business in
the United Kingdom needs a VAT number, and every other country gets no VAT.

``decide`` is pure: no clock, no network. ``assess`` adds the VIES call around it.

Two rules hold everywhere in here:
  * only an explicit "yes" from VIES confirms a number. Slow, down or odd answers do not;
  * when a place has VAT rules of its own, the sale is refused with a reason. A person at
    the other end of an e-mail is better than an invoice with the wrong VAT.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote

import httpx

# The non-Union One Stop Shop registration is valid from this day. Before it there is no way
# to report VAT to the buyer's country, so a sale that needs it must be refused.
OSS_FROM = date(2027, 1, 1)

# Standard VAT rates in percent. Source: the European Commission's Taxes in Europe Database
# (TEDB, https://ec.europa.eu/taxation_customs/tedb/), read through its VAT retrieval service
# for 2026-12-23 and for 2027-01-01. Both days gave these rates. Rates change most often at
# the turn of a year or a half-year: read TEDB again then. A subscription keeps the rate it
# was sold with until someone changes it in Stripe.
RATES_CHECKED = date(2026, 12, 23)
EU_RATES = {
    "AT": Decimal("20"), "BE": Decimal("21"), "BG": Decimal("20"), "CY": Decimal("19"),
    "CZ": Decimal("21"), "DE": Decimal("19"), "DK": Decimal("25"), "EE": Decimal("24"),
    "ES": Decimal("21"), "FI": Decimal("25.5"), "FR": Decimal("20"), "GR": Decimal("24"),
    "HR": Decimal("25"), "HU": Decimal("27"), "IE": Decimal("23"), "IT": Decimal("22"),
    "LT": Decimal("21"), "LU": Decimal("17"), "LV": Decimal("21"), "MT": Decimal("18"),
    "NL": Decimal("21"), "PL": Decimal("23"), "PT": Decimal("23"), "RO": Decimal("21"),
    "SE": Decimal("25"), "SI": Decimal("22"), "SK": Decimal("23"),
}
NORWAY_RATE = Decimal("25")

# Places with their own ISO code that belong to a VAT country on paper but not in practice.
# https://taxation-customs.ec.europa.eu/taxation/vat/vat-directive/how-does-vat-work/territorial-scope_en
_TERRITORIES = frozenset({
    "AX",                                      # Aland: Finland, outside the EU VAT area
    "MC",                                      # Monaco: treated as France
    "GP", "MQ", "RE", "GF", "YT", "MF", "BL",  # French overseas
    "IM",                                      # Isle of Man: treated as the United Kingdom
    "SJ",                                      # Svalbard: Norway, outside the Norwegian VAT area
})
# Trade with these is restricted by sanctions, so no automatic sale.
_RESTRICTED = frozenset({"BY", "CU", "IR", "KP", "RU", "SY"})

# Postcodes of areas outside the EU VAT area, although the address is in a member state.
_OUTSIDE_VAT_AREA = {
    "DE": r"27498|78266",                      # Heligoland, Buesingen
    "DK": r"39\d\d",                           # Greenland
    "ES": r"(35|38|51|52)\d{3}",               # Canary Islands, Ceuta, Melilla
    "FI": r"22\d{3}",                          # Aland
    "FR": r"97\d{3}|98\d{3}",                  # overseas, Monaco
    "GR": r"6308[67]",                         # Mount Athos
    "IT": r"23041|22061|4789\d",               # Livigno, Campione d'Italia, San Marino
    "NO": r"917\d|8099",                       # Svalbard, Jan Mayen: outside the Norwegian VAT area
}
# Until 2018 Livigno (with Trepalle) had 23030, which Chiuro, Valdisotto, Valfurva and other towns
# still have. Campione d'Italia shared 22060 with Cabiate, Cucciago and others before it got 22061.
# Old registers still give the old codes, so for those two the city decides.
# The other codes above were gone through on 2026-12-23: each belongs to the area alone.
_OUTSIDE_BY_CITY = {("IT", "22060"): r"campione", ("IT", "23030"): r"livigno|trepalle"}
# Postcodes in the EU VAT area with a standard rate of their own. The reverse charge is the
# same there, but without a VAT number the national rate would be wrong.
_OWN_RATE = {
    "AT": r"6691|699[123]",                    # Jungholz, Mittelberg
    "GR": r"(81|82|83|85)\d{3}|68002",         # Aegean islands
    "PT": r"9\d{3}(\d{3})?",                   # Madeira, Azores
}
# How a postcode looks, spaces, dashes and a country prefix removed. Only checked where the
# digits decide something, or where a wrong one is easy to spot.
_POSTCODES = {
    "AT": r"\d{4}", "BE": r"\d{4}", "BG": r"\d{4}", "CY": r"\d{4}", "CZ": r"\d{5}", "DE": r"\d{5}",
    "DK": r"\d{4}", "EE": r"\d{5}", "ES": r"\d{5}", "FI": r"\d{5}", "FR": r"\d{5}", "GR": r"\d{5}",
    "HR": r"\d{5}", "HU": r"\d{4}", "IT": r"\d{5}", "LT": r"\d{5}", "LU": r"\d{4}", "LV": r"\d{4}",
    "MT": r"[A-Z]{3}\d{2,4}", "NL": r"\d{4}[A-Z]{2}", "NO": r"\d{4}", "PL": r"\d{5}",
    "PT": r"\d{4}(\d{3})?", "RO": r"\d{6}", "SE": r"\d{5}", "SI": r"\d{4}", "SK": r"\d{5}",
    "GB": r"[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}",
}

# What follows the country prefix in an EU VAT number. Greece uses EL, not its ISO code.
_VAT_FORMATS = {
    "AT": r"U\d{8}", "BE": r"[01]\d{9}", "BG": r"\d{9,10}", "CY": r"\d{8}[A-Z]", "CZ": r"\d{8,10}",
    "DE": r"\d{9}", "DK": r"\d{8}", "EE": r"\d{9}", "EL": r"\d{9}", "ES": r"[A-Z]\d{7}[A-Z\d]|\d{8}[A-Z]",
    "FI": r"\d{8}", "FR": r"[A-HJ-NP-Z\d]{2}\d{9}", "HR": r"\d{11}", "HU": r"\d{8}",
    "IE": r"\d{7}[A-W][A-I]?|\d[A-Z+*]\d{5}[A-W]", "IT": r"\d{11}", "LT": r"\d{9}|\d{12}",
    "LU": r"\d{8}", "LV": r"\d{11}", "MT": r"\d{8}", "NL": r"[A-Z\d+*]{10}\d{2}", "PL": r"\d{10}",
    "PT": r"\d{9}", "RO": r"[1-9]\d{1,9}", "SE": r"\d{10}01", "SI": r"\d{8}", "SK": r"\d{10}",
}

_COUNTRY_LIST = """
AF Afghanistan|AX Aland Islands|AL Albania|DZ Algeria|AS American Samoa|AD Andorra|AO Angola|AI Anguilla|
AG Antigua and Barbuda|AR Argentina|AM Armenia|AW Aruba|AU Australia|AT Austria|AZ Azerbaijan|BS Bahamas|
BH Bahrain|BD Bangladesh|BB Barbados|BY Belarus|BE Belgium|BZ Belize|BJ Benin|BM Bermuda|BT Bhutan|BO Bolivia|
BQ Bonaire, Sint Eustatius and Saba|BA Bosnia and Herzegovina|BW Botswana|BR Brazil|VG British Virgin Islands|
BN Brunei|BG Bulgaria|BF Burkina Faso|BI Burundi|KH Cambodia|CM Cameroon|CA Canada|CV Cape Verde|
KY Cayman Islands|CF Central African Republic|TD Chad|CL Chile|CN China|CO Colombia|KM Comoros|CG Congo|
CD Congo, Democratic Republic|CK Cook Islands|CR Costa Rica|CI Ivory Coast|HR Croatia|CU Cuba|CW Curacao|
CY Cyprus|CZ Czechia|DK Denmark|DJ Djibouti|DM Dominica|DO Dominican Republic|EC Ecuador|EG Egypt|
SV El Salvador|GQ Equatorial Guinea|ER Eritrea|EE Estonia|SZ Eswatini|ET Ethiopia|FK Falkland Islands|
FO Faroe Islands|FJ Fiji|FI Finland|FR France|GF French Guiana|PF French Polynesia|GA Gabon|GM Gambia|
GE Georgia|DE Germany|GH Ghana|GI Gibraltar|GR Greece|GL Greenland|GD Grenada|GP Guadeloupe|GU Guam|
GT Guatemala|GG Guernsey|GN Guinea|GW Guinea-Bissau|GY Guyana|HT Haiti|HN Honduras|HK Hong Kong|HU Hungary|
IS Iceland|IN India|ID Indonesia|IR Iran|IQ Iraq|IE Ireland|IM Isle of Man|IL Israel|IT Italy|JM Jamaica|
JP Japan|JE Jersey|JO Jordan|KZ Kazakhstan|KE Kenya|KI Kiribati|KW Kuwait|KG Kyrgyzstan|LA Laos|LV Latvia|
LB Lebanon|LS Lesotho|LR Liberia|LY Libya|LI Liechtenstein|LT Lithuania|LU Luxembourg|MO Macao|MG Madagascar|
MW Malawi|MY Malaysia|MV Maldives|ML Mali|MT Malta|MH Marshall Islands|MQ Martinique|MR Mauritania|MU Mauritius|
YT Mayotte|MX Mexico|FM Micronesia|MD Moldova|MC Monaco|MN Mongolia|ME Montenegro|MS Montserrat|MA Morocco|
MZ Mozambique|MM Myanmar|NA Namibia|NR Nauru|NP Nepal|NL Netherlands|NC New Caledonia|NZ New Zealand|
NI Nicaragua|NE Niger|NG Nigeria|NU Niue|KP North Korea|MK North Macedonia|MP Northern Mariana Islands|NO Norway|
OM Oman|PK Pakistan|PW Palau|PS Palestine|PA Panama|PG Papua New Guinea|PY Paraguay|PE Peru|PH Philippines|
PL Poland|PT Portugal|PR Puerto Rico|QA Qatar|RE Reunion|RO Romania|RU Russia|RW Rwanda|BL Saint Barthelemy|
SH Saint Helena|KN Saint Kitts and Nevis|LC Saint Lucia|MF Saint Martin|PM Saint Pierre and Miquelon|
VC Saint Vincent and the Grenadines|WS Samoa|SM San Marino|ST Sao Tome and Principe|SA Saudi Arabia|SN Senegal|
RS Serbia|SC Seychelles|SL Sierra Leone|SG Singapore|SX Sint Maarten|SK Slovakia|SI Slovenia|SB Solomon Islands|
SO Somalia|ZA South Africa|KR South Korea|SS South Sudan|ES Spain|LK Sri Lanka|SD Sudan|SR Suriname|
SJ Svalbard and Jan Mayen|SE Sweden|CH Switzerland|SY Syria|TW Taiwan|TJ Tajikistan|TZ Tanzania|TH Thailand|
TL Timor-Leste|TG Togo|TK Tokelau|TO Tonga|TT Trinidad and Tobago|TN Tunisia|TR Turkey|TM Turkmenistan|
TC Turks and Caicos Islands|TV Tuvalu|UG Uganda|UA Ukraine|AE United Arab Emirates|GB United Kingdom|
US United States|VI United States Virgin Islands|UY Uruguay|UZ Uzbekistan|VU Vanuatu|VA Vatican City|VE Venezuela|
VN Vietnam|WF Wallis and Futuna|YE Yemen|ZM Zambia|ZW Zimbabwe
"""
COUNTRIES = {c.strip()[:2]: c.strip()[3:] for c in _COUNTRY_LIST.replace("\n", "").split("|")}

# ── kinds of outcome ──────────────────────────────────────────────────────────
NORWAY = "norway"            # the krone checkout, 25 % Norwegian VAT
REVERSE = "reverse"          # EU business with a confirmed number: 0 %, the buyer reports
OSS = "oss"                  # EU buyer without a number: the rate of the buyer's country
UK = "uk"                    # United Kingdom with a VAT number: no VAT from us
OUTSIDE = "outside"          # every other country: no VAT
REFUSED = "refused"          # no sale, see Decision.reason

# answers from check_vies
CONFIRMED, UNKNOWN_NUMBER, NO_ANSWER = "confirmed", "unknown_number", "no_answer"


@dataclass(frozen=True)
class Decision:
    kind: str
    country: str = ""
    rate: Decimal = Decimal(0)
    vat_id: str = ""           # normalised, with prefix. Only when it belongs on the invoice.
    reason: str = ""           # why the sale is refused
    registered_name: str = ""  # what VIES calls the holder of the number, when it says
    rate_without_number: Decimal | None = None  # what the buyer can pay instead, if allowed

    @property
    def ok(self) -> bool:
        return self.kind != REFUSED

    def vat(self, net: int) -> int:
        """VAT on an amount in cents, half a cent rounded up."""
        return int((net * self.rate / 100).quantize(Decimal(1), ROUND_HALF_UP))

    def total(self, net: int) -> int:
        return net + self.vat(net)


@dataclass(frozen=True)
class VatId:
    prefix: str    # EL for Greece, GB, XI, NO, or an EU country code
    number: str

    @property
    def text(self) -> str:
        return self.prefix + self.number

    @property
    def country(self) -> str:
        """ISO code of the country that issued it. Northern Ireland is the United Kingdom."""
        return {"EL": "GR", "XI": "GB"}.get(self.prefix, self.prefix)


@dataclass(frozen=True)
class ViesAnswer:
    status: str
    name: str = ""


def today() -> date:
    """The date in UTC. It is the last one of the three (Oslo, the buyer, us) to reach 2027."""
    return datetime.now(timezone.utc).date()


# ── numbers ───────────────────────────────────────────────────────────────────
def _gb_number_ok(number: str) -> bool:
    """Format and check digits of a UK number: 9 digits, or 12 with a branch number. HMRC has
    used two check sums, 97 and 97 with 55 added. This says that the number is well formed,
    not that it exists or that it belongs to the buyer."""
    if not re.fullmatch(r"\d{9}(\d{3})?", number) or number.startswith("0000000"):
        return False
    s = sum(int(d) * w for d, w in zip(number[:7], range(8, 1, -1))) + int(number[7:9])
    return s % 97 == 0 or (s + 55) % 97 == 0


def _no_number_ok(number: str) -> bool:
    """A Norwegian organisation number: 9 digits with a modulus 11 check digit."""
    if not re.fullmatch(r"\d{9}", number):
        return False
    s = sum(int(d) * w for d, w in zip(number, (3, 2, 7, 6, 5, 4, 3, 2, 1)))
    return s % 11 == 0


def parse_vat_id(raw: str, country: str) -> VatId | None:
    """Reads a number the way people write it, with or without the country prefix. None when
    it cannot be a VAT number from Norway, the EU or the United Kingdom."""
    s = re.sub(r"[\s.\-/]", "", raw or "").upper()
    if country == "NO":
        m = re.fullmatch(r"(?:NO)?(\d{9})(?:MVA)?", s)
        return VatId("NO", m[1]) if m and _no_number_ok(m[1]) else None
    prefix, rest = s[:2], s[2:]
    if prefix == "GR":
        prefix = "EL"
    if prefix in ("GB", "XI") and _gb_number_ok(rest):
        return VatId(prefix, rest)
    own = "EL" if country == "GR" else country
    if prefix == own and own in _VAT_FORMATS and re.fullmatch(_VAT_FORMATS[own], rest):
        return VatId(own, rest)
    # Before the numbers without a prefix: a French one may start with two letters, so
    # «DE811569869» from a buyer in France would otherwise read as French.
    if prefix in _VAT_FORMATS and re.fullmatch(_VAT_FORMATS[prefix], rest):
        return VatId(prefix, rest)
    if own in _VAT_FORMATS and re.fullmatch(_VAT_FORMATS[own], s):
        return VatId(own, s)
    if country == "GB" and _gb_number_ok(s):
        return VatId("GB", s)
    return None


def _postcode(raw: str, country: str) -> str:
    s = re.sub(r"[^A-Z\d]", "", (raw or "").upper())
    pattern = _POSTCODES.get(country)
    if pattern and pattern.startswith(r"\d"):  # «D-10115», «FI-22100», «LV-1010»
        s = re.sub(r"^[A-Z]{1,2}(?=\d)", "", s)
    return s


# ── the decision ──────────────────────────────────────────────────────────────
def decide(country: str, postcode: str, raw_vat_id: str, on: date,
           vies: ViesAnswer | None = None, city: str = "") -> Decision:
    """The VAT on a sale to this buyer on this day.

    `vies` is the answer for an EU number. Without one, a number counts as not answered, so
    leaving the check out can never give a sale without VAT."""
    def no(reason: str, **kw) -> Decision:
        return Decision(REFUSED, country, reason=reason, **kw)

    if country not in COUNTRIES:
        return no("country")
    if country in _RESTRICTED:
        return no("restricted")
    if country in _TERRITORIES:
        return no("territory")
    code = _postcode(postcode, country)
    if country in _POSTCODES and not re.fullmatch(_POSTCODES[country], code):
        return no("postcode")
    outside = _OUTSIDE_BY_CITY.get((country, code))
    if re.fullmatch(_OUTSIDE_VAT_AREA.get(country, r"(?!)"), code) or (outside and re.search(outside, city.lower())):
        return no("territory")

    typed = bool(re.sub(r"[\s.\-/]", "", raw_vat_id or ""))
    number = parse_vat_id(raw_vat_id, country) if typed else None

    if country == "NO":
        if typed and not number:
            return no("norwegian_number")
        return Decision(NORWAY, country, NORWAY_RATE, f"{number.number}MVA" if number else "")
    if number and number.prefix == "XI" and country == "GB":
        return no("northern_ireland")
    if number and number.country != country:
        return no("other_country")
    if country == "GB":
        if not typed:
            return no("uk_needs_number")
        return Decision(UK, country, vat_id=number.text) if number else no("uk_number")
    if country not in EU_RATES:
        return Decision(OUTSIDE, country)

    own_rate = bool(re.fullmatch(_OWN_RATE.get(country, r"(?!)"), code))
    rate = EU_RATES[country] if on >= OSS_FROM and not own_rate else None
    if typed:
        if not number:
            return no("format", rate_without_number=rate)
        status = vies.status if vies else NO_ANSWER
        if status == CONFIRMED:
            return Decision(REVERSE, country, vat_id=number.text, registered_name=vies.name)
        return no("vies_invalid" if status == UNKNOWN_NUMBER else "vies_down", rate_without_number=rate)
    if own_rate:
        return no("territory")
    if rate is None:
        return no("oss_not_yet")
    return Decision(OSS, country, rate)


def assess(country: str, postcode: str, raw_vat_id: str, on: date | None = None,
           check: Callable[[VatId], ViesAnswer] | None = None, city: str = "") -> Decision:
    """`decide`, with VIES asked only when its answer would settle the sale."""
    on = on or today()
    d = decide(country, postcode, raw_vat_id, on, city=city)
    if d.reason != "vies_down":
        return d
    number = parse_vat_id(raw_vat_id, country)
    return decide(country, postcode, raw_vat_id, on, (check or check_vies)(number), city)


# ── VIES ──────────────────────────────────────────────────────────────────────
VIES_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{prefix}/vat/{number}"
VIES_TIMEOUT = 6.0
_VIES_KEEP = 600  # seconds: long enough to go from the summary to the payment
_vies_cache: dict[str, tuple[float, ViesAnswer]] = {}
_vies_lock = threading.Lock()


def read_vies(status_code: int, body, number: VatId) -> ViesAnswer:
    """VIES answers 200 with isValid false also when a member state did not reply, so the
    reason in userError decides, and the number in the answer must be the one we asked for."""
    if status_code != 200 or not isinstance(body, dict) or body.get("vatNumber") != number.number:
        return ViesAnswer(NO_ANSWER)
    valid, why = body.get("isValid"), body.get("userError")
    if valid is True and why == "VALID":
        name = " ".join(str(body.get("name") or "").split())
        return ViesAnswer(CONFIRMED, "" if set(name) <= {"-"} else name[:120])
    if valid is False and why == "INVALID":
        return ViesAnswer(UNKNOWN_NUMBER)
    return ViesAnswer(NO_ANSWER)


def check_vies(number: VatId) -> ViesAnswer:
    """Ask the European Commission about one number. A clear answer is kept for ten minutes."""
    now = time.monotonic()
    with _vies_lock:
        kept = _vies_cache.get(number.text)
        if kept and now - kept[0] < _VIES_KEEP:
            return kept[1]
    answer = ViesAnswer(NO_ANSWER)
    for wait in (0, 0.8):  # Germany often says «too many requests» once and answers the next time
        time.sleep(wait)
        try:
            r = httpx.get(VIES_URL.format(prefix=number.prefix, number=quote(number.number, safe="")),
                          headers={"Accept": "application/json"}, timeout=VIES_TIMEOUT)
            answer = read_vies(r.status_code, r.json(), number)
        except (httpx.HTTPError, ValueError):
            break  # not reachable or no JSON: do not make the buyer wait for a second timeout
        if answer.status != NO_ANSWER:
            break
    if answer.status != NO_ANSWER:
        with _vies_lock:
            if len(_vies_cache) > 1000:
                _vies_cache.clear()
            _vies_cache[number.text] = (now, answer)
    return answer


# ── the buyer ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Buyer:
    """What the buyer typed. The same values decide the VAT and go on the invoice."""
    company: str = ""
    address: str = ""
    postcode: str = ""
    city: str = ""
    region: str = ""
    country: str = ""
    vat_id: str = ""

    FIELDS = ("company", "address", "postcode", "city", "region", "country", "vat_id")

    @classmethod
    def read(cls, values) -> Buyer:
        """From a form or a stored dict. One line each, and no longer than an invoice allows."""
        got = {k: " ".join(str(values.get(k) or "").split())[:120] for k in cls.FIELDS}
        return cls(**{**got, "country": got["country"].upper()[:2]})

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    def without_number(self) -> Buyer:
        return replace(self, vat_id="")

    def missing(self) -> bool:
        return not (self.company and self.address and self.city and self.country)

    def assess(self) -> Decision:
        return assess(self.country, self.postcode, self.vat_id, city=self.city)
