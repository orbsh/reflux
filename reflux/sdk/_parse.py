"""The SDK's boundary and value-channel helpers — hand-written, never generated.

The generated builders call into this module. Three jobs:

- `parse` / `dump`: validate a built node against the wire's types and turn it back into the wire's
  dict. Refusal is loud (a pydantic `ValidationError`) and "no value" is `None`, never a sentinel.
- `slot_map` / `dest_map`: normalize the wire's `slot` / `dest` maps from a `Slot`, `Signal`,
  generated binding or plain dict. The builders write those maps directly; there is no legacy
  keyword folding pass.

Why `drop_none` rather than emitting `null`s: accrete's serde skips absent fields and a `null` value
is meaningless on this wire, so the SDK's shape is "absent means None". An empty dict collapses to
None for the same reason — an empty container is noise, not information.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from pydantic import TypeAdapter

from . import profile
from .types import Accrete, DestBind, DestMap, Scope, SlotBind, SlotMap

__all__ = ["as_classes", "as_open", "as_set", "dest_map", "drop_none", "dump", "parse", "parse_node", "slot_map", "token_attrs"]


@cache
def _adapter(cls: Any) -> TypeAdapter:
    return TypeAdapter(cls)


def parse(obj: Any, cls: Any = None) -> Any:
    """Validate `obj` (or each item of a list) into the wire's types.

    The input is already wire-shaped (`slot` / `dest` maps); there is no legacy-keyword rewriting
    pass. If the tree holds a closure landing it is not wire-shaped yet and validates when the app
    draws it, after `App._name_landings` gives each closure its per-connection name.
    """
    if _carries_landing(obj):
        return obj
    adapter = _adapter(cls or Accrete)
    if isinstance(obj, (list, tuple)):
        return [adapter.validate_python(item) for item in obj]
    return adapter.validate_python(obj)


class _Prepared(dict):
    """A prepared node carrying a closure landing, kept as a dict until App names the closure."""

    __slots__ = ("has_landing",)

    def __init__(self, *args: Any, has_landing: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.has_landing = has_landing


def _own_landing(node: dict[str, Any]) -> bool:
    dest = node.get("dest")
    return isinstance(dest, dict) and any(
        isinstance(bind, dict) and "__landing__" in bind for bind in dest.values()
    )


def _carries_landing(node: Any) -> bool:
    """Does this tree hold a closure landing point? Iterative; no recursion and no cache."""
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


def _slot_entry(value: Any, key: str) -> dict[str, Any]:
    if isinstance(value, SlotBind):
        return value.model_dump(exclude_none=True)
    if isinstance(value, dict):
        if value and set(value) <= {"default", "name", "path", "scope"}:
            return dict(value)
        return {"default": value}
    from ..signals import Computed, Signal  # local: reflux.sdk -> reflux.signals is a cycle here

    if isinstance(value, (Signal, Computed)):
        value = value.slot
    from ..slots import Slot  # local: reflux.slots -> reflux.wire -> reflux.sdk is a cycle here

    if isinstance(value, Slot):
        value.declare()
        return {"name": value.name}
    return {"default": value}


def slot_map(
    slot: SlotMap | dict[str, Any] | None = None,
    *,
    default_key: str | None = None,
    default: Any = None,
) -> dict[str, Any] | None:
    """Normalize one `slot` map; a positional constant becomes its `default` binding.

    Entries are the wire's `SlotBind` shape (`default, name, path, scope`). A `Slot` handle names the
    slot (`{"name": ...}`); a `SlotBind` or plain dict passes through; `Signal`/`Computed` resolve to
    their slot name. `default_key` is the channel key a positional value lowers to (e.g. `value` or
    `data`) — it is the builder's only convenience, not a legacy keyword.
    """
    raw = slot.root if isinstance(slot, SlotMap) else slot
    if raw is not None and not isinstance(raw, dict):
        raise TypeError(f"slot= takes a slot map (dict), got {type(raw).__name__}")
    entries = {key: _slot_entry(value, key) for key, value in (raw or {}).items()}
    if default_key is not None and default is not None:
        entry = entries.get(default_key)
        if entry is None:
            entry = {}
        if "default" not in entry:
            entry["default"] = default
        entries[default_key] = entry
    return entries or None


def _dest_entry(value: Any, key: str) -> dict[str, Any]:
    if isinstance(value, DestBind):
        return value.model_dump(exclude_none=True)
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        return {"name": value, "scope": "remote"} if value else {}
    from ..slots import Slot  # local: reflux.slots -> reflux.wire -> reflux.sdk is a cycle here

    if isinstance(value, Slot):
        value.declare()
        return {"name": value.name}
    landing = getattr(value, "__landing__", None)
    if landing is True:  # `gated(fn)`
        return {"__landing__": value.fn, "__auth__": bool(value.auth)}
    if callable(value) and not isinstance(value, type):
        return {"__landing__": value, "__auth__": False}
    raise TypeError(
        f"dest[{key!r}] takes a Slot, a callable/gated(fn), a DestBind or a binding dict, got {value!r}"
    )


def dest_map(dest: DestMap | dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Normalize one `dest` map to the wire's `DestBind` entries (or closure landings)."""
    from ..slots import Slot  # local: reflux.slots -> reflux.wire -> reflux.sdk is a cycle here

    raw = dest.root if isinstance(dest, DestMap) else dest
    if raw is not None and not isinstance(raw, dict):
        raise TypeError(f"dest= takes a dest map (dict), got {type(raw).__name__}")
    entries: dict[str, Any] = {}
    for key, value in (raw or {}).items():
        entry = _dest_entry(value, key)
        if entry:
            entries[key] = entry
    return entries or None


def parse_node(node: dict[str, Any], cls: Any = None) -> Any:
    """Validate one builder node, leaving already-built children in place.

    The builder already wrote the wire's `slot` / `dest` maps directly. A subtree carrying a
    closure landing stays a `_Prepared` dict and propagates that flag upward instead of re-walking
    the subtree; hand-written raw dict children fall back to the full tree `parse`.
    """
    if not isinstance(node, dict):
        return parse(node, cls)
    landing = _own_landing(node)
    raw_child = False
    for key in ("children", "head", "item", "roles"):
        value = node.get(key)
        items = value if isinstance(value, (list, tuple)) else (value,)
        for item in items:
            if isinstance(item, _Prepared):
                landing = landing or bool(item.has_landing)
            elif isinstance(item, dict) or isinstance(item, (list, tuple)):
                raw_child = True
    if raw_child:
        return parse(node, cls)
    if landing:
        return _Prepared(node, has_landing=True)
    adapter = _adapter(cls or Accrete)
    return adapter.validate_python(node)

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


def as_open(value: Any = None) -> Any:
    """`Frame.open` static configuration: a bool or a local `{toggle: ...}` map.

    A read binding goes in `slot={"open": ...}` — it is not accepted here.
    """
    if value is None or isinstance(value, bool) or isinstance(value, dict):
        return value
    raise TypeError(
        f"open= takes a bool or a toggle map, got {value!r} — put a read binding in slot={{'open': ...}}"
    )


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
