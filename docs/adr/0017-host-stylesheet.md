# 0017 — 宿主样式表：应用声明一份 CSS，框架伺服并链进页面

Status: **Accepted**（2026-12-23），已落地。

## 1. 背景

- 渲染器（fluxen）的 `trait.css` 声明了层序 `semantic, reset, components, utilities, custom`，并写明「宿主应用可以从一份更晚的样式表里往同一层追加值」；prism 作为自己的宿主已经把这条路走通了（`assets/app.css`，在 `</head>` 前链进去，在捆绑的样式表之后）。
- reflux 的 `www/index.html` 由库提供、不由应用作者提供（DESIGN「资产与加载」），它只链 `trait.css` 与 `reflux.css`。应用（例如 `~/world/company-skills`）因此没有任何入口挂自己的样式表；DESIGN「样式」里那句「`custom` 层占着位、没有文件：宿主侧的样式逃生门仍是开放问题」记的就是这个缺口。
- 应用需要的不是覆盖渲染器词表（class 已经开放，`style` 归宿主），而是一份自己的样式表：按应用集中调整 trait.css 里的规则，必要时再合并回 trait.css。

## 2. 决定

1. **应用声明样式表**：`App(stylesheet=…)`（`create_app(stylesheet=…)` 透传），值是一个 CSS 文件路径或按顺序排列的文件列表；`None` 是缺省（页面只有渲染器的样式，与今天一样）。列表让产品层与部署层各持一份文件：reSKILL 内置的 `reskill.css` 在前，部署用 `[reflux] stylesheet` 声明的 `overlay.css`（只覆盖 fluxen 的 `trait.css`）在后。
2. **框架按顺序在 `APP_CSS_PATH = "/_reflux/app.css"` 伺服它们**。单个文件原样返回；多个文件按声明顺序拼接（以换行分隔）后返回，页面仍只有一条链接。与 `BOOT_PATH` 同一条规则：应用没声明就是没有这条路由（404），不是宽容的空回答；非 GET/HEAD 答 405。任一声明的文件不存在在 `make_server` 时 `FileNotFoundError`，与目录挂载同一条规矩（启动就报，不等到请求）。
3. **链进库里那页 `index.html`，注入在 `</head>` 之前**：因此排在 `trait.css`（以及 `reflux.css`）之后。同层后出现者胜——应用在 `@layer components { … }` 里写的规则和 trait.css 的同名层同场竞争，不需要 `!important`；不写层（unlayered）仍会盖掉渲染器所有层，这一点属于写样式表的纪律，框架不改变层序。
4. **注入发生在伺服时**，页面文件本身不动（`www/index.html` 仍是库的，不带任何应用痕迹）；根路径与深链回落的 `index.html` 都走同一条 `_serve_index`。响应沿用 `no-cache` 缺省头，重建的页面不需要硬刷新。
5. **只面向根挂载**：目录挂载（`/assets/…` 之类）自己的 `index.html` 不注入；应用样式表是应用的事，不是每个资产目录的事。
6. **不是钩子，不是配置项**：没有 `api.stylesheet` 之类的扩展点，也没有 URL/内联字符串的形状。一个框架路径、按顺序拼接的文件列表——产品层（reSKILL 的 `reskill.css`）与部署层（`overlay.css`）分文件拥有，框架不猜哪份是谁的。

## 3. 后果

- 应用可以有自己的样式表而不用接管或复制 `index.html`：`App(stylesheet="overlay.css")` 之后，`/` 与任意深链的页面里都有 `<link rel="stylesheet" href="/_reflux/app.css">`，位置在 `trait.css` 与 `reflux.css` 之后。
- DESIGN「样式」里 retired 壳的 `custom` 层那条开放问题由本文件关掉；宿主样式表今天的形状是 `/_reflux/app.css`，不是那份旧壳的层位。
- `tests/test_page.py::TestAppStylesheet` 钉七条：链接位置在 trait.css 之后（根路径与深链）、单文件按 `text/css` 原样伺服、序列按顺序拼接伺服、链接恰好一处、序列中任一文件缺失启动即拒、未声明时既无链接也无路由。
- 下游：reSKILL 的 `build_app` 总是先放自带的 `reskill.css`，再把部署用 `[reflux] stylesheet` 声明的覆盖表接在其后；`company-skills` 的 `overlay.css` 只放 fluxen `trait.css` 的覆盖（结构逐节对着 `trait.css`），reSKILL 自己的布局/导航/历史栏规则在 `reskill.css`。
