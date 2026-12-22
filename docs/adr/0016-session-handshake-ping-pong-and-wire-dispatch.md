# 0016 — 会话语义：握手、ping/pong、wire dispatch 与客户端插件

Status: **Proposed**（2026-12-22）。只记录决定，尚未实现。

## 1. 背景

- reflux 的服务端通道是 `WsChannel`；aiohttp 的协议层 ping/pong 只能证明 TCP/网络栈活着，页面主线程卡住、事件循环外的工作停摆时它照样会回 pong。客户端需要一个属于会话层的存活探针。
- fluxen 已经不再内置传输：字节流由宿主 JS 提供（fluxen 的 `host.js` 或 reflux 自己的 `www/static/reflux.js`）。因此握手、ping/pong 都不能放进渲染器或 fluxen 的 Rust 侧。
- reflux 已经有扩展注册表和 dispatch（ADR 0008）。扩展如果想在 wire 边界工作（例如处理 ping、观察原始帧、在编码前改帧），现在没有任何挂点；只能硬编码进 `application.py` / `server.py`。
- reflux 的 WS 客户端是 `www/static/reflux.js`（它有自己 `new WebSocket` 与 `options.transport`），不是 fluxen 的 `host.js`；所以客户端会话实现不能依赖 fluxen host.js 自动获得，两个宿主必须各自实现同一份会话协议。

## 2. 决定

### 2.1 四个 wire dispatch 点

reflux 的 `RefluxHook`（`reflux.*` 前缀）增加四个点，覆盖一条消息的完整路径：

| 点 | 时机 | 载荷 |
| --- | --- | --- |
| `reflux.recv_raw` | 通道收到原始消息，codec 解码之前 | 原始 `bytes` 或 `str` |
| `reflux.recv_frame` | codec 解码为 action list / `Outflow` 之后，ingest 检查与业务 dispatch 之前 | 解析后的 Python 对象 |
| `reflux.send_frame` | 出站动作列表 / 控制帧编码之前 | 待编码的 Python 对象 |
| `reflux.send_raw` | 编码成字节 / 文本之后，交给 socket 之前 | 待发送的 `bytes` 或 `str` |

四条规则：

1. 每个点是一轮 `all` 模式的异步 dispatch（优先级排序，同优先级按加载顺序）；事件是一个可变对象，带连接、方向、`payload`、`handled: bool`（默认 `False`），必要时带解码后的 codec / 设备信息。
2. `recv_raw` / `recv_frame` 的 handler 可以设置 `handled = True` 消费这一帧：之后的点、解码、ingest、设备日志和业务 dispatch 都不再执行。服务的响应由 handler 自己经连接发送（发送仍走 `send_*` 点）。未消费的帧继续按原路径走。
3. `send_frame` / `send_raw` 的 handler 可以修改 `event.payload` 或设置 `handled = True` 丢弃这一帧；未处理时原样继续。所有 handler 都执行完（按优先级），除非某个点声明了短路语义；当前四个点都允许继续观察。
4. dispatch 不替代普通 uplink 的 `dests.dispatch`：四条点只围住**协议帧的边界**，业务落点仍在 `recv_frame` 之后。

实现顺序：接收侧 raw → decode → recv_frame → ingest → uplink；发送侧 send_frame → encode → send_raw → socket。

### 2.2 会话帧格式

会话帧一律用 WebSocket **binary** 消息，不用字符串，不用 JSON 对象；最短一字节。第一字节是操作码：

```
0x01                  ping（无负载，1 字节）
0x02                  pong（无负载，1 字节）
0x03 handshake       握手
```

握手体：

```
[0x03][version: vint][flags: u8][TLV...]

vint        = 无符号变长整数（与 reflux/acc 一致的最小宽度编码；这里允许 1 字节）
flags       位图：
            bit 0 = 服务端启用客户端 ping
            其余位保留为 0
TLV         = [tag: u8][len: vint][payload: bytes]，零个或多个，按 tag 升序
tag 1       = ping 间隔（payload 为 vint 毫秒数；flags bit0 未置位时可省略）
tag 2       = 客户端插件 JS 源码（UTF-8；见 §2.5，暂不实现）
未知 tag    忽略（握手是前向扩展的，不能因为多了字段就断开）
```

- 客户端握手可以带自己的版本，也可以不发版本号（`version = 0` 表示未声明）；服务端不能等客户端握手才发自己的：双方在连接建立后各自独立发送自己的握手帧，互不等待，也不要求顺序。
- 客户端可能完全不发握手；服务端照样先发自己的握手，并按其默认假设（未声明版本不拒绝）继续。
- 握手帧不进入 fluxen 动作列表、不进入业务日志、不计 refused；由 `recv_raw` 上的会话扩展消费。

### 2.3 内置 ping 扩展

内置扩展（作为普通 reflux 扩展加载，注册在 `reflux.recv_raw` 与握手信息收集上）：

- 看到 `recv_raw` 载荷是单字节 `0x01`（binary）时，设置 `event.handled = True`，随后经连接发送单字节 `0x02` pong（binary）。它不解析业务、不碰设备、不记业务日志。
- 扩展加载且启用时，在服务端握手 `flags` 置 bit 0，并在 TLV tag 1 写入 ping 间隔；未加载/未启用时 bit 0 为 0，客户端就不会发 ping。
- 服务端不主动发应用层 ping（协议层 WS ping 仍由 aiohttp 管）；应用层 ping 的方向是客户端→服务端，pong 是服务端→客户端。
- 客户端收到 `0x02` 只作为会话层活信号，不推给 fluxen。

### 2.4 客户端 ack 与 ping 开关

宿主 JS（fluxen 的 `host.js` 或 reflux 的 `www/static/reflux.js`）负责：

- 连接打开后发送自己的握手（如果它有版本/信息；可以省略），同时独立读取服务端握手，不等待。
- 收到服务端握手时调用 `hooks.ack(ctx)`，ctx 包含服务端版本、`ping` 是否启用、ping 间隔以及未来字段（插件等）。宿主按服务端握手决定是否开启定时 ping（默认按 bit0 / tag1）；没有握手、没有 ack 或服务端未启用时不发 ping。
- 启用后按间隔发送单字节 `0x01` binary；收到 `0x02` 视为会话活信号并重置静默计时。ping/pong 永不进入 fluxen 的 transport/帧解码路径。

### 2.5 客户端插件（只记录，不实现）

- 服务端握手可以通过 TLV tag 2 下发客户端 JS 源码；`host.js` 的 `hooks.ack`/插件注册表负责执行/注册，使服务端扩展向客户端交付行为。
- 边界：插件属于宿主层，不是 fluxen 帧；宿主必须先完成握手解析再注册插件；插件加载失败不得破坏已有业务帧路径。
- 本期不实现插件加载、签名、缓存与隔离；只锁定握手能携带它、客户端有注册入口。具体 API 留给后续 ADR。

## 3. 非目标 / 边界

- 不把 ping/pong/握手放进 fluxen Rust 或 fluxen 的帧格式；fluxen 只看到宿主提供的业务字节流。
- 不改变 `reflux:hello` / `reflux:nav` 等业务上行；不把会话帧塞进 `Outflow` 或 action list。
- 不在服务端做“等客户端握手再回复”的请求-响应握手；两边独立发送。
- 不实现插件加载（tag 2 目前只约定存在）。

## 4. 影响

- reflux：`RefluxHook` 增四个点；`WsChannel`/`application.handle` 在收发路径上插 dispatch；新增内置 ping 扩展；握手信息由会话层收集并在连接建立时发送。
- fluxen host 与 reflux.js：各自实现客户端会话层（握手发送、ack、ping 定时、pong 丢弃）；fluxen 渲染器保持传输无关。
- 测试：新增 dispatch 顺序/短路测试、二进制帧短格式测试、握手双向不互相等待测试、ping 扩展开关决定客户端是否发 ping 的测试。
