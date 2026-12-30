"""The controls page: a ladder is its interval, and the interval is the whole declaration.

Two things are pinned here, and neither of them is a picture. First the **declaration**:
the rank arrives on the page as a `picker` whose `kind` is `min` 1 / `max` 5 / `step` 1
— that interval is what the renderer turns into five notches, so a wrong step is a
different control and not a near miss. Second the **group**: the three controls are
fields of one `loom` that speaks on `change`, which is what makes a pick one submit
rather than three.

What is NOT asserted here is the hover: the chip reading the number under the pointer
is the renderer's job (fluxen's `picker`, where the head and the resting chip both read
`hover.map_or(slot, candidate)`), and a Python test can see the wire, not the pointer.
The test asserts the precondition — a declared interval — and that the pick it commits
lands in the page's slot.
"""

from __future__ import annotations

import unittest

from reflux.application import App, create_app
from tests.fakes import FakeDevice, run_sync

from examples.zh import demo_controls


def build() -> tuple[App, FakeDevice]:
    app = create_app()
    demo_controls.register(app)
    device = FakeDevice(app=app, path=demo_controls.PAGE)
    run_sync(app._draw(device))
    return app, device


def nodes(device: FakeDevice) -> list[dict]:
    """Every node the page drew, deep — frames carry creates, sets and routes alike."""

    def walk(node, out):
        if isinstance(node, dict):
            out.append(node)
            for value in node.values():
                walk(value, out)
        elif isinstance(node, list):
            for value in node:
                walk(value, out)

    out: list[dict] = []
    for frame in device.frames:
        for operation in frame:
            walk(operation, out)
    return out


def of_type(device: FakeDevice, kind: str) -> list[dict]:
    return [node for node in nodes(device) if node.get("type") == kind]


def writes(device: FakeDevice, slot: str) -> list:
    """Every value written to one slot, in order — the same reading `test_counter` uses."""
    out = []
    for frame in device.frames:
        for operation in frame:
            if operation.get("slot") == slot and operation.get("action") in ("set", "append"):
                out.append(operation["data"]["slot"]["value"]["default"])
    return out


def pick(app: App, device: FakeDevice, **payload) -> None:
    """One change through the group's sink, in the shape the renderer sends."""
    assert run_sync(
        app.dests.dispatch(
            device, {"dest": f"{demo_controls.PAGE}.picked", "data": payload}
        )
    )


class ThePage(unittest.TestCase):
    def test_the_page_is_on_the_route_it_declared(self) -> None:
        app, _ = build()
        self.assertEqual([route.path for route in app.routes], [demo_controls.PAGE])

    def test_the_rank_is_a_ladder_of_five_notches(self) -> None:
        _, device = build()
        rank = next(node for node in of_type(device, "picker") if node.get("tag") == "rank")
        # The interval, one key at a time: `type` picks the widget, and the three
        # numbers ARE the ladder (a missing `step` would leave the renderer to invent
        # one, and the five notches would be however many it guessed).
        self.assertEqual(rank["id"], "controls-rank")
        self.assertEqual((rank.get("attrs") or {}).get("kind"), {"type": "number", "min": 1.0, "max": 5.0, "step": 1.0})

    def test_the_words_are_declared_as_candidates(self) -> None:
        _, device = build()
        word = next(node for node in of_type(device, "picker") if node.get("tag") == "word")
        self.assertEqual((word.get("attrs") or {}).get("kind"), {"type": "text", "candidates": list(demo_controls.WORDS)})

    def test_the_three_controls_are_fields_of_one_group(self) -> None:
        _, device = build()
        looms = of_type(device, "loom")
        self.assertEqual(len(looms), 1, "one group, so a change anywhere is one submit")
        self.assertEqual(looms[0]["attrs"]["submit"], ["change"])
        self.assertEqual(looms[0]["attrs"]["reset"], "keep")
        tags = sorted(
            node["tag"]
            for node in nodes(device)
            if node.get("type") in ("input", "picker") and "tag" in node
        )
        self.assertEqual(tags, ["aloud", "rank", "word"])


class TheValue(unittest.TestCase):
    def test_a_pick_lands_in_the_slot_it_names(self) -> None:
        app, device = build()
        seeded = len(writes(device, "controls.aloud"))
        pick(app, device, rank=3)
        self.assertEqual(writes(device, "controls.rank")[-1], "3")
        self.assertEqual(
            len(writes(device, "controls.aloud")),
            seeded,
            "one field changed, one field sent",
        )

    def test_the_ladder_clears_to_nothing_and_not_to_zero(self) -> None:
        # `None` is not zero: no notch of a 1..5 ladder can produce a 0, and a page that
        # stored one would show a value its own control cannot draw.
        app, device = build()
        pick(app, device, rank=3)
        self.assertEqual(writes(device, "controls.rank")[-1], "3")
        device.frames.clear()
        pick(app, device, rank=None)
        self.assertEqual(writes(device, "controls.rank")[-1], "—")

    def test_each_neighbour_is_a_field_of_its_own_kind(self) -> None:
        app, device = build()
        pick(app, device, aloud=True)
        pick(app, device, word="loud")
        self.assertEqual(writes(device, "controls.aloud")[-1], "on")
        self.assertEqual(writes(device, "controls.word")[-1], "loud")


if __name__ == "__main__":
    unittest.main()