"""The SDK's boundary and value-channel assembly — hand-written, never generated.

The generated builders call into this module. Two jobs:

- `parse` / `dump`: validate a built node against the wire's types and turn it back into the wire's
  dict. Refusal is loud (a pydantic `ValidationError`) and "no value" is `None`, never a sentinel.
- `as_source` / `as_sink`: turn what a caller passed to a channel into the wire's `Source` / `Sink`
  shape — ADR 0031's one value, one address, one closed scope (ADR 0039 split the one `Bind`).

Why `drop_none` rather than emitting `null`s: accrete's serde skips absent fields and a `null` value
is meaningless on this wire, so the SDK's shape is "absent means None". An empty dict collapses to
None for the same reason — an empty container is noise, not information.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter

from . import profile
from .types import Accrete, Scope

__all__ = ["Source", "Sink", "as_classes", "as_open", "as_set", "as_sink", "as_source", "drop_none", "dump", "parse", "parse_node", "token_attrs"]


class Source(BaseModel):
    """User-facing read address (legacy keyword surface; lands in a `slot` map binding)."""
    model_config = ConfigDict(extra="forbid")
    slot: str | None = None
    scope: Scope = "remote"
    path: Any | None = None
    default: Any | None = None


class Sink(BaseModel):
    """User-facing write address (legacy keyword surface; lands in a `dest` map binding)."""
    model_config = ConfigDict(extra="forbid")
    dest: str | None = None
    scope: Scope = "remote"
    merge: bool | None = None


@cache
def _adapter(cls: Any) -> TypeAdapter:
    return TypeAdapter(cls)


def parse(obj: Any, cls: Any = None) -> Any:
    """Validate `obj` (or each item of a list) into the wire's types.

    `cls` defaults to the `Accrete` union, which discriminates on `type`; pass a component class to
    demand that exact one. An unknown `type`, a missing one, or a field of the wrong shape raises —
    the boundary is where a producer's mistake should surface.
    """
    prepared = _prepare_tree(obj)
    if _carries_landing(prepared):
        # A callable sink is not a name yet, so this tree is not wire-shaped yet: it validates when
        # the app draws it, which is the first moment a name can exist (`App._name_landings`).
        return prepared
    adapter = _adapter(cls or Accrete)
    if isinstance(prepared, (list, tuple)):
        return [adapter.validate_python(item) for item in prepared]
    return adapter.validate_python(prepared)


_READ_KEYS = {"source": "value", "data": "data", "updates": "updates"}
_READ_KEY_TYPES = {
    "source": {"frame", "addon", "loom", "svg", "path", "tiles", "button", "link", "image", "input", "text", "picker", "upload", "tag", "chips"},
    "data": {"addon", "chart"},
    "updates": {"addon", "chart"},
}
_TYPE_VALUE_KEYS = {
    "picker": {"options": "options"},
    "tag": {"options": "options"},
    "input": {"placeholder": "placeholder"},
    "upload": {"placeholder": "placeholder"},
}
_DEST_KEYS = {"sink": "value"}
_DEST_KEY_TYPES = {"sink": {"frame", "addon", "loom", "tiles", "tag", "chart"}}


def _assemble_node(node: dict[str, Any]) -> dict[str, Any]:
    """Fold legacy builder keywords (`source`, `sink`, `options`, `open`, …) into ADR 0117 maps."""
    if "type" not in node:
        return node
    kind = node.get("type")

    slot = dict(node.get("slot") or {})
    dest = dict(node.get("dest") or {})
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in ("slot", "dest"):
            continue
        if key in _READ_KEYS and kind in _READ_KEY_TYPES[key]:
            if value is not None:
                slot[_READ_KEYS[key]] = value
            continue
        if key in _DEST_KEYS and kind in _DEST_KEY_TYPES[key]:
            if value is not None:
                dest[_DEST_KEYS[key]] = value
            continue
        if key == "open" and kind == "frame":
            if isinstance(value, bool) or (isinstance(value, dict) and "toggle" in value):
                out["attrs"] = {**(out.get("attrs") or {}), "open": value}
            elif value is not None:
                slot["open"] = value
            continue
        special = (_TYPE_VALUE_KEYS.get(kind) or {}).get(key)
        if special is not None:
            if value is not None:
                slot[special] = value
            continue
        if key == "attrs" and isinstance(value, dict) and "open" in value:
            attrs = dict(value)
            opened = attrs.get("open")
            if isinstance(opened, dict) and "toggle" not in opened:
                slot["open"] = opened
                attrs.pop("open")
            if not attrs:
                continue
            out[key] = attrs
            continue
        out[key] = value
    if slot:
        out["slot"] = slot
    if dest:
        out["dest"] = dest
    return out


_CHILD_KEYS = ("children", "head", "item", "roles")


class _Prepared(dict):
    """A prepared node carrying a closure landing, kept as a dict until App names the closure."""

    __slots__ = ("has_landing",)

    def __init__(self, *args: Any, has_landing: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.has_landing = has_landing


def _own_landing(node: dict[str, Any]) -> bool:
    sink = node.get("sink")
    if isinstance(sink, dict) and "__landing__" in sink:
        return True
    dest = node.get("dest")
    return isinstance(dest, dict) and any(
        isinstance(bind, dict) and "__landing__" in bind for bind in dest.values()
    )


def _prepare_tree(node: Any) -> Any:
    """Fold one tree in an explicit stack: every dict is assembled exactly once, no recursion."""
    if not isinstance(node, (dict, list, tuple)):
        return node
    out: Any = {} if isinstance(node, dict) else [None] * len(node)
    stack: list[tuple[Any, Any]] = [(node, out)]
    while stack:
        source, target = stack.pop()
        if isinstance(source, dict):
            assembled = _assemble_node(source)
            if assembled is source:
                assembled = dict(source)
            for key in _CHILD_KEYS:
                value = assembled.get(key)
                if isinstance(value, dict):
                    child: dict[str, Any] = {}
                    assembled[key] = child
                    stack.append((value, child))
                elif isinstance(value, (list, tuple)):
                    kids: list[Any] = [None] * len(value)
                    assembled[key] = kids
                    stack.append((value, kids))
            target.update(assembled)
        elif isinstance(source, (list, tuple)):
            for i, kid in enumerate(source):
                if isinstance(kid, dict):
                    child = {}
                    target[i] = child
                    stack.append((kid, child))
                elif isinstance(kid, (list, tuple)):
                    kid_list: list[Any] = [None] * len(kid)
                    target[i] = kid_list
                    stack.append((kid, kid_list))
                else:
                    target[i] = kid
    return out


def _carries_landing(node: Any) -> bool:
    """Does this tree hold a closure landing point? Iterative; no recursion and no recursion cache."""
    stack = [node]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            if _own_landing(value):
                return True
            stack.extend(value.values())
        elif isinstance(value, (list, tuple)):
            stack.extend(value)
    return False


def parse_node(node: dict[str, Any], cls: Any = None) -> Any:
    """Prepare and validate one builder node, leaving already-built children in place.

    Every builder calls this for its own node. A subtree carrying a closure landing stays a
    `_Prepared` dict and is propagated to its parent by the flag instead of re-walking the subtree;
    hand-written raw dict children fall back to the full tree `parse` so their closure/domains are
    still checked. This keeps a deep closure chain linear instead of quadratic in its depth.
    """
    if not isinstance(node, dict):
        return parse(node, cls)
    out = _assemble_node(node)
    landing = _own_landing(out)
    raw_child = False
    for key in _CHILD_KEYS:
        value = out.get(key)
        items = value if isinstance(value, (list, tuple)) else (value,)
        for item in items:
            if isinstance(item, _Prepared):
                landing = landing or bool(item.has_landing)
            elif isinstance(item, dict) or isinstance(item, (list, tuple)):
                raw_child = True
    if raw_child:
        return parse(node, cls)
    if landing:
        return _Prepared(out, has_landing=True)
    adapter = _adapter(cls or Accrete)
    return adapter.validate_python(out)


def dump(node: Any) -> Any:
    """The wire dict for a built node (or a list of them): `None` fields dropped, enums as values.

    `mode="json"` is what makes this the *wire's* dict rather than a Python one: an enum field is
    serialized to its value (accrete's enums are string-valued) instead of an enum member.
    `by_alias` is the other half of the same rule: the wire says `class`, so the model's `class_`
    must leave here as `class` — the Python spelling would be dropped by the renderer's serde.
    """
    if isinstance(node, (list, tuple)):
        return [dump(item) for item in node]
    if node is None:
        return None
    return node.model_dump(exclude_none=True, mode="json", by_alias=True)


def drop_none(**kw: Any) -> dict[str, Any] | None:
    """The keyword arguments minus the `None`s; empty collapses to `None`."""
    out = {k: v for k, v in kw.items() if v is not None}
    return out or None


def token_attrs(attrs: dict[str, Any] | None, variant: str | None, tag: str) -> dict[str, Any] | None:
    """`variant=` → `attrs.class`, the token lane.

    The producer picks a **name** from the profile's closed set for its type; the class string
    behind it is the profile's, and it is the only way a class ever reaches the wire (the builders
    have no `class` keyword otherwise). An unknown variant is refused here, listing the set — the
    alternative is a class the stylesheet does not know and a page that silently looks wrong.

    **Where the key goes matters**, because a frame is compared as bytes by `gate_t10`: the class
    sits where the schema's attrs class declares it, which is first everywhere except `FrameAttr`
    (`accept` comes before it). That is also the order `sdks/rust/src/types.rs` writes, and the two
    SDKs must not disagree about a node's keys.
    """
    if variant is None:
        return attrs
    tokens = profile.tokens().get(tag) or {}
    if variant not in tokens:
        known = ", ".join(sorted(tokens)) or "none declared"
        raise ValueError(f"{tag}: {variant!r} is not a variant of this type ({known})")
    out = dict(attrs or {})
    classes = [*tokens[variant].split(), *out.pop("class", [])]
    # `accept` is the one attrs property declared before `class`.
    if "accept" in out:
        return {"accept": out.pop("accept"), "class": classes, **out}
    return {"class": classes, **out}


def _address(
    value: Any, name: str, model: type, key: str, *, constant: bool = False
) -> dict[str, Any]:
    """One channel's entry: the direction's address as it is, a `Slot` as its name, else a constant.

    The address is the whole thing for its direction — a `Source` carries slot, scope, path and
    default; a `Sink` carries dest, scope and path (ADR 0039) — so a caller that needs a scope writes
    `Source(slot="draft", scope="local")` rather than a second keyword beside the slot.
    """
    if value is None:
        return {}
    if isinstance(value, model):
        data = value.model_dump(exclude_none=True)
        if key in ("slot", "dest"):
            name = data.pop(key, None)
            if name is not None:
                data["name"] = name
        # Keep the binding key order of the generated type layer (default,name,path,scope /
        # merge,name,scope).
        return {k: data[k] for k in ("default", "name", "path", "scope", "merge") if k in data}
    from ..slots import (
        Slot,  # local: reflux.slots -> reflux.wire -> reflux.sdk is a cycle here
    )

    if isinstance(value, Slot):
        value.declare()  # the name is used here; `/status` lists names in use
        return {"name": value.name}
    if constant:
        return {"default": value}
    raise TypeError(
        f"{name}= takes a {model.__name__}, a Slot or a constant, got {value!r} — pass "
        f"{model.__name__}({key}={value!r}) or take the name from the table first "
        f"(ctx.slot({value!r}))"
    )


def as_source(value: Any = None, *, default: Any = None, constants: bool = True) -> dict[str, Any] | None:
    """A read channel — `source=`, or one of a node's named second values.

    `default` is the type's positional `value` folded in: a slot with a fallback is exactly what the
    wire means by `{slot, default}`, so giving both is one value, not a contradiction. An explicit
    `default` on a `Source` wins over the positional one.
    """
    entry = _address(_source_of(value), "source", Source, "slot", constant=constants)
    if default is not None and "default" not in entry:
        entry["default"] = default
    return entry or None


def _source_of(value: Any) -> Any:
    """A bound signal reads as the slot it writes through: `h.text(source=count)` names `counter.count`."""
    from ..signals import (  # local: reflux.sdk -> reflux.signals is a cycle here
        Computed,
        Signal,
    )

    if isinstance(value, (Signal, Computed)):
        return value.slot
    return value


def as_open(value: Any = None) -> Any:
    """`Frame.open` (ADR 0089): a literal bool, a local `{toggle: ...}`, or a boolean read channel.

    Only a Slot/Signal/Source is converted to the wire's Source shape; a bool or a toggle map passes
    through unchanged so `open=True` stays a fixed-bool and `open={"toggle": False}` stays a toggle.
    """
    if value is None or isinstance(value, bool) or isinstance(value, dict):
        return value
    return as_source(value, constants=False)


def as_sink(value: Any = None) -> dict[str, Any] | None:
    """A write channel — `sink=`, or a callable as one.

    A bare string is a slot name: a write has nothing to default to. A **callable** (or `gated(fn)`)
    is the other kind of landing point — a handler written where the frame that sends to it is
    written — and it goes into the tree as itself; `App._draw` turns it into a name once it knows
    which device the frame is for, because a name for a closure can only be a per-connection name.
    """
    if isinstance(value, str):
        return {"name": value, "scope": "remote"} if value else None
    landing = getattr(value, "__landing__", None)
    if landing is True:  # `gated(fn)`
        return {"__landing__": value.fn, "__auth__": bool(value.auth)}
    if callable(value) and not isinstance(value, type):
        return {"__landing__": value, "__auth__": False}
    return _address(value, "sink", Sink, "dest") or None


def as_set(value: Any = None) -> list[Any] | None:
    """A set-valued attribute — ADR 0032's `submit` (`enter | button | change`).

    The wire takes a bare string or a list and means the same thing either way; the builder
    writes the list, so one frame has one shape whoever built it.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    return list(value)


def as_classes(value: Any = None) -> list[str] | None:
    """`classes=` — the wire's `attrs.class` list. A string is whitespace-separated class names,
    a list is the classes themselves; both lower to one list of individual names."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.split() or None
    out = [name for part in value for name in str(part).split()]
    return out or None
