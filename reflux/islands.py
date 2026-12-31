"""Islands: a view model with an identity, placed anywhere in a page.

A page owns the route, the shell and the composition. An island owns a repeated instance inside
it — one form per chat message, one editable row, one card with its own submit state. The identity
is the `key` given at the placement, and the slot namespace is derived from that key and the page
path, so two instances cannot share a signal by accident.

    @app.island()
    def skill_form(scope, props):
        name = scope.signal("name", "")
        return h.frame(h.input(tag="name"), dest={"value": ...})

    h.island(skill_form, key=f"turn:{turn_id}")

The island expands to ordinary accrete nodes. There is no wire type and the renderer does not know
the word `island`; only the server-side composition and signal scope are new.

A pure island (`@app.island(pure=True)`) is also a fragment cache entry. On a pure page in hybrid
or static mode, placement emits a slot-bound placeholder frame instead of expanding the component;
the component's bytes are materialized as a separate content-addressed `set(slot, node)` frame and
listed in the page's fragment manifest. The fragment identity is the island name plus canonical
props, independent of the page path or placement key, and a pure island's `IslandScope` uses that
identity as its namespace so bound slots stay stable across pages.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from .protocol import content_digest
from .signals import CELLS, Signal, current
from .slots import Slot

__all__ = [
    "IslandScope",
    "fragment_draw",
    "fragment_hash",
    "fragment_slot",
    "render",
    "render_fragment",
]

_current_scope: ContextVar[IslandScope | None] = ContextVar(
    "reflux_islands_scope", default=None
)

# Per-page-draw fragment collector: {"refs": [...], "placeholder": bool, "live": bool,
# "seeds_only": bool}. Set by App._compose around the page/shell draw.
_fragment_state: ContextVar[dict[str, Any] | None] = ContextVar(
    "reflux_fragments_state", default=None
)
_in_fragment: ContextVar[bool] = ContextVar("reflux_in_fragment", default=False)


def _namespace(path: str, key: str) -> str:
    """A stable scope name: page path then instance key, under one reserved prefix."""
    if not isinstance(key, str) or not key:
        raise ValueError(f"an island needs a non-empty string key, got {key!r}")
    page = (path or "/").strip("/").replace("/", ".") or "root"
    return f"__islands__.{page}.{key}"


def fragment_hash(name: str, props: dict[str, Any] | None = None) -> str:
    """The content-independent fragment identity: island name + canonical props, content digest."""
    if not isinstance(name, str) or not name:
        raise ValueError(f"a fragment needs a non-empty island name, got {name!r}")
    actual = props or {}
    if not isinstance(actual, dict):
        raise TypeError(f"island props must be a dict, got {type(actual).__name__}")
    try:
        payload = json.dumps(
            {"island": name, "props": actual},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise TypeError(f"pure island props must be JSON-serializable: {exc}") from exc
    return content_digest(payload.encode("utf-8"))


def fragment_slot(name: str, key_hash: str) -> str:
    """The reserved page slot a fragment placeholder reads and its fragment frame writes."""
    return f"__fragments__.{name}.{key_hash}"


class IslandScope:
    """The slot prefix one island instance owns.

    `scope.signal("name", value)` creates a signal below the island's namespace. `dispose()` drops
    the cells and views below that prefix; it is the lifecycle hook a page calls when the instance
    leaves the tree (a deleted message, a submitted form, a row scrolled out of a retained window).
    """

    __slots__ = ("ctx", "key", "name", "path")

    def __init__(
        self,
        ctx: Any,
        path: str,
        key: str,
        *,
        parent: IslandScope | None = None,
        name: str | None = None,
    ) -> None:
        self.ctx = ctx
        self.path = path
        if not isinstance(key, str) or not key:
            raise ValueError(f"an island needs a non-empty string key, got {key!r}")
        self.key = key
        if parent is not None:
            self.name = f"{parent.name}.{key}"
        elif name is not None:
            if not isinstance(name, str) or not name:
                raise ValueError(f"an island namespace needs a non-empty string, got {name!r}")
            self.name = name
        else:
            self.name = _namespace(path, key)

    def __truediv__(self, segment: str) -> Slot:
        if not isinstance(segment, str) or not segment:
            raise ValueError(f"an island slot segment must be a non-empty string, got {segment!r}")
        return Slot(f"{self.name}.{segment}", self.ctx, getattr(self.ctx, "app", None))

    def signal(
        self,
        name: str,
        value: Any,
        *,
        render: Callable[[Any], Any] | None = None,
    ) -> Signal[Any]:
        """Create a signal bound below this island's namespace.

        `scope.signal("note", h.text(""))` is the island spelling: the slot name is still the
        caller's, but the scope prefix, the binding and (optionally) the value-to-node view are
        handled here.
        """
        signal = Signal(value).bind(self / name)
        return signal.view(render) if render is not None else signal

    def dispose(self) -> None:
        """Forget every cell and view that belongs to this instance.

        Signals are per (connection, slot name); deleting the cell and its view is what lets them be
        collected. Values kept with `.store(key)` are separate rows and are not touched: surviving the
        connection is exactly what `.store` is for.
        """
        cells = getattr(self.ctx, "data", {}).get(CELLS)
        if isinstance(cells, dict):
            for name in list(cells):
                if name == self.name or name.startswith(f"{self.name}."):
                    cells.pop(name, None)
        app = getattr(self.ctx, "app", None)
        views = getattr(app, "views", None)
        if isinstance(views, dict):
            for name in list(views):
                if name == self.name or name.startswith(f"{self.name}."):
                    views.pop(name, None)
        virtual_signals = getattr(self.ctx, "data", {}).get("__virtual_signals__")
        if isinstance(virtual_signals, dict):
            for name in list(virtual_signals):
                if name == self.name or name.startswith(f"{self.name}."):
                    virtual_signals.pop(name, None)

    def __repr__(self) -> str:
        return f"IslandScope({self.name!r})"


@contextmanager
def fragment_draw(*, placeholder: bool, live: bool) -> Iterator[dict[str, Any]]:
    """Collect pure-island references during one page/shell composition.

    `placeholder` turns pure-island placement into a slot placeholder (hybrid/static snapshot
    modes); `live` also expands the component for its seed writes without using the returned tree.
    """
    state: dict[str, Any] = {
        "refs": [],
        "placeholder": placeholder,
        "live": live,
    }
    token = _fragment_state.set(state)
    try:
        yield state
    finally:
        _fragment_state.reset(token)


def _page_is_pure(ctx: Any) -> bool:
    """True when the delivery is drawing a route declared pure (fragment placeholders only there)."""
    match = getattr(ctx, "match", None)
    route = getattr(match, "route", None)
    if route is None:
        return False
    from .snapshots import pure_policy

    return pure_policy(route) is not None


def _validate_component(component: Any, props: dict[str, Any] | None) -> dict[str, Any]:
    if not callable(component) or not getattr(component, "__reflux_island__", None):
        raise TypeError(
            "h.island(...) needs a function declared with @app.island, "
            f"got {component!r}"
        )
    if props is not None and not isinstance(props, dict):
        raise TypeError(f"island props must be a dict, got {type(props).__name__}")
    return props or {}


def _expand(component: Any, scope: IslandScope, props: dict[str, Any]) -> Any:
    token = _current_scope.set(scope)
    try:
        node = component(scope, props)
    finally:
        _current_scope.reset(token)
    if node is None:
        raise TypeError(f"island {getattr(component, '__name__', component)!r} returned None")
    return node


def render(
    component: Any,
    *,
    key: str,
    props: dict[str, Any] | None = None,
    ctx: Any = None,
) -> Any:
    """Expand one island inside the page being drawn, or into a delivery given explicitly.

    `ctx` defaults to the delivery currently being drawn. Pass it from an uplink handler
    (`ctx.island(...)`) when the view is emitted after the draw — the scope still belongs to that
    connection, and the node can go into any slot.
    """
    actual = _validate_component(component, props)
    if ctx is None:
        ctx = current()
    from .snapshots import island_pure_policy

    policy = island_pure_policy(component)
    state = _fragment_state.get()
    if (
        policy is not None
        and state is not None
        and state["placeholder"]
        and not _in_fragment.get()
        and _page_is_pure(ctx)
    ):
        name = getattr(component, "__reflux_island__")
        key_hash = fragment_hash(name, actual)
        slot = fragment_slot(name, key_hash)
        state["refs"].append(
            {"slot": slot, "island": name, "key": key_hash, "props": actual}
        )
        if state["live"]:
            # Runs the component only for its initial slot writes (seeds) and view registrations;
            # the returned tree belongs to the cached fragment blob, not to the page structure.
            scope = IslandScope(
                ctx, getattr(ctx, "path", "/"), key, name=slot
            )
            token = _in_fragment.set(True)
            try:
                _expand(component, scope, actual)
            finally:
                _in_fragment.reset(token)
        from .sdk import h as sdk_h

        return sdk_h.frame(slot={"value": Slot(slot, ctx, getattr(ctx, "app", None))})
    scope = IslandScope(
        ctx, getattr(ctx, "path", "/"), key, parent=_current_scope.get()
    )
    return _expand(component, scope, actual)


def render_fragment(
    component: Any,
    *,
    name: str,
    key_hash: str,
    props: dict[str, Any] | None,
    ctx: Any,
) -> Any:
    """Render one pure island's node tree for its fragment blob (no placeholder wrapping)."""
    actual = _validate_component(component, props)
    slot = fragment_slot(name, key_hash)
    scope = IslandScope(ctx, getattr(ctx, "path", "/"), "fragment", name=slot)
    token = _in_fragment.set(True)
    try:
        return _expand(component, scope, actual)
    finally:
        _in_fragment.reset(token)
