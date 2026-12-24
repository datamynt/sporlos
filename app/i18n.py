"""UI copy per language: the catalog the brand front reads (see app/brand.py).

Keys are stable identifiers (``landing.hero.h1``); the values are the text as it
appears in the markup (HTML fragments are allowed and rendered as-is). Missing
keys or an unknown language fall back to Norwegian, so adding a new string in
the source language never breaks an existing front.

In here: the shared header and footer, page metadata and the Norwegian landing page. The
logged-in side (sign-up, login, dashboard, billing, mails) sits in app/i18n_app.py, both
languages next to each other, and is merged in below. The English landing copy sits with
its markup in app/landing.py. Legal and other public pages are Norwegian only.
"""

from __future__ import annotations

from datetime import date

from app import brand as brands
from app.i18n_app import TEXT as _APP_TEXT

DEFAULT_LANG = "no"

NO: dict[str, str] = {
    # ── head / meta ─────────────────────────────────────────────────────────
    "meta.title": "Sporløs — webanalyse uten cookie-banner",
    "meta.description": "Webanalyse uten cookies og uten samtykkebanner. Bygget og driftet i Norge.",
    "meta.ld_description": "Cookieløs, samtykkefri webanalyse bygget i Norge — uten cookie-banner, "
                          "uten IP-lagring, med data i Norge.",
    # ── header ──────────────────────────────────────────────────────────────
    "nav.aria": "Hovedmeny",
    "nav.menu": "Meny",
    "nav.demo": "Demo",
    "nav.pricing": "Priser",
    "nav.vs_ga": "Mot Google Analytics",
    "nav.blog": "Blogg",
    "nav.login": "Logg inn",
    "nav.try_free": "Prøv gratis",
    "nav.my_sites": "Mine nettsteder",
    "nav.logout": "Logg ut",
    "theme.toggle_title": "Bytt lyst/mørkt",
    "theme.toggle_label": "Bytt tema",
    # ── footer ──────────────────────────────────────────────────────────────
    "footer.tagline": "Webanalyse uten cookies og uten samtykkebanner. Bygget og driftet i Norge.",
    "footer.service_from": "En tjeneste fra",
    "footer.org_line": "Org.nr: 936 017 207<br>Maridalsveien 163, 0461 Oslo",
    "footer.product": "Produkt",
    "footer.resources": "Ressurser",
    "footer.contact": "Kontakt",
    "footer.legal": "Juridisk",
    "footer.link.demo": "Demo",
    "footer.link.pricing": "Priser",
    "footer.link.vs_ga": "Sporløs mot Google Analytics",
    "footer.link.integrations": "Integrasjoner",
    "footer.link.api": "API for utviklere",
    "footer.link.faq": "Spørsmål og svar",
    "footer.link.blog": "Blogg",
    "footer.link.status": "Driftsstatus ↗",
    "footer.link.source": "Åpen kildekode ↗",
    "footer.link.privacy": "Personvern",
    "footer.link.terms": "Salgsbetingelser",
    "footer.link.dpa": "Databehandleravtale",
    "footer.copyright": "© {year} Sporløs – en tjeneste fra Datamynt AS (org.nr 936 017 207)",
    "footer.part_of": "En del av",
    "footer.part_of_aria": "En del av Datamynt",
    # ── landing: hero ───────────────────────────────────────────────────────
    "landing.hero.tag": "Norsk · cookieløs · samtykkefri",
    "landing.hero.h1": "Webanalyse uten cookie&#8209;banner.",
    "landing.hero.lede": "Sporløs måler nettstedet ditt uten cookies og uten å lagre IP-adresser. "
                         "Tallene i boksen er ekte: sporlos.no, målt med Sporløs.",
    "landing.hero.cta_trial": "Prøv gratis i 30 dager",
    "landing.hero.compare": "Sammenlign med Google Analytics →",
    "landing.hero.fine": "Uten kort · åpen kildekode",
    "landing.live.aria": "Sporløs-tall for sporlos.no",
    "landing.live.visitors_title": "Summen av unike besøkende per dag. Vi følger ingen på tvers av dager.",
    "landing.live.visitors": "unike besøkende",
    "landing.live.bounce": "fluktfrekvens",
    "landing.live.pageviews": "sidevisninger",
    "landing.live.today": "i dag",
    "landing.live.open_dashboard": "Hele dashbordet →",
    "landing.live.last_prefix": "siste ",
    "landing.live.last_suffix": " dager",
    # ── landing: why ────────────────────────────────────────────────────────
    "landing.why.kicker": "Hvorfor",
    "landing.why.h2": "Hvorfor slipper du banner?",
    "landing.why.intro": "Samtykkekravet utløses av det som skjer på besøkerens enhet. Sporløs rører den aldri.",
    "landing.why.li1": "Setter aldri cookies eller lagrer noe i nettleseren",
    "landing.why.li2": "Lagrer aldri IP-adresser. IP-en brukes bare til en hash med et salt som byttes hver natt",
    "landing.why.li3": "Ingen fingeravtrykk. Ingen kobling på tvers av dager eller nettsteder",
    "landing.law.head_l": "Ekomloven · § 3-15",
    "landing.law.head_r": "i kraft 2025",
    "landing.law.quote": "Samtykke kreves for å <mark>lagre eller lese</mark> opplysninger i brukerens "
                         "kommunikasjonsutstyr.",
    "landing.law.source": "Fri gjengivelse — les hele bestemmelsen på lovdata.no",
    "landing.law.dom": "Sporløs gjør ingen av delene.",
    "landing.law.dom_small": "Da gjelder ikke samtykkekravet i ekomloven.",
    # ── landing: features ───────────────────────────────────────────────────
    "landing.features.kicker": "Funksjoner",
    "landing.features.h2": "Dette får du",
    "landing.f1.h": "Hele bildet, ikke et utvalg",
    "landing.f1.p": "Uten banner måler du også dem som ville trykket «avvis». Bare de som har slått på "
                    "Do Not Track eller Global Privacy Control, telles ikke. Tallene blir mer riktige enn "
                    "med GA, ikke mindre.",
    "landing.f2.h": "Mål, trakter og kampanjer",
    "landing.f2.p": "Egne hendelser, konverteringsrate, trakter med frafall per steg og UTM-kampanjer.",
    "landing.f3.h": "Data i Norge",
    "landing.f3.p": 'Driftet på vår egen server i Oslo. Sporingsskriptet er '
                    '<a href="https://github.com/datamynt/sporlos-tracker">åpen kildekode</a>, så du kan sjekke selv.',
    "landing.f4.h": "Lite skript",
    "landing.f4.p": "Sporingsskriptet er rundt 1 kB komprimert, omtrent en nittidel av Google Analytics.",
    "landing.f5.h": "Inngang, utgang og stier",
    "landing.f5.p": "Hvor folk lander, hvor de forlater nettstedet og hvordan de beveger seg. Bare summer, "
                    "aldri enkeltpersoner.",
    "landing.f6.h": "Verifiserbare tall",
    "landing.f6.p": "Dagstallene forsegles i en uavhengig offentlig logg, så de ikke kan endres i ettertid. "
                    "Med i alle planer.",
    # ── landing: install ────────────────────────────────────────────────────
    "landing.install.kicker": "Installasjon",
    "landing.install.h2": "Én linje, ferdig",
    "landing.install.p": "Lim inn før <code>&lt;/head&gt;</code>. Det er hele installasjonen. Ingen cookies å "
                         "konfigurere, ingen banner å sette opp. Du får din egen nettsted-ID når du registrerer deg.",
    "landing.install.guides": 'Bruker du WordPress, Shopify, Wix eller lignende? '
                              '<a href="/integrasjoner">Se veiledningene →</a>',
    # ── landing: prices ─────────────────────────────────────────────────────
    "landing.price.kicker": "Priser",
    "landing.price.h2": "Forutsigbare priser",
    "landing.price.p": "Prisen styres av antall sidevisninger per måned. Priser eks. mva, med totalpris inkl. "
                       "mva under. Bedrifter kan betale årlig mot faktura og få to måneder gratis.",
    "landing.plan.liten": "Liten",
    "landing.plan.vekst": "Vekst",
    "landing.plan.pro": "Pro",
    "landing.plan.byra": "Byrå",
    "landing.plan.liten_what": "10 000 visninger<br>1 nettsted",
    "landing.plan.vekst_what": "100 000 visninger<br>10 nettsteder",
    "landing.plan.pro_what": "1 mill. visninger<br>15 nettsteder",
    "landing.plan.byra_what": "fra 25 nettsteder<br>pris etter avtale",
    "landing.plan.per_month": "/mnd",
    "landing.plan.currency": "kr",
    "landing.plan.incl_vat": " kr inkl. mva",
    "landing.plan.from": "fra ",
    "landing.plan.choose": "Velg {name}",
    "landing.plan.contact": "Ta kontakt",
    "landing.plan.contact_subject": "Byrå-avtale",
    "landing.price.loft_b": "Vi slutter aldri å måle, og du får aldri en overraskelsesregning.",
    "landing.price.loft_small": "Over grensen? Du får et varsel og velger selv om du vil oppgradere.",
    "landing.price.fine": 'Alle planer har alle funksjoner, også forseglede, verifiserbare tall. '
                          'Planene skiller seg bare på antall sidevisninger og nettsteder.',
    "landing.price.selfhost": 'Uten kort. Vil du drifte selv? Sporløs er '
                              '<a href="https://github.com/datamynt/sporlos">åpen kildekode (AGPL)</a> og kan '
                              'kjøres på egen server. Store virksomheter og kommuner: '
                              '<a href="mailto:{email}">ta kontakt</a>.',
    "landing.price.login": '<a href="/login">Har du konto? Logg inn</a>',
}

EN: dict[str, str] = {
    # ── head / meta ─────────────────────────────────────────────────────────
    "meta.title": "Trackless: web analytics that leaves no tracks",
    "meta.description": "See what people read, where they came from and what they bought. No cookies, and no IP addresses stored.",
    "meta.ld_description": "Cookie-free web analytics built in Norway. No stored IP addresses, "
                          "data in Norway.",
    # ── header ──────────────────────────────────────────────────────────────
    "nav.aria": "Main menu",
    "nav.menu": "Menu",
    "nav.product": "Product",
    "nav.privacy": "Privacy",
    "nav.pricing": "Pricing",
    "nav.login": "Log in",
    "nav.try_free": "Try free",
    "nav.my_sites": "My sites",
    "nav.logout": "Log out",
    "theme.toggle_title": "Switch light/dark",
    "theme.toggle_label": "Switch theme",
    # ── footer ──────────────────────────────────────────────────────────────
    "footer.tagline": "Web analytics without cookies. Built and operated in Norway.",
    "footer.service_from": "A service from",
    "footer.org_line": "Org. no.: 936 017 207<br>Maridalsveien 163, 0461 Oslo, Norway",
    "footer.product": "Product",
    "footer.resources": "Resources",
    "footer.contact": "Contact",
    "footer.legal": "Legal",
    "footer.link.pricing": "Pricing",
    "footer.link.faq": "Questions and answers",
    "footer.link.status": "Service status ↗",
    "footer.link.source": "Open source ↗",
    "footer.link.privacy": "Privacy",
    "footer.link.terms": "Terms",
    "footer.link.dpa": "Data processing agreement",
    "footer.copyright": "© {year} Trackless – a service by Datamynt AS (org. no. 936 017 207)",
    "footer.part_of": "Part of",
    "footer.part_of_aria": "Part of Datamynt",
}

NO.update({key: no for key, (no, _en) in _APP_TEXT.items()})
EN.update({key: en for key, (_no, en) in _APP_TEXT.items()})

CATALOGS: dict[str, dict[str, str]] = {"no": NO, "en": EN}


def t(lang: str, key: str, **kw) -> str:
    """Text for `key` in `lang` (falls back to Norwegian, then to the key itself)."""
    table = CATALOGS.get(lang) or NO
    s = table.get(key)
    if s is None:
        s = NO.get(key, key)
    return s.format(**kw) if kw else s


def has(lang: str, key: str) -> bool:
    return key in (CATALOGS.get(lang) or NO)


def T(key: str, **kw) -> str:
    """`t` in the language of the current brand (see app/brand.py)."""
    return t(brands.current().lang, key, **kw)


def english() -> bool:
    """True when the current brand speaks English: numbers and dates differ too."""
    return brands.current().lang == "en"


def TN(key: str, count, **kw) -> str:
    """`T(key)`, or `T(key + "_one")` on an English page when `count` is exactly one.
    Norwegian keeps the one form it has, so its text does not change."""
    if count == 1 and english():
        key += "_one"
    return T(key, **kw)


# ── English dates ─────────────────────────────────────────────────────────────
# Spelled out here: the server's locale must not decide what a customer reads.
EN_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December")
EN_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def en_date(v) -> str:
    """A date, datetime or "2026-10-30…" string as «30 Oct 2026» (else unchanged)."""
    try:
        d = date.fromisoformat(str(v)[:10])
    except ValueError:
        return str(v or "")
    return f"{d.day} {EN_MONTHS[d.month - 1][:3]} {d.year}"
