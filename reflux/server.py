"""Static file server for reflux's page, plus the ``/ws`` channel when an app is attached.

A server is one or more **mounts** — a URL prefix mapped to a directory. The page is the root mount
and its assets are a second one (``/static/``), which is what keeps a deep link from resolving an
asset reference against the deep-link directory. Prefixes are matched longest first.

Each mount serves its own modules and pinned assets, same-origin, with caching off (a rebuilt page
must never need a hard refresh), upgrades the channel route to a WebSocket, and hands any *page path*
(no file extension, no such file) to that mount's ``index.html`` — which is what makes a deep link
or a reload work: the client boots and asks the producer what lives at that path. Without an app it
is a plain static server and holds no device.

The transport is asyncio (ADR 0002): aiohttp owns HTTP and the WebSocket handshake, one task per
connection, and the loop runs in a thread of its own so `make_server` keeps the blocking shape its
callers — the gates, `tools/serve.py`, `tools/cdp.py` — already speak.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import threading
import traceback
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote

import aiohttp
from aiohttp import web

from . import ingest
from .protocol import (
    APP_CSS_PATH,
    BOOT_PATH,
    CACHE_PATH,
    FRAGMENT_PATH,
    FRAME_PATH,
    MANIFEST_PATH,
    PAGE_PATH,
    RESERVED_PREFIX,
    UPLINK_PATH,
    parse_digest,
)
from .settle import maybe
from .snapshots import StaticDevice

# A mount entry that is the websocket channel rather than a callable: the socket is one route in the
# same table as the app's own paths, and nothing in the table knows it is special until it is served.
CHANNEL = object()

# The upload endpoint (ADR 0074) — the same shape as CHANNEL: one framework route in the app's mount
# table, put there when the app declares `reflux.upload`, movable by unmount + mount.
UPLOAD = object()

# The upload-signing endpoint (ADR 0014) — where a direct-upload page gets its one-time target URL.
# Same shape as UPLOAD: put in the mount table when the app declares `reflux.upload_sign`.
SIGN = object()

# aiohttp's typed keys for what a request needs to reach: strings would warn on every run, and a
# typo in one would be a KeyError at request time rather than at import.
APP_KEY: web.AppKey = web.AppKey("reflux", object)
MOUNTS_KEY: web.AppKey = web.AppKey("mounts", dict)
HEARTBEAT_KEY: web.AppKey = web.AppKey("heartbeat", float)

# How often the server pings a page, in seconds, and how long it waits for the pong — one number,
# because aiohttp's heartbeat uses one interval for both. The ping is a WebSocket control frame sent
# by the *server*: a browser cannot send one from JS, and the answer comes from the network stack, so
# a page whose main thread is busy still counts as alive. A peer that stops answering is closed by
# aiohttp, its reader ends, and the device leaves the table as any disconnected device does — no
# application-level heartbeat exists anywhere in reflux.
CHANNEL_HEARTBEAT = 10.0


@dataclass(frozen=True)
class Request:
    """One HTTP request, as a mounted route sees it — the facts, and nothing of aiohttp."""

    method: str
    path: str
    query: dict[str, list[str]] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)
    peer: str | None = None
    body: bytes = b""
    # The account this request acts as: resolved from the `X-Reflux-Token` header against the app's
    # token table (the page runtime sends it with an upload); None for an anonymous request or an
    # ordinary route that presented no token.
    user: str | None = None


@dataclass(frozen=True)
class UploadFile:
    """One uploaded file as the `reflux.upload` seam receives it (ADR 0074).

    The bytes are already parsed out of the multipart body and never touch the wire: `name` is the
    browser-reported filename, `size`/`body` the bytes, and `id` the upload node's id from the frame
    when it had one (one page may hold several upload fields).
    """

    name: str
    content_type: str
    size: int
    body: bytes
    id: str | None = None


@dataclass(frozen=True)
class Response:
    """What a mounted route answers with. Bytes or text; the type is the route's to state."""

    status: int = 200
    body: bytes | str = b""
    content_type: str = "text/plain; charset=utf-8"


def _body(value: Any) -> bytes | str:
    """A route may hand back text or bytes; anything else is its repr, which is at least visible."""
    return value if isinstance(value, (bytes, str)) else str(value)


def as_response(answered: Any) -> Response:
    """A route may return a `Response`, a `(status, body)` pair, or the body itself (200)."""
    if isinstance(answered, Response):
        return answered
    if isinstance(answered, tuple) and len(answered) == 2:
        status, body = answered
        return Response(int(status), _body(body))
    if answered is None:
        return Response(404, "not found")
    return Response(200, _body(answered))


# Deterministic content types: don't leave module MIME to the host's /etc/mime.types,
# because a wrong type makes the browser refuse the module.
_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".json": "application/json",
    ".css": "text/css",
    ".html": "text/html",
    ".svg": "image/svg+xml",
    ".txt": "text/plain",
}

NO_CACHE = "no-cache"
# Snapshot cache responses (docs/ideas/static-materializer.md): a content-addressed blob never
# changes, so it is immutable; the frame entry's path -> hash answer is what moves on a restart,
# so its TTL is short (and it carries the hash in a header for the client's hello).
IMMUTABLE = "public, max-age=31536000, immutable"
LOOKUP_CACHE = "public, max-age=30"


def _content_type(path: Path) -> str:
    known = _TYPES.get(path.suffix.lower())
    if known:
        return known
    guessed = mimetypes.guess_type(path.name)[0]
    return guessed or "application/octet-stream"


def _inside(remainder: str) -> str | None:
    """A mount-relative path with every escape removed — or None when the request tried one.

    The mount's directory is the ceiling: `..` is dropped rather than followed, so no spelling of a
    path can reach outside the tree the operator named.
    """
    parts: list[str] = []
    for piece in remainder.split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            return None
        parts.append(piece)
    return "/".join(parts)


async def _serve_file(path: Path, status: int = 200) -> web.Response:
    payload = await asyncio.to_thread(path.read_bytes)
    return web.Response(
        status=status,
        body=payload,
        content_type=_content_type(path),
    )


def _app_stylesheets(app: Any) -> tuple[Path, ...]:
    """The declared stylesheet files, oldest-compatible with a single-path app object."""
    sheets = getattr(app, "stylesheets", None) if app is not None else None
    if sheets is not None:
        return tuple(sheets)
    single = getattr(app, "stylesheet", None) if app is not None else None
    return () if single is None else (single,)


async def _serve_index(path: Path, app: Any) -> web.Response:
    """The library's page, plus the app's stylesheet link when the app declared one (ADR 0017).

    Injected at serve time, before `</head>`: after `trait.css` and `reflux.css`, so the app's rules
    sit later in the same cascade. A document without `</head>` is served as-is — the page is the
    library's and always has one; an app-supplied one that does not cannot be linked.
    """
    payload = await asyncio.to_thread(path.read_bytes)
    if _app_stylesheets(app):
        tag = f'  <link rel="stylesheet" href="{APP_CSS_PATH}">\n'.encode("utf-8")
        marker = b"</head>"
        if marker in payload:
            payload = payload.replace(marker, tag + marker, 1)
    return web.Response(
        status=200,
        body=payload,
        content_type=_content_type(path),
    )


def _split_type(content_type: str) -> tuple[str, str | None]:
    """`"text/plain; charset=utf-8"` → `("text/plain", "utf-8")`.

    aiohttp refuses a charset inside the type argument — one header, two parameters, and it owns
    the spelling. The `Response` dataclass keeps the old single-string shape so a route can still
    say `text/html; charset=utf-8`.
    """
    kind, _, rest = content_type.partition(";")
    charset = None
    for part in rest.split(";"):
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            charset = value.strip().strip('"')
    return kind.strip(), charset


def _response(answered: Response) -> web.Response:
    payload = answered.body.encode("utf-8") if isinstance(answered.body, str) else answered.body
    kind, charset = _split_type(answered.content_type)
    return web.Response(status=answered.status, body=payload, content_type=kind, charset=charset)


def build_application(
    app: Any,
    mounts: dict[str, Path],
    heartbeat: float = CHANNEL_HEARTBEAT,
    max_body: int | None = None,
) -> web.Application:
    """One aiohttp application for a mount table, with the app's own routes in front of it."""

    application = (
        web.Application(client_max_size=int(max_body)) if max_body is not None else web.Application()
    )
    application[MOUNTS_KEY] = mounts
    application[APP_KEY] = app
    application[HEARTBEAT_KEY] = heartbeat

    async def prepare(request: web.Request, response: web.StreamResponse) -> None:
        # A rebuilt page must never need a hard refresh: every response revalidates, unless the
        # handler named its own policy (the immutable snapshot blobs, the short-lived frame entry).
        if "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = NO_CACHE

    application.on_response_prepare.append(prepare)

    async def serve(request: web.Request) -> web.StreamResponse:
        page = request.path

        # The page's boot config: whether the app declared an upload seam, and the path its sentinel
        # currently sits at (ADR 0074). One small GET before `mount()`; the page stays static.
        if page == BOOT_PATH:
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="the boot config is a GET")
            return web.json_response(app.boot() if app is not None else {"upload": None})

        if page == APP_CSS_PATH:
            # The app's own stylesheets (ADR 0017). A framework path: the files are declared by the
            # app (`App(stylesheet=…)`), served here in order, and linked into the library's page.
            sheets = _app_stylesheets(app)
            if not sheets:
                return web.Response(status=404, text="no stylesheet declared")
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="the stylesheet is a GET")
            if len(sheets) == 1:
                return await _serve_file(sheets[0])
            payload = b"\n".join(
                [await asyncio.to_thread(sheet.read_bytes) for sheet in sheets]
            )
            return web.Response(status=200, body=payload, content_type="text/css")

        snapshots = getattr(app, "snapshots", None) if app is not None else None
        raw_path = request.rel_url.raw_path

        if raw_path.startswith(CACHE_PATH) and snapshots is not None:
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="snapshot blobs are GETs")
            name = raw_path[len(CACHE_PATH) :]
            extension = snapshots.blob_extension
            digest = parse_digest(name[: -len(extension)]) if name.endswith(extension) else None
            if digest is None:
                return web.Response(status=404, text="not found")
            blob = snapshots.blobs.get(digest)
            if blob is None:
                return web.Response(status=404, text="not found")
            response = web.Response(
                status=200, body=blob, content_type=snapshots.blob_content_type
            )
            response.headers["Cache-Control"] = IMMUTABLE
            response.headers["X-Reflux-Hash"] = digest
            return response

        if raw_path == FRAME_PATH or raw_path.startswith(FRAME_PATH + "/"):
            if snapshots is None:
                return web.Response(status=404, text="no snapshot cache")
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="a snapshot frame is a GET")
            remainder = raw_path[len(FRAME_PATH) :]
            path = remainder if remainder else "/"
            query = parse_qs(request.rel_url.raw_query_string, keep_blank_values=True)
            digest = await snapshots.resolve(path, query)
            if digest is None:
                return web.Response(status=404, text="nothing cached for this address")
            return web.Response(
                status=302,
                headers={
                    "Location": snapshots.blob_url(digest),
                    "Cache-Control": LOOKUP_CACHE,
                    "X-Reflux-Hash": digest,
                },
            )

        if raw_path == PAGE_PATH or raw_path.startswith(PAGE_PATH + "/"):
            if snapshots is None:
                return web.Response(status=404, text="no snapshot cache")
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="a snapshot page is a GET")
            remainder = raw_path[len(PAGE_PATH) :]
            path = remainder if remainder else "/"
            query = parse_qs(request.rel_url.raw_query_string, keep_blank_values=True)
            page = await snapshots.page_info(path, query)
            if page is None:
                return web.Response(status=404, text="nothing cached for this address")
            page_digest, digest, _static = page
            location = snapshots.blob_url(page_digest)
            separator = "&" if "?" in location else "?"
            return web.Response(
                status=302,
                headers={
                    "Location": f"{location}{separator}structure={digest}",
                    "Cache-Control": LOOKUP_CACHE,
                    "X-Reflux-Hash": digest,
                    "X-Reflux-Page-Hash": page_digest,
                },
            )

        if raw_path == MANIFEST_PATH or raw_path.startswith(MANIFEST_PATH + "/"):
            if snapshots is None:
                return web.Response(status=404, text="no snapshot cache")
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="a fragment manifest is a GET")
            remainder = raw_path[len(MANIFEST_PATH) :]
            path = remainder if remainder else "/"
            query = parse_qs(request.rel_url.raw_query_string, keep_blank_values=True)
            fragments = await snapshots.manifest(path, query)
            if fragments is None:
                return web.Response(status=404, text="nothing cached for this address")
            response = web.json_response({"fragments": fragments})
            response.headers["Cache-Control"] = LOOKUP_CACHE
            return response

        if raw_path == FRAGMENT_PATH or raw_path.startswith(FRAGMENT_PATH + "/"):
            if snapshots is None:
                return web.Response(status=404, text="no snapshot cache")
            if request.method not in ("GET", "HEAD"):
                return web.Response(status=405, text="a fragment is a GET")
            remainder = raw_path[len(FRAGMENT_PATH) :].lstrip("/")
            island_part, separator, key = remainder.rpartition("/")
            key = parse_digest(key) if separator and island_part else None
            if key is None:
                return web.Response(status=404, text="not found")
            digest = await snapshots.resolve_fragment(unquote(island_part), key)
            if digest is None:
                return web.Response(status=404, text="nothing cached for this fragment")
            return web.Response(
                status=302,
                headers={
                    "Location": snapshots.blob_url(digest),
                    "Cache-Control": LOOKUP_CACHE,
                    "X-Reflux-Hash": digest,
                },
            )

        if raw_path == UPLINK_PATH or raw_path.startswith(UPLINK_PATH + "/"):
            if snapshots is None or app is None or getattr(app, "mode", None) != "static":
                return web.Response(status=404, text="no static uplink here")
            if request.method != "POST":
                return web.Response(status=405, text="the static uplink is a POST")
            return await _static_uplink(app, raw_path, request)

        route = (app.mounts.get(page) if app is not None else None)

        if route is CHANNEL:
            if app is not None and getattr(app, "mode", None) == "static":
                return web.Response(status=404, text="static mode has no websocket channel")
            if request.headers.get("Upgrade", "").lower() != "websocket":
                return web.Response(status=426, text="this route is the websocket channel")
            return await _upgrade(app, request)

        if route is UPLOAD:
            return await _upload(app, request)

        if route is SIGN:
            return await _upload_sign(app, request)

        if route is not None and not isinstance(route, (str, Path)):
            return await _route(app, route, page, request)

        if request.method not in ("GET", "HEAD"):
            # Only the app's own routes take a body; a static path answers GET/HEAD and nothing else.
            return web.Response(status=405, text="no route here takes a POST")

        if page + "/" in mounts:
            # "/static" without its slash: send the browser to the mounted root, or every relative
            # reference on that page would resolve against "/" instead.
            raise web.HTTPMovedPermanently(page + "/")

        prefix, root = _mount(mounts, page)
        if prefix is None:
            return web.Response(status=404, text="nothing mounted here")

        remainder = page[len(prefix) :] if prefix != "/" else page[1:]
        safe = _inside(remainder)
        if safe is None:
            return web.Response(status=404, text="nothing mounted here")

        target = root / safe if safe else root
        looks_like_page = not Path(safe).suffix
        if target.is_dir() or (looks_like_page and not target.is_file()):
            index = root / "index.html"
            if not index.is_file():
                return web.Response(status=404, text="nothing mounted here")
            return await _serve_index(index, app if prefix == "/" else None)
        if not target.is_file():
            # A missing module must never come back as HTML, or the browser fails unreadably.
            return web.Response(status=404, text="not found")
        return await _serve_file(target)

    application.router.add_route("*", "/{tail:.*}", serve)
    return application


async def _static_uplink(app: Any, raw_path: str, request: web.Request) -> web.Response:
    """One static-mode uplink: JSON `Outflow` in, one combined action list out.

    The device is a one-shot `StaticDevice` standing at the path in the URL with the request's
    headers and query; frames a handler emits during the request become the response body. Nothing
    outlives the response — no connection state, no broadcast, no deferred push.
    """
    body = await request.read()
    from . import acc as acc_codec

    binary = acc_codec.looks_like_acc(body)
    try:
        frame = acc_codec.decode_uplink(body)
    except ValueError:
        app.stats["refused"] += 1
        app.dests.log.append(f"static uplink: not JSON or acc on {raw_path}")
        return web.Response(status=400, text="an uplink frame is JSON or an acc frame")
    try:
        ingest.check_uplink(frame)
    except ingest.Refused as bad:
        app.stats["refused"] += 1
        app.dests.log.append(f"refused static uplink on {raw_path}: {bad}")
        return web.Response(status=400, text=str(bad))
    dest = frame.get("dest")
    if isinstance(dest, str) and dest.startswith(RESERVED_PREFIX):
        app.stats["refused"] += 1
        app.dests.log.append(f"refused static uplink to {dest!r} on {raw_path}")
        return web.Response(status=400, text="reserved destinations are not static uplinks")
    if isinstance(dest, str) and app.dests.gated(dest):
        app.stats["refused"] += 1
        app.dests.log.append(f"refused gated static uplink {dest!r} on {raw_path}")
        return web.Response(status=403, text="this landing point is gated")
    remainder = raw_path[len(UPLINK_PATH) :]
    path = remainder if remainder else "/"
    query = parse_qs(request.rel_url.raw_query_string, keep_blank_values=True)
    headers = {key.lower(): value for key, value in request.headers.items()}
    device = StaticDevice(app, path, query, headers)
    try:
        async with asyncio.timeout(app.handler_timeout):
            handled = await app.dests.dispatch(device, frame)
    except TimeoutError:
        app.stats["refused"] += 1
        app.dests.log.append(
            f"static handler for {dest!r} ran past {app.handler_timeout}s on {path}"
        )
        return web.Response(status=504, text="the handler ran out of time")
    finally:
        device.closed = True
    if not handled:
        return web.Response(status=404, text="no handler for that destination")
    operations = [op for emitted in device.frames for op in emitted]
    if binary:
        return web.Response(
            status=200,
            body=acc_codec.encode_frame(operations),
            content_type="application/octet-stream",
        )
    payload = json.dumps(operations, ensure_ascii=False).encode("utf-8")
    return web.Response(status=200, body=payload, content_type="application/json")


async def _route(app: Any, route: Any, page: str, request: web.Request) -> web.Response:
    """The app's own callable route: a `Request` in, a `Response` / pair / body out."""
    length = request.content_length or 0
    headers = {key.lower(): value for key, value in request.headers.items()}
    facts = Request(
        method=request.method,
        path=page,
        query=_query(request),
        headers=headers,
        peer=request.remote,
        body=await request.read() if length else b"",
        user=_user_of(app, headers),
    )
    try:
        answered = route(facts)
        if asyncio.iscoroutine(answered):
            answered = await answered
    except Exception as bad:  # noqa: BLE001 — a route's defect is the route's: answer it, keep serving
        print(f"[http] route {page!r} raised: {bad!r}", flush=True)
        return web.Response(status=500, text="the route raised")
    return _response(as_response(answered))


def _query(request: web.Request) -> dict[str, list[str]]:
    """The request's query with every value of a repeated key, blanks kept (the Request contract)."""
    return parse_qs(request.rel_url.raw_query_string, keep_blank_values=True)


def _user_of(app: Any, headers: Mapping[str, str]) -> str | None:
    """The account a request's `X-Reflux-Token` header names — None when it names nobody."""
    token = headers.get("x-reflux-token")
    tokens = getattr(app, "tokens", None)
    if not token or tokens is None:
        return None
    return tokens.touch(token)


async def _upload(app: Any, request: web.Request) -> web.Response:
    """The framework's upload endpoint: multipart in, the seam's JSON value out (ADR 0074)."""
    if request.method != "POST":
        return web.Response(status=405, text="uploads are POSTed here")
    handler = app.hook("upload")
    if handler is None:
        return web.Response(status=404, text="no upload handler")
    try:
        form = await request.post()
    except web.HTTPException:
        raise
    except Exception:  # noqa: BLE001 — a malformed multipart body is the client's defect
        return web.Response(status=400, text="multipart/form-data expected")
    field_value = form.get("file")
    if not isinstance(field_value, web.FileField):
        return web.Response(status=400, text='the multipart field "file" is required')
    body = field_value.file.read()
    node_id = form.get("id")
    file = UploadFile(
        name=field_value.filename or "",
        content_type=field_value.content_type or "application/octet-stream",
        size=len(body),
        body=body,
        id=node_id if isinstance(node_id, str) and node_id else None,
    )
    headers = {key.lower(): value for key, value in request.headers.items()}
    facts = Request(
        method=request.method,
        path=request.path,
        query=_query(request),
        headers=headers,
        peer=request.remote,
        user=_user_of(app, headers),
    )
    try:
        answer = await maybe(handler, facts, file)
    except asyncio.CancelledError:
        raise
    except Exception as bad:  # noqa: BLE001 — an upload handler's defect is a refusal, not a crash
        traceback.print_exc()
        print(f"[upload] handler raised: {bad!r}", flush=True)
        return web.Response(status=500, text="the upload handler raised")
    if isinstance(answer, Response):
        return _response(answer)
    if isinstance(answer, tuple) and len(answer) == 2:
        return _response(as_response(answer))
    return web.Response(
        status=200,
        body=json.dumps(answer, ensure_ascii=False, default=str).encode("utf-8"),
        content_type="application/json",
    )


async def _upload_sign(app: Any, request: web.Request) -> web.Response:
    """The framework's upload-signing endpoint: JSON intent in, the signer's JSON out (ADR 0014)."""
    if request.method != "POST":
        return web.Response(status=405, text="upload sign requests are POSTs here")
    handler = app.hook("upload_sign")
    if handler is None:
        return web.Response(status=404, text="no upload sign handler")
    raw = await request.read()
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return web.Response(status=400, text="JSON body expected")
    if not isinstance(payload, dict):
        return web.Response(status=400, text="the sign request must be a JSON object")
    headers = {key.lower(): value for key, value in request.headers.items()}
    facts = Request(
        method=request.method,
        path=request.path,
        query=_query(request),
        headers=headers,
        peer=request.remote,
        body=raw,
        user=_user_of(app, headers),
    )
    try:
        answer = await maybe(handler, facts, payload)
    except asyncio.CancelledError:
        raise
    except Exception as bad:  # noqa: BLE001 — a sign handler's defect is a refusal, not a crash
        traceback.print_exc()
        print(f"[upload sign] handler raised: {bad!r}", flush=True)
        return web.Response(status=500, text="the upload sign handler raised")
    if isinstance(answer, Response):
        return _response(answer)
    if isinstance(answer, tuple) and len(answer) == 2:
        return _response(as_response(answer))
    return web.Response(
        status=200,
        body=json.dumps(answer, ensure_ascii=False, default=str).encode("utf-8"),
        content_type="application/json",
    )


async def _upgrade(app: Any, request: web.Request) -> web.StreamResponse:
    """The connection stops being HTTP here: the app reads frames until it closes."""
    from .channel import WsChannel

    # The codec is fixed here, like the page's other host facts: `acc` (fluxen ADR 0080) is the
    # production wire, `?codec=json` is the readable one. Anything else is refused, never guessed.
    codec = request.query.get("codec", "acc")
    if codec not in ("acc", "json"):
        return web.Response(status=400, text="codec must be `json` or `acc`")
    ws = web.WebSocketResponse(heartbeat=request.app[HEARTBEAT_KEY])
    await ws.prepare(request)
    # The handshake's headers go with the connection: a cookie set by the site this page is embedded
    # in is the one credential a browser carries without any client code, and after `prepare` there
    # is no request left to ask (ADR 0009).
    headers = {key.lower(): value for key, value in request.headers.items()}
    await app.handle(WsChannel(ws, headers=headers, codec=codec))
    return ws


def _mount(mounts: dict[str, Path], page: str) -> tuple[str | None, Path | None]:
    """(prefix, directory) with the longest matching prefix winning — or (None, None)."""
    for prefix in sorted(mounts, key=len, reverse=True):
        if page.startswith(prefix):
            return prefix, mounts[prefix]
    return None, None


class Server:
    """A bound server with the blocking shape its callers already speak.

    `http.server`'s interface is what the gates, `tools/cdp.py`, `tools/serve.py` and the packaging
    tests hold: `server_address`, `serve_forever()`, `shutdown()`. The transport underneath is
    aiohttp on a loop of its own thread, so those callers do not learn that anything moved.
    """

    def __init__(self, application: web.Application, host: str, port: int) -> None:
        self._web = application
        self.app = application[APP_KEY]
        self.mounts = application[MOUNTS_KEY]
        self._stopped = threading.Event()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="reflux-loop", daemon=True)
        self._thread.start()
        self._runner: web.AppRunner | None = None
        self.server_address = self._call(self._start(host, port))

    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        """The loop this server runs on — what a watchdog task needs to exist on."""
        return self._loop

    # --- the blocking interface ---------------------------------------------------------

    def serve_forever(self) -> None:
        """Block until `shutdown()` — the loop itself has been running since construction.

        Waits with a timeout instead of a bare `Event.wait()`: on POSIX the bare wait parks the
        main thread in a C lock acquire that does not unwind on SIGINT, so Ctrl+C is swallowed
        until the event fires. A timed wait returns through the interpreter each tick, which lets
        KeyboardInterrupt reach the caller promptly; `shutdown()` still wakes it immediately.
        """
        while not self._stopped.wait(0.25):
            pass

    def shutdown(self) -> None:
        """Stop the site, close the loop and let the thread go. Safe to call twice."""
        if self._stopped.is_set():
            return
        try:
            if self.app is not None:
                # Hooks and the shared client first (the loop is still running), then the app's own
                # work — the watchdog is a task on this loop, and ending it keeps the loop from
                # being closed under a sleeping task.
                try:
                    self._call(self._halt(), timeout=30.0)
                except Exception:  # noqa: BLE001, S110 — shutdown must not raise
                    pass
                self.app.stop()
            if self._runner is not None:
                self._call(self._runner.cleanup())
        finally:
            self._stopped.set()
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)
            if not self._thread.is_alive():
                try:
                    self._loop.close()  # the loop was ours; leaving it open leaks a file descriptor
                except RuntimeError:  # already closed, or closed from under us
                    pass

    def server_close(self) -> None:
        self.shutdown()

    def close(self) -> None:
        self.shutdown()

    # --- inside the loop ---------------------------------------------------------------

    def _call(self, coro: Any, timeout: float = 10.0) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    async def _boot(self) -> None:
        """What a deployment builds once, on the loop, before the first connection (ADR 0002 §7)."""
        app = self.app
        if app is None:
            return
        app.http = aiohttp.ClientSession()
        snapshots = getattr(app, "snapshots", None)
        if snapshots is not None:
            await snapshots.begin()
        for hook in list(app._startup):
            await maybe(hook)

    async def _halt(self) -> None:
        """...and what it closes, in reverse: hooks first (they may still use the session)."""
        app = self.app
        if app is None:
            return
        snapshots = getattr(app, "snapshots", None)
        if snapshots is not None:
            try:
                await snapshots.end()
            except Exception as exc:  # noqa: BLE001 — shutdown goes on
                app.dests.log.append(f"snapshot auditor stop failed: {exc!r}")
        for hook in reversed(list(app._shutdown)):
            try:
                await maybe(hook)
            except Exception:  # noqa: BLE001 — a deployment's defect stays a log line; the shutdown goes on
                app.dests.log.append(f"a shutdown hook raised:\n{traceback.format_exc()}")
        session, app.http = app.http, None
        if session is not None:
            await session.close()

    async def _start(self, host: str, port: int) -> tuple[str, int]:
        await self._boot()
        self._runner = web.AppRunner(self._web, access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, host, port)
        await site.start()
        assert self._runner.addresses, "aiohttp did not report a bound address"
        bound_host, bound_port = self._runner.addresses[0][:2]
        return str(bound_host), int(bound_port)


def make_server(
    root: str | Path | None = None,
    port: int = 8000,
    host: str = "127.0.0.1",
    app=None,
    *,
    mounts: dict[str, str | Path] | None = None,
    heartbeat: float = CHANNEL_HEARTBEAT,
    max_body: int | None = None,
) -> Server:
    """Return a bound (not yet serving) server for `root`, or for a table of mounts.

    `port=0` picks a free port; read it back from ``server.server_address[1]``. Passing `app`
    attaches the channel at its route (it needs only ``await handle(channel)``).

    `mounts` maps a URL prefix to a directory — ``{"/": page, "/static/": assets}`` serves the page
    and its assets from one origin. Prefixes are matched longest first; every mount needs its own
    `index.html`.
    """
    if mounts is None:
        if root is None:
            raise TypeError("make_server needs root= or mounts=")
        mounts = {"/": root}
    table = {prefix: Path(directory) for prefix, directory in mounts.items()}
    for prefix, directory in table.items():
        if not directory.is_dir():
            raise FileNotFoundError(f"no such directory for mount {prefix!r}: {directory}")
    # Only the base mount must serve a page; the others may be asset trees (a page path under one
    # of those 404s, which is the honest answer — it is not a page).
    base_prefix = "/" if "/" in table else min(table, key=len)
    if not (table[base_prefix] / "index.html").is_file():
        raise FileNotFoundError(
            f"the page mount {base_prefix!r} has no index.html ({table[base_prefix]})"
        )
    application = build_application(app, table, heartbeat, max_body=max_body)
    return Server(application, host, port)