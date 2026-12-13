"""树：路径就是层级，折叠是客户端的事。

这一页只声明六条路径 —— `src`、`src/main.rs`、`src/lib.rs`、`docs`、`docs/README.md`、
`Cargo.toml` —— 层级从路径里读出来：`tree` 不要求嵌套写法，一条路径就是一行，`a/b` 是
`a` 的孩子。折叠与展开不经过服务器，改的是渲染器自己的 `collapsed` 集合。

另一半在 `tools/gate_tree.py`。那一页要证明的是**没被碰过的行在折叠、展开之后还是原来
那个 DOM 节点**，所以这棵树画够用的六行就够：行数变了，身份没变，位置按路径排序。
"""

from __future__ import annotations

from typing import Any

from reflux import Context
from reflux.sdk import h
from reflux.sdk.types import Accrete

PAGE = "/tree"

# Flat paths, in drawing order. `src` closes over the two files under it.
FILES = ("src", "src/main.rs", "src/lib.rs", "docs", "docs/README.md", "Cargo.toml")


def register(app: Any) -> None:
    @app.page(PAGE, title="Tree")
    def tree_page(ctx: Context, match) -> Accrete:
        return h.frame(
            h.text("Tree", variant="heading-1", id="tree-title"),
            h.text(
                "折叠只改渲染器自己的集合：被收起的子树离场，其余行原样留着。",
                variant="muted",
                id="tree-blurb",
            ),
            h.tree(
                *(
                    h.entry(
                        # The label is the entry's own content; the path is its id.
                        h.text(path.rsplit("/", 1)[-1], id=f"label-{path.replace('/', '-')}"),
                        id=path,
                    )
                    for path in FILES
                ),
                guides=True,
                id="filetree",
            ),
            id="tree-page",
        )
