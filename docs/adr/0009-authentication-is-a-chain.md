# 0009 — 认证是一条链：谁认领这条连接，配置决定顺序

Status: **Proposed**（2026-12-12），**已落地**：`reflux/hooks.py`（`AuthMethod` 点，`mode = "first"`）、`reflux/points.py`（`Point.__call__(fn=None, *, priority=100)`）、`reflux/application.py`（`Device.headers`/`Device.cookies()`、`Context.headers`/`Context.cookies`、`_authenticate`、`_token_method`）、`reflux/auth.py`（`Cookie` 方法、`Auth.methods`）、`reflux/channel.py` + `reflux/server.py`（握手头随连接走）。566 例测试绿。

## 1. 背景

reflux 只有一条进路：RPC 问答式登录。`reflux.login` 这个口子拿到 `(ctx, credentials, mode)`，返回 `(True, user, info)`，框架铸一个 token，客户端存在本地，下次 `hello` 带上来，`_adopt(device, token)` 把连接绑回那个人（`application.py:_on_hello`）。这条路的隐含前提是「reflux 是独立站点」：登录面是 reflux 画的，凭证是 reflux 发的，浏览器里存的东西也是 reflux 的。

真实部署里还有两种：

- **嵌在已有站点里**。宿主站点早就有会话，cookie 是它的；reflux 这一页只是其中一个区域。这时没有「登录面」可画——人已经登录过了，缺的是把宿主身份告诉 reflux。
- **别处登录**。同一个应用开在另一个窗口、另一个标签里登录了，本页应当跟着变成有身份；或者宿主的登录发生在别处，这一页只是晚一点加载。

这两种的共同点：身份不在 reflux 的 token 表里，而在一次 **HTTP 握手的头部**——cookie 是浏览器不需要页面代码就会带上的唯一凭证。而今天的 `verify` 只能由表单触发（`credentials` 来自一帧上行），连接期没有任何地方能说「这个人是谁」。所以问题不是「加一个 cookie 校验函数」，是「连接期的身份判断只有一种方法，且它写死在框架里」。

## 2. 决定

### 2.1 连接期身份 = 一条方法链，后面的覆盖前面的

`reflux.auth` 是一个**有序点**（`mode = "all"`，但由 `Hooks.chain` 消费，不是 `dispatch`）。每个方法是 `async (ctx) -> user id | None`：

- 返回字符串 → 记下这个答案，**继续问下一个**；后面的答案覆盖前面的；
- 返回 `None` → 「这里没有我的东西」，什么也不改；
- 全是 `None` → 匿名访客，即今天没有 token 时的行为。

为什么是覆盖而不是「第一个赢」：链序就是加载序，而两个内置方法的顺序是**先环境、后动作**——cookie 是站点早就放好的环境身份，token 是人刚刚亲手换来的动作身份；后者必须压过前者。若反过来（先到先得），一个过期的 cookie 会把刚登录的人挡在门外，或者一次显式登录被一个残留的 cookie 无视。

token 不是特例：框架自己就是链上的一个方法（`_token_method`，priority 100），所以「框架的方法」和「扩展的方法」只有优先级之分，没有地位之分。一条链里可以有任意多个，也可以一个都不加（只有 token）。

顺序就是注册顺序：`priority` 小的先问，同 `priority` 保持注册次序；而注册次序就是扩展白名单的次序（ADR 0008 §2.7「白名单就是顺序」）。**不再发明第二套顺序配置**——`config.toml` 里 `enabled = ["auth_cookie", "core", …]` 既是加载顺序，也是链序。

### 2.2 方法能读的只有 `ctx` 上的事实

`ctx.headers`（握手请求头，键小写）、`ctx.cookies`（`cookie` 头解析成 `{name: value}`，只按 `;` 与 `=` 切，不解引用、不解码）、`ctx.query`、`ctx.path`、`ctx.frame`（这一帧 `hello` 的载荷，token 就在这里）、`ctx.app`、`ctx.device`。别的没有——尤其没有上行帧里的自造头：一位客户端可以在帧里写任何东西，那不是凭证。

握手头在今天是被丢掉的：`server._upgrade` 拿 `web.Request` 做完 `ws.prepare` 就只剩 socket，`app.handle(WsChannel(ws))` 什么都不带。所以这一层先补：`_upgrade` 把请求头（小写键）交给 `WsChannel`，`Device` 存一辈子，`ctx.headers` / `ctx.cookies` 读它。解析只做切分：一个需要框架解释的 cookie 格式就是一份策略，而认证是链，不是策略。

### 2.3 拒绝是一个方法的事，不是链的事

方法手里的凭证无效（cookie 在、但会话已过期）就抛 `HookRejected(401, "会话已过期")`：`Hooks.chain` 记下理由、**跳过它、继续问后面的**。这样「过期 cookie + 刚登录的 token」得到的是 token 那个人，而不是「你从没登录过」。

全链没人认领时，最后一条理由留在 `device.data["auth_refused"]`，登录面可以照实说出「会话已过期」。

这与 skillforge 的链有两处刻意的不同：那里第一条 `AuthRejected` 就是 **HTTP 请求的 401**，整个响应没了；那里也是先到先得，后面的方法不再被问。reflux 的第一帧是一整页——拒绝既不该让页面消失，也不该让后面那条腿白长。

### 2.4 认证与挑战分开：链回答「是谁」，`login` 口子回答「怎么证明」

链是**静默的**：连接建立时跑一次，没人看得见。表单是**挑战**：链上没有方法认领时，应用画登录面（今天的行为不变），提交走 `reflux.login`，验证通过后框架照旧铸 token。

两者可以并存：一个部署可以「cookie 优先、token 兜底、都没有就画表单」。表单提交成功后 token 进入表，下一次连接 `_token_method` 认领——于是独立站点那条路一点没变，多出来的只是链上多了几个方法。

### 2.5 `Cookie` 是一等方法，但校验永远是应用的

`reflux/auth.py` 提供 `Cookie(name, verify, *, priority=90)`：从 `ctx.cookies` 取一个值，调 `verify(ctx, value)`（可以是协程），返回 user id 或 `None`。默认 priority 比 token 的 100 小——嵌入式部署通常要 cookie 赢。

它不解析、不验签、不查库：cookie 的格式归签发它的站点所有（签名、加密、或者只是一个待查的会话 id），框架猜格式就是开始替别人持有信任模型。

```python
from reflux.auth import Auth, Cookie

async def sso(ctx, value):
    return sessions.lookup(value)          # 宿主站点自己的会话表

app = create_app(auth=Auth(verify=verify_form, methods=(Cookie("sid", sso),)))
```

另一种写法不经过 `Auth`，直接上表：`app.hooks.reflux.auth(Cookie("sid", sso))`，扩展里就是这么写的。

## 3. 后果

- **独立站点零改动**：`Auth(verify=…)` 那条路照旧；token 方法自己就在链上。
- **嵌入式**：宿主在握手前写好 `Set-Cookie`，reflux 侧一行 `Cookie(...)` 就完成单点登录；不画登录面（链已认领），刷新后仍是同一个人（cookie 是浏览器带的，不是页面带的）。
- **别处登录**：链在每次连接时跑——新标签、重连、刷新都重新问一遍，所以「另一个窗口登录了」表现为下一次连接有身份；本页要在不重连的情况下跟上，需要一次重新问（`ctx.reauth()`，尚未提供，见 4）。
- **顺序是配置**：`enabled` 的次序即链序，同扩展内用 `priority`；不需要为「先 cookie 后 token」写任何新配置项。
- **拒绝可见且不致命**：一条腿的凭证过期不妨碍另一条腿生效；全链没人认领时，`device.data["auth_refused"]` 让登录面能说「会话已过期」，而不是静默显示登录框。
- **头的生命周期**：握手头跟着 connection 活，`abort`/重连就没了；不是「设备」的持久属性，刷新是新连接、新头。
- 测试：`tests/test_auth.py::TestTheChain`（cookie 认领、链在第一个认领处停、拒绝后页面仍跑、token 作为链上一员可被排到后面、cookie 解析不越界），`Scripted(headers=…)` 模拟握手头。

## 4. 还没做的

- **`ctx.reauth()`（不做）**：「别处登录了，本页跟上」不做自动跟随——那种「先在一个地方登录、另一个页面自己跟上」的形态本来就是该刷新的（OAuth2 跳回来时重定向挂掉、手动刷一下客户端页面也是一样）。链跑在每次连接上，刷新即生效；为一小撮站点加轮询策略不值得进框架。
- **写 cookie**：reflux 不 `Set-Cookie`，因为 WS 握手之后没有响应可写。想让 reflux 自己发会话 cookie，得在 HTTP 侧开一个端点（或让宿主代写）。当前裁决是不发：cookie 归宿主。
- **子进程技能**：它们没有 runtime，也不碰认证；这条链与它们无关。

## 5. 被否决的方案

- **给 `Auth` 加 `cookie=...` 字段**：一种新方法就要一个新字段，第三种（mTLS、签名头、query 令牌）再加。字段是「枚举已知方法」，链是「接受方法」——后者才配得上「插件」。
- **链序写进 `Auth` 的列表**：顺序可以在两处说了（`Auth.methods` 与 `enabled`），迟早不一致。谁注册谁决定 `priority`，配置只决定加载次序，一处。
- **在 `hello` 载荷里加一个 `headers` 字段，让客户端送 cookie**：客户端能伪造，且 `HttpOnly` 的 cookie 页面代码根本读不到。凭证必须来自握手，那是唯一浏览器自己发的。
- **拒绝时 401 整页**（照搬 skillforge）：reflux 的第一帧是页面，不是 API 响应；拒绝只该让那一条腿不生效。
- **先到先得**（skillforge 的链语义）：环境身份会压过动作身份，一次刚完成的登录可能被一个陈旧 cookie 无视。覆盖序才对得上「内置的两个方法按环境→动作加载」。
