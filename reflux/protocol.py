"""The protocol's own numbers — the rules the wire states about itself.

Not vocabulary, all of it: the operation cap, the namespace the framework reserves for its own
names, the slot a routed page is written into, and the names of the events the host raises (they
are not wire addresses — the client never sends them).

They used to live in `tables_generated.py` because a hand-written spec happened to describe the
whole wire. The vocabulary is no longer ours (it is accrete's types, reached through
`reflux/sdk`), so these are reflux's own statements about its own protocol: an operation cap, a
namespace, one slot name and a set of host event names. They do not follow a spec out of the repo,
and a spec that generates four constants would be a generator for four constants.

Hand-written, and read from one place each: `app` / `dests` take the prefix and the host events,
`ingest` and `wire` take the cap, `app` writes the routes slot.
"""

from __future__ import annotations

import base64
import hashlib

__all__ = [
    "APP_CSS_PATH",
    "AUTH_SLOT",
    "AUTH_VERBS",
    "BOOT_PATH",
    "CACHE_PATH",
    "content_digest",
    "DIGEST_CHARS",
    "FRAGMENT_PATH",
    "FRAME_PATH",
    "HOST_EVENTS",
    "LOGIN",
    "LOGOUT",
    "MANIFEST_PATH",
    "MAX_OPS_PER_FRAME",
    "PAGE_PATH",
    "parse_digest",
    "RESERVED_PREFIX",
    "ROUTES_SLOT",
    "SIGNUP",
    "TOKEN_SLOT",
    "UPLINK_PATH",
    "UPLOAD_PATH",
    "UPLOAD_SIGN_PATH",
]

# There is no heartbeat name here, and no probe to answer: liveness belongs to the socket. The server pings
# with a WebSocket control frame and aiohttp closes a peer that stops answering, so this layer never sees a
# liveness frame at all (ADR 0044 on the fluxen side, ADR 0002 here).

# How many operations one `draw` frame may carry. The producer refuses to build a frame over it
# (`wire.draw`) and the server refuses to put one on a socket (`ingest.check_frame`): the same rule
# read from the same number at both ends of one wire.
MAX_OPS_PER_FRAME = 1024

# The content-addressed cache's key: 128 bits of SHA-256 in base64url without padding, 22 URL-safe
# ASCII characters (A-Za-z0-9-_). The producer below is the one source of every digest (frame blob,
# page half, fragment blob, fragment identity); the construction guarantees the shape, so internal
# callers never re-check it. The only parse is at the HTTP boundary, where a request path segment is
# untrusted input (`parse_digest`).
DIGEST_CHARS = 22
_DIGEST_ALPHABET = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def content_digest(data: bytes) -> str:
    """The 128-bit content digest of `data`: sha256 truncated to 16 bytes, base64url, no padding."""
    raw = hashlib.sha256(data).digest()[:16]
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def parse_digest(segment: str) -> str | None:
    """Parse a digest out of an untrusted path segment: the token shape, or None for a miss.

    One boundary parse for request paths (`/cache/<digest>.acc`, `/_reflux/fragment/<name>/<key>`);
    generated digests are never parsed or re-checked anywhere downstream.
    """
    if len(segment) == DIGEST_CHARS and all(char in _DIGEST_ALPHABET for char in segment):
        return segment
    return None


# The framework's namespace (`reflux:hello`, `reflux:nav`, and the two reserved ids the client
# runtime reads). An application registering on it is a startup error; the framework's own wire
# names come in through `Registry.builtin`.
RESERVED_PREFIX = "reflux:"

# The data slot a routed page is written into: the reader is the shell, the frame around every page.
# That frame is the app's own view when it declares one, otherwise the framework's default — a single
# full-screen `routes` — so either way the page lands in this slot and the framework only writes the
# name.
ROUTES_SLOT = "routes"

# Events the **host** raises: `connect` when the client's hello lands, `location` when it navigates
# (back/forward), `disconnect` when its device ends. An application registers them like any other
# name — `@app.on("connect")` — but they have no wire address, so an uplink frame
# addressed to one of them is refused: a client cannot fake its own connect, and cannot navigate
# without the browser having done it first.
HOST_EVENTS = ("connect", "location", "disconnect")

# The slot the login surface is drawn into. `auth` is the one application-facing name the platform
# reserves: a page declares it as a `frame` region (or a viewport `frame` with `open` when it should be modal), the
# framework (or the app's own `Auth.view`) writes the screen into it. The name is a slot, not a verb,
# because the surface is a place in the page. Clearing it closes the surface — the slot is the state.
AUTH_SLOT = "auth"

# The explicit boolean visibility channel for a modal shell around `AUTH_SLOT`. Fluxen's frame
# `open` is a boolean read channel (ADR 0089) and never derives visibility from its body slot being
# non-empty; a shell binds `open` to this reserved slot while `source` reads the surface from
# `AUTH_SLOT`. The framework writes a `{source: {default: open}}` node here so fluxen's boolean read
# (`open_bool`) sees true/false; clearing the slot also hides the modal.
AUTH_OPEN_SLOT = f"{RESERVED_PREFIX}auth-open"

# The slot the client's credential marker is drawn into. It used to travel inside `auth`, which made
# "the login surface is up" and "a credential was just issued" the same non-empty slot: a frame bound
# to `auth` could not close on login. It is a marker, not surface content, so it has its own address;
# a shell that declares authentication places one reader of it (a `display: contents` frame is enough).
TOKEN_SLOT = f"{RESERVED_PREFIX}token"

# The framework's own uplink verbs — authentication the venue owns, not the application's business.
# They carry the reserved prefix like `reflux:hello`, so an application registering one is a startup
# error and no app can shadow the door: `Registry.builtin` is the only way in. They exist only when
# the app declared `auth=`, which is the same rule as everything else here — no declaration, no door.
LOGIN = f"{RESERVED_PREFIX}login"
SIGNUP = f"{RESERVED_PREFIX}signup"
LOGOUT = f"{RESERVED_PREFIX}logout"
AUTH_VERBS = (LOGIN, SIGNUP, LOGOUT)

# The framework's page-to-host HTTP paths (ADR 0074, ADR 0014): the boot config the page reads once
# before mounting (so a page knows whether the app declared an upload seam or an upload signer, and
# where the endpoint lives), the upload endpoint the page's `hooks.upload` posts bytes to, and the
# signing endpoint a direct-upload adapter asks for a one-time target URL. They are framework paths,
# not an application's: the boot name is fixed; the upload and sign mounts are the `UPLOAD` / `SIGN`
# sentinels in `App.mounts` and can be moved by unmount + mount (the boot answer follows the
# sentinel).
UPLOAD_PATH = "/_reflux/upload"
UPLOAD_SIGN_PATH = "/_reflux/upload/sign"
BOOT_PATH = "/_reflux/boot"

# The application's own stylesheet (ADR 0017): an app that declares one gets it linked into the
# library's page after trait.css, served from this framework path. Same rule as the upload endpoint
# when no app declares one: absent, not permissive.
APP_CSS_PATH = "/_reflux/app.css"

# Snapshot cache paths (the frame entry and the immutable blob tree). Framework paths, like the
# upload endpoint: the frame entry maps a page address to its structure frame and redirects to the
# content-addressed blob, and `/cache/<hash>.acc` (or `.json` with `cache_codec="json"`) is served
# from the blob store.
FRAME_PATH = "/_reflux/frame"
# The page entry (hybrid navigation): the same structure entry, but stripped of the root
# `create(shell)` op so a client that already has the shell can write only `routes`. The response
# carries the full structure hash in `X-Reflux-Hash`, which the client sends with its `reflux:nav`
# so the server skips the live structure frame when the cache still matches.
PAGE_PATH = "/_reflux/page"
# Fragment cache entries (pure islands): the manifest names the fragments a page needs, and the
# fragment entry redirects to a single-op content-addressed blob ([set(slot, node)]).
MANIFEST_PATH = "/_reflux/manifest"
FRAGMENT_PATH = "/_reflux/fragment"
CACHE_PATH = "/cache/"
# Static mode's uplink: one request in (`Outflow`), one action list out. The path suffix and query
# are the page address, so a one-shot device stands where the client is.
UPLINK_PATH = "/_reflux/uplink"
