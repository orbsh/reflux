"""Queries: a list slot kept equal to a backend result, without retaining the rows."""

from __future__ import annotations

import unittest

from reflux import Query, create_app
from reflux.sdk import h
from tests.fakes import FakeDevice


class TestQuery(unittest.TestCase):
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

        query = Query(load, lambda item, row_id: h.text(item, id=row_id)).bind(
            self.ctx.slot / "log"
        )
        self.assertEqual(calls, [2])
        self.assertEqual(
            [op["action"] for frame in self.device.frames for op in frame],
            ["append", "append"],
        )

        rows.reverse()
        query.refresh()
        self.assertEqual(calls, [2, 2])
        self.assertEqual(
            [op["action"] for frame in self.device.frames for op in frame],
            ["append", "append", "move"],
        )

    def test_a_redraw_returns_the_same_query_and_does_not_seed_again(self) -> None:
        rows = [("a", "1")]

        def bind():
            return Query(lambda: list(rows), lambda item, row_id: h.text(item, id=row_id)).bind(
                self.ctx.slot / "log"
            )

        first = bind()
        sent = len(self.device.frames)
        again = bind()

        self.assertIs(again, first, "the slot keeps the query, not a second ledger")
        self.assertEqual(len(self.device.frames), sent)
        self.assertEqual(again.shown, ("a",))

    def test_the_query_keeps_ids_not_rows(self) -> None:
        rows = [("a", {"body": "large"})]
        query = Query(lambda: list(rows), lambda item, row_id: h.text(item["body"], id=row_id)).bind(
            self.ctx.slot / "log"
        )

        self.assertEqual(query.shown, ("a",))
        self.assertFalse(hasattr(query, "value"), "a query is not a signal")

    def test_duplicate_ids_are_refused(self) -> None:
        query = Query(
            lambda: [("same", "a"), ("same", "b")],
            lambda item, row_id: h.text(item, id=row_id),
        )
        with self.assertRaises(ValueError):
            query.bind(self.ctx.slot / "log")


if __name__ == "__main__":
    unittest.main()