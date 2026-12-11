"""The log surface: one shape, two channels, and one place that configures them.

What is asserted here is what ADR 0008 §2.5 decided: a record is an event name plus fields; the
console channel is coloured text and the JSON channel is structlog's renderer; a sink receives the
same dictionary; and configuring again replaces the channels instead of stacking a second copy of
each — which is the failure that makes a deployment's logs twice as long as they should be.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import unittest
from unittest import mock

from reflux import logs

LINE = re.compile(r"^\d\d:\d\d:\d\d info\s+page\.draw  path=/ duration_ms=1\.5$")


class Configured(unittest.TestCase):
    """Every case starts from a known state and leaves silence behind."""

    def setUp(self) -> None:
        logs.configure(console=False)

    def tearDown(self) -> None:
        logs.configure(console=False)


class Console(Configured):
    def test_a_line_is_time_level_event_then_fields(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console={"stream": buffer, "colors": False})

        logs.event("page.draw", path="/", duration_ms=1.5)

        self.assertRegex(buffer.getvalue().strip(), LINE)

    def test_colours_are_off_for_a_stream_that_is_not_a_terminal(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console={"stream": buffer})

        logs.event("page.draw", path="/")

        self.assertNotIn("\x1b[", buffer.getvalue())

    def test_colours_can_be_forced(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console={"stream": buffer, "colors": True})

        logs.event("page.draw", path="/")

        self.assertIn("\x1b[", buffer.getvalue())

    def test_no_color_wins_over_a_terminal(self) -> None:
        class Tty(io.StringIO):
            def isatty(self) -> bool:
                return True

        buffer = Tty()
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            # Read when the channel is made, not per line: the environment is a startup fact.
            logs.configure("info", console={"stream": buffer})
            logs.event("page.draw", path="/")

        self.assertNotIn("\x1b[", buffer.getvalue())

    def test_a_value_with_a_newline_stays_on_one_line(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console={"stream": buffer, "colors": False})

        logs.event("page.draw", note="two\nlines")

        self.assertEqual(len(buffer.getvalue().strip().splitlines()), 1)

    def test_the_level_filters_the_channel(self) -> None:
        buffer = io.StringIO()
        logs.configure("warning", console={"stream": buffer, "colors": False})

        logs.event("page.draw", path="/")
        logs.event("app.start", level="warning")

        lines = buffer.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("app.start", lines[0])


class Json(Configured):
    def test_one_object_per_record_with_event_level_fields_and_time(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console=False, json={"stream": buffer})

        logs.event("ext.dispatch", hook="reflux.shell", duration_ms=2.5)

        record = json.loads(buffer.getvalue().strip())
        self.assertEqual(record["event"], "ext.dispatch")
        self.assertEqual(record["level"], "info")
        self.assertEqual(record["hook"], "reflux.shell")
        self.assertEqual(record["duration_ms"], 2.5)
        self.assertIn("timestamp", record)

    def test_non_ascii_is_written_as_itself(self) -> None:
        buffer = io.StringIO()
        logs.configure("info", console=False, json={"stream": buffer})

        logs.event("page.draw", title="设置")

        self.assertIn("设置", buffer.getvalue())

    def test_both_channels_read_the_same_record(self) -> None:
        console, structured = io.StringIO(), io.StringIO()
        logs.configure("info", console={"stream": console, "colors": False}, json={"stream": structured})

        logs.event("page.draw", path="/skills")

        self.assertIn("path=/skills", console.getvalue())
        self.assertEqual(json.loads(structured.getvalue())["path"], "/skills")

    def test_a_level_can_differ_per_channel(self) -> None:
        console, structured = io.StringIO(), io.StringIO()
        logs.configure(
            "debug",
            console={"stream": console, "colors": False, "level": "warning"},
            json={"stream": structured, "level": "debug"},
        )

        logs.event("page.draw", level="debug")

        self.assertEqual(console.getvalue(), "")
        self.assertIn("page.draw", structured.getvalue())

    def test_a_json_channel_needs_a_path_or_a_stream(self) -> None:
        with self.assertRaises(TypeError):
            logs.configure(console=False, json={"level": "info"})


class Sink(Configured):
    def test_a_sink_receives_the_shaped_dictionary(self) -> None:
        seen: list[dict] = []
        logs.configure("info", console=False, sink=seen.append)

        logs.event("ext.loaded", extension="skills", load_ms=12.5)

        self.assertEqual(seen[0]["event"], "ext.loaded")
        self.assertEqual(seen[0]["extension"], "skills")
        self.assertIn("timestamp", seen[0])

    def test_a_broken_sink_does_not_take_the_caller_down(self) -> None:
        attempts: list[str] = []

        def broken(record: dict) -> None:
            attempts.append(record["event"])
            raise RuntimeError("backend down")

        logs.configure("info", console=False, sink=broken)

        with mock.patch.object(logs._Sink, "handleError") as handled:
            logs.event("page.draw")

        self.assertEqual(attempts, ["page.draw"], "the sink was asked")
        handled.assert_called_once()  # the failure was reported the logging way, not raised


class Sections(Configured):
    def test_a_section_configures_the_same_way(self) -> None:
        buffer = io.StringIO()
        logs.configure_from({"level": "info", "console": {"stream": buffer, "colors": False}})

        logs.event("page.draw", path="/")

        self.assertIn("page.draw", buffer.getvalue())

    def test_an_unknown_key_is_refused(self) -> None:
        with self.assertRaises(TypeError) as caught:
            logs.configure_from({"console": False, "colour": True})
        self.assertIn("colour", str(caught.exception))

    def test_none_means_the_default_configuration(self) -> None:
        logs.configure_from(None)  # console on, at info, to stdout: does not raise
        self.assertTrue(any(getattr(h, "_reflux", False) for h in logs.logger.handlers))


class Reconciling(Configured):
    def test_configuring_again_replaces_instead_of_stacking(self) -> None:
        first, second = io.StringIO(), io.StringIO()
        logs.configure("info", console={"stream": first, "colors": False})
        logs.configure("info", console={"stream": second, "colors": False})

        logs.event("page.draw", path="/")

        self.assertEqual(first.getvalue(), "", "the old channel is gone, not beside the new one")
        self.assertIn("page.draw", second.getvalue())

    def test_no_channel_is_silence_not_a_fallthrough(self) -> None:
        logs.configure(console=False)

        self.assertEqual(
            [h for h in logs.logger.handlers if not isinstance(h, logging.NullHandler)],
            [],
            "silence on purpose: a NullHandler keeps the root logger out of it",
        )