"""The Rust emitter: the vocabulary, formatted as one Rust module of node builders.

    tools/vocabulary.py  →  sdks/rust/src/types.rs

Only the *node builders* are generated here. The op layer (`create`/`set`/…\u200b) is hand-written in
`sdks/rust/src/wire.rs`, mirroring `reflux/wire.py` — the split between generated vocabulary and
hand-written wire is the same in both languages, on purpose: what the spec owns is *what a producer
may build*, not how a frame is shaped.

Two things this emitter must get right, both read from `vocabulary`, never guessed:

1. **Field order.** A node's keys come out in its class's declaration order, attrs in the attrs
   class's order, a `Source` / `Sink` in *its* own declaration order (`default, path, scope, slot`
   and `dest, path, scope` — the type layer's, not alphabetical)
   struct order, not alphabetical). The Rust side inserts into an order-preserving
   `serde_json::Map` (the crate enables `preserve_order`) in exactly those orders, so the bytes match
   Python's without either side sorting anything.
2. **What is closed.** The profile's variant names become real enums, so a typo in a preset name is
   a compile error. Explicit `classes` are the wire's own open list (matching Python's `classes=`),
   so a class the stylesheet does not know is still inert; the renderer ignores it. Schema enums
   stay `&str`: the closure of the wire's own value domains is checked by the server's ingest for
   every producer alike, and this SDK does not re-check the fence.

Known narrowing, written down rather than hidden: a `Source`'s `default` is a `String` — the minimal
SDK carries the shapes the reference app needs. A producer that needs a structured default builds
that entry by hand until a typed lane earns its name.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import vocabulary

HEADER = '''// GENERATED from schema/accrete.schema.json + profile/profile.json by tools/gen_sdk.py — do not edit.
//
// The node builders: one function per exposed accrete type, in the profile's keyword order.
//
// Key order is load-bearing. On the Python side a node's keys come out in its class's declaration
// order (pydantic serializes in declaration order, and that order came from the schema), attrs in
// the attrs class's order, and a `Source` / `Sink` in its own declaration order (`default, path,
// scope, slot` / `dest, path, scope` — the type layer's order, not alphabetical). This module
// writes into an order-preserving map
// in the same orders, so a frame built here is byte-identical to the same frame built by the Python
// SDK. The crate therefore depends on serde_json's `preserve_order`; without it `Map` is a BTreeMap
// and every key would come out sorted.
//
// Regenerate: python3 tools/gen_sdk.py      Verify: python3 tools/gen_sdk.py --check
//
// This file is deliberately not `cargo fmt`-shaped: the generator writes wide signatures, and
// formatting it would make `--check` fail on a clean tree. Format the hand-written files by name
// (`rustfmt src/lib.rs src/wire.rs src/markers.rs src/bin/frames.rs`) and leave this one alone.

#![allow(clippy::too_many_arguments)]

use serde_json::{Map, Value};

fn put(map: &mut Map<String, Value>, key: &str, value: Value) {
    map.insert(key.to_string(), value);
}

fn s(value: &str) -> Value {
    Value::String(value.to_string())
}

fn array(values: &[Value]) -> Value {
    Value::Array(values.to_vec())
}

/// A map whose keys come out in `order` — the wire's order is the type layer's declaration order,
/// so the emitter passes that order in rather than trusting insertion order at each call site. The
/// fields are owned because they are collected per call (an address's own fields, ADR 0039).
fn ordered_pairs(fields: &[(String, Value)], order: &[&str]) -> Value {
    let mut map = Map::new();
    for name in order {
        if let Some((_, value)) = fields.iter().find(|(key, _)| key == name) {
            put(&mut map, name, value.clone());
        }
    }
    Value::Object(map)
}

/// The read direction of one value, lowered into a `slot` map binding (ADR 0117).
///
/// Kept under the SDK's long-standing `Source` name: a call site writes
/// `Source { slot: Some("draft".into()), ..Default::default() }`, and the emitted object uses the
/// `SlotBind` field order (`default, name, path, scope`) from the generated type layer.
#[derive(Clone, Default)]
pub struct Source {
    pub slot: Option<String>,
    pub default: Option<String>,
    pub scope: Option<String>,
    pub path: Option<String>,
}

impl Source {
    pub fn value(&self) -> Value {
        let mut fields: Vec<(String, Value)> = Vec::new();
        if let Some(v) = &self.default {
            fields.push(("default".to_string(), s(v)));
        }
        if let Some(v) = &self.slot {
            fields.push(("name".to_string(), s(v)));
        }
        if let Some(v) = &self.path {
            fields.push(("path".to_string(), s(v)));
        }
        if let Some(v) = &self.scope {
            fields.push(("scope".to_string(), s(v)));
        }
        ordered_pairs(&fields, SLOTBIND_ORDER)
    }
}

/// The write direction of one value, lowered into a `dest` map binding (ADR 0117).
///
/// Kept under the SDK's long-standing `Sink` name; the emitted object uses the `DestBind` field
/// order (`merge, name, scope`). `dest` is what an uplink is called (ADR 0023).
#[derive(Clone, Default)]
pub struct Sink {
    pub dest: Option<String>,
    pub scope: Option<String>,
    pub merge: Option<bool>,
}

impl Sink {
    pub fn value(&self) -> Value {
        let mut fields: Vec<(String, Value)> = Vec::new();
        if let Some(v) = self.merge {
            fields.push(("merge".to_string(), Value::Bool(v)));
        }
        if let Some(v) = &self.dest {
            fields.push(("name".to_string(), s(v)));
        }
        if let Some(v) = &self.scope {
            fields.push(("scope".to_string(), s(v)));
        }
        ordered_pairs(&fields, DESTBIND_ORDER)
    }
}

/// A channel with nothing to say is absent, not an empty object.
fn emit_read(source: Option<Source>) -> Option<Value> {
    let source = source?;
    if source.slot.is_none() && source.default.is_none() && source.path.is_none() {
        return None;
    }
    Some(source.value())
}

/// The same rule for a write: a destination is what a write says.
fn emit_write(sink: Option<Sink>) -> Option<Value> {
    let sink = sink?;
    if sink.dest.is_none() && sink.merge.is_none() {
        return None;
    }
    Some(sink.value())
}

/// A read channel with the positional constant folded in as its `default` — what the Python
/// builder's `value=` means. An explicit `default` on the `Source` wins.
fn read(given: Option<Source>, constant: Option<&str>) -> Option<Value> {
    let mut source = given.unwrap_or_default();
    if source.default.is_none() {
        source.default = constant.map(|c| c.to_string());
    }
    emit_read(Some(source))
}

'''

JS_TYPE = {
    "bool": "Bool",
    "number": "Number",
    "text": "Text",
    "password": "Password",
    "button": "Button",
    "submit": "Submit",
}


def camel(name: str) -> str:
    """`heading-1` → `Heading1`, `float_body` → `FloatBody`."""
    parts = [p for p in re.split(r"[^0-9A-Za-z]+", name) if p]
    return "".join(p[:1].upper() + p[1:] for p in parts)


def wire_name(name: str) -> str:
    """The type layer spells the wire's `class` as `class_` (a Python keyword); the wire does not."""
    return "class" if name == "class_" else name


RUST_KEYWORDS = {
    "as", "break", "const", "continue", "crate", "else", "enum", "extern", "false", "fn",
    "for", "if", "impl", "in", "let", "loop", "match", "mod", "move", "mut", "pub", "ref",
    "return", "self", "Self", "static", "struct", "super", "trait", "true", "type", "unsafe",
    "use", "where", "while", "async", "await", "dyn", "abstract", "become", "box", "do",
    "final", "macro", "override", "priv", "typeof", "unsized", "virtual", "yield", "try",
}


def rust_ident(name: str) -> str:
    return f"{name}_" if name in RUST_KEYWORDS else name


def rust_type(kind: str) -> str:
    base = {"str": "&str", "bool": "bool", "int": "i64", "float": "f64", "strlist": "&[&str]",
            "json": "Value"}.get(kind, "Value")
    return f"Option<{base}>"


def value_of(kind: str, expr: str) -> str:
    return {
        "str": f"s({expr})",
        "bool": f"Value::Bool({expr})",
        "int": f"Value::from({expr})",
        "float": f"Value::from({expr})",
        # A set-valued attribute (ADR 0032's `submit`): the wire takes a bare string or a list,
        # the builder writes the list — the same normalisation the Python side's `as_set` does.
        "strlist": f"array(&{expr}.iter().map(|item| s(*item)).collect::<Vec<Value>>())",
        "json": f"{expr}.clone()",
    }.get(kind, f"{expr}.clone()")


def enum_for(type_name: str, tokens: dict[str, str]) -> list[str]:
    variants = [(camel(display), token) for display, token in tokens.items()]
    name = f"{camel(type_name)}Variant"
    return [
        f"/// The closed set of variant names the profile declares for `{type_name}`.",
        "///",
        "/// Each name is the profile's; its class bundle is an optional preset. Explicit `classes`",
        "/// append after the preset.",
        "#[derive(Clone, Copy, Debug, PartialEq, Eq)]",
        f"pub enum {name} {{",
        *[f"    {member}," for member, _ in variants],
        "}",
        "",
        f"impl {name} {{",
        "    pub fn tokens(self) -> &'static [&'static str] {",
        "        match self {",
        *[
            f'            Self::{member} => &[{", ".join(json.dumps(slot) for slot in token.split())}],'
            for member, token in variants
        ],
        "        }",
        "    }",
        "}",
        "",
    ]


def js_type_enum(values: list[str]) -> list[str]:
    return [
        "/// accrete's `JsType`: what an input's boundary value is (a sibling of the variant, not one).",
        "#[derive(Clone, Copy, Debug, PartialEq, Eq)]",
        "pub enum JsType {",
        *[f"    {JS_TYPE[v]}," for v in values],
        "}",
        "",
        "impl JsType {",
        "    pub fn token(self) -> &'static str {",
        "        match self {",
        *[f'            Self::{JS_TYPE[v]} => "{v}",' for v in values],
        "        }",
        "    }",
        "}",
        "",
    ]


def address_orders(orders: dict[str, list[str]]) -> list[str]:
    """Each direction's field order, read from the type layer — emitted as the emitter's own constants.

    `Source` and `Sink` are separate models on the wire (ADR 0039), so they are separate orders: a
    read carries `default`, a write carries `dest`, and neither may grow the other's key.
    """
    lines: list[str] = [""]
    for name in ("SlotBind", "DestBind"):
        order = orders.get(name) or []
        if not order:
            raise SystemExit(f"the type layer has no `{name}` class — regenerate with tools/gen_sdk.py")
        names = ", ".join(f'"{key}"' for key in order)
        lines.append(f"const {name.upper()}_ORDER: &[&str] = &[{names}];")
    return [*lines, ""]


def signature(model) -> list[str]:
    params: list[str] = []
    if model.positional == "children":
        params.append("children: &[Value]")
    elif model.positional == "value":
        params.append("value: Option<&str>")
    for param in model.params:
        if param.lane in ("attrs", "extra", "attrsbag"):
            params.append(f"{rust_ident(param.kwarg)}: {rust_type(param.rkind)}")
        elif param.lane in ("channel", "value"):
            if param.wire == "open":
                # Frame.open is a mixed union (bool | {toggle} | Source): take any JSON value so a
                # literal bool, a toggle map, or a Source object all pass through unchanged.
                params.append(f"{rust_ident(param.kwarg)}: Option<Value>")
                continue
            # One direction of a value: a complete address for that direction, or nothing. A
            # named second value (`options`, `placeholder`, `theme`) is a read.
            kind = "Sink" if param.kwarg == "sink" else "Source"
            params.append(f"{rust_ident(param.kwarg)}: Option<{kind}>")
        elif param.lane == "item":
            params.append("item: Option<&[Value]>")
        elif param.lane == "id":
            # A type whose wire form has no `id` field gets no `id` keyword here. The Python
            # builders accept one and the type layer silently drops it (the schema says the field
            # does not exist); that is looseness on that side, not something to copy.
            if "id" in model.node_order:
                params.append("id: Option<&str>")
        elif param.lane == "variant":
            params.append(f"variant: Option<{camel(model.wire)}Variant>")
    if model.children and model.positional != "children":
        params.append("children: Option<&[Value]>")
    return params


def field_lines(param, map_name: str, name: str) -> list[str]:
    """Insert one field, honouring the schema's default the way the Python builder does.

    A defaulted field is *written* when the caller omits it (Python's `drop_none` keeps `False` and
    keeps `'render'`; only `None` is dropped), so a `None` argument here means "use the default"
    rather than "leave it out". The one call this side cannot express is passing `None` to suppress a
    defaulted field — no caller does, and the wire reads the same either way.
    """
    kw = rust_ident(param.kwarg)
    if param.default is not None:
        if param.rkind == "bool":
            literal = "true" if param.default == "True" else "false"
            return [f'    put(&mut {map_name}, "{name}", Value::Bool({kw}.unwrap_or({literal})));']
        if param.rkind == "str" and param.default.startswith("'"):
            literal = param.default.strip("'")
            return [f'    put(&mut {map_name}, "{name}", s({kw}.unwrap_or("{literal}")));']
    return [
        f"    if let Some(v) = {kw} {{",
        f'        put(&mut {map_name}, "{name}", {value_of(param.rkind, "v")});',
        "    }",
    ]


def attrs_block(model) -> list[str]:
    # The free-form bag (`attrsbag`) is not one key of the attrs object — it is the object, so it is
    # passed through in `node_block` instead (ADR 0059).
    by_wire = {wire_name(param.wire): param for param in model.attrs if param.lane == "attrs"}
    lines = ["    let mut attrs = Map::new();"]
    order = [wire_name(name) for name in model.attrs_order] or list(by_wire)
    for name in order:
        if name == "class":
            # Variant presets come first, explicit classes append after them; `classes` is the
            # Python keyword for the wire key `class` (a reserved word there).
            param = by_wire.get("class")
            if not model.variants and param is None:
                continue
            lines.append("    let mut class_list: Vec<&str> = Vec::new();")
            if model.variants:
                lines += [
                    "    if let Some(v) = variant {",
                    "        class_list.extend_from_slice(v.tokens());",
                    "    }",
                ]
            if param is not None:
                lines += [
                    f"    if let Some(v) = {rust_ident(param.kwarg)} {{",
                    "        class_list.extend_from_slice(v);",
                    "    }",
                ]
            lines += [
                "    if !class_list.is_empty() {",
                '        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));',
                "    }",
            ]
            continue
        param = by_wire.get(name)
        if param is None:
            continue
        if param.wire == "open":
            continue
        lines += field_lines(param, "attrs", name)
    return lines


def values_block(model) -> list[str]:
    """Bind channels and named values into the node's `slot` / `dest` maps (ADR 0117)."""
    lines: list[str] = []
    has_slot = "slot" in model.node_order
    has_dest = "dest" in model.node_order
    if has_slot:
        lines.append("    let mut slot = Map::new();")
    if has_dest:
        lines.append("    let mut dest = Map::new();")
    # Frame.open is mixed: literal bool/toggle stays attrs.open; an address lands in slot.open.
    for param in model.attrs:
        if param.lane == "attrs" and param.wire == "open":
            lines += [
                "    if let Some(v) = open {",
                '        if v.is_boolean() || v.get("toggle").is_some() {',
                '            put(&mut attrs, "open", v);',
                "        } else {",
                '            put(&mut slot, "open", v);',
                "        }",
                "    }",
            ]
    for channel in model.channels:
        if channel.name in ("source", "data") and model.positional == "value":
            lines.append(f"    let {channel.name} = read({channel.name}, value);")
        elif channel.name == "sink":
            lines.append("    let sink = emit_write(sink);")
        else:
            lines.append(f"    let {channel.name} = emit_read({channel.name});")
        target_map, target_key = channel.target_map, channel.target_key
        if (target_map == "slot" and has_slot) or (target_map == "dest" and has_dest):
            lines.append(
                f"    if let Some(v) = {channel.name} {{ put(&mut {target_map}, \"{target_key}\", v); }}"
            )
    for param in model.values:
        target = vocabulary.value_target(model.wire, param.wire)
        if param.wire == "open" or target is None:
            continue
        target_map, target_key = target
        lines.append(f"    let {param.kwarg} = emit_read({param.kwarg});")
        if (target_map == "slot" and has_slot) or (target_map == "dest" and has_dest):
            lines.append(
                f"    if let Some(v) = {param.kwarg} {{ put(&mut {target_map}, \"{target_key}\", v); }}"
            )
    for name in ("slot", "dest"):
        if not any(f"put(&mut {name}," in line for line in lines):
            lines = [line.replace(f"let mut {name} =", f"let {name} =") for line in lines]
    return lines

def node_block(model, has_attrs: bool) -> list[str]:
    by_wire = {wire_name(p.wire): p for p in model.params if p.lane in ("channel", "value", "extra")}
    lines = ["    let mut node = Map::new();"]
    for name in [wire_name(name) for name in model.node_order]:
        if name == "attrs":
            if has_attrs:
                lines += ["    if !attrs.is_empty() {", '        put(&mut node, "attrs", Value::Object(attrs));', "    }"]
            elif any(p.lane == "attrsbag" for p in model.attrs):
                lines += ["    if let Some(v) = attrs {", '        put(&mut node, "attrs", v);', "    }"]
        elif name == "children" and model.positional == "children":
            lines += ["    if !children.is_empty() {", '        put(&mut node, "children", array(children));', "    }"]
        elif name == "children" and model.children:
            lines += [
                "    if let Some(v) = children {",
                "        if !v.is_empty() {",
                '            put(&mut node, "children", array(v));',
                "        }",
                "    }",
            ]
        elif name == "id":
            lines += ["    if let Some(v) = id {", '        put(&mut node, "id", s(v));', "    }"]
        elif name == "item" and model.item:
            lines += [
                "    if let Some(v) = item {",
                "        if !v.is_empty() {",
                '            put(&mut node, "item", array(v));',
                "        }",
                "    }",
            ]
        elif name == "type":
            lines.append(f'    put(&mut node, "type", s("{model.wire}"));')
        elif name == "slot":
            lines += ["    if !slot.is_empty() {", '        put(&mut node, "slot", Value::Object(slot));', "    }"]
        elif name == "dest":
            lines += ["    if !dest.is_empty() {", '        put(&mut node, "dest", Value::Object(dest));', "    }"]
        else:
            param = by_wire.get(name)
            if param is not None:
                lines += field_lines(param, "node", name)
    lines.append("    Value::Object(node)")
    return lines


def types_rs(models, schema: dict, orders: dict[str, list[str]]) -> str:
    parts = [HEADER]
    for model in models:
        if model.variants:
            parts += enum_for(model.wire, model.variants)
    js_values = (schema["$defs"].get("JsType") or {}).get("enum") or []
    if js_values:
        parts += js_type_enum(js_values)
    parts += address_orders(orders)
    for model in models:
        params = signature(model)
        has_attrs = bool([p for p in model.attrs if p.lane == "attrs"] or model.variants)
        body = (
            (attrs_block(model) if has_attrs else [])
            + values_block(model)
            + node_block(model, has_attrs)
        )
        parts += [
            f"/// Build a `{model.wire}` node (the wire type `{model.wire}`).",
            f"pub fn {model.wire}({', '.join(params)}) -> Value {{",
            *body,
            "}",
            "",
        ]
    return "\n".join(parts).rstrip("\n") + "\n"


def artifacts(models, schema: dict, root: pathlib.Path, types_src: str) -> dict:
    orders = vocabulary.read_orders(types_src)
    path = root / "sdks" / "rust" / "src" / "types.rs"
    return {path: types_rs(models, schema, orders)}