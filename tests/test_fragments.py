"""Fragment cache entries: pure islands materialized as their own content-addressed frames.

A pure page keeps a slot placeholder for a `pure=True` island; the page manifest names the
fragment entries and the fragment blob is one `set(slot, node)` frame keyed by island name +
canonical props. These tests pin the identity, the page-hash independence, live seed writes, the
HTTP entries, static mode, invalidation and audit without a browser.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from reflux import App, acc as acc_codec, signals
from reflux.protocol import CACHE_PATH, FRAGMENT_PATH, MANIFEST_PATH, ROUTES_SLOT, content_digest
from reflux.sdk import h
from reflux.snapshots import island_pure_policy, frame_bytes
from tests.fakes import FakeDevice, run_sync


def fresh_app(**kwargs) -> App:
    directory = tempfile.mkdtemp(prefix="reflux-fragments-")
    kwargs.setdefault("mode", "hybrid")
    kwargs.setdefault("cache_dir", directory)
    return App(**kwargs)


class Served:
    def __init__(self, app: App) -> None:
        self.app = app
        self.server = app.make_server(0)
        self.host, self.port = self.server.server_address[:2]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def request(
        self, path: str, method: str = "GET", body: bytes | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        conn.request(method, path, body=body)
        answer = conn.getresponse()
        payload = answer.read()
        headers = {key.lower(): value for key, value in answer.getheaders()}
        conn.close()
        return answer.status, headers, payload

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.app.stop()


class TestPureIslandDeclaration(unittest.TestCase):
    def test_pure_island_policy_is_recorded(self) -> None:
        app = fresh_app()

        @app.island(pure=True)
        def promo(scope, props):
            return h.text("x")

        self.assertEqual(island_pure_policy(promo), {"query": False, "mod": None})
        self.assertEqual(app.islands["promo"], promo)

    def test_pure_island_policy_accepts_mod(self) -> None:
        app = fresh_app()

        @app.island("layout.promo", pure={"mod": 5})
        def promo(scope, props):
            return h.text("x")

        self.assertEqual(island_pure_policy(promo), {"query": False, "mod": 5})

    def test_invalid_pure_island_policy_fails_at_declaration(self) -> None:
        app = fresh_app()
        with self.assertRaises(ValueError) as caught:
            @app.island(pure={"unknown": 1})
            def bad(scope, props):
                return h.text("x")
        self.assertIn("unknown", str(caught.exception))

    def test_non_pure_island_has_no_policy(self) -> None:
        app = fresh_app()

        @app.island()
        def plain(scope, props):
            return h.text("x")

        self.assertIsNone(island_pure_policy(plain))


class TestFragmentMaterialization(unittest.TestCase):
    def build(self, *, mode: str = "hybrid", page_pure: bool = True):
        app = fresh_app(mode=mode)
        calls = {"page": 0, "frag": 0, "badge": "推荐"}

        @app.island(pure=True)
        def promo(scope, props):
            calls["frag"] += 1
            label = scope.signal(
                "label",
                props["label"],
                render=lambda value: h.text(str(value), id="promo-value"),
            )
            return h.frame(
                h.text(calls["badge"], id="promo-badge"),
                h.text(id="promo-live", slot={'value': label.slot}),
            )

        @app.page("/home", pure=page_pure)
        def home(ctx, match):
            calls["page"] += 1
            return h.frame(
                h.text("首页", variant="heading-1"),
                h.island(promo, key="promo", props={"label": "A"}),
            )

        return app, calls, promo

    def test_page_keeps_a_placeholder_and_the_fragment_is_separate(self) -> None:
        app, calls, _ = self.build()
        digest = run_sync(app.snapshots.resolve("/home"))
        self.assertIsNotNone(digest)
        page_ops = acc_codec.decode_frame(app.snapshots.blobs.get(digest))
        page_text = json.dumps(page_ops, ensure_ascii=False)
        self.assertEqual([(op["action"], op["slot"]) for op in page_ops], [("create", ""), ("set", ROUTES_SLOT)])
        self.assertIn("__fragments__.promo.", page_text)
        self.assertNotIn("推荐", page_text)

        manifest = run_sync(app.snapshots.manifest("/home"))
        self.assertEqual(len(manifest), 1)
        ref = manifest[0]
        self.assertEqual(ref["island"], "promo")
        key = ref["key"]
        self.assertEqual(ref["slot"], f"__fragments__.promo.{key}")
        self.assertEqual(ref["entry"], f"{FRAGMENT_PATH}/promo/{key}")

        fragment_digest = run_sync(app.snapshots.resolve_fragment("promo", key))
        self.assertIsNotNone(fragment_digest)
        raw = app.snapshots.blobs.get(fragment_digest)
        self.assertEqual(content_digest(raw), fragment_digest)
        fragment_ops = acc_codec.decode_frame(raw)
        self.assertEqual(len(fragment_ops), 1)
        self.assertEqual(fragment_ops[0]["action"], "set")
        self.assertEqual(fragment_ops[0]["slot"], ref["slot"])
        frag_text = json.dumps(fragment_ops, ensure_ascii=False)
        self.assertIn("推荐", frag_text)
        self.assertIn(f'"{ref["slot"]}.label"', frag_text)
        self.assertEqual(calls["frag"], 2)  # the fragment birth check drew twice

    def test_a_fragment_index_entry_is_authoritative_without_probing_the_blob(self) -> None:
        app, calls, _ = self.build()
        run_sync(app.snapshots.resolve("/home"))
        manifest = run_sync(app.snapshots.manifest("/home"))
        key = manifest[0]["key"]
        digest = run_sync(app.snapshots.resolve_fragment("promo", key))
        (Path(app.snapshots.blobs.directory) / f"{digest}.acc").unlink()
        self.assertEqual(run_sync(app.snapshots.resolve_fragment("promo", key)), digest)
        self.assertEqual(calls["frag"], 2, "the fragment lookup did not rematerialize")
        self.assertIsNone(app.snapshots.blobs.get(digest))

    def test_same_island_and_props_share_a_fragment_across_pages(self) -> None:
        app, _calls, _ = self.build()

        @app.page("/other", pure=True)
        def other(ctx, match):
            return h.frame(
                h.text("其他"),
                h.island(promo_ref(app), key="different-key", props={"label": "A"}),
            )

        first = run_sync(app.snapshots.resolve("/home"))
        second = run_sync(app.snapshots.resolve("/other"))
        self.assertNotEqual(first, second)
        m_home = run_sync(app.snapshots.manifest("/home"))
        m_other = run_sync(app.snapshots.manifest("/other"))
        self.assertEqual(m_home[0]["slot"], m_other[0]["slot"])
        self.assertEqual(m_home[0]["key"], m_other[0]["key"])
        self.assertEqual(m_home[0]["entry"], m_other[0]["entry"])
        self.assertNotIn("/home", m_home[0]["slot"])
        self.assertNotIn("/other", m_home[0]["slot"])
        self.assertEqual(len(app.snapshots.fragments), 1)
        f1 = run_sync(app.snapshots.resolve_fragment("promo", m_home[0]["key"]))
        f2 = run_sync(app.snapshots.resolve_fragment("promo", m_other[0]["key"]))
        self.assertEqual(f1, f2)

    def test_different_props_are_different_fragments(self) -> None:
        app = fresh_app()

        @app.island(pure=True)
        def promo(scope, props):
            return h.text(props["label"])

        @app.page("/home", pure=True)
        def home(ctx, match):
            return h.frame(
                h.island(promo, key="a", props={"label": "A"}),
                h.island(promo, key="b", props={"label": "B"}),
            )

        run_sync(app.snapshots.resolve("/home"))
        manifest = run_sync(app.snapshots.manifest("/home"))
        self.assertEqual(len(manifest), 2)
        self.assertNotEqual(manifest[0]["slot"], manifest[1]["slot"])
        self.assertNotEqual(manifest[0]["key"], manifest[1]["key"])
        digests = {
            run_sync(app.snapshots.resolve_fragment("promo", ref["key"]))
            for ref in manifest
        }
        self.assertEqual(len(digests), 2)

    def test_page_hash_survives_fragment_content_change_and_invalidation(self) -> None:
        app, calls, _ = self.build()
        page_digest = run_sync(app.snapshots.resolve("/home"))
        manifest = run_sync(app.snapshots.manifest("/home"))
        key = manifest[0]["key"]
        old_fragment = run_sync(app.snapshots.resolve_fragment("promo", key))
        old_blob = app.snapshots.blobs.get(old_fragment)

        calls["badge"] = "新版"
        self.assertTrue(app.snapshots.delete_fragment("promo", key))
        self.assertEqual(run_sync(app.snapshots.resolve("/home")), page_digest)
        self.assertEqual(run_sync(app.snapshots.manifest("/home")), manifest)
        new_fragment = run_sync(app.snapshots.resolve_fragment("promo", key))
        self.assertNotEqual(new_fragment, old_fragment)
        self.assertIn(
            "新版",
            json.dumps(acc_codec.decode_frame(app.snapshots.blobs.get(new_fragment)), ensure_ascii=False),
        )
        self.assertEqual(app.snapshots.blobs.get(old_fragment), old_blob)

    def test_delete_fragment_by_name_drops_all_keys_and_rematerializes(self) -> None:
        app = fresh_app()

        @app.island(pure=True)
        def promo(scope, props):
            return h.text(props["label"])

        @app.page("/home", pure=True)
        def home(ctx, match):
            return h.frame(
                h.island(promo, key="a", props={"label": "A"}),
                h.island(promo, key="b", props={"label": "B"}),
            )

        run_sync(app.snapshots.resolve("/home"))
        manifest = run_sync(app.snapshots.manifest("/home"))
        self.assertEqual(app.snapshots.delete_fragment("promo"), 2)
        self.assertEqual(len(app.snapshots.fragments), 0)
        for ref in manifest:
            digest = run_sync(app.snapshots.resolve_fragment("promo", ref["key"]))
            self.assertIsNotNone(digest)

    def test_non_pure_island_still_expands_inline(self) -> None:
        app, calls, _ = self.build(page_pure=False)
        device = FakeDevice(path="/home", app=app)
        run_sync(app._draw(device))
        structure = next(
            frame
            for frame in device.frames
            if any(op.get("action") == "set" and op.get("slot") == ROUTES_SLOT for op in frame)
        )
        text = json.dumps(acc_codec.decode_frame(frame_bytes(structure)), ensure_ascii=False)
        self.assertIn("推荐", text)
        self.assertNotIn("__fragments__", text)
        self.assertIsNone(run_sync(app.snapshots.resolve("/home")))

    def test_dynamic_mode_expands_pure_islands_inline(self) -> None:
        app, _calls, _ = self.build(mode="dynamic")
        device = FakeDevice(path="/home", app=app)
        run_sync(app._draw(device))
        structure = next(
            frame
            for frame in device.frames
            if any(op.get("action") == "set" and op.get("slot") == ROUTES_SLOT for op in frame)
        )
        text = json.dumps(structure, ensure_ascii=False)
        self.assertIn("推荐", text)
        self.assertNotIn("__fragments__", text)


def promo_ref(app: App):
    return app.islands["promo"]


class TestLiveSeedsAndHTTP(unittest.TestCase):
    def build(self):
        app = fresh_app()
        state = {"badge": "推荐"}

        @app.island(pure=True)
        def promo(scope, props):
            label = scope.signal(
                "label",
                props["label"],
                render=lambda value: h.text(str(value), id="promo-value"),
            )
            return h.frame(
                h.text(state["badge"], id="promo-badge"),
                h.text(id="promo-live", slot={'value': label.slot}),
            )

        @app.page("/home", pure=True)
        def home(ctx, match):
            return h.frame(
                h.text("首页", variant="heading-1"),
                h.island(promo, key="promo", props={"label": "A"}),
            )

        @app.page("/empty", pure=True)
        def empty(ctx, match):
            return h.frame(h.text("空"))

        return app, state

    def test_live_draw_emits_fragment_seed_and_matching_page_skips_structure(self) -> None:
        app, _state = self.build()
        digest = run_sync(app.snapshots.resolve("/home"))
        device = FakeDevice(path="/home", app=app)
        run_sync(
            app.dests.dispatch(
                device,
                {"dest": "reflux:hello", "data": {"path": "/home", "snapshot": digest}},
            )
        )
        self.assertEqual(len(device.frames), 1)
        ops = device.frames[0]
        self.assertEqual(ops[0]["action"], "set")
        self.assertTrue(ops[0]["slot"].startswith("__fragments__.promo."))
        self.assertTrue(ops[0]["slot"].endswith(".label"))
        self.assertIn("A", json.dumps(ops, ensure_ascii=False))
        self.assertEqual(len(device.island_fragments), 1)

        stale = FakeDevice(path="/home", app=app)
        run_sync(app.dests.dispatch(stale, {"dest": "reflux:hello", "data": {"path": "/home"}}))
        self.assertEqual(len(stale.frames), 2)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in stale.frames[-1]],
            [("create", ""), ("set", ROUTES_SLOT)],
        )
        self.assertEqual(content_digest(frame_bytes(stale.frames[-1])), digest)

    def test_http_manifest_and_fragment_entries(self) -> None:
        app, _state = self.build()
        served = Served(app)
        try:
            status, _, payload = served.request(MANIFEST_PATH + "/home")
            self.assertEqual(status, 200)
            body = json.loads(payload)
            self.assertEqual(len(body["fragments"]), 1)
            ref = body["fragments"][0]
            self.assertEqual(ref["island"], "promo")
            self.assertEqual(ref["entry"], f"{FRAGMENT_PATH}/promo/{ref['key']}")

            status, headers, _ = served.request(ref["entry"])
            self.assertEqual(status, 302)
            self.assertIn("max-age=30", headers["cache-control"])
            digest = headers["x-reflux-hash"]
            self.assertEqual(headers["location"], f"{CACHE_PATH}{digest}.acc")

            status, blob_headers, blob = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(blob_headers["cache-control"], "public, max-age=31536000, immutable")
            self.assertEqual(blob_headers["x-reflux-hash"], digest)
            self.assertEqual(content_digest(blob), digest)
            ops = acc_codec.decode_frame(blob)
            self.assertEqual(ops[0]["action"], "set")
            self.assertEqual(ops[0]["slot"], ref["slot"])

            status, headers, payload = served.request(MANIFEST_PATH + "/empty")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(payload), {"fragments": []})
            self.assertIn("max-age=30", headers["cache-control"])

            status, _, _ = served.request(MANIFEST_PATH + "/missing")
            self.assertEqual(status, 404)
            status, _, _ = served.request(FRAGMENT_PATH + "/promo/" + "0" * 22)
            self.assertEqual(status, 404)
            status, _, _ = served.request(FRAGMENT_PATH + "/promo/not-a-hash")
            self.assertEqual(status, 404)
            status, _, _ = served.request(MANIFEST_PATH + "/home", "POST")
            self.assertEqual(status, 405)
            status, _, _ = served.request(ref["entry"], "POST")
            self.assertEqual(status, 405)
        finally:
            served.close()

    def test_http_manifest_404s_for_non_pure_page(self) -> None:
        app, _state = self.build()

        @app.page("/plain")
        def plain(ctx, match):
            return h.frame(h.text("plain"))

        served = Served(app)
        try:
            status, _, _ = served.request(MANIFEST_PATH + "/plain")
            self.assertEqual(status, 404)
        finally:
            served.close()

    def test_fragment_audit_uses_the_adaptive_factor_and_keeps_the_old_blob(self) -> None:
        app, state = self.build()
        app.snapshots.warn_interval = 0.0
        run_sync(app.snapshots.resolve("/home"))
        manifest = run_sync(app.snapshots.manifest("/home"))
        key = manifest[0]["key"]
        old_fragment = run_sync(app.snapshots.resolve_fragment("promo", key))

        state["badge"] = "漂移"
        for _ in range(8):
            checked = run_sync(app.snapshots.audit_once(budget=8))
            if not checked:
                break
            if any(
                line.startswith("snapshot audit: ") and '"fragment:promo"' in line
                for line in app.dests.log
            ):
                break
        self.assertTrue(
            any(
                line.startswith("snapshot audit: ") and '"fragment:promo"' in line
                for line in app.dests.log
            ),
            app.dests.log,
        )
        fragment_key = ("fragment:promo", (key,), None)
        self.assertLess(app.snapshots.audit_factor(fragment_key), 1.0)
        self.assertEqual(run_sync(app.snapshots.resolve_fragment("promo", key)), old_fragment)


class TestStaticFragments(unittest.TestCase):
    def build(self):
        app = fresh_app(mode="static")

        @app.island(pure=True)
        def promo(scope, props):
            return h.loom(
                h.text(props["label"]),
                h.button("买"),
                submit=["button"],
                id="promo-buy",
                dest={'value': app.slot / "shop" / "buy"},
            )

        @app.on("shop.buy")
        def buy(ctx, frame):
            pass

        @app.page("/home", pure=True)
        def home(ctx, match):
            return h.frame(h.text("首页"), h.island(promo, key="promo", props={"label": "A"}))

        return app

    def test_static_serves_manifest_and_fragment_blob(self) -> None:
        app = self.build()
        served = Served(app)
        try:
            status, _, payload = served.request(MANIFEST_PATH + "/home")
            self.assertEqual(status, 200)
            ref = json.loads(payload)["fragments"][0]
            self.assertEqual(ref["island"], "promo")
            status, headers, _ = served.request(ref["entry"])
            self.assertEqual(status, 302)
            status, _, blob = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(acc_codec.decode_frame(blob)[0]["slot"], ref["slot"])
        finally:
            served.close()


if __name__ == "__main__":
    unittest.main()
