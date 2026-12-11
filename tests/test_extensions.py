"""The loader: whitelist order, package import, rollback, required, and the config an extension sees.

Every case builds its own extension tree under a temporary root, because what is being tested is the
loading discipline (ADR 0008 §2.7) and the tree is the input. Nothing here remembers state between
cases: the loader takes an app and returns what happened, so a second app is a second call.

An extension's observations are written to a file rather than kept in a module global: the entry is
imported fresh per case, and what the test wants to see is what the extension saw, not what a stale
module happened to hold.
"""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from pydantic import BaseModel

from reflux import extensions
from reflux.application import create_app


def write(
    root: Path,
    name: str,
    *,
    entry: str = "def register(api):\n    pass\n",
    manifest: str | None = None,
    files: dict[str, str] | None = None,
) -> Path:
    """An extension directory: `ext.toml`, the entry, and any sibling modules it imports."""
    directory = root / name
    directory.mkdir(parents=True)
    (directory / "ext.toml").write_text(
        manifest if manifest is not None else f'name = "{name}"\nnamespace = "{name}"\napi = 1\n',
        encoding="utf-8",
    )
    (directory / "extension.py").write_text(entry, encoding="utf-8")
    for relative, text in (files or {}).items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return directory


class Tree(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.app = create_app()

    def tearDown(self) -> None:
        self._temp.cleanup()

    def load(self, *names: str, **kwargs):
        return extensions.load(self.app, roots=[self.root], enabled=list(names), **kwargs)


class Loading(Tree):
    def test_one_extension_registers_into_the_live_app(self) -> None:
        write(
            self.root,
            "greet",
            entry='''
def register(api):
    async def hello(event):
        return "hello"

    api.hook("greet.hello", hello)
''',
        )

        infos = self.load("greet")

        self.assertEqual([info.status for info in infos], ["loaded"])
        handlers = self.app.hooks.handlers("greet.hello")
        self.assertEqual([entry.ext for entry in handlers], ["greet"])
        self.assertTrue(handlers[0].fn_name.endswith("hello"))

    def test_the_enabled_order_is_the_load_order(self) -> None:
        order = self.root / "order.txt"
        for name in ("first", "second", "third"):
            write(
                self.root,
                name,
                entry=f'''
from pathlib import Path

def register(api):
    with Path({str(order)!r}).open("a", encoding="utf-8") as handle:
        handle.write("{name}\\n")
''',
            )

        self.load("second", "first")

        self.assertEqual(order.read_text().split(), ["second", "first"])

    def test_a_duplicate_name_is_loaded_once(self) -> None:
        write(self.root, "one")

        infos = self.load("one", "one")

        self.assertEqual(len(infos), 1)

    def test_a_disabled_name_is_skipped_not_loaded(self) -> None:
        directory = write(self.root, "quiet")

        infos = self.load("quiet", disabled=["quiet"])

        self.assertEqual([(info.name, info.status) for info in infos], [("quiet", "skipped")])
        self.assertIn("disabled", infos[0].error)
        self.assertTrue(directory.is_dir(), "skipped means not loaded, not removed")

    def test_an_unknown_name_fails_with_the_roots_it_searched(self) -> None:
        infos = self.load("nowhere")

        self.assertEqual(infos[0].status, "failed")
        self.assertIn("nowhere", infos[0].error)
        self.assertIn(str(self.root), infos[0].error)

    def test_the_app_keeps_what_the_load_did(self) -> None:
        write(self.root, "one")

        self.load("one")

        self.assertEqual([info.name for info in self.app.extensions], ["one"])
        self.assertEqual(self.app.describe()["extensions"][0]["status"], "loaded")

    def test_the_load_time_is_recorded(self) -> None:
        write(self.root, "one")

        infos = self.load("one")

        self.assertGreater(infos[0].load_ms, 0.0)


class Failures(Tree):
    def test_a_raising_register_is_isolated_and_reported(self) -> None:
        write(self.root, "bad", entry='def register(api):\n    raise RuntimeError("nope")\n')
        write(self.root, "good")

        infos = self.load("bad", "good")

        self.assertEqual([(info.name, info.status) for info in infos], [("bad", "failed"), ("good", "loaded")])
        self.assertIn("nope", infos[0].error)

    def test_a_failed_extension_leaves_no_hook_behind(self) -> None:
        write(
            self.root,
            "half",
            entry='''
def register(api):
    async def handler(event):
        return None

    api.hook("half.point", handler)
    raise RuntimeError("after registering")
''',
        )

        self.load("half")

        self.assertNotIn("half.point", self.app.hooks, "the registration was rolled back")

    def test_a_failed_extension_leaves_no_module_behind(self) -> None:
        write(self.root, "half", entry='def register(api):\n    raise RuntimeError("x")\n')

        self.load("half")

        import sys

        self.assertNotIn("reflux_ext_half", sys.modules)

    def test_strict_stops_at_the_first_failure(self) -> None:
        write(self.root, "bad", entry='def register(api):\n    raise RuntimeError("nope")\n')
        write(self.root, "good")

        with self.assertRaises(RuntimeError):
            self.load("bad", "good", strict=True)
        self.assertEqual([info.name for info in self.app.extensions], ["bad"])

    def test_a_required_extension_failing_stops_the_load_even_when_not_strict(self) -> None:
        write(self.root, "core", entry='def register(api):\n    raise RuntimeError("broken")\n')

        with self.assertRaises(RuntimeError):
            self.load("core", required=["core"])

    def test_a_required_extension_that_is_not_in_the_whitelist_is_an_error(self) -> None:
        with self.assertRaises(RuntimeError) as caught:
            self.load(required=["core"])
        self.assertIn("core", str(caught.exception))

    def test_two_extensions_cannot_share_a_namespace(self) -> None:
        write(self.root, "one", manifest='name = "one"\nnamespace = "shared"\napi = 1\n')
        write(self.root, "two", manifest='name = "two"\nnamespace = "shared"\napi = 1\n')

        infos = self.load("one", "two")

        self.assertEqual(infos[0].status, "loaded")
        self.assertEqual(infos[1].status, "failed")
        self.assertIn("shared", infos[1].error)


class ManifestRules(Tree):
    def test_the_name_must_match_the_directory(self) -> None:
        write(self.root, "one", manifest='name = "other"\napi = 1\n')

        self.assertIn("does not match", self.load("one")[0].error)

    def test_the_api_version_is_checked(self) -> None:
        write(self.root, "one", manifest='name = "one"\napi = 99\n')

        self.assertIn("api 99", self.load("one")[0].error)

    def test_an_entry_that_does_not_exist_is_refused(self) -> None:
        write(self.root, "one", manifest='name = "one"\napi = 1\nentry = "missing.py"\n')

        self.assertIn("entry does not exist", self.load("one")[0].error)

    def test_missing_ext_toml_is_not_an_extension(self) -> None:
        (self.root / "one").mkdir()

        self.assertIn("no ext.toml", self.load("one")[0].error)


class Config(Tree):
    def test_the_layers_merge_in_order(self) -> None:
        out = self.root / "config.json"
        write(
            self.root,
            "tuned",
            manifest='name = "tuned"\nnamespace = "tuned"\napi = 1\n\n[setting]\nlimit = 20\nnested = { a = 1 }\n',
            entry=f'''
import json
from pathlib import Path

def register(api):
    Path({str(out)!r}).write_text(json.dumps(api.raw_config))
''',
        )

        infos = extensions.load(
            self.app,
            roots=[self.root],
            enabled=["tuned"],
            settings={"extension": {"tuned": {"nested": {"c": 3}}}},
            read_config=lambda directory, manifest: {"limit": 50, "nested": {"b": 2}},
        )

        self.assertEqual(infos[0].status, "loaded", infos[0].error)
        import json

        merged = json.loads(out.read_text())
        self.assertEqual(merged["limit"], 50, "the extension's own config beats the manifest default")
        self.assertEqual(merged["nested"], {"a": 1, "b": 2, "c": 3}, "tables merge, host last")

    def test_config_model_validates_the_merged_table(self) -> None:
        out = self.root / "limit.txt"
        write(
            self.root,
            "tuned",
            manifest='name = "tuned"\nnamespace = "tuned"\napi = 1\n\n[setting]\nlimit = 20\n',
            entry=f'''
from pathlib import Path
from pydantic import BaseModel

class Model(BaseModel):
    limit: int

def register(api):
    Path({str(out)!r}).write_text(str(api.config(Model).limit))
''',
        )

        infos = self.load("tuned")

        self.assertEqual(infos[0].status, "loaded", infos[0].error)
        self.assertEqual(out.read_text(), "20")

    def test_a_bad_config_value_names_the_extension(self) -> None:
        write(
            self.root,
            "tuned",
            manifest='name = "tuned"\nnamespace = "tuned"\napi = 1\n\n[setting]\nlimit = "not a number"\n',
            entry='''
from pydantic import BaseModel

class Model(BaseModel):
    limit: int

def register(api):
    api.config(Model)
''',
        )

        infos = self.load("tuned")

        self.assertEqual(infos[0].status, "failed")
        self.assertIn("tuned", infos[0].error)
        self.assertIn("invalid config", infos[0].error)


class PackageImport(Tree):
    def test_an_extension_imports_its_own_modules_relatively(self) -> None:
        write(
            self.root,
            "packaged",
            entry='''
from .page import LABEL

def register(api):
    async def handler(event):
        return LABEL

    api.hook("packaged.label", handler)
''',
            files={"page.py": 'LABEL = "from a sibling module"\n'},
        )

        infos = self.load("packaged")

        self.assertEqual(infos[0].status, "loaded", infos[0].error)
        self.assertEqual(self.app.hooks.handlers("packaged.label")[0].ext, "packaged")

    def test_two_extensions_may_both_have_a_page_module(self) -> None:
        for name in ("one", "two"):
            write(
                self.root,
                name,
                entry=f'''
from .page import LABEL

def register(api):
    async def handler(event):
        return LABEL

    api.hook("{name}.label", handler)
''',
                files={"page.py": f'LABEL = "{name}"\n'},
            )

        infos = self.load("one", "two")

        self.assertEqual([info.status for info in infos], ["loaded", "loaded"])


class TheFactory(Tree):
    def test_an_app_can_hand_extensions_its_own_api(self) -> None:
        out = self.root / "extra.txt"

        class Extra(extensions.ExtensionAPI):
            @property
            def extra(self) -> str:
                return "mine"

        seen: dict = {}

        def factory(**kwargs):
            seen.update(kwargs["config"])
            return Extra(**kwargs)

        write(
            self.root,
            "custom",
            manifest='name = "custom"\nnamespace = "custom"\napi = 1\n\n[setting]\nlimit = 7\n',
            entry="""
from pathlib import Path

def register(api):
    Path(%r).write_text(api.extra)
""" % str(out),
        )

        infos = extensions.load(self.app, roots=[self.root], enabled=["custom"], api_factory=factory)

        self.assertEqual(infos[0].status, "loaded", infos[0].error)
        self.assertEqual(out.read_text(), "mine")
        self.assertEqual(seen, {"limit": 7}, "the factory sees the merged config")


class TheAPI(Tree):
    def test_an_extension_can_register_a_page_on_the_live_app(self) -> None:
        write(
            self.root,
            "paged",
            entry='''
def register(api):
    @api.app.page("/from-extension", title="ext")
    def page(ctx, match):
        return None
''',
        )

        self.load("paged")

        self.assertIn("/from-extension", [path for path, _, _ in self.app.routes.table()])

    def test_a_round_runs_in_registration_order(self) -> None:
        write(
            self.root,
            "round",
            entry='''
def register(api):
    async def first(event):
        return "first"

    async def later(event):
        return "later"

    api.hook("round.point", first)
    api.hook("round.point", later)
''',
        )
        self.load("round")

        self.assertEqual(asyncio.run(self.app.hooks.dispatch("round.point", None)), ["first", "later"])

    def test_exclusive_is_declared_through_the_extension_api(self) -> None:
        write(
            self.root,
            "own",
            entry='''
def register(api):
    async def provider(event):
        return "mine"

    api.hook("own.provider", provider, exclusive=True)
''',
        )
        write(
            self.root,
            "rival",
            entry='''
def register(api):
    async def provider(event):
        return "theirs"

    api.hook("own.provider", provider)
''',
        )

        infos = self.load("own", "rival")

        self.assertEqual([info.status for info in infos], ["loaded", "failed"])
        self.assertIn("own.provider", infos[1].error)


if __name__ == "__main__":
    unittest.main()