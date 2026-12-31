# PLAN

方向与决定在 `docs/adr/`（一份决定一个文件），形状与不变量在 `docs/DESIGN.md`，测量数字与口径在 `docs/PERF.md`；本文件是索引——每一轮做了什么、门验的是什么、决定它的是哪份 ADR。

## 方向

- [x] 壳退休，reflux 转成集成 fluxen 的 web 框架（Next 之于 React 的分工）— 2026-10-16

## 门与迁移（2026-10-15 … 2026-10-20）

- [x] T0 — 真 chromium 起页面：零外部请求、零 console 错误、mount 探针 — 2026-10-15
- [x] T1 — 规格校验器加 16 个测试；写第一版规格时就抓出两处自相矛盾 — 2026-10-15
- [x] T2 — 10 条：`create` 的树与标题、事件回路 — 2026-10-15
- [x] T3 — 16 条：规格与实现逐项对齐，21 个组件无缺无多 — 2026-10-15
- [x] T4 — 13 条：hello 先于结构到达，深链落对页 — 2026-10-16
- [x] T5 — 路由表驱动 29 条，全套 77 条 — 2026-10-16
- [x] T6 — 12 条：冷启动带着深链，那一页被画出来 — 2026-10-16
- [x] T7 — 4 条：一个连接一个会话，刷新之后仍只有一个 — 2026-10-16
- [x] T8 — 6 条：坏 JSON、未知名字、缺事件、抛异常的处理器，四类拒绝各一帧 — 2026-10-16
- [x] M1.1 — 5 条：渲染器挂进 `#main`，socket 落宿主的路径与编解码 — 2026-10-19
- [x] M1.2 — 7 条：页面在自己的前缀下启动，零外部请求 — 2026-10-19
- [x] M1.3 — 8 条：`path` 标记改地址栏，`title` 标记写标题 — 2026-10-19
- [x] M1.4 — 12 条：`create` 画布局根，tmpl 展开，`set` 替换槽位 — 2026-10-19
- [x] M1.5 — 12 条：合法帧原样落地，未知节点类型被拒 — 2026-10-20
- [x] M1.6 — T3-NEXT 18/18：21 个角色的 class 逐个出现 — 2026-10-20
- [x] M1.7 — 退场：`spec/`、`shell/`、`tools/gen.py`、七道旧门全删 — 2026-10-20
- [x] T9 — 参考应用有门：SDK + App + runtime 合起来能不能写出一个应用 — 2026-10-20
- [x] T11 — 测量：四段数字进 `docs/PERF.md`；这一轮不改设计、不加缓存 — 2026-10-20
- [x] T10 — Rust SDK，第二个语言：五帧字节对拍 — 2026-10-20

## 变更记录（2026-10-20 … 2026-11-27）

- [x] 标记糖 `reflux:path` / `reflux:title` 有名字了：第二个消费者到齐才做 — 2026-10-20
- [x] `reflux events`——事件名注册表，目标写法 `module:attr` — 2026-10-20
- [x] `local` 落点与它的 `path` 随行键 — 2026-10-20
- [x] 示例应用 `examples/chat`：第二个使用者，重点在后端与会话态 — 2026-10-20
- [x] 信封退场，渲染器包升级（随 fluxen ADR 0021 决策 6）— 2026-10-29
- [x] 地址叫 `slot`，`event` 只留给名字 — fluxen ADR 0022 — 2026-10-29
- [x] 上行目标叫 `dest` — fluxen ADR 0023 — 2026-10-29
- [x] 渲染器包不入库：一个 pin、一个装它的工具、一条发布流水线 — 2026-10-30
- [x] 渲染器跟到 fluxen `92f0a7f`：`Sink{dest}`（ADR 0039）与 `kind` 都在包里了；`main.css` 改名 `trait.css`（`vendor.py` 的清单、`www/index.html`、文档一起改）；`prune` 改成整棵 vendor 树扫一遍，改名留下的旧样式表不再躺在那儿被误读 — 2026-11-25
- [x] 按钮不再有出口（fluxen ADR 0039 §2a）：`Button` 去掉 `sink`，它就是它所在 `loom` 的确认键，按下提交那个组；SDK 的 `button()` 不再收 `sink`，闭包落点搬到持有出口的 `loom` 上（示例、测试、T10 的 Rust 帧、`types_fixture` 同步）— 2026-11-25
- [x] 渲染器钉到 `6882ce4`：`Button.sink` 删掉之后重打、发了 `renderer-6882ce4`，`tools/vendor.py fetch` 端到端跑通，本地 vendor 树与发布件逐字节一致 — 2026-11-25
- [x] `renderer-92f0a7f` 的 release 资产已发布，`tools/vendor.py fetch` 端到端跑通（装的是发布件，本地 vendor 树与它逐字节一致）— 2026-11-25
  同一 rev 两次构建不是逐字节可复现：js 相同（sha `fdc85bbe…`），wasm 差 8 KB（2,858,761 vs 2,867,046 B）。发布件为准——本地已换成发布件，十道门在它上面全绿
- [x] 渲染器钉到 `42f28d4`（2026-11-26）：颜色字段、`picker` 的折起、字段的 `kind` 都在这一版里；本地 vendor 树与 `versions.json` 的四个文件逐个比过 sha256 与大小，逐字节一致
- [x] 渲染器换成 release 构建、跟到 fluxen `7327ad0`（v0.3.8，2026-12-02，**已发布**）：此前本地装的是 dev-profile 的脏构建（wasm 12.7 MB，`versions.json` 记的 `e9515ea-dirty` 在 fluxen 历史里根本不存在）。现在 `tools/vendor.py fetch --tag v0.3.8` 取的是 GitHub release 的产物（wasm 3.25 MB），`versions.json` 的 rev 是 tag 的 commit，`tests/test_page.py` 13/13 绿。CI 的 trunk 0.21.14 与本地 trunk 不是同一版，产物名/哈希与本地构建不同——以发布件为准，本地已换成发布件。这一版含 M8 的「已用尽」外观（`[aria-disabled]` → `pointer-events: none` + 半透明）— 2026-12-02
- [x] 渲染器跟到 fluxen `14ae3c1`（v0.3.9，2026-12-09，**已发布**）：sketch 边框画在 padding box（ADR 0038 §4），type scale 的 `--size-*` 已进 `DERIVED`；`tools/vendor.py fetch --tag v0.3.9` 装的是发布件，`versions.json` 逐文件 sha256 与盘上一致；466 tests + 251 subtests、T0 gate 7/7 绿 — 2026-12-09
- [x] 渲染器跟到 fluxen `bcb5562`（v0.7.2，2026-12-19，**已发布**）：含 addon 边界改传 JS 值（fluxen ADR 0081，模块不再自带 acc 解码器）、`stage` 镜像逐 peer codec 与 DevTools 抓帧扩展；`tools/vendor.py fetch --tag v0.7.2` 装的是发布件（3,245,734 B），`versions.json` 记 rev `bcb5562`，`tests/test_page.py` 13/13、`tools/gate_demo.py` 19/19 绿 — 2026-12-19
- [x] 渲染器跟到 fluxen `f7071b0`（v0.7.3，2026-12-19，**已发布**）：按钮、输入框、link 的 padding 改为 `0.2em 0.5em`，随控件自身字号缩放（默认 1rem 下像素不变）；`tools/vendor.py fetch --tag v0.7.3` 装发布件，`tests/test_page.py` 13/13 绿 — 2026-12-19
- [x] 渲染器跟到 fluxen `5535117`（v0.7.10，2026-12-21，**已发布**）：`input` 盒内 `children`（ADR 0082：自动补全标签 chips、前缀图标；值通道仍是 `source`/`tag`）、`Picker.children` 死字段删除（带它的 picker 帧解码即拒）、锚定浮层 body 自绘 `--surface`/圆角/阴影并限高滚动（补全菜单盖住背景）；`tools/vendor.py fetch --tag v0.7.10` 装的是发布件（fluxen-ui-v0.7.10.tar.gz 1,039,203 B，wasm 3,112,833 B），`versions.json` 记 rev `5535117`；同步 `schema/accrete.schema.json`（`Input +children`、`Picker -children`）+ `profile.json`（`input` 打开 children 能力）→ `gen_sdk.py`（`builders.input(children=...)`、`types.Input.children`、`sdks/rust/src/types.rs` 同步，`frames.rs` 既有 `input()` 调用补尾参 `None`）；新增 SDK 测试 `test_input_takes_inline_children_inside_its_box`；全量 709 例 + `test_page` 13/13 + `gate_t10` 9/9 + `gate_demo` 19/19 + `gate_settings` 14/14 + `gate_t0` 7/7 绿 — 2026-12-21
- [x] 渲染器本地跟到 fluxen `5abc0c7`（未发版；acc v2）：`SetOp<T>.data` 改为封闭 `SetData<T>`（Node/Rows/缺席），`set` 帧走带类型 `Accrete` 编码，不再把 `children`/`source`/`default`/`scope`/`type`/`id` 等字段名或枚举字符串写进载荷；版本字节 `0x01` → `0x02`，`reflux/_acc.so` 按 fluxen `5abc0c7` 重建（1822408 B），`tools/build_acc.py` 同步；DevTools 解码 wasm 重编；同一 `set` 节点帧 84 B → 16 B，xmh 首页结构帧 2435 B → 1624 B；内容变化闪烁 `--fade-in-out-color` 改为按 `--bg` 亮度算中性灰（`oklch(from var(--bg) calc(l + (0.5 - l) * 0.22) 0 h)`），DevTools 抓帧记录 302 重定向后的最终 `/cache/<hash>.acc` URL；`tools/vendor.py build --fluxen ../fluxen` 装 3,266,797 B；离线 683 绿，company-skills 231 绿，16 道门（T0/T2/T3/T4/T6/T7/T8/T9/T10/chat/demo/snapshot/interval/settings/tree/upload）全绿；`gate_ingest` 仍为既有问题（文本客户端 `Ws.recv` 读默认 acc 二进制帧） — 2026-12-19
- [x] 走查页的 Addon 重新落地：模块查找优先 fluxen 已部署的 `crates/ui_leptos/assets`（3D 模型、splat、Monaco、forcegraph 的 wasm glue 都在那里），并补上 `/assets/forcegraph` 的挂载；折线的后续 15 天改成 `demo.trend_updates` 的 list 槽，由 g2chart 的 `apply` 逐行合并，`data` 只保留初始快照；图的后续快照同样走 `demo.graph_updates`，重播时清掉更新行；`gate_demo` 19/19、`test_demo_page` 25 例、全量 466 tests — 2026-12-09
- [x] CLI 退场：`reflux routes`／`reflux dests` 随 `hooks` 改成属性一起删除（`efe8627`），应用的声明改由 `@app.hooks.inspect("/v1/inspect")` 以 JSON 伺服；`tests/test_cli_events.py` 随之改名成 `test_cli_dests.py` 并只测表本身 — 2026-11-25
- [x] 地址带查询串、内置 `connect`/`disconnect`、后端可加的 location 事件、`routes` 槽 — 2026-11-03
- [x] 一个连接是一台设备，而通道是一条路由 — 2026-11-03
- [x] 示例照框架文档的样子写：一个 app，一串装饰器 — 2026-11-03
- [x] 一个应用，一个页面一个文件：概览 + 对话 — 2026-11-03
- [x] 重画归设备：`device.draw()` 与 `device.go(url)` — 2026-11-04
- [x] 示例里挂一个自己的 HTTP 接口（`/status`）— 2026-11-04
- [x] 事件驱动这一侧不返回：处理器拿 `ctx` — 2026-11-04
- [x] 走查页进了参考应用：`examples/zh/demo_app.py` 声明外框与三页，`/demo` 播 fluxen 的 walkthrough（一域一槽、悬浮按钮四态、播放按连接），首页重排成卡片；`token_attrs` 的 `class` 键位按 schema 归位，Rust 夹具随之对齐（`gate_t10` 逐字节相等）— 2026-11-24
- [x] 示例应用收成一个：`examples/app` 删除，对话页搬进参考应用成为 `/chat`（`examples/zh/demo_chat.py` + `examples/zh/chat_model.py`），`/status` 一并进 `demo_app`；`gate_chat`、`test_chat_example`、`test_example_status` 改指新页，`gate_dashboard` 删除（图表/3D 由 `gate_demo` 覆盖）— 2026-11-24
- [x] 示例分成中英两棵树：`examples/zh` 与 `examples/en` 是同一个参考应用写了两遍（界面、注释、函数文档同语言），各有自己的 `Routes()` 因而能同时起服务；页面改由 `register(app)` 以调用式声明路由（避免 `-m` 下的循环 import），`reflux.cli routes` 先找模块里的 `app`；新增 `tests/test_two_trees.py` 六例（结构逐节点相同、两树语言互斥）— 2026-11-24
- [x] 闭包落点：`sink=fn` / `sink=gated(fn)` 在绘制时被命名（`<路径>.<函数名>`，按函数身份去重），登记在设备上，换页换表；`@app.on` 保留给名字须先于绘制存在的情形（多来源、行的身份、框架动词、跨页事件）。参考应用首页的回声/加行/私密改成闭包，✕/落点/导航仍是名字，并在页面文案里点明界线；`tests/test_landings.py` 十例钉机制 — 2026-11-24
- [x] 词表构造器改名 `h`（`reflux/sdk/h.py`，`from reflux.sdk import h`）：属性式 `h.frame(...)` 是人写页面的写法，`h.node(('frame', props, children))` 是数据式（元组/列表进、节点出，props 仍走构造器签名）；示例与测试 464 处调用点改名，走查页的 pin chip 改用数据式演示，`tests/test_h.py` 八例 — 2026-11-24
- [x] 计数器页 + 槽视图：`examples/{zh,en}/demo_counter.py`（装饰器写在 `register(app)` 里、闭包落点、列表槽、状态挂 `ctx.data`、步长输入带解析）；`app.view(name, render)` 让槽写入收值（节点原样通过），`reflux/slots.py` 的 `frame()` 读这条规则；`tests/test_counter.py` 十四例 + 浏览器探针 `tools/probe_counter.py` 验一次真实点击 — 2026-11-24

## 输入统一进 loom（ADR 0004，2026-11-24，已落地）

决定在 `docs/adr/0004-the-group-is-the-only-uplink.md`：组是唯一的出口，`tag` 是成员身份，载荷永远是 `{tag: value}` 的打包对象；清空与次数（`reset` / `sends`）归组。

- [x] `schema/accrete.schema.json` 同步（`LoomAttr` +`reset` +`sends`，新增 `$defs.ResetMode`），`tools/gen_sdk.py`、`tools/gen_rust.py` 重新生成 —— `h.loom(..., reset=…, sends=…)` 由此出现
- [x] 两棵树的独立输入进组：回声 → `h.loom(h.input(tag="name"), sink=echo, submit=["enter"])`，`echo` 读 `value["name"]`；步长 → 同形的组，`set_step` 读 `value["step"]`；两个处理器都只认打包对象
- [x] 聊天页的发送组 `reset="clear"`：发完输入框自己清空
- [x] 测试与夹具：`tests/test_sdk_generated.py`（带 `tag` 的字段；字段级 `sink` 被生成的模型拒绝）、`tests/types_fixture.py` 的 `input` 条目补 `tag`、`tests/test_counter.py` 的载荷是数字（`{"step": 5}`，空盒是 `None`）
- [x] 字段的 `sink` 从 wire 退场（fluxen 侧落地，本仓只跟着删）：`_check_uplinks` 与只被它用的 `FIELD_TYPES` 删除；`gate_t4` 的引言改成"字段在 wire 上没有 `sink` 这个属性，所以带不到页面上"，`tests/types_fixture.py` 的注释同改。手工构造的裸 dict 里再出现字段级 `sink` 现在是 `parse()` 的 `ValidationError`——终态由生成的模型挡在构造那一行
- [x] 字段的类型落在字段上：`kind`（`InputKind`）取代 `Bind.type`；`select` 换成 `picker`（自己的 `PickerKind`，`t3` 跟着读它）；`type` 不再是组的属性
- [x] 步长框改成 `kind="number"`：解析归渲染器（`42` → number，空盒 → null），`set_step` 只剩页面自己的 1–10 规则；`probe_counter` 从页面快照变成一条真检查（按一下得 1、输入 `3` 回车、再按得 4，否则非零退出）
- [x] 门：`gate_t4` 10/10（含"无 `tag` 的字段回车什么都不发、也不清空"、"包里是裸值，没有 `{data, payload}` 包装"）、`gate_t10` 9/9 逐字节、`gate_t3` 16/16（2026-11-27 复跑）

## 设置页（ADR 0001，2026-11-25/27，已落地；控件的最后一半仍在上游）

决定在 `docs/adr/0001-page-options-and-the-settings-page.md`（§2 值怎么走、§3–4 `TOKENS` 表与它的边界、§5 持久化、§8 导出面——就是 trait.css `@layer options` 的十三个叶子、`tokens` 层的派生/成对在 `DERIVED` 里逐条说明、§9 颜色字段）。

- [x] 一页、一个组：`demo_settings.py` 按 `TOKENS` 表生成三段——调色板（六个颜色）、形式（两个圆角、边框宽、线型）、字（焦点环宽、字号、字体栈）——加 `sketch`；出口 `sink=Sink(dest="__CONFIG__", scope="both", path="/")`、`submit=["change"]`、`reset="keep"`；`demo_app.py` 注册 `/settings` 路由、第七个导航项与 `on_go` 的一行。槽里放"无形状"的 `frame`（`source.default` 是 fluxen 读成员的地方）
- [x] 上行与持久化：`on_config` → `Store.apply`（`flatten` 拆包、白名单、值域：颜色 `L C H`、长度 0–64、线型五个词、`sketch` 只收 bool）、`save_soon` 节流（`loop.call_later`）、`flush` 原子写（`.tmp` + `replace`）、`--settings <path>`（缺省 `./.demo-settings.json`，入 `.gitignore`）、启动 `load()`；外框每台设备第一次被画时写进槽（`seed`），新连接第一帧即生效
- [x] 上色：`www/static/reflux.js` 的 `TOKENS` 表（白名单 + 种类：颜色六、长度五、线型一、字体一），颜色存 `L C H` 由表合成 `oklch()`，长度补 `px`；空值撤掉那条自定义属性、交回样式表缺省（成对的 `light-dark` 也在里面）；表外的 `:root` 令牌逐条列在 `DERIVED`，测试要求"每个令牌要么在 `TOKENS`、要么在 `DERIVED`"
- [x] 控件跟到上游：长度是 `kind="number"` 的输入框、`sketch` 是 `kind="bool"` 的勾选框、线型是折起来的 `picker`（`expand`，ADR 0049）；字体栈是文本框（校验只收单个值）；颜色是 `color` 字段（一块方片 + 可复制的 `oklch()` 字面量，悬浮展开 L/C/H 三根滑块），六个颜色令牌共用它（fluxen ADR 0052）— 2026-11-25/26
- [x] 令牌面按 core 的 `@layer options` 重排（2026-11-27，fluxen ADR 0055）：表就是那一层的十三个叶子——调色板六个、形式四个（两个圆角、边框宽、线型）、字三个（焦点环宽、字号、字体栈）；`fg`/`bg`/`surface`/`wash`/`ring`/`border-color`/`ink`/`gloss`/`shadow-color`/`shadow-ink` 进 `DERIVED`；`reflux.js`、`TOKENS` 与两棵树同步；`gate_settings` 的第二个颜色从 `bg` 换成 `secondary`，新增"字"一条
- [x] 门：`gate_settings` 14/14（十四个控件；真 Chromium：首帧带已存选项、`TOKENS` 落成**挂载元素**的属性、一次编辑只动一个成员、`round` 10→18、越界回落缺省、折起的词表选中即收起、`--border` 跟着拼它的三样、字号与字体栈到达 `:root`、`sketch` 镜像给渲染器、手绘模式下浮层是描出来的、上行合并、刷新仍是存下的值）；`tests/test_settings.py` 29 例
- [x] 值的手势上下两半都到了（2026-12-08）：fluxen 画出了 `picker` 的滑块（`kind: {type: number, min, max, step?}` → 原生 range + 读数）与开关（`kind: bool` → 复选框，翻转即出口）；本仓这一侧早已跟上——`kind` 用上了、服务端认数字与布尔两种形状。因此「本页若出现数字/布尔选项再换控件」这条不再需要改控件：`settings` 页的两个数值（`round` 与 `--border` 宽）走的是 `input number`，改不改是页面自己的选择，不是缺口

## 服务端搬到 asyncio（ADR 0002，2026-11-25，已落地）

决定、传输怎么落与五个阶段的证明在 `docs/adr/0002-asyncio-transport-and-async-handlers.md`（§3–§9，§13 阶段表）。硬约束是 `app.make_server(port)` 保持同形状，迁移当时的六个 harness 调用点一行不改——传输被换掉，门与探针的观测面不动。

- [x] P1 传换 —— `server.py` 换成 aiohttp（静态 + index 回退 + `no-store`、通道升级 → `WebSocketResponse`），`App.handle` 变协程、每设备一个 writer task，看门狗变 task，`make_server` 返回同形状的 `Server` 垫片；测试夹具迁到 async（`run_sync`），`settle()` 消失
- [x] P2 用户代码可 await —— `settle.maybe()` 是唯一入口（协程 await、普通函数 `to_thread`、返回可等待物也 await）；`App(handler_timeout=30.0)` 包住一次投递；页面重画是 outbox 里的排队项（`request_draw` + `_DRAW`），不是 task——否则它的帧会排到调用者下一句 emit 之后；`app.view` 的渲染器保持同步（ADR §5 记了理由）；`tests/test_async_handlers.py` 九例
- [x] P3 生命周期与入口 —— `@app.startup` / `@app.shutdown`、`app.http` 共享 `ClientSession`、`App.start/stop/serve/serve_forever`、`app.loop` 公开、`web.AppKey`；`Server.shutdown` 关掉自己的 loop；`tests/test_lifecycle.py` 十例
- [x] P4 聊天页 async 迭代 —— `Model.reply` → `AsyncIterator[str]`；`OpenAI` 走 `app.http`，`urllib` 与它的阻塞读退场；`parse_sse` / `parse_sse_async` 共用一条行判据；流式线程 → task（`launch()` 这一个测试缝），`threading.Event`/`Lock` → `asyncio.Event`，`time.sleep` → `asyncio.sleep`；断开时 cancel 那条 task
- [x] P5 删死代码 + 文档 —— `channel.py` 只剩 `WsChannel`，手写编解码与握手（连同 8 例字节级测试）删除；`ChannelClosed` 留下并统一翻译 aiohttp 的三种死法；`grep -rn threading reflux/` 只剩三处真线程；DESIGN 加「并发模型」，HANDOFF 记三个入口与 `app.http`
- [x] 定位写成 ADR 0006：交互是依赖追踪、页面就在后端（`docs/adr/0006-the-page-is-the-backend.md`），README 新增「Why the page is drawn here」一节并为它列出四条代价 — 2026-11-27

## 槽的值：信号与存储（ADR 0005，2026-11-26，已落地）

决定在 `docs/adr/0005-signals-are-the-subject.md`：信号是主语、槽只是地址；`.store(key)` 决定活多久；存储在 `reflux/stores.py`，后端是一个名字。读写口为什么是 `.value` 这个属性，单独在 `docs/adr/0003-value-is-an-attribute.md`。

- [x] `reflux/signals.py`：`Signal` / `Computed` / `Effect`，`batch()` 把一轮收在一起，`drawing()` 把首写推迟到绘制结束；`.bind` / `.view` / `.keyed` / `.store` 是声明链，槽上没有值
- [x] 身份：`.bind(slot)` 一个槽名一个信号（`ctx.data`），重画拿回同一个、首值只种一次；`.store(key)` 一个 key 一个信号——匿名连接存在这条连接的数据里，有用户的连接存在 `app.store`（按 user id），换连接/设备接着来
- [x] `reflux/stores.py`：`Store` 两个方法 `load(user, key)` / `save(user, key, value)`，值是 JSON（节点存不进去，当场报错）；`MemoryStore` 缺省、`SqliteStore`（SQL 的例子）、`KvStore`（任何有 `get`/`set` 的客户端）、`FjallStore`（`durable=True` 时每次 `sync_all`）；后端按名字挂（`app.set_store("sqlite", {"path"})`、`create_app(store=…)`），`redis`/`valkey` 收但排在最后（`reflux[redis]`，容忍不推荐）
- [x] 槽的值退场：`Slot.signal` / `.computed` / `.keyed` / `.value` 与 `signals.bound` / `into` / `own` / `mirror` / `keep` 删除；名字只由 `/` 拼、点号只到句柄自己的东西、点号子名与 `__getitem__` 一起删除
- [x] 两棵树的 `demo_counter`：`State` 类与 `state()` 缓存删除，五条声明放在页函数头部（三条 `.store`、两条上线 + `.keyed`），视图提成 `_count_node` / `_hint_node`
- [x] 两棵树的 `demo_app`：`State` 类与 `state` 删除，值改在页函数头部声明（和计数器一页同一个形状）——回声与私密各一条 `signals.Signal(...).bind(...)`，行是 `rows_of(ctx)` 挂在 `ctx.data` 上的那条表，页里 `.keyed(row_node).bind(...)`；`next_row`／`rows_seeded`／`may_see_secret` 三个标记删除，下一个行号从行 id 算；✕／落点／换位三个按名字调用的处理器从 `rows_of(ctx)` 取同一张表（一条连接的增删不让另一条看见）；`tests/test_app.py`、`tools/gate_t10.py`、`tools/measure.py` 跟着改 — 2026-11-27
- [x] 测试：`tests/test_signals.py`、`tests/test_slots.py::TheValue` 改成新 API，新增 `tests/test_stores.py` 22 例（匿名/用户/sqlite 跨 app/四条拒绝/KV 客户端/后端按名字）；`probe_counter` 真 Chromium 一次点击 0→1

## 复核与门的现状（2026-11-27）

- [x] 全量 443 例、`tools/gen_sdk.py --check` 在同步态；十三道门全绿（t0 7／t2 12／t3 16／t4 10／t6 8／t7 4／t8 5／t10 9／ingest 12／chat 12／demo 19／settings 14）；`probe_counter` 通过。这一组是 2026-11-27 修完 `gate_chat` 与登出（见下一条）之后复跑的数——那七条从 `5fae42d` 起就是红的（门还在发 `{text: {data: …}}` 的旧包装，`48e2004` 改回裸值），所以「十二道门全绿」此前只对当时跑过的那几道成立。**一条红**：`tests/test_packaging.py` 要求 `versions.json` 的 rev 是一个干净的哈希，本地包记的是 `e9515ea-dirty`（本地构建），发布件不会有这个后缀
- [x] 渲染器本地包是 fluxen `e9515ea` 的本地构建（`versions.json` 记 `e9515ea-dirty`）：trait.css 分成 `@layer options`（十三个宿主可换的叶子，含 `--focus-width`／`--font-size`／`--font-family`）与 `tokens`（成对端点与派生，含新增的 `--wash`／`--ring`／`--ink`／`--gloss`／两条阴影）——设置页按这张新面重排（见上节）。四个文件与清单逐字节一致；上一件发布件是 `42f28d4`（见变更记录）
- [x] `gate_t9` 17/17：此前两项红（#11 退出不撤销、#14 后退的帧带着 `token`）是**本仓的 bug**，不是渲染器的。`_logout` 里写的是 `self.auth.screen(...)`，而参考应用的认证接缝是 `@app.hooks.login_request()` —— 这类应用根本没有 `Auth` 对象，`self.auth` 是 None，于是处理器抛 `AttributeError`；派发层把它记进日志、什么都不发：token 行删了，空标记与重画都没到浏览器，页面停在旧状态。修法是抽一个 `_surface(ctx, state)`（hook → `Auth.view` → 框架自己的 `default_view`），开门与登出共用同一个解析；`tests/test_auth.py` 新增一例（登出必须把面放回来、且处理器不抛）。**此前记的「渲染器在 auth 子树换面时 panic」是误判**：`gate_t9` 的零 console error 一项一直绿，控制台里从来没有那条 panic；vendor 不用动

## CI 的收尾：pin 退役了，工作流没跟（2026-12-02）

- [x] `renderer.yml` 换成 `tests.yml`：pin 于 2026-11-25 退役（`tools/vendor.py` 的头注释、`hatch_build.py:88` 的「装了就用」、`tests/test_packaging.py:77` 断言 pin 必须不存在，三处都写在它上面），但旧工作流每次推 main 仍读 `vendor/pin.json`——第 4 步 `FileNotFoundError`，从 2026-11-27T03:10 到 2026-12-02T01:44 连续 8 次红（含 12-02 的两次提交），其后八步全 skipped。它的 publish 半边也早已过时：本仓不再按 `renderer-<rev>` 发布渲染器，fluxen 自己发 `v*`。新工作流只做三件——`fetch` 最新发布件、跑全量测试、`gen_sdk.py --check`；不建包、不需要 Rust、不需要 cross-repo token
- [x] README 九处「pinned／`vendor/pin.json`」改成「没有 pin，装最新发布件」（开篇、页面表、正文两处、wheel hook、`fetch` 命令注释、发布说明一段、目录树一行），`docs/HANDOFF.md` 的同一句同步

## 运行时的下限：3.12（2026-12-02）

- [x] `requires-python` 从 `>=3.11` 抬到 `>=3.12`：`fjall` extra 装的是 `pyfjall`，它自己的下限就是 3.12（0.1.0 的元数据 `requires_python: >=3.12`），旧下限让这组 extras 解析不可能成立——`uv lock` 报 `No solution found … pyfjall==0.1.0 cannot be used … unsatisfiable`，并直接建议抬到 `>=3.12`；抬完 `uv lock` 17 个包全解、含 `pyfjall 0.1.0`。README 的 Requirements 同步成 ≥ 3.12；CI 本来就用 3.12，其余不动；443 例测试与 `gen_sdk.py --check` 仍是绿的

## 扩展机制移层（ADR 0008，2026-12-11，已落地）

机制（hook 注册表、dispatch、日志、配置分辨率、loader）从 reSKILL 搬到 reflux，扩展点的名字与契约留在各宿主。前缀只给共享的表：reflux 自己的点带 `reflux.`，应用自己的点不加前缀。边界、rejected shape 与落地顺序在 `docs/adr/0008-extensions-in-reflux.md`。

- [x] reflux：注册表 + dispatch + `logs`（stdout 彩色文本 / structlog JSON 两条通道，一份配置）；三个接缝改用注册表，重复注册从静默覆盖变成报错 — 2026-12-11，`tests/test_hook_table.py` 28 例 + `tests/test_logs.py` 18 例，全量 505 例
- [x] reflux：manifest + loader + `api.config(Model)`；roots / enabled / settings 由宿主传入，不读全局配置文件；`required` 名单（核心扩展失败即中止启动）— 2026-12-11，`tests/test_extensions.py` 26 例，全量 531 例
- [x] reSKILL：删声明层与 `ext/` shim，扩展拿活的 app 注册；`core/ext` 只剩 agent 契约 — 2026-12-11，`4ab44dc`（107 例绿）
- [x] reSKILL：引擎、`visible_names`、`rbac.source` 改为传表，`reskill/current.py` 与 `ext/dispatch.py` 删除 — 2026-12-11，`9e996e4`。`core` 仍不是清单里的一条（没有可注册的内容，理由见 ADR §4.2），发布形态不变
- [x] reSKILL：ADR-0005 / 0007 订正，`DESIGN.md` 与 `zh-CN` 分层表改两行 — 2026-12-11
- [x] 点树（ADR-0008 §2.8）：`reflux/points.py`、`app.hooks.<path>` 以 `@` 注册、以 `[...]` 点火，点类声明 `uniq`/`required`/`mode`，`Hooks.extend`/`require`/`check`/`audit`；reSKILL 的 `reskill/hooks.py` 收下全部点，`build_app` 的 `check()` 让"缺 `rbac.source`"中止启动 — 2026-12-11（`75aff5c` 改为类形态）
- [x] reSKILL 的 handler 去掉 event 参数包：派发点传位置参数，`core/ext` 里只服务参数包的 event 类删除 — 2026-12-11，reSKILL `bff8153`（13 个点改位置参数，删 12 个载荷类，110 例绿）+ `a227bd9`（多参过桥走 reflux 的 `dispatch_blocking(name, *args)`，不另起桥）
- [x] `Seams` 的工厂收进点树 — 2026-12-11，`55fa3eb`：`_seam`/`_seam_events`/`hook_event`/改名能力删除，`on_add` 承担 `shell` 的采纳与 `login` 开门的副作用
- [x] 认证是一条链（ADR 0009）：`reflux.auth` 是有序点（`mode = "first"`），每个方法 `async (ctx) -> user id | None`，第一个认领的赢、全 `None` 即匿名；框架的 token 就是链上一员（priority 100），扩展的 `Cookie(name, verify)` 默认 90 排在它前面，顺序由此 = `priority` + 注册次序 = `enabled` 白名单的次序。握手头随连接走：`server._upgrade` 把小写键的请求头交给 `WsChannel`，`Device.headers` / `Device.cookies()` / `ctx.headers` / `ctx.cookies`；认领后无效的凭证抛 `HookRejected`，连接匿名、理由进 `device.data["auth_refused"]`，页面照画 — 2026-12-12，`tests/test_auth.py::TestTheChain` 5 例，全量 566 例；文档 `docs/connection-and-login.md` §五
- [x] `ctx.reauth()` 不做（2026-12-12 裁决）：链跑在每次连接上，刷新即生效；「别处登录、本页自己跟上」的形态本来就要刷新，不值得把轮询策略放进框架

## 登录面是模态层（2026-12-15，已落地）

登录面曾被放进 shell 的 grid 行里：打开就把 header 与 body 往下推。槽只是地址，摆在哪里是外壳的事；
模态层应当是 renderer 已有的 `panel(place="viewport", shown=slot)` 那一格（全屏固定层 + `trait.css` 的
`.layer::before` 遮罩，槽非空即显示，清空即关闭），不是布局里的一行。

- [x] reflux：`AUTH_SLOT` 只装登录面本身，凭据标记另立保留槽 `TOKEN_SLOT`（`reflux:token`，`protocol.py`）。`_attempt` 登录成功同帧清空 `auth` 并写 `TOKEN_SLOT` 的新标记；`_logout` 放回登录面并写空标记。两棵参考应用的 shell 加一个 `display: contents` 的读槽 frame。`tests/test_auth.py` 的登录/登出断言改为检查清空 op 与标记槽；571 例绿
- [x] fluxen（`9a48697`）：`set` 无 data 的清空分支把已有 handle 原地重置为默认（此前只从表里删条目，已挂载的 `shown` 读者听不到清空，下一次写入又造新 handle，模态关不上也开不回来）；`panel` 的空 `attrs.pos`（flatten `Option` 全缺省时 serde 仍给 `Some(default)`）按“未给角落”处理，落回 `LAYER_STYLE` 的全屏居中几何。`cargo test -p ui-core --lib` 98 例绿（新增 `an_empty_set_reaches_the_data_handle_already_mounted`）
- [x] 渲染器包按 `fluxen 9a48697` 本地构建安装（`tools/vendor.py build --fluxen ../fluxen`，wasm 3.28 MB 未 strip；未发 release，`versions.json` 记的 rev 是本地 sha）
- [x] reSKILL `layout`（依赖本仓 `TOKEN_SLOT`）：`auth` 槽改为 shell 根级 `panel(place="viewport", shown=ctx.slot(AUTH_SLOT), dismiss=True)`，grid 行恢复 `auto 1fr`；凭据标记在 `display: contents` 的 frame 里读。`tools/gate_login_modal.py` 10/10 真浏览器：层铺满视口且 position fixed、遮罩是 `.layer::before` 的着色 + blur、打开/关闭/登录前后 header 与 body 的 rect 不变、点遮罩清空槽后关闭且下一次请求能再打开、登录成功关闭并在 DOM 留下 `reflux:token`。`tests/test_layout.py` 一例钉面板形状

## class 开放，style 归宿主（2026-12-16，已落地）

token lane 被裁决为多余的第二份词表：fluxen 的 class 本身是语义、正交的静态特质，组合不该被 profile 的闭集卡住；而旧规则锁住 class 却让 `style=` 随便写，属于把 unsafe 当正常通道。改按 ADR 0010 执行：class 直接写，style 从生产端撤掉，宿主 CSS 承担外观。

- [x] `profile/profile.json`：`hidden_attrs` 改为 `["style"]`；`kwarg_renames.class = "classes"`；`tokens` 保留为可选预设；`link` 不加 tokens（靠 `classes=` 组合悬停边线与角色色）
- [x] 生成器与 SDK：`tools/vocabulary.py` 的 class 字段统一为 strlist（Python `as_classes`，Rust `strlist`）；`gen_sdk.py` 为每个有 class 字段的类型生成 `classes=`（`list[str] | str | None`，空白拆分，空值不写）；`closed.py` 只查 class 为字符串列表，`hidden_attrs` 减掉 style，`token_values` 删除；`frame` 不再有 `style=`；任何节点（含 `addon` 自由袋）的 `attrs.style` 被拒 `style is host-owned; use classes`；`reflux/sdk/{builders,types,profile}.py` 重新生成，`gen_sdk --check` 通过
- [x] Rust SDK：`types.rs` 各构造器加 `classes: Option<&[&str]>`，`frame` 删 `style`；`frames.rs`/`markers.rs` 按新签名重排并与参考应用迁移后的类对齐（`rx-row-cargo`、`rx-row-remove`、`span-all`、`rx-dropzone`、`rx-login-press`、`rx-demo-routes`、`rx-contents`、`rx-demo-shell`）；`cargo build --offline` 通过，`gate_t10` 9/9
- [x] 宿主 CSS：`www/static/reflux.css` 的 `@layer reflux` 增加 `.rx-swatch-*`（token 色样）与 `.rx-demo-*`／`.rx-row-*`／`.rx-dropzone`／`.rx-login-press` 等宿主类；示例 page/demo_app/demo_settings 的内联 style 全部迁到这些类；`@layer reflux` 在 trait.css 的 `semantic, reset, components, utilities, custom` 之后，层内最强
- [x] 示例与测试：en/zh 两棵示例树清掉内联 style；`test_ingest.py` 改测 class 形状与 style 拒收（含 addon）；`test_sdk_generated.py` 钉住 classes、style 不可传、预设与显式类合并、hidden_attrs；`test_wire.py`/`types_fixture.py`/`test_demo_page.py`/`gate_demo.py` 的 style 断言改为 class；离线套件 574 例绿；门 t0/t2/t3/t4/t6/t7/t8/t9/ingest/chat/settings/demo 全通过
- [x] 文档：`docs/adr/0010-class-is-open-and-style-is-host-owned.md`；`docs/DESIGN.md`（I3、组件词表、choice 理由、Why Not、开放问题）、`docs/HANDOFF.md` 同步终态


## upload 与 stamp 进构造器面（2026-12-18，已落地）

fluxen 的 `upload` 字段（ADR 0074）与 `stamp` 此前被 profile 标为未暴露。补齐：profile + 两语言生成 SDK 暴露两者；生成器只在 schema 声明 `id` 时生成 `id=`（`payload`/`stamp` 无 `id`，示例里的 `h.addon(id=)` 一并清掉）。上传的宿主侧按 ADR 0011 落地：`reflux.upload` 接缝点、`UPLOAD` 哨兵挂在 `UPLOAD_PATH`（`/_reflux/upload`）可移动、`BOOT_PATH`（`/_reflux/boot`）报告地址、`UploadFile`/`Request.user`（`X-Reflux-Token`）、`App(max_upload=32 MiB)`；页面侧 `www/static/reflux.js` 的 `bootOptions()` 只在服务端声明了接缝时安装 `BOOT.hooks.upload`（XHR multipart、进度、abort、token），无接缝字段保持禁用。

- [x] `profile/profile.json`：`upload`/`stamp` 改为 `expose: true`（upload 带 `children` + `source` 通道）；`tools/vocabulary.py` 的 `id` 参数改为按 schema 字段生成，`tools/gen_sdk.py` 同步 `node_args`；`reflux/sdk/{types,builders,h}.py` 与 `sdks/rust/src/types.rs` 重生成，`gen_sdk.py --check` 通过
- [x] `reflux/protocol.py`：保留路径 `UPLOAD_PATH`、`BOOT_PATH`；`reflux/server.py`：`UPLOAD` 哨兵、`UploadFile`、`Request.user`、上传端点与 boot JSON、`client_max_size`；`reflux/points.py`/`hooks.py`：`reflux.upload` 点；`reflux/application.py`：`on_add` 采纳挂载、`boot()`、`max_upload`
- [x] `www/static/reflux.js`：`bootOptions()` + XHR multipart `hooks.upload` 适配器；`www/index.html` 传 `await bootOptions()`；不改 `vendor/fluxen/host.js`（NOT_OURS）
- [x] 测试：`tests/test_upload.py` 13 例；`tests/types_fixture.py` 补 `upload`/`stamp` 节点；`tests/{test_types_drawable,test_sdk_generated,test_ingest}.py` 断言更新；`tools/gate_upload.py` 7 条真 Chromium；`tools/gate_t0.py` 请求集加 `/_reflux/boot`；`gate_t3.py` 的按钮计数排除 upload 控件自带按钮；门（除指针拖拽外）全绿：t0/t2/t3/t4/t6/t7/t8/t9/t10/ingest/interval/tree/chat/settings/demo/upload，离线 590 例
- [x] 文档：`docs/adr/0011-upload-is-a-field-and-a-host-seam.md`；`docs/DESIGN.md`（定位、组件词表、HTTP 侧上传小节）；`docs/HANDOFF.md`、`README.md`、`llms.txt`/`llms.zh-CN.md` 同步终态
- [x] 门对渲染器指针手势对齐（fluxen ADR 0078，0.6.2 包）：`reflux/testing/cdp.py` 加真鼠标 `drag()`，`gate_t4.py`/`gate_t9.py` 以 `pointerdown/move/up` 路径替换旧合成 `DragEvent`（此前随 vendor 包升级已红，与上传无关）

## 快照缓存第一刀（hybrid 模式，2026-12-18，已落地）

方案在 `docs/ideas/static-materializer.md`；落地的是第一刀（不碰上行）：结构帧按路由键物化、内容寻址落盘、经 HTTP 首帧 + WS 接上，第二刀（static 模式的 POST 上行、认证/落点约束）与 `mod` 命中采样、周期审计未开始。

- [x] `reflux/snapshots.py`：`pure_policy`（`pure=True` 或 `{"query": ..., "mod": ...}`，未知键/非法 mod 在 `make_server` 校验时启动报错）、`BlobStore`/`LocalBlobStore`/`MemoryBlobStore`、`RouteIndex`/`MemoryRouteIndex`（每路由一棵按参数值嵌套的字典，LRU 封顶 4096）、`SnapshotCache`（匿名 `_SnapshotDevice` 走 `App._compose`，只收 `drew=True` 的结构帧，过 `ingest.check_frame`，出生检查再画一次比字节，404/异常不写条目，同键单飞）
- [x] `reflux/application.py`：`App(mode="dynamic"|"hybrid", cache_dir=...)`（默认目录 `.reflux-cache/` 已 gitignore，`static` 暂报 ValueError）；`_draw` 拆出 `_compose` 共用；`_on_hello` 读 `data.snapshot`、`_draw` 哈希相同则跳过结构帧；`Device` 新增 `snapshot` 字段（`tests/fakes.FakeDevice` 同步）；`boot()` 在 hybrid 下多 `snapshot.entry`
- [x] `reflux/server.py` + `reflux/protocol.py`：`FRAME_PATH`/`CACHE_PATH` 常量；`GET /_reflux/frame/<path>` → `302` 到 `/cache/<hash>.json`（短缓存 `public, max-age=30` + `X-Reflux-Hash`）；`GET /cache/<hash>.json` 不可变长缓存；`prepare` 只在响应未自定 `Cache-Control` 时补 `no-cache`
- [x] `www/static/reflux.js`：`bootOptions` 读到 `snapshot.entry` 时安装 `snapshotTransport`（fetch 结构帧 → push → WS open 发带 `snapshot` 的 hello 重连带退避）；fluxen 的传输钩子模式下 `hooks.open` 不触发，所以 hello 由适配器在 open 时经 `ui.send` 发出；`start(ui)` 调 `attach(ui)`
- [x] 测试与门：`tests/test_snapshots.py` 33 例；`tools/gate_snapshot.py` 6/6 真 Chromium（缓存结构先画、种子到槽、socket 上无结构帧、点击仍走 WS、零 console error）；全量 623 例、`gen_sdk.py --check` 在同步态；`docs/DESIGN.md` 加「快照缓存（hybrid 模式）」、`docs/PLAN.md` 记本条

## 快照缓存第二刀（static 模式与审计，2026-12-18，已落地）

- [x] `reflux/protocol.py` / `reflux/__init__.py`：`UPLINK_PATH = "/_reflux/uplink"` 导出
- [x] `reflux/snapshots.py`：`StaticDevice`（一次性：请求 headers/path/query、匿名、frames 收集、`closed` 后再写抛 `RuntimeError`）；static 物化检查命名落点（未注册的非保留 `sink.dest` 拒绝缓存）；`RouteIndex.entries()`；`SnapshotCache` 审计面（`audit_once`、`_audit_key`、`_record_mismatch`、`_first_difference` JSON-pointer、`warn_interval`、`disable_after`、`begin`/`end` 周期循环、`mod` 命中采样按 key 计数后台排队、停用后 `resolve` 返回 None）
- [x] `reflux/application.py`：`App(mode="static")` 合法并建 `SnapshotCache`；`_validate_static()`（拒认证/gated 落点/`auth` 路由/未声明 pure 路由）；`boot()` 的 `snapshot` 加 `mode`（static 加 `uplink`）；`audit_interval=300.0`/`audit_disable_after=3` 参数
- [x] `reflux/server.py`：`POST /_reflux/uplink/<path>[?query]`（JSON `Outflow` → `StaticDevice` → 合并动作列表；保留前缀/未注册/超时/未处理拒绝；静态模式 `/ws` 404）；`_boot`/`_halt` 起停快照审计循环；`reflux/dests.py` 加 `knows`/`gated_names`
- [x] `www/static/reflux.js`：`staticTransport`（fetch 结构帧，`emit` 串行 POST，响应非空动作列表 push）；`bootOptions` 按 `snapshot.mode` 选适配器；静态模式 `start(ui)` 不装 SPA 导航监听
- [x] 测试与门：`tests/test_snapshots.py` 42 例（static HTTP/上行拒绝/启动校验/闭包落点/关闭设备；审计静默/漂移告警保留旧块/累计停用/`mod` 后台采样）；全量 632 例；`tools/gate_snapshot.py` 10/10 真 Chromium（hybrid 4 条 + static 无 socket 渲染、POST 更新槽、零 console error）；全量门复跑全绿
- [x] 文档：`docs/DESIGN.md` 快照小节扩成 hybrid+static+审计；`docs/ideas/static-materializer.md` 状态、上行/HTTP/存储/审计/落地分刀同步终态；`README.md`、`llms.txt`、`llms.zh-CN.md` 加缓存帧小节与常量/文件清单

## 缓存失效、S3 扩展与 CDN 原生架构（2026-12-18，已落地）

- [x] `reflux/snapshots.py`：`RouteIndex.delete`/`delete_route`（`MemoryRouteIndex` 实现）；`SnapshotCache.delete(path, query?)`/`delete_route(pattern)`/`clear()` —— 只删可变索引条目（不可变 blob 保留：旧 302 可能还在 30s TTL 内，新内容产生新哈希），`delete_route` 清审计计数/警告并重新启用被停用的路由；`cdn_base`/`cdn_prefix` + `set_cdn()` + `blob_url()`（`<cdn_base>/<cdn_prefix><hash>.json`，未配置回退 `/cache/<hash>.json`）；`_build` 的 `put_if_absent` 与审计的 `get` 用 `asyncio.to_thread`
- [x] `reflux/application.py`：无额外别名（直接用 `app.snapshots`）；`reflux/server.py` 帧入口 302 的 `Location` 用 `snapshots.blob_url(digest)`；`www/static/reflux.js` 两个 transport 的 URL 哈希正则放宽为任意 `<64hex>.json` 路径（支持 CDN 前缀）
- [x] `extensions/s3_cache/`（`ext.toml` + `extension.py`）：扩展形态的 S3 blob 存储 + CDN 读路径；`S3BlobStore`（对象键 `<prefix><digest>.json`，put 带 `Content-Type: application/json` 与 immutable `Cache-Control`，`exists`/`get` 走 S3 并在进程内记住已知哈希，404 当 miss，非法 digest 拒收）；`S3CacheConfig`（`bucket`/`cdn_base` 必填，`prefix`/`cdn_prefix`/`region`/`endpoint_url`/`path_style` 可选，extra forbid）；`register(api)` 替换 `app.snapshots.blobs` 并 `set_cdn`，动态模式报错，缺 boto3 提示 `pip install reflux[s3]`；`pyproject.toml` 加 `s3` extra 与 sdist 收录 `/extensions`
- [x] 测试：`tests/test_snapshots.py` 46 例（含删单键/query 键/删整个路由重新启用/clear）；`tests/test_s3_cache.py` 6 例（fake boto3：S3 前缀键与头、CDN Location、源站 `/cache` 回退读 S3、失效后新哈希、404 与坏 digest、配置与 boto3 缺失、dynamic 拒载）；全量 642 例；`gen_sdk.py --check` 同步；`gate_snapshot.py` 10/10
- [x] 文档：`README.md` 加「CDN-native architecture」（三平面表、请求流程、S3/CDN 前缀配置样例、无 purge 失效语义、多实例说明）与 Layout 的 `extensions/`；`docs/DESIGN.md`、`docs/ideas/static-materializer.md`（存储/失效/扩展/CDN 前缀、去掉"不做显式失效"）、`llms.txt`/`llms.zh-CN.md` 同步

## README 双语与卖点前置（2026-12-18，已落地）

- [x] `README.md` 顶部加语言切换（`English | 中文`）与「Highlights — what is unusual here」六条卖点：三种部署模式、CDN 原生、后端 MVVM、动态界面、AI 原生面、零客户端构建/双 SDK；新增 `## Deployment modes` 表；wire 表补 `move`；修正首个应用示例 import 与两处引号残留；Verified 计数与 gate_snapshot 同步
- [x] 新建 `README.zh-CN.md` 完整中文对照（同结构、同卖点前置、同代码示例与配置样例）；`pyproject.toml` 的 sdist 收录 `README.zh-CN.md`
- [x] CDN 原生章节加「商城页：只有价格会变，其它都不变」案例（中英）：`pure` 结构帧对匿名/金卡/银卡同一哈希走 CDN，价格是槽写/种子帧经 live 通道到达，调价只发 `set goods.price` 帧、blob/哈希/索引不动；对比传统模式需按等级缓存变体/重建 purge 或片段+hydration+客户端状态同步

## 壳的 seed 写下沉（2026-12-19，已落地）

- [x] `reflux/application.py`：`_compose` 把壳绘制期缓冲的槽写（`ctx._buffer`）作为 `seeds` 列表单独返回，结构帧只保留 `create(shell)` + `set("routes", page)`；`_draw` 在结构帧之后以独立 seed 帧发出，并在 hello 哈希命中（跳过结构帧）时仍发送壳 seeds；`reflux/snapshots.py` 解包 `_compose` 新三元组，缓存只取结构帧
- [x] `tests/test_app.py` 按新帧序更新（页面 seeds → 结构帧 `create + set routes` → 壳 seeds `set __CONFIG__`；`drawn()` 取含 `set routes` 的结构帧）；全量测试 649 例通过，`tools/gate_snapshot.py` 10/10 真 Chromium
- [x] 文档：`docs/DESIGN.md`（shell 首帧与快照缓存小节）、`docs/ideas/static-materializer.md`（帧切分与壳判据：壳的树形对所有用户一致；壳槽写由框架分离进 seed 帧）同步；动态模式最终状态/UI 不变，只是壳 seeds 的帧边界与顺序变了（结构帧之后的独立帧，不再夹在 `create` 与 `set routes` 同一帧里）

## 缓存默认编码改为 acc（2026-12-19，已落地）

- [x] `reflux/application.py`：`App(..., cache_codec="acc")`（可选 `"acc"`/`"json"`，非法值启动报错）；传入 `SnapshotCache(codec=...)`；`_draw` 的 hello 版本对齐按缓存 codec 编码后哈希（此前固定 JSON 口径）；`reflux/snapshots.py`：`frame_bytes(frame, codec="acc")` / `decode_frame_bytes` / `check_codec`，`LocalBlobStore(extension=...)`，`SnapshotCache.codec`、`blob_extension`（`.acc`/`.json`）、`blob_content_type`（`application/octet-stream`/`application/json`）；物化、出生检查、审计与 diff 解码统一走 codec；`blob_url` 用对应后缀
- [x] `reflux/server.py`：`/cache/` 按 `snapshots.blob_extension` 解析 digest 并返回 `snapshots.blob_content_type`；`www/static/reflux.js` 两个 transport 的 URL 哈希正则接受 `.acc`/`.json`；`extensions/s3_cache`：`S3BlobStore` 的键与 Content-Type 跟随 app `cache_codec`（默认 `.acc` + `application/octet-stream`）
- [x] 测试与文档：`tests/test_snapshots.py` 更新 blob 断言并加 `cache_codec` 默认/opt-in 测试；`tests/test_s3_cache.py` 更新默认 acc 并加 JSON codec 用例；`tools/gate_snapshot.py` 10/10 真 Chromium（acc 缓存块被渲染器解码、hybrid/static 均通过）；README 中英、`docs/DESIGN.md`、`docs/ideas/static-materializer.md`、`llms.txt`/`llms.zh-CN.md`、`reflux/protocol.py` 注释同步

## 修复 Ctrl+C 无法中止服务（2026-12-19，已落地）

- [x] 根因在 `reflux/server.py` 的 `Server.serve_forever`：直接 `threading.Event.wait()` 在 POSIX 上停在不可中断的 C 锁获取，SIGINT 到达但 KeyboardInterrupt 无法从等待中展开，主线程卡住；reSKILL 只是调用 `app.serve_forever()`。改为 `while not self._stopped.wait(0.25): pass`：每 0.25s 回到解释器投递 KeyboardInterrupt，`shutdown()` 仍即时唤醒；不放空转（正常 shutdown 时 wait 立刻返回）。
- [x] 回归测试 `tests/test_lifecycle.py::TestStartStop::test_serve_forever_exits_promptly_on_sigint`（子进程 `serve_forever`，收到 SIGINT 3s 内退出码 0）；实测 reskill 发 SIGINT 约 1s 内退出，reflux 全量 652 例通过

## 修复路由级异步页面（2026-12-19，已落地）

- [x] `App._compose` 解析路由时不再对 `Match.resolve` 走 `maybe`（那会把同步 `resolve` 丢到线程，里面的 `async def` 页面处理器只构造协程、从未被 await），改为 `App._resolve_match` 逐步 `maybe(handler)` / `page_of` / `maybe(layout)`，同步处理器仍在工作线程、异步页面在 loop 上 await `app.http`；`tests/test_async_handlers.py` 加路由异步页面回归测试（`/goods/{gid}`）。`Match.resolve` 保留为同步调用口

## 示例扩展 openalex（2026-12-19，已落地）

- [x] `extensions/openalex/`：`ext.toml`、`store.py`（SQLite 本地数据缓存，works + meta，事务 upsert，分页/详情/统计）、`pages.py`（列表/详情/大帧 bulk 纯构建器，列表与详情用 `scroll-page` 滚动容器）、`extension.py`（`api.app.page` 注册 `/works`、`/works/page/{page}`、`/works/{work_id}`、`/works/bulk/{count}`，全部 `pure=True`；配置 `cache_path`/`page_size`/`max_bulk`）、`refresh.py`（OpenAlex cursor 拉取 + `select` 字段 + 本地 SQLite 写入，支持 `--reset`/`--mailto`）、`serve.py`（hybrid 运行入口）。页面链接用相对 href，整页加载经 `/_reflux/frame` → `/cache/<hash>.acc`
- [x] 测试 `tests/test_openalex_extension.py`：离线 SQLite 夹具验证分页/详情/摘要/大帧上限、缓存命中不重读数据库（改库后同 digest）、`delete_route` 失效后新哈希、refresh 假 fetch 的 cursor/mailto/字段；实测刷新真实 API 后 `/works/page/1` 帧入口 302 `/cache/<hash>.acc`（10,881 B acc 解出 13,040 字符），详情 3,054 B，bulk 50 行 4,322 B；README 中英补充示例章节，`.gitignore` 忽略 `.cache/`
- [x] `default_shell` 的 `routes` root 改为 `grid-template-rows: minmax(0, 1fr)` + `height: 100%` + `min-height: 0`（外层同样 `minmax(0, 1fr)`）：默认壳里页面的 `scrolly` 子容器原先被 grid item 的 auto 最小高度撑破 100vh、内部不滚动；真 Chromium 复测 `/works/page/1` 列表 `overflow-y: auto`、clientHeight 1294 / scrollHeight 2112

## 混合模式页内导航走缓存页面（2026-12-19，已落地）

- [x] `reflux/protocol.py`：`PAGE_PATH = "/_reflux/page"`；`reflux/snapshots.py`：`page_ops`（去掉根 `create(shell)`）、`static_page_ops`（只含静态 `set routes`、无槽绑定/落点时可在导航时跳过实时页面绘制）、`SnapshotCache.page(path, query)` 返回（页面半段字节、完整结构哈希、是否静态）；`reflux/server.py`：`GET /_reflux/page/<path>[?query]` 返回页面半段并带 `X-Reflux-Hash` + `X-Reflux-Page-Hash`；`reflux/application.py`：boot 的 `snapshot` 加 `page`，`_on_nav` 接收页面哈希——哈希匹配且页面静态时只记录位置、清页面落点、宣布 `location`，不跑页面 handler 也不发帧；动态页仍 `_compose` 补种子/落点但 `_draw` 按页面半段哈希跳过结构帧；不匹配/非 pure 回退实时绘制
- [x] `www/static/reflux.js`：同源点击（含相对 href，按 `document.baseURI` 解析）都进 `reflux:nav`；hybrid 的 `snapshotTransport.navigate` 先 fetch `/_reflux/page/...` 并跟随 302 到页面半段哈希块、把页面半段 push 到现有壳（不重建 shell、不整页刷新），再把页面半段哈希带给 socket；取不到缓存回退实时绘制；旧 `.is-fade-in-and-out` 文档同步为任意容器可用的公开效果类（槽绑定 frame 自动加，后台更新槽时重播）
- [x] 页面半段也走内容寻址：`SnapshotCache._page_for` 从完整结构派生页面半段并按自身 sha256 落单独 blob（`put_if_absent`，内存有界 memo 记住 full digest → page digest）；`GET /_reflux/page/<path>` 改为 `302` 到 `blob_url(pagehash)`，Location 用 `?structure=<fullhash>` 把完整结构哈希带给跟随重定向的客户端（重连 hello 对齐用）；`_on_nav` 改比 `page_info` 的页面哈希
- [x] 测试与门：`tests/test_snapshots.py` 加 page 入口（页面半段/哈希/404/POST）与混合导航三例（静态缓存页不重跑 handler、动态页只发种子、过期哈希发 routes 结构）；`tools/gate_snapshot.py` 扩到 13 条真 Chromium（相对链接缓存页内导航不整页刷新、壳保留、静态页第二次进入不重跑 handler、页面入口被 fetch）；全量 664 例、`gen_sdk.py --check` 同步；company-skills xmh 真浏览器实测商品列表→详情→返回全程 `window.__alive` 保持 1、壳不重建、资源只新增 `/_reflux/page/...`、零 console error
- [x] 文档：`docs/DESIGN.md`（page 入口、版本对齐与客户端导航、闪烁信号类、验证计数）、`README.md`/`README.zh-CN.md`、`llms.txt`/`llms.zh-CN.md`、`docs/ideas/static-materializer.md`、company-skills README 同步；fluxen ADR 0027 补 `.is-fade-in-and-out` 公开效果类用法

## frame 挂载闪烁设置（2026-12-19，已落地）

- [x] fluxen `1c187ff`（随后 `24dda47` 只改 ADR 文案；vendored `versions.json` rev `24dda47`）：`.is-fade-in-and-out` 改读语义令牌 `--frame-fade-duration: 600ms` / `--frame-fade-easing: ease`（motion 块四个叶子，语义基础 31 / 派生 17），`animation-timing-function` 替换无效的 `transition-timing-function`，reduced motion 下 `animation: none`；reflux 渲染器包已本地构建安装（`versions.json` rev `24dda47`，trait.css sha256 与 fluxen assets 一致）
- [x] reflux 设置面：`www/static/reflux.js` `TOKENS`、`examples/{zh,en}/demo_settings.py` 的 `TOKENS`/`MOTION`/`LABELS`/`CORE` 加 `frame-fade-duration`（duration）与 `frame-fade-easing`（easing），动效组标题与说明同步；`tests/test_settings.py` 加校验用例；`tools/gate_settings.py` 真 Chromium 14/14（controls=32 expected=32，原有检查全绿）；`docs/DESIGN.md`/`HANDOFF.md` 计数同步
- [x] reSKILL 设置扩展 `src/reskill/extensions/settings/page.py` 同步 31 叶 / 动效组 4 项与中文标签，`tests/test_settings_page.py` 加字段形态用例（28 例通过）

## 快照缓存审计调度（2026-12-19，已落地）

- [x] 比对缓存在后台运行，不阻塞当前请求；当前请求仍返回缓存内容（审计结果只用于告警/停用后续请求，当前响应不等待比对、不替换为重新绘制）：周期循环与 `mod` 命中采样都在独立后台任务中跑 `_audit_key`，`resolve` 命中即返回缓存哈希；新增测试在审计 handler 被事件挂起时并发 `resolve` 仍立即返回旧哈希，释放后审计才记录不一致
- [x] 验证成功后时间因子乘 2（拉长下一次验证间隔），验证失败后时间因子除 2（缩短下一次验证间隔）；验证间隔时间与时间因子正相关（间隔 = 基础间隔 × 时间因子）：`_audit_factors` 按缓存键存因子（初始 1.0，边界 1/1024..1024），`_audit_key` 成功 ×2、失败（不一致/空画/异常）÷2；`audit_interval_for(key) = audit_interval × factor`；后台循环改用 `audit_due()` 按每个键的因子缩放到期时间选条目（新条目 `_wake_audit` 唤醒循环），`audit_once()` 保留强制审计语义；测试钉住 1→2→1→0.5 因子与 10s→20s→10s→5s 间隔，以及到期判断

## xmh 示例动态金额（2026-12-19，已落地）

- [x] company-skills 的 xmh 示例扩展：商品详情金额乘以一个 0 到 1 的随机值，放到 `Signal` 中，用于演示缓存结构之外的动态部分：`detail_price_text` 取列表价，`_random_amount` 解析数字并乘 `random.random()`，`Signal(...).bind(ctx.slot / "xmh" / "price").view(h.text(...))`；`build_detail(..., price_slot=...)` 把价格画成槽绑定 frame（fallback 仍是 payload 列表价），结构帧不变、金额经种子帧更新；`tests/test_xmh_shop.py` 断言结构帧含 `xmh.price` 槽且仍可命中同一缓存 blob

## 片段级缓存（pure island，2026-12-19，已落地）

- [x] `reflux/islands.py`：`@app.island(pure=True|{"mod": N})` 策略（`__reflux_island_pure__`，非法声明即报错）；`fragment_hash(name, props)`（canonical JSON sha256）、`fragment_slot(name, hash)`（`__fragments__.<name>.<hash>`）；`IslandScope` 支持显式 `name`，纯 island 作用域用片段身份；`fragment_draw` 收集当前绘制的片段引用；纯页面 hybrid/static 下 `h.island` 返回槽绑定占位 `frame`，hybrid 实时绘制额外调用组件一次仅取 seeds/views；`render_fragment` 为片段物化展开节点
- [x] `reflux/snapshots.py`：片段独立 `SnapshotCache.fragments` 索引（route `fragment:<name>`，键 hash）、`_fragment_structure`/`_materialize_fragment`/`resolve_fragment`（单操作帧 `[set(slot, node)]`、内容寻址 blob、出生检查、同键单飞）、`_fragment_props`/`_fragment_manifests`、`manifest(path, query)`、`delete_fragment(name, key?)`、`clear()` 同时清片段、片段审计 `_audit_fragment_key` 纳入同一后台循环与自适应因子；`validate_routes` 校验纯 island；`_structure` 返回 `(frame, fragments)`，页面 `_build` 先物化片段再写页面索引
- [x] `reflux/application.py` / `reflux/protocol.py`：`_compose` 用 `fragment_draw` 包裹整次绘制并记录 `device.island_fragments`，修复 `drawing(ctx)` 上下文不带 `match` 导致 `h.island` 看不到纯页面的问题；`boot.snapshot` 加 `manifest`/`fragment`；新增 `MANIFEST_PATH="/_reflux/manifest"`、`FRAGMENT_PATH="/_reflux/fragment"`
- [x] `reflux/server.py`：`GET /_reflux/manifest/<path>[?query]` 返回 `{"fragments": [{slot, island, key, entry}]}`（`public, max-age=30`）；`GET /_reflux/fragment/<name>/<hash>` 302 到内容块（`X-Reflux-Hash`）；非 GET 405、坏 hash/未知片段 404
- [x] `www/static/reflux.js`：hybrid 与 static 传输在页面帧落地后拉 manifest、并行 fetch 片段块并 `push` 到槽；hybrid 导航用 generation 丢弃迟到片段
- [x] 测试与门：新增 `tests/test_fragments.py` 16 例（声明/策略、占位与片段分离、跨页复用、不同 props、页面哈希不随片段变化、删片段重新物化、dynamic/非纯页面内联、hybrid 种子、HTTP 入口、片段审计、static）；`tools/gate_snapshot.py` 13/13 真 Chromium（hybrid 片段随首帧/导航加载、static 片段加载）；全量 683 例通过、`gen_sdk.py --check` 同步
- [x] 文档：`docs/adr/0012-fragment-level-cache.md` 改 Accepted 并记录落地实现、剩余开放问题；`docs/DESIGN.md` 加片段缓存/片段 HTTP/审计/失效/验证同步；`README.md`、`README.zh-CN.md`、`llms.txt`、`llms.zh-CN.md` 同步 pure island 片段说明

## 缓存摘要改为 128 位 base64url（2026-12-20，已落地）

- [x] `reflux/protocol.py`：新增 `content_digest(data)`（sha256 截断到 16 字节，urlsafe base64 去 padding，22 字符）与边界解析 `parse_digest(segment)`；`DIGEST_CHARS = 22`。`frame_hash`、页面半段、片段 blob/身份、审计与 `application._draw` 的 hello 承诺比对统一走这一个生产者，不再各自 `hashlib.sha256(...).hexdigest()`
- [x] 校验按「构造保证的性质不验证」收拢：删掉 `server.py` 的 `SNAPSHOT_HASH` 正则、`LocalBlobStore._path` 与 `S3BlobStore._check` 的形状检查；只在 HTTP 边界用 `parse_digest` 解析一次请求路径里的 token（22 字符 base64url），内部生成值不重复校验；`www/static/reflux.js` 的三处 URL 提取改为 `[A-Za-z0-9_-]{22}`
- [x] 测试与文档：`tests/test_snapshots.py`、`test_fragments.py`、`test_s3_cache.py`、`test_auth.py` 改用 `content_digest` 与 22 字符字面量，并加边界解析断言；`docs/DESIGN.md`、`README{,.zh-CN}.md`、`llms{,.zh-CN}.txt`、ADR 0012 与 openalex docstring 的缓存哈希说明同步（`versions.json` 的资产 sha256 不变）

## 存储后端换成 okm-py（2026-12-20，已落地）

- [x] `reflux/stores.py`：删 `FjallStore`/`pyfjall`，加 `OkmStore`，后端名 `"okm"`：`make_store("okm", {"path": …, "engine": "fjall"|"redb", "name": "reflux"})`；内嵌 okm CollectionSchema（`key_len` 16 = 两个 u64，取 `sha256("user\\0key")` 前 16 字节；cold 字段 `value` 存 JSON 串），ns=1，构造后 `ensure_layout()`；okm-py 只在打开后端时 import（缺包时报 `okm-py`，不影响库导入）
- [x] `pyproject.toml`：删 `fjall` extra（okm-py 只在 GitHub release 发轮子、不在包索引，装法写在注释与 `OkmStore` 的报错里）；`requires-python` 回到 `>=3.11`（3.12 的唯一原因是 pyfjall 的 floor）；`uv lock` 去掉 pyfjall；README 依赖要求同步
- [x] 测试：`tests/test_stores.py` 的 pyfjall 替身换成 `okm` 假模块（`Schema`/`Store`/`Collection`），覆盖 fjall/redb 选择、16 字节 key 派生与 document 只含 value、JSON 往返、signal 走通、缺包提示、未知后端名列表
- [x] 实测（Python 3.14.10、同机、10k 次中位数、值 `{"n":42,"label":"counter"}`，含 `json.dumps`/`loads`）：pyfjall fjall save 5.48 / load 4.65 µs；okm-py fjall（OkmStore，已改用 okm-py 的单字段动词 `put_value`/`fetch_value` 与 core 无面 replace 跳过旧行）11.15 / 5.60 µs；okm-py redb（OkmStore）244.4 / 2.18 µs（每次 put 一个 redb 写事务提交）。第一版把 key 字段 k0/k1 也写进 document，merge 走 dynamic segment + 字段名词汇表（save 16.80 / load 8.64）；只写 `{"value": …}` 后 10.90 / 6.03；再换 okm-py one-field verbs（ADR-0090）后 load 5.60、save 在 json+key 哈希噪声内。绑定地板（20k 次）：ephemeral `put_value`/`fetch_value` 2.78 / 0.94 对 `put` merge / `fetch` 3.25 / 1.27；fjall 5.56 / 1.58 对 6.04 / 2.98。okm-py 已用 core 为表声明编译的 EntryLayout；`TablePlan` 只在 `open()` 编译、不进 put/fetch 热路；旧行读/merge/扫面/dynamic 读都在一次 pyo3 调用的 Rust 内，跨界的是 document 对象；原生 dynamic 段可省 json.dumps/loads，但 okm `Variant` 拒 >u64/i64 整数（负数已在 okm 修复），当时仍存 JSON 串（2026-12-21 起改用动态段，见下）
- [x] 文档：`README{,.zh-CN}.md`、`docs/DESIGN.md`、`llms{,.zh-CN}.txt`、`reflux/application.py` 的示例注释同步

## 命中路径不探测 blob 存在；CDN 只用回源（2026-12-20，已落地）

- [x] `reflux/snapshots.py`：`resolve`、`_materialize_fragment`、`resolve_fragment` 查索引命中后不再调用 `blobs.exists`；索引条目就是「blob 存在」的权威记录，缺失由实际下载（`/cache` 的 `get` 或 CDN 回源）回答 404；`BlobStore` 接口及各实现的 `exists` 删除（本地/内存/`S3BlobStore`），写侧 `put_if_absent` 仍保留幂等去重（本地 `is_file`、S3 `_present` 仅在写路径）
- [x] `extensions/s3_cache/extension.py` 文档明确 CDN 是回源（origin-pull）缓存、对象存储是唯一后端，源站不推送/预热；`S3BlobStore.exists` 改私有 `_present`（只用于上传去重）
- [x] 测试：`tests/test_snapshots.py` 新增「索引有效时本地 blob 被删：帧入口仍 302、跟随下载 404、页面不重新物化」；`tests/test_fragments.py` 新增片段索引同样不探测；去掉对 `exists` 的断言；全量 687 例通过、`gen_sdk.py --check` 通过
- [x] 文档：新增 `docs/adr/0013-cdn-origin-pull-and-no-blob-probes.md`（回源 CDN 必须与 S3/本地存储一起用、拒绝推送/预热与读路径存在性探测）；`docs/DESIGN.md`、`docs/ideas/static-materializer.md`、`README.md`、`README.zh-CN.md` 同步去掉旧 `exists`/预热表述

## 存储改用 okm 动态段（2026-12-21，已落地）

- [x] `reflux/stores.py`：`OkmStore` 的 schema 去掉声明的 cold `value` 字段（只剩两个 u64 key 字段），值改存动态段：document 仍是 `{"value": …}`，走 okm-py 的 `put(..., replace=True)` / `fetch`，`json.dumps`/`loads` 去掉；值须落在 okm 的 JSON 值模型里（null/bool/`u64` 或 `i64` 范围的 int/float/str/list/dict），拒绝时 `save` 把 okm-py 的 TypeError 包成点名 (user, key) 的消息。okm 侧 ADR-0092 撤销了为旧声明字段形状加的「无面 replace 跳过旧行」
- [x] 测试：`tests/test_stores.py` 的 `FakeCollection.put` 带 `replace`，断言 document["value"] 是结构化值、schema `cold_fields` 为空、不可存的值报错；全量 688 例通过。真实 okm-py（按改动后的 core 重建 okm-0.3.0 轮子）在 fjall 与 redb 上跑通嵌套 dict/list/bool/null/float/负数/顶层标量往返、覆盖写、关闭重开持久、2^100 与 set 的拒绝
- [x] 实测（同机、Python 3.14.10、10k 次中位数、值 `{"n":42,"label":"counter"}`，含全部换算、不含 JSON 编解码）：fjall save 7.72 / load 4.74 µs（旧 JSON 串 + `put_value`：11.15 / 5.60）；redb save 230.05 / load 3.80 µs（旧 244.4 / 2.18——动态段要读两个槽并解码嵌套 map，load 略慢，换来结构化存储）

## op 级模板与帧级 `stamp` 动作（fluxen acc v3→v4，2026-12-21，已落地）

- [x] 渲染器跟到 fluxen `77033f6`（v0.7.5，acc v4）：`Content::Stamp(StampOp{name, data})`——`data` 走 `one_or_many`（一份参数 map → 一条动作，数组 → 一批 splice 进动作列表）；`tmpl` 的 body 带 `action` 注册进按连接的 op 表（洞 ↔ params 一对一，洞作空串时 body 须解析成一条动作），带 `type` 仍是节点表；`stamp` 的批在 acc 里编成一个 struct array（`acc::Records`：字段名一次 + 每行一个值列表，行与行字段不一致编码与入站都拒收）；动作 kind 3 → 4 位、版本字节 `0x02` → `0x03` → `0x04`
- [x] `reflux/wire.py`：新增 `stamp(name, data)`；`ACTIONS` 与动作表加 `stamp`；`sdks/rust/src/wire.rs` 同步 `stamp`；`reflux/ingest.py`：`stamp` 进字段集与必填键，校验名字、参数 map 或 map 数组、批内行同字段；`reflux/acc.py` `VERSION = 4`
- [x] `bindings/acc-py/Cargo.lock` 刷到 fluxen `77033f6`，`tools/build_acc.py` 重建 `reflux/_acc.so`（1 890 088 B）；DevTools golden 与版本字节同步在 fluxen 侧
- [x] 测试：`test_wire.py` 的 `stamp` 形状与拒收；`test_ingest.py` 的 op 模板注册 + 单/批 `stamp` 合法帧与拒收（含参差批）；`test_acc.py` golden 加 `stamp` 动作（批次字段名只出现一次、参差批编码拒收、版本 4）；`test_snapshots.py`、`test_openalex_extension.py` 的 `blob[0]` 改 4；全量 691 例通过
- [x] 文档：`README{,.zh-CN}.md` 动作表加 `stamp`、`tmpl` 行改两态；`docs/DESIGN.md` 动作表、词表、M1.4/M1.5 计数同步；`docs/HANDOFF.md` 同步

## upload 直传对象存储：`reflux.upload_sign` 与 `s3_upload` 扩展（2026-12-21，已落地）

- [x] 框架：`reflux/protocol.py` 新增 `UPLOAD_SIGN_PATH = "/_reflux/upload/sign"`；`reflux/hooks.py` 新增 `UploadSign` 点（`uniq`、`mode="read"`，`handler(request, payload) -> JSON | Response`）；`reflux/server.py` 新增 `SIGN` 哨兵与签名端点（JSON 对象解析、400/405/500/`Response` 与 `(status, body)` 透传、`X-Reflux-Token` 解析 `request.user`）；`reflux/application.py` 新增 `_adopt_upload_sign`、`on_add("reflux.upload_sign")`、`boot()` 的 `upload` 三态（`url`/`sign`/`null`）与两种模式互斥报错；顺带修 `Request.query` 的转换（原 `list(values)` 把多字符值拆成字符列表，改 `parse_qs`，route/upload/sign 三处统一）
- [x] 页面 runtime：`www/static/reflux.js` 新增 `signedUploadAdapter(signUrl)`（POST 签名 JSON 带 token/abort → 按 `{url, method?, headers?, credentials?, key?}` XHR PUT/POST 原始字节 → 2xx 后 `key` 存在 resolve `{key}`，否则 resolve 响应体）与 `bootOptions()` 的 `upload.sign` 分支；multipart 适配器不变
- [x] 扩展 `extensions/s3_upload/{ext.toml,extension.py}`：boto3 实现 `reflux.upload_sign`；配置 `bucket` 必填、`prefix`/`region`/`endpoint_url`/`path_style`/`expires=600`/`require_user=true`；key 服务端生成 `<prefix><uuid4hex>-<安全化 basename>`；`generate_presigned_url("put_object", Params={Bucket, Key, ContentType}, ExpiresIn)`；返回 `{url, method:"PUT", headers:{"Content-Type": ...}, key}`；缺 boto3 提示 `reflux[s3]`
- [x] 测试：`tests/test_upload.py` 加签名接缝/boot 三态/互斥/端点形状/透传/500/token；新增 `tests/test_s3_upload.py`（假 boto3 测加载、签名答案、key 形状、兼容参数、payload 校验、配置拒绝、互斥）；`tests/test_devices_and_mounts.py` 加 `Request.query` 长/重复值；离线 708 例通过、`gen_sdk.py --check` 通过；`tools/gate_upload.py` 真 Chromium 7 → 11 条（直传签名/PUT、direct record value、签名拒绝、console error）全绿
- [x] 文档：新增 `docs/adr/0014-upload-can-be-direct-to-object-storage.md`；扩展用法文档 `extensions/s3_upload/README.md`；ADR 0011 的 boot 描述改三态并指向 0014；`docs/DESIGN.md` 上传节改两模式；`README{,.zh-CN}.md`、`llms{,.zh-CN}.txt` 同步（含直传配置示例与 gate 注释）；`pyproject.toml` 的 `s3` extra 注释更新

## acc 独立成仓，下游切到 git 依赖（acc v0.3.0，wire v5，2026-12-21，已落地）

- [x] fluxen `8c8cdda`：仓内 `crates/acc` 和 `accrete_macro` 的 `AccWire` 删除，`acc`/`acc_derive` 改钉 `github.com/orbsh/acc`（v0.3.0，`VERSION` 4 → 5）；devtools/decoder 改依赖 acc git 仓并重建 `acc_decoder.wasm`（141 500 B），golden/版本字节 `0x04` → `0x05`
- [x] reflux：`bindings/acc-py` 的 `acc` 改钉 `github.com/orbsh/acc`（`accrete`/`content` 仍钉 fluxen main `8c8cdda`）；`reflux/acc.py` `VERSION = 5`；`tests/test_acc.py` golden 与空帧/上行字节、`test_snapshots.py`、`test_openalex_extension.py` 的版本字节改 5；`tools/build_acc.py` 重建 `reflux/_acc.so`（1 894 488 B）；全量 708 例通过、`gen_sdk.py --check` 通过
- [x] 测试：`python3 -m unittest discover -s tests -t .` 708 例通过（`ResourceWarning` 来自测试内 sqlite/tempfile，非失败）

## acc v0.4.0 / wire v6（schema tag 0 + 紧凑 schema 语法，2026-12-21，已落地）

- [x] acc `2ff7062`（v0.4.0，ADR-0006）：值 tag 空间以 `TAG_SCHEMA = 0` 开头，schema 改紧凑语法，通用值 tag 顺移一位（null 1 … `TAG_MAP_VOCAB` 11），通用值解码拒绝 tag 0
- [x] fluxen `118e55c`（v0.7.7）：`acc`/`acc_derive` 更新到 v0.4.0；`acc::VERSION` 5 → 6，`extensions/devtools` 版本字节/golden 随 tag 顺移更新，`acc_decoder.wasm` 重建（141 636 B）
- [x] reflux：`reflux/acc.py` `VERSION = 6`；`tests/test_acc.py` golden、空帧、上行字节与 `test_snapshots.py`、`test_openalex_extension.py` 的版本字节改 6；`reflux/_acc.so` 重建（1 894 848 B）；全量 708 例通过、`gen_sdk.py --check` 通过

## acc v0.5.0 / wire v7（schema 词表引用，2026-12-21，已落地）

- [x] acc `862423a`（v0.5.0，ADR-0007）：schema kind 10 引用调用方拥有的 schema 词表；`SchemaVocab`/`SchemaVocabs` 独立注册表；根内联、嵌套复合节点 2 字节引用；`VERSION` 6 → 7
- [x] fluxen `00ffc08`（v0.7.8）：`acc`/`acc_derive` 更新到 v0.5.0，`acc::VERSION` 6 → 7，devtools 版本字节/golden 更新，`acc_decoder.wasm` 重建
- [x] reflux：`reflux/acc.py` `VERSION = 7`；`tests/test_acc.py` golden/空帧/上行/错误字节与 `test_snapshots.py`、`test_openalex_extension.py` 版本字节改 7；`reflux/_acc.so` 重建（1 896 048 B）；全量 708 例通过、`gen_sdk.py --check` 通过

## acc v0.6.0 / wire v8（透明 bytes、保序 map、带外 schema 行，2026-12-21，已落地）

- [x] acc `ec7836e`（v0.6.0，ADR-0008）：`Spec::Bytes`、`serde_json` `preserve_order` 保序 map、`encode_with_spec`/`decode_with_spec`；`VERSION` 7 → 8
- [x] fluxen `8a7a9f1`（v0.7.9）：`acc`/`acc_derive` 更新到 v0.6.0，版本字节/golden/devtools wasm 更新
- [x] reflux：`reflux/acc.py` `VERSION = 8`；golden 用 fluxen `stage toacc` 重新生成（map 顺序随保序变化）；`test_acc.py`/`test_snapshots.py`/`test_openalex_extension.py` 版本字节与 golden 改 8；`_acc.so` 重建（1 916 400 B）；全量 708 例通过、`gen_sdk.py --check` 通过

## fluxen v0.7.10 — input children 与锚定浮层表面（2026-12-21，已落地）

- [x] 渲染器 `5535117`（v0.7.10）：`Input.children`（ADR 0082，字段盒内内联内容）、`Picker.children` 死字段删除、`.popup > .body` 自绘表面/圆角/阴影并 `max-height: 100%` + `overflow: auto` + `overscroll-behavior: contain`
- [x] reflux 同步：`profile.json` 给 `input` 打开 `children` 能力（`$comment` 同步说明；`picker` 仍 `false`，该字段已不存在）；`schema/accrete.schema.json` 重生成（仅 `Input +children`、`Picker -children`）→ `gen_sdk.py`：`builders.input(children=...)`、`types.Input.children`、`sdks/rust/src/types.rs` 签名尾部新增 `children: Option<&[Value]>`（`sdks/rust/src/bin/frames.rs` 5 处既有 `input()` 调用补 `None`）；新增 `tests/test_sdk_generated.py::test_input_takes_inline_children_inside_its_box`（缺省无键、形状原样、非法子节点被 pydantic 拒、picker 拒 `children`），`test_the_regression_the_codegen_had` 的 picker 样例不再带 `children`
- [x] fluxen `f51bff5`：`stage schema` 导出自己按升序排对象键——acc 的 `serde_json/preserve_order` 经 feature 统一影响全局 `Map`，不排序会让快照 diff 翻转所有字段顺序；新增 `stage::schema::tests::every_object_in_the_export_has_sorted_keys`
- [x] 验证：`python3 -m unittest discover -s tests -t .` 709 例通过；`tests.test_page` 13/13；`gate_t10` 9/9；`gate_demo` 19/19；`gate_settings` 14/14；`gate_t0` 7/7；`gen_sdk.py --check` 同步；`sdks/rust` `cargo check` 通过

## acc v0.10.3 / wire v10 + fluxen v0.7.11（2026-12-22，已落地）

- [x] acc `416997e`（v0.10.3，wire 10）：`AccTyped` 文档级 fixed/compact 预设、compact 成为默认 profile、`AccWire` 声明层不变
- [x] fluxen `8469149`（v0.7.11）：`acc`/`acc_derive` 更新到 v0.10.3；`decode_auto` 先按 `acc::VERSION`（`0x0a` 也是换行）尝试 acc 再回退 JSON；devtools 版本字节/golden/`acc_decoder.wasm` 重建（144 169 B）；全 workspace 测试通过
- [x] reflux：`bindings/acc-py` 的 `acc` 钉 `416997e`（0.10.3）、`accrete`/`content` 钉 fluxen `8469149`（0.7.11）；`reflux/acc.py` `VERSION = 10`，`looks_like_acc` 处理 `0x0a` 与 JSON 换行歧义；golden/版本字节更新；`reflux/_acc.so` 重建（1 937 928 B）；本地 vendor 更新到 fluxen `8469149`（3,285,257 B）；全量 709 例通过、`test_page` 13/13、`gate_t10` 9/9；`gen_sdk.py --check` 因 uvx 环境 `pydantic_core` 导入错误未能执行（schema/profile 未变）

## 缓存键声明式 query（ADR 0015 决定 1，2026-12-22，已落地）

- [x] `reflux/snapshots.py`：`_normalize_pure` 接受 `query` 为 bool 或参数名列表（非空字符串、不可重复、空列表等同 `False`、名字排序存储），`pure_policy` 文档同步；`query_key(query, names=None)` 只取声明名；`SnapshotCache._key` 按策略派生键（`False` → `None`，`True` → 整串 query，名字元组 → 声明名）；`delete(path, query?)` 走同一 `_key`，多带未声明参数仍命中同一条目
- [x] 测试：`tests/test_snapshots.py` 新增 3 例（策略校验与坏 query 拒绝、`query_key(names=…)`、集成：未声明 utm 不产生新键、handler 仍读完整 query、无声明参数成独立键、delete 按声明名匹配）；全量 712 例通过
- [x] 验证：`tools/gate_snapshot.py` 13/13 通过；`tools/gen_sdk.py --check` 因 uvx 环境 `pydantic_core` ImportError 未执行成功（schema/profile 未变）
- [x] 文档：`docs/DESIGN.md` 声明段、`docs/ideas/static-materializer.md`、`README{,.zh-CN}.md`、`llms{,.zh-CN}.txt` 同步；ADR 0015 状态改为 Accepted（决定 1 已落地，2–6 待落）

## stamp 自带行 schema / wire v11（fluxen ADR 0083，2026-12-22，已落地）

- [x] acc `f2d4d11`（v0.11.0，wire 11）：`VERSION` 10 → 11；值模型不变，版本字节为 fluxen stamp schema 改动让路
- [x] fluxen `913900b`：`StampOp` 可带显式 `schema`、缺省从首行推断并在线上编码为 `TypedRecords`；`op_tmpl` 注册不校验；`acc_decoder.wasm` 与 devtools golden 更新；`cargo test --workspace --offline` 全通过
- [x] reflux：`bindings/acc-py` 的 `acc` 钉 `f2d4d11`（0.11.0）、`accrete`/`content` 钉 fluxen `913900b`；`reflux/acc.py` `VERSION = 11`；`wire.stamp(..., schema=...)` 透传描述符，`ingest` 接受 `schema`；golden/版本字节更新；`reflux/_acc.so` 重建（2 094 760 B）；本地 vendor 更新到 fluxen `913900b`（3,333,455 B）；全量 713 例通过

## 宿主样式表接缝（ADR 0017，2026-12-23，已落地）

- [x] `reflux/protocol.py`：`APP_CSS_PATH = "/_reflux/app.css"`（框架路径，导出进 `__all__`）
- [x] `reflux/application.py`：`App(stylesheet=…)`（`create_app(**settings)` 透传）——文件路径，构造时 `resolve()`；`make_server` 对不存在的文件抛 `FileNotFoundError`（与目录挂载同一条启动检查）
- [x] `reflux/server.py`：`/_reflux/app.css` 按 `text/css` 发文件（未声明 404、非 GET/HEAD 405）；`_serve_index` 在伺服 `index.html` 时（根路径与深链回落同一条路）于 `</head>` 前插 `<link rel="stylesheet" href="/_reflux/app.css">`，排在 `trait.css`/`reflux.css` 之后；目录挂载自己的 `index.html` 不注入
- [x] 测试：`tests/test_page.py::TestAppStylesheet` 5 例（链接在 trait.css 之后、根路径与深链、`text/css` 原样伺服、链接只一处、缺失文件启动拒、未声明无链接且 404）
- [x] 下游：reSKILL `RefluxConfig.stylesheet`（`[reflux] stylesheet`）→ `build_app` 透传；company-skills `overlay.css` + `config.toml` 声明 + `tests/test_overlay.py` 3 例
- [x] 文档：新增 `docs/adr/0017-host-stylesheet.md`；`docs/DESIGN.md`「资产与加载」与「样式」的开放问题改终态、HTTP 侧加「应用样式表」小节；`README{,.zh-CN}.md` 同步

## 渲染器 v0.7.13（custom.css 退场；socket 归宿主）— 2026-12-23

- [x] `tools/vendor.py`：`CORE = ("assets/trait.css",)`，`assets/overlay.css` 与旧名 `assets/custom.css` 进 `NOT_OURS`（fluxen 自己的页面样式表，reflux 用自己的 `reflux.css` + `App(stylesheet=…)`）；`unpack` 清理不在 `versions.json` 里的旧文件，旧 `custom.css` 被删掉；`fetch --tag v0.7.13` 装到 `rev 16700b3`（`ui_leptos-521561774acb4afd.js` 69 424 B、`ui_leptos-521561774acb4afd_bg.wasm` 3 119 953 B、`trait.css` 99 887 B，共 3 289 264 B）
- [x] `www/static/reflux.js`：fluxen v0.7.13 删除了内置 transport 与 `hooks.open`，`mount()` 只收 `{codec, config, hooks, transport}`；`bootOptions()` 改为组装 `{codec, hooks:{upload?}, transport}`，dynamic 模式新增 `socketTransport()`（宿主自己的 WebSocket、重连带退避、每次 open 经 `ui.send` 发 `reflux:hello`，`attach(ui)` 补说未说的 hello）；hybrid/static 的 `snapshotTransport`/`staticTransport` 形状不变；`BOOT` 只剩 `codec`/`path`，`hooks.open` 删除
- [x] `tools/gate_ingest.py`：开着合法 JSON 帧的 gate 忘了在 URL 上写 `?codec=json`（服务端默认 `acc`），一字修掉
- [x] 文档：`docs/DESIGN.md` 快照缓存「客户端」条与 `www/index.html` 注释改到新形状；README 双语 vendor 安装文件数改为三个（JS glues、wasm、`trait.css`）
- [x] 验证：离线 718 例通过；`tools/gate*.py` 全部 17 个 gate 通过（t0/t2/t3/t4/t6/t7/t8/t9/t10、interval、tree、demo、chat、ingest、upload、snapshot、settings——新 vendored bundle 的挂载、握手、深链、上传、快照混合模式与 interval/tree 都正常）

## 渲染器 v0.7.14（日期时间 picker；入口页自装 transport）— 2026-12-23

- [x] `tools/vendor.py fetch --tag v0.7.14` 装到 `rev c102a1c`（CI 构建字节）：`ui_leptos-67600744c3f27ea1.js` 70 362 B、`ui_leptos-67600744c3f27ea1_bg.wasm` 3 227 151 B、`trait.css` 103 950 B，共 3 401 463 B；vendor 树只留这三件（旧哈希对已清）
- [x] schema 同步：`sync_schema.py --write` 接受 fluxen v0.7.14 的导出（sha256 `5c49e271…`，72 296 B，新增 `DateTimeLang` / `DateTimePrecision` 两个 `$defs` 与 `PickerStated5`），`gen_sdk.py` 重生成 `reflux/sdk/types.py`（周知新 picker kind，`builders.py` 不变），`schema/README.md` 更新快照信息
- [x] 验证：`gen_sdk.py --check` 同步；离线 718 例通过；`tests.test_page` 18/18；17 个 gate 全部 exit 0（t0/t2/t3/t4/t6/t7/t8/t9/t10、interval、tree、demo、chat、ingest、upload、snapshot、settings）

## 渲染器 v0.8.2（输入框带洞模板；英文日期标题适配）— 2026-12-23

- [x] `tools/vendor.py fetch --tag v0.8.2` 装到 `rev c630818`（CI 构建字节）：`ui_leptos-ad5629cfef1a8f9f.js` 70 768 B、`ui_leptos-ad5629cfef1a8f9f_bg.wasm` 3 239 112 B、`trait.css` 110 592 B，共 3 420 472 B；vendor 树只留这三件（旧哈希对已清）
- [x] schema 同步：`sync_schema.py --write` 接受 fluxen v0.8.2 的导出（sha256 `22937435…`，72 809 B，`TextAttr` 新增 `tail`，`Input.children` 说明改为带洞模板），`gen_sdk.py` 重生成 `reflux/sdk/types.py`、`builders.py` 与 `sdks/rust/src/types.rs`（`text()` 新增 `tail` 参数），`gen_sdk.py --check` 同步；`schema/README.md` 更新快照信息
- [x] 验证：`python3 -m unittest discover -s tests -t .` 718 例通过；`tools/gate_*.py` 17 个 gate 全部 exit 0（chat/demo/ingest/interval/settings/snapshot/t0/t10/t2/t3/t4/t6/t7/t8/t9/tree/upload）

## 渲染器 v0.8.3（锚定菜单不再重绘触发器；复合输入框按钮进盒）— 2026-12-23

- [x] `tools/vendor.py fetch --tag v0.8.3` 装到 `rev ff1a62e`（CI 构建字节）：`ui_leptos-bb093117e71da432.js` 70 768 B、`ui_leptos-bb093117e71da432_bg.wasm` 3 223 091 B、`trait.css` 110 592 B，共 3 404 451 B；vendor 树只留这三件
- [x] schema：`sync_schema.py` 报告 in sync（sha256 `22937435…`，72 809 B，无变化；本次发布只有 panel 修复、24 示例与 loom 文档）
- [x] 验证：`python3 -m unittest discover -s tests -t .` 718 例通过；`tools/gate_*.py` 17 个 gate 全部 exit 0（chat/demo/ingest/interval/settings/snapshot/t0/t10/t2/t3/t4/t6/t7/t8/t9/tree/upload）

## Enter 两侧和弦旋钮（Input.newline / LoomAttr.enter_modifier）— 2026-12-23

- [x] fluxen `a2a2ab4` 让同一 Enter 键在两侧各有一个修饰键旋钮：`Input.newline: ctrl | alt | shift` 是多行字段的换行和弦（字段先消费并原地插入 `\n`，不到达 loom；Chromium 的 Ctrl/Alt+Enter 没有原生换行，渲染器用 `setRangeText` 插入并派发 `input`）；`LoomAttr.enter_modifier: ctrl | alt | shift` 是 loom `enter` 触发器的提交和弦（缺省普通 Enter；设置后普通 Enter 不到达该 loom）。输入框先查自己的 `newline`，两侧同和弦时字段换行优先（如 `enter_modifier: ctrl` 得到 Ctrl+Enter 提交 / 普通 Enter 换行；`newline: ctrl` 配默认 loom 得到 Enter 提交 / Ctrl+Enter 换行）；其余落入浏览器默认——多行 textarea 换行，无兜底规则。`sync_schema.py --write` 接受新导出（sha256 `1b1539da…`，74 240 B，58 个 `$defs`），`gen_sdk.py` 重生成 `types.py` / `builders.py` / `sdks/rust/src/types.rs`，`gen_sdk.py --check` 同步；`bindings/acc-py` 重绑 fluxen 并重建 `_acc.so`；vendor 重建到 `a2a2ab4`；fluxen `cargo test --workspace` 通过

## 渲染器 v0.8.8（class 三段区域；trait.css / component.css 两表）— 2026-12-24

- [x] fluxen `ac83efa`（tag `v0.8.8`）落地 ADR 0093：组件根 class 串改为 `--<wire>-- 组件词 _ trait __ 外部类`，组件专属规则从 `trait.css` 拆到新表 `component.css`（`scripts/ui_dist.py` 的发布清单多出 `assets/component.css`；无 wire/schema 变化）
- [x] `tools/vendor.py`：`CORE = ("assets/trait.css", "assets/component.css")`（fetch/unpack/install/tarball 共用）；`www/index.html` 在 trait.css 与 reflux.css 之间链入 component.css；README 双语更新（四个文件、应用样式表位置）；`tests/test_page.py` 新增两表顺序断言
- [x] 本仓代码对旧类名（`cols` / `is-pill` / `is-checkbox` / `is-slider` / `is-live` / `rough-host` / `stepper` 等）零引用；gate 选择器（`.tiles`、`.tiles-row`、`.tiles-hcell`、`.picker.interval`、`.picker .selected`）在新词表下仍命中
- [x] 渲染器包重装：`python3 tools/vendor.py install --dist ../fluxen/crates/ui_leptos/dist --rev ac83efa`；`versions.json` 记四个文件（js / wasm / trait.css / component.css）
- [x] `tools/gate_settings.py` 的折叠 picker 选择器改用 `folded` 状态 token（`.picker.folded`）：新词表下每种 picker 根都带 `picker` 基础类，按 `.picker` 的下标计数会落到颜色字段上
- [x] 验证：`python3 tools/gen_sdk.py --check` 通过；`python3 -m unittest discover -s tests -t .` 720 例通过；`tools/gate_*.py` 17 个 gate 全部 exit 0（chat/demo/ingest/interval/settings/snapshot/t0/t10/t2/t3/t4/t6/t7/t8/t9/tree/upload）

## 开放问题（待方案/实现）

- [ ] 缓存键准入的其余部分：未准入不物化、物化预算、失败键负缓存、`birth_check` 开关、共享 `RouteIndex` — ADR 0015（决定 2–6），尚未落地

（多层级片段依赖、片段内动态值声明等后续问题记在 ADR 0012「仍开放的问题」）

## 渲染器样式表改名：trait.css / component.css（fluxen ADR 0095）— 2026-12-24

- [x] fluxen `6231fbf`（ADR 0095）：`assets/core.css` → `assets/trait.css`，`assets/widget.css` → `assets/component.css`；无 wire/schema 变化（`PROTOCOL_VERSION` 仍为 12）
- [x] `tools/vendor.py`：`SHEETS = ("assets/trait.css", "assets/component.css")`（原 `CORE`）；`www/index.html` 链接改为 `/static/vendor/fluxen/assets/trait.css` → `component.css` → `reflux.css`；README 双语、`tests/test_page.py`、docs 与注释全量替换；渲染器包重装 `install --dist ../fluxen/crates/ui_leptos/dist --rev 6231fbf`
- [x] 同包带入的 fluxen ADR 0094（`Field.valign`、`TilesAttr.rules`、协议 12）一起同步：`tools/sync_schema.py --write`（schema 增 `Field.valign`/`TilesAttr.rules`/`$defs Rule`）→ `tools/gen_sdk.py`（Python/Rust SDK 增 `tiles(..., rules, ...)`）→ `sdks/rust/src/bin/frames.rs` 调用补参数 → `cargo update -p accrete -p content`（acc-py 锁到 6231fbf）+ `tools/build_acc.py` 重建 `reflux/_acc.so`（旧的会按旧比特图编码 tiles，新 wasm 解不出，gate_t3 空页）
- [x] 验证：`python3 tools/gen_sdk.py --check` 通过；`python3 -m unittest discover -s tests -t .` 720 例通过；`tools/gate_*.py` 17 个 gate 全部 exit 0（t3 在重建 `_acc.so` 后通过）


## 渲染器 v0.8.10（表格规则线统一颜色；外框与表头下沿双倍宽）— 2026-12-24

- [x] fluxen `fac745d`（tag `v0.8.10`）：`tiles` 表格规则线统一用 `--tile-rule-color: var(--fg)`，外框与表头叶子层界线用普通线宽的两倍（`--tile-rule-strong`），内部规则保持普通宽度；无 wire/schema 变化
- [x] `tools/vendor.py fetch --tag v0.8.10` 装到 `rev fac745d`：`ui_leptos-e698d1afe584e6e1.js` 71 901 B、`ui_leptos-e698d1afe584e6e1_bg.wasm` 3 370 475 B、`trait.css` 64 741 B、`component.css` 55 748 B，共 3 562 865 B；vendor 树只留这四件
- [x] schema/SDK 无变化：`tools/sync_schema.py` in sync（74 757 B）；`tools/gen_sdk.py --check` 通过；`gate_demo.py` 的边框即时生效检查改为期望外框 `2px`
- [x] 验证：`python3 -m unittest discover -s tests -t .` 721 例通过；`tools/gate_t0.py` 7/7；`tools/gate_demo.py` 21/21

## 渲染器 wall mode（`min_column`）— 2026-12-24

- [x] fluxen `a218d40`（ADR 0096）：`TilesAttr.min_column` 一维卡片墙；协议 12 → 13；`tools/vendor.py install --dist ../fluxen/crates/ui_leptos/dist --rev a218d40` 把本地构建的 release dist 装进 vendor（未打 tag，本地跟随）
- [x] `tools/sync_schema.py --write`：schema 快照更新（`TilesAttr` +`min_column`，75 356 B，sha256 `b0d67ee…`）；`tools/gen_sdk.py` 重生成 Python/Rust SDK（`h.tiles(..., min_column=...)`）
- [x] `bindings/acc-py` 的 `accrete`/`content` 从 fluxen `6231fbf` 刷到 `ec12f49`（含 ADR 0096 的 `TilesAttr.min_column`），`tools/build_acc.py` 重建 `reflux/_acc.so`（2 189 680 B）；`reflux/acc.py` `PROTOCOL_VERSION` 11 → 13；旧 `.so` 编码时丢掉 `min_column`，墙在渲染器里退化成 `flex col` 单列
- [x] `tools/vendor.py install --dist ../fluxen/crates/ui_leptos/dist --rev a218d40` 重装 15:04 的 release dist（`ui_leptos-2d6b39f2476dfe00_bg.wasm`）；此前 14:07 的 dist 早于 `a218d40` 提交
- [x] 验证：`tools/sync_schema.py` in sync、`tools/gen_sdk.py --check` 通过；`test_acc` 新增 wall `min_column` 过编码器测试；全量单测与 `gate_t0` 通过

## 两轴相对位置（ADR 0097）— 2026-12-24

- [x] fluxen `ff85217`（ADR 0097）：`Direction` 替换为两轴 `Spot`（`h: left|center|right`、`v: top|center|bottom`，线上 `{h, v}`）；`FrameAttr.direction` 支持 anchor body 九宫格、`FrameAttr.head_pos` 贴 inline 边框、`PickerAttr.direction` 控制折叠菜单弹出位置（向上 `{h: left, v: top}`，箭头翻转）；协议 13 → 14；DevTools `acc_decoder.wasm` 重建；新增 `33.popup-menu.yaml` 与 `docs/loom.md` 经典案例
- [x] reflux schema/SDK：`tools/sync_schema.py --write`（`Direction` 退场，新增 `Spot`/`SpotH`/`SpotV`；`FrameAttr +head_pos`，`PickerAttr +direction`）；`tools/gen_sdk.py` 重生成 Python/Rust SDK（`h.frame(..., head_pos=...)`、`h.picker(..., direction=...)`）；`tools/vocabulary.py` 处理 JSON-Schema 布尔片段
- [x] `bindings/acc-py` 重建 `reflux/_acc.so`（fluxen `ff85217`）；`reflux/acc.py` `PROTOCOL_VERSION` 13 → 14；`tests/test_acc.py` golden 按 acc::Value 新字段顺序更新
- [x] vendor 安装 `install --dist ../fluxen/crates/ui_leptos/dist --rev ff85217`（`ui_leptos-09c387f30dc78cac.js`、`ui_leptos-09c387f30dc78cac_bg.wasm`、trait.css、component.css）
- [x] 验证：`gen_sdk.py --check`、`build_acc.py --check` 同步；全量 724 例通过；Chromium 探针确认 picker 向上/向下菜单 `position-area` 与箭头、inline `head_pos` 贴在上下边框、anchor `data-pos` 输出；`stage tojson 33.popup-menu.yaml` 通过；fluxen `cargo test --workspace` 通过

## 渲染器 v0.8.12（两轴位置、紧凑输入、生命周期修复）— 2026-12-24

- [x] fluxen `0aeee9f`（tag `v0.8.12`）：`frame`/`picker` 两轴 `Spot`（ADR 0097，协议 14）、输入框模板盒统一 `0.35em` 内距、FoF 图表 Addon 与示例、loom/text/upload 定时器与异步回调在卸载后不再触碰已释放 reactive 信号；`tools/vendor.py fetch --tag v0.8.12` 装到 `rev 0aeee9f`（CI 构建字节）：`ui_leptos-b24509c3c3a70da6.js` 71 399 B、`ui_leptos-b24509c3c3a70da6_bg.wasm` 3 357 313 B、`trait.css` 65 072 B、`component.css` 59 911 B，共 3 553 695 B；vendor 树只留这四件
- [x] schema 无漂移：`tools/sync_schema.py` in sync（sha256 `d8f0d300…`，76 969 B）；`tools/gen_sdk.py --check` 同步
- [x] Rust SDK 示例帧跟新的生成签名对齐（`sdks/rust/src/markers.rs`、`sdks/rust/src/bin/frames.rs` 为 `frame(..., head_pos, ...)` 与 `tiles(..., min_column, ...)` 补 `None`），`tools/gate_t10.py` 9/9 通过（此前自 `e7a03d8` 起编译失败）
- [x] 验证：`tests.test_page` 21 例通过；17 个 gate 全部 exit 0；`python3 -m unittest discover -s tests -t .` 通过

## 视图回调生命周期文档归属 — 2026-12-25

- [x] 新增 `docs/view-lifetime.md`（中文，reflux 文档语言）：island/闭包落点、页面绘制与 hybrid 导航清除、断线/evict 与重启、历史重画的应用责任；reSKILL `docs/wait-ui*.md` 只保留 `SkillCtx` 的等待/超时/`send_ui` 契约，通用落点机制改为链接本文。

## 客户端复制动作 — 2026-12-25

- [x] `www/static/reflux.js` `start(ui)` 安装客户端复制：点击 `.reflux-copy` 取最近 `.reflux-copy-scope` 内的 `.reflux-copy-text`（无则作用域本身），`navigator.clipboard.writeText` 失败/不安全时退回隐藏 textarea + `execCommand`，成功后给触发元素加 `data-copied`（1.2 秒撤掉）。不经过 socket；`docs/DESIGN.md` 客户端 runtime 小节记录该约定。
- [x] `tools/gate_t6.py` 增加复制检查（9 条）：在真实页面点击 `.reflux-copy`，stub clipboard 断言只复制 scoped 文本并带 `data-copied`；`docs/HANDOFF.md` 条数同步。

## 渲染器 v0.8.18（glyph 节点与统一尾标词表）— 2026-12-25

- [x] fluxen `36fcbde`（tag `v0.8.18`，协议 18）：新增 `glyph` 节点（ring/gear/block；参数化 SVG 几何、几何缓存、逐实例渐变 id）；`TextAttr.live`；文字尾标 `block`/`gear`/`ring`，移除 `runner`；`tools/vendor.py build --fluxen ../fluxen` 重装 `rev 36fcbde`（3,780,035 B 四件）。
- [x] `sync_schema.py --write` 同步 schema；`profile/profile.json` 增加 `glyph`，`gen_sdk.py` 重生成 Python/Rust SDK 并补 `h.glyph`；`tests/types_fixture.py` 增加 glyph 节点；`reflux/acc.py` `PROTOCOL_VERSION` 14 → 18；`tools/build_acc.py` 重建 `reflux/_acc.so`（2,177,240 B，基于 fluxen `36fcbde`）。
- [x] Rust SDK 示例帧（`sdks/rust/src/markers.rs`、`sdks/rust/src/bin/frames.rs`）的 `text(...)` 调用补上 `live: None`（生成签名新增第四参）。
- [x] 设置镜像补上 fluxen 的 `fade-in-out-color` 派生项（`examples/zh/demo_settings.py`、`examples/en/demo_settings.py`、`www/static/reflux.js`）；`test_every_token_is_a_setting_or_documented_as_derived` 转绿。
- [x] 验证：`gen_sdk.py --check` 同步；`python3 -m unittest discover -s tests -t .` 724 例通过；`tools/gate_t3.py` 15/15、`tools/gate_t10.py` 9/9 通过；vendor 已装 `36fcbde`。

## 渲染器 v0.9.0（数据路径表达式；`Sink.path` 变 `Sink.merge`）— 2026-12-28

- [x] fluxen `cdc5853`（tag `v0.9.0`，协议 19，ADR 0106）：`Source.path` 改成 JSON 值——数据路径表达式（`$.a.b`、`.'带引号的键'`、数字段数组下标）或 JSON 字面量模板（`{a: "$.b"}`），`Accrete::get_at` / `get_at_value`、`hooks::extract` / `value_of`、`loom.source` 认它；删 `Sink.path`、加 `Sink.merge: bool`（本地半边把载荷对象成员合并进 `vals[dest]` 根，`null` 删成员；只有远端 scope 的 `merge` 加载时拒绝）；`PROTOCOL_VERSION` 18 → 19，DevTools 解码 wasm 重建。
- [x] `tools/vendor.py fetch --tag v0.9.0` 装到 `rev cdc5853`（CI 构建字节）：`ui_leptos-a0d4b58925273a77.js` 74 300 B、`ui_leptos-a0d4b58925273a77_bg.wasm` 3 576 747 B、`trait.css` 67 890 B、`component.css` 68 625 B，共 3 787 562 B；vendor 树只留这四件。
- [x] schema 同步：`sync_schema.py --write` 之后无漂移（sha256 `ad6db0ec…`，83 549 B；`schema/README.md` 记录快照与 `Source.path` / `Sink.merge` 变化）；`gen_sdk.py --check` 同步；`reflux/sdk/types.py` 的 `Sink` 是 `dest/scope/merge`。
- [x] `reflux/acc.py` `PROTOCOL_VERSION` 18 → 19；`tools/build_acc.py` 重建 `reflux/_acc.so`（2 183 616 B，基于 fluxen `cdc5853`）。
- [x] 示例、gate 与文档跟新语法：`examples/{zh,en}/demo_settings.py` 的 `Sink(..., merge=True)`；`tools/gate_t2.py` / `gate_t10.py` 的读路径 `$.data`；`sdks/rust/src/bin/frames.rs` 的 `local_slot("chan", "$.data")`；`docs/DESIGN.md` / `HANDOFF.md` / `connection-and-login.md` 的写法。
- [x] 验证：`python3 -m unittest discover -s tests -t .` 724 例通过；`tools/gate_t3.py` 15/15、`tools/gate_t10.py` 9/9 通过；`sync_schema.py` / `gen_sdk.py --check` 同步；vendor 已装 `cdc5853`。

## 渲染器 v0.9.1（Tab 留在字段；picker 键盘行与输入框自动补全）— 2026-12-28

- [x] fluxen `ae7b6e8`（tag `v0.9.1`，协议 19 不变，ADR 0107，纯客户端）：picker 菜单可键盘操作（根可聚焦、Tab/Shift+Tab 移动 `.active` 行并循环、折叠 picker 首次 Tab 打开、Enter 打开或选择、Escape 关闭、行 `mousedown` 阻止失焦）；文本类输入框消费 Tab（无候选时多行插 `\t`、单行吞掉）；输入框 `children` 模板里的菜单 picker 作为候选列表，Tab/Shift+Tab 移活动行且 DOM 焦点留在输入控件，Enter（有活动行时）或点击接受行可见标签并按普通变更路径写值，接受或键入后清活动行。仅 `crates/ui_core/src/widgets/{autocomplete,input,picker,mod}.rs` 变化；`crates/accrete`、`crates/content` 与 v0.9.0 无差异。
- [x] `tools/vendor.py fetch --tag v0.9.1` 装到 `rev ae7b6e8`（CI 构建字节）：`ui_leptos-20acdc8db9324946.js` 74 732 B、`ui_leptos-20acdc8db9324946_bg.wasm` 3 586 204 B、`trait.css` 67 890 B、`component.css` 68 918 B，共 3 797 744 B；vendor 树只留这四件。
- [x] schema / SDK / acc 编解码不变：`sync_schema` / `gen_sdk --check` 无漂移，`reflux/acc.py` 保持 `PROTOCOL_VERSION = 19`，`reflux/_acc.so` 不重建（`bindings/acc-py/Cargo.lock` 仍锁 `cdc5853`，accrete/content 源码未变）。
- [x] 验证：`python3 -m unittest discover -s tests -t .` 724 例通过；`tools/gate_t0.py` 7/7 通过（served bytes 全部匹配 sha256）；reSKILL `tools/gate_extensions.py` 18/18 通过（Tab/Enter/点击候选、焦点保持、rank/comment 往返、控制台干净）。

## landing 命名遍历 frame head — 2026-12-28

- [x] `_name_landings` 的 dict 与 model 两条 walk 分支都补上 `head` 字段（原只走 `children`），frame head 里的闭包 sink（如锚定弹层的 kebab head loom）能被命名并派发；`tests/test_landings.py::AHeadClosureIsNamed` 覆盖；725 例通过。

## picker 行内控件保留 mousedown 默认 — 2026-12-28

- [x] fluxen `3cfc598`（纯客户端，未切 tag）：picker 行的 `mousedown` 只在非交互落点上 `preventDefault`；落点在 `button`/`a`/`input`/`select`/`textarea`/`[contenteditable='true']` 内部时保留浏览器默认，行模板里的输入框才能被点击聚焦（重命名表单位于 picker 行内，见 reSKILL）。`tools/vendor.py install --dist ../fluxen/crates/ui_leptos/dist --rev 3cfc598` 装入本地 vendor（四件 3,789,734 B）。
- [x] 验证：reflux 725 例通过；reSKILL `tools/gate_extensions.py` 33/33 通过（重命名输入框点击聚焦、输入、Enter 保存）。

## 渲染器 `47d0b1e`（loom 收缩、picker 行态/圆角、text.truncate）— 2026-12-28

- [x] fluxen `47d0b1e`（纯客户端，未切 tag）：`:where(.case)` 加 `min-width: 0`，loom 直接字段 `flex: 1 1 0; width: 0; min-width: 0`，直接按钮 `flex: 0 0 auto`（ADR 0105）；picker hover 洗色、`.active` 类与圆角都落到 `.picker-row` 包装层，默认 active 样式指向 `.picker-row.active`，hover/selected/行子节点圆角走 `--round`（ADR 0107），产品不再清内部 hover 洗色；`.text.truncate` 同时截断外层与 `.text-block` 行盒。`tools/vendor.py build --fluxen ../fluxen` 装入本地 vendor（四件 3,922,776 B）。
- [x] 验证：reflux 725 例通过；reSKILL 264 单测、`gate_extensions.py` 36/36、`gate_thinking.py` 20/20、`gate_settings.py` 6/6 通过；fluxen `cargo test -p ui-core`（含 `picker_rows.rs`）通过。

## 登录模态的显式布尔可见性槽（`AUTH_OPEN_SLOT`）— 2026-12-28

- [x] `reflux.protocol.AUTH_OPEN_SLOT`（`reflux:auth-open`）与 `TOKEN_SLOT` 同属保留槽：fluxen 的 `frame.open` 是布尔读通道（ADR 0089），不能从 `auth` 里的登录面节点存在推导；框架在 `_open_auth` / `_logout` 同时写 `auth` 面与 `auth-open`（`{source:{default:true}}` 节点，fluxen `open_bool` 读为 true），登录成功的同一 `turn` 清空两者并写 `TOKEN_SLOT`。
- [x] 测试 `tests/test_auth.py` 断言拒绝事件/登录分别写/清 `AUTH_OPEN_SLOT`；`docs/connection-and-login.md` 的模态示例改为 `open=ctx.slot(AUTH_OPEN_SLOT)` + 内层 `source=ctx.slot(AUTH_SLOT)`。
- [x] 验证：reflux 725 例单测通过。

## acc v0.11.0 / wire v11（闭集 enum kind，变长 kind 重排）— 2026-12-28

- [x] `bindings/acc-py` 锁跟到 acc `aa1594b`（v0.11.0，wire 11）：`acc` / `acc_derive` 0.10.11 → 0.11.0；fluxen 锁保持在 `cdc5853`（accrete/content 源码未变）。wire 11 重排了 schema 变长 kind（18 vint/19 str/20 bytes/21 list/22 map/23 struct/24 enum/25 variant/26 ref）并加闭集 enum kind；fluxen 帧是无版本字节的 acc variant 帧，reflux 侧无 golden/schema 变化。
- [x] `tools/build_acc.py` 重建 `reflux/_acc.so`；`tests.test_acc` 10 例通过。

## 渲染器 v0.9.6（预置 glyph、打字尾标、tiles 自动滚动）— 2026-12-29

- [x] fluxen `04b77d9`（tag `v0.9.6`，协议 20，ADR 0109/0110）：`glyph` 改为 51 个预置动画 SVG 图标的闭集 `GlyphPreset`，`GlyphAttr` 为 `{class, selector, preset, size}`（生成几何、缓存与渐变 defs id 删除）；`TextAttr.tail` 改为闭集打字尾标；`tiles` 按流向自动滚动，`entry` 把 `attrs.selector` 渲染为 `data-selector`；`stage /send` 走逐 peer codec 广播。
- [x] `tools/vendor.py fetch --tag v0.9.6` 装到 `rev 04b77d9`（CI 构建字节）：`ui_leptos-5ae8bafbe8420990.js` 74,732 B、`ui_leptos-5ae8bafbe8420990_bg.wasm` 3,739,893 B、`trait.css` 67,890 B、`component.css` 88,205 B，共 3,970,720 B；vendor 树只留这四件。
- [x] schema / SDK 已在 `cf0efc1`、`926d099` 跟到 fluxen preset glyphs（含三次预置删除）；`sync_schema` 无漂移，`gen_sdk.py --check` 通过；`reflux/acc.py` 保持 `PROTOCOL_VERSION = 20`；`bindings/acc-py` 版本随本释放升到 0.6.13 后重建 `reflux/_acc.so`（2,221,216 B，`build_acc.py --check` up to date）。
- [x] 验证：reflux `python3 -m unittest discover -s tests -t .` 725 例通过；`tools/gate_t0.py` 7/7（served bytes 全部匹配 `versions.json`）；托管应用 reSKILL `tools/gate_thinking.py` 20/20、`tools/gate_jobs.py` 8/8 通过。

## 协议 43：slot/dest 通道 map（reflux SDK 与 Rust SDK 同步）— 2026-12-30

- [x] schema 同步：`tools/sync_schema.py --write` 接受 fluxen 协议 43 导出（sha256 `1f5087f0…`，84 716 B，75 `$defs`；`SlotMap`/`DestMap` + `SlotBind`/`DestBind`，退役 `Source`/`Sink`/`Open`/`TileViewSource`，新增 `InputAttr`/`OpenAttr`/`UploadAttr` 与 `PickerAttr.prefetch`）；`schema/README.md` 更新快照信息；`sync_schema` 无漂移。
- [x] schema 同步：`tools/sync_schema.py --write` 接受 fluxen 协议 44 导出（sha256 `008fbf01…`，86 670 B，20 个根 arm / 77 `$defs`；新增 `Chips`/`ChipsAttr`，`ChipsAttr.part` 为 -1/0/1，`chips` 在 profile 暴露为 value 显示值）；`schema/README.md` 更新；`gen_sdk.py` 重生成 `reflux/sdk/types.py`/`builders.py` 与 `sdks/rust/src/types.rs` 并 `--check` 通过；`tests/types_fixture.py` 补 `chips` 节点；726 单测通过，`sdks/rust` cargo check 通过。
- [x] Python SDK：`tools/gen_sdk.py` 重生成 `reflux/sdk/types.py`、`builders.py`（`gen_sdk.py --check` 同步）；`reflux/sdk/_parse.py` 把旧 builder 关键字（`source`/`sink`/`options`/`placeholder`/`open` 等）折入 `slot`/`dest` map，去掉旧的 `slot`→`name` 兼容归一（一次性改名）；示例（`examples/{zh,en}/demo/page.py`、`demo_chat.py`）的 `TEXT_VALUE` 改为 `/slot/value/default`；单测 726 例全绿。
- [x] Rust SDK：`tools/gen_rust.py` 重生成 `sdks/rust/src/types.rs`；`Source`/`Sink` 手写模型下沉为 `SlotBind`/`DestBind`（`name` 键，`scope` 只在显式给出时输出），生成的 `let mut slot/dest` 在没有写入时不再带 `mut`；`sdks/rust/src/markers.rs` 与 `src/bin/frames.rs` 按当前生成签名重写；`cargo check --offline` 通过，`gate_t10` 9/9。
- [x] 浏览器门：`tools/vendor.py build --fluxen ../fluxen` 装当前 fluxen 构建（协议 43 wasm/CSS）；`gate_t2` 的 tmpl 模板与 patch 路径改到 `/slot/value/default`；`gate_t3` tiles 默认条目按 fluxen 当前 `cast_list` 语义计入（3 行 = 1 默认条目 + 2 槽行）；`gate_demo` 按新 map 形状读槽名与 payload；fluxen 修 `picker` 卡片锚定到 `.picker-chip`（loom 里 picker 根盒被更高的按钮拉高时，卡片头不再盖住 chip）。
- [x] 验证：`python3 -m unittest discover -s tests -t .` 726 例；`gate_t0` 7/7、`gate_t2` 12/12、`gate_t3` 15/15、`gate_t4` 10/10、`gate_t6` 9/9、`gate_t7` 4/4、`gate_t8` 5/5、`gate_t9` 17/17、`gate_t10` 9/9、`gate_ingest` 12/12、`gate_chat` 12/12、`gate_demo` 21/21、`gate_settings` 14/14、`gate_tree` 8/8、`gate_upload` 11/11、`gate_interval` 18/18。

## 协议 44 下游同步（chips、_acc 绑定、示例与迁移指南）— 2026-12-31

- [x] `bindings/acc-py`：`Cargo.lock` 的 fluxen 锁从 `8b9e135`（协议 43）升到 `9e05b3c`（协议 44，git db 本地 fetch 更新）；`tools/build_acc.py` 重建 `reflux/_acc.so`（2,333,576 B）；`reflux/acc.py` `PROTOCOL_VERSION` 21 → 44；`tests/test_acc.py` 新增 chips 帧经原生 codec 往返用例（11 例通过）。
- [x] Python SDK / 示例：`reflux/sdk/h.py` 补出 `chart` 与 `chips`（`h.chips(value=..., part=...)`）；`examples/{en,zh}/demo_chips.py` 新增 `/chips` 页面并注册进参考应用（`/chips` 路由同步到路由断言）；单测 727 例通过。
- [x] 迁移指南：`docs/MIGRATION.md` 与 `docs/MIGRATION.zh-CN.md`（协议 43/44 的 wire/SDK 变化、`Source`/`Sink` 改为 `from reflux.sdk import ...`、扩展没界面的排查、MVVM API 未变的说明）。

## SDK parse 树遍历迭代化与局部节点校验 — 2026-12-31

- [x] `reflux/sdk/_parse.py`：`_prepare_tree`、`_carries_landing` 改为显式栈迭代（无递归）；新增 `parse_node` 只折叠/校验当前 builder 节点，带闭包落点的结果留在 `_Prepared` dict 子类中并用标志向上传播；`tools/gen_sdk.py` 生成的构造器改调 `parse_node`，手写裸 dict 仍走整树 `parse`（`wire` / `ingest` 边界）。实测 80 层闭包链 `_assemble_node` 调用 3322 → 82（无闭包链为 82），1500 层树 `_prepare_tree` 无递归错误。
- [x] 新增回归测试：builder closure 链单次组装、1500 层树不递归；`python3 tools/gen_sdk.py --check` 同步，reflux 731 例单测通过。

## Builder channel maps: legacy keywords retired — 2026-12-31

- [x] `reflux/sdk/_parse.py` 删除 `Source`/`Sink`、`_assemble_node`/`_prepare_tree` 及旧关键字折叠；builder 直接接收 `slot`/`dest` map（`slot_map`/`dest_map`），`parse` 不再重写树，`parse_node` 只做本地校验与 landing 标志传播；`profile`/生成器（Python + Rust）同步改为直接 slot/dest 参数，`gen_sdk.py --check` 与 `cargo check` 通过。
- [x] reflux、reSKILL、company-skills 的调用点与单测迁移；新增迁移指南 `docs/MIGRATION.md` / `.zh-CN.md`（覆盖外部 skill 的 MVVM/builder 面）。 reflux 730 单测 + 全部 gate（t0/t2/t3/t4/t6/t7/t8/t9/t10/chat/demo/ingest/interval/settings/snapshot/tree/upload）通过；reSKILL 320、company-skills 244 通过。
