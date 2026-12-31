
## 登录模态的显式布尔可见性槽（`AUTH_OPEN_SLOT`）— 2026-12-28

- [x] `reflux.protocol.AUTH_OPEN_SLOT`（`reflux:auth-open`）与 `TOKEN_SLOT` 同属保留槽：fluxen 的 `frame.open` 是布尔读通道（ADR 0089），不能从 `auth` 里的登录面节点存在推导；框架在 `_open_auth` / `_logout` 同时写 `auth` 面与 `auth-open`（`{source:{default:true}}` 节点，fluxen `open_bool` 读为 true），登录成功的同一 `turn` 清空两者并写 `TOKEN_SLOT`。
- [x] 测试 `tests/test_auth.py` 断言拒绝事件/登录分别写/清 `AUTH_OPEN_SLOT`；`docs/connection-and-login.md` 的模态示例改为 `open=ctx.slot(AUTH_OPEN_SLOT)` + 内层 `source=ctx.slot(AUTH_SLOT)`。
- [x] 验证：reflux 725 例单测通过。

## 协议 43：slot/dest 通道 map（reflux SDK 与 Rust SDK 同步）— 2026-12-30

- [x] schema 同步：`tools/sync_schema.py --write` 接受 fluxen 协议 43 导出（sha256 `1f5087f0…`，84 716 B，75 `$defs`；`SlotMap`/`DestMap` + `SlotBind`/`DestBind`，退役 `Source`/`Sink`/`Open`/`TileViewSource`，新增 `InputAttr`/`OpenAttr`/`UploadAttr` 与 `PickerAttr.prefetch`）；`schema/README.md` 更新快照信息；`sync_schema` 无漂移。
- [x] Python SDK：`tools/gen_sdk.py` 重生成 `reflux/sdk/types.py`、`builders.py`（`gen_sdk.py --check` 同步）；`reflux/sdk/_parse.py` 把旧 builder 关键字（`source`/`sink`/`options`/`placeholder`/`open` 等）折入 `slot`/`dest` map，去掉旧的 `slot`→`name` 兼容归一（一次性改名）；示例（`examples/{zh,en}/demo/page.py`、`demo_chat.py`）的 `TEXT_VALUE` 改为 `/slot/value/default`；单测 726 例全绿。
- [x] Rust SDK：`tools/gen_rust.py` 重生成 `sdks/rust/src/types.rs`；`Source`/`Sink` 手写模型下沉为 `SlotBind`/`DestBind`（`name` 键，`scope` 只在显式给出时输出），生成的 `let mut slot/dest` 在没有写入时不再带 `mut`；`sdks/rust/src/markers.rs` 与 `src/bin/frames.rs` 按当前生成签名重写；`cargo check --offline` 通过，`gate_t10` 9/9。
- [x] 浏览器门：`tools/vendor.py build --fluxen ../fluxen` 装当前 fluxen 构建（协议 43 wasm/CSS）；`gate_t2` 的 tmpl 模板与 patch 路径改到 `/slot/value/default`；`gate_t3` tiles 默认条目按 fluxen 当前 `cast_list` 语义计入（3 行 = 1 默认条目 + 2 槽行）；`gate_demo` 按新 map 形状读槽名与 payload；fluxen 修 `picker` 卡片锚定到 `.picker-chip`（loom 里 picker 根盒被更高的按钮拉高时，卡片头不再盖住 chip）。
- [x] 验证：`python3 -m unittest discover -s tests -t .` 726 例；`gate_t0` 7/7、`gate_t2` 12/12、`gate_t3` 15/15、`gate_t4` 10/10、`gate_t6` 9/9、`gate_t7` 4/4、`gate_t8` 5/5、`gate_t9` 17/17、`gate_t10` 9/9、`gate_ingest` 12/12、`gate_chat` 12/12、`gate_demo` 21/21、`gate_settings` 14/14、`gate_tree` 8/8、`gate_upload` 11/11、`gate_interval` 18/18。

## 协议 44 下游同步（chips、_acc 绑定、示例与迁移指南）— 2026-12-31

- [x] `bindings/acc-py`：`Cargo.lock` 的 fluxen 锁从 `8b9e135`（协议 43）升到 `9e05b3c`（协议 44）；`tools/build_acc.py` 重建 `reflux/_acc.so`（2,333,576 B）；`reflux/acc.py` `PROTOCOL_VERSION` 21 → 44；`tests/test_acc.py` 新增 chips 帧经原生 codec 往返用例（11 例通过）。
- [x] Python SDK / 示例：`reflux/sdk/h.py` 补出 `chart` 与 `chips`（`h.chips(value=..., part=...)`）；`examples/{en,zh}/demo_chips.py` 新增 `/chips` 页面并注册进参考应用（`/chips` 路由同步到路由断言）；单测 727 例通过。
- [x] 迁移指南：`docs/MIGRATION.md` 与 `docs/MIGRATION.zh-CN.md`（协议 43/44 的 wire/SDK 变化、`Source`/`Sink` 改为 `from reflux.sdk import ...`、扩展没界面的排查、MVVM API 未变的说明）。

## Builder 通道 map：旧关键字全部退役 — 2026-12-31

- [x] `reflux/sdk/_parse.py` 删除 `Source`/`Sink`、`_assemble_node`/`_prepare_tree` 及旧关键字折叠；builder 直接接收 `slot`/`dest` map（`slot_map`/`dest_map`），`parse` 不再重写树，`parse_node` 只做本地校验与 landing 标志传播；`profile`/生成器（Python + Rust）同步改为直接 slot/dest 参数，`gen_sdk.py --check` 与 `cargo check` 通过。
- [x] reflux、reSKILL、company-skills 的调用点与单测迁移；新增迁移指南 `docs/MIGRATION.md` / `.zh-CN.md`（覆盖外部 skill 的 MVVM/builder 面）。 reflux 730 单测 + 全部 gate 通过；reSKILL 320、company-skills 244 通过。
