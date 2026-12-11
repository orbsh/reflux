"""Islands: a view model with an identity, placed anywhere in a page.

A page owns the route, the shell and the composition. An island owns a repeated instance inside
it — one form per chat message, one editable row, one card with its own submit state. The identity
is the `key` given at the placement, and the slot namespace is derived from that key and the page
path, so two instances cannot share a signal by accident.

    @app.island()
    def skill_form(scope, props):
        name = scope.signal("name", "")
        return h.frame(h.input(tag="name"), sink=...)

    h.island(skill_form, key=f"turn:{turn_id}")

The island expands to ordinary accrete nodes. There is no wire type and the renderer does not know
the word `island`; only the server-side composition and signal scope are new.
"""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

from .signals import CELLS, Signal, current
from .slots import Slot

__all__ = ["IslandScope", "render"]

_current_scope: ContextVar[IslandScope | None] = ContextVar(
    "reflux_islands_scope", default=None
)


def _namespace(path: str, key: str) -> str:
    """A stable scope name: page path then instance key, under one reserved prefix."""
    if not isinstance(key, str) or not key:
        raise ValueError(f"an island needs a non-empty string key, got {key!r}")
    page = (path or "/").strip("/").replace("/", ".") or "root"
    return f"__islands__.{page}.{key}"


class IslandScope:
    """The slot prefix one island instance owns.

    `scope.signal("name", value)` creates a signal below the island's namespace. `dispose()` drops
    the cells and views below that prefix; it is the lifecycle hook a page calls when the instance
    leaves the tree (a deleted message, a submitted form, a row scrolled out of a retained window).
    """

    __slots__ = ("ctx", "key", "name", "path")

    def __init__(
        self, ctx: Any, path: str, key: str, *, parent: IslandScope | None = None
    ) -> None:
        self.ctx = ctx
        self.path = path
        if not isinstance(key, str) or not key:
            raise ValueError(f"an island needs a non-empty string key, got {key!r}")
        self.key = key
        self.name = f"{parent.name}.{key}" if parent is not None else _namespace(path, key)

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
    if not callable(component) or not getattr(component, "__reflux_island__", None):
        raise TypeError(
            "h.island(...) needs a function declared with @app.island, "
            f"got {component!r}"
        )
    if props is not None and not isinstance(props, dict):
        raise TypeError(f"island props must be a dict, got {type(props).__name__}")
    if ctx is None:
        ctx = current()
    scope = IslandScope(
        ctx, getattr(ctx, "path", "/"), key, parent=_current_scope.get()
    )
    token = _current_scope.set(scope)
    try:
        node = component(scope, props or {})
    finally:
        _current_scope.reset(token)
    if node is None:
        raise TypeError(f"island {getattr(component, '__name__', component)!r} returned None")
    return node