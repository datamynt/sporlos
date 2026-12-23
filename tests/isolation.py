"""Keep test files from leaking into each other when they share one process.

Each test file is written to run alone (the storage backend and some config are read from
the environment when `app.store` / `app.main` are first imported), but
`python3 -m unittest discover -s tests` puts them all in one interpreter. Without cleanup a
file then inherits whatever the previous one left behind:

  * `app.store._DB_PATH` points at the FIRST file's SQLite file for everyone, and that file
    is deleted by that file's `tearDownModule` while `_*_ready` flags still say "schema done"
    ("no such table: retention_runs");
  * patches assigned straight onto modules (`mailer.send = ...`, `main.stripe = ...`,
    `vipps.get_agreement = ...`) are never undone;
  * in-memory state (rate limiters, caches, buffers) and environment variables carry over.

`isolate_module()` is called first in a file's `setUpModule()`. It snapshots the `app.*`
modules and `os.environ`, points the SQLite backend at the file's own database, empties the
caches, and registers a module cleanup that puts everything back, so the file's own
patches and fixtures end with the file. It never touches Postgres (SPORLOS_TEST_PG): that
backend is chosen at import and cannot be swapped in-process.
"""

from __future__ import annotations

import importlib
import os
import re
import sys
import tempfile
import unittest

_FLAG = re.compile(r"^_\w*_ready$")
# In-memory state that must start empty in every file (name -> module).
_CACHES = {
    "app.store": ("_site_cache", "_salt_cache"),
    "app.main": ("_rate_counts", "_drop_counts", "_vat_checks"),
    "app.botcount": ("_buf",),
    "app.burst": ("_active", "_flagged"),
    "app.crawlers": ("_seen",),
    "app.vat": ("_vies_cache",),
    "app.sales": ("_locks",),
    "app.trackless_billing": ("_prices", "_tax_rates", "_portals"),
}


def _app_modules() -> dict:
    return {n: m for n, m in sys.modules.items()
            if (n == "app" or n.startswith("app.")) and m is not None}


def isolate_module(db_path: str | None = None, *, own_db: bool = False,
                   reload: tuple[str, ...] = ()) -> None:
    """Call as the FIRST line of setUpModule().

    db_path  the file's own SQLite file (the one it created for itself at import).
    own_db   the file made none: create a throwaway SQLite file and delete it afterwards.
    reload   modules to re-execute AFTER the environment is set, for files that depend on
             config `app.main` reads once at import (e.g. SPORLOS_SIGNUP_BLOCKED_COMPANIES,
             STRIPE_SECRET_KEY). The restore step puts the original module state back.
    """
    env = dict(os.environ)
    modules = _app_modules()
    values = {n: dict(vars(m)) for n, m in modules.items()}
    # Containers mutated in place (caches, buffers, limiters): keep a copy of their contents.
    contents = {(n, k): (v, type(v)(v)) for n, d in values.items() for k, v in d.items()
                if isinstance(v, (dict, list, set)) and not k.startswith("__")}

    def restore() -> None:
        os.environ.clear()
        os.environ.update(env)
        for name, mod in _app_modules().items():
            snap = values.get(name)
            if snap is None:
                continue
            for k in [k for k in vars(mod) if k not in snap and not k.startswith("__")]:
                delattr(mod, k)
            for k, v in snap.items():
                if k.startswith("__"):
                    continue
                if vars(mod).get(k, _MISSING) is not v:
                    setattr(mod, k, v)
        for (_, _), (obj, saved) in contents.items():
            if isinstance(obj, dict):
                obj.clear()
                obj.update(saved)
            elif isinstance(obj, list):
                obj[:] = saved
            else:
                obj.clear()
                obj.update(saved)

    unittest.addModuleCleanup(restore)

    store = modules.get("app.store")
    if store is not None and not getattr(store, "_USE_PG", False):
        if own_db and not db_path:
            fd, db_path = tempfile.mkstemp(prefix="sporlos_test_", suffix=".db")
            os.close(fd)
            unittest.addModuleCleanup(os.unlink, db_path)
        if db_path:
            store._DB_PATH = db_path
        for k in list(vars(store)):
            if _FLAG.match(k):
                setattr(store, k, False)
    for name in reload:
        importlib.reload(modules[name])
    for mod_name, names in _CACHES.items():
        mod = modules.get(mod_name)
        for n in names:
            if mod is not None and hasattr(mod, n):
                getattr(mod, n).clear()


_MISSING = object()
