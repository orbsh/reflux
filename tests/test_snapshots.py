"""Snapshot frames: pure routes, materialization, the cache table and the HTTP entries.

The structure frame is what a route key determines; the slot writes a page emits stay dynamic.
These tests pin the contract without a browser: what gets materialized and hashed, what is never
cached (404s, failures, non-pure routes), how the key nests, and what the frame entry / blob tree
answer over HTTP. The client transport adapter is exercised by the browser gate.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from reflux import App, signals
from reflux.protocol import CACHE_PATH, FRAME_PATH, ROUTES_SLOT
from reflux.sdk import h
from reflux.snapshots import (
    LocalBlobStore,
    MemoryBlobStore,
    MemoryRouteIndex,
    SnapshotCache,
    frame_bytes,
    pure_policy,
    query_key,
)
from reflux.wire import draw
from tests.fakes import FakeDevice, run_sync


def fresh_app(**kwargs) -> App:
    directory = tempfile.mkdtemp(prefix="reflux-snapshots-")
    kwargs.setdefault("mode", "hybrid")
    kwargs.setdefault("cache_dir", directory)
    return App(**kwargs)


def structure_frame(frames: list[list[dict]]) -> list[dict]:
    return next(
        frame
        for frame in frames
        if any(op.get("action") == "set" and op.get("slot") == ROUTES_SLOT for op in frame)
    )


class TestPurePolicy(unittest.TestCase):
    def route(self, pure: object) -> object:
        built = App()

        class Route:
            path = "/x"

            meta = {"pure": pure}

        return built, Route()

    def test_absent_and_false_are_not_cacheable(self) -> None:
        for missing in (None, False):
            _, route = self.route(missing)
            self.assertIsNone(pure_policy(route))

    def test_true_is_the_default_policy(self) -> None:
        _, route = self.route(True)
        self.assertEqual(pure_policy(route), {"query": False, "mod": None})

    def test_a_dict_carries_the_knobs(self) -> None:
        _, route = self.route({"query": True, "mod": 100})
        self.assertEqual(pure_policy(route), {"query": True, "mod": 100})

    def test_an_unknown_key_is_refused_with_the_route_name(self) -> None:
        _, route = self.route({"queery": True})
        with self.assertRaises(ValueError) as caught:
            pure_policy(route)
        self.assertIn("/x", str(caught.exception))
        self.assertIn("queery", str(caught.exception))

    def test_a_bad_mod_is_refused(self) -> None:
        for value in (0, -1, 1.5, True, "10"):
            _, route = self.route({"mod": value})
            with self.assertRaises(ValueError):
                pure_policy(route)

    def test_the_shape_is_checked(self) -> None:
        _, route = self.route("yes")
        with self.assertRaises(ValueError):
            pure_policy(route)

    def test_validate_routes_fails_at_startup(self) -> None:
        app = fresh_app()

        @app.page("/bad", pure={"unknown": 1})
        def bad(ctx, match):
            return h.frame(h.text("x"))

        with self.assertRaises(ValueError):
            app.snapshots.validate_routes()


class TestStorageSeams(unittest.TestCase):
    def test_local_blob_store_is_content_addressed_and_idempotent(self) -> None:
        directory = Path(tempfile.mkdtemp(prefix="reflux-blobs-"))
        store = LocalBlobStore(directory)
        digest = "a" * 64
        self.assertFalse(store.exists(digest))
        self.assertIsNone(store.get(digest))
        store.put_if_absent(digest, b"first")
        store.put_if_absent(digest, b"second")
        self.assertEqual(store.get(digest), b"first")
        self.assertEqual((directory / f"{digest}.json").read_bytes(), b"first")
        self.assertIsNone(store.get("not-a-digest"))
        self.assertFalse(store.exists("../escape"))
        with self.assertRaises(ValueError):
            store.put_if_absent("short", b"x")

    def test_memory_blob_store(self) -> None:
        store = MemoryBlobStore()
        store.put_if_absent("b" * 64, b"v")
        store.put_if_absent("b" * 64, b"other")
        self.assertEqual(store.get("b" * 64), b"v")
        self.assertTrue(store.exists("b" * 64))

    def test_the_index_nests_one_level_per_param_value(self) -> None:
        index = MemoryRouteIndex()
        index.put("/shop/{shop}/item/{item}", ("s1", "i1"), None, "hash-a")
        index.put("/shop/{shop}/item/{item}", ("s1", "i2"), None, "hash-b")
        index.put("/shop/{shop}/item/{item}", ("s2", "i1"), None, "hash-c")
        self.assertEqual(index.lookup("/shop/{shop}/item/{item}", ("s1", "i1")), "hash-a")
        self.assertEqual(index.lookup("/shop/{shop}/item/{item}", ("s1", "i2")), "hash-b")
        self.assertEqual(index.lookup("/shop/{shop}/item/{item}", ("s2", "i1")), "hash-c")
        self.assertIsNone(index.lookup("/shop/{shop}/item/{item}", ("s3", "i1")))
        self.assertEqual(len(index), 3)

    def test_the_query_is_its_own_dimension_when_declared(self) -> None:
        index = MemoryRouteIndex()
        q1 = query_key({"sort": ["asc"]})
        q2 = query_key({"sort": ["desc"]})
        index.put("/list", (), None, "plain")
        index.put("/list", (), q1, "asc")
        index.put("/list", (), q2, "desc")
        index.put("/list", (), query_key({}), "empty")
        self.assertEqual(index.lookup("/list", (), None), "plain")
        self.assertEqual(index.lookup("/list", (), q1), "asc")
        self.assertEqual(index.lookup("/list", (), q2), "desc")
        self.assertEqual(index.lookup("/list", (), query_key({})), "empty")
        self.assertEqual(
            query_key({"tag": ["a", "b"], "q": ["1"]}),
            (("q", ("1",)), ("tag", ("a", "b"))),
        )

    def test_the_cap_evicts_the_oldest_and_lookup_refreshes(self) -> None:
        index = MemoryRouteIndex(max_entries=2)
        index.put("/p/{id}", ("1",), None, "h1")
        index.put("/p/{id}", ("2",), None, "h2")
        self.assertEqual(index.lookup("/p/{id}", ("1",)), "h1")  # 1 is now the newer one
        index.put("/p/{id}", ("3",), None, "h3")
        self.assertEqual(len(index), 2)
        self.assertEqual(index.lookup("/p/{id}", ("1",)), "h1")
        self.assertIsNone(index.lookup("/p/{id}", ("2",)))
        self.assertEqual(index.lookup("/p/{id}", ("3",)), "h3")

    def test_batch_and_clear(self) -> None:
        index = MemoryRouteIndex()
        index.batch([("/a", ("x",), None, "h1"), ("/a", ("y",), None, "h2")])
        self.assertEqual(index.lookup("/a", ("x",)), "h1")
        self.assertEqual(index.lookup("/a", ("y",)), "h2")
        index.clear()
        self.assertEqual(len(index), 0)
        self.assertIsNone(index.lookup("/a", ("x",)))


class TestMaterialization(unittest.TestCase):
    def build(self) -> tuple[App, dict[str, int]]:
        app = fresh_app()
        calls = {"n": 0}

        @app.page("/goods/{gid}", title="商品", pure=True)
        def goods(ctx, match):
            calls["n"] += 1
            price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(lambda v: h.text(f"¥{v}"))
            return h.frame(
                h.text("机械键盘", variant="heading-1"),
                h.frame(source=price.slot, id="goods-price"),
                h.loom(h.button("下单"), sink=ctx.slot / "goods" / "buy", submit=["button"], id="goods-buy"),
            )

        @app.on("goods.buy")
        def buy(ctx, frame):
            pass

        return app, calls

    def test_the_structure_frame_is_hashed_and_the_seed_is_left_out(self) -> None:
        app, calls = self.build()
        digest = run_sync(app.snapshots.resolve("/goods/1"))
        self.assertIsNotNone(digest)
        blob = app.snapshots.blobs.get(digest)
        self.assertEqual(hashlib.sha256(blob).hexdigest(), digest)  # the blob is its own digest
        frame = json.loads(blob)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in frame],
            [("create", ""), ("set", ROUTES_SLOT)],
        )
        self.assertNotIn("¥79", blob.decode())  # the price is a seed, not in the structure frame
        self.assertIn("机械键盘", blob.decode())  # the static part is a node default
        self.assertTrue(
            all(not (op["action"] == "set" and op["slot"] == "goods.price") for op in frame)
        )
        self.assertEqual(calls["n"], 2)  # the birth check drew once more

    def test_a_second_lookup_does_not_draw(self) -> None:
        app, calls = self.build()
        first = run_sync(app.snapshots.resolve("/goods/1"))
        second = run_sync(app.snapshots.resolve("/goods/1"))
        self.assertEqual(first, second)
        self.assertEqual(calls["n"], 2)

    def test_different_params_are_different_entries(self) -> None:
        app, calls = self.build()
        one = run_sync(app.snapshots.resolve("/goods/1"))
        two = run_sync(app.snapshots.resolve("/goods/2"))
        self.assertNotEqual(one, two)
        self.assertEqual(
            app.snapshots.index.lookup("/goods/{gid}", ("1",)),
            one,
        )
        self.assertEqual(calls["n"], 4)

    def test_a_non_pure_route_is_never_materialized(self) -> None:
        app = fresh_app()
        calls = {"n": 0}

        @app.page("/plain")
        def plain(ctx, match):
            calls["n"] += 1
            return h.frame(h.text("plain"))

        run_sync(app.snapshots.resolve("/plain"))
        self.assertEqual(calls["n"], 0)
        self.assertEqual(run_sync(app.snapshots.resolve("/missing")), None)
        self.assertEqual(calls["n"], 0)

    def test_a_page_that_draws_nothing_is_not_cached(self) -> None:
        app = fresh_app()

        @app.page("/empty", pure=True)
        def empty(ctx, match):
            return None

        self.assertIsNone(run_sync(app.snapshots.resolve("/empty")))
        self.assertEqual(len(app.snapshots.index), 0)

    def test_a_raising_handler_is_a_miss_not_a_crash(self) -> None:
        app = fresh_app()

        @app.page("/boom", pure=True)
        def boom(ctx, match):
            raise RuntimeError("nope")

        self.assertIsNone(run_sync(app.snapshots.resolve("/boom")))
        self.assertEqual(len(app.snapshots.index), 0)
        self.assertTrue(any("snapshot materialize" in line for line in app.dests.log))

    def test_the_birth_check_warns_when_the_structure_moves(self) -> None:
        app = fresh_app()
        counter = {"n": 0}

        @app.page("/drift", pure=True)
        def drift(ctx, match):
            counter["n"] += 1
            return h.frame(h.text(f"call {counter['n']}"))

        digest = run_sync(app.snapshots.resolve("/drift"))
        self.assertIsNotNone(digest)  # the first frame is kept; only the warning is loud
        self.assertEqual(app.snapshots.mismatches, 1)
        self.assertTrue(any("birth check" in line for line in app.dests.log))

    def test_the_query_joins_the_key_only_when_declared(self) -> None:
        app = fresh_app()

        @app.page("/list", pure={"query": True})
        def listing(ctx, match):
            picked = ctx.query.get("sort", ["asc"])[0]
            return h.frame(h.text(f"sorted {picked}"))

        asc = run_sync(app.snapshots.resolve("/list", {"sort": ["asc"]}))
        desc = run_sync(app.snapshots.resolve("/list", {"sort": ["desc"]}))
        self.assertNotEqual(asc, desc)
        self.assertEqual(run_sync(app.snapshots.resolve("/list", {"sort": ["asc"]})), asc)
        self.assertIn("sorted asc", app.snapshots.blobs.get(asc).decode())
        self.assertIn("sorted desc", app.snapshots.blobs.get(desc).decode())

    def test_the_cap_bounds_the_route_keys(self) -> None:
        app, calls = self.build()
        app.snapshots.index = MemoryRouteIndex(max_entries=2)
        run_sync(app.snapshots.resolve("/goods/1"))
        run_sync(app.snapshots.resolve("/goods/2"))
        run_sync(app.snapshots.resolve("/goods/3"))
        self.assertEqual(len(app.snapshots.index), 2)
        self.assertIsNone(app.snapshots.index.lookup("/goods/{gid}", ("1",)))
        self.assertIsNotNone(app.snapshots.index.lookup("/goods/{gid}", ("3",)))

    def test_app_mode_is_validated(self) -> None:
        with self.assertRaises(ValueError):
            App(mode="static")
        self.assertIsNone(App().snapshots)
        self.assertIsNone(App(mode="dynamic").snapshots)


class TestTheHttpEntries(unittest.TestCase):
    class Served:
        def __init__(self, app: App) -> None:
            self.app = app
            self.server = app.make_server(0)
            self.host, self.port = self.server.server_address[:2]
            threading.Thread(target=self.server.serve_forever, daemon=True).start()

        def request(self, path: str, method: str = "GET") -> tuple[int, dict[str, str], bytes]:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
            conn.request(method, path)
            answer = conn.getresponse()
            body = answer.read()
            headers = {key.lower(): value for key, value in answer.getheaders()}
            conn.close()
            return answer.status, headers, body

        def close(self) -> None:
            self.server.shutdown()
            self.server.server_close()
            self.app.stop()

    def make_app(self, pure: object = True) -> tuple[App, dict[str, int]]:
        app = fresh_app()
        calls = {"n": 0}

        @app.page("/goods/{gid}", title="商品", pure=pure)
        def goods(ctx, match):
            calls["n"] += 1
            price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(lambda v: h.text(f"¥{v}"))
            return h.frame(
                h.text("机械键盘", variant="heading-1"),
                h.frame(source=price.slot, id="goods-price"),
            )

        return app, calls

    def test_boot_advertises_the_frame_entry_only_in_hybrid(self) -> None:
        dynamic = App()
        self.assertEqual(dynamic.boot(), {"upload": None})
        app, _ = self.make_app()
        self.assertEqual(app.boot()["snapshot"], {"entry": FRAME_PATH})

    def test_frame_entry_redirects_and_the_blob_is_immutable(self) -> None:
        app, calls = self.make_app()
        served = self.Served(app)
        try:
            status, headers, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertIn("max-age=30", headers["cache-control"])
            digest = headers["x-reflux-hash"]
            self.assertEqual(headers["location"], f"{CACHE_PATH}{digest}.json")
            self.assertEqual(calls["n"], 2)

            status, headers, body = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(headers["cache-control"], "public, max-age=31536000, immutable")
            self.assertEqual(headers["x-reflux-hash"], digest)
            self.assertEqual(hashlib.sha256(body).hexdigest(), digest)

            # a hit does not draw again
            status, again, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertEqual(again["location"], f"{CACHE_PATH}{digest}.json")
            self.assertEqual(calls["n"], 2)
        finally:
            served.close()

    def test_a_non_pure_or_unknown_route_answers_404_for_the_frame(self) -> None:
        app, calls = self.make_app(pure=False)
        served = self.Served(app)
        try:
            self.assertEqual(served.request(FRAME_PATH + "/goods/1")[0], 404)
            self.assertEqual(served.request(FRAME_PATH + "/nope")[0], 404)
            self.assertEqual(calls["n"], 0)
        finally:
            served.close()

    def test_a_page_still_answers_no_cache(self) -> None:
        app, _ = self.make_app()
        served = self.Served(app)
        try:
            status, headers, body = served.request("/")
            self.assertEqual(status, 200)
            self.assertEqual(headers["cache-control"], "no-cache")
            self.assertIn(b"<!DOCTYPE html>", body)
        finally:
            served.close()

    def test_the_frame_entry_and_blobs_are_gets(self) -> None:
        app, _ = self.make_app()
        served = self.Served(app)
        try:
            self.assertEqual(served.request(FRAME_PATH + "/goods/1", "POST")[0], 405)
            self.assertEqual(served.request(CACHE_PATH + "0" * 64 + ".json")[0], 404)
            self.assertEqual(served.request(CACHE_PATH + "nope.json")[0], 404)
            self.assertEqual(served.request(CACHE_PATH + "0" * 64 + ".json", "POST")[0], 405)
        finally:
            served.close()

    def test_a_dynamic_app_has_no_frame_entry(self) -> None:
        app = App()
        served = self.Served(app)
        try:
            self.assertEqual(served.request(FRAME_PATH + "/goods/1")[0], 404)
        finally:
            served.close()


class TestHelloVersionAlignment(unittest.TestCase):
    def build(self) -> tuple[App, str]:
        app = fresh_app()

        @app.page("/goods/{gid}", pure=True)
        def goods(ctx, match):
            price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(lambda v: h.text(f"¥{v}"))
            return h.frame(
                h.text("机械键盘", variant="heading-1"),
                h.frame(source=price.slot, id="goods-price"),
            )

        digest = run_sync(app.snapshots.resolve("/goods/1"))
        return app, digest

    def hello(self, app: App, data: dict) -> FakeDevice:
        device = FakeDevice(path="/goods/1", app=app)
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": data}))
        return device

    def test_a_matching_snapshot_sends_only_the_seeds(self) -> None:
        app, digest = self.build()
        device = self.hello(app, {"path": "/goods/1", "snapshot": digest})
        self.assertEqual(len(device.frames), 1)
        ops = device.frames[0]
        self.assertEqual([(op["action"], op["slot"]) for op in ops], [("set", "goods.price")])
        self.assertIsNone(device.snapshot)  # consumed by the first draw

    def test_a_stale_or_missing_snapshot_sends_the_structure(self) -> None:
        app, digest = self.build()
        for data in ({"path": "/goods/1", "snapshot": "f" * 64}, {"path": "/goods/1"}):
            device = self.hello(app, data)
            self.assertEqual(len(device.frames), 2)
            self.assertEqual(
                [(op["action"], op["slot"]) for op in device.frames[-1]],
                [("create", ""), ("set", ROUTES_SLOT)],
            )
            self.assertEqual(
                hashlib.sha256(frame_bytes(device.frames[-1])).hexdigest(), digest
            )

    def test_a_later_draw_sends_the_structure_again(self) -> None:
        app, digest = self.build()
        device = self.hello(app, {"path": "/goods/1", "snapshot": digest})
        before = len(device.frames)
        device.shell_drawn = True
        run_sync(app._draw(device))
        self.assertEqual(len(device.frames), before + 1)
        # shell is already drawn on this client, so the turn is only the routes write
        self.assertEqual(
            [(op["action"], op["slot"]) for op in device.frames[-1]], [("set", ROUTES_SLOT)]
        )

    def test_dynamic_mode_ignores_a_snapshot_field(self) -> None:
        app = App()

        @app.page("/goods/{gid}", pure=True)
        def goods(ctx, match):
            return h.frame(h.text("x"))

        device = self.hello(app, {"path": "/goods/1", "snapshot": "f" * 64})
        self.assertEqual(len(device.frames), 1)  # the structure still goes out (create + set routes)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in device.frames[0]],
            [("create", ""), ("set", ROUTES_SLOT)],
        )


if __name__ == "__main__":
    unittest.main()
