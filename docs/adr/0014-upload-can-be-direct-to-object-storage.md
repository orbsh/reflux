# 0014 — upload 可以直传对象存储：签名接缝与 `s3_upload` 扩展

Status: **Accepted**（2026-12-21，已落地）

## 背景

ADR 0011 把 `upload` 字段的字节放在 reflux 的 HTTP 端点上：页面 multipart POST 到 `/_reflux/upload`，应用用 `@app.hooks.reflux.upload` 接缝在服务端收字节，再由业务自己写磁盘或上传存储。业务里有另一类需求：用户选的文件直接传到 S3（或兼容 S3 的 OSS），文件字节不经过后端，只在签名时问一次后端。

浏览器自己不能持桶凭证：把 AK/SK 或长期签名写进页面等于公开凭证；STS 临时凭证也仍然要后端签发一次。因此「不经过后端」的准确含义是**文件字节不经过后端**，签名请求仍然经后端。fluxen 的 `fluxen-host.js` 有 `upload.presigned` 适配器（先签名再 PUT，`key` 成为字段记录的值），但 reflux 不使用该文件（ADR 0011 决定 5：`www/static/reflux.js` 有自己的 boot 与上传适配器）。现有 `extensions/s3_cache` 只负责快照内容寻址 blob 的存储与 CDN 读路径，与用户上传的业务对象不是一个东西。

## 决定

1. **上传有两种互斥的模式，框架只定接缝与 boot 形状。**
   `reflux.upload`（ADR 0011）是服务端接缝：字节经 reflux，boot 答 `{"upload": {"url": <path>}}`。
   新增 `reflux.upload_sign` 直传接缝：页面向后端要一个一次性目标 URL 与请求头，再把原始文件字节直接 PUT 到对象存储；boot 答 `{"upload": {"sign": <path>}}`。
   两种都未声明时 boot 答 `{"upload": null}`，字段禁用。同一应用两个都声明是注册错误——页面的 `hooks.upload` 只有一个适配器，不静默挑一个。框架不知道 S3、OSS 或签名算法，只定义「问一次签名、直传一个 URL」这个协议形状。

2. **签名接缝 `reflux.upload_sign`（点树里的点，`uniq`、`mode = "read"`）。**
   handler 签名 `async def handler(request, payload) -> JSON | Response`：`payload` 是页面 POST 上来的 JSON 对象 `{id?, name, size, type}`（`id` 是上传节点的 id），`request` 是普通 HTTP `Request`（含 `X-Reflux-Token` 解析出的 `request.user`）。返回 JSON 是签名答案：必须有 `url`；可选 `method`（默认 `PUT`）、`headers`、`credentials`（true 时带 cookie）、`key`。返回 `Response` 或 `(status, body)` 原样发出，拒绝文字显示在字段并保留旧记录；handler 抛异常是 500，服务器继续服务。框架端点只校验 HTTP 形状：非 POST 是 405，非法 JSON 或非对象是 400；`name`/`size`/`type` 的语义校验归 handler。

3. **签名端点用 `SIGN` 哨兵挂在 `UPLOAD_SIGN_PATH`（`/_reflux/upload/sign`）。**
   注册接缝时 `Hooks.on_add` 自动挂载，可像 `UPLOAD` 一样 `unmount` + `mount` 移动，boot 跟着哨兵走（不写死路径）。与 `UPLOAD` 哨兵互斥：任一模式已挂载时另一接缝注册报错。

4. **页面 runtime `www/static/reflux.js` 按 boot 选择适配器。**
   `upload.url` 保留原 multipart 适配器；`upload.sign` 安装 `signedUploadAdapter`：POST 签名 JSON（`X-Reflux-Token`、可 abort）→ 读 `{url, method?, headers?, credentials?, key?}` → XHR 把原始文件按 `method`（默认 PUT）发到 `url`（带签名答案的 headers、进度、abort）→ 2xx 后若有 `key` resolve 为 `{key}`，否则 resolve 响应体（空为 null，JSON 可解析则对象）。失败文案沿用 `upload failed: HTTP <status> <tail>`。

5. **S3/OSS 签名由扩展 `extensions/s3_upload/` 实现。**
   配置：`bucket` 必填；`prefix=""`、`region`、`endpoint_url`、`path_style=false`、`expires=600`（秒，`generate_presigned_url` 的 `ExpiresIn`，上限 604800）、`require_user=true`；`extra="forbid"`。凭据走 boto3 默认链（环境、实例角色、配置文件），配置里不收 key；缺 boto3 提示 `pip install reflux[s3]`。`register(api)` 注册 `reflux.upload_sign` 接缝；handler 校验 payload，`require_user` 为真且 `request.user is None` 时答 401 `sign-in required`；对象 key 由服务端生成 `<prefix><uuid4hex>-<安全化 basename>`（客户端不能指定 key）；`generate_presigned_url("put_object", Params={Bucket, Key, ContentType}, ExpiresIn=expires)`；返回 `{url, method:"PUT", headers:{"Content-Type": ...}, key}`。OSS 用 `endpoint_url` + `path_style` 走 S3 兼容接口。

6. **限制写明：presigned PUT 绑 `Content-Type`，不硬限尺寸。**
   `ContentType` 进签名参数，浏览器必须发同一个头；`size` 只做声明校验，客户端可以谎报，对象大小由桶策略或换 PostObject policy 约束，本轮不做。

## 否决的替代方案

- **页面里放 AK/SK 或长期 presigned URL。** 凭证进页面就是公开；presigned URL 过期时间再长也可能被复制并被用来写桶。签名请求仍然只有一次小 JSON，省掉后端不现实。
- **扩展自己 `app.mount` 一个路由，页面写死签名地址。** boot 不报告它，地址与挂载表两份；移动路径就漂移，也没有「没有声明就没有路由」的约束。用哨兵挂进同一张表、boot 从表里读路径，与 `UPLOAD`/`CHANNEL` 同一形态。
- **引入 `fluxen-host.js` 的 `upload.presigned`。** ADR 0011 已否决：`fluxen-host.js` 在 `tools/vendor.py` 里是 `NOT_OURS`，reflux 有自己的 boot 与挂载入口，引它会把 boot 拆成两处。
- **两种上传模式并存、按上传节点 id 路由。** 页面 runtime 的 `hooks.upload` 是页面级单钩子（fluxen ADR 0074），没有 per-node 路由；并存只能静默选一个或猜，所以注册期直接拒绝。
- **接受客户端给的 key。** 用户可控 key 意味着路径穿越、覆盖别人的对象、越出前缀；key 由服务端生成并只拼安全化后的文件名。
- **在 `s3_cache` 里顺带做上传。** 快照 blob 是内容寻址、无文件名、无用户、永不覆盖；业务上传要选 key、要求登录、要短时效，与缓存存储是两种用途，混在一个扩展里会让两个配置面互相污染。

## 后果

- 框架新增：`protocol.UPLOAD_SIGN_PATH`、`hooks.UploadSign`、`server.SIGN` 与签名端点、`application.boot()` 三态与互斥检查；`Request.query` 的重复键/多字符值转换也一并改为 `parse_qs`（原写法对单字符值碰巧正确，超过一个字符会把字符串拆成字符列表）。
- 页面 `www/static/reflux.js` 新增 `signedUploadAdapter`，`bootOptions()` 按 `upload.sign`/`upload.url` 二选一。
- `extensions/s3_upload/{ext.toml,extension.py}` 新扩展；`s3_cache` 不变。
- 测试：`tests/test_upload.py` 加签名接缝与 boot 三态、互斥拒绝、端点形状/500/透传/token；`tests/test_s3_upload.py` 假 boto3 测配置校验、key 形状、presign 参数、`require_user`、兼容参数；`tests/test_devices_and_mounts.py` 加 `Request.query` 长/重复值；离线全量 708 例。
- 浏览器门 `tools/gate_upload.py` 从 7 条扩到 11 条：真 Chromium 下选文件 → 签名 POST → PUT 字节到桶目标 → 字段值 `{key}` → loom 打包；签名拒绝显示错误并保留旧记录。
- 文档：本 ADR；`docs/DESIGN.md` 上传节改为两种模式；`README{,.zh-CN}.md`、`llms{,.zh-CN}.txt` 同步；ADR 0011 的 boot 描述更新为三态并指向本 ADR。
- 部署要求：桶需对页面来源开放 CORS（PUT 方法与签名里出现的头），签名后的 `Content-Type` 必须与实际 PUT 一致，否则对象存储拒签。

## 相关

- ADR 0011（`upload` 字段与 `reflux.upload` 接缝）：服务端接缝模式；本 ADR 补充直传模式。
- fluxen ADR 0074（`upload` 字段的渲染器契约：字节走宿主 `hooks.upload`）；fluxen `crates/ui_leptos/host.js` 的 `upload.presigned` 形状参考（未被 reflux 使用）。
- `extensions/s3_upload/extension.py`：S3/OSS 签名扩展；`extensions/s3_cache/extension.py`：快照 blob 存储（无关）。
