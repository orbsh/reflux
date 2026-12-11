"""A virtual signal: a value or list slot whose content comes from a backend, not from a held value.

`Signal` is the same shape for values that live on the connection: `Signal(0).bind(slot).view(...)`
is a scalar, `Signal([]).bind(slot).keyed(...)` is a list. A virtual signal keeps that shape but
reads from a backend instead of holding the value:

    count = VirtualSignal(load=lambda: store.count()).bind(slots / "count").view(
        lambda n: h.text(str(n))
    )
    rows = VirtualSignal(load=lambda: store.messages(...)).bind(slots / "messages").keyed(
        lambda message, row_id: h.frame(h.text(message.body), id=row_id)
    )

`VirtualSignal(load, render)` is the list shorthand: it declares `keyed(render)` at construction.
`view` is the scalar shape; `keyed` is the list shape.

Rows are `(primary_key, item)` pairs. The key is the row identity: it is what `keyed` uses for
`remove`/`append`/`move` and what `update()`/`delete()` name. A row without a primary key can still
be drawn, but its id is positional for that refresh and update/delete refuse it — a later mutation
must not target the wrong row. Duplicate real keys are refused. `insert()` does not need an id in
its argument because the backend creates one; the following `refresh()` reads it back.

`load()` is called by `bind()` (once the shape is declared) and explicit `refresh()`, not by a
background subscription. The only list retained between refreshes is the row ids currently on the
client; the items are passed to `render` and dropped. A scalar keeps the last loaded value only to
suppress an equal write. Writers are optional: a virtual signal with no writer cannot update, delete,
insert, or save, and the method says which declaration is missing. A writer is followed by
`refresh()`, so the source of truth (database, API, file) decides the new value.

Like `Signal.keyed`, a virtual list is keyed by row id: a refresh removes rows that left the result,
appends rows that entered it, and moves rows whose order changed. It does not rewrite an existing row
in place; a row whose rendered content changes needs a new id (include its version in the id).
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from typing import Any, TypeVar

from .signals import _reorder

__all__ = ["VirtualSignal"]

T = TypeVar("T")
_Row = tuple[str, T]
_UNSET = object()


class VirtualSignal[T]:
    """A list slot kept equal to backend rows, with optional insert/update/delete writers."""

    def __init__(
        self,
        load: Callable[[], Any],
        render: Callable[[T, str], Any] | None = None,
        *,
        save: Callable[[Any], Any] | None = None,
        insert: Callable[[T], Any] | None = None,
        update: Callable[[str, T], Any] | None = None,
        delete: Callable[[str], Any] | None = None,
        equal: Callable[[Any, Any], bool] = operator.eq,
    ) -> None:
        if not callable(load):
            raise TypeError("VirtualSignal(load=...) must be callable")
        if render is not None and not callable(render):
            raise TypeError("VirtualSignal(render=...) must be callable or None")
        for name, writer in (
            ("save", save),
            ("insert", insert),
            ("update", update),
            ("delete", delete),
        ):
            if writer is not None and not callable(writer):
                raise TypeError(f"VirtualSignal({name}=...) must be callable or None")
        self._load = load
        self._save = save
        self._insert = insert
        self._update = update
        self._delete = delete
        self._equal = equal
        self._mode: str | None = "keyed" if render is not None else None
        self._render: Callable[..., Any] | None = render
        self._slot: Any = None
        self._shown: list[str] = []
        self._synthetic: set[str] = set()
        self._last: Any = _UNSET

    def bind(self, slot: Any) -> VirtualSignal[T]:
        """Attach to a slot; perform the first read when a shape (view/keyed) is declared.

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
            held._save = self._save
            held._insert = self._insert
            held._update = self._update
            held._delete = self._delete
            held._equal = self._equal
            if self._mode is not None:
                held._mode = self._mode
                held._render = self._render
                held.refresh()
            return held
        cells[slot.name] = self
        self._slot = slot
        if self._mode is not None:
            self.refresh()
        return self

    def refresh(self) -> None:
        """Read the source now and bring the slot to the value or rows it returned."""
        if self._slot is None:
            raise RuntimeError(
                "refresh(…) needs a slot: VirtualSignal(…).bind(ctx.slot / …)"
            )
        if self._mode is None:
            raise RuntimeError(
                "this virtual signal has no shape: declare .view(…) or .keyed(…) first"
            )
        if self._mode == "value":
            value = self._load()
            if self._last is not _UNSET and self._equal(self._last, value):
                return
            self._last = value
            assert self._render is not None
            self._slot.set(self._render(value))
            return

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
        assert self._render is not None
        for row_id, item in normalized:
            if row_id not in self._shown:
                self._slot.append(self._render(item, row_id))
                self._shown.append(row_id)
        _reorder(self._slot, self._shown, want)

    def view(self, render: Callable[[T], Any]) -> VirtualSignal[T]:
        """Say how the loaded value becomes a node: a scalar virtual signal."""
        if not callable(render):
            raise TypeError("view(render) must be callable")
        self._mode = "value"
        self._render = render
        self._last = _UNSET
        if self._slot is not None:
            self.refresh()
        return self

    def keyed(self, render: Callable[[T, str], Any]) -> VirtualSignal[T]:
        """Say how a loaded row becomes a node: a keyed list virtual signal."""
        if not callable(render):
            raise TypeError("keyed(render) must be callable")
        self._mode = "keyed"
        self._render = render
        if self._slot is not None:
            self.refresh()
        return self

    def set(self, value: T) -> None:
        """Write a scalar through the declared `save` writer, then refresh from the source."""
        if self._mode != "value":
            raise RuntimeError("set() needs a scalar virtual signal: declare .view(…)")
        if self._save is None:
            raise RuntimeError("this virtual signal has no save writer")
        self._save(value)
        self.refresh()

    def insert(self, item: T) -> None:
        """Write a new row through the declared writer, then refresh from the source."""
        if self._mode != "keyed":
            raise RuntimeError("insert() needs a keyed virtual signal: declare .keyed(…)")
        if self._insert is None:
            raise RuntimeError("this virtual signal has no insert writer")
        self._insert(item)
        self.refresh()

    def update(self, row_id: str, item: T) -> None:
        """Replace the row named by its primary key, then refresh from the source."""
        if self._mode != "keyed":
            raise RuntimeError("update() needs a keyed virtual signal: declare .keyed(…)")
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
        if self._mode != "keyed":
            raise RuntimeError("delete() needs a keyed virtual signal: declare .keyed(…)")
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
        raise RuntimeError(  # noqa: TRY004 — a delivery with no `ctx.data` is a call-context error, not a type
            f"a virtual signal needs a delivery with `ctx.data`, got {type(ctx).__name__}"
        )
    return data.setdefault("__virtual_signals__", {})