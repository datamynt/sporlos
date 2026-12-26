# Sporløs

> Webanalyse uten cookies, uten IP-lagring og uten samtykkebanner — bygget i Norge.
> Hosted på [sporlos.no](https://sporlos.no), eller kjør den selv (AGPL).
>
> **[Read this in English](#english)**. The international edition is called Trackless.

**[Live-demo med ekte tall →](https://sporlos.no/demo)**

## Hvorfor

Samtykkekravet i ekomloven § 3-15 utløses av det som lagres eller leses på
besøkerens enhet. Sporløs rører aldri enheten: ingen cookies, ingen
localStorage, ingen fingerprinting. IP-adressen brukes bare til en enveis-hash
med et salt som byttes og slettes hver natt, og lagres aldri — ingen kan kobles
på tvers av dager eller nettsteder. Dermed trengs verken banner eller samtykke,
og du måler også dem som ville trykket «avvis». Bare besøkende med Do Not Track
eller Global Privacy Control telles ikke.

Begrensningen er produktet: du får trafikk, kilder, geografi (bevisst capped
på fylkesnivå), enheter, mål, trakter og kampanjer — du får ikke sporing av
enkeltpersoner.

## Hva er i repoet

| Del | Beskrivelse |
|---|---|
| `app/` | Starlette-app: ingestion, dashbord, multi-tenant konto, betaling, API |
| `tracker/sporlos.js` | Sporingsscriptet (~1 kB) — også publisert som [datamynt/sporlos-tracker](https://github.com/datamynt/sporlos-tracker) (MIT) |
| `app/privacy.py` | Kjernen i samtykke-friheten: daglig-saltet enveis-hash, IP forkastes |
| `app/merkle.py` + `app/anchor.py` | «Verifiserbare tall»: dagstall forsegles med hash og forankres i en offentlig logg (BSV) — valgfritt, alt virker uten |
| `integrations/wordpress/` | [WordPress-pluginen](https://wordpress.org/plugins/sporlos-analytics/) |
| `integrations/mcp/` | MCP-server oppå Stats-API-et (for AI-verktøy) |
| `db/schema.sql` | Datamodellen (PostgreSQL; SQLite-speil for lokal kjøring) |

## Kjør lokalt

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python3 -m app.manage init                # SQLite, null oppsett
.venv/bin/python3 -m app.manage create-site "Test" eksempel.no
.venv/bin/uvicorn app.main:app                      # http://localhost:8000
```

`create-site` skriver ut koden som skal inn på nettstedet:

```html
<script async data-site="DIN_SITE_ID"
        data-api="https://analytics.dittdomene.no/api/event"
        src="https://analytics.dittdomene.no/sporlos.js"></script>
```

Kaller siden `sporlos()` selv (kjøp, egne hendelser), legger du denne linja over. Kall som
kommer før skriptet er lastet, blir da med og telles én gang:

```html
<script>window.sporlos=window.sporlos||function(){(window.sporlos.q=window.sporlos.q||[]).push(arguments)}</script>
```

Eldre kode med `defer` virker som før.

## Self-host (produksjon)

Full stack (PostgreSQL + app + Caddy med auto-HTTPS) i `docker-compose.prod.yml`
— se [DEPLOY.md](DEPLOY.md). Kort versjon:

```bash
cp .env.example .env   # fyll inn hemmeligheter
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml exec app python -m app.manage init
```

Betaling (Stripe/Vipps), e-post, KI-assistent og forsegling er alle gated på
miljøvariabler — tomt felt betyr at funksjonen er av, og alt annet virker.

Events from private source addresses (RFC1918, loopback, link-local, ULA) are dropped by
default: on a public install they are the operator's own network reaching the site through
hairpin NAT, not visitors. Running Sporløs on an intranet where all visitors have private
addresses? Set `SPORLOS_COUNT_PRIVATE_IPS=1` to count them.

Optional: `SPORLOS_IP_TRUNCATE=1` cuts the visitor's address to its /24 (IPv4) or /48 (IPv6)
before it goes into the daily visitor hash. Off by default; see DEPLOY.md for what it changes
and when to flip it.

## Personvern-prinsippene (ufravikelige)

1. **Aldri rå-IP eller cookie lagret.** Kun daglig-saltet enveis-hash.
   Dette er hele samtykke-fritaket — brytes det, er produktet ulovlig som GA.
2. **Geografi stopper på fylkesnivå.** By-nivå + lav trafikk = re-identifiserbart.
3. **Aggregater ut, aldri rådata.** API-et og dashbordet serverer kun tellinger. Eneste unntak er
   kundens egen eksport («Last ned alle data», bak innlogging eller signert lenke): kunden eier
   dataene sine og får de lagrede hendelsene (høyst 90 dager) uten besøks-hash.
4. **Kort lagring.** Hver hendelse lagres som egen rad (pseudonym, med dagens
   besøks-hash) og slettes etter 90 dager. Etter det finnes bare dagstall uten hash
   (totaler og fordelinger per side, kilde, land, enhet osv.), som beholdes så lenge
   kontoen finnes og slettes med den.

## Lisens

[AGPL-3.0](LICENSE). Sporingsscriptet er separat publisert under MIT.
«Sporløs» som navn og merke tilhører Datamynt AS — bygg gjerne på koden,
men ikke under vårt navn.

---

## English

Web analytics without cookies, built and hosted in Norway. The same code runs two sites:
Sporløs in Norwegian ([sporlos.no](https://sporlos.no)) and Trackless in English.

- **No cookies, no stored IP addresses, no fingerprinting.** Visitors are counted with a one-way
  hash of the IP address and user agent. The salt is replaced and deleted every night, so visits
  cannot be linked across days.
- **Short retention.** Single events are deleted after 90 days. Only daily totals without the hash
  are kept (per site, page, source, country, device and so on), for as long as the account exists.
- **Country and region, never city.**
- **Do Not Track and Global Privacy Control are respected.** Those visitors are not counted.
- **Consent.** Nothing is stored on the visitor's device. The rules on consent still differ between
  countries, so check what applies where your visitors are.
- **Verifiable numbers (optional).** Daily totals can be sealed with a hash in a public ledger, which
  shows if they are changed afterwards.

Run it locally:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python3 -m app.manage init                     # SQLite, no setup
.venv/bin/python3 -m app.manage create-site "Test" example.com
.venv/bin/uvicorn app.main:app                           # http://localhost:8000
```

`create-site` prints the code to paste into your site. For production (PostgreSQL, Caddy with
automatic HTTPS), see [DEPLOY.md](DEPLOY.md). Many code comments are still in Norwegian.

Licensed under [AGPL-3.0](LICENSE). The tracking script is published separately under MIT at
[datamynt/sporlos-tracker](https://github.com/datamynt/sporlos-tracker). The names Sporløs and
Trackless belong to Datamynt AS.
