"""Islands: one view model, one key, one scope — and no page-level name collisions."""

from __future__ import annotations

import unittest

from reflux import signals
from reflux.application import create_app
from reflux.islands import IslandScope
from reflux.sdk import h
from tests.fakes import FakeDevice, run_sync


def _hello(app, device, path: str):
    run_sync(app.dests.dispatch(device, {"dest": "reflux:hello", "data": {"path": path}}))


class TestIslands(unittest.TestCase):
    def build(self):
        app = create_app()

        @app.island()
        def form(ctx, scope, props):
            name = signals.Signal("").bind(scope / "name").view(
                lambda value: h.text(value, id=f"{props['id']}-name")
            )
            return h.frame(h.text(source=name, id=f"{props['id']}-view"))

        @app.page("/chat")
        def chat(ctx, match):
            return h.frame(
                h.island(form, key="left", props={"id": "left"}),
                h.island(form, key="right", props={"id": "right"}),
            )

        @app.page("/other")
        def other(ctx, match):
            return h.island(form, key="left", props={"id": "other"})

        return app, form

    def test_two_keys_get_two_signals(self) -> None:
        app, _ = self.build()
        device = FakeDevice(path="/chat")
        _hello(app, device, "/chat")
        cells = app.context(device).data["__cells__"]

        left = cells["__islands__.chat.left.name"]
        right = cells["__islands__.chat.right.name"]
        self.assertIsNot(left, right)
        self.assertEqual(left.value, "")
        self.assertEqual(right.value, "")

    def test_a_redraw_reuses_the_signals(self) -> None:
        app, _ = self.build()
        device = FakeDevice(path="/chat")
        _hello(app, device, "/chat")
        before = app.context(device).data["__cells__"]["__islands__.chat.left.name"]

        _hello(app, device, "/chat")
        after = app.context(device).data["__cells__"]["__islands__.chat.left.name"]
        self.assertIs(before, after)

    def test_same_key_on_another_page_is_another_scope(self) -> None:
        app, _ = self.build()
        device = FakeDevice(path="/chat")
        _hello(app, device, "/chat")
        chat = app.context(device).data["__cells__"]["__islands__.chat.left.name"]
        _hello(app, device, "/other")
        other = app.context(device).data["__cells__"]["__islands__.other.left.name"]
        self.assertIsNot(chat, other)
        self.assertIn("__islands__.chat.left.name", app.context(device).data["__cells__"])

    def test_dispose_removes_cells_and_views(self) -> None:
        app, _ = self.build()
        device = FakeDevice(path="/chat")
        _hello(app, device, "/chat")
        ctx = app.context(device)
        self.assertIn("__islands__.chat.left.name", ctx.data["__cells__"])
        self.assertIn("__islands__.chat.left.name", app.views)

        IslandScope(ctx, "/chat", "left").dispose()

        self.assertNotIn("__islands__.chat.left.name", ctx.data["__cells__"])
        self.assertNotIn("__islands__.chat.left.name", app.views)
        self.assertIn("__islands__.chat.right.name", ctx.data["__cells__"])

    def test_nested_islands_scope_below_their_parent(self) -> None:
        app = create_app()

        @app.island()
        def leaf(ctx, scope, props):
            signals.Signal("").bind(scope / "value")
            return h.text("leaf")

        @app.island()
        def outer(ctx, scope, props):
            return h.frame(h.island(leaf, key="leaf"))

        @app.page("/nested")
        def nested(ctx, match):
            return h.frame(
                h.island(outer, key="a"),
                h.island(outer, key="b"),
            )

        device = FakeDevice(path="/nested")
        _hello(app, device, "/nested")
        cells = app.context(device).data["__cells__"]
        self.assertIn("__islands__.nested.a.leaf.value", cells)
        self.assertIn("__islands__.nested.b.leaf.value", cells)
        self.assertIsNot(
            cells["__islands__.nested.a.leaf.value"],
            cells["__islands__.nested.b.leaf.value"],
        )

    def test_a_handler_can_emit_an_island_through_ctx(self) -> None:
        app = create_app()

        @app.island()
        def card(ctx, scope, props):
            return h.text(props["label"])

        @app.page("/")
        def home(ctx, match):
            return h.text("home")

        device = FakeDevice(path="/")
        _hello(app, device, "/")
        node = app.context(device).island(card, key="late", props={"label": "later"})
        self.assertEqual(node.type, "text")
        self.assertEqual(node.source.default, "later")

    def test_island_outside_a_draw_is_refused(self) -> None:
        _app, form = self.build()
        with self.assertRaises(RuntimeError):
            h.island(form, key="left", props={"id": "left"})

    def test_undecorated_component_is_refused(self) -> None:
        def plain(ctx, scope, props):
            return h.text("x")

        with self.assertRaises(TypeError):
            h.island(plain, key="x")

    def test_registry_names_the_declaration(self) -> None:
        app = create_app()

        @app.island("chat.form")
        def form(ctx, scope, props):
            return h.text("x")

        self.assertIs(app.islands["chat.form"], form)
        self.assertEqual(form.__reflux_island__, "chat.form")

    def test_bare_decorator_uses_the_function_name(self) -> None:
        app = create_app()

        @app.island
        def form(ctx, scope, props):
            return h.text("x")

        self.assertIs(app.islands["form"], form)


if __name__ == "__main__":
    unittest.main()