"""The channel: one per device, ops down and uplinks up — acc binary by default, JSON text.

One class, and it is a wrapper rather than a codec. `WsChannel` is what the aiohttp server hands to
`App.handle`: a `WebSocketResponse` seen as a channel — framing, masking, fragmentation, ping/pong and
the close handshake are aiohttp's, which is why this file is short. The hand-written codec that
predates it (with `accept_key` / `is_upgrade` / `upgrade`, and the byte-level tests that exercised
it) is gone with the transport that needed it (ADR 0002).

One thing this layer owns: ``closed``, the flag every other method checks, because a write to a socket
that already closed is the one failure that has no useful answer. Liveness is not this layer's: the
server pings (aiohttp's `heartbeat`) and closes a peer that stops answering, so the read loop ends and
the device leaves the table the same way any disconnected device does.

A channel is what `App` and `Device` ask four things of: `recv`, `send`, `close`, `abort`.
"""

from __future__ import annotations

from typing import Any

from aiohttp import WSMsgType

WS_PATH = "/ws"

# Application close codes (RFC 6455 §7.4.2 reserves 4000-4999 for these).
EVICTED = 4002


class ChannelClosed(Exception):
    """The peer went away, or the write could not be carried — the caller treats it as a lost client."""


class WsChannel:
    """A `WebSocketResponse` seen as a channel — the five things `App` and `Device` ask of one.

    Reading is a read loop: text frames in, and `None` (as `StopAsyncIteration`) once the peer is
    gone. Ping/pong and fragmentation never reach this layer: aiohttp answers control frames and
    reassembles messages, which is the whole reason this class is a wrapper.
    """

    def __init__(self, ws: Any, headers: dict[str, str] | None = None, codec: str = "acc") -> None:
        self.ws = ws
        # The wire codec this connection fixed at the handshake: `acc` (fluxen ADR 0080) or
        # `json` for debugging. The high layers only pass frames; this is where bytes are chosen.
        self.codec = codec
        # The upgrade request's headers, lowercased, as the HTTP side hands them over: a cookie is a
        # browser's own credential and this is the only place it exists (ADR 0009). The channel does
        # not interpret them; `Device` keeps them for the connection's lifetime.
        self.headers: dict[str, str] = dict(headers or {})
        self.closed = False

    async def recv(self) -> bytes | str | None:
        while True:
            message = await self.ws.receive()
            if message.type is WSMsgType.TEXT:
                # Outer protocol control (handshake/ping): business JSON is an object (`{`);
                # anything else is stripped and answered with the one-byte pong `0`.
                if not message.data.lstrip().startswith("{"):
                    send = getattr(self.ws, "send_str", None)
                    if send is not None:
                        await send("0")
                    continue
                return message.data
            if message.type is WSMsgType.BINARY:
                # The default wire is acc binary; a JSON client over a binary frame still decodes
                # through `acc.decode_uplink` (it looks at the first significant byte), so both arrive raw.
                return message.data
            if message.type in (WSMsgType.PING, WSMsgType.PONG):
                return ""
            self.closed = True
            return None

    def __aiter__(self) -> WsChannel:
        return self

    async def __anext__(self) -> str:
        message = await self.recv()
        if message is None:
            raise StopAsyncIteration
        return message

    async def send(self, payload: str | bytes) -> None:
        try:
            if isinstance(payload, (bytes, bytearray)):
                await self.ws.send_bytes(bytes(payload))
            else:
                await self.ws.send_str(payload)
        except (ConnectionError, RuntimeError) as exc:
            # aiohttp says this several ways depending on where the socket died (a reset, a closed
            # transport, a response already written). The framework only ever needs one answer.
            self.closed = True
            raise ChannelClosed(str(exc)) from exc

    async def close(self, code: int = 1000) -> None:
        self.closed = True
        await self.ws.close(code=code)

    def abort(self) -> None:
        """Drop the transport without a close handshake — the peer is not going to read it."""
        self.closed = True
        writer = getattr(self.ws, "_writer", None)
        if writer is not None:
            writer.transport.abort()