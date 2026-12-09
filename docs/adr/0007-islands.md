# 0007 — island：可以放在任何位置的视图模型

Status: **Accepted**（2026-12-07），**最小实现已落地**：`reflux/islands.py`、`App.island`、`h.island`、`ctx.island`、`IslandScope` 与 `tests/test_islands.py`（10 例）就是本决定的机制面；页面仍然是组合根，旧页面不需要迁移。完整应用侧（reSKILL 的聊天表单）在 `~/world/reSKILL` 的 P1 之后验证。

## 1. 背景

ADR 0006 把 MVVM 放在后端：`Signal` 记录读者，读者重画。ADR 0005 把声明放在页面函数顶部，值属于这条连接。这对整页状态是够的，但页面里会出现**重复实例**的独立活区：

- 一条聊天消息里的一个表单；
- 一个列表行里的一个可编辑单元；
- 同一页面上三个互不相关的卡片，各自有提交、错误、加载态。

现在只能靠手写唯一的槽名前缀来区分实例，状态的生命周期也没有归属：消息删了，`ctx.data["__cells__"]` 和 `app.views` 里的条目还在。页面级声明无法表达“这个表单是这一条消息的”。

## 2. 决定

### 2.1 `@app.page` 只负责路由

页面继续处理路径、match、标题、认证、shell 与组合。页面可以声明页面级状态（导航、筛选），但重复实例的 MVVM 放进 island。

不删除 `@app.page`。路由是独立职责；删掉它只是把路径表换一个名字，不能解决状态归属。

### 2.2 `@app.island` 定义视图模型

```python
@app.island()
def skill_form(scope, props):
    name = scope.signal("name", "")
    return h.frame(
        h.input(tag="name"),
        h.button("提交"),
        sink=lambda value: submit(scope, value),
    )
```

- `scope` 是 `IslandScope`：一个带实例身份的槽前缀，`scope.ctx` 是当前 delivery。
- island 内的可写状态用 `scope.signal("field", value)`；重画取回同一个值。
- handler 是绘制时的闭包，天然只属于这个实例。
- island 返回普通节点树，不新增 accrete 类型。

### 2.3 `h.island` 在任意位置放置

```python
h.island(skill_form, key=f"turn:{turn_id}", props={"turn_id": turn_id})
```

- `key` 必填；相同 key 复用作用域与信号，不同 key 完全隔离。
- 可以嵌在 `frame` / `tiles` / `panel` / 列表行 / 消息内部。
- island 不是路由；不改变 URL，不参与页面匹配。

页面绘制结束后才产生的视图（工具结果、异步卡片）用 `ctx.island(...)`。它拿当前 delivery 构造作用域，返回的节点可以写进任意槽；`h.island` 仍然只用于绘制期，两者共用同一套 scope 与组件。

### 2.4 不增加 `@bind`

`scope.signal("field", value)` 已经是 island 的绑定写法。再加一个 `@bind` 装饰器会制造第二种声明方式，并让“值是信号”与“值是装饰器托管状态”并存。页面级信号仍然使用自己的槽声明。

### 2.5 不增加 `@component`

纯展示函数不需要注册，普通函数返回节点即可。需要状态、副作用或生命周期时才用 island。两个名字会让“什么时候用哪个”变成审美问题。

### 2.6 `@app.island` 是声明标记，`Signal` 不是它的替代品

`@app.island` 只做两件事：把组件登记到 `app.islands`，并打上 `__reflux_island__` 标记。它不创建状态，不创建作用域，也不管理生命周期。

真正的实例语义发生在放置时：

```text
h.island(component, key=...)
  -> 检查 __reflux_island__
  -> 构造 IslandScope(ctx, path, key, parent=当前作用域)
  -> 设置当前 scope，调用 component(scope, props)
  -> 返回普通 reflux 节点
```

`Signal` 负责“值”，`IslandScope` 负责“这个值属于哪个实例”。`scope.signal("field", value)` 把这两件事合成一个 island API；scope 才是 key、页面命名空间、嵌套父作用域和 `dispose()` 的持有者。

因此：

- 单个固定表单可以用裸 `Signal` 加手写唯一槽名实现；
- 重复实例、嵌套实例、动态删除的表单不能只靠 `Signal` 获得隔离和释放；
- 去掉 `@app.island` 并不等于去掉 island 机制；仍然需要一个 keyed scope 原语；
- 保留这个装饰器是为了让 `h.island` / `ctx.island` 能拒绝未声明组件，并给注册表、测试和按名引用一个入口。

被否方案：

- **用裸 `Signal` 替代 island**：每个调用点手写前缀，页面、key、嵌套和 dispose 都没有统一归属，重复实例会串状态或泄漏。
- **让装饰器托管状态**：状态仍是 `Signal`，装饰器只负责声明；把两者合并会制造第二套生命周期。
- **删除装饰器并允许任意 callable 进入 `h.island`**：少一层校验，但不会消除 scope；只是把错误从声明期推到绘制期。

页面级只出现一次的状态继续用页面 `Signal` 即可；island 只用于需要独立实例身份的活区。这个边界是 §2.2 的补充，不改变本 ADR 的其他决定。

## 3. 名字为什么是 island

- `@view`：与 `Signal.view()`（节点形状）和 `app.views`（槽的视图注册）冲突。
- `@component`：太泛；没有表达“有作用域、有生命周期”。
- `@module`：与 Python module、模块注册表混淆。
- `@island`：一块独立的活区，有身份、可放置、可释放；也直接对应“在任意节点位置发一个 MVVM 块”。

节点构造器同名：`h.island(...)` 读作“这里放一个 island”。

## 4. 作用域与生命周期

`IslandScope` 由 `ctx.slot / "__islands__" / <page path> / <key>` 构造：

- 页面路径参与命名空间，不同页面的同名 key 不串。
- `scope.signal(name, value, render=...)` 创建子槽；`scope / "field"` 仍可作为底层槽名构造，不引入新语义。
- 同一连接内，key 稳定则信号稳定；连接断开时整个作用域消失。
- 动态实例由页面显式 `scope.dispose()`：清 `__cells__` 项、`app.views` 项、signal/effect 引用。
- 不做“本轮没画到就自动销毁”：条件渲染可能只是暂时隐藏；生命周期由业务决定。
- 跨连接保留用 `Signal(...).store(key)`，不靠 island 存活。

## 5. 实现面

最小改动：

- `reflux/application.py`：`@app.island` 注册表；`h.island` 解析；island 调用时构造 scope 并传入。
- `reflux/signals.py`：`IslandScope`、`dispose()` 清理辅助。
- `reflux/sdk`：`h.island` 构造器；不新增 schema 类型。
- 页面绘制：记录本轮 island scope；不强制 prune。
- 测试：同 key 复用、不同 key 隔离、嵌套 island、dispose 后 cells/views 不增长、页面路由不受影响。

island 在服务端展开为普通节点；线上仍是既有的 `create/set/append/patch` 帧。fluxen 不需要认识 island。

## 6. 示例

```python
@app.page("/chat")
def chat_page(ctx, match):
    return h.frame(
        h.island(chat_list, key="chat"),
        h.island(composer, key="composer"),
    )

@app.island()
def chat_list(scope, props):
    # 列表本身是页面级；每条消息里的表单是 island
    return h.tiles(
        *[
            h.frame(
                h.text(message.text, format="md"),
                h.island(skill_form, key=f"turn:{message.turn_id}")
                if message.turn_id else None,
            )
            for message in messages(ctx)
        ]
    )
```

## 7. 后果

正面：

- 重复实例各有状态，不需要手写前缀。
- 页面保持路由与布局职责；island 可嵌套、可复用。
- 不引入新 wire 类型，不改渲染器。
- 旧页面继续工作；island 是增量能力。

代价：

- key 设计是业务责任；重复 key 会共享状态。
- 动态实例必须显式 dispose，否则 cells/views 会积累。
- 仍然没有客户端本地状态；每次交互一次往返。
- island 不是 DOM 边界；将来若要做局部 hydration，需要另一个决定。

## 8. 被否方案

- **保留页面级声明**：重复表单只能手写前缀，清理无归属。
- **`@view` 并重命名 `Signal.view`**：为命名让路而破坏既有信号 API，收益不足。
- **`@component` + `@island` 双轨**：同一概念两个名字，破坏单词表。
- **客户端 island/hydration**：会重新引入第二份客户端状态，违背 ADR 0006。
- **新增 accrete `island` 类型**：渲染器无需知道边界；新增类型只扩大词表与协议面。
- **把 island 做成页面（每个 island 一条路由）**：路由爆炸，且聊天表单不需要 URL。