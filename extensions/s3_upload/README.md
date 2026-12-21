# s3_upload 扩展：浏览器直传 S3 / OSS

`extensions/s3_upload` 用 boto3 实现 reflux 的直传签名接缝 `reflux.upload_sign`（ADR 0014）：用户选的文件由浏览器直接 `PUT` 到对象存储，文件字节不经过 reflux，只有一次很小的签名 JSON 请求经过后端。字段记录的 `value` 是 `{"key": "<对象键>"}`。快照 blob 的 S3 存储是另一个扩展 `s3_cache`，与上传无关。

## 前置条件

- 安装 boto3：`pip install reflux[s3]`（`s3` extra 同时服务 `s3_cache` 与 `s3_upload`；缺 boto3 时加载扩展会报 `the s3_upload extension needs boto3 — pip install reflux[s3]`）。加载扩展时就会创建 client，所以缺包在启动时暴露，不在第一次上传时。
- 凭据走 boto3 默认链（环境变量、实例角色、共享配置文件），扩展配置里不接收 AK/SK。
- 对象存储需要开放浏览器同源 CORS，见下文“桶配置”。

## 加载与配置

```python
from reflux import extensions

extensions.load(
    app,
    roots=["extensions"],
    enabled=["s3_upload"],
    settings={"extension": {"s3_upload": {
        "bucket": "my-uploads",
        "prefix": "incoming/",
        "expires": 600,
        "require_user": True,
    }}},
)
```

`extensions.load` 的 `enabled` 按顺序加载扩展，`settings["extension"]["s3_upload"]` 覆盖 `extensions/s3_upload/ext.toml` 里的 `[setting]` 默认值。扩展在 `register(api)` 里调用 `api.hook("reflux.upload_sign", ...)`，框架随即把 `SIGN` 哨兵按 `UPLOAD_SIGN_PATH`（`/_reflux/upload/sign`）挂进 `App.mounts`，并把 `/_reflux/boot` 的 `upload` 项答成 `{"sign": "/_reflux/upload/sign"}`。

配置字段（`S3UploadConfig`，`extra="forbid"`，拼错键会在加载时报错）：

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `bucket` | 必填 | 目标桶名，不能为空 |
| `prefix` | `""` | 对象键前缀；`/` 会在两端归一成 `a/b/` 形式 |
| `region` | 无 | 传给 `boto3.client("s3", region_name=...)` |
| `endpoint_url` | 无 | S3 兼容服务地址（OSS 用它的 S3 兼容端点） |
| `path_style` | `false` | true 时设 `s3={"addressing_style": "path"}`（很多兼容服务需要） |
| `expires` | `600` | presigned URL 有效期（秒），要求 `1 <= expires <= 604800` |
| `require_user` | `true` | 签名请求必须带有效用户，匿名回 401；匿名上传场景显式设 `false` |

## 页面侧怎么写

页面只需要普通的上传字段 `h.upload(tag=...)`，不需要知道签名或存储：

```python
h.loom(
    h.upload(tag="doc", id="doc", accept="image/*,application/pdf"),
    h.button("保存"),
    sink=ctx.slot / "docs" / "save",
    submit=["button"],
)
```

流程与时机：

1. 页面渲染、表单打开、面板打开都不会申请签名；`bootOptions()` 只安装页面适配器 `signedUploadAdapter`。
2. 用户点上传控件自带的按钮，浏览器直接打开文件选择器，不发网络请求。
3. 选完文件（或拖放）后，fluxen 渲染器调用 `hooks.upload(file, {id, signal, onProgress})`（每个文件一次）；适配器先 `POST /_reflux/upload/sign`（带 `X-Reflux-Token`），再按签名答案把原始字节 `PUT` 到返回的 `url`，带签名答案给的 headers、进度与 abort。
4. `PUT` 2xx 后，适配器把记录的 `value` resolve 成 `{"key": "<对象键>"}`（签名答案没有 `key` 时 resolve PUT 响应体，空为 `null`）。
5. 表单提交时 `{doc: {name, size, type, value: {"key": "..."}}}` 随外层 loom 同帧上行；业务用这个 key 落到自己的记录里。

签名有效期只覆盖“选完文件 → PUT 完成”这一段，不是表单或页面的存活时间，所以长期开着的输入页不会因为“一开始就申请”而过期。如果单文件上传可能超过 `expires`（慢网络、大文件），把 `expires` 调大（上限 604800 秒）。

## 后端接口契约

签名端点由框架提供，扩展只是 `reflux.upload_sign` 接缝的实现：

- `POST /_reflux/upload/sign`，请求体是 JSON 对象 `{"id": "<上传节点 id，可省>", "name": "photo.png", "size": 12345, "type": "image/png"}`。非 POST 回 405；非法 JSON 或非对象回 400。
- 返回 200 JSON：`{"url": "https://...", "method": "PUT", "headers": {"Content-Type": "image/png"}, "key": "incoming/<32 位十六进制>-photo.png"}`。页面用 `url` 作为目标，`headers` 原样带上；`key` 存在时字段记录值就是 `{"key": key}`。
- 扩展对 `{name, size, type}` 的校验：`name` 非空字符串、`size` 非负整数（不接受 bool）、`type` 字符串且不含 CR/LF；不合格回 400（`sign request needs a name` / `sign request needs a size` / `sign request needs a type`）。
- `require_user=true` 且 `request.user is None` 时回 401 `sign-in required`。
- 接缝抛异常时框架回 500 `the upload sign handler raised`，服务器继续服务。
- 对象键由服务端生成：`<prefix><uuid4().hex>-<安全化文件名>`；客户端不能指定 key。文件名只取 basename，非字母数字与 `._-` 的字符替换成 `_`，长度截到 120。
- 同一应用不能同时声明 `reflux.upload` 服务端接缝与 `reflux.upload_sign` 直传接缝（页面只有一个 upload 适配器），后注册的会抛 `one upload adapter` 错误。

## 桶配置

- CORS：允许页面来源的 `PUT`（如果自己换 PostObject 方案则需要 `POST`），允许请求头 `Content-Type`（以及签名答案可能带的额外头），并暴露 `ETag`。浏览器跨域 PUT 不带 CORS 会被拦截，字段显示 `upload failed: network error`。
- `Content-Type` 进了 presigned 签名参数，浏览器发出的 `Content-Type` 必须和签名答案里的完全一致，否则对象存储拒签（常见表现是 403 SignatureDoesNotMatch）。
- 尺寸：presigned PUT 不硬性限制对象大小；扩展只用客户端声明的 `size` 做数值校验，客户端可以谎报。要硬限大小用桶策略或换 PostObject policy。
- 权限：应用只用 `s3:PutObject`（签名不访问桶，`generate_presigned_url` 是本地计算，不发网络请求）；是否允许公开读、CDN 回源等按部署配。
- 删除与覆盖：扩展不删除对象、不检查覆盖；随机前缀保证不撞已有对象。业务要回收旧对象需自己按 key 调对象存储 API。
- OSS：通过 S3 兼容接口，配 `endpoint_url`（如 `https://oss-cn-hangzhou.aliyuncs.com`）、`region` 与通常需要的 `path_style=true`；签名算法与参数由 boto3 生成。

## 认证

`require_user` 默认 `true`：应用要配置 reflux 的认证（`Auth(...)`），页面登录后 runtime 会从浏览器存储里读 token 并在签名请求上带 `X-Reflux-Token`，框架把 `request.user` 解析出来交给接缝。匿名打开页面时选文件会得到 401，错误显示在字段里（`upload failed: HTTP 401 sign-in required`）并保留旧记录。公开匿名上传场景在配置里显式写 `"require_user": False`。

## 自定义签名者

不是 S3/OSS，或者需要自定义 key 规则、URL 规则、返回公开 URL 时，不用这个扩展，自己注册接缝：

```python
@app.hooks.reflux.upload_sign
async def sign(request, payload):
    if request.user is None:
        return 401, "sign-in required"
    key = make_key(request.user, payload["name"])
    return {
        "url": issue_url(key, payload["type"]),
        "method": "PUT",
        "headers": {"Content-Type": payload["type"] or "application/octet-stream"},
        "key": key,          # 字段记录的 value 变成 {"key": key}
    }
```

签名的返回值必须带 `url`；可选 `method`（默认 `PUT`）、`headers`、`credentials`（true 时跨域请求带 cookie）、`key`。返回 `Response` 或 `(status, body)` 是拒绝，文字会显示在字段里；抛异常是 500。接缝与 `reflux.upload` 互斥。

## 返回给业务的值

字段记录的 `value` 只有 `{"key": "<对象键>"}`。扩展不返回可访问 URL，也不假设桶是公开的；业务在提交的上行处理器里用 key 拼访问地址（CDN 域名、代理路由或再签一个短时 GET URL）。记录本身由 fluxen 渲染器打包，形如 `{doc: {name, size, type, value: {"key": "..."}}}`，`multiple=True` 时是记录数组。

## 排错

| 现象 | 原因 / 处理 |
| --- | --- |
| 字段禁用、控制台警告没有 upload hook | `extensions.load` 没加载 `s3_upload`（或加载失败），`/_reflux/boot` 的 `upload` 为 `null` |
| 加载时报 `the s3_upload extension needs boto3` | 装 `pip install reflux[s3]` |
| 加载时报 `invalid config` | 配置键拼错（`extra=forbid`）或 `bucket` 为空 / `expires` 越界 |
| 字段显示 `upload failed: HTTP 401 sign-in required` | 应用开了认证但用户匿名或页面没登录；或把 `require_user` 设 `false` |
| 字段显示 `upload failed: HTTP 400 sign request needs a ...` | 页面适配器没传齐 `name/size/type`，通常是自定义页面代码 |
| 字段显示 `upload failed: HTTP 500 the upload sign handler raised` | 服务端签名失败：看服务器 traceback，常见是 boto3 找不着凭证、桶配置缺失、boto3 不可用 |
| 字段显示 `upload failed: network error` | 浏览器到桶的跨域 PUT 被 CORS 拦下，或 `url` 的 host 不可达 |
| 上传 403（SignatureDoesNotMatch / AccessDenied） | `Content-Type` 与签名不一致、presigned URL 已过 `expires`、或 IAM/桶策略不允许该对象键 |
| 上传成功但业务没拿到 key | 检查 loom 的 `tag` 与上行处理器里取字段的方式；记录 `value` 是 `{"key": ...}` |

## 验证

```bash
python3 -m unittest tests.test_s3_upload tests.test_upload
python3 tools/gate_upload.py      # 11 条真 Chromium：服务端接缝 + 直传签名/PUT + 拒绝 + 无接缝
```

## 相关文档

- `docs/adr/0014-upload-can-be-direct-to-object-storage.md`：直传模式、签名接缝与扩展的决定和否决形状。
- `docs/adr/0011-upload-is-a-field-and-a-host-seam.md`：`reflux.upload` 服务端接缝与服务端上传模式。
- `docs/DESIGN.md`「上传（`upload` 字段与两条接缝）」：框架侧设计。
- `README.md` / `README.zh-CN.md`「Direct uploads into S3」：简版加载示例。
