# Databehandleravtale (DPA) — Sporløs

The published agreement lives in **`app/dpa.py`** and is served at
**https://sporlos.no/databehandleravtale** (version 4, valid from 2027-01-04).
The English text for Trackless is in `app/legal_en.py`, with the same version number.

Earlier versions are handed out on request (section 11). Read them from git:

| Version | Valid from | Norwegian text | English text |
|---|---|---|---|
| 3 | 2026-10-27 | `git show 08e93c8:app/dpa.py` | `git show b957504:app/legal_en.py` |
| 2 | 2026-10-26 | `git show 8b1a4fb:app/dpa.py` | none |
| 1 | 2026-09-30 | `git show 2d27718:app/dpa.py` | none |

Version 4 corrects the backup line in Appendix B: both copies are at the office, not at two addresses.

It is accepted electronically when an account is created (GDPR art. 28 nr. 9); the
accepted version and time are stored on the tenant (`tenants.dpa_version`,
`tenants.dpa_accepted_at`). Existing accounts accept it from the account page.

Changing the text means a new `VERSION` in `app/dpa.py`, never an in-place edit of a
published version. A change that weakens the customer's protection is notified by e-mail at least 30 days
before it applies to existing customers (section 11). Customers who need a signed copy ask at post@sporlos.no; a
DPA both parties have signed (for example KS' standard agreement) takes precedence.
