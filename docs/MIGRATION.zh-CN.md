# Reflux 迁移指南（v0.6.13 → 当前主线：协议 43/44）

这份指南面向 **reflux 应用与扩展作者**。它说明 v0.6.13 之后 reflux SDK/线上协议 APIs 的变化，以及为什么有些扩展在升级后“没有界面”。

先说结论：

- **MVVM API 没有变。** `Signal` / `Computed` / `Effect` / `.view()` / `.bind()`、`ctx.slot`、`ctx.data`、`@app.page`、`@app.island`、`h.island`、`@app.on` / `sink=` landing 的形状和语义都保持原样。变化在 **节点 wire 形状**、**SDK 的生成类型/构造器关键字**，以及 **`Source` / `Sink` 的 import 路径**。
- 扩展没界面最常见的原因：**`from reflux.sdk.types import Source` （或 `Sink`）现在导入失败** —— 协议 43 把这两个用户面地址类从生成模型移到了 `reflux.sdk` 手写层；模块 import 抛 `ImportError`，页面/扩展就注册不上。改为：
  ```python
  from reflux.sdk import Source, Sink
  ```
  （`Accrete`、`InputKind` 等生成模型仍在 `reflux.sdk.types`。）

## 1. 线上协议：平铺通道字段 → `slot` / `dest` map（协议 43）

fluxen 协议 43 把节点上的平铺字段 `source` / `sink` / `options` / `placeholder` / `data` / `updates` / `view` / `open` 全部收拢成两个 map：

```json
// 旧（protocol <= 42）
{"type": "text", "source": {"default": "hi"}}
// 新（protocol >= 43）
{"type": "text", "slot": {"value": {"default": "hi"}}}
```

- 读通道 `slot`: `SlotBind {default?, name?, path?, scope?}`；按节点类型固定键名：
  - `value`：text/image/path/loom/tiles/input/picker/upload/button/link/tag/chips
  - `options`：picker/tag
  - `placeholder`：input/upload
  - `data` / `updates`：addon/chart
  - `view`：tiles
  - `open`：frame（绑定 open 状态）
- 写通道 `dest`: `DestBind {name?, scope?, merge?}`；`value` 是原来的 sink；tree 模式 tiles 有 `move`/`delete`/`check`；动态 picker 有 `query`/`load`/`pick`；有形 loom 的暂存区有 `remove`/`add`。
- `slot`/`dest` 的 bind 键名在线上是 `name`（不是旧的 `slot`/`dest`）。
- `patch` 的路径随之变化：`/source/default` → `/slot/value/default`。
- `Source`/`Sink` 仍是 SDK 构造层的关键字/模型（`h.text(source=...)`、`h.loom(sink=...)` 继续可用）；`reflux.sdk._parse` 会把 builder 关键字和手写 dict 中的旧平铺键折进 map。**但绕过 SDK 直接写成帧的原始 JSON 仍应改成 `slot`/`dest` 形状**，不要依赖兼容归一。

## 2. 节点词表变化（v0.6.13 之后一并落地）

| 旧 API / wire | 新 API / wire | 说明 |
|---|---|---|
| `h.tree(...)`，`type: "tree"` | `h.tiles(..., tree=True, ...)`，`type: "tiles"` + `attrs.tree` | `tree` 节点退役；树是 tiles 的模式；手势走 `dest` 的 `move`/`delete`/`check` |
| `h.tiles(items=...)` / `h.picker(items=...)` | `roles=...` | 行模板列表改名 `roles` |
| `selector=` 关键字；`attrs.selector` | `role=`；`attrs.role` | 所有节点、entry/header 钩子、模板统一用 `role`；`Field.selectors` 是额外 cell class，不改。**渲染器 DOM 属性也从 `data-selector` 改为 `data-role`**——应用 CSS/浏览器门里的 `[data-selector="..."]` 选择器要同步改，否则行样式（如聊天消息的 user/assistant 样式）不会生效 |
| `h.addon(tag=...)` | `h.addon(element=...)` | addon 的 DOM 占位元素字段改名 `element` |
| `h.frame(open=...)` | `h.frame(open=True/False/{toggle:...})` 进 `attrs.open`；绑定 `Source` 进 `slot.open` | builder 同名参数仍接受，wire 形状分成静态态与绑定态 |
| `h.picker(children=...)` 旧字段（已死） | `picker.children` 是默认选项行；`roles` 是行模板 | picker 现在拥有 `children` 默认选项行（ADR 0115） |
| 无 | `h.loom(box=True, stack=True)` | 有形的 loom（边框/圆角/内边距 + 纵向排） |
| 无 | `h.tag(...)`、`h.chart(...)` | 原生 tag / FoF chart 节点（v0.6.13 之后主线加入） |
| 无 | `h.chips(value=...)`，节点 `type: "chips"` | 协议 44：字符串数组显示为分段按钮组；`slot.value` 是 string 或 string[]（单字符串内部归一为单元素数组），无 `/` 切分；`attrs.part` = `-1/0/1` 选最后/全部/第一项；纯显示，无 `dest` |

协议 44 同时给有形的 **loom 暂存区** 加了 `dest.add`：`role: removable` 的子节点得到悬停 `×`（走 loom 的 `dest.remove`，载荷 `{index}`）；`dest.add` 画末尾 `+`（载荷 `{}`）。删除/添加属于 loom 的暂存语义，不属于某个子组件；商品卡片里的图片没有 `×`，放进 loom 的暂存 role 才有。

SDK 的 `h` 仍保留旧关键字兼容（`source=`、`sink=`、`options=`、`placeholder=`、`open=` 等由 `reflux.sdk._parse` 折进 map）；**手写原始 dict** 则直接按 wire 形状写：
```python
# 旧写法（模块 import 本身没问题，但直接发送会缺字段/被忽略）
ctx.slot(name).set({"type": "text", "source": {"default": payload}})
# 新写法
ctx.slot(name).set({"type": "text", "slot": {"value": {"default": payload}}})
```

## 3. `Source` / `Sink` 的 import 路径与类型层

协议 43 之后：

- 生成的 `reflux.sdk.types` **不再有** `Source` / `Sink` / `Open` / `TileViewSource`；wire 上对应 `SlotBind` / `SlotMap` / `DestBind` / `DestMap` / `OpenAttr` 等。
- 用户面的 `Source` / `Sink` 是手写在 `reflux/sdk/_parse.py` 的 Pydantic 模型，从 `reflux.sdk` 导出：
  ```python
  from reflux.sdk import Source, Sink
  ```
- 它们字段不变：`Source(slot?, scope="remote", path?, default?)`、`Sink(dest?, scope="remote", merge?)`。

**扩展没界面的排查顺序：**
1. 搜扩展源码：
   ```bash
   grep -rn "from reflux.sdk.types import.*\(Source\|Sink\)" .
   ```
   命中就改成 `from reflux.sdk import Source, Sink`。这类错误发生在扩展加载/页面模块 import 时，表现为该扩展路由缺失或页面空白。
2. 检查是否还在用 `h.tree`、`items=`、`selector=`、`addon(tag=)` 等已改名 API（见上表）。
3. 检查扩展代码里手写的原始节点 dict 是否还是 `source`/`sink`/`options` 平铺键；发送前用 `h` 构造或按 `slot`/`dest` 形状写。
4. 刷新依赖：`uv sync` / 重装 editable `reflux`，确认 `reflux/__init__.py` 的 `__version__` 与 `reflux/sdk/_parse.py` 是当前版本；本地 vendor 目录的 fluxen bundle 也同步到协议 44 构建（`python3 tools/vendor.py build --fluxen ../fluxen --no-build`）。

## 4. MVVM 部分：没有 API 变化

以下都没有变：

- `Signal[T]`、`Computed[T]`、`Effect`、`signals.batch()`、`.bind(slot)`、`.view(fn)`
- `ctx.slot(...)`、`ctx.data`、`ctx.root.patch(...)`（只是 patch 路径形状改到 `/slot/value/default`）
- `@app.page` / `@app.island` / `h.island(component, key=..., props=...)`
- landing 声明与 `@app.on(...)` / `@app.declare(...)` / `gated(...)`
- `hooks` 表与 `app.hooks.<name>` 注册方式

实现层的变化只有一处：`App._name_landings` 现在除了旧的 `sink` 字段也会遍历 `dest` map 里带 `__landing__` 的绑定并把名字写回（协议 43 的 map 形状需要）。`signal` / island 的生命周期、信号依赖追踪、设备隔离都没有改。扩展“没有界面”不是 MVVM 的问题。

## 5. 迁移检查清单

1. 应用/扩展的 Python 代码用 `from reflux.sdk import Source, Sink`；清理 `reflux.sdk.types.Source/Sink` 导入。
2. builder 调用改 `roles=` / `role=` / `element=`；`h.tree` 换 `h.tiles(tree=True, ...)`；需要展示字符串数组时用 `h.chips(value=...)`。
3. 手写 wire dict 和测试断言改 `slot`/`dest` map（`node["slot"]["value"]["default"]`），patch 路径改 `/slot/value/default`。
4. 重生成/同步 schema、SDK 和 `reflux/_acc.so`（`bindings/acc-py` 的 fluxen lock 升到协议 44，`tools/build_acc.py`；`reflux.acc.PROTOCOL_VERSION` 应为 44）。
5. 更新本地 vendor 的 fluxen 构建；跑单元测试与浏览器 gate。
6. 扩展页面重新加载验证：路由存在、页面有节点、控制台无 import/parse 错误。
