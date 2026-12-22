"""The outbound frame layer: accrete's nine actions, verbatim.

Fields are the wire's, taken from the renderer's `content` crate: `create` / `set` carry
`SetOp{slot, data?}`, `append` `AppendOp{slot, position, data}`, `move` `MoveOp{slot, id, position}`,
`remove` `RemoveOp{slot, id}`, `patch` `PatchOp{slot, id?, path, op, value}`, `tmpl`
`InfluxTmpl{name, params, data}`, `stamp` `StampOp{name, data}` and `empty` carries nothing.
(`report` and `inject` are gone: ADR 0031 §2 and ADR 0038 §1. `drop` is gone too: a slot's name
ends with the empty form of `set`, fluxen ADR 0067.)

**Two kinds of template, one instantiation rule.** `tmpl` registers a definition — a body with
`type` is a node tree (instantiated by a `stamp` node inside the tree), a body with `action` is an
op template (instantiated by a `stamp` action in the frame; fluxen ADR 0037, amended). A `stamp`
action's `data` is `one_or_many`: one parameter map expands to one action, a list of maps to a
batch spliced in wire order at that position.

**One action, two payload shapes.** `set` and `append` both take `data` as one node or as a list of
them, because the verb already says what happens — `set` writes a slot whole, `append` adds — and the
shape only says how many. `set` has a third form: no `data` at all, which ends the name and lets a
container's `children` draw again.

**A frame is the action list** — a bare JSON array, one element per operation. The envelope
(`Message{ev, sender, created?}`) belongs to the host and this layer has none: the renderer decodes
`[Content<Accrete>]` and nothing else (fluxen ADR 0021 decision 6). There is one verb here (`draw`),
so an `ev` field would only restate it, and a `sender` would be a field no reader has.

**An address is a `slot`; an `event` is a name** (fluxen ADR 0022). `create`/`set`/`append`/`remove`/
`patch` carry `slot` (`""` = the layout root); `event` appears only on the way *up* (`Outflow.event`,
and in a node's `sink`), plus `inject`'s optional `event?` — the local event it imitates.

Shape is what this layer can check — not list length. `position`'s domain depends on how many rows the
slot holds, so an out-of-range position is the renderer's refusal (`warn`, no counter); the gate asserts
that the row did not land. `create`'s `event` is required on the wire but unread, so we write `""`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from .protocol import MAX_OPS_PER_FRAME
from .sdk import closed
from .sdk._parse import dump, parse

__all__ = [
    "ACTIONS",
    "append",
    "create",
    "draw",
    "empty",
    "move",
    "patch",
    "remove",
    "set",
    "stamp",
    "tmpl",
]

ACTIONS = frozenset(
    {"create", "set", "append", "move", "remove", "patch", "tmpl", "stamp", "empty"}
)


def _node(node: Any, what: str, seen: dict[str, str] | None = None) -> dict:
    """A built SDK node (or a hand-written one) as the wire's dict.

    A dict goes through the same two checks the server's boundary runs — closure (`closed.problem`,
    one vocabulary shared with the ingest side) and domains (`parse`) — so a producer's typo fails
    where it is built instead of being dropped silently inside the renderer. A tree also owes one
    id per node: keyed rendering needs it, and a repeat is a half-drawn list, not a list.

    `seen` is shared across the rows of one payload, because a list slot is keyed across its rows,
    not within each of them.
    """
    if isinstance(node, dict):
        bad = closed.problem(node, what)
        if bad is not None:
            raise ValueError(bad)
        out = dump(parse(node))
    else:
        try:
            out = dump(node)
        except AttributeError:
            raise ValueError(f"{what}: expected an accrete node, got {type(node).__name__}") from None
        if not isinstance(out, dict) or not isinstance(out.get("type"), str):
            raise ValueError(f"{what}: expected an accrete node, got {node!r}")  # noqa: TRY004
    _unique_ids(out, what, {} if seen is None else seen)
    return out


def _payload(data: Any, what: str) -> Any:
    """One node, or a list of them — the shape `set` and `append` both take (fluxen ADR 0067).

    The list is checked as one payload: an id repeated across two rows is refused here for the same
    reason the renderer refuses it there (two rows, one key). An empty list is carried through — for
    `append` it adds nothing, which is what a batching producer means when it has nothing to send.
    """
    if isinstance(data, (list, tuple)):
        rows: list[Any] = list(data)
        seen: dict[str, str] = {}
        return [_node(row, f"{what}[{i}]", seen) for i, row in enumerate(rows)]
    return _node(data, what)


def _unique_ids(node: Any, where: str, seen: dict[str, str]) -> None:
    """One id per node in one tree — the producer-side half of the rule in DESIGN's failure table.

    A list renders by key, so two nodes sharing an id make the renderer drop or reuse a row; a
    frame is cheaper to refuse here than to debug in a page. Ids ride `children` (every container)
    — and `item`, the template lane, if a type ever declares one — and nowhere else: `attrs` and the
    value channels (`source`, `sink`) hold values, not nodes.
    """
    if not isinstance(node, dict):
        return
    ident = node.get("id")
    if isinstance(ident, str) and ident:
        if ident in seen:
            raise ValueError(
                f"{where}: id {ident!r} appears twice in one tree (also at {seen[ident]})"
            )
        seen[ident] = where
    for key in ("children", "item"):
        kids = node.get(key)
        if isinstance(kids, list):
            for i, kid in enumerate(kids):
                _unique_ids(kid, f"{where}.{key}[{i}]", seen)


def _slot(name: Any, what: str) -> str:
    if not isinstance(name, str) or not name:
        raise ValueError(f"{what}: the slot name must be a non-empty string, got {name!r}")
    return name


def _pointer(path: Any, what: str) -> str:
    if not isinstance(path, str) or (path != "" and not path.startswith("/")):
        raise ValueError(
            f"{what}: {path!r} is not a JSON Pointer ('' or a string starting with '/')"
        )
    return path


def _position(position: Any, what: str) -> int:
    if not isinstance(position, int) or isinstance(position, bool):
        raise ValueError(f"{what}: position must be an int, got {position!r}")  # noqa: TRY004 — wire refusals are one type
    return position


def create(data: Any) -> dict:
    """Replace the whole layout root: `slot: ""` is the root address (the same as `patch`)."""
    return {"action": "create", "slot": "", "data": _node(data, "create")}


def set(slot: str, data: Any = None) -> dict:
    """Write a slot whole (fluxen ADR 0067): one node, a list of rows, or nothing at all.

    The shape picks the meaning: a single node writes the data slot, a list writes a list slot's rows
    whole (`[]` is the clear), and no `data` ends the name — a container's `children` draw again, and
    the area stops belonging to the world. That last form is the one that replaced `drop`.
    """
    op: dict[str, Any] = {"action": "set", "slot": _slot(slot, "set")}
    if data is not None:
        op["data"] = _payload(data, "set")
    return op


def append(slot: str, data: Any, *, position: int = 0) -> dict:
    """Add one row — or a batch of them — to the list slot `slot`.

    A batch lands contiguously from one landing spot, in the order given, and costs the renderer one
    write instead of one per row (fluxen ADR 0067); that is what makes a server's batching worth
    doing, and it is why several arriving groups (history, then notices) need no whole-table `set`.

    `position`: `0` (the tail, and left off the wire) · `+n` counts in from the tail (`+1` = before the
    last) · `-n` counts in from the head (`-1` = the head).
    """
    op: dict[str, Any] = {
        "action": "append",
        "slot": _slot(slot, "append"),
        "data": _payload(data, "append"),
    }
    position = _position(position, "append")
    if position != 0:  # 缺省即 0：位置没有信息时帧里不写这个字段
        op["position"] = position
    return op


def remove(slot: str, id: str) -> dict:
    """Drop the row carrying `id` from the list slot."""
    if not isinstance(id, str) or not id:
        raise ValueError(f"remove: the row id must be a non-empty string, got {id!r}")
    return {"action": "remove", "slot": _slot(slot, "remove"), "id": id}


def move(slot: str, id: str, position: int) -> dict:
    """Move the row `id`, already in the list slot, to `position`.

    `position` uses `append`'s vocabulary — `0` = the end, `+n` counts in from the tail, `-n` in
    from the head — but counted on the list **with the row lifted out**, and it is always written:
    unlike `append`, the end is one of several places a row can be sent, not the absence of an
    opinion (fluxen ADR 0005). Out of range is refused by the renderer, not clamped here.
    """
    if not isinstance(id, str) or not id:
        raise ValueError(f"move: the row id must be a non-empty string, got {id!r}")
    return {
        "action": "move",
        "slot": _slot(slot, "move"),
        "id": id,
        "position": _position(position, "move"),
    }


def patch(
    slot: str,
    path: str,
    value: Any,
    *,
    op: str = "replace",
    id: str | None = None,
) -> dict:
    """Change one value by JSON Pointer (RFC 6901) inside the addressed plane.

    Plane: `slot == ""` → the layout root; `id` set → that row of the list slot **by identity**;
    otherwise the named data slot. `op`: `replace` swaps the pointed value, `append` extends a string
    or pushes into an array.
    """
    if op not in ("replace", "append"):
        raise ValueError(f'patch: op must be "replace" or "append", got {op!r}')
    out: dict[str, Any] = {
        "action": "patch",
        "slot": _slot_or_root(slot, "patch"),
        "path": _pointer(path, "patch"),
        "op": op,
        "value": value,
    }
    if id is not None:
        if not isinstance(id, str) or not id:
            raise ValueError(f"patch: the row id must be a non-empty string, got {id!r}")
        out["id"] = id
    return out


def tmpl(name: str, data: Any, *, params: Sequence[str] = ()) -> dict:
    """Register a template: a node tree or one action, with `$name` holes, and the names it takes.

    Node template registration validates holes against `params` in the renderer; an op template
    (a body with an `action` field) is stored as given and parsed per instance (fluxen ADR 0083).
    A body with `action` is an op template (instantiated by a `stamp` action); anything else is a
    node tree (instantiated by a `stamp` node). `data` may be the tree itself or its JSON text —
    the text form is what a hand-written frame carries.
    """
    if not isinstance(name, str) or not name:
        raise ValueError(f"tmpl: the name must be a non-empty string, got {name!r}")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as e:
            raise ValueError(f"tmpl {name!r}: the body is not JSON ({e})") from None
    if not isinstance(data, (dict, list)):
        raise ValueError(f"tmpl {name!r}: the body must be a node or a list of them, got {type(data).__name__}")  # noqa: TRY004 — wire refusals are one type
    names = list(params)
    if any(not isinstance(p, str) or not p for p in names):
        raise ValueError(f"tmpl {name!r}: params are names, got {names!r}")
    return {"action": "tmpl", "name": name, "params": names, "data": data}


def stamp(name: str, data: Any, *, schema: dict | None = None) -> dict:
    """Instantiate an op template at this position in the action list (fluxen ADR 0037/0083).

    `data` is `one_or_many`: one parameter map expands to one action, a list of maps expands to a
    batch spliced in wire order where the `stamp` sits. `[]` expands to no action.

    `schema` is an optional `Spec::to_value` descriptor for the rows; omitting it lets the Rust
    encoder infer the schema from the first row (fluxen ADR 0083).
    """
    if not isinstance(name, str) or not name:
        raise ValueError(f"stamp: the name must be a non-empty string, got {name!r}")
    one_or_many = isinstance(data, (list, tuple))
    items = list(data) if one_or_many else [data]
    if any(not isinstance(item, dict) for item in items):
        raise ValueError(
            f"stamp {name!r}: data is one parameter map or a list of them, got {type(data).__name__}"
            if not one_or_many
            else f"stamp {name!r}: every parameter set must be an object, got {items!r}"
        )
    if schema is not None and not isinstance(schema, dict):
        raise ValueError(f"stamp {name!r}: schema is a descriptor object, got {type(schema).__name__}")
    payload = [dict(item) for item in items] if one_or_many else dict(items[0])
    op: dict[str, Any] = {"action": "stamp", "name": name, "data": payload}
    if schema is not None:
        op["schema"] = dict(schema)
    return op


def empty() -> dict:
    """An op that does nothing — the wire's own no-op."""
    return {"action": "empty"}


def draw(*operations: dict) -> list[dict]:
    """One turn = one frame: the operations, in order. Nothing wraps them."""
    if not operations:
        raise ValueError("draw: a turn carries at least one operation")
    if len(operations) > MAX_OPS_PER_FRAME:
        raise ValueError(
            f"draw: {len(operations)} operations in one frame — the cap is {MAX_OPS_PER_FRAME}"
        )
    for op in operations:
        if not isinstance(op, dict) or op.get("action") not in ACTIONS:
            raise ValueError(f"draw: {op!r} is not one of accrete's actions")
    return list(operations)


def _slot_or_root(slot: Any, what: str) -> str:
    """`""` is the layout root — the one address that is not a slot name."""
    if slot == "":
        return ""
    return _slot(slot, what)