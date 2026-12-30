from __future__ import annotations

from typing import Any

from ._parse import as_classes, as_open, as_set, as_sink, as_source, drop_none, parse, token_attrs
from .types import *  # noqa: F403 — the wire's names are the SDK's names
from .types import Accrete


__all__ = ["addon", "button", "chart", "entry", "frame", "glyph", "image", "input", "link", "loom", "path", "payload", "picker", "stamp", "svg", "tag", "text", "tiles", "tree", "upload"]

def frame(
    *children: Accrete,
    accept: Accept | dict[str, Any] | None = None,
    classes: list[str] | str | None = None,
    direction: Spot | dict[str, Any] | None = None,
    dismiss: bool | None = None,
    draggable: Draggable | dict[str, Any] | None = None,
    grid: Any = None,
    head_pos: Spot | dict[str, Any] | None = None,
    horizontal: bool | None = None,
    place: Place | str | None = None,
    resize: FrameResize | dict[str, Any] | None = None,
    selector: str | None = None,
    width: str | None = None,
    left: str | None = None,
    right: str | None = None,
    top: str | None = None,
    bottom: str | None = None,
    source: Any = None,
    sink: Any = None,
    head: Accrete | None = None,
    open: Any = None,
    id: str | None = None,
    variant: str | None = None,
) -> Frame:
    """Build a `frame` node (the wire type `frame`)."""
    attrs = token_attrs(drop_none(accept=accept, **{'class': as_classes(classes)}, direction=direction, dismiss=dismiss, draggable=draggable, grid=grid, head_pos=head_pos, horizontal=horizontal, place=place, resize=resize, selector=selector, width=width, left=left, right=right, top=top, bottom=bottom), variant, 'frame')
    source = as_source(source, constants=False)
    sink = as_sink(sink)
    open = as_open(open)
    return parse(drop_none(type='frame', attrs=attrs, source=source, sink=sink, open=open, children=list(children) or None, id=id, head=head), Frame)


def addon(
    value: Any = None,
    *,
    attrs: dict[str, Any] | None = None,
    data: Any = None,
    sink: Any = None,
    options: Any | None = None,
    tag: str | None = None,
    updates: Any = None,
    url: str | None = None,
) -> Addon:
    """Build a `addon` node (the wire type `addon`)."""
    data = as_source(data, default=value)
    sink = as_sink(sink)
    updates = as_source(updates)
    return parse(drop_none(type='addon', attrs=attrs, data=data, sink=sink, updates=updates, options=options, tag=tag, url=url), Addon)


def payload(
    *,
    value: Any = None,
) -> Payload:
    """Build a `payload` node (the wire type `payload`)."""
    attrs = None
    return parse(drop_none(type='payload', attrs=attrs, value=value), Payload)


def loom(
    *children: Accrete,
    classes: list[str] | str | None = None,
    enter_modifier: EnterModifier | str | None = None,
    flatten: bool | None = None,
    reset: ResetMode | str | None = None,
    selector: str | None = None,
    sends: int | None = None,
    submit: list[str] | str | None = None,
    source: Any = None,
    sink: Any = None,
    tag: str | None = None,
    id: str | None = None,
) -> Loom:
    """Build a `loom` node (the wire type `loom`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, enter_modifier=enter_modifier, flatten=flatten, reset=reset, selector=selector, sends=sends, submit=as_set(submit))
    source = as_source(source, constants=False)
    sink = as_sink(sink)
    return parse(drop_none(type='loom', attrs=attrs, source=source, sink=sink, children=list(children) or None, id=id, tag=tag), Loom)


def svg(
    *children: Accrete,
    classes: list[str] | str | None = None,
    height: str | None = None,
    selector: str | None = None,
    width: str | None = None,
    id: str | None = None,
) -> Svg:
    """Build a `svg` node (the wire type `svg`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, height=height, selector=selector, width=width)
    return parse(drop_none(type='svg', attrs=attrs, children=list(children) or None, id=id), Svg)


def path(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    selector: str | None = None,
    source: Any = None,
    id: str | None = None,
) -> Path:
    """Build a `path` node (the wire type `path`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, selector=selector)
    source = as_source(source, default=value)
    return parse(drop_none(type='path', attrs=attrs, source=source, id=id), Path)


def tiles(
    *children: Accrete,
    check: str | None = None,
    classes: list[str] | str | None = None,
    collapsed: list[str] | None = None,
    deletable: bool | None = None,
    dir: Dir | str | None = None,
    draggable: bool | None = None,
    fields: list[Field | dict[str, Any]] | None = None,
    follow: bool | None = None,
    guides: bool | None = None,
    header: Header | dict[str, Any] | None = None,
    indent: str | None = None,
    indicator: Indicator | str | None = None,
    min_column: str | None = None,
    overflow: Overflow | str | None = None,
    rules: list[Rule | str] | None = None,
    selector: str | None = None,
    step: Step | dict[str, Any] | None = None,
    tree: bool | None = None,
    view: TileViewSource | dict[str, Any] | None = None,
    window: Window | dict[str, Any] | None = None,
    source: Any = None,
    sink: Any = None,
    items: list[Accrete] | None = None,
    id: str | None = None,
    variant: str | None = None,
) -> Tiles:
    """Build a `tiles` node (the wire type `tiles`)."""
    attrs = token_attrs(drop_none(check=check, **{'class': as_classes(classes)}, collapsed=collapsed, deletable=deletable, dir=dir, draggable=draggable, fields=fields, follow=follow, guides=guides, header=header, indent=indent, indicator=indicator, min_column=min_column, overflow=overflow, rules=rules, selector=selector, step=step, tree=tree, view=view, window=window), variant, 'tiles')
    source = as_source(source, constants=False)
    sink = as_sink(sink)
    return parse(drop_none(type='tiles', attrs=attrs, source=source, sink=sink, children=list(children) or None, id=id, items=items), Tiles)


def tree(
    *children: Accrete,
    check: str | None = None,
    classes: list[str] | str | None = None,
    collapsed: list[str] | None = None,
    deletable: bool | None = None,
    draggable: bool | None = None,
    guides: bool | None = None,
    indent: str | None = None,
    selector: str | None = None,
    source: Any = None,
    sink: Any = None,
    items: list[Accrete] | None = None,
    id: str | None = None,
) -> Tree:
    """Build a `tree` node (the wire type `tree`)."""
    attrs = drop_none(check=check, **{'class': as_classes(classes)}, collapsed=collapsed, deletable=deletable, draggable=draggable, guides=guides, indent=indent, selector=selector)
    source = as_source(source, constants=False)
    sink = as_sink(sink)
    return parse(drop_none(type='tree', attrs=attrs, source=source, sink=sink, children=list(children) or None, id=id, items=items), Tree)


def entry(
    *children: Accrete,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    selector: str | None = None,
    id: str | None = None,
) -> Entry:
    """Build a `entry` node (the wire type `entry`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, selector=selector)
    return parse(drop_none(type='entry', attrs=attrs, children=list(children) or None, id=id), Entry)


def button(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    oneshot: bool = False,
    selector: str | None = None,
    source: Any = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Button:
    """Build a `button` node (the wire type `button`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, oneshot=oneshot, selector=selector)
    source = as_source(source, default=value)
    return parse(drop_none(type='button', attrs=attrs, source=source, children=list(children) if children else None, id=id), Button)


def link(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    href: str | None = None,
    selector: str | None = None,
    source: Any = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Link:
    """Build a `link` node (the wire type `link`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, href=href, selector=selector)
    source = as_source(source, default=value)
    return parse(drop_none(type='link', attrs=attrs, source=source, children=list(children) if children else None, id=id), Link)


def image(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    desc: str | None = None,
    height: str | None = None,
    selector: str | None = None,
    thumb: bool = False,
    width: str | None = None,
    source: Any = None,
    id: str | None = None,
) -> Image:
    """Build a `image` node (the wire type `image`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, desc=desc, height=height, selector=selector, thumb=thumb, width=width)
    source = as_source(source, default=value)
    return parse(drop_none(type='image', attrs=attrs, source=source, id=id), Image)


def input(
    *,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    selector: str | None = None,
    source: Any = None,
    emit: Emit | dict[str, Any] | None = None,
    kind: InputKind | str | None = None,
    multiline: bool | None = None,
    newline: EnterModifier | str | None = None,
    placeholder: Any = None,
    tag: str | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Input:
    """Build a `input` node (the wire type `input`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, selector=selector)
    source = as_source(source, constants=False)
    placeholder = as_source(placeholder)
    return parse(drop_none(type='input', attrs=attrs, source=source, placeholder=placeholder, children=list(children) if children else None, id=id, emit=emit, kind=kind, multiline=multiline, newline=newline, tag=tag), Input)


def upload(
    *,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    selector: str | None = None,
    source: Any = None,
    accept: str | None = None,
    multiple: bool | None = None,
    placeholder: Any = None,
    tag: str | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Upload:
    """Build a `upload` node (the wire type `upload`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, selector=selector)
    source = as_source(source)
    placeholder = as_source(placeholder)
    return parse(drop_none(type='upload', attrs=attrs, source=source, placeholder=placeholder, children=list(children) if children else None, id=id, accept=accept, multiple=multiple, tag=tag), Upload)


def picker(
    *,
    classes: list[str] | str | None = None,
    dir: Dir | str | None = None,
    direction: Spot | dict[str, Any] | None = None,
    expand: bool | None = None,
    multiple: bool | None = None,
    pill: bool | None = None,
    selector: str | None = None,
    source: Any = None,
    emit: Emit | dict[str, Any] | None = None,
    items: list[Accrete] | None = None,
    kind: PickerKind | str | dict[str, Any] | None = None,
    options: Any = None,
    tag: str | None = None,
    id: str | None = None,
) -> Picker:
    """Build a `picker` node (the wire type `picker`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, dir=dir, direction=direction, expand=expand, multiple=multiple, pill=pill, selector=selector)
    source = as_source(source)
    options = as_source(options)
    return parse(drop_none(type='picker', attrs=attrs, source=source, options=options, id=id, emit=emit, items=items, kind=kind, tag=tag), Picker)


def text(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    format: str | None = None,
    live: bool | None = None,
    selector: str | None = None,
    tail: TextTailPreset | str | None = None,
    source: Any = None,
    id: str | None = None,
    variant: str | None = None,
) -> Text:
    """Build a `text` node (the wire type `text`)."""
    attrs = token_attrs(drop_none(**{'class': as_classes(classes)}, format=format, live=live, selector=selector, tail=tail), variant, 'text')
    source = as_source(source, default=value)
    return parse(drop_none(type='text', attrs=attrs, source=source, id=id), Text)


def stamp(
    *,
    data: dict[str, Any] | None = None,
    name: str | None = None,
) -> Stamp:
    """Build a `stamp` node (the wire type `stamp`)."""
    attrs = None
    return parse(drop_none(type='stamp', attrs=attrs, data=data, name=name), Stamp)


def glyph(
    *,
    classes: list[str] | str | None = None,
    preset: GlyphPreset | str | None = None,
    selector: str | None = None,
    size: str | None = None,
    id: str | None = None,
) -> Glyph:
    """Build a `glyph` node (the wire type `glyph`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, preset=preset, selector=selector, size=size)
    return parse(drop_none(type='glyph', attrs=attrs, id=id), Glyph)


def tag(
    *,
    classes: list[str] | str | None = None,
    clearable: bool | None = None,
    leaf_only: bool | None = None,
    placeholder: str | None = None,
    selector: str | None = None,
    source: Any = None,
    sink: Any = None,
    options: Any = None,
    id: str | None = None,
) -> Tag:
    """Build a `tag` node (the wire type `tag`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, clearable=clearable, leaf_only=leaf_only, placeholder=placeholder, selector=selector)
    source = as_source(source)
    sink = as_sink(sink)
    options = as_source(options)
    return parse(drop_none(type='tag', attrs=attrs, source=source, sink=sink, options=options, id=id), Tag)


def chart(
    *,
    classes: list[str] | str | None = None,
    selector: str | None = None,
    data: Any = None,
    updates: Any = None,
    sink: Any = None,
    id: str | None = None,
) -> Chart:
    """Build a `chart` node (the wire type `chart`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, selector=selector)
    data = as_source(data)
    updates = as_source(updates)
    sink = as_sink(sink)
    return parse(drop_none(type='chart', attrs=attrs, data=data, updates=updates, sink=sink, id=id), Chart)
