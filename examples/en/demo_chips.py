"""Chips: a string array drawn as a segmented button group (ADR 0115 §5).

`chips` is display only: `slot.value` is a string array (a single string is wrapped into a
one-element array), never split on `/`; `attrs.part` picks the last (-1), all (0, default), or
first (1) array entry. Delete/add chrome belongs to a shaped loom staging area, not to this node.
"""

from __future__ import annotations

from typing import Any

from reflux import Context
from reflux.sdk import h
from reflux.sdk.types import Accrete

PAGE = "/chips"
VALUES = ["rust", "wasm", "acc"]


def register(app: Any) -> None:
    @app.page(PAGE, title="Chips")
    def chips_page(ctx: Context, match) -> Accrete:
        return h.frame(
            h.text("Chips", variant="heading-1", id="chips-title"),
            h.text(
                "One string value is one segment; an array shows every entry, or its last / first part.",
                variant="muted",
                id="chips-blurb",
            ),
            h.chips(value=VALUES, id="chips-all"),
            h.chips(value=VALUES, part=-1, id="chips-last"),
            h.chips(value=VALUES, part=1, id="chips-first"),
            h.chips(value="solo", id="chips-single"),
            id="chips-page",
        )
