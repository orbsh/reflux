# 帧快照缓存 —— 路由级物化、内容寻址与动静分离部署

想法已落地（2026-12-18，见 `docs/PLAN.md`）：hybrid 与 static 两刀都已实现（结构帧按路由物化缓存、CDN 头、hello 版本对齐、静态 POST 上行、约束校验、出生检查/周期审计/命中采样）。方案已定形：部署模式、@pure 判据、缓存键、存储接口、上行与审计；它不是 SSG（不做构建期全量生成），也不是 Lakehouse 式的目录 + 分块 + 依赖冒泡；机制的核心是路由级的结果缓存，以及把一帧拆成结构与槽值的视图切分。

## 一、原理：为什么 reflux 能静态化

下行是动作列表，不是 HTML。reflux 的帧是无信封的 accrete 动作数组。一次绘制（`app._draw`，`reflux/application.py:1292`）把页面组合成帧：每个连接首帧是 `create(shell)` 加 `set routes`（`application.py:1326-1341`），之后的页转只有 `set routes`。信号绑定的首写是另一帧，在绘制收尾时发出（`signals.py:142-173` 的 `_defer`，`signals.py:427-445` 的 `drawing`）；壳在绘制期缓冲的槽写也由 `_compose` 单独作为 seed 列表返回，跟在结构帧之后发出，绝不并入结构帧。所以一页到达客户端的是若干帧，结构帧与值写帧天然可分开。

视图切分是整套方案的地基：结构帧是壳、页树、节点的 `slot` 槽绑定和 `dest` 落点名，只由路由、参数和代码决定，低频、对同一键确定；槽值是信号种子、命令式 `Slot.set` 等写，由连接、身份、时间、事件决定，高频、动态。缓存只收结构帧。节点带 `slot` 绑定时，槽未写之前渲染器退回节点自带的 `default`，所以结构帧能单独渲染（首屏有骨架），槽值随后由 live 通道或 POST 响应补上。渲染器本来就是「帧 → 树」的纯函数，静态首帧只是先到的帧，不需要 SSR/hydration，页面写法也不变。

缓存单位选路由，因为路由是唯一稳定可寻址的入口，而且框架里不存在可持久的依赖图：信号追踪是每次投递的 ContextVar（`signals.py:46`），槽不是图节点，写槽有命令式路径（`slots.py:101`），订阅每次绘制重建。所以不做「谁脏了」的反向索引，不做增量冒泡。miss 就把整页重跑一遍 draw，命中直接给已有结构帧；失效是实例生命周期（重启重建），加上审计发现不变量破坏。

内容寻址是版本，不是缓存刷新。同一结构帧序列化出的字节相同就哈希相同；内容变了就是新哈希的新文件。CDN 只缓存不可变块（`Cache-Control: immutable`），更新天然产生新 URL，不需要刷新 CDN。从 Lakehouse 借来的只有不可变内容寻址块这一点。哈希即版本号：块没有版本号问题；唯一可变的是「路由 → 当前哈希」的索引，它需要短 TTL 或版本指针（第七节）。

## 二、部署模式与配置

三种形态共用一个客户端：

| 模式 | 下行首帧 | 上行 | 适用 |
| --- | --- | --- | --- |
| dynamic | 纯 WebSocket | WebSocket | 今天的样子；有推送、流式、连接态、认证 |
| hybrid | GET 缓存结构帧，随后 WebSocket | WebSocket | 需要推送/认证/连接态，又要首屏可缓存 |
| static | GET 缓存结构帧 | POST | 无 WS、无推送、无流式、无连接态、认证关闭 |

客户端不需要第二套实现。fluxen 的 `window.fluxenTransport`（`../fluxen/crates/ui_leptos/src/hook.rs`；`../fluxen/crates/ui_leptos/src/lib.rs:555-563` 在钩子存在时不再开内置 socket）就是 `{ emit(bytes), subscribe(push) }` 这个口子。三种模式是这个钩子的三种适配：dynamic 是今天的 WS；hybrid 是 `snapshotTransport`（fetch 结构帧 push，再开 WS 并在 open 时经 `ui.send` 发带 `snapshot` 的 hello；钩子传输模式下 fluxen 不调用 `hooks.open`，所以 hello 由适配器发）；static 是 `staticTransport`（fetch 结构帧 push，不连 WS，`emit` 逐条 POST 到 `/_reflux/uplink/<path>[?query]`，响应非空动作列表再 push）。`bootOptions` 从 `/_reflux/boot` 的 `snapshot.mode` 选适配器；`reflux.js` 因此改了三处（两个适配器、`bootOptions` 安装 transport、`start(ui)` attach 与静态模式不装 SPA 导航监听——链接交给浏览器整页加载）。

配置写模式，因为静态化是应用能力约束，不是部署开关：应用在路由上声明 `@pure`、声明支持哪些模式；部署参数（`App` 的启动参数/应用入口，今天仓库由 `app.serve()` 承担）只从已声明的模式里选。dynamic ↔ hybrid 随时可互转（hybrid 只是多了缓存首帧）；hybrid → static 需要满足静态约束（无认证、无连接态、无推送、无流式、命名落点）；static 不能从动态自动降级。静态内容默认用 hybrid 优化：既拿首帧快路径，又保留 WS 的推送与交互。

hybrid 的衔接靠版本对齐：缓存的文档首帧先渲染，客户端随后发 `reflux:hello`；服务端收到 hello 会重画（`application.py:847` 起的 `_on_hello` 最终走 `_draw`），重发的 `create(shell)` + `set(routes)` 会把缓存帧整棵替换，用户已经输入的东西会丢。做法是 hello 载荷带当前结构帧哈希（版本）；服务端重画后比哈希，相同只发动态帧（信号种子等），不同才发结构帧。这是「版本化动静分离接口」的具体落点。

## 三、@pure 的判据与条件

唯一判据：对同一个公开缓存键，结构帧的字节相同（跨请求、跨用户、跨实例）。读取来源不限：数据库、外部服务、app 自己的缓存都可以读。`/goods/{gid}` 按 id 查库没问题——只要对 gid=1 渲染结果不随请求变化。数据后来变了不在承诺内：那是不变量被破坏，审计会报出来；要更新靠显式失效（`app.snapshots.delete(path, query?)` / `delete_route(pattern)` / `clear()`）或重启，仍不做依赖追踪与自动 purge。

公开缓存键 = 路由模式 + 路径参数（按模式顺序，嵌套字典逐级查）+ 声明纳入的 query。query 默认不进键（UTM、缓存破坏参数会把条目炸掉）；页面读 query 时要声明纳入——`pure={"query": ["page", "sort"]}` 只把列出的参数放进键（未列出的参数不进键），`pure={"query": True}` 把整串 query 放进键（旧语义，不推荐）。规范化后的 query（重复键保序，`device.query` 是 list，`application.py:273`）成为键的一部分。`{name:path}` 尾参是单值（含斜杠），不按 `/` 拆；参数值取逐段解码后的文本（`routes.py:69-76`）。404 与异常不写条目。

隐私是结构保证，不是禁读清单。物化永远用匿名设备（`ctx.user` 为空、`ctx.data` 新建、`session` 为空），共享缓存键没有用户维度；所以共享缓存里不可能有用户数据，页面写了 `if ctx.user:` 也只是物化出匿名分支。用户相关值（用户名、权限、会话、购物车）只能作为槽值写，由 live 通道（hybrid 的 WS 或 static 的 POST 响应）提供，不进结构帧；static 模式禁用认证页。shell/layout 同判据：结构帧里的壳必须对所有用户是同一棵树，带登录态的内容做成槽；壳绘制期写入的槽种子会被框架分离成结构帧之后的 seed 帧，不进缓存。

作者保证（@pure 条件表）：

1. 同一公开缓存键下结构帧字节不变：不依赖时钟、随机、请求头、连接状态、跨实例状态。
2. 读库/外部服务可以，前提是对同一键结果在缓存生命周期内不变；变了算不变量破坏，审计告警。
3. 身份相关数据不进结构帧，只走槽。
4. 信号只经槽绑定，不把 `signal.value` 直接拼进结构（否则种子/动态值被烘焙进结构帧）。
5. 渲染可重复执行（物化、出生检查、审计都会真跑 handler），且不遗留对共享状态的订阅。

框架机械保证：

1. 物化上下文是匿名假设备；只有结构帧进缓存，种子帧/动态写不进。
2. 缓存键只由路由公开信息与声明纳入的 query 构成，不含用户维度。
3. 404、异常不写缓存条目。
4. 审计与物化走同一条管线、同一个键。

声明写在路由上：`@app.page(..., pure=True)`（`@app.page` 的 `**meta` 原样进 `Route.meta`，`application.py:1052-1082`、`routes.py:182`）；带参数写 `pure={"query": ["page", "sort"], "mod": 100}`，`True` 等价于空策略；`query` 是 `False`/缺省（不进键）、`True`（整串入键，旧语义）或参数名列表（只声明名进键）；`mod` 是命中采样，见第八节。读取在 `reflux/snapshots.py:pure_policy`；未知键、非法 `query`、非正 `mod` 在 `make_server` 的 `validate_routes()` 里启动即报错并带路由名。没有另做 `@pure` 装饰器——`Route.meta` 是唯一声明处。

## 四、典型案例：会员价（结构静态 + 价格走槽）

商城页对所有会员的商品名、描述、布局完全一样，价格按会员等级不同且会变。这正是视图切分的典型用法：不变的部分直接填进 accrete 节点的默认值（结构帧里 `h.text(item["name"], …)` 就是 `{"source": {"default": "机械键盘", …}}`），价格通过绑定到槽的 Signal 写（动态帧）。它属于 hybrid 形态：结构帧跨会员共享，价格要知道是谁，必须有 live 连接（static 禁认证，没有身份）。

```python
from reflux import App, signals
from reflux.sdk import h

app = App()
app.sessions["ada"] = {"tier": "gold"}
app.sessions["bob"] = {"tier": "silver"}

GOODS = {"1": {"name": "机械键盘", "desc": "87 键 · 热插拔"}}
PRICE = {"1": {None: "99.00", "gold": "79.00", "silver": "89.00"}}


def price_of(ctx, gid):
    tier = (ctx.session or {}).get("tier") if ctx.user else None
    return PRICE[gid][tier]


@app.page("/goods/{gid}", title="商品", pure=True)
def goods(ctx, match):
    item = GOODS[match.params["gid"]]
    price = signals.Signal(price_of(ctx, match.params["gid"])).bind(
        ctx.slot / "goods" / "price"
    ).view(lambda v: h.text(f"¥{v}"))
    return h.frame(
        h.text(item["name"], variant="heading-1"),
        h.text(item["desc"], variant="muted"),
        h.frame(slot={"value": price.slot}, id="goods-price"),
        h.loom(h.button("加入购物车"), dest={"value": ctx.slot / "goods" / "cart"}, submit=["button"], id="goods-cart"),
    )


@app.on("goods.cart")
def cart(ctx, frame):
    pass
```

实测（`FakeDevice(path="/goods/1")`，匿名 / ada 金 / bob 银；下面用 JSON 可读形式展示动作列表，括号里另给默认 `acc` 编码的字节数/哈希）：

```
匿名 种子帧（JSON 121 字节 / acc 68 字节，sha256 JSON=c1a463ebe49f196d…、acc=fd825dbfbe00213e…，不进缓存）
[{"action": "set", "slot": "goods.price", "data": {"source": {"default": "¥99.00", "scope": "remote"}, "type": "text"}}]
ada 种子帧（JSON 121 字节，sha256=de5b3dcf2eab1716…，不进缓存）
[{"action": "set", "slot": "goods.price", "data": {"source": {"default": "¥79.00", "scope": "remote"}, "type": "text"}}]
bob 种子帧（JSON 121 字节，sha256=ccc87bb7038b7e01…，不进缓存）
[{"action": "set", "slot": "goods.price", "data": {"source": {"default": "¥89.00", "scope": "remote"}, "type": "text"}}]
结构帧（三人相同；JSON 1195 字节 sha256=418990894a4d53b6…，默认 acc 763 字节 sha256=6abe250811c9a94d…，进缓存）
[{"action": "create", "slot": "", "data": {"attrs": {"grid": {"grid-template-rows": "1fr", "height": "100vh"}}, "children": [{"id": "routes", "source": {"scope": "remote", "slot": "routes"}, "type": "frame"}], "id": "shell", "type": "frame"}}, {"action": "set", "slot": "routes", "data": {"children": [{"children": [{"source": {"default": "/goods/1", "scope": "remote"}, "type": "text"}], "id": "reflux:path", "type": "frame"}, {"children": [{"source": {"default": "商品", "scope": "remote"}, "type": "text"}], "id": "reflux:title", "type": "frame"}, {"children": [{"attrs": {"class": ["rx-heading-1"]}, "source": {"default": "机械键盘", "scope": "remote"}, "type": "text"}, {"attrs": {"class": ["rx-muted"]}, "source": {"default": "87 键 · 热插拔", "scope": "remote"}, "type": "text"}, {"id": "goods-price", "source": {"scope": "remote", "slot": "goods.price"}, "type": "frame"}, {"attrs": {"submit": ["button"]}, "children": [{"attrs": {"oneshot": false}, "source": {"default": "加入购物车", "scope": "remote"}, "type": "button"}], "id": "goods-cart", "sink": {"dest": "goods.cart", "scope": "remote"}, "type": "loom"}], "type": "frame"}], "id": "page-root", "type": "frame"}}]
```

一次访问（hybrid）的走法：物化用匿名设备，只把结构帧落成 `/cache/<hash><ext>`（默认 acc：`/cache/6abe25…acc`，763 字节；`cache_codec="json"` 时是 `/cache/418990…json`，1195 字节），三条种子帧都不进缓存（它们随身份不同，正好是槽值）。会员 ada 打开页面，先渲染缓存结构帧：商品名、描述、按钮立刻在，`goods-price` 节点已绑定 `goods.price` 槽，槽未写时是空的；随后 WS 发 hello 带结构哈希，服务端按真实身份重画，结构哈希相同，只回那条 `set goods.price ¥79.00` 种子帧，价格填上，结构不重建。bob 拿到 `¥89.00`，用的是同一份结构帧。调价时改这条连接的 Signal（或按设备写同一个槽；视图已注册在 `app.views["goods.price"]`，`Slot.set` 会套用 `h.text(f"¥{v}")`），产生的 `set` 帧经 WS 推给它，每个会员按自己的价格推，不动共享缓存。注意 Signal 在绘制时按槽名登记在 `ctx.data` 的 cells 里、重画会拿回旧的那个（`signals.py:148-156`），所以调价要改 Signal 值或写槽，不能靠重画换价。首屏价格要等 WS 连上后到，这是 hybrid 的预期：静态部分先显示，动态部分后到。会员价要求身份，static 模式做不了，这也是「静态内容用混合优化」的理由。

## 五、路由处理与物化

路由匹配现成：`Routes.match`（`routes.py:301`）选最具体的一条，交回 `Match(route, path, params)`（`routes.py:193`），`Match.resolve`（`routes.py:209`）拼页面。缓存层包在 `_draw` 外层，不改路由匹配。

缓存表是每路由模式一棵嵌套字典，按参数名逐级展开（`/a/{x}/b/{y}` → `表[模式][x][y] = hash`），前缀共享查表；表项是「参数值… + 声明的 query → hash」。热表在内存，持久化走第七节的接口。表的大小由参数基数决定，必须封顶（max entries/LRU）；这是安全项，不是优化。

一条请求的走法（以 `/goods/1` 为例）：

- static：浏览器 GET /goods/1 拿文档（`index.html`），客户端起来后取该地址的结构帧；命中索引直接给 `/cache/<hash>.acc`，miss 就物化再给。点击「下单」发 `POST {dest, id, data}` 到上行端点，响应是动作列表帧。
- hybrid：结构帧那条路相同；随后客户端开 WS 发 hello（带结构帧哈希），同版本只补动态帧，不同版本整页重画；交互走 WS。
- dynamic：打开 WS 发 hello，服务端 `_draw` 下发首帧，没有缓存层。

一次 miss 的物化管线：

1. 取匿名 `FakeDevice(id=…, path=…, app=app)`（`tests/fakes.py:36`），按地址拆出 path/query。
2. `await app._draw(device)`（`application.py:1292`）——它是 async，要跑在 aiohttp 的 loop 上；设备没有 writer 时 `request_draw` 直接返回协程（`application.py:1276-1290`）。帧落在 `device.frames`。
3. 帧切分：含 `set routes` 的那一帧是结构帧（首绘是 `create(shell)` + `set routes`，`application.py:1328-1341`；后续页转只有 `set routes`）；它之前的帧是页面种子写（信号 `bind` 的 `_defer`，`signals.py:142-173`、`:427-445`；页面里的 `ctx.slot.set`/`ctx.emit`），它之后的帧是壳在绘制期缓冲的槽种子（`_compose` 把 `ctx._buffer` 里的壳槽写作为 `seeds` 单独返回，由 `_draw` 在结构帧后发出，不进缓存）。所以壳的槽写（通道列表、页面选项）对结构帧不产生要求，但**壳的树形本身**必须对所有用户一致（不能按 `ctx.user` 换分支）。
4. 结构帧过出站闸门（`ingest.check_frame`，`Device.send`，`application.py:343-366`），序列化成与 socket 相同的字节（`json.dumps(frame, ensure_ascii=False)`，`application.py:1772`），算 sha256。
5. `BlobStore.put_if_absent(hash, bytes)`（幂等；本地 temp+rename；写成源桶，CDN 以回源方式读取，源站不推送也不预热）。同一键并发 miss 共用单飞。
6. `RouteIndex.put(key, hash)`，可攒批写回。
7. handler 抛异常、未匹配（404）、`_draw` 走 `not_found`（`application.py:1315-1316`）都不写条目；不设负缓存。

示例与实测帧见第四节（会员价页：种子帧 121 字节不进缓存，结构帧 1195 字节进缓存，三身份结构帧字节相同）。示例用命名落点（`@app.on("goods.cart")`），因为闭包落点在绘制时按设备起名（`_name_landings`，`application.py:1344-1415`，名字是 `<path>.<函数名>`，含具体参数），无法跨实例从缓存重建；静态模式要求命名落点，闭包落点属于动态/混合（hybrid 的 live 重画会按那条设备重新命名并登记）。

## 六、上行：保留 WS，POST 只给静态模式

`@app.on` 只是客户端→服务端的落点之一，不是推送。今天的上行：框架的 `reflux:hello` / `reflux:nav`（`application.py:801-802`）、auth 的 login/signup/logout、应用 `@app.on` 命名落点（`application.py:1114-1136`）、绘制时命名的闭包 sink（`device.landings`，`application.py:1344-1415`）、组件事件（input/textarea Enter、select、form submit、drag、forcegraph node-click、canvas host.send）、upload 的独立 multipart POST（`server.py:297-347`）。推送不在 `@on` 里，它是请求回合之外的写：`ctx.devices()` 广播（`application.py:578`）、`device.emit/go`、timer/线程里写、流式聊天；`connect/location/disconnect` 是服务端引发的事件（`protocol.py:59`），入站校验拒绝客户端伪造。

所以能不能静态化的判据不是 `@on` 名单，而是：有没有回合之外的推送或流式、有没有连接态、有没有认证、有没有闭包落点。不满足就走动态或混合。

混合与动态保留 WS 上行：WS 已经在，POST 多余。静态模式的上行挂在服务端路径 `/_reflux/uplink/<path>[?query]`（`UPLINK_PATH`，`reflux/protocol.py`）：只收 POST，请求体是上行 `Outflow` `{dest, id?, data}`（`ingest.check_uplink` 校验，多一键拒收）；响应是动作列表帧（多帧按顺序摊平成一条动作列表，空为 `[]`，客户端空响应不 push）。服务端每请求造一次性 `StaticDevice`（`reflux/snapshots.py`），按请求的 path/query/headers 构造事实（`ctx.path`/`ctx.query`/`ctx.headers`/`ctx.cookies()`），匿名（无 user/session），走注册表 `dispatch`，收集设备发出的帧作为响应。保留前缀（`reflux:`）和 `auth=True` 的落点拒收（400/403），未注册落点 404，handler 超时 504；响应返回后设备 `closed=True`，之后再写抛 `RuntimeError`（没有通道可送）。静态模式的硬限制与启动校验：`App(mode="static")` 的 `_validate_static()` 拒绝认证（`tokens`/`auth`/`_auth_enabled`）、`auth=True` 的落点、声明 `auth` 的路由、没写 `pure=True` 的路由；静态模式下 WS 通道 `/ws` 回 404；闭包落点无法在启动时枚举，所以在物化时检查——结构帧里出现未注册的非保留 `sink.dest` 就拒绝缓存该路由（`static mode needs named landings`）。帧入口与上行都在 `server.py` 的 `serve` 里先于静态挂载处理；静态挂载本身仍只接 GET/HEAD。

## 七、存储接口与 CDN

两条正交的接口，不是一个通用 KV：

```
BlobStore（不可变、内容寻址）：put_if_absent(hash, bytes)、get(hash)
RouteIndex（可变映射）：lookup(route, values, query)、put(route, values, query, hash)、batch(entries)、entries()、delete(route, values, query)、delete_route(route)
```

实现：本地目录 + 内存表快照（默认）；共享存储（S3/R2）用于多实例；内存实现用于测试。CDN 只以回源（origin-pull）模式部署，并且必须与 S3 或本地 blob 存储一起用：源站只写 blob 存储，CDN 边缘缺失时回源拉取；不做推送/预热，也不在查表路径检查 blob 是否存在（索引条目就是权威记录，缺失由实际下载回答 404），详见 ADR 0013。内容寻址让写入、重试都幂等，不需要 purge。落地的是 `LocalBlobStore`（默认目录 `.reflux-cache/`，`App(cache_dir=...)` 可指定；文件后缀跟随 `cache_codec`，默认 `.acc`）与 `MemoryRouteIndex`（每路由按参数值逐级嵌套字典，LRU 封顶 4096）；`entries()` 给审计用。缓存编码默认是 `acc` 二进制（`App(cache_codec="json")` 可选回 JSON；后缀 `.acc`/`.json` 与 Content-Type `application/octet-stream`/`application/json` 随 codec 变化，审计解码与 hello 哈希对齐同用该 codec）。S3 与 CDN 以扩展形态落地在 `extensions/s3_cache`（`extensions.load(app, roots=["extensions"], enabled=["s3_cache"], settings={"extension": {"s3_cache": {...}}})`；需 `pip install reflux[s3]`）：`blobs` 换成 `S3BlobStore`，对象键 `<prefix><digest><ext>`（put 带与 codec 匹配的 `Content-Type` 与 immutable `Cache-Control`，`get` 走 S3；写侧 `put_if_absent` 可去重）；`bucket`/`cdn_base` 必填，`prefix`（S3 键前缀）/`cdn_prefix`（CDN URL 路径前缀）/`region`/`endpoint_url`/`path_style` 可选；`SnapshotCache.set_cdn(cdn_base, cdn_prefix)` 后 `blob_url(digest)` 返回 `<cdn_base>/<cdn_prefix><hash><ext>`，帧入口 302 直接指向 CDN，浏览器从 CDN 读块（CORS 归部署方配置），应用服务器不在 blob 读路径上。显式失效：`app.snapshots.delete(path, query?)` 删一条路由键（query 只在路由声明了 query 键策略时参与键：`pure={"query": [...]}` 只按声明名匹配，`pure={"query": True}` 匹配整串 query）、`delete_route(pattern)` 删整个路由模式的所有参数键并清审计状态（被 `disable_after` 停用的路由重新启用）、`clear()` 清空索引；只动可变索引，不可变块保留（CDN 仍可能缓存旧 302 最多 30s，新内容产生新哈希，不需要 purge）。多实例共享桶与 CDN，索引是每实例内存，失效只作用于本实例（要逐实例调用或换共享 `RouteIndex`）。

生命周期：启动时不要清空 `/cache` 目录（CDN 还引用旧块，回源删掉会 404）；只重建 `RouteIndex`。块长留、按 TTL 淘汰；唯一可变的是索引。路由索引的查询响应可以缓存在 CDN，但要短 TTL 或带版本指针，因为它是唯一会变的。多实例要么 `/cache` 放共享存储，要么 CDN 回源按哈希可寻址，不能落到没有该块的实例。CDN 缓存头已按前缀分级：`/cache/<hash>.acc` 是 `public, max-age=31536000, immutable`；帧入口的 302 是 `public, max-age=30` 并带 `X-Reflux-Hash`；`server.py` 的 `prepare` 只在响应未自定 `Cache-Control` 时补 `no-cache`。

下行入口要分清两种 GET：浏览器深链的文档 GET（无扩展名路径回 `index.html`，`server.py:250-255`）和取结构帧的帧 GET。同一个 URL 不能既回 HTML 又回 JSON：定一个帧入口（独立前缀，或 `Accept: application/json` 协商 + `Vary: Accept`），文档写清。落地：帧入口独立成 `/_reflux/frame/<path>[?query]`（`FRAME_PATH`），302 到 `/cache/<hash>.acc`（`CACHE_PATH`；`cache_codec="json"` 时为 `.json`）；页内导航入口 `/_reflux/page/<path>[?query]`（`PAGE_PATH`）302 到页面半段的内容寻址块 `/cache/<pagehash>.acc?structure=<fullhash>`（去掉根 `create(shell)` 的页面半段也按自身 sha256 存为不可变 blob，302 带完整结构哈希 `X-Reflux-Hash` 与页面半段哈希 `X-Reflux-Page-Hash`）；`/_reflux/boot` 的 `snapshot` 项给出 `entry`、`mode`（hybrid 另给 `page`，static 另给 `uplink`）。非参数路由可枚举、参数路由靠访问变热；预热/推送 CDN 不在方案内，CDN 一律回源（ADR 0013）。

## 八、审计：发现不变量破坏

@pure 是作者声明，Python 侧不能静态证明。三层检查，比较单位都是结构帧字节的哈希（同一物化管线、同一个键）：

1. 出生检查：新条目物化后立即重绘一次比哈希。成本是新条目多一次渲染，只在新物化时发生；抓时钟、随机、即时抖动。
2. 周期审计（后台、与流量无关）：每条条目记 `last_audited/next_audit`；后台任务按「最久未审计」取条目，下次时间 = now + T·rand()（抖动，避免多实例同拍）。参数路由条目多，预算按路由模式分配：每模式每窗口挑几个 key，优先最老条目。执行带超时与并发上限，与正常 miss 共用单飞。
3. 命中采样（可选，`mod` 的语义）：每 N 次命中至多把该 key 排进审计队列一次（per-key 最短间隔去抖），仍后台执行，不拖请求延迟。它让热路由更早暴露，但不作唯一种子：冷路由永远到不了第 N 次、多实例计数各自独立、重启清零。

落地的实现：出生检查在 `SnapshotCache._build`（重画一次比 `frame_bytes`，不一致记 `snapshot birth check` 并 `mismatches += 1`，首帧仍存）。后台审计 `SnapshotCache.audit_due()` 按每个键的自适应到期时间选条目（`audit_interval_for(key) = audit_interval × factor`；因子初始 1.0，成功 ×2、失败 ÷2，边界 1/1024..1024；新物化条目 `_wake_audit` 唤醒循环），服务在 `server.py` 的 `_boot` 调 `snapshots.begin()` 起 `_audit_loop`，`_halt` 调 `end()` 取消并清掉在飞的审计任务；比对在后台任务里跑，不阻塞当前请求，命中请求仍返回缓存哈希。`audit_once(budget)` 保留为强制审计（测试/运维，按 `_audited` 最久未审计取条目）。`mod` 在 `resolve` 命中时按 key 计数，`hits % mod == 0` 排后台 `_audit_key`（per-key 不并发，不拖请求延迟）。不一致时只告警不改缓存：旧 blob 保留、条目继续服务，`mismatches += 1`，同路由按 `warn_interval`（默认 60s）限频记一行 `snapshot audit: {"event": "snapshot.audit.mismatch", "route", "path", "key": [values, query], "old", "new", "diff": ...}`（`diff` 是首个不同节点的 JSON-pointer 路径，来自 `_first_difference`）；同路由累计 `disable_after`（默认 3，`App(audit_disable_after=...)`）次后把路由加入 `disabled`，之后 `resolve` 返回 None（hybrid 退回 live，static 帧入口 404 并记日志），已落盘块不删。`warn_interval` 与 `disable_after` 可在 `app.snapshots` 上调整；后台日志分析应用读 `snapshot audit:` 行通知开发者。

实现坑：审计真跑 handler。今天信号订阅没有 detach（`signals.py` 的 `_observers` 在设备离开时不清，`_forget` 只删表，`application.py:1686-1688`），页面把 per-draw 的 computed/effect 挂到模块级信号上，每次物化/审计都会多留观察者。物化/审计要有独立 scope 画完 detach 订阅，或 @pure 条件里写死信号只 per-draw、只经槽。

## 九、对照今天的代码

- 帧格式现成：结构帧与种子帧就是 `wire.draw` 的动作列表；示例实测两帧（第四节）；渲染器认动作列表，`ingest.check_frame` 可复用。
- 会员价案例已验证：同一页面匿名 / ada / bob 三次绘制，结构帧逐字节相同（1195 字节，`sha256=418990894a4d53b6…`），种子帧只有价格不同（`¥99.00` / `¥79.00` / `¥89.00`）；视图登记在 `app.views["goods.price"]`，`Slot.set` 可复用该视图。
- 路由现成：`Routes.match`、`Match.params`、逐段解码（`routes.py:69-76`、`:148-165`、`:301`）；`@app.page(..., pure=True)` 的 meta 已经在（`routes.py:182`、`application.py:1052-1082`）。落地：`reflux/snapshots.py` 的 `pure_policy`、`MemoryRouteIndex`（按参数值嵌套的字典、LRU 封顶）。
- 物化零件现成：`FakeDevice`（`tests/fakes.py:36`）+ `app._draw`（`application.py:1292`）+ `device.frames`；注意 `_draw` 是 async，`request_draw` 在无 writer 时返回协程（`application.py:1276-1290`）。落地：`_draw` 拆出 `_compose`，快照用匿名 `_SnapshotDevice` 走同一组合路径。
- 出站闸门现成：`Device.send` 的 `ingest.check_frame`（`application.py:343-366`）；落地：`_SnapshotDevice.send` 同样过这道门，结构帧再单独校验一次。
- 服务端要新写：帧入口（文档 GET 与帧 GET 分开，`server.py:250-255`）、`/cache` 前缀缓存头（今天全局 `no-cache`，`server.py:202-206`）、静态模式 POST 路由（今天静态路径只收 GET/HEAD，`server.py:231-233`；`_route` 的 `Request` 已有 method/body/headers/peer/user，`server.py:265-285`）。落地：前两项已做（`FRAME_PATH`/`CACHE_PATH`、`prepare` 只补缺省头），静态 POST 未做。
- 客户端要新写：`window.fluxenTransport` 的三个适配器（钩子现成，`../fluxen/crates/ui_leptos/src/hook.rs`；选择逻辑 `../fluxen/crates/ui_leptos/src/lib.rs:555-563`）。落地：hybrid 适配器在 `www/static/reflux.js` 的 `snapshotTransport`；同源点击（含相对 href，按 `document.baseURI` 解析）在 `start(ui)` 拦截后走 `snapshotTransport.navigate`：先 fetch `/_reflux/page/...` 把页面半段 push 到现有壳上（不重建 shell、不整页刷新），再把页面半段哈希随 `reflux:nav` 送给服务端——服务端对静态纯页面直接跳过实时绘制，动态页只补种子帧；取不到缓存回落实时绘制。钩子传输模式下 fluxen 不调用 `hooks.open`，hello 由适配器在 WS open 时经 `ui.send` 发出（见第二节）。
- 认证：`@app.on(name, auth=True)` 的门在注册表里（`application.py:1114-1136`）；静态模式禁认证页。
- 闭包落点对不上静态：名字含具体路径、表在设备上（`application.py:1344-1415`，实测 sink dest 为 `/goods/1.<lambda>`）；静态只允许命名落点，混合由 live 重画登记。
- 壳：`default_shell` 是纯的（一个 `frame` 带 `routes` 源，`application.py:772`）；自定义壳的**树形**必须对所有用户一致（不能按 `ctx.user` 换分支），用户相关内容只能做成槽/种子写——壳绘制期缓冲的槽写由 `_compose` 分离到结构帧之后的 seed 帧，不进缓存。
- 信号种子帧在结构帧之前，壳的缓冲槽写在结构帧之后（都是 seed 帧，不进缓存）；缓存只取含 `set routes` 的结构帧。
- 不确定：审计对模块级信号的清理是否必须做独立 dispose；帧入口的 URL 形态与具体 CDN 的 `Vary` 行为。hello 版本对齐后的顺序已由 `tools/gate_snapshot.py` 验证（缓存结构先 push，种子经 WS 到，socket 上没有结构帧）。

## 十、落地分刀

第一刀（不碰上行，先让混合跑；已落地 2026-12-18）：`pure` 路由声明 + 物化管线（匿名 FakeDevice、`_draw`、结构帧提取、ingest 校验）+ 本地 `BlobStore`/内存 `RouteIndex` + 帧 GET 入口与 `/cache` 缓存头 + 客户端 transport 的 hybrid 适配（含 hello 版本对齐）+ 出生检查。这一刀拿到 CDN 优化与首屏收益，WS 上行不变。

第二刀（静态，已落地 2026-12-18）：`App(mode="static")` 与 `_validate_static()` 约束校验（拒认证、拒 `auth=True` 落点与声明 `auth` 的路由、要求路由声明 `pure=True`；静态模式下 WS 通道 `/ws` 回 404）；`/_reflux/uplink/<path>[?query]` 的 POST 端点（一次性 `StaticDevice` 带请求 headers/path/query，响应合并动作列表，保留前缀/未注册落点/超时/响应后写均有拒绝）；`reflux.js` 的 `staticTransport`（fetch 结构帧 + POST 上行，不装 SPA 导航监听）；物化时检查闭包落点；审计（出生检查、`audit_once`、`mod` 命中采样、`audit_disable_after` 停用、`begin/end` 生命周期）。测试与门覆盖见 `docs/PLAN.md`。

推迟/不做：SSTable 与多层索引合并（表条目到内存/性能够不上再说）；边缘函数执行 `@app.on`；持久依赖图与增量冒泡；每用户私有缓存；自动依赖追踪式失效与 CDN purge（显式失效接口已有，见第七节）；SSR/hydration。

片段级缓存（2026-12-19，ADR 0012，已落地）：`@app.island(pure=True)` 把纯 island 变成独立内容寻址片段——页面结构只放槽占位 `__fragments__.<name>.<hash>`，片段物化为单操作帧 `[set(slot, node)]`，身份 = island 名 + canonical props；`/_reflux/manifest/<path>` 下发片段清单，`/_reflux/fragment/<name>/<hash>` 302 到片段块；页面哈希不随片段内容变化，`delete_fragment` 独立失效，片段进入同一套出生检查/后台审计/自适应因子（细节见 `docs/adr/0012-fragment-level-cache.md` 与 `docs/DESIGN.md`）。
