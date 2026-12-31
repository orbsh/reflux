#!/usr/bin/env python3
"""Generate the Python SDK from accrete's schema and reflux's profile.

    schema/accrete.schema.json   the wire's snapshot (tools/sync_schema.py refreshes it)
    profile/profile.json         reflux-side selection, defaults, tokens — no type definitions
        ↓ datamodel-codegen (pinned) — the off-the-shelf JSON-Schema consumer: the type layer
        ↓ post-pass — the repairs that output needs (below)
    reflux/sdk/types.py          one class per wire type, plus the discriminated `Accrete` union
    reflux/sdk/builders.py       the constructor surface: one function per exposed type

    python3 tools/gen_sdk.py            write both artifacts
    python3 tools/gen_sdk.py --check    exit 1 when the disk copies drift from schema + profile

Repairs applied to the codegen's output — each one is a measured defect of that output, not a taste:

  1. `type` tags and a discriminated root union. The codegen keys each arm on a synthesised inline
     class instead: 10 arms were duplicated as `Accrete1..10` (the copy carries the `type` const, the
     named class is left untagged and unreferenced) and the other 15 named classes carry no tag at
     all, so a node built from one has no discriminator. We tag all 25 named classes and build the
     union over them.
  2. `Scope` is a closed set, not an enum type: the wire's `remote | local | both` becomes the
     `Literal` alias `Scope` (ADR 0031 §1 — an open value domain is the mistake that ADR retires),
     and `Source.scope` / `Sink.scope` default to `'remote'`, so a value with no scope named is the
     authoritative one rather than an absent field. Both models come out of the codegen whole
     (`Source`: `default / path / scope / slot`, `Sink`: `dest / path / scope` — ADR 0039) —
     nothing to rebuild there.
  3. `FrameAttr` gains the flattened `left`/`right`/`top`/`bottom` keys. serde's `#[flatten]` hides
     them from `properties` (they arrive in `allOf`), so the codegen emitted only the named fields
     plus two unreferenced fragments (`FrameAttr1`, `FrameAttr2`) — a frame's positioning
     deserialized as silently dropped.
  4. A stable header. The codegen's own header carries a timestamp, which would make a drift gate
     report a difference on every run.
"""

from __future__ import annotations

import argparse
import ast
import json
import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import gen_rust
import vocabulary

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "schema" / "accrete.schema.json"
PROFILE_PATH = ROOT / "profile" / "profile.json"
SDK_DIR = ROOT / "reflux" / "sdk"
TYPES_PATH = SDK_DIR / "types.py"
BUILDERS_PATH = SDK_DIR / "builders.py"
CODEGEN = "datamodel-code-generator==0.85.0"

REGEN = "Regenerate: python3 tools/gen_sdk.py      Verify: python3 tools/gen_sdk.py --check"

TYPES_HEADER = f'''"""GENERATED from schema/accrete.schema.json by tools/gen_sdk.py — do not edit.

The wire's types: one class per accrete type, plus the `Accrete` union discriminated on `type` and
the two address models the channels carry (ADR 0031/0039: a read is a `Source` with a slot, a
write a `Sink` with a `dest`, and both carry a closed `Scope`).
Field names are the wire's names (`class_` carries the alias `class`); a value that is `None` is
absent on this wire.

{REGEN}
"""
'''

BUILDERS_HEADER = f'''"""GENERATED from schema/accrete.schema.json + profile/profile.json by tools/gen_sdk.py — do not edit.

The constructor surface: one function per type the profile exposes, named after the wire's own
`type` value. Which arguments are positional, which channels exist (`source` in, `sink` out), and
what is hidden is decided by the profile; annotations and defaults come from the schema. Every
builder validates through the type layer before returning, so a node that contradicts the wire is
refused at construction.

A channel takes its address model whole — a `Source` on a read (slot / scope / path / default), a
`Sink` on a write (dest / scope / path) — a `Slot`, or a bare value: on a read a bare value is the
constant `{{"default": …}}`, on a write it is a `dest` name.
`scope` is never a builder keyword — it belongs to the address, and a node with two channels would
otherwise have one `scope=` meaning two different things.

{REGEN}
"""
'''

TYPES_IMPORTS = """from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, RootModel, conint


# ADR 0031 §1: where a value is authoritative is a closed enumeration, not a namespace.
Scope = Literal['remote', 'local', 'both']
"""

BUILDERS_IMPORTS = """from __future__ import annotations

from typing import Any

from ._parse import as_classes, as_open, as_set, as_sink, as_source, drop_none, parse_node, token_attrs
from .types import *  # noqa: F403 — the wire's names are the SDK's names
from .types import Accrete
"""

ANON = re.compile(r"^Accrete\d+$")
# Dropped and rebuilt by the post-pass: the codegen's root RootModel (we emit the union alias
# instead) and the two fragments it hoisted out of FrameAttr's flattened union.
REBUILT = {"Accrete", "FrameAttr1", "FrameAttr2"}
SCOPE = ("remote", "local", "both")


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text())


def arm_list(schema: dict) -> list[tuple[str, str]]:
    """(the wire's `type` value, the `$defs` name behind it), in the schema's own order."""
    return [(a["properties"]["type"]["const"], a["$ref"].rsplit("/", 1)[1]) for a in schema["oneOf"]]


def walk(node: dict):
    yield node
    for key in ("anyOf", "oneOf", "allOf"):
        for sub in node.get(key) or ():
            yield from walk(sub)


def flattened_properties(defn: dict) -> list[str]:
    """Property names hiding inside `allOf` (serde's `#[flatten]`): flat siblings on the wire."""
    names: list[str] = []
    for entry in defn.get("allOf") or ():
        for variant in walk(entry):
            for name in (variant.get("properties") or {}):
                if name not in names:
                    names.append(name)
    return names


class Block:
    __slots__ = ("bases", "body", "header", "name")

    def __init__(self, name: str, header: str, body: list[str], bases: tuple[str, ...] = ()):
        self.name, self.header, self.body, self.bases = name, header, body, bases

    @property
    def text(self) -> list[str]:
        return [self.header, *self.body]


def class_blocks(src: str) -> list[Block]:
    """Every top-level class, located by ast and cut by line (so the body text stays verbatim)."""
    lines = src.splitlines()
    blocks: list[Block] = []
    for node in ast.parse(src).body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = tuple(ast.unparse(base) for base in node.bases)
        end = node.end_lineno or node.lineno
        blocks.append(Block(node.name, lines[node.lineno - 1], lines[node.lineno : end], bases))
    return blocks


def codegen(schema_path: pathlib.Path, dest: pathlib.Path) -> None:
    try:
        out = subprocess.run(
            ["uvx", "-q", "--from", CODEGEN, "datamodel-codegen",
             "--input", str(schema_path), "--input-file-type", "jsonschema", "--output", str(dest)],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as e:
        raise SystemExit(f"cannot run uvx: {e} — {CODEGEN} is fetched by uvx (first run needs network)") from e
    if out.returncode != 0 or not dest.exists():
        tail = out.stderr.decode(errors="replace").strip().splitlines()[-6:]
        raise SystemExit("datamodel-codegen failed:\n  " + "\n  ".join(tail))


def enum_default(line: str, enums: set[str]) -> str:
    """A string default on an enum-typed field → the enum member (the codegen emits `= 'render'`).

    Left alone, pydantic serializes that field through the enum's schema and warns; the member is
    what the wire means.
    """
    m = re.match(r"^(\s+\w+: ([\w.]+)(?: \| None)? = )'([^']*)'$", line)
    if m and m.group(2) in enums:
        return f"{m.group(1)}{m.group(2)}({m.group(3)!r})"
    return line


def repair(src: str, schema: dict, profile: dict) -> str:
    """datamodel-codegen's output → the type layer we ship (module docstring, repairs 1-4)."""
    arms = arm_list(schema)
    defs = schema["$defs"]
    const_of = {name: const for const, name in arms}
    scope = tuple((defs.get("Scope") or {}).get("enum") or ())
    if scope != SCOPE:
        # The alias in TYPES_IMPORTS is written out, not generated: if the wire's closed set moves,
        # this is where the generator refuses rather than shipping a stale domain.
        raise SystemExit(f"schema Scope is {scope or 'absent'}, the generator writes {SCOPE}")
    blocks_all = class_blocks(src)
    enums = {block.name for block in blocks_all if "Enum" in block.bases} - {"Scope"}
    kept: list[Block] = []

    for block in blocks_all:
        if ANON.fullmatch(block.name) or block.name in REBUILT | {"Scope"}:
            continue
        body = list(block.body)
        if block.name in const_of and not any(re.match(r"\s+type:", ln) for ln in body):
            tag = repr(const_of[block.name])
            body.append(f"    type: Literal[{tag}] = {tag}")
        if block.name == "FrameAttr":
            for name in flattened_properties(defs["FrameAttr"]):
                body.append(f"    {name}: str | None = None")
        if block.name in ("Source", "Sink"):
            # ADR 0031 §1: absent scope means the side that owns the session. The wire leaves the
            # field optional; the model says what absence *means*, so a dump is the same frame
            # whoever built it. Both directions carry a scope, so both get the default (ADR 0039
            # split the one `Bind` in two; the scope rule did not change with it).
            body = [
                re.sub(r"^(\s+)scope: Scope \| None = None$", r"\1scope: Scope = 'remote'", ln)
                for ln in body
            ]
        body = [enum_default(ln, enums) for ln in body]
        kept.append(Block(block.name, block.header, body, block.bases))

    names = [block.name for block in kept] + ["Accrete", "Scope"]
    parts = [TYPES_IMPORTS, f"__all__ = {json.dumps(names)}", ""]
    parts += [ln for block in kept for ln in ("", "", *block.text)]

    union = " | ".join(name for _, name in arms)
    parts += [
        "",
        "",
        "# The root union, discriminated on `type`: each arm is one of the classes above, so a node",
        "# validates into its own class (no wrapper to unwrap) and an unknown `type` is refused.",
        f"Accrete = Annotated[Union[{union}], Field(discriminator='type')]",
        "",
        "",
        "# Forward references (`children: list[Accrete]`) resolve here, now that the aliases exist.",
    ]
    parts += [f"{block.name}.model_rebuild()" for block in kept if "BaseModel" in block.bases]
    return "\n".join(parts) + "\n"


def annotation(node: dict) -> str:
    """A JSON-Schema fragment → a Python annotation (only the shapes this schema uses).

    A `$ref` to a union is annotated with the shapes a *caller* may pass, not just the model: this signature is
    what a person writes (`kind="text"`, `kind={"type": "number", …}`), and the model still validates it.
    """
    if "$ref" in node:
        return node["$ref"].rsplit("/", 1)[1]
    for key in ("anyOf", "oneOf"):
        if key in node:
            return " | ".join(annotation(sub) for sub in node[key])
    t = node.get("type")
    nullable = False
    if isinstance(t, list):
        nullable = "null" in t
        t = next((x for x in t if x != "null"), None)
    base = {
        "string": "str",
        "boolean": "bool",
        "integer": "int",
        "number": "float",
        "object": "dict[str, Any]",
        "null": "None",
    }.get(t, "Any")
    if "array" == t:
        base = f"list[{annotation(node['items'])}]" if node.get("items") else "list[Any]"
    if nullable and base != "Any":
        base = f"{base} | None"
    return base


def literal(node: dict) -> str | None:
    return repr(node["default"]) if "default" in node else None


def attrs_def_name(defn: dict) -> str | None:
    for sub in walk((defn.get("properties") or {}).get("attrs") or {}):
        if "$ref" in sub:
            return sub["$ref"].rsplit("/", 1)[1]
    return None


def param(name: str, annotation_text: str, default: str | None = None) -> str:
    return f"{name}: {annotation_text}" + (f" = {default}" if default is not None else " = None")


def builders_text(models: list) -> str:
    """The constructor surface: one function per exposed type, formatted from the vocabulary."""
    exposed = sorted(model.wire for model in models)
    parts = [BUILDERS_IMPORTS, "", f"__all__ = {json.dumps(exposed)}", ""]

    for model in models:
        head: list[str] = []
        if model.positional == "children":
            head.append("*children: Accrete")
        elif model.positional == "value":
            head += ["value: Any = None", "*"]
        else:
            head.append("*")
        keywords = [param(p.kwarg, p.annotation, p.default) for p in model.params]
        if model.children and model.positional != "children":
            keywords.append("children: list[Accrete] | None = None")

        # One keyword per attribute; a set-valued one (`submit`) takes the wire's two spellings
        # (bare string / list) and writes the list, so the frame has one shape. `class` is the
        # Python-reserved wire key: its keyword is `classes` and it lands under `class`.
        def expr(p) -> str:
            if p.rkind == "strlist":
                value = f"as_classes({p.kwarg})" if p.wire == "class" else f"as_set({p.kwarg})"
            elif p.wire == "open":
                value = f"as_open({p.kwarg})"
            else:
                value = p.kwarg
            if p.wire != p.kwarg:
                return f"**{{{p.wire!r}: {value}}}"
            return f"{p.kwarg}={value}"

        attrs_kw = ", ".join(expr(p) for p in model.attrs if p.lane == "attrs")
        bags = [p for p in model.attrs if p.lane == "attrsbag"]
        if bags:
            # A node whose attrs are a free-form bag (ADR 0059): the page hands the map over as it
            # is, under the wire's word. Such a node has no token lane — `variant=` needs keys the
            # schema can name, and this class names none.
            attrs = ""  # the parameter already carries the wire's word; nothing to build
        elif model.attrs and model.variants:
            attrs = f"    attrs = token_attrs(drop_none({attrs_kw}), variant, {model.wire!r})"
        elif model.variants:
            attrs = f"    attrs = token_attrs(None, variant, {model.wire!r})"
        elif model.attrs:
            attrs = f"    attrs = drop_none({attrs_kw})"
        else:
            attrs = "    attrs = None"

        # One line per channel (ADR 0031 §2): a Source, a Sink, a Slot, or a bare value. A read's bare value
        # is the constant `{default: …}` when the profile says this type has one; the positional
        # `value` *is* that constant, so it is folded in here rather than emitted twice.
        channels: list[str] = []
        for channel in model.channels:
            # A channel is either the one write (sink) or a read; reads are told apart by their own
            # name (e.g. `source`, `data`, `open`), so a read never falls into the write branch.
            if channel.name == "sink":
                channels.append("    sink = as_sink(sink)")
            else:
                merge = ", default=value" if model.positional == "value" else ""
                latch = "" if channel.default else ", constants=False"
                channels.append(f"    {channel.name} = as_source({channel.name}{merge}{latch})")
        # The node's own named second values (options / select / placeholder): a read of their own.
        # Frame.open is a mixed union (bool | {toggle} | Source): only a Slot/Source is converted.
        values = [
            f"    {p.kwarg} = as_open({p.kwarg})" if p.wire == "open" else f"    {p.kwarg} = as_source({p.kwarg})"
            for p in model.values
        ]

        node_args = [f"type={model.wire!r}", "attrs=attrs"]
        node_args += [f"{channel.name}={channel.name}" for channel in model.channels]
        node_args += [f"{p.kwarg}={p.kwarg}" for p in model.values]
        if model.positional == "children":
            node_args.append("children=list(children) or None")
        elif model.children:
            node_args.append("children=list(children) if children else None")
        if model.item:
            node_args.append("item=list(item) if item else None")
        if any(p.lane == "id" for p in model.params):
            node_args.append("id=id")
        node_args += [f"{p.kwarg}={p.kwarg}" for p in model.extras]

        body = [
            f"def {model.wire}(",
            *[f"    {p}," for p in head],
            *[f"    {p}," for p in keywords],
            f") -> {model.cls}:",
            f'    """Build a `{model.wire}` node (the wire type `{model.wire}`)."""',
        ]
        # An empty line is a node whose attrs come in as the parameter itself (the free-form bag):
        # emitting `attrs = attrs` would be a self-assignment that says nothing.
        body += [line for line in [attrs, *channels, *values] if line]
        body.append(f"    return parse_node(drop_none({', '.join(node_args)}), {model.cls})")
        parts += [*body, "", ""]

    return "\n".join(parts).rstrip("\n") + "\n"


def assemble() -> dict[pathlib.Path, str]:
    """Every generated artifact: the Python type layer, its builders, and the Rust builders.

    The order a second language has to reproduce is read from the *freshly generated* type layer,
    not from the copy on disk — one run takes a schema change all the way to both languages.
    """
    schema = vocabulary.load(vocabulary.SCHEMA_PATH)
    profile = vocabulary.load(vocabulary.PROFILE_PATH)
    with tempfile.TemporaryDirectory() as tmp:
        raw = pathlib.Path(tmp) / "raw_models.py"
        codegen(vocabulary.SCHEMA_PATH, raw)
        raw_src = raw.read_text()
    types_text = repair(raw_src, schema, profile)
    models = vocabulary.vocabulary(schema, profile, types_text)
    artifacts = {
        TYPES_PATH: types_text,
        BUILDERS_PATH: builders_text(models),
    }
    artifacts.update(gen_rust.artifacts(models, schema, ROOT, types_text))
    return artifacts


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Generate the SDKs (Python and Rust) from the schema and the profile.")
    ap.add_argument("--check", action="store_true", help="do not write; exit 1 if the disk drifts")
    args = ap.parse_args(argv[1:])

    artifacts = assemble()
    drifted: list[str] = []
    for path, text in artifacts.items():
        if args.check:
            if (path.read_text() if path.exists() else "") != text:
                drifted.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            print(f"wrote {path.relative_to(ROOT)} ({len(text)} B)")
    if args.check:
        if drifted:
            print("drift — regenerate with `python3 tools/gen_sdk.py`:\n  " + "\n  ".join(drifted))
            return 1
        print("in sync — types.py, builders.py and sdks/rust/src/types.rs match the schema and the profile")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))