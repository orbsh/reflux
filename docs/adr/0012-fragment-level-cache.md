# 0012 — 片段级缓存入口（fragment-level cache）

Status: **Accepted**（2026-12-19，最小实现落地）：`reflux/islands.py`（`@app.island(pure=...)`、`fragment_draw`、片段身份/槽名、`render_fragment`）、`reflux/snapshots.py`（片段 `SnapshotCache.fragments` 索引、物化/出生检查/审计、`manifest`/`resolve_fragment`/`delete_fragment`）、`reflux/server.py`（`/_reflux/manifest/...`、`/_reflux/fragment/...`）、`www/static/reflux.js`（hybrid/static 的清单与片段加载）、`tests/test_fragments.py` 与 `tools/gate_snapshot.py` 是这一版的机制面。

## 背景

当前快照缓存以**路由键**为单位：一个 `@pure` 路由物化一个完整结构帧（`create(shell)` +
`set routes`），再派生出页面半段（去掉 `create(shell)`，只留 `routes` 操作）。这两份字节都按
内容摘要（128 位，22 字符 base64url）内容寻址；路由索引把地址键（route pattern + 参数值 + 声明过的 query）指向当前哈希；
`/_reflux/frame/<path>` 与 `/_reflux/page/<path>` 是短缓存的 302 入口，目标是 `/cache/<hash>.acc`
或 CDN 前缀。

这适合“整页结构一起变、整页一起缓存”。页面里需要独立变化的部分，现在有两种做法：

1. 走槽（slot / Signal）：变化值不进结构帧，由实时通道或静态上行发种子帧。适合小值、按用户/
   连接变化的数据（价格、在线人数等）。
2. 整页重新物化：一个区域变了，页面结构哈希就变，整页 blob 换新哈希；大页面里多个区域独立更新
   时既浪费（没变的区域也要重新生成/下载）又难以单独失效。

需要一种**片段（fragment / section）级缓存入口**：一个页面里多个各自独立的纯片段，各有自己的
缓存键、内容哈希、缓存块和失效入口；页面结构本身不因为某个片段内容变化而换哈希。片段仍然
要符合“可变地址 → 302 → 不可变内容块”的 CDN 原生规则，不引入新的渲染器解码能力。

**不新增 `@app.fragment` API**：片段直接复用已有的 `@app.island`——`@app.island(pure=...)`
声明它是可缓存的片段，`h.island(...)` 继续作为唯一的放置入口；没有 `@app.fragment` 或
`h.fragment`。

## 决定（Proposed）

1. **片段就是带 `pure` 标记的 island。**
   给现有的 `@app.island` 增加 `pure=` 选项（与页面 `@app.page(..., pure=...)` 同一套语义和
   校验；`pure=True` 或 `{"mod": N}`，island 没有路由 query）。`@app.island()` 的注册表、
   `__reflux_island__` 标记、`(scope, props)` 签名和函数体写法都不变；不新增装饰器/构造器。
   `pure=True` 的 island 同时登记为可缓存片段，其余 island 继续按现行方式在页面绘制期展开。

2. **片段键与内容寻址。**
   片段的缓存键 = `(island 注册名, 规范化后的 props/片段参数)`，不含宿主页面路径；同一
   island 同名同参数被多个页面/多个位置嵌入时共享同一个片段 blob 和哈希。片段物化走匿名
   组合路径、出生检查、按自身字节摘要存 blob；索引放在独立命名空间（如
   `island:<name>`），复用同一套 `BlobStore`、`RouteIndex` 与 codec；删除入口为
   `delete_route("island:<name>")` 或片段级删除。

3. **片段 blob 是一个固定的单操作帧。**
   纯 island 的字节是一帧动作列表：

       [set("<fragment-slot>", <accrete node tree>)]

   槽名由片段身份（island 名 + 规范化 props/参数）确定性地派生（实现为
   `__fragments__.<name>.<digest(canonical JSON of {"island", "props"})>`，保留给框架），不带
   宿主页面的位置。渲染器不需要认识
   “片段”这个新类型：它就是普通的 `set slot` 帧，客户端收到字节后直接 `push` 进现有传输面
   （与页面半段走同一条路）。

   纯 island 的 `IslandScope` 也应以片段身份为命名空间，而不是“页面路径 + 放置 key”：
   这样 `scope.signal(...)` 产生的槽名在结构帧里跨页面稳定，片段 blob 才能真正复用。放置
   `key` 仍用于页面内的实例/覆盖语义，但它不能改变纯片段的结构字节；需要按实例变化的值继续
   放普通页面槽/signal，或通过 props 进入片段键。

4. **页面用 `h.island` 占位，不内联展开纯 island。**
   页面处理器继续写 `h.island(component, key=..., props=...)`。当 `component` 是纯 island 且
   当前是快照模式（hybrid/static）时，它不展开节点树，而是在页面树里放一个普通的槽绑定
   `frame`（`source=<fragment-slot>`，可带 fallback/loading 子树与 `id`），并在当前绘制上下文
   登记一条片段引用。**页面结构帧只包含这个占位和槽名**；片段内容不进入页面结构 blob。页面
   结构哈希因此只随占位/页面自身变化，不随片段内容变化。非纯 island 保持现有内联展开；
   dynamic 模式没有快照缓存，纯 island 可直接展开或按后续决定走同一片段路径。

5. **片段清单随页面入口提供。**
   客户端需要在挂载页面结构后知道要拉哪些片段及其槽名。片段引用的并集在页面物化时确定，存为
   页面缓存条目旁的**片段清单**（`{slot, island name, key, entry}` 列表），由短缓存入口
   `GET /_reflux/manifest/<path>[?query]` 返回（JSON，`public, max-age=30`，和路由索引一样
   是可变指针；空清单返回 `{"fragments": []}`）。清单的不可变形式可按需落在 `/cache/` 下，
   但清单本身是可变查找，不能长期缓存。页面入口/页面半段仍是 302 到不可变 blob；清单是独立
   的小请求，不改变现有帧字节格式。

6. **客户端挂载流程。**
   - 首屏或页内导航拿到页面结构（半段）后，查询该地址的片段清单；
   - 对清单中的每个片段并行 fetch `/_reflux/fragment/<island>/<key>[?query]`，跟随 302 到
     片段块，把字节 `push` 进渲染器（`set <fragment-slot>`）；占位 frame 由槽更新显示片段内容；
   - 页面切换/后退用一个 generation/序列号丢弃过期响应；同一片段引用相同键与槽时只取一次，
     多个页面复用同一个块；
   - 片段拉取失败时保留占位 fallback；不阻塞页面首帧，也不把片段内容重新写回页面结构缓存。

7. **失效、审计与部署。**
   - `SnapshotCache` 提供片段级删除入口（`delete_route("island:<name>")` 或片段级删除），只删
     对应索引指针；不可变片段块保留。
   - 片段条目参与同一套后台审计与 `audit_interval_for` 自适应时间因子；片段的审计不一致不影响
     页面结构索引，只告警/停用片段路由（照现有规则）。
   - hybrid 与 static 都走同一条 HTTP 片段入口；片段内的命名落点在 static 模式下同样要过
     `_validate_static` 的命名落点校验。dynamic 模式没有快照缓存：片段直接按普通节点/槽绘制，
     或按后续决定禁用片段缓存。
   - CDN 仍然只承载不可变哈希块；`/_reflux/manifest/...` 与 `/_reflux/fragment/...` 是短缓存
     入口，可被短 TTL 缓存或透传源站。新内容产生新片段哈希，无需 purge。

## 否决的替代方案

- **新增 `@app.fragment` / `h.fragment` API**：`@island` 已经表达“一块可放置的视图模型”，再
  起一套片段声明与放置词表会让同一概念有两个名字；`@app.island(pure=True)` + `h.island(...)`
  已足够覆盖，且不破坏现有 island 用法。
- **把片段内容直接拼进页面结构 blob**：页面中任一区域变化都会换整页哈希，失去独立失效与
  局部更新，回到现状。
- **为每个片段开独立页面/iframe**：导航与外壳语义被拆坏；iframe 是嵌套文档，不是 reflux
  页面槽，样式/交互/上行落点都不共享。
- **让客户端解码 acc 并把片段节点包装成 `set`**：host 需要维护第二份 acc 解码器，且把渲染器
  的线格式知识搬到宿主 JS；用单操作帧 blob 直接 `push` 可以避免。
- **在 wire 增加 fragment 节点类型**：需要 fluxen profile/渲染器新组件与 SDK 生成同步；本方案
  复用已有的 `frame(source=slot)` + `set slot`，对渲染器零改动。
- **片段作为普通动态槽，值由应用自己缓存**：适合数据值，不是可独立失效的页面结构片段；大块
  HTML/节点树的应用侧缓存会失去 reflux 的结构帧/审计/302 语义。

## 后果与代价

- 页面结构缓存与片段缓存解耦：一个片段变只换片段哈希；页面结构、壳、其他片段都不动。
- 页面入口多一次 manifest 查询；客户端多一个片段加载器与过期响应保护。
- 纯 island 的 `scope` 命名空间必须与片段身份对齐，不能带页面路径/放置位置；否则 blob 无法跨
  页面复用，这是 `@app.island(pure=True)` 的明确约束。
- 片段内的动态槽（Signal/落点）如何取种子、谁来登记落点，是本方案需要进一步确定的边界
  （见开放问题）。
- 需要新增测试/门：片段物化与内容寻址、页面结构哈希不因片段内容变化、manifest 解析与并行
  挂载、片段失效、static 模式重定向/命名落点、客户端切换竞态与 CDN Location。

## 落地实现（2026-12-19）

- 声明与放置：`@app.island(pure=True|{"mod": N})` 把规范化策略放到组件的
  `__reflux_island_pure__`；`h.island(component, key=..., props=...)` 不变。纯页面在
  hybrid/static 模式下放槽占位 `frame(source=Slot(slot))`，并把引用收集到 `_compose` 的
  `device.island_fragments`。
- 片段身份与作用域：`fragment_hash(name, props)` 对 canonical JSON 取内容摘要；
  `IslandScope` 支持显式 `name`，纯 island 使用 `__fragments__.<name>.<hash>` 作为命名空间
  （`scope.signal` 得到 `<fragment-slot>.<field>`），非纯 island 保持
  `__islands__.<page>.<key>` 不变。
- 物化与缓存：每个片段是独立 `MemoryRouteIndex` 命名空间（route `fragment:<name>`，键为
  key hash），blob 为单操作帧 `[set(slot, node)]`，走同一个 `BlobStore` 与 codec，物化时做
  出生检查；页面 `_build` 会先登记 props 并物化全部片段，再写页面索引；`manifest` 按完整结构
  哈希保存清单，清单丢失时可重画页面补回。
- 入口：`GET /_reflux/manifest/<path>[?query]` 返回
  `{"fragments": [{"slot", "island", "key", "entry"}]}` 并带 `public, max-age=30`；
  `GET /_reflux/fragment/<name>/<hash>` 是短缓存 302 到片段内容块（`X-Reflux-Hash`），
  `/cache/<hash>.acc` 仍为 immutable。boot 的 `snapshot` 增加 `manifest` 与 `fragment` 路径。
- 客户端：hybrid/static 两条传输在页面帧落地后并行拉清单与片段并 `push` 片段字节；
  generation 丢弃导航后的迟到响应；失败保留占位，不阻塞页面。
- 动态种子：hybrid 的实时绘制仍会调用纯 island 组件一次（不采用返回的树），以便登记视图并发
  出初始槽写（seed）；页面结构哈希仍只有占位。纯 island 目前拒绝闭包落点（必须用命名 `dest`/
  `Slot`），片段内嵌套的纯 island 目前按普通 island 内联展开。
- 失效与审计：`SnapshotCache.delete_fragment(name, key?)`、`delete_route("fragment:<name>")`
  与 `clear()`；片段索引进入同一套后台审计与自适应时间因子，连续不一致可停用该片段路由。
- 验证：`tests/test_fragments.py` 16 例（声明/物化/页面哈希独立/跨页复用/失效/动态种子/HTTP/
  审计/static）；`tools/gate_snapshot.py` 13 条真 Chromium 覆盖 hybrid 与 static 的片段加载。

## 仍开放的问题

1. 纯 island 的片段键规范化目前用 JSON props 的完整结构；是否允许把放置 key 或额外 params
   纳入片段键、以及同一页面内同名同 props 的多次引用是否需要独立槽（当前共用一个槽）。
2. 片段内包含绑定槽或 `sink` 时的种子/落点归属仍按“hybrid 重画播种、闭包落点拒绝”处理；
   更完整的片段内动态值声明留待后续。
3. `IslandScope` 片段身份化命名空间已落地；页面路径/key 与片段槽的隔离规则可继续收紧。
4. manifest 当前是短 TTL JSON 直返；是否需要 302 到内容寻址元数据块仍待定。
5. 片段加载顺序/并发上限/失败重试策略；静态页里的纯 island 页面是否应继续走实时 `_compose`
   补种子（当前只要页面含片段占位就视为动态页）。
6. 片段嵌套目前只做一层（纯 island 内的纯 island 内联展开）；多层片段依赖图与循环检测未做。

## 相关

`docs/DESIGN.md`「快照缓存」；`docs/ideas/static-materializer.md`；reflux ADR 0007
（island 与 `IslandScope`）；reflux ADR 0008（扩展/点树）；fluxen ADR 0027（`frame` 与槽绑定）；
`docs/PLAN.md` 开放问题。
