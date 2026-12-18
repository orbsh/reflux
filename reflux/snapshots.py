"""Snapshot frames: the structure half of a page, cached per route key.

The frame a page draws has two kinds of operations: the structure frame (`create(shell)` plus
`set("routes", page)`) and the slot writes a page emits along the way (a signal's first write,
an imperative `ctx.slot(...).set(...)`). Only the structure frame is a function of the route and
its parameters, so this layer caches that frame — content-addressed, served as static JSON — and
leaves every slot write to the live channel.

    from reflux import App
    app = App(mode="hybrid")           # dynamic by default

A page opts in with route meta (`@app.page(..., pure=True)` or `pure={"query": True, "mod": 100}`
— the policy knobs are read here, the contract belongs to the page author). A materialization
runs the real draw on an anonymous stand-in device, takes the structure frame, checks it at the
ingest boundary, stores it by content hash and records the route key -> hash in the index.

Two storage seams: `BlobStore` (immutable, content-addressed) and `RouteIndex` (the mutable
route/param -> hash table). The local implementations live here; a deployment can pass its own
(a shared bucket, a CDN origin, a test double).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from collections import OrderedDict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import ingest, wire
from .protocol import ROUTES_SLOT

__all__ = [
    "BlobStore",
    "LocalBlobStore",
    "MemoryBlobStore",
    "MemoryRouteIndex",
    "RouteIndex",
    "SnapshotCache",
    "pure_policy",
    "query_key",
]

_LEAF = object()


def pure_policy(route: Any) -> dict[str, Any] | None:
    """The purity policy declared on a route, or None when the route is not cacheable.

    `pure=True` is the default policy; a dict carries the knobs: `query` (include the query string
    in the cache key) and `mod` (sample every Nth hit for audit). An invalid declaration is loud
    and names the route, because a typo silently dropping a page out of the cache is worse.
    """
    meta = getattr(route, "meta", None) or {}
    raw = meta.get("pure")
    if raw is None or raw is False:
        return None
    if raw is True:
        return {"query": False, "mod": None}
    if not isinstance(raw, dict):
        raise ValueError(
            f"route {route.path!r}: pure must be True or a policy object, got {raw!r}"
        )
    unknown = sorted(set(raw) - {"query", "mod"})
    if unknown:
        raise ValueError(f"route {route.path!r}: unknown pure keys: {unknown}")
    query = bool(raw.get("query", False))
    mod = raw.get("mod")
    if mod is not None and (not isinstance(mod, int) or isinstance(mod, bool) or mod < 1):
        raise ValueError(f"route {route.path!r}: pure mod must be a positive integer, got {mod!r}")
    return {"query": query, "mod": mod}


def query_key(query: dict[str, list[str]]) -> tuple:
    """A canonical, hashable form of the request's query mapping (repeated keys keep their order)."""
    return tuple(sorted((str(key), tuple(values)) for key, values in query.items()))


def frame_bytes(frame: Sequence[dict]) -> bytes:
    """The exact bytes a frame is written as on the socket (and the bytes the hash covers)."""
    return json.dumps(frame, ensure_ascii=False).encode("utf-8")


def frame_hash(frame: Sequence[dict]) -> str:
    return hashlib.sha256(frame_bytes(frame)).hexdigest()


class SnapshotError(Exception):
    """A materialization that could not produce a valid structure frame."""


class BlobStore:
    """Immutable, content-addressed bytes. A key is a hex digest; a write is idempotent."""

    def put_if_absent(self, digest: str, data: bytes) -> None:
        raise NotImplementedError

    def get(self, digest: str) -> bytes | None:
        raise NotImplementedError

    def exists(self, digest: str) -> bool:
        raise NotImplementedError


class LocalBlobStore(BlobStore):
    """One directory of `<digest>.json` files; writes land by rename so a reader never sees half."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, digest: str) -> Path:
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"not a snapshot digest: {digest!r}")
        return self.directory / f"{digest}.json"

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

    def exists(self, digest: str) -> bool:
        try:
            return self._path(digest).is_file()
        except ValueError:
            return False


class MemoryBlobStore(BlobStore):
    """An in-memory store for tests and for a process that does not want a directory."""

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    def put_if_absent(self, digest: str, data: bytes) -> None:
        self._data.setdefault(digest, data)

    def get(self, digest: str) -> bytes | None:
        return self._data.get(digest)

    def exists(self, digest: str) -> bool:
        return digest in self._data


class RouteIndex:
    """The mutable route key -> structure-hash table: lookup, put, batch, clear."""

    def lookup(self, route: str, values: tuple[str, ...], query: Any = None) -> str | None:
        raise NotImplementedError

    def put(self, route: str, values: tuple[str, ...], query: Any, digest: str) -> None:
        raise NotImplementedError

    def batch(self, entries: Sequence[tuple[str, tuple[str, ...], Any, str]]) -> None:
        for route, values, query, digest in entries:
            self.put(route, values, query, digest)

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
    ) -> None:
        self.app = app
        if blobs is None:
            if directory is None:
                raise TypeError("SnapshotCache needs blobs= or directory=")
            blobs = LocalBlobStore(directory)
        self.blobs = blobs
        self.index = index if index is not None else MemoryRouteIndex()
        self.birth_check = birth_check
        self.mismatches = 0
        self._inflight: dict[tuple, asyncio.Future] = {}

    def validate_routes(self) -> None:
        """Check every declared route's policy at startup — a bad `pure=` fails loud, once."""
        for route in self.app.routes.routes():
            pure_policy(route)

    def _key(
        self, match: Any, query: dict[str, list[str]]
    ) -> tuple[tuple[str, ...], Any] | None:
        policy = pure_policy(match.route)
        if policy is None:
            return None
        values = tuple(match.params[name] for name in match.route.names)
        qk = query_key(query) if policy["query"] else None
        return values, qk

    async def resolve(self, path: str, query: dict[str, list[str]] | None = None) -> str | None:
        """The structure frame's hash for this address, materializing it on a miss.

        None means "nothing to cache for this address": unknown path, not a `pure` route, a page
        that drew nothing (the 404 fallback), or a draw that failed. Such a response tells the
        client to fall back to the live channel, and no entry is written.
        """
        query = query or {}
        match = self.app.routes.match(path)
        if match is None:
            return None
        keyed = self._key(match, query)
        if keyed is None:
            return None
        values, qk = keyed
        digest = self.index.lookup(match.route.path, values, qk)
        if digest is not None and self.blobs.exists(digest):
            return digest
        key = (match.route.path, values, qk)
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

    async def _build(
        self,
        match: Any,
        path: str,
        query: dict[str, list[str]],
        values: tuple[str, ...],
        qk: Any,
    ) -> str | None:
        frame = await self._structure(path, query)
        if frame is None:
            return None
        raw = frame_bytes(frame)
        digest = hashlib.sha256(raw).hexdigest()
        if self.birth_check:
            again = await self._structure(path, query)
            if again is None:
                self.mismatches += 1
                self._log(
                    f"snapshot birth check: route {match.route.path!r} path {path!r} drew nothing "
                    f"on the second draw (first {digest[:16]})"
                )
            else:
                raw_again = frame_bytes(again)
                if raw_again != raw:
                    self.mismatches += 1
                    other = hashlib.sha256(raw_again).hexdigest()
                    self._log(
                        f"snapshot birth check: route {match.route.path!r} path {path!r} "
                        f"is not invariant ({digest[:16]} -> {other[:16]})"
                    )
        self.blobs.put_if_absent(digest, raw)
        self.index.put(match.route.path, values, qk, digest)
        return digest

    async def _structure(self, path: str, query: dict[str, list[str]]) -> list[dict] | None:
        device = _SnapshotDevice(path, dict(query), self.app)
        composed = await self.app._compose(device)
        if composed is None:
            return None
        frame, drew = composed
        if not drew:
            return None  # nothing matched (the 404 fallback) — not cacheable
        try:
            ingest.check_frame(frame)
        except ingest.Refused as bad:
            raise SnapshotError(str(bad)) from bad
        return frame

    def _log(self, message: str) -> None:
        self.app.dests.log.append(message)
