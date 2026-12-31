# MoonBit 版 reflux —— 三条路，成本差一个数量级

想法，未实现，没有排期。这是一份成本/收益判断，不是计划：结论是 SDK 证明件可选、并行宿主不做、替换宿主只在回答得了"为什么 Python 不够"时才成立。

## 一、先分清语言中立面与框架语义

语言中立的只有一层：schema 与 profile 到 SDK 的那一段。`schema/accrete.schema.json` 加 `profile/profile.json` 是唯一模型（`tools/vocabulary.py`），`tools/gen_sdk.py` 与 `tools/gen_rust.py` 只是格式器，T10 用字节对拍证明第二语言不是第二套方言。框架不是语言中立的：设备、一次投递、槽、信号、落点、认证这些语义只存在于 Python 代码、ADR、443 条单测与 13 道门里，没有一份语言中立的规格。

已落地的 Rust SDK 是证明件，不是宿主。`sdks/rust/src/lib.rs` 自己写着 no transport, no session, no routing, no ingest；它只把字节交给宿主，自己不跑应用。所以"MoonBit 版"有三种可能，成本差一个数量级。

| 路 | 是什么 | 新代码量 | 产出 |
| --- | --- | --- | --- |
| A | 同构于 Rust 的 SDK 证明件 | 约 1.2k 行 | 第三条语言证据，不是一个能跑的应用 |
| B | 并行的 MoonBit 宿主 | 重新表达约 2.2 万行 Python | MoonBit 能写应用，但与 Python 并行维护 |
| C | 用 MoonBit 替换 Python 宿主 | 同 B 的移植量 | 单一宿主，但要冻结特性数个月并放弃 Python 生态 |

中间没有便宜的桥。框架没有下行帧、非目标里明确"不做通用 RPC"，producer 必须在宿主进程里持有 device、ctx 与槽；所以 A 不会顺带长成 B，也没有"MoonBit 应用作为 Python 框架插件"这种形态。

## 二、A 的成本（已实测）

参照物就是 Rust SDK 的四个文件：`gen_rust.py` 420 行、`wire.rs` 130 行、`markers.rs` 90 行、`frames.rs` 543 行，约 1.2k 行。MoonBit 侧多一个 emitter，生成物约 700–900 行。

本机实测（2026-12-01，moon 1.0.0-rc1，moonbitlang/async 0.22.11）：native 后端直接跑通；core 的 Json 用插入有序的 Map，打出来的帧与 Python 同序（`[{"action":"create","slot":"","data":{"type":"text","id":"x"}}]`），所以 T10 的字节相等可复现；async 库自带 HTTP client/server、WebSocket client/server、TaskGroup、with_timeout 与有界队列。工具链已经在系统里，不需要新打包。

真正的成本不在语法，在字节契约：key 顺序、字符串转义、整数/浮点表示、省略的可选字段、恒写的默认字段（`scope: remote`）。Rust 的 `types.rs` 开头整段在讲这件事，还专门做了 `ordered_pairs` 与 `preserve_order`；MoonBit 版每一条都要对着 gate 修一轮。

工期：熟仓库的人 5–10 人日，不熟 MoonBit 的 2–3 周。风险是 1.0.0-rc1 仍是 RC，工具链与标准库 API 会动，依赖要钉版本。

收益是第三条证据：证明 `vocabulary.py` 到 emitter 这条路不是为 Rust 量身定做（MoonBit 没有 serde derive，可选值与枚举模型都不同）。可逆、不碰语义，但 MoonBit 开发者拿不到能跑的应用。

有一条现成反例说明第二语言的手写半衰得最快：`sdks/rust/src/wire.rs` 顶部注释今天还在写 `inject` 与 `patch.event`，而 wire 早已让 `inject` 退场（ADR 0031/0038）。生成物不会这样，手写注释会。

## 三、B 与 C 的成本

传输层反而不是瓶颈。async 库有 HTTP server 与 `Conn::from_http_server` 的 WS 升级，任务组、超时与有界队列正好对上"一连接读/写两个 task 加 outbox"；`moonbitstack/mooncat` 是 uvicorn 形态的 ASGI 服务器（native-only）；`moonbit-community/sqlite3` 有 native 与 wasm 两个后端。不是从零起服务器。

要重写的是语义层。今天要被重新表达的 Python 总量约 2.2 万行：框架 4,512 行（`reflux/*.py`）、SDK 1,579 行、示例 5,810 行（zh/en 两棵）、测试 6,807 行/443 例、门 3,233 行。MoonBit 侧不会等量，但量级在 1–1.5 万行。

不能直译的是 Python 承载的设计点，每一处都要重新设计而不是翻译：装饰器注册（MoonBit 没有装饰器，示例里"声明贴在被描述的东西上"那条纪律要重新表达）、`ctx.slot.status` 的属性寻址（无 `__getattr__`，得变成显式视图结构）、`with ctx.turn()`、kwargs 构造器、Protocol 视图、`dest` 里闭包落点的函数身份命名、信号的 `.value` 属性、`settle.maybe()` 的 `to_thread`、pydantic 闭包表、aiohttp 的 `ClientSession`、redis 与 fjall 两个 store。

示例就是文档（示例的形态先于行为被审），所以第二个宿主必然带出第二套文档树。今天是 zh/en 两棵，MoonBit 是第三棵。

门是白盒的：`gate_t2` 直接 `import App, wire, h`，在进程内断言。第二个实现不能复用它们；要么先花一个月把门改成黑盒（起子进程加 CDP 断 DOM），要么第二实现没有 conformance suite，只能人肉对齐。这一步本身是个独立决策：它把门从单测升级成规范测试，值得做，但不是移植的副产品。

工期：一个人 2–4 个月，期间仓库的语义还在动（2026-11 内 asyncio 迁移、signals、ADR 0006 三件连续落地）。维护税上，B 每次语义变更双份实现、双份门；C 不背双份，但用一次长冻结换，并放弃 pydantic、aiohttp、sqlite、redis 这套已验证生态与装饰器手感。两条都比 A 贵一个数量级。

## 四、收益逐条核对

- 性能：无。实测 100 µs/帧、100 设备 × 50 帧/秒约 0.5 核，瓶颈在浏览器 DOM；换语言不改变分母。
- 单二进制、去 Python：真实，但今天没有场景。分发承诺要重做——现在是 pip 装完就伺服页面（wheel 带 page、build hook 拉 bundle），MoonBit 侧要么要求 moon 工具链、要么发预编译二进制，页面资产打包与 pin 得自己再解一遍。这是工作，不是阻塞。
- wasm 与边缘：不成立。`mooncat` 的 serve 明确 native-only，async 在 JS 后端只是 limited/browser-compatible；reflux 是长连接加每设备状态，本来也不合边缘函数模型。
- 编译期闭包：有限。服务端的入站闭包校验仍然必须有（客户端不受你控制），MoonBit 省掉的是生产者侧的运行时错误；这个上限 Rust SDK 已经证明过。
- AI 驱动修改的可验证性：与 Rust 同级，是这套方案最强的一条理由。但它需要测量（生成正确率、返工率），而 Rust 已经提供了同等强度的验证，参考实现选 Python 也是已经做过的裁决。
- 学习 MoonBit：SDK 是合适的练习本（1.2k 行、有真实交付、可逆）；拿 2.2 万行加 13 道门当练习本不是。

## 五、裁决

1. 现在：宿主不做；A 是可选项。它符合仓库先例（Rust 就是证明件），1–2 周，收益是第三条证据，且不产生第二份语义。
2. 不做的判据不是"MoonBit 不好"，而是"没有一条收益需要换宿主"：性能不需要、部署不需要、wasm 服务器不存在、生态是负资产、语义双份是永久税。
3. 如果动机是"想用 MoonBit 写 reflux 应用"，那是 C，成本按 C 报：先回答"为什么 Python 不够"，再接受两三个月的冻结与生态放弃。偏好可以成立，但不能按 SDK 的成本报价。
4. 真要做宿主（B 或 C），前置不是写代码，而是先把语义抽成语言中立的 conformance suite（帧、行为轨迹、失败模式）；今天 13 道门是 Python 白盒，不是规范。没有这份东西，两个实现没有共同的"对"。

反转条件（任一成立再把 B/C 拿出来）：必须无 Python 的单二进制部署；MoonBit 成为主宿主语言（团队或生态决定，不是框架决定）；wasm 服务器侧成熟且 reflux 的目标形态改成边缘或内嵌。

## 附：本文数字的出处

- 行数：`wc -l reflux/*.py`（4,512）、`reflux/sdk/*.py`（1,579）、`examples/**/*.py`（5,810）、`tests/*.py`（6,807）、`tools/gate_*.py`（3,233）、`sdks/rust/src/*.rs`（1,568）。
- 性能：`docs/PERF.md`（T11），100 µs/帧、100 设备 × 50 帧/秒约 0.5 核。
- MoonBit 侧：moon 1.0.0-rc1（2026-11-26）native 实跑；Json 键序用一段 native 程序实测；async 包的 HTTP/WebSocket/任务组/超时 API 读自 0.22.11 的包源码；`mooncat` native-only 与 `moonbit-community/sqlite3` 的存在读自 mooncakes 文档，未编译验证。