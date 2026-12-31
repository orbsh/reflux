"""阶梯：五个候选、一个值，以及手正要给出的那个数。

页面上这枚 rank 标记是一个 `picker`，`kind` 是带小小区间的数字（`min` 1、`max` 5、
`step` 1）。**这个区间就是控件**：渲染器把它变成五个刻度，点亮从 chip 到指针那一段，
并且 —— 因为 chip 是阶梯要替换掉的那块占位 —— 让 chip 读指针下的那个数。这一页一点
都没实现这些；页面只声明区间，而区间就是全部声明。

旁边放两个邻居，好让形状互相对照：一个 `bool`（一位，一个复选框），一个 `kind` 为
text、带 `candidates` 的 `picker`（一个可以点的词）。三者是同一组的字段，所以任何一处
改动都只是一次 `change`。

页面自己的规则只有一条：数到了、留着、读数说出留的是什么 —— 没有钳制，因为区间本身
就是钳制（浏览器给一次，到达的值已经过它）。
"""

from __future__ import annotations

from typing import Any

from reflux import Context, signals
from reflux.sdk import h
from reflux.sdk.types import Accrete

__all__ = ["LADDER", "PAGE", "register"]

PAGE = "/controls"

# 区间就是控件。写一次，测试里按名字断言，因为步长错的阶梯是另一个控件，不是「差不多的」。
LADDER = {"type": "number", "min": 1, "max": 5, "step": 1}
WORDS = ("quiet", "plain", "loud")


def register(app: Any) -> None:
    """把这一页挂到应用上：它的路由，和它写的三个名字。"""
    for name in ("rank", "aloud", "word"):
        app.declare(f"controls.{name}")

    @app.page(PAGE, title="Controls")
    def controls_page(ctx: Context, match) -> Accrete:
        slots = ctx.slot
        # 阶梯持有的值。`None` 不是 0：没人碰过的区间还没有刻度，chip 要说出这件事，
        # 而不是说出一个阶梯上根本不存在的 0。
        rank = signals.Signal(None).bind(slots / "controls" / "rank").view(
            lambda value: h.text("—" if value is None else str(value), id="controls-readout")
        )
        aloud = signals.Signal(False).bind(slots / "controls" / "aloud").view(
            lambda value: h.text("on" if value else "off", id="controls-aloud-readout")
        )
        word = signals.Signal("plain").bind(slots / "controls" / "word").view(
            lambda value: h.text(value, id="controls-word-readout")
        )

        # 控件在浏览器侧读值，再从 `data` 交回来：点已经选中的那档算不算清空是控件自己的
        # 规则，所以页面不去反推任何东西。
        def picked(payload: dict) -> None:
            with signals.batch():
                if "rank" in payload:
                    value = payload["rank"]
                    rank.value = None if value is None else int(value)
                if "aloud" in payload:
                    aloud.value = bool(payload["aloud"])
                if "word" in payload:
                    word.value = str(payload["word"])

        return (
            h.frame(
                h.text("Controls", variant="heading-1", id="controls-title"),
                h.text(
                    "一个阶梯、一个复选框、一份词表 —— 同一个节点的三种形状。悬停某一档："
                    "chip 说出点击会给出的那个数，因为 chip 就是阶梯替换掉的那一块占位。",
                    variant="muted",
                    id="controls-blurb",
                ),
                # 三个读数都是槽：页面说出持有什么，下面那组控件才是持有它的东西。
                h.frame(
                    h.text("Rank", variant="muted"),
                    h.text(id="controls-rank-slot", slot={'value': rank}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-rank-row",
                ),
                h.frame(
                    h.text("Aloud", variant="muted"),
                    h.text(id="controls-aloud-slot", slot={'value': aloud}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-aloud-row",
                ),
                h.frame(
                    h.text("Word", variant="muted"),
                    h.text(id="controls-word-slot", slot={'value': word}),
                    grid={"grid-template-columns": "auto 1fr", "gap": "10px", "align-items": "center"},
                    id="controls-word-row",
                ),
                # 一组三字段：`tag` 是每个字段打包用的键，loom 的 `submit` 是这一组开口的时机。
                h.loom(
                    h.frame(
                        h.text("Rank", variant="muted"),
                        # 区间就是声明：五档，不用打字。
                        h.picker(
                            tag="rank",
                            kind=LADDER,
                            id="controls-rank",
                        ),
                        h.text("Aloud", variant="muted"),
                        h.input(tag="aloud", kind="bool", id="controls-aloud"),
                        h.text("Word", variant="muted"),
                        h.picker(
                            tag="word",
                            kind={"type": "text", "candidates": list(WORDS)},
                            id="controls-word",
                        ),
                        grid={"grid-template-columns": "auto 1fr", "gap": "8px 12px", "align-items": "center"},
                        id="controls-rows",
                    ),
                    submit=["change"],
                    reset="keep",
                    id="controls-form",
                    dest={'value': picked},
                ),
                grid={"grid-auto-rows": "auto", "gap": "14px", "align-content": "start"},
                variant="card",
                id="controls-page",
            )
        )