# Bidra til Sporløs

Takk for at du vil bidra! Noen rammer:

## Språket er norsk — med vilje

Kodebasen er gjennomført norsk: kommentarer, docstrings, commit-meldinger.
Det er ikke en tilfeldighet, det er identitet — Sporløs er bygget for det
norske markedet, helt ned i kommentarene. Bidrag på norsk foretrekkes;
engelsk aksepteres (vi oversetter ev. i review). English PRs are welcome —
we may translate comments during review.

## Det ufravikelige

Les personvern-prinsippene i [README](README.md#personvern-prinsippene-ufravikelige)
før du foreslår noe. PR-er som lagrer rå-IP, setter cookies/localStorage fra
trackeren, går finere enn fylkesnivå på geo, eller eksponerer rådata, blir
avvist uansett hvor nyttige de er. Begrensningen er produktet.

## Praktisk

- **Flyt:** fork → branch → PR mot `master`. Små, fokuserte PR-er.
- **Test:** `python -m py_compile` skal være rent, og endringer i tracker/widget
  skal gjennom `node --check`. Endrer du `tracker/sporlos.js`, må samme endring
  til [datamynt/sporlos-tracker](https://github.com/datamynt/sporlos-tracker).
- **Run the tests:** there is no CI, so run the whole suite yourself before opening a PR:
  `python3 scripts/run_tests.py` (with the project venv: `.venv/bin/python3 scripts/run_tests.py`).
  It runs every `tests/test_*.py` in its own process (the supported mode: each file picks
  its storage backend at import) and then all files together in one process
  (`python3 -m unittest discover -s tests`) to prove they do not leak state into each
  other. It needs no database or network and exits non-zero on any failure; `--per-file`
  and `--single` run just one of the two passes. A file that patches `app.*` modules or
  reads env at import should call `isolate_module()` from `tests/isolation.py` first thing
  in `setUpModule()`; it restores everything when the file is done.
- **Avhengigheter:** nye deps må begrunnes; ingen runtime-kall til tredjeparts
  CDN-er eller eksterne tjenester fra offentlige sider (personvernlinjen).
- **Lisens:** bidrag lisensieres under AGPL-3.0 som resten av prosjektet.
