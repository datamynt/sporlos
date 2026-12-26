"""Texts of the logged-in side, in both languages: key -> (Norwegian, English).

Read through app/i18n.py (``T`` / ``t``). `{name}` marks a value filled in by the caller;
in a text that has such values, a literal brace is written twice.
"""

from __future__ import annotations

TEXT: dict[str, tuple[str, str]] = {
    # ── account ───────────────────────────────────────────────────────────────
    "account.deleted.title": ("Kontoen er slettet", "Account deleted"),
    "account.deleted.body": (
        "<h1>Kontoen er slettet</h1><p class=muted>Nettstedene, all statistikk, API-nøklene og brukerne er slettet. Vi har sendt en bekreftelse på e-post.</p><p class=muted>Sporingskoden på nettstedene teller ikke lenger. Fjern den når det passer.</p><p class=muted><a href=\"/\">Til forsiden</a></p>",
        "<h1>Your account is deleted</h1><p class=muted>The sites, all statistics, the API keys and the users are deleted. We have sent a confirmation by e-mail.</p><p class=muted>The tracking code on your sites no longer counts anything. Remove it when it suits you.</p><p class=muted><a href=\"/\">Go to the front page</a></p>"),
    "account.key_unnamed": ("Uten navn", "Unnamed"),
    "account.flash.ikke-eier": (
        "Bare den som opprettet kontoen kan slette den.",
        "Only the person who created the account can delete it."),
    "account.flash.feil": (
        "Skriv firmanavnet eller e-posten din nøyaktig slik den står, for å bekrefte.",
        "Type the company name or your e-mail exactly as shown, to confirm."),
    "account.flash.passord": (
        "Feil passord. Kontoen er ikke slettet.",
        "Wrong password. The account is not deleted."),
    "account.flash.for-mange": (
        "For mange feil passord. Vent en time, eller bruk «Glemt passord».",
        "Too many wrong passwords. Wait an hour, or use “Forgot password”."),
    "account.flash.logginn": (
        "Logg inn på nytt først (under), så kan du slette kontoen.",
        "Log in again first (below), then you can delete the account."),
    "account.flash.annen": (
        "Det var ikke den Google- eller Microsoft-kontoen du er logget inn med.",
        "That was not the Google or Microsoft account you are logged in with."),
    "account.flash.klar": (
        "Takk. Du kan slette kontoen de neste 10 minuttene.",
        "Thank you. You can delete the account within the next 10 minutes."),
    "account.delete.intro": (
        "<p class=fine>Sletter kontoen <b>{a}</b> for godt: alle nettsteder med all statistikk, API-nøklene og alle brukerne. Det kan ikke angres. Vil du ta vare på tallene, trykk <a href=\"#eksport\">«Last ned alle data»</a> først.</p><p class=fine>Sikkerhetskopiene slettes ikke én og én. Dataene forsvinner fra dem når kopiene roterer ut, senest etter 35 dager.</p>",
        "<p class=fine>Deletes the account <b>{a}</b> for good: all sites with all statistics, the API keys and all users. It cannot be undone. If you want to keep the numbers, press <a href=\"#eksport\">“Download all data”</a> first.</p><p class=fine>Backups are not deleted one by one. The data disappears from them when the copies rotate out, at the latest after 35 days.</p>"),
    "account.delete.creator": ("den som opprettet kontoen", "the person who created the account"),
    "account.delete.only_owner": (
        "<p class=fine>Bare {a}, som opprettet kontoen, kan slette den.</p>",
        "<p class=fine>Only {a}, who created the account, can delete it.</p>"),
    "account.delete.stripe": (
        "Du har et aktivt abonnement. Si det opp under <a href=\"/billing/portal\" style=\"color:inherit\">Administrer abonnement</a> først. Kontoen kan slettes når den betalte perioden er ute. Haster det, skriv til post@sporlos.no.",
        "You have an active subscription. Cancel it under <a href=\"/billing/portal\" style=\"color:inherit\">Manage subscription</a> first. The account can be deleted when the paid period is over. If it is urgent, write to post@trackless.digital."),
    "account.delete.vipps": (
        "<div style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Du betaler med Vipps. Avslutt avtalen først, i Vipps-appen eller her: <form method=post action=\"/billing/vipps/avslutt\" style=\"display:inline\"><button style=\"background:none;border:0;padding:0;color:inherit;cursor:pointer;font:inherit;text-decoration:underline\">Avslutt abonnement</button></form>. Kontoen kan slettes når den betalte perioden er ute. Haster det, skriv til post@sporlos.no.</div>",
        "<div style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">You pay with Vipps. End the agreement first, in the Vipps app or here: <form method=post action=\"/billing/vipps/avslutt\" style=\"display:inline\"><button style=\"background:none;border:0;padding:0;color:inherit;cursor:pointer;font:inherit;text-decoration:underline\">Cancel subscription</button></form>. The account can be deleted when the paid period is over. If it is urgent, write to post@trackless.digital.</div>"),
    "account.delete.invoice": (
        "Du betaler med årlig faktura. Skriv til post@sporlos.no, så avslutter vi avtalen og sletter kontoen for deg.",
        "You pay by annual invoice. Write to post@trackless.digital and we will end the agreement and delete the account for you."),
    "account.delete.login_again": ("Logg inn på nytt med ", "Log in again with "),
    "account.delete.sso_only": (
        "<p class=fine>Du logger inn med Google eller Microsoft, så vi har ikke noe passord å spørre om. Logg inn på nytt for å bekrefte at det er deg. Da kan du slette kontoen de neste 10 minuttene.</p>",
        "<p class=fine>You log in with Google or Microsoft, so we have no password to ask for. Log in again to confirm that it is you. Then you can delete the account within the next 10 minutes.</p>"),
    "account.delete.relogin": (
        "<p class=fine>Logg ut og inn igjen, eller sett et passord under <a href=\"/forgot\">Glemt passord</a>.</p>",
        "<p class=fine>Log out and in again, or set a password under <a href=\"/forgot\">Forgot password</a>.</p>"),
    "account.delete.confirm": (
        "Skriv <b>{company}</b> eller e-posten din for å bekrefte",
        "Type <b>{company}</b> or your e-mail to confirm"),
    "account.delete.button": ("Slett kontoen for godt", "Delete the account for good"),
    "account.delete.cancelled": (
        "Abonnementet er sagt opp og gjelder til {a}. Sletter du kontoen nå, mister du resten av perioden. Det blir ikke trukket mer.",
        "The subscription is cancelled and runs until {a}. If you delete the account now, you lose the rest of the period. Nothing more is charged."),
    "account.delete.h": ("Slett kontoen", "Delete the account"),
    # ── ago ───────────────────────────────────────────────────────────────────
    "ago.moment": ("for et øyeblikk siden", "a moment ago"),
    "ago.minutes": ("for {a} min siden", "{a} min ago"),
    "ago.hour": ("for 1 time siden", "1 hour ago"),
    "ago.hours": ("for {n} timer siden", "{n} hours ago"),
    "ago.day": ("for 1 dag siden", "1 day ago"),
    "ago.days": ("for {n} dager siden", "{n} days ago"),
    # ── api ───────────────────────────────────────────────────────────────────
    "api.bad_day": ("day må være YYYY-MM-DD", "day must be YYYY-MM-DD"),
    "api.unknown_site": ("ukjent site", "unknown site"),
    "api.bad_key": ("ugyldig eller manglende API-nøkkel", "invalid or missing API key"),
    "api.unknown_site_list": (
        "ukjent site — list dine med GET /api/v1/sites",
        "unknown site. List yours with GET /api/v1/sites"),
    "api.period": ("period må være 1, 7, 30, 90, 180 eller 365", "period must be 1, 7, 30, 90, 180 or 365"),
    "api.month": ("month må være YYYY-MM", "month must be YYYY-MM"),
    "api.month_future": ("month kan ikke være i fremtiden", "month cannot be in the future"),
    "api.too_big": ("for stor forespørsel", "request too large"),
    "api.bad_json": (
        "ugyldig JSON — send {\"domain\": \"dittdomene.no\"}",
        "invalid JSON. Send {\"domain\": \"yourdomain.com\"}"),
    "api.domain": (
        "domain må være et gyldig domenenavn (maks 253 tegn)",
        "domain must be a valid domain name (at most 253 characters)"),
    "api.limit": ("limit må være et tall", "limit must be a number"),
    "api.prop": ("prop må være en av: {values}", "prop must be one of: {values}"),
    "api.bots_note": (
        "Roboter telles bare når de kjører JavaScript. De fleste KI-crawlere gjør ikke det, så tallene er et minimum, ikke en fasit.",
        "Robots are only counted when they run JavaScript. Most AI crawlers do not, so the numbers are a minimum, not a full count."),
    # ── app ───────────────────────────────────────────────────────────────────
    "app.verify_sent": ("Ny lenke sendt. ", "New link sent. "),
    "app.verify_banner": (
        "Bekreft e-posten din ({email}) — sjekk innboksen, eller <a href=\"/resend-verify\" style=\"color:inherit;text-decoration:underline\">send på nytt</a>.",
        "Confirm your e-mail ({email}). Check your inbox, or <a href=\"/resend-verify\" style=\"color:inherit;text-decoration:underline\">send it again</a>."),
    "app.dot_on": ("tilkoblet — data mottatt", "connected, data received"),
    "app.dot_wait": ("venter på første besøk", "waiting for the first visit"),
    "app.trial_over": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\"><b>Prøveperioden er utløpt.</b> Tallene dine samles fortsatt. Velg en plan under for å beholde kontoen.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\"><b>The trial has ended.</b> We are still counting your visits. Choose a plan below to keep your account.</p>"),
    "app.trial_until": ("Prøveperioden varer til ", "The trial lasts until "),
    "app.trial_free": (", gratis og uten kort.", ", free and without a card."),
    "app.over_limit": (
        "<p style=\"color:var(--err);margin:.4rem 0 0\">Over planens visninger denne måneden — alt måles fortsatt, men vurder å oppgradere.</p>",
        "<p style=\"color:var(--err);margin:.4rem 0 0\">Over the plan's page views this month. Everything is still measured, but consider upgrading.</p>"),
    "app.views_month": ("Visninger denne måneden:", "Page views this month:"),
    "app.of": ("av", "of"),
    "app.sites_used": ("Nettsteder: {used} av {limit}", "Sites: {used} of {limit}"),
    "app.site_limit_one": (
        "Planen din har plass til {n} nettsted — oppgrader for å legge til flere.",
        "Your plan has room for {n} site. Upgrade to add more."),
    "app.site_limit": (
        "Planen din har plass til {n} nettsteder — oppgrader for å legge til flere.",
        "Your plan has room for {n} sites. Upgrade to add more."),
    "app.err_domain": (
        "Skriv inn et domene (f.eks. dittdomene.no).",
        "Enter a domain (e.g. yourdomain.com)."),
    "app.err_dup": ("Du har allerede lagt til dette nettstedet.", "You have already added this site."),
    "app.price_month": ("{price} kr/mnd", "{price}/month"),
    "app.price_incl": ("{total} kr inkl. mva · {what}", "excl. VAT · {what}"),
    "app.choose_plan": (
        "<div class=card><b>Velg plan</b><p class=fine style=\"margin:.2rem 0 .7rem\">Priser eks. mva. Du velger kort, Vipps eller årlig faktura (2 måneder gratis) på neste side.</p>",
        "<div class=card><b>Choose a plan</b><p class=fine style=\"margin:.2rem 0 .7rem\">Prices excl. VAT. Your country decides the VAT, and you see the total before you pay. Companies in Norway pay in NOK, by card, Vipps or annual invoice (2 months free).</p>"),
    "app.all_plans": (
        "<p class=fine style=\"margin:.7rem 0 0\">Alle planer har alle funksjoner, også forseglede, verifiserbare tall. Byrå, fra {n} nettsteder, har pris etter avtale: <a href=\"mailto:post@sporlos.no?subject=Byr%C3%A5-avtale\">ta kontakt</a>.</p></div>",
        "<p class=fine style=\"margin:.7rem 0 0\">All plans have all features, including sealed, verifiable numbers. Agency, from {n} sites, is priced by agreement: <a href=\"mailto:post@trackless.digital?subject=Agency%20agreement\">contact us</a>.</p></div>"),
    "app.new_key": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.6rem .8rem;border-radius:7px;font-size:.85rem;word-break:break-all\"><b>Ny nøkkel — kopier den nå, den vises ikke igjen:</b><br><code>{a}</code></p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.6rem .8rem;border-radius:7px;font-size:.85rem;word-break:break-all\"><b>New key. Copy it now, it is not shown again:</b><br><code>{a}</code></p>"),
    "app.never": ("aldri", "never"),
    "app.th_key": ("Nøkkel", "Key"),
    "app.th_created": ("Laget", "Created"),
    "app.th_used": ("Sist brukt", "Last used"),
    "app.api_intro": (
        "<p class=fine style=\"margin:.2rem 0 .6rem\">Nøkler som bare kan lese, for KI-verktøy og integrasjoner. API-et gir bare summer, aldri enkeltregistreringer. <a href=\"/utviklere\">Dokumentasjon</a>.</p>",
        "<p class=fine style=\"margin:.2rem 0 .6rem\">Read-only keys for AI tools and integrations. The API only returns totals, never single records. <a href=\"/utviklere\">Documentation</a>.</p>"),
    "app.key_name_ph": ("Navn (f.eks. Claude)", "Key name"),
    "app.key_create": ("Lag API-nøkkel", "Create API key"),
    "app.pw.ok": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Passordet er byttet.</p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Your password has been changed.</p>"),
    "app.pw.wrong": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Feil nåværende passord.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Wrong current password.</p>"),
    "app.pw.short": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Nytt passord må ha minst 8 tegn.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">The new password must have at least 8 characters.</p>"),
    "app.password_card": (
        "<div class=card><details><summary style=\"cursor:pointer;font-weight:600\">Bytt passord</summary><form method=post action=\"/app/password\" style=\"display:flex;gap:.5rem;flex-wrap:wrap;margin-top:.7rem\"><input name=old type=password placeholder=\"Nåværende passord\" required style=\"flex:1;min-width:10rem;padding:.5rem;border:1px solid var(--line);border-radius:8px\"><input name=new type=password placeholder=\"Nytt passord (min. 8)\" required minlength=8 style=\"flex:1;min-width:10rem;padding:.5rem;border:1px solid var(--line);border-radius:8px\"><button class=btn>Bytt</button></form><p class=fine style=\"margin:.5rem 0 0\">Har du bare logget inn med Google eller Microsoft? Bruk <a href=\"/forgot\">Glemt passord</a> for å sette et passord.</p></details></div>",
        "<div class=card><details><summary style=\"cursor:pointer;font-weight:600\">Change password</summary><form method=post action=\"/app/password\" style=\"display:flex;gap:.5rem;flex-wrap:wrap;margin-top:.7rem\"><input name=old type=password placeholder=\"Current password\" required style=\"flex:1;min-width:10rem;padding:.5rem;border:1px solid var(--line);border-radius:8px\"><input name=new type=password placeholder=\"New password (min. 8)\" required minlength=8 style=\"flex:1;min-width:10rem;padding:.5rem;border:1px solid var(--line);border-radius:8px\"><button class=btn>Change</button></form><p class=fine style=\"margin:.5rem 0 0\">Have you only logged in with Google or Microsoft? Use <a href=\"/forgot\">Forgot password</a> to set a password.</p></details></div>"),
    "app.dpa_accepted": ("Godtatt {date} (versjon {version}).", "Accepted {date} (version {version})."),
    "app.dpa_accept": ("Godta versjon {version}", "Accept version {version}"),
    "app.dpa_card": (
        "<div class=card><b>Databehandleravtale</b><p class=fine style=\"margin:.5rem 0 0\">{state} <a href=\"/databehandleravtale\">Les eller skriv ut</a> · signert eksemplar på <a href=\"mailto:post@sporlos.no\">post@sporlos.no</a>.</p></div>",
        "<div class=card><b>Data processing agreement</b><p class=fine style=\"margin:.5rem 0 0\">{state} <a href=\"/databehandleravtale\">Read or print it</a> · for a signed copy, write to <a href=\"mailto:post@trackless.digital\">post@trackless.digital</a>.</p></div>"),
    "app.sso_linked": ("koblet", "connected"),
    "app.sso_connect": ("Koble til {name}", "Connect {name}"),
    "app.sso.done": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Koblet. Neste gang kan du logge inn med ett klikk.</p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Connected. Next time you can log in with one click.</p>"),
    "app.sso.taken": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Den kontoen er allerede koblet til en annen Sporløs-bruker.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">That account is already connected to another Trackless user.</p>"),
    "app.login_h": ("Innlogging", "Login"),
    "app.site_deleted": (
        "<b>{domain}</b> er slettet, med all statistikk.",
        "<b>{domain}</b> is deleted, with all its statistics."),
    "app.plan.ending": (
        " · sagt opp, gjelder til {date} · <a href=\"/billing/portal\" style=\"color:var(--info)\">Fortsett abonnementet</a>",
        " · cancelled, runs until {date} · <a href=\"/billing/portal\" style=\"color:var(--info)\">Keep the subscription</a>"),
    "app.plan.manage": (
        " · <a href=\"/billing/portal\" style=\"color:var(--info)\">Administrer abonnement</a>",
        " · <a href=\"/billing/portal\" style=\"color:var(--info)\">Manage subscription</a>"),
    "app.plan.invoice": (
        " · årlig faktura, betalt til {date} · endringer: post@sporlos.no",
        " · annual invoice, paid until {date} · changes: post@trackless.digital"),
    "app.plan.vipps": (
        " · betales med Vipps · <form method=post action=\"/billing/vipps/avslutt\" style=\"display:inline\" onsubmit=\"return confirm('Stoppe Vipps-avtalen? Planen gjelder ut betalt periode.')\"><button style=\"background:none;border:0;padding:0;color:#b91c1c;cursor:pointer;font-size:inherit;text-decoration:underline\">Avslutt abonnement</button></form>",
        " · paid with Vipps · <form method=post action=\"/billing/vipps/avslutt\" style=\"display:inline\" onsubmit=\"return confirm('Stop the Vipps agreement? The plan runs until the paid period is over.')\"><button style=\"background:none;border:0;padding:0;color:#b91c1c;cursor:pointer;font-size:inherit;text-decoration:underline\">Cancel subscription</button></form>"),
    "app.stripe_cancelled": (
        "<b>Abonnementet er sagt opp.</b> Du beholder {plan} til {date}, og det blir ikke trukket mer. Ombestemmer du deg, trykker du «Fortsett abonnementet».",
        "<b>The subscription is cancelled.</b> You keep {plan} until {date}, and nothing more is charged. If you change your mind, press “Keep the subscription”."),
    "app.invoice_ok": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Takk! Planen er aktiv, og fakturaen kommer innen to virkedager.</p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Thank you! The plan is active, and the invoice arrives within two business days.</p>"),
    "app.vipps.ok": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Vipps-avtalen er aktiv — velkommen! 🎉</p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">The Vipps agreement is active. Welcome! 🎉</p>"),
    "app.vipps.waiting": (
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Venter på bekreftelse fra Vipps — oppdater siden om et øyeblikk.</p>",
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Waiting for confirmation from Vipps. Reload the page in a moment.</p>"),
    "app.vipps.busy": (
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">En Vipps-betaling venter på svar. Avslå den i Vipps-appen, eller vent i opptil ti minutter til den går ut. Deretter kan du velge kort eller en annen betalingsmåte på nytt.</p>",
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">A Vipps payment is waiting for an answer. Decline it in the Vipps app, or wait up to ten minutes until it ends. Then you can choose card or another way to pay again.</p>"),
    "app.vipps.aborted": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Vipps-betalingen ble avbrutt — ingenting er trukket.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">The Vipps payment was cancelled. Nothing is charged.</p>"),
    "app.vipps.failed": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Noe gikk galt mot Vipps — prøv igjen, eller bruk kort.</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Something went wrong with Vipps. Try again, or pay by card.</p>"),
    "app.vipps.stopped": (
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Vipps-avtalen er stoppet. Planen gjelder ut betalt periode.</p>",
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">The Vipps agreement is stopped. The plan runs until the paid period is over.</p>"),
    "app.domain_ph": ("dittdomene.no", "yourdomain.com"),
    "app.add_site": ("Legg til nettsted", "Add site"),
    "app.th_site": ("Nettsted", "Site"),
    "app.th_trend": ("Trend", "Trend"),
    "app.th_unique": ("Unike", "Unique"),
    "app.th_views": ("Visn.", "Views"),
    "app.onboard": (
        "<div class=\"card onboard\"><b>Kom i gang på tre minutter</b><ol><li><b>Legg til nettstedet ditt</b> her under.</li><li><b>Lim inn én linje kode</b> på siden. Vi viser deg hvordan for WordPress, Shopify, Wix og resten (<a href=\"/integrasjoner\">guider</a>).</li><li><b>Se tallene komme inn</b>, ofte i løpet av sekunder.</li></ol>{form}</div>",
        "<div class=\"card onboard\"><b>Get started in three minutes</b><ol><li><b>Add your site</b> below.</li><li><b>Paste one line of code</b> on the site.</li><li><b>Watch the numbers come in</b>, often within seconds.</li></ol>{form}</div>"),
    "app.sites_h": ("Nettsteder", "Sites"),
    "app.welcome_sso": (
        "<b>Velkommen til Sporløs!</b> Det fantes ingen konto for {email}, så vi har opprettet en ny til deg. Var det feil konto? Logg ut og logg inn med den du vanligvis bruker.",
        "<b>Welcome to Trackless!</b> There was no account for {email}, so we have created a new one for you. Was it the wrong account? Log out and log in with the one you normally use."),
    "app.welcome": (
        "<b>Velkommen til Sporløs!</b> Kontoen for {email} er klar.",
        "<b>Welcome to Trackless!</b> The account for {email} is ready."),
    "app.plan_h": ("Plan og forbruk", "Plan and usage"),
    "app.title": ("Sporløs — mine nettsteder", "My sites — Trackless"),
    "app.h1": ("Mine nettsteder", "My sites"),
    "app.api_h": ("API-tilgang", "API access"),
    "app.account_h": ("Konto", "Account"),
    # ── auth ──────────────────────────────────────────────────────────────────
    "auth.accept_terms": (
        "Ved å opprette konto godtar du <a href=\"/vilkar\">salgsbetingelsene</a> og <a href=\"/databehandleravtale\">databehandleravtalen</a>.",
        "By creating an account you accept the <a href=\"/vilkar\">terms</a> and the <a href=\"/databehandleravtale\">data processing agreement</a>."),
    "auth.accept_terms_login": (
        "Første gang med Google eller Microsoft? Da oppretter vi en konto, og du godtar <a href=\"/vilkar\">salgsbetingelsene</a> og <a href=\"/databehandleravtale\">databehandleravtalen</a>.",
        "First time with Google or Microsoft? We will create an account for you, and by continuing you accept the <a href=\"/vilkar\">terms</a> and the <a href=\"/databehandleravtale\">data processing agreement</a>."),
    "auth.continue_with_word": ("Fortsett med ", "Continue with "),
    "auth.or": ("eller", "or"),
    "auth.sso.failed": (
        "Innloggingen feilet. Prøv igjen, eller bruk e-post og passord.",
        "Login failed. Try again, or use your e-mail and password."),
    "auth.sso.cancelled": ("Innloggingen ble avbrutt.", "Login was cancelled."),
    "auth.sso.no_email": (
        "Kontoen hos leverandøren har ingen e-postadresse vi kan bruke.",
        "Your account there has no e-mail address we can use."),
    "auth.too_many_now": (
        "For mange forsøk akkurat nå. Prøv igjen om en time.",
        "Too many attempts right now. Try again in an hour."),
    "auth.check_mail.title": ("Sjekk e-posten", "Check your e-mail"),
    "auth.signup.check_mail": (
        "<h1>Sjekk e-posten din</h1><p class=muted>Vi har sendt deg en bekreftelseslenke.</p>",
        "<h1>Check your e-mail</h1><p class=muted>We have sent you a confirmation link.</p>"),
    "auth.signup.err_fields": (
        "Fyll inn firmanavn, gyldig e-post og passord (minst 8 tegn).",
        "Enter a company name, a valid e-mail and a password (at least 8 characters)."),
    "auth.signup.err_exists": (
        "Det finnes allerede en konto med denne e-posten.",
        "There is already an account with this e-mail."),
    "auth.signup.err_throttle": (
        "For mange registreringer herfra akkurat nå. Prøv igjen om en time.",
        "Too many sign-ups from here right now. Try again in an hour."),
    "auth.signup.err_create": (
        "Kunne ikke opprette konto. Prøv igjen.",
        "Could not create the account. Try again."),
    "auth.signup.chosen": (
        "<p class=muted>Du har valgt <b>{a}</b> — betaling rett etter registrering. Du kan også ombestemme deg og prøve gratis først.</p>",
        "<p class=muted>You chose <b>{a}</b>. Payment comes right after sign-up. You can also change your mind and try it free first.</p>"),
    "auth.signup.trial": (
        "<p class=muted>30 dager gratis, uten kort. Prøveperioden gir opptil {a} sidevisninger og {b} nettsteder.</p>",
        "<p class=muted>30 days free, no card. The trial covers up to {a} page views and {b} sites.</p>"),
    "auth.signup.h1": ("Opprett konto", "Create account"),
    "auth.company": ("Firmanavn", "Company name"),
    "auth.email": ("E-post", "E-mail"),
    "auth.password": ("Passord", "Password"),
    "auth.website_trap": ("Nettsted", "Website"),
    "auth.signup.to_payment": ("Fortsett til betaling", "Continue to payment"),
    "auth.have_account": ("Har du konto?", "Already have an account?"),
    "auth.log_in": ("Logg inn", "Log in"),
    "auth.login.err_throttle": (
        "For mange mislykkede forsøk. Vent en time, eller bruk «Glemt passord».",
        "Too many failed attempts. Wait an hour, or use “Forgot password”."),
    "auth.login.err_wrong": ("Feil e-post eller passord.", "Wrong e-mail or password."),
    "auth.login.reset_done": (
        "<p class=ok>Passordet er oppdatert — logg inn.</p>",
        "<p class=ok>Your password is updated. Log in.</p>"),
    "auth.forgot_q": ("Glemt passord?", "Forgot password?"),
    "auth.new_here": ("Ny hos Sporløs?", "New to Trackless?"),
    "auth.try_30": ("Prøv gratis i 30 dager", "Try free for 30 days"),
    "auth.no_card_banner": ("Uten kort. Ingen samtykkebanner å sette opp.", "No card needed. Open source."),
    "auth.unsub.title": ("Avmeldt", "Unsubscribed"),
    "auth.unsub.done": (
        "<h1>Du er avmeldt</h1><p class=muted>Du får ikke flere ukerapporter på e-post. Vil du ha dem tilbake, kontakt oss på {a}.</p><p class=muted><a href=\"/app\">Til Sporløs</a></p>",
        "<h1>You are unsubscribed</h1><p class=muted>You will get no more weekly reports by e-mail. To get them back, contact us at {a}.</p><p class=muted><a href=\"/app\">Go to Trackless</a></p>"),
    "auth.bad_link": ("Ugyldig lenke", "Invalid link"),
    "auth.unsub.bad": (
        "<h1>Ugyldig avmeldings-lenke</h1><p class=muted><a href=\"/\">Til forsiden</a></p>",
        "<h1>Invalid unsubscribe link</h1><p class=muted><a href=\"/\">Go to the front page</a></p>"),
    "auth.verified.title": ("Bekreftet", "Confirmed"),
    "auth.verified.body": (
        "<h1>E-posten er bekreftet ✓</h1><p class=muted><a href=\"/app\">Til Sporløs</a></p>",
        "<h1>Your e-mail is confirmed ✓</h1><p class=muted><a href=\"/app\">Go to Trackless</a></p>"),
    "auth.verified.bad": (
        "<h1>Ugyldig bekreftelseslenke</h1><p class=muted><a href=\"/app\">Til Sporløs</a></p>",
        "<h1>Invalid confirmation link</h1><p class=muted><a href=\"/app\">Go to Trackless</a></p>"),
    "auth.forgot.sent": (
        "<h1>Sjekk e-posten din</h1><p class=muted>Hvis det finnes en konto på adressen, har vi sendt en lenke for å tilbakestille passordet. Lenken er gyldig i én time.</p><p class=muted><a href=\"/login\">Tilbake til innlogging</a></p>",
        "<h1>Check your e-mail</h1><p class=muted>If there is an account for that address, we have sent a link to reset the password. The link is valid for one hour.</p><p class=muted><a href=\"/login\">Back to log in</a></p>"),
    "auth.forgot.h1": ("Glemt passord", "Forgot password"),
    "auth.forgot.lede": (
        "Skriv inn e-posten din, så sender vi en lenke for å velge nytt passord.",
        "Enter your e-mail and we will send you a link to choose a new password."),
    "auth.forgot.send": ("Send lenke", "Send link"),
    "auth.reset.expired_title": ("Lenke utløpt", "Link expired"),
    "auth.reset.expired": (
        "<h1>Lenken er ugyldig eller utløpt</h1><p class=muted><a href=\"/forgot\">Be om en ny</a></p>",
        "<h1>The link is invalid or has expired</h1><p class=muted><a href=\"/forgot\">Ask for a new one</a></p>"),
    "auth.reset.short_title": ("For kort passord", "Password too short"),
    "auth.reset.h1": ("Velg nytt passord", "Choose a new password"),
    "auth.reset.short": ("Passordet må være minst 8 tegn.", "The password must be at least 8 characters."),
    "auth.new_password": ("Nytt passord", "New password"),
    "auth.save_password": ("Lagre passord", "Save password"),
    "auth.logout.h": ("Logg ut", "Log out"),
    "auth.logout.body": (
        "<h1>Logg ut?</h1><form method=post action=\"/logout\"><button>Logg ut</button></form><p class=muted><a href=\"/app\">Tilbake til nettstedene</a></p>",
        "<h1>Log out?</h1><form method=post action=\"/logout\"><button>Log out</button></form><p class=muted><a href=\"/app\">Back to your sites</a></p>"),
    "auth.sso.check_mail": (
        "<h1>Sjekk e-posten din</h1><p class=muted>Vi har sendt en lenke til <b>{a}</b>. Klikk på den i denne nettleseren for å fullføre innloggingen med {b}.</p><p class=muted>Vi spør én gang fordi Microsoft ikke bekrefter e-postadresser for oss.</p>",
        "<h1>Check your e-mail</h1><p class=muted>We have sent a link to <b>{a}</b>. Click it in this browser to finish logging in with {b}.</p><p class=muted>We ask once because Microsoft does not confirm e-mail addresses for us.</p>"),
    "auth.sso.wrong_browser_title": ("Lenken virker ikke", "The link does not work"),
    "auth.sso.wrong_browser": (
        "<h1>Lenken virker ikke her</h1><p class=muted>Åpne lenken i samme nettleser som du startet innloggingen i, innen 30 minutter.</p><p class=muted><a href=\"/login\">Prøv igjen</a></p>",
        "<h1>The link does not work here</h1><p class=muted>Open the link in the same browser you started logging in with, within 30 minutes.</p><p class=muted><a href=\"/login\">Try again</a></p>"),
    "auth.invite.gone_title": ("Invitasjonen virker ikke", "The invitation does not work"),
    "auth.invite.gone": (
        "<h1>Invitasjonen virker ikke</h1><p class=muted>Lenken er allerede brukt, trukket tilbake eller utløpt (den gjelder i {a} dager). Be den som inviterte deg om å sende en ny.</p><p class=muted><a href=\"/login\">Logg inn</a></p>",
        "<h1>The invitation does not work</h1><p class=muted>The link has been used, withdrawn or has expired (it is valid for {a} days). Ask the person who invited you to send a new one.</p><p class=muted><a href=\"/login\">Log in</a></p>"),
    "auth.invite.exists_title": ("Du har allerede en konto", "You already have an account"),
    "auth.invite.exists": (
        "<h1>Du har allerede en konto</h1><p class=muted><b>{a}</b> har allerede en Sporløs-konto, og en adresse kan bare høre til én konto. Be den som inviterte deg om å invitere en annen adresse.</p><p class=muted><a href=\"/login\">Logg inn</a></p>",
        "<h1>You already have an account</h1><p class=muted><b>{a}</b> already has a Trackless account, and an address can only belong to one account. Ask the person who invited you to invite another address.</p><p class=muted><a href=\"/login\">Log in</a></p>"),
    "auth.invite.err_short": (
        "Passordet må ha minst 8 tegn.",
        "The password must have at least 8 characters."),
    "auth.invite.other_account": (
        "<p class=muted>Du er logget inn på en annen konto nå. Blir du med, logges du inn som {a} i stedet.</p>",
        "<p class=muted>You are logged in to another account now. If you join, you are logged in as {a} instead.</p>"),
    "auth.invite.join": ("Bli med", "Join"),
    "auth.invite.h1": ("Bli med i {company}", "Join {company}"),
    "auth.invite.lede": (
        "<b>{inviter}</b> har invitert deg til <b>{company}</b> på Sporløs.\nDu ser og styrer de samme nettstedene som resten av {company}.",
        "<b>{inviter}</b> has invited you to <b>{company}</b> on Trackless.\nYou see and manage the same sites as the rest of {company}."),
    "auth.invite.choose_password": ("Velg passord", "Choose a password"),
    "auth.invite.valid": (
        "Invitasjonen gjelder til {date} og virker én gang.",
        "The invitation is valid until {date} and works once."),
    "auth.invite.taken_title": ("Allerede i bruk", "Already in use"),
    "auth.invite.taken": (
        "<h1>{a}-kontoen er allerede i bruk</h1><p class=muted>Den er koblet til en annen Sporløs-bruker. Åpne lenken i invitasjonen igjen og velg et passord i stedet.</p>",
        "<h1>The {a} account is already in use</h1><p class=muted>It is connected to another Trackless user. Open the link in the invitation again and choose a password instead.</p>"),
    "auth.no_card": ("Uten kort", "No card needed"),
    # ── bill ──────────────────────────────────────────────────────────────────
    "bill.annual_suffix": (" (årlig)", " (yearly)"),
    "bill.stripe_locale": ("nb", "en"),
    "bill.pay_card": ("Betal med kort", "Pay by card"),
    "bill.vipps_image": ("vipps-betal-med-no.svg", "vipps-pay-with-vipps-en.svg"),
    "bill.vipps_alt": ("Betal med Vipps", "Pay with Vipps"),
    "bill.pay_invoice": ("Årlig faktura (for bedrifter)", "Annual invoice (Norwegian companies only)"),
    "bill.title": ("Betaling", "Payment"),
    "bill.almost": ("Nesten i mål", "Almost there"),
    "bill.you_chose": ("Du har valgt", "You chose"),
    "bill.price_month": (
        "{price} kr/mnd eks. mva, <b>{total} kr/mnd inkl. mva</b>.",
        "{price} NOK/month excl. VAT, <b>{total} NOK/month incl. VAT</b>."),
    "bill.recurring": (
        "Kort og Vipps trekkes månedlig, og du kan si opp når som helst.",
        "Card and Vipps are charged monthly, and you can cancel at any time."),
    "bill.annual_offer": (
        "Årlig faktura: {price} kr eks. mva\n({total} kr inkl. mva) for 12 måneder, altså 2 måneder gratis.\nSendes på e-post eller EHF, 14 dagers betalingsfrist.",
        "Annual invoice for Norwegian companies: {price} NOK excl. VAT\n({total} NOK incl. VAT) for 12 months, which is 2 months free.\nSent by e-mail or as EHF (Norwegian e-invoice). Payment is due within 14 days."),
    "bill.or_trial": ("Eller prøv gratis i 30 dager først →", "Or try it free for 30 days first →"),
    "bill.invoice.h1": ("Årlig faktura", "Annual invoice"),
    "bill.invoice.lede": (
        "<b>Sporløs {plan}</b> i 12 måneder:\n{price} kr eks. mva, <b>{total} kr inkl. mva</b>\n(10 måneders pris). Planen starter med en gang; fakturaen kommer innen to virkedager,\nmed 14 dagers betalingsfrist.",
        "<b>Trackless {plan}</b> for 12 months:\n{price} NOK excl. VAT, <b>{total} NOK incl. VAT</b>\n(the price of 10 months). The plan starts at once. The invoice arrives within two business days,\nand payment is due within 14 days. Annual invoice is for Norwegian companies only."),
    "bill.invoice.org_nr": ("Organisasjonsnummer", "Norwegian organisation number"),
    "bill.invoice.digits": ("9 siffer", "9 digits"),
    "bill.invoice.address": ("Fakturaadresse", "Billing address"),
    "bill.invoice.postal": ("Postnummer og sted", "Postcode and city"),
    "bill.invoice.email": ("E-post for faktura", "E-mail for the invoice"),
    "bill.invoice.reference": ("Deres referanse (valgfritt)", "Your reference (optional)"),
    "bill.invoice.ehf": (
        "Send som EHF (offentlige og bedrifter som tar imot EHF)",
        "Send as EHF, the Norwegian e-invoice format"),
    "bill.invoice.submit": ("Bestill årlig faktura", "Order annual invoice"),
    "bill.invoice.back": ("Tilbake til kort og Vipps", "Back to card and Vipps"),
    "bill.invoice.err_running": (
        "Du har allerede et abonnement med kort eller Vipps. Skriv til {a}, så bytter vi til faktura for deg.",
        "You already have a subscription with card or Vipps. Write to {a} and we will switch you to invoice."),
    "bill.invoice.err_unverified": (
        "Bekreft e-postadressen din først (sjekk innboksen).",
        "Confirm your e-mail address first (check your inbox)."),
    "bill.invoice.err_org": (
        "Organisasjonsnummeret ser ikke riktig ut.",
        "The organisation number does not look right. Annual invoice is for Norwegian companies only."),
    "bill.invoice.err_fields": ("Fyll inn alle feltene.", "Fill in all the fields."),
    "bill.invoice.err_throttle": (
        "For mange bestillinger akkurat nå. Prøv igjen om en time.",
        "Too many orders right now. Try again in an hour."),
    # ── bots ──────────────────────────────────────────────────────────────────
    "bots.agent.empty": ("tom user-agent", "empty user-agent"),
    "bots.agent.webdriver": ("automatisert nettleser (webdriver)", "automated browser (webdriver)"),
    "bots.agent.burst": ("skraper (mange nye besøk på sekunder)", "scraper (many new visits within seconds)"),
    "bots.agent.catalogue": (
        "katalog-skraper (én side hver, ingen kilde)",
        "catalogue scraper (one page each, no source)"),
    "bots.agent.fake_ua": ("falsk user-agent", "fake user-agent"),
    "bots.agent.fake_referrer": ("falsk søkemotor-referrer", "fake search engine referrer"),
    "bots.agent.unknown": ("ukjent («{a}»)", "unknown (“{a}”)"),
    "bots.counted_from": (
        " Roboter telles fra {a}, så perioden har ikke tall fra før det.",
        " Robots are counted from {a}, so this period has no numbers from before that."),
    "bots.hits_from": ("treff fra roboter", "hits from robots"),
    "bots.hits_from_one": ('treff fra roboter', 'hit from robots'),
    "bots.th_robot": ("Robot", "Robot"),
    "bots.th_type": ("Type", "Type"),
    "bots.th_hits": ("Treff", "Hits"),
    "bots.th_ai_pages": ("Sider KI-crawlere leser", "Pages AI crawlers read"),
    "bots.no_ai": ("ingen KI-crawlere i perioden", "no AI crawlers in this period"),
    "bots.none": (
        "<p style=\"color:var(--muted);font-size:.9rem\">Ingen roboter registrert i {a}.</p>",
        "<p style=\"color:var(--muted);font-size:.9rem\">No robots recorded in this period.</p>"),
    "bots.h3": ("Roboter og KI-agenter", "Robots and AI agents"),
    "bots.hint": (
        "<h3 id=roboter>{a}</h3><p class=hint>Trafikk som ikke er mennesker: søkemotorer, KI-crawlere, KI-agenter, lenkeforhåndsvisninger og skript. Telles ikke med i besøkstallene over. Roboter telles i treff, ikke som unike besøkende.{b}</p>",
        "<h3 id=roboter>{a}</h3><p class=hint>Traffic that is not people: search engines, AI crawlers, AI agents, link previews and scripts. Not counted in the visitor numbers above. Robots are counted as hits, not as unique visitors.{b}</p>"),
    "bots.caveat": (
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.7rem 0 0\">Forbehold: Sporløs ser bare roboter som kjører JavaScript. De fleste KI-crawlere gjør ikke det, så de er undertalt her. Måling på serversiden ville ha fanget alle.</p>",
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.7rem 0 0\">Note: Trackless only sees robots that run JavaScript. Most AI crawlers do not, so they are undercounted here. Measuring on the server would catch them all.</p>"),
    # ── chart ─────────────────────────────────────────────────────────────────
    "chart.locale": ("nb-NO", "en-GB"),
    "chart.visitors": (" unike besøkende ", " unique visitors "),
    "chart.visitors_one": (' unike besøkende ', 'unique visitor'),
    "chart.views": (" visninger", " page views"),
    "chart.views_one": (' visninger', 'page view'),
    "chart.now": ("nå", "now"),
    "chart.peak": ("topp: {n} besøkende", "peak: {n} visitors"),
    "chart.peak_one": ('topp: {n} besøkende', 'peak: {n} visitor'),
    "chart.spark": ("topp {n} unike/dag", "peak {n} unique/day"),
    "chart.compared": (
        "Unike besøkende {period}, sammenlignet med {before}",
        "Unique visitors {period}, compared with {before}"),
    # ── common ────────────────────────────────────────────────────────────────
    "common.back": ("Tilbake", "Back"),
    "common.delete": ("Slett", "Delete"),
    "common.share": ("Andel", "Share"),
    "common.no_data": ("ingen data enda", "no data yet"),
    "common.footnote": ("Cookieløs · ingen IP lagret · samtykkefri", "Cookie-free · no IP addresses stored"),
    "common.toggle_bars": ("Vis/skjul søyler", "Show or hide bars"),
    "common.add": ("Legg til", "Add"),
    "common.unknown": ("ukjent", "unknown"),
    # ── conv ──────────────────────────────────────────────────────────────────
    "conv.direct": ("Direkte", "Direct"),
    "conv.dim.source": ("kilde", "source"),
    "conv.tab.source": ("Kilde", "Source"),
    "conv.dim.device": ("enhet", "device"),
    "conv.tab.device": ("Enhet", "Device"),
    "conv.dim.landing": ("landingsside", "landing page"),
    "conv.tab.landing": ("Landingsside", "Landing page"),
    "conv.hint": (
        "Andel av besøkende i hver gruppe som fullførte målet. Attribusjon til besøkerens første sidevisning i samme døgn (hashen roterer ved midnatt).",
        "Share of visitors in each group who completed the goal. Counted on the visitor’s first page view the same day (the visit code changes at midnight)."),
    "conv.hint_raw": (
        " Leses fra rådata — dekker siste {a} dager.",
        " Read from the single events, so it covers the last {a} days."),
    "conv.th_visitors": ("Besøkende", "Visitors"),
    "conv.none": ("Ingen besøk i perioden.", "No visits in this period."),
    "conv.per": ("Konvertering per {dim}", "Conversion by {dim}"),
    # ── csv ───────────────────────────────────────────────────────────────────
    "csv.delimiter": (";", ","),
    "csv.day": ("dag", "date"),
    "csv.visitors": ("unike besøkende", "unique visitors"),
    "csv.pageviews": ("sidevisninger", "page views"),
    "csv.column.sider": ("side", "page"),
    "csv.column.kilder": ("kilde", "source"),
    "csv.column.land": ("land", "country"),
    "csv.unknown": ("ukjent eksport", "unknown export"),
    "csv.file.tidsserie": ("tidsserie", "timeseries"),
    "csv.file.sider": ("sider", "pages"),
    "csv.file.kilder": ("kilder", "sources"),
    "csv.file.land": ("land", "countries"),
    # ── dash ──────────────────────────────────────────────────────────────────
    "dash.long_hint": (
        "<p class=hint style=\"margin:.2rem 0 .9rem\">Dager eldre enn 90 dager vises fra lagrede dagssummer per side, kilde, land, enhet og så videre. Enkelthendelsene er slettet. Trakter og navigasjonsstier trenger enkelthendelsene og viser derfor bare de siste 90 dagene.</p>",
        "<p class=hint style=\"margin:.2rem 0 .9rem\">Days older than 90 days are shown from stored daily totals per page, source, country, device and so on. The single events are deleted. Funnels and navigation paths need the single events and therefore only show the last 90 days.</p>"),
    # ── delta ─────────────────────────────────────────────────────────────────
    "delta.thin": (
        "<small class=\"d d0\" title=\"forrige periode hadde for lite data til meningsfull sammenligning\">—</small>",
        "<small class=\"d d0\" title=\"the previous period had too little data for a useful comparison\">—</small>"),
    "delta.vs": ("mot forrige periode", "compared with the previous period"),
    # ── device ────────────────────────────────────────────────────────────────
    "device.desktop": ("Datamaskin", "Desktop"),
    "device.mobil": ("Mobil", "Mobile"),
    "device.tablet": ("Nettbrett", "Tablet"),
    # ── ecom ──────────────────────────────────────────────────────────────────
    "ecom.revenue": ("omsetning", "revenue"),
    "ecom.orders": ("ordrer", "orders"),
    "ecom.orders_one": ('ordrer', 'order'),
    "ecom.aov": ("snittordre", "average order"),
    "ecom.th_method": ("Betalingsmåte", "Payment"),
    "ecom.th_orders": ("Ordrer", "Orders"),
    "ecom.th_revenue": ("Omsetning", "Revenue"),
    "ecom.th_product": ("Produkt", "Product"),
    "ecom.th_count": ("Antall", "Quantity"),
    "ecom.no_items": ("kjøp uten produktlinjer", "purchases without product lines"),
    "ecom.th_source": ("Kilde", "Source"),
    "ecom.source_note": (
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.4rem 0 0\">Kilde er besøkerens første kilde samme døgn (UTC). Besøks-hashen byttes ved midnatt, så et kjøp kobles aldri til en kilde fra et annet døgn.</p>",
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.4rem 0 0\">Source is the visitor’s first source on the same day (UTC). The visit hash changes at midnight, so a purchase is never linked to a source from another day.</p>"),
    "ecom.other_currency_one": (
        '<p style="color:var(--muted);font-size:.8rem">+ {a} ordrer i andre valutaer — full liste i API-et.</p>',
        '<p style="color:var(--muted);font-size:.8rem">+ {a} order in another currency. The API has the full list.</p>'),
    "ecom.other_currencies": (
        "<p style=\"color:var(--muted);font-size:.8rem\">+ {a} ordrer i andre valutaer — full liste i API-et.</p>",
        "<p style=\"color:var(--muted);font-size:.8rem\">+ {a} orders in other currencies. The API has the full list.</p>"),
    "ecom.none": (
        "<p style=\"color:var(--muted);font-size:.9rem\">Ingen kjøp i perioden.</p>",
        "<p style=\"color:var(--muted);font-size:.9rem\">No purchases in this period.</p>"),
    "ecom.head": (
        "<h3>E-handel</h3><p class=hint>Kjøp sendes med <code>sporlos('purchase', {…})</code>: bare beløp, valuta, produktnavn, antall og betalingsmåte. Ingen ordre-ID eller kundedata. Tallene kommer fra nettleseren og er veiledende, ikke regnskapsgrunnlag. <a href=\"/utviklere\">Slik sender du kjøp</a>.</p>",
        "<h3>E-commerce</h3><p class=hint>Purchases are sent with <code>sporlos('purchase', {…})</code>: only amount, currency, product name, quantity and payment method. No order ID or customer data. The numbers come from the browser and are a guide, not a basis for your accounts. <a href=\"/utviklere\">How to send purchases</a>.</p>"),
    # ── export ────────────────────────────────────────────────────────────────
    "export.busy": (
        "Det pågår flere eksporter akkurat nå. Prøv igjen om et minutt.",
        "Several exports are running right now. Try again in a minute."),
    "export.file_all": ("alle-data", "all-data"),
    "export.account": ("konto", "account"),
    "export.link_expired": (
        "Lenken har gått ut. Logg inn, så finner du «Last ned alle data» på kontosiden.",
        "The link has expired. Log in and you find “Download all data” on your account page."),
    "export.link_bad": (
        "Lenken er ugyldig, eller kontoen er allerede slettet. Er kontoen din i live, finner du «Last ned alle data» på kontosiden når du er logget inn.",
        "The link is invalid, or the account is already deleted. If your account still exists, you find “Download all data” on your account page when you are logged in."),
    "export.h1": ("Last ned dataene dine", "Download your data"),
    "export.when": (
        "Kontoen slettes {date}, hvis du ikke velger en plan.",
        "The account is deleted on {date} unless you choose a plan."),
    "export.lede": (
        "<p class=muted>Alt vi har lagret på kontoen <b>{company}</b>, som en ZIP med regnearkfiler (CSV). En README i ZIP-en forklarer hver fil.</p>",
        "<p class=muted>Everything we have stored on the account <b>{company}</b>, as a ZIP of spreadsheet files (CSV). A README in the ZIP explains each file.</p>"),
    "export.button": ("Last ned alle data (ZIP)", "Download all data (ZIP)"),
    "export.link_dead": ("Lenken er ugyldig eller har gått ut.", "The link is invalid or has expired."),
    "export.why.trial": ("prøveperioden gikk ut", "the trial ran out"),
    "export.why.sub": ("abonnementet ble avsluttet", "the subscription ended"),
    "export.card_warn": (
        "Kontoen er ikke aktiv ({a} {b}). Vi sletter den og alle dataene {c}, hvis du ikke velger en plan. Last ned alt først.",
        "The account is not active ({a} on {b}). We will delete it and all its data on {c} unless you choose a plan. Download everything first."),
    "export.card": (
        "<div class=card id=eksport><b>Last ned alle data</b><p class=fine style=\"margin:.4rem 0 .8rem\">Alt vi har lagret om kontoen og alle nettstedene dine, som en ZIP med regnearkfiler (CSV): tidsserier, sider, kilder, land, mål, e-handel, roboter, dagstall med forseglingsbevis og de rå hendelsene som fortsatt er lagret (siste 90 dager, uten besøkskoden). En README forklarer hver fil.</p><a class=btn href=\"/app/export/konto\">Last ned alle data (ZIP)</a><p class=fine style=\"margin:.7rem 0 0\">Vil du bare ha ett nettsted, åpner du det og trykker «Last ned alle data» der.</p></div>",
        "<div class=card id=eksport><b>Download all data</b><p class=fine style=\"margin:.4rem 0 .8rem\">Everything we have stored about the account and all your sites, as a ZIP of spreadsheet files (CSV): time series, pages, sources, countries, goals, e-commerce, robots, daily totals with proof of sealing, and the raw events that are still stored (the last 90 days, without the visit code). A README explains each file.</p><a class=btn href=\"/app/export/konto\">Download all data (ZIP)</a><p class=fine style=\"margin:.7rem 0 0\">If you only want one site, open it and press “Download all data” there.</p></div>"),
    "export.site_title": (
        "Alt vi har lagret om nettstedet, som ZIP",
        "Everything we have stored about the site, as a ZIP"),
    # ── fmt ───────────────────────────────────────────────────────────────────
    "fmt.percent": ("{n} %", "{n}%"),
    "fmt.kr": ("kr", "NOK"),
    # ── funnels ───────────────────────────────────────────────────────────────
    "funnels.empty": (
        "<p style=\"color:var(--muted);font-size:.9rem\">Ingen trakter ennå. Eksempel: <code>/</code>, <code>/priser</code>, <code>signup</code> viser hvor mange som går hele veien, og hvor de faller fra.</p>",
        "<p style=\"color:var(--muted);font-size:.9rem\">No funnels yet. Example: <code>/</code>, <code>/pricing</code>, <code>signup</code> shows how many go all the way, and where they drop off.</p>"),
    "funnels.name_ph": ("Navn (f.eks. Kjøpstrakt)", "Name (e.g. Checkout)"),
    "funnels.steps_ph": (
        "Ett steg per linje, i rekkefølge:&#10;/&#10;/priser&#10;signup",
        "One step per line, in order:&#10;/&#10;/pricing&#10;signup"),
    "funnels.create": ("Lag trakt", "Create funnel"),
    "funnels.rule": (
        "En linje som starter med / er en side, ellers en hendelse. Minst 2 steg.",
        "A line that starts with / is a page, otherwise an event. At least 2 steps."),
    "funnels.head": (
        "<h3>Trakter</h3><p class=hint>En trakt følger besøk gjennom faste steg (sider eller hendelser) og viser hvor mange som faller fra mellom hvert steg. Prosenten er andelen av dem som startet.</p>",
        "<h3>Funnels</h3><p class=hint>A funnel follows visits through fixed steps (pages or events) and shows how many drop off between each step. The percentage is the share of those who started.</p>"),
    # ── goals ─────────────────────────────────────────────────────────────────
    "goals.type.path": ("side", "page"),
    "goals.type.event": ("hendelse", "event"),
    "goals.name_ph": ("Navn (f.eks. Påmelding)", "Name (e.g. Sign-up)"),
    "goals.type.event_cap": ("Hendelse", "Event"),
    "goals.type.path_cap": ("Side", "Page"),
    "goals.value_ph": ("signup eller /takk", "signup or /thank-you"),
    "goals.add": ("Legg til mål", "Add goal"),
    "goals.head": (
        "<h3>Mål</h3><p class=hint>Et mål teller besøkende som når noe du bryr deg om: en side (f.eks. <code>/takk</code>) eller en hendelse (f.eks. <code>signup</code>). Andel er hvor stor del av de besøkende i perioden som nådde målet.</p>",
        "<h3>Goals</h3><p class=hint>A goal counts visitors who reach something you care about: a page (e.g. <code>/thank-you</code>) or an event (e.g. <code>signup</code>). Share is how many of the visitors in the period reached the goal.</p>"),
    "goals.th_goal": ("Mål", "Goal"),
    "goals.th_done": ("Fullført", "Done"),
    "goals.empty": ("ingen mål enda", "no goals yet"),
    # ── gsc ───────────────────────────────────────────────────────────────────
    "gsc.ok": (
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Search Console er koblet til — tallene hentes ved neste synk (i natt, eller kjør synk manuelt).</p>",
        "<p style=\"background:var(--ok-bg);color:var(--ok-ink);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Search Console is connected. The numbers are fetched at the next sync, tonight.</p>"),
    "gsc.partial": (
        "<p style=\"background:var(--warn-bg);color:var(--warn);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Koblet til Google, men fant ingen Search Console-property som matcher domenet — sjekk at kontoen din har tilgang til property-en.</p>",
        "<p style=\"background:var(--warn-bg);color:var(--warn);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Connected to Google, but found no Search Console property that matches the domain. Check that your account has access to the property.</p>"),
    "gsc.aborted": (
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Tilkoblingen ble avbrutt — ingenting er lagret.</p>",
        "<p style=\"background:var(--info-bg);color:var(--info);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">The connection was cancelled. Nothing is saved.</p>"),
    "gsc.failed": (
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Google ga oss ikke varig tilgang — prøv igjen (fjern ev. Sporløs under myaccount.google.com → Sikkerhet → tredjepartstilgang først).</p>",
        "<p style=\"background:var(--err-bg);color:var(--err);padding:.5rem .8rem;border-radius:7px;font-size:.9rem\">Google did not give us lasting access. Try again (first remove the access under myaccount.google.com → Security → third-party access).</p>"),
    "gsc.connected": ("Koblet til Search Console", "Connected to Search Console"),
    "gsc.as": ("som", "as"),
    "gsc.disconnect": ("Koble fra", "Disconnect"),
    "gsc.connect": ("Koble til Google Search Console", "Connect Google Search Console"),
    "gsc.connect_hint": (
        "— godkjenn med Google-kontoen som eier nettstedet, så henter vi søkeord, klikk og posisjoner automatisk.",
        "Approve with the Google account that owns the site, and we fetch search terms, clicks and positions automatically."),
    # ── kpi ───────────────────────────────────────────────────────────────────
    "kpi.session_title": (
        "Et besøk slutter etter 30 minutter uten aktivitet.",
        "A visit ends after 30 minutes without activity."),
    "kpi.bounce_title": (
        "Andel besøk med bare én sidevisning. Lavere er bedre.",
        "Share of visits with only one page view. Lower is better."),
    "kpi.depth_title": ("Gjennomsnittlig antall sider per besøk.", "Average number of pages per visit."),
    "kpi.visitors": ("unike besøkende", "unique visitors"),
    "kpi.visitors_one": ('unike besøkende', 'unique visitor'),
    "kpi.visitors_summed": ("unike besøkende (summert per dag)", "unique visitors (added up per day)"),
    "kpi.visitors_summed_one": ('unike besøkende (summert per dag)', 'unique visitor (added up per day)'),
    "kpi.visitors_title_day": (
        "Vi følger ingen på tvers av dager.",
        "Nobody is followed from one day to the next."),
    "kpi.visitors_title": (
        "Summen av unike besøkende per dag. Vi følger ingen på tvers av dager, så samme person telles én gang per dag.",
        "The unique visitors of each day added together. Nobody is followed from one day to the next, so the same person counts once per day."),
    "kpi.visits": ("besøk", "visits"),
    "kpi.visits_one": ('besøk', 'visit'),
    "kpi.pageviews": ("sidevisninger", "page views"),
    "kpi.pageviews_one": ('sidevisninger', 'page view'),
    "kpi.bounce": ("fluktfrekvens", "bounce rate"),
    "kpi.depth": ("sider per besøk", "pages per visit"),
    # ── mail ──────────────────────────────────────────────────────────────────
    "mail.reset.subject": ("Tilbakestill passordet ditt – Sporløs", "Reset your password – Trackless"),
    "mail.reset.body": (
        "Hei,\n\nKlikk for å velge nytt passord (gyldig i 1 time):\n{a}\n\nBa du ikke om dette, kan du se bort fra e-posten.\n\nSporløs",
        "Hi,\n\nClick to choose a new password (valid for 1 hour):\n{a}\n\nIf you did not ask for this, you can ignore this e-mail.\n\nTrackless"),
    "mail.sso.name": (" «{name}»", " “{name}”"),
    "mail.sso.subject": ("Bekreft innlogging med {a} – Sporløs", "Confirm login with {a} – Trackless"),
    "mail.sso.body": (
        "Hei,\n\nNoen, forhåpentligvis du, vil logge inn på Sporløs med {a}-kontoen{b}. Klikk for å bekrefte at {c} er din adresse. Lenken virker i 30 minutter, og bare i nettleseren der du startet:\n{d}/auth/sso/bekreft?n={e}\n\nVar det ikke deg, kan du se bort fra e-posten. Ingenting blir koblet til kontoen din.\n\nSporløs",
        "Hi,\n\nSomeone, hopefully you, wants to log in to Trackless with the {a} account{b}. Click to confirm that {c} is your address. The link works for 30 minutes, and only in the browser where you started:\n{d}/auth/sso/bekreft?n={e}\n\nIf it was not you, you can ignore this e-mail. Nothing is connected to your account.\n\nTrackless"),
    "mail.invoice.subject": (
        "Bestilling mottatt — Sporløs {plan}, årlig faktura",
        "Order received: Trackless {plan}, annual invoice"),
    "mail.invoice.body": (
        "Hei,\n\nTakk for bestillingen! Sporløs {plan} er aktiv nå.\n\nFakturaen på {total} kr inkl. mva for perioden {start}–{end} kommer innen to virkedager{how}, med 14 dagers betalingsfrist.\n\nSpørsmål? Bare svar på denne e-posten.\n\nSporløs · Datamynt AS",
        "Hi,\n\nThank you for your order! Trackless {plan} is active now.\n\nThe invoice for {total} NOK incl. VAT for the period {start} to {end} arrives within two business days{how}, and payment is due within 14 days.\n\nQuestions? Just reply to this e-mail.\n\nTrackless · Datamynt AS"),
    "mail.invoice.as_ehf": (" som EHF", " as EHF"),
    "mail.invoice.by_email": (" på e-post", " by e-mail"),
    "mail.deleted.subject": ("Kontoen er slettet – Sporløs", "Your account is deleted – Trackless"),
    "mail.deleted.body": (
        "Hei,\n\nKontoen og alle data er slettet fra Sporløs: nettstedene med all statistikk, API-nøklene og alle brukerne på kontoen. Sporingskoden på nettstedene teller ikke lenger, og du kan fjerne den når det passer.\n\nSikkerhetskopiene våre slettes ikke én og én. Dataene forsvinner fra dem når kopiene roterer ut.\n\nVar det ikke du som slettet kontoen, skriv til {a}.\n\nSporløs",
        "Hi,\n\nYour account and all data are deleted from Trackless: the sites with all their statistics, the API keys and all users of the account. The tracking code on your sites no longer counts anything, and you can remove it when it suits you.\n\nOur backups are not deleted one by one. The data disappears from them when the copies rotate out.\n\nIf you did not delete the account, write to {a}.\n\nTrackless"),
    "mail.invite.subject": ("Invitasjon til Sporløs", "Invitation to Trackless"),
    "mail.invite.body": (
        "Hei,\n\n{a} har invitert deg til {b} på Sporløs, webanalyse uten cookies.\n\nKlikk for å bli med (lenken gjelder i {c} dager og virker én gang):\n{d}/invitasjon?t={e}\n\nKjenner du ikke til dette, kan du se bort fra e-posten.\n\nSporløs",
        "Hi,\n\n{a} has invited you to {b} on Trackless, web analytics without cookies.\n\nClick to join (the link is valid for {c} days and works once):\n{d}/invitasjon?t={e}\n\nIf you do not know about this, you can ignore this e-mail.\n\nTrackless"),
    "mail.verify.subject": ("Bekreft e-posten din - Sporløs", "Confirm your e-mail - Trackless"),
    "mail.verify.body": (
        "Hei,\n\nBekreft e-postadressen din for Sporløs:\n{link}\n\nOpprettet du ikke en konto? Se bort fra denne e-posten.\n\nSporløs",
        "Hi,\n\nConfirm your e-mail address for Trackless:\n{link}\n\nIf you did not create an account, you can ignore this e-mail.\n\nTrackless"),
    "mail.trial.today": ("i dag", "today"),
    "mail.trial.tomorrow": ("i morgen", "tomorrow"),
    "mail.trial.in_days": ("om {n} dager", "in {n} days"),
    "mail.trial.subject": ("Prøveperioden din på Sporløs går snart ut", "Your Trackless trial ends soon"),
    "mail.trial.body": (
        "Hei,\n\nPrøveperioden din på Sporløs går ut {when}.\n\nVelg en plan, så fortsetter målingen uten avbrudd:\n{link}\n\nSpørsmål, eller trenger du litt mer tid? Bare svar på denne e-posten.\n\nSporløs",
        "Hi,\n\nYour Trackless trial ends {when}.\n\nChoose a plan to keep measuring without a break:\n{link}\n\nQuestions, or do you need a little more time? Just reply to this e-mail.\n\nTrackless"),
    "mail.deletion.why_trial": ("prøveperioden gikk ut {date}", "the trial ran out on {date}"),
    "mail.deletion.why_sub": ("abonnementet ble avsluttet {date}", "the subscription ended on {date}"),
    "mail.deletion.subject": (
        "Kontoen din på Sporløs slettes {when}. Last ned dataene dine nå",
        "Your Trackless account will be deleted on {when}. Download your data now"),
    "mail.deletion.body": (
        "Hei,\n\nKontoen «{name}» på Sporløs er ikke lenger aktiv ({why}). Derfor blir kontoen og alle dataene i den slettet {when}.\n\nDette blir slettet:\n- alle nettstedene dine, med statistikk, dagstall, mål, trakter og søkedata\n- API-nøklene og alle brukerne på kontoen\nSikkerhetskopiene rulleres ut innen 35 dager etter det.\n\nVil du ta vare på dataene dine?\nLast ned alt som en ZIP med regnearkfiler (CSV), også de rå hendelsene som fortsatt er lagret:\n{link}\nLenken virker til kontoen slettes. Du kan også logge inn på {base}/login og trykke «Last ned alle data» på kontosiden.\n\nVil du beholde kontoen?\nVelg en plan før {when}, så slettes ingenting og målingen fortsetter:\n{base}/app\n\nDette er den eneste e-posten vi sender om slettingen. Spørsmål? Bare svar på denne e-posten.\n\nSporløs",
        "Hi,\n\nThe account “{name}” on Trackless is no longer active ({why}). The account and all data in it will therefore be deleted on {when}.\n\nThis is deleted:\n- all your sites, with statistics, daily totals, goals, funnels and search data\n- the API keys and all users of the account\nBackups rotate out within 35 days after that.\n\nDo you want to keep your data?\nDownload everything as a ZIP of spreadsheet files (CSV), including the raw events that are still stored:\n{link}\nThe link works until the account is deleted. You can also log in at {base}/login and press “Download all data” on your account page.\n\nDo you want to keep the account?\nChoose a plan before {when}, and nothing is deleted and the measuring continues:\n{base}/app\n\nThis is the only e-mail we send about the deletion. Questions? Just reply to this e-mail.\n\nTrackless"),
    "mail.overage.subject": (
        "Nettstedene dine vokser – du har passert planens visninger",
        "Your sites are growing: you have passed your plan’s page views"),
    "mail.overage.body": (
        "Hei,\n\nGratulerer, nettstedene dine vokser! Du har passert planens {limit} visninger denne måneden ({used} så langt).\n\nAlt måles fortsatt som før. Men vurder gjerne å oppgradere, så planen passer trafikken:\n{link}\n\nVil du ikke ha slike varsler? Meld deg av her:\n{unsubscribe}\n\nSporløs",
        "Hi,\n\nCongratulations, your sites are growing! You have passed your plan’s {limit} page views this month ({used} so far).\n\nEverything is still counted as before. Consider upgrading to a plan that fits your traffic:\n{link}\n\nDon’t want notices like this? Unsubscribe here:\n{unsubscribe}\n\nTrackless"),
    "mail.weekly.see": ("Se tallene: {link}", "See the numbers: {link}"),
    "mail.weekly.subject": ("Din uke på Sporløs", "Your week on Trackless"),
    "mail.weekly.body": (
        "Hei,\n\n{blocks}\n\nSe full statistikk: {link}\n\nVil du ikke ha ukerapport? Meld av her:\n{unsubscribe}\n\nSporløs",
        "Hi,\n\n{blocks}\n\nSee all statistics: {link}\n\nDon’t want the weekly report? Unsubscribe here:\n{unsubscribe}\n\nTrackless"),
    # ── notes ─────────────────────────────────────────────────────────────────
    "notes.added": ("Merknaden er lagt til.", "The note is added."),
    "notes.deleted": ("Merknaden er slettet.", "The note is deleted."),
    "notes.missing": ("Fant ikke merknaden.", "Could not find the note."),
    "notes.empty": ("Skriv en merknad.", "Write a note."),
    "notes.bad_date": ("Ugyldig dato (bruk ÅÅÅÅ-MM-DD).", "Invalid date (use YYYY-MM-DD)."),
    "notes.too_long": ("Merknaden kan være maks {a} tegn.", "A note can be at most {a} characters."),
    "notes.delete": ("Slett merknad", "Delete note"),
    "notes.none": ("Ingen merknader i perioden.", "No notes in this period."),
    "notes.ph": ("Hva skjedde? (f.eks. nyhetsbrev sendt)", "What happened?"),
    "notes.head": (
        "<h3>Merknader på tidslinjen</h3><p class=hint>Egne notater for en dag — kampanje, lansering, driftsbrudd. Vises i sammendraget og rapporten; bare du ser dem.</p>",
        "<h3>Notes on the timeline</h3><p class=hint>Your own notes for a day: a campaign, a launch, an outage. Shown in the summary and the report. Only you see them.</p>"),
    # ── period ────────────────────────────────────────────────────────────────
    "period.tab.1": ("i dag", "today"),
    "period.tab.7": ("7 dager", "7 days"),
    "period.tab.30": ("30 dager", "30 days"),
    "period.tab.90": ("90 dager", "90 days"),
    "period.tab.180": ("6 måneder", "6 months"),
    "period.tab.365": ("12 måneder", "12 months"),
    "period.vs.1": ("i går", "yesterday"),
    "period.vs.7": ("de 7 dagene før", "the 7 days before"),
    "period.vs.30": ("de 30 dagene før", "the 30 days before"),
    "period.vs.90": ("de 90 dagene før", "the 90 days before"),
    "period.vs.180": ("de 6 månedene før", "the 6 months before"),
    "period.vs.365": ("de 12 månedene før", "the 12 months before"),
    "period.phrase.1": ("i dag", "today"),
    "period.phrase.7": ("siste 7 dager", "last 7 days"),
    "period.phrase.30": ("siste 30 dager", "last 30 days"),
    "period.phrase.90": ("siste 90 dager", "last 90 days"),
    "period.phrase.180": ("siste 6 måneder", "last 6 months"),
    "period.phrase.365": ("siste 12 måneder", "last 12 months"),
    # ── plan ──────────────────────────────────────────────────────────────────
    "plan.liten": ("Liten", "Small"),
    "plan.vekst": ("Vekst", "Growth"),
    "plan.pro": ("Pro", "Pro"),
    "plan.label": ("{name} · {price} kr/mnd eks. mva", "{name} · {price}/month excl. VAT"),
    "plan.what.liten": ("10 000 visninger, 1 nettsted", "10,000 page views, 1 site"),
    "plan.what.vekst": ("100 000 visninger, 10 nettsteder", "100,000 page views, 10 sites"),
    "plan.what.pro": ("1 mill. visninger, 15 nettsteder", "1 million page views, 15 sites"),
    # ── proof ─────────────────────────────────────────────────────────────────
    "proof.no_rollup": ("ingen forseglet rollup for denne dagen", "no sealed totals for this day"),
    "proof.what": (
        "Verifiserings-bevis for {domain} {day}, utstedt av Sporløs (sporlos.no).",
        "Proof for {domain} {day}, issued by Trackless (trackless.digital)."),
    "proof.step2": (
        "RFC 6962-stil: blad = sha256(0x00 || bytes.fromhex(rollup_hash)); node = sha256(0x01 || venstre || høyre). Følg proof-stegene (right=true → søsken på høyre side) opp til root.",
        "RFC 6962 style: leaf = sha256(0x00 || bytes.fromhex(rollup_hash)), node = sha256(0x01 || left || right). Follow the proof steps (right=true → sibling on the right) up to the root."),
    "proof.step3": (
        "root ligger i OP_RETURN-feltet i transaksjonen under (prefiks 'SPORLOS'), tidsstemplet av BSV-nettverket.",
        "The root is in the OP_RETURN field of the transaction below (prefix 'SPORLOS'), timestamped by the BSV network."),
    "proof.status_pending": ("venter", "pending"),
    "proof.note_pending": (
        "Seglet er laget, men ikke forankret on-chain enda.",
        "The seal is made, but not anchored on the chain yet."),
    "proof.filename": (
        "attachment; filename=\"sporlos-bevis-{a}-{b}.json\"",
        "attachment; filename=\"trackless-proof-{a}-{b}.json\""),
    # ── public ────────────────────────────────────────────────────────────────
    "public.paths": (
        "<div class=\"card block\"><h3>Navigasjonsstier</h3><p class=muted style=\"font-size:.85rem;margin:.1rem 0 .4rem\">De vanligste overgangene fra side til side i samme besøk. Bare summer, aldri enkeltpersoner.</p><table><tr><th>Fra → Til</th><th>Antall</th></tr>{a}</table></div>",
        "<div class=\"card block\"><h3>Navigation paths</h3><p class=muted style=\"font-size:.85rem;margin:.1rem 0 .4rem\">The most common steps from page to page within a visit. Only totals, never single people.</p><table><tr><th>From → To</th><th>Count</th></tr>{a}</table></div>"),
    "public.campaigns": (
        "<div class=\"card block\"><h3>Kampanjer (UTM)</h3><table><tr><th>Kilde / kampanje</th><th>Unike</th><th>Visninger</th></tr>{a}</table></div>",
        "<div class=\"card block\"><h3>Campaigns (UTM)</h3><table><tr><th>Source / campaign</th><th>Unique</th><th>Views</th></tr>{a}</table></div>"),
    "public.cta": ("Vil du ha dette for ditt nettsted?", "Do you want this for your site?"),
    "public.suffix": ("offentlig statistikk", "public statistics"),
    "public.title": ("{a} — offentlig statistikk | Sporløs", "{a}: public statistics | Trackless"),
    "public.description": (
        "Åpen statistikk for {a}, målt med Sporløs uten cookies og uten samtykkebanner.",
        "Open statistics for {a}, measured with Trackless without cookies."),
    "public.demo.intro": (
        "<div class=demobar>Dette er ekte tall for <b>sporlos.no</b>, målt med Sporløs uten cookies og uten samtykkebanner. Kundene våre får det samme dashbordet.</div>",
        "<div class=demobar>These are real numbers for <b>sporlos.no</b>, the Norwegian front of the same service, measured without cookies. Customers get the same dashboard.</div>"),
    "public.demo.title": (
        "Demo: ekte tall for sporlos.no | Sporløs",
        "Demo: real numbers from sporlos.no | Trackless"),
    "public.demo.description": (
        "Ekte tall fra sporlos.no, målt med Sporløs uten cookies. Slik ser dashbordet ut.",
        "Real numbers from sporlos.no, measured without cookies. This is what the dashboard looks like."),
    # ── report ────────────────────────────────────────────────────────────────
    "report.notes": ("Merknader", "Notes"),
    "report.title": ("Sporløs — rapport — {domain}", "Report for {domain} — Trackless"),
    "report.print": ("Skriv ut / lagre som PDF", "Print or save as PDF"),
    "report.back": ("Tilbake til dashbordet", "Back to the dashboard"),
    "report.meta": (
        "Rapport · {period} ({start} – {end}) · laget {made}",
        "Report · {period} ({start} – {end}) · made {made}"),
    "report.from": ("Rapport fra Sporløs (sporlos.no)", "Report from Trackless (trackless.digital)"),
    # ── search ────────────────────────────────────────────────────────────────
    "search.clicks_google": ("klikk fra Google", "clicks from Google"),
    "search.clicks_google_one": ('klikk fra Google', 'click from Google'),
    "search.impressions": ("visninger i søk", "search impressions"),
    "search.impressions_one": ('visninger i søk', 'search impression'),
    "search.position": ("snittposisjon", "average position"),
    "search.ai_visits": ("besøk fra KI-assistenter", "visits from AI assistants"),
    "search.ai_visits_one": ('besøk fra KI-assistenter', 'visit from AI assistants'),
    "search.th_query": ("Søkeord", "Term"),
    "search.th_clicks": ("Klikk", "Clicks"),
    "search.th_views": ("Visn.", "Impr."),
    "search.th_pos": ("Pos.", "Pos."),
    "search.th_page": ("Side i søk", "Page in search"),
    "search.no_terms": ("ingen søkeord i perioden", "no search terms in this period"),
    "search.no_pages": ("ingen sider i perioden", "no pages in this period"),
    "search.ai_label": ("KI-assistenter: ", "AI assistants: "),
    "search.note": (
        "<p class=hint>Google-søk fra Search Console (1–2 døgns forsinkelse, perioden slutter i forgårs). KI-besøk måles live av Sporløs.</p>",
        "<p class=hint>Google search from Search Console (delayed 1–2 days, the period ends the day before yesterday). AI visits are measured live by Trackless.</p>"),
    "search.h3": ("Søk og KI", "Search and AI"),
    "search.ai_visits_cap": ("Besøk fra KI-assistenter: ", "Visits from AI assistants: "),
    "search.link": ("Søk og KI →", "Search and AI →"),
    "search.th_pages": ("Sider fra søk", "Page"),
    "search.other": (
        "{engine}: <b>{clicks}</b> klikk · {views} visninger.",
        "{engine}: <b>{clicks}</b> clicks · {views} impressions."),
    "search.intro": (
        "<h3 id=sok>Søk og KI</h3><p class=hint>Hvordan folk finner deg: Google/Bing-søk (Search Console-tall) og henvisninger fra KI-assistenter målt av Sporløs selv.</p>",
        "<h3 id=sok>Search and AI</h3><p class=hint>How people find you: Google and Bing search (Search Console numbers) and referrals from AI assistants, measured by Trackless itself.</p>"),
    "search.sync_note": (
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.6rem 0 0\">Søketall synkes daglig og har 1–2 døgns forsinkelse, så perioden slutter i forgårs. Besøk fra KI-assistenter telles fortløpende.</p>",
        "<p style=\"color:var(--muted);font-size:.78rem;margin:.6rem 0 0\">Search numbers are synced daily and are delayed 1–2 days, so the period ends the day before yesterday. Visits from AI assistants are counted as they happen.</p>"),
    "search.onboard": (
        "<h3 id=sok>Søk og KI</h3><p class=hint>Se hvilke søkeord folk finner deg på i Google, og hvor mange besøk KI-assistenter sender deg, rett i Sporløs.</p>",
        "<h3 id=sok>Search and AI</h3><p class=hint>See which search terms people find you with on Google, and how many visits AI assistants send you, right in Trackless.</p>"),
    # ── seo ───────────────────────────────────────────────────────────────────
    "seo.setup": (
        "<div class=card><b>Kom i gang med søkedata</b><p class=fine style=\"margin:.4rem 0 0\">Sporløs henter tallene fra Google Search Console og Bing Webmaster Tools og matcher automatisk mot nettstedene dine — ingen oppsett per nettsted.</p><ol class=fine style=\"margin:.5rem 0 0;padding-left:1.2rem\"><li>Sett <code>GSC_SERVICE_ACCOUNT</code> (service account-JSON) og/eller <code>BING_WEBMASTER_API_KEY</code> i miljøet.</li><li>Gi service-kontoens e-postadresse lesetilgang på hver property i Search Console.</li><li>Kjør <code>python -m app.manage seo-sync</code> (og legg den i daglig cron).</li></ol></div>",
        "<div class=card><b>Get started with search data</b><p class=fine style=\"margin:.4rem 0 0\">Trackless fetches the numbers from Google Search Console and Bing Webmaster Tools and matches them to your sites.</p><p class=fine style=\"margin:.5rem 0 0\">Open a site and connect Google Search Console in the “Search and AI” section.</p></div>"),
    "seo.title": ("Sporløs — søk og KI på tvers", "Search and AI across sites — Trackless"),
    "seo.h1": ("Søk og KI på tvers", "Search and AI across sites"),
    "seo.lede": (
        "Google/Bing-søk og henvisninger fra KI-assistenter for alle nettstedene dine i én tabell, {period}.",
        "Google and Bing search and referrals from AI assistants for all your sites in one table, {period}."),
    "seo.th_clicks": ("G-klikk", "G clicks"),
    "seo.th_ai": ("KI-besøk", "AI visits"),
    "seo.none": ("ingen nettsteder enda", "no sites yet"),
    "seo.note": (
        "<p class=fine>Klikk/visninger/posisjon: Google Search Console (1–2 døgns forsinkelse, så perioden slutter i forgårs).\nBing: Bing Webmaster Tools. KI-besøk: unike besøkende henvist fra KI-assistenter, målt fortløpende av Sporløs.</p>",
        "<p class=fine>Clicks, impressions and position: Google Search Console (delayed 1–2 days, so the period ends the day before yesterday).\nBing: Bing Webmaster Tools. AI visits: unique visitors sent by AI assistants, measured by Trackless as they happen.</p>"),
    # ── share ─────────────────────────────────────────────────────────────────
    "share.off": ("Skru av delingen", "Stop sharing"),
    "share.on": ("Del med åpen lenke", "Share with a public link"),
    "share.text_on": (
        "<span style=\"color:var(--ok)\">● Delt.</span> Alle med lenken <a href=\"/p/{id}\">{host}/p/{id}</a> ser tallene, uten å logge inn og uten å kunne endre noe.",
        "<span style=\"color:var(--ok)\">● Shared.</span> Everyone with the link <a href=\"/p/{id}\">{host}/p/{id}</a> sees the numbers, without logging in and without being able to change anything."),
    "share.text_off": (
        "Ikke delt. Bare du ser tallene. Deling gir en åpen lenke som bare viser tallene (som vår egen <a href=/demo>demo</a>), og som du kan gi til styret, kunder eller annonsører.",
        "Not shared. Only you see the numbers. Sharing gives a public link that only shows the numbers (like our own <a href=/demo>demo</a>), which you can give to your board, customers or advertisers."),
    "share.h": ("Offentlig dashboard", "Public dashboard"),
    # ── shell ─────────────────────────────────────────────────────────────────
    "shell.404.title": ("Fant ikke siden", "Page not found"),
    "shell.404.body": (
        "<h1>Fant ikke siden</h1><p class=muted>Lenken er feil, eller siden er flyttet.</p><p class=muted><a href=\"/\">Til forsiden</a> · <a href=\"/blogg\">Blogg</a> · <a href=\"/demo\">Demo</a></p>",
        "<h1>Page not found</h1><p class=muted>The link is wrong, or the page has moved.</p><p class=muted><a href=\"/\">Go to the front page</a> · <a href=\"/demo\">Demo</a></p>"),
    "shell.thanks.bought": (
        "<h1>Takk for kjøpet!</h1><p class=muted>Planen og alt om betalingen finner du i dashbordet.</p>",
        "<h1>Thank you for your purchase!</h1><p class=muted>You find your plan and everything about the payment on the dashboard.</p>"),
    "shell.thanks.created": (
        "<h1>Kontoen er opprettet</h1><p class=muted>Sender deg videre …</p>",
        "<h1>Your account is created</h1><p class=muted>Taking you to the next step …</p>"),
    "shell.continue": ("Fortsett", "Continue"),
    "shell.thanks.title": ("Takk", "Thank you"),
    "shell.welcome": ("Velkommen", "Welcome"),
    # ── site ──────────────────────────────────────────────────────────────────
    "site.delete.err": (
        "Skriv <b>{domain}</b> nøyaktig for å bekrefte.",
        "Type <b>{domain}</b> exactly to confirm."),
    "site.delete.body": (
        "<div class='card block danger' id=slett><details{a}><summary>Slett nettstedet</summary>{b}<p class=hint>Sletter <b>{c}</b> og alt vi har lagret om det: hendelser, dagstall, mål, funnels og søkedata. Det kan ikke angres, og sporingskoden slutter å telle.</p><p class=hint>Vil du ta vare på tallene, last ned alt først: {d}.</p><p class=hint>Forseglingen i den offentlige loggen inneholder bare fingeravtrykk av dagstall og sier ingenting om nettstedet. Den trenger ikke slettes.</p><form method=post action=\"/app/sites/delete\"><input type=hidden name=site value=\"{e}\"><label for=del-domain>Skriv <b>{f}</b> for å bekrefte</label><input id=del-domain name=confirm required autocomplete=off autocapitalize=off spellcheck=false><button class=\"btn btn-danger\">Slett nettstedet</button></form></details></div>",
        "<div class='card block danger' id=slett><details{a}><summary>Delete the site</summary>{b}<p class=hint>Deletes <b>{c}</b> and everything we have stored about it: events, daily totals, goals, funnels and search data. It cannot be undone, and the tracking code stops counting.</p><p class=hint>If you want to keep the numbers, download everything first: {d}.</p><p class=hint>The seal in the public log only holds fingerprints of daily totals and says nothing about the site. It does not need to be deleted.</p><form method=post action=\"/app/sites/delete\"><input type=hidden name=site value=\"{e}\"><label for=del-domain>Type <b>{f}</b> to confirm</label><input id=del-domain name=confirm required autocomplete=off autocapitalize=off spellcheck=false><button class=\"btn btn-danger\">Delete the site</button></form></details></div>"),
    "site.onboard": (
        "<div class=\"card block\" style=\"border:1px solid var(--accent)\"><h3>Steg 2: lim inn sporingskoden</h3><p class=muted style=\"margin:.2rem 0 .6rem\">Lim den inn rett før &lt;/head&gt; på sidene du vil måle, så er du i gang. Ingen cookies og ingen samtykkebanner å sette opp.</p><pre id=snip style=\"white-space:pre-wrap;word-break:break-all\">{snip}</pre><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('snip').textContent).then(()=>{{this.textContent='Kopiert ✓'}})\" style=\"font-size:.9rem;padding:.45rem .9rem\">Kopier koden</button><p class=muted style=\"font-size:.82rem;margin:.7rem 0 0\">Bruker du WordPress eller Shopify? <a href=\"https://wordpress.org/plugins/sporlos-analytics/\">WordPress-utvidelse</a> · <a href=\"/shopify\">Shopify-veiledning</a></p></div>",
        "<div class=\"card block\" style=\"border:1px solid var(--accent)\"><h3>Step 2: paste the tracking code</h3><p class=muted style=\"margin:.2rem 0 .6rem\">Paste it right before &lt;/head&gt; on the pages you want to measure, and you are set. No cookies.</p><pre id=snip style=\"white-space:pre-wrap;word-break:break-all\">{snip}</pre><button class=btn onclick=\"navigator.clipboard.writeText(document.getElementById('snip').textContent).then(()=>{{this.textContent='Copied ✓'}})\" style=\"font-size:.9rem;padding:.45rem .9rem\">Copy the code</button></div>"),
    "site.anchored_of": (" forankret</span>", " anchored</span>"),
    "site.listening": (
        "Sporingsskriptet er aktivt og lytter. Siste livstegn {ago}.",
        "The tracking script is active and listening. Last signal {ago}."),
    "site.add_code": (
        "Legg inn sporingskoden nederst, så dukker tallene opp her.",
        "Add the tracking code at the bottom of this page, and the numbers show up here."),
    "site.connected": ("tilkoblet", "connected"),
    "site.no_visits": ("Ingen besøk målt i {period}", "No visits measured in this period"),
    "site.paths": (
        "<h3>Navigasjonsstier</h3><p style=\"color:var(--muted);font-size:.85rem\">De vanligste overgangene fra side til side i samme besøk.</p><table><tr><th>Fra → Til</th><th>Antall</th></tr>{rows}</table>",
        "<h3>Navigation paths</h3><p style=\"color:var(--muted);font-size:.85rem\">The most common steps from page to page within a visit.</p><table><tr><th>From → To</th><th>Count</th></tr>{rows}</table>"),
    "site.no_paths": ("ingen overganger enda", "no steps yet"),
    "site.events": (
        "<h3>Hendelser</h3><p class=hint>Egne hendelser du selv sender: <code>sporlos('navn')</code> i JS, eller <code>data-sporlos-event=\"navn\"</code> på en knapp/lenke. Kjøp med beløp/produkter: se <a href=\"/utviklere\">E-handel</a>.</p><table><tr><th>Hendelse</th><th>Unike</th><th>Totalt</th></tr>{rows}</table>",
        "<h3>Events</h3><p class=hint>Your own events: <code>sporlos('name')</code> in JavaScript, or <code>data-sporlos-event=\"name\"</code> on a button or link. For purchases with amounts and products, see <a href=\"/utviklere\">E-commerce</a>.</p><table><tr><th>Event</th><th>Unique</th><th>Total</th></tr>{rows}</table>"),
    "site.no_events": ("ingen hendelser enda", "no events yet"),
    "site.campaigns": (
        "<h3>Kampanjer (UTM)</h3><table><tr><th style='text-align:left;color:var(--muted);font-size:.85rem'>Kilde · medium · kampanje</th><th style='text-align:right;color:var(--muted);font-size:.85rem'>Unike</th><th style='text-align:right;color:var(--muted);font-size:.85rem'>Visninger</th></tr>{rows}</table>",
        "<h3>Campaigns (UTM)</h3><table class=gf><tr><th style='text-align:left;color:var(--muted);font-size:.85rem;white-space:normal'>Source · medium · campaign</th><th style='text-align:right;color:var(--muted);font-size:.85rem'>Unique</th><th style='text-align:right;color:var(--muted);font-size:.85rem'>Views</th></tr>{rows}</table>"),
    "site.title": ("Sporløs — {domain}", "{domain} — Trackless"),
    "site.csv": ("Last ned CSV (regneark{limit}):", "Download CSV (spreadsheet{limit}):"),
    "site.csv_limit": (", siste 90 dager", ", last 90 days"),
    "site.report_title": (
        "Utskriftsvennlig rapport (PDF via nettleseren)",
        "Printable report (PDF through your browser)"),
    "site.report": ("Rapport", "Report"),
    "site.show_code": ("Vis sporingskode", "Show the tracking code"),
    "site.stub": (
        "<p class=muted style=\"font-size:.82rem;margin:.7rem 0 .3rem\">Kaller siden din <code>sporlos()</code> selv, for kjøp eller egne hendelser? Lim inn denne linja over koden. Da blir kall som kommer før skriptet er lastet, også med.</p><pre style=\"white-space:pre-wrap;word-break:break-all\">{stub}</pre><p class=muted style=\"font-size:.82rem;margin:.5rem 0 0\">Har du allerede lagt inn koden? Den gamle virker som før. Ha bare én av dem på siden, ellers telles besøk dobbelt.</p>",
        "<p class=muted style=\"font-size:.82rem;margin:.7rem 0 .3rem\">Does your page call <code>sporlos()</code> itself, for purchases or your own events? Paste this line above the code. Calls made before the script has loaded are then counted too.</p><pre style=\"white-space:pre-wrap;word-break:break-all\">{stub}</pre><p class=muted style=\"font-size:.82rem;margin:.5rem 0 0\">Is the code already on your site? The old one works as before. Keep only one of them on the page, or visits are counted twice.</p>"),
    "api.stub": (
        "<p>Kaller du <code>sporlos()</code> mens siden lastes, legger du denne linja over sporingskoden. Kallene venter da til skriptet er lastet, og telles én gang:</p><pre>{stub}</pre>",
        "<p>If you call <code>sporlos()</code> while the page is loading, put this line above the tracking code. The calls then wait until the script has loaded, and are counted once:</p><pre>{stub}</pre>"),
    # ── sum ───────────────────────────────────────────────────────────────────
    "sum.last_days": ("siste {n} dager", "last {n} days"),
    "sum.dims.page": ("Sider", "Pages"),
    "sum.dims.source": ("Kilder", "Sources"),
    "sum.dims.campaign": ("Kampanjer", "Campaigns"),
    "sum.dims.device": ("Enheter", "Devices"),
    "sum.unchanged": ("uendret", "no change"),
    "sum.new": ("ny", "new"),
    "sum.note_bit": ("{date} «{text}»", "{date} “{text}”"),
    "sum.more": ("+{a} til", "+{a} more"),
    "sum.no_visits": ("Ingen besøk målt i {period}.", "No visits measured, {period}."),
    "sum.prev_views": (" Forrige periode: {a} sidevisninger.", " Previous period: {a} page views."),
    "sum.prev_views_one": (' Forrige periode: {a} sidevisninger.', ' Previous period: {a} page view.'),
    "sum.visitors": ("Unike besøkende", "Unique visitors"),
    "sum.visitors_summed": ("Unike besøkende (summert per dag)", "Unique visitors (added up per day)"),
    "sum.pageviews": ("Sidevisninger", "Page views"),
    "sum.visits": ("Besøk", "Visits"),
    "sum.bounce": ("Fluktfrekvens: {a}", "Bounce rate: {a}"),
    "sum.bounce_prev": (" (mot {a} forrige periode)", " ({a} in the previous period)"),
    "sum.depth": (". Sider per besøk: {a}.", ". Pages per visit: {a}."),
    "sum.best_day_one": (
        'Travleste dag: {day} — {views} sidevisninger, {visitors} unike.',
        'Busiest day: {day}, {views} page view, {visitors} unique.'),
    "sum.best_day": (
        "Travleste dag: {day} — {views} sidevisninger, {visitors} unike.",
        "Busiest day: {day}, {views} page views, {visitors} unique."),
    "sum.same_day": (" Merknad samme dag: «{a}».", " Note on the same day: “{a}”."),
    "sum.top_page": (
        "Mest besøkte side: {path} — {views} sidevisninger",
        "Most visited page: {path}, {views} page views"),
    "sum.top_page_one": ('Mest besøkte side: {path} — {views} sidevisninger', 'Most visited page: {path}, {views} page view'),
    "sum.of_traffic_paren": (" ({share} av trafikken)", " ({share} of the traffic)"),
    "sum.top_source": ("Største kilde: {source}", "Largest source: {source}"),
    "sum.of_views_dash": (" — {share} av sidevisningene", ", {share} of the page views"),
    "sum.goal": (
        "Mål «{name}»: {n} fullført ({rate} av besøkende)",
        "Goal “{name}”: {n} completed ({rate} of visitors)"),
    "sum.goal_diff": (", {diff} mot forrige periode", ", {diff} compared with the previous period"),
    "sum.ecom_none": (
        "E-handel: ingen ordrer (forrige periode: {a}).",
        "E-commerce: no orders (previous period: {a})."),
    "sum.order": ("ordre", "order"),
    "sum.orders": ("ordrer", "orders"),
    "sum.ecom": ("E-handel: {n} {word}", "E-commerce: {n} {word}"),
    "sum.revenue": (", omsetning {amount}", ", revenue {amount}"),
    "sum.aov": (". Snittordre {a}", ". Average order {a}"),
    "sum.best_seller": (
        " Mest solgte: {name} ({qty} stk, {amount}).",
        " Best seller: {name} ({qty} pcs, {amount})."),
    "sum.best_seller_one": (' Mest solgte: {name} ({qty} stk, {amount}).', ' Best seller: {name} ({qty} pc, {amount}).'),
    "sum.google": ("Google-søk (t.o.m. i forgårs): ", "Google search (up to the day before yesterday): "),
    "sum.clicks": ("klikk", "clicks"),
    "sum.clicks_one": ('klikk', 'click'),
    "sum.views": ("visninger", "impressions"),
    "sum.views_one": ('visninger', 'impression'),
    "sum.position": ("; snittposisjon {pos}", ", average position {pos}"),
    "sum.dim_query": ("Søkeord", "Search term"),
    "sum.against": (" (mot {value})", " (previous period: {value})"),
    "sum.ai_visits": ("Besøk fra KI-assistenter", "Visits from AI assistants"),
    "sum.notes": ("Merknader i perioden: {notes}.", "Notes in this period: {notes}."),
    "sum.query_move": ("«{query}» {diff} klikk ({prev} → {now})", "“{query}” {diff} clicks ({prev} → {now})"),
    "sum.query_move_one": ('«{query}» {diff} klikk ({prev} → {now})', '“{query}” {diff} click ({prev} → {now})'),
    "sum.queries": ("Søkeord: ", "Search terms: "),
    "sum.threshold": (
        "Terskel for endringer: minst {visitors} besøkende og {pct} % endring.",
        "Threshold for changes: at least {visitors} visitors and {pct}% change."),
    "sum.threshold_queries": (
        " (Søkeord: minst {clicks} klikk.)",
        " (Search terms: at least {clicks} clicks.)"),
    "sum.count_note": (
        "Unike besøkende over flere dager er summen av unike per dag — vi følger ingen på tvers av dager.",
        "Unique visitors over several days are the unique visitors of each day added together. Nobody is followed from one day to the next."),
    "sum.h": ("Sammendrag", "Summary"),
    "sum.changed_h": ("Hva endret seg?", "What changed?"),
    "sum.same_day_tile": ("Merknad samme dag: «{text}»", "Note on the same day: “{text}”"),
    "sum.dot_note": (" · prikk = merknad", " · dot = note"),
    "sum.k.best_day": ("Travleste dag", "Busiest day"),
    "sum.u.pageviews": ("sidevisninger", "page views"),
    "sum.u.pageviews_one": ('sidevisninger', 'page view'),
    "sum.u.unique": ("unike", "unique"),
    "sum.bar_is_day": ("Hver søyle = én dag", "Each bar = one day"),
    "sum.k.top_page": ("Mest besøkte side", "Most visited page"),
    "sum.of_traffic": ("{share} av trafikken", "{share} of the traffic"),
    "sum.k.top_source": ("Største kilde", "Largest source"),
    "sum.of_views": ("{share} av sidevisningene", "{share} of the page views"),
    "sum.completed": ("fullført", "completed"),
    "sum.of_visitors": ("{share} av besøkende", "{share} of visitors"),
    "sum.k.goals": ("Mål", "Goals"),
    "sum.no_orders": ("Ingen ordrer (forrige periode: {n}).", "No orders (previous period: {n})."),
    "sum.order_cap": ("Ordre", "Order"),
    "sum.orders_cap": ("Ordrer", "Orders"),
    "sum.best_seller_label": ("Mest solgte:", "Best seller:"),
    "sum.pcs": ("stk", "pcs"),
    "sum.pcs_one": ('stk', 'pc'),
    "sum.k.revenue": ("Omsetning", "Revenue"),
    "sum.k.aov": ("Snittordre", "Average order"),
    "sum.k.ecom": ("E-handel", "E-commerce"),
    "sum.avg_position": ("Snittposisjon", "Average position"),
    "sum.google_tile": ("Google-søk", "Google search"),
    "sum.until": ("(t.o.m. i forgårs)", "(up to the day before yesterday)"),
    "sum.u.visitors": ("besøkende", "visitors"),
    "sum.u.visitors_one": ('besøkende', 'visitor'),
    "sum.k.notes": ("Merknader i perioden", "Notes in this period"),
    "sum.dim.page": ("Side", "Page"),
    "sum.dim.source": ("Kilde", "Source"),
    "sum.dim.campaign": ("Kampanje", "Campaign"),
    "sum.dim.device": ("Enhet", "Device"),
    "sum.quoted": ("«{text}»", "“{text}”"),
    "sum.change_title": ("endring: {diff}", "change: {diff}"),
    "sum.nothing_moved": (
        "Ingen sider, kilder, kampanjer eller enheter endret seg over terskelen (minst {visitors} besøkende og {pct} %) mot forrige periode.",
        "No pages, sources, campaigns or devices changed more than the threshold (at least {visitors} visitors and {pct}%) compared with the previous period."),
    "sum.no_prev_traffic": ("ingen trafikk i forrige periode", "no traffic in the previous period"),
    "sum.strip_aria": (
        "Unike besøkende per dag i perioden; toppen og merknadsdager er markert",
        "Unique visitors per day in the period. The peak and days with notes are marked"),
    "sum.day_label": ("{date}: {n} unike besøkende", "{date}: {n} unique visitors"),
    "sum.day_label_one": ('{date}: {n} unike besøkende', '{date}: {n} unique visitor'),
    "sum.note_title": ("Merknad {date}: {text}", "Note {date}: {text}"),
    "sum.mail_head": (
        "Sporløs-sammendrag for {domain} ({period}):",
        "Trackless summary for {domain} ({period}):"),
    # ── table ─────────────────────────────────────────────────────────────────
    "table.top_pages": ("Topp sider", "Top pages"),
    "table.top_sources": ("Topp kilder", "Sources"),
    "table.sources_hint": (
        "Hvor trafikken kommer fra. «direkte» betyr at adressen ble skrevet inn eller åpnet fra et bokmerke.",
        "Where the traffic comes from. “direct” means the address was typed in or opened from a bookmark."),
    "table.entries": ("Inngangssider", "Entry pages"),
    "table.entries_hint": ("Første side i besøket", "First page of the visit"),
    "table.exits": ("Utgangssider", "Exit pages"),
    "table.exits_hint": ("Siste side før besøkeren gikk", "Last page before the visitor left"),
    "table.countries": ("Land", "Countries"),
    "table.regions": ("Fylke / region", "Region"),
    "table.devices": ("Enheter", "Devices"),
    "table.browsers": ("Nettlesere", "Browsers"),
    "table.os": ("Operativsystemer", "Operating systems"),
    # ── users ─────────────────────────────────────────────────────────────────
    "users.flash.invitert": (
        "Invitasjonen er sendt. Den gjelder i 7 dager.",
        "The invitation is sent. It is valid for 7 days."),
    "users.flash.finnes": (
        "Den adressen har allerede en Sporløs-konto. En adresse kan bare høre til én konto.",
        "That address already has a Trackless account. An address can only belong to one account."),
    "users.flash.ugyldig": ("Skriv en gyldig e-postadresse.", "Enter a valid e-mail address."),
    "users.flash.for-mange": (
        "For mange invitasjoner akkurat nå. Prøv igjen om en time.",
        "Too many invitations right now. Try again in an hour."),
    "users.flash.sendefeil": (
        "Vi fikk ikke sendt e-posten. Prøv igjen om litt.",
        "We could not send the e-mail. Try again in a little while."),
    "users.flash.ubekreftet": (
        "Bekreft e-posten din først, så kan du invitere andre.",
        "Confirm your e-mail first, then you can invite others."),
    "users.flash.fjernet": ("Brukeren er fjernet og logget ut.", "The user is removed and logged out."),
    "users.flash.trukket": ("Invitasjonen er trukket tilbake.", "The invitation is withdrawn."),
    "users.flash.deg": (
        "Du kan ikke fjerne deg selv. Be en annen bruker om det, eller slett hele kontoen under.",
        "You cannot remove yourself. Ask another user to do it, or delete the whole account below."),
    "users.flash.eier": (
        "Den som opprettet kontoen kan ikke fjernes.",
        "The person who created the account cannot be removed."),
    "users.you": ("deg", "you"),
    "users.owner": ("eier", "owner"),
    "users.confirm_remove": (
        "Fjerne brukeren fra kontoen? Den logges ut med en gang.",
        "Remove the user from the account? They are logged out at once."),
    "users.remove": ("Fjern", "Remove"),
    "users.invited": ("Invitert · gjelder til {date}", "Invited · valid until {date}"),
    "users.revoke": ("Trekk tilbake", "Withdraw"),
    "users.email_ph": ("kollega@firma.no", "name@company.com"),
    "users.invite": ("Inviter", "Invite"),
    "users.verify_first": (
        "<p class=fine style=\"margin:.8rem 0 0\">Bekreft e-posten din først, så kan du invitere kolleger.</p>",
        "<p class=fine style=\"margin:.8rem 0 0\">Confirm your e-mail first, then you can invite colleagues.</p>"),
    "users.card": (
        "<div class=card id=brukere><b>Brukere</b><table class=users style='margin-top:.4rem'>{rows}</table>{form}<p class=fine style=\"margin:.6rem 0 0\">Alle brukere ser og styrer de samme nettstedene, og kan invitere og fjerne andre. Bare den som opprettet kontoen kan slette den. Invitasjonen sendes på e-post og gjelder i 7 dager.</p></div>",
        "<div class=card id=brukere><b>Users</b><table class=users style='margin-top:.4rem'>{rows}</table>{form}<p class=fine style=\"margin:.6rem 0 0\">All users see and manage the same sites, and can invite and remove others. Only the person who created the account can delete it. The invitation is sent by e-mail and is valid for 7 days.</p></div>"),
    # ── verify ────────────────────────────────────────────────────────────────
    "verify.tx_title": (
        "Se forankrings-transaksjonen på en uavhengig utforsker",
        "See the anchoring transaction on an independent explorer"),
    "verify.anchored_link": ("✓ forankret ↗", "✓ anchored ↗"),
    "verify.pending": (
        "<span title=\"Seglet er laget — venter på neste forankring til kjeden\">venter</span>",
        "<span title=\"The seal is made. Waiting for the next anchoring to the chain\">pending</span>"),
    "verify.proof_title": ("Last ned bevis (JSON)", "Download proof (JSON)"),
    "verify.proof_link": ("bevis", "proof"),
    "verify.anchored": (" forankret</span>", " anchored</span>"),
    "verify.howto": (
        "<details style=\"margin-top:.6rem\"><summary>Hvordan etterprøver jeg dette selv?</summary><ol style=\"color:var(--muted);font-size:.85rem;margin:.6rem 0 .2rem;padding-left:1.3rem\"><li><b>Last ned beviset</b> for en dag (lenken ved seglet). Det inneholder dagens tall nøyaktig slik de ble forseglet.</li><li><b>Regn ut seglet selv:</b> sha256 av tallene (kanonisk JSON, oppskrift i beviset) skal gi nøyaktig samme hash som står her.</li><li><b>Følg Merkle-stien</b> i beviset opp til roten. Hvert steg er én sha256.</li><li><b>Slå opp transaksjonen</b> på en uavhengig utforsker (lenken i Status-kolonnen): roten ligger i OP_RETURN-feltet, tidsstemplet av et nettverk vi ikke kontrollerer.</li></ol><p style=\"color:var(--muted);font-size:.85rem;margin:.4rem 0 .2rem\">Endres ett eneste tall i ettertid, stemmer ikke seglet i steg 2. Det er hele poenget. Du trenger ikke stole på oss, bare på sha256.</p></details>",
        "<details style=\"margin-top:.6rem\"><summary>How do I check this myself?</summary><ol style=\"color:var(--muted);font-size:.85rem;margin:.6rem 0 .2rem;padding-left:1.3rem\"><li><b>Download the proof</b> for a day (the link next to the seal). It holds the day’s numbers exactly as they were sealed.</li><li><b>Compute the seal yourself:</b> sha256 of the numbers (canonical JSON, the recipe is in the proof) must give exactly the same hash as the one shown here.</li><li><b>Follow the Merkle path</b> in the proof up to the root. Each step is one sha256.</li><li><b>Look up the transaction</b> on an independent explorer (the link in the Status column): the root is in the OP_RETURN field, timestamped by a network we do not control.</li></ol><p style=\"color:var(--muted);font-size:.85rem;margin:.4rem 0 .2rem\">If a single number is changed afterwards, the seal in step 2 no longer matches. That is the whole point. You do not need to trust us, only sha256.</p></details>"),
    "verify.h3": ("Verifiserbare tall", "Verifiable numbers"),
    "verify.intro": (
        "<p style=\"color:var(--muted);font-size:.85rem\">Hver dags tall får et kryptografisk segl som lagres i en offentlig blokkjede. Etter det kan ingen, heller ikke vi, endre tallene uten at det synes. Med i alle planer.</p><table class=vt><tr><th>Dag</th><th>Unike</th><th>Visn.</th><th>Segl</th><th>Status</th></tr>",
        "<p style=\"color:var(--muted);font-size:.85rem\">Each day’s numbers get a cryptographic seal that is stored in a public blockchain. After that, nobody can change the numbers without it showing, not even us. Included in every plan.</p><table class=vt><tr><th>Day</th><th>Unique</th><th>Views</th><th>Seal</th><th>Status</th></tr>"),
    "verify.empty": (
        "ingen forseglede dager enda — første segl lages i natt",
        "no sealed days yet. The first seal is made tonight"),
    # ── vipps ─────────────────────────────────────────────────────────────────
    "vipps.description": (
        "Webanalyse uten cookies — sporlos.no (inkl. 25 % mva)",
        "Web analytics without cookies — trackless.digital (incl. 25% VAT)"),
    "vipps.first_month": ("{name} — første måned", "{name} — first month"),
}
