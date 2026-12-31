# reflux

[English](README.md) | **中文**

一个由生产端发送**操作**而不是 HTML 的 UI 栈。

浏览器运行一个 WebAssembly 渲染器，它只认识一套词表（accrete：渲染器自己实现的节点与动作集），
对应用一无所知。你的进程用这套词表构建节点并发送小帧：*创建这段结构*、*写这个槽*、*追加这行*。
页面把它画出来，并把用户做了什么送回来。

这里没有模板，没有针对每个应用单独编译出来的东西；界面怎么变，渲染器 loom 都不用变。

## 卖点——这里不寻常的地方

- **一套页面树，三种部署模式。** `App(mode="dynamic" | "hybrid" | "static")`：纯 WebSocket、
  缓存结构帧 + WebSocket、或缓存结构帧 + POST 上行（无 socket、无认证）。`@app.page(..., pure=True)`
  声明哪些路由可缓存；hybrid 在 socket 建立前先用 CDN 送来的结构帧完成首屏，static 把同一页面
  变成无需 socket 的 HTML/JSON 服务。
- **构造上就是 CDN 原生。** 缓存单位是内容寻址的**结构帧**（`<hash>.acc`，hash 是 128 位内容摘要：
  sha256 截断到 16 字节，base64url，22 字符；默认二进制 `acc`，`App(cache_codec="json")` 可切可读 JSON）——永久不可变，按
  `prefix` 写到 S3，按 `cdn_base`/`cdn_prefix` 从 CDN 读取，通过一个 30 秒短缓存的 302 查表到达。
  没有构建步骤，也不需要 purge：失效接口（`app.snapshots.delete` / `delete_route` / `clear`）只
  删索引条目，新内容得到新 URL。以 `extensions/s3_cache` 扩展形态提供（`reflux[s3]`）。
- **MVVM 跑在后端。** 依赖追踪的 signal、computed、effect 和槽与你的模型住在一起，页面是这条
  连接状态的投影。没有客户端模型、没有 API 翻译层、没有虚拟 DOM 与树 diff——变化只重新执行读过它
  的读者，并写出一条槽操作。`@app.island` 让重复区域拥有自己作用域的 MVVM。
- **动态界面，不是模板。** 一套小而封闭的词表（18 个 accrete 节点类型、八个线上动作）构建实时
  页面：细粒度 `set`/`patch`/`append`/`move` 帧，经 `patch(op="append")` 流式续写，按身份键控的
  列表行，拖放、上传，以及图表、3D 查看器、编辑器、关系图的模块宿主。所有东西都不需要按应用编译。
- **AI 原生面。** 一份小的机器可读规格（`profile/profile.json` +
  `schema/accrete.schema.json`）生成 Python 与 Rust 的类型化 SDK；两端都校验封闭键集，所以 AI
  （或人）用一种后端语言就能改界面与行为，拼写错误在构造期/边界就报错，不会变成静默失败。
  参考应用 `/chat` 页面自带流式、停止、单飞与 OpenAI 兼容的 SSE 接缝（默认 `Scripted` 离线可跑）。
- **零客户端构建，单一状态，两个 SDK。** 一个自包含 wheel 携带页面和 wasm 渲染器——不需要 npm、
  打包器或按应用写 JavaScript。Python 与 Rust 生产端从同一份生成规格发出逐字节相同的帧
  （`gate_t10` 对拍）。

## 三部分

| 部分 | 位置 | 职责 |
|---|---|---|
| 生产端（producer） | 你的代码，Python 或 Rust | 用生成的 SDK 构建节点与帧 |
| 宿主（host） | `reflux/application.py` | 伺服页面、持有设备、路由与上行落点注册表 |
| 页面（page） | `www/` | 静态外壳 + `reflux.js` runtime + 渲染器 loom（安装得到，不入库） |

它们之间的线只有一种方言：accrete 的九个动作；一帧**就是**这些动作组成的数组——没有信封
（渲染器不解码别的东西）。`reflux/wire.py` 就是这一层，也是唯一构造帧的地方。

## 为什么页面在这里画

交互是 UI 里最难的那一半。画一份文档是纯函数；让一块实时屏幕与实时模型保持一致——而模型又在
被点击、定时器、socket、数据库改变——才是应用腐烂的地方。每个框架都在回答一个问题：模型变了，
谁重画，谁决定？

这里的答案是**依赖追踪**，MVVM 意义上的：一个值记录谁读过它（`Computed` 或 effect 通过读来
订阅），变化只重新运行那些读者；绑定到槽上的值写出槽操作，渲染器重画读这个槽的节点。两级
细粒度，且都不是树 diff：没有东西声明依赖，所以也没有依赖声明错——没有会和代码漂移的依赖数组，
没有要协调的虚拟 DOM，没有「记得把那个标签也更新一下」。相等的写不算变化，所以一次写出相同值的
绘制什么都不发送。列表按行 id 保持身份，重排是一条 `move` 操作，不是重建。

不寻常的地方是这套机制跑在哪里：**在后端。** 页面拥有节点与槽，不拥有你的领域对象，所以没有
需要和服务端保持一致的客户端模型。处理器紧挨着它要改的模型，能做这一侧能做的事——查询、调模型、
遍历图——然后写出它刚读到的值：

```python
@app.on(slots / "row" / "remove")
async def remove(ctx, frame):
    await items.delete(frame["id"])    # `items` 是你的: 仓储、会话、HTTP client
    rows.value = await items.all()     # 读了 `rows` 的东西重画；别的什么都不用通知
```

熟悉的替代方案是客户端应用加一层 API 契约。它能工作，但交互问题并没有消失——它变成让两个模型
保持一致：每屏一个 JSON 形状、从领域对象到它的翻译、再翻译成视图状态，以及第二个可能出错的地方：
「屏幕显示的是什么」。这个切分还决定了交互能在*哪里*被回答：服务端记得的东西要经过契约往返，
已经在客户端的东西是一份可能漂移的副本。

这里没有副本。屏幕是这条连接状态的投影，状态是应用自己的对象，回答点击的函数就是修改它们的函数。

代价直说：

- 每次交互一个往返——没有内置乐观更新（除非你自己写），没有离线
- 连接断开时屏幕冻结：socket 自己的心跳会发现，重连后重画
- 渲染器是一个固定词表的 wasm，界面受它能画的东西限制
- 每次交互是一次 Python 调用——`async`（ADR 0002）且便宜，但慢查询还是慢

换来的是单一状态、单一语言、单一回答交互的地方。决定记录在
`docs/adr/0006-the-page-is-the-backend.md`。

## 安装

    pip install reflux            # 或: uv add reflux

wheel 是自包含的：它携带页面（`reflux/www/`）以及里面的渲染器 loom，所以从已安装的 reflux
启动的服务不需要网络请求、不需要你这边做任何构建，就能伺服页面。

    python3 -c "from examples.zh.demo_app import app; app.serve_forever(8000)"

loom 是在**构建 wheel 时**放进去的（`hatch_build.py`）：`www/static/vendor/fluxen/` 下已经有
安装好的包就沿用，否则拉取最新的渲染器发布，然后把 `www/` 复制为 `reflux/www/`。在没有包的机器上
构建 wheel 需要一次网络；运行 wheel 永远不需要。

从 checkout 跑同一件事是一条命令、零构建：`python3 tools/vendor.py fetch` 把 loom 放到
`www/static/vendor/fluxen/`，服务器直接伺服仓库的 `www/`。

## 依赖要求

- Python ≥ 3.11 与 `pydantic` 2——生成的类型层是 pydantic 模型
- 只有你想构建 Rust SDK 时才需要 `cargo`

除 SDK 类型层外全部是标准库。

## 渲染器 loom

页面运行一个 WebAssembly 渲染器，它属于另一个仓库（fluxen），所以**不在这里入库**——一个 3 MB、
带内容哈希文件名的 wasm 不是 diff 能审阅的东西。入库的是安装它的工具，以及它写出的文件：

```
tools/vendor.py          fetch | build | install — 一种输出布局
www/static/vendor/fluxen/versions.json   安装时写入；每个门都读它
```

```bash
python3 tools/vendor.py fetch                          # 最新发布（不需要 Rust）
python3 tools/vendor.py build --fluxen ../fluxen       # trunk 构建 fluxen checkout 并安装
python3 tools/vendor.py install --dist ../fluxen/examples/renderer/dist   # 采纳已有构建
```

`fetch` 安装四个文件——JS 胶水、它的 wasm、`assets/trait.css`（公共 trait）与 `assets/component.css`（组件专属规则，fluxen ADR 0093）——并在
`versions.json` 写 rev 以及每个文件的 sha256 和大小。门会通过 HTTP 对照这个文件（`gate_t0`），
所以过期或被手改的 loom 会表现为红门，而不是半加载的页面。

这里没有东西要发布：发布属于 fluxen（`orbsh/fluxen`，tag `v*`），`fetch` 运行时解析最新一个。
因此升级渲染器是两步——本地 `build --fluxen ../fluxen` 对新的 loom 跑浏览器门，然后一次 `fetch`
（CI 在下次 push 时做）安装 fluxen 为那个修订切出的发布。本仓库不记录要与之保持一致的修订：
`versions.json` 说明哪个修订落地了。CI（`.github/workflows/tests.yml`）每次 push 都做这件事——
安装最新发布、跑测试套件、对照 schema 检查 SDK。模块媒体（monaco、mermaid、3d-force-graph 等）
不在 loom 里——帧点名它们时才去取，所以 loom 保持在约 3 MB。

## 试用参考应用

```
python3 -m examples.zh.demo_app --port 8000        # 在仓库根目录
python3 examples/zh/demo_app.py --port 8000        # 任意目录（脚本自己回到模块形态）
```

打开 <http://127.0.0.1:8000/>。它每种应用需要的形状都有一样：一个回显的输入框，一个可以增加、
删除、拖到归档框里的列表，一个一次提交多个字段的 loom，以及带三个路由导航的外壳——`/`（那套词表，
卡片式排布）、`/about` 与 `/demo`。

`/demo` 是走查页（`examples/zh/demo/page.py`）：fluxen 自己的演示故事——两张图、三个雷达、一张
审阅表、两个 3D 模型、一个代码编辑器和一个随故事增长的关系图——在这个框架里播放。它是四个各读
一个槽的区域，窗口角落的浮动按钮负责播放、暂停、继续和重播。故事文本、图规格和关系图在
`examples/zh/demo/scene.py`；它挂载的模块（g2chart、两个查看器、编辑器、forcegraph 模块）由页面
自己从 `www/static/vendor/` 或 fluxen checkout 挂载（`REFLUX_ASSETS` 覆盖路径）。趋势后续天的数据
作为 `demo.trend_updates` 行到达，g2chart 的 `apply` 追加它们；数据槽只是初始快照。

两个工具告诉你运行中的应用声明了什么：

```
@app.hooks.inspect("/v1/inspect")                                 # 应用的声明，JSON
def inspect(data):
    return data                                                   # 或子集，或 (403, {...})
```

## 你的第一个应用

大约二十行，每一行都用到：

```python
from reflux.site import app
from reflux.sdk import h

# `reflux.site.app` 是部署的 app：每进程一个，在模块被导入时构建——
# 单独 `import reflux` 不构建任何东西。测试或想要第二个实例的进程用
# `create_app()` 要一个新的。


@app.page("/", title="Hello")
def home(ctx, match):
    return h.frame(
        h.text("Hello", variant="heading-1"),
        # 字段的出口是它所在的组：loom 持有 sink，字段只命名自己的 key
        h.loom(h.input(tag="name", id="name"), dest={"value": ctx.slot / "name" / "change"}),
        h.text(slot={"value": ctx.slot / "echo"}, id="echo"),  # 一个槽：`data` 表里的名字
    )


@app.on(app.slot / "name" / "change")
def on_name(ctx, frame):
    (ctx.slot / "echo").set(h.text(str(frame["data"])))   # 一帧：设置 `echo` 槽


if __name__ == "__main__":
    app.serve_forever(8000)
```

这些部件是什么：

- **`@app.page("/")`** 在应用的路径表上声明页面，就写在处理器上方——这是声明路由的唯一方式。
  处理器**返回**它的节点；框架把它包进标记、写进 `routes` 槽、并在外面 `create` 出外壳。页面读的
  数据是槽，用一次发送来播种：`(ctx.slot / "rows").append(row)`（`demo_app` 就是这么做的，所以行在
  读它的结构之前到达）。`ctx.page(*content)` 是给页面的另一种方式——它直接画而不是返回，适合手工
  驱动一次投递的处理器（`@app.on`）；一个处理器二选一，两者都做是启动错误。
- **`markers.page(path, title, *children)`** 是 `ctx.page` 构建的东西：页面 runtime 会镜像到地址栏
  与标签页标题的两个标记，然后是你的内容。它是约定，不是线上类型——只有手工组装页面时才直接用它。
- **`h.*`** 是生成的构造器：每个 accrete 类型一个，按线上自己的 `type` 值命名。`h.text(slot={'value': …})`
  读一个槽，`h.loom(…, dest={'value': …})` 跟 dest 说话——两者都接收来自 `ctx.slot` 的句柄，绝不接收字符串。
  字段没有自己的出口：`tag` 让它成为外层 loom 的成员，loom 拥有地址（`attrs.submit` 说何时发，
  `attrs.reset` 说之后字段变成什么，`attrs.sends` 说可以发几次）。句柄可嵌套：
  `ctx.slot / "chat" / "send"` 的名字是 `chat.send`，所以页面的槽和它的上行从同一个视图读出来。
- **`@app.island()` + `h.island(fn, key=...)`** 是让重复的实时区域拥有自己 MVVM 的方式：每条消息
  里的一个表单、列表里的一个可编辑行、带自己提交状态的一张卡片。island 收到 `(scope, props)`；
  `scope.signal("field", value)` 在页面路径与实例 key 下创建每实例状态，所以两个 key 绝不共享
  信号。`scope.ctx` 是投递，`scope.dispose()` 在实例离开树时清掉 cells/views。island 展开成普通
  节点——没有 wire 类型，渲染器无需改动。嵌套 island 作用域在父级之下。处理器稍后发视图用
  `ctx.island(fn, key=...)`；完整决定见 `docs/adr/0007-islands.md`。加 `pure=True`
  （`@app.island(pure=True)`）会让 island 成为片段缓存条目：纯页面在 hybrid/static 下
  `h.island(...)` 只留槽占位，island 按自身内容寻址物化为 `set(slot, node)` 块，键为 island 名 +
  规范化 props，经 `/_reflux/manifest/<path>` 列出并由 `/_reflux/fragment/<name>/<hash>` 拉取
  （ADR 0012）。
- **`@app.on(app.slot / "name" / "change")`** 是上行帧到达你代码的唯一方式——句柄就是应用自己的表，
  所以页面发往的 dest 和回答它的处理器是同一个名字（`@app.dests.register(name)` 是同一件事在
  注册表上的写法）。未注册的名字被拒绝并计数——绝不动态派发。
- **`ctx.emit(*ops)`** 恰好是一帧，按顺序冲刷——处理器唯一的说话方式。
- **槽是对象。** `ctx.slot / "status"` 与 `ctx.slot / "chat" / "send"` 给出一个 `Slot`；它的动词
  就是线上的动词：`.set(node)`、`.append(node)`、`.patch(path, value, op=)`、`.remove(id)`。名字
  写一次，名字是*构造*出来的（`/`），不是属性：拼错是那一行的 `AttributeError`，而不是没人写的
  槽。静态补全需要声明过的名字表，尚未构建。`with ctx.turn():` 把几次写合成一帧。
- **什么都不返回。** 上行处理器说 `ctx.emit(...)`；页面处理器说 `ctx.page(*content)`，由应用组合
  帧（外壳一次，然后 `routes` 槽）——包括两个标记，所以地址和标题在声明它们的路由上写一次。
  只有 HTTP 路由返回，因为只有 HTTP 是等待答案的请求。
- **`device.data`** 是你的。框架给每条连接一个设备，从不读那个袋子：登录后把用户放进去，它随
  socket 一起消失。

用 `python3 myapp.py` 运行，打开 <http://127.0.0.1:8000/>。

## 连接与 HTTP 侧

**设备**是一条连接，不是一个用户：一个浏览器标签是一个设备，手机是另一个，两者是否共享什么由你
记账。框架只维护这张表——`app.live()`（快照）、`app.device(id)`（按处理器拿到的 id 取一个）、
`app.evict(id=… | where=…, reason=…)`（通过与断开连接相同的门关闭它们），再加上服务器侧 aiohttp
在 socket 上运行的心跳：每 10 秒 ping 页面，不回应的对端被关闭，像任何其他断开一样结束它的设备。

所以登录不是框架事件。匿名连接，需要时画一个登录 loom（它只是普通的帧），注册它发来的 dest，
在你自己的验证之后（`user = check_credentials(...)`、外部服务、随便什么）把结果挂到连接上并重画：

```python
@app.on(app.slot / "login")
def on_login(ctx, frame):
    user = check_credentials(frame["data"])     # 你的；可以调外部服务
    if user is None:
        ctx.emit(wire.set("form.error", h.text("wrong password")))
        return
    device.data["user"] = user
    device.draw()                               # 一帧，现在带身份
```

socket 本身是**表里的一个路由**，和其他挂载并排：

```python
app = create_app()                           # mounts == {"/ws": CHANNEL}
app.mount("/health", lambda request: "ok")   # 进来 Request；出去 Response/(status, body)/body
app.unmount("/ws"); app.mount("/socket", CHANNEL)   # 移动通道
```

`Request` 带 `method`、`path`、`query`、`headers`（小写）、`peer`、`body` 和 `user`（由
`X-Reflux-Token` 对照 `app.tokens` 解析，匿名时为 None）；抛异常的路由答 500，服务器继续服务。
这一层故意很薄——reflux 不是 HTTP 框架，更大的东西属于真正的服务器。

要自己的样式表的应用声明一个文件或有序列表——`create_app(stylesheet="overlay.css")` 或
`create_app(stylesheet=["reskill.css", "overlay.css"])`——框架按顺序伺服装在 `/_reflux/app.css`，并链进页面
`</head>` 之前、`trait.css`、`component.css` 与 `reflux.css` 之后：写在同一个 `@layer` 里的规则按先后胜出，
所以应用覆盖渲染器不用接管或复制页面（ADR 0017）。列表让产品层（`reskill.css`）与部署层的覆盖
（`overlay.css`）各自成文件、共用一条链接。不声明就没有链接、也没有这条路由；文件不存在在启动时报错。

上传（`h.upload(tag=…)`）用同一张表，两种模式互斥（ADR 0074、ADR 0014）：用
`@app.hooks.reflux.upload` 注册异步接缝（`(request, file: UploadFile) -> JSON value | Response`），
框架把 `/_reflux/upload` 挂到 `UPLOAD` 哨兵后面、解析 multipart body，并把端点路径交给页面的
`hooks.upload`；或者注册 `@app.hooks.reflux.upload_sign`
（`async def handler(request, payload) -> JSON | Response`），框架把 `/_reflux/upload/sign` 挂到
`SIGN` 哨兵后面：页面 POST `{id?, name, size, type}` 拿到 `{url, method?, headers?, key?}`，再把
原始字节 PUT 到那个 URL（对象存储看不到 reflux 转发的字节）。`/_reflux/boot` 报告
`{"upload": {"url": …}}`、`{"upload": {"sign": …}}` 或 `null`；没有模式就没有路由，渲染器让字段
保持禁用。`App(max_upload=…)` 限制 body 大小（默认 32 MiB）。`extensions/s3_upload` 扩展实现了
S3/OSS 的签名接缝（见下）。

## 部署模式

一个应用，启动时用 `App(mode=...)` 选择：

| 模式 | 首帧 | 上行 | 要求 |
|---|---|---|---|
| `dynamic` | WebSocket（`create` 外壳 + `set routes`） | WebSocket | 无——今天的默认 |
| `hybrid` | HTTP 缓存结构帧，随后 WebSocket | WebSocket | 路由声明 `pure` |
| `static` | HTTP 缓存结构帧 | POST `/_reflux/uplink/<path>[?query]` | 每个路由 `pure`、落点是命名 `@app.on`、禁认证；`/ws` 回 404 |

`@app.page(..., pure=True)`（或 `pure={"query": ["page", "sort"], "mod": 100}`）声明结构帧可缓存。
`query` 取 `False`/缺省（query 不进键）、参数名列表（只有列出的参数进键，未列出的不进键）或
`True`（整串 query 进键，旧语义保留、不推荐）。
`App(mode="hybrid", cache_dir=…)` 为每个 `@pure` 路由物化结构帧（`create` 外壳 + `set routes`）并按
内容寻址伺服——`GET /_reflux/frame/<path>[?query]`（短缓存 302）重定向到 blob URL——页面 runtime
在开 socket 前取它；`hello` 带 `snapshot: <hash>`，所以 socket 只发送动态种子帧。混合模式页内导航
取 `GET /_reflux/page/<path>[?query]`（短缓存 302 到按自身哈希存的页面半段块：同一结构去掉根
`create(shell)`，只剩 `routes` 操作），挂到现有壳上、不整页刷新，并把页面半段哈希带给 socket；
纯静态页连实时绘制都跳过，动态页只补种子帧。`App(mode="static")` 没有 socket：上行 POST 一次
`Outflow` 进去，一条动作列表出来。缓存块默认是二进制 `acc` 帧（`.acc`、`application/octet-stream`），
`App(cache_codec="json")` 可切回可读 JSON（`.json`、`application/json`）。缓存目录默认
`.reflux-cache/`；`App(audit_interval=…, audit_disable_after=…)` 配置后台审计（按缓存键自适应
间隔：成功因子 ×2、失败 ÷2；间隔 = 基础间隔 × 因子；命中请求仍立即返回缓存，比对在后台跑）。
`@app.island(pure=True)` 复用同一套缓存做片段：页面只留槽占位，`/_reflux/manifest/<path>` 列出
片段条目，`/_reflux/fragment/<name>/<hash>` 解析到内容寻址的单操作帧块；`app.snapshots.delete_fragment(name, key?)`
可单独失效某个 island 片段。设计见 `docs/ideas/static-materializer.md` 与 `docs/adr/0012-fragment-level-cache.md`。

## CDN 原生架构

缓存帧机制的结构允许 CDN 挡在应用服务器前面伺服不可变内容，而源站只保留可变路由与实时通道。
没有构建步骤，也没有 purge 调用：每个结构帧都按内容摘要（sha256 截断到 16 字节，base64url，22 字符）存储，所以页面变化就是一个新 URL。
这个分工决定了帧入口和页面入口都返回短缓存的 `302`，而不是直接 `200` 发正文：客户端手里只有
路由地址，不知道内容哈希（入口可能还是冷缓存，或内容已经变了），所以可变地址只做源站上的一个
小别名，把路由解析成当前哈希后重定向到不可变 blob URL。若从地址入口直接返回 `acc`，正文就挂在
可变 URL 后面，只能短 TTL 或 purge，而且 CDN 命中仍要回源站的动态路径。

### 商城页：只有价格会变，其它都不变

`/goods/{gid}` 对所有会员卖同一件商品。名称、描述、布局和「加入购物车」按钮对每个人都一样；
只有价格取决于会员等级，并且在页面打开期间会变。

```python
from reflux import signals
from reflux.sdk import h

GOODS = {"1": {"name": "Mechanical keyboard", "desc": "87-key · hot-swap"}}
PRICE = {"1": {None: "99.00", "gold": "79.00", "silver": "89.00"}}

@app.page("/goods/{gid}", title="商品", pure=True)
def goods(ctx, match):
    item = GOODS[match.params["gid"]]
    tier = (ctx.session or {}).get("tier") if ctx.user else None
    price = signals.Signal(PRICE[match.params["gid"]][tier]).bind(
        ctx.slot / "goods" / "price"
    ).view(lambda value: h.text(f"¥{value}"))
    return h.frame(
        h.text(item["name"], variant="heading-1"),
        h.text(item["desc"], variant="muted"),
        h.frame(slot={"value": price.slot}, id="goods-price"),
        h.loom(h.button("加入购物车"), dest={"value": ctx.slot / "goods" / "cart"},
               submit=["button"], id="goods-cart"),
    )


def set_price(new_price: str) -> None:
    for device in app.live():                    # 调价会送到每个打开的页面
        (app.context(device).slot / "goods" / "price").set(new_price)
```

CDN 看到的东西：

- 匿名、金卡、银卡会员的结构帧完全相同，所以 `/goods/1` 哈希成同一个摘要，所有会员从 CDN
  读同一个不可变对象。
- 三条种子帧（`¥99.00`、`¥79.00`、`¥89.00`）是槽写而不是结构，所以从不进缓存；hybrid 在
  `hello` 带结构哈希之后，经 socket 把每个会员自己的种子帧送过去。
- 价格变化时，一条 `set goods.price` 帧更新每个打开页面里的价格节点——CDN blob、它的哈希与
  路由索引全都不用碰。不重建、不刷缓存、不 purge。
- 只有名称、描述、布局或按钮变化才会改变结构帧哈希：那会产生一个新 URL 和新 blob，旧 blob 对
  仍在加载旧页面的客户端继续有效。

在传统模式下，这个简单场景需要围着动静切分写一圈代码：要么把价格烤进 HTML/SSG 产物（按等级
生成缓存变体，每次调价都重建或 purge），要么把页面切成片段/ESI/边缘占位符，再加一层客户端
hydration 去取价格、维护自己的状态并 patch DOM，最后还要补一个 websocket 或轮询客户端只为更新
一个数字。reflux 在同一个页面函数里就得到这个结果，因为结构帧与槽写本来就是两件事：缓存持有
前者，实时通道携带后者。

### 三个平面

| 平面 | 谁伺服 | 放什么 | 缓存 |
| --- | --- | --- | --- |
| 源站（reflux 应用） | `/`、`/_reflux/boot`、`/_reflux/frame/<path>`、`/ws`、`/_reflux/uplink` | HTML 外壳、启动配置、路由→哈希查表（302）、实时通道、上行 | `no-cache`；只有 302 短缓存（`public, max-age=30`） |
| blob 存储（S3 兼容） | 源站写，CDN 读 | `<prefix><hash>.acc` 结构帧，`Content-Type: application/octet-stream`，`Cache-Control: public, max-age=31536000, immutable` | 永久不可变 |
| CDN 边缘 | 挡在 blob 存储前面 | `<cdn_base>/<cdn_prefix><hash>.acc` | 不可变 + 边缘 TTL |

```
browser ──GET /goods/1──────────────► 源站: HTML 外壳 (no-cache)
browser ──GET /_reflux/frame/goods/1► 源站: 302 Location: <cdn_base>/<cdn_prefix><hash>.acc (max-age=30)
browser ──GET <cdn_base>/<cdn_prefix><hash>.acc► CDN ──miss──► S3 对象
browser ──WS /ws 或 POST /_reflux/uplink/...► 源站: 只有槽写/上行经过这里
源站    ──PUT s3://<bucket>/<prefix><hash>.acc──► S3 (首次物化时)
```

页面 runtime 跟随 302 从 CDN 读取帧（CDN 必须配 CORS 允许页面源）。源站的 `/_reflux/frame/...`
回答是缓存路径里唯一可变的东西；blob 本身永远不改写。hybrid 保留 WebSocket 送种子和上行；
static 用每条上行一次 POST 替代它，不提供 `/ws`。

blob 存储是权威记录：索引条目在就说明 blob 存在，查表路径不探测 blob 存储（也不探测 CDN）是否存在——缺失由实际下载回答 404。CDN 只以回源缓存模式挡在 S3 或本地 blob 存储前面，源站不推送也不预热（ADR 0013）。

### 配置 S3 + CDN 前缀

blob 存储是一个扩展：`extensions/s3_cache` 把本地 `BlobStore` 换成 S3 兼容桶，并把
`blob_url()` 指向 CDN。安装 `reflux[s3]`（boto3）并在服务前加载扩展；`prefix` 是 S3 键前缀，
`cdn_prefix` 是 `cdn_base` 下的 URL 路径前缀：

```python
from reflux import App, extensions

app = App(mode="hybrid")
extensions.load(
    app,
    roots=["extensions"],              # 放 s3_cache/ 的目录
    enabled=["s3_cache"],
    settings={"extension": {"s3_cache": {
        "bucket": "my-reflux-cache",
        "prefix": "deploy/cache/",      # S3 key: <prefix><hash>.acc
        "cdn_base": "https://cdn.example.com",
        "cdn_prefix": "/reflux/cache/", # URL: <cdn_base>/<cdn_prefix><hash>.acc
        "region": "eu-west-1",          # 可选；S3 兼容存储用 endpoint_url/path_style
    }}},
)
```

`bucket` 与 `cdn_base` 必填；`prefix` 与 `cdn_prefix` 默认空（桶根、CDN 根）。凭据走 boto3 的正常
链（环境变量、实例角色、配置文件），不放在扩展配置里。不加载扩展时，blob 留在 `.reflux-cache/`
（或 `cache_dir=...`），`/_reflux/frame/...` 重定向到源站的 `/cache/<hash>.acc`。后缀与
Content-Type 跟随 `App(cache_codec=...)`（默认 `acc`；`json` 在源站和 S3 都用 `.json` /
`application/json`）。

### 直传 S3（`s3_upload` 扩展）

用户文件可以完全不经过应用服务器：`extensions/s3_upload` 扩展用 boto3 实现
`reflux.upload_sign`，页面向 reflux 要一次短时效的 presigned PUT URL，再把字节直接发到桶里
（S3，或通过 `endpoint_url` + `path_style` 兼容 OSS）。签名请求本身仍是经 reflux 的一次小 JSON
POST——凭证不进页面。

```python
from reflux import extensions

extensions.load(
    app,
    roots=["extensions"],
    enabled=["s3_upload"],
    settings={"extension": {"s3_upload": {
        "bucket": "my-uploads",
        "prefix": "incoming/",                # 对象键：<prefix><随机>-<安全文件名>
        "region": "cn-hangzhou",              # 可选
        "endpoint_url": "https://oss-cn-hangzhou.aliyuncs.com",  # S3 兼容端点
        "path_style": True,                   # 可选
        "expires": 600,                       # 签名 URL 有效期（秒）
        "require_user": True,                 # 默认：匿名签名请求回 401
    }}},
)
```

对象键由服务端生成（不接受客户端给 key）。字段记录的 `value` 是 `{"key": "<对象键>"}`。
presigned PUT 会把 `Content-Type` 签进去，所以桶要配页面来源的 CORS（含 PUT）并且 PUT 的头要
和签名答案给的一致；presigned PUT 不限制对象大小（要硬限就用桶策略或 PostObject policy）。凭据
走 boto3 的正常链。给 S3 之外的存储签名时，用同样的答案形状自己注册
`@app.hooks.reflux.upload_sign` 即可。完整用法（配置字段、桶 CORS、认证、排错）见
`extensions/s3_upload/README.md`。

### 不需要 purge 的失效

`app.snapshots.delete("/goods/1")` 删一条路由键条目（路由声明了 query 键时带 query：
`pure={"query": [...]}` 按声明名匹配，`pure={"query": True}` 按整串 query 匹配）；`app.snapshots.delete_route("/goods/{gid}")` 删一个路由模式下的所有参数键并清掉它的审计
状态；`app.snapshots.clear()` 删掉所有条目。只动可变索引——blob 留在原处。下一个请求重新物化
页面，变化的内容得到新 URL；CDN 永远不需要 purge，已缓存的 302 最多在 30 秒 TTL 内指向旧的不可变
blob。路由索引在每实例内存里；多实例部署共享桶/CDN（每个实例把同一 pure 页面哈希到同一个键，
写幂等），应该逐个实例失效或提供共享的 `RouteIndex`。完整设计见
`docs/ideas/static-materializer.md`。

### 示例数据扩展：`openalex`

`extensions/openalex` 把「公开 JSON 接口 + 大数据量本地缓存 + pure 路由」合成一个可运行的例子。
它通过 `api.app.page(...)` 注册自己的页面（核心 `ExtensionAPI` 只持有 hook）；渲染时不访问远程
接口——`refresh.py` 把 OpenAlex Works（`GET https://api.openalex.org/works?per-page=200&cursor=*`，
公开无需 key）下载进本地 SQLite（默认 `.cache/openalex/works.sqlite3`），页面处理器只读这个文件。
两层缓存分开：SQLite 是可变的源数据缓存；`.reflux-cache/` 是从它物化出来的不可变 acc 结构帧。

```bash
python3 extensions/openalex/refresh.py --pages 5 --per-page 200   # 填充本地数据缓存
python3 extensions/openalex/serve.py --port 8000                  # 带扩展的 hybrid App
# 打开 /works、/works/page/2、/works/{work_id}，或压力帧 /works/bulk/5000
```

路由：`/works` 与 `/works/page/{page}`（分页列表，默认每页 24 条）、`/works/{work_id}`（单条记录 +
还原摘要）、`/works/bulk/{count}`（纯文本行，用来测大 acc 帧）。全部 `pure=True`；链接用
`<base href="/">` 下的相对路径，让每次翻页都走 `/_reflux/frame/...` → `/cache/<hash>.acc`，而不是
WS 实时绘制。刷新数据后要失效帧索引（`app.snapshots.delete_route("/works/page/{page}")` 和详情路由），
或重启/换一个新的帧缓存目录；`[extension.openalex]` 可覆盖 `cache_path`、`page_size`、`max_bulk`。

## 线上格式（wire）

九个动作。一帧**就是**它们的列表——一个裸 JSON 数组，外面没有信封。树里的地址是 `slot`
（`""` = 布局根）；上行的落点是 `dest`（`Outflow.dest`；`sink` 是命名它的 `Bind`）——两个词，
因为两个方向不对称：一个写进页面里的位置，一个命名宿主上的目标。`event` 留给 DOM 和宿主自己的
事件；它从不出现在这条线上：

| 动作 | 载荷 | 含义 |
|---|---|---|
| `create` | `slot: ""`, `data`（节点） | 替换布局根 |
| `set` | `slot`, `data` | 替换数据槽里的节点 |
| `append` | `slot`, `data`, `position?` | 给列表槽加一行 |
| `move` | `slot`, `id`, `position` | 按身份重排一行 |
| `remove` | `slot`, `id` | 按身份删一行 |
| `patch` | `slot`, `path`（JSON Pointer）, `op`, `value`, `id?` | 改寻址平面内的一个值 |
| `tmpl` | `name`, `params`, `data`（节点树或一条动作，或其 JSON 文本） | 注册模板：带 `$name` 洞和参数名的树或动作；body 带 `action` 是 op 模板，带 `type` 是节点树 |
| `stamp` | `name`, `data`（一份参数 map，或一组） | 在当前位置实例化 op 模板：一份 map → 一条动作，数组 → 一批，按线上顺序 splice |
| `empty` | — | 空操作，用来保持帧的形状 |

框架强制执行而不是写在文档里就忘的规则：

- 一个 turn 一帧；每帧最多 **1024 个操作**（`reflux/protocol.py`）
- 每个节点 id 在一棵树内唯一——列表按 key 渲染，重复就是画了一半的列表
- `position = 0` 表示「尾部」，不上线
- 一帧是数组；对象在两端都被拒绝（信封属于宿主，不属于线）
- 上行是 `{dest, id?, data}`；保留前缀 `reflux:` 属于框架
- `connect` / `location` / `disconnect` 是宿主事件，不是地址：客户端发它整帧拒收（它不能声称
  一次没发生过的 connect）

## 两个 SDK，一份规格

`profile/profile.json` 说明暴露哪些类型、每个类型的关键字是什么；
`schema/accrete.schema.json` 是线上格式的快照。两个 SDK 都从这两个文件生成，这才让第二种语言是
同一件东西的翻译，而不是第二种方言。

```
python3 tools/gen_sdk.py            # 重新生成 Python + Rust 构造器
python3 tools/gen_sdk.py --check    # 漂移门：磁盘与 schema + profile 不一致时 exit 1
cd sdks/rust && cargo run --bin frames   # 参考应用的帧，JSON lines
```

生成的是节点构造器（`reflux/sdk/types.py`、`reflux/sdk/builders.py`、
`sdks/rust/src/types.rs`）。两种语言手写的是帧层（`reflux/wire.py`、`sdks/rust/src/wire.rs`）与
页面标记。规格拥有*你可以建什么*；它不拥有帧的形状。

`python3 tools/gate_t10.py` 用两个 SDK 各建八帧并**逐字节**比较。

## 参考应用：一页一文件，两种语言

`examples/` 里是同一个应用写了两遍——不是一棵树加翻译表：

```
examples/zh/   界面、注释、docstring 都是中文      python3 -m examples.zh.demo_app --port 8000
examples/en/   界面、注释、docstring 都是英文      python3 -m examples.en.demo_app --port 8001
```

两边伺服同样的页面，也可以同时跑（每棵树声明自己的路由表，所以一个的 `/` 不是另一个的 `/`）。
两棵树除了文字之外逐字节是同一份代码：`tests/test_two_trees.py` 在两边画每个页面比较节点 id，
并检查 `examples/en/` 里没有中文、`examples/zh/` 里没有英文 docstring。

每棵树一页一文件：

```
demo_app.py     app、外壳、`/`（词表，卡片式）与 `/about`；`/status`
demo_slots.py   应用的两个访问器（`slots_of`、`table`）与导航地址
demo_chat.py    "/chat"——每条会话一个对话，流式、可停止、可拒收
demo_counter.py "/counter"——最普通页面上的 API：一个数、三个按钮、一个输入框、有上限的历史；每连接状态，处理器是闭包
demo/page.py    "/demo"——fluxen 自己的走查，由浮动按钮播放
demo/scene.py   走查文本、图规格与关系图
chat_model.py   模型接缝：`Scripted`（离线）或 OpenAI 兼容的 SSE 客户端
```

页面就在写它的地方声明路由，处理器在它旁边——声明和它画的东西是同一个想法：

```python
# examples/zh/demo_app.py
@app.page("/", title="演示")              # "/" 和 "演示" 属于页面：框架写标记
def home_page(ctx, match):
    return h.frame(h.text("演示", variant="heading-1"), ...)
```

`h` 是词表（`from reflux.sdk import h`），按前端代码习惯命名。两个入口，区别是页面从哪来：
`h.frame(...)` 是人写的页面——每个节点类型保留生成的签名，所以关键字能补全、拼错在那一行就是
`TypeError`；`h.node(("frame", props, children))` 是*本身就是数据*的页面——由 payload 描述的 chip、
从槽里读的行——它的 props 仍然是构造器自己的关键字，所以拒绝还在。

页面自己事件的处理器写在发送给它的帧旁边，作为闭包。闭包拿到事件值并持有它的槽；框架在画页面
时给它命名：

```python
@app.page("/", title="演示")
def home_page(ctx, match):
    slots = slots_of(ctx)

    def echo(value):                      # loom 提交它的 pack: {tag: value}
        (slots / "echo").set(h.text(value.get("name", "")))

    def add_row(value):
        (slots / "rows").append(row_node(...))

    return h.frame(
        h.loom(h.input(tag="name"), dest={"value": echo}, submit=["enter"]),
            # 按钮没有自己的出口：按下提交 loom，loom 拥有 sink、payload 与 id（ADR 0039 §2a）
            h.loom(h.button("加一行"), dest={"value": add_row}, submit=["button"]),
            h.text(slot={"value": slots / "echo"}),
        )
    )
```

槽里放一个节点，而大多数槽只放一个*值*——一个数、一行文本。这个决定是声明在拥有该值的 signal
上的**view**，所以写的时候传值，节点的 id 和 variant 写在一个地方：

```python
count = Signal(0).bind(slots / "counter" / "count").view(
    lambda value: h.text(str(value), variant="heading-1", id="counter-value")
)

count.value = 3                        # view 生成节点
count.slot.set(h.text("3"))            # 已经是节点: 原样通过
```

必须比连接活得久的值要声明——`.store(key)` 对匿名连接把它保存在投递自己的数据里，连接有用户
后保存在按用户 id 的 `app.store` 里：

```python
step = Signal(1).store("counter.step")   # 重画后还在；登录用户跨设备保留
```

这些值住在哪里由部署决定——`app.set_store("sqlite", {"path": …})`、
`("okm", {"path": …})`（okm-py 压在 okm-core 的引擎上：默认 fjall，`"engine": "redb"` 选单文件 B-tree）、
`("kv", {"client": …})`，或默认的 `memory`。`("redis", {"host": …, "port": …})` 也被接受，因为
部署里有它；它是挡在一个只需比重画活得更久的数字前的网络跳，所以是容忍的后端，不是推荐的后端。
接口是两个调用（`load(user, key)`、`save(user, key, value)`），所以 KV 引擎、Redis 是同一种东西
的三种形状，页面不用改。具名后端是 extra，不是依赖：`pip install reflux[redis]`——库本身只有
`memory` 加标准库的 `sqlite`。`okm` 后端要 okm-py（`import okm`）；它只在 okm 的 GitHub release 发轮子、不在包索引上，所以单独装在 reflux 旁边（缺包或过旧时 `OkmStore` 会报出来）。值存在 okm 的动态段里、是结构化的 `Variant` 树（okm ADR-0092），不是 JSON 文本，所以值必须落在 okm 的 JSON 值模型里：null、bool、`u64`/`i64` 范围内的 int、float、str、list 或 dict。

`@app.on(slot)` 留给名字必须在任何页面画出来之前就存在的落点：有**多个来源**的槽、属于行而不是
页面的身份、框架自己的动词（`reflux:login`），以及比页面活得久的事件。门（gate）骑在落点上而不是
处理器上——`dest={"value": gated(save)}`——因为读的那一方是在那里提问的。

住自己模块的页面不能导入 app（在 `-m` 下 app 模块以 `__main__` 运行，导入会建第二份副本），
所以它把 app 当参数，在同一个挂载处理器与上行的 `register` 里以调用形式声明页面——
`app.page("/chat", title="对话")(page)`：

```python
# examples/zh/demo_chat.py — 页面、路由、composer 岛与上行
def register(app, slots):
    app.page("/chat", title="对话")(page)
    app.island()(composer)
    app.on(slots / "chat" / "send", on_send)
    app.on(slots / "chat" / "stop", on_stop)
```

- **外壳只画一次。** 第一帧是 `create(shell)` 加 `routes` 槽里的页面；之后每个页面 turn 只写那个
  槽，所以导航从不发两次。不声明外壳时框架给一个默认的——全屏的单个 `routes`——所以页面总是落在
  那个槽里，这也是 `demo_app` 不加一页就能长出导航的原因。
- **图表是带规格的 canvas。** `h.canvas(value=<G2 语法>, url="/assets/g2chart/index.js")`；画它的
  模块是一个文件，`app.mount("/assets/g2chart", path)` 是页面拿到它所需文件的方式——走查页正是
  这么做的，给两张图、两个查看器和一个编辑器。3D 视口是同一个节点换一个 url：accrete 只有一个
  模块宿主，挂哪个渲染器由 url 决定。
- **地址携带后端需要的信息。** `hello` 带来 `path` 与 `query`，所以 `/chat` 和 `/?filter=…` 首帧
  就打开正确的东西；URL 属于浏览器。
- **切换页面是一次调用。** `device.go("/chat")` 移动该设备的地址并像点击链接一样画那个页面；
  `device.draw()` 在当前位置重画（刷新，或登录改变了页面该显示的东西）。地址栏自己跟上，因为页面
  说了自己的地址。
- **三个名字属于宿主**——`connect` / `location` / `disconnect`——像任何其他名字一样注册，客户端
  试图发送则被拒绝。
- **socket 是 HTTP 表里的一项，运维端点则是另一项。** `@app.mount("/status")` 把一个普通函数放
  在 `/ws` 旁边；它接收 `Request` 并回答 JSON，因为监控问的问题既不是页面也不是帧：

  ```python
  @app.mount("/status")
  def status(request):
      return Response(200, json.dumps({"devices": len(app.live()), ...}), "application/json")
  ```

  `mount` 返回那个函数，所以名字保持绑定，声明就写在处理器上。第二参数是 `str` 或 `Path` 则改为
  逐文件伺服目录；通道是 `mount("/socket", CHANNEL)`。

```
python3 -m examples.zh.demo_app --port 8000         # /、/about、/chat、/demo
python3 tools/gate_t9.py                         # 参考应用: 15, 走真 socket 和 Chromium
python3 tools/gate_chat.py                       # 对话页: 12 — 流式、停止、拒收、窗口
python3 tools/gate_demo.py                       # 走查页: 19
```

对话页的模型是一个方法（`Model.reply`）。`Scripted` 离线确定性运行——默认，所以示例不需要 key；
`OpenAI` 说 OpenAI 兼容的 SSE 形式，由 `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL`
配置（读器对本地 stub 测过；没有从本仓库对真实服务跑过）。两个模块都不入库——
`www/static/vendor/` 被忽略，30 MB 的 3D 查看器不是示例的事。它们从存在的任何地方挂载：本地
`www/static/vendor/`、fluxen 部署的 `crates/ui_leptos/assets/`，或源 `assets/modules/` 树。页面
按顺序检查这些路径；`REFLUX_ASSETS` 覆盖源根。本地副本是可选的：

```
cp -r ../fluxen/crates/ui_leptos/assets/g2chart www/static/vendor/g2chart
cp -r ../fluxen/crates/ui_leptos/assets/3dbrowser www/static/vendor/3dbrowser   # 可选，30 MB
```

磁盘上没有的模块跳过；页面其余部分照常画。

## 验证

```
python3 -m unittest discover -s tests -t .     # 642 例，无需浏览器
python3 tools/gate_ingest.py                   # 两个边界，走真 socket
python3 tools/gate_t0.py                       # 页面的请求集与资产哈希
python3 tools/gate_t2.py                       # 每个动作，在真浏览器里断言
python3 tools/gate_t3.py                       # 整个词表，画出来并带样式
python3 tools/gate_t4.py                       # 输入、点击、loom 提交
python3 tools/gate_interval.py                  # 有刻度的选择器：固定刻度，融合卡片
python3 tools/gate_t6.py                       # 地址栏、历史、深链
python3 tools/gate_t7.py                       # 设备：重载与死亡
python3 tools/gate_t8.py                       # 坏帧做什么（以及不做什么）
python3 tools/gate_t9.py                       # 参考应用端到端，含认证
python3 tools/gate_t10.py                      # Rust vs Python 帧（需要 cargo）
python3 tools/gate_chat.py                     # 对话页，走 socket 和浏览器
python3 tools/gate_demo.py                     # 走查页（图表、查看器、编辑器）
python3 tools/gate_settings.py                 # 选项页：token、颜色字段、持久化
python3 tools/gate_upload.py                   # 上传字段：文件选择、XHR 接缝 + S3 直传签名/PUT、loom pack、拒收、无接缝
python3 tools/gate_snapshot.py                 # hybrid + static 快照缓存，真 Chromium 端到端
python3 tools/measure.py                       # 字节、DOM 变更、首屏、CPU
```

每个门都需要先安装渲染器：`python3 tools/vendor.py fetch`。

浏览器门用只依赖标准库的 CDP 夹具驱动真实无头 Chromium；第一次 `cargo build` 需要 crates.io。

## 布局

```
reflux/            宿主：app、设备、wire、ingest、routes、dests、cli
reflux/sdk/        Python SDK——生成的 types/builders、手写的 parse/markers
www/               页面：index.html、reflux.js runtime、css（渲染器 loom 由 tools/vendor.py
                   安装到 www/static/vendor/fluxen/，不入库）
schema/ profile/   线上格式快照与本框架在其上的选择
sdks/rust/         第二个 SDK，从同样两个文件生成
extensions/        扩展（s3_cache：S3 blob 存储 + CDN 读路径；s3_upload：presigned 直传；openalex：本地数据缓存 + pure 页面示例）
tools/             生成器、门、CDP 夹具、测量脚本、vendor.py
examples/          参考应用，两份：examples/zh（中文）与 examples/en（英文）
                   页面（demo/）、模型接缝（chat_model.py）
tests/             所有不需要浏览器的测试
docs/              设计与决策记录（中文）
```

## 文档

| 文件 | 是什么 |
|---|---|
| `docs/DESIGN.md` | 设计，包括每个被否决的形状为什么被否决 |
| `docs/PLAN.md` | 台账：实际落地了什么，以及每一块如何重新验证 |
| `docs/HANDOFF.md` | 现在到哪了、故意缺什么、已经踩过的坑 |
| `docs/adr/` | 决策，一个文件一条（中文），包括每条否决了什么 |
| `docs/PERF.md` | 一次实测：帧字节、DOM 变更、首屏、服务器 CPU |
