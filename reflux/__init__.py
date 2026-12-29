"""Reflux — a producer for fluxen's renderer: write frontend UI in any language.

This package is the Python SDK (the vocabulary, the frame layer, the boundary) and the
producer-side server that serves the page tree. Other languages get their own SDK generated from
the same schema (`schema/accrete.schema.json`), because the vocabulary is the renderer's, not ours.

Layering, so imports never cycle:
  protocol            the protocol's own constants — the operation cap, the reserved prefix, the
                      routes slot, and the names of the events the host raises
  sdk.types|builders  the vocabulary: accrete's types as models, and one builder per type (generated)
  sdk._parse          the boundary: `parse` / `dump`, and the assembly of a value channel
                      (`source` in, `sink` out — ADR 0031)
  sdk.closed          the closure walk — the one vocabulary list the boundary reads
  wire                accrete's nine actions, and the `draw` frame that carries them
  channel / dests / app / server  the producer: the page tree, the channel route, the registry
  routes / cli        the page table (a path declared where its handler is) and the printing of it

The words that matter here: a **device** is one connection (not a user — one user may hold several),
`device.emit(...)` sends accrete's operations as one frame, `device.data` is the bag the business
hangs its own facts on (an identity, a name), and the **channel is a route** in `app.mounts` next to
whatever else the app mounts.

    from reflux import Request, Response, wire
    from reflux.sdk import h
    from reflux.site import app

    @app.page("/blog/{slug}", title="文章")
    def post(ctx, match):
        return h.frame(h.text(match.params["slug"]))

    @app.mount("/health")
    def health(request):
        return "ok"
    device.data["user"] = {"name": "Ada"}          # the business's, never the framework's
    device.emit(wire.set("greeting", h.text("你好")))
"""

from . import extensions, hooks, logs, sdk, signals, wire
from .application import App, Context, Device, Landing, create_app, gated
from .auth import Auth, Tokens
from .dests import Registry, RegistryError
from .hooks import HookRejected, Hooks
from .islands import IslandScope
from .protocol import (
    AUTH_OPEN_SLOT,
    AUTH_SLOT,
    AUTH_VERBS,
    BOOT_PATH,
    CACHE_PATH,
    FRAME_PATH,
    HOST_EVENTS,
    LOGIN,
    LOGOUT,
    MAX_OPS_PER_FRAME,
    RESERVED_PREFIX,
    ROUTES_SLOT,
    SIGNUP,
    TOKEN_SLOT,
    UPLINK_PATH,
    UPLOAD_PATH,
    UPLOAD_SIGN_PATH,
)
from .routes import Match, Route, Routes, RoutesError, discover
from .sdk import builders
from .sdk._parse import dump, parse
from .sdk.builders import *
from .server import CHANNEL, Request, Response, UploadFile
from .slots import Slot, Slots
from .virtual_signals import VirtualSignal

__version__ = "0.6.13"

# The builder names are the SDK's surface, and `builders.__all__` is where they are declared; they are
# spliced in at the end, so the list as a whole cannot be alphabetised or read as string literals.
__all__ = [  # noqa: PLE0604
    "App",
    "Landing",
    "gated",
    "Auth",
    "Tokens",
    "Device",
    "CHANNEL",
    "Context",
    "Slot",
    "Slots",
    "IslandScope",
    "VirtualSignal",
    "Request",
    "Response",
    "UploadFile",
    "Registry",
    "RegistryError",
    "create_app",
    "Hooks",
    "HookRejected",
    "Route",
    "Match",
    "Routes",
    "RoutesError",
    "discover",
    "wire",
    "sdk",
    "signals",
    "extensions",
    "hooks",
    "logs",
    "parse",
    "dump",
    "MAX_OPS_PER_FRAME",
    "RESERVED_PREFIX",
    "ROUTES_SLOT",
    "HOST_EVENTS",
    "AUTH_SLOT",
    "AUTH_OPEN_SLOT",
    "TOKEN_SLOT",
    "AUTH_VERBS",
    "LOGIN",
    "SIGNUP",
    "LOGOUT",
    "UPLOAD_PATH",
    "UPLOAD_SIGN_PATH",
    "BOOT_PATH",
    "FRAME_PATH",
    "CACHE_PATH",
    "UPLINK_PATH",
    *builders.__all__,
]