"""The generated SDK's gate: the type layer validates the wire, and the profile and the schema agree.

Offline by design — no codegen, no cargo, no browser. Two commands make up this task's gate:

    python3 tools/gen_sdk.py --check              the artifacts on disk match schema + profile
    python3 -m unittest tests.test_sdk_generated  behavior + agreement (this file)

What this file pins, and why each one is here rather than assumed:

- every one of the wire's types parses into *its own* class. The codegen's raw output keyed each arm
  on a synthesised inline class (10 duplicated as `Accrete1..10`, the named classes untagged), so the
  regression is a first-class check.
- an unknown or missing `type` is refused, and so is an unknown key on a value or an out-of-domain
  `scope` (ADR 0031 made the scope a closed set; an open one is what that ADR retires).
- `source` / `sink` are typed `Bind`s (one plain model, not a free-form map) and `FrameAttr`'s
  flattened keys survive a round trip — both were silently dropped by the raw output.
- the profile's keys are exactly the schema's 18 types, the builders expose exactly the profile's
  exposed set, the hidden attribute (`class`) is unreachable, and every builder's defaults are the
  schema's.
"""

from __future__ import annotations

import inspect
import json
import pathlib
import unittest
from unittest import mock

import pydantic

from reflux import sdk
from reflux.sdk import _parse
from reflux.slots import Slot

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema" / "accrete.schema.json").read_text(encoding="utf-8"))
PROFILE = json.loads((ROOT / "profile" / "profile.json").read_text(encoding="utf-8"))
ARMS = [(a["properties"]["type"]["const"], a["$ref"].rsplit("/", 1)[1]) for a in SCHEMA["oneOf"]]
DEFS = SCHEMA["$defs"]


def fill(node: dict):
    """A minimal value for a schema fragment: enough to satisfy `required`, nothing more."""
    if isinstance(node, bool):
        return None
    if "$ref" in node:
        return fill(DEFS[node["$ref"].rsplit("/", 1)[1]])
    for key in ("anyOf", "oneOf"):
        if key in node:
            branches = [b for b in node[key] if b.get("type") != "null" and b != {}]
            return fill(branches[0]) if branches else None
    t = node.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if t == "object":
        return {name: fill(sub) for name, sub in (node.get("properties") or {}).items()
                if name in (node.get("required") or [])}
    if t == "array":
        return []
    if t == "boolean":
        return False
    if t == "integer":
        return 0
    if t == "string":
        return "x"
    return None


def minimal_sample(const: str, cls: str) -> dict:
    defn = DEFS[cls]
    node = {"type": const}
    for name in defn.get("required") or []:
        node[name] = fill((defn.get("properties") or {})[name])
    return node


def contains(small, big, path="") -> None:
    """Every key/value the minimal node states must survive the round trip unchanged."""
    if isinstance(small, dict):
        for k, v in small.items():
            assert k in big, f"{path}/{k} disappeared"
            contains(v, big[k], f"{path}/{k}")
    elif isinstance(small, list):
        assert len(small) == len(big), f"{path}: list length changed"
        for i, v in enumerate(small):
            contains(v, big[i], f"{path}/{i}")
    else:
        assert small == big, f"{path}: {small!r} became {big!r}"


class UnionTest(unittest.TestCase):
    def test_every_type_parses_into_its_own_class(self):
        for const, cls in ARMS:
            with self.subTest(type=const):
                sample = minimal_sample(const, cls)
                node = sdk.parse(sample)
                self.assertEqual(type(node).__name__, cls)
                self.assertEqual(sdk.dump(node)["type"], const)

    def test_the_regression_the_codegen_had(self):
        """`{"type": "frame"}` used to land on a synthesised copy; the tag is what makes this true."""
        for const, cls in (("frame", "Frame"), ("tiles", "Tiles"),
                           ("picker", "Picker"), ("entry", "Entry"), ("svg", "Svg")):
            with self.subTest(type=const):
                sample = minimal_sample(const, cls)
                if const != "picker":  # ADR 0082: a picker no longer carries children
                    sample["children"] = []
                node = sdk.parse(sample)
                self.assertEqual(type(node).__name__, cls)

    def test_round_trip_keeps_what_the_wire_said(self):
        for const, cls in ARMS:
            with self.subTest(type=const):
                sample = minimal_sample(const, cls)
                contains(sample, sdk.dump(sdk.parse(sample)), const)

    def test_unknown_or_missing_type_is_refused(self):
        for bad in ({"type": "nope"}, {"children": []}, {"type": "Frame"}):
            with self.subTest(node=bad):
                with self.assertRaises(pydantic.ValidationError):
                    sdk.parse(bad)

    def test_a_read_is_a_source_and_a_write_is_a_sink(self):
        """ADR 0039: two directions, two shapes — a read has slot/default, a write has dest."""
        reads = {
            "constant": {"default": "x"},
            "slot": {"name": "notice"},
            "both": {"name": "draft", "scope": "both"},
            "local+path": {"name": "chan", "scope": "local", "path": "$.data"},
            "whole": {"name": "s", "scope": "local", "default": "0", "path": "$.n"},
        }
        for name, entry in reads.items():
            with self.subTest(read=name):
                node = sdk.parse({"type": "input", "slot": {"value": entry}})
                self.assertEqual(sdk.dump(node)["slot"]["value"], entry)
        writes = {
            "dest": {"name": "save"},
            "both": {"name": "draft", "scope": "both"},
            "local+merge": {"name": "chan", "scope": "local", "merge": True},
        }
        for name, entry in writes.items():
            with self.subTest(write=name):
                node = sdk.parse({"type": "loom", "dest": {"value": entry}})
                self.assertEqual(sdk.dump(node)["dest"]["value"], entry)
        # The two directions do not borrow each other's words.
        for bad in (
            {"type": "input", "slot": {"value": {"dest": "s"}}},
            {"type": "input", "slot": {"value": {"kind": "source"}}},
            {"type": "loom", "dest": {"value": {"slot": "s"}}},
            {"type": "loom", "dest": {"value": {"name": "s", "default": "x"}}},
        ):
            with self.subTest(node=bad):
                with self.assertRaises(pydantic.ValidationError):
                    sdk.parse(bad)
        # A field has no exit of its own any more (ADR 0032 §2, revised): `sink` is not its field.
        with self.assertRaises(pydantic.ValidationError):
            sdk.parse({"type": "input", "tag": "f", "sink": {"dest": "s"}})
        # The scope is closed: a typo is an error, not a new namespace.
        with self.assertRaises(pydantic.ValidationError):
            sdk.parse({"type": "input", "slot": {"value": {"name": "s", "scope": "loca"}}})

    def test_position_attrs_survive(self):
        """serde's #[flatten] hides left/right/top/bottom from `properties`; they are wire fields."""
        node = sdk.frame(sdk.text("x"), left="10px", top="2px")
        self.assertEqual(sdk.dump(node)["attrs"], {"left": "10px", "top": "2px"})

    def test_frame_head_open_and_place(self):
        """ADR 0089: frame carries the head/open/place axes and no panel node exists."""
        node = sdk.frame(sdk.text("body"), head=sdk.text("head"), open={"toggle": False},
                         place="viewport", dismiss=True)
        wire = sdk.dump(node)
        self.assertEqual(wire["head"]["type"], "text")
        self.assertEqual(wire["attrs"]["open"], {"toggle": False})
        self.assertEqual(wire["attrs"].get("place"), "viewport")
        self.assertTrue(wire["attrs"].get("dismiss"))
        self.assertTrue(sdk.dump(sdk.frame(open=True))["attrs"]["open"])
        self.assertEqual(sdk.dump(sdk.frame(open=sdk.Source(slot="modal")))["slot"]["open"],
                         {"name": "modal", "scope": "remote"})
        self.assertEqual(sdk.dump(sdk.frame(open=Slot("modal")))["slot"]["open"],
                         {"name": "modal"})


class ProfileTest(unittest.TestCase):
    def test_profile_covers_the_schema_exactly(self):
        self.assertEqual(sorted(PROFILE["types"]), sorted(const for const, _ in ARMS))

    def test_builders_are_exactly_the_exposed_set(self):
        exposed = sorted(const for const, _ in ARMS if PROFILE["types"][const]["expose"])
        self.assertEqual(sorted(sdk.builders.__all__), exposed)
        for const in exposed:
            self.assertTrue(callable(getattr(sdk, const)), const)

    def test_the_hidden_attr_is_unreachable(self):
        # `style` is host-owned: no builder keyword, no free inline style. `class` is a normal
        # builder keyword (`classes`) and its list reaches the wire as it is.
        with self.assertRaises(TypeError):
            sdk.frame(style={"padding": "2px"})
        self.assertEqual(sdk.dump(sdk.text("x", classes=["free-form"]))["attrs"], {"class": ["free-form"]})
        self.assertEqual(
            sdk.dump(sdk.link("x", href="/a", classes="is-hover-line edge-bottom primary"))["attrs"],
            {"class": ["is-hover-line", "edge-bottom", "primary"], "href": "/a"},
        )
        # A preset bundle and explicit classes compose: preset first, explicit after.
        self.assertEqual(
            sdk.dump(sdk.text("x", variant="muted", classes=["rx-custom"]))["attrs"]["class"],
            ["rx-muted", "rx-custom"],
        )
        self.assertEqual(PROFILE["hidden_attrs"], ["style"])
        # `selector` is not hidden: ADR 0031 §4 makes it an entry's field name, so it is data.
        self.assertEqual(sdk.dump(sdk.text("x", role="name"))["attrs"], {"role": "name"})

    def test_the_token_lane_is_a_closed_set_of_names(self):
        """`variant=` is a name the profile declares; the class behind it is the profile's."""
        node = sdk.text("Title", variant="heading-2")
        self.assertEqual(sdk.dump(node)["attrs"], {"class": ["rx-heading-2"]})
        self.assertEqual(sdk.dump(sdk.frame(sdk.text("x"), variant="card"))["attrs"], {"class": ["box", "is-card"]})
        # A variant bundle splits into one class per name on the wire — the wire's `class` is a
        # list of classes, not a list of space-joined strings.
        bar = sdk.dump(sdk.frame(sdk.text("x"), variant="nav-bar"))["attrs"]
        self.assertEqual(
            bar["class"],
            ["pad-x-lg", "primary", "fill", "nav-bar"],
        )
        self.assertEqual(sdk.dump(sdk.link("对话", href="/chat"))["attrs"], {"href": "/chat"})
        chat = sdk.dump(sdk.tiles(variant="chat"))["attrs"]
        self.assertEqual(chat["class"], ["box", "ac-stretch", "gap"])
        with self.assertRaises(ValueError) as caught:
            sdk.text("x", variant="heading-9")
        self.assertIn("heading-1", str(caught.exception))  # the refusal lists the set

    def test_only_declared_types_offer_a_variant(self):
        """`variant=` is a preset sugar: present only where the profile declares presets."""
        self.assertIn("variant", inspect.signature(sdk.text).parameters)
        self.assertNotIn("variant", inspect.signature(sdk.image).parameters)
        # Every declared token belongs to a type the builders expose, and vice versa.
        self.assertEqual(sorted(PROFILE["tokens"]), ["frame", "text", "tiles"])
        for tag, variants in PROFILE["tokens"].items():
            self.assertTrue(PROFILE["types"][tag]["expose"], tag)
            self.assertTrue(variants, tag)
            self.assertTrue(all(isinstance(v, str) and v for v in variants.values()), tag)
        # `classes=` is on every exposed builder whose attrs carry a class field.
        for const in ("frame", "text", "tiles", "link", "image", "button"):
            self.assertIn("classes", inspect.signature(getattr(sdk, const)).parameters, const)

    def test_builder_defaults_are_the_schema_defaults(self):
        for const, cls in ARMS:
            entry = PROFILE["types"][const]
            if not entry["expose"]:
                continue
            params = inspect.signature(getattr(sdk, const)).parameters
            defn = DEFS[cls]
            for name, sub in (defn.get("properties") or {}).items():
                if name != "attrs":
                    continue
                for attr_def in _refs(sub):
                    for attr, attr_schema in (DEFS[attr_def].get("properties") or {}).items():
                        if attr in PROFILE["hidden_attrs"]:
                            continue
                        if attr not in params:
                            continue
                        with self.subTest(type=const, attr=attr):
                            self.assertEqual(params[attr].default, attr_schema.get("default", None) if isinstance(attr_schema, dict) else None)

    def test_a_constant_is_a_source_default(self):
        """`text("hi")` and `text(source="hi")` are the same node — a constant is not a channel."""
        self.assertEqual(sdk.dump(sdk.text("hi")),
                         {"slot": {"value": {"default": "hi"}}, "type": "text"})
        self.assertEqual(sdk.dump(sdk.text(source="hi")),
                         {"slot": {"value": {"default": "hi"}}, "type": "text"})
        # A slot with a fallback is what the wire means by `{name, default}`, so both is one value.
        self.assertEqual(sdk.dump(sdk.text("untitled", source=Slot("draft")))["slot"]["value"],
                         {"default": "untitled", "name": "draft"})
        self.assertEqual(sdk.dump(sdk.image("/static/logo.svg"))["slot"]["value"],
                         {"default": "/static/logo.svg"})

    def test_a_slot_is_a_name_written_once(self):
        self.assertEqual(sdk.dump(sdk.text(source=Slot("title")))["slot"]["value"],
                         {"name": "title"})
        # A bare string is not a second spelling of a slot: take the handle, or say `sdk.Source(slot=…)`.
        with self.assertRaises(TypeError):
            sdk.frame(source="title")

    def test_each_direction_reaches_the_wire_where_it_belongs(self):
        # A field has one type and no exit of its own (ADR 0032 §2, revised 2026-11-24): the value
        # it holds is named by `tag`, its exit is the loom's, and its kind is `kind`.
        self.assertEqual(sdk.dump(sdk.input(tag="name", source=Slot("prefill")))["slot"]["value"],
                         {"name": "prefill"})
        typed = sdk.dump(sdk.input(tag="password", kind="password"))
        self.assertEqual(typed["attrs"]["kind"], "password")
        self.assertNotIn("sink", typed)
        with self.assertRaises(TypeError):
            sdk.input(tag="name", sink="save")  # a field has no sink to give
        # The write belongs to the loom: the one node that owns an exit for its fields and its
        # button. A button is not a party to the send (ADR 0039 §2a), so it refuses one.
        with self.assertRaises(TypeError):
            sdk.button("提交", sink="submit")  # a button has no exit of its own
        self.assertEqual(sdk.dump(sdk.loom(sink="compose"))["dest"]["value"],
                         {"name": "compose", "scope": "remote"})
        # A local landing is the loom's too: one draw, one write, the reset still applies.
        local = sdk.dump(sdk.loom(sink=sdk.Sink(dest="__CONFIG__", scope="local", merge=True)))
        self.assertEqual(local["dest"]["value"], {"merge": True, "name": "__CONFIG__", "scope": "local"})
        self.assertEqual(sdk.dump(sdk.picker(options=Slot("rows")))["slot"]["options"],
                         {"name": "rows"})
        self.assertEqual(sdk.dump(sdk.input(placeholder="写点什么"))["slot"]["placeholder"],
                         {"default": "写点什么"})
        # A channel a type does not accept is not a keyword of its builder — refused where it is built.
        self.assertEqual(sdk.dump(sdk.tiles(tree=True, sink="x"))["dest"]["value"],
                         {"name": "x", "scope": "remote"})
        for call in (lambda: sdk.text(sink="x"), lambda: sdk.loom(source="x")):
            with self.assertRaises(TypeError):
                call()

    def test_a_loom_packs_its_fields(self):
        """ADR 0032: fields are named by `tag`, the loom owns the sink, `submit` is its timing."""
        node = sdk.loom(
            sdk.input(tag="name"),
            sdk.input(tag="body", multiline=True),
            sink="compose",
        )
        wire = sdk.dump(node)
        self.assertEqual(wire["dest"]["value"], {"name": "compose", "scope": "remote"})
        self.assertEqual([(child["tag"], (child.get("attrs") or {}).get("multiline")) for child in wire["children"]],
                         [("name", None), ("body", True)])
        self.assertNotIn("attrs", wire)  # absent `submit` means the wire default, `[enter]`
        # A bare string and a one-item list are the same set; both reach the wire as a list.
        self.assertEqual(sdk.dump(sdk.loom(submit="change"))["attrs"], {"submit": ["change"]})
        self.assertEqual(sdk.dump(sdk.loom(submit=["enter", "button"]))["attrs"],
                         {"submit": ["enter", "button"]})
        # A field's own value is a read (placeholder), and it has no write to carry.
        field = sdk.dump(sdk.input(tag="note", placeholder="写点什么"))
        self.assertEqual(field["slot"]["placeholder"], {"default": "写点什么"})
        self.assertNotIn("sink", field)
        # `multiline` is a layout of `input`, not a type of its own.
        self.assertFalse(hasattr(sdk, "textarea"))

    def test_a_value_carries_its_scope_and_path(self):
        # ADR 0031 §1: scope rides the value, so a local read is a `Source`, not a second keyword.
        self.assertEqual(
            sdk.dump(sdk.text(source=sdk.Source(slot="chan", scope="local", path="$.data")))["slot"]["value"],
            {"name": "chan", "path": "$.data", "scope": "local"},
        )
        self.assertEqual(sdk.dump(sdk.text(source=sdk.Source(slot="chan")))["slot"]["value"],
                         {"name": "chan", "scope": "remote"})
        with self.assertRaises(pydantic.ValidationError):
            sdk.text(source=sdk.Source(slot="chan", scope="loca"))
        # A write's word on a read is not a spelling of it: `dest` belongs to the other direction
        # and is refused by the model, not quietly dropped (ADR 0039).
        with self.assertRaises(pydantic.ValidationError):
            sdk.text(source=sdk.Source(dest="chan"))

    def test_a_field_says_how_often_it_is_heard(self):
        # ADR 0032 §8: one window, one way — `debounce` or `throttle`, never both, and absent means the
        # reader's 250 ms default (the wire does not spell it out).
        field = sdk.input(tag="q", emit=sdk.Emit(sdk.Debounce(debounce=300)))
        self.assertEqual(sdk.dump(field)["attrs"]["emit"], {"debounce": 300})
        self.assertEqual(
            sdk.dump(sdk.input(tag="q", emit=sdk.Emit(sdk.Throttle(throttle=50))))["attrs"]["emit"],
            {"throttle": 50},
        )
        self.assertNotIn("emit", (sdk.dump(sdk.input(tag="q")).get("attrs") or {}))
        # The same window in both shapes is not a shape: the model refuses it, and so does the schema.
        with self.assertRaises(pydantic.ValidationError):
            sdk.input(tag="q", emit={"debounce": 1, "throttle": 2})
        with self.assertRaises(pydantic.ValidationError):
            sdk.input(tag="q", emit={"debounce": -1})

    def test_children_come_through(self):
        node = sdk.frame(sdk.text("a"), sdk.text("b"))
        self.assertEqual([n["type"] for n in sdk.dump(node)["children"]], ["text", "text"])
        self.assertIsNone(sdk.dump(sdk.frame()).get("children"))  # an empty container is noise, not a frame
        grid = sdk.tiles(sdk.entry(sdk.text("a", role="name")), fields=[{"key": "name"}],
                         source=Slot("rows"))
        wire = sdk.dump(grid)
        self.assertEqual([n["type"] for n in wire["children"]], ["entry"])
        self.assertEqual(wire["children"][0]["children"][0]["attrs"], {"role": "name"})

    def test_label_controls_take_children_beside_the_positional_value(self):
        """ADR 0077: button/link keep the positional string as `source.default` and take label
        nodes as `children` (upload and stamp are exposed now; upload's bytes travel through the
        host's `hooks.upload` and stamp names a template)."""
        glyph = sdk.text("↑")
        for node, cls in (
            (sdk.button("发送", children=[glyph, sdk.text("Send")]), sdk.types.Button),
            (sdk.link("打开", href="/x", children=[glyph, sdk.text("Open")]), sdk.types.Link),
        ):
            wire = sdk.dump(node)
            self.assertIsInstance(node, cls)
            self.assertEqual(
                wire["slot"]["value"]["default"], "发送" if isinstance(node, sdk.types.Button) else "打开"
            )
            self.assertEqual([n["type"] for n in wire["children"]], ["text", "text"])
            self.assertEqual(wire["children"][0]["slot"]["value"]["default"], "↑")
        self.assertNotIn("children", sdk.dump(sdk.button("plain")))
        self.assertNotIn("children", sdk.dump(sdk.link("plain", href="/x")))

    def test_input_takes_inline_children_inside_its_box(self):
        """ADR 0082: an input's `children` is inline content inside the field box beside the
        value channel (`source`/`tag`); a picker no longer takes `children` at all."""
        chip = sdk.frame(sdk.text("rust"), sdk.text("×"), horizontal=True)
        node = sdk.input(tag="q", children=[chip], source=Slot("draft"))
        wire = sdk.dump(node)
        self.assertIsInstance(node, sdk.types.Input)
        self.assertEqual([n["type"] for n in wire["children"]], ["frame"])
        self.assertEqual(wire["children"][0]["children"][0]["slot"]["value"]["default"], "rust")
        self.assertEqual(wire["slot"]["value"]["name"], "draft")
        self.assertNotIn("children", sdk.dump(sdk.input(tag="q")))
        # The wire refuses a child outside the union, and so does the model.
        with self.assertRaises(pydantic.ValidationError):
            sdk.input(tag="q", children=["not a node"])
        with self.assertRaises(pydantic.ValidationError):
            sdk.parse({"type": "input", "children": [{"type": "nope"}]})
        # Picker children are the default option rows (ADR 0115), not the field's layout.
        picker = sdk.parse({"type": "picker", "children": [{"type": "text", "slot": {"value": {"default": "A"}}}]})
        self.assertEqual(len(picker.children), 1)

    def test_a_grid_is_tiles_with_typed_attrs(self):
        """ADR 0031 §4 / 0035 / 0099: `fields` projects an entry's fields; `dir`, `overflow`, `window`, `step`,
        `header` are their own shapes."""
        node = sdk.tiles(
            dir="row",
            overflow="grow",
            window={"size": 2},
            step={"timer": 4000},
            header={"role": "grid-head", "layers": 2},
            fields=[{"key": "name", "title": "Name"}, {"key": "qty", "align": "end"}],
        )
        self.assertEqual(sdk.dump(node)["attrs"], {
            "dir": "row",
            "fields": [{"key": "name", "title": "Name"}, {"key": "qty", "align": "end"}],
            "header": {"layers": 2, "role": "grid-head"},
            "step": {"timer": 4000},
            "window": {"size": 2},
            "overflow": "grow",
        })
        # The stepper's other arm, and the closures: a bad direction, overflow, window or alignment is
        # refused at construction.
        self.assertEqual(sdk.dump(sdk.tiles(overflow="wrap-reverse", step={"slot": "page"}))["attrs"],
                         {"step": {"slot": "page"}, "overflow": "wrap-reverse"})
        for bad in (lambda: sdk.tiles(dir="both"), lambda: sdk.tiles(overflow="sideways"),
                    lambda: sdk.tiles(step={"ticks": 1}), lambda: sdk.tiles(window={"size": 0}),
                    lambda: sdk.tiles(fields=[{"key": "a", "align": "middle"}]),
                    lambda: sdk.tiles(header={"role": "h", "layers": 3})):
            with self.assertRaises(pydantic.ValidationError):
                bad()


class TreePreparationTest(unittest.TestCase):
    def test_each_node_is_assembled_once_across_child_regions(self):
        """The parse walk must not revisit child regions: one call per node, not per ancestor."""
        tree = {
            "type": "frame",
            "children": [
                {
                    "type": "frame",
                    "head": {"type": "text", "value": "h"},
                    "item": {"type": "frame", "children": [{"type": "text", "value": "t"}]},
                    "roles": [{"type": "text", "value": "r"}],
                }
            ],
        }
        calls = 0
        original = _parse._assemble_node

        def counting(node):
            nonlocal calls
            calls += 1
            return original(node)

        with mock.patch.object(_parse, "_assemble_node", counting):
            _parse._prepare_tree(tree)
        self.assertEqual(calls, 6)

    def test_builder_closure_chain_assembles_each_node_once(self):
        """A builder node must not re-walk a landing-bearing child subtree at every ancestor."""
        def sink(ctx):
            pass

        calls = 0
        original = _parse._assemble_node

        def counting(node):
            nonlocal calls
            calls += 1
            return original(node)

        with mock.patch.object(_parse, "_assemble_node", counting):
            node = sdk.text("leaf")
            for _ in range(80):
                node = sdk.frame(node, sink=sink)
            node = sdk.frame(node)
        self.assertEqual(calls, 82)
        self.assertTrue(_parse._carries_landing(node))

    def test_prepare_tree_does_not_recurse(self):
        root = {"type": "frame"}
        node = root
        for _ in range(1500):
            child = {"type": "frame"}
            node["children"] = [child]
            node = child
        prepared = _parse._prepare_tree(root)
        depth = 0
        cursor = prepared
        while cursor.get("children"):
            depth += 1
            cursor = cursor["children"][0]
        self.assertEqual(depth, 1500)
        self.assertFalse(_parse._carries_landing(prepared))

    def test_legacy_keywords_fold_in_deep_child_regions(self):
        """Every region (children/head/item/roles) reaches the folder at any depth."""
        node: dict = {"type": "text", "source": "leaf"}
        for i in range(20):
            child: dict = {
                "type": "frame",
                "source": f"s{i}",
                "sink": f"d{i}",
                "open": {"toggle": False},
            }
            region = ("children", "head", "item", "roles")[i % 4]
            if region in ("children", "roles"):
                child[region] = [node]
            else:
                child[region] = node
            node = child

        prepared = _parse._prepare_tree(node)
        seen = []

        def walk(value):
            if isinstance(value, dict):
                seen.append(value)
                for key in ("children", "head", "item", "roles"):
                    if key in value:
                        walk(value[key])
            elif isinstance(value, list):
                for item in value:
                    walk(item)

        walk(prepared)
        self.assertEqual(len(seen), 21)
        for item in seen:
            self.assertNotIn("source", item)
            self.assertNotIn("sink", item)
            self.assertIn("value", item.get("slot", {}))
            if item["type"] == "frame":
                self.assertEqual(item.get("attrs", {}).get("open"), {"toggle": False})
                self.assertIn("value", item.get("dest", {}))


def _refs(node: dict) -> list[str]:
    out: list[str] = []
    if "$ref" in node:
        out.append(node["$ref"].rsplit("/", 1)[1])
    for key in ("anyOf", "oneOf", "allOf"):
        for sub in node.get(key) or ():
            out += _refs(sub)
    return out


if __name__ == "__main__":
    unittest.main()