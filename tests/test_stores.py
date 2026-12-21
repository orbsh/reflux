"""Where a `.store(key)` value lives: the connection's own data, or the app's store by user id."""

from __future__ import annotations

import hashlib
import json
import sys
import types
import unittest
import unittest.mock

from reflux import signals
from reflux.application import create_app
from reflux.sdk import h
from reflux.stores import KvStore, MemoryStore, OkmStore, SqliteStore, make_store

from tests.fakes import FakeDevice


def device(app, user: str | None = None, id: str = "one") -> FakeDevice:
    made = FakeDevice(id=id, app=app)
    if user is not None:
        made.data["user"] = user
    return made


class Anonymous(unittest.TestCase):
    """No user: the value belongs to the connection, so it survives a redraw and nothing else."""

    def test_a_redraw_hands_back_the_same_signal(self) -> None:
        app = create_app()
        ctx = app.context(device(app))
        with signals.drawing(ctx):
            step = signals.Signal(1).store("counter.step")
        step.value = 4

        with signals.drawing(ctx):
            again = signals.Signal(1).store("counter.step")

        self.assertIs(again, step)
        self.assertEqual(again.value, 4)

    def test_another_connection_starts_at_the_default(self) -> None:
        app = create_app()
        one = app.context(device(app))
        with signals.drawing(one):
            step = signals.Signal(1).store("counter.step")
        step.value = 4

        two = app.context(device(app, id="second"))
        with signals.drawing(two):
            other = signals.Signal(1).store("counter.step")

        self.assertEqual(other.value, 1, "an anonymous value is the connection's, not the process's")


class Authenticated(unittest.TestCase):
    """A user: the value lives in the app's store under their id, so another connection finds it."""

    def test_the_value_follows_the_user_to_another_connection(self) -> None:
        app = create_app()
        first = app.context(device(app, user="ada"))
        with signals.drawing(first):
            step = signals.Signal(1).store("counter.step")
        step.value = 4

        self.assertEqual(app.store.load("ada", "counter.step"), 4, "written on the way out")

        second = app.context(device(app, user="ada", id="second"))
        with signals.drawing(second):
            again = signals.Signal(1).store("counter.step")

        self.assertEqual(again.value, 4, "the same user's next connection reads it back")

    def test_another_user_does_not_see_it(self) -> None:
        app = create_app()
        mine = app.context(device(app, user="ada"))
        with signals.drawing(mine):
            step = signals.Signal(1).store("counter.step")
        step.value = 4

        theirs = app.context(device(app, user="bob", id="second"))
        with signals.drawing(theirs):
            other = signals.Signal(1).store("counter.step")

        self.assertEqual(other.value, 1, "a value is one user's")

    def test_a_sqlite_store_keeps_it_across_apps(self) -> None:
        store = SqliteStore()
        app = create_app(store=store)
        first = app.context(device(app, user="ada"))
        with signals.drawing(first):
            step = signals.Signal(2).store("counter.step")
        step.value = 7

        again = create_app(store=store)
        second = again.context(device(again, user="ada", id="third"))
        with signals.drawing(second):
            step_again = signals.Signal(2).store("counter.step")

        self.assertEqual(step_again.value, 7, "the value outlived the app object")
        self.assertIsInstance(store, SqliteStore)
        store.close()


class Refusals(unittest.TestCase):
    def test_store_after_bind_is_refused(self) -> None:
        app = create_app()
        ctx = app.context(device(app))
        (ctx.slot / "counter" / "count").view(lambda value: h.text(str(value)))
        with self.assertRaises(RuntimeError) as caught:
            with signals.drawing(ctx):
                signals.Signal(0).bind(ctx.slot / "counter" / "count").store("counter.count")
        self.assertIn("before bind", str(caught.exception))

    def test_store_outside_a_draw_is_refused(self) -> None:
        with self.assertRaises(RuntimeError) as caught:
            signals.Signal(0).store("counter.count")
        self.assertIn("delivery", str(caught.exception))

    def test_a_node_cannot_be_stored(self) -> None:
        app = create_app()
        ctx = app.context(device(app, user="ada"))
        with signals.drawing(ctx):
            value = signals.Signal(0).store("counter.count")
        with self.assertRaises(TypeError) as caught:
            value.value = h.text("a node")  # a stored value is JSON; a node is the page's
        self.assertIn("JSON", str(caught.exception))

    def test_a_memory_store_is_the_default(self) -> None:
        self.assertIsInstance(create_app().store, MemoryStore)


class FakeKv:
    """A KV client's two calls — `redis.Redis` is this, and so is a KV engine's Python client."""

    def __init__(self) -> None:
        self.rows: dict[str, bytes] = {}

    def get(self, name: str) -> bytes | None:
        return self.rows.get(name)

    def set(self, name: str, value: str) -> None:
        self.rows[name] = value.encode()


class BackedByKv(unittest.TestCase):
    """`KvStore` is the backend shape: the client is the database, the key carries the user."""

    def test_the_value_round_trips_through_the_client(self) -> None:
        client = FakeKv()
        store = KvStore(client)
        store.save("ada", "counter.step", 3)

        self.assertEqual(client.rows, {"reflux:ada:counter.step": b"3"}, "one key per (user, key)")
        self.assertEqual(store.load("ada", "counter.step"), 3)

    def test_a_missing_key_is_none(self) -> None:
        self.assertIsNone(KvStore(FakeKv()).load("ada", "nothing"))

    def test_another_user_is_another_key(self) -> None:
        store = KvStore(FakeKv())
        store.save("ada", "counter.step", 3)
        self.assertIsNone(store.load("bob", "counter.step"))

    def test_the_prefix_is_the_deployment_s(self) -> None:
        client = FakeKv()
        KvStore(client, prefix="demo/").save("ada", "k", [1, 2])
        self.assertEqual(list(client.rows), ["demo/ada:k"])

    def test_the_signal_uses_it_like_any_other_store(self) -> None:
        client = FakeKv()
        app = create_app(store=KvStore(client))
        first = app.context(device(app, user="ada"))
        with signals.drawing(first):
            step = signals.Signal(1).store("counter.step")
        step.value = 5

        again = create_app(store=KvStore(client))
        second = again.context(device(again, user="ada", id="second"))
        with signals.drawing(second):
            step_again = signals.Signal(1).store("counter.step")

        self.assertEqual(step_again.value, 5, "the value is in the client, so a new app reads it back")

    def test_a_client_without_get_and_set_is_refused_at_the_first_write(self) -> None:
        store = KvStore(object())  # type: ignore[arg-type]
        with self.assertRaises(AttributeError):
            store.save("ada", "k", 1)



class FakeRedis:
    """`redis.Redis(**config)` as far as this repo uses it: get, set, and the kwargs it was built with."""

    def __init__(self, **config: object) -> None:
        self.config = config
        self.rows: dict[str, bytes] = {}

    def get(self, name: str) -> bytes | None:
        return self.rows.get(name)

    def set(self, name: str, value: str) -> None:
        self.rows[name] = value.encode()


class FakeOkStoreHandle:
    """An `okm.Store` handle: which engine, which path, and the rows every face shares."""

    def __init__(self, engine: str, path: str, name: str | None = None) -> None:
        self.engine = engine
        self.path = path
        self.name = name
        self.rows: dict[bytes, dict] = {}
        self.collections: list[FakeCollection] = []


class FakeCollection:
    """`okm.Collection(store, schema, ns)`: a dict of documents keyed by pkey, plus the layout stamp."""

    def __init__(self, store: FakeOkStoreHandle, schema: object, ns: int) -> None:
        self.store = store
        self.schema = schema
        self.ns = ns
        self.layout = 0
        store.collections.append(self)

    def ensure_layout(self) -> dict:
        self.layout += 1
        return {}

    def put(self, pkey: bytes, document: dict, replace: bool = False) -> None:
        if replace:
            self.store.rows[pkey] = dict(document)
        else:
            self.store.rows.setdefault(pkey, {}).update(document)

    def fetch(self, pkey: bytes) -> dict | None:
        document = self.store.rows.get(pkey)
        return None if document is None else dict(document)


class FakeSchema:
    def __init__(self, text: str) -> None:
        self.data = json.loads(text)


class FakeOkmStore:
    @staticmethod
    def fjall(path: str, name: str = "okm") -> FakeOkStoreHandle:
        return FakeOkStoreHandle("fjall", path, name)

    @staticmethod
    def redb(path: str) -> FakeOkStoreHandle:
        return FakeOkStoreHandle("redb", path)


def fake_okm() -> types.ModuleType:
    return fake_module("okm", Store=FakeOkmStore, Collection=FakeCollection, Schema=FakeSchema)


def fake_module(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


class ByName(unittest.TestCase):
    """`app.set_store(name, config)` — the deployment names a backend, no page learns which."""

    def test_redis_takes_the_kwargs_redis_does(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"redis": fake_module("redis", Redis=FakeRedis)}):
            app = create_app().set_store("redis", {"host": "127.0.0.1", "port": 6380})

        self.assertIsInstance(app.store, KvStore)
        client = app.store._client  # the client is the backend
        self.assertEqual(client.config, {"host": "127.0.0.1", "port": 6380})

    def test_okm_opens_a_fjall_directory_and_a_table(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": fake_okm()}):
            store = make_store("okm", {"path": "/tmp/reflux-store"})

        self.assertIsInstance(store, OkmStore)
        handle = store._store
        self.assertEqual(handle.engine, "fjall")
        self.assertEqual(handle.path, "/tmp/reflux-store")
        self.assertEqual(handle.name, "reflux", "one named keyspace, not the engine's default")
        self.assertEqual(len(handle.collections), 1)
        collection = handle.collections[0]
        self.assertEqual(collection.ns, 1)
        self.assertEqual(collection.layout, 1, "the table is stamped once at open")
        self.assertEqual(collection.schema.data["key_len"], 16)
        self.assertEqual(
            collection.schema.data["cold_fields"],
            [],
            "no declared payload field: the value rides the dynamic segment (ADR-0092)",
        )

    def test_okm_can_pick_redb(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": fake_okm()}):
            store = make_store("okm", {"path": "/tmp/reflux.redb", "engine": "redb"})
            with self.assertRaises(ValueError):
                make_store("okm", {"path": "/tmp/x", "engine": "surrealdb"})

        self.assertEqual(store._store.engine, "redb")
        self.assertEqual(store._store.path, "/tmp/reflux.redb")

    def test_okm_round_trips_json_under_a_hashed_key(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": fake_okm()}):
            store = make_store("okm", {"path": "/tmp/reflux-store"})

        store.save("ada", "counter.step", {"n": 3, "tags": ["a"]})
        self.assertEqual(store.load("ada", "counter.step"), {"n": 3, "tags": ["a"]})
        self.assertIsNone(store.load("bob", "counter.step"))
        rows = store._store.rows
        self.assertEqual(len(rows), 1)
        (pkey, document), = rows.items()
        self.assertEqual(pkey, hashlib.sha256(b"ada\x00counter.step").digest()[:16])
        self.assertEqual(list(document), ["value"], "the key fields stay out of the document")
        self.assertEqual(
            document["value"],
            {"n": 3, "tags": ["a"]},
            "the value is stored structured, not as a JSON string",
        )

    def test_okm_names_a_value_it_cannot_store(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": fake_okm()}):
            store = OkmStore("/tmp/reflux-store")

        def refuse(pkey: bytes, document: dict, replace: bool = False) -> None:
            raise TypeError("field `value`: an undeclared name takes str / int / float / ...")

        store._table.put = refuse  # type: ignore[method-assign]
        with self.assertRaises(TypeError) as caught:
            store.save("ada", "counter.step", {1, 2})
        self.assertIn("store('counter.step') for user 'ada'", str(caught.exception))
        self.assertIn("must be representable", str(caught.exception))

    def test_a_signal_stores_through_okm(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": fake_okm()}):
            store = make_store("okm", {"path": "/tmp/reflux-store"})
            app = create_app(store=store)
            first = app.context(device(app, user="ada"))
            with signals.drawing(first):
                step = signals.Signal(1).store("counter.step")
            step.value = 9

            second = app.context(device(app, user="ada", id="second"))
            with signals.drawing(second):
                again = signals.Signal(1).store("counter.step")

        self.assertEqual(again.value, 9)

    def test_a_name_goes_into_create_app(self) -> None:
        app = create_app(store="sqlite")
        self.assertIsInstance(app.store, SqliteStore)

    def test_the_unknown_name_lists_the_known_ones(self) -> None:
        with self.assertRaises(ValueError) as caught:
            make_store("surrealdb")
        for name in ("memory", "sqlite", "kv", "redis", "okm"):
            self.assertIn(name, str(caught.exception))

    def test_a_backend_that_is_not_installed_says_how_to_install_it(self) -> None:
        with unittest.mock.patch.dict(sys.modules, {"okm": None}):
            with self.assertRaises(RuntimeError) as caught:
                make_store("okm", {"path": "/tmp/x"})
        self.assertIn("okm-py", str(caught.exception))



if __name__ == "__main__":
    unittest.main()