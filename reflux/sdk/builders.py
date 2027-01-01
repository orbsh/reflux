from __future__ import annotations

from typing import Any

from ._parse import as_classes, as_open, as_set, dest_map, drop_none, parse_node, slot_map, token_attrs
from .types import *  # noqa: F403 — the wire's names are the SDK's names
from .types import Accrete


__all__ = ["addon", "button", "chart", "chips", "entry", "frame", "glyph", "image", "input", "link", "loom", "path", "payload", "picker", "stamp", "svg", "tag", "text", "tiles", "upload"]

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
    open: OpenAttr | None = None,
    place: Place | str | None = None,
    resize: FrameResize | dict[str, Any] | None = None,
    role: str | None = None,
    width: str | None = None,
    left: str | None = None,
    right: str | None = None,
    top: str | None = None,
    bottom: str | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    head: Accrete | None = None,
    id: str | None = None,
    variant: str | None = None,
) -> Frame:
    """Build a `frame` node (the wire type `frame`)."""
    attrs = token_attrs(drop_none(accept=accept, **{'class': as_classes(classes)}, direction=direction, dismiss=dismiss, draggable=draggable, grid=grid, head_pos=head_pos, horizontal=horizontal, open=as_open(open), place=place, resize=resize, role=role, width=width, left=left, right=right, top=top, bottom=bottom), variant, 'frame')
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='frame', attrs=attrs, slot=slot, dest=dest, children=list(children) or None, id=id, head=head), Frame)


def addon(
    value: Any = None,
    *,
    attrs: dict[str, Any] | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    element: str | None = None,
    options: Any | None = None,
    url: str | None = None,
) -> Addon:
    """Build a `addon` node (the wire type `addon`)."""
    slot = slot_map(slot, default_key='data', default=value)
    dest = dest_map(dest)
    return parse_node(drop_none(type='addon', attrs=attrs, slot=slot, dest=dest, element=element, options=options, url=url), Addon)


def payload(
    *,
    value: Any = None,
) -> Payload:
    """Build a `payload` node (the wire type `payload`)."""
    attrs = None
    return parse_node(drop_none(type='payload', attrs=attrs, value=value), Payload)


def loom(
    *children: Accrete,
    box: bool | None = None,
    classes: list[str] | str | None = None,
    enter_modifier: EnterModifier | str | None = None,
    flatten: bool | None = None,
    reset: ResetMode | str | None = None,
    role: str | None = None,
    sends: int | None = None,
    stack: bool | None = None,
    submit: list[str] | str | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    tag: str | None = None,
    id: str | None = None,
) -> Loom:
    """Build a `loom` node (the wire type `loom`)."""
    attrs = drop_none(box=box, **{'class': as_classes(classes)}, enter_modifier=enter_modifier, flatten=flatten, reset=reset, role=role, sends=sends, stack=stack, submit=as_set(submit))
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='loom', attrs=attrs, slot=slot, dest=dest, children=list(children) or None, id=id, tag=tag), Loom)


def svg(
    *children: Accrete,
    classes: list[str] | str | None = None,
    height: str | None = None,
    role: str | None = None,
    width: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
) -> Svg:
    """Build a `svg` node (the wire type `svg`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, height=height, role=role, width=width)
    slot = slot_map(slot)
    return parse_node(drop_none(type='svg', attrs=attrs, slot=slot, children=list(children) or None, id=id), Svg)


def path(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
) -> Path:
    """Build a `path` node (the wire type `path`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, role=role)
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='path', attrs=attrs, slot=slot, id=id), Path)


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
    role: str | None = None,
    rules: list[Rule | str] | None = None,
    step: Step | dict[str, Any] | None = None,
    tree: bool | None = None,
    window: Window | dict[str, Any] | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    roles: list[Accrete] | None = None,
    id: str | None = None,
    variant: str | None = None,
) -> Tiles:
    """Build a `tiles` node (the wire type `tiles`)."""
    attrs = token_attrs(drop_none(check=check, **{'class': as_classes(classes)}, collapsed=collapsed, deletable=deletable, dir=dir, draggable=draggable, fields=fields, follow=follow, guides=guides, header=header, indent=indent, indicator=indicator, min_column=min_column, overflow=overflow, role=role, rules=rules, step=step, tree=tree, window=window), variant, 'tiles')
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='tiles', attrs=attrs, slot=slot, dest=dest, children=list(children) or None, id=id, roles=roles), Tiles)


def entry(
    *children: Accrete,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    role: str | None = None,
    id: str | None = None,
) -> Entry:
    """Build a `entry` node (the wire type `entry`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, horizontal=horizontal, role=role)
    return parse_node(drop_none(type='entry', attrs=attrs, children=list(children) or None, id=id), Entry)


def button(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    oneshot: bool = False,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Button:
    """Build a `button` node (the wire type `button`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, oneshot=oneshot, role=role)
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='button', attrs=attrs, slot=slot, children=list(children) if children else None, id=id), Button)


def link(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    href: str | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Link:
    """Build a `link` node (the wire type `link`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, href=href, role=role)
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='link', attrs=attrs, slot=slot, children=list(children) if children else None, id=id), Link)


def image(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    desc: str | None = None,
    height: str | None = None,
    role: str | None = None,
    thumb: bool = False,
    width: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
) -> Image:
    """Build a `image` node (the wire type `image`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, desc=desc, height=height, role=role, thumb=thumb, width=width)
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='image', attrs=attrs, slot=slot, id=id), Image)


def input(
    *,
    classes: list[str] | str | None = None,
    emit: Emit | dict[str, Any] | None = None,
    horizontal: bool | None = None,
    kind: InputKind | str | None = None,
    multiline: bool | None = None,
    newline: EnterModifier | str | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    tag: str | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Input:
    """Build a `input` node (the wire type `input`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, emit=emit, horizontal=horizontal, kind=kind, multiline=multiline, newline=newline, role=role)
    slot = slot_map(slot)
    return parse_node(drop_none(type='input', attrs=attrs, slot=slot, children=list(children) if children else None, id=id, tag=tag), Input)


def upload(
    *,
    accept: str | None = None,
    classes: list[str] | str | None = None,
    horizontal: bool | None = None,
    multiple: bool | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    tag: str | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Upload:
    """Build a `upload` node (the wire type `upload`)."""
    attrs = drop_none(accept=accept, **{'class': as_classes(classes)}, horizontal=horizontal, multiple=multiple, role=role)
    slot = slot_map(slot)
    return parse_node(drop_none(type='upload', attrs=attrs, slot=slot, children=list(children) if children else None, id=id, tag=tag), Upload)


def picker(
    *,
    classes: list[str] | str | None = None,
    dir: Dir | str | None = None,
    direction: Spot | dict[str, Any] | None = None,
    emit: Emit | dict[str, Any] | None = None,
    expand: bool | None = None,
    kind: PickerKind | str | dict[str, Any] | None = None,
    multiple: bool | None = None,
    pill: bool | None = None,
    prefetch: int | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    roles: list[Accrete] | None = None,
    tag: str | None = None,
    id: str | None = None,
    children: list[Accrete] | None = None,
) -> Picker:
    """Build a `picker` node (the wire type `picker`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, dir=dir, direction=direction, emit=emit, expand=expand, kind=kind, multiple=multiple, pill=pill, prefetch=prefetch, role=role)
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='picker', attrs=attrs, slot=slot, dest=dest, children=list(children) if children else None, id=id, roles=roles, tag=tag), Picker)


def text(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    format: str | None = None,
    live: bool | None = None,
    role: str | None = None,
    tail: TextTailPreset | str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
    variant: str | None = None,
) -> Text:
    """Build a `text` node (the wire type `text`)."""
    attrs = token_attrs(drop_none(**{'class': as_classes(classes)}, format=format, live=live, role=role, tail=tail), variant, 'text')
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='text', attrs=attrs, slot=slot, id=id), Text)


def stamp(
    *,
    data: dict[str, Any] | None = None,
    name: str | None = None,
) -> Stamp:
    """Build a `stamp` node (the wire type `stamp`)."""
    attrs = None
    return parse_node(drop_none(type='stamp', attrs=attrs, data=data, name=name), Stamp)


def glyph(
    *,
    classes: list[str] | str | None = None,
    preset: GlyphPreset | str | None = None,
    role: str | None = None,
    size: str | None = None,
    id: str | None = None,
) -> Glyph:
    """Build a `glyph` node (the wire type `glyph`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, preset=preset, role=role, size=size)
    return parse_node(drop_none(type='glyph', attrs=attrs, id=id), Glyph)


def tag(
    *,
    classes: list[str] | str | None = None,
    clearable: bool | None = None,
    leaf_only: bool | None = None,
    placeholder: str | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    id: str | None = None,
) -> Tag:
    """Build a `tag` node (the wire type `tag`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, clearable=clearable, leaf_only=leaf_only, placeholder=placeholder, role=role)
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='tag', attrs=attrs, slot=slot, dest=dest, id=id), Tag)


def chart(
    *,
    classes: list[str] | str | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    dest: dict[str, Any] | None = None,
    id: str | None = None,
) -> Chart:
    """Build a `chart` node (the wire type `chart`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, role=role)
    slot = slot_map(slot)
    dest = dest_map(dest)
    return parse_node(drop_none(type='chart', attrs=attrs, slot=slot, dest=dest, id=id), Chart)


def chips(
    value: Any = None,
    *,
    classes: list[str] | str | None = None,
    part: int | None = None,
    role: str | None = None,
    slot: dict[str, Any] | None = None,
    id: str | None = None,
) -> Chips:
    """Build a `chips` node (the wire type `chips`)."""
    attrs = drop_none(**{'class': as_classes(classes)}, part=part, role=role)
    slot = slot_map(slot, default_key='value', default=value)
    return parse_node(drop_none(type='chips', attrs=attrs, slot=slot, id=id), Chips)
