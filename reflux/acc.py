"""The `acc` wire codec for reflux's side of the renderer channel (fluxen ADR 0080).

The codec itself is fluxen's Rust crate, bound through PyO3 (`bindings/acc-py` → `reflux._acc`):
the same encoder the renderer wasm and prism use, so there is no second implementation of the
schema, the presence bitmaps or the packed headers to keep in sync. This module is only the
Python-facing shape:

* `encode_frame(actions)` — one action list of Python dicts → the raw `acc` binary frame (no version byte);
* `decode_frame(bytes)` — the inverse (the symmetric peer of the encoder; gates use it);
* `decode_outflow_frame(bytes)` / `decode_uplink(raw)` — the renderer's uplink `Outflow`;
* `encode_for(codec, actions)` — acc bytes or JSON text, chosen by the connection's codec.

The heavy conversion lives in Rust (`bindings/acc-py/src/lib.rs`): a Python frame is turned into
`Vec<Content<Accrete>>` and handed to `content::codec::encode_acc`.
"""

from __future__ import annotations

import json
from typing import Any

from . import _acc

__all__ = [
    "AccError",
    "decode_frame",
    "decode_outflow_frame",
    "decode_uplink",
    "encode_for",
    "encode_frame",
    "looks_like_acc",
]

# Fluxen's action-wire protocol version (fluxen ADR 0084). Frames carry no version byte.
PROTOCOL_VERSION = 18


class AccError(ValueError):
    """A frame or value that does not follow the `acc` wire."""


def encode_frame(actions: list[dict]) -> bytes:
    """Encode one action list as the raw `acc` binary frame (no version byte)."""
    if not isinstance(actions, (list, tuple)):
        raise AccError(f"a frame is an action list, got {type(actions).__name__}")
    try:
        return _acc.encode_frame(actions)
    except ValueError as e:
        raise AccError(str(e)) from None


def decode_frame(raw: bytes) -> list[dict]:
    """Decode an `acc` binary frame back to the action list of dicts."""
    try:
        return _acc.decode_frame(bytes(raw))
    except ValueError as e:
        raise AccError(str(e)) from None


def decode_outflow_frame(raw: bytes) -> dict[str, Any]:
    """Decode the renderer's acc uplink frame: `Outflow { dest, id?, data }`."""
    try:
        return _acc.decode_outflow_frame(bytes(raw))
    except ValueError as e:
        raise AccError(str(e)) from None


def looks_like_acc(raw: bytes) -> bool:
    """Whether a binary frame is acc (JSON starts `{`/`[` after optional whitespace)."""
    return _acc.looks_like_acc(bytes(raw))


def encode_for(codec: str, actions: list[dict]) -> bytes | str:
    """One downlink frame in the connection's codec: acc → bytes, json → text."""
    if codec == "acc":
        return encode_frame(actions)
    if codec == "json":
        return json.dumps(actions, ensure_ascii=False)
    raise AccError(f"unknown codec {codec!r} (expected `json` or `acc`)")


def decode_uplink(raw: bytes | str) -> dict:
    """Decode one uplink frame — the renderer's `Outflow` — auto-detected by shape.

    Text frames are JSON; binary frames are raw acc (ADR 0084) or JSON bytes from a static
    transport. Rust decides on the first significant byte and converts the result to a Python dict.
    """
    if isinstance(raw, (bytes, bytearray)):
        try:
            return _acc.decode_uplink_bytes(bytes(raw))
        except ValueError as e:
            raise AccError(str(e)) from None
    if isinstance(raw, str):
        frame = json.loads(raw)
        if not isinstance(frame, dict):
            raise AccError(f"uplink frame is {type(frame).__name__}, not an object")
        return frame
    raise AccError(f"unexpected frame type {type(raw).__name__}")
