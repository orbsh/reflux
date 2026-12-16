# 0010 — class 开放，style 归宿主

Status: Accepted（2026-12-16），已落地：`profile/profile.json`（`hidden_attrs: ["style"]`、`kwarg_renames.class = "classes"`）、`tools/vocabulary.py`（class 字段的 `as_classes` 与 `strlist` 类型）、`tools/gen_sdk.py`、`tools/gen_rust.py`、`reflux/sdk/_parse.py`（`as_classes`／`token_attrs`）、`reflux/sdk/closed.py`（只校 `class` 列表形状、任何 `attrs.style` 拒收）、`reflux/sdk/{builders,types,profile}.py`、`sdks/rust/src/{types,bin/frames,markers}.rs`、`www/static/reflux.css`（`rx-swatch-*`／`rx-demo-*` 宿主类）、参考应用与两棵示例树。

## 问题

旧规则把 `class` 设为隐藏属性：生产端只能写 `variant=`，由 `profile.tokens` 映射成 class 令牌，`closed.py` 再检查 `attrs.class` 的每个名字是否属于该类型的令牌并集。理由是「自由 class 会让外形漂移、界面不可穷举、需要运行时 CSS 合成器」。

这套理由在 fluxen 的语义特质体系落地后不成立：

- fluxen 的 class 已是静态样式表里的语义、正交特质（`.is-hover-line`、`.edge-bottom`、`.primary`），组合 class 只是在有限规则里挑选；未知类名是惰性的，不需要客户端合成 CSS。
- `closed.py` 本来就只检查「名字是否属于该类型令牌并集」，并不检查语义或组合关系；它付出的成本是第二份会滞后的词表（link hover 特质因为 `link` 没有 token 表而无法在 reflux 使用）和组合能力（单一 `variant` 表达不了任意边与角色色）。
- 与此同时 `style` 仍是 `frame` 构造器的公开关键字，且参考应用大量直接写 `style={"flex": "1 1 auto"}` 等字面量几何。`style` 才是绕过层序、语义令牌和主题规则的任意 CSS 声明。把 class 锁住而放开 style 正好反了。

## 决定

1. **class 直接开放。** `profile/profile.json` 的 `hidden_attrs` 只留 `style`；`kwarg_renames` 把线上的 `class` 映射为 Python 关键字 `classes`。凡是 schema 的 attrs 有 `class` 字段的类型，生成的构造器都接受 `classes=`（`list[str] | str | None`；字符串按空白拆成类名，列表原样、空值不写），wire 上仍是 `attrs.class` 的字符串列表。Rust 构造器对应参数 `classes: Option<&[&str]>`。
2. **`variant=` 降为可选预设。** `profile.tokens` 保留现有名字到 class 的打包映射（`card`、`muted` 等作为常用预设）；生成器只对声明了 tokens 的类型生成 `variant`；未知预设名仍是构造期 `ValueError`；预设类在前、显式 `classes=` 的类在后合并。
3. **边界只校 class 形状，不校名字。** `reflux/sdk/closed.py` 的 `attrs_keys()` 不再为 `class` 开特例，只按 schema 键减去 `hidden_attrs`；`problem()` 要求 `attrs.class`（当存在且 attrs 有类型定义时）是字符串列表，不再查 `token_values`（该函数删除）。`addon` 的自由 attr 袋不检查 `class` 形状（它是 DOM attribute）。
4. **style 从生产端撤掉。** `style` 在 `hidden_attrs` 中：生成的 Python/Rust 构造器没有 `style=` 参数；`closed.problem()` 对任何 `attrs.style`（包括 `addon` 的自由 attr 袋）返回 `style is host-owned; use classes`。外观归宿主 CSS：参考应用与 `/demo` 页把原来的内联几何迁到 `reflux.css` 的 `rx-demo-*`、`rx-row-*`、`rx-dropzone`、`rx-login-press` 等类，设置页颜色预览迁到 `rx-swatch-*` 类；`examples/` 不再有 `style=` 构造器调用。
5. **两份 SDK 同步。** `tools/vocabulary.py` 是唯一模型：class 字段的注释与 kind 统一（Python 用 `as_classes`，Rust 用 `strlist`）；`gen_sdk.py` 生成所有有 class attr 的类型的 `classes` 参数；`gen_rust.py` 合并预设与显式 classes；`sdks/rust/src/bin/frames.rs` 与 `markers.rs` 按新签名与参考应用新的 `classes` 对齐，`gate_t10` 九条逐字节通过。

## 后果

- 生产端要任意悬停/边线组合，直接写 `h.link("对话", href="/chat", classes="is-hover-line edge-bottom primary")` 或 `h.frame(..., classes=["span-all"])`；不需要为每个组合改 profile 或重生成 SDK。新增一个 fluxen 语义类也不需要改 reflux 的 token 表。
- 设置页和参考应用的所有宿主样式都在 `reflux.css` 里以命名类存在；没有为了迁出 `style` 把值散落到 Python 代码里。
- `closed.py` 仍然是两条门（`wire.py` 构造期、`ingest.py` 入站）共用的唯一属性白名单；它关闭的是「未知属性」和「style」，不是语义 class。
- 测试：`tests/test_sdk_generated.py` 钉住 `classes=`、`style=` 不可传、预设与显式类合并、`hidden_attrs == ["style"]`；`tests/test_ingest.py` 钉住 class 列表/字符串形状、`frame` 与 `addon` 的 style 拒收；`tests/types_fixture.py` 与 `tests/test_demo_page.py` 改用 class 断言；`gate_t10` 9/9 通过；离线套件 574 例通过；t0/t2/t3/t4/t6/t7/t8/t9/ingest/chat/settings/demo 门全通过。
- 被拒绝的形状：把 token 表当 class 的封闭闸门（第二份词表、禁止组合、滞后于 fluxen 特质）；开放 `style` 而关闭 class（任意声明 vs 静态语义特质）；运行时 CSS 合成器（不需要 class 名称的静态解释）。
