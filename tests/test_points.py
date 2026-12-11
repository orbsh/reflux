"""The point tree: namespaces as classes, points as interfaces, one binding per app.

The table itself (order, isolation, the bridge) is measured in `test_hook_table.py`. What is measured
here is the shape on top of it: a point registers with `@` and fires with `[...]`, a misspelt point is
an `AttributeError`, a contract is a class attribute, `check()` sees a required point with nobody
behind it, and `audit()` sees a name that was fired without ever being declared.
"""

from __future__ import annotations

import asyncio
import unittest
from typing import Any

from reflux.application import create_app
from reflux.hooks import Hooks
from reflux.points import Group, Point


class Filter(Point):
    """`(ctx, user, skills) -> list[str]` — a round: everybody filters."""


class Execute(Point):
    """`(ctx, name) -> result` — one implementation replaces the others."""

    uniq = True


class SkillHook(Group):
    filter: Filter
    execute: Execute


class AppHooks(Hooks):
    skill: SkillHook


class Run(Point):
    """`(ctx) -> result` — the app cannot start without it."""

    uniq = True
    required = True
    mode = "read"


class Pick(Group):
    run: Run


class Tree(Hooks):
    pick: Pick


class Claim(Point):
    """`(ctx, topic) -> result | None` — the first non-None answer wins."""

    mode = "first"


class Topic(Group):
    claim: Claim


class TreeFirst(Hooks):
    topic: Topic


def sample_app() -> Any:
    return create_app()


class TestAttributes(unittest.TestCase):
    def test_a_point_is_an_attribute_and_fires_with_arguments(self) -> None:
        app = sample_app()
        seen: list[Any] = []

        @app.hooks.reflux.shell
        async def shell(ctx: Any) -> str:
            seen.append(ctx)
            return "shell"

        self.assertEqual(asyncio.run(app.hooks.reflux.shell["delivery"]), "shell")
        self.assertEqual(seen, ["delivery"])

    def test_a_wrong_argument_is_a_type_error_not_a_missing_key(self) -> None:
        app = sample_app()

        @app.hooks.reflux.shell
        async def shell(ctx: Any) -> str:
            return ctx

        with self.assertRaises(TypeError):
            asyncio.run(app.hooks.reflux.shell["one", "two"])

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
            app.hooks.reflux["event"]

    def test_class_access_is_the_interface(self) -> None:
        self.assertIs(AppHooks.skill.execute, Execute)
        self.assertTrue(Execute.uniq)
        self.assertEqual(Execute.mode, "all")

    def test_a_read_point_must_be_unique(self) -> None:
        with self.assertRaises(TypeError):

            class Borrowed(Point):
                mode = "read"


class TestConstraints(unittest.TestCase):
    def test_unique_is_enforced_at_registration(self) -> None:
        tree = AppHooks()

        @tree.skill.execute
        async def first(ctx: Any) -> None:
            return None

        with self.assertRaises(RuntimeError) as caught:

            @tree.skill.execute
            async def second(ctx: Any) -> None:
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
        async def run(ctx: Any) -> None:
            return None

        self.assertEqual(tree.check(), [])

    def test_a_round_point_does_not_need_anybody(self) -> None:
        tree = AppHooks()
        self.assertEqual([p for p in tree.check() if p.startswith("reflux.")], [])


class TestModes(unittest.TestCase):
    def test_all_collects_every_answer(self) -> None:
        tree = AppHooks()

        @tree.skill.filter
        async def one(ctx: Any) -> str:
            return "one"

        @tree.skill.filter
        async def two(ctx: Any) -> str:
            return "two"

        self.assertEqual(asyncio.run(tree.skill.filter["ctx"]), ["one", "two"])

    def test_first_stops_at_the_first_claim(self) -> None:
        tree = TreeFirst()
        asked: list[str] = []

        @tree.topic.claim
        async def nobody(ctx: Any, topic: str) -> None:
            asked.append(topic)

        @tree.topic.claim
        async def owner(ctx: Any, topic: str) -> str:
            asked.append(topic)
            return "mine"

        @tree.topic.claim
        async def never(ctx: Any, topic: str) -> str:
            asked.append("unreachable")
            return "late"

        self.assertEqual(asyncio.run(tree.topic.claim["ctx", "deploy"]), "mine")
        self.assertEqual(asked, ["deploy", "deploy"])

    def test_read_returns_the_implementation_answer_or_none(self) -> None:
        tree = Tree()
        self.assertIsNone(asyncio.run(tree.pick.run["ctx"]))

        @tree.pick.run
        async def run(ctx: Any) -> str:
            return "ran"

        self.assertEqual(asyncio.run(tree.pick.run["ctx"]), "ran")


class TestAudit(unittest.TestCase):
    def test_a_bare_name_in_the_table_is_reported(self) -> None:
        tree = AppHooks()
        tree.add("skill.filter", self._handler, ext="test")
        self.assertEqual(tree.audit(), [])

        tree.add("skill.filtr", self._handler, ext="test")
        self.assertEqual(tree.audit(), ["skill.filtr"])

    async def _handler(self, *args: Any) -> None:
        return None


class Charge(Point):
    """`(ctx, amount) -> str` — a subtree a third-party extension brings at load time."""

    required = True


class PayHook(Group):
    charge: Charge


class TestSubtrees(unittest.TestCase):
    def test_an_app_can_declare_its_own_tree(self) -> None:
        app = create_app(hooks_cls=AppHooks)
        self.assertIsInstance(app.hooks, AppHooks)
        self.assertIn("skill.execute", [path for path, _ in app.hooks._declared()])

    def test_an_extension_brings_a_subtree(self) -> None:
        app = create_app()
        node = app.hooks.extend("pay", PayHook)
        seen: list[str] = []

        @node.charge
        async def charge(ctx: Any, amount: int) -> str:
            seen.append(f"{amount}")
            return "ok"

        self.assertEqual(asyncio.run(app.hooks.pay.charge["ctx", 3]), ["ok"])
        self.assertEqual(seen, ["3"])

    def test_extending_twice_with_the_same_class_is_idempotent(self) -> None:
        app = create_app()
        app.hooks.extend("pay", PayHook)
        app.hooks.extend("pay", PayHook)
        self.assertIn("pay", app.hooks._extra)

    def test_two_extensions_cannot_own_one_name(self) -> None:
        class Other(Group):
            charge: Charge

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
        async def execute(ctx: Any) -> None:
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
        async def only_one(ctx: Any) -> str:
            seen.append("one")
            return "one"

        self.assertEqual(asyncio.run(one.skill.filter["ctx"]), ["one"])
        self.assertEqual(asyncio.run(two.skill.filter["ctx"]), [])
        self.assertEqual(seen, ["one"])


if __name__ == "__main__":
    unittest.main()