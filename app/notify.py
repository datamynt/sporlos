"""Periodiske varsler (trial-utløp). Kjøres fra manage.py via cron.

Bruker mailer (gated) + store. Markerer kun som varslet ved vellykket sending,
så en feilet sending prøves på nytt neste kjøring.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from app import auth, i18n, mailer, store
from app import brand as brands
from app import export as data_export

T = i18n.T


def _account_brand(tenant_id: int):
    """Cron mails have no request: the account's own front decides language and links."""
    return brands.use(brands.by_slug(store.tenant_brand(tenant_id)))


def _base() -> str:
    d = os.environ.get("SPORLOS_DOMAIN")
    return brands.base_url(f"https://{d}" if d and "FYLL" not in d else "https://sporlos.no")


def send_verification(uid: int, email: str) -> bool:
    """Send e-postbekreftelse (signert lenke, ingen DB-token)."""
    link = f"{_base()}/verify?uid={uid}&t={auth.sign_token('verify', str(uid))}"
    return mailer.send(email, T("mail.verify.subject"), T("mail.verify.body", link=link))


def send_trial_reminders(within_days: int = 3) -> tuple[int, int]:
    """Send påminnelse til trial-tenants som utløper snart. Returns (sent, failed)."""
    sent = failed = 0
    for r in store.trial_ending_tenants(within_days):
        email = r.get("email")
        if not email:
            continue
        try:
            ends = datetime.strptime(str(r["trial_ends_at"])[:19], "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc
            )
            days = max(0, (ends - datetime.now(timezone.utc)).days)
        except Exception:
            days = within_days
        with _account_brand(r["id"]):
            naar = (T("mail.trial.today") if days == 0 else
                    T("mail.trial.tomorrow") if days == 1 else T("mail.trial.in_days", n=days))
            ok = mailer.send(email, T("mail.trial.subject"),
                             T("mail.trial.body", when=naar, link=f"{_base()}/app"))
        if ok:
            store.mark_trial_reminded(r["id"])
            sent += 1
        else:
            failed += 1
    return sent, failed


_MONTHS = ["januar", "februar", "mars", "april", "mai", "juni", "juli", "august", "september",
           "oktober", "november", "desember"]


def _no_long_date(dt: datetime) -> str:
    if i18n.english():
        return f"{dt.day} {i18n.EN_MONTHS[dt.month - 1]} {dt.year}"
    return f"{dt.day}. {_MONTHS[dt.month - 1]} {dt.year}"


def deletion_warning_mail(c: dict, now: datetime) -> tuple[str, str]:
    """(subject, body) of the mail that goes out store.DELETION_WARN_DAYS before an ended
    account becomes deletable. `c` is one row of store.deletion_warning_candidates()."""
    when = _no_long_date(c["delete_on"])
    ended = _no_long_date(c["ended_at"])
    why = (T("mail.deletion.why_trial", date=ended) if c["category"] == "trial_expired"
           else T("mail.deletion.why_sub", date=ended))
    params = data_export.sign_link(c["id"], c["delete_on"] + timedelta(days=1))
    link = f"{_base()}/eksport?" + "&".join(f"{k}={v}" for k, v in params.items())
    body = T("mail.deletion.body", name=c["name"], why=why, when=when, link=link, base=_base())
    return T("mail.deletion.subject", when=when), body


def send_deletion_warnings(enforce: bool = False, now: datetime | None = None,
                           limit: int = store.RETENTION_BATCH) -> dict:
    """Warn the owner of every ended account that is within store.DELETION_WARN_DAYS of
    deletion (or past it, if the job is new), once per ending. Runs in `manage
    purge-dormant`, before the purge. A dry run (enforce False) sends and marks nothing and
    only counts. The marker is set only when the mail was accepted, so a failed send is tried
    again the next day, and the purge holds the account until the warning is out.

    Not tied to email_optout: this is a notice about the customer's own data, not a
    newsletter. Returns counts only."""
    now = now or datetime.now(timezone.utc)
    due = store.deletion_warning_candidates(now)
    res = {"enforce": enforce, "due": len(due), "sent": 0, "failed": 0}
    if not enforce:
        return res
    for c in due[:limit]:
        with _account_brand(c["id"]):
            subject, body = deletion_warning_mail(c, now)
            ok = mailer.send(c["email"], subject, body)
        if ok:
            store.mark_deletion_warned(c["id"], now)
            res["sent"] += 1
        else:
            res["failed"] += 1
    return res


def send_stalled_alerts() -> int:
    """Varsle drifts-admin når en site som HADDE trafikk plutselig er stille — det
    eneste push-signalet på at sporing har sluttet å virke (CMS-bytte, CSP, DB-feil).
    Sendes til SPORLOS_ADMIN_EMAIL (fallback MAIL_FROM). Returnerer 1 hvis sendt, ellers 0."""
    stalled = store.stalled_sites()
    if not stalled:
        return 0
    admin = os.environ.get("SPORLOS_ADMIN_EMAIL") or os.environ.get("MAIL_FROM")
    if not admin:
        return 0
    lines = "\n".join(
        f"  - {s['domain']} (siste hendelse: {str(s['last_ts'])[:16]})" for s in stalled
    )
    body = (
        "Hei,\n\nFolgende nettsteder hadde trafikk nylig, men har ikke registrert "
        "noe det siste dognet - sporingen kan ha sluttet a virke (CMS-bytte, CSP, e.l.):\n\n"
        f"{lines}\n\nSjekk at sporingskoden fortsatt ligger på sidene.\n\nSporlos"
    )
    ok = mailer.send(admin, f"Sporlos: {len(stalled)} nettsted uten trafikk siste dogn", body)
    return 1 if ok else 0


def send_overage_alerts() -> tuple[int, int]:
    """Vennlig varsel når en tenant passerer planens månedlige visningsgrense.
    Maks én e-post per kalendermåned (overage_notified_month). Data kastes aldri
    — dette er informasjon + oppgraderings-nudge, ingen avstenging.
    Returns (sent, failed)."""
    sent = failed = 0
    for t in store.overage_candidates():
        pv_lim, _ = store.plan_limits(t.get("plan"))
        if not pv_lim or not t.get("email") or t.get("plan") == "cancelled":
            continue
        usage = store.monthly_usage(t["id"])
        if usage["pageviews"] <= pv_lim:
            continue
        with _account_brand(t["id"]):
            tid = str(t["id"])
            unsub = f"{_base()}/unsubscribe?tid={tid}&t={auth.sign_token('unsub', tid)}"
            sep = "," if i18n.english() else " "  # thousands separator
            fmt = lambda n: f"{n:,}".replace(",", sep)  # noqa: E731
            body = T("mail.overage.body", limit=fmt(pv_lim), used=fmt(usage["pageviews"]),
                     link=f"{_base()}/app", unsubscribe=unsub)
            ok = mailer.send(t["email"], T("mail.overage.subject"), body)
        if ok:
            store.mark_overage_notified(t["id"])
            sent += 1
        else:
            failed += 1
    return sent, failed


def send_weekly_reports(days: int = 7) -> int:
    """Ukentlig sammendrag per nettsted (sammendraget + hva som endret seg + mål/
    e-handel/søk), bygget fra de samme fakta som dashbordkortet. Antall sendt."""
    from app import insights, summary

    sent = 0
    for t in store.weekly_report_data(days):
        with _account_brand(t["tenant_id"]):
            blocks = []
            for s in t["sites"]:
                if s["pv"] <= 0:
                    continue
                facts = insights.summary(s["id"], days)
                blocks.append(
                    summary.render_text(s["domain"], facts)
                    + "\n" + T("mail.weekly.see", link=f"{_base()}/app?site={s['public_id']}")
                )
            if not blocks:
                continue
            tid = str(t["tenant_id"])
            unsub = f"{_base()}/unsubscribe?tid={tid}&t={auth.sign_token('unsub', tid)}"
            body = T("mail.weekly.body", blocks="\n\n".join(blocks), link=f"{_base()}/app",
                     unsubscribe=unsub)
            if mailer.send(t["email"], T("mail.weekly.subject"), body):
                sent += 1
    return sent
