"""Browser-gate harness: serve a page and drive headless chromium over CDP.

Lives in the package, not in `tools/`, because a hosted application (reSKILL) needs the same
launcher its host's gates use — one harness, one set of assumptions about how a page boots.
"""

from .cdp import (
    CHROMIUM,
    ERROR_HOOK,
    IDLE,
    Cdp,
    Ws,
    console_errors,
    external_requests,
    free_port,
    open_page,
    report,
)

__all__ = [
    "CHROMIUM",
    "ERROR_HOOK",
    "IDLE",
    "Cdp",
    "Ws",
    "console_errors",
    "external_requests",
    "free_port",
    "open_page",
    "report",
]