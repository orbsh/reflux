"""The outbound frame layer speaks accrete's eight actions, verbatim.

The shapes asserted here are copied from the renderer's `content` crate (`SetOp`, `AppendOp`,
`MoveOp`, `RemoveOp`, `PatchOp`, `InfluxTmpl`, and the `Content` tag): a shape that drifts from that
file is a frame the renderer refuses whole, so this table is a contract, not a sample. The refusals
matter just as much — a producer's bad pointer or out-of-type position has to fail on this side, and
so does two rows of one id in one batch.
"""

from __future__ import annotations

import unittest

from pydantic import ValidationError

from reflux import wire
from reflux.sdk import h
from reflux.sdk._parse import dump, parse


class TestShapes(unittest.TestCase):
    def test_create_carries_the_empty_event_and_the_node(self) -> None:
        node = h.text("hi")
        self.assertEqual(
            wire.create(node),
            {"action": "create", "slot": "", "data": dump(node)},
        )

    def test_set_replaces_a_named_slot(self) -> None:
        node = h.text("hi")
        self.assertEqual(
            wire.set("echo", node),
            {"action": "set", "slot": "echo", "data": dump(node)},
        )

    def test_append_leaves_the_default_position_off_the_wire(self) -> None:
        op = wire.append("rows", h.text("a"))
        self.assertEqual(op["action"], "append")
        self.assertEqual(op["slot"], "rows")
        self.assertNotIn("position", op, "position 0 is the default — writing it is noise")

    def test_append_carries_a_real_position(self) -> None:
        self.assertEqual(wire.append("rows", h.text("a"), position=1)["position"], 1)
        self.assertEqual(wire.append("rows", h.text("a"), position=-1)["position"], -1)

    def test_remove_is_by_identity(self) -> None:
        self.assertEqual(
            wire.remove("rows", "row-2"),
            {"action": "remove", "slot": "rows", "id": "row-2"},
        )

    def test_set_writes_a_slot_whole(self) -> None:
        # One node goes to a data slot, a list to a list slot's rows, and `[]` is the clear
        # (fluxen ADR 0067): the shape picks the meaning, the verb never changes.
        self.assertEqual(wire.set("rows", []), {"action": "set", "slot": "rows", "data": []})
        rows = [h.text("a", id="r1"), h.text("b", id="r2")]
        self.assertEqual(
            wire.set("rows", rows),
            {"action": "set", "slot": "rows", "data": [dump(rows[0]), dump(rows[1])]},
        )

    def test_set_with_no_data_ends_the_name(self) -> None:
        # The empty form replaced `drop` (fluxen ADR 0058 → 0067): no `data` key at all, so a
        # container's `children` draw again. `None` is the same thing, spelled by hand.
        self.assertEqual(wire.set("rows"), {"action": "set", "slot": "rows"})
        self.assertEqual(wire.set("rows", None), {"action": "set", "slot": "rows"})

    def test_append_takes_a_batch(self) -> None:
        rows = [h.text("a", id="r1"), h.text("b", id="r2")]
        op = wire.append("rows", rows, position=-1)
        self.assertEqual(op["data"], [dump(rows[0]), dump(rows[1])])
        self.assertEqual(op["position"], -1, "one landing spot for the whole batch")
        self.assertEqual(wire.append("rows", [])["data"], [], "nothing batched is nothing added")

    def test_a_batch_refuses_two_rows_of_one_id(self) -> None:
        with self.assertRaises(ValueError) as caught:
            wire.append("rows", [h.text("a", id="r"), h.text("b", id="r")])
        self.assertIn("appears twice in one tree", str(caught.exception))

    def test_patch_defaults_to_replace(self) -> None:
        op = wire.patch("echo", "/slot/value/default", "x")
        self.assertEqual(op["action"], "patch")
        self.assertEqual(op["slot"], "echo")
        self.assertEqual(op["path"], "/slot/value/default")
        self.assertEqual(op["op"], "replace")
        self.assertNotIn("id", op)

    def test_patch_addresses_the_layout_root_with_an_empty_slot(self) -> None:
        self.assertEqual(wire.patch("", "/children/0", {})["slot"], "")

    def test_patch_append_extends_a_string(self) -> None:
        self.assertEqual(wire.patch("echo", "/slot/value/default", "!", op="append")["op"], "append")

    def test_patch_can_address_a_row(self) -> None:
        self.assertEqual(wire.patch("rows", "/slot/value/default", "x", id="row-2")["id"], "row-2")

    def test_tmpl_carries_the_tree_and_its_params(self) -> None:
        """A template is a tree with `$name` holes plus the names it takes (ADR 0037)."""
        self.assertEqual(
            wire.tmpl("t1", {"type": "text", "slot": {"value": {"default": "$label"}}}, params=["label"]),
            {"action": "tmpl", "name": "t1", "params": ["label"],
             "data": {"type": "text", "slot": {"value": {"default": "$label"}}}},
        )

    def test_tmpl_accepts_the_tree_as_text(self) -> None:
        """A hand-written frame carries the tree as JSON text; the op is the same either way."""
        self.assertEqual(
            wire.tmpl("t1", '{"type":"text"}'),
            {"action": "tmpl", "name": "t1", "params": [], "data": {"type": "text"}},
        )

    def test_stamp_instantiates_an_op_template_one_or_many(self) -> None:
        """A frame-level `stamp`'s data is one parameter map or a list of them (ADR 0037, amended)."""
        self.assertEqual(
            wire.stamp("price", {"slot": "p0", "price": "￥1"}),
            {"action": "stamp", "name": "price", "data": {"slot": "p0", "price": "￥1"}},
        )
        params = [{"slot": "p0", "price": "￥1"}, {"slot": "p1", "price": "￥2"}]
        self.assertEqual(
            wire.stamp("price", params),
            {"action": "stamp", "name": "price", "data": params},
        )
        self.assertEqual(wire.stamp("price", [])["data"], [])
        self.assertEqual(wire.draw(wire.stamp("price", {}))[0]["action"], "stamp")
        descriptor = {"struct": [{"name": "slot", "type": "str"}, {"name": "price", "type": "str"}]}
        op = wire.stamp("price", {"slot": "p0", "price": "1"}, schema=descriptor)
        self.assertEqual(
            op,
            {
                "action": "stamp",
                "name": "price",
                "schema": descriptor,
                "data": {"slot": "p0", "price": "1"},
            },
        )

    def test_empty_carries_nothing(self) -> None:
        self.assertEqual(wire.empty(), {"action": "empty"})

    def test_a_frame_is_the_action_list(self) -> None:
        frame = wire.draw(wire.empty(), wire.create(h.text("hi")))
        self.assertEqual([op["action"] for op in frame], ["empty", "create"])
        self.assertIsInstance(frame, list, "no envelope: the host wraps its own")


class TestRefusals(unittest.TestCase):
    def test_a_path_that_is_not_a_pointer(self) -> None:
        with self.assertRaises(ValueError):
            wire.patch("echo", "bind/value", "x")

    def test_an_unknown_patch_op(self) -> None:
        with self.assertRaises(ValueError):
            wire.patch("echo", "/slot/value/default", "x", op="insert")

    def test_a_position_that_is_not_an_int(self) -> None:
        with self.assertRaises(ValueError):
            wire.append("rows", h.text("a"), position="1")
        with self.assertRaises(ValueError):
            wire.append("rows", h.text("a"), position=True)

    def test_a_node_that_is_not_accrete(self) -> None:
        # An unknown type is the closure's refusal (the shared walk), a bad domain pydantic's —
        # both are `ValueError`s: the builder is loud either way.
        with self.assertRaises(ValueError) as caught:
            wire.create({"type": "not-a-type"})
        self.assertIn("not one of the wire's types", str(caught.exception))
        with self.assertRaises(ValidationError):
            wire.create({"type": "input", "id": 7})
        with self.assertRaises(ValueError):
            wire.create(object())

    def test_empty_slots_and_ids(self) -> None:
        for call in (
            lambda: wire.set("", h.text("x")),
            lambda: wire.remove("rows", ""),
            lambda: wire.tmpl("", "{}"),
        ):
            with self.assertRaises(ValueError):
                call()

    def test_a_stamp_needs_a_name_and_parameter_maps(self) -> None:
        for call in (
            lambda: wire.stamp("", {"a": 1}),
            lambda: wire.stamp("t", "not-a-map"),
            lambda: wire.stamp("t", [1]),
            lambda: wire.stamp("t", {"a": 1}, schema="str"),
        ):
            with self.assertRaises(ValueError):
                call()

    def test_draw_needs_operations_and_known_actions(self) -> None:
        with self.assertRaises(ValueError):
            wire.draw()
        with self.assertRaises(ValueError):
            wire.draw({"op": "create", "root": {}})



class TestTheBuildersBoundary(unittest.TestCase):
    """The first fence: a hand-written node fails where it is built, not inside the renderer."""

    def test_a_hand_written_node_is_checked_before_it_is_dumped(self) -> None:
        # `parse` alone would have *dropped* the typo (accrete ignores unknown fields), so the
        # builders run the same closure the server's boundary runs.
        with self.assertRaises(ValueError) as caught:
            wire.create({"type": "text", "name": "typo"})
        self.assertIn("'name' is not a field of 'text'", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            wire.set("echo", {"type": "text", "attrs": {"style": {"padding": "2px"}}})
        self.assertIn("style is host-owned; use classes", str(caught.exception))

    def test_the_wire_names_are_the_models_aliases(self) -> None:
        # accrete says `class`; the model's field is `class_`. `dump` is the wire's dict, so the
        # Python spelling must not reach it (the renderer's serde would drop the key silently).
        node = parse({"type": "text", "attrs": {"class": ["token"]}})
        self.assertEqual(dump(node)["attrs"], {"class": ["token"]})


if __name__ == "__main__":
    unittest.main()