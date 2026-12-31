"""Snapshot frames: pure routes, materialization, the cache table and the HTTP entries.

The structure frame is what a route key determines; the slot writes a page emits stay dynamic.
These tests pin the contract without a browser: what gets materialized and hashed, what is never
cached (404s, failures, non-pure routes), how the key nests, and what the frame entry / blob tree
answer over HTTP. The client transport adapter is exercised by the browser gate.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from reflux import App, acc as acc_codec, signals
from reflux.protocol import CACHE_PATH, FRAME_PATH, PAGE_PATH, ROUTES_SLOT, UPLINK_PATH, content_digest, parse_digest
from reflux.sdk import h
from reflux.snapshots import (
    LocalBlobStore,
    MemoryBlobStore,
    MemoryRouteIndex,
    SnapshotCache,
    StaticDevice,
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

    def test_query_names_are_a_declared_key_contract(self) -> None:
        _, route = self.route({"query": ["sort", "page"]})
        self.assertEqual(pure_policy(route), {"query": ("page", "sort"), "mod": None})
        _, empty = self.route({"query": []})
        self.assertEqual(pure_policy(empty), {"query": False, "mod": None})

    def test_a_bad_query_contract_is_refused_with_the_route_name(self) -> None:
        for value in ("sort", 1, [1], [""], ["sort", "sort"], {"sort": True}):
            _, route = self.route({"query": value})
            with self.assertRaises(ValueError) as caught:
                pure_policy(route)
            self.assertIn("/x", str(caught.exception))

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
        digest = "a" * 22
        self.assertIsNone(store.get(digest))
        store.put_if_absent(digest, b"first")
        store.put_if_absent(digest, b"second")
        self.assertEqual(store.get(digest), b"first")
        self.assertEqual((directory / f"{digest}.acc").read_bytes(), b"first")

    def test_the_http_boundary_parses_the_digest_token_once(self) -> None:
        self.assertEqual(parse_digest("a" * 22), "a" * 22)
        self.assertIsNone(parse_digest("a" * 64))
        self.assertIsNone(parse_digest("short"))
        self.assertIsNone(parse_digest("../escape"))

    def test_memory_blob_store(self) -> None:
        store = MemoryBlobStore()
        store.put_if_absent("b" * 22, b"v")
        store.put_if_absent("b" * 22, b"other")
        self.assertEqual(store.get("b" * 22), b"v")
        self.assertIsNone(store.get("c" * 22))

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
        self.assertEqual(
            query_key({"sort": ["asc"], "utm": ["x"]}, names=("sort",)),
            (("sort", ("asc",)),),
        )
        self.assertEqual(query_key({"utm": ["x"]}, names=("sort",)), ())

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
                h.frame(id="goods-price", slot={'value': price.slot}),
                h.loom(h.button("下单"), submit=["button"], id="goods-buy", dest={'value': ctx.slot / "goods" / "buy"}),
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
        self.assertIsNotNone(blob)
        self.assertEqual(content_digest(blob), digest)  # the blob is its own digest
        frame = acc_codec.decode_frame(blob)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in frame],
            [("create", ""), ("set", ROUTES_SLOT)],
        )
        text = json.dumps(frame, ensure_ascii=False)
        self.assertNotIn("¥79", text)  # the price is a seed, not in the structure frame
        self.assertIn("机械键盘", text)  # the static part is a node default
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
        self.assertIn("sorted asc", json.dumps(acc_codec.decode_frame(app.snapshots.blobs.get(asc)), ensure_ascii=False))
        self.assertIn("sorted desc", json.dumps(acc_codec.decode_frame(app.snapshots.blobs.get(desc)), ensure_ascii=False))

    def test_declared_query_names_key_the_page_and_undeclared_params_do_not(self) -> None:
        app = fresh_app()
        calls: list[tuple[str, ...]] = []

        @app.page("/list", pure={"query": ["sort"]})
        def listing(ctx, match):
            calls.append(tuple(ctx.query.get("utm", [])))
            picked = ctx.query.get("sort", ["asc"])[0]
            return h.frame(h.text(f"sorted {picked}"))

        asc = run_sync(app.snapshots.resolve("/list", {"sort": ["asc"], "utm": ["1"]}))
        self.assertEqual(len(calls), 2)  # materialize + birth check
        again = run_sync(app.snapshots.resolve("/list", {"utm": ["2"], "sort": ["asc"]}))
        self.assertEqual(again, asc)
        self.assertEqual(len(calls), 2)  # the undeclared utm did not make a new key
        self.assertEqual(calls[0], ("1",))  # the handler still sees the whole request query

        desc = run_sync(app.snapshots.resolve("/list", {"sort": ["desc"]}))
        self.assertNotEqual(desc, asc)
        self.assertEqual(len(calls), 4)

        plain = run_sync(app.snapshots.resolve("/list"))
        self.assertEqual(len(calls), 6)  # no declared parameter is still its own key
        self.assertIsNotNone(plain)

        self.assertTrue(app.snapshots.delete("/list", {"sort": ["asc"], "utm": ["ignored"]}))
        self.assertFalse(app.snapshots.delete("/list", {"sort": ["asc"]}))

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
            App(mode="unknown")
        self.assertIsNone(App().snapshots)
        self.assertIsNone(App(mode="dynamic").snapshots)
        self.assertIsNotNone(App(mode="static", cache_dir=tempfile.mkdtemp()).snapshots)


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
                h.frame(id="goods-price", slot={'value': price.slot}),
            )

        return app, calls

    def test_the_origin_cache_codec_defaults_to_acc_and_json_is_opt_in(self) -> None:
        app, _ = self.make_app()
        self.assertEqual(app.snapshots.codec, "acc")
        digest = run_sync(app.snapshots.resolve("/goods/1"))
        blob = app.snapshots.blobs.get(digest)
        self.assertTrue(blob, "the acc frame is non-empty")
        self.assertEqual(app.snapshots.blob_url(digest), f"{CACHE_PATH}{digest}.acc")

        json_app = fresh_app(cache_codec="json")

        @json_app.page("/goods/{gid}", pure=True)
        def goods(ctx, match):
            return h.frame(h.text("机械键盘"))

        digest = run_sync(json_app.snapshots.resolve("/goods/1"))
        blob = json_app.snapshots.blobs.get(digest)
        self.assertEqual(json.loads(blob)[0]["action"], "create")
        self.assertEqual(
            json_app.snapshots.blob_url(digest), f"{CACHE_PATH}{digest}.json"
        )
        served = self.Served(json_app)
        try:
            status, headers, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            status, headers, body = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(headers["content-type"], "application/json")
            self.assertEqual(json.loads(body)[0]["action"], "create")
        finally:
            served.close()
        with self.assertRaises(ValueError):
            App(cache_codec="yaml")

    def test_boot_advertises_the_frame_entry_only_in_hybrid(self) -> None:
        dynamic = App()
        self.assertEqual(dynamic.boot(), {"upload": None})
        app, _ = self.make_app()
        self.assertEqual(
            app.boot()["snapshot"],
            {
                "entry": FRAME_PATH,
                "mode": "hybrid",
                "page": PAGE_PATH,
                "manifest": "/_reflux/manifest",
                "fragment": "/_reflux/fragment",
            },
        )
        static = App(mode="static", cache_dir=tempfile.mkdtemp())
        self.assertEqual(
            static.boot()["snapshot"],
            {
                "entry": FRAME_PATH,
                "mode": "static",
                "uplink": "/_reflux/uplink",
                "manifest": "/_reflux/manifest",
                "fragment": "/_reflux/fragment",
            },
        )

    def test_frame_entry_redirects_and_the_blob_is_immutable(self) -> None:
        app, calls = self.make_app()
        served = self.Served(app)
        try:
            status, headers, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertIn("max-age=30", headers["cache-control"])
            digest = headers["x-reflux-hash"]
            self.assertEqual(headers["location"], f"{CACHE_PATH}{digest}.acc")
            self.assertEqual(calls["n"], 2)

            status, headers, body = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(headers["cache-control"], "public, max-age=31536000, immutable")
            self.assertEqual(headers["content-type"], "application/octet-stream")
            self.assertEqual(headers["x-reflux-hash"], digest)
            self.assertEqual(content_digest(body), digest)

            # a hit does not draw again
            status, again, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertEqual(again["location"], f"{CACHE_PATH}{digest}.acc")
            self.assertEqual(calls["n"], 2)
        finally:
            served.close()

    def test_page_entry_redirects_to_the_page_half_blob(self) -> None:
        app, calls = self.make_app()
        served = self.Served(app)
        try:
            status, headers, _ = served.request(PAGE_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertIn("max-age=30", headers["cache-control"])
            digest = headers["x-reflux-hash"]
            page_digest = headers["x-reflux-page-hash"]
            self.assertEqual(
                headers["location"],
                f"{CACHE_PATH}{page_digest}.acc?structure={digest}",
            )
            frame_status, frame_headers, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(frame_status, 302)
            self.assertEqual(frame_headers["x-reflux-hash"], digest)
            self.assertEqual(calls["n"], 2)
            status, blob_headers, body = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertEqual(blob_headers["content-type"], "application/octet-stream")
            self.assertEqual(
                blob_headers["cache-control"], "public, max-age=31536000, immutable"
            )
            self.assertEqual(blob_headers["x-reflux-hash"], page_digest)
            ops = acc_codec.decode_frame(body)
            self.assertEqual([(op["action"], op["slot"]) for op in ops], [("set", ROUTES_SLOT)])
            self.assertNotIn("create", [op["action"] for op in ops])
            page, page_full, static = run_sync(app.snapshots.page("/goods/1"))
            self.assertEqual(page_full, digest)
            self.assertEqual(content_digest(page), page_digest)
            self.assertFalse(static)  # the price slot binds remote data
            # a hit does not draw again; the page entry redirects from the memoized page digest
            status, again, _ = served.request(PAGE_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertEqual(again["location"], headers["location"])
            self.assertEqual(calls["n"], 2)
        finally:
            served.close()

    def test_page_entry_404s_for_non_pure_and_unknown(self) -> None:
        app, calls = self.make_app(pure=False)
        served = self.Served(app)
        try:
            self.assertEqual(served.request(PAGE_PATH + "/goods/1")[0], 404)
            self.assertEqual(served.request(PAGE_PATH + "/nope")[0], 404)
            self.assertEqual(served.request(PAGE_PATH + "/goods/1", "POST")[0], 405)
            self.assertEqual(calls["n"], 0)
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
            self.assertEqual(served.request(CACHE_PATH + "0" * 22 + ".acc")[0], 404)
            self.assertEqual(served.request(CACHE_PATH + "nope.acc")[0], 404)
            self.assertEqual(served.request(CACHE_PATH + "0" * 22 + ".acc", "POST")[0], 405)
        finally:
            served.close()

    def test_the_index_is_authoritative_and_a_missing_blob_404s_at_download(self) -> None:
        app, calls = self.make_app()
        served = self.Served(app)
        try:
            digest = run_sync(app.snapshots.resolve("/goods/1"))
            (Path(app.snapshots.blobs.directory) / f"{digest}.acc").unlink()
            # No existence probe on the lookup path: the index still answers, the GET answers 404.
            status, headers, _ = served.request(FRAME_PATH + "/goods/1")
            self.assertEqual(status, 302)
            self.assertEqual(headers["location"], f"{CACHE_PATH}{digest}.acc")
            status, _, _ = served.request(f"{CACHE_PATH}{digest}.acc")
            self.assertEqual(status, 404)
            self.assertEqual(calls["n"], 2, "the lookup did not rematerialize")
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
                h.frame(id="goods-price", slot={'value': price.slot}),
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
        for data in ({"path": "/goods/1", "snapshot": "f" * 22}, {"path": "/goods/1"}):
            device = self.hello(app, data)
            self.assertEqual(len(device.frames), 2)
            self.assertEqual(
                [(op["action"], op["slot"]) for op in device.frames[-1]],
                [("create", ""), ("set", ROUTES_SLOT)],
            )
            self.assertEqual(
                content_digest(frame_bytes(device.frames[-1])), digest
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

        device = self.hello(app, {"path": "/goods/1", "snapshot": "f" * 22})
        self.assertEqual(len(device.frames), 1)  # the structure still goes out (create + set routes)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in device.frames[0]],
            [("create", ""), ("set", ROUTES_SLOT)],
        )


class TestHybridNavigation(unittest.TestCase):
    def build(self) -> tuple[App, dict[str, int]]:
        app = fresh_app()
        calls = {"list": 0, "about": 0}

        @app.page("/list", pure=True)
        def listing(ctx, match):
            calls["list"] += 1
            return h.frame(h.text("目录"))

        @app.page("/about", pure=True)
        def about(ctx, match):
            calls["about"] += 1
            return h.frame(h.text("关于"))

        @app.page("/goods/{gid}", pure=True)
        def goods(ctx, match):
            price = signals.Signal(79).bind(ctx.slot / "goods" / "price").view(
                lambda value: h.text(f"¥{value}")
            )
            return h.frame(
                h.text("机械键盘", variant="heading-1"),
                h.frame(id="goods-price", slot={'value': price.slot}),
            )

        return app, calls

    def hello(self, app: App, path: str, digest: str) -> FakeDevice:
        device = FakeDevice(path=path, app=app)
        run_sync(
            app.dests.dispatch(
                device,
                {"dest": "reflux:hello", "data": {"path": path, "snapshot": digest}},
            )
        )
        return device

    def test_static_cached_navigation_does_not_draw_the_page_again(self) -> None:
        app, calls = self.build()
        listing = run_sync(app.snapshots.resolve("/list"))
        about_body, _, _ = run_sync(app.snapshots.page("/about"))
        about = content_digest(about_body)
        device = self.hello(app, "/list", listing)
        self.assertEqual(len(device.frames), 0)
        self.assertTrue(device.shell_drawn)
        before = len(device.frames)
        drawn_before = calls["about"]
        run_sync(
            app.dests.dispatch(
                device,
                {"dest": "reflux:nav", "data": {"path": "/about", "snapshot": about}},
            )
        )
        self.assertEqual(device.path, "/about")
        self.assertEqual(len(device.frames), before)  # cached page is on the client; no live turn
        self.assertEqual(calls["about"], drawn_before)  # the cache hit never ran the handler

    def test_dynamic_cached_navigation_sends_the_seed_but_not_the_structure(self) -> None:
        app, calls = self.build()
        listing = run_sync(app.snapshots.resolve("/list"))
        goods_body, _, _ = run_sync(app.snapshots.page("/goods/1"))
        goods = content_digest(goods_body)
        device = self.hello(app, "/list", listing)
        before = len(device.frames)
        run_sync(
            app.dests.dispatch(
                device,
                {"dest": "reflux:nav", "data": {"path": "/goods/1", "snapshot": goods}},
            )
        )
        self.assertEqual(device.path, "/goods/1")
        self.assertEqual(len(device.frames), before + 1)
        ops = device.frames[-1]
        self.assertEqual([(op["action"], op["slot"]) for op in ops], [("set", "goods.price")])

    def test_stale_navigation_sends_the_routes_structure(self) -> None:
        app, _ = self.build()
        listing = run_sync(app.snapshots.resolve("/list"))
        device = self.hello(app, "/list", listing)
        before = len(device.frames)
        run_sync(
            app.dests.dispatch(
                device,
                {"dest": "reflux:nav", "data": {"path": "/about", "snapshot": "f" * 22}},
            )
        )
        self.assertEqual(len(device.frames), before + 1)
        self.assertEqual(
            [(op["action"], op["slot"]) for op in device.frames[-1]],
            [("set", ROUTES_SLOT)],
        )


class TestStaticMode(unittest.TestCase):
    class Served:
        def __init__(self, app: App) -> None:
            self.app = app
            self.server = app.make_server(0)
            self.host, self.port = self.server.server_address[:2]
            threading.Thread(target=self.server.serve_forever, daemon=True).start()

        def request(
            self,
            path: str,
            method: str = "GET",
            *,
            body: bytes | None = None,
            headers: dict[str, str] | None = None,
        ) -> tuple[int, dict[str, str], bytes]:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
            conn.request(method, path, body=body, headers=headers or {})
            answer = conn.getresponse()
            payload = answer.read()
            got = {key.lower(): value for key, value in answer.getheaders()}
            conn.close()
            return answer.status, got, payload

        def close(self) -> None:
            self.server.shutdown()
            self.server.server_close()
            self.app.stop()

    def build(self, **meta: object) -> tuple[App, dict]:
        app = App(mode="static", cache_dir=tempfile.mkdtemp(prefix="reflux-static-"))
        state: dict = {"calls": 0, "facts": []}
        page_meta = {"title": "商品", "pure": True}
        page_meta.update(meta)

        @app.page("/shop/{gid}", **page_meta)
        def shop(ctx, match):
            price = signals.Signal(79).bind(ctx.slot / "shop" / "price").view(
                lambda value: h.text(f"¥{value}")
            )
            return h.frame(
                h.text("机械键盘", variant="heading-1"),
                h.frame(id="shop-price", slot={'value': price.slot}),
                h.loom(
                    h.button("改价"),
                    submit=["button"],
                    id="shop-reprice",
                    dest={'value': ctx.slot / "shop" / "reprice"},
                ),
            )

        @app.on("shop.reprice")
        def reprice(ctx, frame):
            state["calls"] += 1
            state["facts"].append((ctx.path, ctx.query, ctx.headers.get("x-test")))
            (ctx.slot / "shop" / "price").set(99)

        return app, state

    def test_static_serves_frames_and_posts_uplinks(self) -> None:
        app, state = self.build()
        served = self.Served(app)
        try:
            status, headers, _ = served.request(FRAME_PATH + "/shop/1")
            self.assertEqual(status, 302)
            status, headers, blob = served.request(headers["location"])
            self.assertEqual(status, 200)
            self.assertIn(
                "机械键盘",
                json.dumps(acc_codec.decode_frame(blob), ensure_ascii=False),
            )

            body = json.dumps(
                {"dest": "shop.reprice", "id": "shop-reprice", "data": {"tag": "x"}}
            ).encode()
            status, _, answer = served.request(
                UPLINK_PATH + "/shop/1?sort=desc",
                "POST",
                body=body,
                headers={"Content-Type": "application/json", "X-Test": "yes"},
            )
            self.assertEqual(status, 200)
            ops = json.loads(answer)
            self.assertEqual(len(ops), 1)
            self.assertEqual(ops[0]["action"], "set")
            self.assertEqual(ops[0]["slot"], "shop.price")
            self.assertIn("¥99", json.dumps(ops, ensure_ascii=False))
            self.assertEqual(state["calls"], 1)
            self.assertEqual(state["facts"][0][0], "/shop/1")
            self.assertEqual(state["facts"][0][1], {"sort": ["desc"]})
            self.assertEqual(state["facts"][0][2], "yes")
        finally:
            served.close()

    def test_static_uplink_refusals(self) -> None:
        app, _ = self.build()
        served = self.Served(app)
        try:
            base = UPLINK_PATH + "/shop/1"
            status, _, _ = served.request(base, "POST", body=b"{")
            self.assertEqual(status, 400)
            status, _, _ = served.request(base, "POST", body=b"{}")
            self.assertEqual(status, 400)
            reserved = json.dumps({"dest": "reflux:hello", "data": {"path": "/"}}).encode()
            status, _, _ = served.request(base, "POST", body=reserved)
            self.assertEqual(status, 400)
            unknown = json.dumps({"dest": "no.such", "data": None}).encode()
            status, _, _ = served.request(base, "POST", body=unknown)
            self.assertEqual(status, 404)
            status, _, _ = served.request(base, "GET")
            self.assertEqual(status, 405)
            # static mode has no websocket channel
            self.assertEqual(served.request("/ws")[0], 404)
            self.assertGreater(app.stats["refused"], 0)
        finally:
            served.close()

    def test_static_mode_validates_at_startup(self) -> None:
        unpure = App(mode="static", cache_dir=tempfile.mkdtemp())

        @unpure.page("/plain")
        def plain(ctx, match):
            return h.frame(h.text("x"))

        with self.assertRaises(ValueError):
            unpure.make_server(0)

        gated_route = App(mode="static", cache_dir=tempfile.mkdtemp())

        @gated_route.page("/g", pure=True, auth=True)
        def gated_page(ctx, match):
            return h.frame(h.text("x"))

        with self.assertRaises(ValueError):
            gated_route.make_server(0)

        gated_dest = App(mode="static", cache_dir=tempfile.mkdtemp())

        @gated_dest.page("/p", pure=True)
        def p(ctx, match):
            return h.frame(h.text("x"))

        @gated_dest.on("p.go", auth=True)
        def go(ctx, frame):
            pass

        with self.assertRaises(ValueError):
            gated_dest.make_server(0)

    def test_static_refuses_closure_landings_at_materialization(self) -> None:
        app = App(mode="static", cache_dir=tempfile.mkdtemp())

        @app.page("/c/{id}", pure=True)
        def closure(ctx, match):
            return h.frame(
                h.loom(h.button("x"), submit=["button"], id="b", dest={'value': lambda value: None})
            )

        self.assertIsNone(run_sync(app.snapshots.resolve("/c/1")))
        self.assertTrue(any("static mode needs named landings" in line for line in app.dests.log))

    def test_a_closed_static_device_refuses_a_late_write(self) -> None:
        app, _ = self.build()
        device = StaticDevice(app, "/shop/1", {}, {})
        device.closed = True
        with self.assertRaises(RuntimeError):
            device.emit({"action": "empty"})


class TestAudit(unittest.TestCase):
    def build(self, pure: object, audit_interval: float = 0.0) -> tuple[App, dict]:
        app = fresh_app(audit_interval=audit_interval)
        app.snapshots.warn_interval = 0.0
        state = {"label": "A", "draws": 0}

        @app.page("/p/{id}", pure=pure)
        def page(ctx, match):
            state["draws"] += 1
            return h.frame(h.text(state["label"]))

        return app, state

    def test_audit_is_quiet_when_stable(self) -> None:
        app, _ = self.build(True)
        run_sync(app.snapshots.resolve("/p/1"))
        checked = run_sync(app.snapshots.audit_once())
        self.assertEqual(len(checked), 1)
        self.assertEqual(app.snapshots.mismatches, 0)
        self.assertFalse(any("snapshot audit" in line for line in app.dests.log))

    def test_audit_warns_and_keeps_the_old_blob(self) -> None:
        app, state = self.build(True)
        digest = run_sync(app.snapshots.resolve("/p/1"))
        old_blob = app.snapshots.blobs.get(digest)
        state["label"] = "B"
        checked = run_sync(app.snapshots.audit_once())
        self.assertEqual(len(checked), 1)
        self.assertEqual(app.snapshots.mismatches, 1)
        self.assertEqual(app.snapshots.blobs.get(digest), old_blob)
        self.assertEqual(run_sync(app.snapshots.resolve("/p/1")), digest)
        lines = [line for line in app.dests.log if line.startswith("snapshot audit: ")]
        self.assertTrue(lines)
        record = json.loads(lines[-1].split("snapshot audit: ", 1)[1])
        self.assertEqual(record["event"], "snapshot.audit.mismatch")
        self.assertEqual(record["route"], "/p/{id}")
        self.assertEqual(record["path"], "/p/1")
        self.assertEqual(record["old"], digest)
        self.assertTrue(record["diff"])

    def test_repeated_mismatches_disable_the_route(self) -> None:
        app, state = self.build(True)
        app.snapshots.disable_after = 2
        run_sync(app.snapshots.resolve("/p/1"))
        state["label"] = "B"
        run_sync(app.snapshots.audit_once())
        self.assertNotIn("/p/{id}", app.snapshots.disabled)
        run_sync(app.snapshots.audit_once())
        self.assertIn("/p/{id}", app.snapshots.disabled)
        self.assertIsNone(run_sync(app.snapshots.resolve("/p/1")))
        self.assertTrue(any("disabled route" in line for line in app.dests.log))

    def test_mod_samples_hits_and_audits_in_the_background(self) -> None:
        app, state = self.build({"mod": 3})

        async def scenario() -> None:
            await app.snapshots.resolve("/p/1")
            state["label"] = "B"
            await app.snapshots.resolve("/p/1")  # hit 1
            await app.snapshots.resolve("/p/1")  # hit 2
            self.assertEqual(app.snapshots.mismatches, 0)
            await app.snapshots.resolve("/p/1")  # hit 3 -> audit scheduled
            tasks = list(app.snapshots._audit_tasks)
            self.assertEqual(len(tasks), 1)
            await asyncio.gather(*tasks)

        run_sync(scenario())
        self.assertEqual(app.snapshots.mismatches, 1)
        self.assertTrue(any("snapshot.audit.mismatch" in line for line in app.dests.log))

    def test_success_doubles_the_factor_and_failure_halves_it(self) -> None:
        app, state = self.build(True, audit_interval=10.0)
        run_sync(app.snapshots.resolve("/p/1"))
        key = ("/p/{id}", ("1",), None)
        self.assertAlmostEqual(app.snapshots.audit_factor(key), 1.0)
        self.assertAlmostEqual(app.snapshots.audit_interval_for(key), 10.0)
        run_sync(app.snapshots.audit_once())
        self.assertAlmostEqual(app.snapshots.audit_factor(key), 2.0)
        self.assertAlmostEqual(app.snapshots.audit_interval_for(key), 20.0)
        state["label"] = "B"
        run_sync(app.snapshots.audit_once())
        self.assertAlmostEqual(app.snapshots.audit_factor(key), 1.0)
        self.assertAlmostEqual(app.snapshots.audit_interval_for(key), 10.0)
        run_sync(app.snapshots.audit_once())
        self.assertAlmostEqual(app.snapshots.audit_factor(key), 0.5)
        self.assertAlmostEqual(app.snapshots.audit_interval_for(key), 5.0)

    def test_audit_due_waits_for_the_factor_scaled_interval(self) -> None:
        app, _ = self.build(True, audit_interval=10.0)
        run_sync(app.snapshots.resolve("/p/1"))
        key = ("/p/{id}", ("1",), None)
        app.snapshots._audit_factors[key] = 2.0
        app.snapshots._audited[key] = time.monotonic() - 15.0
        self.assertEqual(run_sync(app.snapshots.audit_due()), [])
        app.snapshots._audit_factors[key] = 1.0  # interval 10s, last audit 15s ago -> due
        checked = run_sync(app.snapshots.audit_due())
        self.assertEqual(checked, [key])

    def test_audit_runs_in_background_without_blocking_cached_request(self) -> None:
        app = fresh_app()
        state: dict[str, object] = {"label": "A", "slow": False, "entered": None, "release": None}

        @app.page("/p/{id}", pure=True)
        async def page(ctx, match):
            if state["slow"]:
                state["entered"].set()  # type: ignore[union-attr]
                await state["release"].wait()  # type: ignore[union-attr]
            return h.frame(h.text(str(state["label"])))

        async def scenario() -> None:
            state["entered"] = asyncio.Event()
            state["release"] = asyncio.Event()
            digest = await app.snapshots.resolve("/p/1")
            state["label"] = "B"
            state["slow"] = True
            audit = asyncio.create_task(app.snapshots.audit_once())
            await asyncio.wait_for(state["entered"].wait(), 1.0)  # type: ignore[union-attr]
            started = asyncio.get_running_loop().time()
            same = await asyncio.wait_for(app.snapshots.resolve("/p/1"), 0.5)
            elapsed = asyncio.get_running_loop().time() - started
            self.assertEqual(same, digest)
            self.assertLess(elapsed, 0.2)
            self.assertFalse(audit.done())
            state["release"].set()  # type: ignore[union-attr]
            await audit
            self.assertEqual(app.snapshots.mismatches, 1)
            self.assertIsNotNone(app.snapshots.blobs.get(digest))

        run_sync(scenario())


class TestInvalidation(unittest.TestCase):
    def build(self, pure: object = True) -> tuple[App, dict]:
        app = fresh_app()
        state = {"label": "A"}

        @app.page("/p/{id}", pure=pure)
        def page(ctx, match):
            return h.frame(h.text(state["label"]))

        return app, state

    def test_delete_drops_the_entry_and_keeps_the_old_blob(self) -> None:
        app, state = self.build()
        old = run_sync(app.snapshots.resolve("/p/1"))
        state["label"] = "B"
        self.assertTrue(app.snapshots.delete("/p/1"))
        self.assertIsNone(app.snapshots.index.lookup("/p/{id}", ("1",)))
        self.assertIsNotNone(app.snapshots.blobs.get(old))
        self.assertFalse(app.snapshots.delete("/p/1"))
        new = run_sync(app.snapshots.resolve("/p/1"))
        self.assertNotEqual(old, new)
        self.assertIn("B", json.dumps(acc_codec.decode_frame(app.snapshots.blobs.get(new)), ensure_ascii=False))
        self.assertFalse(app.snapshots.delete("/missing"))

    def test_delete_matches_the_query_only_when_declared(self) -> None:
        app = fresh_app()

        @app.page("/list", pure={"query": True})
        def listing(ctx, match):
            return h.frame(h.text(ctx.query.get("sort", ["asc"])[0]))

        asc = run_sync(app.snapshots.resolve("/list", {"sort": ["asc"]}))
        desc = run_sync(app.snapshots.resolve("/list", {"sort": ["desc"]}))
        self.assertNotEqual(asc, desc)
        self.assertTrue(app.snapshots.delete("/list", {"sort": ["asc"]}))
        self.assertIsNone(
            app.snapshots.index.lookup("/list", (), query_key({"sort": ["asc"]}))
        )
        self.assertEqual(
            app.snapshots.index.lookup("/list", (), query_key({"sort": ["desc"]})),
            desc,
        )
        self.assertEqual(run_sync(app.snapshots.resolve("/list", {"sort": ["desc"]})), desc)

    def test_delete_route_drops_every_param_key_and_reenables(self) -> None:
        app, state = self.build()
        app.snapshots.disable_after = 1
        app.snapshots.warn_interval = 0.0
        one = run_sync(app.snapshots.resolve("/p/1"))
        two = run_sync(app.snapshots.resolve("/p/2"))
        state["label"] = "B"
        run_sync(app.snapshots.audit_once(budget=8))
        self.assertIn("/p/{id}", app.snapshots.disabled)
        self.assertIsNone(run_sync(app.snapshots.resolve("/p/3")))
        self.assertEqual(app.snapshots.delete_route("/p/{id}"), 2)
        self.assertNotIn("/p/{id}", app.snapshots.disabled)
        fresh = run_sync(app.snapshots.resolve("/p/1"))
        self.assertNotEqual(fresh, one)
        self.assertNotEqual(one, two)
        self.assertIn("B", json.dumps(acc_codec.decode_frame(app.snapshots.blobs.get(fresh)), ensure_ascii=False))
        self.assertEqual(app.snapshots.delete_route("/nope"), 0)

    def test_clear_drops_all_entries(self) -> None:
        app, _ = self.build()
        run_sync(app.snapshots.resolve("/p/1"))
        run_sync(app.snapshots.resolve("/p/2"))
        self.assertEqual(app.snapshots.clear(), 2)
        self.assertEqual(len(app.snapshots.index), 0)
        self.assertEqual(app.snapshots.clear(), 0)


if __name__ == "__main__":
    unittest.main()
