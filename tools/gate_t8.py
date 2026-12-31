#!/usr/bin/env python3
"""T8 gate — the page's side of the failure table (what `gate_ingest` does not already pin).

The *frame*-level half of this subject lives in `tools/gate_ingest.py` (two doors, one count each):
the server refuses a bad frame and counts it. What this gate asserts on the real page is what a
user's screen does when the producer or the page misbehaves:

- an event name nobody registered is refused and counted, and the page keeps working;
- a handler that raises leaves a traceback, the device alive, and the page answering;
- a frame with one bad operation is refused **whole** — the page never shows half a turn — and the
  next frame still lands.

    python3 tools/gate_t8.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Cdp, console_errors, open_page, report

from reflux import wire
from reflux.application import App
from reflux.sdk import h
from reflux.slots import Slot

# A name with no delivery: enough to read a slot (`slot={"value": ...}`) — a bare string is a constant.
ECHO = Slot("echo")

PAGE = "/"


def tree() -> Any:
    """Two ways to send, and a read to see what landed.

    A field's exit is the loom it sits in (ADR 0032): the `tag` is the key in the gathered
    `{field: value}`, the sink is where the group sends it, and Enter is what submits. The `text`
    reads the `echo` slot, so whatever a handler writes there is visible on the page.
    """
    return h.frame(
        h.loom(
            h.input(tag="nowhere", id="in-nowhere"),
            submit=["enter"],
            id="loom-nowhere",
            dest={'value': "gate.nowhere"},
        ),
        h.loom(
            h.input(tag="boom", id="in-boom"),
            submit=["enter"],
            id="loom-boom",
            dest={'value': "gate.boom"},
        ),
        h.text(id="echo", slot={'value': ECHO}),
    )


def press_enter(cdp: Cdp) -> None:
    for kind in ("keyDown", "keyUp"):
        cdp.call(
            "Input.dispatchKeyEvent",
            type=kind,
            key="Enter",
            code="Enter",
            windowsVirtualKeyCode=13,
            nativeVirtualKeyCode=13,
            text="\r" if kind == "keyDown" else "",
        )


def uplink(cdp: Cdp, index: int, text: str) -> None:
    """Type into the index-th input and press Enter — the page's own way of sending a frame."""
    cdp.eval(f"document.querySelectorAll('input')[{index}].focus()")
    cdp.type_text(text)
    press_enter(cdp)


def wait_for(predicate, timeout: float = 3.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def main() -> int:
    app = App()
    checks: list[tuple[str, bool, str]] = []

    @app.on("gate.boom")
    def boom(ctx, frame):
        raise RuntimeError("the producer's own defect")

    @app.on("gate.half")
    def half(ctx, frame):
        # One legal operation and one that is not a wire type: the whole frame must be refused, so
        # "half-way" can never reach the page — and the frame after it still must.
        ctx.device.send(
            wire.draw(
wire.set("echo", h.text("half-way")),
                {"action": "create", "slot": "", "data": {"type": "widget"}})
        )
        ctx.device.send(wire.draw(wire.set("echo", h.text("whole"))))

    with open_page(path=PAGE, app=app, settle=0.5) as (cdp, _base):
        device = next(iter(app.live()), None)
        if device is None:
            print("no device: the page never connected")
            return 1

        device.send(wire.draw(wire.create(tree())))
        drawn = wait_for(lambda: cdp.eval("document.querySelectorAll('input').length === 2"))
        cdp.drain()
        if not drawn:
            print("the fixture never drew: expected two inputs")
            return 1

        # 1 — an unregistered name: counted by the registry, never dispatched, page untouched.
        before = app.dests.refused
        uplink(cdp, 0, "hello")
        wait_for(lambda: app.dests.refused == before + 1)
        counted = app.dests.refused == before + 1
        alive = bool(app.live()) and bool(cdp.eval("document.querySelectorAll('#main *').length > 0"))
        checks.append(
            (
                "an unregistered event name is refused and counted",
                counted and alive,
                f"registry +{app.dests.refused - before} live={len(app.live())}",
            )
        )

        # 2 — a handler that raises: a traceback in the log, the device alive, the page answering.
        before = app.dests.refused
        uplink(cdp, 1, "boom")
        # The counter moves before the traceback is formatted, so wait for the line, not the number.
        traceback_logged = wait_for(
            lambda: any("handler for 'gate.boom' raised" in line for line in app.dests.log)
        )
        checks.append(
            (
                "a raising handler is logged and the device survives",
                app.dests.refused == before + 1 and traceback_logged and bool(app.live()),
                f"registry +{app.dests.refused - before} traceback={traceback_logged} live={len(app.live())}",
            )
        )

        # 3 — one bad operation refuses the frame whole: no half turn, and the next frame lands.
        before = app.stats["refused"]
        half(app.context(device, {}), {})  # the handler directly: a `local` inject would not call it
        wait_for(lambda: "whole" in (cdp.eval("document.body.innerText") or ""))
        time.sleep(0.2)
        body = cdp.eval("document.body.innerText") or ""
        checks.append(
            (
                "a frame with one bad operation is refused whole",
                "half-way" not in body and app.stats["refused"] == before + 1,
                f"half_way={'half-way' in body} refused +{app.stats['refused'] - before}",
            )
        )
        checks.append(
            (
                "the frame after the refused one still lands",
                "whole" in body,
                "whole" if "whole" in body else "missing",
            )
        )

        errors = console_errors(cdp)
        checks.append(("zero console errors", not errors, "none" if not errors else str(errors)))

    return report(checks, gate="T8 GATE")


if __name__ == "__main__":
    sys.exit(main())