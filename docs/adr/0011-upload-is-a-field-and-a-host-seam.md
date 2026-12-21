# 0011 — 上传：字段在线上，字节走宿主接缝

## 背景

fluxen 的 `upload` 字段（ADR 0074）只拥有控件的样子与记录信封：`value` 是 `{name, size?, type?, value?}`，拖动、选文件、进度、取消都在渲染器里；字节**不走 wire**——渲染器从页面的 `BOOT.hooks.upload(file, {id, signal, onProgress})` 拿一个 Promise，resolve 的值成为记录的 `value`，reject 的值显示在字段的错误行。页面没装 hook 时字段被画成禁用，控制台警告一次。

reflux 是宿主。此前 profile 把 `upload` 与 `stamp` 标成未暴露：`stamp` 是渲染器按名字实例化的 `tmpl` 替换节点；`upload` 是因为 reflux 还没提供 host hook。同时 `www/static/vendor/fluxen/host.js` 由 `tools/vendor.py` 标为 NOT_OURS，reflux 有自己的 boot（`www/index.html` → `www/static/reflux.js`），上传适配器不应改 vendoring 契约。

## 决定

1. **profile 暴露两项，构造器面补齐。** `upload` 的 `expose: true`、`children: true`、`channels: {source, default}`；`stamp` 的 `expose: true`、`channels: {}`。`h.upload(tag=…, id=…, accept=…, multiple=…, source=…, placeholder=…)` 是一个普通字段（无 `sink`，出口归外层 `loom`）；`h.stamp(name=…, data={…})` 实例化 `wire.tmpl(...)` 注册的模板。生成器同时收紧：`id` 关键字只在 schema 类声明了 `id` 时才生成——`stamp` 与 `payload` 没有这个字段（此前 `h.payload(id=)` 会被 pydantic 静默丢弃）。

2. **框架端点与哨兵。** `protocol.py` 新增保留路径 `UPLOAD_PATH = "/_reflux/upload"` 与 `BOOT_PATH = "/_reflux/boot"`。`server.py` 新增 `UPLOAD` 哨兵（与 `CHANNEL` 同构）和 `UploadFile(name, content_type, size, body, id)`。注册 `reflux.upload` 接缝时 `Hooks.on_add` 自动把 `UPLOAD_PATH: UPLOAD` 挂进 `App.mounts`——没有接缝就没有路由（缺席，不宽松）；`app.unmount` + `app.mount(new_path, UPLOAD)` 可移动，boot 配置报告哨兵当前所在路径。`/_reflux/boot` 的上传项有三种终态：`{"upload": {"url": <path>}}`（本决定的服务端接缝）、`{"upload": {"sign": <path>}}`（ADR 0014 的直传签名接缝，两者互斥）、`{"upload": null}`。

3. **应用接缝 `reflux.upload` 是点树里的点**（`uniq=True`、`mode="read"`）。签名 `async def handler(request, file) -> JSON | Response`：
   - `file` 是 `UploadFile`：`name`、`content_type`、`size`、`body`、`id`（帧里上传节点的 id）。
   - `request` 是普通 HTTP `Request`；新增 `Request.user`——由页面 runtime 发来的 `X-Reflux-Token` 头对照 `app.tokens` 解析（匿名时 `None`），普通 HTTP 路由同样拿到它。
   - 返回可 JSON 序列化的值（编码为记录的 `value`）、`Response` 或 `(status, body)`（原样发出，401/403/413 等拒绝在字段里显示文字并保留旧记录）；处理器抛异常是 500 `the upload handler raised`，服务器继续服务。hook 表要求 `async def`，与其他 `reflux.*` 接缝一致。
   - 请求体上限 `App(max_upload=32 * 1024 * 1024)` 传给 aiohttp `client_max_size`（aiohttp 默认 1 MB 会静默 413）。

4. **页面钩子在 `www/static/reflux.js`。** 新增 `bootOptions()`：在 `mount()` 前取 `${base}/_reflux/boot`；有 `upload.url` 才安装 `BOOT.hooks.upload`（`upload.sign` 的直传适配器见 ADR 0014）。适配器是每个文件一次 XHR multipart POST（字段 `id` 可选、`file` 必填），支持 `onProgress`、`signal` abort、同源 cookie、`X-Reflux-Token` 头；2xx 解析 JSON（空正文为 `null`，非 JSON 为文本），非 2xx reject `upload failed: HTTP <status> <tail>`。无启动配置或静态托管时钩子不装，渲染器按 fluxen 契约禁用字段。`www/index.html` 改为 `mount(…, await bootOptions())`。

5. **不使用 fluxen 发布的 `fluxen-host.js`。** fluxen 的发布件在 wasm 旁带一个可选的宿主库（封装 `mount`，并提供配置式的 `uploads.multipart` / `uploads.raw` 工厂），但那套形状是给「用它的 mount 与它的上传配置」的消费方的：它 import 带哈希的 glue 模块，返回 `{status, body, text}`，`url`／`headers`／`fields` 全由调用方配置。reflux 有自己的 boot：`www/index.html` 直接 import 渲染器的 glue 与 wasm 并调用 `mount`（codec 与路径走 `BOOT`，ADR 0046/0047），`tools/vendor.py` 把 `fluxen-host.js` 与 `index.html` 一起列为 `NOT_OURS`（接受但忽略）。为了让上传装上它，要么改 vendoring 契约并引入第二份 mount 入口，要么复制它的 upload 工厂；两条路都把 boot 拆成两处。上传端点只有一条固定形状（`/_reflux/upload`，返回记录的 `value`），adapter 因此留在 `www/static/reflux.js`，与 `bootOptions()` 同处。否决的另外两个形状：改 `fluxen-host.js`（违反 `NOT_OURS` 契约）；把字节塞进 WebSocket 帧（wire 只有结构，JSON 帧不适合承载二进制）。

## 后果

- 一个 loom 里 `upload(tag="doc")` 与其他字段同帧上行：`{doc: {name, size, type, value}}`，`value` 就是接缝返回的 JSON。
- 无接缝的应用（或静态页面）没有 `/_reflux/upload` 路由，字段禁用；接缝存在才挂路由。
- 字节只在 HTTP 上传端点与接缝之间流动，不经过 WebSocket / wire；`UploadFile.body` 已在内存中（受 `max_upload` 限制）。
- 测试：`tests/test_upload.py`（13 例：builder 形状、无接缝无路由与 boot null、接缝挂载/移动、multipart 端到端、`Request.user`、`Response`/tuple 拒绝、异常 500、405/400、413、普通路由 token）＋ `tools/gate_upload.py`（真 Chromium：`DOM.setFileInputFiles` → XHR → 字段记录 → loom 打包上行；handler 拒绝显示错误并保留旧记录；无接缝时选文件按钮 disabled）。
- 未改 `www/static/vendor/fluxen/host.js`（NOT_OURS），未为上传改 vendoring 契约。
- 被否掉的形状：改 `fluxen-host.js` 挂 adapter（违反 vendoring 契约）；把字节塞进 WebSocket 帧（wire 只有结构，且 JSON 帧承载二进制不合适）；页面 HTML 写死上传地址（与挂载表重复，移动哨兵后漂移）。

## 相关

fluxen ADR 0074（`upload` 字段的渲染器契约）；reflux ADR 0008（点树与接缝）；reflux ADR 0014（直传签名接缝与 `s3_upload` 扩展）；`docs/DESIGN.md`「HTTP 侧」「组件词表」。
