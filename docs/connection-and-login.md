# 连接与登录：从握手到 ctx.user

一份写给**写应用的人**的说明，加一份写给**改框架的人**的对照。两半都要，因为这两件事在 reflux 里分属两侧：连接与握手是框架的，登录的"怎么证明"是应用的。

## 一、连接：谁先说，说了什么

页面加载后，客户端 runtime（`www/static/reflux.js`）做四件事，然后交班：

1. 收下 `mount()` 返回的上行句柄（`{ send }`）；拿不到就点名报错，别留一张静默的空白页；
2. `codec` 与 `token` 是**这一层自己的决定**，不是渲染器的：runtime 显式 `mount(el, {codec:"json", token})`，渲染器只负责拼进 WS 地址（fluxen ADR 0046 之后它连页面 URL 都不再读）；
3. `hooks.open` 里上行一帧 `reflux:hello`，载荷 `{path, query?, token?}`——**每一次连接**都发（重连是另一次握手，服务端那时是另一个人），不是"页面启动一次"——`path` 是**应用路径**（`<base>` 前缀已换算），`query` 只在有查询串时出现，`token` 只在浏览器存着凭证时出现；
3. 监听 `popstate`：后退/前进时上行 `reflux:nav`，同一种载荷；
4. 之后它只做镜像：读 DOM 上的 `reflux:path` / `reflux:title` / `reflux:token` 三个标记，写地址栏、标题、`localStorage`，并把页面选项的 `data-accent` / `data-round` 落成 `:root` 的 `--accent` / `--round`。

服务端 `_on_hello`（`reflux/app.py`）收到后，四步：

1. `location_of(frame)` 定下这个连接的 path 与 query；
2. `_authenticate(ctx)`：问**那条链**（见第二节末）「这条连接是谁」，第一个认领的方法把它绑回同一个人，全都没认领就**保持匿名**——不是错误，是"没有凭证什么也没换来"；
3. `request_draw(device)` 并 await：**第一帧就是这一页**；
4. 首次连接再 `announce("connect", …)`，交给应用自己的钩子。

刷新为什么还是同一个人：token 存在浏览器里，新连接带着它上来，第 2 步把身份接回去。所以"登录状态"在 reflux 里有两个位置——服务端的注册表（token→user）与浏览器的存储（token 本身），框架不信任任何别的东西。

## 二、登录：一个口子，一个元组

应用要认证，就写一个 `login` 口子：

```python
from reflux.site import app
from reflux.sdk import builders as h

@app.hooks.login()                       # 第二个参数可改线上的事件名：@app.hooks.login("登录事件")
def login(ctx, credentials, mode):        # mode 是 "login" 或 "signup"
    user = accounts.check(credentials)    # 你自己的验证：查库、问别的服务、绑 LDAP 都行
    if user is None:
        return (False, "用户名或密码不对")   # 失败：第二个元素是给人看的一句话
    return (True, user.id, {"nick": user.nick})   # 成功：账号 id + 应用自己的 info
```

返回值是**元组，第一个元素是成功标志**：

| 返回 | 框架做什么 |
|:--|:--|
| `(True, user_id, info)` | 绑这个连接、轮换凭证、重画页面；`info` 存进 `app.sessions[user_id]` |
| `(False, reason)` | 不绑定，把 `reason` 写在登录面上 |
| 别的东西 | 记日志，按失败处理，用框架自己的话说"形状不对" |

`user_id` 必须是字符串（框架的唯一事实）；`info` 是应用的自由形状，框架**从不读它的键**，只原样交回。

### 登录面

```python
@app.hooks.login_request()               # 自定义登录面；不写就用框架自带的两字段屏
def login_screen(ctx, state):             # state: "login" | "signup" | "refused"
    return h.frame(
        h.text("登录", variant="title"),
        h.input(tag="name", kind="text"),
        h.input(tag="password", kind="password"),
        h.button("登录", dest={"value": {"name": "login"}}),
    )
```

登录面画在保留槽 `auth` 里——**不是整页**，因为 `create` 会替换整页。`auth` 只表示登录面本身：登录成功时框架清空它；凭据标记另有槽 `TOKEN_SLOT`（`reflux:token`），shell 用一个 `display: contents` 的读槽渲染。fluxen 的 `open` 是显式布尔读通道（frame ADR 0089），不从 body 槽非空推导；把 `auth` 放进模态层时，`frame(place="viewport", slot={"open": ctx.slot(AUTH_OPEN_SLOT)}, dismiss=...)` 的 `open` 绑到 reflux 的保留布尔槽 `AUTH_OPEN_SLOT`（`reflux:auth-open`），body 里的 `frame(slot={"value": ctx.slot(AUTH_SLOT)})` 读登录面。框架打开登录面时同时写 `auth` 和 `auth-open`（后者是 `slot={"value": {"default": true}}` 节点，fluxen 的布尔读看到 true），登录成功同帧清空两者，登出/拒绝重写两者。

### 门：哪些东西要人

```python
@app.page("/settings", auth=True)         # 没有登录时：页面照画，登录面同时打开
def settings(ctx):
    return h.text(f"你好，{ctx.session.get('nick') or ctx.user}")

@app.on(app.slot / "go" / "secret", auth=True)    # 匿名发来的这个事件，处理器看不到它
def secret(ctx):
    ...
```

判定只问声明（`auth=True`），不看处理器内部。被拒的事件**在投递前**就被丢掉，应用永远不知道有人试过；框架自己打开登录面并记一行日志。`login` / `logout` 这些动词永远不被门拦——否则回到系统里的路自己堵死。

## 三、用户的登录信息在哪

| 你要的 | 拿法 | 说明 |
|:--|:--|:--|
| 是谁 | `ctx.user` | 字符串 id；匿名时 `None` |
| 应用自己的资料 | `ctx.session` | 就是 `(True, user_id, info)` 里的 `info`；匿名时 `{}` |
| 台账 | `app.sessions` | 按 user_id 索引，跨连接存活（重启即失，持久化是应用的事） |
| 别的设备 | `ctx.devices` / `ctx.device_of(id)` | 房间快照 |

`ctx.user` 是框架的、`ctx.session` 是应用的——这条线不要越，越了框架就得理解你的字段。

## 四、常见形状

```python
# 全部认证就是一个口子，三样东西各就各位：
from reflux.site import app
from reflux import Auth

app = create_app(auth=Auth(idle_window=3600))   # 设置（会话多久算闲置）走构造函数

@app.hooks.login()            # 验证：查库、问别的服务、绑 LDAP
@app.hooks.login_request()    # 登录面：字段与它的页面同一套
@app.hooks.shell()            # 外框：每个页面都在里面
```

`Auth(verify=…)` / `Auth(view=…)` 的老写法会被降级到同一个口子和同一个表面，运行时只有一张表；新代码用口子。

- 不做认证：什么都不写。没有 `login` 口子就**没有门**（不是一把锁着的门），`login` 帧会被当未注册拒掉。
- 撤销：`logout` 帧丢掉这个连接上的 token；下次连接就是匿名。

## 五、链：连接期谁来说「你是谁」

上面那套是**挑战**：没有人认领，就画表单，人填了才证明。还有一半是**静默**的——连接刚建立、页面还没画，就得知道这条连接是谁。比如 reflux 这一页嵌在别人的站点里，宿主的会话在 cookie 里；比如另一个窗口刚登录过。这些不是表单能问的，因为人已经登录过了。

于是连接期的身份判断是**一条方法链**（`reflux.auth`，ADR 0009）：每个方法是 `async (ctx) -> user id | None`，每个都会被问到，**后面的覆盖前面的**，全都没认领就是匿名。

```python
from reflux.auth import Cookie

async def sso(ctx, value):                # cookie 的格式归签发它的站点所有
    return sessions.lookup(value)         # → "user-ada" 或 None

app.hooks.reflux.auth(Cookie("sid", sso)) # priority 默认 90，排在 token（100）前面
```

- **框架的 token 也是一个方法**，不是特例，而且它排在 cookie 之后（100 > 90）：环境身份先读，人刚亲手换来的身份后读、并且覆盖它。所以「cookie 优先、token 兜底」只是两个 `priority` 的事。
- **顺序是配置**：`priority` 小的先问，同 `priority` 按注册次序；注册次序就是 `enabled` 白名单的次序（ADR 0008 §2.7）。没有第二套顺序配置。
- **能读的只有 `ctx`**：`ctx.headers`（握手请求头，键小写）、`ctx.cookies`、`ctx.query`、`ctx.path`、`ctx.frame`（这一帧 `hello` 的载荷）、`ctx.app`、`ctx.device`。帧里由客户端自造的头不算凭证；`HttpOnly` 的 cookie 页面代码也读不到——所以它只能从握手来。
- **一条腿的拒绝不是整条链的拒绝**：凭证在但无效（会话过期）就抛 `HookRejected(401, "会话已过期")`，链记下理由、跳过它、继续问后面的——于是「过期 cookie + 刚登录的 token」仍然是 token 那个人。全链没人认领时才落到匿名，最后一条理由留在 `device.data["auth_refused"]`，登录面可以照实说出来。页面照常画：第一帧是一整页，拒绝不该让页面消失。
- **链跑在每次连接上**：刷新、重连、新标签都会重新问。所以「别处登录了」在下一页/下一次连接生效；本页不重连就要跟上，需要一个重新问的入口（尚未提供）。

## 六、改框架的人看这里

- `app.hooks(name, event=None)` 是唯一的扩展点注册表：`login` / `login.request` / `shell`。
- `_attempt()` 调 `login` 口子、`_verdict()` 读返回值、`_enable_auth()` 在注册口子时建 token 表并挂上三个动词。
- `_refuse_gated()` 在投递前拦人；`_draw()` 在页面带 `auth=True` 且连接匿名时打开登录面。
- 登录成功后：drop 旧 token → mint 新 token → `device.data["user"]` → `app.sessions[user] = info` → 同帧清空 `auth` 槽并写 `TOKEN_SLOT`（新标记）→ 重画。登出同理：`auth` 槽放回登录面，`TOKEN_SLOT` 写空标记。
