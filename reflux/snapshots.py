"""Snapshot frames: the structure half of a page, cached per route key.

The frame a page draws has two kinds of operations: the structure frame (`create(shell)` plus
`set("routes", page)`) and the slot writes a page emits along the way (a signal's first write,
an imperative `ctx.slot(...).set(...)`). Only the structure frame is a function of the route and
its parameters, so this layer caches that frame — content-addressed, served as static binary
`acc` frames by default (`App(cache_codec="json")` for the readable form) — and leaves every slot
write to the live channel (hybrid's WebSocket, or static's one-shot POST). The page-half view
(used by hybrid in-app navigation) is derived from the cached structure, stored content-addressed
under its own digest as well, and served through a short-cached 302 just like the full frame.

    from reflux import App
    app = App(mode="hybrid")           # dynamic by default; "static" serves frames + POST only

A page opts in with route meta (`@app.page(..., pure=True)` or
`pure={"query": ["page", "sort"], "mod": 100}` — the policy knobs are read here, the contract
belongs to the page author). `query` may be a list of declared parameter names (only those join
the cache key), `True` (the whole query string joins the key, the legacy form) or `False`
(absent; the default). A materialization
runs the real draw on an anonymous stand-in device, takes the structure frame, checks it at the
ingest boundary, stores it by content hash and records the route key -> hash in the index.

Two storage seams: `BlobStore` (immutable, content-addressed) and `RouteIndex` (the mutable
route/param -> hash table). The local implementations live here; a deployment can pass its own
(a shared bucket, a CDN origin, a test double).

Audit: a new entry is drawn twice (the birth check); existing entries are re-drawn on demand by
`audit_once` (the periodic loop started by the server) and sampled on hits when `pure={"mod": N}`
says so. A mismatch only logs and marks the route suspect; the old blob keeps serving.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import random
import time
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import acc as acc_codec, ingest, wire
from .protocol import CACHE_PATH, FRAGMENT_PATH, RESERVED_PREFIX, ROUTES_SLOT, content_digest

AUDIT_FACTOR_MIN = 1.0 / 1024.0
AUDIT_FACTOR_MAX = 1024.0

__all__ = [
    "BlobStore",
    "LocalBlobStore",
    "MemoryBlobStore",
    "MemoryRouteIndex",
    "RouteIndex",
    "SnapshotCache",
    "StaticDevice",
    "frame_bytes",
    "frame_hash",
    "island_pure_policy",
    "page_ops",
    "pure_policy",
    "query_key",
    "validate_pure",
]

CODECS = ("acc", "json")

_LEAF = object()


def _normalize_pure(raw: Any, label: str) -> dict[str, Any] | None:
    if raw is None or raw is False:
        return None
    if raw is True:
        return {"query": False, "mod": None}
    if not isinstance(raw, dict):
        raise ValueError(
            f"{label}: pure must be True or a policy object, got {raw!r}"
        )
    unknown = sorted(set(raw) - {"query", "mod"})
    if unknown:
        raise ValueError(f"{label}: unknown pure keys: {unknown}")
    raw_query = raw.get("query", False)
    if isinstance(raw_query, bool):
        query: bool | tuple[str, ...] = raw_query
    elif isinstance(raw_query, (list, tuple)):
        names: list[str] = []
        for name in raw_query:
            if not isinstance(name, str) or not name:
                raise ValueError(
                    f"{label}: pure query names must be non-empty strings, got {name!r}"
                )
            names.append(name)
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ValueError(f"{label}: duplicate pure query names: {duplicates}")
        query = tuple(sorted(names)) if names else False
    else:
        raise ValueError(
            f"{label}: pure query must be a bool or a list of parameter names, got {raw_query!r}"
        )
    mod = raw.get("mod")
    if mod is not None and (not isinstance(mod, int) or isinstance(mod, bool) or mod < 1):
        raise ValueError(f"{label}: pure mod must be a positive integer, got {mod!r}")
    return {"query": query, "mod": mod}


def validate_pure(raw: Any, label: str) -> dict[str, Any] | None:
    """Validate a pure declaration for a route or island (same policy knobs)."""
    return _normalize_pure(raw, label)


def island_pure_policy(component: Any) -> dict[str, Any] | None:
    """The purity policy declared on an island (`@app.island(pure=...)`), or None."""
    return getattr(component, "__reflux_island_pure__", None)


def pure_policy(route: Any) -> dict[str, Any] | None:
    """The purity policy declared on a route, or None when the route is not cacheable.

    `pure=True` is the default policy; a dict carries the knobs: `query` (which query parameters
    join the cache key: `False`/absent for none, `True` for the whole query string — the legacy
    form — or a list of declared parameter names) and `mod` (sample every Nth hit for audit). An
    invalid declaration is loud and names the route, because a typo silently dropping a page out
    of the cache is worse.
    """
    meta = getattr(route, "meta", None) or {}
    raw = meta.get("pure")
    return _normalize_pure(raw, f"route {route.path!r}")


def query_key(query: dict[str, list[str]], names: tuple[str, ...] | None = None) -> tuple:
    """A canonical, hashable form of the request's query mapping (repeated keys keep their order).

    With `names`, only those parameter names participate in the key; undeclared parameters are
    ignored, which is what a declared query contract means for the cache key.
    """
    if names is None:
        pairs = ((str(key), tuple(values)) for key, values in query.items())
    else:
        allowed = set(names)
        pairs = (
            (str(key), tuple(values))
            for key, values in query.items()
            if str(key) in allowed
        )
    return tuple(sorted(pairs))


def check_codec(codec: str) -> str:
    """Validate a snapshot cache codec name (`acc` binary default, `json` readable opt-in)."""
    if codec not in CODECS:
        raise ValueError(f"cache_codec must be one of {CODECS}, got {codec!r}")
    return codec


def frame_bytes(frame: Sequence[dict], codec: str = "acc") -> bytes:
    """The exact bytes a structure frame is cached as (and the bytes the hash covers)."""
    check_codec(codec)
    if codec == "acc":
        return acc_codec.encode_frame(list(frame))
    return json.dumps(frame, ensure_ascii=False).encode("utf-8")


def decode_frame_bytes(raw: bytes, codec: str = "acc") -> Any:
    """Decode cached bytes back to the action list (used by audit diffs)."""
    check_codec(codec)
    if codec == "acc":
        return acc_codec.decode_frame(raw)
    return json.loads(raw.decode("utf-8"))


def frame_hash(frame: Sequence[dict], codec: str = "acc") -> str:
    return content_digest(frame_bytes(frame, codec=codec))


def page_ops(frame: Sequence[dict]) -> list[dict]:
    """The page half of a structure frame: everything except the root `create(shell)`.

    The cached structure frame is the initial-draw frame (`create(shell)` plus the routes ops).
    An in-app navigation already has the shell, so the page entry serves only the routes ops — a
    `set(routes, …)` written over the existing shell, never a second shell create.
    """
    return [
        op
        for op in frame
        if not (op.get("action") == "create" and op.get("slot", "") == "")
    ]


def _has_dynamic_wire(node: Any) -> bool:
    """Whether a page tree binds a slot or a closure landing (so the live channel owns writes)."""
    if isinstance(node, list):
        return any(_has_dynamic_wire(item) for item in node)
    if isinstance(node, dict):
        if "sink" in node:
            return True
        for key in ("slot", "dest"):
            maps = node.get(key)
            if isinstance(maps, dict):
                for bind in maps.values():
                    if isinstance(bind, dict):
                        if isinstance(bind.get("name"), str) and bind["name"]:
                            return True
                        if "__landing__" in bind:
                            return True
        return any(_has_dynamic_wire(value) for value in node.values())
    return False


def static_page_ops(ops: Sequence[dict]) -> bool:
    """True when a cached page frame is only a static `set(routes, …)` tree.

    Such a page needs no live page draw on navigation: the client already applied the cached
    routes, there are no seeds to send, and there are no page closures to name. Anything else —
    a bound slot, a sink, another op — stays on the live channel (`device.snapshot` only skips the
    structure frame when it matches, the seeds still go out).
    """
    if not ops:
        return False
    for op in ops:
        if op.get("action") != "set" or op.get("slot") != ROUTES_SLOT:
            return False
        if _has_dynamic_wire(op.get("data")):
            return False
    return True


class SnapshotError(Exception):
    """A materialization that could not produce a valid structure frame."""


class BlobStore:
    """Immutable, content-addressed bytes. A key is a digest from `content_digest`; a write is idempotent."""

    def put_if_absent(self, digest: str, data: bytes) -> None:
        raise NotImplementedError

    def get(self, digest: str) -> bytes | None:
        raise NotImplementedError


class LocalBlobStore(BlobStore):
    """One directory of `<digest><extension>` files; writes land by rename so a reader never sees half.

    A key is a digest produced by `content_digest`: 22 base64url characters, a safe file name. The
    store does not re-check the shape — the HTTP boundary parses untrusted path segments once.
    """

    def __init__(self, directory: str | Path, *, extension: str = ".acc") -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.extension = extension if extension.startswith(".") else f".{extension}"

    def _path(self, digest: str) -> Path:
        return self.directory / f"{digest}{self.extension}"

    def put_if_absent(self, digest: str, data: bytes) -> None:
        target = self._path(digest)
        if target.is_file():
            return
        temp = target.with_name(f".{target.name}.{os.getpid()}.{id(data)}.tmp")
        try:
            temp.write_bytes(data)
            os.replace(temp, target)
        finally:
            if temp.exists():
                temp.unlink(missing_ok=True)

    def get(self, digest: str) -> bytes | None:
        try:
            target = self._path(digest)
        except ValueError:
            return None
        return target.read_bytes() if target.is_file() else None



class MemoryBlobStore(BlobStore):
    """An in-memory store for tests and for a process that does not want a directory."""

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    def put_if_absent(self, digest: str, data: bytes) -> None:
        self._data.setdefault(digest, data)

    def get(self, digest: str) -> bytes | None:
        return self._data.get(digest)


class RouteIndex:
    """The mutable route key -> structure-hash table: lookup, put, batch, entries, delete."""

    def lookup(self, route: str, values: tuple[str, ...], query: Any = None) -> str | None:
        raise NotImplementedError

    def put(self, route: str, values: tuple[str, ...], query: Any, digest: str) -> None:
        raise NotImplementedError

    def delete(self, route: str, values: tuple[str, ...], query: Any = None) -> str | None:
        """Drop one key; return the hash that was there (or None when nothing was)."""
        raise NotImplementedError

    def delete_route(self, route: str) -> int:
        """Drop every key of one route pattern; return how many entries were removed."""
        raise NotImplementedError

    def batch(self, entries: Sequence[tuple[str, tuple[str, ...], Any, str]]) -> None:
        for route, values, query, digest in entries:
            self.put(route, values, query, digest)

    def entries(self) -> list[tuple[str, tuple[str, ...], Any, str]]:
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError


class MemoryRouteIndex(RouteIndex):
    """Nested dicts per route pattern (one level per parameter value), capped by LRU order.

    The cap is a safety bound: a parameterised route is fed by request input, so an unbounded
    table is both a memory leak and a cache-poisoning surface. Eviction drops the oldest entry.
    """

    def __init__(self, max_entries: int = 4096) -> None:
        if max_entries < 1:
            raise ValueError(f"max_entries must be >= 1, got {max_entries!r}")
        self.max_entries = int(max_entries)
        self._tables: dict[str, dict] = {}
        self._order: OrderedDict[tuple, None] = OrderedDict()

    @staticmethod
    def _steps(values: tuple[str, ...], query: Any) -> tuple:
        return tuple(values) + (() if query is None else ((query,),))

    def _leaf(self, route: str, values: tuple[str, ...], query: Any) -> dict | None:
        table = self._tables.get(route)
        if table is None:
            return None
        node = table
        for step in self._steps(values, query):
            if not isinstance(node, dict) or step not in node:
                return None
            node = node[step]
        return node if isinstance(node, dict) else None

    def lookup(self, route: str, values: tuple[str, ...], query: Any = None) -> str | None:
        node = self._leaf(route, values, query)
        if node is None:
            return None
        digest = node.get(_LEAF)
        if isinstance(digest, str):
            self._order.move_to_end((route, self._steps(values, query)))
            return digest
        return None

    def put(self, route: str, values: tuple[str, ...], query: Any, digest: str) -> None:
        steps = self._steps(values, query)
        node = self._tables.setdefault(route, {})
        for step in steps:
            branch = node.get(step)
            if not isinstance(branch, dict):
                branch = {}
                node[step] = branch
            node = branch
        key = (route, steps)
        if _LEAF not in node:
            self._order[key] = None
        node[_LEAF] = digest
        self._order.move_to_end(key)
        while len(self._order) > self.max_entries:
            old_key, _ = self._order.popitem(last=False)
            self._drop(old_key)

    def _drop(self, key: tuple) -> None:
        route, steps = key
        table = self._tables.get(route)
        if not isinstance(table, dict):
            return
        trail: list[tuple[dict, Any]] = []
        node: Any = table
        for step in steps:
            if not isinstance(node, dict) or step not in node:
                return
            trail.append((node, step))
            node = node[step]
        if isinstance(node, dict):
            node.pop(_LEAF, None)
        for parent, step in reversed(trail):
            child = parent.get(step)
            if isinstance(child, dict) and not child:
                parent.pop(step, None)
        if not table:
            self._tables.pop(route, None)

    def delete(self, route: str, values: tuple[str, ...], query: Any = None) -> str | None:
        node = self._leaf(route, values, query)
        if node is None:
            return None
        digest = node.get(_LEAF)
        steps = self._steps(values, query)
        self._drop((route, steps))
        self._order.pop((route, steps), None)
        return digest if isinstance(digest, str) else None

    def delete_route(self, route: str) -> int:
        table = self._tables.pop(route, None)
        if not isinstance(table, dict):
            return 0
        stale = [key for key in self._order if key[0] == route]
        for key in stale:
            self._order.pop(key, None)
        return len(stale)

    def entries(self) -> list[tuple[str, tuple[str, ...], Any, str]]:
        rows: list[tuple[str, tuple[str, ...], Any, str]] = []
        for route, steps in list(self._order):
            table = self._tables.get(route)
            if not isinstance(table, dict):
                continue
            node: Any = table
            for step in steps:
                if not isinstance(node, dict) or step not in node:
                    node = None
                    break
                node = node[step]
            digest = node.get(_LEAF) if isinstance(node, dict) else None
            if not isinstance(digest, str):
                continue
            values = tuple(step for step in steps if isinstance(step, str))
            query = next((step for step in steps if not isinstance(step, str)), None)
            rows.append((route, values, query, digest))
        return rows

    def clear(self) -> None:
        self._tables.clear()
        self._order.clear()

    def __len__(self) -> int:
        return len(self._order)


class _SnapshotDevice:
    """The anonymous stand-in a materialization draws on: no identity, no socket, caches nothing.

    It mirrors the device surface the draw path touches (path/query/data/landings/shell_drawn and
    `emit`/`send` into a list) — not the full `Device`, which belongs to a connection.
    """

    def __init__(self, path: str, query: dict[str, list[str]], app: Any) -> None:
        self.id = "snapshot"
        self.path = path
        self.query = query
        self.app = app
        self.data: dict[str, Any] = {}
        self.connected = False
        self.shell_drawn = False
        self.stale = False
        self.landings: dict[str, Any] = {}
        self.headers: dict[str, str] = {}
        self.fragment_origin = "snapshot"
        self.island_fragments: list[dict[str, Any]] = []
        self.emits = 0
        self.frames: list[list[dict]] = []

    def cookies(self) -> dict[str, str]:
        return {}

    def send(self, frame: list[dict]) -> None:
        try:
            ingest.check_frame(frame)
        except ingest.Refused as bad:
            self.app.stats["refused"] += 1
            self.app.dests.log.append(f"refused snapshot frame for {self.path}: {bad}")
            return
        self.frames.append(frame)

    def emit(self, *operations: dict) -> None:
        self.emits += 1
        self.send(wire.draw(*operations))


class StaticDevice:
    """A one-shot device for a static-mode POST: request facts in, frames collected, then closed.

    It is not in `App.devices`, holds no state across requests and accepts no closure landings; a
    handler answers inside its request (a write after `close()` is an error, because there is no
    channel left to carry it).
    """

    def __init__(
        self,
        app: Any,
        path: str,
        query: dict[str, list[str]],
        headers: dict[str, str] | None = None,
    ) -> None:
        self.id = "static"
        self.path = path
        self.query = query
        self.app = app
        self.data: dict[str, Any] = {}
        self.connected = True
        self.shell_drawn = True
        self.stale = False
        self.snapshot = None
        self.fragment_origin = "static"
        self.island_fragments: list[dict[str, Any]] = []
        self.landings: dict[str, Any] = {}
        self.headers: dict[str, str] = dict(headers or {})
        self.emits = 0
        self.frames: list[list[dict]] = []
        self.closed = False
        self._cookies: dict[str, str] | None = None

    def cookies(self) -> dict[str, str]:
        if self._cookies is None:
            parsed: dict[str, str] = {}
            for part in self.headers.get("cookie", "").split(";"):
                name, _, value = part.partition("=")
                name = name.strip()
                if name and name not in parsed:
                    parsed[name] = value.strip()
            self._cookies = parsed
        return self._cookies

    def send(self, frame: list[dict]) -> None:
        if self.closed:
            raise RuntimeError("static uplink closed: a handler must answer within its request")
        try:
            ingest.check_frame(frame)
        except ingest.Refused as bad:
            self.app.stats["refused"] += 1
            self.app.dests.log.append(f"refused static frame for {self.path}: {bad}")
            return
        self.frames.append(frame)

    def emit(self, *operations: dict) -> None:
        self.emits += 1
        self.send(wire.draw(*operations))


def _sinks(value: Any) -> Iterator[str]:
    """Every `sink.dest` string in a frame tree (named or closure landing)."""
    if isinstance(value, dict):
        sink = value.get("sink")
        if isinstance(sink, dict) and isinstance(sink.get("dest"), str):
            yield sink["dest"]
        dest = value.get("dest")
        if isinstance(dest, dict):
            for bind in dest.values():
                if isinstance(bind, dict) and isinstance(bind.get("name"), str):
                    yield bind["name"]
        for child in value.values():
            yield from _sinks(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _sinks(child)


def _escape_pointer(token: Any) -> str:
    return str(token).replace("~", "~0").replace("/", "~1")


def _first_difference(old: Any, new: Any, path: str = "") -> str | None:
    """A JSON-pointer-ish path of the first differing value between two frames, or None."""
    if type(old) is not type(new):
        return path or "/"
    if isinstance(old, dict):
        for key in sorted(set(old) | set(new), key=str):
            if key not in old or key not in new:
                return f"{path}/{_escape_pointer(key)}"
            found = _first_difference(old[key], new[key], f"{path}/{_escape_pointer(key)}")
            if found is not None:
                return found
        return None
    if isinstance(old, list):
        if len(old) != len(new):
            return f"{path}/{min(len(old), len(new))}"
        for index, (left, right) in enumerate(zip(old, new)):
            found = _first_difference(left, right, f"{path}/{index}")
            if found is not None:
                return found
        return None
    return None if old == new else (path or "/")


class SnapshotCache:
    """Materialises and serves structure frames for `@pure` routes."""

    def __init__(
        self,
        app: Any,
        *,
        blobs: BlobStore | None = None,
        index: RouteIndex | None = None,
        directory: str | Path | None = None,
        birth_check: bool = True,
        audit_interval: float = 300.0,
        audit_budget: int = 4,
        disable_after: int = 3,
        warn_interval: float = 60.0,
        cdn_base: str = "",
        cdn_prefix: str = "",
        codec: str = "acc",
    ) -> None:
        self.app = app
        self.codec = check_codec(codec)
        if blobs is None:
            if directory is None:
                raise TypeError("SnapshotCache needs blobs= or directory=")
            blobs = LocalBlobStore(directory, extension=self.blob_extension)
        self.blobs = blobs
        self.index = index if index is not None else MemoryRouteIndex()
        self.birth_check = birth_check
        self.audit_interval = float(audit_interval)
        self.audit_budget = max(1, int(audit_budget))
        self.disable_after = max(1, int(disable_after))
        self.warn_interval = float(warn_interval)
        self.cdn_base = ""
        self.cdn_prefix = ""
        if cdn_base:
            self.set_cdn(cdn_base, cdn_prefix)
        self.mismatches = 0
        self.disabled: set[str] = set()
        self._inflight: dict[tuple, asyncio.Future] = {}
        self._locations: dict[tuple, tuple[str, dict[str, list[str]]]] = {}
        self._hits: dict[tuple, int] = {}
        self._audited: dict[tuple, float] = {}
        self._audit_factors: dict[tuple, float] = {}
        self._audit_wakeup: asyncio.Event | None = None
        self._page_info: OrderedDict[str, tuple[str, bool]] = OrderedDict()
        self._mismatch_counts: dict[str, int] = {}
        self._warned_at: dict[str, float] = {}
        self._auditing: set[tuple] = set()
        self._audit_pending: set[tuple] = set()
        self._audit_tasks: set[asyncio.Task] = set()
        self._auditor: asyncio.Task | None = None
        # Fragment cache (pure islands): its own index/namespace, page digest -> public manifest,
        # and fragment key -> props kept server-side for lazy rematerialization.
        self.fragments = MemoryRouteIndex()
        self._fragment_props: dict[tuple[str, str], dict[str, Any]] = {}
        self._fragment_manifests: dict[str, list[dict[str, Any]]] = {}
        self._fragment_inflight: dict[tuple[str, str], asyncio.Future] = {}

    def validate_routes(self) -> None:
        """Check every declared route's and pure island's policy at startup — a bad `pure=` fails loud, once."""
        for route in self.app.routes.routes():
            pure_policy(route)
        for name, component in self.app.islands.items():
            if island_pure_policy(component) is not None:
                validate_pure(island_pure_policy(component), f"island {name!r}")

    @property
    def blob_extension(self) -> str:
        """The file suffix / URL extension of cached blobs for this app's cache codec."""
        return ".acc" if self.codec == "acc" else ".json"

    @property
    def blob_content_type(self) -> str:
        return "application/octet-stream" if self.codec == "acc" else "application/json"

    def set_cdn(self, base: str, prefix: str = "") -> None:
        """Point blob reads at a CDN: `<base>/<prefix><hash><ext>` (both are deployment config).

        An empty base keeps the origin's `/cache/<hash><ext>` path. The prefix is the URL path
        segment the deployment mounted the bucket at; slashes on either side are normalised.
        """
        self.cdn_base = base.rstrip("/")
        self.cdn_prefix = prefix.strip("/")

    def blob_url(self, digest: str) -> str:
        """Where a client should read this blob: the CDN when configured, else the origin cache."""
        name = f"{digest}{self.blob_extension}"
        if self.cdn_base:
            path = f"{self.cdn_base}/"
            if self.cdn_prefix:
                path += f"{self.cdn_prefix}/"
            return f"{path}{name}"
        return f"{CACHE_PATH}{name}"

    def _forget_key(self, key: tuple) -> None:
        self._locations.pop(key, None)
        self._hits.pop(key, None)
        self._audited.pop(key, None)
        self._audit_factors.pop(key, None)

    def delete(self, path: str, query: dict[str, list[str]] | None = None) -> bool:
        """Drop the cached structure entry for one concrete address (`True` when one was there).

        Blobs are content-addressed and immutable, so they are left in place: a 302 already cached
        by a CDN may still point at the old hash for its short TTL, and the new content will get a
        new hash on the next materialization. Use `delete_route(pattern)` for every key of a route.
        """
        query = query or {}
        match = self.app.routes.match(path)
        if match is None:
            return False
        keyed = self._key(match, query)
        if keyed is None:
            return False
        values, qk, _mod = keyed
        key = (match.route.path, values, qk)
        removed = self.index.delete(match.route.path, values, qk)
        self._forget_key(key)
        return removed is not None

    def delete_route(self, route: str) -> int:
        """Drop every key of one route pattern and clear its audit state (re-enables it)."""
        if route.startswith("fragment:"):
            count_fragment = self.delete_fragment(route[len("fragment:") :])
            return int(count_fragment) if isinstance(count_fragment, int) else 0
        count = self.index.delete_route(route)
        for mapping in (self._locations, self._hits, self._audited, self._audit_factors):
            for key in [item for item in mapping if item[0] == route]:
                mapping.pop(key, None)
        self._mismatch_counts.pop(route, None)
        self._warned_at.pop(route, None)
        self.disabled.discard(route)
        return count

    def clear(self) -> int:
        """Drop every index entry (blobs stay); return how many entries were removed."""
        entries = self.index.entries()
        fragment_entries = self.fragments.entries()
        self.index.clear()
        self.fragments.clear()
        self._locations.clear()
        self._hits.clear()
        self._audited.clear()
        self._audit_factors.clear()
        self._mismatch_counts.clear()
        self._warned_at.clear()
        self._fragment_props.clear()
        self._fragment_manifests.clear()
        self.disabled.clear()
        return len(entries) + len(fragment_entries)

    def _key(
        self, match: Any, query: dict[str, list[str]]
    ) -> tuple[tuple[str, ...], Any, int | None] | None:
        policy = pure_policy(match.route)
        if policy is None:
            return None
        values = tuple(match.params[name] for name in match.route.names)
        spec = policy["query"]
        if spec is False:
            qk = None
        elif spec is True:
            qk = query_key(query)
        else:
            qk = query_key(query, names=spec)
        return values, qk, policy["mod"]

    async def resolve(self, path: str, query: dict[str, list[str]] | None = None) -> str | None:
        """The structure frame's hash for this address, materializing it on a miss.

        None means "nothing to cache for this address": unknown path, not a `pure` route, a page
        that drew nothing (the 404 fallback), a draw that failed, or a route the audit disabled.
        Such a response tells the client to fall back to the live channel, and no entry is written.

        An index entry is authoritative for blob existence: no blob probe happens here; a missing
        or externally deleted blob is answered 404 by the actual download (ADR 0013).
        """
        query = query or {}
        match = self.app.routes.match(path)
        if match is None:
            return None
        keyed = self._key(match, query)
        if keyed is None:
            return None
        values, qk, mod = keyed
        route_path = match.route.path
        if route_path in self.disabled:
            return None
        key = (route_path, values, qk)
        self._locations[key] = (path, query)
        digest = self.index.lookup(route_path, values, qk)
        if digest is not None:
            if mod is not None:
                hits = self._hits.get(key, 0) + 1
                self._hits[key] = hits
                if hits % mod == 0:
                    self._schedule_audit(route_path, path, query, key, digest)
            return digest
        pending = self._inflight.get(key)
        if pending is not None:
            return await pending
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._inflight[key] = future
        try:
            digest = await self._build(match, path, query, values, qk)
        except Exception as exc:  # noqa: BLE001 — a failed materialization is a miss, not a crash
            self._log(f"snapshot materialize {path!r} failed: {exc!r}")
            digest = None
        finally:
            self._inflight.pop(key, None)
        if not future.done():
            future.set_result(digest)
        return digest

    async def _page_for(self, digest: str) -> tuple[str, bool] | None:
        """The page-half blob for a full structure digest: (page digest, is-static).

        The page half is derived from the cached full structure (root `create(shell)` stripped)
        and stored as its own content-addressed blob under its own digest, so the page entry can 302
        to it just like the frame entry redirects to the full blob. The digest -> page-digest map
        is a bounded in-memory memo; after a restart the first page request re-derives and ensures
        the blob exists.
        """
        cached = self._page_info.get(digest)
        if cached is not None:
            self._page_info.move_to_end(digest)
            return cached
        raw = await asyncio.to_thread(self.blobs.get, digest)
        if raw is None:
            return None
        frame = decode_frame_bytes(raw, self.codec)
        ops = page_ops(frame)
        if not ops:
            return None
        page_raw = frame_bytes(ops, codec=self.codec)
        page_digest = content_digest(page_raw)
        await asyncio.to_thread(self.blobs.put_if_absent, page_digest, page_raw)
        info = (page_digest, static_page_ops(ops))
        self._page_info[digest] = info
        self._page_info.move_to_end(digest)
        while len(self._page_info) > 4096:
            self._page_info.popitem(last=False)
        return info

    async def page_info(
        self, path: str, query: dict[str, list[str]] | None = None
    ) -> tuple[str, str, bool] | None:
        """The page-half entry for an in-app navigation: (page hash, full structure hash, static).

        Resolves (and materializes on a miss) through the same entry as the initial frame, derives
        the page-only blob and stores it content-addressed under its own digest. None means the
        address has no cacheable structure.
        """
        digest = await self.resolve(path, query)
        if digest is None:
            return None
        info = await self._page_for(digest)
        if info is None:
            return None
        page_digest, static = info
        return page_digest, digest, static

    async def page(
        self, path: str, query: dict[str, list[str]] | None = None
    ) -> tuple[bytes, str, bool] | None:
        """The page-only frame bytes, full structure hash, and is-static flag for one address."""
        info = await self.page_info(path, query)
        if info is None:
            return None
        page_digest, digest, static = info
        raw = await asyncio.to_thread(self.blobs.get, page_digest)
        if raw is None:
            return None
        return raw, digest, static

    async def _build(
        self,
        match: Any,
        path: str,
        query: dict[str, list[str]],
        values: tuple[str, ...],
        qk: Any,
    ) -> str | None:
        frame, fragments = await self._structure(path, query)
        if frame is None:
            return None
        raw = frame_bytes(frame, codec=self.codec)
        digest = content_digest(raw)
        if self.birth_check:
            again, _again_fragments = await self._structure(path, query)
            if again is None:
                self.mismatches += 1
                self._log(
                    f"snapshot birth check: route {match.route.path!r} path {path!r} drew nothing "
                    f"on the second draw (first {digest[:16]})"
                )
            else:
                raw_again = frame_bytes(again, codec=self.codec)
                if raw_again != raw:
                    self.mismatches += 1
                    other = content_digest(raw_again)
                    self._log(
                        f"snapshot birth check: route {match.route.path!r} path {path!r} "
                        f"is not invariant ({digest[:16]} -> {other[:16]})"
                    )
        await asyncio.to_thread(self.blobs.put_if_absent, digest, raw)
        for ref in fragments:
            self._fragment_props[(ref["island"], ref["key"])] = ref["props"]
        if fragments:
            for ref in fragments:
                fragment_digest = await self.resolve_fragment(ref["island"], ref["key"])
                if fragment_digest is None:
                    raise SnapshotError(
                        f"fragment {ref['island']!r} ({ref['key'][:16]}) failed to materialize"
                    )
        self.index.put(match.route.path, values, qk, digest)
        self._fragment_manifests[digest] = self._public_manifest(fragments)
        self._audited[(match.route.path, values, qk)] = time.monotonic()
        self._wake_audit()
        return digest

    async def _structure(
        self, path: str, query: dict[str, list[str]]
    ) -> tuple[list[dict] | None, list[dict]]:
        device = _SnapshotDevice(path, dict(query), self.app)
        composed = await self.app._compose(device)
        if composed is None:
            return None, []
        frame, drew, _seeds = composed
        fragments = list(getattr(device, "island_fragments", []))
        if not drew:
            return None, fragments  # nothing matched (the 404 fallback) — not cacheable
        try:
            ingest.check_frame(frame)
        except ingest.Refused as bad:
            raise SnapshotError(str(bad)) from bad
        if getattr(self.app, "mode", None) == "static":
            self._check_named_landings(frame)
        return frame, fragments

    # --- fragments (pure islands) ------------------------------------------------------

    @staticmethod
    def _fragment_route(name: str) -> str:
        return f"fragment:{name}"

    @staticmethod
    def _fragment_entry(name: str, key_hash: str) -> str:
        return f"{FRAGMENT_PATH}/{quote(name, safe='')}/{key_hash}"

    def _public_manifest(self, fragments: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        public: list[dict[str, Any]] = []
        for ref in fragments:
            slot = ref["slot"]
            if slot in seen:
                continue
            seen.add(slot)
            public.append(
                {
                    "slot": slot,
                    "island": ref["island"],
                    "key": ref["key"],
                    "entry": self._fragment_entry(ref["island"], ref["key"]),
                }
            )
        return public

    async def _fragment_structure(
        self,
        component: Any,
        name: str,
        key_hash: str,
        props: dict[str, Any],
    ) -> list[dict] | None:
        from .islands import fragment_slot, render_fragment
        from .signals import drawing

        path = f"/__reflux_fragment__/{name}/{key_hash}"
        device = _SnapshotDevice(path, {}, self.app)
        ctx = self.app.context(device)
        try:
            with drawing(ctx):
                node = render_fragment(
                    component, name=name, key_hash=key_hash, props=props, ctx=ctx
                )
            frame = [wire.set(fragment_slot(name, key_hash), node)]
            ingest.check_frame(frame)
        except ingest.Refused as bad:
            raise SnapshotError(str(bad)) from bad
        except SnapshotError:
            raise
        except Exception as exc:  # noqa: BLE001 — a fragment draw failure is a SnapshotError
            raise SnapshotError(
                f"fragment {name!r} draw failed ({key_hash[:16]}): {exc!r}"
            ) from exc
        if getattr(self.app, "mode", None) == "static":
            self._check_named_landings(frame)
        return frame

    async def _materialize_fragment(
        self, name: str, key_hash: str, props: dict[str, Any]
    ) -> str | None:
        route = self._fragment_route(name)
        values = (key_hash,)
        existing = self.fragments.lookup(route, values, None)
        if existing is not None:
            return existing
        component = self.app.islands.get(name)
        if component is None:
            return None
        if island_pure_policy(component) is None:
            return None
        frame = await self._fragment_structure(component, name, key_hash, props)
        if frame is None:
            return None
        raw = frame_bytes(frame, codec=self.codec)
        digest = content_digest(raw)
        if self.birth_check:
            again = await self._fragment_structure(component, name, key_hash, props)
            if again is None or frame_bytes(again, codec=self.codec) != raw:
                self.mismatches += 1
                other = content_digest(frame_bytes(again or [], codec=self.codec))
                self._log(
                    f"snapshot birth check: fragment {name!r} ({key_hash[:16]}) "
                    f"is not invariant ({digest[:16]} -> {other[:16]})"
                )
        await asyncio.to_thread(self.blobs.put_if_absent, digest, raw)
        self.fragments.put(route, values, None, digest)
        self._audited[(route, values, None)] = time.monotonic()
        return digest

    async def resolve_fragment(self, name: str, key_hash: str) -> str | None:
        """Serve one pure-island fragment blob by identity, materializing on a miss.

        Like `resolve`, a fragment index entry is authoritative; no blob probe happens here.
        """
        if not isinstance(name, str) or not name:
            return None
        if (name, key_hash) not in self._fragment_props:
            return None
        props = self._fragment_props[(name, key_hash)]
        route = self._fragment_route(name)
        if route in self.disabled:
            return None
        values = (key_hash,)
        existing = self.fragments.lookup(route, values, None)
        if existing is not None:
            return existing
        pending = self._fragment_inflight.get((name, key_hash))
        if pending is not None:
            return await pending
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._fragment_inflight[(name, key_hash)] = future
        try:
            digest = await self._materialize_fragment(name, key_hash, props)
        except Exception as exc:  # noqa: BLE001 — a bad fragment is a miss, not a crash
            self._log(f"fragment materialize {name!r} failed: {exc!r}")
            digest = None
        finally:
            self._fragment_inflight.pop((name, key_hash), None)
        if not future.done():
            future.set_result(digest)
        return digest

    async def manifest(
        self, path: str, query: dict[str, list[str]] | None = None
    ) -> list[dict[str, Any]] | None:
        """The public fragment manifest for one page address (None when not cacheable)."""
        query = query or {}
        resolved = await self.page_info(path, query)
        if resolved is None:
            return None
        page_digest, digest, _static = resolved
        cached = self._fragment_manifests.get(digest)
        if cached is not None:
            return list(cached)
        frame, fragments = await self._structure(path, query)
        if frame is None:
            return None
        for ref in fragments:
            self._fragment_props[(ref["island"], ref["key"])] = ref["props"]
        public = self._public_manifest(fragments)
        self._fragment_manifests[digest] = public
        return list(public)

    def delete_fragment(self, name: str, key_hash: str | None = None) -> int | bool:
        """Drop one fragment index key (or every key for one island); blobs stay immutable."""
        route = self._fragment_route(name)
        if key_hash is None:
            count = self.fragments.delete_route(route)
            for mapping in (self._locations, self._hits, self._audited, self._audit_factors):
                for key in [item for item in mapping if item[0] == route]:
                    mapping.pop(key, None)
            self._mismatch_counts.pop(route, None)
            self._warned_at.pop(route, None)
            self.disabled.discard(route)
            return count
        removed = self.fragments.delete(route, (key_hash,), None)
        self._forget_key((route, (key_hash,), None))
        return removed is not None

    def _check_named_landings(self, frame: Sequence[dict]) -> None:
        names = set(self.app.dests.names())
        for dest in _sinks(frame):
            if dest.startswith(RESERVED_PREFIX):
                continue
            if dest not in names:
                raise SnapshotError(
                    f"static mode needs named landings: {dest!r} is not registered"
                )

    # --- audit -------------------------------------------------------------------------

    def _wake_audit(self) -> None:
        """Wake the periodic loop when a new key needs scheduling (no-op before begin)."""
        if self._audit_wakeup is not None:
            self._audit_wakeup.set()

    def audit_factor(self, key: tuple) -> float:
        """The current adaptive factor for one cache key (starts at 1.0)."""
        return self._audit_factors.get(key, 1.0)

    def audit_interval_for(self, key: tuple) -> float:
        """The next verification interval for one key: base interval × its time factor."""
        return self.audit_interval * self.audit_factor(key)

    def _schedule_audit(
        self,
        route_path: str,
        path: str,
        query: dict[str, list[str]],
        key: tuple,
        digest: str,
    ) -> None:
        if key in self._auditing or key in self._audit_pending:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._audit_pending.add(key)
        task = loop.create_task(self._audit_key(route_path, path, query, key, digest))
        self._audit_tasks.add(task)

        def done(finished: asyncio.Task) -> None:
            self._audit_tasks.discard(finished)
            self._audit_pending.discard(key)

        task.add_done_callback(done)

    async def _audit_key(
        self,
        route_path: str,
        path: str,
        query: dict[str, list[str]],
        key: tuple,
        digest: str,
    ) -> bool:
        """Re-draw one cached entry and compare bytes.

        Runs as its own task (periodic due loop or `mod` sample); callers never wait for it on the
        request path. A stable draw doubles the key's time factor (next verification later), a
        mismatch / empty draw / exception halves it (next verification sooner). Returns success.
        """
        ok = False
        self._auditing.add(key)
        try:
            self._audited[key] = time.monotonic()
            frame, _fragments = await self._structure(path, query)
            if frame is None:
                self._record_mismatch(route_path, path, key, digest, None, None)
            else:
                raw = frame_bytes(frame, codec=self.codec)
                fresh = content_digest(raw)
                if fresh == digest:
                    ok = True
                else:
                    old_frame = None
                    old_raw = await asyncio.to_thread(self.blobs.get, digest)
                    if old_raw is not None:
                        with contextlib.suppress(ValueError):
                            old_frame = decode_frame_bytes(old_raw, self.codec)
                    diff = _first_difference(old_frame, frame) if old_frame is not None else None
                    self._record_mismatch(route_path, path, key, digest, fresh, diff)
        except Exception as exc:  # noqa: BLE001 — a bad audit is a log line, never a crash
            self._log(f"snapshot audit {path!r} failed: {exc!r}")
        finally:
            factor = self._audit_factors.get(key, 1.0)
            if ok:
                factor = min(factor * 2.0, AUDIT_FACTOR_MAX)
            else:
                factor = max(factor / 2.0, AUDIT_FACTOR_MIN)
            self._audit_factors[key] = factor
            self._audited[key] = time.monotonic()
            self._auditing.discard(key)
        return ok

    def _record_mismatch(
        self,
        route_path: str,
        path: str,
        key: tuple,
        old_digest: str,
        new_digest: str | None,
        diff: str | None,
    ) -> None:
        self.mismatches += 1
        count = self._mismatch_counts.get(route_path, 0) + 1
        self._mismatch_counts[route_path] = count
        now = time.monotonic()
        last = self._warned_at.get(route_path)
        if last is None or now - last >= self.warn_interval:
            self._warned_at[route_path] = now
            record: dict[str, Any] = {
                "event": "snapshot.audit.mismatch",
                "route": route_path,
                "path": path,
                "key": [list(key[1]), key[2]],
                "old": old_digest,
                "new": new_digest,
            }
            if diff is not None:
                record["diff"] = diff
            self._log("snapshot audit: " + json.dumps(record, ensure_ascii=False))
        if count >= self.disable_after and route_path not in self.disabled:
            self.disabled.add(route_path)
            self._log(
                f"snapshot audit: disabled route {route_path!r} after {count} mismatches"
            )

    def _path_for(self, route_path: str, values: tuple[str, ...]) -> str:
        route = next((item for item in self.app.routes.routes() if item.path == route_path), None)
        if route is None:
            return route_path
        parts: list[str] = []
        index = 0
        for kind, value in route.specs:
            if kind == "static":
                parts.append(value)
            elif kind == "tail":
                value = values[index] if index < len(values) else ""
                index += 1
                if value:
                    parts.append(quote(value, safe="/"))
            else:
                value = values[index] if index < len(values) else ""
                index += 1
                parts.append(quote(value, safe=""))
        return "/" + "/".join(parts)

    def _audit_location(self, route_path: str, values: tuple[str, ...], qk: Any) -> tuple[str, dict[str, list[str]]]:
        key = (route_path, values, qk)
        location = self._locations.get(key)
        if location is not None:
            return location
        path = self._path_for(route_path, values)
        query = {name: list(found) for name, found in qk} if qk is not None else {}
        return path, query

    async def _audit_fragment_key(
        self, name: str, key_hash: str, key: tuple, digest: str
    ) -> bool:
        """Re-draw one cached fragment entry and compare bytes (same adaptive policy)."""
        ok = False
        route = self._fragment_route(name)
        path = f"/__reflux_fragment__/{name}/{key_hash}"
        self._auditing.add(key)
        try:
            self._audited[key] = time.monotonic()
            props = self._fragment_props.get((name, key_hash))
            component = self.app.islands.get(name)
            frame = None
            if (
                props is not None
                and component is not None
                and island_pure_policy(component) is not None
            ):
                frame = await self._fragment_structure(component, name, key_hash, props)
            if frame is None:
                self._record_mismatch(route, path, key, digest, None, None)
            else:
                raw = frame_bytes(frame, codec=self.codec)
                fresh = content_digest(raw)
                if fresh == digest:
                    ok = True
                else:
                    old_frame = None
                    old_raw = await asyncio.to_thread(self.blobs.get, digest)
                    if old_raw is not None:
                        with contextlib.suppress(ValueError):
                            old_frame = decode_frame_bytes(old_raw, self.codec)
                    diff = _first_difference(old_frame, frame) if old_frame is not None else None
                    self._record_mismatch(route, path, key, digest, fresh, diff)
        except Exception as exc:  # noqa: BLE001 — a bad audit is a log line, never a crash
            self._log(f"fragment audit {name!r} ({key_hash[:16]}) failed: {exc!r}")
        finally:
            factor = self._audit_factors.get(key, 1.0)
            if ok:
                factor = min(factor * 2.0, AUDIT_FACTOR_MAX)
            else:
                factor = max(factor / 2.0, AUDIT_FACTOR_MIN)
            self._audit_factors[key] = factor
            self._audited[key] = time.monotonic()
            self._auditing.discard(key)
        return ok

    async def _run_audit(
        self, route_path: str, values: tuple[str, ...], qk: Any, digest: str
    ) -> tuple[str, tuple[str, ...], Any]:
        key = (route_path, values, qk)
        if route_path.startswith("fragment:"):
            name = route_path[len("fragment:") :]
            key_hash = values[0] if values else ""
            await self._audit_fragment_key(name, key_hash, key, digest)
        else:
            path, query = self._audit_location(route_path, values, qk)
            await self._audit_key(route_path, path, query, key, digest)
        return key

    def _all_index_entries(self) -> list[tuple[str, tuple[str, ...], Any, str]]:
        return list(self.index.entries()) + list(self.fragments.entries())

    def _due_entries(self, now: float) -> list[tuple[float, str, tuple[str, ...], Any, str]]:
        """Index entries (pages and fragments) whose adaptive interval has elapsed, earliest first."""
        due: list[tuple[float, str, tuple[str, ...], Any, str]] = []
        if self.audit_interval <= 0:
            return due
        for route_path, values, qk, digest in self._all_index_entries():
            if route_path in self.disabled:
                continue
            key = (route_path, values, qk)
            last = self._audited.get(key)
            if last is None:
                last = now
                self._audited[key] = now
            due_at = last + self.audit_interval * self._audit_factors.get(key, 1.0)
            if due_at <= now:
                due.append((due_at, route_path, values, qk, digest))
        due.sort(key=lambda row: row[0])
        return due

    def _next_audit_delay(self, now: float) -> float:
        """Seconds until the next due entry (or one base interval when the cache is empty)."""
        if self.audit_interval <= 0:
            return 1.0
        delays: list[float] = []
        for route_path, values, qk, _digest in self._all_index_entries():
            if route_path in self.disabled:
                continue
            key = (route_path, values, qk)
            last = self._audited.get(key)
            if last is None:
                last = now
                self._audited[key] = now
            delays.append(last + self.audit_interval * self._audit_factors.get(key, 1.0) - now)
        if not delays:
            return max(0.001, self.audit_interval * (0.5 + random.random() * 0.5))
        return max(0.001, min(delays))

    async def audit_due(self, budget: int | None = None) -> list[tuple[str, tuple[str, ...], Any]]:
        """Check entries whose factor-scaled interval has elapsed (the background loop's path)."""
        limit = self.audit_budget if budget is None else max(1, int(budget))
        now = time.monotonic()
        checked: list[tuple[str, tuple[str, ...], Any]] = []
        for _due_at, route_path, values, qk, digest in self._due_entries(now)[:limit]:
            checked.append(await self._run_audit(route_path, values, qk, digest))
        return checked

    async def audit_once(self, budget: int | None = None) -> list[tuple[str, tuple[str, ...], Any]]:
        """Re-draw the least recently audited entries; return the keys checked.

        Manual/forced audit: ignores the adaptive due time. The periodic server loop uses
        `audit_due`, which waits for each key's `audit_interval_for(key)` (base × time factor).
        """
        limit = self.audit_budget if budget is None else max(1, int(budget))
        entries = [
            row for row in self._all_index_entries() if row[0] not in self.disabled
        ]
        entries.sort(key=lambda row: self._audited.get((row[0], row[1], row[2]), 0.0))
        checked: list[tuple[str, tuple[str, ...], Any]] = []
        for route_path, values, qk, digest in entries[:limit]:
            checked.append(await self._run_audit(route_path, values, qk, digest))
        return checked

    async def begin(self) -> None:
        """Start the periodic audit on the serving loop (no-op without an interval)."""
        if self._auditor is not None or self.audit_interval <= 0:
            return
        self._audit_wakeup = asyncio.Event()
        self._auditor = asyncio.create_task(self._audit_loop())

    async def end(self) -> None:
        """Stop the auditor and any in-flight audit tasks."""
        task, self._auditor = self._auditor, None
        self._audit_wakeup = None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        for running in list(self._audit_tasks):
            running.cancel()
        self._audit_tasks.clear()
        self._audit_pending.clear()

    async def _audit_loop(self) -> None:
        """Verify due entries in the background; never on the request path.

        Each entry's wait is base interval × its time factor: a stable check doubles the factor
        (interval grows), a mismatch/failure halves it (interval shrinks). Newly materialized keys
        wake the loop so they get scheduled without waiting for the previous entry's backoff.
        """
        while True:
            try:
                checked = await self.audit_due()
                if checked:
                    continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — keep the loop alive
                self._log(f"snapshot audit loop failed: {exc!r}")
            wake = self._audit_wakeup
            if wake is None:
                wake = asyncio.Event()
                self._audit_wakeup = wake
            wake.clear()
            delay = self._next_audit_delay(time.monotonic())
            try:
                await asyncio.wait_for(wake.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass

    def _log(self, message: str) -> None:
        self.app.dests.log.append(message)
