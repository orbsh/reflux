"""A ladder: five candidates, one value, and the number the hand is about to give.

The rank mark on the page is a `picker` of `kind` number with a small interval
(`min` 1, `max` 5, `step` 1). That interval is the control: the renderer turns it into
five notches, lights the run from the chip out to the pointer, and — because the chip
is the placeholder the ladder replaces — makes the chip read the number under the
pointer. Nothing on this page implements any of that; the page only declares the
interval, and the interval is the whole declaration.

Two neighbours sit beside it so the shapes are read against each other: a `bool`
(one bit, a checkbox) and a `picker` of `kind` text with `candidates` (a word to
click). All three are fields of one group, so a change anywhere is one `change`.

What the page itself does is the page's own rule: a number arrives, it is kept, and
the readout says what is kept — nothing to clamp, because the interval already is the
clamp (the browser gives it, and the value that arrives has been through it).
"""

from __future__ import annotations

from typing import Any

from reflux import Context, signals
from reflux.sdk import h
from reflux.sdk.types import Accrete

__all__ = ["LADDER", "PAGE", "register"]

PAGE = "/controls"

# The interval IS the control. Written once, asserted by name in the tests, because a
# ladder with the wrong step is a different control and not a near miss.
LADDER = {"type": "number", "min": 1, "max": 5, "step": 1}
WORDS = ("quiet", "plain", "loud")


def register(app: Any) -> None:
    """Put this page on the app: its route, and the three names it writes."""
    for name in ("rank", "aloud", "word"):
        app.declare(f"controls.{name}")

    @app.page(PAGE, title="Controls")
    def controls_page(ctx: Context, match) -> Accrete:
        slots = ctx.slot
        # The value the ladder holds. `None` is not zero: an interval nobody has
        # touched has no notch yet, and the chip has to show that rather than a 0 that
        # no notch of the ladder can produce.
        rank = signals.Signal(None).bind(slots / "controls" / "rank").view(
            lambda value: h.text("—" if value is None else str(value), id="controls-readout")
        )
        aloud = signals.Signal(False).bind(slots / "controls" / "aloud").view(
            lambda value: h.text("on" if value else "off", id="controls-aloud-readout")
        )
        word = signals.Signal("plain").bind(slots / "controls" / "word").view(
            lambda value: h.text(value, id="controls-word-readout")
        )

        # The picker reads its value client-side and hands it back in `data`: it is
        # the picker's own rule whether a click on the chosen notch clears it, so the
        # page does not try to invert anything here.
        def picked(payload: dict) -> None:
            with signals.batch():
                if "rank" in payload:
                    value = payload["rank"]
                    rank.value = None if value is None else int(value)
                if "aloud" in payload:
                    aloud.value = bool(payload["aloud"])
                if "word" in payload:
                    word.value = str(payload["word"])

        return (
            h.frame(
                h.text("Controls", variant="heading-1", id="controls-title"),
                h.text(
                    "A ladder, a checkbox and a word list — three shapes of the same node. "
                    "Hover a notch: the chip says the number the click would give, because "
                    "the chip is the part the ladder replaces.",
                    variant="muted",
                    id="controls-blurb",
                ),
                # The three readouts are slots: the page says what is held, and the
                # controls below are what hold it.
                h.frame(
                    h.text("Rank", variant="muted"),
                    h.text(id="controls-rank-slot", slot={'value': rank}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-rank-row",
                ),
                h.frame(
                    h.text("Aloud", variant="muted"),
                    h.text(id="controls-aloud-slot", slot={'value': aloud}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-aloud-row",
                ),
                h.frame(
                    h.text("Word", variant="muted"),
                    h.text(id="controls-word-slot", slot={'value': word}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-word-row",
                ),
                # One group, three fields: `tag` is the key each one packs under, and
                # the loom's `submit` is when the group speaks.
                h.loom(
                    h.frame(
                        h.text("Rank", variant="muted"),
                        # The interval is the declaration: five notches, no typing.
                        h.picker(
                            tag="rank",
                            kind=LADDER,
                            id="controls-rank",
                        ),
                        h.text("Aloud", variant="muted"),
                        h.input(tag="aloud", kind="bool", id="controls-aloud"),
                        h.text("Word", variant="muted"),
                        h.picker(
                            tag="word",
                            kind={"type": "text", "candidates": list(WORDS)},
                            id="controls-word",
                        ),
                        grid={"grid-template-columns": "auto 1fr", "gap": "8px 12px", "align-items": "center"},
                        id="controls-rows",
                    ),
                    submit=["change"],
                    reset="keep",
                    id="controls-form",
                    dest={'value': picked},
                ),
                grid={"grid-auto-rows": "auto", "gap": "14px", "align-content": "start"},
                variant="card",
                id="controls-page",
            )
        )