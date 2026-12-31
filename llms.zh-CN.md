# Reflux 应用使用说明（给 AI 编写者）

本文件面向为 Reflux **编写应用**的人（不管你是人还是模型）——即构建页面、应答事件的生产端。Reflux 是包在 Fluxen 渲染器外面的 web 框架。**节点词表、每个组件的行为、loom 与 tiles 的机制、样式词表以及动作语义都归 Fluxen，这里不重复：请先读 Fluxen 自己的说明——`../fluxen/llms.txt`（English）、`../fluxen/llms.zh-CN.md`（中文）。** 本文件讲它上面那一层框架：页面与路由、槽、处理器与 `Context`、信号、islands、认证、HTTP 侧、wire 构造器，以及工具。

可运行参考：`examples/en/` 与它的中文孪生 `examples/zh/`。设计理由与裁决在 `docs/DESIGN.md`、`docs/PLAN.md`、`docs/HANDOFF.md` 与 `docs/adr/`（中文）。`README.md` 是英文门面。

## 1. 一个应用是什么

| 部分 | 位置 | 做什么 |
|:--|:--|:--|
| 你的代码 | 一个 Python 模块（另有 Rust SDK） | 声明页面、处理器、槽；用 `h.*` 构造节点 |
| host | `reflux/`（`App`、`Context`、`Device`、`wire`、`ingest`、`routes`） | 伺服页面、持有设备、路由与上行落点注册表 |
| page | `www/`（`index.html`、`reflux.js` runtime、装好的渲染器） | 静态壳 + 客户端 runtime + Fluxen 的 wasm |

线上的方言归 Fluxen：下行帧是有序的 accrete 动作列表，裸 JSON 数组，没有信封；上行帧是 `{dest, id?, data}`（只有这三个键）。下行帧由 `reflux/wire.py` 构造；动作语义见 Fluxen 说明 §1。

两条规则约束每个处理器：

- **socket 上没有返回值。** 页面处理器返回它的结构（或用 `ctx.page` 画出来）；上行处理器返回什么都不表示，说话靠 `ctx.emit`、`Slot` 动词，或 `ctx.page` / `ctx.go` / `ctx.draw`。只有 HTTP 路由有返回值。
- **处理器可以写成普通函数或 `async`。** 普通函数在工作线程里跑（`asyncio.to_thread`）；`async def` 在事件循环上 await。一次投递有预算（`App(handler_timeout=30.0)`）：永不返回的处理器会被取消、计入 refused，设备存活。

## 2. 最小应用

```python
from reflux import signals
from reflux.site import app            # 本进程的 site app，在这个模块被导入时构建
from reflux.sdk import h

@app.page("/", title="Hello")
def home(ctx, match):
    echo = signals.Signal("").bind(ctx.slot / "echo").view(lambda v: h.text(v))

    def on_name(value):                # 闭包落点：直接收到事件的 `data`
        echo.value = value.get("name", "") if isinstance(value, dict) else ""

    return h.frame(
        h.text("Hello", variant="heading-1"),
        h.loom(h.input(tag="name", id="name"), dest={"value": on_name}, submit=["enter"], id="form"),
        h.text(slot={"value": ctx.slot / "echo"}, id="echo"),
    )

if __name__ == "__main__":
    app.serve_forever(8000)
```

`import reflux` 不构建任何 app；`from reflux.site import app` 构建本进程那一个 app。第二个 app（测试、同一进程里跑两个示例）用 `create_app()`——它不共享路由表、注册表或令牌。

运行参考应用：`python3 -m examples.en.demo_app --port 8000`（在 checkout 里先跑一次 `python3 tools/vendor.py fetch`，把渲染器包装到 `www/static/vendor/fluxen/`）。

## 3. 词表 —— `h.*` 构造器

`from reflux.sdk import h`。每个 accrete 类型一个构造器，名字就是 wire 自己的 `type`；关键字是该类型的字段。**组件语义见 Fluxen 说明 §4**——这张表只说 reflux 的构造器怎么拼写它们。

| 构造器 | 位置参数 | 关键字（常用） | 对应 Fluxen 说明 |
|:--|:--|:--|:--|
| `frame` | `*children` | `id`、`slot`、`dest`、`head`、`open`、`place`、`direction`、`dismiss`、`resize`、`width`、`left/right/top/bottom`、`variant`、`classes`、`grid`、`horizontal`、`accept`、`draggable`、`selector` | §4 容器 / §4 `frame` |
| `tiles` | `*children` | `id`、`slot`、`items`、`variant`、`classes`、`dir`、`wrap`、`window`、`step`、`fields`、`header`、`selector` | §4 `tiles` |
| `tree` | `*children` | `id`、`slot`、`dest`、`items`、`classes`、`check`、`collapsed`、`deletable`、`draggable`、`guides`、`indent`、`selector` | §4 `tree` |
| `entry` | `*children` | `id`、`horizontal`、`classes`、`selector` | §4 `entry` |
| `loom` | `*children` | `id`、`dest`、`submit`、`reset`、`sends`、`flatten`、`slot`、`tag`、`classes`、`selector` | §4 表单 /「Loom 的机制」 |
| `input` | — | `tag`、`id`、`kind`、`multiline`、`slot`、`slot.placeholder`、`emit`、`horizontal`、`classes`、`selector` | §4 表单 |
| `upload` | — | `tag`、`id`、`classes`、`horizontal`、`selector`、`slot`、`accept`、`multiple`、`slot.placeholder`、`children` | §4 `upload` |
| `picker` | — | `tag`、`id`、`kind`、`slot.options`、`slot`、`emit`、`dir`、`expand`、`multiple`、`pill`、`classes`、`selector` | §4 `picker` |
| `button` | `value` | `id`、`children`（组合标签节点）、`slot`、`classes`、`selector`、`oneshot` | §4 `button` |
| `link` | `value` | `id`、`href`、`children`、`slot`、`classes`、`selector` | §4 `link` |
| `image` | `value` | `id`、`desc`、`width`、`height`、`thumb`、`classes`、`selector`、`slot` | §4 `image` |
| `text` | `value` | `id`、`slot`、`variant`、`format`（`md`）、`classes`、`selector` | §4 `text` |
| `svg` | `*children` | `id`、`width`、`height`、`classes`、`selector` | §4 `svg`/`path` |
| `path` | `value` | `id`、`slot`、`horizontal`、`classes`、`selector` | §4 `svg`/`path` |
| `addon` | `value` | `url`（必填）、`tag`、`attrs`、`slot.options`、`data`、`slot.updates`、`dest` | §4 `addon` |
| `payload` | — | `value` | §4 `payload` |
| `stamp` | — | `name`、`data`（模板值的 JSON 对象） | §4 `stamp` |

reflux 与裸 wire 词表的差异：

- `upload` 与 `stamp` 现在都暴露了。`h.upload(tag=..., ...)` 是一个字段（没有 `dest`；字节走宿主上传钩子——见下面的「reflux 里的 upload」）。`h.stamp(name="t1", data={...})` 实例化 `wire.tmpl(name, tree, params=[...])` 注册的节点模板；`stamp` 与 `payload` 在 wire 上没有 `id` 字段，所以它们的构造器不提供 `id` 关键字。
- SDK 还提供 `parse(obj)` 与 `dump(node)`（也在 `reflux.parse` / `reflux.dump`）：把手工 dict 按 wire 类型校验，或把构造好的模型转回 wire dict（丢掉 None 字段、枚举转为字符串值、还原 `class` 别名）。`h.node(("frame", props, children))` 构造“页面即数据”的页面；props 仍走构造器的关键字，所以拒绝规则照样生效。
- wire 的 `attrs.class` 是构造器关键字 `classes=`（字符串或列表）；`variant=` 把 `profile/profile.json` 里的预设降到 `attrs.class`；内联 `style` 归宿主所有，**不提供**。
- `h.button(..., children=[...])` 与 `h.link(..., children=[...])` 是组合标签节点；位置参数 `value` / `slot.value` 是标签的兜底值。`h.text`、`h.button`、`h.image`、`h.link`、`h.path`、`h.addon` 把值放在位置参数上（变成 `slot.value.default`）。

### 值通道 —— `slot` 与 `dest` map

```python
h.text(slot={"value": ctx.slot / "status"})    # 读槽：该槽被写入时节点自行重渲染
h.text("literal")                              # 位置常量：slot.value.default
h.image(slot={"value": {"name": "pic", "default": "/logo.svg"}})
h.frame(slot={"value": ctx.slot / "rows"}, id="list")   # 容器挂载该槽的节点或行数组
h.loom(h.input(tag="name"), dest={"value": on_name}, submit=["enter"])      # 闭包落点
h.loom(h.button("Save"), dest={"value": ctx.slot / "save"}, submit=["button"])  # 命名落点
h.loom(h.button("Secret"), dest={"value": gated(reveal)}, submit=["button"])    # 带门的闭包
```

- `slot` / `dest` 是线上通道 map（ADR 0117）：`SlotBind {default, name, path, scope}` 放在 `slot`，
  `DestBind {merge, name, scope}` 放在 `dest`。map 条目会归一 `Slot` 句柄、绑定后的 `Signal`/`Computed`、
  生成的 `SlotBind`/`DestBind` 或普通 binding dict；槽条目里的裸值是它的 `default`。没有旧关键字折叠层。
- `frame` 是唯一的区域节点（没有 `panel`）：`head` 是可选的常显节点，`open` 是显式的 body 显隐
  （`True`/`False`、`{"toggle": True|False}`，或绑定形式 `slot={"open": slot}`），`place` 是
  `inline | anchor | viewport`（`attrs`）。锚定/浮层需要 `head` 加有状态的 open；`viewport` +
  `slot={"open": ...}` 是模态（`dismiss=` 可选）。
- `dest` 存在于 `frame`（投放落点）、`loom`、`tiles`、`tag`、`chart`、`addon`。它接受 `Slot`、
  binding dict/`DestBind`，或可调用闭包 / `gated(closure)`。可调用落点在页面被画时由框架按连接命名
  （`<path>.<function>`，重复绑定时加 `#2`），下一次页面切换即被替换。
- 字段（`input`/`picker`/`upload`）没有 `dest`：出口归外层 loom。
- **同一节点多个通道**：`slot` 里每个 key 独立绑定：
  `h.picker(tag="pick", slot={"value": value, "options": options})`、
  `h.input(tag="q", slot={"value": draft, "placeholder": hint})`。每个 entry 可以是 `Slot`
  （`scope / "x"` 或 `ctx.slot(...)`）、绑定的 `Signal`/`Computed`、`SlotBind` 或 binding dict；
  普通值是该通道的 `default`。dict 只有键全在 `{default, name, path, scope}` 里才是 binding，
  其他 dict 会被当作该通道的默认值（例如 `{"id": 1}` 就是 `default: {"id": 1}`）。

### `variant=` 预设（reflux profile 令牌）

- `text`：`heading-1`、`heading-2`、`heading-3`、`code`、`muted`、`danger`
- `frame`：`card`、`message-user`、`message-assistant`、`nav-bar`、`scroll-page`、`tool-row`、`zone`、`notice-layer`、`contents`、`skill-body`、`auth-card`、`swatch`、`body`
- `tiles`：`chat`、`stack`

样式特质（`classes=`）和整套 class 词表见 Fluxen 说明 §5；reflux 唯一的差异是内联 `style` 被拒绝。

### reflux 里的 loom —— 机制怎么落到你的代码上

**机制本身**（字段带非空 `tag` 才算属于某个 loom；编辑先写入字段自己的值、屏幕即时；`submit` 解析到最近声明该模式的、包住它的 loom；packing 是按遍历顺序的 `{tag: value}`；带 `tag` 的嵌套 loom 贡献一个键，`flatten: true` 只把直属子 loom 的键拉到本层；`sends` 递减；`reset` 作用于被打包的子树；`emit` 对 `change` 是 `debounce`/`throttle`；`source: {slot: draft}` 只填值、一层）在 Fluxen 说明 §4 **「Loom 的机制」**里写全了。写复杂 loom 之前先读那一节，不要从 wire 形状反推。

reflux 只加这条管道的两端：

```python
def save(value):                       # 闭包落点：`value` 就是 loom 的打包对象
    title = value.get("title", "")     # {tag: value, ...} —— 扁平的，没有包装

h.loom(
    h.input(tag="title", id="title"),
    h.input(tag="note", multiline=True, id="note"),
    h.button("Save"),                  # 在这个 loom 里：点击解析到本 loom
    dest={"value": save},               # 或 Slot 句柄 / DestBind
    submit=["enter", "button"],
    reset="clear",
    sends=1,
    id="row-form",                     # 成为 Outflow 的 `id`
)
```

- `h.loom(..., dest={"value": slot_or_closure}, submit=..., reset=..., sends=..., flatten=...)` 把这些关键字原样传给同名的 wire 字段；`submit` 接受字符串或列表，构造器统一成列表。
- **命名**处理器（`@app.on(app.slot / "row" / "save")`）收到完整的上行帧：`frame["dest"]`、`frame["id"]`（来自 loom 的 `id`）、`frame["data"]`（打包对象）。**闭包**（`dest={"value": save}`）只收到 `frame["data"]`。`gated(save)` 在落点上声明门。
- `h.loom(..., slot={"value": ctx.slot / "draft"})` 是 loom 的草稿对象通道（Fluxen 说明 §4）；字段按自己的 `tag` 从该槽读取条目。
- `button` 在 `submit` 包含 `button` 的 loom 里提交那个 loom；在这种 loom 之外它什么都不画。字段（`input`/`picker`）没有 `dest`——出口归 loom。

### reflux 里的 tiles —— 一个容器，两种形态

Fluxen 说明 §4 **`tiles`** 讲了渲染器那一侧：由 `fields` 决定一维列表还是二维网格、`entry` 字段按 `selector` 投影、行身份用 `id`、`items` 模板按 `attrs.selector` 选、`window`/`step`、嵌套 `entry` 作子行、`header`。在 reflux 这边用 `h.tiles`、`h.entry`、`h.frame(selector=...)` 搭这些部件：

```python
# 一维列表：行来自列表槽；每次 append 是一行，并自带 id
h.tiles(
    slot={"value": ctx.slot / "chat"},
    roles=[h.frame(role="ask", classes=["as-end", "box"]),
           h.frame(classes=["as-stretch", "box"])],     # 未标 role 行的默认模板
    id="chat",
)
(ctx.slot / "chat").append(h.text("hello", id="m1"))    # 行身份 = data.id

# 二维网格：每行是一个 entry；单元格是按 selector 命名的 entry 子节点
h.tiles(
    h.entry(
        h.text(role="area", slot={"value": ctx.slot / "cell.area"}),
        h.text(role="sale", slot={"value": ctx.slot / "cell.sale"}),
        id="row-1",
    ),
    slot={"value": ctx.slot / "rows"},
    fields=[{"key": "area", "title": "地区", "width": "6rem"},
            {"key": "sale", "title": "销量", "width": "4rem"}],
    header={"selector": "hd", "layers": 1},
    id="table",
)
```

- `items=` 是构造器节点（模板）的 Python 列表，不是行数据；`children=` 是源槽从未被写过时显示的默认项。只该装世界行的容器不要声明 `children`。
- 用 `.keyed(lambda row, row_id: ...)` 绑定的 `Signal` 按 id 让列表槽与 Python 列表保持一致（增、删、移动）；普通 `.append(row_with_id)` 是手工形式。
- `h.tree` 的子节点是 `id` 为路径（`a/b`）的 `h.entry`，或用 `items=` 模板；它的 `dest` 收到结构手势 `{op: "move" | "delete" | "check", ...}`。
- `h.picker(slot={"options": ctx.slot / "words"}, expand=True)` 从 `slot.options` 里的列表槽读选项行（Fluxen 说明 §4 的 `picker` 列出每个 `kind`）；`h.frame(slot={"open": ctx.slot / "modal"}, place="viewport")` 把存在性绑到槽上。
- `h.addon(slot={"data": ctx.slot / "trend", "updates": ctx.slot / "trend_updates"}, url="/assets/g2chart/index.js")` 挂载 ES 模块；模块文件用 `app.mount("/assets/g2chart", directory)` 挂（见 §9）。

### reflux 里的 upload —— 字段、端点、接缝

Fluxen 那边是 `upload` 字段（带 `tag` 的字段，值是记录信封 `{name, size?, type?, value?}`；字节永不上线——读 Fluxen 说明 §4 `upload`）。reflux 是宿主，所以要补上渲染器留空的三件：

- **应用接缝**——`@app.hooks.reflux.upload` 挂在 `async def` 处理器 `(request, file) -> value | Response` 上：

  ```python
  from reflux import Request, Response, UploadFile

  @app.hooks.reflux.upload
  async def store(request: Request, file: UploadFile):
      if request.user is None:
          return Response(401, "请先登录")
      key = f"uploads/{file.name}"
      ...                                  # 你的存储：磁盘、S3、HTTP 客户端
      return {"key": key, "size": file.size}

  @app.on(app.slot / "doc" / "save")
  def save(value):                         # 命名落点：@app.on 就写在页面旁边
      ...

  @app.page("/submit", title="提交")
  def submit(ctx, match):
      return h.loom(
          h.upload(tag="doc", accept=".pdf,.txt", slot={"placeholder": "选择文件"}),
          h.button("发送"),
          dest={"value": ctx.slot / "doc" / "save"},
          submit=["button"],
          id="doc-form",
      )
  ```

  `file` 是 `UploadFile`：`name`（浏览器文件名）、`content_type`、`size`、`body`（字节）、`id`（帧给了 `id` 时上传节点的 id）。`request` 是普通 HTTP `Request`（`method`、`path`、`query`、`headers`、`peer`、`user`）；`request.user` 由页面 runtime 发来的 `X-Reflux-Token` 头对照 `app.tokens` 解析（匿名时为 None）。可 JSON 序列化的返回值编码为记录的 `value`（`{"key": ...}` 等）；`Response` 或 `(status, body)` 原样发出，所以拒绝（401/403/413）的文字显示在字段里并保留旧记录。和每个 `reflux.*` 接缝一样，hook 表要求处理器是 `async def`。
- **端点**——注册接缝会把 `UPLOAD` 哨兵放进 `App.mounts`，地址是 `UPLOAD_PATH`（`"/_reflux/upload"`）；没有接缝就没有路由（缺席，不宽松）。框架解析 multipart（`file` 部分加可选 `id`），调用接缝，返回它的 JSON。移动它和移动通道一样：`app.unmount(UPLOAD_PATH); app.mount("/files", UPLOAD)`。`App(..., max_upload=32 * 1024 * 1024)` 限制请求体（aiohttp `client_max_size`，超限 413）；页面在 `BOOT_PATH`（`"/_reflux/boot"`）读取启动配置 `{"upload": {"url": <挂载路径>} | {"sign": <挂载路径>} | null}`。
- **直传签名**（ADR 0014）——业务文件可以不经过 reflux：注册 `@app.hooks.reflux.upload_sign`，挂在 `async def handler(request, payload) -> JSON | Response` 上。页面 POST JSON `{id?, name, size, type}`，拿回 `{url, method?, headers?, credentials?, key?}`；框架把 `SIGN` 哨兵挂在 `UPLOAD_SIGN_PATH`（`"/_reflux/upload/sign"`，可像 `UPLOAD` 一样移动），非 POST 405 / 非法 JSON 400 / 抛异常 500，并把 `request`（含 `request.user`）和 payload 交给接缝。页面适配器先 POST 签名 JSON（带 `X-Reflux-Token`），再用 XHR 把原始字节 PUT 到 `url`（带返回的 headers），`key` 存在时 resolve `{"key": <key>}`（否则是 PUT 响应体，空为 `null`）。接缝与签名者互斥（注册报错）；`extensions/s3_upload` 用 boto3 实现 S3/OSS 的签名者（`bucket` 必填；`prefix`/`region`/`endpoint_url`/`path_style`/`expires`=600/`require_user`=true；key 服务端生成 `<prefix><uuid4hex>-<安全文件名>`；记录值 `{"key": ...}`；presigned PUT 签 `Content-Type` 但不限对象大小；凭据走 boto3 默认链；和 `s3_cache` 一样用 `enabled=["s3_upload"]` 加载）。
- **页面钩子**——`www/static/reflux.js` 在 `mount()` 之前读启动配置，只有 app 声明了模式才安装 `BOOT.hooks.upload`：`upload.url` 安装每文件一次 XHR multipart POST；`upload.sign` 安装先签名再 PUT 的适配器。两条路径都带进度（`onProgress`）、取消（`signal`）、同源 cookie 和 `X-Reflux-Token` 头，拒绝都是 `upload failed: HTTP <status> <tail>`。两个键都没有就不装钩子，渲染器把字段画成禁用（fluxen ADR 0074 的缺席钩子契约）。返回 `null` 也是合法 JSON 值。
- **客户端复制**——点击 `.reflux-copy` 复制最近 `.reflux-copy-scope` 内的 `.reflux-copy-text`（没有就取作用域本身）；优先 `navigator.clipboard.writeText`，必要时退回隐藏 textarea，成功后给触发元素加 `data-copied` 1.2 秒。不走 socket。

一次完整上传仍是一个 loom：`loom > upload(tag="doc")` 把 `{doc: {name, size, type, value}}` 和其他字段打进同一帧上行（记录的 `value` 就是接缝返回的东西）。`h.stamp` 是 `tmpl` 的另一半：`wire.tmpl("row", h.frame(...), params=["label"])` 注册模板，然后 `h.stamp(name="row", data={"label": "x"})` 在页面树里放置实例。帧级的 `wire.stamp(name, data)` 实例化 op 模板——body 带 `action`（`set` / `append` / …）的 `tmpl`：`data` 走 `one_or_many`，一份参数 map 展开成一条动作，map 数组展开成一批按线上顺序 splice 到该位置（批的行同字段）。

### 缓存帧（`mode="hybrid"` / `mode="static"`）

`App(mode="hybrid", cache_dir=...)` 为每个 `@pure` 路由物化结构帧（`create` 壳 + `set routes`）并按内容寻址伺服：`GET /_reflux/frame/<path>[?query]` 短缓存 302 到 blob URL，页面 runtime 先取这帧再开 socket；`hello` 带 `snapshot: <hash>`，所以 socket 只收到槽的种子帧（信号值、动态值）。混合模式页内导航取 `GET /_reflux/page/<path>[?query]`（短缓存 302 到按自身哈希存的页面半段块；同一缓存结构去掉根 `create(shell)`，只剩 `routes` 操作），挂到现有壳上、不整页刷新，并把 `reflux:nav` 的 `snapshot: <页面哈希>` 带回：纯静态 pure 页连实时绘制都不做（不重跑页面 handler），动态页的 socket 只收到种子帧。页面块的 Location 带 `?structure=<完整结构哈希>`，客户端据此保留重连 hello 的整帧对齐哈希。同源相对链接也按 `document.baseURI` 解析并拦截。`App(mode="static")` 没有 socket：上行 POST 到 `/_reflux/uplink/<path>[?query]`（请求体一条 `Outflow`，响应一条动作列表），每个路由都必须声明 `pure=True`，落点只能是已注册的 `@app.on` 名字，启动时拒绝认证，`/ws` 回 404。声明写在路由：`@app.page(..., pure=True)` 或 `pure={"query": ["page", "sort"], "mod": 100}`；`query` 取 `False`/缺省（不进键）、参数名列表（只列出的参数进键，未列出的不进键）或 `True`（整串 query 进键，旧语义保留、不推荐）；`mod` 每 N 次命中采样一次后台审计。缓存目录默认 `.reflux-cache/`；`App(audit_interval=300.0, audit_disable_after=3)` 配置后台审计（按缓存键自适应间隔：成功因子 ×2、失败 ÷2，间隔 = 基础间隔 × 因子；当前请求仍返回缓存结果；不一致记 `snapshot audit: {...}` 并保留旧块；连续不一致停用该路由）。`app.snapshots.delete(path, query?)` 删一条路由键，`delete_route(pattern)` 删整个路由模式的键并重新启用，`delete_fragment(name, key?)` 删一个或整个 island 的片段条目，`clear()` 清空索引；blob 保持不可变（新内容 → 新哈希，CDN 不需 purge；旧 302 最多缓存 30s）。`@app.island(pure=True)` 复用同一套缓存做片段：纯页面放槽占位，`GET /_reflux/manifest/<path>[?query]` 返回 `{fragments: [{slot, island, key, entry}]}`（短缓存），`GET /_reflux/fragment/<name>/<hash>` 短缓存 302 到内容寻址的单操作 `[set(slot, node)]` 块。片段身份是 island 名 + canonical props（不含页面路径/放置 key）；hybrid 实时绘制仍会跑 island 组件一次取初始槽种子；`delete_fragment` 只失效该片段（页面结构哈希不变）。见 `docs/adr/0012-fragment-level-cache.md`。

### CDN 原生部署

默认 blob URL 是源站的 `/cache/<hash>.acc`（二进制 `acc` 帧、`application/octet-stream`；`App(cache_codec="json")` 切到 `.json` / `application/json`）；配置 `SnapshotCache.set_cdn(cdn_base, cdn_prefix)`（或 `extensions/s3_cache` 扩展）后 302 指向 `<cdn_base>/<cdn_prefix><hash>.acc`。该扩展（`pip install reflux[s3]`，用 `extensions.load(app, roots=["extensions"], enabled=["s3_cache"], settings={"extension": {"s3_cache": {...}}})` 加载）把 `blobs` 换成 S3 兼容存储（对象键 `<prefix><hash><ext>`，写时带 codec 对应的 `Content-Type` 与 immutable `Cache-Control`）并把读路径指向 CDN；`bucket`、`cdn_base` 必填，`prefix`/`cdn_prefix`/`region`/`endpoint_url`/`path_style` 可选，凭据走 boto3 默认链。源站只负责 HTML、启动配置、短缓存 302 查询与实时通道；CDN 从 S3 回源（需配 CORS）；路由索引是每实例内存（多实例共享桶与 CDN，失效要逐实例调用或换共享 `RouteIndex`）。设计见 `docs/ideas/static-materializer.md`。

## 4. 页面与路由

```python
@app.page("/blog/{slug}", title="Article")
def post(ctx, match):
    return h.frame(h.text(match.params["slug"]))

@app.page("/files/{rest:path}")
def files(ctx, match): ...

@app.page("/")                          # 叠装饰器 = 别名
@app.page("/home")
def home(ctx, match):
    return h.text("Home")

@app.page                               # 裸用/() = 单页；处理器签名是 (ctx, path)
def only(ctx, path):
    return h.text(f"path={path}")
```

- 模式：静态段、`{name}`（一个段，永远不为空）、`{name:path}`（结尾 catch-all）。`match.params`、`match.path`、`match.meta`、`match.route`。歧义声明和重复路径是启动错误。
- 处理器签名是 `(ctx, match)`。它**返回**一个节点（或兄弟节点的 tuple/list）**或者**调用 `ctx.page(*children)`——不能两者都做（`RoutesError`）。
- `@app.page` 注册进这个 app 自己的表（没有共享默认表）。在不能导入 `app` 的页面模块里（`-m` 下 app 模块以 `__main__` 运行，导入它会造出第二份副本），把 app 作为参数接收，用调用形式声明：`app.page("/chat", title="Chat")(page)`。
- 元数据：`title=` 是标签页标题；`auth=True` 让匿名访问时打开登录界面（页面仍会画出来——它是上下文，不是秘密）；`layout=` 包装：`layout(ctx, match, page)`。
- `ctx.page(*children, title=None, path=None)` 构造 `markers.page(...)`：一个 `page-root` 框，先带 `reflux:path` 与 `reflux:title` 两个标记框，再是你的内容。客户端 runtime 把这两个 id 镜像到地址栏和 `document.title`。路由页面里永远不要手写标记。
- 什么都没匹配且没有 catch-all：框架回答内建 404（`text("404", variant="heading-1")` + 一行 muted）；处理器返回 `None` 得到同样的结果。想要自己的 404 就声明 `@app.page("/{rest:path}")`。

### shell 与 `routes` 槽

每个 app 都有一个 shell——包住每个页面的框——用 hook seam（read 模式、单处理器点）声明：

```python
from reflux import Context
from reflux.protocol import ROUTES_SLOT, TOKEN_SLOT

@app.hooks.reflux.shell
async def shell(ctx: Context):
    return h.frame(
        h.frame(h.text("app", variant="heading-3"), h.link("Home", href="/"), id="nav"),
        h.frame(slot={"value": ctx.slot(ROUTES_SLOT)}, id=ROUTES_SLOT, classes=["scrolly"]),
        h.frame(slot={"value": ctx.slot(TOKEN_SLOT)}, id="token-region", variant="contents"),
        grid={"grid-template-rows": "auto 1fr", "height": "100vh"},
        id="shell",
    )
```

- shell 每条连接只画一次：第一帧是 `create(shell)` 加上写进 `routes` 槽的页面；之后的页面切换只写 `routes`。
- 没声明 shell 的 app 得到默认 shell：一个全屏的 `routes` 读取器。页面总是落在这个槽里。
- `ctx.page` 构造的页面，结构写进 `routes`；只发出 `set`/`append` 操作的页面处理器会抛错（`into_routes`），因为没有任何东西会到达页面槽。
- **一次页面切换替换整棵页面子树**（焦点、滚动、输入缓冲和模块状态都没了）。活过切换的是 shell；必须存活的状态住槽里或连接上。
- URL 属于客户端 runtime：`hello` 和 `reflux:nav` 把 `{path, query}` 送上来，路径标记把路径送下去。`ctx.path`、`ctx.query`（`{key: [values]}`，重复键保留所有值，空值保留）。

## 5. 槽、命名处理器与投递

槽是两个方向共用的一个命名空间：节点 `slot` 读它（下行），`dest` / `@app.on` 落到它（上行）。

```python
slots = ctx.slot                           # 本次投递的表
slots / "chat" / "status"                  # 名字 "chat.status"：用 `/` 构造
slots("chat.status")                       # 字符串形式：逐字取用，不拆分
(app.slot / "go" / "chat")                 # app 的表：可命名、可声明，不能发送
```

- 名字**用 `/` 构造**，从不用属性：`slots.chat` 是 `AttributeError`，会提示 `/` 写法。动词（`set`、`append`、`patch`、`move`、`remove`、`declare`、`view`）是成员。真叫 `remove` 的槽用 `slots / "remove"` 取。
- 动词（每个发一帧）：`set(node_or_value)`、`append(node_or_value, position=0)`、`patch(path, value, op="replace")`、`move(id, position)`、`remove(id)`。`declare()` 在 app 上记录名字（`/status` 列的是用过的名字，不是猜的名字）。没有投递的句柄（`Slot("x")`、`app.slot / "x"`）能命名地址，但动词会抛错。
- 位置词表（`append`/`move`）和四个平面见 Fluxen 说明 §1；reflux 的槽动词就是发这些动作（无值的 `set` 是结束名字的空形式——旧的 `drop` 已退场）。
- 送给处理器的上行帧：`{"dest": <name>, "id"?: <发出节点的 id>, "data": <value>}`。loom 把打包对象作为 `data` 发送（`{tag: value, …}`）；拖拽落点发送 `{id?, tag?}`；按钮按下发 `null`。多余键整帧拒绝。
- 两种落点：
  - **命名**——`@app.on(app.slot / "chat" / "send")` 挂在 `def handler(ctx, frame)` 上。住在 app 的注册表里，在任何页面被画出来之前就存在，`/status` 会列出，也是唯一能用 `@app.on(name, auth=True)` 加门、或活过一次页面切换的种类。
  - **闭包**——`dest={"value": add_row}`，其中 `def add_row(value)` 直接收到 `frame["data"]`。写在它服务的按钮旁边，由框架按连接命名，下一次页面切换即消失。门用 `gated(fn)`。页面本地的请求-应答大多该这样写。
- **宿主事件**——`@app.on("connect")`、`@app.on("location")`、`@app.on("disconnect")`：由宿主（`dests.announce`）抛出，不是 wire 地址；客户端帧命名它们会被拒绝。`connect` 在第一帧入队之后触发；`disconnect` 带 `data.reason`（`closed` / `dead` / `evicted`）。
- 处理器抛出的异常被吞进 `app.dests.log` 并计入 `dests.refused` / `app.stats["refused"]`——设备存活，症状看起来就是「没有任何帧」。调 wire 之前先读日志。

### `Context` —— 一次投递

| 成员 | 含义 |
|:--|:--|
| `ctx.id`、`ctx.path`、`ctx.query`、`ctx.headers`、`ctx.cookies` | 连接事实（`headers` 小写；cookies 朴素解析） |
| `ctx.data` | 业务挂在这条连接上的袋子（框架只写/读 `user` 与 `token`） |
| `ctx.user`、`ctx.session` | 绑定的账号，以及 login seam 返回的 `info` 字典 |
| `ctx.device` | `Device` 连接本身 |
| `ctx.match`、`ctx.frame` | 匹配到的路由（页面投递）与本次入站帧（投递之外为 None；处理器调用的辅助函数可以读它们） |
| `ctx.slot` / `ctx.root` | 槽表（带动词）/ 布局根（`ctx.root.patch(path, value, op=)`） |
| `ctx.emit(*ops)` | 发一帧：`reflux.wire` 操作 |
| `ctx.turn()` | `with ctx.turn():` 把多次写缓进同一帧（不可嵌套） |
| `ctx.page(*children, title=, path=)` | 画出这个地址的页面（框架组合 shell + routes） |
| `ctx.devices()`、`ctx.device_of(id)` | 房间快照 / 取一台设备——广播就是这么写的 |
| `ctx.island(component, key=, props=, path=)` | 在页面绘制之外展开一个 island |
| `ctx.draw()`、`ctx.go(url)` | 重画本设备的页面 / 移动地址并画（底层是 `device.draw()` / `device.go(url)`） |

事件处理器里的 `ctx.page(...)` 什么都不画（页面只为页面投递组合）——要重画就调 `ctx.draw()`。`ctx.turn()` 必须包住处理器里的槽写；turn 之外的槽写各自成一帧。

## 6. 信号 —— 会把值写进槽的值

`from reflux import signals`（`Signal`、`Computed`、`Effect`、`effect`、`batch`、`keyed`）。

```python
count = signals.Signal(0).bind(ctx.slot / "counter" / "count").view(
    lambda v: h.text(str(v), variant="heading-1", id="counter-value"))
hint  = signals.Computed(lambda: f"step {step.value}").bind(ctx.slot / "counter" / "hint")
rows  = signals.Signal([]).keyed(lambda row, row_id: h.text(row, id=row_id)).bind(ctx.slot / "rows")
step  = signals.Signal(1).store("counter.step")          # 活过连接
```

- 在页面函数顶部声明信号。`bind(slot)` 按槽名把 cell 键在连接上：重画拿回同一个信号，而不是再次播种槽。模块级声明的信号被所有连接共享（每条连接共享一份列表用 `signals.keyed(rows, slot, render)`）。
- `.store(key)` 必须在 `.bind(...)` 之前；`.keyed(render)` 也必须在 `.bind(...)` 之前（keyed 列表第一次写的是它的行，不是列表）。`.view(render)` 在 `.bind` 之后。`.store` 需要投递上下文——在页面绘制期间声明。
- `app.view(slot_or_name, render)` 在 app 层声明同一个“值→节点”视图（`Slot.view` / `Signal.view` 底层调的就是它），只拿着 `Slot` 句柄的处理器也能声明。
- 相等的写不算变化：什么都不发。`Computed` 在结果相等时截断传播。`batch()`（`with signals.batch():`）保持一轮传播。
- `Signal.value` 的读在 effect/computed 内建立订阅；`effect(fn)` 立刻跑一次并在依赖变化时再跑。这一层只决定**谁**写；一次写仍是一帧到槽。
- `.store(key)`：匿名设备把值放在 `ctx.data`；登录用户放在 `app.store` 的用户 id 下。只存 JSON 值（存数字，让 view 去画节点）。后端：`app.set_store("sqlite", {"path": ...})`、`"okm"`（`{"path": ..., "engine": "fjall"|"redb"}`，okm-py）、`"kv"`（`{"client": x}`）、`"redis"`（容忍、不推荐）；默认 `"memory"`。
- `VirtualSignal(load, render, save=..., insert=..., update=..., delete=...)` 面向由数据库拥有的长列表：行按 id 增量发送、按窗口惰性读取，而不是把整张表复制进一个 `Signal`。

## 7. Islands

island 是一个带身份的视图模型，放在页面内部，在服务端展开成普通的 accrete 节点——没有 wire 类型，渲染器无需改动。

```python
@app.island()
def composer(scope, props):
    text = scope.signal("text", "", render=lambda v: h.text(v))
    def send(value):
        ...                                             # 捕获了 scope.ctx、scope / "status"
    (scope / "text").set(h.text(""))                    # 本实例命名空间下的一个槽
    return h.loom(h.input(tag="text"), dest={"value": send}, submit=["enter"], id="composer")

h.island(composer, key=f"turn:{turn_id}", props={...})  # 在页面里
ctx.island(composer, key=..., props=...)                # 稍后从处理器里展开到任意槽
```

- `@app.island`、`@app.island()`、`@app.island("name")` 都记录声明；`h.island` / `ctx.island` 需要已声明的 island 和非空 key。
- `scope.signal(name, value, render=)` 在 island 的命名空间（`__islands__.<page>.<key>`）下创建信号，所以两个实例绝不共享状态。`scope.ctx` 是投递；`scope / "name"` 是普通槽。嵌套 island 的作用域在父级之下。
- 一个组件有多个通道时，在 island 内为每个通道建一个信号：`value = scope.signal("value", "")`、`options = scope.signal("options", [])`，然后返回 `h.picker(tag="pick", slot={"value": value, "options": options})`；两个槽分别是 `__islands__.<page>.<key>.value` 和 `...options`。直接写用 `scope.ctx.slot(scope / "options").set(rows)` 或 `options.value = rows`。
- `scope.dispose()` 在实例离开树时丢掉它的 cell/view；`.store(key)` 的值是分开的，会存活。
- 动态的 `ctx.island(...)` 把它的闭包落点命名进连接的落点表，不清掉页面的；`path="layout"` 让 shell 的落点留在自己的命名空间。
- `@app.island(pure=True)`（或 `pure={"mod": N}`）让 island 成为片段缓存条目：纯页面在 hybrid/static 下 `h.island(...)` 放槽占位；片段按自身内容寻址物化为 `[set(slot, node)]` 帧，槽 `__fragments__.<name>.<digest(name+props)>`，由 `/_reflux/manifest/<path>` 列出并经 `/_reflux/fragment/<name>/<hash>` 拉取。纯 island 的 `scope.signal` 使用片段命名空间，所以同名同 props 的片段跨页面共享 blob。纯 island 拒绝闭包落点（用命名 dest/Slot）；嵌套纯 island 目前内联展开。hybrid 实时绘制会调用组件一次取种子/登记视图，页面结构仍只有占位。

## 8. 认证

认证机制归框架；凭据验证和界面是 seam。声明 `login` seam 才会开门。

```python
@app.hooks.reflux.login
async def verify(ctx, credentials, mode):            # mode 是 "login" 或 "signup"
    if credentials.get("user") == "ada" and credentials.get("pass") == "pw":
        return (True, "user-ada", {"role": "admin"})  # info 成为 ctx.session
    return (False, "用户名或密码不对")

@app.hooks.reflux.login_request
async def login_view(ctx, state):                    # state: "login" | "signup" | "refused"
    return h.frame(h.loom(
        h.input(tag="user"), h.input(tag="pass", kind="password"), h.button("登录"),
        dest={"value": ctx.slot(LOGIN)}, submit=["enter", "button"], id="auth-form"))
```

- 三个 wire 动词只在 app 声明了 login seam 时存在：`reflux:login`、`reflux:signup`、`reflux:logout`（`reflux/protocol.py` 里的 `LOGIN`、`SIGNUP`、`LOGOUT`）。没有 login seam 时，命名它们的帧按未注册拒绝——是“不存在”，不是“宽松”。
- `login_request`（或 `Auth(view=...)`）画登录界面；框架在门拒绝了一次事件、或打开了登录页面时，自己把它写进保留槽 `AUTH_SLOT`（`"auth"`）。页面声明一个读取器：`h.frame(slot={"value": ctx.slot(AUTH_SLOT)}, id="auth-region")`（用 `frame(place="viewport", slot={"open": ctx.slot(AUTH_SLOT)})` 包住它就成了 modal）。清掉这个槽就是关闭。
- 门的声明：`@app.on(name, auth=True)`，闭包上的 `dest={"value": gated(fn)}`，以及 `@app.page("/x", auth=True)`（匿名访问时打开登录界面）。匿名点击带门的落点永远不会到达处理器。
- 令牌：刷新是一条新连接，所以 `login` 铸造一个不透明 token，runtime 保管它（下行标记 `reflux:token`，上行 `hello.data.token`），服务端在绘制前采用它。`Tokens(idle_window=..., store=...)` 默认 30 天空闲、内存存储；`TokenStore` 是 `load`/`put`/`drop` 用于持久化。
- `ctx.user` 是绑定的用户 id；`ctx.session` 是该用户在 `app.sessions` 上的 `info` 字典。连接默认匿名准入。
- 链方法：`@app.hooks.reflux.auth`（`(ctx) -> user id | None`，默认优先级 100；令牌方法也是 100；数字小的先跑；最后一个给出了身份的答案胜出）——`Cookie(name, verify, priority=90)` 或任何这种可调用体。`Auth(verify=..., view=..., store=..., idle_window=..., methods=(...))` 是旧写法：`Auth(verify=...)` 接受 `(ctx, credentials, mode) -> user id | None`，被降进同一个 login seam，所以两种都能用；装饰器 seam 是当前写法。

## 9. HTTP 侧、设备、生命周期

- `App.mounts` 初始是 `{"/ws": CHANNEL}`——socket 只是表里的一条路由。`@app.mount("/status")` 挂在 `def status(request)` 上、`app.mount("/health", fn)`、`app.mount("/assets/chart", Path(...))`（逐文件伺服的目录）、`app.mount("/socket", CHANNEL)`（移动通道）、`app.unmount(path)`。重复挂载会抛错。
- `Request`：`method`、`path`、`query`（`dict[str, list[str]]`）、`headers`（小写映射）、`peer`、`body`、`user`（由 `X-Reflux-Token` 头对照 `app.tokens` 解析，否则 None）。路由返回 `Response(status, body, content_type)`、`(status, body)` 元组、body（200）或 `None`（404）。抛错是 500，服务器继续服务。匹配是**精确**的——没有前缀、没有通配；带尾斜杠就匹配不上。目录挂载必须在 `make_server` 运行时存在；最长前缀胜出。
- `make_server` 还会把 `/` 挂到页面根、把 `/static/` 挂到 `<root>/static`（该目录存在时），并在 `BOOT_PATH`（`"/_reflux/boot"`）伺服页面的启动配置。其他路径一律用 `@app.mount`。上传端点（见 §3）是同一张表里的 `UPLOAD` 哨兵，由 `@app.hooks.reflux.upload` 挂到 `UPLOAD_PATH`（`"/_reflux/upload"`）；直传签名者是同一张表里的 `SIGN` 哨兵，由 `@app.hooks.reflux.upload_sign` 挂到 `UPLOAD_SIGN_PATH`（`"/_reflux/upload/sign"`）。
- `app.start(port=0, host="127.0.0.1")` 绑定并返回 server；`app.serve(...)` 起后台线程；`app.serve_forever(...)` 阻塞并打印服务地址；`app.stop()` 结束它。只调 `make_server(0)` 是绑定了但没在伺服——自己搭 server 时记得启动循环（`server.serve_forever`）。
- `@app.startup` / `@app.shutdown` 注册伺服前后运行的 async 或普通可调用体；`app.http` 是共享的 `aiohttp.ClientSession`，处理器可以 `await app.http.get(...)`。
- 设备：`app.live()`（快照）、`app.device(id)`（按处理器可见的 id 查）、`app.evict(id=... | where=..., reason="evicted")`（走唯一的 disconnect 路径关闭）。设备表按身份键控；门不要去索引 `app.devices`。
- 运维端点：`@app.hooks.inspect("/v1/inspect")` 挂在 `def inspect(data)` 上，把 `app.describe()` 作为 JSON 挂出去（`routes`、`dests`、`slots`、`seams`、`extensions`、`http`）；处理器可以过滤或返回 `(403, {...})`。
- 扩展：`from reflux.extensions import load; load(app, roots=[...], enabled=["core", ...], required=[...])` 按白名单顺序导入带 `ext.toml` 清单的 `<name>` 包，给每个扩展一个 `ExtensionAPI`（`api.config(Model)`、`api.hook(...)`、`api.dispatch(...)`、`api.app`），失败的扩展会回滚它的 hook。自定义 hook 树声明 `Group`/`Point` 子类（`reflux/points.py`），经 `create_app(hooks_cls=...)` 或 `app.hooks.extend("name", Class)` 接入 app；`@app.hooks.<group>.<point>` 注册，`await app.hooks.<group>.<point>[args]` 触发；`mode` 是 `all`、`first` 或 `read`（`uniq=True`）。
- 构造参数：`create_app(**settings)` 转给 `App(root=None, handler_timeout=30.0, outbox=256, auth=None, store=None, hooks_cls=None, max_upload=32 * 1024 * 1024)`。`outbox` 是每台设备的帧队列长度；溢出时丢中间（保留第一帧与最新状态，计入 `stats["shed"]`，设备标为 `stale`）。`max_upload` 是上传端点的请求体上限（aiohttp `client_max_size`）。
- 日志是宿主自己的面（`from reflux import logs`）：在入口调用一次 `logs.configure("info", console=True, json="logs/reflux.jsonl")`，用 `logs.event("page.draw", path="/", duration_ms=3.1)` 发一条定形记录；处理器和框架都经由它输出。`logs.configure_from(section)` 读配置映射。

## 10. wire —— 框架发出的东西

动作语义和各组件行为见 Fluxen 说明 §1–§2；reflux 的构造层是 `reflux.wire`。一帧**就是**动作列表（裸数组）；`ctx.emit(*ops)` / `Device.emit` 发一帧；`Device.send(frame)` 是所有出站帧经过的唯一门，ingest 边界把坏帧整帧拒绝（计入 `refused`、写日志、设备存活）。

构造器拼写：`wire.draw(*ops)`（返回列表；拒绝空帧和超上限帧）、`wire.create(data)`、`wire.set(slot, data=None)`、`wire.append(slot, data, position=0)`、`wire.move(slot, id, position)`、`wire.remove(slot, id)`、`wire.patch(slot, path, value, op="replace", id=None)`、`wire.tmpl(name, data, params=())`、`wire.stamp(name, data)`、`wire.empty()`。九个动作是 `create`、`set`、`append`、`move`、`remove`、`patch`、`tmpl`、`stamp`、`empty`；构造期检查：每个节点的封闭性（未知字段拒绝）、一棵树一个 id、合法 JSON Pointer、每帧 1024 个操作（`MAX_OPS_PER_FRAME`）、槽名非空。

上行是 `{dest, id?, data}`；保留前缀是 `reflux:`（客户端的 `reflux:hello` 携带 `{path, query, token?}`，`reflux:nav` 携带 `{path, query}`）。框架自己应答 hello/nav；未注册的 dest 整帧拒绝并计数。槽活过 `create`——每条连接只播种一次列表（记在 `ctx.data` 或绑定信号），不要每次绘制都播种。

## 11. 坑

渲染器和帧层面的坑（字段上的 `dest`、loom 之外的 button、空 id、重复 `set`、patch 键不存在、frame 浮层的 `dismiss` 等）见 Fluxen 说明 §7——去读那张表。reflux 侧的坑：

- 不要给字段放 `dest`：归外层的 `loom`；不在声明了 `submit` 含 `button` 的 loom 里的 `button` 什么都不画。
- 一棵节点树每个节点一个 id（同一列表载荷的各行之间也算）；重复在构造期就被拒绝。
- 页面处理器返回结构或用 `ctx.page` 画，不能两者都做。返回 `None` 的处理器会画出 404。
- 页面里的槽写是发送：它们在页面帧之前单独成帧（播种的行先到）。处理器里想一次画多个写，用 `with ctx.turn():` 包起来。`ctx.turn()` 不可嵌套。
- 事件处理器里的 `ctx.page(...)` 什么都不做；重画用 `ctx.draw()`。
- 槽活过 `create`：每次画页面都播种列表会重复追加。检查 `ctx.data` 或绑定信号（`.bind` 重画时返回同一个 cell）。
- 闭包 `dest` 每次绘制命名、页面切换即替换。必须在任何页面画出之前就存在的落点（多个来源、身份在行上、宿主事件、带门）用 `@app.on` 配槽句柄。
- 没有投递的 `Slot`（`Slot("x")`、`app.slot / "x"`）只命名地址；动词抛 `RuntimeError`。`ctx.slot(...)` 逐字取用；`/` 用点连接。属性访问被故意拒绝。
- 普通处理器跑在工作线程；`async def` 处理器和会 await 的页面跑在事件循环上。数据库/HTTP await 用 async（`app.http`）；阻塞处理器里不要碰绑定在循环上的状态。
- `App.make_server(0)` 只绑定不伺服；socket 客户端会卡在握手。用 `start`/`serve`/`serve_forever`。
- 抛错的处理器被吞进 `dests.log` 和 `refused`；症状是「没有帧」。测试里也要查 `app.dests.log`。
- 页面标记由 `ctx.page`/返回值写入；手写只用 `reflux.sdk.markers.page(path, title, *children)`。标记必须是 `frame`（只有容器把 `id` 写到 DOM 上）。
- 永远不要手改 `reflux/sdk/types.py` 或 `reflux/sdk/builders.py`；用 `python3 tools/gen_sdk.py` 重新生成，用 `python3 tools/gen_sdk.py --check` 做门。

## 12. 工具、测试与文档

```
python3 tools/vendor.py fetch                  # 把渲染器包装到 www/static/vendor/fluxen/
python3 tools/gen_sdk.py --check               # profile + schema == 生成的 Python/Rust SDK
python3 -m unittest discover -s tests -t .     # 离线套件（不开浏览器）
python3 tools/gate_ingest.py                   # 两道 ingest 门，过真 socket
python3 tools/gate_t0.py                       # 页面请求集、逐文件 sha256、深链
python3 tools/gate_t2.py                       # 八个 action，各一条 DOM 断言
python3 tools/gate_t3.py                       # 整张词表画出并带样式
python3 tools/gate_t4.py                       # 打字、点击、loom 提交
python3 tools/gate_t6.py                       # 地址栏、历史、深链
python3 tools/gate_t7.py                       # 设备：重载与判死
python3 tools/gate_t8.py                       # 页面侧的失败模式
python3 tools/gate_t9.py                       # 参考应用端到端，含认证
python3 tools/gate_t10.py                      # Rust 与 Python 帧逐字节（需要 cargo）
python3 tools/gate_chat.py                     # 示例聊天页
python3 tools/gate_demo.py                     # 示例走查页
python3 tools/gate_settings.py                 # 示例设置页
python3 tools/gate_interval.py                 # 刻度梯 picker
python3 tools/gate_tree.py                     # 树的绘制与折叠
python3 tools/gate_upload.py                   # upload 字段：选文件 -> XHR 接缝或 S3 直传签名/PUT -> loom 打包、拒绝、无接缝禁用
python3 tools/probe_counter.py                 # 对计数器页的一次真实点击
python3 tools/serve.py --port 0                # 伺服裸页面（没有 app）
python3 -m examples.en.demo_app --port 0       # 伺服参考应用
```

值得知道的文件：`reflux/application.py`（App、Context、Device、shell、auth、伺服、`boot()`）、`reflux/slots.py`（Slot/Slots）、`reflux/signals.py`、`reflux/islands.py`、`reflux/auth.py`、`reflux/routes.py`、`reflux/wire.py`、`reflux/ingest.py`、`reflux/server.py`（`UPLOAD` 与 `SIGN` 哨兵、`UploadFile`、上传与签名端点、启动配置、帧入口与上行）、`reflux/snapshots.py`（pure 路由结构帧、片段缓存条目、缓存接缝、失效、审计）、`extensions/s3_cache/`（S3 blob 存储 + CDN 前缀扩展）、`extensions/s3_upload/`（presigned 直传签名扩展）、`extensions/openalex/`（示例：OpenAlex 本地 SQLite 缓存 + pure 页面 + 刷新 CLI）、`reflux/protocol.py`（常量：`MAX_OPS_PER_FRAME=1024`、`RESERVED_PREFIX="reflux:"`、`ROUTES_SLOT="routes"`、`AUTH_SLOT="auth"`、`TOKEN_SLOT="reflux:token"`、`HOST_EVENTS`、`UPLOAD_PATH`、`UPLOAD_SIGN_PATH`、`BOOT_PATH`、`FRAME_PATH`、`PAGE_PATH`、`MANIFEST_PATH`、`FRAGMENT_PATH`、`CACHE_PATH`、`UPLINK_PATH`）、`reflux/sdk/h.py`（构造器）、`reflux/sdk/markers.py`、`profile/profile.json`、`schema/accrete.schema.json`、`examples/en/` 与 `examples/zh/`（同一个参考应用写了两种语言——同一份代码、不同的语言；`tests/test_two_trees.py` 保证两边节点 id 一致）。
