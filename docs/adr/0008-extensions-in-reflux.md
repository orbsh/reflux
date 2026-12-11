# 0008 — 扩展机制住在 reflux：注册表、dispatch、日志、配置分辨率

Status: **Proposed**（2026-12-11），**第 1–4 步已落地**（handler 一律 `async def`）：`reflux/hooks.py`（注册表、dispatch、`dispatch_first`、`dispatch_blocking`、`HookRejected`）、`reflux/logs.py`（一份配置、stdout 彩色文本与 structlog JSON 两条通道）、`app.hooks` 从单槽接缝表换成 `Hooks`，三个接缝挂 `reflux.` 前缀并排他；`reflux/extensions.py`（manifest、loader、`ExtensionAPI`、`api.config(Model)`、`required`）与 `tests/test_extensions.py` 26 例一并落地；530 例测试与 `gen_sdk.py --check` 绿。第 3–5 步未落地。机制此前在 `~/world/reSKILL/src/reskill/core/ext/`（`hooks.py` 387 行、`manifest.py` 83、`loader.py` 223、`api.py` 147，从 SkillForge 复制），本决定把它搬到 reflux；扩展点的名字与契约由各宿主自己声明，reSKILL 只留扩展点与实现。

## 1. 背景

reflux 已经有接缝：`login`、`login.request`、`shell`、`inspect`、`startup`、`shutdown`。它们背后是一条单槽表——`App._seam` 直接 `self._hooks[name] = (handler, event)`，第二个注册者静默覆盖第一个（`reflux/application.py:1077`）。"只允许一个 shell、一个 login"的检查不在 reflux 里，在 reSKILL 的 `Contributions.apply` 里事后做。

填这些接缝的机制却住在产品层：注册表、manifest、白名单加载器、失败回滚、配置合并。于是每加一个 reflux 表面（一个 region、一条新接缝），reSKILL 就要配一个 dataclass 加一行 `apply`——`Page`、`Island`、`Region`、`Uplink`、`Shell`、`AuthGate` 全是 reSKILL 对 reflux 声明的二次描述，只因为 reflux 的注册 API 需要一个已经存在的 app，而扩展在 `create_app()` 之前加载。

结果是同一个机制存在两份：`core/ext/`（通用底座，SkillForge 退役期的临时形态）与 `ext/`（宿主桥）。接缝的所有者是 reflux，填接缝的机制在上一层。日志同样如此：reflux 今天零日志，reSKILL 自己接了一遍 structlog，另一个应用再自己接一遍，多应用共用一个部署时格式与字段名必然对不上。

## 2. 决定

### 2.1 机制是注册表加 dispatch，不携带任何名字

reflux 只提供 `hook(name, fn, *, priority, exclusive, log_fields, log_result)` 与 `dispatch(name, event)`。名字是任意字符串，事件是任意对象；机制不校验名字是否存在，不定义事件类型，不维护名字清单（reSKILL 删掉 `PROVIDER_HOOKS` 的那次裁决照搬到 reflux：没有核心拥有的名字表）。

扩展点是宿主自己的事。名字要不要前缀，取决于这张表是谁的：**reflux 的表是共享的**——每个应用的扩展都往同一张表里注册，所以 reflux 自己的点带 `reflux.` 前缀（`reflux.shell`、`reflux.login`、`reflux.login.request`、`reflux.inspect`），别的应用或扩展才不会无意中撞上；**应用拥有自己的进程和自己的表**，名字就是这个进程里的全局，不加前缀（reSKILL 的点是 `skill.catalog`、`skill.filter`、`rbac.source`）。只有当一个应用被当成扩展装进别人的进程时，它的点才挂上自己的前缀——那时它是 `reskill.*`。前缀取代保留名清单：归属靠前缀，不靠校验。

### 2.2 现有接缝成为注册表的第一个用户

`app.hooks.login()` / `login_request()` / `shell()` 保留属性写法（自动补全优于字符串参数），背后走注册表并标 `exclusive=True`；重复注册在注册那一刻报错，取代 `Contributions.apply` 里的事后检查。`inspect` 保持"一个路径一个处理器"。

排他点只有一个实现，所以框架自己读 `app.hook("login")` 直接调用（每次请求都走，没有理由每次都过一遍 dispatch 与它的记录）；非排他的点是"一轮"，宿主 `await dispatch(...)`。两种读法来自点自己声明的形状，不是两套机制。

### 2.3 dispatch 的语义原样搬过去

- handler 必须是 `async def`，注册时校验，不留同步兼容路径。hook 是生命周期点，处理它的时候手里常常是 loop 绑定的东西（`ctx`、设备、contextvar）；普通函数会被 `maybe` 甩到 worker 线程，那里这些对象是别人的，错误也会在别处出现。统一异步 = 一种执行上下文，`app.on` 与页面继续用 `maybe`（普通函数走 worker 线程），hook 不需要那条路；`login_request` 这个接缝因此让解析器本身变成协程（`_surface` / `_open_auth` / `_refuse_gated` 都是 async）；
- 按 `priority` 升序，同优先级按加载顺序，串行 `await`；
- 普通 hook 里抛异常：记 ERROR 后跳过，继续下一个（一个扩展不能弄坏整轮）；
- veto hook 抛 `HookRejected(code, message)`：立即中断，把拒绝交给调用方；
- `exclusive` 由第一次注册声明，之后任何注册（排他也好、普通也好）都失败；
- 线程桥只有一处 `dispatch_blocking(name, event, timeout)`：首次异步 dispatch 捕获宿主 loop、在 loop 线程里调用直接拒绝、超时。禁止各调用点自己写 `run_coroutine_threadsafe`。

### 2.4 注册表挂在 app 实例上

不是模块全局。`App` 持有表，扩展在 app 构造之后、开始服务之前注册。这条取代 reSKILL 的 `snapshot_hooks` / `restore_hooks` / `reset_hooks` 三件套——全局表才需要它们；实例表里，注册失败的回滚就是丢弃这次构造期的局部状态，测试天然隔离。

代价是顺序契约从隐式变显式：凡是必须在 app 构造前生效的注册（skill 格式登记、配置加载）要单列成"构造前阶段"，不能再靠"loader 先跑"这件事顺带成立。

### 2.5 日志在 reflux：一份配置，两条输出

日志的集成麻烦，可配置的面却很小：级别、输出目标、格式。每个应用各定义一遍没有意义，而且多应用共用一个部署时各配一份必然不统一。所以这一层收到 reflux：配置只有一份、属于宿主，应用不参与、不覆盖。

- **两条输出通道，各自可选、各自有级别。** stdout 是彩色文本（ANSI 转义，遵守 `NO_COLOR` 与非 tty）；文件或其它数据后端是 structlog 的 JSON（落路径，或交给一个写入函数，由部署决定往哪写）。
- **一条记录一个形状。** 事件名加字段字典，事件名是固定词表：`app.start`、`app.stop`、`device.connect`、`page.draw`、`uplink.received`、`ext.loaded`、`ext.dispatch`、`ext.dispatch.failed`。文本通道排成一行，JSON 通道交给处理器链；两条通道读同一个事件，不各写一套。
- **扩展点的记录由宿主写。** 每轮一条 INFO：点名字、总耗时，和一个 handler 数组（扩展名、`__qualname__`、各自 duration_ms）；失败另记一条 warning（同一组名字、错误或拒绝码）。每个扩展加载时一条 `load_ms`，另加总计。不做成 hook：扩展加载前无法记录、dispatch 里再 dispatch 会递归、日志扩展能静默关掉观测性。扩展只能用 `log_fields` / `log_result` 声明额外字段与返回值，宿主截断长值。`NO_COLOR` 与是否 tty 在建立通道时读一次——环境是启动事实。
- **入口一次。** `configure(level, console, json, sink)`，或 `configure_from(section)` 吃部署配置里的一个日志段；应用不调用。

structlog 因此成为 reflux 的依赖。它在 3.12 上是零运行时依赖的纯 Python 包，比手写 JSON 格式器划算——处理器链、contextvars、时间与异常格式都在里面，自己写只会写出一个更差的子集。

### 2.6 配置分辨率在 reflux，配置的语法与位置留在 app

合并顺序：manifest 的 `[setting]`（`ext.toml`，stdlib `tomllib`）→ 扩展自己的配置 → 主配置的 `[extension.<name>]` → `api.config(Model)` 用 pydantic 校验并返回模型实例（pydantic 已经是 reflux 的依赖）。

reflux 不接管文件格式：KDL、TOML、YAML 是应用的约定。loader 收 `roots`、`enabled`、`settings` 参数，扩展自己的配置文件由一个宿主提供的读取函数解析成 dict，reflux 不知道它是什么语法，也不去发现全局配置文件。旧写法 `[extensions.config.<name>]` 不随迁——那是 SkillForge 的遗留，由 reSKILL 自己决定留不留。

### 2.7 loader 在 reflux

- 白名单顺序即加载顺序，不做目录发现；
- 按包导入（`spec_from_file_location` 带 `submodule_search_locations`），扩展内部可 `from .page import ...`，不同扩展的同名模块互不覆盖；
- namespace 独占，重复在加载时报错；
- `register()` 抛异常时回滚该扩展注册过的 hook，`sys.modules` 里的模块一并清掉。回滚的边界写清楚：页面、mount 这类不是 hook 的注册不回滚——它们属于 app，半个都没注册上的 app 是要被看见的 bug，不是该被藏起来的状态；
- `strict=True` 时启动中止，默认隔离（记 ERROR 跳过）；
- **必选扩展**另有一档：`required` 名单（或按名字的 strict）。默认隔离对第三方扩展是对的，对产品核心是错的——一个能启动、什么都不服务的进程，比启动失败难查得多；
- 每条 load_ms、每个扩展一条 `ext.loaded`，末尾一条 `ext.loads`（loaded / failed / skipped / 总耗时）；失败一条 `ext.load.failed`（ERROR）。
- `api_factory(**kwargs)` 让应用交出自己那张扩展面：loader 用 `name / namespace / directory / manifest / app / config` 调用它，期望回来一个 `ExtensionAPI`。应用传 `functools.partial(MyAPI, …)`；机制一种形状，面上有什么是应用的事（reSKILL 因此能把页面、uplink、region、shell、login、`skill_format` 装进同一个对象）。

### 2.8 点是一个类，接口就是它的签名

表（§2.1）只认字符串；一张表分不出"这个点该有一个实现"还是"可以有五个"，也分不出"这个名字拼错了"和"还没人注册"。所以表层之上还有一层形状，`reflux/points.py`：

- 一个命名空间是一个 `Group` 子类，一个点是 `Point` 子类：`class Skill(Group): filter: Filter`。点类自己声明 `uniq`（第二个注册即错）、`required`（装载后必须有人）、`mode`（`all` 收集、`first` 首个非 `None` 胜出、`read` 调唯一实现并返回它的答案；`read` 必须同时写 `uniq`，否则类创建就报错）。
- 注册与点火是两种语法：`@app.hooks.skill.filter` 注册，`await app.hooks.skill.filter[ctx, user, names]` 点火。没有"这个参数是 handler 还是 event"的判断。
- handler 的形参就是调用方的实参：`async def filter(ctx, user, names)`。Python 自己检查这次调用。包成 event dataclass 会把真签名藏起来，错参数变成三层之后的 `KeyError`；旧的 `dispatch("skill.filter", ev)` 什么都检查不了。
- 契约在类创建时读一次（`__init_subclass__`），点火不加检查。拼错点名是 `AttributeError`，消息带该节点已声明的名字；对命名空间取下标是 `TypeError`。

**谁声明**：reflux 的 `RefluxHook` 在 `reflux/hooks.py` 里内置（框架不能 import 应用）；应用在自己的文件里声明（reSKILL 是 `reskill/hooks.py` 的 `AppHook`），并通过 `create_app(hooks_cls=AppHook)` 交给 app；扩展自带的点用 `api.hooks.extend("pay", PayHook)` 在装载时挂到同一棵树。同名不同类、或遮蔽应用自己声明的名字，都是错误；同一个类重复声明幂等（loader 可能重跑）。

**不做类级全局树**：`Hook.skill.llm.turn.complete[ev]` 需要"默认 app"这层指针，等于把已经删掉的 `reskill/current.py` 换个名字请回来，并且让同进程两个 app 的测试重新依赖全局状态。实例级 `app.hooks.skill...` 短一个点，隔离照旧。

**接缝的副作用**：`shell`、`login` 注册之后不只是进表——渲染要读 `app.shell`，认证要开那三个动词。这些不再是 `_seam` 里的 `if name == "login"`，而是应用自己装的 watch：`Hooks.on_add("reflux.shell", …)`、`on_add("reflux.login", …)`。表只在某个点拿到第一个 handler 时调用它被指定的回调，仍然不认识名字的语义。

**什么时候检查**：
- `uniq` 在注册期拦截第二个实现（§2.3 的 exclusive 同一条机制，只是声明权从注册方移到派发点）；
- `required` 与 `require(name, by=...)` 在装载完成后由 `check()` 一次性对账。`require` 是**依赖**不是约束——`skill_rbac` 需要 `rbac.source`，但两个都不装的部署也合法，所以要求写在需要它的扩展里，`rbac.source` 自己只标 `uniq`。`build_app` 拿到非空 `check()` 就中止启动："能启动、那一点永远空转"是最难查的故障。
- `audit()` 给字符串派发上保险：引擎按名字派发它不拥有的点（`llm.tools`、`memory.open`），`audit` 比对"派发过的名字"与"树里声明的名字"，漏声明或拼错在 CI 里失败，而不是永远返回空列表。

**一处改名**：`reflux.login.request` 变成 `reflux.login_request`。一个属性只能是叶或组；`login` 是叶（实现），`request` 只能另立一名。

## 3. 不下沉的东西

- 扩展点的名字与事件族。`SessionEvent` / `ContextEvent` / `TurnEvent` 是 agent 的字段组合，属于提供 agent 能力的那条扩展（见 §4），从 `hooks.py` 里拆出去跟注册表分开。
- skill / tools / memory / user 契约：LLM 工具循环不是渲染层的事。
- `skill_format` 注册表：它是 provider 槽（`detect` + `load`，格式互斥），不是 hook。
- 具体扩展与它们的实现。
- `bus.py` 与 `api.on`：reSKILL 里 `dispatch_event` 没有任何调用方（唯一引用是 `__init__` 的再导出），客户端请求在 reflux 里已经是 uplink。没有派发方的机制搬进框架，只是把死代码固化。

## 4. reSKILL 的落法：核心是一条扩展，不是一条大扩展

扩展依赖扩展、扩展依赖应用的库，这个方向今天就已经成立：`skill_rbac` 的策略在 `reskill/skills/rbac.py`，provider 在 `reskill/skills/`；`skill_rbac` 之所以有意义，是因为 `skills` / `skills_tree` 广播 `skill.filter`，它才当得上第二个注册者。所以"谁依赖谁"不是问题，问题只有一个——**扩展点归谁声明**。

答案按能力归属：agent 运行时声明 `skill.catalog`、`skill.filter`、`tools`、`prompt.fragment`（在它自己的进程里，这些名字就是全局，不加前缀），它就属于承载这项能力的那条扩展；provider 注册进它的点，`skill_rbac` 注册 `skill.filter`，`rbac_sql` 提供 `rbac.source`。换 agent 实现就是换那条扩展，点跟着它走。

于是终态是三层：

1. reflux：机制（注册表、dispatch、日志、配置分辨率、loader）与它自己的接缝；
2. `core` 扩展：agent 运行时、上面那些扩展点、skill 作者 API（`Skill`、`entry`、`island`、`ctx`）；
3. 功能扩展：`chat`、`channel`、`auth`、`layout`、`settings`、`skills`、`skills_tree`、`skill_rbac`、`rbac_sql`、`cgi`。

入口只剩一份清单。`core` 既是扩展也是库——skill 作者写 `from reskill.skills import Skill, entry, island`，这条导入面在扩展目录里继续可导入；扩展本来就是"一个包 + 一个 `register(api)`"，两件事不矛盾。

仍然不成立的是另一种收法：把十个功能收成一条扩展。那会消灭 `skills` / `skills_tree` 的互斥、`skill_rbac` 与 `rbac_sql` 的策略与数据源分居、`layout` 独占 shell、`auth` 独占 login、项目同名覆盖内置这些"至少有两个可能注册者"的位置，替换退化成整包替换，ADR-0005 的方向被反向。这条作为 rejected shape 记在这里，不作为决定。

### 4.1 发布形态是应用，运行时才是扩展

"reSKILL 是一条扩展"会被读成两件不同的事，必须分开：**运行时拓扑**是进程内怎么组装（核心是清单里的一条扩展，功能扩展依赖它）；**发布形态**是进程怎么被装进来、谁启动、谁持有配置与兼容契约。前者取扩展形态，后者仍取应用形态——reSKILL 还是一个"使用 reflux 的应用"。

- **入口归产品。** `reskill` 这个 console script 创建 app、加载自己的扩展清单、决定端口与认证模式。reflux 的 CLI 不承担"运行一个产品"。
- **配置归产品。** 谁解析配置文件，谁就拥有入口（见 2.6）。reSKILL 的 KDL 里有 model、skills、rbac、channel 这些段，它们不属于框架。
- **兼容契约归产品。** path 依赖时上游 API 变化立刻跟得上；反过来一旦是"reflux 跑 reSKILL"，要冻结的就不只是扩展 API，还有 Slot、island、ctx、wire 这些扩展必然会碰到的面——冻结面比机制本身大得多。
- **发现机制。** 装进 reflux 的扩展靠什么被找到？现决定是目录加白名单，没有 entry-point 发现（reSKILL ADR-0007）。pip 安装物不在部署者的目录里：B 要么给框架加 entry-point 发现，要么要求部署者知道 wheel 装到哪。
- **失败语义。** 核心扩展不可缺省，加载失败必须中止启动；默认隔离（记 ERROR 跳过）在 B 里会得到一个能启动、什么都不服务的进程。

B 的收益——核心也走同一套机制、没有特权层——A 全部拿得到：核心照样是清单第一项，照样过 loader，照样可被项目同名扩展覆盖。反过来 A 的收益在 B 里拿不到，除非 reflux 长出 app runner（配置格式、serve CLI、扩展发现、部署目录约定）。同样的运行时换来更多框架面，不划算。

### 4.2 `core` 还没有内容，所以还不是清单里的一条

落地时发现 `core` 没有 `register(api)` 要做的事：扩展点由派发它的那段代码拥有（引擎派发 `llm.*`，provider 派发 `skill.*`），而 agent 运行时是每条会话构造的对象，chat 页面建它的时候把 `ctx.app.hooks` 交给它——表随对象走，不需要一个进程级指针，也就没有"核心扩展"要登记的东西。给 `core` 一个只写 `pass` 的 `register` 就是刚删掉的那种声明层。

所以第 4 步落的是它真正的内容：引擎与 `visible_names`、`rbac.source` 都改成由调用方传表（`LLMAgent(hooks=…)`、`visible_names(…, hooks=…)`、`source(hooks)`），`reskill/current.py` 与 `reskill/ext/dispatch.py` 删除。哪天运行时需要一个 app 级实例（连接池、后台任务、每 app 一份的缓存），`core` 才有可注册的东西，届时按 §4 建它并放进 `required`。

## 5. 代价与风险

- `api = 1` 从 reSKILL 的内部常量变成 reflux 的公开契约，会约束 reflux 自己的演进。要写明它是 Python SDK 的便利（加载器导入的就是 Python 包），不是协议能力；其他语言的 SDK 不适用。
- 日志的事件名词表与字段名成为公开面：改一次，所有部署的采集规则跟着改。词表按"一个点一个名字"收敛，不按调用点随手加。
- 顺序契约要显式化（见 2.4），skill 格式登记要挪到构造前阶段。
- 迁移面：reflux 约 600–700 行（含日志）加测试；reSKILL 删 `core/ext` 的通用部分与 `ext/` 的声明层（约 700–900 行），十个内置扩展的注册调用按新 API 过一遍，hook 名字加前缀。

## 6. 落地顺序

1. reflux：注册表 + dispatch + `logs`（两条通道）+ 测试；三个接缝改用注册表并挂 `reflux.` 前缀，重复注册从静默覆盖变成报错。**已落地**（`reflux/hooks.py`、`reflux/logs.py`、`tests/test_hook_table.py` 28 例、`tests/test_logs.py` 18 例）。
2. reflux：manifest + loader + `api.config(Model)` + 测试。**已落地**（`reflux/extensions.py`、`tests/test_extensions.py` 26 例；`load()` 是函数不是单例，`required` 与 `strict` 两档，`app.extensions` 进 `/inspect`）。
3. reSKILL：删 `ext/contributions.py` 的声明层，扩展拿活的 app 注册；hook 名字沿用应用自己的（不加前缀）。
4. reSKILL：`core` 收成一条扩展（agent 运行时 + 应用自己的扩展点 + skill 作者 API），功能扩展依赖它；`core/ext` 通用部分删除。**部分落地**：`core/ext` 的通用部分已删；`core` 尚未成为清单里的一条，理由见 §4.2。引擎、`visible_names`、`rbac.source` 改为传表，`reskill/current.py` 与 `reskill/ext/dispatch.py` 删除。
5. 文档：reSKILL ADR-0005 / 0007 重切（机制换层，裁决不变）；`DESIGN.md` 的分层表改两行。