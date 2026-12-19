"""The OpenAlex example data extension for reflux.

It is an extension in the same sense as `s3_cache`: configuration lives in `ext.toml`, the
loader constructs it with `register(api)`, and it uses the host `api.app` to declare its pages.
Unlike `s3_cache`, this is a *data + pages* example:

- `refresh.py` downloads public OpenAlex works into a local SQLite cache (`.cache/openalex/` by
  default); the server never calls the public API in a page draw.
- `/works`, `/works/page/{page}`, `/works/{work_id}` and `/works/bulk/{count}` are `pure=True`:
  hybrid mode materializes their structure frames into the usual immutable acc blobs under
  `App(cache_dir=...)` (served from `/cache/<sha256>.acc`), paged so normal browsing stays light
  while `/works/bulk/{count}` can stress-test very large frames.

After running `refresh.py`, invalidate the frame routes on a running app with
`app.snapshots.delete_route("/works/page/{page}")` / `delete_route("/works/{work_id}")`, or use a
fresh cache directory/process. The SQLite data cache and `.reflux-cache` frame cache are separate.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from .pages import build_bulk, build_detail, build_list
from .store import OpenAlexStore

__all__ = ["OpenAlexConfig", "register"]


class OpenAlexConfig(BaseModel):
    cache_path: str = ".cache/openalex/works.sqlite3"
    page_size: int = 24
    max_bulk: int = 20000


def register(api) -> None:
    config = api.config(OpenAlexConfig)
    store = OpenAlexStore(config.cache_path)
    page_size = max(1, int(config.page_size))
    max_bulk = max(1, int(config.max_bulk))

    def _page_number(raw: str | None) -> int:
        try:
            return max(1, int(raw or "1"))
        except (TypeError, ValueError):
            return 1

    @api.app.page("/works", title="OpenAlex Works", pure=True)
    @api.app.page("/works/page/{page}", title="OpenAlex Works", pure=True)
    def works_page(ctx: Any, match: Any) -> Any:
        page = _page_number(match.params.get("page"))
        total = store.count()
        rows = store.page(page_size, (page - 1) * page_size)
        return build_list(
            rows,
            page=page,
            page_size=page_size,
            total=total,
            fetched_at=store.meta("fetched_at", ""),
        )

    @api.app.page("/works/bulk/{count}", title="OpenAlex Bulk", pure=True)
    def works_bulk(ctx: Any, match: Any) -> Any:
        raw = match.params.get("count", "1")
        try:
            requested = max(1, int(raw))
        except (TypeError, ValueError):
            requested = 1
        limit = min(requested, max_bulk)
        rows = store.bulk(limit)
        return build_bulk(rows, requested, store.count(), max_bulk)

    @api.app.page("/works/{work_id}", title="OpenAlex 论文", pure=True)
    def works_detail(ctx: Any, match: Any) -> Any:
        work_id = str(match.params.get("work_id") or "")
        return build_detail(store.get(work_id), work_id)
