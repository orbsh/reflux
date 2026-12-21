"""Stores: where a value lives when it outlives the connection.

A signal can be told to keep its value past one connection — `Signal(0).store("counter.step")`. An
anonymous device keeps it in the delivery's own data (the session, which dies with the connection), and
an authenticated user keeps it in the app's store, keyed by the user id, so the same value follows them
across connections and devices.

The interface is two calls, because that is all a value needs:

    store.load(user, key) -> value | None
    store.save(user, key, value) -> None

Values are JSON: what survives a reconnect has to be something that can be written down. A node is not
(`h.text(...)` is the page's, not a fact about the user) — store the number, let a view draw it.

Four implementations ship, and they are shapes of the same two calls: `MemoryStore` (the default —
a process's lifetime), `SqliteStore` (the SQL example, standard library, the smallest thing that
survives a restart), `KvStore` (a KV engine or Redis: the client is the backend), and `OkmStore`
(okm-py over okm-core's fjall or redb engine: one schema-typed document table).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Protocol

__all__ = ["KvStore", "MemoryStore", "OkmStore", "SqliteStore", "Store", "make_store"]


class Store(Protocol):
    """Two calls: the value for (user, key), and the new value. No keys enumeration, no listing."""

    def load(self, user: str, key: str) -> Any | None: ...

    def save(self, user: str, key: str, value: Any) -> None: ...


def _encode(user: str, key: str, value: Any) -> str:
    """A stored value is JSON — say which value was not, instead of writing a frame the store can't read."""
    try:
        return json.dumps(value)
    except (TypeError, ValueError) as error:
        raise TypeError(
            f"store({key!r}) for user {user!r}: a stored value must be JSON, got {type(value).__name__} "
            f"({error}); store the value and let a view draw the node"
        ) from error


class MemoryStore:
    """A dict, held for the process's lifetime — the default, and what a test's app gets."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], str] = {}

    def load(self, user: str, key: str) -> Any | None:
        raw = self._rows.get((user, key))
        return None if raw is None else json.loads(raw)

    def save(self, user: str, key: str, value: Any) -> None:
        self._rows[(user, key)] = _encode(user, key, value)

    def __repr__(self) -> str:
        return f"<MemoryStore {len(self._rows)} values>"


class KvStore:
    """The KV shape: one key per (user, key), the value as JSON.

    A client is anything with `get(name)` and `set(name, value)` — an embedded KV engine's Python client
    and a server's client are the same two calls — so the backend is a client, not an adapter class.
    Keys carry a prefix so one database can hold more than this app's values.

    There is no query here on purpose: `.store(key)` reads and writes one key at a time, and a value that
    needs to be found by what it says is not a stored value — it is an index, and that belongs to the
    app's own store.
    """

    def __init__(self, client: Any, *, prefix: str = "reflux:") -> None:
        self._client = client
        self._prefix = prefix

    def _key(self, user: str, key: str) -> str:
        return f"{self._prefix}{user}:{key}"

    def load(self, user: str, key: str) -> Any | None:
        raw = self._client.get(self._key(user, key))
        if raw is None:
            return None
        return json.loads(raw.decode() if isinstance(raw, bytes) else raw)

    def save(self, user: str, key: str, value: Any) -> None:
        self._client.set(self._key(user, key), _encode(user, key, value))

    def __repr__(self) -> str:
        return f"<KvStore {self._prefix!r}>"


class SqliteStore:
    """The SQL shape: one row per (user, key), the value as JSON — the example, not the ceiling.

    `sqlite3` is synchronous, and so is this interface: a page declares its stored values while it is
    being drawn, so a read is one row lookup. A store that is slow or remote (Redis, a KV server) gets
    wrapped in a thread rather than making the whole signal layer async.
    """

    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        with self._lock:
            self._db.execute(
                "create table if not exists state ("
                "  scope text not null, key text not null, value text not null,"
                "  primary key (scope, key)"
                ")"
            )
            self._db.commit()

    def load(self, user: str, key: str) -> Any | None:
        with self._lock:
            row = self._db.execute(
                "select value from state where scope = ? and key = ?", (user, key)
            ).fetchone()
        return None if row is None else json.loads(row[0])

    def save(self, user: str, key: str, value: Any) -> None:
        payload = _encode(user, key, value)
        with self._lock:
            self._db.execute(
                "insert into state (scope, key, value) values (?, ?, ?) "
                "on conflict (scope, key) do update set value = excluded.value",
                (user, key, payload),
            )
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()


# The okm-py table: a fixed-width 16-byte hashed key (two u64 fields) -> one value in the dynamic
# segment. okm requires key fields to be fixed width, so the (user, key) pair is addressed by the
# first 16 bytes of sha256("user\0key"). No payload field is declared: a stored value is JSON whose
# shape varies per row, so it rides the dynamic segment under the name `value` as okm's Variant
# tree — names interned once per table in the vocabulary, typed binary values, no JSON text (okm
# ADR-0092). The schema is data (a CollectionSchema export), not a Python DSL class, so importing
# reflux never needs the optional package.
_OKM_NS = 1
_OKM_SCHEMA_JSON = (
    '{"key_len":16,"key_fields":['
    '{"name":"k0","ty":"U64","width":8,"offset":0,"tag":null,"default":null,"expect_len":null},'
    '{"name":"k1","ty":"U64","width":8,"offset":8,"tag":null,"default":null,"expect_len":null}],'
    '"layout_version":1,"hot_width":0,"hot_fields":[],"cold_fields":[],'
    '"slots":{"primary":0,"dynamic":1,"field_vocab_id":2,"field_vocab_name":3,'
    '"predicate_vocab_id":4,"predicate_vocab_name":5,"declared_index_base":16385,'
    '"declared_reduce_base":20481,"declared_lead_base":24577}}'
)


class OkmStore:
    """okm-py (`import okm`): a schema-typed document table over okm-core's engines.

    `engine="fjall"` opens a directory (+ keyspace `name`, the LSM engine, the write-heavy default);
    `engine="redb"` opens one database file (read-deterministic; each write commits a redb
    transaction).    The row is the same JSON value as the other backends: the key is the first 16
    bytes of sha256(`user` NUL `key`), and the value rides the dynamic segment under the name
    `value` as okm's `Variant` tree — structured storage (field names interned once per table,
    typed binary values), not a JSON string (okm ADR-0092). A value must therefore fit okm's JSON
    value model: null, bool, int in the `u64`/`i64` range, float, str, list or dict; an integer
    outside 64 bits raises `TypeError`. `put(..., replace=True)` writes the whole document and
    `fetch` reads it back, so no JSON codec runs here. The key fields stay out of the document —
    they are the `pkey` argument. okm requires fixed-width key fields, so the pair is hashed rather
    than stored verbatim — a collision needs 2^64 work per pair, well past what a page's stored value
    risks.

    okm-py is not published to a package index (it ships wheels on okm's GitHub releases, or builds
    with maturin), so the import failure names the package and how it is installed.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        engine: str = "fjall",
        name: str = "reflux",
    ) -> None:
        try:
            import okm
        except ImportError as error:  # the backend is a client, so its absence is a message, not a crash
            raise RuntimeError(
                "the okm store needs okm-py (`import okm`), installed from okm's GitHub release "
                "wheel or built with maturin"
            ) from error
        if not hasattr(okm, "Store"):
            raise RuntimeError(
                "the okm store needs okm-py with `Store` (okm 0.3+); this `okm` module is older"
            )
        self._engine = engine.lower()
        self._name = name
        if self._engine == "fjall":
            store = okm.Store.fjall(str(path), name)
        elif self._engine == "redb":
            store = okm.Store.redb(str(path))
        else:
            raise ValueError(f"unknown okm engine {engine!r}: fjall, redb")
        self._store: Any = store
        self._table: Any = okm.Collection(store, okm.Schema(_OKM_SCHEMA_JSON), _OKM_NS)
        self._table.ensure_layout()

    @staticmethod
    def _key(user: str, key: str) -> bytes:
        return hashlib.sha256(f"{user}\x00{key}".encode("utf-8")).digest()[:16]

    def load(self, user: str, key: str) -> Any | None:
        document = self._table.fetch(self._key(user, key))
        return None if document is None else document.get("value")

    def save(self, user: str, key: str, value: Any) -> None:
        try:
            self._table.put(self._key(user, key), {"value": value}, replace=True)
        except TypeError as error:
            raise TypeError(
                f"store({key!r}) for user {user!r}: a stored value must be representable in okm's "
                f"JSON value model ({error}); store the value and let a view draw the node"
            ) from error

    def close(self) -> None:
        self._table = None
        self._store = None

    def __repr__(self) -> str:
        return f"<OkmStore {self._engine} {self._name!r}>"


def make_store(backend: Any, config: dict[str, Any] | None = None, **kwargs: Any) -> Store:
    """A store by name: `make_store("redis", {"host": "127.0.0.1", "port": 6379})`.

    | name      | what it takes                                                     |
    |-----------|-------------------------------------------------------------------|
    | `memory`  | nothing — the process's lifetime (the default)                    |
    | `sqlite`  | `path` (`:memory:` when absent)                                   |
    | `kv`      | `client` — anything with `get`/`set`, plus `prefix`               |
    | `okm`     | `path`, plus `engine` (`fjall` default, `redb`) and `name`        |
    | `redis`   | whatever `redis.Redis(**config)` takes: `host`, `port`, `db`, …   |

    `redis` is last on purpose, and it is tolerated rather than recommended: it puts a page's stored
    value behind a network hop, when the whole point of `.store(key)` is one number that outlives a
    redraw. It is here because deployments have it, not because this is a good place for it.

    A name this table does not know is a `ValueError` that lists the ones it does.
    """
    settings = dict(config or {}) | kwargs
    name = (backend or "memory").lower() if isinstance(backend, str) else "memory"
    if name == "memory":
        return MemoryStore()
    if name == "sqlite":
        return SqliteStore(settings.pop("path", ":memory:"))
    if name == "kv":
        client = settings.pop("client", None)
        if client is None:
            raise ValueError("the kv store needs a client: make_store(\"kv\", {\"client\": …})")
        return KvStore(client, prefix=settings.pop("prefix", "reflux:"))
    if name == "okm":
        path = settings.pop("path", None)
        if path is None:
            raise ValueError("the okm store needs a path: make_store(\"okm\", {\"path\": …})")
        return OkmStore(path, **settings)
    if name in ("redis", "valkey"):
        try:
            import redis  # type: ignore[import-not-found]  # a named backend is the deployment's
        except ImportError as error:
            raise RuntimeError("the redis store needs `pip install reflux[redis]` (redis-py)") from error
        prefix = settings.pop("prefix", "reflux:")
        return KvStore(redis.Redis(**settings), prefix=prefix)
    raise ValueError(f"unknown store {backend!r}: memory, sqlite, kv, redis, okm")
