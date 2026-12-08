"""Virtual signals: a list slot backed by a backend, with primary-keyed mutations."""

from __future__ import annotations

import unittest

from reflux import VirtualSignal, create_app
from reflux.sdk import h
from tests.fakes import FakeDevice


class TestVirtualSignal(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app()
        self.device = FakeDevice()
        self.ctx = self.app.context(self.device)

    def test_bind_reads_once_and_refresh_reads_again(self) -> None:
        rows = [("a", "1"), ("b", "2")]
        calls: list[int] = []

        def load():
            calls.append(len(rows))
            return list(rows)

        signal = VirtualSignal(load, lambda item, row_id: h.text(item, id=row_id)).bind(
            self.ctx.slot / "log"
        )
        self.assertEqual(calls, [2])
        self.assertEqual(
            [op["action"] for frame in self.device.frames for op in frame],
            ["append", "append"],
        )

        rows.reverse()
        signal.refresh()
        self.assertEqual(calls, [2, 2])
        self.assertEqual(
            [op["action"] for frame in self.device.frames for op in frame],
            ["append", "append", "move"],
        )

    def test_a_redraw_returns_the_same_signal_and_does_not_seed_again(self) -> None:
        rows = [("a", "1")]

        def bind():
            return VirtualSignal(
                lambda: list(rows), lambda item, row_id: h.text(item, id=row_id)
            ).bind(self.ctx.slot / "log")

        first = bind()
        sent = len(self.device.frames)
        again = bind()

        self.assertIs(again, first, "the slot keeps the signal, not a second ledger")
        self.assertEqual(len(self.device.frames), sent)
        self.assertEqual(again.shown, ("a",))

    def test_the_signal_keeps_ids_not_rows(self) -> None:
        rows = [("a", {"body": "large"})]
        signal = VirtualSignal(
            lambda: list(rows), lambda item, row_id: h.text(item["body"], id=row_id)
        ).bind(self.ctx.slot / "log")

        self.assertEqual(signal.shown, ("a",))
        self.assertFalse(hasattr(signal, "value"), "a virtual signal is not a Signal")

    def test_a_scalar_view_reads_and_writes_through_the_backend(self) -> None:
        state = {"value": 1}
        writes: list[int] = []

        def load() -> int:
            return state["value"]

        def save(value: int) -> None:
            writes.append(value)
            state["value"] = value

        signal = (
            VirtualSignal(load, save=save)
            .bind(self.ctx.slot / "count")
            .view(lambda value: h.text(str(value)))
        )
        self.assertEqual(writes, [])
        self.assertEqual(signal.shown, ())

        signal.set(2)
        self.assertEqual(state["value"], 2)
        self.assertEqual(writes, [2])
        signal.refresh()
        self.assertEqual(writes, [2], "an equal scalar read does not write again")
        with self.assertRaises(RuntimeError):
            signal.insert("x")
        with self.assertRaises(RuntimeError):
            signal.update("id", "x")

    def test_a_scalar_without_a_save_writer_refuses_set(self) -> None:
        signal = (
            VirtualSignal(lambda: 1)
            .bind(self.ctx.slot / "count")
            .view(lambda value: h.text(str(value)))
        )
        with self.assertRaises(RuntimeError):
            signal.set(2)

    def test_keyed_can_be_declared_after_bind(self) -> None:
        signal = (
            VirtualSignal(lambda: [("a", "1")])
            .bind(self.ctx.slot / "log")
            .keyed(lambda item, row_id: h.text(item, id=row_id))
        )
        self.assertEqual(signal.shown, ("a",))

    def test_update_and_delete_require_a_primary_key_and_a_writer(self) -> None:
        rows = {"a": "1"}
        signal = VirtualSignal(
            lambda: list(rows.items()),
            lambda item, row_id: h.text(item, id=row_id),
        ).bind(self.ctx.slot / "log")

        with self.assertRaises(ValueError):
            signal.update("", "x")
        with self.assertRaises(ValueError):
            signal.delete("")
        with self.assertRaises(RuntimeError):
            signal.update("a", "x")
        with self.assertRaises(RuntimeError):
            signal.delete("a")

    def test_writers_refresh_from_the_source(self) -> None:
        rows: dict[str, str] = {"a": "1"}

        def insert(item: str) -> None:
            rows["b"] = item

        def update(row_id: str, item: str) -> None:
            rows[row_id] = item

        def delete(row_id: str) -> None:
            rows.pop(row_id)

        signal = VirtualSignal(
            lambda: list(rows.items()),
            lambda item, row_id: h.text(item, id=row_id),
            insert=insert,
            update=update,
            delete=delete,
        ).bind(self.ctx.slot / "log")

        signal.insert("2")
        self.assertEqual(rows, {"a": "1", "b": "2"})
        signal.update("a", "one")
        self.assertEqual(rows["a"], "one")
        signal.delete("b")
        self.assertEqual(rows, {"a": "one"})
        self.assertEqual(
            [op["action"] for frame in self.device.frames for op in frame],
            ["append", "append", "remove"],
        )

    def test_missing_keys_are_drawable_but_not_mutable(self) -> None:
        rows = [(None, "x")]
        signal = VirtualSignal(
            lambda: list(rows),  # type: ignore[arg-type]
            lambda item, row_id: h.text(item, id=row_id),
            update=lambda row_id, item: None,
            delete=lambda row_id: None,
        ).bind(self.ctx.slot / "log")

        self.assertEqual(signal.shown, ("__row_0",))
        with self.assertRaises(RuntimeError):
            signal.update("__row_0", "y")
        with self.assertRaises(RuntimeError):
            signal.delete("__row_0")

    def test_duplicate_keys_are_refused(self) -> None:
        signal = VirtualSignal(
            lambda: [("same", "a"), ("same", "b")],
            lambda item, row_id: h.text(item, id=row_id),
        )
        with self.assertRaises(ValueError):
            signal.bind(self.ctx.slot / "log")


if __name__ == "__main__":
    unittest.main()