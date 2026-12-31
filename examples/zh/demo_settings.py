"""设置页：trait.css 的令牌面写进页面选项槽，本机立刻生效，服务端记住（ADR 0001）。

页面选项是 fluxen 的机制，不是这一页的发明：`#main` 没写 `data-config`，所以在它上面挂着的槽就叫缺省
名 `__CONFIG__`（fluxen ADR 0038 §2），槽里放一个对象，成员**逐个**决定——页面自己那一半先、远侧
（生产端）在后；渲染器再把标量成员镜像成文档根上的 `data-<member>`，浏览器侧的表（`www/static/reflux.js`
的 `TOKENS`）把它们落到 `:root` 的自定义属性。所以这一页没有新帧、没有新动作：

1. **写**：一个组的出口 `dest={"value": {"name": "__CONFIG__", "scope": "both", "merge": True}}`——`both` 是"本地先改、同时
   上行"（fluxen ADR 0031 §1），一个组只有一个出口，所以这条需求没有别的合法形状。
2. **记**：`demo_app` 把上行交给 `on_config`，这里做白名单 + 值域校验 + 合并，随后节流落盘。
3. **起始值**：每台设备第一次被画时，外框把已存对象先 `set` 进这个槽，所以新连接、刷新、换设备的第一帧
   就带着用户的选择。

**导出的是一张表，不是一个一个字段**：`TOKENS` 说"core 的 `:root` 上有哪些可独立设置的令牌、各自是什
么种类"，页面按它生成控件、校验按种类选，浏览器侧那张表也按种类查。三处于是只有一份事实——名字
（去掉 `--` 就是 `:root` 上的变量名）与种类；加一个令牌是往表里加一行，不是改三处。

**表就是 `@layer semantic` 的语义基础段**：core 把宿主能整体替换的叶子分成四块，一共**三十一个**——
主题（十三个颜色角色：`primary`／`on-primary`、`secondary`／`on-secondary`、`accent`／`on-accent`、
`disabled`／`on-disabled`、`warn`／`on-warn`、`error`／`on-error`、`border-color`）、
排版（文字与留白：`fg`／`bg`、`font-size`／`font-family`、`line-height`、`indent`、`pad`）、
装饰（`round`／`input-round`、`border-width`／`border-style`、`focus-width`、`shadow-opacity`、`blur`）、
动效（`motion-duration`／`motion-easing` 与 frame 挂载闪烁的 `frame-fade-duration`／`frame-fade-easing`）。
派生段（`surface`／`muted-fg`／`wash`／`ring`／`ink`／`gloss`／`shadow-color`／`shadow-ink`、
`pad-sm`／`pad-md`、字号阶、`motion-fast`／`motion-slow`）列在 `DERIVED`。

**颜色是 `oklch` 三元组**：成员值存 `L C H`（三个数），`oklch(...)` 只在 `reflux.js` 里合成为一次——
于是"颜色空间"是一个决定，不是散在十几个值里的字符串。空值 = 不设 = core 的缺省（成对的
`light-dark(a, b)` 也一起回来）。
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from reflux import Context
from reflux.sdk import h
from reflux.sdk.types import Accrete

__all__ = [
    "CONFIG",
    "CORE",
    "DEFAULTS",
    "DERIVED",
    "GROUPS",
    "KEYWORDS",
    "LABELS",
    "MEMBERS",
    "TOKENS",
    "Store",
    "flatten",
    "merge",
    "on_config",
    "page",
    "register",
    "seed",
    "state",
]

CONFIG = "__CONFIG__"  # fluxen 的页面选项槽：`#main` 上没有 `data-config`，就是缺省名

TOKENS: dict[str, str] = {
    "primary": "color",
    "on-primary": "color",
    "secondary": "color",
    "on-secondary": "color",
    "accent": "color",
    "on-accent": "color",
    "disabled": "color",
    "on-disabled": "color",
    "warn": "color",
    "on-warn": "color",
    "error": "color",
    "on-error": "color",
    "border-color": "color",
    "canvas": "color",
    "fg": "color",
    "bg": "color",
    "font-size": "length",
    "font-family": "font",
    "line-height": "number",
    "indent": "length",
    "pad": "length",
    "round": "length",
    "input-round": "length",
    "border-width": "length",
    "border-style": "keyword",
    "focus-width": "length",
    "shadow-opacity": "ratio",
    "blur": "length",
    "motion-duration": "duration",
    "motion-easing": "easing",
    "frame-fade-duration": "duration",
    "frame-fade-easing": "easing",
}

DERIVED: dict[str, str] = {
    "surface": "从 bg / fg 混出来的层",
    "muted-fg": "fg 与 bg 的 55% 混合：弱化文字",
    "wash": "fg 的 12% 覆盖：指针停留的底色",
    "ring": "fg 的 18% 覆盖：焦点环的颜色",
    "ink": "阴影的绝对黑",
    "gloss": "玻璃的绝对白",
    "shadow-color": "var(--ink)",
    "shadow-ink": "shadow-color 按 --shadow-opacity 的透明覆盖",
    "fade-in-out-color": "bg 派生的挂载区域闪动色（可覆盖）",
    "pad-sm": "pad 的 20% 留白台阶",
    "pad-md": "pad 的 60% 留白台阶",
    "size-sm": "类型刻度的固定台阶：设置项只给一个字号，整条 scale 不逐项开放",
    "size-md": "类型刻度的固定台阶：设置项只给一个字号，整条 scale 不逐项开放",
    "size-lg": "类型刻度的固定台阶：设置项只给一个字号，整条 scale 不逐项开放",
    "size-xl": "类型刻度的固定台阶：设置项只给一个字号，整条 scale 不逐项开放",
    "size-xxl": "类型刻度的固定台阶：设置项只给一个字号，整条 scale 不逐项开放",
    "motion-fast": "motion-duration 的一半：快档动效",
    "motion-slow": "motion-duration 的两倍：慢档动效",
}

THEME = [
    "primary", "on-primary", "secondary", "on-secondary", "accent", "on-accent",
    "disabled", "on-disabled", "warn", "on-warn", "error", "on-error", "border-color", "canvas",
]
TYPOGRAPHY = ["fg", "bg", "font-size", "font-family", "line-height", "indent", "pad"]
DECORATION = ["round", "input-round", "border-width", "border-style", "focus-width", "shadow-opacity", "blur"]
MOTION = ["motion-duration", "motion-easing", "frame-fade-duration", "frame-fade-easing"]
GROUPS: list[tuple[str, str, list[str]]] = [
    ("theme", "主题 · 配色（十四个角色）", THEME),
    ("typography", "排版 · 文字与留白", TYPOGRAPHY),
    ("decoration", "装饰 · 边框、阴影与模糊", DECORATION),
    ("motion", "动效 · 时长、缓动与 frame 挂载闪烁", MOTION),
]

LABELS: dict[str, str] = {
    "primary": "主色",
    "on-primary": "主色上的字",
    "secondary": "次色",
    "on-secondary": "次色上的字",
    "accent": "强调色",
    "on-accent": "强调色上的字",
    "disabled": "禁用",
    "on-disabled": "禁用上的字",
    "warn": "警告",
    "on-warn": "警告上的字",
    "error": "错误",
    "on-error": "错误上的字",
    "border-color": "边框",
    "canvas": "外层画布",
    "fg": "文字颜色",
    "bg": "背景颜色",
    "font-size": "字号",
    "font-family": "字体栈",
    "line-height": "行距",
    "indent": "缩进",
    "pad": "留白",
    "round": "圆角",
    "input-round": "输入框圆角",
    "border-width": "边框宽",
    "border-style": "边框线型",
    "focus-width": "焦点环宽",
    "shadow-opacity": "阴影浓度",
    "blur": "模糊",
    "motion-duration": "动效时长（毫秒）",
    "motion-easing": "缓动曲线",
    "frame-fade-duration": "frame 挂载闪烁时长（毫秒）",
    "frame-fade-easing": "frame 挂载闪烁缓动",
}

CORE: dict[str, str] = {
    "primary": "0.7 0.12 182.49",
    "on-primary": "0.18 0 0",
    "secondary": "0.93 0 0",
    "on-secondary": "0.18 0 0",
    "accent": "0.98 0.06 107.14",
    "on-accent": "0.18 0 0",
    "disabled": "0.6 0 0",
    "on-disabled": "0.98 0 0",
    "warn": "0.84 0.12 92.82",
    "on-warn": "0.18 0 0",
    "error": "0.63 0.19 23.03",
    "on-error": "0.98 0 0",
    "border-color": "0.93 0 0",
    "canvas": "0.89 0.066 182.49",
    "fg": "0.18 0 0",
    "bg": "1 0 0",
    "font-size": "20（1.25rem）",
    "font-family": "Helvetica Neue, Tahoma, Arial, PingFangSC-Regular, Hiragino Sans GB, Microsoft Yahei, sans-serif",
    "line-height": "1.5",
    "indent": "20（1rem）",
    "pad": "10（0.5rem）",
    "round": "10",
    "input-round": "0.35em（≈5.6px）",
    "border-width": "1",
    "border-style": "solid",
    "focus-width": "max(2px, 0.15em)",
    "shadow-opacity": "0.1",
    "blur": "10",
    "motion-duration": "180",
    "motion-easing": "ease",
    "frame-fade-duration": "600",
    "frame-fade-easing": "ease",
}

KEYWORDS = ("solid", "dashed", "dotted", "double", "none")

# 十五个颜色令牌共用一个**方片**：行内只站一块色块和它的 `oklch()` 字面量，悬浮才展开三根滑块
# （L、C、H 各一根，各带一个数字框）。字段打包的就是 `L C H` 三元组，所以成员值、校验器、浏览器那侧
# 都不必知道有个控件。亮度也在这三根里——这一版没有「按令牌钉住」的常量了。

WORDS_SLOT = "palettes.words"


DEFAULTS: dict[str, Any] = {"sketch": False}  # 令牌不进缺省：不设就是 core 的缺省


def _bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    return None


def _color(value: Any) -> str | None:
    """`L C H` → 规整成同样的三元组。范围：亮度 0–1、彩度 0–0.4、色相 0–360。

    也接受已经写好的 `oklch(L C H)`：这个值是人看着改的，不是只给程序写的。
    """
    text = value.strip() if isinstance(value, str) else ""
    if text.lower().startswith("oklch(") and text.endswith(")"):
        text = text[6:-1]
    parts = [part for part in re.split(r"[\s,]+", text.strip()) if part]
    if len(parts) != 3:
        return None
    try:
        light, chroma, hue = (float(part.rstrip("%")) for part in parts)
    except ValueError:
        return None
    if not (0.0 <= light <= 1.0 and 0.0 <= chroma <= 0.4 and 0.0 <= hue <= 360.0):
        return None
    return f"{light:g} {chroma:g} {hue:g}"


def _length(value: Any) -> str | None:
    """一个 0–64 的数（像素由浏览器侧补上）。`px` 后缀可以写，会被去掉。"""
    if isinstance(value, bool):  # bool 是 int 的子类，这里不能让它过
        return None
    text = value.strip() if isinstance(value, str) else value
    if isinstance(text, str) and text.lower().endswith("px"):
        text = text[:-2]
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not 0.0 <= number <= 64.0:
        return None
    return f"{number:g}"


def _keyword(value: Any) -> str | None:
    text = value.strip().lower() if isinstance(value, str) else ""
    return text if text in KEYWORDS else None


def _font(value: Any) -> str | None:
    """一个字体栈：逗号分隔的名字，可以带引号。

    这个值会被原样写进 `--font-family`，所以它只能是**一个值**：空、超长（>120）、带 `;`／花括号／
    尖括号／换行的都不收——那些字符能让它看起来像一段声明而不是一个字体名字。
    """
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > 120:
        return None
    if len(text.splitlines()) != 1 or any(ch in "{};<>" for ch in text):
        return None
    return re.sub(r"\s*,\s*", ", ", text)


def _number(value: Any) -> str | None:
    """无量纲数字，范围要读得通（行距 0.5–3）。"""
    if isinstance(value, bool):
        return None
    text = value.strip() if isinstance(value, str) else value
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not 0.5 <= number <= 3.0:
        return None
    return f"{number:g}"


def _ratio(value: Any) -> str | None:
    """0–1 的无量纲比例（透明度）。"""
    if isinstance(value, bool):
        return None
    text = value.strip() if isinstance(value, str) else value
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not 0.0 <= number <= 1.0:
        return None
    return f"{number:g}"


def _duration(value: Any) -> str | None:
    """一个毫秒数（0–5000），浏览器侧补 `ms`；`ms` 后缀可写，会被去掉。"""
    if isinstance(value, bool):
        return None
    text = value.strip() if isinstance(value, str) else value
    if isinstance(text, str) and text.lower().endswith("ms"):
        text = text[:-2]
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not 0.0 <= number <= 5000.0:
        return None
    return f"{number:g}"


_EASING_WORDS = ("linear", "ease", "ease-in", "ease-out", "ease-in-out", "step-start", "step-end")
_CUBIC = re.compile(
    r"cubic-bezier\(\s*([+-]?\d*\.?\d+)\s*,\s*([+-]?\d*\.?\d+)\s*,"
    r"\s*([+-]?\d*\.?\d+)\s*,\s*([+-]?\d*\.?\d+)\s*\)"
)


def _easing(value: Any) -> str | None:
    """一个 CSS 缓动：具名曲线，或坐标在界内的 cubic-bezier(x1, y1, x2, y2)。"""
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > 80 or any(ch in text for ch in "{};<>") or "\n" in text:
        return None
    lowered = text.lower()
    if lowered in _EASING_WORDS:
        return lowered
    match = _CUBIC.fullmatch(lowered)
    if not match:
        return None
    x1, y1, x2, y2 = (float(part) for part in match.groups())
    if not (0.0 <= x1 <= 1.0 and 0.0 <= x2 <= 1.0 and -10.0 <= y1 <= 10.0 and -10.0 <= y2 <= 10.0):
        return None
    return "cubic-bezier(" + ", ".join(f"{part:g}" for part in (x1, y1, x2, y2)) + ")"


_BY_KIND = {"color": _color, "length": _length, "number": _number, "ratio": _ratio, "keyword": _keyword, "font": _font, "duration": _duration, "easing": _easing}

MEMBERS: dict[str, Any] = {"sketch": _bool, **{name: _BY_KIND[kind] for name, kind in TOKENS.items()}}


def flatten(payload: Any) -> dict:
    """把组打包的对象摊成 `{成员: 值}`：载荷是 `{tag: value}`（ADR 0032 §2），值就是值、没有包装层。

    成员的值是标量（字符串 / 数字 / 布尔）；`None` 是"这个成员没有值"，对象是畸形——两者都不进状态。
    载荷本身不是对象时给出 `{}`，绝不抛异常。
    """
    if not isinstance(payload, dict):
        return {}
    return {
        name: value
        for name, value in payload.items()
        if value is not None and not isinstance(value, dict)
    }


def merge(state: dict, patch: dict) -> tuple[dict, list[str]]:
    """白名单 + 值域校验之后的新状态，以及被丢掉的那些成员。

    空值不是坏值：**清空一个字段就是"不设"**，成员从状态里退场，core 的缺省（成对的 `light-dark` 也在
    里面）随之回来。只有"有值但不合法"才进 `rejected`——组的出口把这个组的所有字段一起打包上行，空着的
    那些因此每帧都来一趟，它们不是错误。

    只有**通过校验且真的不同**的成员才换，所以一次"没改变什么"的上行不会让落盘动一下。
    """
    merged = dict(state)
    rejected: list[str] = []
    for name, value in patch.items():
        check = MEMBERS.get(name)
        if check is None:
            rejected.append(name)
            continue
        if isinstance(value, str) and not value.strip():
            merged.pop(name, None)
            continue
        clean = check(value)
        if clean is None:
            rejected.append(name)
            continue
        merged[name] = clean
    return merged, rejected


class Store:
    """这个应用唯一要记住的东西：页面选项。

    落盘是**节流**的：`submit=["change"]` 是每次按键一次上行（滑杆与输入框都是），所以短间隔内的连续
    改动只写最后一次；值没变就不写。写是原子的（先写 `.tmp` 再 `replace`），因为下一个进程会把它读回来。
    """

    def __init__(self, path: str | Path = ".demo-settings.json", delay: float = 0.35) -> None:
        self.path = Path(path)
        self.delay = delay
        self.state: dict[str, Any] = dict(DEFAULTS)
        self.writes = 0  # 落了盘几次：测试与快照读它
        self.rejected: list[str] = []
        self._timer: asyncio.TimerHandle | None = None

    def load(self) -> dict:
        """读回已存的那份（缺文件、坏 JSON、白名单外的成员都只是"没有"）。"""
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self.state
        self.state, _ = merge(self.state, stored if isinstance(stored, dict) else {})
        return self.state

    def apply(self, payload: Any) -> dict:
        """一次上行：合并，变了就排一次落盘。返回合并之后的状态。"""
        before = dict(self.state)
        self.state, self.rejected = merge(self.state, flatten(payload))
        if self.state != before:
            self.save_soon()
        return self.state

    def save_soon(self) -> None:
        """排一次写，节流的窗口是 `delay`：窗口内再来一次就把它往后推。"""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # 没有 loop（测试直接调处理器）：立刻写，别假装排上了
            self.flush()
            return
        self._timer = loop.call_later(self.delay, self.flush)

    def flush(self) -> None:
        """写一次，马上。`self.writes` 记次数，测试靠它分清"排上"与"写了"。"""
        self._timer = None
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            temp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
            temp.replace(self.path)
        except OSError as exc:  # 界面上没有"磁盘满了"这种设置项：记一条，别让一次点击变一次崩溃
            print(f"[settings] could not write {self.path}: {exc!r}", flush=True)
            return
        self.writes += 1


settings = Store()


def state() -> Store:
    """这一份存储：整个应用一个，因为只有一个应用。"""
    return settings


def seed(ctx: Context) -> None:
    """每台设备第一次被画时，先把这个槽写下去（ADR 0001 §5）。

    顺序是重点：槽的写是一次 `send`，而页面的那一帧在 `_draw` 末尾才发出，所以值先到、结构后到，
    渲染器拿到第一棵页面树时成员就已经在了。
    """
    if ctx.data.get("config_seeded"):
        return
    ctx.data["config_seeded"] = True
    # 槽里放的是一个**对象**：fluxen 读的是这个节点的 `source.default`（`config_members`），所以拿一个
    # 不带结构的 `frame` 把它递过去——与走查页 `payload()` 同一个写法。
    ctx.slot(CONFIG).set(h.frame(slot={'value': {'default': dict(state().state)}}))


def field(name: str, kind: str, value: Any) -> Accrete:
    """一个令牌一行：说明、控件、（颜色的）实时色块。

    色块自己读变量（`background: var(--accent)` 那一行按名字拼），所以它显示的就是这一刻生效的颜色——
    不需要第二份状态。字段的 `tag` 就是成员名，组的出口按它打包。

    颜色是一个方片加一块可复制的字面量，悬浮展开三根滑块（L、C、H）；形式是三个数字框加一个点出来的词，
    字是字号（数字框）与字体栈（文本框）。它们都是字段，出口在它们所在的组：改一次 = 一次 `change`
    （拖动按字段自己的窗口合并）。
    """
    if kind == "color":
        control: Accrete = h.picker(
            tag=name,
            # 颜色是 picker 的一种：它选的也是数字，三个（L、C、H），所以它是同一个节点的一种 kind，
            # 不是一个自己的类型（fluxen ADR 0052）。
            kind={"type": "color"},
            id=f"cfg-{name}",
            slot={'value': {'default': value}},
        )
    elif kind == "keyword":
        # 一个 `select` 的选项行由 `options` 那个槽给（ADR 0050 §三：`source` 是它持有的那个值，
        # `options` 是命名行的那份第二个值——读 `source` 是旧规则，写过就没人收）。值不从那里来：
        # `tag` 让它在组里有自己的一份，组负责打包与上行。
        # 折起来的一个：页面上只站当前那个词，点开才是五个（`expand`，ADR 0049）。
        control = h.picker(
            tag=name,
            role="cfg",
            expand=True,
            id=f"cfg-{name}",
            slot={'options': {'name': WORDS_SLOT}},
        )
    elif kind in ("font", "easing"):
        # 字体栈与缓动都是一个值，不是一个词表：文本框，校验在服务端与浏览器侧各一次。
        control = h.input(
            tag=name,
            kind="text",
            role="cfg",
            id=f"cfg-{name}",
            slot={'value': {'default': value}, 'placeholder': CORE.get(name, "")},
        )
    else:
        control = h.input(
            tag=name,
            # 长度是数字，但不是一个区间（ADR 0050）：`input` 的 kind 只说形式，上下限属于滑块那个
            # 组件（`picker`）。空值不再是 0——空着打包 `null`，校验器读成"不设"。
            kind="number",
            role="cfg",
            id=f"cfg-{name}",
            slot={'value': {'default': value}, 'placeholder': CORE.get(name, "")},
        )
    preview = (
        h.frame(
            classes=["rx-swatch", f"rx-swatch-{name}"],
            id=f"here-{name}",
        )
        if kind == "color"
        else h.text("")
    )
    return h.frame(
        h.text(f"{LABELS.get(name, name)} · {name}", variant="muted"),
        control,
        preview,
        grid={"grid-template-columns": "1fr 3fr 26px", "gap": "8px", "align-items": "center"},
        id=f"setting-{name}",
    )


def page(ctx: Context, match) -> Accrete:
    """设置页 —— 一个组，core 的令牌面全部生成成字段，一个出口。

    出口只写一次（组是唯一的），`submit=["change"]` 说"值一变就发"，`reset="keep"` 说"发完别清空"——
    清空是给表单用的，设置项不是提交一次就作废的东西。
    """
    now = state().state
    # 调色板是一次发送，不是页面树的一部分：一个 `select` 的选项只能从**槽**里读（`bind_list` 只认 slot），
    # 所以三张板每条连接写一次——槽活得比一次 `create` 长，第二次进这一页不必重写。
    if not ctx.data.get(f"{WORDS_SLOT}.seeded"):
        ctx.data[f"{WORDS_SLOT}.seeded"] = True
        words = ctx.slot(WORDS_SLOT)
        for word in KEYWORDS:
            words.append(h.text(word, id=word))
    groups: list[Accrete] = []
    for key, title, names in GROUPS:
        groups.append(
            h.frame(
                h.text(title, variant="heading-3"),
                *[field(name, TOKENS[name], now.get(name, "")) for name in names],
                grid={"grid-template-rows": f"auto repeat({len(names)}, auto)", "gap": "8px"},
                variant="card",
                id=f"group-{key}",
            )
        )
    return h.frame(
        h.text("设置", variant="heading-1"),
        h.text(
            "trait.css 的 semantic 层：主题／排版／装饰／动效四块设置（主题十三个颜色角色，排版文字与留白，装饰边框、阴影与模糊，动效时长与缓动、frame 挂载闪烁时长与缓动）；颜色每个都是一块方片加可复制的 `oklch()` 字面量——"
            "悬浮展开 L／C／H 三根滑块；其余填数字（字号、行距、缩进、留白、圆角、边框宽、焦点环宽、阴影浓度、模糊、动效时长、frame 挂载闪烁时长）、线型、缓动曲线或字体栈。"
            "存的是 oklch 三元组 `L C H`（亮度 0–1、彩度 0–0.4、色相 0–360）。值一变本机立刻生效，同时上行到服务端记住（ADR 0001）。",
            variant="muted",
        ),
        h.loom(
            h.frame(
                h.frame(
                    h.text("线框模式（渲染器自己画的边框）", variant="muted"),
                    h.input(
                        tag="sketch",
                        kind="bool",
                        role="cfg",
                        id="cfg-sketch",
                        slot={'value': {'default': now["sketch"]}},
                    ),
                    grid={"grid-template-columns": "1fr 2fr", "gap": "8px", "align-items": "center"},
                    id="setting-sketch",
                ),
                *groups,
                grid={"grid-template-rows": f"auto repeat({len(groups)}, auto)", "gap": "14px"},
                id="config-rows",
            ),
            submit=["change"],
            reset="keep",
            id="config-form",
            dest={'value': {'name': CONFIG, 'scope': "both", 'merge': True}},
        ),
        h.text("白名单之外或值域之外的成员会被丢掉，两处都查：浏览器不是可信的一侧。", variant="muted"),
        h.text(id="settings-note", slot={'value': {'name': "settings.note"}}),
        id="settings-page",
        grid={"grid-template-rows": "auto auto auto auto auto", "gap": "12px", "align-content": "start"},
    )


async def on_config(ctx: Context, frame: dict) -> None:
    """一次设置上行：合并、校验、节流落盘。状态行告诉用户哪一条被丢了。"""
    store = state()
    before = dict(store.state)
    store.apply(frame.get("data"))
    lost = [name for name in store.rejected if name]
    if lost:
        ctx.slot("settings.note").set(h.text(f"没有接受：{', '.join(sorted(lost))}（白名单或值域）"))
    elif store.state != before:
        ctx.slot("settings.note").set(h.text(f"已保存：{', '.join(sorted(store.state))}"))


def register(app, slots: Any = None) -> None:
    """把这一页挂到应用上：它的路由，和它那一条上行。"""
    app.page("/settings", title="设置")(page)
    app.on(CONFIG, on_config)