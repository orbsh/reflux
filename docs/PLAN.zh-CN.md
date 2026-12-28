
## 登录模态的显式布尔可见性槽（`AUTH_OPEN_SLOT`）— 2026-12-28

- [x] `reflux.protocol.AUTH_OPEN_SLOT`（`reflux:auth-open`）与 `TOKEN_SLOT` 同属保留槽：fluxen 的 `frame.open` 是布尔读通道（ADR 0089），不能从 `auth` 里的登录面节点存在推导；框架在 `_open_auth` / `_logout` 同时写 `auth` 面与 `auth-open`（`{source:{default:true}}` 节点，fluxen `open_bool` 读为 true），登录成功的同一 `turn` 清空两者并写 `TOKEN_SLOT`。
- [x] 测试 `tests/test_auth.py` 断言拒绝事件/登录分别写/清 `AUTH_OPEN_SLOT`；`docs/connection-and-login.md` 的模态示例改为 `open=ctx.slot(AUTH_OPEN_SLOT)` + 内层 `source=ctx.slot(AUTH_SLOT)`。
- [x] 验证：reflux 725 例单测通过。
