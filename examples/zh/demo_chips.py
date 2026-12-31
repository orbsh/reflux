"""Chips：字符串数组画成分段按钮组（ADR 0115 §5）。

`chips` 只显示：`slot.value` 是字符串数组（单个字符串内部包装成单元素数组），不按 `/` 切分；
`attrs.part` 选最后一段（-1）、全部（0，默认）或第一段（1）。删除/添加壳归有形 loom 的暂存区，
不属于这个节点。
"""

from __future__ import annotations

from typing import Any

from reflux import Context
from reflux.sdk import h
from reflux.sdk.types import Accrete

PAGE = "/chips"
VALUES = ["rust", "wasm", "acc"]


def register(app: Any) -> None:
    @app.page(PAGE, title="Chips")
    def chips_page(ctx: Context, match) -> Accrete:
        return h.frame(
            h.text("Chips", variant="heading-1", id="chips-title"),
            h.text(
                "单个字符串是一段；数组显示全部，或最后 / 第一段。",
                variant="muted",
                id="chips-blurb",
            ),
            h.chips(value=VALUES, id="chips-all"),
            h.chips(value=VALUES, part=-1, id="chips-last"),
            h.chips(value=VALUES, part=1, id="chips-first"),
            h.chips(value="solo", id="chips-single"),
            id="chips-page",
        )
