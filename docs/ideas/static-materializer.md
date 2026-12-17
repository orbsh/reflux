# 帧物化 —— 同一份 reflux 应用产出实时页面与 CDN 静态快照（JAMS）

想法，未实现，没有排期。来源是一份外部方案（AI 生成），原文照录在第一到第四节；第五、六节按这份目录的规矩补：把抽象处写成今天的 API 能认的例子，再对今天的代码逐条过一遍。一句话判定：帧本身就是无信封的动作列表，所以"把帧落成文件"这件事成立，也不缺格式；真正要新写的是记录"谁脏了"的反向索引，以及把设备这个写入口换成构建期出口。方案的第三条（边缘函数接回 `@app.on`）缺口最大，闭包落点与 `ctx.data` 都没有对到静态形态上。

## 一、 核心架构总览：同一份代码，双模输出

业务层的 @app.page、Signal 状态定义和 h.* 组件树保持 100% 不变，仅在底层输出通道（Sink）与交互路由上分流。

## 二、 Lakehouse 式静态引用树（JAMS 模式）核心机制

借用数据湖（Iceberg / Delta Lake）的 Catalog（元数据目录）+ Immutable Blobs（不可变数据块） 模型，彻底消灭全站重新构建和 CDN 缓存刷新问题：

1. 不可变帧文件（Immutable Blobs -> 存 CDN / R2）
	• 粒度切分：以 Slot（页面插槽）或独立数据列表为最小存储单元。
	• 内容寻址：每个 Slot 渲染出的操作帧数组（如 [set, append...]）计算 SHA256 哈希，存为 frames/{slot_name}-{hash}.json，设置 Cache-Control: immutable 永久缓存。
	• 模板复用：公共外壳（Shell）和固定结构利用 tmpl 原语直接存成静态 JSON 模板文件，不同页面按需引用。
2. 版本引用树（Catalog -> 存轻量 KV / D1）
	• 极简表结构，只记录当前全站生效的"快照指针"：
Route ("/post/1") -> { shell: "hash_A", nav: "hash_B", content: "hash_C" }。
	• 极低查询量：每次访问只需查一次 KV 拿到指针清单，免费额度（如 Cloudflare KV 每天 10 万次读）根本用不完。
3. 依赖冒泡与增量物化（基于现有 Signal 图）
	• Reflux 的 Signal 在首次渲染时天然记录了 Signal -> Computed -> Slot 的读取依赖图。
	• 当某条数据更新时，顺着反向依赖链向上冒泡，只重新计算并序列化受影响的 Slot，上传新 Hash 文件到 CDN，最后在 KV 中做一次原子指针切换（旧版本文件异步 GC 即可）。

## 三、 交互逻辑的平滑降级（@app.on 的双模兼容）

页面里的 @app.on(slot) 交互事件（表单提交、按钮点击、搜索过滤）在两种模式下无缝切换：

• 纯展示页（零后端算力）：剥离交互绑定，纯静态加载，后端服务器完全关机也能正常浏览。
• 轻交互页（无状态边缘函数兜底）：
	• 实时模式下，loom 提交通过 WebSocket 发送 {dest, data}。
	• JAMS 模式下，构建器自动把 @app.on 暴露为无状态 HTTP POST 端点（挂载到 Cloudflare Workers / Vercel Edge 免费层）。前端点击时发一次 POST 请求，边缘函数跑完业务逻辑后直接返回一帧 JSON 操作数组，浏览器喂给 Fluxen Wasm 原地局部更新界面。

## 四、 极简落地三步走

1. 后端抽象 FrameSink 接口：在 reflux/wire.py 出口处增加一个 StaticMaterializer 实现，把原本发往 Socket 的操作帧按 Slot 分组拦截并导出为 Hash JSON 文件 + catalog.json。
2. 前端编写微型引导脚本（reflux-static.js）：替代 WebSocket 客户端。页面加载时 fetch 一次 KV 获取当前路由的 Slot 哈希表，随后 Promise.all 并发从 CDN 拉取对应的 JSON 帧文件，按顺序喂给 Fluxen Wasm 执行。
3. 接入边缘函数适配器（可选）：复用现有的 @app.mount HTTP 路由能力，将 @app.on 注册表桥接到 Serverless 入口，实现零长连接的按需交互。

## 五、 走一遍具体形状

一页既有信号又有一条闭包落点，写成今天 reflux 的样子（实测跑过，`app._draw(FakeDevice(path="/post/1", app=app))`）：

```python
from reflux import signals
from reflux.application import create_app
from reflux.sdk import h

app = create_app()


@app.page("/post/{slug}", title="文章")
def post(ctx, match):
    count = signals.Signal(0).bind(ctx.slot / "post" / "count").view(lambda v: h.text(f"点赞 {v}"))

    def like(value: object) -> None:
        count.value += 1

    return h.frame(
        h.text(f"文章 {match.params['slug']}", variant="heading-1"),
        h.frame(source=count.slot, id="post-count"),
        h.loom(h.button("赞"), sink=like, submit=["button"], id="post-like"),
    )
```

这一次绘制发出的是两帧，按顺序：

```
[{"action": "set", "slot": "post.count", "data": {"source": {"default": "点赞 0", "scope": "remote"}, "type": "text"}}]
[{"action": "create", "slot": "", "data": {...shell...}}, {"action": "set", "slot": "routes", "data": {...page...}}]
```

第一帧是信号 `bind` 时的种子写，第二帧是壳加页。静态文件不需要新格式，就是这两帧原样（`Cache-Control: immutable` 的内容正是 `wire.draw` 打出来的字节）；要合成一个文件也行，动作列表按顺序接起来，渲染器按一帧一个事务应用，顺序在了语义就在。没有种子帧的页面（大多数）只有第二帧，它与 socket 客户端收到 `hello` 后的首帧逐字节相同。壳的 `create` 在全站每页都一样，所以"壳文件 + 页面文件"这个拆分自然成立，壳只算一次哈希，每路由一个页面哈希，catalog 就是路由到这两个指针。

前端这一半也有现成的口子：fluxen 的 `window.fluxenTransport`（`../fluxen/crates/ui_leptos/src/hook.rs`，ADR-0040）是一个 `{ emit(bytes), subscribe(push) }` 的钩子，`mount()` 读到它就不再开 socket（`crates/ui_leptos/src/lib.rs:406` 的三条路），编解码仍留在 Rust —— 钩子只搬字节，所以静态引导脚本是这样一个对象，不是第二个客户端：

```js
window.fluxenTransport = {
  emit(bytes) { /* 上行：POST 到边缘端点，回帧再经 push 字节喂回渲染器 */ },
  subscribe(push) { /* 载入：读 catalog、拉帧文件、按序 push(utf8 编码的帧字节) */ },
};
```

`reflux.js` 的 `start(ui)` 仍然拿 `mount()` 返回的那只上行为句柄发 `reflux:hello`（`www/static/reflux.js:272`），它进 `emit`，由钩子决定谁来答。

## 六、 对照今天的代码

### 对得上的

- API 名都对：`@app.page` 是返回结构的页面钩子（`reflux/application.py:1042`），`h.*` 是词表构造器（`reflux/sdk`），`@app.on(slot)` 是声明式上行落点（`reflux/application.py:1104`），`signals.Signal/Computed/Effect` 在 `reflux/signals.py`。
- 帧是动作列表、没有信封（DESIGN「协议」）：静态文件就是帧本身，不存在"再定义一份静态 wire"的活。实测首帧 `[create(shell), set("routes", page)]` 就是渲染器认的形状。
- 首次绘制确实会做依赖收集：读取信号的 effect/computed 记下来源（`signals.py:46` 的 `_tracking`），绑定槽把槽名写在信号/计算对象上（`Signal.bind` 在 `signals.py:142`，`Computed.bind` 在 `:270`，`keyed` 的 effect 在 `:196`）。

### 对不上的

- **依赖图不是"天然 Signal -> Computed -> Slot"。** 图上的节点只有 Signal、Computed、Effect，边是"读时记下"的订阅（`_observers` / `_sources`），槽不是图节点：它挂在信号对象上（`_slot`），由 effect 的闭包写出去。因此只有经过 `bind(slot)` 的信号才认得出"它脏了哪条槽"，而页面里大量写是命令式的 `ctx.slot(...).set(...)`（`slots.py:101`），那种写不留任何依赖记录。走查页的写法就是这样：`slots / "echo"` 被两个来源写，靠名字不靠图。
- **依赖图只在内存里，且是每次投递的。** 追踪栈是 ContextVar（`signals.py:46`），页面里建的信号属于那条连接、连接死就死；构建进程里没有一张跨构建存活的图。跨进程的"增量物化"得自己持久化反向索引（路由 → 槽 → 来源键），这份索引今天不存在；`docs/ideas/durable-signals.md` 正是它的另一半，也还没实现。
- **落点不在 `reflux/wire.py`。** `wire` 只造 dict（`wire.py:140` 的 `create`、`:145` 的 `set`），帧的唯一下行闸门是 `Device.send`（`reflux/application.py:342`，里面先过 `ingest.check_frame`，`:354`）。而且写槽需要投递：没有 ctx 的 `Slot` 写时就抛（`slots.py:165`），`.store()` 也要投递（`signals.py:214`）。构建期物化得先有一个替身设备 —— 现成的是 `tests/fakes.py` 的 `FakeDevice` 加 `app._draw(device)`，上面那段代码就是这么跑出两帧的 —— 或者新开一个 Device/outbox 层的出口，不是 wire 层。
- **上行是 `{dest, id?, data}`，不是 `{dest, data}`。** `ingest.DEST_KEYS` 三个键（`ingest.py:39`），多一个键整帧拒收（`ingest.py:246`）。`id` 是认领该落点的节点自己的 id（行的身份就是这么上行的），边缘端点若做 `@app.on` 的 HTTP 形态，请求体必须原样带 `id`。
- **`@app.on` 只是两种落点之一，闭包落点看不见。** 写在按钮旁边的 `sink=fn` 在绘制时才起名（`<路径>.<函数名>`），登记在该设备自己的表上，换页即换表，`reflux dests` 也列不到它（DESIGN「两种落点，一条界线」；`tests/test_landings.py`）。第三步"把 `@app.on` 注册表桥接到 Serverless 入口"只覆盖命名落点；闭包要接就得先改写成命名落点，或者把那次绘制的落点表也物化出去。这是整份方案里最大的一处缺口。
- **`tmpl` 不是服务端模板文件。** `wire.tmpl(name, data, params=…)`（`wire.py:234`，校验在 `ingest.py:151`）是注册给客户端渲染器的带 `$name` 洞的树，渲染器要先收到这条动作才能用，不是"存成静态 JSON 模板文件、其他页面按需引用" —— 跨文件的引用关系在线上不存在；能做的只是把重复结构收进一个 `tmpl` 帧，各页面再发那条注册。真要跨页共享的是壳：壳本来就只有一个 `create`，按文件分即可。
- **静态模式下 `ctx.data` 与认证没有落点。** 状态挂 `ctx.data`、随连接生灭（计数器页就是这样写的，`examples/zh/demo_counter.py`）；静态文件的种子写的是构建那一刻的值。声明了 `auth=` 的应用，登录面由框架的 `reflux:login` 等落点回答（`reflux/protocol.py` 的 `AUTH_VERBS`），没有服务器就没有门。所以"后端完全关机也能浏览"只对不挂连接态、不开认证的页面成立。
- **边缘函数与处理器形状没对齐。** 处理器是异步函数、拿 `Context`，可以触达 `ctx.device`（`draw`/`go`）、`ctx.devices()`（广播）；Serverless 端点没有设备表，也没有可枚举的房间。凡是用到广播、重画或连接态的处理函数都不能原样搬，方案没给这一类的替代写法。
- **按 Slot 切文件需要槽先有安放处。** 页转（`set` 到 `routes`）替换整棵页子树，槽在设备上比页活得久；一个只在某页 `create` 里被读的槽，它的帧必须排在那页之后才有效。所以文件粒度的依赖是有向的"页 → 它读的槽"，不能把槽当独立单元并行拉。`reflux/islands.py` 的 `__islands__.<page>.<key>` 前缀是现有最接近"区域"的命名，但它是槽前缀，不是渲染器认识的区域。

### 不确定

- 钩子把静态帧字节 `push` 进去时，`reflux:hello` 的上行与首帧到达的先后是否仍成立：socket 模式下首帧由服务器应答 `hello` 才发。钩子里是钩子自己先推帧还是等 `emit("hello")` 再推，没有实测过；渲染器会不会在 `hello` 之前直接接受帧也未验证。
- 壳只画一次这个事实（`device.shell_drawn`）在静态页面上由谁记：每次导航都是新的 `push`，钩子得自己分首帧（`create` + `set`）与后续页转（只有 `set`）。
- 信号的状态若来自模块级全局（多连接共享），构建期跑一遍那次绘制的初值取决于构建进程里模块加载后的状态；与实时模式下进程常驻的状态不同，增量物化前得说清"物化用的是哪一份状态"。

### 最小可行切的判断

如果只做第一刀：每路由在构建期用替身设备跑一次 `_draw`（或 `app.context` + 对应路由），把首帧（或首帧加种子帧）落成内容寻址文件，路由表直接写文件指针；不引入信号图、不做增量、不接边缘端点。这一刀今天所有零件都在（`FakeDevice`、`app._draw`、`wire` 的字节、`window.fluxenTransport`），而且它已经给出整份方案要换的东西：一个不需要 socket 的"载入器"。增量与边缘那两步都卡在上面三个缺口上（持久反向索引、闭包落点、无设备的环境），不应跟着第一刀一起报价。
