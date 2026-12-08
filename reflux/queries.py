"""A list slot backed by a query, not by a value held in memory.

`Signal.keyed` keeps the list on the connection (`Signal.value`) and writes the diff to a slot.
That is the right shape for a small list whose value is also meaningful to the server. A large or
authoritative list — chat messages, an order history, a search result — has a different shape: the
database owns the rows, and the server should not keep a second copy just to draw them.

`Query` is that shape. It takes two functions:

    rows = Query(
        load=lambda: iter(store.messages(channel_id, user, window)),
        render=lambda message, row_id: h.frame(h.text(message.content), id=row_id),
    ).bind(scope / "messages")

`load` returns `(row_id, item)` pairs and is called by `refresh()` **when the caller asks**. The
only list retained between refreshes is the row ids currently on the client; the items themselves
are passed straight to `render` and dropped. The source (a database, an API, a file) remains the
source of truth.

The primitive is deliberately not reactive. A query that should reload after a click, a timer, or
a new message is local to the page/island that owns it; that code calls `refresh()`. This keeps the
read boundary explicit and lets a caller use a short window without pretending the whole history is
a signal.

Like `Signal.keyed`, a query is keyed by row id: a refresh removes rows that left the result,
appends rows that entered it, and moves rows whose order changed. It does not rewrite an existing
row in place; a row whose rendered content changes needs a new id (include its version in the id).
"""

from __future__ import annotations

from typing import Any, Callable, Generic, Iterable, TypeVar

from .signals import _reorder

__all__ = ["Query"]

T = TypeVar("T")
_Row = tuple[str, T]


class Query(Generic[T]):
    """A slot kept equal to the rows returned by `load`, without retaining the rows."""

    def __init__(
        self,
        load: Callable[[], Iterable[_Row[T]]],
        render: Callable[[T, str], Any],
    ) -> None:
        if not callable(load):
            raise TypeError("Query(load=...) must be callable")
        if not callable(render):
            raise TypeError("Query(render=...) must be callable")
        self._load = load
        self._render = render
        self._slot: Any = None
        self._shown: list[str] = []

    def bind(self, slot: Any) -> "Query[T]":
        """Attach this query to a list slot and perform its first read.

        The query object is kept in the connection's data by slot name, like a signal cell. A page
        or island that is built again gets the same query and its ledger of shown ids, so a redraw
        does not append the whole result a second time.
        """
        cells = _queries(slot.ctx)
        held = cells.get(slot.name)
        if held is not None:
            if not isinstance(held, Query):
                raise RuntimeError(
                    f"slot {slot.name!r} already has a {type(held).__name__}: one query per name"
                )
            # A redraw may have built the query with a new closure (another channel, page or
            # filter). Keep the object that owns the slot, but let the new declaration drive it.
            held._load = self._load
            held._render = self._render
            return held
        cells[slot.name] = self
        self._slot = slot
        self.refresh()
        return self

    def refresh(self) -> None:
        """Read the source now and bring the slot to the rows it returned."""
        if self._slot is None:
            raise RuntimeError("refresh(…) needs a slot: Query(…).bind(ctx.slot / …)")
        rows = list(self._load())
        want: list[str] = []
        for row_id, item in rows:
            if not isinstance(row_id, str) or not row_id:
                raise ValueError(f"a query row needs a non-empty string id, got {row_id!r}")
            want.append(row_id)
        if len(set(want)) != len(want):
            raise ValueError("a query result has duplicate row ids")

        wanted = set(want)
        for old in list(self._shown):
            if old not in wanted:
                self._slot.remove(old)
                self._shown.remove(old)
        for row_id, item in rows:
            if row_id not in self._shown:
                self._slot.append(self._render(item, row_id))
                self._shown.append(row_id)
        _reorder(self._slot, self._shown, want)

    @property
    def slot(self) -> Any:
        """The list slot this query writes through."""
        if self._slot is None:
            raise RuntimeError("this query has no slot: bind one first — Query(…).bind(ctx.slot / …)")
        return self._slot

    @property
    def shown(self) -> tuple[str, ...]:
        """The ids currently on the client — not the rows themselves."""
        return tuple(self._shown)

    def dispose(self) -> None:
        """Drop the query and its row ledger; the client-side rows are the page's to remove."""
        if self._slot is not None:
            queries = _queries(self._slot.ctx)
            if queries.get(self._slot.name) is self:
                queries.pop(self._slot.name, None)
        self._slot = None
        self._shown.clear()

    def __repr__(self) -> str:
        return f"<Query {self._slot.name if self._slot is not None else 'unbound'}>"


def _queries(ctx: Any) -> dict[str, Any]:
    """The per-connection query table; it lives beside the signal cells in `ctx.data`."""
    data = getattr(ctx, "data", None)
    if not isinstance(data, dict):
        raise RuntimeError(f"a query needs a delivery with `ctx.data`, got {type(ctx).__name__}")
    return data.setdefault("__queries__", {})