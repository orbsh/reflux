from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, RootModel, conint


# ADR 0031 §1: where a value is authoritative is a closed enumeration, not a namespace.
Scope = Literal['remote', 'local', 'both']

__all__ = ["Accept", "AddonAttrs", "Align", "ButtonAttr", "ChartAttr", "ChipsAttr", "ClassAttr", "DateTimeLang", "DateTimePrecision", "Debounce", "Dir", "Draggable", "EnterModifier", "FieldModel", "GlyphPreset", "HeaderSide", "ImageAttr", "Indicator", "InputKind", "LinkAttr", "Overflow", "Payload", "PickerBare", "PickerStated1", "PickerStated2", "PickerStated3", "PickerStated4", "PickerStated5", "PickerStated", "Place", "ResetMode", "ResizeEdge", "Rule", "SizeAttr", "SlotBind", "SlotMap", "SpotH", "SpotV", "Stamp", "Step1", "Step2", "Step", "SubmitMode", "SubmitSet", "TagAttr", "TextTailPreset", "Throttle", "ToggleOpen", "UploadAttr", "Window", "Chips", "DestBind", "DestMap", "Emit", "FrameResize", "GlyphAttr", "Header", "Image", "InputAttr", "LoomAttr", "OpenAttr", "Path", "PickerKind", "Spot", "Tag", "TextAttr", "TilesAttr", "Addon", "Chart", "FrameAttr", "Glyph", "PickerAttr", "Text", "Button", "Entry", "Frame", "Input", "Link", "Loom", "Picker", "Svg", "Tiles", "Upload", "Accrete", "Scope"]



class Accept(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    tag: str | None = None


class AddonAttrs(BaseModel):
    model_config = ConfigDict(
        extra='allow',
    )


class Align(Enum):
    start = 'start'
    center = 'center'
    end = 'end'


class ButtonAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    oneshot: bool | None = False
    role: str | None = None


class ChartAttr(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    class_: list[str] | None = Field(None, alias='class')
    role: str | None = None


class ChipsAttr(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    class_: list[str] | None = Field(None, alias='class')
    part: conint(ge=-1, le=1) | None = Field(
        None,
        description='Which array parts to show: -1 last item, 0 all items, 1 first item (default 0).',
    )
    role: str | None = None


class ClassAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    horizontal: bool | None = Field(
        None,
        description="The container's own layout direction (same field as FrameAttr; ADR 0010 defect fix:\npreviously only Case knew about horizontal, so the col class of select/rack could not be\noverridden by its own attrs — the parent case's horizontal only governed the parent div).",
    )
    role: str | None = None


class DateTimeLang(Enum):
    zh = 'zh'
    en = 'en'


class DateTimePrecision(Enum):
    date = 'date'
    hour = 'hour'
    minute = 'minute'
    second = 'second'


class Debounce(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    debounce: conint(ge=0)


class Dir(Enum):
    row = 'row'
    row_reverse = 'row-reverse'
    col = 'col'
    col_reverse = 'col-reverse'


class Draggable(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    tag: str | None = None


class EnterModifier(Enum):
    ctrl = 'ctrl'
    alt = 'alt'
    shift = 'shift'


class FieldModel(BaseModel):
    align: Align | None = Field(
        None,
        description="Where the field's content sits horizontally inside its cell (ADR 0094): inside the cell\nbox, which always fills the field's track. Absent = `start`. Header leaf cells follow it.",
    )
    key: str
    selectors: list[str] | None = Field(
        None,
        description="Extra class tokens for this field's cells: a field is not an element, so it is addressed\nthe way the rest of the renderer addresses things (ADR 0031 §4).",
    )
    title: str | None = Field(
        None, description="The header text; absent falls back to the key's leaf."
    )
    valign: Align | None = Field(
        None,
        description="Where the field's content sits vertically inside its cell (ADR 0094). Absent = `center`,\nwhich is what a row already did. Header leaf cells follow it.",
    )
    width: str | None = Field(
        None,
        description='A CSS track size (`12rem`, `minmax(0, 2fr)`); absent is `minmax(0, 1fr)`.',
    )


class GlyphPreset(Enum):
    tool = 'tool'
    workflow = 'workflow'
    search = 'search'
    thinking = 'thinking'
    streaming = 'streaming'
    document = 'document'
    code = 'code'
    database = 'database'
    voice = 'voice'
    browser = 'browser'
    image = 'image'
    inference = 'inference'
    memory = 'memory'
    done = 'done'
    retry = 'retry'
    retry_warn = 'retry_warn'
    rate_limit = 'rate_limit'
    upload = 'upload'
    download = 'download'
    cloud_sync = 'cloud_sync'
    save = 'save'
    verify = 'verify'
    send = 'send'
    export = 'export'
    reconnect = 'reconnect'
    live = 'live'
    record_mic = 'record_mic'
    record_video = 'record_video'
    notify = 'notify'
    locate = 'locate'
    delete = 'delete'
    connect = 'connect'
    boost = 'boost'
    pairing = 'pairing'
    pay = 'pay'
    bill = 'bill'
    analytics = 'analytics'
    metrics = 'metrics'
    write = 'write'
    sort = 'sort'
    archive = 'archive'
    approve = 'approve'
    delivery = 'delivery'
    deploy = 'deploy'
    security = 'security'
    alert = 'alert'
    merge = 'merge'
    container = 'container'
    key = 'key'
    swipe = 'swipe'
    maintenance = 'maintenance'


class HeaderSide(Enum):
    start = 'start'
    end = 'end'


class ImageAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    desc: str | None = None
    height: str | None = None
    role: str | None = None
    thumb: bool | None = False
    width: str | None = None


class Indicator(Enum):
    top = 'top'
    bottom = 'bottom'
    left = 'left'
    right = 'right'


class InputKind(Enum):
    bool = 'bool'
    number = 'number'
    text = 'text'
    password = 'password'
    button = 'button'
    submit = 'submit'


class LinkAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    href: str = Field(
        ...,
        description='The address, written as `<a href>`. A path (`/chat`) is followed by the host runtime as a\npage turn without a reload; anything else is left to the browser. The same value lets the\nruntime mark the link whose path is the page now showing (`aria-current="page"`).',
    )
    role: str | None = None


class Overflow(Enum):
    wrap = 'wrap'
    wrap_reverse = 'wrap-reverse'
    grow = 'grow'
    stack = 'stack'


class Payload(BaseModel):
    value: Any | None = None
    type: Literal['payload'] = 'payload'


class PickerBare(Enum):
    text = 'text'
    bool = 'bool'


class PickerStated1(BaseModel):
    max: float
    min: float
    quick: bool | None = Field(
        None,
        description="One click takes the value away and keeps it; the next click puts it back.\n\nNot the same gesture as clicking the notch already held (which is how every ladder clears,\nand which asks you to aim at the notch you are on): `quick` makes the HEAD the toggle, so a\nvalue can be dropped and restored without looking at the scale. That is what a filter wants\n— out of the way in one click, back exactly where it was in another.\n\nThe kept value is this control's own, never sent anywhere: it is the memory of a gesture,\nnot a second value. Toggling while a value is held overwrites it, so what comes back is\nalways the value that was just put away.",
    )
    step: float | None = None
    tint: str | None = Field(
        None,
        description='The colour of the control and of the run it lights — ONE colour for both, because the chip\nand the rungs are the same control saying the same thing: chip = the value, rungs = the\nscale it is read on.\n\nIt is a **semantic** colour, not a theme one: the accent is "this page\'s voice", a tint is\n"what this number is about" — urgency is red the way a warning is red, importance is amber\nthe way a mark is amber. A new semantics is allowed to bring its own colour, so the value\nis a plain CSS colour and any of the three forms is taken: `#cc241d`, `oklch(0.6 0.2 30)`,\nor `var(--error)` — a reference to a token the page already has, which is how a control\nfollows a palette it was not told about.\n\nAbsent, the page\'s accent. A value carrying `;` or braces is ignored (it would leave the\ndeclaration it is written into). A mark with no value on it stays muted either way: the\ncolour is the state, so a control nobody has touched must not glow.',
    )
    type: Literal['number']
    unit: str | None = None


class PickerStated2(BaseModel):
    type: Literal['color']


class PickerStated3(BaseModel):
    lang: DateTimeLang | None = DateTimeLang('zh')
    precision: DateTimePrecision | None = DateTimePrecision('second')
    range: bool | None = False
    type: Literal['datetime']


class PickerStated4(BaseModel):
    candidates: list[str] | None = None
    type: Literal['text']


class PickerStated5(BaseModel):
    labels: list[str] = Field(
        ...,
        description='`[off, on]` — the two words the switch shows, in the order it reads them.',
        max_length=2,
        min_length=2,
    )
    type: Literal['bool']


class PickerStated(
    RootModel[
        PickerStated1 | PickerStated2 | PickerStated3 | PickerStated4 | PickerStated5
    ]
):
    root: (
        PickerStated1 | PickerStated2 | PickerStated3 | PickerStated4 | PickerStated5
    ) = Field(..., description='The picker kinds that declare their domain.')


class Place(Enum):
    inline = 'inline'
    anchor = 'anchor'
    viewport = 'viewport'


class ResetMode(Enum):
    keep = 'keep'
    clear = 'clear'
    default = 'default'


class ResizeEdge(Enum):
    top = 'top'
    bottom = 'bottom'
    left = 'left'
    right = 'right'


class Rule(Enum):
    outer_horizontal = 'outer-horizontal'
    outer_vertical = 'outer-vertical'
    inner_horizontal = 'inner-horizontal'
    inner_vertical = 'inner-vertical'


class SizeAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    height: str | None = None
    role: str | None = None
    width: str | None = None


class SlotBind(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    default: Any | None = None
    name: str | None = None
    path: Any | None = None
    scope: Scope | None = None


class SlotMap(RootModel[dict[str, SlotBind]]):
    root: dict[str, SlotBind]


class SpotH(Enum):
    left = 'left'
    center = 'center'
    right = 'right'


class SpotV(Enum):
    top = 'top'
    center = 'center'
    bottom = 'bottom'


class Stamp(BaseModel):
    data: dict[str, Any]
    name: str
    type: Literal['stamp'] = 'stamp'


class Step1(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    timer: conint(ge=0)


class Step2(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    slot: str


class Step(RootModel[Step1 | Step2]):
    root: Step1 | Step2 = Field(
        ...,
        description='What advances the stage (ADR 0031 §4). Exactly two answers, because there are exactly two ways\nan item gets there: a clock this node owns, or a slot the world writes. Omitted = no stepping.',
    )


class SubmitMode(Enum):
    enter = 'enter'
    button = 'button'
    change = 'change'


class SubmitSet(RootModel[SubmitMode | list[SubmitMode]]):
    root: SubmitMode | list[SubmitMode] = Field(
        ...,
        description='A bare string or a list on the wire: `submit: enter` and `submit: [enter]`\nsay the same thing, so the one-mode case (nearly every frame) does not have\nto remember the list syntax.',
    )


class TagAttr(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    class_: list[str] | None = Field(None, alias='class')
    clearable: bool | None = Field(
        None,
        description='Draw the clear/delete control when a path is set (default true).',
    )
    leaf_only: bool | None = Field(
        None,
        description='Show only the leaf name in the capsule instead of the whole path (default false).',
    )
    placeholder: str | None = Field(
        None, description='Text shown when the path is empty (default `＋`).'
    )
    role: str | None = None


class TextTailPreset(Enum):
    dot = 'dot'
    bar = 'bar'
    sparkle = 'sparkle'
    ring = 'ring'
    block = 'block'
    dots = 'dots'


class Throttle(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    throttle: conint(ge=0)


class ToggleOpen(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    toggle: bool


class UploadAttr(BaseModel):
    accept: str | None = None
    class_: list[str] | None = Field(None, alias='class')
    horizontal: bool | None = None
    multiple: bool | None = None
    role: str | None = None


class Window(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    size: conint(ge=1)


class Chips(BaseModel):
    attrs: ChipsAttr | None = None
    id: str | None = None
    slot: SlotMap | None = Field(
        None, description='ADR 0117 channel map: `value` (string or string array).'
    )
    type: Literal['chips'] = 'chips'


class DestBind(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    merge: bool | None = None
    name: str | None = None
    scope: Scope | None = None


class DestMap(RootModel[dict[str, DestBind]]):
    root: dict[str, DestBind]


class Emit(RootModel[Debounce | Throttle]):
    root: Debounce | Throttle = Field(
        ...,
        description='How a field\'s change reaches the loom (ADR 0032 §8). The keystroke updates the field\'s own copy at\nonce — what this decides is when the *loom* hears about it, which is what `submit: [change]` turns\ninto frames. Closed, and one arm at a time: debounce and throttle answer different questions (wait\nfor quiet, or keep a cadence), and a frame asking for both is asking for a shape nobody wants.\n\nAbsent means `{debounce: 250}`: typing stays instant (the display is the field\'s own signal), while\na per-keystroke `[change]` submit becomes one frame per pause instead of one frame per letter —\nwithout it a `sends: 1` loom spends its only send on the first character. `{debounce: 0}` is the\nway back to "every keystroke, at once".',
    )


class FrameResize(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    edge: ResizeEdge | None = ResizeEdge('top')
    max: float | None = None
    min: float | None = None


class GlyphAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    preset: GlyphPreset | None = Field(
        None, description='Preset icon; absent = `thinking`.'
    )
    role: str | None = None
    size: str | None = Field(
        None, description='CSS length for both sides; absent = `1em`.'
    )


class Header(BaseModel):
    layers: conint(ge=1, le=2) | None = Field(
        None,
        description='`1` (default) or `2`: how many LINES of header cells there are along the field axis. A\ndirection word (`rows`) named where the header sat, which stopped being true the moment\n`dir: row` made the header a column; a layer is one line whatever axis it runs on.',
    )
    role: str
    side: HeaderSide | None = Field(
        None,
        description='Where the header sits on the field axis (ADR 0099): absent = start.',
    )


class Image(BaseModel):
    attrs: ImageAttr | None = None
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['image'] = 'image'


class InputAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    emit: Emit | None = None
    horizontal: bool | None = None
    kind: InputKind | None = None
    multiline: bool | None = None
    newline: EnterModifier | None = None
    role: str | None = None


class LoomAttr(BaseModel):
    box: bool | None = Field(
        None,
        description='Shaped-loom box (ADR 0115): draws the card edge and uniform padding (`boxed`, since `box`\nis a Rust keyword).',
    )
    class_: list[str] | None = Field(None, alias='class')
    enter_modifier: EnterModifier | None = Field(
        None,
        description="Which modifier must be held with Enter for this loom's `enter` trigger to fire. Absent =\nplain Enter; set = modifier + Enter only, and plain Enter falls through (a multiline input\ninserts its native newline). Ignored when `submit` does not include `enter`.",
    )
    flatten: bool | None = Field(
        None,
        description="Pull the keys of direct child looms into this loom's own scope (ADR 0072). One level only: a\nchild loom that should flatten its own children says so itself. Keys pulled in must not\ncollide with any other key in the scope.",
    )
    reset: ResetMode | None = Field(
        None, description='What the fields become after a send. Absent = `keep`.'
    )
    role: str | None = None
    sends: int | None = Field(
        None,
        description="How many sends this loom has: absent or `-1` = unlimited, `0` = locked from the start. Each send\ntakes one; at zero the loom's fields are disabled and it refuses to send (ADR 0032 §5).",
    )
    stack: bool | None = Field(
        None,
        description="Lay the loom's children as a vertical stack instead of one row.",
    )
    submit: SubmitSet | None = Field(
        None, description='When to send. Absent = `[enter]`.'
    )


class OpenAttr(RootModel[bool | ToggleOpen]):
    root: bool | ToggleOpen = Field(
        ...,
        description='Static `open` configuration (ADR 0117): Fixed/Toggle stay attrs, Bound moved to `slot.open`.',
    )


class Path(BaseModel):
    attrs: ClassAttr | None = None
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['path'] = 'path'


class PickerKind(RootModel[PickerBare | PickerStated]):
    root: PickerBare | PickerStated = Field(
        ...,
        description='How a picker takes its value (ADR 0050). A picker is several components under one name — a menu,\na slider, a switch — so unlike `InputKind` its kind carries the domain: an interval for the\nslider, a word list for the menu, nothing at all for the switch.\n\nThe wire keeps the asymmetry, because the asymmetry carries information: a kind that declares\nnothing is a bare word, and a kind that declares something is a map with a `type`.\n\n```text\nkind: bool\nkind: text\nkind: {type: number, min: 0, max: 64, step: 1}\nkind: {type: text, candidates: [solid, dashed]}\n```',
    )


class Spot(BaseModel):
    h: SpotH
    v: SpotV


class Tag(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    attrs: TagAttr | None = None
    dest: DestMap | None = Field(
        None,
        description='ADR 0117 uplink map: `value` (old sink for add/delete gestures).',
    )
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `value` (current path), `options` (producer-written menu).',
    )
    type: Literal['tag'] = 'tag'


class TextAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    format: str | None = None
    live: bool | None = Field(
        None,
        description='Report streaming liveness (`live beat-a|beat-b`) on changes without drawing a tail glyph;\nused when a sibling component (a `glyph`) shows the moving indicator. Absent = false.',
    )
    role: str | None = None
    tail: TextTailPreset | None = Field(
        None,
        description='Typing-cursor preset while text changes (`dot`, `bar`, `sparkle`, `ring`, `block`, `dots`);\nomitted when absent.',
    )


class TilesAttr(BaseModel):
    check: str | None = Field(
        None,
        description="Tree mode: a JSON Pointer into a row node's wire shape; three-valued selection on parents.",
    )
    class_: list[str] | None = Field(None, alias='class')
    collapsed: list[str] | None = Field(
        None,
        description='Tree mode: initial closed paths; expansion is browser state and never goes on the wire.',
    )
    deletable: bool | None = Field(
        None,
        description='Tree mode: draw a delete control per row; a click emits `{op: "delete", path}`.',
    )
    dir: Dir | None = Field(
        None,
        description="Which way the ITEMS flow (ADR 0035), in flex's sense. `row` is a strip: items left to right,\nand each entry's fields run down it, in the grid's ROW axis. `col` (default) is a list: items\ntop to bottom, each entry's fields across it, in the grid's COLUMN axis — the table every\nframe already draws. `row-reverse` / `col-reverse` keep the shape and reverse the order the\nitems arrive in.",
    )
    draggable: bool | None = Field(
        None,
        description='Tree mode: rows may be dragged onto another row (re-parent) or onto the background (root).',
    )
    fields: list[FieldModel] | None = Field(
        None,
        description='Absent = each item is a node drawn as it is, one block per item. Present = each item is an\nENTRY and each field projects one of its children into a cell (ADR 0031 §4).',
    )
    follow: bool | None = Field(
        None,
        description='Automatic tail-follow policy (ADR 0098, ADR 0099). Absent means `true`; explicit `false`\nturns it off. It applies only when there is no `window` and the element is a scrolling\nviewport; it is not tied to overflow geometry.',
    )
    guides: bool | None = Field(
        None,
        description='Tree mode: draw one guide line per level across the indent; `true` when absent.',
    )
    header: Header | None = Field(
        None,
        description='Absent = no header row. The cells carry `role`, so the frame styles its own header.',
    )
    indent: str | None = Field(
        None,
        description='Tree mode: one level of indent; a CSS length, `1rem` when absent.',
    )
    indicator: Indicator | None = Field(
        None,
        description='Where the built-in window indicator sits (ADR 0100): `top` / `bottom` / `left` / `right`.\nAbsent = `bottom` whenever `window` is present; an explicit value without `window` is\nrefused at load. It is a state display, not an input — control stays `step` / timer / slot.',
    )
    min_column: str | None = Field(
        None,
        description='A `d1`-only parameter of the cross-axis `wrap` (ADR 0096, revised by ADR 0099): equal\ncolumns that fill the row (`repeat(auto-fill, minmax(min(<value>, 100%), 1fr))`). It stays a\none-dimensional list (`d1`); `fields` is a different data shape and wins by being refused\nwith this field at load. Valid only with `overflow: wrap` and `dir` absent/`row`.',
    )
    overflow: Overflow | None = Field(
        None,
        description='Geometry overflow (ADR 0099): `wrap` / `wrap-reverse` / `grow` / `stack`. Absent defaults\nto `grow`. See [`Overflow`].',
    )
    role: str | None = None
    rules: list[Rule] | None = Field(
        None,
        description='Which straight rules the grid draws (ADR 0094). Absent or empty = no rules. Any subset of\n`outer-horizontal` / `outer-vertical` / `inner-horizontal` / `inner-vertical`, read in\nphysical screen orientation; the order is not significant. Only meaningful with `fields`\n(the two-dimensional mode); on a one-dimensional list it draws nothing.',
    )
    step: Step | None = Field(
        None,
        description='What advances the window. Only meaningful with a `window`: a stepper with nothing to step is\na frame error at load, not a clock that ticks for nobody.',
    )
    tree: bool | None = Field(
        None,
        description='Opt in to the tree mode (ADR 0115): rows nest by their path ids (`a/b`), with twisty\nexpansion, guides, checks and optional drag/delete gestures. Absent/false = the ordinary\nlist/grid.',
    )
    window: Window | None = Field(
        None,
        description='Absent = every item is laid out and nothing steers; present = that many consecutive items\nare on stage at once, starting at the cursor (ADR 0031 §4).',
    )


class Addon(BaseModel):
    attrs: AddonAttrs | None = Field(
        None,
        description='Dynamic DOM attributes, applied as-is to the placeholder. `id` is owned by the host and\nis ignored here; `class`/`style` are ordinary attributes, not typed size/class fields.',
    )
    dest: DestMap | None = Field(
        None, description='ADR 0117 uplink map: `value` (old sink from `host.send`).'
    )
    element: str | None = Field(
        None,
        description='The placeholder element the host creates. Absent = `div`; `canvas` creates a canvas.',
    )
    options: Any | None = Field(
        None,
        description="The **dynamic bag** of module-private options (ADR 0017): renderer configuration the core\ndoes not know, handed to the module's `mount(el, data, host, options)` as it is, interpreting\nnot one key. Absent/Null = `{}`.",
    )
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `data` (initial snapshot, old `data`/source) and `updates` (delta rows).',
    )
    url: str = Field(
        ...,
        description='The address of the ES module on the CDN (exports the mount/update/resize/unmount contract).',
    )
    type: Literal['addon'] = 'addon'


class Chart(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    attrs: ChartAttr | None = None
    dest: DestMap | None = Field(
        None, description='ADR 0117 uplink map: `value` (old sink for chart gestures).'
    )
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `data` (initial snapshot) and `updates` (delta rows).',
    )
    type: Literal['chart'] = 'chart'


class FrameAttr(BaseModel):
    accept: Accept | None = Field(
        None,
        description='What cargo this box takes (ADR 0034). Absent `tag` = takes any. Needs `sink`:\na drop that cannot emit is a frame error at load.',
    )
    class_: list[str] | None = Field(None, alias='class')
    direction: Spot | None = Field(
        None,
        description='Where the body sits relative to the head (`place: anchor`) or which edge it hugs\n(`place: viewport`, the drawer). Absent = `{h: left, v: bottom}` for anchor and\n`{h: left, v: center}` for a drawer (ADR 0097).',
    )
    dismiss: bool | None = Field(
        None,
        description='A click outside the body closes an overlay. Absent = true for an anchor and a drawer, false\nfor a bound modal (which closes by clearing its slot).',
    )
    draggable: Draggable | None = Field(
        None,
        description='This box may be dragged away (ADR 0034). Its cargo is its own subtree — there\nis no second payload to keep in step with it.',
    )
    grid: Any | None = None
    head_pos: Spot | None = Field(
        None,
        description='`inline` only: where the head sits on the body border (`{h: left, v: top}` = top-left\ncorner). Absent = the head stays in normal flow before the body (ADR 0097).',
    )
    horizontal: bool | None = None
    open: OpenAttr | None = Field(
        None,
        description='Static visibility: `true`/`false` or `{toggle: initial}` (ADR 0117). A bound open state\nlives in `slot.open`, not here.',
    )
    place: Place | None = Field(
        None, description='Where the body sits (ADR 0089). Absent = `inline`.'
    )
    resize: FrameResize | None = Field(
        None,
        description='An edge the user may drag to resize this box locally (ADR 0113). Absent = fixed size.',
    )
    role: str | None = None
    style: dict[str, Any] | None = Field(
        None,
        description='Inline style, written as it is. This is the surface `group` had: a frame can\nsay everything a `group` could.',
    )
    width: str | None = Field(
        None,
        description="`viewport` only: the body's width. Absent = whatever the class says.",
    )
    left: str | None = None
    right: str | None = None
    top: str | None = None
    bottom: str | None = None


class Glyph(BaseModel):
    attrs: GlyphAttr | None = None
    id: str | None = None
    type: Literal['glyph'] = 'glyph'


class PickerAttr(BaseModel):
    class_: list[str] | None = Field(None, alias='class')
    dir: Dir | None = Field(
        None,
        description='Which way the options run: `row` is a row of buttons, `col` (the default) a list. It lays out both\nthe standing form and what a fold opens.',
    )
    direction: Spot | None = Field(
        None,
        description='Where the folded menu opens relative to the trigger (ADR 0097): `{h: left, v: bottom}` is\nbelow and start-aligned (the default); `{h: left, v: top}` opens above.',
    )
    emit: Emit | None = None
    expand: bool | None = Field(
        None,
        description="Whether the options fold away behind the current choice (`true`) or stand in the page as they are\n(the default). Open and closed is the renderer's own state — it never travels.",
    )
    kind: PickerKind | None = None
    multiple: bool | None = Field(
        None,
        description='Whether more than one option may be chosen. A single choice is one key; several are a list of them,\nwhich is what the field then packs.',
    )
    pill: bool | None = Field(
        None,
        description='The menu as one horizontal capsule with a sliding thumb (`true`; ADR 0075). Single-choice,\nalways open: conflicts with `multiple` and `expand`, and with a column `dir` — refused at load.',
    )
    prefetch: conint(ge=0, le=255) | None = Field(
        None,
        description='Live-option prefetch depth (ADR 0116): `load` asks request this many levels below the\nbranch path; `0` disables hover/focus prefetch (expand-only). Absent = 2.',
    )
    role: str | None = None


class Text(BaseModel):
    attrs: TextAttr | None = None
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['text'] = 'text'


class Button(BaseModel):
    attrs: ButtonAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The button's label content, composed as nodes; `source` is the string fallback when absent\n(ADR 0077).",
    )
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['button'] = 'button'


class Entry(BaseModel):
    attrs: ClassAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The fields. A child's `attrs.role` is the field's name, so a field projects by that\nkey rather than by position — reordering fields cannot move a value to another field.",
    )
    id: str | None = Field(
        None,
        description='The item\'s key (ADR 0031 §4, "Every item has a key"): an entry that names itself keeps that\nname across removals and re-sorts; one that does not is addressed by where it arrived.',
    )
    type: Literal['entry'] = 'entry'


class Frame(BaseModel):
    attrs: FrameAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description='The default content: the boxes drawn while the bound list slot holds nothing (ADR 0067 —\none owner). A frame filled by the world is written empty here and gets every row as an\naction; a static frame pushes nothing.',
    )
    dest: DestMap | None = Field(
        None, description='ADR 0117 uplink map: `value` (old sink for drop gestures).'
    )
    head: Accrete | None = Field(
        None,
        description='The always-visible head (ADR 0089): a summary line, a trigger, or a field label. Optional;\nthe body is `children`/`source`. The head is never replaced by `source` and stays visible\nwhile `open` hides the body.',
    )
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel map: `value` (old source for body list slot).',
    )
    type: Literal['frame'] = 'frame'


class Input(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    attrs: InputAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The field's internal layout template (ADR 0082, revised 2026-12-23): layout content, not\nthe value. A nested `input` node is the hole where the real editable control is placed\n(a position token; its own field properties are ignored, and its `attrs.class` lands on\nthe control's root). No hole = children draw before the editable element (implicit\ntrailing hole); more than one hole is an error and draws nothing. Content, not the value:\n`source`/`tag` still own the value and children take no part in packing or reset. A tag\nlist that arrives at runtime is a slot-bound `tiles` or `frame` child.",
    )
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `value` (old source) and `placeholder`.',
    )
    tag: str | None = Field(
        None,
        description="The field's name inside an enclosing loom: the loom packs this tag\nas the key, so the sink's address no longer names the field.",
    )
    type: Literal['input'] = 'input'


class Link(BaseModel):
    attrs: LinkAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The link's label content, composed as nodes; `source` is the string fallback when absent\n(ADR 0077).",
    )
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['link'] = 'link'


class Loom(BaseModel):
    attrs: LoomAttr | None = None
    children: list[Accrete] | None = None
    dest: DestMap | None = None
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description="An object slot whose values fill this loom's fields, one level at a time (ADR 0064): a field\ntakes the value under its own `tag`, a nested loom takes the sub-object under its `tag`. It\ncarries values, never structure — `children` stay the static shape they are. Absent = the\nfields keep their `source.default` and the loom writes nothing back to any slot.\n\nThe slot is read from the value plane (`vals`), which the page writes with a `scope: local`\nsink; a record that arrives from a server comes as a node, not here (ADR 0066), so `scope` on\nthis channel has no remote half.",
    )
    tag: str | None = Field(
        None,
        description="The key this loom contributes to its parent's packed object — the same `tag` rule a field follows,\nbecause a nested loom is an input of the enclosing one. Only read when the loom sits inside another\nloom; with no `tag` it packs nothing into its parent (`id` is identity, `dest` is where it sends, and\nneither is a name — ADR 0032 §4).",
    )
    type: Literal['loom'] = 'loom'


class Picker(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    attrs: PickerAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="Default option rows, the same shape as `tiles.children` (ADR 0115): shown while the\n`options` list slot has never been written; once it is written the slot's rows win\n(one owner, ADR 0067). Not the field's value (`source`) and not its templates (`roles`).",
    )
    dest: DestMap | None = Field(
        None,
        description='ADR 0117 uplink event map (query/load/pick reserved for ADR 0116).',
    )
    id: str | None = None
    roles: list[Accrete] | None = Field(
        None,
        description="Row templates for menu rows (ADR 0090), called roles (ADR 0115): a template per role,\nplus one default. A template is a node tree with an optional hole (`{type: picker}`); no\nhole appends the row after the template's own children. Applies to menu rows only, not the\nfolded face or `pill` segments.",
    )
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `value` (old source) and `options` (candidate rows).',
    )
    tag: str | None = Field(
        None,
        description="The field's name inside an enclosing loom (same rule as `input`).",
    )
    type: Literal['picker'] = 'picker'


class Svg(BaseModel):
    attrs: SizeAttr | None = None
    children: list[Accrete] | None = None
    id: str | None = None
    slot: SlotMap | None = Field(None, description='ADR 0117 channel map: `value`.')
    type: Literal['svg'] = 'svg'


class Tiles(BaseModel):
    attrs: TilesAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The default items, one node per item: the list while the source's slot has never been\nwritten (ADR 0067 — one owner).",
    )
    dest: DestMap | None = Field(
        None, description='ADR 0117 uplink map: `value` (old sink for tree gestures).'
    )
    id: str | None = None
    roles: list[Accrete] | None = Field(
        None,
        description="Row templates, called roles (ADR 0115), one template per `role`, plus one\ndefault for rows that match none (ADR 0020, revised by ADR 0090). A template is a node tree with an optional hole\n(`{type: tiles}`); without a hole the row is appended after the template's own children.",
    )
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `value` (old source) and `view` (old attrs.view).',
    )
    type: Literal['tiles'] = 'tiles'


class Upload(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    attrs: UploadAttr | None = None
    children: list[Accrete] | None = Field(
        None,
        description="The choose button's label content, composed as nodes; `placeholder` is the string fallback\nwhen absent (ADR 0077).",
    )
    id: str | None = None
    slot: SlotMap | None = Field(
        None,
        description='ADR 0117 channel maps: `value` (record/list + prefill) and `placeholder` (button label).',
    )
    tag: str | None = Field(
        None,
        description="The field's name inside an enclosing loom (same rule as an input's `tag`).",
    )
    type: Literal['upload'] = 'upload'


# The root union, discriminated on `type`: each arm is one of the classes above, so a node
# validates into its own class (no wrapper to unwrap) and an unknown `type` is refused.
Accrete = Annotated[Union[Frame | Addon | Payload | Loom | Svg | Path | Tiles | Entry | Button | Link | Image | Input | Upload | Picker | Text | Stamp | Glyph | Tag | Chart | Chips], Field(discriminator='type')]


# Forward references (`children: list[Accrete]`) resolve here, now that the aliases exist.
Accept.model_rebuild()
AddonAttrs.model_rebuild()
ButtonAttr.model_rebuild()
ChartAttr.model_rebuild()
ChipsAttr.model_rebuild()
ClassAttr.model_rebuild()
Debounce.model_rebuild()
Draggable.model_rebuild()
FieldModel.model_rebuild()
ImageAttr.model_rebuild()
LinkAttr.model_rebuild()
Payload.model_rebuild()
PickerStated1.model_rebuild()
PickerStated2.model_rebuild()
PickerStated3.model_rebuild()
PickerStated4.model_rebuild()
PickerStated5.model_rebuild()
SizeAttr.model_rebuild()
SlotBind.model_rebuild()
Stamp.model_rebuild()
Step1.model_rebuild()
Step2.model_rebuild()
TagAttr.model_rebuild()
Throttle.model_rebuild()
ToggleOpen.model_rebuild()
UploadAttr.model_rebuild()
Window.model_rebuild()
Chips.model_rebuild()
DestBind.model_rebuild()
FrameResize.model_rebuild()
GlyphAttr.model_rebuild()
Header.model_rebuild()
Image.model_rebuild()
InputAttr.model_rebuild()
LoomAttr.model_rebuild()
Path.model_rebuild()
Spot.model_rebuild()
Tag.model_rebuild()
TextAttr.model_rebuild()
TilesAttr.model_rebuild()
Addon.model_rebuild()
Chart.model_rebuild()
FrameAttr.model_rebuild()
Glyph.model_rebuild()
PickerAttr.model_rebuild()
Text.model_rebuild()
Button.model_rebuild()
Entry.model_rebuild()
Frame.model_rebuild()
Input.model_rebuild()
Link.model_rebuild()
Loom.model_rebuild()
Picker.model_rebuild()
Svg.model_rebuild()
Tiles.model_rebuild()
Upload.model_rebuild()
