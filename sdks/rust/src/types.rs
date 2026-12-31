// GENERATED from schema/accrete.schema.json + profile/profile.json by tools/gen_sdk.py — do not edit.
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


/// The closed set of variant names the profile declares for `frame`.
///
/// Each name is the profile's; its class bundle is an optional preset. Explicit `classes`
/// append after the preset.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FrameVariant {
    Card,
    NavBar,
    ScrollPage,
    ToolRow,
    Zone,
    NoticeLayer,
    Contents,
    SkillBody,
    AuthCard,
    Swatch,
    Body,
}

impl FrameVariant {
    pub fn tokens(self) -> &'static [&'static str] {
        match self {
            Self::Card => &["box", "is-card"],
            Self::NavBar => &["pad-x-lg", "primary", "fill", "nav-bar"],
            Self::ScrollPage => &["scrolly"],
            Self::ToolRow => &["gap-sm", "span-all"],
            Self::Zone => &["gap-md"],
            Self::NoticeLayer => &["grid", "gap-md", "rx-notice-layer"],
            Self::Contents => &["rx-contents"],
            Self::SkillBody => &["rx-skill-body"],
            Self::AuthCard => &["box", "is-card", "rx-auth-card"],
            Self::Swatch => &["rx-swatch"],
            Self::Body => &["pad-x-lg"],
        }
    }
}

/// The closed set of variant names the profile declares for `tiles`.
///
/// Each name is the profile's; its class bundle is an optional preset. Explicit `classes`
/// append after the preset.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TilesVariant {
    Chat,
    Stack,
}

impl TilesVariant {
    pub fn tokens(self) -> &'static [&'static str] {
        match self {
            Self::Chat => &["box", "ac-stretch", "gap"],
            Self::Stack => &["grid", "rx-views", "gap-sm"],
        }
    }
}

/// The closed set of variant names the profile declares for `text`.
///
/// Each name is the profile's; its class bundle is an optional preset. Explicit `classes`
/// append after the preset.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TextVariant {
    Heading1,
    Heading2,
    Heading3,
    Code,
    Muted,
    Danger,
}

impl TextVariant {
    pub fn tokens(self) -> &'static [&'static str] {
        match self {
            Self::Heading1 => &["rx-heading-1"],
            Self::Heading2 => &["rx-heading-2"],
            Self::Heading3 => &["rx-heading-3"],
            Self::Code => &["rx-code"],
            Self::Muted => &["rx-muted"],
            Self::Danger => &["rx-danger"],
        }
    }
}


const SLOTBIND_ORDER: &[&str] = &["default", "name", "path", "scope"];
const DESTBIND_ORDER: &[&str] = &["merge", "name", "scope"];

/// Build a `frame` node (the wire type `frame`).
pub fn frame(children: &[Value], accept: Option<Value>, classes: Option<&[&str]>, direction: Option<Value>, dismiss: Option<bool>, draggable: Option<Value>, grid: Option<Value>, head_pos: Option<Value>, horizontal: Option<bool>, open: Option<Value>, place: Option<&str>, resize: Option<Value>, role: Option<&str>, width: Option<&str>, left: Option<&str>, right: Option<&str>, top: Option<&str>, bottom: Option<&str>, source: Option<Source>, sink: Option<Sink>, head: Option<Value>, id: Option<&str>, variant: Option<FrameVariant>) -> Value {
    let mut attrs = Map::new();
    if let Some(v) = accept {
        put(&mut attrs, "accept", v.clone());
    }
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = variant {
        class_list.extend_from_slice(v.tokens());
    }
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = direction {
        put(&mut attrs, "direction", v.clone());
    }
    if let Some(v) = dismiss {
        put(&mut attrs, "dismiss", Value::Bool(v));
    }
    if let Some(v) = draggable {
        put(&mut attrs, "draggable", v.clone());
    }
    if let Some(v) = grid {
        put(&mut attrs, "grid", v.clone());
    }
    if let Some(v) = head_pos {
        put(&mut attrs, "head_pos", v.clone());
    }
    if let Some(v) = horizontal {
        put(&mut attrs, "horizontal", Value::Bool(v));
    }
    if let Some(v) = place {
        put(&mut attrs, "place", s(v));
    }
    if let Some(v) = resize {
        put(&mut attrs, "resize", v.clone());
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = width {
        put(&mut attrs, "width", s(v));
    }
    if let Some(v) = left {
        put(&mut attrs, "left", s(v));
    }
    if let Some(v) = right {
        put(&mut attrs, "right", s(v));
    }
    if let Some(v) = top {
        put(&mut attrs, "top", s(v));
    }
    if let Some(v) = bottom {
        put(&mut attrs, "bottom", s(v));
    }
    let mut slot = Map::new();
    let mut dest = Map::new();
    if let Some(v) = open {
        if v.is_boolean() || v.get("toggle").is_some() {
            put(&mut attrs, "open", v);
        } else {
            put(&mut slot, "open", v);
        }
    }
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !children.is_empty() {
        put(&mut node, "children", array(children));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = head {
        put(&mut node, "head", v.clone());
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("frame"));
    Value::Object(node)
}

/// Build a `addon` node (the wire type `addon`).
pub fn addon(value: Option<&str>, attrs: Option<Value>, data: Option<Source>, sink: Option<Sink>, updates: Option<Source>, element: Option<&str>, options: Option<Value>, url: Option<&str>) -> Value {
    let mut slot = Map::new();
    let mut dest = Map::new();
    let data = read(data, value);
    if let Some(v) = data { put(&mut slot, "data", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let updates = emit_read(updates);
    if let Some(v) = updates { put(&mut slot, "updates", v); }
    let mut node = Map::new();
    if let Some(v) = attrs {
        put(&mut node, "attrs", v);
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = element {
        put(&mut node, "element", s(v));
    }
    if let Some(v) = options {
        put(&mut node, "options", v.clone());
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    if let Some(v) = url {
        put(&mut node, "url", s(v));
    }
    put(&mut node, "type", s("addon"));
    Value::Object(node)
}

/// Build a `payload` node (the wire type `payload`).
pub fn payload(value: Option<Value>) -> Value {
    let mut node = Map::new();
    if let Some(v) = value {
        put(&mut node, "value", v.clone());
    }
    put(&mut node, "type", s("payload"));
    Value::Object(node)
}

/// Build a `loom` node (the wire type `loom`).
pub fn loom(children: &[Value], box_: Option<bool>, classes: Option<&[&str]>, enter_modifier: Option<Value>, flatten: Option<bool>, reset: Option<&str>, role: Option<&str>, sends: Option<i64>, stack: Option<bool>, submit: Option<&[&str]>, source: Option<Source>, sink: Option<Sink>, tag: Option<&str>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    if let Some(v) = box_ {
        put(&mut attrs, "box", Value::Bool(v));
    }
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = enter_modifier {
        put(&mut attrs, "enter_modifier", v.clone());
    }
    if let Some(v) = flatten {
        put(&mut attrs, "flatten", Value::Bool(v));
    }
    if let Some(v) = reset {
        put(&mut attrs, "reset", s(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = sends {
        put(&mut attrs, "sends", Value::from(v));
    }
    if let Some(v) = stack {
        put(&mut attrs, "stack", Value::Bool(v));
    }
    if let Some(v) = submit {
        put(&mut attrs, "submit", array(&v.iter().map(|item| s(*item)).collect::<Vec<Value>>()));
    }
    let mut slot = Map::new();
    let mut dest = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !children.is_empty() {
        put(&mut node, "children", array(children));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    if let Some(v) = tag {
        put(&mut node, "tag", s(v));
    }
    put(&mut node, "type", s("loom"));
    Value::Object(node)
}

/// Build a `svg` node (the wire type `svg`).
pub fn svg(children: &[Value], classes: Option<&[&str]>, height: Option<&str>, role: Option<&str>, width: Option<&str>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = height {
        put(&mut attrs, "height", s(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = width {
        put(&mut attrs, "width", s(v));
    }
    let slot = Map::new();
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !children.is_empty() {
        put(&mut node, "children", array(children));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("svg"));
    Value::Object(node)
}

/// Build a `path` node (the wire type `path`).
pub fn path(value: Option<&str>, classes: Option<&[&str]>, horizontal: Option<bool>, role: Option<&str>, source: Option<Source>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = horizontal {
        put(&mut attrs, "horizontal", Value::Bool(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("path"));
    Value::Object(node)
}

/// Build a `tiles` node (the wire type `tiles`).
pub fn tiles(children: &[Value], check: Option<&str>, classes: Option<&[&str]>, collapsed: Option<Value>, deletable: Option<bool>, dir: Option<Value>, draggable: Option<bool>, fields: Option<Value>, follow: Option<bool>, guides: Option<bool>, header: Option<Value>, indent: Option<&str>, indicator: Option<Value>, min_column: Option<&str>, overflow: Option<Value>, role: Option<&str>, rules: Option<Value>, step: Option<Value>, tree: Option<bool>, window: Option<Value>, source: Option<Source>, sink: Option<Sink>, roles: Option<Value>, id: Option<&str>, variant: Option<TilesVariant>) -> Value {
    let mut attrs = Map::new();
    if let Some(v) = check {
        put(&mut attrs, "check", s(v));
    }
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = variant {
        class_list.extend_from_slice(v.tokens());
    }
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = collapsed {
        put(&mut attrs, "collapsed", v.clone());
    }
    if let Some(v) = deletable {
        put(&mut attrs, "deletable", Value::Bool(v));
    }
    if let Some(v) = dir {
        put(&mut attrs, "dir", v.clone());
    }
    if let Some(v) = draggable {
        put(&mut attrs, "draggable", Value::Bool(v));
    }
    if let Some(v) = fields {
        put(&mut attrs, "fields", v.clone());
    }
    if let Some(v) = follow {
        put(&mut attrs, "follow", Value::Bool(v));
    }
    if let Some(v) = guides {
        put(&mut attrs, "guides", Value::Bool(v));
    }
    if let Some(v) = header {
        put(&mut attrs, "header", v.clone());
    }
    if let Some(v) = indent {
        put(&mut attrs, "indent", s(v));
    }
    if let Some(v) = indicator {
        put(&mut attrs, "indicator", v.clone());
    }
    if let Some(v) = min_column {
        put(&mut attrs, "min_column", s(v));
    }
    if let Some(v) = overflow {
        put(&mut attrs, "overflow", v.clone());
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = rules {
        put(&mut attrs, "rules", v.clone());
    }
    if let Some(v) = step {
        put(&mut attrs, "step", v.clone());
    }
    if let Some(v) = tree {
        put(&mut attrs, "tree", Value::Bool(v));
    }
    if let Some(v) = window {
        put(&mut attrs, "window", v.clone());
    }
    let mut slot = Map::new();
    let mut dest = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !children.is_empty() {
        put(&mut node, "children", array(children));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if let Some(v) = roles {
        put(&mut node, "roles", v.clone());
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("tiles"));
    Value::Object(node)
}

/// Build a `entry` node (the wire type `entry`).
pub fn entry(children: &[Value], classes: Option<&[&str]>, horizontal: Option<bool>, role: Option<&str>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = horizontal {
        put(&mut attrs, "horizontal", Value::Bool(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !children.is_empty() {
        put(&mut node, "children", array(children));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    put(&mut node, "type", s("entry"));
    Value::Object(node)
}

/// Build a `button` node (the wire type `button`).
pub fn button(value: Option<&str>, classes: Option<&[&str]>, oneshot: Option<bool>, role: Option<&str>, source: Option<Source>, id: Option<&str>, children: Option<&[Value]>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    put(&mut attrs, "oneshot", Value::Bool(oneshot.unwrap_or(false)));
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = children {
        if !v.is_empty() {
            put(&mut node, "children", array(v));
        }
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("button"));
    Value::Object(node)
}

/// Build a `link` node (the wire type `link`).
pub fn link(value: Option<&str>, classes: Option<&[&str]>, href: Option<&str>, role: Option<&str>, source: Option<Source>, id: Option<&str>, children: Option<&[Value]>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = href {
        put(&mut attrs, "href", s(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = children {
        if !v.is_empty() {
            put(&mut node, "children", array(v));
        }
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("link"));
    Value::Object(node)
}

/// Build a `image` node (the wire type `image`).
pub fn image(value: Option<&str>, classes: Option<&[&str]>, desc: Option<&str>, height: Option<&str>, role: Option<&str>, thumb: Option<bool>, width: Option<&str>, source: Option<Source>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = desc {
        put(&mut attrs, "desc", s(v));
    }
    if let Some(v) = height {
        put(&mut attrs, "height", s(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    put(&mut attrs, "thumb", Value::Bool(thumb.unwrap_or(false)));
    if let Some(v) = width {
        put(&mut attrs, "width", s(v));
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("image"));
    Value::Object(node)
}

/// Build a `input` node (the wire type `input`).
pub fn input(classes: Option<&[&str]>, emit: Option<Value>, horizontal: Option<bool>, kind: Option<Value>, multiline: Option<bool>, newline: Option<Value>, role: Option<&str>, source: Option<Source>, placeholder: Option<Source>, tag: Option<&str>, id: Option<&str>, children: Option<&[Value]>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = emit {
        put(&mut attrs, "emit", v.clone());
    }
    if let Some(v) = horizontal {
        put(&mut attrs, "horizontal", Value::Bool(v));
    }
    if let Some(v) = kind {
        put(&mut attrs, "kind", v.clone());
    }
    if let Some(v) = multiline {
        put(&mut attrs, "multiline", Value::Bool(v));
    }
    if let Some(v) = newline {
        put(&mut attrs, "newline", v.clone());
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let placeholder = emit_read(placeholder);
    if let Some(v) = placeholder { put(&mut slot, "placeholder", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = children {
        if !v.is_empty() {
            put(&mut node, "children", array(v));
        }
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    if let Some(v) = tag {
        put(&mut node, "tag", s(v));
    }
    put(&mut node, "type", s("input"));
    Value::Object(node)
}

/// Build a `upload` node (the wire type `upload`).
pub fn upload(accept: Option<&str>, classes: Option<&[&str]>, horizontal: Option<bool>, multiple: Option<bool>, role: Option<&str>, source: Option<Source>, placeholder: Option<Source>, tag: Option<&str>, id: Option<&str>, children: Option<&[Value]>) -> Value {
    let mut attrs = Map::new();
    if let Some(v) = accept {
        put(&mut attrs, "accept", s(v));
    }
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = horizontal {
        put(&mut attrs, "horizontal", Value::Bool(v));
    }
    if let Some(v) = multiple {
        put(&mut attrs, "multiple", Value::Bool(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let placeholder = emit_read(placeholder);
    if let Some(v) = placeholder { put(&mut slot, "placeholder", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = children {
        if !v.is_empty() {
            put(&mut node, "children", array(v));
        }
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    if let Some(v) = tag {
        put(&mut node, "tag", s(v));
    }
    put(&mut node, "type", s("upload"));
    Value::Object(node)
}

/// Build a `picker` node (the wire type `picker`).
pub fn picker(classes: Option<&[&str]>, dir: Option<Value>, direction: Option<Value>, emit: Option<Value>, expand: Option<bool>, kind: Option<Value>, multiple: Option<bool>, pill: Option<bool>, prefetch: Option<i64>, role: Option<&str>, source: Option<Source>, options: Option<Source>, roles: Option<Value>, tag: Option<&str>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = dir {
        put(&mut attrs, "dir", v.clone());
    }
    if let Some(v) = direction {
        put(&mut attrs, "direction", v.clone());
    }
    if let Some(v) = emit {
        put(&mut attrs, "emit", v.clone());
    }
    if let Some(v) = expand {
        put(&mut attrs, "expand", Value::Bool(v));
    }
    if let Some(v) = kind {
        put(&mut attrs, "kind", v.clone());
    }
    if let Some(v) = multiple {
        put(&mut attrs, "multiple", Value::Bool(v));
    }
    if let Some(v) = pill {
        put(&mut attrs, "pill", Value::Bool(v));
    }
    if let Some(v) = prefetch {
        put(&mut attrs, "prefetch", Value::from(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let dest = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let options = emit_read(options);
    if let Some(v) = options { put(&mut slot, "options", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if let Some(v) = roles {
        put(&mut node, "roles", v.clone());
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    if let Some(v) = tag {
        put(&mut node, "tag", s(v));
    }
    put(&mut node, "type", s("picker"));
    Value::Object(node)
}

/// Build a `text` node (the wire type `text`).
pub fn text(value: Option<&str>, classes: Option<&[&str]>, format: Option<&str>, live: Option<bool>, role: Option<&str>, tail: Option<Value>, source: Option<Source>, id: Option<&str>, variant: Option<TextVariant>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = variant {
        class_list.extend_from_slice(v.tokens());
    }
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = format {
        put(&mut attrs, "format", s(v));
    }
    if let Some(v) = live {
        put(&mut attrs, "live", Value::Bool(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = tail {
        put(&mut attrs, "tail", v.clone());
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("text"));
    Value::Object(node)
}

/// Build a `stamp` node (the wire type `stamp`).
pub fn stamp(data: Option<Value>, name: Option<&str>) -> Value {
    let mut node = Map::new();
    if let Some(v) = data {
        put(&mut node, "data", v.clone());
    }
    if let Some(v) = name {
        put(&mut node, "name", s(v));
    }
    put(&mut node, "type", s("stamp"));
    Value::Object(node)
}

/// Build a `glyph` node (the wire type `glyph`).
pub fn glyph(classes: Option<&[&str]>, preset: Option<Value>, role: Option<&str>, size: Option<&str>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = preset {
        put(&mut attrs, "preset", v.clone());
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    if let Some(v) = size {
        put(&mut attrs, "size", s(v));
    }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    put(&mut node, "type", s("glyph"));
    Value::Object(node)
}

/// Build a `tag` node (the wire type `tag`).
pub fn tag(classes: Option<&[&str]>, clearable: Option<bool>, leaf_only: Option<bool>, placeholder: Option<&str>, role: Option<&str>, source: Option<Source>, sink: Option<Sink>, options: Option<Source>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = clearable {
        put(&mut attrs, "clearable", Value::Bool(v));
    }
    if let Some(v) = leaf_only {
        put(&mut attrs, "leaf_only", Value::Bool(v));
    }
    if let Some(v) = placeholder {
        put(&mut attrs, "placeholder", s(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let mut dest = Map::new();
    let source = emit_read(source);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let options = emit_read(options);
    if let Some(v) = options { put(&mut slot, "options", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("tag"));
    Value::Object(node)
}

/// Build a `chart` node (the wire type `chart`).
pub fn chart(classes: Option<&[&str]>, role: Option<&str>, data: Option<Source>, updates: Option<Source>, sink: Option<Sink>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let mut dest = Map::new();
    let data = emit_read(data);
    if let Some(v) = data { put(&mut slot, "data", v); }
    let updates = emit_read(updates);
    if let Some(v) = updates { put(&mut slot, "updates", v); }
    let sink = emit_write(sink);
    if let Some(v) = sink { put(&mut dest, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if !dest.is_empty() {
        put(&mut node, "dest", Value::Object(dest));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("chart"));
    Value::Object(node)
}

/// Build a `chips` node (the wire type `chips`).
pub fn chips(value: Option<&str>, classes: Option<&[&str]>, part: Option<i64>, role: Option<&str>, source: Option<Source>, id: Option<&str>) -> Value {
    let mut attrs = Map::new();
    let mut class_list: Vec<&str> = Vec::new();
    if let Some(v) = classes {
        class_list.extend_from_slice(v);
    }
    if !class_list.is_empty() {
        put(&mut attrs, "class", array(&class_list.iter().map(|t| s(t)).collect::<Vec<Value>>()));
    }
    if let Some(v) = part {
        put(&mut attrs, "part", Value::from(v));
    }
    if let Some(v) = role {
        put(&mut attrs, "role", s(v));
    }
    let mut slot = Map::new();
    let source = read(source, value);
    if let Some(v) = source { put(&mut slot, "value", v); }
    let mut node = Map::new();
    if !attrs.is_empty() {
        put(&mut node, "attrs", Value::Object(attrs));
    }
    if let Some(v) = id {
        put(&mut node, "id", s(v));
    }
    if !slot.is_empty() {
        put(&mut node, "slot", Value::Object(slot));
    }
    put(&mut node, "type", s("chips"));
    Value::Object(node)
}
