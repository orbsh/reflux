# 0008 — 扩展机制住在 reflux：注册表、dispatch、日志、配置分辨率

Status: **Proposed**（2026-12-11），未落地。机制当前在 `~/world/reSKILL/src/reskill/core/ext/`（`hooks.py` 387 行、`manifest.py` 83、`loader.py` 223、`api.py` 147，从 SkillForge 复制），本决定把它搬到 reflux；扩展点的名字与契约仍由各宿主自己声明，reSKILL 只留扩展点与实现。

## 1. 背景

reflux 已经有接缝：`login`、`login.request`、`shell`、`inspect`、`startup`、`shutdown`。它们背后是一条单槽表——`App._seam` 直接 `self._hooks[name] = (handler, event)`，第二个注册者静默覆盖第一个（`reflux/application.py:1077`）。"只允许一个 shell、一个 login"的检查不在 reflux 里，在 reSKILL 的 `Contributions.apply` 里事后做。

填这些接缝的机制却住在产品层：注册表、manifest、白名单加载器、失败回滚、配置合并。于是每加一个 reflux 表面（一个 region、一条新接缝），reSKILL 就要配一个 dataclass 加一行 `apply`——`Page`、`Island`、`Region`、`Uplink`、`Shell`、`AuthGate` 全是 reSKILL 对 reflux 声明的二次描述，只因为 reflux 的注册 API 需要一个已经存在的 app，而扩展在 `create_app()` 之前加载。

结果是同一个机制存在两份：`core/ext/`（通用底座，SkillForge 退役期的临时形态）与 `ext/`（宿主桥）。接缝的所有者是 reflux，填接缝的机制在上一层。

## 2. 决定

### 2.1 机制是注册表加 dispatch，不携带任何名字

reflux 只提供 `hook(name, fn, *, priority, exclusive, log_fields, log_result)` 与 `dispatch(name, event)`。名字是任意字符串，事件是任意对象；机制不校验名字是否存在，不定义事件类型，不维护名字清单（reSKILL 删掉 `PROVIDER_HOOKS` 的那次裁决照搬到 reflux：没有核心拥有的名字表）。

扩展点是宿主自己的事。reflux 的：`shell`、`login`、`login.request`、`inspect`；reSKILL 的：`skill.catalog`、`skill.filter`、`rbac.source`。两边的名字活在各自主体的代码里。

### 2.2 现有接缝成为注册表的第一个用户

`app.hooks.login()` / `login_request()` / `shell()` 保留属性写法（自动补全优于字符串参数），背后走注册表并标 `exclusive=True`；重复注册在注册那一刻报错，取代 `Contributions.apply` 里的事后检查。`inspect` 保持"一个路径一个处理器"。

### 2.3 dispatch 的语义原样搬过去

- handler 必须 `async def`，注册时校验，不留同步兼容路径；
- 按 `priority` 升序，同优先级按加载顺序，串行 `await`；
- 普通 hook 里抛异常：记 ERROR 后跳过，继续下一个（一个扩展不能弄坏整轮）；
- veto hook 抛 `HookRejected(code, message)`：立即中断，把拒绝交给调用方；
- `exclusive` 由第一次注册声明，之后任何注册（排他也好、普通也好）都失败；
- 线程桥只有一处 `dispatch_blocking(name, event, timeout)`：首次异步 dispatch 捕获宿主 loop、在 loop 线程里调用直接拒绝、超时。禁止各调用点自己写 `run_coroutine_threadsafe`。

### 2.4 注册表挂在 app 实例上

不是模块全局。`App` 持有表，扩展在 app 构造之后、开始服务之前注册。这条取代 reSKILL 的 `snapshot_hooks` / `restore_hooks` / `reset_hooks` 三件套——全局表才需要它们；实例表里，注册失败的回滚就是丢弃这次构造期的局部状态，测试天然隔离。

代价是顺序契约从隐式变显式：凡是必须在 app 构造前生效的注册（skill 格式登记、配置加载）要单列成"构造前阶段"，不能再靠"loader 先跑"这件事顺带成立。

### 2.5 日志机制在 reflux

宿主记录每一次扩展点完成，不把观测性做成 hook：扩展加载前无法记录、dispatch 里再 dispatch 会递归、日志扩展本身能静默关掉观测性。

- 每个点一条：点名字、扩展名、handler `__qualname__`、duration_ms；
- 一个点多个 handler 时逐条记录，另加一条总计；
- loader 每个扩展一条 `load_ms`，另加一条总计；
- 失败按 warning/error 记同一组名字与耗时；
- 扩展只能通过 `log_fields` / `log_result` 声明额外字段与返回值，宿主截断长值。

输出走 stdlib `logging`：固定的事件名（`ext.loaded`、`ext.dispatch`、`ext.dispatch.failed` 等）加 `extra` 字典。不引 structlog——reflux 今天是零日志，加一整套日志库是它自己不该背的依赖；要 structlog 的部署用标准 logging 集成接上去。

### 2.6 配置分辨率在 reflux，配置的语法与位置留在 app

合并顺序：manifest 的 `[setting]`（`ext.toml`，stdlib `tomllib`）→ 扩展自己的配置 → 主配置的 `[extension.<name>]` → `api.config(Model)` 用 pydantic 校验并返回模型实例（pydantic 已经是 reflux 的依赖）。

reflux 不接管文件格式：KDL、TOML、YAML 是应用的约定。loader 收 `roots`、`enabled`、`settings` 参数，扩展自己的配置文件由一个宿主提供的读取函数解析成 dict，reflux 不知道它是什么语法，也不去发现全局配置文件。旧写法 `[extensions.config.<name>]` 不随迁——那是 SkillForge 的遗留，由 reSKILL 自己决定留不留。

### 2.7 loader 在 reflux

- 白名单顺序即加载顺序，不做目录发现；
- 按包导入（`spec_from_file_location` 带 `submodule_search_locations`），扩展内部可 `from .page import ...`，不同扩展的同名模块互不覆盖；
- namespace 独占，重复在加载时报错；
- `register()` 抛异常时整体回滚该扩展已注册的 hook 与事件，`sys.modules` 一并清掉；
- `strict=True` 时启动中止，默认隔离（记 ERROR 跳过）；
- 每条 load_ms 进日志。

## 3. 不下沉的东西

- 扩展点的名字与事件族。`SessionEvent` / `ContextEvent` / `TurnEvent` 是 agent 的字段组合，留在 reSKILL，从 `hooks.py` 里拆出去跟注册表分开。
- skill / tools / memory / user 契约：LLM 工具循环不是渲染层的事。
- `skill_format` 注册表：它是 provider 槽（`detect` + `load`，格式互斥），不是 hook，属于应用。
- 具体扩展与它们的实现。
- `bus.py` 与 `api.on`：reSKILL 里 `dispatch_event` 没有任何调用方（唯一引用是 `__init__` 的再导出），客户端请求在 reflux 里已经是 uplink。没有派发方的机制搬进框架，只是把死代码固化。

## 4. reSKILL 不整体做成一个扩展

可以做，但做出来是个坏形状，理由三条：

1. **扩展点是可替换单位的集合，不是"功能清单"。** `skills` 与 `skills_tree` 互斥选一、`skill_rbac` 的策略与 `rbac_sql` 的数据源分居两个扩展、`layout` 独占 shell、`auth` 独占 login。收成一个扩展，这些接缝就只剩一个注册者，替换退化成"替换整个产品"，而"项目同名扩展覆盖内置"这条也没了。ADR-0005（功能即扩展，core 只装配）会被反向。
2. **加载清单本身不是扩展。** 谁决定加载哪些扩展、以什么顺序，是入口的职责；把它塞进被加载的对象里，等于让一个扩展拥有 app。
3. **agent 运行时是被扩展 import 的库，不是扩展点。** LLM 循环、技能执行、turn 生命周期没有第二个注册者的位置。

可以做的收敛是另一件：reSKILL 从"宿主"退成"发行包"——一个 wheel 里放 runtime 库、内置扩展集、一份加载清单和 CLI，入口只剩 `create_app()` + 清单 + serve。宿主代码归零，扩展的数量与边界不变。

## 5. 代价与风险

- `api = 1` 从 reSKILL 的内部常量变成 reflux 的公开契约，会约束 reflux 自己的演进。ADR 里要写明它是 Python SDK 的便利（加载器导入的就是 Python 包），不是协议能力；其他语言的 SDK 不适用。
- reflux 目前零日志、没有配置文件的概念，这两处都是新增面。守住三条：stdlib、零新依赖、参数注入。否则框架会慢慢拖进 structlog / pydantic-settings。
- 顺序契约要显式化（见 2.4），reSKILL 的 skill 格式登记要挪到构造前阶段。
- 迁移面：reflux 约 600–700 行加测试；reSKILL 删 `core/ext` 的通用部分与 `ext/` 的声明层（约 700–900 行），十个内置扩展的注册调用按新 API 过一遍，`ReskillAPI` 只留 `skill_format` 与 agent 契约。

## 6. 落地顺序

1. reflux：注册表 + dispatch + 日志 + 测试。把 reflux 自己的三个接缝改用注册表，行为不变（`shell` / `login` 的重复注册从静默覆盖变成报错）。
2. reflux：manifest + loader + `api.config(Model)` + 测试。
3. reSKILL：删 `ext/contributions.py` 的声明层，扩展拿活的 app 注册；`ReskillAPI` 收窄。
4. reSKILL：删 `core/ext` 通用部分，配置改成"解析成 dict 交给 loader"；事件族与 `skills`/`tools`/`memory` 契约搬进 `reskill/ext`。
5. 文档：reSKILL ADR-0005 / 0007 重切（机制换层，裁决不变）；`DESIGN.md` 的分层表从三行改两行。