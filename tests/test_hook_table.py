"""The hook table: order, isolation, exclusivity, the thread bridge, and one record per round.

The mechanism knows no names — every case registers its own point, because a name belongs to whoever
declares it, and in these tests that is the test. What is asserted here is what ADR 0008 §2 promises:
priority then registration order, a failure that cannot break the round, a refusal that ends it, an
exclusive point that refuses a second registration, one record per round, and one bridge from a
thread into the loop.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import unittest
from contextlib import contextmanager
from typing import Any, cast

from reflux import logs
from reflux.application import create_app
from reflux.hooks import HookRejected, Hooks
from tests.fakes import background_loop, run_sync


@contextmanager
def recorded(level: int = logging.DEBUG):
    """Every record the framework emits while the block runs, whatever the deployment configured."""

    class Capture(logging.Handler):
        def __init__(self) -> None:
            super().__init__()
            self.records: list[logging.LogRecord] = []

        def emit(self, record: logging.LogRecord) -> None:
            self.records.append(record)

    capture = Capture()
    previous = logs.logger.level
    logs.logger.setLevel(level)
    logs.logger.addHandler(capture)
    try:
        yield capture.records
    finally:
        logs.logger.removeHandler(capture)
        logs.logger.setLevel(previous)


def stop(loop: asyncio.AbstractEventLoop) -> None:
    """Stop a background loop and close it: a daemon thread left running is a ResourceWarning."""
    loop.call_soon_threadsafe(loop.stop)
    while loop.is_running():
        time.sleep(0.01)
    loop.close()


def a_table(*handlers) -> Hooks:
    """A table holding one point, `point`, with the handlers given in that order."""
    table = Hooks()
    for handler in handlers:
        table.add("point", handler)
    return table


class Order(unittest.TestCase):
    def test_by_priority_then_by_registration(self) -> None:
        seen: list[str] = []
        table = Hooks()
        table.add("point", lambda event: seen.append("late"), priority=200)
        table.add("point", lambda event: seen.append("first"), priority=10)
        table.add("point", lambda event: seen.append("tied"), priority=10)

        run_sync(table.dispatch("point", None))

        self.assertEqual(seen, ["first", "tied", "late"], "priority first, registration order within it")

    def test_the_values_come_back_in_order(self) -> None:
        table = a_table(lambda event: 1, lambda event: 2)

        self.assertEqual(run_sync(table.dispatch("point", None)), [1, 2])


class Isolation(unittest.TestCase):
    def test_a_failing_handler_is_skipped_and_the_round_continues(self) -> None:
        seen: list[str] = []
        table = Hooks()

        async def broken(event) -> None:
            raise RuntimeError("boom")

        table.add("point", broken)
        table.add("point", lambda event: seen.append("after"))

        with recorded() as records:
            answers = run_sync(table.dispatch("point", None))

        self.assertEqual(seen, ["after"], "one extension cannot break the round")
        self.assertEqual(answers, [None], "the failed handler contributes no value")
        failed = [r for r in records if r.getMessage() == "ext.dispatch.failed"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0].data["hook"], "point")
        self.assertEqual(failed[0].data["error"], "boom")

    def test_a_refusal_ends_the_round_and_reaches_the_caller(self) -> None:
        seen: list[str] = []
        table = Hooks()

        async def refuse(event) -> None:
            raise HookRejected(409, "already claimed")

        table.add("point", refuse)
        table.add("point", lambda event: seen.append("after"))

        with self.assertRaises(HookRejected) as caught:
            run_sync(table.dispatch("point", None))
        self.assertEqual(caught.exception.code, 409)
        self.assertEqual(caught.exception.message, "already claimed")
        self.assertEqual(seen, [], "a refusal is an answer, not an accident")

    def test_propagate_is_the_caller_saying_it_maps_this_itself(self) -> None:
        table = Hooks()
        table.add("point", lambda event: (_ for _ in ()).throw(LookupError("missing")))

        with self.assertRaises(LookupError):
            run_sync(table.dispatch("point", None, propagate=(LookupError,)))


class Exclusivity(unittest.TestCase):
    def test_the_first_registration_declares_it(self) -> None:
        table = Hooks()
        table.add("point", lambda event: "only", exclusive=True)

        with self.assertRaises(RuntimeError) as caught:
            table.add("point", lambda event: "second")
        self.assertIn("point", str(caught.exception))
        self.assertIn("exclusive", str(caught.exception))

    def test_an_ordinary_point_cannot_turn_exclusive_later(self) -> None:
        table = Hooks()
        table.add("point", lambda event: "one")

        with self.assertRaises(RuntimeError):
            table.add("point", lambda event: "two", exclusive=True, ext="second")

    def test_the_first_handler_is_still_the_only_one(self) -> None:
        table = Hooks()
        first = table.add("point", lambda event: "only", exclusive=True)

        self.assertIs(table.hook("point"), first)
        self.assertEqual(len(table.handlers("point")), 1)


class TheTable(unittest.TestCase):
    def test_two_tables_share_nothing(self) -> None:
        one, two = Hooks(), Hooks()
        one.add("point", lambda event: "one")

        self.assertIn("point", one)
        self.assertNotIn("point", two)
        self.assertEqual(run_sync(two.dispatch("point", None)), [])

    def test_an_empty_point_is_empty_and_silent(self) -> None:
        with recorded() as records:
            self.assertEqual(run_sync(Hooks().dispatch("nothing", None)), [])

        self.assertEqual([r for r in records if r.getMessage().startswith("ext.")], [])

    def test_names_and_repr(self) -> None:
        table = Hooks()
        table.add("b.point", lambda event: None)
        table.add("a.point", lambda event: None)

        self.assertEqual(table.names(), ["a.point", "b.point"])
        self.assertIn("a.point", repr(table))

    def test_a_non_callable_is_refused(self) -> None:
        with self.assertRaises(TypeError):
            Hooks().add("point", cast(Any, "not a function"))


class TheBridge(unittest.TestCase):
    def test_on_the_loop_thread_it_refuses(self) -> None:
        table = a_table(lambda event: "x")

        async def attempt() -> None:
            with self.assertRaises(RuntimeError):
                table.dispatch_blocking("point", None)

        run_sync(attempt())

    def test_before_any_dispatch_there_is_no_loop_to_use(self) -> None:
        table = a_table(lambda event: "x")

        with recorded() as records:
            self.assertEqual(table.dispatch_blocking("point", None), [])

        self.assertEqual(records[-1].data["error"], "no loop captured yet")

    def test_a_worker_thread_reaches_the_loop(self) -> None:
        table = a_table(lambda event: "answered")
        loop = background_loop()
        try:
            # The first dispatch is what captures the loop; a worker thread can only use it after.
            asyncio.run_coroutine_threadsafe(table.dispatch("point", None), loop).result(5)
            self.assertEqual(table.dispatch_blocking("point", None, timeout=5), ["answered"])
        finally:
            stop(loop)

    def test_a_refusal_travels_back_to_the_worker(self) -> None:
        table = a_table(lambda event: (_ for _ in ()).throw(HookRejected(403, "no")))
        loop = background_loop()
        try:
            with self.assertRaises(HookRejected) as caught:
                asyncio.run_coroutine_threadsafe(table.dispatch("point", None), loop).result(5)
            self.assertEqual(caught.exception.code, 403)
        finally:
            stop(loop)


class TheRecord(unittest.TestCase):
    def test_one_record_per_round_with_a_line_per_handler(self) -> None:
        table = a_table(lambda event: "a", lambda event: "b")

        with recorded() as records:
            run_sync(table.dispatch("point", None))

        rounds = [r for r in records if r.getMessage() == "ext.dispatch"]
        self.assertEqual(len(rounds), 1, "one round, one record")
        self.assertEqual([entry["ext"] for entry in rounds[0].data["handlers"]], ["app", "app"])
        self.assertIn("duration_ms", rounds[0].data)

    def test_the_extension_name_is_the_one_that_registered(self) -> None:
        class AnEvent:
            path = "/skills"
            body = {"long": "…"}

        async def handler(event) -> str:
            return "ok"

        table = Hooks()
        table.add("point", handler, ext="skills", log_fields=("path", "body"), log_result=True)

        with recorded() as records:
            run_sync(table.dispatch("point", AnEvent()))

        entry = [r for r in records if r.getMessage() == "ext.dispatch"][0].data["handlers"][0]
        self.assertEqual(entry["ext"], "skills")
        self.assertEqual(entry["path"], "/skills")
        self.assertEqual(entry["result"], "ok")


class HandlerKinds(unittest.TestCase):
    def test_a_plain_function_runs_off_the_loop(self) -> None:
        table = a_table(lambda event: threading.current_thread().name)

        self.assertNotEqual(
            run_sync(table.dispatch("point", None)),
            [threading.main_thread().name],
            "a plain handler must not run on the loop's own thread",
        )

    def test_an_async_handler_is_awaited(self) -> None:
        async def handler(event) -> str:
            await asyncio.sleep(0)
            return "awaited"

        table = a_table(handler)

        self.assertEqual(run_sync(table.dispatch("point", None)), ["awaited"])

    def test_a_plain_function_that_returns_an_awaitable_is_awaited_too(self) -> None:
        def handler(event):
            async def later() -> str:
                return "later"

            return later()

        self.assertEqual(run_sync(a_table(handler).dispatch("point", None)), ["later"])


class DispatchFirst(unittest.TestCase):
    def test_it_stops_at_the_first_answer(self) -> None:
        seen: list[str] = []
        table = Hooks()
        table.add("point", lambda event: seen.append("asks") or None)
        table.add("point", lambda event: seen.append("wins") or "claimed")
        table.add("point", lambda event: seen.append("never") or "other")

        self.assertEqual(run_sync(table.dispatch_first("point", None)), "claimed")
        self.assertEqual(seen, ["asks", "wins"], "after a winner, nobody else is asked")

    def test_a_broken_candidate_does_not_stop_the_search(self) -> None:
        table = Hooks()
        table.add("point", lambda event: (_ for _ in ()).throw(RuntimeError("broken")))
        table.add("point", lambda event: "claimed")

        self.assertEqual(run_sync(table.dispatch_first("point", None)), "claimed")

    def test_no_answer_is_none(self) -> None:
        self.assertIsNone(run_sync(a_table(lambda event: None).dispatch_first("point", None)))


class TheAppsSeams(unittest.TestCase):
    """reflux's own points are names in the same table — and exclusive, because they replace a default."""

    def test_a_second_shell_is_a_registration_error(self) -> None:
        app = create_app()
        app.hooks.shell()(lambda ctx: None)

        with self.assertRaises(RuntimeError) as caught:
            app.hooks.shell()(lambda ctx: None)
        self.assertIn("reflux.shell", str(caught.exception))

    def test_a_second_login_is_a_registration_error(self) -> None:
        app = create_app()
        app.hooks.login()(lambda ctx, credentials, mode: (False, "no"))

        with self.assertRaises(RuntimeError) as caught:
            app.hooks.login()(lambda ctx, credentials, mode: (False, "no"))
        self.assertIn("reflux.login", str(caught.exception))

    def test_a_seam_is_read_back_by_its_short_name(self) -> None:
        app = create_app()

        def shell(ctx):
            return None

        app.hooks.shell()(shell)

        self.assertIs(app.hook("shell"), shell)
        self.assertIs(app.hooks.hook("reflux.shell"), shell)

    def test_the_table_is_where_the_inspect_answer_reads_the_seams(self) -> None:
        app = create_app()
        app.hooks.shell()(lambda ctx: None)

        self.assertIn("reflux.shell", app.describe()["seams"])


if __name__ == "__main__":
    unittest.main()