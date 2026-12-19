"""Pure frame builders for the OpenAlex example extension.

Every builder takes rows already read from the local SQLite cache; nothing here touches the
network, the clock, or the session, so the route handlers can declare `pure=True`.
"""

from __future__ import annotations

import re
from typing import Any

from reflux.sdk import h
from reflux.sdk.types import Accrete

__all__ = ["build_bulk", "build_detail", "build_list"]

_PAGE_COLUMNS = {"grid-template-columns": "1fr", "gap": "8px"}
_SCROLL_COLUMNS = {
    "grid-template-columns": "1fr",
    "align-content": "start",
    "gap": "8px",
    "min-height": "0",
}
_PAGE_ROWS = {
    "grid-template-rows": "auto auto minmax(0, 1fr) auto",
    "height": "100%",
    "min-height": "0",
    "gap": "10px",
}


def _authors_summary(authors: list[str], limit: int = 3) -> str:
    if not authors:
        return ""
    shown = "、".join(authors[:limit])
    if len(authors) > limit:
        shown += f" 等 {len(authors)} 人"
    return shown


def _work_row(row: dict[str, Any], index: int) -> Accrete:
    work_id = str(row.get("id") or "")
    title = str(row.get("title") or "(untitled)")
    facts: list[str] = []
    year = row.get("publication_year")
    if year:
        facts.append(str(year))
    work_type = str(row.get("work_type") or "")
    if work_type:
        facts.append(work_type)
    authors = _authors_summary(row.get("authors") or [])
    if authors:
        facts.append(authors)
    venue = str(row.get("venue") or "")
    if venue:
        facts.append(venue)
    facts.append(f"引用 {int(row.get('cited_by_count') or 0)}")
    return h.frame(
        # Relative href under <base href="/"> → full page load → the hybrid client fetches the
        # cached structure frame for `/works/{id}` instead of taking a live WS draw.
        h.link(title, href=f"works/{work_id}", id=f"work-link-{index}"),
        h.text(" · ".join(facts), variant="muted", id=f"work-meta-{index}"),
        id=f"work-row-{index}",
        variant="card",
        grid={"grid-template-columns": "1fr", "gap": "4px"},
    )


def _pagination(page: int, pages: int) -> Accrete:
    children: list[Accrete] = []
    if page > 1:
        children.append(h.link("← 上一页", href=f"works/page/{page - 1}", id="works-prev"))
    children.append(h.text(f"第 {page} / {pages} 页", variant="muted", id="works-page-number"))
    if page < pages:
        children.append(h.link("下一页 →", href=f"works/page/{page + 1}", id="works-next"))
    if pages > 1:
        children.append(h.link("末页", href=f"works/page/{pages}", id="works-last"))
    return h.frame(
        *children,
        id="works-pagination",
        grid={"grid-template-columns": "auto auto auto auto", "gap": "12px", "align-items": "center"},
    )


def build_list(
    rows: list[dict[str, Any]],
    *,
    page: int,
    page_size: int,
    total: int,
    fetched_at: str = "",
) -> Accrete:
    pages = max(1, (total + page_size - 1) // page_size)
    header = [
        h.text("OpenAlex Works", variant="heading-1", id="works-title"),
        h.text(
            f"本地 SQLite 缓存 {total} 篇 · 第 {page} / {pages} 页"
            + (f" · 刷新于 {fetched_at}" if fetched_at else ""),
            variant="muted",
            id="works-source",
        ),
    ]
    if rows:
        items = [_work_row(row, index) for index, row in enumerate(rows)]
    else:
        items = [
            h.text(
                "本地缓存为空。先运行 python3 extensions/openalex/refresh.py --pages 5 下载数据。",
                variant="muted",
                id="works-empty",
            )
        ]
    scroller = h.frame(
        *items,
        id="works-list",
        variant="scroll-page",
        grid=_SCROLL_COLUMNS,
    )
    footer = _pagination(page, pages)
    return h.frame(*header, scroller, footer, id="works-page", grid=_PAGE_ROWS)


def _abstract_text(index: Any, limit: int = 1500) -> str:
    if not isinstance(index, dict):
        return ""
    words: dict[int, str] = {}
    for word, positions in index.items():
        if not isinstance(positions, list):
            continue
        for position in positions:
            if isinstance(position, int) and position >= 0:
                words[position] = str(word)
    if not words:
        return ""
    text = " ".join(words[position] for position in sorted(words))
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_detail(record: dict[str, Any] | None, work_id: str) -> Accrete:
    back = h.link("← 返回论文列表", href="works", id="work-back")
    if not isinstance(record, dict):
        return h.frame(
            back,
            h.text("本地缓存里没有这篇论文", variant="heading-1", id="work-missing-title"),
            h.text(
                f"{work_id} 不在本地 SQLite 缓存中；先运行 refresh.py 或换一个已缓存的 id。",
                variant="muted",
                id="work-missing-hint",
            ),
            id="work-missing",
            variant="scroll-page",
            grid={**_PAGE_COLUMNS, "height": "100%", "min-height": "0", "align-content": "start"},
        )

    title = str(record.get("display_name") or record.get("title") or "(untitled)")
    facts: list[str] = []
    year = record.get("publication_year")
    if year:
        facts.append(str(year))
    work_type = record.get("type")
    if work_type:
        facts.append(str(work_type))
    cited = record.get("cited_by_count")
    if cited is not None:
        facts.append(f"被引用 {cited} 次")
    venue = record.get("primary_location")
    source = venue.get("source") if isinstance(venue, dict) else None
    if isinstance(source, dict) and source.get("display_name"):
        facts.append(str(source["display_name"]))

    children: list[Accrete] = [
        back,
        h.text(title, variant="heading-1", id="work-detail-title"),
        h.text(" · ".join(facts), variant="muted", id="work-detail-facts"),
    ]
    authorships = record.get("authorships") or []
    authors: list[str] = []
    if isinstance(authorships, list):
        for authorship in authorships:
            if not isinstance(authorship, dict):
                continue
            author = authorship.get("author")
            name = author.get("display_name") if isinstance(author, dict) else None
            if isinstance(name, str) and name.strip():
                authors.append(name.strip())
    if authors:
        children.append(h.text("作者：" + "、".join(authors), id="work-authors"))

    links: list[Accrete] = []
    doi = record.get("doi")
    if isinstance(doi, str) and doi:
        links.append(h.link("DOI", href=doi, id="work-doi"))
    links.append(h.link("OpenAlex", href=f"https://openalex.org/{work_id}", id="work-openalex"))
    children.append(
        h.frame(
            *links,
            id="work-links",
            grid={"grid-template-columns": "auto auto", "gap": "12px"},
        )
    )

    abstract = _abstract_text(record.get("abstract_inverted_index"))
    if abstract:
        children.append(h.text("摘要", variant="heading-2", id="work-abstract-heading"))
        children.append(h.text(abstract, id="work-abstract"))

    return h.frame(
        *children,
        id="work-detail",
        variant="scroll-page",
        grid={
            "grid-template-columns": "1fr",
            "align-content": "start",
            "gap": "10px",
            "height": "100%",
            "min-height": "0",
        },
    )


def build_bulk(rows: list[dict[str, Any]], requested: int, total: int, max_bulk: int) -> Accrete:
    """A deliberately large, text-only frame for measuring acc blobs, decode and DOM cost."""
    lines: list[Accrete] = []
    for index, row in enumerate(rows):
        year = row.get("publication_year") or ""
        lines.append(
            h.text(
                f"{index + 1:>5}. {row.get('title') or '(untitled)'} ({year}) · 引用 {row.get('cited_by_count', 0)}",
                id=f"bulk-row-{index}",
            )
        )
    scroller = h.frame(
        *lines,
        id="works-bulk-list",
        variant="scroll-page",
        grid={"grid-template-columns": "1fr", "align-content": "start", "gap": "2px", "min-height": "0"},
    )
    return h.frame(
        h.frame(
            h.link("← 返回论文列表", href="works", id="bulk-back"),
            h.text(f"OpenAlex Bulk · 请求 {requested} 行 · 实际 {len(rows)} 行（上限 {max_bulk}）", variant="heading-2", id="bulk-title"),
            h.text(f"本地缓存共 {total} 篇；本页只画文本行，用于测大帧体积与渲染。", variant="muted", id="bulk-source"),
            id="bulk-header",
            grid={"grid-template-columns": "1fr", "gap": "6px"},
        ),
        scroller,
        id="works-bulk",
        grid={
            "grid-template-rows": "auto minmax(0, 1fr)",
            "height": "100%",
            "min-height": "0",
            "gap": "10px",
        },
    )
