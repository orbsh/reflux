"""One minimal, legal node per exposed accrete type — the fixture T3′ and its offline test share.

`profile.exposed()` is the authority on which types a producer may draw; `test_types_drawable`
asserts this table is exactly that set, so adding a type to the profile without giving it a node
fails there rather than quietly shrinking what the gate draws.

The spelling is ADR 0031/0032/0034/0035/0039's, not the retired one: a read is a `Source` (slot,
scope, path, default), a write a `Sink` (dest, scope, path), a `loom` packs its fields (each field
named by its own `tag`, the exit on the loom's `sink`, the timing in `attrs.submit`), and a
multi-line field is `input` with `multiline`. The types that used to be separate are folded: `fold`/`popup`/`layer`/
`fold`/`popup`/`layer` are one `frame` (`head` + `open` + `place`), `form` is `loom`, `textarea` is
`input.multiline`, `group`/`grab`/`dock` are one `frame` (`draggable` / `accept` + `sink`; placement
and traits live in `classes`), and a row of a grid is `entry`.

Two marks, both facts rather than taste:

- `ASSET_BACKED` — `addon` mounts an external ES module (`mount_module(url)`; ADR 0059 gave the node
  its wire name, and `canvas` is what a page writes as `tag` when the module wants a canvas element).
  Its capability is a deployment artifact, not vocabulary, so the live gate draws everything else and
  this one stays on the offline table (a stub module would prove the stub, not the type).
- `STATIC` — nodes whose value is a URL/asset rather than text; harmless to draw, but nothing to
  assert about them beyond "it did not error".
"""

from __future__ import annotations

from typing import Any

ASSET_BACKED = frozenset({"addon"})


def text(value: str, **rest: Any) -> dict:
    """A `text` leaf carrying `value` — the cheapest way to put something visible in a container."""
    return {"type": "text", "source": {"default": value}, **rest}


def field(tag: str, **rest: Any) -> dict:
    """A loomd field: `tag` is the key the enclosing loom packs it under; the exit is the loom's."""
    return {"type": "input", "tag": tag, **rest}

# A button's label is its `source`, its uplink its `sink` (ADR 0032 dropped the `submit` kind). It
# lives inside a `loom` — that is the only place the renderer mounts one.
# A button reads its label and sends nothing itself: a press submits the enclosing loom, which
# holds the exit (ADR 0039 §2a).
BUTTON: dict = {"type": "button", "source": {"default": "提交"}}
LINK: dict = {"type": "link", "attrs": {"href": "/gate"}, "source": {"default": "链接"}}


NODES: dict[str, dict] = {
    # One node, two states (ADR 0027): `children` is the static shape, a `source` binding is the
    # region a slot fills. The fixture takes the static form; the shell's `routes` reader is the
    # other one, and it is what puts a reserved id on the DOM.
    # ADR 0034: a frame is the only box that carries cargo, and the two directions share the box —
    # as a source (`draggable`, its cargo the subtree itself), as a landing (`accept` + `sink`), or
    # both. This one is both, so the gate sees each: the drop class, the sink and the classes surface.
    "frame": {
        "type": "frame",
        "id": "t3-frame",
        "attrs": {
            "draggable": {"tag": "note"},
            "accept": {"tag": "note"},
            "class": ["box"],
        },
        "sink": {"dest": "gate.dock"},
        "head": text("frame-head"),
        "open": {"toggle": False},
        "children": [text("frame-body")],
    },
    # The transparent module host (ADR 0059): `tag` names the placeholder element, `data` is the
    # download direction, `sink` the upload one (the module's `host.send` lands there).
    "addon": {"type": "addon", "url": "/module.js", "tag": "canvas"},
    # The data envelope an `addon` reads (ADR 0059): no DOM, no id — the module, not the renderer,
    # gives it meaning.
    "payload": {"type": "payload", "value": {"series": [1, 2, 3]}},
    # No graph entry: since fluxen ADR 0061 the graph is an addon module — a page writes `addon` with
    # the module's url, its snapshot as `data` and the style knobs as `options`. It is not a type, so
    # there is nothing here to name, and `addon` already stays off the live gate (ASSET_BACKED).
    # Frame's area axes are on the same node (ADR 0089): the fixture's frame above carries a
    # head and an explicit open toggle; `place` is inline/anchor/viewport, and `open` can also be
    # a boolean slot read channel. `panel` is retired (`Panel`/`PanelAttr`/`shown` gone).
    # ADR 0032: the loom packs its fields into one object and owns the exit (`sink`) and the
    # timing (`attrs.submit`); each field's name is its own `tag`, never the sink's address. Its
    # button is the press the `submit: [button]` names — a button renders nowhere else.
    "loom": {
        "type": "loom",
        "attrs": {"submit": ["enter", "button"]},
        "sink": {"dest": "gate.loom"},
        "children": [
            field("name"),
            field("body", multiline=True, placeholder={"default": "写点什么"}),
            {"type": "picker", "tag": "kind", "options": {"slot": "opts"}, "source": {"default": "a"}},
            BUTTON,
        ],
    },
    "svg": {"type": "svg", "children": [text("svg")]},
    "glyph": {"type": "glyph", "attrs": {"preset": "thinking", "size": "2rem"}},
    "path": {"type": "path", "source": {"default": "M0 0 L1 1"}},
    # ADR 0031 §4 / 0035: `rack` and `pages` are this one node with different steppers (`step`) and
    # a `window`, and the table family is *not* markup here — `fields` makes each item an `entry`
    # whose fields are named by their own `attrs.selector`. `dir` names the axis the ITEMS flow on
    # (absent = `col`, the table every frame already draws), and the header is a hook (one selector
    # for the whole line) with `layers` — a count of header lines, not a direction word.
    "tiles": {
        "type": "tiles",
        "attrs": {
            "dir": "col",
            "fields": [{"key": "name", "title": "Name"}, {"key": "qty", "align": "end"}],
            "header": {"selector": "gate-grid-head", "layers": 1},
            "window": {"size": 1},
            "step": {"timer": 4000},
        },
        "source": {"slot": "rows"},
        "items": [
            {
                "type": "entry",
                "attrs": {"selector": "gate-row"},
                "children": [
                    text("name", attrs={"selector": "name"}),
                    text("1", attrs={"selector": "qty"}),
                ],
            }
        ],
    },
    # Native FoF chart (fluxen ADR 0112): payload/delta slots plus an interaction sink.
    "chart": {
        "type": "chart",
        "attrs": {"class": ["chart"]},
        "data": {"slot": "gate.chart"},
        "updates": {"slot": "gate.chart_updates"},
        "sink": {"dest": "gate.chart.select"},
    },
    # Native tag (fluxen ADR 0111): a path value plus a producer-fed option channel and a sink.
    "tag": {
        "type": "tag",
        "attrs": {"placeholder": "添加标签", "leaf_only": False, "clearable": True},
        "source": {"default": [["1", "待办"]]},
        "options": {"slot": "gate.tag.options"},
        "sink": {"dest": "gate.tag"},
    },
    # A static tree (ADR 0063 + 0020): `children` are the roots — a row's `id` is its path — and
    # `items` are the row templates. The fixture takes the static form, the way `frame` does.
    "tree": {
        "type": "tree",
        "attrs": {"indent": "1rem"},
        "children": [
            {"type": "frame", "id": "a", "children": [text("a")]},
            {"type": "frame", "id": "b", "children": [text("b")]},
        ],
    },
    # An entry is one item of a grid: named fields, each a child whose `selector` is the field's
    # name. No `id` here — an item that does not name itself is keyed by where it arrived.
    "entry": {
        "type": "entry",
        "children": [text("entry-field", attrs={"selector": "name"})],
    },
    # A button's label is its `source`, its uplink its `sink` (ADR 0032 dropped the `submit` kind).
    "button": BUTTON,
    "link": LINK,
    # `image` renders an `<img>` only when it has a `default` value **and** some attrs
    # (`&& let Some(x) = accrete.attrs` in the renderer) — without attrs it draws an empty div.
    "image": {"type": "image", "attrs": {"desc": "a dot"}, "source": {"default": "/static/logo.svg"}},
    # No `source` prefill: the renderer starts an input from its js-kind's default ("" for text)
    # and reads neither `default` nor `source` for display — measured, and the reason the profile
    # no longer offers a constant source for `input`.
    # A field's uplink is its loom's, and `tag` is what makes it a member (ADR 0032 §2, revised):
    # `sink` is not a field's property on the wire at all, so the only way to send is a tag.
    "input": {"type": "input", "tag": "gate.input", "kind": "text"},
    # ADR 0074: an upload field is a tagged field like any other; its bytes never touch the wire
    # (the host's upload hook carries them), so a minimal legal fixture needs only its identity.
    "upload": {"type": "upload", "tag": "gate.upload", "accept": ".txt"},
    # A `stamp` instantiates a template registered by the `tmpl` action (ADR 0006/0034); it draws as
    # the renderer's empty view, so a minimal legal node is just its name and the values it binds.
    "stamp": {"type": "stamp", "name": "gate-stamp", "data": {"label": "stamped"}},
    # The option rows are a list plane: the renderer reads them off `options` (fluxen ADR 0050 §3),
    # while `source` is the value the picker holds. Naming the list slot on both — which this
    # fixture did while the renderer still read `source` — now makes the value a list of rows instead
    # of a word, so the two channels are kept apart here. The loom above holds a picker too, so the
    # gate reads the drawn candidates as a set rather than counting two menus' worth of rows.
    "picker": {
        "type": "picker",
        "options": {"slot": "opts"},
        "source": {"default": "a"},
    },
    "text": text("text"),
    # `upload` / `stamp` draw too; the upload's box has a role class (checked by gate_t3).
}

STATIC = frozenset({"image", "path"})