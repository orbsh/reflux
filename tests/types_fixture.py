"""One minimal, legal node per exposed accrete type — the fixture T3′ and its offline test share.

`profile.exposed()` is the authority on which types a producer may draw; `test_types_drawable`
asserts this table is exactly that set, so adding a type to the profile without giving it a node
fails there rather than quietly shrinking what the gate draws.

The spelling follows ADR 0117: channels live in `slot` / `dest` maps keyed by the component's own
channel name (value, options, placeholder, data, updates, view, open, sink), each binding carrying
`name` (slot/dest), `scope`, `path`/`default` (read) or `merge` (write). Static attrs carry the
former top-level config (kind/emit/multiline/accept/open toggle).

Two marks, both facts rather than taste:

- `ASSET_BACKED` — `addon` mounts an external ES module (`mount_module(url)`; ADR 0059 gave the node
  its wire name, and `element` names the placeholder element a module wants).
- `STATIC` — nodes whose value is a URL/asset rather than text; harmless to draw, but nothing to
  assert about them beyond "it did not error".
"""

from __future__ import annotations

from typing import Any

ASSET_BACKED = frozenset({"addon"})


def text(value: str, **rest: Any) -> dict:
    """A `text` leaf carrying `value` — the cheapest way to put something visible in a container."""
    return {"type": "text", "slot": {"value": {"default": value}}, **rest}


def field(tag: str, **rest: Any) -> dict:
    """A loomd field: `tag` is the key the enclosing loom packs it under; the exit is the loom's."""
    return {"type": "input", "tag": tag, **rest}


BUTTON: dict = {"type": "button", "slot": {"value": {"default": "提交"}}}
LINK: dict = {"type": "link", "attrs": {"href": "/gate"}, "slot": {"value": {"default": "链接"}}}


NODES: dict[str, dict] = {
    "frame": {
        "type": "frame",
        "id": "t3-frame",
        "attrs": {
            "draggable": {"tag": "note"},
            "accept": {"tag": "note"},
            "class": ["box"],
            "open": {"toggle": False},
        },
        "dest": {"value": {"name": "gate.dock"}},
        "head": text("frame-head"),
        "children": [text("frame-body")],
    },
    "addon": {"type": "addon", "url": "/module.js", "element": "canvas"},
    "payload": {"type": "payload", "value": {"series": [1, 2, 3]}},
    "loom": {
        "type": "loom",
        "attrs": {"submit": ["enter", "button"]},
        "dest": {"value": {"name": "gate.loom"}},
        "children": [
            field("name"),
            field("body", attrs={"multiline": True}, slot={"placeholder": {"default": "写点什么"}}),
            {"type": "picker", "tag": "kind", "slot": {"options": {"name": "opts"}, "value": {"default": "a"}}},
            BUTTON,
        ],
    },
    "svg": {"type": "svg", "children": [text("svg")]},
    "glyph": {"type": "glyph", "attrs": {"preset": "thinking", "size": "2rem"}},
    "path": {"type": "path", "slot": {"value": {"default": "M0 0 L1 1"}}},
    "tiles": {
        "type": "tiles",
        "attrs": {
            "dir": "col",
            "fields": [{"key": "name", "title": "Name"}, {"key": "qty", "align": "end"}],
            "header": {"role": "gate-grid-head", "layers": 1},
            "window": {"size": 1},
            "step": {"timer": 4000},
        },
        "slot": {"value": {"name": "rows"}},
        "children": [
            {
                "type": "entry",
                "attrs": {"role": "gate-row"},
                "children": [
                    text("name", attrs={"role": "name"}),
                    text("1", attrs={"role": "qty"}),
                ],
            }
        ],
    },
    "chart": {
        "type": "chart",
        "attrs": {"class": ["chart"]},
        "slot": {"data": {"name": "gate.chart"}, "updates": {"name": "gate.chart_updates"}},
        "dest": {"value": {"name": "gate.chart.select"}},
    },
    "chips": {
        "type": "chips",
        "attrs": {"class": ["is-compact"], "role": "tag", "part": -1},
        "slot": {"value": {"default": ["rust", "wasm"]}},
    },
    "tag": {
        "type": "tag",
        "attrs": {"placeholder": "添加标签", "leaf_only": False, "clearable": True},
        "slot": {"value": {"default": [["1", "待办"]]}, "options": {"name": "gate.tag.options"}},
        "dest": {"value": {"name": "gate.tag"}},
    },
    "entry": {
        "type": "entry",
        "children": [text("entry-field", attrs={"role": "name"})],
    },
    "button": BUTTON,
    "link": LINK,
    "image": {"type": "image", "attrs": {"desc": "a dot"}, "slot": {"value": {"default": "/static/logo.svg"}}},
    "input": {"type": "input", "tag": "gate.input", "attrs": {"kind": "text"}},
    "upload": {"type": "upload", "tag": "gate.upload", "attrs": {"accept": ".txt"}},
    "stamp": {"type": "stamp", "name": "gate-stamp", "data": {"label": "stamped"}},
    "picker": {
        "type": "picker",
        "slot": {"options": {"name": "opts"}, "value": {"default": "a"}},
    },
    "text": text("text"),
}

STATIC = frozenset({"image", "path"})
