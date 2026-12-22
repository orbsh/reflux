"""The server's ingest boundary — the second fence, at the one door each direction passes.

- `check_frame(frame)` — a frame the server is about to put on a socket. Called from
  `Device.send`, the single door every outbound frame passes, so a producer that hand-writes the
  JSON (bypassing the SDK) is checked here just the same.
- `check_uplink(frame)` — a frame a client sent up, checked before the registry dispatches it.

Refusal is **whole-frame** and the first defect wins: nothing is applied half way, and neither door
raises into a handler — a producer's defect is not the device's, so the device survives and the
counter records the loss. Callers do the counting and the log line (they know the device).

Where the closure comes from: `reflux/sdk/closed.py` (the generated models, themselves generated
from `schema/accrete.schema.json`) plus value domains through `parse`. This file owns only the
*frame's* own shape — the nine actions' field sets, which are the renderer's `content` crate, not
accrete's node vocabulary (`test_wire` pins the same shapes from the other side).

Two boundaries stated rather than hidden:

- **A slot name cannot be checked here.** "Was this slot declared?" needs the tree the device sent
  — shadow state — so it stays where it can be judged: the SDK's construction time.
- **There is one dialect.** An outbound frame *is* accrete's action list — a bare array — so an
  object arriving here is an envelope, and the envelope is the host's (fluxen ADR 0021 decision 6).
  The shell's four-op `ops` dialect retired in M1.7 and this boundary stopped tolerating dicts in the
  same change: a frame the renderer would refuse is not a frame this server should put on a socket.
"""

from __future__ import annotations

import json
from typing import Any, NoReturn

from .protocol import HOST_EVENTS, MAX_OPS_PER_FRAME
from .sdk import closed
from .sdk._parse import parse

__all__ = ["DEST_KEYS", "OP_KEYS", "Refused", "check_frame", "check_uplink"]

# An uplink frame (`Outflow`): the destination it targets, the row it claims, and its payload.
DEST_KEYS = frozenset({"dest", "id", "data"})

# Each action's field set, verbatim from `content`: `SetOp` (create/set — its address is `slot`,
# `""` meaning the layout root), `AppendOp`, `RemoveOp`, `PatchOp`, `InfluxTmpl`, and the unit
# `Empty`. An address is a `slot`; `event` is a name and it rides only the way up (fluxen ADR 0022).
# `report` and `inject` are gone: ADR 0031 §2 and ADR 0038 §1; `drop` is gone with them — the empty
# form of `set` ends a name (fluxen ADR 0067).
OP_KEYS: dict[str, frozenset[str]] = {
    "create": frozenset({"action", "slot", "data"}),
    "set": frozenset({"action", "slot", "data"}),
    "append": frozenset({"action", "slot", "position", "data"}),
    "move": frozenset({"action", "slot", "id", "position"}),
    "remove": frozenset({"action", "slot", "id"}),
    "patch": frozenset({"action", "slot", "id", "path", "op", "value"}),
    "tmpl": frozenset({"action", "name", "params", "data"}),
    "stamp": frozenset({"action", "name", "schema", "data"}),
    "empty": frozenset({"action"}),
}
OP_REQUIRED: dict[str, frozenset[str]] = {
    "create": frozenset({"action", "slot", "data"}),
    # `data` is optional on `set`: absent is the empty form, which ends the name (fluxen ADR 0067).
    "set": frozenset({"action", "slot"}),
    "append": frozenset({"action", "slot", "data"}),
    # `position` has no default here: a move that names no place has said nothing (fluxen ADR 0005).
    "move": frozenset({"action", "slot", "id", "position"}),
    "remove": frozenset({"action", "slot", "id"}),
    "patch": frozenset({"action", "slot", "path", "op", "value"}),
    "tmpl": frozenset({"action", "name", "data"}),
    "stamp": frozenset({"action", "name", "data"}),
    "empty": frozenset({"action"}),
}


class Refused(Exception):
    """A frame refused whole. The message is the reason that goes into the log."""


def _refuse(reason: str, *args: Any) -> NoReturn:
    raise Refused(reason % args if args else reason)


def _names(keys: Any) -> str:
    return ", ".join(sorted(repr(k) for k in keys))


# --- the frame ---------------------------------------------------------------------------


def check_frame(frame: Any) -> None:
    """Refuse a frame the server is about to send, or return None.

    A frame is the action list itself. A dict is the retired envelope (or the shell's `ops`
    dialect): named as such, because "expected a list" alone sends the reader looking for the
    wrong bug — the renderer refuses the same shape with the same words.
    """
    if isinstance(frame, dict):
        if "content" in frame or "ev" in frame:
            _refuse(
                "frame is an envelope (%s) — the envelope is the host's; a frame is the action list",
                _names(set(frame)),
            )
        _refuse("frame is an object — a frame is the action list, not a dict of %s", _names(set(frame)))
    if not isinstance(frame, list):
        _refuse("frame is %s, not a list of operations", type(frame).__name__)
    if not frame:
        _refuse("frame is empty — a turn carries at least one operation")
    if len(frame) > MAX_OPS_PER_FRAME:
        _refuse(
            "frame: %d operations in one frame — the cap is %d",
            len(frame),
            MAX_OPS_PER_FRAME,
        )

    appended: dict[str, set[str]] = {}
    for i, op in enumerate(frame):
        _op(op, f"frame[{i}]", appended)


def _op(op: Any, where: str, appended: dict[str, set[str]]) -> None:
    if not isinstance(op, dict):
        _refuse("%s: an operation is an object, got %s", where, type(op).__name__)
    action = op.get("action")
    if not isinstance(action, str) or action not in OP_KEYS:
        _refuse("%s: %r is not one of the actions the wire carries", where, action)
    where = f"{where} ({action})"

    extra = set(op) - OP_KEYS[action]
    if extra:
        _refuse("%s: %s is not a field of this action", where, _names(extra))
    missing = OP_REQUIRED[action] - set(op)
    if missing:
        _refuse("%s: %s is required", where, _names(missing))

    if action == "create":
        _node(op["data"], f"{where}.data")
    elif action in ("set", "append") and "data" in op:
        # One node, a list of them, or (for `set` alone) nothing at all — the empty form that ends
        # the name (fluxen ADR 0067).
        _payload(op, where, appended)

    if action in ("create", "set", "append"):
        _text(op["slot"], f"{where}.slot", allow_empty=action == "create")
    elif action in ("remove", "move"):
        _text(op["slot"], f"{where}.slot")
        _text(op["id"], f"{where}.id")
    elif action == "patch":
        _text(op["slot"], f"{where}.slot", allow_empty=True)
        if "id" in op:
            _text(op["id"], f"{where}.id")
        path = op["path"]
        if not isinstance(path, str) or (path and not path.startswith("/")):
            _refuse("%s: path %r is not a JSON Pointer", where, path)
        if op["op"] not in ("replace", "append"):
            _refuse('%s: op is %r — "replace" or "append"', where, op["op"])
    elif action == "tmpl":
        _text(op["name"], f"{where}.name")
        params = op.get("params", [])
        if not isinstance(params, list) or any(not isinstance(p, str) or not p for p in params):
            _refuse("%s: params is %r, not a list of names", where, params)
        body = op["data"]
        if isinstance(body, str):
            # A hand-written frame may carry the tree as text; the renderer takes either, and a
            # template's holes are `$name` inside its strings — parsed and judged on expansion.
            try:
                json.loads(body)
            except ValueError as exc:
                _refuse("%s: data is not JSON (%s)", where, exc)
        elif not isinstance(body, (dict, list)):
            _refuse("%s: data is %s, not a node or a list of them", where, type(body).__name__)
    elif action == "stamp":
        # Op-template instantiation (fluxen ADR 0037/0083): `data` is `one_or_many` — one
        # parameter map (one action) or a list of them (a batch). An explicit `schema`
        # descriptor travels through to the encoder; without it the rows are one parameter
        # struct (every row names the same fields), which the encoder infers from row zero.
        # The expansion happens in the renderer; the boundary checks only the wire shape.
        _text(op["name"], f"{where}.name")
        if "schema" in op and not isinstance(op["schema"], dict):
            _refuse(
                "%s: schema is %s, not a descriptor object",
                where,
                type(op["schema"]).__name__,
            )
        data = op["data"]
        batch = isinstance(data, list)
        items = data if batch else [data]
        if not batch and not isinstance(data, dict):
            _refuse(
                "%s: data is %s, not a parameter map or a list of them",
                where,
                type(data).__name__,
            )
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                _refuse(
                    "%s: data[%d] is %s, not a parameter map",
                    where,
                    i,
                    type(item).__name__,
                )
            if "schema" not in op and i and item.keys() != items[0].keys():
                _refuse(
                    "%s: data[%d] names %s, not the same fields as data[0] (%s) — a batch is one parameter struct",
                    where,
                    i,
                    sorted(item),
                    sorted(items[0]),
                )

    if action in ("append", "move") and "position" in op:
        position = op["position"]
        if not isinstance(position, int) or isinstance(position, bool):
            _refuse("%s: position is %r, not an integer", where, position)


def _node(node: Any, where: str) -> None:
    """Closure through the shared walk, then the domains the schema declares."""
    bad = closed.problem(node, where)
    if bad is not None:
        _refuse("%s", bad)
    try:
        parse(node)
    except Exception as exc:  # noqa: BLE001 — pydantic's ValidationError is a domain, not a shape
        _refuse("%s: %s", where, _one_line(exc))


def _text(value: Any, where: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, str) or (not allow_empty and not value):
        _refuse("%s: %r is not a %sstring", where, value, "" if allow_empty else "non-empty ")


def _payload(op: dict, where: str, appended: dict[str, set[str]]) -> None:
    """One node, or a list of them — the payload `set` and `append` both take (fluxen ADR 0067).

    A list's rows are checked one by one as nodes, and its ids across the payload: a list slot is
    keyed across its rows, so two rows with one id are a half-drawn list, not a list. An empty list
    carries nothing and is allowed — for `append` it adds nothing, which is what a batching producer
    means when it has nothing to send.
    """
    data = op["data"]
    batch = isinstance(data, list)
    rows = data if batch else [data]
    for i, row in enumerate(rows):
        _node(row, f"{where}.data[{i}]" if batch else f"{where}.data")
    _row_ids(op, where, rows, appended)


def _row_ids(op: dict, where: str, rows: list, appended: dict[str, set[str]]) -> None:
    """One row id per payload, and — for `append` — per list slot across one frame.

    The renderer refuses a duplicate append against the list it holds (a `warn`, one row short);
    within one frame we refuse the frame instead, so a producer never gets half a turn. A `set`
    replaces a list whole, so its ids only have to be unique inside that one payload. An empty or
    absent id is a positional row (ADR 0005) and may repeat.
    """
    seen: set[str] = set()
    frame = appended.setdefault(op["slot"], set())
    for row in rows:
        ident = row.get("id") if isinstance(row, dict) else None
        if not isinstance(ident, str) or not ident:
            continue
        if ident in seen:
            _refuse("%s: row id %r appears twice in one payload", where, ident)
        seen.add(ident)
        if op["action"] != "append":
            continue
        if ident in frame:
            _refuse("%s: row id %r appears twice in one frame", where, ident)
        frame.add(ident)


def _one_line(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    return text[:300] + ("…" if len(text) > 300 else "")


# --- the uplink ---------------------------------------------------------------------------


def check_uplink(frame: Any) -> None:
    """Refuse a frame a client sent up, or return None. The event *name* is the registry's call.

    One exception is the framework's own: `connect` / `location` / `disconnect` are raised by the
    host, so no client gets to address them. Refusing them here (not in the registry) keeps the
    rule at the boundary where every frame is seen, whether or not an app registered the name.
    """
    if not isinstance(frame, dict):
        _refuse("frame is %s, not an object", type(frame).__name__)
    extra = set(frame) - DEST_KEYS
    if extra:
        _refuse("uplink: %s is not a field of an uplink frame", _names(extra))
    landed = frame.get("dest")
    if not isinstance(landed, str) or not landed:
        _refuse("uplink: dest is %r, not a non-empty string", landed)
    if landed in HOST_EVENTS:
        _refuse("uplink: %r is a host event — the client does not send it", landed)
    if "id" in frame:
        row = frame["id"]
        if not isinstance(row, str) or not row:
            _refuse("uplink: id is %r, not a non-empty string", row)
    if "data" not in frame:
        _refuse("uplink: data is missing — a frame carries its payload")