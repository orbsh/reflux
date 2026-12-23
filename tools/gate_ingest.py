#!/usr/bin/env python3
"""Ingest gate — the server's ingest boundary, end to end over a real socket.

The SDK refuses a bad node where it is built; this gate proves the *other* fence: a producer that
hand-writes the JSON (an app's handler, a script, a second language's SDK with a bug) is refused at
the server's door instead of being dropped silently inside the renderer.

Both directions, one device, one socket:

- outbound — `Device.send` checks every frame: that it *is* an array of operations, each of the eight
  actions' field sets, the operation cap, the node closure (types / attributes / bind kinds / domains),
  and one row id per list slot per frame. A refused frame never reaches the client, is counted, and the
  device keeps going.
- inbound — `App.handle` checks an uplink frame before the registry can dispatch it: the key set,
  the event name's shape, the row `id`'s shape. A refused frame never reaches a handler.

One dialect: a frame is the action list, so an object (the retired `Message` envelope, or the shell's
`{op, …}` shape) is refused like the rest, and the reason names the keys it saw — the renderer refuses
the same shape with the same words, so passing it through would be a hole, not compatibility.

    python3 tools/gate_ingest.py
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Ws, free_port, report

from reflux import wire
from reflux.application import App
from reflux.protocol import MAX_OPS_PER_FRAME
from reflux.sdk import h

APP = App()
SEEN: list[dict] = []          # what reached a handler (a refused uplink must not show up here)
SESSION: list[str] = []        # the one device id, read from the table


def legacy_op() -> dict:
    """One op of the retired shell's dialect — the frame shape this boundary now refuses."""
    return {"op": "patch", "path": "/slots/x", "value": 1}


def hand(node: dict, *, action: str = "create", **rest) -> list:
    """A frame the SDK would never build: its op is written out by hand, nodes included."""
    return wire.draw({"action": action, "slot": "", "data": node, **rest})


def send_all_events() -> None:
    """Every outbound check, as one batch of frames from one handler (order is the queue's)."""

    @APP.on("gate.legal")
    def legal(ctx, frame):
        ctx.device.send(wire.draw(wire.create(h.frame(h.text("landed", id="ok")))))

    @APP.on("gate.unknown-type")
    def unknown_type(ctx, frame):
        ctx.device.send(hand({"type": "widget"}))

    @APP.on("gate.unknown-attr")
    def unknown_attr(ctx, frame):
        # An attribute no type knows. Not `selector`: ADR 0031 §4 keeps it reachable, because an
        # `entry` names its fields with it — a hand-written frame passes the same door the builders
        # go through, so refusing it here would refuse a legal frame.
        ctx.device.send(hand({"type": "text", "attrs": {"nope": 1}}))

    @APP.on("gate.duplicate-row")
    def duplicate_row(ctx, frame):
        ctx.device.send(
            wire.draw(
wire.append("rows", h.text("a", id="r")),
                wire.append("rows", h.text("b", id="r")))
        )

    @APP.on("gate.over-cap")
    def over_cap(ctx, frame):
        # Written out by hand on purpose: `wire.draw` refuses to *build* a frame over the cap (the
        # producer's half of the rule), so only a hand-written one can reach the server's door —
        # and that door is what this gate proves.
        ctx.device.send([wire.empty()] * (MAX_OPS_PER_FRAME + 1))

    @APP.on("gate.unknown-key")
    def unknown_key(ctx, frame):
        # An op with a field its action does not have — serde would ignore it silently.
        bad = hand({"type": "text", "bind": {"value": {"kind": "default", "default": "x"}}})
        bad[0]["root"] = {}
        ctx.device.send(bad)

    @APP.on("gate.legacy")
    def legacy(ctx, frame):
        # The retired envelope (`Message`) and, behind it, the shell's `ops` dialect: both are
        # objects, and a frame is the action list. Refused whole, and the reason names the shape.
        ctx.device.send({"ev": "draw", "ops": [legacy_op()]})

    @APP.on("gate.alive")
    def alive(ctx, frame):
        ctx.device.send(wire.draw(wire.set("echo", h.text("alive"))))


def uplink_handlers() -> list[dict]:
    """One handler that answers, so a refused uplink is visible as a *missing* answer."""

    @APP.on("gate.uplink")
    def uplink(ctx, frame):
        SEEN.append(frame)
        ctx.device.send(wire.draw(wire.set("echo", h.text(repr(frame["data"])))))

    return SEEN


def recv(ws: Ws, timeout: float = 3.0) -> dict | None:
    """The next frame, or None if the client waited `timeout` and the server sent nothing."""
    ws.sock.settimeout(timeout)
    try:
        return ws.recv()
    except TimeoutError:
        return None


def ask(ws: Ws, event: str, data: dict | None = None, **extra) -> None:
    ws.send({"dest": event, "data": {} if data is None else data, **extra})


def main() -> int:
    port = free_port()
    server = APP.make_server(port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ws = Ws(f"ws://127.0.0.1:{port}/ws?codec=json")

    deadline = time.monotonic() + 5.0
    while not APP.live() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not APP.live():
        print("no device: the socket never reached the app")
        return 1
    SESSION.append(APP.live()[0].id)

    send_all_events()
    uplink_handlers()
    checks: list[tuple[str, bool, str]] = []

    # 1 — the legal frame is the control: this boundary refuses, it does not block.
    ask(ws, "gate.legal")
    first = recv(ws)
    checks.append(
        (
            "a legal frame lands unchanged",
            first == [wire.create(h.frame(h.text("landed", id="ok")))],
            json.dumps(first, ensure_ascii=False)[:70] if first else "nothing arrived",
        )
    )

    # 2-6 — each refusal: nothing on the wire, counted, logged with the device and the defect.
    refusals = [
        ("an unknown node type", "gate.unknown-type", "not one of the wire's types"),
        ("an attribute outside the profile", "gate.unknown-attr", "is not an attribute"),
        ("one row id twice in a frame", "gate.duplicate-row", "appears twice in one frame"),
        ("more operations than the cap", "gate.over-cap", f"the cap is {MAX_OPS_PER_FRAME}"),
        ("a field the action does not have", "gate.unknown-key", "is not a field of this action"),
    ]
    for label, event, reason in refusals:
        before = APP.stats["refused"]
        ask(ws, event)
        got = recv(ws, 0.4)
        counted = APP.stats["refused"] == before + 1
        logged = any(
            "refused frame" in line and SESSION[0] in line and reason in line for line in APP.dests.log
        )
        checks.append(
            (
                label,
                got is None and counted and logged,
                (f"wire={'silent' if got is None else 'FRAME'} refused+{APP.stats['refused'] - before} "
                f"logged={logged}"),
            )
        )

    # 7 — the client's own dialect: the device survives, and a legal frame still lands.
    ask(ws, "gate.alive")
    alive = recv(ws)
    checks.append(
        (
            "the device survives every refusal",
            alive == [wire.set("echo", h.text("alive"))],
            json.dumps(alive, ensure_ascii=False)[:70] if alive else "the device stopped answering",
        )
    )

    # 8 — one dialect: an object (envelope) is refused like the rest; a frame is an array.
    before = APP.stats["refused"]
    ask(ws, "gate.legacy")
    legacy = recv(ws, 0.4)
    checks.append(
        (
            "an envelope is refused, not passed",
            legacy is None and APP.stats["refused"] == before + 1,
            f"wire={'silent' if legacy is None else 'FRAME'} refused+{APP.stats['refused'] - before}",
        )
    )

    # 9-11 — the inbound door: refused before dispatch, counted, and the device keeps working.
    before = APP.stats["refused"]
    ask(ws, "gate.uplink", {"n": 1}, extra="hand written")
    silent = recv(ws, 0.4)
    checks.append(
        (
            "a bad uplink never reaches a handler",
            silent is None and not SEEN and APP.stats["refused"] == before + 1,
            (f"wire={'silent' if silent is None else 'FRAME'} handler_calls={len(SEEN)} "
            f"refused+{APP.stats['refused'] - before}"),
        )
    )

    before = APP.stats["refused"]
    ask(ws, "gate.uplink", {"n": 2}, id=17)
    silent = recv(ws, 0.4)
    checks.append(
        (
            "an uplink id that is not a string",
            silent is None and not SEEN and APP.stats["refused"] == before + 1,
            (f"wire={'silent' if silent is None else 'FRAME'} handler_calls={len(SEEN)} "
            f"refused+{APP.stats['refused'] - before}"),
        )
    )

    ask(ws, "gate.uplink", {"n": 3})
    answered = recv(ws)
    checks.append(
        (
            "a legal uplink is dispatched and answered",
            answered is not None and len(SEEN) == 1 and SEEN[0]["data"] == {"n": 3},
            f"handled={SEEN[0]['data'] if SEEN else None}",
        )
    )

    # 12 — the counters are the record: what was refused is exactly what the gate asked for.
    # One per outbound case, plus the content-less frame, plus the two refused uplinks.
    expected = len(refusals) + 3
    checks.append(
        (
            "every refusal is counted once",
            APP.stats["refused"] == expected,
            f"refused={APP.stats['refused']} expected={expected}",
        )
    )

    ws.close()
    server.shutdown()
    server.server_close()
    APP.stop()
    return report(checks, gate="INGEST GATE")


if __name__ == "__main__":
    sys.exit(main())