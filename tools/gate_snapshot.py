#!/usr/bin/env python3
"""Snapshot gate — the hybrid first frame over HTTP, then the live channel.

What it proves (docs/ideas/static-materializer.md, first cut):
  - the page boots in hybrid mode: the structure frame comes from `/_reflux/frame` -> `/cache/<hash>.json`
    and renders before any socket opens (the static text is on screen);
  - the WebSocket hello carries the structure hash, so the server's draw sends only the dynamic seed
    frame — the structure frame is never re-sent over the socket;
  - the per-member price arrives through that seed and a click's uplink still travels the socket and
    updates the slot;
  - no console errors.

    python3 tools/gate_snapshot.py

Needs the renderer bundle installed (`python3 tools/vendor.py fetch`). Exit code 0 = gate passed.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import console_errors, open_page, report

from reflux import App, Context, signals
from reflux.sdk import h


def build_app(directory: Path) -> tuple[App, dict]:
    app = App(mode="hybrid", cache_dir=directory)
    state = {"hits": 0}

    @app.page("/goods/{gid}", title="商品", pure=True)
    def goods(ctx: Context, match):
        price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(
            lambda value: h.text(f"¥{value}")
        )
        return h.frame(
            h.text("机械键盘", variant="heading-1"),
            h.text("87 键 · 热插拔", variant="muted"),
            h.frame(source=price.slot, id="goods-price"),
            h.loom(
                h.button("改价"),
                sink=ctx.slot / "goods" / "reprice",
                submit=["button"],
                id="goods-price-set",
            ),
        )

    @app.on("goods.reprice")
    def reprice(ctx: Context, frame: dict) -> None:
        state["hits"] += 1
        (ctx.slot / "goods" / "price").set(99)

    return app, state


def wait_for(predicate, timeout: float = 6.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    directory = Path(tempfile.mkdtemp(prefix="reflux-snapshot-gate-"))
    app, state = build_app(directory)
    checks: list[tuple[str, bool, str]] = []
    try:
        with open_page(path="/goods/1", app=app, settle=0.6) as (cdp, _base):
            text = cdp.eval("document.body.innerText") or ""
            checks.append((
                "the cached structure renders the static content",
                "机械键盘" in text and "87 键 · 热插拔" in text,
                f"text={text[:120]!r}",
            ))
            priced = wait_for(lambda: "¥79" in str(cdp.eval("document.body.innerText") or ""))
            checks.append((
                "the dynamic slot arrives through the live seed",
                bool(priced and "¥79" in str(cdp.eval("document.body.innerText") or "")),
                f"text={str(cdp.eval('document.body.innerText') or '')[:120]!r}",
            ))
            sent = [payload for kind, payload in app.log if kind == "send" and isinstance(payload, list)]
            structure_sent = any(
                op.get("action") == "create" or op.get("slot") == "routes"
                for frame in sent
                for op in frame
            )
            checks.append((
                "the hello hash skips the structure frame over the socket",
                bool(sent) and not structure_sent,
                f"sent={len(sent)} frames, structure={structure_sent}",
            ))
            entry = app.snapshots.index.lookup("/goods/{gid}", ("1",)) if app.snapshots else None
            checks.append((
                "the frame entry materialized an index entry",
                entry is not None,
                f"entry={(entry or '')[:16]}",
            ))

            cdp.click_js(
                "Array.from(document.querySelectorAll('button')).find((b) => b.innerText.trim() === '改价')"
            )
            clicked = wait_for(lambda: state["hits"] > 0)
            checks.append((
                "a click still travels the socket uplink",
                bool(clicked and state["hits"] > 0),
                f"hits={state['hits']}",
            ))
            errors = console_errors(cdp)
            checks.append(("no console errors", not errors, f"errors={errors[:2]}"))
    finally:
        app.stop()

    return report(checks, gate="SNAPSHOT GATE")


if __name__ == "__main__":
    raise SystemExit(main())
