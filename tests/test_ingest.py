"""The ingest boundary: closure, the frame's own shape, and the two doors that call it.

Table-driven on purpose — every refusal class is exercised once with the reason it must produce,
because the point of this layer is that nothing about a bad frame is left to the renderer's
one-line `warn`. A legal frame must pass through *unchanged*: the boundary refuses, it never edits.

The shapes here are the renderer's `content` crate (each action's field set) and accrete's node
vocabulary (read off the generated models, never retyped in this file).
"""

from __future__ import annotations

import json
import time
import unittest
from typing import Any

from reflux import ingest, wire
from reflux.application import App, Device
from tests.fakes import run_sync
from reflux.ingest import Refused
from reflux.sdk import h
from reflux.slots import Slot
from reflux.sdk._parse import dump
from reflux.protocol import MAX_OPS_PER_FRAME


def frame(*ops: dict) -> list[dict]:
    """One turn: the operations, in order — a frame carries no envelope."""
    return list(ops)


def hand(action: str, node: Any, **rest: Any) -> dict:
    """One op written out by hand — the frame a producer bypassing the SDK would build.

    Its nodes are hand-written too: `wire`'s builders would refuse a bad one at construction time
    (that is the *first* fence), so going around them is the only way to reach this one.
    """
    return {"action": action, "slot": "", "data": node, **rest}


def refused(case: unittest.TestCase, bad: Any, expects: str) -> None:
    """The frame is refused whole, and the reason names the defect."""
    with case.assertRaises(Refused) as caught:
        ingest.check_frame(bad)
    case.assertIn(expects, str(caught.exception))


class TestTheFrame(unittest.TestCase):
    def test_a_legal_frame_passes_untouched(self) -> None:
        good = frame(
            wire.tmpl("t1", '{"type":"text"}'),
            wire.create(h.frame(h.text("hi", id="a"), h.tiles(slot={'value': Slot("rows")}))),
            wire.append("rows", h.text("row", id="r1")),
            # A batch is one op, and a `set` with no payload is the empty form (fluxen ADR 0067).
            wire.append("rows", [h.text("two", id="r2"), h.text("three", id="r3")]),
            wire.set("notice"),
            # Op templates: a registration whose body is an action, and a frame-level `stamp`
            # carrying one parameter map or a batch of them (fluxen ADR 0037, amended).
            wire.tmpl(
                "op1",
                {"action": "set", "slot": "$slot", "data": {"type": "text", "slot": {"value": {"default": "$p"}}}},
                params=["slot", "p"],
            ),
            wire.stamp("op1", {"slot": "a", "p": "1"}),
            wire.stamp("op1", [{"slot": "a", "p": "1"}, {"slot": "b", "p": "2"}]),
            wire.stamp(
                "op1",
                {"slot": "c", "p": "3"},
                schema={"struct": [{"name": "slot", "type": "str"}, {"name": "p", "type": "str"}]},
            ),
        )
        ingest.check_frame(good)  # returns: nothing to report
        self.assertIsInstance(good, list)

    def test_an_envelope_is_refused_and_named(self) -> None:
        # The envelope is the host's (fluxen ADR 0021 decision 6): a frame here is the action list.
        # Both the retired `Message` and the shell's `ops` dialect land in the same refusal, which
        # says which one it saw — "expected a list" alone sends the reader after the wrong bug.
        refused(self, {"ev": "draw", "sender": "s-1", "content": []}, "frame is an envelope")
        refused(self, {"ev": "draw", "ops": [wire.empty()]}, "frame is an envelope")
        refused(self, {"op": "create", "root": {}}, "frame is an object")

    def test_the_frame_shape(self) -> None:
        cases = [
            ("not a list", {"a": 1}, "frame is an object"),
            ("a string", "frame", "frame is str"),
            ("no operations", [], "frame is empty"),
            (
                "over the cap",
                [wire.empty()] * (MAX_OPS_PER_FRAME + 1),
                f"the cap is {MAX_OPS_PER_FRAME}",
            ),
            ("not an op", ["create"], "frame[0]: an operation is an object"),
            ("an unknown action", [{"action": "jiggle"}], "frame[0]: 'jiggle' is not one of the actions the wire carries"),
        ]
        for label, bad, expects in cases:
            with self.subTest(label):
                refused(self, bad, expects)

    def test_an_unknown_action(self) -> None:
        refused(self, frame({"action": "jiggle"}), "'jiggle' is not one of the actions the wire carries")
        refused(self, frame({"op": "create", "root": {}}), "is not one of the actions the wire carries")

    def test_each_actions_field_set(self) -> None:
        node = dump(h.text("x"))
        cases = [
            ("create grows a field", {"action": "create", "slot": "", "data": node, "root": 1}, "'root'"),
            ("set needs its slot", {"action": "set", "data": node}, "'slot' is required"),
            ("append's position is an int", {"action": "append", "slot": "rows", "data": node, "position": "0"}, "position is '0'"),
            ("remove needs an id", {"action": "remove", "slot": "rows"}, "'id' is required"),
            ("move needs its place", {"action": "move", "slot": "rows", "id": "r"}, "'position' is required"),
            ("move's position is an int", {"action": "move", "slot": "rows", "id": "r", "position": "0"}, "position is '0'"),
            ("patch's pointer", {"action": "patch", "slot": "", "path": "a/b", "op": "replace", "value": 1}, "not a JSON Pointer"),
            ("patch's op", {"action": "patch", "slot": "", "path": "", "op": "insert", "value": 1}, '"replace" or "append"'),
            ("patch needs a value", {"action": "patch", "slot": "", "path": "", "op": "replace"}, "'value' is required"),
            ("tmpl's body", {"action": "tmpl", "name": "t", "data": 1}, "not a node or a list"),
            ("tmpl's params", {"action": "tmpl", "name": "t", "params": "label", "data": {}}, "not a list of names"),
            ("tmpl's body text", {"action": "tmpl", "name": "t", "data": "{nope"}, "data is not JSON"),
            ("stamp's name", {"action": "stamp", "name": "", "data": {}}, "'' is not a non-empty string"),
            ("stamp's data", {"action": "stamp", "name": "t", "data": 1}, "not a parameter map or a list"),
            ("stamp's batch item", {"action": "stamp", "name": "t", "data": [{"a": 1}, 2]}, "data[1] is int, not a parameter map"),
            ("stamp needs data", {"action": "stamp", "name": "t"}, "'data' is required"),
            (
                "stamp's ragged batch",
                {"action": "stamp", "name": "t", "data": [{"a": 1}, {"b": 2}]},
                "data[1] names ['b'], not the same fields as data[0] (['a'])",
            ),
            (
                "stamp's schema",
                {"action": "stamp", "name": "t", "schema": "str", "data": {}},
                "schema is str, not a descriptor object",
            ),
            ("empty carries nothing", {"action": "empty", "data": 1}, "'data' is not a field"),
        ]
        for label, op, expects in cases:
            with self.subTest(label):
                refused(self, frame(op), expects)


class TestTheNode(unittest.TestCase):
    def test_an_unknown_type(self) -> None:
        refused(self, frame(hand("create", {"type": "widget"})), "'widget' is not one of the wire's types")
        refused(self, frame(hand("create", {"id": "x"})), "no `type` tag")

    def test_an_unknown_field(self) -> None:
        refused(self, frame(hand("create", {"type": "text", "name": "x"})), "'name' is not a field of 'text'")

    def test_class_is_an_open_list_and_style_is_hidden(self) -> None:
        # Class names are the CSS vocabulary; the boundary checks the shape (a list of strings),
        # not membership in a profile table. Inline style is host-owned and refused everywhere.
        ingest.check_frame(frame(hand("create", {"type": "text", "attrs": {"class": ["x"]}})))
        ingest.check_frame(frame(hand("create", {"type": "text", "attrs": {"class": ["rx-heading-1", "rx-custom"]}})))
        refused(
            self,
            frame(hand("create", {"type": "text", "attrs": {"class": "rx-muted"}})),
            "class must be a list of class names",
        )
        refused(
            self,
            frame(hand("create", {"type": "frame", "attrs": {"style": {"padding": "2px"}}})),
            "style is host-owned; use classes",
        )
        refused(
            self,
            frame(hand("create", {"type": "text", "attrs": {"format": "x", "nope": 1}})),
            "'nope' is not an attribute",
        )
        # `selector` is *not* hidden: an entry names its fields with it (ADR 0031 §4), so a grid
        # written by hand passes the same boundary the builders go through.
        ingest.check_frame(frame(hand("create", {"type": "entry", "children": [
            {"type": "text", "attrs": {"role": "name"}, "slot": {"value": {"default": "a"}}},
        ]})))
        ingest.check_frame(frame(hand("create", {"type": "frame", "attrs": {"class": ["primary", "is-border"]}})))

    def test_a_leaked_python_spelling_is_refused(self) -> None:
        # `class_` is the model's name for the wire's `class`; the renderer's serde would drop it.
        refused(self, frame(hand("create", {"type": "text", "attrs": {"class_": ["x"]}})), "'class_' is not an attribute")

    def test_the_value_map_is_closed(self) -> None:
        # A value's shape follows its direction (ADR 0039/0117): a read is a `SlotBind` (name,
        # scope, path, default), a write a `DestBind` (name, scope, merge), so the other direction's keys are
        # refused — and the reason names the key and the set it missed.
        refused(
            self,
            frame(hand("create", {"type": "text", "slot": {"value": {"kind": "elsewhere"}}})),
            "'kind' is not a field of a slotbind (default/name/path/scope)",
        )
        refused(
            self,
            frame(hand("create", {"type": "loom", "dest": {"value": {"name": "s", "payload": ["a"]}}})),
            "'payload' is not a field of a destbind",
        )
        # The two directions do not borrow each other's words: a write has no `slot` and a read has
        # no `dest`, which is the whole point of splitting the one `Bind` (ADR 0039).
        refused(
            self,
            frame(hand("create", {"type": "loom", "dest": {"value": {"slot": "s"}}})),
            "'slot' is not a field of a destbind (merge/name/scope)",
        )
        refused(
            self,
            frame(hand("create", {"type": "text", "slot": {"value": {"dest": "s"}}})),
            "'dest' is not a field of a slotbind (default/name/path/scope)",
        )
        # The retired `bind` map is not a field of any node either: a producer speaking the old
        # dialect is refused where it starts, not silently dropped by the renderer's serde.
        refused(
            self,
            frame(hand("create", {"type": "text", "bind": {"value": {"default": "x"}}})),
            "'bind' is not a field of 'text'",
        )

    def test_the_class_list_is_open_but_shaped(self) -> None:
        # Class names are traits from the stylesheet, not a profile allowlist: any name is inert
        # if the sheet has no rule, and combinations compose across presets.
        ingest.check_frame(frame(hand("create", {"type": "text", "attrs": {"class": ["rx-custom"]}})))
        ingest.check_frame(frame(hand("create", {"type": "image", "attrs": {"class": ["rx-card"]}})))
        refused(
            self,
            frame(hand("create", {"type": "text", "attrs": {"class": "rx-muted"}})),
            "class must be a list of class names",
        )
        refused(
            self,
            frame(hand("create", {"type": "image", "attrs": {"class": [1]}})),
            "class must be a list of class names",
        )

    def test_a_free_form_bag_takes_keys_no_one_declared(self) -> None:
        # `addon`'s attrs is a bag (fluxen ADR 0059): the host applies each member to the placeholder
        # and the core interprets none, so the boundary closes the node's FIELDS but not the bag's
        # members. A frame's attrs stay closed — the two are not the same rule.
        ingest.check_frame(
            frame(
                hand(
                    "create",
                    {
                        "type": "addon",
                        "url": "/module.js",
                        "attrs": {"class": "rx-demo-fill", "data-mode": "x"},
                    },
                )
            )
        )
        refused(
            self,
            frame(hand("create", {"type": "addon", "url": "/module.js", "attrs": {"style": "height: 200px"}})),
            "style is host-owned; use classes",
        )
        refused(
            self,
            frame(hand("create", {"type": "frame", "attrs": {"data-mode": "x"}})),
            "'data-mode' is not an attribute of 'frame'",
        )

    def test_value_domains_are_pydantics(self) -> None:
        refused(self, frame(hand("create", {"type": "input", "id": 7})), "frame[0] (create).data")
        refused(self, frame(hand("create", {"type": "input", "kind": "nope"})), "frame[0] (create).data")

    def test_a_defect_deep_in_the_tree_names_its_path(self) -> None:
        bad = {"type": "frame", "children": [{"type": "text", "slot": {"value": {"default": "x"}}}, {"type": "nope"}]}
        with self.assertRaises(Refused) as caught:
            ingest.check_frame(frame(hand("create", bad)))
        self.assertIn("children[1]", str(caught.exception))

    def test_the_substitution_node_is_legal_on_the_wire(self) -> None:
        # `stamp` is what `tmpl` expands; a builder exists now, and a producer may still hand-place
        # a frame built from it.
        ingest.check_frame(frame(hand("create", {"type": "stamp", "name": "t1", "data": {"label": "x"}})))

    def test_every_node_of_the_turn_is_checked(self) -> None:
        ops = [
            {"action": "set", "slot": "echo", "data": dump(h.text("x"))},
            {"action": "append", "slot": "rows", "data": {"type": "nope"}},
        ]
        refused(self, frame(*ops), "frame[1] (append).data")


class TestRowIdentity(unittest.TestCase):
    def test_two_appends_of_one_id_in_one_frame(self) -> None:
        refused(
            self,
            frame(wire.append("rows", h.text("a", id="r")), wire.append("rows", h.text("b", id="r"))),
            "row id 'r' appears twice in one frame",
        )

    def test_different_slots_or_different_ids_are_fine(self) -> None:
        ingest.check_frame(frame(wire.append("left", h.text("a", id="r")), wire.append("right", h.text("b", id="r"))))
        ingest.check_frame(frame(wire.append("rows", h.text("a", id="r1")), wire.append("rows", h.text("b", id="r2"))))

    def test_rows_without_identity_may_repeat(self) -> None:
        ingest.check_frame(frame(wire.append("rows", h.text("a")), wire.append("rows", h.text("b"))))

    def test_a_batch_of_rows_is_judged_as_one_payload(self) -> None:
        # The renderer keys a list across its rows, so a batch carrying one id twice is refused —
        # and a `set` writes the whole table, so its ids only have to be unique inside that payload
        # (fluxen ADR 0067). The builders refuse these too (test_wire); this is the same fence on
        # the server side, for a frame that was written by hand or came from another producer.
        row = lambda name: dump(h.text(name, id="r"))
        refused(
            self,
            frame({"action": "append", "slot": "rows", "data": [row("a"), row("b")]}),
            "row id 'r' appears twice in one payload",
        )
        refused(
            self,
            frame({"action": "set", "slot": "rows", "data": [row("a"), row("b")]}),
            "row id 'r' appears twice in one payload",
        )
        # Across two ops on one slot an append still may not repeat an id in the same frame…
        refused(
            self,
            frame(
                {"action": "append", "slot": "rows", "data": row("a")},
                {"action": "append", "slot": "rows", "data": [row("b")]},
            ),
            "row id 'r' appears twice in one frame",
        )
        # …while a `set` replaces the table, so a second one starts counting again.
        ingest.check_frame(
            frame(
                {"action": "set", "slot": "rows", "data": row("a")},
                {"action": "set", "slot": "rows", "data": [row("b")]},
            )
        )

    def test_a_move_names_its_row_and_always_says_where(self) -> None:
        ingest.check_frame(frame(wire.move("rows", "r1", -1)))
        # `0` (the end) is written too: for `move` it is one of several places a row can be sent,
        # not the absence of an opinion (fluxen ADR 0005).
        self.assertEqual(wire.move("rows", "r1", 0)["position"], 0)
        # A row is named by its id: no id, no move — the same boundary `remove` draws.
        with self.assertRaises(ValueError):
            wire.move("rows", "", 0)
        # And a place is not optional: the renderer's `MoveOp` has no default for it.
        refused(
            self,
            frame({"action": "move", "slot": "rows", "id": "r1"}),
            "'position' is required",
        )
        # The row's own fields are the address's, not a node's: `data` is not a move's word.
        refused(
            self,
            frame({"action": "move", "slot": "rows", "id": "r1", "position": 0, "data": {}}),
            "'data' is not a field of this action",
        )


class TestTheUplink(unittest.TestCase):
    def test_a_legal_uplink(self) -> None:
        ingest.check_uplink({"dest": "name.change", "data": {"value": "x"}})
        ingest.check_uplink({"dest": "name.change", "id": "input-1", "data": {}})

    def test_its_failures(self) -> None:
        cases = [
            ("not an object", "x", "frame is str"),
            ("an unknown key", {"dest": "e", "data": 1, "path": "/a"}, "uplink: 'path'"),
            ("no dest", {"data": 1}, "dest is None"),
            ("an empty dest", {"dest": "", "data": 1}, "dest is ''"),
            ("a non-string id", {"dest": "e", "id": 3, "data": 1}, "id is 3"),
            ("an empty id", {"dest": "e", "id": "", "data": 1}, "id is ''"),
            ("no data", {"dest": "e"}, "data is missing"),
        ]
        for label, bad, expects in cases:
            with self.subTest(label):
                with self.assertRaises(Refused) as caught:
                    ingest.check_uplink(bad)
                self.assertIn(expects, str(caught.exception))


class ScriptedChannel:
    """A connection that delivers the frames it was given, then closes."""

    def __init__(self, *messages: dict) -> None:
        self.messages = [json.dumps(m) for m in messages]
        self.last_seen = time.monotonic()
        self.frames: list[dict] = []
        self.closed_with: int | None = None
        self.aborted = False

    def __aiter__(self) -> "ScriptedChannel":
        self._script = iter(self.messages)
        return self

    async def __anext__(self) -> str:
        try:
            return next(self._script)
        except StopIteration:
            raise StopAsyncIteration from None

    async def send(self, text: str) -> None:
        self.frames.append(json.loads(text))

    async def ping(self, payload: bytes = b"") -> None:
        pass

    async def close(self, code: int = 1000) -> None:
        self.closed_with = code

    def abort(self) -> None:
        self.aborted = True


class TestTheOutboundDoor(unittest.TestCase):
    """`Device.send` is the one door every outbound frame passes."""

    def make(self) -> Device:
        self.stats = {"refused": 0, "shed": 0}
        self.log: list[str] = []
        return Device(
            "s-1",
            channel=ScriptedChannel(),
            record=lambda *a: None,
            stats=self.stats,
            note=self.log.append,
        )

    def test_a_bad_frame_never_queues_and_is_counted_with_its_device(self) -> None:
        device = self.make()
        device.send(frame({"action": "jiggle"}))
        self.assertEqual(device.outbox, [])
        self.assertEqual(device.sent, 0)
        self.assertEqual(self.stats["refused"], 1)
        self.assertTrue(any("s-1" in line and "not one of the actions the wire carries" in line for line in self.log), self.log)

    def test_a_good_frame_queues(self) -> None:
        device = self.make()
        good = frame(wire.create(h.text("x")))
        device.send(good)
        self.assertEqual(device.outbox, [good])
        self.assertEqual(self.stats["refused"], 0)


class TestTheInboundDoor(unittest.TestCase):
    """`App.handle` refuses before the registry can see the frame, and the device lives on."""

    def test_a_hand_written_bad_uplink_is_refused_and_the_device_survives(self) -> None:
        app = App()
        seen: list[dict] = []

        @app.dests.register("gate.ok")
        def ok(ctx, received):
            seen.append(received)
            ctx.send(frame(wire.create(h.text("ok"))))

        channel = ScriptedChannel(
            {"dest": "gate.ok", "data": {"n": 1}, "extra": "hand written"},  # refused: unknown key
            {"dest": "gate.ok", "id": 7, "data": {}},                     # refused: id is not a string
            {"dest": "gate.ok", "data": {"n": 2}},                        # dispatched
        )
        run_sync(app.handle(channel))  # returns when the scripted connection ends

        self.assertEqual(len(seen), 1, seen)
        self.assertEqual(seen[0]["data"], {"n": 2})
        self.assertEqual(app.stats["refused"], 2)
        self.assertEqual(app.stats["issued"], 1)
        self.assertEqual(app.stats["reclaimed"], 1)
        self.assertTrue(any("refused uplink" in line and "extra" in line for line in app.dests.log), app.dests.log)
        app.stop()


if __name__ == "__main__":
    unittest.main()