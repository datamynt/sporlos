"""UI copy per language: the catalog the brand front reads (see app/brand.py).

Keys are stable identifiers (``landing.hero.h1``); the values are the text as it
appears in the markup (HTML fragments are allowed and rendered as-is). Missing
keys or an unknown language fall back to Norwegian, so adding a new string in
the source language never breaks an existing front.

Only public copy is in here so far (the landing page and the shared header and
footer); dashboard and legal pages move over in follow-up PRs.
"""

from __future__ import annotations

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
    "landing.price.login": 'Har du konto? <a href="/login">Logg inn</a>',
}

EN: dict[str, str] = {
    # ── head / meta ─────────────────────────────────────────────────────────
    "meta.title": "Trackless — web analytics without a cookie banner",
    "meta.description": "Cookie-free web analytics with no cookie banner. Built and operated in Norway.",
    "meta.ld_description": "Cookie-free web analytics built in Norway — no cookie banner, no IP storage, "
                          "data in Norway.",
    # ── header ──────────────────────────────────────────────────────────────
    "nav.aria": "Main menu",
    "nav.menu": "Menu",
    "nav.demo": "Demo",
    "nav.pricing": "Pricing",
    "nav.vs_ga": "vs Google Analytics",
    "nav.blog": "Blog",
    "nav.login": "Log in",
    "nav.try_free": "Try free",
    "nav.my_sites": "My sites",
    "nav.logout": "Log out",
    "theme.toggle_title": "Switch light/dark",
    "theme.toggle_label": "Switch theme",
    # ── footer ──────────────────────────────────────────────────────────────
    "footer.tagline": "Web analytics without cookies and without a cookie banner. Built and operated in Norway.",
    "footer.service_from": "A service from",
    "footer.org_line": "Org. no.: 936 017 207<br>Maridalsveien 163, 0461 Oslo, Norway",
    "footer.product": "Product",
    "footer.resources": "Resources",
    "footer.contact": "Contact",
    "footer.legal": "Legal",
    "footer.link.demo": "Demo",
    "footer.link.pricing": "Pricing",
    "footer.link.vs_ga": "Trackless vs Google Analytics",
    "footer.link.integrations": "Integrations",
    "footer.link.api": "Developer API",
    "footer.link.faq": "Questions and answers",
    "footer.link.blog": "Blog",
    "footer.link.status": "Service status ↗",
    "footer.link.source": "Open source ↗",
    "footer.link.privacy": "Privacy",
    "footer.link.terms": "Terms of sale",
    "footer.link.dpa": "Data processing agreement",
    "footer.copyright": "© {year} Trackless – a service by Datamynt AS (org. no. 936 017 207)",
    "footer.part_of": "Part of",
    "footer.part_of_aria": "Part of Datamynt",
    # ── landing: hero ───────────────────────────────────────────────────────
    "landing.hero.tag": "Cookieless · no banner · built in Norway",
    "landing.hero.h1": "Web analytics without the cookie&#8209;banner.",
    "landing.hero.lede": "Trackless measures your website without cookies and without storing IP addresses. "
                         "The numbers in the box are live: our own site sporlos.no, measured with Trackless.",
    "landing.hero.cta_trial": "Try free for 30 days",
    "landing.hero.compare": "Compare with Google Analytics →",
    "landing.hero.fine": "No card · open source",
    "landing.live.aria": "Trackless numbers for sporlos.no",
    "landing.live.visitors_title": "Unique visitors summed per day. We do not follow anyone across days.",
    "landing.live.visitors": "unique visitors",
    "landing.live.bounce": "bounce rate",
    "landing.live.pageviews": "page views",
    "landing.live.today": "today",
    "landing.live.open_dashboard": "The full dashboard →",
    "landing.live.last_prefix": "last ",
    "landing.live.last_suffix": " days",
    # ── landing: why ────────────────────────────────────────────────────────
    "landing.why.kicker": "Why",
    "landing.why.h2": "Why is there no banner?",
    "landing.why.intro": "Consent rules are triggered by what happens on the visitor's device. "
                         "Trackless never touches it.",
    "landing.why.li1": "Never sets cookies or stores anything in the browser",
    "landing.why.li2": "Never stores IP addresses. The IP is used only for a one-way hash with a salt "
                       "that is replaced every night",
    "landing.why.li3": "No fingerprinting. Nothing linked across days or sites",
    "landing.law.head_l": "Ekomloven (NO) · § 3-15",
    "landing.law.head_r": "in force 2025",
    "landing.law.quote": "Consent is required to <mark>store or read</mark> information in the user's "
                         "communications equipment.",
    "landing.law.source": "Free rendering — read the full provision at lovdata.no",
    "landing.law.dom": "Trackless does neither.",
    "landing.law.dom_small": "Consent rules differ by country — check local guidance for your market.",
    # ── landing: features ───────────────────────────────────────────────────
    "landing.features.kicker": "Features",
    "landing.features.h2": "What you get",
    "landing.f1.h": "The whole picture, not a sample",
    "landing.f1.p": "With no banner you also count the people who would click “Reject”. Only visitors "
                    "with Do Not Track or Global Privacy Control are left out. The numbers become more "
                    "accurate than with GA, not less.",
    "landing.f2.h": "Goals, funnels and campaigns",
    "landing.f2.p": "Custom events, conversion rate, funnels with drop-off per step and UTM campaigns.",
    "landing.f3.h": "Data in Norway",
    "landing.f3.p": 'Run on our own server in Oslo. The tracking script is '
                    '<a href="https://github.com/datamynt/sporlos-tracker">open source</a>, so you can check for yourself.',
    "landing.f4.h": "A tiny script",
    "landing.f4.p": "The tracking script is about 1 kB compressed — roughly one ninetieth the size of "
                    "Google Analytics.",
    "landing.f5.h": "Entry, exit and paths",
    "landing.f5.p": "Where people land, where they leave the site and how they move. Sums only, never "
                    "individuals.",
    "landing.f6.h": "Verifiable numbers",
    "landing.f6.p": "Daily totals are sealed in an independent public log so they cannot be changed "
                    "afterwards. Included in every plan.",
    # ── landing: install ────────────────────────────────────────────────────
    "landing.install.kicker": "Installation",
    "landing.install.h2": "One line, done",
    "landing.install.p": "Paste it before <code>&lt;/head&gt;</code>. That is the whole installation. No "
                         "cookies to configure, no banner to set up. You get your own site ID when you sign up.",
    "landing.install.guides": 'Using WordPress, Shopify, Wix or similar? '
                              '<a href="/integrasjoner">See the guides →</a>',
    # ── landing: prices ─────────────────────────────────────────────────────
    "landing.price.kicker": "Pricing",
    "landing.price.h2": "Predictable pricing",
    "landing.price.p": "The price follows the number of page views per month. Prices exclude VAT; the total "
                       "including VAT is shown below. Businesses can pay annually by invoice and get two "
                       "months free.",
    "landing.plan.liten": "Small",
    "landing.plan.vekst": "Growth",
    "landing.plan.pro": "Pro",
    "landing.plan.byra": "Agency",
    "landing.plan.liten_what": "10,000 page views<br>1 site",
    "landing.plan.vekst_what": "100,000 page views<br>10 sites",
    "landing.plan.pro_what": "1M page views<br>15 sites",
    "landing.plan.byra_what": "from 25 sites<br>price by agreement",
    "landing.plan.per_month": "/mo",
    "landing.plan.currency": "NOK",
    "landing.plan.incl_vat": " NOK incl. VAT",
    "landing.plan.from": "from ",
    "landing.plan.choose": "Choose {name}",
    "landing.plan.contact": "Contact us",
    "landing.plan.contact_subject": "Agency plan",
    "landing.price.loft_b": "We never stop measuring, and you never get a surprise bill.",
    "landing.price.loft_small": "Over the limit? You get a warning and choose whether to upgrade.",
    "landing.price.fine": "Every plan includes every feature, including sealed, verifiable numbers. "
                          "Plans differ only in page views and number of sites.",
    "landing.price.selfhost": 'No card. Want to self-host? Trackless is '
                              '<a href="https://github.com/datamynt/sporlos">open source (AGPL)</a> and runs '
                              'on your own server. Larger organisations and public bodies: '
                              '<a href="mailto:{email}">get in touch</a>.',
    "landing.price.login": 'Already have an account? <a href="/login">Log in</a>',
}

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
