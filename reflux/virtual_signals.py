"""A virtual signal: a list slot whose rows come from a backend, not from a held value.

`Signal.keyed` keeps the list on the connection (`Signal.value`) and writes the diff to a slot.
That is the right shape for a small list whose value is also meaningful to the server. A large or
authoritative list — chat messages, an order history, a search result — has a different shape: the
database owns the rows, and the server should not keep a second copy just to draw them.

`VirtualSignal` is that shape. It takes a load function, a row renderer, and optional writers:

    rows = VirtualSignal(
        load=lambda: ((message.id, message) for message in store.messages(...)),
        render=lambda message, row_id: h.frame(h.text(message.body), id=row_id),
        update=store.update_message,
        delete=store.delete_message,
        insert=store.insert_message,
    ).bind(scope / "messages")

Rows are `(primary_key, item)` pairs. The key is the row identity: it is what `keyed` uses for
`remove`/`append`/`move` and what `update()`/`delete()` name. A row without a primary key can still
be drawn, but its id is positional for that refresh and update/delete refuse it — a later mutation
must not target the wrong row. Duplicate real keys are refused. `insert()` does not need an id in
its argument because the backend creates one; the following `refresh()` reads it back.

`load()` is called by `bind()` and explicit `refresh()`, not by a background subscription. The only
list retained between refreshes is the row ids currently on the client; the items are passed to
`render` and dropped. Writers are optional: a virtual signal with no writer cannot update, delete
or insert, and the method says which declaration is missing. A writer is followed by `refresh()`,
so the source of truth (database, API, file) decides the new list.

Like `Signal.keyed`, a virtual signal is keyed by row id: a refresh removes rows that left the
result, appends rows that entered it, and moves rows whose order changed. It does not rewrite an
existing row in place; a row whose rendered content changes needs a new id (include its version in
the id).
"""

from __future__ import annotations

from typing import Any, Callable, Generic, Iterable, TypeVar

from .signals import _reorder

__all__ = ["VirtualSignal"]

T = TypeVar("T")
_Row = tuple[str, T]


class VirtualSignal(Generic[T]):
    """A list slot kept equal to backend rows, with optional insert/update/delete writers."""

    def __init__(
        self,
        load: Callable[[], Iterable[_Row[T]]],
        render: Callable[[T, str], Any],
        *,
        insert: Callable[[T], Any] | None = None,
        update: Callable[[str, T], Any] | None = None,
        delete: Callable[[str], Any] | None = None,
    ) -> None:
        if not callable(load):
            raise TypeError("VirtualSignal(load=...) must be callable")
        if not callable(render):
            raise TypeError("VirtualSignal(render=...) must be callable")
        for name, writer in (("insert", insert), ("update", update), ("delete", delete)):
            if writer is not None and not callable(writer):
                raise TypeError(f"VirtualSignal({name}=...) must be callable or None")
        self._load = load
        self._render = render
        self._insert = insert
        self._update = update
        self._delete = delete
        self._slot: Any = None
        self._shown: list[str] = []
        self._synthetic: set[str] = set()

    def bind(self, slot: Any) -> "VirtualSignal[T]":
        """Attach this virtual signal to a list slot and perform its first read.

        The object is kept in the connection's data by slot name, like a signal cell. A page or
        island that is built again gets the same virtual signal and its ledger of shown ids, so a
        redraw does not append the whole result a second time.
        """
        cells = _virtual_signals(slot.ctx)
        held = cells.get(slot.name)
        if held is not None:
            if not isinstance(held, VirtualSignal):
                raise RuntimeError(
                    f"slot {slot.name!r} already has a {type(held).__name__}: one virtual signal per name"
                )
            # A redraw may have built the signal with new closures (another channel, page or
            # filter). Keep the object that owns the slot, but let the new declaration drive it.
            held._load = self._load
            held._render = self._render
            held._insert = self._insert
            held._update = self._update
            held._delete = self._delete
            return held
        cells[slot.name] = self
        self._slot = slot
        self.refresh()
        return self

    def refresh(self) -> None:
        """Read the source now and bring the slot to the rows it returned."""
        if self._slot is None:
            raise RuntimeError(
                "refresh(…) needs a slot: VirtualSignal(…).bind(ctx.slot / …)"
            )
        rows = list(self._load())
        normalized: list[tuple[str, T]] = []
        want: list[str] = []
        synthetic: set[str] = set()
        for index, (row_id, item) in enumerate(rows):
            if not isinstance(row_id, str) or not row_id:
                # A row without a primary key can still be drawn. Its id is positional and lives
                # only for this refresh; mutations refuse it below.
                row_id = f"__row_{index}"
                synthetic.add(row_id)
            normalized.append((row_id, item))
            want.append(row_id)
        if len(set(want)) != len(want):
            raise ValueError("a virtual signal result has duplicate primary keys")

        wanted = set(want)
        for old in list(self._shown):
            if old not in wanted:
                self._slot.remove(old)
                self._shown.remove(old)
        self._synthetic = synthetic
        for row_id, item in normalized:
            if row_id not in self._shown:
                self._slot.append(self._render(item, row_id))
                self._shown.append(row_id)
        _reorder(self._slot, self._shown, want)

    def insert(self, item: T) -> None:
        """Write a new row through the declared writer, then refresh from the source."""
        if self._insert is None:
            raise RuntimeError("this virtual signal has no insert writer")
        self._insert(item)
        self.refresh()

    def update(self, row_id: str, item: T) -> None:
        """Replace the row named by its primary key, then refresh from the source."""
        if not isinstance(row_id, str) or not row_id:
            raise ValueError("update needs a non-empty primary key")
        if row_id in self._synthetic:
            raise RuntimeError("update needs a primary key; this row has none")
        if self._update is None:
            raise RuntimeError("this virtual signal has no update writer")
        self._update(row_id, item)
        self.refresh()

    def delete(self, row_id: str) -> None:
        """Delete the row named by its primary key, then refresh from the source."""
        if not isinstance(row_id, str) or not row_id:
            raise ValueError("delete needs a non-empty primary key")
        if row_id in self._synthetic:
            raise RuntimeError("delete needs a primary key; this row has none")
        if self._delete is None:
            raise RuntimeError("this virtual signal has no delete writer")
        self._delete(row_id)
        self.refresh()

    @property
    def slot(self) -> Any:
        """The list slot this virtual signal writes through."""
        if self._slot is None:
            raise RuntimeError(
                "this virtual signal has no slot: bind one first — "
                "VirtualSignal(…).bind(ctx.slot / …)"
            )
        return self._slot

    @property
    def shown(self) -> tuple[str, ...]:
        """The primary keys currently on the client — not the rows themselves."""
        return tuple(self._shown)

    def dispose(self) -> None:
        """Drop the virtual signal and its row ledger; client-side rows are the page's to remove."""
        if self._slot is not None:
            signals = _virtual_signals(self._slot.ctx)
            if signals.get(self._slot.name) is self:
                signals.pop(self._slot.name, None)
        self._slot = None
        self._shown.clear()

    def __repr__(self) -> str:
        state = self._slot.name if self._slot is not None else "unbound"
        return f"<VirtualSignal {state}>"


def _virtual_signals(ctx: Any) -> dict[str, Any]:
    """The per-connection virtual-signal table; it lives beside the signal cells in `ctx.data`."""
    data = getattr(ctx, "data", None)
    if not isinstance(data, dict):
        raise RuntimeError(
            f"a virtual signal needs a delivery with `ctx.data`, got {type(ctx).__name__}"
        )
    return data.setdefault("__virtual_signals__", {})