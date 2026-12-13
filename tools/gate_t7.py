#!/usr/bin/env python3
"""T7 gate — a device is one connection: created on open, reclaimed when the connection ends.

Two phases, because they want different clocks.

The browser phase drives the real page through a reload with the *default* heartbeat, so nothing
races: the check is that the old connection's device is gone and exactly one remains. A refresh
must not leave a string of devices behind, and that is a claim about reclamation, not about
resuming anything — nothing crosses connections.

The half-open phase uses a tiny heartbeat: a stdlib client upgrades, says hello, and then stops
reading — so it never answers a ping (present in the socket, deaf, which no close event from the
peer would ever report). The server's own heartbeat closes it; the reader ends; the device leaves
the table through the ordinary disconnect path. Nothing in reflux decides the deadline itself.

    python3 tools/gate_t7.py

Exit code 0 = gate passed.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Ws, open_page, report

from examples.zh import demo_app as demo
from reflux.application import App


def wait_for(condition, timeout: float = 5.0) -> bool:
    """Poll a condition: the browser drops its old socket asynchronously, so a bare read races."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


def browser_phase() -> list[tuple[str, bool, str]]:
    app = demo.app
    checks: list[tuple[str, bool, str]] = []
    with open_page(app=app) as (cdp, _base):
        opened = wait_for(lambda: app.stats["issued"] == 1 and len(app.live()) == 1)
        device = next(iter(app.live()), None)
        checks.append(
            (
                "a connection is one device, standing where its hello said",
                opened and device is not None and device.path == "/",
                f"issued={app.stats['issued']} live={len(app.live())} path={getattr(device, 'path', None)!r}",
            )
        )

        cdp.call("Page.reload")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            cdp.drain()
            if cdp.eval("document.readyState") == "complete" and cdp.eval('!!(document.querySelector("#main") && document.querySelector("#main").children.length)'):
                break
            time.sleep(0.1)
        settled = wait_for(
            lambda: app.stats["issued"] >= 2 and app.stats["reclaimed"] >= 1 and len(app.live()) == 1
        )
        checks.append(
            (
                "a reload leaves exactly one device",
                settled,
                f"issued={app.stats['issued']} reclaimed={app.stats['reclaimed']} live={len(app.live())}",
            )
        )
    app.stop()
    return checks


def half_open_phase() -> list[tuple[str, bool, str]]:
    # No routes and no page: this phase is about the device table, and an app that draws nothing
    # keeps it that way (an empty table of its own, so the demo's routes cannot leak in).
    app = App()
    srv = app.make_server(0, heartbeat=0.1)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    client = Ws(f"ws://127.0.0.1:{port}/ws")
    client.send({"dest": "reflux:hello", "data": {"path": "/"}})
    registered = wait_for(lambda: len(app.live()) == 1, timeout=3.0)
    live_after_connect = len(app.live())  # read it now: later it is legitimately gone

    # From here the client reads nothing and closes nothing: it is deaf, not gone. The server's
    # pings go out and no pong comes back, so aiohttp closes the connection and the device leaves the
    # table the only way it ever leaves — the reader ended.
    judged = wait_for(
        lambda: not app.live() and app.stats["reclaimed"] >= 1,
        timeout=6.0,
    )
    checks = [
        (
            "a connection registers a device",
            registered,
            f"live={live_after_connect}",
        ),
        (
            "a deaf client is closed by the server's heartbeat and the table empties",
            judged,
            f"live={len(app.live())} reclaimed={app.stats['reclaimed']}",
        ),
    ]
    client.sock.close()  # cleanup only: nothing was ever read from it
    app.stop()
    srv.shutdown()
    srv.server_close()
    return checks


def main() -> int:
    checks = browser_phase() + half_open_phase()
    return report(checks, gate="T7 gate")


if __name__ == "__main__":
    raise SystemExit(main())