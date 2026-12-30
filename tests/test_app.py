"""The app's page resolution: the route table, the built-in 404, and one road for hello and nav.

What a path turns into is the producer's half of navigation, and it is testable without a browser:
a frame in, one frame out, with the device's path updated on the way. The browser's half (the
path marker mirroring the address bar, popstate) is asserted in tools/gate_t6.py against a real
browser.
"""

from __future__ import annotations

import unittest

from examples.zh import demo_app as demo
from reflux import ROUTES_SLOT
from reflux.application import create_app, App, not_found
from reflux.routes import Routes
from reflux.sdk import h
from reflux.sdk._parse import dump

from tests.fakes import FakeDevice
from tests.fakes import run_sync


def page_for(ctx, match):
    """A handler that draws which path it was given — enough to see which page came back."""
    ctx.page(h.text(f"page:{match.path}"))


def drawn(device: FakeDevice) -> list[dict]:
    """The structure frame the app sent for the page: the frame carrying `set routes`."""
    for frame in reversed(device.frames):
        if any(op.get("action") == "set" and op.get("slot") == ROUTES_SLOT for op in frame):
            return frame
    raise AssertionError("no frame carried the page")


def page_op(device: FakeDevice) -> dict:
    """The page op in the structure frame: the `set` on `routes`."""
    return next(op for op in drawn(device) if op["action"] == "set" and op["slot"] == ROUTES_SLOT)


def page_of(device: FakeDevice) -> dict:
    """The page's node as the client got it — the slot the shell declared, not the root."""
    return page_op(device)["data"]


def shown(node: dict) -> str:
    """The text the page's content carries — `ctx.page` writes the two markers ahead of it."""
    if node.get("type") == "frame" and (node.get("children") or [{}])[0].get("id") == "reflux:path":
        node = node["children"][2]
    return node["slot"]["value"]["default"]


class TestOneAppPerProcess(unittest.TestCase):
    """The one app of a site lives in `reflux.site`: importing the library costs nothing, importing that
    module is the deployment saying it has a site to serve."""

    def test_the_package_alone_builds_no_app(self) -> None:
        import reflux

        self.assertFalse(hasattr(reflux, "app"), "a library import must not pay for an App")

    def test_the_site_module_holds_one_app_for_every_importer(self) -> None:
        import importlib

        first = importlib.import_module("reflux.site")
        second = importlib.import_module("reflux.site")

        self.assertIsInstance(first.app, App)
        self.assertIs(first.app, second.app)


class TestPageResolution(unittest.TestCase):
    def app(self, *paths: str) -> App:
        built = create_app()
        for path in paths:
            built.routes.add(path, page_for)
        return built

    def test_hello_resolves_the_path_it_carries(self) -> None:
        app = self.app("/a")
        device = FakeDevice(path="/")
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/a"}}))
        self.assertEqual(device.path, "/a")
        self.assertEqual(len(device.frames), 1)
        self.assertTrue(isinstance(device.frames[0], list), "一帧就是动作列表")
        # The default frame and the page in it, one frame: no shell declared is not a second road.
        self.assertEqual([op["action"] for op in drawn(device)], ["create", "set"])
        root = page_of(device)
        self.assertEqual(root["type"], "frame")  # a page: the two markers, then the content
        self.assertEqual([kid.get("id") for kid in root["children"][:2]], ["reflux:path", "reflux:title"])
        self.assertEqual(shown(root), "page:/a")

    def test_a_nav_frame_takes_the_same_road(self) -> None:
        app = self.app("/a", "/b")
        device = FakeDevice(path="/a")
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/a"}}))
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/b"}}))
        self.assertEqual(device.path, "/b")
        self.assertEqual(len(device.frames), 2)
        self.assertEqual(shown(page_of(device)), "page:/b")

    def test_an_unknown_path_without_a_fallback_draws_the_builtin_404(self) -> None:
        app = self.app("/a")
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/nope"}}))
        children = page_of(device)["children"]
        self.assertEqual(shown(children[0]), "404")
        self.assertIn("/nope", shown(children[1]))
        self.assertEqual(device.path, "/nope")  # where the client stands, not a redirect

    def test_a_registered_tail_route_wins_over_the_404(self) -> None:
        app = self.app("/a", "/{rest:path}")
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/nope/deep"}}))
        self.assertEqual(shown(page_of(device)), "page:/nope/deep")

    def test_the_builtin_404_is_a_valid_structure(self) -> None:
        node = dump(not_found("/x"))
        self.assertEqual(node["type"], "frame")
        self.assertEqual([child["type"] for child in node["children"]], ["text", "text"])
        # the profile's token lane is how the framework's own page gets its look
        self.assertEqual(node["children"][0]["attrs"]["class"], ["rx-heading-1"])
        self.assertEqual(node["children"][1]["attrs"]["class"], ["rx-muted"])

    def test_an_app_that_sets_page_overrides_the_table(self) -> None:
        app = self.app("/a")  # a table is there; the hook still wins

        def single(ctx, path):
            ctx.page(h.text(f"single:{path}"))  # a page is a node; ops are `ctx.emit`

        app.page(single)
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/whatever"}}))
        op = page_op(device)
        self.assertEqual(op["slot"], ROUTES_SLOT)
        self.assertEqual(shown(op["data"]), "single:/whatever")

    def test_an_app_with_neither_page_nor_routes_draws_nothing(self) -> None:
        app = create_app()
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        self.assertEqual(device.frames, [])


class TestTheDemoApp(unittest.TestCase):
    def test_the_demo_declares_routes_and_handlers(self) -> None:
        app = demo.app
        for path in ("/", "/about", "/chat", "/demo"):
            with self.subTest(path=path):
                self.assertIsNotNone(app.routes.match(path))
        self.assertEqual(
            sorted(app.dests.names()),
            [
                "__CONFIG__",
                "chat.send",
                "chat.stop",
                "demo.pin",
                "demo.review",
                "demo.rules",
                "demo.save",
                "demo.toggle",
                "disconnect",
                "go.about",
                "go.chat",
                "go.counter",
                "go.demo",
                "go.home",
                "go.settings",
                "reflux:hello",
                "reflux:login",
                "reflux:logout",
                "reflux:nav",
                "reflux:signup",
                "row.archive",
                "row.move",
                "row.remove",
            ],
        )

    def test_the_demo_page_sends_its_slot_seed_before_the_page(self) -> None:
        """What a page declares arrives as its own frames; the shell's seeds follow the structure."""
        app = demo.app
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        frames = device.frames
        # Page seeds (the keyed rows then the two declared values) precede the structure frame.
        self.assertEqual(
            [[op["action"] for op in frame] for frame in frames[:4]],
            [["append"], ["append"], ["set"], ["set"]],
        )
        self.assertEqual(
            [op["slot"] for frame in frames[:4] for op in frame],
            ["rows", "rows", "echo", "secret"],
        )
        # The structure frame is shell create + the page in `routes`; shell seeds come after it.
        self.assertEqual(
            [op["action"] for op in frames[4]],
            ["create", "set"],
        )
        self.assertEqual(
            [op["slot"] for op in frames[4]],
            ["", "routes"],
        )
        self.assertEqual(frames[5][0]["action"], "set")
        self.assertEqual(frames[5][0]["slot"], "__CONFIG__")

    def test_a_second_visit_does_not_seed_the_rows_again(self) -> None:
        """A slot outlives a page turn, so the seed is once per device — not once per turn."""
        app = demo.app
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/"}}))
        self.assertEqual([op["action"] for op in drawn(device)], ["set"])

    def test_a_page_turn_ends_the_previous_pages_landings(self) -> None:
        """The table is the drawn page's: a name the client no longer has a button for goes with the page.

        The about page declares no closures, so the whole table goes empty — before this, the walk
        returned early on a tree with no closures and the previous page's names stayed dispatchable.
        """
        app = demo.app
        device = FakeDevice(app=app)
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        self.assertEqual(sorted(device.landings), ["/.add_row", "/.echo", "/.reveal"])
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/about"}}))
        self.assertEqual(sorted(device.landings), [], "a page without closures ends the previous ones")
        self.assertFalse(run_sync(app.dests.dispatch(device, {"dest": "/.add_row", "data": {}})))
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/"}}))
        self.assertEqual(sorted(device.landings), ["/.add_row", "/.echo", "/.reveal"])

    def _drop(self, app: App, device: FakeDevice, dragged: str, target: str) -> bool:
        """A drop onto a row: the landing frame reports `id` (itself) and `data.id` (the cargo)."""
        return run_sync(
            app.dests.dispatch(
                device,
                {"dest": "row.move", "id": f"{target}-cargo", "data": {"id": f"{dragged}-cargo", "tag": "row"}},
            )
        )

    def test_a_row_dropped_on_another_row_is_one_move(self) -> None:
        """The reorder path: the drop says both ends, the list changes, and the wire says one `move`."""
        app = demo.app
        device = FakeDevice(app=app)
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        before = list(demo.rows_of(device).value)
        device.frames.clear()

        self._drop(app, device, dragged=before[1][0], target=before[0][0])

        self.assertEqual([row[0] for row in demo.rows_of(device).value], [before[1][0], before[0][0]])
        operations = [operation for frame in device.frames for operation in frame]
        self.assertEqual([operation["action"] for operation in operations], ["move"], "one op, not a rebuild")
        self.assertEqual(operations[0]["slot"], "rows")

    def test_a_row_dropped_on_itself_changes_nothing(self) -> None:
        app = demo.app
        device = FakeDevice(app=app)
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        before = list(demo.rows_of(device).value)
        device.frames.clear()

        self._drop(app, device, dragged=before[0][0], target=before[0][0])

        self.assertEqual(demo.rows_of(device).value, before)
        self.assertEqual([operation for frame in device.frames for operation in frame], [], "nothing to say")

    def test_the_demo_page_carries_the_two_markers(self) -> None:
        app = demo.app
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/about"}}))
        root = page_of(device)
        markers = {
            child["id"]: child["children"][0]["slot"]["value"]["default"]
            for child in root["children"]
            if child["type"] == "frame"
        }
        self.assertEqual(markers, {"reflux:path": "/about", "reflux:title": "关于"})

    def test_the_about_page_is_structure_only(self) -> None:
        app = demo.app
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:nav", "data": {"path": "/about"}}))
        # The page seeds no slots: the structure frame is the shell create and the page in `routes`,
        # while the shell's page-options seed rides a separate frame after it.
        self.assertEqual([op["action"] for op in drawn(device)], ["create", "set"])
        self.assertEqual([op["slot"] for op in drawn(device)], ["", "routes"])

    def test_a_navigation_submit_answers_with_the_new_page_and_path(self) -> None:
        app = demo.app
        device = FakeDevice()
        run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": "/"}}))
        run_sync(
            app.dests.dispatch(device, {"dest": "go.about", "id": "nav-go.about", "data": {}})
        )
        self.assertEqual(device.path, "/about")
        root = page_of(device)
        path_marker = next(child for child in root["children"] if child.get("id") == "reflux:path")
        self.assertEqual(path_marker["children"][0]["slot"]["value"]["default"], "/about")


if __name__ == "__main__":
    unittest.main()