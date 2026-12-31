# Reflux — 设计

状态：方向已裁决 · 2026-10-16 · 仓库 `reflux`

Reflux 是**集成 fluxen 的 web 框架**：渲染是 fluxen 的事，reflux 是它外面那一层——页面、路由、设备、线、伺服、SDK、门。分工是 Next 之于 React 的那种。

- **词表的单一来源是 accrete 的类型**：fluxen 的线就是 accrete 的线，`cargo run -q -p stage -- schema` 把它导成 draft 2020-12 的 JSON Schema，各语言 SDK 由它生成，不手写第二份词表。
- **渲染器只有 fluxen 一个**：它的包由维护者构建一次、钉死版本伺服给消费方，消费方零工具链。页面路径、设备、线是 reflux 的事，不进那个包。
- **框架的客户端 runtime 很小**（握手、URL 与标题的镜像），作为独立文件挂在 fluxen 的包旁边——不自己渲染，也不进包。
- **服务端只持有它业务上需要的值**，并在事件边界接收组件随事件送上来的那一份状态。

已裁决退场的形态：把 reflux 做成「一份规格加一套自带词表的 SolidJS 壳」的那一版——自带词表的壳与手写的 `spec/components.json` 一起退场（判据见「Why Not」）。迁移落地前它们仍是现状（T0–T6 的门对着它们跑通），落地后按 `PLAN.md` 的迁移任务逐条换掉。

## 架构总览

Reflux 是三层栈的中间层：reSKILL（agent 应用）→ reflux → fluxen（渲染器）。Fluxen 只负责画；reflux 决定页面、路由、设备、连接和上行落点，把这些决定编码成 fluxen 的动作数组。

三层各做一件事：

- **Producer**：应用自己的 Python（或 Rust）代码，用同一份 `accrete.schema.json` 生成的 SDK 构造节点、槽和帧；两种语言的 SDK 输出逐字节一致。
- **Host**：`reflux/app.py` 持有路由表、slot 注册表、设备表和上行落点表；页面、HTTP 挂载和 WebSocket 都在这一层。
- **Page**：`www/` 里只有很薄的客户端 runtime 和 fluxen 的 wasm；它执行动作、把地址栏与标题镜像到浏览器，不持有业务模型。

服务端 MVVM 的链路是：`Signal` 读的时候订阅，写的时候只通知读过它的 `Computed` / `Effect` / 视图；视图把值写成对某个 slot 的操作，渲染器只重画读这个 slot 的节点，没有虚拟 DOM，也没有树 diff。相等的写不算变化，所以不会产生空帧。`@app.page` 负责路由和组合，页面可以返回一个或多个 island；`@app.island` 把一块视图模型变成可放置、可释放的实例，实例身份由页面路径加业务 key 组成。

持久化是按需的：`.store(key)` 让值活过一次连接；默认后端是 `memory`，`sqlite`、`okm`（okm-py，引擎可选 fjall/redb）、`kv`、`redis` 都是按名字显式挂上的后端，SQLite 不是 reflux 的默认值。`VirtualSignal` 面向由数据库拥有、可能很长的列表：列表按 id 增量下发，读取时才向存储要窗口，不必把整张表复制进一个 `Signal`。

外壳（shell）只在连接建立时画一次；页面切换只替换 `routes` 槽，地址栏和历史由客户端 runtime 跟随。一个浏览器标签页是一条连接、一台 `Device`；`device.data` 放业务挂在这条连接上的东西，其中 `user` / `token` 两个键由框架写、框架读，其余业务键框架不读。所有上行 `dest` 必须在后端用 `@app.on(...)` 声明，未声明的名字在入站校验时整帧拒绝；`@app.mount` 则挂一条普通 HTTP 路由，健康检查、回调、静态模块都走这里。

取舍是明确的：单一状态源、单一开发语言、零前端构建、原生适合流式输出和多区域拼装；代价是强依赖 WebSocket（每次交互一次往返，没有内置离线或乐观更新），UI 词汇受 accrete 词表限制，重型组件要通过 `h.addon(url=...)` 挂外部模块。

## 定位

- **用宿主语言写 UI**：开发者在自己的语言里写组件树、绑定与事件处理器。Python 起步；任何能发 JSON 的语言都能接——SDK 由 accrete 的类型导出的 schema 生成（见 I5）。
- **组件是粗粒度的**：线上传的是 `input`、`tiles`、`loom`、`entry` 这类有语义的组件，不是 `div`/`span`。组件语义、元素映射、可访问性、本地行为（输入缓冲、展开、选中、校验）在渲染器里写一次；**哪些类型进应用面、哪个属性值是默认**由 reflux 的 profile 定——profile 是 accrete 那 18 个根变体上的逐项选择（见「组件词表」）：18 项全部进应用面（`upload` 的字节走宿主 `hooks.upload` 与 `reflux.upload`／`reflux.upload_sign` 接缝，`stamp` 实例化 `tmpl` 注册的模板）。
- **消费方零工具链**：资产是静态的（钉版本的 wasm 包加框架那一小段 runtime），消费方不用 npm、不用打包器、不用 wasm 工具链、没有构建步骤、运行时也不依赖 CDN。构建那一步只在维护者这边发生，一次。
- **服务端不画界面**：没有「服务端重渲染 + 全树 diff」这条默认路径（为什么否掉见「Why Not」）。服务端发的是**结构与数据**，界面由渲染器按组件语义自己画。

非目标：不做 SSR/hydration；不做离线客户端；不做通用 RPC；不做任意 HTML/JS 的通道——线上只有数据。

## 不变量

- **I1——线上是数据，不是代码。** 没有 eval、没有生产者下发的 JS、没有 HTML 字符串。给界面挂行为的只有渲染器自己的组件实现。
- **I2——更新是操作，不是快照。** 一帧携带针对客户端当前状态的操作增量（结构或数据）；除（重）连接那次，不重发整棵界面。
- **I3——词表封闭。** 组件集、每类型的属性集、事件集、操作集都收在 accrete 的类型里（闭枚举、穷举匹配），渲染器对全部类型有实现；reflux 侧是它上面的一份 profile——选哪些类型进应用面、默认值是什么、哪些语义类打包成可选预设。外观走 fluxen 的语义 class 特质：生产端直接用 `classes=` 组合，`profile.tokens` 的 `variant=` 只是可选预设；`style` 则归宿主，生产端见不到。扩展词表等于改那一处类型、重导一次 schema，没有运行时注册，也没有第二份手写词表。新的产品能力是既有词表上的新数据。**代价写明**：accrete 的属性空间里没有变体字段，外观只能落在 `attrs.class` 上；这一层靠生成器的门、服务端入站校验和 CSS 词表本身守，不再靠编译期类型或一份闭合的令牌白名单。
- **I4——工作态住在前端；服务端只在事件边界拿到事件携带的那份。** 输入缓冲、展开、选中、表单暂存、焦点、滚动都是渲染器的。服务端要某份状态，就只能靠组件随事件把它送上来（**送什么由组件定**——输入送它的值、表单送它收集到的字段；我们旧形态里那份 `payload` 声明随裁决退场，见「操作」）——不允许出现「服务端悄悄持有一份界面工作态」这种影子状态。
- **I5——词表的单一来源是 accrete 的类型。** SDK 的类型层（类型、枚举、变体、必填与默认）由它导出的 schema 生成，构造器面在生成物上加一层薄的命名与手感；不手写第二份词表。N 个 SDK 手写 N 份词表，必然漂移。
- **I6——一个 socket 只有一套帧定义。** 就是 fluxen 那套：下行是 `Content` 的数组（一帧就是动作列表），上行是 `Outflow`。信封（`ev` / `sender` / `created`）**不是线上的词**——2026-10-29 fluxen 把 `Message` 移出核心、`stage` 接管（ADR 0021 决策 6），渲染器只解数组；reflux 这一侧只有一个动词（画），本来也不需要信封。`reflux:hello`／`reflux:nav` 走上行的 `Outflow`，要的东西由下行的一次动作列表回答（见「协议」）。
- **I7——封闭性与跨字段语义归 reflux，不归渲染器。** accrete 刻意不拒未知字段（旧帧兼容），生产端写错的字段名在那边是静默丢弃；「越域即拒」与「这个槽名／落点名／字段名声明过吗」只能落在 reflux 这一侧：生成的 SDK、服务端的入站校验、门（旧形态的 `payload` 键那条随 `payload` 一起退场）。**代价写明**：绕过 SDK 手写 JSON 直连渲染器的生产者没有任何封闭性——这是选「兼容行为优先」要认的账。

每个客户端只有一个写者：只有生产者写结构与数据。渲染器写它自己的局部态；生产者的处理器只改生产者这边的业务数据。

「渲染器永不动」要成立靠上面几件一起：帧定义只有一套、封闭性与跨字段语义在框架侧、词表封闭在类型里。带开放组件注册表的渲染器无论文档怎么写都是移动靶。为加一个组件而改一处类型、重导一次 schema 的那点摩擦，是刻意留的。

## 协议

传输是每设备一条 WebSocket，帧定义用 fluxen 的那套（它的 `content` crate）：下行是 `Content` 的**数组**——一帧就是动作列表，没有信封；上行是 `Outflow { dest, id?, data }`。一个 socket 上两套帧定义就是永久的一致税，所以这里没有第二套。

```
下行  [{"action": "create", "slot": "", "data": {...}}]
上行  {"dest": "chat.send", "id": "row-42", "data": {"value": "…"}}
```

各 action 的字段形状以 `content` crate 为准（`SetOp` / `InfluxTmpl` / `AppendOp` / `MoveOp` / `RemoveOp` / `PatchOp`）——**取它那八个，逐字，不留翻译层**（2026-10-17 裁决；逐条转换与代价见「操作」）。

- 帧**永远是数组**（单条动作也是「一个元素的数组」），线上默认是 `acc`（fluxen ADR 0080 的 schema 驱动二进制帧），JSON 是可读/调试形态（`?codec=json`）。对象在这里就是信封，两端都拒收，理由用的是同一句话（渲染器那条是 `frame is an envelope (map), not an action list`，服务端那条点名它看到的键）：一个会被渲染器拒的形状，不该被服务端放上 socket。连接未开先攒帧的窗口、慢客户端的丢帧，都在这一层之下。
- **框架没有下行帧**：`reflux:hello` 与 `reflux:nav` 都是上行（`Outflow` 的 `data` 是自由的，正合它们的载荷），它们要的东西由下行的一次动作列表回答，存活走协议层 ping。要给框架一类自己的下行帧，那不是给帧加字段（连信封都不在了），而是给它另一条腿——今天不需要（见「Why Not」）。
- 一回合一批而不是一操作一帧：一个处理器可能改动多处，成批才让一个回合在客户端看来是一个整体（`content` 本来就是 `OneOrMany`）。
- 编解码直接包 fluxen 的 Rust 库（PyO3：`bindings/acc-py` → `reflux/_acc`）：同一个 `content`/`acc` 编码器，Python 侧没有第二份 schema、字段序或位图；默认 `acc`（二进制帧），`?codec=json` 是调试形态，读侧按首字节自适应。构建命令 `tools/build_acc.py`（wheel 的 hatch 钩子也会跑）。
- 下行帧不直接写 socket：每设备一条**有界出帧队列**，由它自己的写线程送出（写是唯一会被客户端拖住的一步，慢客户端只能拖住它自己那条线程）。队列满时丢中间帧并标记陈旧，排空后用一帧 `create` 重同步——细节见「失败模式」。

### 连接与握手

连接建立后**先由客户端 runtime 上行一帧 hello，生产者才开始发结构**：

```
{"dest": "reflux:hello", "data": {"path": "/settings", "query": "?tab=profile"}}
```

连接那一刻生产者还不知道客户端站在哪条路径上，先发会先出一棵错的树、再改一次。hello 交上的那两件只有客户端知道的事就是地址栏：**路径**与**查询串**。查询串原样上交（`location.search`，带不带 `?` 都收），落在 `device.query` 上，同一个键出现几次就留几个值（`?tag=a&tag=b` → `{"tag": ["a", "b"]}`）；`?q=` 与没有 `q` 是两件事，空值不留也不猜。深链由此成立，粘贴一条带查询串的地址也一样——第一帧就是那一页。

**为什么不是握手 URL 上的查询参数。** socket 是渲染器打开的（地址按页面的 `data-path` 定），reflux 的 runtime 拿不到那条 URL；而 `reflux:hello` 就是这个协议的第一步，它已经在连接这一刻，早一帧没有意义。地址栏没有查询串时 `query` 这个字段**不写**（与 `append` 的 `position` 同一条规矩：字段没有信息时不上线），所以一个只是打开 `/a` 的客户端交上来的仍是 `{"path": "/a"}`。

`reflux:nav` 带同一对字段（见「客户端 runtime」）：后退/前进时浏览器已经把地址栏换了，上行只是告诉生产者那一个是哪个。

已落地（T4）：壳连上 `/ws` 即发 hello，生产者的应用在收到它时发出这个设备的首帧（一帧里既有 `create`，也可以顺手把视图要读的槽播下去）。hello 带地址，声明了 `auth=` 的应用还带 `token`（命中就在画页之前把这条连接绑回同一个人，见「设备与身份」）；没有就不写这个字段。首帧入队之后，框架对应用 raise 一次 `connect`（见「宿主事件」）。

传输落地的形状：`reflux/server.py`（aiohttp 承载静态与 index 回退、通道升级，ADR 0002）、`reflux/channel.py`（`WsChannel` 把 `WebSocketResponse` 说成通道：编解码、分片、ping/pong、关闭握手都是 aiohttp 的）、`reflux/dests.py`（上行落点注册表）、`reflux/app.py`（伺服壳 + `/ws` + 注册表；一个连接一个 device）。

### 并发模型

**一条 loop，一条连接两个 task。** HTTP 与通道都在 aiohttp 的那条 loop 上（ADR 0002）；一个连接进来，`App.handle` 是它的读 task，`_pump` 是它的写 task。读 task 把每帧交给注册表，写 task 从这设备自己的 `outbox` 里取帧往 socket 上写——**分开的理由是慢客户端只能卡住自己**：写挂起时挂起的是写 task，读与别的设备都不受影响。

- **一次投递一次预算**：`asyncio.timeout(handler_timeout)`（缺省 30 秒）包住每次 `dispatch`。超时取消、计一次 refusal、写一行日志，设备活着。
- **处理器可以 await，也可以不**：`reflux/settle.py` 的 `maybe()` 是唯一入口——协程函数 await，普通函数 `asyncio.to_thread`（阻塞调用只占一个工作线程，不占 loop），返回可等待物的也 await。页面、`shell`、`Auth.verify`、三种 announce 都在这一条路径上。
- **重画是排队的，不是开的 task**：`App.request_draw` 往 `outbox` 里放一个 `_DRAW` 标记，写 task 按序执行 `await _draw`。task 会把页面的帧排到调用者下一句 emit 之后，顺序就错了。
- **设备之间没有共享的可变状态**：对话挂在 `Device`（`ctx.data`），槽的写落在设备自己的 `outbox`；`App.devices` 只在一个 loop 上被增删。
- **跨线程只有一个入口**：`Device.wake()`。定时器、`to_thread` 里的处理器、`evict` 的调度都在 loop 之外发生，`wake` 知道该 `call_soon_threadsafe` 还是直接 set。
- **`threading` 留在它该在的地方**：`Server` 造的那条 loop 线程（嵌入形态）、`serve()` 起的那条后台线程，以及 `Server._stopped`。设备、处理器、帧路径上没有线程。

### 组件形状

粗组件的字段少而封闭：

```
{"id": "pw",                                    // 节点身份：键控列表的行、需要跨结构变动存活的节点
 "kind": "password",                            // 字段自己的类型（`InputKind`），不是读的、也不是写的
 "tag": "password",                             // 成员身份：所在的 `loom` 按它打包
 "type": "input"}                               // 取自词表
```

这一段是 `wire.draw(wire.create(h.input(tag="password", kind="password", id="pw")))` 真打出来的（字段顺序也是线上的顺序，外面是一份操作数组）：没有 `attrs`、没有 `children`，也没有 `sink`——字段没有自己的出口，省略就等于默认值。出口在组上：

```
{"attrs": {"submit": ["button"]},
 "children": [{"attrs": {"oneshot": false}, "source": {"default": "登录", "scope": "remote"}, "type": "button"}],
 "id": "form",
 "sink": {"dest": "login", "scope": "remote"},
 "type": "loom"}
```

`h.loom(h.button("登录"), dest={"value": {"name": "login"}}, submit=["button"], id="form")` 打出来的就是它。

- **`attrs` 是每类型的白名单**（accrete 那份的形状），取值是枚举或受限值域；reflux 的 profile 在它上面选与设默认。生产端可以写 `classes=`（低成 wire 的 `attrs.class` 列表；字符串按空白拆、列表原样），不能写 `style=`：内联样式归宿主，见「组件词表」。accrete 的线上两者都允许，收窄落在 profile 与 SDK 上。
- **`source` / `sink` 是 SDK 关键词面上的两个方向，线上已收拢为每个节点的 `slot` / `dest` 通道 map**（ADR 0117）：`slot` map 的值是 `SlotBind{default, name, path, scope}`（`name` 指向数据槽，`path` 从槽内节点里取子值），`dest` map 的值是 `DestBind{merge, name, scope}`（`name` 是上行落点，`merge` 是本地成员合并）；`scope` 说这份值在哪一边作主（`remote` 在会话那一侧、`local` 在页面的 `vals` 表、`both` 本地赋值再镜像上去，缺省 `remote`）；没有 `name` 的 `slot` 绑定是字面量，`default` 就是值。字段自己的类型不在这两个形状上：它在字段的 `kind` 里（`InputKind`，`picker` 另有 `PickerKind`）。I4 的落点就在这一行：**要什么状态，组件随事件自己带上来**——`payload` 那张「这次上行带哪几件本地态」的声明表随旧规格退场，送什么由组件的实现定。
  - `source` 怎么用由组件语义定：叶把它当自己的值画出来（`text` 的文字、`image` 的 src……），输入从 js-kind 的默认值起手（槽值它不读，见「组件词表」），容器把槽值当子节点挂（一轮数组＝列表槽，单个节点＝片段）。槽还没写过时，列表容器在首次渲染把 `children` 铸成行、值容器在渲染期读默认值，所以「先出结构、再补数据」和「一帧里都发」都成立。
  - **上行由 `loom` 的 `attrs.submit` 点名**：`button`／`enter`／`change` 三种时机，一次带上它打包的全部字段——字段自己没有出口（ADR 0039 §2）。`picker` 的一次选项点击就是一次 `change`；`addon` 模块从 `host.send` 发（图模块的 `node-click` 也走这条路）。生产端能声明的部分在字段上：`input.emit`（`{debounce: ms}`／`{throttle: ms}`，缺省 250ms 静默）说的是**一次击键多快被 loom 听见**，因此 `submit: [change]` 一秒钟能发几帧由它定；缺省值让"打字即发"变成"停顿即发"，`{debounce: 0}` 是回到每键一帧的写法。Enter 与按钮不等窗口：一次发送先取消挂起的窗口，再打包屏幕上的值。
- **链路的死活有两个心跳，分工写在 ADR 0044**：服务端的 `watch()` 用协议级 ping（10s 一次、30s 静默判死换算）证明"客户端还在"，浏览器替页面回 pong，所以页面主线程卡住也不影响；页面的 `LiveWs` 用应用级 `__ping__`/`__pong__`（5s 静默问一次、10s 静默自己关掉重连）证明"服务端还在"。`dispatch` 在分派前回 `__pong__`——它不进 handler、不计 refused、不写日志，因为探针不是应用说的话。顺序上客户端先放手、服务端窗口是它的三倍，避免"服务端先判死一个正要重连的页面"或"重连后同一页面留两个设备"。
- **上行帧是 `{dest, id, data}`**：`id` 取认领该上行落点的那个节点自己的 id（不是祖先）——行的身份要上行，就把行的 id 给行里那个交互节点；`data` 是组件随事件送上来的那份本地态（送什么由组件定，`payload` 那张声明表已退场）。
- **不需要 id 也能更新**：数据的地址是槽名，不是节点名。id 只为身份存在（行身份、跨结构变动的存活）。

### 操作：accrete 的八个，逐字

| action | 形状 | 落点与语义 |
|--------|------|------|
| `create` | `SetOp{slot, data}` | 整体替换那棵唯一的 layout（首屏、翻页、重同步）。`slot: ""` 是根地址，与 `patch` 同一个约定；根是一棵树，所以这里只收一个节点 |
| `set` | `SetOp{slot, data?}` | 整槽写，由载荷形状决定意思（fluxen ADR 0067）：一个节点 → 数据槽；一组节点 → 列表槽的行，整表接管这块区域（`[]` = 写成空的，图里铸出的默认行不回来）；**没有 `data`** → 名字离开所有表，容器下次渲染把自己的 `children` 重新铸出来。最后这一形就是当年 `drop` 的位置 |
| `append` | `AppendOp{slot, position, data}` | 往列表槽 `slot` 加一行，或一批：`data` 是节点或节点数组，整批从同一个 `position` 起按线上顺序连续落下，一次写入（一次拷贝、一次 diff）。`position` 见下 |
| `move` | `MoveOp{slot, id, position}` | 把已在列表槽 `slot` 里的 `id` 那一行挪到 `position`（`append` 的记法，但数的是拎出来之后的列表，域小一格）；行节点复用，焦点与光标由渲染器接住 |
| `remove` | `RemoveOp{slot, id}` | 从列表槽 `slot` 删掉 `id` 那一行 |
| `patch` | `PatchOp{slot, id?, path, op, value}` | 按 JSON Pointer 改值；`op` 是 `replace` 或 `append`（字符串续写／数组追加） |
| `tmpl` | `InfluxTmpl{name, params, data}` | 注册一张模板：带 `$name` 洞的树或一条动作（或它的 JSON 文本）加上它取的参数名；body 带 `action` 是 op 模板（由 `stamp` 动作实例化），带 `type` 是节点树（由 `stamp` 节点实例化）。**注册即校验**（ADR 0037）：`data` 里每个 `$name` 必须对上 `params`、每个参数必须被用；op body 在洞作空串时须解析成一条动作 |
| `stamp` | `StampOp{name, data}` | 在动作列表的当前位置实例化一张 op 模板：`data` 走 `one_or_many`——一份参数 map 展开成一条动作，数组展开成一批按线上顺序 splice 到此处（`[]` 展开成零条）；批的行同字段（一张模板的参数 struct），acc 里编成一个 struct array（字段名一次，行是值列表）；名字未注册／缺参数／实例不合法 → warn 后跳过那一条。节点树里的 `{type: stamp}` 是同一件事的节点级落点，参数只收一份 map |
| `empty` | — | 什么都不做 |

**一个词一个意思**（fluxen ADR 0022）：树里的地址叫 `slot`——`create` 用 `slot: ""` 指向根，其余都写槽名（`patch` 带 `id` 时指那个列表槽里的一行）。上行那一半**送出去时不叫 `slot`，叫 `dest`**（`Outflow.dest`；`sink` 指向的那个地址就是它）：下行写的是页面里的一个位置，上行送的是宿主上的一个目标，两个方向的载荷形状本来就不对称，所以是两个词。`event` 不在这一侧出现——DOM 有事件、后端（aura）也有事件（ADR 0022 + 0023）。另外，"另起的名字"叫 `name`，缺省 = 槽名。**`report` 与 `inject` 都不在了**（ADR 0031 §2、ADR 0038 §1）：`report` 是 `scope: both` 说的那件事，`inject` 是"远侧能盖掉页面自己那一半"的那条例外——两者都撤了，剩下的规则就是 `scope` 自己。

**`position` 的算术**（一处定义：`content::append_index`）：`0` = 末尾（默认，等于旧协议的 `"end"`，线上省略这个字段）；`+n` 从**尾**往内数（`+1` = 最后一个之前，`+len` = 头部）；`-n` 从**头**往内数（`-1` = 头部）。域外**拒收，不夹取**——夹取会把行放到调用方没要求的位置，那是静默降级。方向是刻意的：索引一律从这次操作自己的锚定端往内数。

**根树与三张表，各有各的寻址**（取代旧协议的「一个 JSON Pointer 走进 tree / slots 两个面」）：

- **`layout` 根**：`patch{slot: "", path, …}`——`path` 与旧协议的 `/tree/…` 是同一种指针，只是少了那层 `tree` 前缀（根就是那棵树）。
- **`data` 表（具名数据槽）**：`set` 换掉整个槽，`patch{slot: <槽名>}` 改槽里的一个位置——旧协议的 `/slots/<名>`。
- **`list` 表（列表槽的行）**：`append` / `remove` / `patch{slot: <槽名>, id: <行 id>}`——按**身份**改一行。这比旧协议强：旧协议只能按位置进树，插一行之后位置就飘了。
- **`vals` 表**：`inject` 曾经是它的入口，**已删**（ADR 0038 §1）。现在一条 `scope: local` 的读只取页面自己那一半，远侧写同一个槽只落在另一头（`set`），两者不互相覆盖。

**旧四个逐条换成什么**（代价一并写明）：

- `create(root, title?)` → `create{slot: "", data: root}`。`title` 没有落点，见本节末。
- `patch(path, value)` → `patch{slot: …, path: …, op: "replace", value}`。顺带白得 `op: "append"`——流式续写不用再自己拼整串。
- `remove(path, id?)` → `remove{slot: <列表槽>, id}`：行的删除本来就按身份，与旧协议同。
- `insert(列表槽, anchor, node)` → `append{slot, position, data}`：anchor 从「`{"index": n}` / `{"id": s}` / `"end"`」换成「从哪一端数第几个」。**代价**：按 id 锚定的插入没有了，生产端得自己数；数错了那一帧被拒（大声，不会放到没要求的位置）。判据：单写者——生产端本来就清楚自己往里放了什么，这个数它算得出来。
- `insert(某个节点的 children 数组, …)` → `patch{slot: "", path: "/children/…/children", op: "replace", value: […]}`：整段数组重写。**代价**：结构数组里插一格要重写那一段（O(n) 字节）。判据：结构低频，这条不违背「服务端不画界面」。

`move` 曾经刻意缺席（重排只能表达为 `patch` 换掉那段数组，或者全删再插回，后者一旦渲染，行节点就真没了）；2026-11-24 由实测触发，渲染器加了 `move`（fluxen ADR 0005）：行已在列表里、只改位置，keyed 列表复用节点，焦点与光标留在原处。

**浏览器标题没有线上落点**：accrete 的类型里没有 `title` 的位置，渲染器的帧里也没有自由字段（一帧就是动作列表，形状由 schema 定型；fluxen 全仓也没有 `document.title` 的机制）。落法（2026-10-17 裁决）：生产端在页面里放一个**保留 id** 的节点，内容就是标题（`frame` 会把节点 id 落到 DOM 上）；框架那段客户端 runtime 每次渲染后读它、写 `document.title`。判据与「runtime 拥有 URL」是同一条——标题和 URL 一样是浏览器的事实，归 runtime 管。代价说白：每页多一个节点（由 reflux 自己的样式表藏起来），runtime 会去 DOM 里看一眼。要第一等的线上字段就得改 accrete 的类型，那是改 fluxen 的词表，没走这条路。

### 数据槽

- **单项槽**：`source` 的 `slot = "login.form"` 指一个具名数据槽，值可以是一份数据，也可以是组件树的片段——生产者的 `set` 换掉整个槽，`patch{slot: <槽名>}` 改槽里的一个位置。
- **列表槽**：`tiles` 一类组件读的是列表槽，行按 `id` 合并；生产者的 `append` / `remove` 按行来，没有 `id` 的行退化为按位置渲染（合法，但丢掉跨插入的行身份）。
- **`vals` 表**：一条 `scope: local` 的值，页面自己写、也只被页面自己读到。它曾经也有远侧入口（`inject`），ADR 0038 §1 撤了那个入口。
- 渲染器侧的槽是**按路径的惰性订阅**：写某个槽只惊动读它的那些组件，不广播全表。这是「增量」从线上延伸到客户端内部的那一段。
- **两个地址口径上一视同仁**：`slot` map（这条槽）和 `dest` map（那个处理器）都只收 `Slot` 句柄，不收字符串——句柄从同一张表 `ctx.slot` 来，指向哪边是 `source`／`sink` 的事，不是调用方的事。名字只写一次，拼错在构造那一行就 `TypeError`，而不是在客户端变成一个永远空的槽或一个没人接的上行。
- **打包：资产在构建时装进 wheel**（2026-11-05）。`pip install reflux` 得到的服务器必须能直接伺服页面，所以 wheel 里带 `reflux/www/`——`hatch_build.py` 在构建时看 `www/static/vendor/fluxen/versions.json`：清单在、它列的每个文件也在，就用现成的；否则取 fluxen 的**最新 release**（不钉版本，2026-11-25）装一份，再把仓库根的 `www/` 整个拷成包内路径。仓库布局不动（`www/` 仍在根），包内那份只存在于 wheel；`PAGE_ROOT` 先认 `reflux/www`，没有再退回仓库根（检出与 editable 安装走后者）。构建需要一次网络，运行永远不需要。`www/static/vendor/` 下除渲染器那份之外（示例的 `g2chart`）不进 wheel——那是示例的事，不是服务器的。每个 wheel 里的 `versions.json` 记着它当时装的是哪个 rev：不钉版本意味着两个时间点构建的 wheel 可能带不同渲染器，可复现性落在产物自己身上，不在仓库。
- **生产侧的槽是个对象**（`reflux/slots.py`）：`ctx.slot("status")` 与 `ctx.slot / "status"` 是同一条槽，动词挂在它身上——`slot.set(node)` / `.append(node)` / `.patch(path, value, op=)` / `.remove(id)`，每个动词一帧。名字只写一次，不再有一堆 `STATUS = "status"` 常量在两边各写一遍、只能靠人眼对齐；`h.text(slot={"value": slot})` 也直接收这个对象，构造器读它的 `name`。名字按段拼：`slots / "chat" / "send"` 就是 `chat.send`，和 `slots / "status"` 是 `status` 一样——一份视图读完页面读的槽和它说话的上行，因为两个方向本来就是对偶的（一条槽是页面里的位置，一个 dest 是宿主的处理器，都是名字）。名字原样送上线，框架不解析分隔符，`reply.{seq}` 这种现拼的照样能写。**`/` 是构造、`.` 是成员**：名字只由 `/` 拼（与 `Path / "a"` 同一个用法），点号只到句柄自己的东西为止（动词、`view`、`name`）——两者不重合，所以"这个名字看起来像动词"不再是个问题。
- **没有下标的逃逸口**：`set`／`append`／`patch`／`remove`／`move`／`declare` 与 `view`／`name`／`frame` 都是句柄的成员，永远不是名字；`/` 不查属性，所以一条叫 `remove` 的槽就是 `slots / "row" / "remove"`，照原样写即可。用点号或下标去够名字会得到一句 `AttributeError`，消息里说明该用 `/`。
- **写完几处要一起到，就用 `with ctx.turn():`**：块里的每次发送（`ctx.emit`、`ctx.slot.*` 的动词）进同一帧，出块时一起送。一个回合是一个客户端的所见，客户端看到「行、空气泡、状态行」同时出现，比省几帧更值钱。不嵌套——块里的块得先回答它属于哪一帧，而还没有页面需要两帧。
- **表在应用上，投递只是给表接上设备**：`app.slot` 是这个应用的名字表，拿到的句柄没有投递上下文，能命名、能声明、不能发；`ctx.slot` 是同一张表接上这一条连接，动词于是能说话。所以 `@app.on(app.slot / "go" / "chat")` 声明的那个名字，页面里写 `dest={"value": ctx.slot / "go" / "chat"}` 就是它——不是两份拼写。
- **补全没有"运行时词表"可依，也不打算造一个**：`ctx.slot` 认任何名字，所以拼错只会在用它的那一行显出来。名字是字符串，能补全的路子只有常量表（`names.py` 的 `Final`）或 `Literal` 联合——两条都不做（2026-11-26 定）：可读性优先，名字就地写 `slots / "chat" / "send"`，`on` 里手写全名，靠 `AttributeError` 指到那一行、靠 `/status` 记账。声明记账发生在**用**的那一处（一次写，或者进节点当 `slot`／`dest` 条目），所以 `App.slots` 与 `/status` 列的是真正在用的名字，不是沿途路过的前缀。

### 槽的值：信号

一条槽在 wire 上装的是节点；页面里大多数槽装的其实是一个值 —— 一个数、一行说明、一张表。`reflux.signals` 就是这层：一个值、它的读者，以及"改了"这件事怎么传开。声明写在页函数头部，一行一条，值在左、去处接在右边：

    step  = Signal(1).store("counter.step")
    count = Signal(0).bind(slots / "counter" / "count").view(_count_node)
    hint  = Computed(fn).bind(slots / "counter" / "hint").view(_hint_node)
    rows  = Signal([]).keyed(_row).bind(slots / "counter" / "history")

- **三种信号，一条规则**：`Signal` 是值（读 = 订阅，写 = 通知，相等的写不算变）；读写口就是 `.value` 这一个属性，为什么是属性、为什么不换成 Solid 那套 `()`／`set()`，见 ADR 0003；`Computed` 是派生（脏了才重算，答案相等就不再往下传）；`Effect` 是"读过这些东西的代码"（立刻跑一次，之后依赖变了再跑）。`with batch():` 把一轮传播收在一起 —— 一次按下改两个值，页面只写一轮。
- **信号是主语，槽是它的去处**：`Signal(v).bind(slot)` 说这个值往哪条槽写（首值即一次写，之后每次变化写过去）；`.view(fn)` 说值怎么变成节点（登记在应用上，一个名字一条）；`.keyed(render)` 让列表槽按 id 对齐（增 `append`、删 `remove`、换位 `move` 最少条）；`.store(key)` 说这个值要活过连接。槽本身只是地址加动词 —— 值永远不在句柄上。决定、存储接口与它否掉的形状见 ADR 0005。
- **这层不写页面**：effect 与动词写的还是 `ctx.slot(name).set(...)`，所以"谁写"归信号，"写成什么样"归 `.view`。写路径没有被改道，这层因此是可选的 —— 一页可以只用一个信号，其余照旧手写。
- **一个名字一个信号，一条连接一份**：登记在 `ctx.data` 里，所以页面重画拿回的是同一个 —— 否则每次绘制都把首值再种一遍。`keyed` 的列表在声明时就把现有的行 append 上去，之后只跟着信号走。
- **首写等画完**：值声明在同一行，`.view` 却跟在后面，所以首次写推迟到这次绘制结束（`signals.drawing` 的收尾）—— 视图都在了，帧才是节点。顺序因此不再由调用者记着"先 view 后值"。
- **`.store(key)` 决定活多久**：匿名连接存在这条连接自己的数据里（session：重画还在，换连接就没了）；有用户的连接存在 `app.store` 里、按 user id 取 —— 换标签页、换设备接着来，别的用户看不到。存储是接口：`load(user, key)` / `save(user, key, value)` 两个方法；后端按名字挂上去 —— `app.set_store("sqlite", {"path": …})`、`("okm", {"path": …, "engine": "fjall"|"redb"})`、`("kv", {"client": …})`，默认 `memory`；`("redis", …)` 也收，但它是容忍不是推荐：值本来就在内存里、跟着连接走，绕一跳网络去取它没有道理（详见 wiki 的 redis 批判）。值是 JSON —— 节点是页面的事，不是用户的账。
- **不上线的状态也是信号**：计数器页的 `step`、`refusal` 没有槽，只有 `.store(key)`；它们和槽上的值走同一张登记表，不需要额外的 `State` 对象。

### 后端值：VirtualSignal，不是信号值

`Signal.keyed` 适合“这个列表本身就是一条连接的值”的场景；它的 `value` 会留在 `ctx.data` 里。消息历史、订单列表、搜索结果这类由数据库拥有、可能很长的列表，不应该为了画出来再复制一份到信号里。`reflux.virtual_signals.VirtualSignal` 同时支持 `Signal` 的两种形态：标量用 `.view(render)`，列表用 `.keyed(render)`。

    count = VirtualSignal(load=lambda: store.count()).bind(slots / "count")
    count.view(lambda value: h.text(str(value)))

    rows = VirtualSignal(
        load=lambda: ((row.id, row) for row in store.messages(channel, user, window)),
        insert=store.insert_message,
        update=store.update_message,
        delete=store.delete_message,
    ).bind(slots / "messages")
    rows.keyed(lambda row, row_id: h.frame(h.text(row.body), id=row_id))

`VirtualSignal(load, render)` 是列表的简写，等价于在构造时声明 `.keyed(render)`。

- `load()` 是后端读取接口（可以是数据库、HTTP 或文件），只在 `bind()` 已声明形态后和显式 `refresh()` 时调用。
- 标量只保留上一次读到的值，用来抑制相等的写；节点由 `.view()` 转成值槽的 `set`。列表只保留当前已经 append 到客户端的行主键，不保留行内容；行内容来自 `load()`，渲染后立即丢弃。
- 行主键：`load()` 返回 `(primary_key, item)`。有主键的行才能被 `update()` / `delete()` 定位；没有主键的行仍然可以显示，但它的行号只是本次刷新的位置 id，更新删除会被拒绝。重复主键会被拒绝，不能拿位置编号冒充真正的主键。
- 标量的写入用 `set(value)`，必须声明 `save=`；列表的 `insert()` / `update(primary_key, item)` / `delete(primary_key)` 必须声明对应 writer。写成功后重新 `refresh()`，以数据库结果为准。
- 更新/删除必须给真实主键；没有主键的查询结果不允许更新删除。`insert()` 的参数不需要主键，因为主键由后端生成，随后的 `refresh()` 读回来。
- 按 id 做 `remove` / `append` / `move`，和 `Signal.keyed` 的行身份规则一致。行内容变化需要换 id（把版本放进 id），因为虚拟信号不会原地重写一行。
- 页面或 island 重建时按槽名拿回同一个 `VirtualSignal`；需要重新读库时调用 `refresh()`，而不是重新 `bind` 一次把结果再 append 一遍。
- 这是 UI 侧的虚拟信号，不替代业务存储；写入仍走 `ChannelStore` 之类的业务接口。

### 上行落点就是寻址契约

上行 `dest` 不是标签，是**这次交互该送到哪个处理器**的落点。三条纪律：

- 生产者侧的注册表是唯一权威：未注册的落点**拒收**并计数，绝不尝试动态派发（`getattr(模块, 线上传来的名字)` 是任意属性调用面，运行前也无法校验）。
- 保留前缀 `reflux:` 归框架（`reflux:hello`／`reflux:nav` 由客户端 runtime 上行，两个保留 id 也在这个前缀下）；生产者把处理器注册到保留前缀上，启动即报错。
- 落点名可打印、可核对（`@app.hooks.inspect("/v1/inspect")` 把那部分声明发在 HTTP 上）。名字里不塞业务参数——参数在 `data` 里。

## 组件词表：accrete 的类型，加一份 profile

词表的单一来源是 accrete 的类型（I5）：18 个根变体，每个变体自己的属性白名单、闭枚举。渲染器对**全部 18 个**都有实现（`stamp` 是个空 view，`upload` 是上传字段），所以 profile 从整个集合里挑，不存在「声明了没实现」的坑。

profile 是 reflux 侧的一份**可读数据**——里面没有类型定义（类型来自 schema），只记三件事：

- **选**：哪些类型进应用面。
- **默认**：哪个属性值是默认。
- **藏**：`style` 归宿主——生产端不能写内联样式；外观用 `classes=` 直接组合语义特质，`tokens` 只是可选的命名预设。

**class 与预设的形状**：`classes=` 是每个有 `class` 字段的类型构造器的关键字（Python 保留字，落线时键仍是 `attrs.class`；字符串按空白拆成类名，列表原样收，空值不写）；`profile.json` 的 `tokens` 是可选预设 `类型 → {预设名 → class}`（`text` 的 `heading-1/2/3`、`code`、`muted`、`danger`，`frame` 的 `card`、`message-user`、`message-assistant`，与 `tiles` 的 `chat`、`stack`）。`variant=` 只做预设查找：名字错当场报出整张表；`_parse.token_attrs` 把预设的类放前面、显式 `classes=` 的类接在后面，一起落到 wire 的 `attrs.class` 数组。`closed.py` 只检查 `class` 是字符串列表，名字不查表——语义 class 的组合属于 CSS 特质层，未知名字在样式表里是惰性的。`style` 在 `hidden_attrs` 里：SDK 不生成 `style=` 参数，`closed.problem` 对任何 `attrs.style`（包括 `addon` 的自由 attr 袋）直接拒绝 `style is host-owned; use classes`——设置页色片也改用 `rx-swatch-*` 类，不再写内联背景。样式在 `www/static/reflux.css` 的 `@layer reflux` 里（`trait.css` 先声明了 `semantic, reset, components, utilities, custom` 五个层，新层名排在 `custom` 之后 → 层内最强；unlayered 会盖掉渲染器**所有**层，不可控）。角色边框和图片宽高比由渲染器负责（`.is-border` 直接拼宽／线型／颜色，全局 `img` 有 `object-fit: contain`），profile 的表只保留 reflux 自己的文字与宿主类。

属性侧的几处落空是**量出来的**，不是口味（见本节末尾的清单）；其中一条最容易被当成故障：`input` 只从 `source` 的 `default` 起手（不订阅槽，输入缓冲之后自己持有），所以 profile 不给它裸值形式的 `source`；字段名走 `tag`，只有 `input`／`picker`（与嵌套的 `loom`）读它——别的类型上写 `tag` 是死键。
**`scope: local` 与它的 `path`**：`scope` 是读、写两个形状（`SlotBind`／`DestBind`）都有的字段（ADR 0031 §1），`local` 读的是**客户端槽**（`vals` 表），而那个槽里装的是页内 emit 写下的 Outflow 形状包装，要显示载荷本身就得再往里一层——`path` 因此也是 `SlotBind` 的随行键（`slot` 与 `path` 本来就在同一个形状里），写法是数据路径表达式（fluxen ADR 0106）：`text(slot={"value": {"name": "chan", "scope": "local", "path": "$.data"}})`——`$` 是槽值，`.data` 进一层；`scope` 在任一通道上都用这个词，没有第二个关键字。`DestBind` 不再有 `path`：本地成员合并由 `DestBind.merge: true` 表示（载荷对象的成员合并进 `vals[dest]` 根处），`$` 与点分段属于读侧。`gate_t2` 的 `vals` 表那条检查因此从手写 dict 换成了这个构造器——它证明的从「渲染器接受这个形状」变成「SDK 能造出这个形状、渲染器也接受」。

退场前那 21 项（`spec/components.json`）与它不是包含关系：同名 8 项——form / rack / input / textarea / select / button / image / text（前三个今天已经并进这条线：`loom`、`tiles`、`input(multiline=True)`，不再同名）；另外 13 项是 reflux 自己的词，逐个落成：

| 我们这一项 | 落点 |
|---|---|
| stack | `frame`（默认竖排；`attrs.horizontal` 决定要不要 `col` 类） |
| row | `frame` + `attrs.horizontal` |
| card | `frame` + class 令牌（`tone` 三个值是令牌） |
| field | 不是类型：字段是 `loom` 的子节点，按自己的 `tag` 打包；标签与提示是同级 `text` |
| option | 不是类型：`picker`（旧名 `select`）的选项来自它 `options` 绑的列表槽的行，行 `id` 即键。写进 `source` 是死键——`source` 是它持有的那个值，不是行表，绑错的菜单整张是空的（设置页的线型就踩过这一脚） |
| checkbox | `input` + `kind = bool`（渲染器据此给 `type="checkbox"`） |
| switch | 同 checkbox，只差 class 令牌；`label` 降成同级 `text`，`disabled` 那边没有字段、只有 class |
| heading | `text` + class 令牌（`level` 1–3 是令牌） |
| badge | `text` + class 令牌（`tone` 五个值是令牌） |
| code | `text` + `attrs.format = "md"`：GFM 出围栏代码块，样式在 `trait.css` 的 `pre`/`code` |
| empty | 表达得出来，但落点要核：`frame` 的空槽分支是现成的相反规则（槽非空渲染那个节点、空渲染 `children`），不过它看的是 `data` 表，列表空不空它看不见 |
| progress | 不进词表：纯展示、无交互，自绘部件走 `addon` 的模块通道 |
| link | **退场，不补替代**（2026-10-17 裁决）：accrete 没有锚点类型，渲染器也从不导航；词表里能上行事件的只有 `input`／`picker` 与 `loom` 的 `submit`（`textarea` 是 `input(multiline=True)`）。所以 link 这个元素没有了，锚点语义（中键或修饰键新开标签、悬停看地址、右键复制链接）也没有。「点一下就把事件送上去」还剩一扇门——canvas 的模块通道（模块拿到 `host.send`，与 `loom` 的提交同一条上行腿），代价是应用自己写那个 ES 模块。页内导航怎么做见「客户端 runtime」 |

同名那 8 项里还有两处不能按名字对：`button` 只在它最近的、`submit` 点名了 `button` 的 `loom` 里画出来（它就是那个组的确认键，自己不带 `sink`、**没有出口**，ADR 0039 §2a）；`input` 的类型来自 `kind`（`InputKind`），不在属性上。

accrete 那侧比应用面宽的其余根变体——区域与版面（`frame`：它在 fluxen ADR 0089 里吸收了 `panel`，`head`／显式 `open`／`place` 分别管常显头、body 显隐与定位；`style` 是 fluxen 的内联样式面，但 reflux profile 对生产端隐藏它；`dir`／`wrap` 定轴向与折行）、模块宿主（`addon`；`chart`／`editor`／`diagram` 曾经的名字现在都是它的实例，`tag` 定占位元素、`attrs` 是原样落到 DOM 的动态袋）、网格与条目（`tiles` 的 `fields` + `entry`，表头是 `header.layers` 行的格子，`window` 是一次窗口的大小）、SVG——是 fluxen 自己的语义面，现在都进了应用面。两个新面同样进来了：拖拽的两端都长在 `frame` 上（ADR 0034：`draggable` 让这个框带着自己的子树当货物，`accept` + `sink` 让它当落点，一次 drop 只送上货物的 `{id, tag}`——货物本身不旅行），关系图自 fluxen ADR 0061 起也是一个 `addon` 模块：渲染与布局仍在 wasm 里，但页面给 `url`、把样式旋钮放进 `options`（因此它拿到了模块契约与一个可上行的 `sink`，代价是那些旋钮不再被 schema 校验）。全部 17 个根变体都进入了应用面：`stamp`（`tmpl` 的替换节点；展开后渲染器画一个空槽）与 `upload`（带 `tag` 的上传字段；字节走宿主 `hooks.upload`，见「HTTP 侧」的上传一节）也都有构造器。

每个类型声明四件事，前两件在类型里，后两件在 profile 里：

- **本地态**：它内部维护什么（输入缓冲、是否展开、当前选中、滚动位置）——渲染器的。
- **绑定**：读哪个槽（`slot` map 里的绑定，SDK 用 `slot={...}`）、写到哪个落点（`dest` map 里的绑定，SDK 用 `dest={...}`）、上行时带哪些本地态（`loom` 按 `tag` 打的包）——形状来自 accrete 的 `SlotBind` / `DestBind`（ADR 0117 把通道收拢进两幅 map）。一个节点可以同时绑定多个通道（`picker.value + options`、`input.value + placeholder`、`chart.data + updates`、`frame.value + open`），每个 key 独立；SDK 的 entry 可以是 `Slot`（`scope / "x"` / `ctx.slot(...)`）、绑定的 `Signal`/`Computed`、`SlotBind` 或 binding dict，普通值是 `default`，只有键全在 `{default, name, path, scope}` 的 dict 才是 binding，其余 dict 整个作为默认值。island 内每个通道用 `scope.signal("name", ...)` 或 `scope / "name"`，落在同一实例命名空间下的独立槽。
- **上行时机**：在哪类事件上上行——渲染器与 profile 一起定。
- **属性**：类型自己的白名单（闭枚举、受限值域）；外观走 `classes` 的 CSS 语义特质，`tokens` 只是可选预设，`style` 对生产端隐藏。

属性侧有几处是这次裁决认下的落空（逐项核过 accrete 的属性空间）：`disabled`（input／picker／button／loom）在那边没有字段，只有 class；`input` 的 `kind` 里 email／search 没有对应（`InputKind` 只有 bool／number／text／password／button／submit）；多行字段的高度、`loom` 的提交按钮文案、`tiles` 的 density／empty_text／follow 同样没有字段；`image.fit`、`text.wrap`、`text`／`button`／`badge` 的 size／tone／variant 都走 class 令牌。这些不构成加词表的理由——要么是外观（令牌），要么是渲染器的行为细节；真装不下的在落 profile 时逐条列出来。**还有一处落空不是属性而是机制**：我们的 `payload`（组件声明这次上行要带哪几件本地态）在那边没有位置——送什么由组件自己定（输入送它的值、`loom` 送它打的包），所以构造器不提供这个参数。

**M1.6 量出来的四处**（都改了 profile 或写进门的断言，不再靠「属性表应该这样」）：

- `input` 只读 `slot.value` 的 `default`（js-kind 由 `attrs.kind` 给）：槽里的值它**不订阅**（没有 `default` 时从 kind 的默认值起手，清空也回到那里），profile 因此只收 `Slot`/`SlotBind`，不收裸值。
- 字段名是 `tag`：`loom` 按它打包（`input`／`picker`，以及嵌套 `loom` 的 `tag`）；没写 `tag` 的字段不进包、也不上行，嵌套的 `loom` 没有 `tag` 就什么也不交给外层（它自己有 `sink` 就自己发）。`id` 是这次提交的实例身份，不参与打包（ADR 0032 §4）。
- `loom` 送上来的包是 `{tag: value}`——值就是值，没有包装层（旧的 `{data, payload}` 条目随信封与 `payload` 一起退场）。
- 一个类型要外部部署件才画得出：`addon`（`url` 指向一个 ES module；accrete 早先的 `chart`／`editor`／`diagram` 现在都是它的实例）。它的「能画」属于部署件而不是词表，所以 T3′ 不画它；另外 `image` 只有在**带了 attrs** 时才渲染 `<img>`，否则是一个空 div——这是渲染器的条件，不是泄漏。

**词表的厚度就是交互逻辑的表达力。** 这个模型的复杂度不在服务端，在这里：应用里凡是「依赖状态的界面行为」，只有两个去处——落进某个组件的声明式语义（本地态 + 事件 + 变体），或者走一次事件上行交给生产者。所以加组件时的判据是「有哪类交互逻辑现在无处表达」，不是「界面还缺哪种元素」。

*为什么 class 开放、style 关闭*：fluxen 的 class 是静态样式表里的语义特质（`.is-hover-line`、`.edge-bottom`、`.primary` 这类正交组合），组合 class 只是在有限规则里挑选，未知名字是惰性的，不需要运行时 CSS 合成器；把 class 收进 profile 的令牌闭集只多出第二份会滞后的词表——link hover 的特质就因为 `link` 没有 token 表而无法在 reflux 使用，且单一 `variant` 表达不了任意边与角色色。真正越过层序、令牌和主题的是 `style`：它能写任意 CSS 声明，才是线协议里的 unsafe 块；之前把 class 锁住却放开 `style` 正好反了。现在生产端直接用 `classes=` 组合特质，`variant=` 保留为可选预设；`style` 从生产端撤掉，宿主 CSS 承担外观，设置页这类运行期值也用命名类而不是内联样式。

## 生产者（各语言 SDK）

SDK 的职责只有三件：

- **生成结构**：把宿主语言的写法变成组件树与结构操作。
- **绑定**：把组件挂到上行落点与数据槽上。
- **收事件、改数据、推回槽**：事件到达时跑处理器，把变化的数据 `patch` 进槽（必要时才动结构）。

处理器收到的是这次投递与那一整帧：`handler(ctx, frame)`，`frame.data` 就是组件送上来的那份（`Outflow` 的 `data`），`frame.dest`／`frame.id` 是要送达的落点与行身份；`ctx` 是投递的上下文——`ctx.id`／`ctx.path`／`ctx.query`／`ctx.data` 是这条连接，`ctx.devices()` 与 `ctx.device_of(id)` 是这场里的其它设备。说话只走 `ctx.emit(*ops)`（已经拼好的帧走 `ctx.send(frame)`，那是门的用法），**return 什么也不说**——ws 这一侧是事件驱动，没有回应可返回，而且回应一次只能到一个设备，群发却要能到很多个。处理器改了几处，客户端看到的就是一个回合。

**SDK 的构造器与类型由 schema 与 profile 生成**，不由人手写——这是 I5 的落点，也是「换个语言就能用」的前提。落地的形状（Python 是第一个）：`schema/accrete.schema.json` 是 fluxen 导出物的快照（`tools/sync_schema.py` 在对拍；它要那个仓，所以不进默认门），`profile/profile.json` 是 reflux 的选择与默认；`tools/gen_sdk.py` 用它调 datamodel-codegen 出类型层、再对着实测修形，构造器面按 schema 的类型与 profile 的选择生成，落在 `reflux/sdk/`（`types.py`、`builders.py` 生成；`_parse.py`、`profile.py` 手写）。**为什么要修形**：那份原始输出把 30 个臂里 18 个的 `type` 判别式丢了（实测 `{"type":"float"}` 验成 `Case`），`bind` 压成了 `dict[str, Any]`，`PositionAttr` 的扁平键整批消失——修形是对着实测的，不是口味。生成器自己也有过一处：列表参数（当时叫 `rack.item`）缺省 `None` 时被写成 `list(item)`，一建 `rack` 就 TypeError——那条修法是 `list(item) if item else None`（M1.4 的门第一次建 `rack` 时撞上的）。门：`python3 tools/gen_sdk.py --check` 与 `python3 -m unittest tests.test_sdk_generated`。

**树解析迭代化与局部校验**：`reflux/sdk/_parse.py` 的 `_prepare_tree` 与 `_carries_landing` 都用显式栈各走一趟（不递归，也不写节点标记）；生成的构造器调 `parse_node`，只折叠和校验当前节点，带闭包落点的子节点以 `_Prepared` 字典子类的一个标志向上传播，不再在每个祖先处重走整棵子树。手写裸 dict 仍走整树 `parse`（`wire` / `ingest` 边界），落点命名后边界 `parse` 按内容重新检查，不信任旧标志。实测 80 层闭包链的 `_assemble_node` 调用从 3322 降到 82（无闭包链本来就是 82），1500 层树 `_prepare_tree` 不触发递归上限。

### 写入层（Python 侧）

词表的寻址层是 `reflux/sdk/builders.py`（生成物）：`b.<类型>(...)` 就是这个组件的构造器（真实签名、真实默认值，边界上校验）。它加的是**形状**——子节点走位置参数（列表会被摊开，视图由循环拼出来是常态），其余关键字与线上同名。它不加词汇：一个导入、不遮蔽内建 `input`、认错一个名字就报出封闭词表。

帧的构造器是 `reflux/wire.py`：accrete 的九个 action 加 `draw(*ops)`（一个回合＝一帧，而帧就是那份数组）。每个 action 都在边界上校验自己的形状——不是 JSON Pointer 的路径、域外的 `position`、不是节点的节点，都在发送前就大声；这些东西在渲染器那边只是 `warn`（不带计数），所以必须在我们这一侧发现。（壳时代的 `ui` / `ops` 两个模块在 M1.7 退场，它们的两条生产者侧规则——帧上限、树内 id 唯一——搬进了 `wire`。）

*可选的便利层*：SDK 可以额外提供「声明一个视图、由框架重渲染 + diff 算出操作」的写法，用于「结构本身依赖数据」的场合。但它是便利层，不是每事件的路径：默认路径是处理器直接推那几条数据操作，服务端不参与画界面。

*为什么不让服务端持有界面状态*：那会把每设备的成本顶到「一棵树 × 每事件 O(树)」的量级（实测：750 节点树重建 + diff 0.37 ms/回合/设备，100 设备各 50 事件/秒吃满两核；2026-10-20 复测现在这个形状——服务端只发操作——**100 µs/帧**、同样的负载约 0.5 核，见 `docs/PERF.md`），并且造出影子状态——同一个值在服务端和壳各有一份，谁是真的一直要讨论。适用边界不装作不存在：复杂表单、多步流程、**服务端渲染下一步**这类场景确实需要服务端看到状态，那时的正形是**让组件把这份状态随事件带上去**（送什么由组件定，见「组件形状」），不是让服务端私自持有。

## 客户端 runtime

框架自己的一小段 JS，挂在渲染器那个包旁边——一个文件，不自己渲染，也不进那个包。它管的全部是**浏览器的事实**：渲染器驮不了、却只有页面这个环境能写的那几件。

- **URL 是它的。** 生产者在树里声明当前路径（见下面的两条约定），runtime 每次渲染后（只读地看 DOM 的变更，不碰节点）把它镜像进地址栏——URL 真的变了才 `pushState`（停在当前路径不堆历史条目）。**下行的地址只有路径**：查询串属于浏览器，标记里带了查询串也按路径处理。`popstate`（后退/前进）与地址栏手输是两件不同的事：前者上行一帧 `reflux:nav`（`data` 是 `{path, query}`），后者是整页加载（重新连接、hello 带上那条地址）。
- **标题也是它的**：同一个机制，换一个标记。
- **复制是它的**：`reflux-copy` 是触发元素（通常是一个按钮）；它最近的 `reflux-copy-scope` 是作用域，要复制的文本取作用域里的 `reflux-copy-text`，没有再退回作用域本身。点击走 `navigator.clipboard.writeText`（非安全上下文退回临时 textarea 的 `execCommand("copy")`），成功后给触发元素加 `data-copied` 并在 1.2 秒后撤掉。这条路径不碰 socket——剪贴板不是服务端状态；`data-copied` 只是样式的回执，不是协议字段。
- **页面选项上色**：第五件事，而且**只读属性**。渲染器把页面选项的标量成员镜像成挂载区域根上的 `data-<member>`（fluxen ADR 0038 §3），而 CSS 读不到属性值（`attr()` 落不进 `var()`），所以 `www/static/reflux.js` 里有一张 `TOKENS` 表把值落到区域根的 `--*`。表写的是**名字与种类**（`color`／`length`／`number`／`ratio`／`keyword`／`font`／`duration`／`easing`），变量名由名字加 `--` 得到，于是它就是 trait.css 的 `@layer semantic` 语义基础段：三十一个宿主可以整体替换的叶子，分四块——主题（十三个颜色角色／对比色）、排版（`fg`／`bg`、字号、字体栈、行距、缩进、留白）、装饰（两个圆角、边框宽、线型、焦点环宽、阴影浓度、模糊）、动效（时长、缓动与 frame 挂载闪烁时长/缓动）（fluxen ADR 0069、0070、0076）；派生段十七个（表面色、弱化文字、水波、焦点环、绝对黑／白、阴影、留白台阶、字号台阶、快/慢动效时长），表外的每一个都在 `DERIVED` 里写了不设的理由，测试要求两段合起来不漏（ADR 0001 §8）。颜色成员存 `L C H` 三元组，`oklch(...)` 只在表里合成一次；值域校验也按种类走，值不合法或为空就把那条属性**撤掉**，把外观交回样式表的缺省，不猜一个近似的（ADR 0001 §3–4、§8）。表是**闭集**：表里没有的成员一概不碰（`sketch` 归渲染器，它按 `data-sketch` 画边框）。它不看帧、不碰 socket——那条边界没有动。**控件**：十五个颜色令牌共用 `color`（一块 16px 方片加可复制的 `oklch()` 字面量，悬浮展开 L/C/H 三根滑块，各带一个数字框）；其余是数字框（字号、行距、缩进、留白、圆角、边框宽、焦点环宽、阴影浓度、模糊）、一个折起来的线型和字体栈文本框。基础叶子喂派生值时（`fg`/`bg` → `surface` 等、`pad` → 留白台阶、`shadow-opacity` → `shadow-ink`），`reflux.js` 在区域根上按同一配方重写派生值，清空即撤掉。**挂载闪烁**是 trait.css 的公开效果类 `.is-fade-in-and-out`：槽绑定 `frame` 由渲染器自动加，任何容器也可经 `classes=["is-fade-in-and-out"]` 手动加；子节点重建时重播，因此后台任务更新槽绑定的 frame、或替换带该类容器的子节点，都会闪一次提醒变化（Discourse 式后台更新提示），时长与缓动由上面两个令牌控制，设为 `0ms` 可关闭。
- **握手**：连上即上行 `reflux:hello`（`data` 是 `{path, query}`，查询串原样来自 `location.search`）——连接那一刻生产者还不知道客户端站在哪条路径上，先发会先出一棵错的树（见「连接与握手」）。它自己不持 socket：上行走渲染器在页面上发布的那个把手（见「实施计划」M1.1），runtime 是它的调用者，不是第二条连接。

**它读树的两条约定**（这是它与渲染器之间唯一的接口）：两个**保留 id** 的节点——`reflux:path`（当前路径）与 `reflux:title`（标题）。`frame` 会把节点 id 落到 DOM 上（`placeholder` 并进来时带过来的行为），所以这两个标记就是普通节点；它们由页面的糖生成——名字与签名还没定，SDK 尚未提供，所以眼下每个应用自己包一个 `page()`（示例：`examples/zh/demo_app.py`），把这条约定只写在一个地方；两个 id 由 reflux 自己的样式表藏起来。标记里写的是**应用路径**（`/b`）——页面挂在源站根上（`<base href="/">`），地址栏与应用路径的换算只在 runtime 里。

*为什么是 DOM 而不是帧*：下行帧没有自由字段（一帧就是动作列表，每条 op 的形状由 schema 定死），框架的载荷在帧里放不下；而这两件本来就是浏览器的、本来就只有 runtime 能写。判据与「标题和 URL 一样是浏览器的事实」是同一条。**代价写明**：生产者漏写标记（或写错）时，地址栏与标题停在旧值——runtime 只镜像，不猜；这是「失败模式」里的一条，门对着它断言。

**同源锚点这个形态没有了**（accrete 没有带 URL 的类型，见「组件词表」）：所以没有「拦截点击」这回事——没有东西可拦，四类放行（修饰键、中键、`external`、跨源）随之退场。要在页面上放一个「点一下就做事」的东西，走 addon 的模块通道（模块拿到 `host.send`，与表单 submit 同一条上行腿）；要让一次选择或一次提交把用户带到别处，则是生产者的处理器回一帧新结构与新的路径标记。

## 壳（SolidJS）

下面各小节描述**已经退场**的那份 SolidJS 壳（T0–T6 的门曾对着它跑通）——读它是为了看懂旧 ADR 与 Why Not，不是当前契约：今天的渲染归 fluxen 的渲染器，帧是动作数组（没有信封、没有 `ev` 闸）。当初迁移按这个分工拆：渲染（解释器、组件分派、属性写入、样式）交渲染器与 `ui-assets` 的样式框架；分派表与节点校验（`components.generated.js`、`validate.js`）随「词表来源」一起退场，换成 accrete 的类型加服务端入站校验；导航与握手（`nav.js`、`channel.js` 里那部分）成为框架自己的客户端 runtime；本地态那条边界（缓冲区不被无关写擦掉、上行时机由组件声明）是渲染器要继承的契约，不是可以省掉的一层。

### 资产与加载

钉死版本、自托管，由伺服应用的那个进程一并伺服：

- `index.html`：静态，由库提供，不由应用作者提供。伺服进程把**页面路径**（没有扩展名、也不是一个真实文件）也交给它——深链与刷新靠这条：客户端先起来，再问生产者那条路径是什么页面（见「路由」）。有扩展名的路径仍按文件处理，缺文件就是 404，绝不回一坨 HTML 冒充模块。应用声明了自己的样式表时，伺服时在 `</head>` 前插进一条 `<link rel="stylesheet" href="/_reflux/app.css">`（ADR 0017），文件本身不动。
- SolidJS 的 ESM（core / web / store / h）按钉死版本 vendored，用**原生 import map** 加载。
- 一份 `VERSIONS`，记下锁定的上游版本与升版流程。

无编译靠 Solid 的两个免编译入口：`solid-js/h`（hyperscript，即 builder 模式）与 `solid-js/html`（模板字面量），都是 ESM，配 import map 直接跑；代价是响应式要显式写取值函数——壳本来就是手写响应式，正合适。

*为什么不用 CDN URL*：部署不再密闭——运行时依赖第三方主机、版本在脚下漂移、断网或纯本地场景直接失败。自托管代价是一个目录，换掉的是整类「什么都没改它却坏了」。
*为什么不用打包器*：它给消费方加一步，并摧毁本设计赖以成立的静态资产属性。import map 是平台自带的机制，不需要工具。

### 解释器

```
apply(frame):                       // frame 就是动作数组（壳时代还包在 {ev, content} 里）
  batch(() => for op in frame: apply_op(op))
```

（壳时代那版开头还有一行 `if frame.ev != "draw": log; return`——信封与 `ev` 闸在 2026-10-29 随 `Message` 一起离开渲染器；现在解不出的形状在解码处就被拒，不进 `apply`。）

结构放在 `createStore` 里（Solid 的代理 store，按路径追踪读取），在某个路径上的写只通知读了该路径的表达式——细粒度更新由此成立，不需要虚拟 DOM，也不需要客户端 diff。整批操作在 `batch()` 里应用，多操作帧在 DOM 看来是原子的。

### 组件分派

按 `type` 静态派发到组件表里每一项对应的实现——**一张写在代码里的表，不是运行时可注册的注册表**：没有 `register()`，加组件是改这张表（并同步规格与各 SDK），那点摩擦是刻意留的：它是词表不被稀释的机制。Rust/WASM 下封闭枚举是约束下的自然解；JS 能开放，所以这里的封闭**靠纪律与测试维持**，不靠类型系统——这是选 JS 要认的账。机制落在两处：构建期的 `spec == implementations` 相等断言，运行期的 `unsupported` 计数兜底（真漏了是可见的一块占位加一个计数，不是静默空白）。

### 本地态与响应式边界

组件的本地态是壳里的信号；从槽读到的数据经组件的渲染表达式订阅。两条边界：

- 本地态**永不上行**，除非组件声明了 `payload` 要带它。一次按键的光标位置不该依赖一次往返。
- 上行时机由组件决定（提交、失焦、节流、显式按钮），不由框架猜——这是杀掉「每次按键往返」的机制。
- 输入类组件的缓冲是这条边界的样板：只要用户还在编辑，壳就不覆盖已经敲进去的内容；失焦之后重新由槽值驱动。一次无关的槽写不该擦掉正在输入的字。

### 事件

壳在根节点按 `fire_events` 逐类挂一个委托监听器：插入与删除不产生逐节点监听器的翻动。命中规则是**最近的认领者拥有这次交互**——从事件目标向上找到第一个 `fire` 含该事件类型的组件宿主，所以容器不会吃掉子组件的事件；这个宿主没有 `bind` 的上行落点就什么都不发（它可能只是在看一个槽）。`submit` 由壳 `preventDefault`：提交是壳的职责，浏览器不该因此导航。

上行帧是 `{slot, id, data}`。`id` 取**认领该上行落点的那个节点自己的 id**，不是某个祖先的——行的身份要上行，就把行的 id 给行里的那个交互节点。`data` 按 `payload` 声明的顺序逐个取本地态，不多不少（声明是契约，不是提示）。本地态从 DOM 事实读：`input.value`、`select.value`、`checkbox.checked`、表单的 `fields`（子树里声明了 `source` 的字段，按 `source` 为键——槽名就是字段的地址，所以一次提交带上它持有的全部字段）、`rack.scrollTop`。

### 属性写入

走**每组件白名单**加取值域（枚举、字符串、数字、布尔、受检 URL）。永不接受线上设置：`on*` 属性、`srcdoc`、`formaction`、任何非 http(s) 的 URL scheme。生产者受信，但线上内容仍是需要解析的输入；白名单把注入面压到零，同时充当 SDK 的生成依据。

### 样式

样式是壳的（§组件词表）：生产者只选组件与变体，见不到 class 字符串。落地的形状沿 fluxen 那份样式框架：
自 fluxen ADR 0093（v0.8.8）起拆成两张表——`assets/trait.css` 只放通用 trait（任何页面 HTML 直接写也生效），
`assets/component.css` 放组件专属结构/皮肤，按组件自己的类选择；`www/index.html` 依次链 trait.css、component.css、reflux.css。
（下面几段记的是退休壳的样式框架 `crates/ui-assets/assets/trait.css` 与它的层序，仅作历史。）

- `theme` 是令牌层：颜色用 `light-dark()` 随 `color-scheme` 切换；圆角、间距刻度和边框合成
  （`--rx-border` 由宽／线型／色三件合成）都在这里。
- `base` 是原生元素默认与页面本身；`layout` 是布局原语（stack / row / rack / form 的 flex 与间距刻度）；
  `element` 是那几个自有原生元素外观的组件（input / textarea / select / checkbox / switch / button / link）；
  `style` 是外形、组件 chrome 与变体角色。
- 变体走两条通道，壳都不写内联样式：**枚举 → data 属性 → 层里改指一个令牌**
  （`[data-tone="danger"] { --rx-role: var(--rx-tone-danger) }`，组件读 `--rx-role`，于是「角色」只声明一次，
  这是 fluxen `.accent.border` 那个写法的同构）；**数据值 → 自定义属性**（进度条读 `--rx-value`）。
- `custom` 层占着位、没有文件：宿主侧的样式逃生门在今天的 reflux 是**应用样式表**（ADR 0017：`App(stylesheet=…)`，伺服在 `/_reflux/app.css`，链进页面并在 `trait.css` 之后）；这条层位记录的是退休壳的形状。

### 导航

（这一节是退休形态的记录：**拦截同源锚点**、四类放行、壳写 history。目标形态里没有锚点可拦——见「客户端 runtime」，地址栏由 runtime 从树里的路径标记镜像。）

同源链接点击、前进后退、地址栏改动都由壳处理：取路径、写 history、发 `reflux:nav` 上行，等生产者的新结构回来。这是壳唯一写 URL 的地方——漏掉它，任何导航都退化成整页刷新，细粒度全部作废。

落地的判据（四类**不拦截**，交给浏览器）：带修饰键的点击（Ctrl/Cmd/Shift/Alt——用户要的是新标签页）、中键、生产者标了 `external` 的链接、以及 href 不是同源的。其余同源点击一律拦截：`preventDefault`，URL 真的变了才 `pushState`（点当前路径不堆历史条目），然后上行 `reflux:nav`。`popstate`（后退/前进）是同一个请求，只是不写 history；地址栏手输等于一次整页加载，壳重新连接、hello 带上那条路径（T4 已落）。

`reflux:nav` 的 `data` 只有 `path`：路由契约是路径，查询串留在地址栏（浏览器写的那份）——`?x=1` 不进线上是**协议范围**，不是漏项。

## 路由

路由在生产者侧声明（由 SDK 提供形状），注册进一张按路径为键的表——匹配器只认那张表。

```python
app = App()                          # the table a page is declared on: this app's own

@app.page("/blog/{slug}", title="文章")
def post(ctx, match):
    return h.frame(...)             # 页面返回结构；match 是一次匹配：路径、参数、来自哪条声明

@app.page("/")                        # 别名：同一个处理器挂第二个路径，叠一个装饰器
@app.page("/posts")
def post_index(ctx, match):
    return h.frame(...)


@app.page                             # 不带参数：单页应用的那一页，连路由都不必声明
def only(ctx, path):
    return h.frame(...)
```

页面只有一种挂法：`@app.page(...)`，写进那个 app 自己的表（这个 app 要么是 `reflux.site` 里那个部署的 app，要么是 `create_app()` 造的一个）；没有模块级默认表，也没有裸 `@page`。页分散在 `demo_app.py`、`demo_chat.py`、`demo/page.py` 三个模块里时，它们不 import 应用（那样在 `python3 -m examples.X.demo_app` 下会得到第二份），而是由应用模块把 app 传进去、在 `register(app)` 里调用 `app.page(...)(page)`——同一个方法，只是挂的人不同。

- 路径挂在处理器上，声明与实现同处一地——没有一张要和代码对齐的中心清单，也就没有那份清单可以漂移的地方。
- 注册器就是按路径为键的字典：同一条路由登记两次不必靠查重规则去拦，撞键即报错。
- 装饰器是一次注册调用的语法糖（`route(path, handler=...)`）：装饰器形态把处理器原样交回（叠两个装饰器就是别名），显式形态交回那条 `Route`（循环里成组生成时用得上）。
- **路径语法两个记号**：`{name}` 吃一段（**不吃空段**，空段是尾兜底的事）；`{name:path}` 收尾兜底，吃剩下的全部、**含空段**（`/docs`、`/docs/`、`/docs/a/b` 都进它）。转换器只有 `path` 一个，要加第二个得先论证。
- **发现是 import 的事**：`discover(*packages)` 导入你给的一个或多个包并遍历其子模块，某模块导入失败即启动错误，跳过它不在选项里。**没有任何东西从文件名派生**——文件名只影响 import，不影响 URL；表里的"来源模块"是处理器写在哪，不是框架猜出来的。
- **匹配按一条明确的择优键**（四个词，先到先判）：`静态段数` 多者胜 → `不含尾兜底` 者胜 → `段数` 多者胜 → `捕获段数` 少者胜。静态压过 `{name}`、`{name}` 压过 `{name:path}` 都是它的推论。注册顺序不参与判定——结果不能取决于 import 顺序。
- 同一路径注册两次即报错，不做「后写覆盖」；两条**能匹配同一条具体路径**且**择优键相同**的形状（如 `/x/{a}` 与 `/{b}/y` 之于 `/x/y`），启动即报错——歧义不靠注册顺序解决，顺序是运气不是意图。键不同就让规则决定输赢（`/x/y` 与 `/x/{a}` 都匹配 `/x/y`，静态多的那条赢）。
- 请求路径按**逐段**百分号解码（`%2F` 不许裂段），静态段与捕获段都按解码后的文本比较。
- `layout` 是一个普通 callable：`layout(ctx, match, page)`，页面由它自己安排（没有 outlet、没有嵌套机制）。它**返回**包好的节点——它是变换，不是处理器，框架拿它的结果当这一页。`Match.resolve(ctx)` 把两者组成这一页的结构——导航那一侧只需要调它。
- **`@app.hooks.inspect("<path>")`** 把这张应用自己的声明以 JSON 发在 HTTP 上：路由（路径、来源模块、元数据字段）、上行落点（名字、`builtin`/`app`、来源 `module.qualname`）、槽名、已注册的口子、HTTP 挂点。处理器是门——它拿到整张表，可以拒绝（`(403, {...})`）、裁剪或包一层；不注册这个口子就什么都不发。source 列守着同一个规矩：写哪儿报哪儿。命令行曾有两个动词（`routes` / `dests`）打印同样的东西，删了——一份要人手工对齐的静态表，迟早与运行中的应用说的不是一回事。
  目标写法是显式的 `module:attr`，**不猜**（不试 `app`、再试 `demo`）——猜出来的约定没人找得到，错误信息直接说形状并停下。表里只有注册表本身，`calls`／`refused`／`log` 不进来：那是运行中的数字，混进「存在什么」会让新进程看起来像有数据。这条动词**没有 Rust 对应物**：注册表属于宿主（`App` 实例），不属于生产者的词表。

### 外框与 `routes` 槽

一个站点通常有**不随页面变的那一层**：标题、导航、页脚。把它交给框架重画一遍是浪费，也会让每换一页都闪一下。所以 `App(shell=…)`：

```python
def shell(ctx):
    return h.frame(
        h.text("示例站点", variant="heading-1"),
        h.loom(h.button("首页"), dest={"value": ctx.slot / "go" / "home"}, submit=["button"]),
        h.frame(slot={"value": ctx.slot / "routes"}, id="routes"),   # 页面就画在这里
    )
```

- 连接时的首帧是**一帧两条**：`create(shell)` 加 `set("routes", 页面)` —— 外框和首页一起到，客户端不会先看到空壳。外框绘制期缓冲的槽写（例如页面选项、侧栏列表）不在这一帧里：`_compose` 把它们作为 seed 列表单独返回，`_draw` 在结构帧之后作为独立帧发出，所以结构帧对同一路由是纯的（可缓存）。
- 之后的每一次页面切换只写 `routes` 槽（`set`），外框不再出现在帧里。**这是唯一被改写的操作**：页面自己的 `create` 落成 `set("routes", …)`，其余操作（顺手播种的槽）原样跟在后面。
- 槽名 `routes` 是框架保留的（`protocol.ROUTES_SLOT`），但读取器由**提供外框的那一方**写——外框是应用的视图（没给时是框架的默认视图），框架只往这个名字里写。所以「槽名归供应基础视图的一方」没有破例：声明在这里，写入在那里。
- 外框没给，框架给默认的那一个（`reflux/app.py` 的 `default_shell`）：一个撑满视口的 `frame` 加一个读 `routes` 的 `frame`。于是「外框」不是一个可选模式，而是页面到达客户端的唯一落点——`routes` 这个槽名在每个应用里都出现。`demo_app` 声明了自己的外框（导航 + `routes` 读取器），因为它有三页；不声明外框的应用得到默认那一个，形状一样，只是没有导航。
- 页面**必须产出结构**（一个节点，或自己的 `create`）：没有结构就抛错，否则槽里还留着上一页，客户端看起来一切正常，直到有人点一下。
- 客户端陈旧触发的重同步会**连外框一起重发**（清掉「外框已画」的标记再画），丢帧的客户端可能正是没收到那条 `create` 的那一个。

**页面粒度与槽粒度是两条不同的路。** 页面树是低频的结构，槽里的值是高频的状态：计数器、流式回答、列表增删都走 `Signal`／`VirtualSignal` 绑槽的 `set`／`append`／`patch`；换页、换上下文（用户、选中的会话、权限）这类动作重跑页面函数，把整棵页面 `set` 进 `routes`。不把页面切换也拆成逐槽细粒度更新，原因是：

- 页面函数是页面结构的唯一来源。要让服务端直接发局部结构变化，要么先重画整棵树再做服务端 diff，要么要求页面把每个动态区域都声明成槽、由每个 handler 维护——前者是被否掉的服务端重渲染路线，后者漏写一处就页面与状态脱节。
- 浏览器端 diff 同样被否掉：每回合发整棵树带宽是 O(树)，diff 落在最慢的一侧；下行本来就是操作增量，虚拟 DOM 是冗余的。
- page turn 是明确的结构替换：页面子树里的输入草稿、焦点、滚动和模块内部状态会一起换掉，这是接受的代价；需要保留的高频状态放进槽或 island 的 signal。结构变化低频（实测一次翻页 2 709 B），槽操作高频（实测 `set`／`append` 各 1 条 DOM 变更）。
- 这里的细粒度粒度是**槽**，不是节点字段：`set` 重写整个槽，列表槽按行 `append`／`remove`／`move`，要改槽内单个位置才显式用 `patch` 的 JSON Pointer。

**路由切换就是客户端 runtime 请求一次新结构**（`reflux:nav` → 匹配 → `create`，回来的那帧里还带新的路径标记）：结构是低频的，这条不违背「服务端不画界面」。深链也一样靠 hello 带路径，代价说白：没有服务端渲染，深链要多等一次连接往返才出界面——是延迟，不是错误（**这一次往返的毫秒数未测量**，见 `docs/PERF.md` 末节；要和服务端渲染的形态并列才有结论）。

落地的那一侧是 `@app.page` 这条路：页面**返回**它的结构，`markers.page` 那一层由框架包在外面（地址与标题取自声明的 `path`／`title`，需要不同就在 `ctx.page(...)` 上给），画什么由处理器决定，怎么进槽由框架决定。另一条路是手动：`@app.on` 的处理器用 `ctx.page(*content)` **画出**同一页——事件驱动里返回值哪儿也不去，所以那一侧只有画这一种说法。两条路的产物落在同一个包装上（`routes.page_of`），一个处理器只能选一种，**两个都做即启动错误**——结构会被重复或被默默挑一个，都不该靠猜。单页应用用不带参数的 `@app.page`，连路由都不必声明。匹配不到、又没有 `{rest:path}` 兜底时，框架回**内置 404 结构**（用写入层搭的一个 spec 合法节点）——想自己 404 就注册一条尾兜底路由，它是一次普通匹配，按规则赢。

深链与刷新还要求**伺服进程把页面路径交给客户端**：路径没有扩展名、也不是一个真实文件时，回 `index.html`（客户端起来之后再问生产者那条路径是什么页面）。没有这条，`/blog/x` 会 404 到客户端都起不来，整类深链直接不成立。

## 设备与身份

一个连接一个**设备**：设备持有它的地址（路径与查询串）、业务挂在它上面的数据、它要推送的目标——不持有界面状态，也不持有整棵组件树（那是壳的）。一百台设备就是一百份小记录。

- **设备就是连接，不是用户**：一个用户可以同时握着几台（一个标签页一台，手机又一两台），它们之间共享什么、怎么合并，是业务自己的账，框架不参与。所以框架里没有「会话」这个更上层的概念——多出来的那一层只会替业务做它自己的决定。
- **连接无条件建立、允许匿名**；身份是连接之后的一次普通上行，不是握手前的检查：TLS、限流、IP 信誉在网关与边缘，框架不拦连接。
- **认证是框架的，证明与界面是部署的。** 应用用 `App(auth=Auth(verify=…))` 声明自己要门；`verify(ctx, credentials, mode)` 是唯一必须写的可调用——验一份凭据（自己的行、外部 IdP、LDAP 都行，框架不看），返回 user id 或 `None`；`view(ctx, state)` 画登录面（不写就用框架自带的那一屏）；可选的 `store` 让 token 表活过重启（三个可调用 `load` / `put` / `drop`；不接就是内存，重启即登出）。三个动词 `reflux:login` / `reflux:signup` / `reflux:logout` 由框架提供、带保留前缀，应用注册同名是启动错。**没有 `auth=` 的部署没有门、也没有这三个动词**——不是宽松，是不存在：那一帧会被当成未注册的名字据掉。
- **门写在声明上**：`@app.on("vault.secret", auth=True)`，和事件名同一条语句，因为写两遍的名字会有两个答案。门在 `App.handle` 里、`check_uplink` 之后、`dests.dispatch` 之前，读的就是派发本来要做的那一次查找；匿名连接的 gated 帧**根本到不了处理器**，应用连「有人试过」都不知道——所以是框架自己把登录面画进 `auth` 槽，不需要再发一条事实去告诉应用。**`auth` 槽只装登录面本身**：登录成功时框架把它清空（空槽即关，模态 `frame` 可以把 `open` 绑到这个槽，空即隐藏），凭据标记改走独立槽 `TOKEN_SLOT`（`reflux:token`，由声明了认证的 shell 用一个 `display: contents` 的读槽渲染）；两者分开，登录面才能用自己的非空/空状态当显隐，而不用再发明第二个开关。
- **token 存在的唯一理由：刷新是新的连接。** 登录时框架铸一个 32 字节不透明串，作为 `reflux:token` 标记下行（放到 `TOKEN_SLOT` 里；运行时是唯一能读下行的一侧，而它只认保留 id 的节点），浏览器存着，`hello` 时带回来；服务端在画页之前认领它，所以重连的首帧就已经知道是谁。查找即刷新，闲置窗口（默认 30 天）到了就地删；`logout` 删行、解绑，并用**空标记**通知浏览器（节点不出现等于什么都没说）。
- **凭证不进日志**：`App.log` 里 `login` / `signup` 的 `data` 抹成 `«redacted»`，`hello` 里的 `token` 同样。下行那一半带 token 是设计本身（那就是投递），入站那一半永远不带。
- **业务数据仍挂 `device.data`**，但 `user` / `token` 两个键是框架写、框架读的，应用只读。应用自己的东西要跟着认证状态走，就在页面绘制里按 `ctx.data.get("user")` 决定——槽会活过一次 `create`，所以登出后重画时必须自己收（参考应用的 `secret` 就是这么做的：写的时候记一笔，匿名重画时清掉）。
- **恶意连接不是业务层的事**：TLS、限流、IP 信誉在网关与边缘；框架只管两件——这条连接还活着吗，这台设备上挂的是什么。它能提供的就是 `app.device(id)`（按 id 取一台）与 `app.evict(id=… | where=…)`（踢掉，走断开那条路）。
- **重画归设备。** 页面本身是 app 提供的，动作是设备的：`device.draw()` 按它站着的地址重画一页（外框模式下只写 `routes` 槽），`device.go("/chat?tag=a")` 是「换个地址再重画」——和客户端一次 `reflux:nav` 同一个动作，区别只在于客户端没问过；地址栏照样跟着走，因为页面自己带着路径标记。`go` **不**抛 `location`：那个事件说的是「客户端导航了」，服务端自己移动一次不该被听成两次。app 侧只留私有的 `_draw(device)` 给 hello／nav／resync 用。名字别和退休的 `Device.draw(*ops)` 混——那个发送动词现在是 `emit`。
- **心跳与判死**：WS 长连接会留半开连接——客户端不见了、TCP 没关，断线事件永远不会来。按固定间隔（默认 10s）发协议层 ping，超过阈值（默认 30s）没有入站活动就判死：告知、**关掉 socket**（只关描述符唤不醒阻塞在 `read` 上的线程，`shut`+`down` 才行）、从表里删。设备表只在断线、判死与驱逐三处删，且按连接身份删——没有线程能删掉不属于它的设备；判死那条先出表、再记账，所以同一台设备不会被计两次（`dead` 与 `reclaimed` 是两种不同的收场）。
- 设备表与计数在应用上（`issued` / `reclaimed` / `dead`），要看现在的连接用 `App.live()`（快照）或 `App.device(id)`；日志里每个生命周期带设备 id（短随机，只为可读，不是安全边界）。

**刷新之后还是同一个人**（token 在浏览器里，`hello` 带回来），但界面工作态仍归渲染器：回来的是一页新结构，不重放交互中途的状态。这两件事以前被混成一条「刷新回到初始」——现在分开说：身份跨连接，视图状态不跨。

## HTTP 侧：一张挂载表

页面之外的那一半（socket、健康检查、别人的回调）是**一张路由表**，socket 也在里面：

```python
app = App()

@app.mount("/health")                           # 装饰器：声明贴着处理器
def health(request):
    return "ok"                                 # Request 进，Response / (status, body) / 正文 出

app.mount("/assets/chart", path)                # 一个目录：按文件逐个发，不经过任何 callable
app.unmount("/ws"); app.mount("/socket", CHANNEL)   # 通道换个路径
```

- 默认表是 `{"/ws": CHANNEL}`——socket 是一条普通路由，不是服务器的特殊情况：`server.py` 里唯一的区别是一处 `is` 判断（表项是 `CHANNEL` 就升级，否则当 callable 调），`WS_PATH` 那个常量因此退休。
- `App.mount` 有两种写法，同一张表：`@app.mount("/health")` 挂在处理器上方（返回函数本身，名字照旧绑定），或 `app.mount("/health", handler)` 平铺。第二个参数是 `str`／`Path` 时是目录，是 `CHANNEL` 时是通道——`mount(path)` 单参数只能是装饰器，所以通道要写全 `mount("/socket", CHANNEL)`，不留「空参数就是通道」的暗号。撞键即报错（与路由表同一条规矩），`App.unmount(path)` 移走；换路径 = 先移后挂。
- 用户路由拿到只读的 `Request`：`method`、`path`、`query`（重复键保留全部值）、`headers`（键已小写）、`peer`、`body`、`user`（`X-Reflux-Token` 头对照 `app.tokens` 解析，匿名时 `None`）。答回去可以是 `Response`、`(status, body)` 或正文本身；`None` 是 404；处理器抛异常 = 500 且服务器继续服务——业务的缺陷是业务的。
- **表项可以是目录**：`app.mount("/assets/chart", path)` 把那棵目录树挂上去，服务器按文件逐个发（前缀匹配长的那条优先）。页面的模块与模型是文件而不是路由——图表模块、3D 模块、`.glb` 都走这一条，页面因此不必把它们塞进一个 callable 里自己解析。
- 这一层刻意薄：reflux 不是 HTTP 框架。要模板、中间件栈、静态站点，把请求交给真正的服务器；这里只留「同源的一个路径，几个函数」。

### 应用样式表（ADR 0017）

`App(stylesheet=…)` 让应用声明一份自己的 CSS：框架把它伺服在 `/_reflux/app.css`（`APP_CSS_PATH`），并在伺服 `index.html` 时把 `<link rel="stylesheet" href="/_reflux/app.css">` 插到 `</head>` 之前——排在 `trait.css` 与 `reflux.css` 之后，所以同层的规则后出现者胜，不用 `!important`。没声明就没有链接、也 404 这条路径；文件不存在在 `make_server` 时即报（与目录挂载同一条）。页面文件不动，根路径与深链回落走同一条注入路径；目录挂载自己的 `index.html` 不注入。下游的 reSKILL 把这一项放进 `[reflux] stylesheet`。

### 上传（`upload` 字段与两条接缝）

fluxen 的 `upload` 字段（ADR 0074）只画控件和记录信封，字节不走 wire：它调用页面的 `hooks.upload(file, {id, signal, onProgress})`。reflux 作为宿主提供两种互斥模式（ADR 0011、ADR 0014），框架只定接缝与启动配置形状：

- **服务端接缝** `reflux.upload`（点树里的点，`uniq`、`mode = "read"`）：`@app.hooks.reflux.upload` 挂在 `async def handler(request, file) -> JSON | Response` 上。`file` 是 `UploadFile(name, content_type, size, body, id)`；`request` 是 HTTP `Request`，`request.user` 由 `X-Reflux-Token` 头解析。可 JSON 序列化的返回值成为记录的 `value`；`Response` / `(status, body)` 原样发出（拒绝显示在字段并保留旧记录）；异常是 500。注册时 `Hooks.on_add` 把 `UPLOAD` 哨兵按 `UPLOAD_PATH`（`/_reflux/upload`）挂进 `App.mounts`（与 `CHANNEL` 同构，可 `unmount` + 重新 `mount` 移动）；没有接缝就没有路由。`server.py` 解析 multipart（`file` 与可选 `id`），`App(max_upload=32 MiB)` 设置 aiohttp `client_max_size`。
- **直传签名接缝** `reflux.upload_sign`（同样 `uniq`、`mode = "read"`）：`@app.hooks.reflux.upload_sign` 挂在 `async def handler(request, payload) -> JSON | Response` 上。页面先 POST JSON `{id?, name, size, type}`，框架校验是 JSON 对象（非 POST 405、非法 JSON/非对象 400），把 `Request`（含 `request.user`）与 payload 交给接缝；返回 JSON 是签名答案：`url` 必填，可选 `method`（默认 `PUT`）、`headers`、`credentials`、`key`；`Response` / `(status, body)` 透传，异常是 500 `the upload sign handler raised`。注册时把 `SIGN` 哨兵按 `UPLOAD_SIGN_PATH`（`/_reflux/upload/sign`）挂进 `App.mounts`，可移动。框架不知道 S3/OSS 或签名算法。
- **启动配置三态**：`BOOT_PATH`（`/_reflux/boot`）的 `upload` 项是 `{"url": <路径>}`（服务端接缝）、`{"sign": <路径>}`（直传签名）或 `null`（字段禁用）。两种接缝同时声明是注册错误——页面只有一个 `hooks.upload` 适配器，不静默挑一个。
- **页面钩子**：`www/static/reflux.js` 的 `bootOptions()` 在 `mount()` 前读启动配置：`url` 安装 multipart 适配器（XHR multipart POST、进度、abort、同源 cookie、token 头）；`sign` 安装 `signedUploadAdapter`（POST 签名 JSON 带 token/abort → 拿 `{url, method?, headers?, credentials?, key?}` → XHR 把原始文件按 method 直发 `url`，带 headers、进度、abort → 2xx 后 `key` 存在 resolve `{key}`，否则 resolve 响应体，空为 `null`）。两条路径的拒绝都是 `upload failed: HTTP <status> <tail>`；无上传配置时钩子缺席，渲染器禁用字段。
- **S3/OSS 扩展**：`extensions/s3_upload`（`ext.toml` + `extension.py`）实现 `reflux.upload_sign`：配置 `bucket` 必填，`prefix`/`region`/`endpoint_url`/`path_style`/`expires`（秒，默认 600）/`require_user`（默认 true）可选，`extra=forbid`；凭据走 boto3 默认链（缺 boto3 提示 `pip install reflux[s3]`；OSS 用 `endpoint_url` + `path_style` 走 S3 兼容接口）。handler 校验 payload，`require_user` 且无 `request.user` 答 401 `sign-in required`；对象 key 服务端生成 `<prefix><uuid4hex>-<安全化 basename>`（不接客户端 key）；`generate_presigned_url("put_object", Params={Bucket, Key, ContentType}, ExpiresIn=expires)`；返回 `{url, method:"PUT", headers:{"Content-Type": ...}, key}`。presigned PUT 绑 `Content-Type` 但不硬限尺寸（声明的 `size` 只做校验；硬限要 PostObject policy 或桶策略）。`s3_cache` 是快照 blob 存储，与上传无关。完整用法（配置字段、页面流程、桶 CORS、认证、排错）见 `extensions/s3_upload/README.md`。

一个 `loom > upload(tag="doc")` 与其他字段同帧上行 `{doc: {name, size, type, value}}`。决定与后果见 `docs/adr/0011-upload-is-a-field-and-a-host-seam.md` 与 `docs/adr/0014-upload-can-be-direct-to-object-storage.md`；验证在 `tools/gate_upload.py`（11 条真 Chromium，覆盖服务端接缝与直传两条路径）与 `tests/test_upload.py`、`tests/test_s3_upload.py`。

### 快照缓存（hybrid 与 static 模式，`docs/ideas/static-materializer.md`，2026-12-18）

部署模式在 `App(mode=...)`：默认 `dynamic`（纯 socket）；`hybrid` 增加每路由的结构帧缓存，下行首帧从 HTTP 取，随后 WS 接上；`static` 只用 HTTP 帧入口与 POST 上行（没有 WS 通道）。缓存单元是**结构帧**（`create(shell)` 加 `set("routes", page)`；壳绘制期缓冲的槽写被分离为结构帧之后的 seed 帧，不进缓存），槽值写（信号种子、命令式写）不进缓存；缓存键 = 路由模式 + 参数值（逐级嵌套）+ 声明纳入的 query。

- **声明**：路由 meta，`@app.page(..., pure=True)` 或 `pure={"query": ["page", "sort"], "mod": 100}`（`reflux/snapshots.py` 的 `pure_policy`；未知键或非法 mod 在 `make_server` 校验时启动即报错）。`query` 有三种取值：缺省或 `False`（query 不进键）、`True`（整串 query 进键，旧语义保留、不推荐）或参数名列表（只有列出的参数进缓存键，未列出的参数不进键；名字校验为非空字符串且不可重复，空列表等同 `False`；声明名排序后存进策略）。判据是同一公开键下结构帧字节相同（跨请求/跨用户/跨实例）；允许读库，隐私靠匿名物化与键无用户维度，用户相关值只走槽。island 同样可声明 `@app.island(pure=True)`（或 `{"mod": N}`）成为片段缓存条目。键准入的其余部分（未准入不物化、物化预算、失败键负缓存、出生检查开关）见 ADR 0015，尚未落地。
- **物化**：`SnapshotCache.resolve(path, query)` 用匿名 `_SnapshotDevice` 走 `App._compose`（`app._draw` 与缓存共用同一条组合路径），只收 `drew=True` 的帧；结构帧过 `ingest.check_frame`，按 `cache_codec` 编码口径（默认 `acc` 二进制；`json` 时 `json.dumps(..., ensure_ascii=False)`）算内容摘要（sha256 截断到 16 字节，base64url，22 字符）；出生检查再画一次比字节，不一致记 `mismatches` 与 `snapshot birth check` 日志（首帧仍存）。404（未匹配或没画东西）、异常不写条目；同键并发单飞。static 模式物化时额外检查结构帧里的非保留 `sink.dest` 必须是已注册的命名落点，否则拒绝缓存该路由（闭包落点无法在启动时枚举）。
- **存储接口**：`BlobStore`（`put_if_absent`/`get`，没有 `exists` 验证口；`LocalBlobStore` 落 `<digest><ext>`、temp+rename；`MemoryBlobStore` 测试用）与 `RouteIndex`（`lookup`/`put`/`batch`/`entries`/`clear`；`MemoryRouteIndex` 每路由一棵嵌套字典、LRU 封顶 4096）。默认目录 `.reflux-cache/`，可用 `App(cache_dir=...)` 指定；缓存块默认用 `acc` 二进制（`App(cache_codec="json")` 切回 JSON；后缀 `.acc`/`.json` 与 Content-Type 随 codec 变化）。
- **HTTP**：`GET /_reflux/frame/<path>`（`FRAME_PATH`）→ `302` 到 `/cache/<hash>.acc`（短缓存 `public, max-age=30`，带 `X-Reflux-Hash`）；`GET /_reflux/page/<path>`（`PAGE_PATH`，hybrid 页内导航入口）→ `302` 到页面半段的内容寻址块 `/cache/<pagehash>.acc?structure=<fullhash>`（页面半段 = 完整结构去掉根 `create(shell)`，也按自身内容摘要存为不可变 blob；302 带 `X-Reflux-Hash` 完整结构哈希、`X-Reflux-Page-Hash` 页面半段哈希、`public, max-age=30`；`structure` 查询参数只为让跟随重定向的客户端拿回完整结构哈希做重连 hello 对齐）；`GET /cache/<hash>.acc`（`CACHE_PATH`）→ `public, max-age=31536000, immutable`，`<hash>` 在 HTTP 边界按 22 字符 base64url token 解析一次（`protocol.parse_digest`，内部生成值不重复校验），字节即被摘要的字节（`cache_codec="acc"` 默认，`application/octet-stream`；`cache_codec="json"` 则为 `/cache/<hash>.json`、`application/json`；完整结构块与页面半段块共用该命名空间）。非 pure/未知路径/动态模式答 404。`/_reflux/boot` 的 `snapshot` 项给出 `entry`、`mode`、`manifest`、`fragment`（hybrid 另给 `page`，static 另给 `uplink`）；普通页面响应仍是 `no-cache`（`prepare` 只补缺省头）。
- **为什么入口是 302，不是直接 200 发 acc**：客户端/浏览器只知道路由地址（如 `/xmh/goods/45162`），不知道当前内容的哈希；该地址的缓存可能已存在、可能还没物化，而且数据变化后同一地址对应的哈希会变。所以地址入口只能是可变指针：服务端按路由索引查到当前内容哈希（miss 就先物化），再 `302` 到 `/cache/<hash>.acc` 或 CDN 的不可变 URL。若入口直接 `200` 返回 acc，响应 URL 是可变路由路径，只能短 TTL 缓存或 purge，CDN 命中也会落回源站的动态路径，内容字节享受不到“按哈希永久缓存、新内容新 URL”的语义。`302` 把“可变地址解析”留在源站（可被 CDN 短缓存 30 秒），“内容字节”交给哈希 URL 长缓存；即使页面预知自己依赖的某些哈希，任意参数路由、冷缓存、失效后的新版本仍需要沿路由地址查一次，所以统一的形态是地址入口 → 302 → 内容块。首屏 `/_reflux/frame/<path>` 与页内导航 `/_reflux/page/<path>` 都遵循这条规则；页面半段的 Location 额外带 `?structure=<fullhash>`，只是给跟随重定向的客户端保留重连 hello 所需的完整结构哈希。
- **片段缓存（pure island，ADR 0012）**：`@app.island(pure=True)` 的 island 在纯页面的 hybrid/static 模式下不内联展开；`h.island(...)` 放一个槽绑定占位 `frame(slot={"value": Slot("__fragments__.<name>.<hash>")})`，并把 `{slot, island, key, props}` 记进当前绘制的片段收集器；片段身份 = island 声明名 + props 的 canonical JSON 的内容摘要（不含页面路径/放置 key），纯 island 的 `IslandScope` 也用同一命名空间。页面物化时逐片段在匿名 `_SnapshotDevice` 上调用 `render_fragment`，写一帧 `[set(slot, node)]`，按自身内容摘要存独立 blob（同一 `BlobStore`/codec，出生检查同样比字节），索引放在独立的 `SnapshotCache.fragments`（route `fragment:<name>`，键为 hash）；同一 island 同 props 跨页面共享片段 blob。hybrid 实时绘制仍会调用片段组件一次（丢弃返回树）以登记视图并发初始槽种子；纯 island 目前拒绝闭包落点（只能用命名 `dest`/`Slot`），嵌套的纯 island 先内联展开（多层片段依赖图是开放问题）。只要页面含片段占位，`static_page_ops` 就视为动态页（需要实时播种），不会再跳过 `_compose`。`app.snapshots.delete_fragment(name, key?)` / `delete_route("fragment:<name>")` 删片段索引，`clear()` 同时清页面与片段索引；片段条目进入同一套后台审计与自适应时间因子；缓存中的旧片段 blob 留在原处。
- **片段 HTTP 入口**：`GET /_reflux/manifest/<path>[?query]`（`MANIFEST_PATH`）返回 `{"fragments": [{"slot", "island", "key", "entry"}]}`（`public, max-age=30`；空清单返回 `{"fragments": []}`；非 pure/未知地址 404），`entry` 为 `/_reflux/fragment/<quoted name>/<hash>`；`GET /_reflux/fragment/<name>/<hash>`（`FRAGMENT_PATH`）是短缓存 `302` 到片段内容块 `/cache/<hash>.acc`（`X-Reflux-Hash`，与页面帧同一条 302 规则）。`/_reflux/boot` 的 `snapshot` 同时给出 `manifest` 与 `fragment` 路径；客户端在页面帧落地后拉清单、并行 fetch 片段块并 `push`（导航用 generation 丢弃迟到片段；失败保留占位）。
- **版本对齐（hybrid）**：客户端在 hello 的 `data` 带 `snapshot: <完整结构哈希>`（`_on_hello` 收、`_draw` 消费）；`_draw` 组合后用同一字节口径算哈希，与承诺相同则跳过结构帧（种子帧在组合过程中已发出），不同才发整帧。页内导航时客户端在 `reflux:nav` 的 `data` 带 `snapshot: <页面半段哈希>`：`_on_nav` 取缓存页面 `page_info` 比页面半段哈希；若页面只有静态 `set routes`（无槽绑定、无 sink）则缓存页就是全部，服务端只记录新位置、清掉页面落点并宣布 `location`，不跑页面 handler 也不发帧；若有动态槽则仍走一次 `_compose` 补种子/落点，但 `_draw` 用页面半段哈希比对并跳过结构帧。哈希不匹配或非 pure 路由回退到实时绘制。`Device.snapshot` 在 hello 时存完整结构哈希、在 nav 时存页面半段哈希，`tests/fakes.FakeDevice` 同步。
- **客户端**：`reflux.js` 的 `bootOptions` 选传输并以 `mount({codec, hooks, transport})` 交给 fluxen（fluxen 自 v0.7.13 起没有内置 socket，也不再认 `hooks.open` / `path` / `query` / `policy`——socket 归宿主的传输）：dynamic 模式用 `socketTransport`（按 `BOOT.path`/`BOOT.codec` 开 socket、重连带退避、每次 open 经 `ui.send` 发 hello），hybrid 的 `snapshotTransport` 在 WS open 时经 `ui.send("reflux:hello", {path, query?, token?, snapshot})` 发 hello、重连带退避；首帧 fetch `/_reflux/frame/...` 后先 `push` 字节再连 WS；`emit` 在 socket 未开时排队。hybrid 的同源链接点击（含相对 href，按 `document.baseURI` 解析）被 `start(ui)` 拦下：`pushState` 后 `snapshotTransport.navigate` 先 fetch `/_reflux/page/<path>[?query]` 并跟随 302 到页面半段哈希块（不重建 shell、不整页刷新），从最终 URL 的 `structure` 参数取回完整结构哈希、从页面块 URL/头取页面哈希，把页面半段 `push` 到现有壳上，再把页面半段哈希带进 `reflux:nav`；取不到缓存才回退到服务端实时绘制。static 的 `staticTransport` 只 fetch 结构帧并 `push`，`emit` 串行 POST 到上行端点，响应非空动作列表再 `push`；静态模式 `start(ui)` 不装 SPA 导航监听（链接交给浏览器整页加载）。
- **审计**：比对在后台任务中运行（周期循环 `_audit_loop` 用 `audit_due()` 按每个键的到期时间选条目，或 `mod` 命中采样按 key 排队 `_schedule_audit`），不阻塞当前请求；命中请求始终返回当前缓存哈希，审计结果只用于告警和停用后续请求。页面条目与片段条目走同一张审计面（`_audit_key` / `_audit_fragment_key`）。每个缓存键有时间因子（初始 1.0，边界 1/1024..1024）：验证成功 ×2（下一次间隔拉长），失败（不一致/空画/异常）÷2（下一次间隔缩短）；`audit_interval_for(key) = audit_interval × factor`，验证间隔与因子正相关；新物化条目 `_wake_audit` 唤醒循环。`audit_once()` 保留为强制审计（测试/运维，跳过到期判断）。不一致只告警不改缓存：旧块保留，`mismatches += 1`，同路由按 `warn_interval`（默认 60s）限频记一行 `snapshot audit: {...}`（含 route/path/key/old/new/diff，diff 是首个不同节点的 JSON-pointer）；同路由累计 `disable_after`（默认 3，`App(audit_disable_after=...)`）次后路由进 `disabled`，之后 `resolve`/`resolve_fragment` 返回 None。
- **失效与 CDN 读取**：`app.snapshots.delete(path, query?)` 删一条路由键，`delete_route(pattern)` 删整个路由模式的键并清掉审计状态（被停用的路由重新启用），`delete_fragment(name, key?)` 删一条或整个 island 的片段索引，`clear()` 清空页面与片段索引；只动可变索引，不可变块保留（缓存中的 30s 302 还可能指向旧块；新内容产生新哈希，CDN 不需要 purge）。`SnapshotCache.set_cdn(base, prefix)` / `cdn_base`/`cdn_prefix` 让 `blob_url(digest)` 返回 `<base>/<prefix><hash><ext>`，帧入口 302 用它；未配置时仍回退 `/cache/<hash><ext>`。`extensions/s3_cache`（扩展形态，需 `pip install reflux[s3]` 的 boto3）把 `blobs` 换成 `S3BlobStore`：对象键 `<prefix><digest><ext>`（`prefix` 为配置的 S3 前缀，可带斜杠）、put 带与 codec 匹配的 `Content-Type`（acc 为 `application/octet-stream`，json 为 `application/json`）与 immutable `Cache-Control`、`get` 走 S3（写侧 `put_if_absent` 可做去重，读/查表路径不做存在性探测）；CDN 只作回源缓存（origin-pull，必须与 S3 或本地存储一起用，不做推送/预热；索引条目是 blob 存在的权威记录，缺失由实际下载回答 404，ADR 0013）；配置 `bucket`/`cdn_base` 必填，`prefix`/`cdn_prefix`/`region`/`endpoint_url`/`path_style` 可选；动态模式加载报错。多实例共享桶与 CDN、每实例内存索引；`delete` 只作用于本实例索引（多实例要逐实例失效或换共享 `RouteIndex`）。
- **验证**：`tools/gate_snapshot.py`（13 条，真 Chromium：hybrid 首帧/种子/跳过结构帧/点击 WS/相对链接缓存页内导航不整页刷新且静态页不重跑 handler、hybrid 与 static 的片段加载；static 无 socket 渲染/点击 POST 更新槽/零 console error）；离线 `tests/test_snapshots.py`、`tests/test_fragments.py`（16 例）与 `tests/test_s3_cache.py`（含默认 acc 与 `cache_codec="json"` opt-in、假 boto3 的 S3 前缀/CDN Location/失效与配置拒绝）。

## 宿主事件

三个名字是**宿主**的，不是线上的地址：`connect`（hello 落地）、`location`（客户端导航了）、`disconnect`（设备结束）。它们注册的方式和别的名字一样，形状也一样（`handler(device, frame)`，`frame.data` 带地址）：

```python
@app.on(app.slot / "connect")
def on_connect(device, frame):
    device.emit(wire.set("hello", h.text(f"来自 {device.path}")))

@app.on(app.slot / "location")
def on_location(device, frame):
    print("客户端走到了", frame["data"]["path"])

@app.on(app.slot / "disconnect")
def on_disconnect(device, frame):
    print("走了", device.id, frame["data"]["reason"])   # reason: "closed" 或 "dead"
```

纪律四条：

- **客户端不能发它们**：入站校验整帧拒收（`ingest.check_uplink`），所以「我连上了」「我要去 /x」不能由帧伪造——`connect` 只在你真的连上时响，`location` 只由 runtime 的 `reflux:nav` 触发（浏览器已经把地址栏换了）。
- **先画，再通知**：`connect` 在首帧入队之后 raise，`location` 在那一页画完之后 raise。处理器里再 `emit` 的帧落在一张已经存在的页上，不会压在它之前、也不会被它盖掉。
- **`connect` 一个设备只响一次**（再来一帧 hello 只是重画），`disconnect` 也只有一个赢家：读线程与心跳看门狗都走同一处出表代码，先到的那次 raise。
- **没人在听不算拒收**：这三个名字大多数应用一个都不注册，`announce` 找不到处理器就静默返回，不计数、不记日志。

**为什么没有一条下行的 `location` 事件。** 一帧是动作列表，里面没有放事件的位置；生产者的「换个地址」用的是那个 `reflux:path` 标记（页面里写的，runtime 镜像进地址栏）。给它另造一条下行通道，等于在「一个 socket 一套帧定义」上开第二类帧——不值当，那件事已经有一个说一不二的地方了。

## 失败模式

| 情况 | 行为 | 归属 |
|------|------|------|
| 指针未命中／命中非容器／补丁后形状不合法 | 丢掉该操作、带路径记日志；同帧其余照常应用 | 渲染器（`warn`，不带计数） |
| 帧早于 `create` 到达 | 新形态里没有「还没有树」这个状态：渲染器起手就有一棵空 layout，未命中的 patch 就是未命中（上一行） | 渲染器 |
| 未知组件类型／属性／取值域不合法 | 构造期就拒（`parse` 与共享闭集抛），服务端入站校验再拦一道、计数、设备保留；**绕过 SDK 直连的生产者没有构造期那一道**——accrete 刻意不拒未知字段，那边是静默丢弃 | SDK ＋ 服务端（渲染器不管） |
| 一帧的操作数超过 `max_ops_per_frame` | 整帧拒收、计数——上限来自我们这一侧（一处定义：SDK 的 `draw` 边界大声，服务端入站校验再拦一道）；渲染器没有这个上限 | SDK ＋ 服务端 |
| 未注册的落点 | 拒收、计数、记日志；绝不动态派发 | 服务端（注册表在生产者侧） |
| 上行帧发往 `connect` / `location` / `disconnect` | 整帧拒收、计数、记日志——宿主事件没有线上地址，客户端不能伪造「我连上了」或「我去过 /x」 | 服务端（入站校验） |
| 上行帧的键集或 `id` 形状不合法（未知字段、`id` 不是非空字符串、缺 `data`） | 整帧拒收、计数、记日志（设备／路径／原因）；注册表根本看不到它，设备保留 | 服务端（入站校验） |
| 事件载荷缺少声明的字段 | **不适用**：送什么由组件自己定（输入送它的值、`loom` 送它打的包），我们不声明也不校验 | — |
| 处理器抛异常 | 带落点与 traceback 记日志；设备保留；客户端停在最后一次成功应用的状态 | 服务端 |
| 生产者侧非法结构（属性不合法、一段数组里行 id 重复） | 发送之前就报错——在边界上大声，绝不把缺陷静默带到客户端；同一帧里给同一个列表槽追加同一个行 id 也在这里整帧拒收（渲染器只会丢掉第二条并 `warn`，那是半个回合）；同一个列表槽里 `append` 一个已有的行 id，渲染器也会拒（`warn`）；跨帧的行身份冲突只有应用认识那份列表，归应用 | SDK（大声）＋ 服务端（入站）＋ 渲染器（`warn`）＋ 应用 |
| 慢客户端 | 出帧队列**在入队时**有界（`App(outbox=256)`）；溢出丢中间帧（留首帧与最新）、标记设备陈旧、计数；应用的 flusher 在队列排空且陈旧时用一帧 `create` 重同步 | 服务端 |
| 半开连接（客户端消失但 TCP 没关） | 心跳超时判死并回收；设备表不涨成泄漏 | 服务端 |
| 树里没有路径标记／标记与地址栏不一致 | 地址栏与标题**只镜像，不猜**：没有标记就停在旧值；唯一写者是生产者，所以「标记 == 地址栏」是一条要断言的不变量 | 客户端 runtime（镜像）＋ 生产者（声明）；门对着它断言 |
| 导航到不存在的路径 | 注册了 `{rest:path}` 兜底就用它，否则回内置 404 结构；不换设备、不改身份、不做重定向（地址栏仍是用户去的那条，`device.path` 跟着客户端走） | 服务端（路由）＋ 客户端 runtime（只负责发请求） |
| 同一路径注册两次／并列形状歧义 | 注册时或启动时即报错 | 服务端，启动时 |
| 发现根里的模块导入失败 | 启动即报错，不跳过——跳过等于让一部分路由静默消失 | 服务端，启动时 |

计数只归我们这一侧：渲染器的失败是 `tracing::warn`（一行日志，不带计数），所以每一条要在我们这里留下数字的降级——入站校验、路由、设备、出帧队列——都得计数并带足身份记日志（设备、路径、操作、落点）。绕过 SDK 的生产者只剩渲染器的 `warn` 与我们的入站校验这两道，这条写明：静默降级不是选项，但有一道边界的可观测性在别人手里，这是选「帧定义只有一套」要认的账。

## 交互的形状

一次交互怎么画，归 fluxen 的 `docs/interaction-patterns.md`（中英双语）——那一半讲渲染器的承诺，这一半讲应用欠下的账。reflux 的应用都按这五步来，参考应用的聊天页（`examples/zh/demo_chat.py`）是它的完整例子：

1. **客户端发事件，客户端不画。** 载荷带人做了什么；要画进哪些槽由供应基础视图的那一方命名——在 reflux 里就是页面自己（`examples/zh/demo_chat.py` 的 `messages`／`status`，声明在 `demo_slots.py`）。往里画的执行器从不猜名字：一个没写过的槽名是错误，不是新槽。
2. **事实先落。** 处理器在发任何画面之前先把这件事写下来，这次写入顺带铸出这一轮的号（`Chat.record` + `seq`）。落多深由应用定：那份示例的 turn 列表住在设备上、随连接消失，是因为它不依赖任何存储；真有业务数据要留，就落在自己的存储里，不是在线上加一类帧。
3. **先说话，再干活。** 一批操作发出去——用户那一行、读回答区域的气泡、区域本身、状态行——然后才把活交给工作线程。慢调用不该表现为「发了没反应」，失败也不该表现为「像没发」。
4. **之后的每一帧只改开场建好的东西。** 流式回答是每块一次 `patch(<区域>, "/slot/value/default", 块, op="append")`；不重画舞台、不重发结构。
5. **结束要说出来，失败不撤销第 3 步。** 出错就往气泡里追加原因、把状态行写成事实；用户那句话留在屏上是事实，不因为后面失败就收回去。

**归属靠地址，不靠字段。** fluxen 的模式里每一帧带同一个轮次号（那个 `{turn}` 回执）；reflux 的下行只有动作列表，没有放 id 的位置（gravity ADR-0010 也把「画面」记成这个例外），所以轮次号进名字：`row-user-<n>`／`row-bot-<n>`／`reply.<n>`，后续每一帧的 `slot` 就是它。客户端因此能把答案挂回它旁边那一行，不必多一类帧——名字由应用铸（号码来自它自己那次写入），与「槽名归供应基础视图的一方」是同一条规矩。

**与 gravity 的一处刻意不对称**：`ui:turn.done`／`ui:turn.error` 是发给**程序**的收尾；reflux 的听众是看屏的人，收尾写在状态行和气泡里。要机器可读的收尾，那是应用自己的事件，不是这条线的词。

**证据**：`tests/test_chat_example.py` 的 `OneExchange` 三条断言钉住第 2、3、4 步（先落事实再发帧、一批里用户行与气泡与区域都在、之后的帧只寻址那个区域）；`tools/gate_chat.py` 在真 socket 上重跑同一批行为（两行落地、分块到达、状态回到就绪），步序与寻址由离线那三条钉。

## 参考应用（`examples/`）

**参考应用里的走查页**（`examples/zh/demo/page.py`，2026-11-24）：fluxen 的 `examples/walkthrough.py` 变成 `/demo` 一页。剧本内容抽成 `examples/zh/demo/scene.py` 的字面量（原文、两张图的 spec、关系图的节点与揭示表、30 天序列），页面只负责播：一拍一次槽写，绝不重画页面，所以图表出现不会重建消息，3D 模块也不会重挂。图表的后续数据走 `trend_updates` 的 list 槽、由模块的 `apply` 逐行追加，`data` 只给初始快照；关系图的后续快照走 `graph_updates`。四域各读一个槽（左关系图／右消息流／落点 chips／控件），播放状态挂 `device.data`——一条连接一份剧本，关掉标签页就结束。控件是悬浮按钮，四态（播放／暂停／继续／重播）；暂停是块边界的等待，续跑从原偏移接上，重播删行重跑而不刷新页面。控件标签不能由槽写（`button` 读 `source.default`），所以整枚按钮节点写在 `control` 槽里，靠 `frame` 的 `source` 挂一个节点（ADR 0027）。页面的模块宿主（g2chart／两个查看器／编辑器／forcegraph）由页面自己挂；模块目录不存在时只跳过那一项，页面其余部分照常绘制。

**只有这一个应用，四页**（2026-11-24 合并）：`examples/zh/demo_app.py` 拥有外框与 `/`、`/about`，`examples/zh/demo_chat.py` 是 `/chat`，`examples/zh/demo/page.py` 是 `/demo`，名字集中在 `examples/zh/demo_slots.py`。此前是两份应用（`demo_app` 加 `examples/app` 的概览＋对话），合并的理由是它们答的是同一个问题——「一个应用长什么样」——而概览页的图表与 3D 由走查页覆盖得更彻底。删掉的那一半里唯一不可替代的是对话页，它整套搬了过来，行为与断言都留着：`tests/test_chat_example.py` 25 例（含 SSE 读取器对本地桩、异步读器与同步读器逐条对齐、启动钩子把会话交给模型）、`tools/gate_chat.py` 12 条（真 socket + Chromium）。`/status` 这个 operator 端点随之进了 `demo_app`，`tests/test_example_status.py` 钉它。

**同一份应用，两种语言**（2026-11-24）：`examples/zh/` 与 `examples/en/` 是同一个参考应用写了两遍，不是一棵树上盖一张文案表——打开哪一种语言的那棵树，里面就只有那一种语言（界面文字、注释、函数文档）。两棵树各自是一个站点（`reflux.site` 里那个 app 一个进程只有一个，两棵树写同一张表就会撞在 `/` 上——第二个 import 直接报 `already mounted`），所以两版不能在同一进程里并存，各自的 `/` 于是在各自进程里；页面模块跨模块时不能 import 应用（`python3 -m examples.X.demo_app` 时应用模块以 `__main__` 跑，import 出去就是第二份），所以页在 `register(app)` 里以调用式声明（`app.page("/chat", title="对话")(page)`），而不是装饰器。查看它们的是 `hooks.inspect`（不在命令行里另造一份）。守着这条规矩的是 `tests/test_two_trees.py`：它在两个进程里各画一次两棵树、逐节点比对 id（结构必须一样，只有文字该不同），再看 `examples/en/` 里有没有汉字、`examples/zh/` 里有没有英文 docstring。

**计数器页**（`examples/zh/demo_counter.py`，2026-11-24）：前面几页各讲一件事，这一页不讲内容——一个数、三个按钮、一个步长输入、一小段有上限的历史——所以它写出来的每一行都只是 API 的用法：路由的装饰器写在模块自己的 `register(app)` 里（页面模块不能 import 应用），三个按钮与输入框是闭包落点，历史用列表槽的 `append`/`remove`（超上限删最早一条），值挂在 `ctx.data` 上所以两个标签页各数各的。它是"新读者从哪里开始"的答案。

**两种落点，一条界线**（2026-11-24）：一个上行帧在 wire 上只带一个名字（`dest`），所以"谁回答它"有两种写法，而它们的分界不是风格，是**名字是否需要先于一次绘制存在**。
- **闭包**（持有出口的那个节点上的 `dest={"value": add_row}`，或 `dest={"value": gated(save)}`——按钮所在的 `loom` 是最常见的一处）：处理器写在发出它的那个按钮旁边，参数就是事件的值（`input` 给字符串，表单给 `{tag: value}` 的打包对象），槽由闭包捕获。框架在 `_draw` 里给它起名（`<路径>.<函数名>`，同一个函数对象在一个页面里绑两次仍是同一个名字；两个不同的闭包才各得一名），登记在**这台设备**的表上——页面本来就是按连接画的，所以闭包的生命周期正好等于连接，换页即换表，旧名字自然成为未注册落点。它覆盖的是常规应用的绝大多数情形：一次请求，一次回应。
- **名字**（`@app.on(slot)`）：必须先于任何绘制存在的那几类——一个槽有多个来源（同页被工作线程和用户同时写的状态行、走查页被拖拽落点和编辑器回传同时写的 `echo`）、身份不在页面里的（一行一个 id，名字归行持有）、框架自己的动词（`reflux:login`）、跨页或全局的事件。
门（`auth`）跟落点走：`gated(fn)` 说的是"这个落点只给绑了用户的设备"，声明地点因此在写出落点的那一行，而不是在处理器上。闭包落点不在 `dests` 表里，所以 `cli dests` 看不到它们；检查改成了绘制时的不变量——**画出来的每个 sink 名都必须在绘制它的那台设备上解析得到**（`tests/test_cli_events.py` 用 `FakeDevice` 画一次页面再核）。`tests/test_landings.py` 钉住机制本身：命名、按函数身份去重、按连接隔离、换页换表、`gated` 先于闭包运行、两套落点同页共存。 Rust SDK 跟着给了同一个形状（`sdks/rust/src/landings.rs` 的 `Landings`：`bind(name, closure)` 返回名字、`bind_gated` 带上门、同一个名字两次仍是一个落点）—— 差别只在名字要由调用方写出来，因为 Rust 运行时没有函数名；`gate_t10` 的页面用例通过它取名字，两侧帧仍然逐字节相等。

词表的构造器叫 `h`（`from reflux.sdk import h`，前端惯例的那个名字）：`h.frame(...)` 给人写页面 —— 每个节点类型保留生成的签名，关键字有补全、拼错立刻 `TypeError`；`h.node(('frame', props, children))` 给"页面就是数据"的情形（载荷描述的 chips、从槽里读出来的行、场景表）—— props 仍是那个构造器自己的关键字，所以拼错照样被拒，只是没有补全。两者在同一条构造器上，产物逐字节相同（`tests/test_h.py`）。JavaScript 里 `h('div', …)` 值得存在是因为 JSX 会生成它；这里没有那层编译，所以不提供第三种拼法。

**槽的视图**（2026-11-24）：一个槽在 wire 上放的是节点，而多数槽放的就是一个值——一个数字、一行说明。`app.view(name, render)` 把"这个值长什么样"声明一次（写在它所属页面旁边），之后写入交值：`(slots / "count").set(3)` 变成 `render(3)`，id 与 variant 只出现在那一处。规则按值读、不按槽读：**已经是节点的值原样通过**（`(slots / "count").set(h.text("3"))` 不被转换），没有视图的槽照旧收节点。视图挂在 app 上而不是句柄上，因为句柄是每次投递的（`ctx.slot(...)`），而这是页面的决定。

**字段的出口是它的组**（2026-11-24 随 fluxen `2ee6c13` 落地，2026-11-25 收口）：`tag` 是成员身份，没有 `tag` 的 `input`/`picker` 不上行；字段在 wire 上**没有 `sink`**（本地落点也是组的：`sink` 的 `scope: local` 加 `submit: ["change"]`），清空也不再是字段的规则。组多了两件事：`attrs.reset`（`keep` 缺省 / `clear` / `default`）与 `attrs.sends`（发几次：缺省或 `-1` 不限，`0` 从第一帧就锁）。本仓的 SDK 不另立"有 `sink` 没 `tag`"的守卫——wire 上那个键没了之后，没有 `tag` 的字段就是"不上行"，不是一种可拒绝的畸形；`_check_uplinks` 与 `FIELD_TYPES` 随之删除，手工构造的裸 dict 里再出现字段级 `sink` 由生成的模型在 `parse()` 那一行拒绝（`ValidationError`）。字段的类型在字段身上：`kind`（`InputKind`；`picker` 另有 `PickerKind`），登录面的密码框因此写成 `h.input(tag="pass", kind="password")`——类型不是读侧的形状，也不是出口。处理器拿到的永远是组打包出来的对象（`{tag: value}`），没有裸值特例。决定在 ADR 0004。

- **状态挂在设备上**：`Chat` 挂在 `ctx.data`（与「socket 就是状态」一致），随连接回收；不持久化、不跨刷新。显示那份（行）在页面树里，模型那份（turn 窗口）在后端——两者只在「停止」时故意分叉。
- **流式 = 往槽里 append**：回话不是一帧写完，是每块一次 `patch(slot, "/slot/value/default", chunk, op="append")`。实测一句 126 字的回话是 42 帧（`gate_chat` 第 3 条）。这条路走查页早就在用，没有为聊天新增机制。
- **停止的半句不进上下文**：停止是事件 + 块边界检查；已经显示出去的部分留在页面上（带 `⏹`），但不写进 `Chat.turns`。判据是模型视角的质量：半句会污染下一轮对上一问的理解，而读者已经看见它被打断——两边各自诚实，分叉是选择不是疏漏。
- **单飞与两道应用门**：流未结束时再来一条 → 状态行说「上一条还在流」，不静默丢；空消息与超 `MAX_CHARS` 在同一处拒。**长度是应用的事，不是协议的事**：`ingest` 只查帧形状，对提示词多长没有意见。
- **模型失败变气泡**：异常在 worker 里被吞成回话槽里的文本 + 状态行（`出错：<类型>`），不往上抛——处理器抛了只会进日志，读者看到的是「话说一半停住」。
- **模型是一条缝**：`Model.reply(context) -> AsyncIterator[str]`（异步迭代，ADR 0002 P4）。`Scripted` 离线确定性（默认；示例必须能裸跑），`OpenAI` 走 OpenAI 兼容的 SSE，读的是框架共享的 `app.http`（`demo_chat.share_http` 在启动钩子里把会话交给模型、在关闭钩子里收回，模型不拥有连接池）。**后者没有对着真端点跑过**（本机没有 key）：请求体与 SSE 读器（同步 `parse_sse` 与异步 `parse_sse_async` 共用一条 `sse_piece` 判据）用本地 stub 测，那部分能独立于厂商出错，其余是厂商的。
- **仓里第一支通用 WS 客户端**（`tools/wire_probe.py`）：`reflux.channel` 只接升级，`reflux/testing/cdp.py` 那支对着 DevTools 说。walkthrough 与门都用它——演示不必开浏览器。

`walkthrough.py` 的形状借自 fluxen 的 `examples/walkthrough.py`：编号步骤、一次 Enter、边跑边打帧；`--auto` 无人值守、`--delay` 控块间隔、`--attach` 连已在跑的应用。六步各对应上面一条，输出是后端的自述（状态行原文）。

## Why Not

- **让客户端 runtime 去改渲染器画出来的 DOM 造锚点**（MutationObserver + 把标记节点重写成 `<a>`，好把新标签页那些语义保住）：那是与渲染器的响应式对着干——它下一次重建就把包装抹掉，症状是「有时能新开、有时不能」这种最难查的一类。锚点语义的代价该由词表承（accrete 里得有一个带 URL 的类型），不该由一个事后改 DOM 的 runtime 偷偷补。
- **让 reflux 自带一个 wasm 入口**（自己建 transport、自己发布上行把手，渲染器一行不改）：入口就变成两份，`#main`／codec／URL 的协商要同步两处，渲染器那边以后的改进（重连、编码）到不了 reflux；而页面级上行把手与 addon 拿到的 `host.send` 是同一件事——渲染器本来就在给宿主的 JS 递上行函数。代价认下：fluxen 多一个宿主 API（`Message` 不动，这不是线）。
- **给 fluxen 的 `Message` 加一个框架字段**（好让框架有下行帧，或让 `create` 直接带上标题）：帧定义只有一套是这套设计的地基，往里塞字段等于把 reflux 的需求搬进那个包——它得跟着维护，每个消费方都得认这个字段；而我们真正需要的那件事（标题）是浏览器的事实，runtime 读 DOM 就够了。判据同「词表不往外长」：不是把来源变宽，而是在它上面找现成的落点。
- **把我们的四个操作留成线上的一层翻译**（`create/patch/insert/remove` 与 accrete 的八个并存，收发时来回转）：第二份近义词就是要消掉的税，而且它会慢慢和对面漂开——`append` 的 `position` 算术、`patch` 的落点路由、模板展开的 `$name` 校验都会在翻译里被抹平成近似。代价认下：`insert` 的按 id 锚定与结构数组里插一格都要换写法（见「操作」）。
- **服务端持有界面状态、每事件重渲染 + diff**：这是最初那版的形态，被两件事否掉——每事件 O(树) 的成本要乘上设备数（实测 0.37 ms/回合/设备；100 设备各 50 事件/秒 = 两核；2026-10-20 复测现在这个形状：**100 µs/帧**、同样的负载约 **0.5 核**，见 `docs/PERF.md`），以及影子状态（同一个值两边各一份，谁是真的一直要讨论）。**边界**：复杂表单、多步流程、服务端渲染下一步确实需要服务端看到状态——正形是让组件把这份状态随事件带上去，不是让服务端私自持有。这条是「深思熟虑的拒绝」，不是「做不到」。
- **生产者生成 HTML/JS（iframe 或 eval）**：线上是代码、没有 schema、按构造就是一个 XSS 引擎。它是让「壳永不动」字面成立的唯一办法，也正是那个字面读法是个陷阱的原因。
- **每回合发整棵树，让浏览器 diff**：带宽 O(树)，且 diff 落在最慢的一侧。
- **把页面切换也拆成逐槽更新（或给结构加树 diff）**：页面函数是结构的唯一来源；逐槽化要求每个动态区域都显式声明并在每个 handler 维护（漏写一处就脱节），树 diff 则是被否掉的服务端重渲染路线（O(树) × 设备数，另有影子状态）。结构变化低频且小（翻页约 2.7 KB），高频的是槽里的值——两条粒度分开，见「外框与 `routes` 槽」。细粒度粒度是槽，不是节点字段；要槽内局部变化才显式 `patch`。
- **壳里放虚拟 DOM**：按构造冗余——操作已经是增量。
- **细粒度原语（div/span 上行）**：把元素映射、可访问性、本地行为全推给生产者，壳退化成 HTML 解释器，词表也不再可穷举。粗组件正是为免掉这一层存在的；语义 class 的组合是接受的特质层，但不替代组件语义。
- **运行时组件注册表**（自注册的 widget）：线上永远不是封闭 schema、SDK 无法对着它校验，「壳永不动」也就变得不可证伪。
- **运行时 CSS 合成（工具类引擎）**：样式决策回到生产者手上、外形漂移、多一个运行时合成器；换成 `trait.css` 的语义特质类与 profile 的可选预设，不需要合成器。
- **SDK 手写自己的组件表**：N 个语言 N 份词表，必然漂移（I5）；SDK 由规格生成。
- **写视图的语法走 `with` 块（栈式 builder）**：它让「当前的父容器」变成隐式状态——一个影子父节点，而且一个「往当前容器追加」的辅助函数就无法返回自己那棵子树了。子节点走位置参数是显式的，组合（`ui.stack(*parts)`）也就不需要任何约定。
- **给界面写一套文本记法**：多一套要和规格同步的语法，而规格已经是机器可读的那一份；宿主语言本身就是记法（循环、条件、函数都在手边）。
- **统一的 `ui("stack", ...)`**：把规格派生的签名（`text(value, *, tone=…)`）全丢掉，错字只能等到边界才知道。`ui.<组件>` 保留真实签名。
- **把状态藏在 localStorage 里当作「刷新恢复」**：那是绕过 I4 的影子状态，两端各有一份且不会同时更新——要保留就显式带上去、存在生产者的业务数据里。
- **文件名即 URL**（Nuxt 式页面目录）：把「文件叫什么」变成对外路径的单一来源，于是别名、成组生成的路由、单条路由的元数据覆写全都无处可写；它买到的只是「常见情形不写路径」，而装饰器同样不另建清单。文件名该管的只有 import。
- **手写一张中心路由清单**（`urls.py` 式）：每加一个视图动两处，且清单与视图空间上分离——读视图的人还得跳回去找它的路径。装饰器填的还是同一张表，位置就在声明处。
- **表里放字符串引用**（`"mymod:view"`）：晚期失败的间接——表里有一条路由指向已经不存在的视图，要等有人访问才炸；装饰器上挂的是 callable，导入期就解析。
- **路由判断写在业务代码里**（一个处理器里按路径分支）：表不再可打印、可校验，404 与匹配优先级藏进 `if` 链。
- **壳里再放一张路由表**：两张表必然漂移，而只有生产者知道有哪些视图——匹配必须在它那侧。
- **一次上齐路由全家桶**（可选段、命名路由、嵌套 outlet、中间件、数据 loader）：词表越大越难学、越难校验；每项都要有实测出的需求才进（触发条件见「开放问题」）。
- **两个词表各自维护**（旧形态写的「规格另立，不强行共用」）：两份手写词表必然漂移，而 fluxen 那侧的类型加 schema 导出已经能当单一来源；另立买到的只是「不必对齐」的短暂自由，代价是永久的一致税，也让「任意语言生产者」这个卖点停在一句口号上。
- **让 accrete 为 reflux 长出组件与枚举属性**（把那 13 项、以及 variant／tone／size 这类闭集合加进那 29 个根变体）：单一来源不是把来源变宽，而是在那套词表上做选择——宽出来的每一分都是渲染器要多实现、多维护的面，而变体的闭集合本来就可以收在 profile 里。判据是归属：外观与默认是框架的策略（profile），词表是渲染器的能力（accrete 的类型）。代价认下：变体这一层的封闭退成 profile 的数据 + 生成器的门 + 服务端入站校验，不再靠编译期类型。
- **把渲染器再写一份（JS 载体）**：这不是风格问题——动态类型里没有地方放「封闭词表」这个不变量，它只能落成数据加运行时断言，那些类型检测与防御性断言是载体决定的。判据是结果：本仓的门抓到的失败全是**静默**的那一类（`render()` 只求值一次、取值函数、深读、假绿 wait、深链 404），静默正是类型本该拦下的；AI 改动场景下差距更大，编译器是默认开着的那层验证。
- **以「静态资产、无构建」当 JS 壳的结构性理由**：一条都站不住。wasm 产物同样是静态资产（维护者构建一次、钉版本伺服，消费方不编译）；任意语言的生产者本来就靠 accrete 的 JSON，schema 导出加生成补齐了类型那一侧。剩下的只有「用 JS 写渲染器」本身。
- **以「JS 门槛低、便于外部参与」为理由**：实测不成立，代码没有变得可读，这条作废。
- **把资产体积与跨边界开销当判据**：显式不作判据——宁可更慢。
- **为静态化引入构建期全量生成或持久依赖图**：旧方案的目录 + 分块 + 依赖冒泡需要一份跨进程的反向索引，而框架的依赖只在每次投递的内存 ContextVar 里，槽也不是图节点；按路由首请求物化、实例重启重建就不需要它，内容寻址让哈希即版本（形状与边界见 `docs/ideas/static-materializer.md`）。

## 开放问题

留成带明确触发条件的问题，不是无限期的待办：

- 第二个语言的 SDK 先做哪个？触发：Python SDK 跑通后，选一个宿主语言里已有真实需求的——它是「规格是产品」这条的验收。
- 组件的属性白名单里要不要开一个受控的样式逃生门？**已关闭（2026-12-16）**：class 直接开放（`classes=`），`style` 从生产端撤掉；见 ADR 0010。
- 重定向要不要进协议？别名叠一个装饰器就够；重定向要壳改地址栏（那是壳的职责），需要一个像 `create` 那样小的机制。触发：真的出现必须换地址的场景（登录跳转、路径迁移）。
- 路由要不要中间件与数据 loader？触发：同一段鉴权或取数逻辑在三个以上视图里重复出现。
- 组件本地态要不要跨路由存活？触发：真实应用里出现「切走再回来表单没了」的抱怨，而组件只在事件边界把它那一份带上来。
- 规格要不要版本协商（hello 里带 SDK 版本，壳按版本选行为）？触发：出现第一个已部署的旧 SDK。
- 上行的时机要不要按**实例**声明？触发：真出现一个需要逐键上行的检索输入；届时给 `input` 加一个时机枚举（现在时机按组件类型写在渲染器里，`loom` 只有 `attrs.submit` 那几个值）。
- 输入框要不要清除控件？触发：真有清除需求。叶级替换元素驮不了 chrome——要做就得给 `input` 一个统一外壳，那是一次形状变更而不是加一个属性；规格里的 `input.clearable` 已在 T4 按这条收窄掉（「壳无法兑现的属性是规格缺陷」，不是实现里的 TODO）。
- `move` 值不值得进词表？触发：200 行以上列表的重排代价实测（T11）。
- 组件表长到多大就不再对生成器可学？不是阻塞项；重审 I3 的触发是一张不再能放在一屏里的表。
- **操作集**（已定，2026-10-17）：取 accrete 的八个逐字（`inject` 于 2026-11-24 随 fluxen ADR 0038 §1 删除），根树与三张表各有各的寻址，逐条转换与代价见「操作」；解释器与门随 M1 一起搬过去。
- **页内导航与 click 上行**（已定，2026-10-17）：link 退场、锚点语义不要；URL 与标题由客户端 runtime 从树里的两个保留 id 镜像；「点一下就做事」只剩 addon 的模块通道。做法与代价见「客户端 runtime」与「组件词表」。
- **SDK 生成的后处理**（已定，2026-10-17）：不是「按 `const` 事后改名」——那 12 个匿名臂是被**展开**了，改名会和已有的同名类（`Chart`／`Text` 这些）撞车；修法是补 `type` 判别式、把根联合重建为 discriminated union、把 `Scope` 收成闭集、`FrameAttr` 的扁平键补齐，外加列表参数缺省不能 `list(None)`。落在 `tools/gen_sdk.py` 的后处理里，形状见「生产者」。
- **框架的下行通道**（2026-10-17 定，2026-10-29 收紧）：渲染器那条 socket 只解动作列表，构不成第二类帧——原来的「留着的 `ev` 通道」随信封一起没了（ADR 0021 决策 6）。今天仍然不需要：`reflux:hello`／`reflux:nav` 都走上行的 `Outflow`，回答是一次动作列表，存活走协议层 ping。真要一类框架自己的下行帧，那是给它另一条腿，不是给帧加字段（见「Why Not」）。

## 实施计划

原子任务，每个挂一道验证门槛。没有「把框架接起来」这种任务。

- **T0——骨架与零工具链证明。** 仓库布局：`spec/`、`shell/`（vendored 资产 + `VERSIONS`）、`reflux/`（Python SDK 与壳伺服）、`tools/`（生成器与各道门）、`tests/`、`docs/`。门槛：demo 进程伺服壳；无头浏览器加载它时**零控制台错误、零外部网络请求**（两条都在 CDP 上断言）。
- **T1——规格。** 组件表、属性白名单与取值域、绑定形状、操作集、事件保留前缀，写成机器可读的一份（JSON Schema 或等价的 IDL）。门槛：规格能编译出两张派生物——壳的分派表与 SDK 的构造器——且三者互不漂移有一致性测试（改规格则两边同时变，diff 可见）。
- **T2——壳的 store 与解释器。** 四个操作、路径寻址、槽订阅，暂不渲染。门槛：经 CDP 应用一段脚本化操作流、读回 store 快照；未知路径的操作被丢弃并计数；整批操作的原子性（观察者看不到半个回合）。
- **T3——组件分派与本地态。**（已落地）规格里那 21 个组件全部有实现，每个只读自己要画的字段、带变体枚举与本地态。门槛：变更计数——改一处槽只重算读它的组件，兄弟节点不重渲染；本地态（输入缓冲）在一次无关的 store 写之后仍在；规格与实现两张表相等；未知组件与越域取值整帧拒收。（新页上的复测：`set`／`append` 各 **1** 条 DOM 变更、`create` **12** 条——见 `docs/PERF.md`。）
- **T4——绑定与事件。**（已落地）`source`（叶取值、容器取子节点，含列表槽）、`event`／`payload` 与规格里的 `fire`（上行时机）、根节点的委托监听、`/ws` 通道与 hello、上行帧 `{event, id?, data}`、生产者侧的注册表与未注册落点拒收；顺带落了写入层（`ui`／`ops`）与示例应用 `examples/zh/demo_app.py`。门槛：真实浏览器里的端到端测试（输入回显、列表增删、表单一次提交多个字段），并断言上行帧的 `data` 与 `payload` 声明逐字一致。
- **T5——路由。**（已落地）装饰器与注册器、发现（导入给定包并遍历子模块）、择优键与并列歧义检测（启动即报错）、`{name:path}` 尾兜底、逐段百分号解码、`layout` 与 `Match.resolve`。门槛：表驱动测试（重复路径、并列歧义、`{name:path}` 收尾、百分号转义）；`handler` 与 `layout` 都是 callable（写错是导入期错误，不是首次访问才炸）；换一种 import 顺序注册同一组路由，匹配结果逐例一致。
- **T6——导航。**（已落地）壳侧链接拦截（带修饰键/中键/`external`/跨源四类放行）、`popstate`、history 写入、hello 带路径；生产者侧 `reflux:nav` → 匹配 → `create`，应用侧 `@app.page`（不带参数即单页钩子），匹配不到回内置 404（有 `{rest:path}` 就用它）；伺服进程把无扩展名、无对应文件的页面路径交给壳（深链与刷新成立的前提）。门槛：点链接与前进后退各一次，地址栏／界面／服务端路由三者一致；未知路径走 404 结构；冷启动直接打开 `/blog/x` 落在该页。**目标形态里没有锚点**（见「客户端 runtime」）：M1 把这条门改写成「路径标记 → 地址栏镜像 + 后退前进 + 深链 + 404」，四类放行随锚点退场。
- **T7——设备与心跳。**（已落地）设备即连接：连接打开即登记、断线即回收；心跳线程按默认 10s 发协议层 ping、30s 没有入站活动即判死并回收（关 socket 让阻塞的读线程退出）；计数 issued / reclaimed / dead，看现在的设备用 `App.live()`。门槛：一次刷新后表里只剩一个设备（旧连接被回收）；客户端不发 FIN 就消失时判死并回收、表归零，且那条算 `dead` 而不是 `reclaimed`。没有 token 这一层——「跨连接复用」随「设备即连接」一起作废，「伪造 token」那条门槛随之退休。
- **T8——故障注入。** 坏帧（未知 action、未知路径、未知组件、未注册事件名、超大批次、重复行 id、慢客户端、地址栏与路径标记不一致）各自产生「失败模式」里规定的行为，且设备存活。
- **T9——Python SDK。**（已落地 2026-10-20）由 schema 与 profile 生成的构造器，加上那一层命名与手感（见「开放问题」的生成后处理一条）；事件注册；`@page`；处理器签名 `handler(ctx, frame)`；出帧走每设备单队列（顺序由构造保证）。demo 应用（`examples/zh/demo_app.py`）只用 SDK 写出来：回声（`input` 的 Enter 上行 → `wire.set` 写槽）、列表增删与换位（列表是这一页自己的 `signals.Signal`，每连接一张、`ctx.data` 存着，槽由 `.keyed(row_node).bind(...)` 对齐 —— 增 `append`、删 `remove`、拖一行到另一行身上换位是一条 `move`；行身份随行 `loom` 的 id 上行）、`loom` 一次提交（`login` 带全部字段）、三条路由（`/`、`/about` 与走查 `/demo`）。
  门槛（`python3 tools/gate_t9.py`，17 条）：参考应用真画出来并种好列表 · 输入的回声 · 一次 loom 提交加一行 · 行自己的 loom 按身份删掉它 · 一行拖进归档落点后由落点那一帧把行带走（`frame` 的 `draggable`／`accept` 在参考应用里的用处） · **一行拖到另一行身上，列表换位而线上只有一条 `move`**（同一个 `frame` 既是货物又是落点）· **匿名点 gated 落点开登录面而不是到处理器** · **登录的 loom 走场馆的动词并绑定这条连接** · **同一个落点随后落地** · **刷新（新连接）仍是同一个用户——token 的证明** · **退出撤销，下一次 gated 点击重新问** · 导航是**一次提交 + 标记镜像**（点「关于」→ 结构与地址栏一起变 `/about`）· 反方向同一机制 · 浏览器后退是一帧 `reflux:nav`（`data` 只有 path）· 未注册路径画内置 404 且地址栏停在原地 · 心跳窗口外的空页面连接还在 · 零 console error。
  这一轮实测到的两件事（都不改框架）：**空字段的 `loom` 照样发帧**（「加一行」的 `loom` 只有一个 button，提交带 `data: {}`）——`gate_t4` 只验证过带字段的 `loom`，这里补上；**内置 404 第一次有门**（M1.7 之前它是壳的形状，画不出来，`gate_t6` 因此刻意没有这条）。
  标记糖在 T10 之后落了（第二个消费者到齐才落的，见 T10 段的最后一段）：`reflux/sdk/markers.py` 与 `sdks/rust/src/markers.rs` 手写同一件事——`path_marker()`／`title_marker()`／`page(path, title, *children)`，把两个保留 id 放在页面的最前面。三份手写副本（参考应用、`gate_t6`、Rust 的帧转储）收敛到它；`gate_t6` 只留它自己的两个旋钮（`label=`、`markers=False`）。
  **为什么手写、不进词表**：`reflux:` 前缀属于 `reflux/protocol.py`，是框架对自己 runtime 的约定；accrete 不认识 `path`、`title` 这两个词，词表也不该认识——把它放进 vocabulary，就是让词表开始承载 reflux 自己的策略，正是「词表不往外长」的反面。**否掉的另外两个形状**：把 `page` 提到构造器那一层——它不是线上的 `type`，会和 15 个构造器挤进同一个命名空间，而那个命名空间的规矩是「一个 type 一个名字」；留三份手写副本——两份一样还可以说「名字还没逼出来」，三份一样就只是重复。`PAGE_ID = "page-root"` 是默认不是规则：没有东西读它，它是生产者给自己根节点起的名字。
  证据分两层：`gate_t10` 的翻页与关于页两帧跨语言逐字节相等（5 981 B / 797 B）——两语言的糖一致；`gate_t9` 在真浏览器里证明这两个标记**确实移动地址栏**——糖为了的那件事真的发生。
- **T10——第二个语言的 SDK（最小）。**（已落地 2026-10-20）判据落地为 **9 条**（八帧字节对拍 ＋「八帧互不相同」）：`python3 tools/gate_t10.py` 用 Python SDK 建参考应用的八帧（回声／加行／删行／移行／登录面／翻页＋两行种子／关于页／`local` 落点），跑 `cargo run --bin frames` 拿到 Rust 建的同样八帧，**逐字节相等**（2026-11-27 复跑：101 / 584 / 48 / 60 / 623 / 5 981 / 797 / 170 B；`docs/PERF.md` 那组是 `json.dumps` 的带空白形态，所以更大）。
  形状：`tools/vocabulary.py` 是唯一的一份词表模型（schema + profile + 类型层的字段序），两个 emitter（`tools/gen_sdk.py` 出 Python，`tools/gen_rust.py` 出 Rust）只做格式化——**词表归一个模型，语言归各自的模板**。`sdks/rust/` 里生成的只有 `src/types.rs`（15 个构造器 + 变体（`FrameVariant`／`TextVariant`）两个闭集枚举；字段的 `kind` 在 Rust 侧是一个裸 `Value`），手写的是 `src/wire.rs`（九个 action，与 `reflux/wire.py` 一一对应）：**生成物承载「生产者能建什么」，帧的形状两语言都手写**，这条分工在两边一致。
  两件承重的事实：**键序是契约**——Python 侧的键序是类型层的声明序（pydantic 按声明序序列化），`SlotBind`（`default, name, path, scope`）与 `DestBind`（`merge, name, scope`）的序来自生成的类型层，所以 Rust 侧开 `serde_json` 的 `preserve_order` 并按同一份序插入，两边都不排序；**默认值照写**——`oneshot=False`、`display='render'` 这类 schema 默认在 Python 侧省略实参也照样落到线上，Rust 侧因此是 `unwrap_or(默认)` 而不是省略（唯一表达不了的调用是显式传 `None` 去抑制一个有默认的字段，线上读起来一样）。
  对拍口径是**紧凑 JSON**（两侧各自规范化成无空白再比）：空白不是契约（`App.send` 写 Python 默认分隔符，渲染器只解析 JSON），键序与取值才是。
  明确没做的：Rust 侧没有 transport／设备／路由／入站校验（那是宿主的）；`source`／`sink` 的值收成 `&str`（要数字型 `default` 的生产者自己手写那一处）；schema 的枚举仍是 `&str`（闭集由服务端 ingest 对所有语言一视同仁地查，SDK 不重复查这道栅栏）。
  **位置参数是认下的代价**：Rust 没有关键字实参，所以 profile 每多一个关键字，所有调用点都要按位补——`text` 加 `local`/`path` 时 `frames.rs`／`markers.rs` 里 11 处调用、`form` 的 `path` 让另外 4 处各补一个 `None`。这在「最小 SDK」里是可接受的（调用点都在仓里，编译期就红）；等哪天真需要命名实参，再谈 builder 结构，而不是每加一个键就发明一种补位规则。
- **T11——测量。**（已落地 2026-10-20）`tools/measure.py` 四段，数字记在 `docs/PERF.md`（带机器、日期与口径，可复跑）：**帧字节**（回声 121 B／加行 342 B／删行 53 B／表单提交 172 B／翻页 2 709 B；一个 op 21 B，没有信封——2026-10-29 第二次复测：先去信封、再把槽位字段改成 `slot`，之前那组每回合多带 70 B 信封）· **重渲染范围**（`set` **1** 条 DOM 变更、`append` **1** 条、`create` **12** 条，页内 `MutationObserver` 数的）· **首屏**（钉住的渲染器包 2 996 063 B、reflux 自己 4 717 B；文档开始 → 树画出来 **23 ms**、DCL 12 ms，三次中位数）· **服务端 CPU**（100 设备 × 50 帧/秒：24 299 帧、0 拒收、**100 µs/帧**、持续 3 374 帧/秒；客户端在子进程，分母是帧）。
  两笔认下的代价也就此有了数：**双份走查 4 µs/帧，占 100 µs 的 3–4 %**——不是主要成本（成本在 JSON 编解码与 socket），所以不加缓存，这条从「认下但没数」变成「量过，不值得优化」。**仍未测量并写明**：深链多等一次连接往返的毫秒数（要和服务端渲染并列才有意义，而那个形态已被 Why Not 否掉）；资产体积按判据规则只记录、不评价。

### 迁移：M1 拆成七件

迁移期**两个页面并存**（这是历史，M1.7 已经把它收掉）：退休的壳继续伺服 `/`（T0–T8 的旧门对着它跑），新页面在 `/__next/`、它的资产在 `/static/`——每一轮落地时它自己的门同轮改到新侧，全套不留红窗。判据是迁移中任何一次落地全套门都绿；两页同夹具，所以 T11 的数字在两页上都可比。页面里的资源一开始就用源站绝对路径，M1.7 把 `/__next/` 提到 `/` 因此只动挂载表与 `<base>`。代价也记下：迁移期每道门都要回答「对哪一侧」，同一件事被断言两遍（`gate_t0` 与 `gate_t0_next` 曾是两份），M1.7 之后只剩一份。

- **M1.1——入口把手。** 渲染器今天自己建 transport（`mount()` 里 `WsTransport::new`，路径写死 `/channel`，codec 默认 CBOR），整仓没有一处 `#[wasm_bindgen]`——页面上没有可调的把手，runtime 的 hello 与 nav 就没有出口；而把 `?codec=json` 挂在页面 URL 上，会让「标记 == 地址栏」这条断言自带噪音。落法：渲染器入口多读 `#main` 的 `data-codec` / `data-path`（`data-host`／`data-token` 已有先例），挂载后发布**一个页面级上行把手**——与 addon 拿到的 `host.send` 同形状、同一条 uplink；连接还没打开时调用也不会丢（`emit` 是 future，gloo 的 `Sink::poll_ready` 在 `readyState == 0` 时挂起、`open` 时唤醒），把手只负责 `spawn_local` 它。reflux 的页面带 `data-codec="json"`，路径留 `/ws`。**装配必须留在 `mount_to` 的闭包里**：`Ctx::new` 用 Leptos 的 executor，早于它调用会 panic（实测：把 transport 与 `Ctx` 提到 mount 之前，页面白屏、`#main` 空着、控制台一条 `spawn_local before a global executor was initialized`）。门槛：真 chromium 打开页面，连接落在 `/ws` 且帧是 JSON；从页面里调一次那个把手，生产者收到一帧 `{slot, id?, data}`。
- **M1.2——资产与伺服。**（已落地 2026-10-19）`www/` 是页面树、`www/static/` 是它的资产树，两个挂载：`/__next/` → `www/`、`/static/` → `www/static/`。页面是**静态文件**：`#main` 带 `data-codec="json"` / `data-path="/ws"`；资源一律从源站绝对路径取（`/static/…`——相对路径会被深链解析到深链目录底下，实测 `/__next/blog/a/post` 就是这么白屏的）；js/wasm 的名字从 `versions.json` 读，页面里不写死（trunk 的产物名带内容哈希）。`versions.json` 记渲染器构建的 rev 与逐文件 sha256／大小，升版＝`tools/vendor.py build --fluxen <path>`（或 CI 发 release 后 `fetch`）→ 门重跑；它既是资产清单，也是 `tests/test_page.py` 与门的对拍对象。reflux 的样式表现在只有一件：藏两个标记（用 `[id="reflux:path"]` 这类属性选择器，冒号让 `#id` 很别扭）；profile 的 class 令牌随词表接线（M1.6）。门槛：T0（`gate_t0.py`）——零 console error、零外部请求、请求清单恰好等于钉住的那几件、每件的 sha256 与 manifest 一致（**过 HTTP 取**，能抓到挂载错位）、深链回页面（M1.7 之后同一道门还多一条：缺模块是 404 而不是页面）。
- **M1.3——客户端 runtime。**（已落地 2026-10-19）`www/static/reflux.js`（约 90 行）只碰浏览器的事实：读两个保留 id 的 textContent（`getElementById`——冒号让 `#id` 很难读）、与地址栏比、不同才 `pushState`、标题同规矩；启动先上行 `reflux:hello`（`data` 只有 `path`），`popstate` 上行 `reflux:nav`。触发是**只读**的 MutationObserver（childList／characterData／subtree，微任务合并；不看 attributes——输入框的 class 天天在变），不向 rust 要钩子：响应式渲染没有单一「画完了」点。它不认识树、不认识帧、不碰 socket。**挂载前缀走 `<base>`**：标记是应用路径（`/b`）、地址栏是挂载后的路径（`/__next/b`），换算只在 `toApp`／`toBrowser` 两处；M1.7 把 `<base>` 与挂载表一起改成 `/`，runtime 一行不改（`tests/test_page.py` 现在钉的是 `<base href="/">` 与 `App` 的默认根）。门槛：T6（`gate_t6.py`）——标记移动地址栏且同一条路径不堆历史、标题标记写 `document.title`、后退是一帧 `reflux:nav`（`data` 只有 path）、深链的 hello 带那条路径、没有标记的页面地址栏与标题停在旧值、零 console error。
- **M1.4——出帧层。**（已落地 2026-10-19）`reflux/wire.py`：accrete 的 action 逐字——`create(slot: "", data)`／`set(slot, data)`／`append(slot, data, position 缺省不写)`／`remove(slot, id)`／`patch(slot, path, op: replace|append)`／`tmpl(name, data, params)`／`empty()`（`inject` 曾是第七条之外的一个，2026-11-24 随 fluxen ADR 0038 §1 删除；`tmpl` 也从 `{{key}}` 字符串改成了带 `$name` 洞的树 + `params`）——加出帧函数 `draw(*ops)`——当时它包的还是 `Message{ev, sender, content}`；2026-10-29 信封归宿主（fluxen ADR 0021 决策 6），`sender` 参数随之删掉，现在它返回的就是那份操作数组。边界校验：JSON Pointer；`position` 必须是整数，**但域外只有渲染器判得了**（它要知道列表多长），所以那条是渲染器的拒收加门的断言，不是构造器的；节点必须是 accrete 形状（裸 dict 先 `parse` 再 `dump`）。它与 `ops` 的分界曾是**方言**（同一个 socket 只有一套帧，不翻译）；M1.7 之后 `ops` 随壳退场，`wire` 是唯一的方言——并且接过了原先 `ops.draw` 的两条生产者侧规则：一帧的操作数上限、一棵树里 id 唯一。门槛：T2（`gate_t2.py`）——每个 action 各一条 DOM 断言（含 `+1` 落点、`patch append` 续写、`scope: local` 的读不取远侧的 `set`），加「域外 position 拒收不夹取」「`empty` 解码后同帧其余照常应用」「零 console error」。
- **M1.5——服务端入站校验。**（已落地 2026-10-20）`reflux/ingest.py` 两道门：出帧那道在 `Device.send`（每个下行帧唯一的门，所以绕过 SDK 手写的生产者也在射程内），入站那道在 `App.handle` 派发之前。拒收是**整帧**、首个缺陷胜出、设备存活：计数进 `App.stats["refused"]`，日志带设备 id、路径、第几条 op 与原因。校的九类：帧是数组（对象即信封，点名它看到的键）、九个 action 的字段集与必填键、JSON Pointer、`position` 是整数、`max_ops_per_frame`、节点闭集（类型／属性／bind 键，按 `kind` 分开）、取值域（`parse`）、同一帧里同一个列表槽的行 id 只出现一次、上行帧的键集与 `id` 形状。
  闭集**不手写第二份**：`reflux/sdk/closed.py` 从生成的模型（`types.py` ← schema）算出允许的键（取 alias——线上叫 `class`，模型叫 `class_`），减去 profile 的 `hidden_attrs`；构造期（`wire`）与边界（`ingest`）读同一份。由此 `profile.expose` **不是**词表封闭度而是构造器面；现在两面相等（18 个根变体都有建造器）。（信封那几项 2026-10-29 随 `Message` 一起从两端退场：现在校的是「这一帧是不是一个操作数组」。）两条写明的边界：**槽名在入站判不了**（要设备持着它发出去的树——影子状态），留在 SDK 构造期；**退休壳的方言曾不在这一层**——没有 `content` 的帧归壳自己的 `validate.js`，M1.7 把这条缝一起关了（那种帧现在整帧拒收）。代价认下：每个带节点的帧多一次闭集走查与一次 `parse`（构造期已经做过一遍），量级归 T11 测——封闭性优先于这点成本，而渲染器那边**不会**替我们拒。门槛：`python3 tools/gate_m1_5.py`（12 条，真 socket、门自己当生产者、零 chromium）＋ `python3 -m unittest tests.test_ingest`（22 例表驱动）。
- **M1.6——交互门重对。**（已落地 2026-10-20）T2 由 `gate_t2_next.py` 接住（每个 action 各一条 DOM 断言）；T3 的替代是「词表画得出来」——离线 `tests/test_types_drawable.py`（17 个暴露类型各一个最小合法节点，且这份表必须**等于** profile 的暴露集：加了类型不补节点即红）＋ `gate_t3_next.py`（22 个角色 class 逐个出现、`fold` 的头/体、`form` 里的 button、`portal` 的挂载、`select` 的选项与选中、`table` 一族、`rack` 按槽渲染、`pages` 的选中页，加四条令牌的 computed style）。T4′（`gate_t4_next.py`）按渲染器的**真实**时机断言，而不是旧壳的 `fire: change`：`input` 在 **Enter** 上行（全仓没有 blur 监听），空值不上行，`field` 绑定的回车只提交进 form，`form` 由 submit 按钮一次性发出全部字段，帧的 `id` = 发射节点自身、空 id 无键，字段条目带的是渲染器自己的 `payload: null`。T8′（`gate_t8_next.py`）只留页面侧三条（未注册的事件名、处理器抛异常、一帧被拒不留半回合）——帧级那两道门归 `gate_m1_5.py`，不重测。（旧 t2/t3/t4/t8 已在 M1.7 随壳退场。）门槛：`gate_t3_next.py`（18 条）＋ `gate_t4_next.py`（8 条）＋ `gate_t8_next.py`（5 条）＋ 全套（178 例、15 道门）。
- **M1.7——退场。**（已落地 2026-10-20）删 `spec/`、`shell/`（vendored SolidJS、壳 CSS、壳侧生成物）、`tools/gen.py`、`reflux/{ops,ui,node,components_generated,tables_generated}.py`、对着规格与壳写的三个用例（`test_spec_sync`／`test_shell_assets`／`test_dsl`）、七道旧门（`gate_t0`／`t2`／`t3`／`t4`／`t6`／`t8`、`gate_m1_1`）。`/__next` 提到 `/`：`App.NEXT_PREFIX` 与 `next_root` 一起消失，`App` 只剩根挂载 + `/static/`（缺 `static/` 就不挂），`www/index.html` 的 `<base href="/">`。`App.draw_page`／`not_found` 切到 `wire`：`Device.draw(*ops)` 发一帧 `wire.draw(self.id, *ops)`（签名不变），内置 404 用刚接线的令牌（`text("404", variant="heading-1")` + `text(路径, variant="muted")`）。
  两件超出「删」的补正：**上限与保留前缀搬到 `reflux/protocol.py`**——它们是协议自己的规则（一帧多少个操作、哪个命名空间归框架），不跟词表一起死，也不为两个整数再造一个生成器；**`wire` 接过两条生产者侧规则**（一帧超过 `MAX_OPS_PER_FRAME` 大声拒、一棵树里同一个 id 出现两次大声拒），因为原来的 `ops.draw` 走了，失败表那两行不能没人管。入站那道门同时收口：没有 `content` 的帧不再放行——壳没了，没有第二个方言要迁就，一个会被渲染器静默跳过的帧不该被服务端放上 socket。
  门改名（`_next` 的语义随壳一起不成立）：`t0_next→t0`、`t2_next→t2`、`t3_next→t3`、`t4_next→t4`、`t6_next→t6`、`t8_next→t8`、`m1_5→ingest`；夹具的 `cdp.shell_page→open_page`。`examples/zh/demo_app.py` 重写成新页上的参考应用（回声输入／列表增删／表单一次提交／两条路由），`tools/serve.py` 只伺服 `www/`。
  门槛修正：DESIGN 原来写的 `rg 'spec/components.json|shell/js|SolidJS'` 零命中与它自己的 Why Not 冲突（Why Not 必须留着被否决的形状，包括「把渲染器再写一份（JS 载体）」与「JS 门槛低」那几条），所以改成**只扫代码与非历史文档**——`rg -l 'spec/components.json|shell/js' --glob '!docs/**'` 为空、`rg 'NEXT_PREFIX|/__next' --glob '!docs/**'` 为空；`gen_sdk.py --check` 是唯一的词表门。实测：离线 148 例（原 178，减掉的 30 例全是壳与规格的用例）、八道门全绿（t0 7／t2 12／t3 18／t4 8／t6 8／t7 4／t8 5／ingest 12）。
  门顶出来的三件：`image` 的夹具原指 `/favicon.svg`——那是壳的挂载根里才有的文件，退场后 404，改成 `www/static/logo.svg`；`gate_ingest` 的超上限一例必须**手写**帧（`wire.draw` 已经拒建超限帧，只有手写的才到得了服务端那道门）；同一道门的拒收总数从 `+2` 变 `+3`（无 `content` 的帧现在是第一种拒收）。

## 词汇

规格层的词：`component`（粗组件）、`attrs`（每组件白名单）、`slot`／`dest`（每个节点的两幅通道 map：`SlotBind{default, name, path, scope}` 读、`DestBind{merge, name, scope}` 写，ADR 0117；SDK 关键词仍写 `source`／`sink`；`scope` 是闭集 `remote`／`local`／`both`，见「组件形状」）、`tag`（loom 里一个字段的名字）、`slot`（单项槽、列表槽，即 `data` 表与 `list` 表里的名字）、`action`（accrete 的九个操作：`create` / `set` / `append` / `move` / `remove` / `patch` / `tmpl` / `stamp` / `empty`；我们的四个是退场形态的词）、`path`、`id`、`route`（一条声明：路径 pattern、处理器、layout、元数据）、`match`（一次匹配：具体路径、参数、它来自哪条 route）、`page`（一条路径上的结构：路由解析出来的，或应用自己给的）、保留前缀 `reflux:`（`reflux:hello`／`reflux:nav`，以及两个保留 id `reflux:path`／`reflux:title`——runtime 从树里读那两个标记）、`SDK`、`schema`（accrete 的类型导出的那一份，词表的对外形态）。产物侧的词：`渲染器`（fluxen 的渲染运行时，那个包）、`客户端 runtime`（框架自己那一小段：握手、URL 与标题的镜像）、`profile`（reflux 在 accrete 词表上的选择、默认与可选预设）、`classes`／`class`（生产端的语义特质列表，低成 `attrs.class`；`variant`／`令牌` 是 profile 里的可选预设名与它打包的 class）、`style`（归宿主的内联样式，生产端隐藏）、`入站校验`（服务端那一道：`reflux/ingest.py`，出帧与入站两个门；闭集的词汇在 `reflux/sdk/closed.py`，从生成的模型读）、`ctx`（一次投递的上下文：`app`、`device`、那一帧（或那次 `match`）——处理器拿到的是它；`ctx.emit` 说话、`ctx.slot` 拿槽、`ctx.turn()` 把几次写合成一帧、`ctx.page(*content)` 画页面（手动路径；`@app.page` 那条路是返回）、`ctx.devices()` 看这场、`ctx.go`／`ctx.draw()` 动页面）、`Slot`／`Slots`（一条具名数据槽的对象：名字＋`set`／`append`／`patch`／`remove` 四个动词；`ctx.slot` 是这一档槽的表）、`device`（一台设备＝一条连接；持地址、`data` 与推送目标，不是用户——`ctx.device` 拿到它）、`data`（`device.data`，业务挂在连接上的东西，框架不读）、`emit`（`device.emit(*ops)` 把 accrete 的操作作为一帧送出；`draw` 是造帧的那个函数，不送）、`uplink`／上行 `dest`（控件往上送的那一帧的落点，处理器的注册键）、`handler`（处理器）、`frame`（上行帧 `{dest, id?, data}`）、`channel`（一条 WS 连接）、`挂载表`／`mounts`（`App.mounts`：路径 → 路由，socket 也是其中一条，`CHANNEL` 那一项）、`Request`／`Response`（挂载的路由拿到与答回的只读形状）、`app`（页面钩子＋挂载表＋上行落点注册表）、`wire`（出帧层：accrete 的九个操作，一帧就是这些操作的数组）、`SDK` 的构造器（`reflux/sdk/builders.py`）、`外框`／`shell`（`App(shell=…)` 给的那一层：标题、导航、和那个 `routes` 读槽；没给时是框架的默认外框——撑满视口的 `routes`，所以页面一律写进槽）、`routes` 槽（`protocol.ROUTES_SLOT`，页面的家；读取器由外框声明——应用写的，或默认外框那一个）、`宿主事件`（`connect`／`location`／`disconnect`——注册与别的名字一样，但没有线上地址，客户端发不进来）。`spec`、`fire`／`payload`、`ui`／`ops`、以及 `Message`（`ev`／`sender`／`created`——它现在是**宿主**的信封，不在线上）是退场形态的词——只在历史节与 Why Not 里出现。别处不再另造同义词。
