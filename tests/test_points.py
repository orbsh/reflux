"""The point tree: names as attributes, constraints as annotations, one binding per app.

The table itself (order, isolation, the bridge) is measured in `test_hook_table.py`. What is measured
here is the shape on top of it: a misspelt point fails as an attribute, a constraint is read from the
annotation, `check()` sees a required point with nobody behind it, and `audit()` sees a name that was
dispatched without ever being declared.
"""

from __future__ import annotations

import asyncio
import unittest
from collections.abc import Callable
from typing import Annotated, Any

from reflux.application import create_app
from reflux.hooks import Hooks
from reflux.points import Point, Required, Uniq


class SkillHook(Point):
    filter: Callable[..., Any]
    execute: Annotated[Callable[..., Any], Uniq]


class AppHooks(Hooks):
    skill: SkillHook


class Pick(Point):
    """A point that must have exactly one implementer."""

    run: Annotated[Callable[..., Any], Uniq & Required]


class Tree(Hooks):
    pick: Pick


def sample_app() -> Any:
    return create_app()


class TestAttributes(unittest.TestCase):
    def test_a_point_is_an_attribute_and_an_event_travels_through_it(self) -> None:
        app = sample_app()
        seen: list[Any] = []

        @app.hooks.reflux.shell
        async def shell(event: Any) -> Any:
            seen.append(event)
            return "shell"

        result = asyncio.run(app.hooks.reflux.shell("delivery"))
        self.assertEqual(result, ["shell"])
        self.assertEqual(seen, ["delivery"])

    def test_a_misspelt_point_says_what_is_declared(self) -> None:
        app = sample_app()
        with self.assertRaises(AttributeError) as caught:
            app.hooks.reflux.sheel  # noqa: B018 - the access is the test
        message = str(caught.exception)
        self.assertIn("sheel", message)
        self.assertIn("shell", message)

    def test_a_namespace_is_not_a_point(self) -> None:
        app = sample_app()
        with self.assertRaises(TypeError):
            app.hooks.reflux("event")

    def test_class_access_is_the_contract_not_a_point(self) -> None:
        spec = AppHooks.skill.execute
        self.assertEqual(spec.name, "execute")
        self.assertTrue(spec.unique)
        self.assertFalse(spec.required)


class TestConstraints(unittest.TestCase):
    def test_unique_is_enforced_at_registration(self) -> None:
        app = sample_app()
        tree = AppHooks(app=app)

        @tree.skill.execute
        async def first(event: Any) -> None:
            return None

        with self.assertRaises(RuntimeError) as caught:

            @tree.skill.execute
            async def second(event: Any) -> None:
                return None

        self.assertIn("skill.execute", str(caught.exception))
        self.assertIn("exclusive", str(caught.exception))

    def test_required_with_nobody_is_a_startup_problem(self) -> None:
        tree = Tree()
        problems = tree.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("pick.run", problems[0])
        self.assertIn("required", problems[0])

    def test_required_with_one_is_clean(self) -> None:
        tree = Tree()

        @tree.pick.run
        async def run(event: Any) -> None:
            return None

        self.assertEqual(tree.check(), [])

    def test_a_round_point_does_not_need_anybody(self) -> None:
        tree = AppHooks()
        self.assertEqual([p for p in tree.check() if p.startswith("reflux.")], [])


class TestAudit(unittest.TestCase):
    def test_a_bare_name_in_the_table_is_reported(self) -> None:
        tree = AppHooks()
        tree.add("skill.filter", self._handler, ext="test")
        self.assertEqual(tree.audit(), [])

        tree.add("skill.filtr", self._handler, ext="test")
        self.assertEqual(tree.audit(), ["skill.filtr"])

    async def _handler(self, event: Any) -> None:
        return None


class PayHook(Point):
    """A subtree a third-party extension brings at load time."""

    charge: Annotated[Callable[..., Any], Required]


class TestSubtrees(unittest.TestCase):
    def test_an_app_can_declare_its_own_tree(self) -> None:
        app = create_app(hooks_cls=AppHooks)
        self.assertIsInstance(app.hooks, AppHooks)
        self.assertIn("skill.execute", [path for path, _ in app.hooks._walk()])

    def test_an_extension_brings_a_subtree(self) -> None:
        app = create_app()
        node = app.hooks.extend("pay", PayHook)
        seen: list[str] = []

        @node.charge
        async def charge(event: Any) -> str:
            seen.append("charged")
            return "ok"

        self.assertEqual(asyncio.run(app.hooks.pay.charge("ev")), ["ok"])
        self.assertEqual(seen, ["charged"])

    def test_extending_twice_with_the_same_class_is_idempotent(self) -> None:
        app = create_app()
        app.hooks.extend("pay", PayHook)
        app.hooks.extend("pay", PayHook)
        self.assertIn("pay.charge", app.hooks._extra)

    def test_two_extensions_cannot_own_one_name(self) -> None:
        class Other(Point):
            charge: Callable[..., Any]

        app = create_app()
        app.hooks.extend("pay", PayHook)
        with self.assertRaises(RuntimeError):
            app.hooks.extend("pay", Other)

    def test_an_extension_cannot_shadow_the_apps_own_group(self) -> None:
        app = create_app(hooks_cls=AppHooks)
        with self.assertRaises(RuntimeError):
            app.hooks.extend("skill", PayHook)

    def test_a_dependency_is_declared_by_who_needs_it(self) -> None:
        tree = AppHooks()
        tree.require("skill.execute", by="skill_rbac")
        problems = tree.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("skill.execute", problems[0])
        self.assertIn("skill_rbac", problems[0])

        @tree.skill.execute
        async def execute(event: Any) -> None:
            return None

        self.assertEqual(tree.check(), [])

    def test_requiring_a_name_that_does_not_exist_is_refused(self) -> None:
        tree = AppHooks()
        with self.assertRaises(KeyError):
            tree.require("skill.excute", by="skill_rbac")

    def test_check_sees_required_points_from_a_subtree(self) -> None:
        app = create_app()
        app.hooks.extend("pay", PayHook)
        problems = app.hooks.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("pay.charge", problems[0])


class TestBinding(unittest.TestCase):
    def test_two_apps_are_two_trees(self) -> None:
        one, two = AppHooks(), AppHooks()
        seen: list[str] = []

        @one.skill.filter
        async def only_one(event: Any) -> str:
            seen.append("one")
            return "one"

        self.assertEqual(asyncio.run(one.skill.filter("ev")), ["one"])
        self.assertEqual(asyncio.run(two.skill.filter("ev")), [])
        self.assertEqual(seen, ["one"])

    def test_first_and_one_read_the_single_implementation(self) -> None:
        tree = Tree()

        @tree.pick.run
        async def run(event: Any) -> str:
            return "ran"

        self.assertEqual(asyncio.run(tree.pick.run.first("ev")), "ran")
        self.assertIsNotNone(tree.pick.run.one())
        self.assertEqual(asyncio.run(tree.pick.run("ev")), ["ran"])


if __name__ == "__main__":
    unittest.main()