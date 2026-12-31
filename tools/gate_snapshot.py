#!/usr/bin/env python3
"""Snapshot gate — hybrid cache + live socket, then the static mode (fetch + POST only).

What it proves (docs/ideas/static-materializer.md):
  hybrid
  - the page boots with the structure frame from `/_reflux/frame` -> `/cache/<hash>.acc` and
    renders it before any socket opens;
  - the WebSocket hello carries the structure hash, so the server's draw sends only the dynamic
    seed frame — the structure frame is never re-sent over the socket;
  - the per-member price arrives through that seed and a click's uplink still travels the socket;
  static
  - the page renders its cached structure with no socket; there is no WebSocket channel to connect;
  - a click's uplink is a POST whose response updates the slot;
  - the frame entry materialised an index entry; no console errors in either mode.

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
    state = {"hits": 0, "list": 0}

    @app.island(pure=True)
    def promo(scope, props):
        return h.frame(
            h.text("推荐片段", variant="muted", id="promo-title"),
            h.text(props["tag"], variant="muted", id="promo-tag"),
        )

    @app.page("/goods/{gid}", title="商品", pure=True)
    def goods(ctx: Context, match):
        price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(
            lambda value: h.text(f"¥{value}")
        )
        return h.frame(
            h.text("机械键盘", variant="heading-1"),
            h.text("87 键 · 热插拔", variant="muted"),
            h.island(promo, key="promo", props={"tag": "热门"}),
            h.frame(id="goods-price", slot={'value': price.slot}),
            h.loom(
                h.button("改价"),
                submit=["button"],
                id="goods-price-set",
                dest={'value': ctx.slot / "goods" / "reprice"},
            ),
            h.link("列表", href="list", id="to-list"),
        )

    @app.page("/list", title="列表", pure=True)
    def listing(ctx, match):
        state["list"] += 1
        return h.frame(
            h.text("列表页", variant="heading-1"),
            h.link("机械键盘", href="goods/1", id="to-goods"),
        )

    @app.on("goods.reprice")
    def reprice(ctx: Context, frame: dict) -> None:
        state["hits"] += 1
        (ctx.slot / "goods" / "price").set(99)

    return app, state


def build_static_app(directory: Path) -> tuple[App, dict]:
    app = App(mode="static", cache_dir=directory)
    state = {"hits": 0}

    @app.island(pure=True)
    def badge(scope, props):
        return h.frame(
            h.text("静态片段", variant="muted", id="static-frag"),
            h.text(props["tag"], variant="muted", id="static-frag-tag"),
        )

    @app.page("/item/{iid}", title="商品", pure=True)
    def item(ctx: Context, match):
        price = signals.Signal(0).bind(ctx.slot / "item" / "price").view(
            lambda value: h.text(f"¥{value}")
        )
        return h.frame(
            h.text("静态页", variant="heading-1"),
            h.text("无 socket · POST 上行", variant="muted"),
            h.island(badge, key="badge", props={"tag": "片段"}),
            h.frame(id="item-price", slot={'value': price.slot}),
            h.loom(
                h.button("查询价格"),
                submit=["button"],
                id="item-price-refresh",
                dest={'value': ctx.slot / "item" / "price" / "refresh"},
            ),
        )

    @app.on("item.price.refresh")
    def refresh(ctx: Context, frame: dict) -> None:
        state["hits"] += 1
        (ctx.slot / "item" / "price").set(99)

    return app, state


def wait_for(predicate, timeout: float = 6.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    checks: list[tuple[str, bool, str]] = []

    directory = Path(tempfile.mkdtemp(prefix="reflux-snapshot-gate-"))
    app, state = build_app(directory)
    try:
        with open_page(path="/goods/1", app=app, settle=0.6) as (cdp, _base):
            fragment_loaded = wait_for(
                lambda: "推荐片段" in str(cdp.eval("document.body.innerText") or "")
            )
            text = cdp.eval("document.body.innerText") or ""
            checks.append((
                "the cached structure renders the static content",
                bool(
                    fragment_loaded
                    and "机械键盘" in text
                    and "87 键 · 热插拔" in text
                    and "推荐片段" in text
                    and "热门" in text
                ),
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

            # 混合模式页内导航：相对 href（base 解析）也走缓存页面，壳不动、不整页刷新；
            # 静态纯页面第二次进入不应再跑页面 handler。
            cdp.eval("window.__alive = 1; window.__shell = document.getElementById('shell')")
            cdp.click_js("document.getElementById('to-list')")
            listed = wait_for(
                lambda: "/list" in (cdp.eval("location.pathname") or "")
                and "列表页" in str(cdp.eval("document.body.innerText") or "")
            )
            text = str(cdp.eval("document.body.innerText") or "")
            checks.append((
                "in-app cached navigation swaps the page without a reload",
                bool(
                    listed
                    and "列表页" in text
                    and cdp.eval("window.__alive === 1")
                    and cdp.eval("document.getElementById('shell') === window.__shell")
                ),
                f"path={cdp.eval('location.pathname')!r} text={text[:60]!r}",
            ))
            list_calls = state["list"]
            cdp.click_js("document.getElementById('to-goods')")
            waited = wait_for(
                lambda: "/goods/1" in (cdp.eval("location.pathname") or "")
                and "87 键" in str(cdp.eval("document.body.innerText") or "")
            )
            cdp.click_js("document.getElementById('to-list')")
            again = wait_for(
                lambda: "/list" in (cdp.eval("location.pathname") or "")
                and "列表页" in str(cdp.eval("document.body.innerText") or "")
            )
            checks.append((
                "the static cached page does not run its handler again",
                bool(waited and again and state["list"] == list_calls and list_calls >= 2),
                f"calls={state['list']} before={list_calls}",
            ))
            resources = cdp.eval(
                "JSON.stringify(performance.getEntriesByType('resource').map((r) => r.name))"
            ) or ""
            checks.append((
                "navigation fetched the page entry from the cache",
                "/_reflux/page/list" in resources
                and "/_reflux/page/goods/1" in resources
                and "/_reflux/manifest/goods/1" in resources
                and "/_reflux/fragment/promo/" in resources,
                f"pageEntries={resources.count('_reflux/page/')} fragmentEntries={resources.count('_reflux/fragment/')}",
            ))
            errors = console_errors(cdp)
            checks.append(("no console errors", not errors, f"errors={errors[:2]}"))
    finally:
        app.stop()

    static_directory = Path(tempfile.mkdtemp(prefix="reflux-static-gate-"))
    static_app, static_state = build_static_app(static_directory)
    try:
        with open_page(path="/item/1", app=static_app, settle=0.6) as (cdp, _base):
            fragment_loaded = wait_for(
                lambda: "静态片段" in str(cdp.eval("document.body.innerText") or "")
            )
            text = str(cdp.eval("document.body.innerText") or "")
            checks.append((
                "static mode renders the cached structure without a socket",
                bool(
                    fragment_loaded
                    and "静态页" in text
                    and "无 socket · POST 上行" in text
                    and "静态片段" in text
                    and "片段" in text
                ),
                f"text={text[:120]!r}",
            ))
            static_entry = (
                static_app.snapshots.index.lookup("/item/{iid}", ("1",))
                if static_app.snapshots
                else None
            )
            checks.append((
                "static frame entry materialized an index entry",
                static_entry is not None,
                f"entry={(static_entry or '')[:16]}",
            ))
            cdp.click_js(
                "Array.from(document.querySelectorAll('button')).find((b) => b.innerText.trim() === '查询价格')"
            )
            updated = wait_for(lambda: "¥99" in str(cdp.eval("document.body.innerText") or ""))
            checks.append((
                "static uplink POST returns the slot update",
                bool(updated and static_state["hits"] > 0),
                f"hits={static_state['hits']} text={str(cdp.eval('document.body.innerText') or '')[:80]!r}",
            ))
            errors = console_errors(cdp)
            checks.append((
                "static mode has no console errors",
                not errors,
                f"errors={errors[:2]}",
            ))
    finally:
        static_app.stop()

    return report(checks, gate="SNAPSHOT GATE")


if __name__ == "__main__":
    raise SystemExit(main())
