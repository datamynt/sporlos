"""The code a customer pastes into their site. The only place it is written.

`async`, so an unreachable analytics server never holds up the page. The older snippet with
`defer` is on many sites and must keep working (tests/test_snippet_browser.py runs both).
"""

from __future__ import annotations

# Optional, for pages that call sporlos() themselves: keeps calls made before the script has
# loaded. The tracker replays them, in order, after the pageview.
QUEUE_STUB = (
    "<script>window.sporlos=window.sporlos||function(){"
    "(window.sporlos.q=window.sporlos.q||[]).push(arguments)}</script>"
)


def install_snippet(site_id: str, base: str) -> str:
    """The script tag for one site, unescaped. `base` is the address of the server, no slash."""
    return (f'<script async data-site="{site_id}" data-api="{base}/api/event" '
            f'src="{base}/sporlos.js"></script>')
