# Rust 内核（PyO3）—— 逻辑进 Rust，处理器留 Python

想法，未实现，没有排期。它和 `moonbit.md` 评的是两件事：那份评"第三种语言写 SDK"，这份评"把框架内核换成 Rust、Python 只留处理器"。共同的前提是同一个问题——边界画在哪、一次投递跨几次——而不是语言本身。

## 一、为什么不是"换传输"

按 `docs/PERF.md`，100 设备 × 50 帧/秒时服务端每帧 106 µs（含传输）。传输只占其中一小截，真正的每帧工作在 ingest 校验、槽写、信号重算、帧构造与发送。所以只把 aiohttp 换成 Rust、逻辑留 Python，省下的是单核里的一小块，而处理器与设备表仍被 GIL 锁在同一个 loop 上——换传输不换核。要换就换内核：连接、设备表、页面树、槽、ingest、帧、outbox、路由匹配、token 表都进 Rust；Python 只剩处理器、page 函数、信号与外部 IO。

这不是"服务器换语言"，是把框架的状态机搬走，成本比换传输大一个数量级，收益也大一档。

## 二、形状与边界

```
Python（一个 asyncio loop）
  handler / page / signals / DB / 外部 HTTP
        ↑ 一次投递（已校验的数据）      ↓ 一批意图 / 一次 flush
Rust（tokio）
  accept · WS · 设备表 · 树与槽 · ingest · 帧 · outbox · 路由 · token
```

跨边界的单位必须是一次投递或一帧，不是一次槽写或一个节点；每连接同时最多一个在飞的投递，顺序与背压由结构给。

三个所有权问题必须先回答，成本在这里而不是 CPU：

1. 连接的生命周期归谁。今天 connection 与 device 是同一个对象，`channel.py` 的 `closed`/`last_seen` 就是全部真值；拆开之后 Rust 看 socket、Python 看 device，断开、空闲、close code 都要立规则。这是"两个真值"的老问题。
2. 帧的语义归谁。outbox 的丢中间、stale、空闲重画是框架规则（ADR 0002 §4），留在 Python 或整体搬进 Rust，只能选一边。
3. 顺序与取消。连接断了，Rust 取消在飞的 future，Python 取消它派生的子任务；超时仍归 Python 的投递预算。

## 三、边界粗细决定成败

- 细边界：Python 保留今天的写法（`ctx.slot(...).set()`、`Signal.value`、`view(fn)`、`ctx.devices()`）。每一次都是 FFI，节点还要从 Python dict 转成 Rust 树；一次投递四五次槽写加一次视图重算，就是十几次跨界。省下的解析成本会花在回调上。
- 粗边界：handler 收一个已校验的事件，返回一批意图（set 这个槽、append 这一行、emit 这一帧），Rust 应用、算帧、发送；一次投递两次跨界。

返回值式有一条硬伤：它推翻 `Context.emit` 已经写下的裁决——"saying is a device's act and not a handler's return"。理由今天仍然成立：返回值天然只说给自己的设备，`ctx.devices()` 的群发要么写成带设备地址的意图（返回值变成投递计划），要么广播继续走副作用（混合模型）；30 秒的流式回答也表达不了一条返回值。它是"handler 搬出进程"的价钱——MQ 需要可序列化的请求与应答——不是 in-process 的必需品。

in-process 的等价物是投递级缓冲：今天 `with ctx.turn()` 已经能把多个 ops 攒成一帧，把它从"块"放大到"整次投递"，用户 API 一个字不改，边界一样变粗；差别只有帧数（今天每个动词一帧，缓冲后一次投递一帧）。代价是示例与门里的帧数断言要跟着改，但那本来就是"一个投递一个回合"更想要的行为。

## 四、表示层：句柄、拷贝、字节

"Python 直接拿 Rust 解析好的结构体"有三种拿法，语义完全不同：

| 拿法 | 是什么 | 成本 | 适合 |
| --- | --- | --- | --- |
| 句柄（`#[pyclass]`） | Python 持有指向 Rust 结构体的对象，零拷贝；字段读是 FFI，可做只读映射 | 每次读一次调用 | 大对象、只读部分字段 |
| 拷贝（`pythonize` / `PyDict`） | 一次转成 dict/list/str/int，之后是 Python 原生 | 小事件亚微秒，6.5 KB 页树几十微秒 | handler 参数 |
| 字节（postcard / CBOR） | Python 拿到编码，还要按同一 schema 解码一次 | 同进程多一次编码 | 边界可能跨进程 |

- postcard 不是"已解析的结构"，是字节；"不用再校验"是真的，"零成本"不是。它不自描述，两端必须同一 schema；Python 侧有 pypostcard 这类社区实现，但不成熟。真要给跨进程留门，CBOR（cbor2 成熟、自描述）更稳；postcard 适合两端都是 Rust。
- Rust 产出 Python 表示：`pythonize` 或手搭 `PyDict`；pydantic 模型可以构造，但 import 类会二次校验，`model_construct` 跳过校验又要自己递归构造，通常不值得——handler 收 dict 加 `TypedDict` 注解就够。
- 反向（Python 的节点进 Rust）：SDK 的 dict 已经 JSON 化，Rust serde 解析一次；或者把 builder 也做成 Rust、Python 只拿句柄，节点从不落成 Python 树——更彻底，但 SDK、测试、内省全要改。
- 机制不是风险：pyo3 0.29 的 `Python::attach` 在 `effector/crates/runtime/src/carrier/python.rs` 里已经用过；async 桥用 pyo3-async-runtimes 或一条专用 loop 线程。

## 五、schema：词汇表与应用负载要分开

- 词汇表（accrete 的类型与 profile）：schema 是源（fluxen 的导出快照加 `profile/profile.json`），Python 与 Rust 都是 emitter。不要让 Python 类型反过来生成词汇表——那是把词表所有权搬回 reflux，违背 I5。
- 应用负载（handler 收到的 `data`）：今天是不透明的，`check_uplink` 只校验信封键集。要让 Rust 校验它，app 得为每个 sink 声明载荷 schema——这是一层新的框架面，不是现有 schema 给的。
- 实现用构建期 codegen（typify 或自写 emitter，和 `gen_rust.py` 同模式），不要运行时 JSON Schema 校验：慢、错误信息另一套、多一个真值。一致性用 parity 测试对拍，拒绝原因也要对，不只看拒绝。
- 顺带一个真收益：粗边界下帧由 Rust 构造，出口的 `check_frame` 变成"构造即合法"；入口的 `check_uplink` 仍然要在（客户端不可信）。今天是两道门都在 Python。

## 六、响应式能不能进 Rust

拆成三件：图（状态、版本、依赖边、传播、相等抑制）、计算（`view`/`keyed`/`Computed(fn)`/`Effect(fn)`，全是 Python 可调用物）、去处（槽写 → 帧）。

- 图能搬：节点、版本、dirty、传播次序、相等抑制都是机制，每连接一份正好对上设备。
- 计算搬不动：每次重算一次 Python 回调，计算里每次读信号一次 FFI，产出的节点再转回 Rust。counter 两个视图无所谓；keyed 一百行就是一百次回调加一百次转换。
- 重入：effect 写槽是在传播中途回调进 Python、又从 Python 写回 Rust；今天 `signals._queue` 管次序，Rust 侧要有变更队列并防 GIL 重入。
- 相等语义：`Signal` 的值可以是任意 Python 对象，`_equal` 默认 `operator.eq`；搬到 Rust 要么规范化成字节比较（浮点、NaN、dict 顺序、自定义 `__eq__` 全变），要么每比较一次回调。
- 作用域：页面内的信号属于连接（好搬），模块级信号跨连接共享（图在 Rust 就得知道所有设备）。

结论：图进 Rust、计算留 Python，等于把边界又做细；整体进 Rust 的前提是视图从函数变成数据（声明式 spec），那是页面写法的大改，比换传输大一个量级，而 ADR 0005 才刚落地（2026-11-26），等于把新设计再推翻一次。

另一种"reactive"是服务端持树加 diff：Rust 确实让成本那条反对消失（Python 0.37 ms/回合，Rust 可能几十 µs），但影子状态那条反对不消失——同一个值在服务端和客户端各一份，而 wire 的 ops 本来就是为了不要它。

## 七、流式（LLM 输出）与缓冲

流不是一次投递。chat 的 `send()` 处理完帧就返回，回答是 `launch(stream(...))` 起的独立 task，每块一次 `reply.patch(..., op="append")`，不在任何 turn 里——所以投递级缓冲碰不到它。缓冲只有在放错作用域时才有影响：如果做成"handler 结束才发"，30 秒的回答会一个字都不显示。

三档粒度：

1. 按写（现状，turn 之外）：一动词一帧，延迟最低，帧数最多。
2. 按投递：普通 handler 一投递一帧；流式 task 不吃这条，它自己按块 flush。
3. 按时间窗（Rust outbox 合并，16–50 ms）：所有写入队，窗口到了一次发；块间隔 10–50 ms，20 ms 窗口不可见，帧数砍三到五倍。

数字上流不是瓶颈：100 块/秒 × 106 µs ≈ 1% 核；真正的成本在浏览器，每帧一次文本 mutation，合并是收益。两个真风险在策略：

- append 型 patch 不能丢，也不能与 `set` 合并。outbox 今天"丢中间 + stale 重画"对 `set` 是对的（后面有全量帧），对 append 流有损——中间 chunk 丢了，后面没有全量帧能补（reply 槽不是 signal，重画时 chat 状态还没记录完）。流式路径的 flush 必须"合并或全保留"，与普通帧分开。
- 顺序与取消：窗口保持每设备 FIFO；stop/断开时窗口里剩下的块发不发（那条"⏹"）要有确定答案。

## 八、成本与收益

成本：

- 语义层约 3k 行搬 Rust：signals 525、slots 231、ingest 233、routes 345、dests 201、auth 183、stores 226，加 `application.py` 里的状态机。
- auth 与 stores 最容易被低估：token、会话、sqlite/redis/fjall 要么在 Rust 重写，要么每次回调 Python（回调就抵消收益）。
- async handler：Rust 内核要驱动 Python 协程，每设备一个在飞投递，取消/超时跨两段。
- 测试：443 条单测一半要重写（fake device、`run_sync` 是进程内对象断言）；13 道门是黑盒能留，参考应用要跟 API 改。
- 打包：maturin 轮子矩阵、Nix、CI；纯 Python 分发没了。
- 工期：粗估 3–5 个月。

收益：

- 每帧成本：非 handler 部分移出 Python，粗边界下可能从 106 µs 到 30–50 µs。这是唯一要先量的数。
- 校验统一：一条 schema 出两种语言的类型，拒绝路径可对拍。
- 多核：只有设备分片且 handler 侧也能并行才成立；单 GIL 下 handler 仍是全局锁，3.14t/子解释器是另一条独立的路。
- MQ 可选：executor 接口两个实现（进程内默认、远程可选）；远程模式要设备亲和、请求/应答、超时、重放取消——接口能藏语法，藏不住语义。

## 九、下一步（若做，先做 spike）

三个实现同机同负载量，页面选 echo（纯数据槽）、counter（信号加 view 回调）、chat（流式加多设备）：

1. 现状：106 µs/帧。
2. 粗意图：Rust 状态 + Python 纯函数返回意图。
3. 细槽 API：Rust 状态 + 现在的 `ctx.slot` 写法。

粗意图到不了 50 µs 以下，或细 API 与现状持平，这个方向就不成立。通过之后的迁移顺序：schema 到 Rust 类型 + ingest 双实现 + parity 门（不动 API）→ 设备表与槽（API 变意图或投递缓冲）→ 信号与视图（最后，也最难）。

动手前先回答一个设计问题：处理器的写是副作用还是返回值？副作用式天生细边界，返回值式才粗，但它要付广播、流式与 MQ 的账。in-process 的折中是投递级缓冲——保留副作用写法，只改 flush 的作用域。