# Webanalyse uten cookie-banner — og uten å bryte norsk lov

> **Sporløs er bygget for å falle utenfor samtykkekravet i ekomloven § 3-15:
> vi lagrer og leser ingenting på besøkerens enhet, og vi samler så lite om besøket som mulig.**
> Derfor trenger nettstedet ditt verken cookie-banner eller samtykke for å bruke oss.

_Versjon 3 (04.01.2027) — produktmateriale, ikke juridisk rådgivning._

---

## Hvorfor de fleste analyseverktøy krever banner

Fra **1. januar 2025** gjelder nye **ekomloven § 3-15** — Norges gjennomføring av ePrivacy-reglene.
Den sier, kort fortalt:

> Det er ikke tillatt å **lagre** eller å skaffe seg **tilgang til opplysninger i sluttbrukerens
> kommunikasjonsutstyr** uten at brukeren har samtykket.
> — Datatilsynet, om informasjonskapsler og sporingsteknologier

To ting er verdt å merke seg:

1. **§ 3-15 er strengere enn GDPR.** Der GDPR åpner for flere behandlingsgrunnlag, krever § 3-15
   i praksis *samtykke* for lagring/tilgang på enheten.
2. **Hindringen handler om enheten — ikke om analyse.** Det er selve det å skrive til eller lese fra
   besøkerens nettleser (cookies, localStorage, fingerprinting) som utløser samtykkekravet.

Google Analytics og de fleste andre verktøy setter cookies / lagrer identifikatorer på enheten →
de utløser § 3-15 → de krever cookie-banner og aktivt samtykke.

> ⚠️ **«Strengt nødvendig»-unntaket hjelper ikke.** § 3-15 har et unntak for lagring som er strengt
> nødvendig for å levere tjenesten brukeren ba om. Nkom er tydelig på at dette **ikke** dekker
> statistikk/publikumsmåling. Et analyseverktøy kan altså ikke lene seg på dette unntaket — det må
> rett og slett la være å lagre på enheten.

---

## Hvordan Sporløs er bygget for å unngå hele kravet

Sporløs utløser ikke § 3-15, fordi vi rett og slett **ikke rører enheten**:

| Sporløs gjør **ikke** | Konsekvens |
|---|---|
| Setter ingen cookies | Ingenting lagres i nettleseren |
| Bruker ingen localStorage / device-identifikatorer | Ingen «tilgang til opplysninger på utstyret» |
| Lagrer aldri IP-adresse | IP brukes bare til en enveis-hash og til land/fylke, og lagres aldri |
| Bruker ingen fingerprinting | Besøkende kan ikke gjenkjennes på tvers av dager |

I stedet teller vi unike besøkende med en **enveis-hash** av IP-adresse og nettleser, laget med et
salt som byttes og slettes hver natt. Hashen kan ikke reverseres til en IP-adresse, og besøk kan ikke
kobles på tvers av dager eller nettsteder.

Hver sidevisning lagres som en egen rad i 90 dager: side, kilde, land og fylke, enhetstype, nettleser,
operativsystem, eventuelle UTM-kampanjeverdier, dagens besøks-hash og, ved kjøp, beløp, produktnavn og
betalingsmåte. Etter 90 dager slettes radene. Da er bare dagstall igjen, uten besøkskoden: summer
per dag for nettstedet og per side, kilde, kampanje, land og fylke, enhet, nettleser, operativsystem,
hendelse og kjøp. Dagstallene beholdes så lenge kontoen finnes, og slettes med den. Radene med
besøks-hash er pseudonyme opplysninger, holdt så få og så kortvarige som mulig. Derfor har vi også en databehandleravtale.

**Følgene for deg som kunde:**
- ✅ **Ingen cookie-banner** nødvendig for analysen
- ✅ **Ingen samtykke** å innhente
- ✅ Data du faktisk får se, helt fra første sidevisning (ingen «consent-tap»)

---

## Trenger du en personvernkonsekvensvurdering (DPIA)?

En DPIA er bare **påkrevd når en behandling sannsynligvis medfører høy risiko** for de registrerte
(GDPR art. 35). Cookieløs analyse med få, pseudonyme opplysninger og uten profilering treffer få eller
ingen av de høy-risiko-kriteriene. **For en standard Sporløs-installasjon er DPIA derfor ikke påkrevd.**

(Datatilsynet anbefaler likevel en frivillig vurdering ved tvil — og forutsetningen er at dataminimeringen
er ekte. Fingerprinting eller vedvarende identifikatorer ville endret bildet.)

---

## Hvor lagres dataene?

> _Bekreftet 21.09.2026: den hostede tjenesten driftes på Datamynts egen server i Oslo.
> Det finnes ingen ekstern hostingleverandør._

Sporløs lagrer og behandler statistikken på **norsk-eid maskinvare i Norge**. All innsamling, all
behandling og hele den levende databasen ligger der.

**Sikkerhetskopiene ligger også her.** Fra 30.09.2026 tas den nattlige sikkerhetskopien kun til to av
Datamynts egne maskiner, begge på kontoret i Oslo. Den nyeste kopien gjenopprettes på prøve automatisk, normalt
hver natt. Det er ingen kopi på en annen adresse. Før 30.09.2026 ble en kopi
lastet opp til Google Cloud Storage i Belgia; den ordningen er avsluttet og kopiene der er slettet. Grunnen: norsk praksis
(Datatilsynet, EDPB, KS' standardavtale for kommuner) regner ikke en EØS-*region* hos en US-eid
skyleverandør som full datasuverenitet, fordi amerikansk lovgivning (FISA 702 / CLOUD Act) kan kreve
innsyn uavhengig av hvor dataene fysisk ligger.

For kommuner og offentlig sektor er dette spesielt viktig: KS' standard databehandleravtale har som
**hovedregel** at personopplysninger ikke føres ut av Norge og at servere står i Norge. Både serveren og
sikkerhetskopiene står i Norge.

---

## Ærlig om jussen

Vi vil heller være presise enn skråsikre:

- Den **forsvarlige kjernen** i vårt standpunkt er at vi ikke lagrer eller aksesserer noe på enheten.
  Det er det som holder oss utenfor § 3-15. Hendelsene vi lagrer på serveren er pseudonyme, og de
  dekkes av databehandleravtalen.
- Spørsmålet om *enhver* form for cookieløs analyse alltid er samtykkefri, er **omdiskutert** internasjonalt
  (særlig rundt hashing av IP). Vi påstår derfor ikke at «cookieløst = alltid lovlig» generelt — vi sier at
  **Sporløs sin konkrete arkitektur** er designet for å unngå utløsende-faktorene i § 3-15.
- Dette dokumentet er informasjon, ikke juridisk rådgivning. Endelig vurdering for ditt nettsted bør
  gjøres av din egen personvernansvarlige / jurist.

---

## Kilder
- Datatilsynet — *Bruk av informasjonskapsler og andre sporingsteknologier* (ekomloven § 3-15)
- Nkom — *Informasjonskapsler (cookies)* (§ 3-15, i kraft 1. jan 2025; «strengt nødvendig»-unntakets grense)
- Datatilsynet — *Når må man gjennomføre en vurdering av personvernkonsekvenser (DPIA)?* (GDPR art. 35)
