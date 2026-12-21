"""The acc wire codec through its PyO3 binding (`reflux._acc`), checked against fluxen bytes.

The golden frame below was printed by fluxen's own encoder (`stage toacc`) for the action list
in `GOLDEN_ACTIONS`: the test fails the moment the Python-facing wrapper or the binding drifts
from the renderer's bytes — there is no second encoder in this repo to keep in sync.
"""

from __future__ import annotations

import unittest

from reflux import acc

GOLDEN_ACTIONS = [
    {
        "action": "create",
        "slot": "",
        "data": {
            "type": "frame",
            "children": [{"type": "text", "source": {"default": "hi"}}],
        },
    },
    {
        "action": "append",
        "slot": "rows",
        # one-or-many: one row here, which the encoder wraps into the binary list field.
        "data": {
            "type": "frame",
            "id": "r1",
            "children": [{"type": "text", "source": {"default": "one"}}],
        },
    },
    {
        "action": "patch",
        "slot": "rows",
        "id": "r1",
        "path": "/children/0/source/default",
        "op": "append",
        "value": "!",
    },
    {
        "action": "stamp",
        "name": "price",
        "data": [{"slot": "a", "price": "1"}, {"slot": "b", "price": "2"}],
    },
]

GOLDEN_HEX = (
    "050400000002019008060268690304726f777301200202723101900806036f6e651604726f7773027231"
    "1a2f6368696c6472656e2f302f736f757263652f64656661756c740106012108057072696365020570"
    "7269636504736c6f7402060131060161060132060162"
)


class TestAccCodec(unittest.TestCase):
    def test_the_frame_matches_fluxen_byte_for_byte(self) -> None:
        self.assertEqual(acc.encode_frame(GOLDEN_ACTIONS).hex(), GOLDEN_HEX)

    def test_binary_frames_round_trip_to_the_same_action_list(self) -> None:
        decoded = acc.decode_frame(bytes.fromhex(GOLDEN_HEX))
        # The decoder returns the canonical JSON shape (fluxen's serde model: `append` data is
        # one-or-many, so a single row reads back as the one row it was).
        self.assertEqual(decoded, GOLDEN_ACTIONS)

    def test_an_empty_action_list_is_version_count_only(self) -> None:
        self.assertEqual(acc.encode_frame([]), b"\x05\x00")

    def test_encode_for_picks_the_wire_the_connection_negotiated(self) -> None:
        self.assertEqual(acc.encode_for("acc", GOLDEN_ACTIONS), bytes.fromhex(GOLDEN_HEX))
        text = acc.encode_for("json", GOLDEN_ACTIONS)
        self.assertIsInstance(text, str)
        self.assertIn('"action": "create"', text)
        with self.assertRaises(acc.AccError):
            acc.encode_for("cbor", GOLDEN_ACTIONS)

    def test_the_uplink_outflow_is_decoded_from_its_acc_frame(self) -> None:
        # Version 5, presence bits 1 (id present), "hi", id "7", data {"a": 1}.
        frame = bytes.fromhex("05010268690137090101610302")
        self.assertEqual(
            acc.decode_outflow_frame(frame),
            {"dest": "hi", "id": "7", "data": {"a": 1}},
        )
        self.assertTrue(acc.looks_like_acc(frame))
        self.assertEqual(acc.decode_uplink(frame), {"dest": "hi", "id": "7", "data": {"a": 1}})

    def test_uplink_json_is_still_readable(self) -> None:
        raw = b'{"dest": "go", "data": {"n": 1}}'
        self.assertFalse(acc.looks_like_acc(raw))
        self.assertEqual(acc.decode_uplink(raw), {"dest": "go", "data": {"n": 1}})
        self.assertEqual(acc.decode_uplink(raw.decode()), {"dest": "go", "data": {"n": 1}})

    def test_a_stamp_batch_encodes_as_one_struct_array(self) -> None:
        # Field names once in the header, then a value list per row: the same field name never
        # appears twice in the encoded batch.
        frame = [
            {
                "action": "stamp",
                "name": "p",
                "data": [{"slot": "a", "amount": "1"}, {"slot": "b", "amount": "2"}],
            }
        ]
        blob = acc.encode_frame(frame)
        self.assertEqual(blob.count(b"slot"), 1)
        self.assertEqual(blob.count(b"amount"), 1)
        self.assertEqual(acc.decode_frame(blob), frame)
        # Rows naming different fields are not a batch and do not encode.
        ragged = [{"action": "stamp", "name": "p", "data": [{"a": 1}, {"b": 2}]}]
        with self.assertRaises(ValueError):
            acc.encode_frame(ragged)

    def test_bad_input_is_a_value_error(self) -> None:
        with self.assertRaises(ValueError):
            acc.encode_frame([{"action": "no-such-action"}])
        with self.assertRaises(ValueError):
            acc.decode_frame(b"\x05\x01\x07\x00")
        with self.assertRaises(ValueError):
            acc.decode_uplink(b"\x02")


if __name__ == "__main__":
    unittest.main()
