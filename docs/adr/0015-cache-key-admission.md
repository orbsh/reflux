# 0015 — 缓存键准入：query 声明为键契约，未准入的键不物化

Status: **Accepted**（2026-12-22）：第 1 项（声明式 query 键契约）已落地；第 2–6 项（未准入不物化、物化预算、失败键负缓存、`birth_check` 开关、共享 `RouteIndex`）尚未落地。

## 背景

hybrid/static 模式下，可变地址只做 `302` 查表，内容字节按内容摘要落在不可变 blob 上（ADR 0013）。查表的键是「路由模式 + 路径参数 + 声明的 query」；`@pure` 声明同一公开键下的结构帧跨请求、跨用户、跨实例不变，query 是否进键由 `pure={"query": True}` 一个 bool 整体开关（`reflux/snapshots.py:71-109`，`query_key` 在 `:112-114`）。

键空间因此完全由请求输入决定：路径参数的任意值、query 的任意组合都是合法新键；索引只有 `MemoryRouteIndex(max_entries=4096)` 的 LRU 封顶（`reflux/snapshots.py:285-340`）。LRU 管的是内存，不管每个冷键的代价：一次物化要跑两遍页面 handler（物化 + 出生检查，`SnapshotCache._build` 在 `reflux/snapshots.py:819-845`）、写一个 blob，并在索引里占一条目。缺的是**键准入**：框架既不拒绝契约外的键，也不限制新键的创建速率。

## 事实

- 触发案例（2026-12-22，taihe 商城 www.tayhosafety.com，PHP 站——它不是 reflux 应用，但暴露的形态正是 hybrid 列表页会遇到的那一种）：15:27–15:47 二十分钟内 16,814 个唯一请求来自 16,423 个 IP，每 IP 1–3 次，127 个轮换的正常浏览器 UA，全部是 GET /list/*，1,040 个基础路径、7,678 个不同 URL（如 `/list/428,15022,15640?ev=…&hl=…&page=2`），每响应 525 KB，约 800 req/min、平均 6.5–7.5 MB/s。客户端不执行 JS，只发 HTTP GET。
- 同样规格的列表页在 reflux 里要随筛选参数变化服务，路由必须 `pure={"query": True}`，7,678 个 query 组合就是 7,678 个键。7,678 已经大于索引的 4096 上限（`reflux/snapshots.py:292`）：每个冷键物化跑两遍 handler、写一个 blob（`s3_cache` 下一次 PUT）；LRU 挤掉以后再来请求还得重新物化。淘汰只删索引条目，blob 留在存储里不删（`docs/DESIGN.md` 快照缓存「失效与 CDN 读取」）。
- 设计文档已把表封顶写成安全项（`docs/ideas/static-materializer.md:115`：「表的大小由参数基数决定，必须封顶……这是安全项，不是优化」），但它只保护内存；物化 CPU 与对象存储写入没有对应的准入门。
- `docs/DESIGN.md:483` 已裁定「恶意连接不是业务层的事：TLS、限流、IP 信誉在网关与边缘」。所以本 ADR 不往框架里加限流，只补「键来自请求输入时要怎么接」这条 reflux 层的缝。
- hybrid 下非 JS 客户端 GET /list/… 拿到的是 2 KB 的 `www/index.html` 外壳，正文在 `/_reflux/frame/<path>` → `302` → blob 的路径上（`www/index.html` 2050 B）。这是既有的收益，不在本 ADR 范围。真实站点上结构帧的大小与 CDN 命中率还没有实测（示例里的结构帧只有 763 B acc / 1,195 B json，`docs/ideas/static-materializer.md:109`）。
- 设计已允许 CDN 对 302 查表响应做短 TTL 缓存（`docs/ideas/static-materializer.md:154`、ADR 0013）。

## 决定

原则：**缓存键是页面声明出来的有界集合；未获准入的键不花源站的钱。**

1. **query 从 bool 升级为键契约。**
   `pure={"query": [...]}` 列出参与缓存键的参数名。键只按声明名取请求里的值（名字排序、重复键保留值顺序、解码口径与今天的 `query_key` 一致）；未声明的参数不进键。`pure=True` / `query` 缺省仍是「query 不进键」；`pure={"query": True}` 保留旧语义（整串 query 进键），文档标为不推荐，供存量页面过渡，新页面一律用名字列表。页面读了自己没声明的 query 属于作者违约：框架只按声明取键，不猜页面读了什么。（落地形态：名字必须是非空字符串且不可重复，否则启动校验报错并带路由名；空列表等同 `False`；策略里存排序后的元组；`query_key(query, names=…)` 收口过滤，`SnapshotCache._key` 与 `delete` 共用。）
2. **未准入的键不物化。**
   路径参数不匹配路由、或声明的 query 取值不满足路由给出的校验（可选：长度、字符集、正则）时，`/_reflux/frame/...`、`/_reflux/page/...`、`/_reflux/manifest/...` 直接答 404：不跑 handler、不写索引、不写 blob。
3. **物化预算：新键的创建要被限速。**
   每个 `pure` 路由有键预算（一个窗口内允许新增的键数）：路由上可用 `pure={"query": [...], "budget": {"keys": N, "window": "1h"}}` 声明，`App(key_budget=…)` 给应用级默认。超出预算的帧/页面/manifest 请求答 `429`（带 `Retry-After`），不进索引、不写 blob、不记负缓存；hybrid 的 WS 实时绘制不受影响（它本来就不经缓存）。预算按实例内存计数，多实例或重启各自重置——这是已知缺陷，见下。
4. **失败键短 TTL 负缓存。**
   今天 handler 抛异常或没画出东西不写条目，所以同一个坏键每次请求都要重跑 handler；在内存里记短 TTL 的否定条目，重复请求快速失败，不再进物化路径。
5. **出生检查默认保留，但可按路由关闭。**
   `SnapshotCache(birth_check=True)`（`reflux/snapshots.py:560`）默认让每个冷键多跑一遍 handler；键预算先把放大压在有界范围，同时允许路由用 `pure={..., "birth_check": False}` 关掉，把确定性交给后台审计；`App(...)` 也给默认值。默认仍为开——不能因为一次攻击把 `@pure` 的兜底撤掉。
6. **索引保持每实例内存；共享 `RouteIndex` 是后续落地项，不在本刀。**
   多实例共享桶/CDN 时每个实例对同一冷键各物化一次（`docs/DESIGN.md`「失效与 CDN 读取」已记），预算也跟着乘实例数。本 ADR 把准入口放在 `RouteIndex`/`SnapshotCache` 这一层，之后换共享实现时准入与预算跟着共享。

## 否决的替代方案

- **把 LRU 上限调大或换成持久化索引。** 调大只让更多键活着、少抖动，不阻止攻击者继续造键：每个新键仍要两次 handler 渲染和一次 blob 写，索引越大装下的垃圾 blob 越多。LRU 是内存安全项，不能当准入门用。
- **在 reflux 里按 IP/UA 限流或封禁。** `docs/DESIGN.md:483` 的裁决在先：限流与 IP 信誉在网关和边缘。框架在 CDN/代理后面拿不到可信源地址，连接也不等于用户（一个用户多台设备）；对本次攻击 1 个 IP 只来 1–3 次，按 IP 限流本来也拦不住。在框架里加这张表既在错误的层，又会被换 IP 绕过。
- **给 hybrid/static 加非 JS 的全文路径（照顾爬虫或 SEO）。** 这次攻击能被 hybrid 挡住，正是因为正文不在 HTML 里、必须经过 JS runtime 与 WS；非 JS 通道会重新打开同一个口子。要让搜索引擎收录应走 static 模式，或独立、带反向 DNS 校验的 prerender 入口，不混进 hybrid 的帧缓存入口。
- **把 302 查表下沉到 nginx / OpenResty shared dict。** 302 查表不是这个场景的瓶颈：一次路由匹配加一次字典查找加一个空 body 的 302，800 req/min 对任何一个 Python 事件循环都是噪声；源站真正的成本是冷键物化与 blob 写。下沉还要把可变索引复制一份到网关（静态 `map` 要 reload，Lua shared dict 要在 miss 时回源填充、失效要走第二条路），与「索引是权威、失效要逐实例」的约束（ADR 0013）相冲突。真想吸收热点 302，CDN 对 `public, max-age=30` 的 302 做短缓存就够了（ADR 0013 与 `static-materializer.md:154` 已允许），不需要复刻表。
- **只加 blob GC。** 删旧 blob 受 30 秒 302 TTL 与 CDN 回源引用的约束，而且不减少物化与写入次数；先限准入才是根，GC 是准入不做时的补丁。

## 代价与已知缺陷

- `pure={"query": True}` 的旧语义保留，存量页面仍有无限键面；框架无法在启动期判断一个 bool query 是否被滥用，只能靠文档与代码审查迁移到声明式列表。
- 预算按实例内存计数：多实例、重启都不共享，攻击者打 N 个副本就把预算乘 N；真正的全局上界要等共享 `RouteIndex`。
- 未声明 query 被丢弃意味着页面若偷读了一个没声明的参数，键里没有它而内容却随它变——这是作者违约，后台审计发现不了（同键同 query 重画仍一致）；声明式列表的文档必须写清「读什么就声明什么」。
- 429 会打到真实用户的冷页面：预算是运维要配的数（窗口与键数），配太小误伤，配太大挡不住洪水。
- blob 仍然只增不减：准入把增长封在「已准入键 × 内容变化次数」，不提供回收；若未来加 GC，要遵守 30s 302 TTL + CDN 回源。
- 客户端目前对帧/页面入口的非 2xx 一律当没有缓存回退实时绘制（`www/static/reflux.js:324-355` 的 `loadFrame`/`loadPage`）；落地时 `429` 要区分出来（退避后重试），否则预算超限会被当成「此页无缓存」直接打回实时绘制。

## 不做

- 不在 reflux 内做限流、UA 识别、IP 信誉；不做非 JS 内容通道；不在 nginx 内嵌或复刻路由索引；不做自动 blob GC。

## 谁要跟着改（落地时）

- `reflux/snapshots.py`：`_normalize_pure`/`pure_policy` 接受 `query` 列表、`budget`、`birth_check`；键派生按声明名取 query；`resolve`/`resolve_fragment` 前的准入判断、预算计数、负缓存；`_build` 的出生检查开关；计数（`admitted` / `rejected` / `over_budget`）。
- `reflux/server.py`：`/_reflux/frame/...`、`/_reflux/page/...`、`/_reflux/manifest/...` 把契约拒绝映射 404、预算超限映射 429（带 `Retry-After`），不写缓存。
- `reflux/application.py`：`App(..., key_budget=..., birth_check=...)` 默认值与传参。
- `www/static/reflux.js`：hybrid/static transport 区分 429 与 404（429 不当作「此页无缓存」直接回退，退避重试）。
- 测试：`tests/test_snapshots.py` 与 `tests/test_fragments.py` 加声明式 query 键、未准入不物化（handler `calls` 不增、无 blob）、预算拒绝 429、负缓存、`birth_check=False`；`tools/gate_snapshot.py` 维持通过。
- 文档：`README.md` / `README.zh-CN.md`、`llms.txt` / `llms.zh-CN.md`、`docs/DESIGN.md` 快照缓存节、`docs/ideas/static-materializer.md` 键契约段、本 ADR。

## 相关

- ADR 0012（片段级缓存）、ADR 0013（CDN 回源与索引权威）：同一套索引/blob 规则。
- `docs/DESIGN.md` 快照缓存节（`:528-537`）；`docs/ideas/static-materializer.md:115,154`。
- `docs/DESIGN.md:483`：「恶意连接不是业务层的事」。
- 触发案例数据：2026-12-22 taihe 站点 /list/* 抓取（`~/world/deployment/data/istio-log`）。
