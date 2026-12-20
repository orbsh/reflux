# 0013 — CDN 只做回源缓存；命中路径不探测 blob 是否存在

Status: **Accepted**（2026-12-20，已落地）

## 背景

快照缓存把可变地址与不可变内容分开：路由索引（`RouteIndex`）把（路由 + 参数 + 声明的 query）映射到内容摘要，入口返回短缓存的 `302`，目标是 `/cache/<hash>.<ext>` 或 CDN URL，blob 本身按内容寻址、永不修改。

此前 `SnapshotCache.resolve`、`_materialize_fragment` 和 `resolve_fragment` 在拿到索引里的摘要后又调用 `self.blobs.exists(digest)`：

- 本地引擎是一次 `Path.is_file()` 的 `stat`；
- S3 扩展是一次 `head_object`；
- 实际下载路径（`/cache/...` 的 `get`，或 CDN 回源取对象）本来就会在对象不存在时回答 404。

索引条目本来就是在物化成功、blob 写入之后才写下的，所以正常运行时它已经表示「这个摘要的 blob 存在」。每次查表再验证一遍，等于把一次存在性检查拆成两次：查表一次，下载再一次，而且把热路径从一次内存字典查找拖成了内存查找加文件系统或网络请求。若 blob 在 CDN 前面，源站也没有任何办法在每个 `302` 前检查 CDN 上的对象——那会把访问量翻倍、占用带宽，带宽打满时还会把用户请求阻塞在探测上。

缓存失效的权威来源只有源站：`delete`/`delete_route`/`delete_fragment`/`clear` 删索引条目，CDN 侧的短 TTL 自然过期；外部存储丢文件是运维事件，不由每次读请求探测。

## 决定

1. **blob 存储是唯一真相，索引条目是「blob 存在」的权威记录。**
   `RouteIndex`/`fragments` 索引中查到的摘要直接返回，不再调用 `BlobStore.exists` 或任何等价探测。`BlobStore` 的契约只剩 `put_if_absent` 与 `get`（写入幂等、读取缺失返回 `None`）；`exists` 这个验证方法从接口和各实现中删除。真正读取时（`GET /cache/<hash>` 的 `get`，或 CDN 回源 `get`）由存储本身回答：存在就返回字节，不存在就返回 404/None。

2. **CDN 只以回源（origin-pull / pull-through）模式部署，且必须与 S3 或本地 blob 存储一起使用。**
   源站把不可变 blob 写到 S3（`extensions/s3_cache`）或本地目录（`LocalBlobStore`）；CDN 挡在存储前面，边缘缺失时从后端存储拉取并缓存。源站不向 CDN 推送对象，也不做预热/prefetch 调用。内容寻址本身已经处理版本：新内容产生新哈希和新 URL，不需要 CDN purge；短 TTL 的路由 `302` 最多在 30 秒内指向旧哈希，旧 blob 保留在存储里供仍在跟随的客户端读取。

3. **失效由源站显式调用驱动，不靠读路径探测。**
   `app.snapshots.delete(path, query?)` / `delete_route(pattern)` / `delete_fragment(name, key?)` / `clear()` 删可变索引条目，blob 留在存储中。若 blob 在索引仍存在时被外部删除（存储丢对象、误清理），查表仍返回摘要，`302` 仍在，跟随下载得到 404；恢复方式是调用对应的 `delete*` 丢掉索引条目再重新物化，而不是让每次查询先探测 blob 存在性、静默重新物化。存储层的丢失是事件，不是每次读取都要处理的状态。

4. **写侧的 `put_if_absent` 可以保留幂等去重**（本地 `is_file`、S3 的进程内 `_known` 加 HEAD），它只在物化未命中的写路径发生，避免多实例/多摘要重复上传同一内容；它不是读/查表路径的存在性验证，也不能被搬到 `resolve`/`resolve_fragment` 上。

## 否决的替代方案

- **在 `resolve` / `resolve_fragment` 前 `exists`/`head`/`stat` 一次。** 这正是本次删除的双重检查：本地多一次文件 `stat`，S3 多一次网络 RTT；对 CDN 根本做不到等价探测，且每次探测会让访问量翻倍、占带宽、拖延迟，带宽紧张时阻塞用户请求。
- **主动预热/推送式 CDN。** 推送模式并不能省掉源存储：CDN 缓存会过期或被淘汰，失效时仍需源站收到通知再把对象从存储里捞出来重新上传；存储还是不能少，却多了一套推送 API、状态同步和失效回调，没有任何额外能力。回源模式让 CDN 自己从 S3/本地存储补对象，源站只写存储和返回 `302`，更简单。
- **把 blob 缺失当作缓存 miss，在查询时静默重新物化。** 这要求每次读路径都做存在性探测，会把「存储被外部删除」掩盖成一次透明重算，也违反索引条目的权威性；正确路径是显式失效索引后重建。
- **让查询响应（302）直接给 CDN 缓存而不经过源站。** 索引在每实例内存中、会随失效变化；保留短 TTL 或透传源站，才能让失效在有限时间内生效。这里只决定 blob 的存在性检查与 CDN 模式，不把可变索引塞进长缓存。

## 后果

- `SnapshotCache.resolve` / `resolve_fragment` / `_materialize_fragment` 查表命中后不做任何 blob I/O，只返回摘要；`/cache/<hash>` 的 404 由实际下载产生。
- `extensions/s3_cache` 的 `S3BlobStore` 不再公开 `exists`；内部 `_present` 仅用于 `put_if_absent` 的上传去重（ADR 0013 所述写侧例外），模块文档明确 CDN 为回源模式。
- 测试钉住新契约：`tests/test_snapshots.py` 在索引仍有效时删除本地 blob，断言帧入口仍 `302`、跟随的下载 `404`、页面不重新绘制（`calls["n"]` 不变）；`tests/test_fragments.py` 断言片段索引同样不探测且不重新物化；`tests/test_s3_cache.py` 去掉对旧 `exists` 的断言。
- 多实例部署共享桶/CDN 时，某实例的对象若已被另一实例写入，本地索引命中或未命中由该实例自己负责物化；CDN 回源总能从对象存储读到同一个内容寻址对象。

## 相关

- ADR 0012（片段级缓存入口）：同一套 blob 存储与内容寻址规则。
- `docs/ideas/static-materializer.md`「存储接口与 CDN」：回源/预热讨论已按本 ADR 收束。
- `extensions/s3_cache/extension.py`：S3 blob 存储 + CDN 前缀配置；本地默认 `LocalBlobStore`。
- `README.md` / `README.zh-CN.md`「CDN-native architecture」：三平面与 302 流程。
