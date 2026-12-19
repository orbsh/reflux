#!/usr/bin/env python3
"""Refresh the OpenAlex example's local SQLite cache from the public API.

    python3 extensions/openalex/refresh.py --pages 5 --per-page 200
    python3 extensions/openalex/refresh.py --pages 1 --per-page 50 --reset

The API is public (no key). `--mailto` puts the request in OpenAlex's polite pool; a custom
User-Agent is always sent. Each page is cursor-paginated (`/works?per-page=200&cursor=*`), and
the `select` list keeps the response to the fields the example renders (list rows + detail page).
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

__all__ = ["DEFAULT_SELECT", "build_url", "main", "refresh"]

DEFAULT_API_BASE = "https://api.openalex.org"
DEFAULT_SELECT = (
    "id,display_name,publication_year,type,cited_by_count,"
    "authorships,primary_location,doi,abstract_inverted_index"
)
DEFAULT_DB = ".cache/openalex/works.sqlite3"


def build_url(
    api_base: str,
    *,
    cursor: str,
    per_page: int,
    select: str = DEFAULT_SELECT,
    mailto: str = "",
) -> str:
    params: dict[str, Any] = {"per-page": int(per_page), "cursor": cursor}
    if select:
        params["select"] = select
    if mailto:
        params["mailto"] = mailto
    return f"{api_base.rstrip('/')}/works?{urllib.parse.urlencode(params)}"


def _fetch_json(url: str, timeout: float, mailto: str = "") -> Any:
    agent = "reflux-openalex-example/1.0"
    if mailto:
        agent += f" (mailto:{mailto})"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": agent, "Accept": "application/json"},
    )
    kwargs: dict[str, Any] = {}
    try:
        import certifi  # type: ignore[import-not-found]

        kwargs["context"] = ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001 - stdlib default cafile is fine when certifi is absent
        kwargs["context"] = ssl.create_default_context()
    with urllib.request.urlopen(request, timeout=timeout, **kwargs) as response:
        raw = response.read().decode("utf-8")
    return json.loads(raw)


def refresh(
    store: Any,
    *,
    api_base: str = DEFAULT_API_BASE,
    pages: int = 5,
    per_page: int = 200,
    select: str = DEFAULT_SELECT,
    mailto: str = "",
    timeout: float = 60.0,
    reset: bool = False,
    fetch: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Fetch up to `pages` cursor pages into `store`; return counts for logging/tests."""
    fetcher = fetch or (lambda url: _fetch_json(url, timeout=timeout, mailto=mailto))
    if reset:
        store.clear()
    cursor = "*"
    fetched = 0
    pages_done = 0
    total_remote = ""
    for _ in range(max(0, int(pages))):
        url = build_url(api_base, cursor=cursor, per_page=per_page, select=select, mailto=mailto)
        payload = fetcher(url)
        if not isinstance(payload, dict):
            raise ValueError(f"expected a JSON object from {url}")
        results = payload.get("results") or []
        if not isinstance(results, list) or not results:
            break
        fetched += store.upsert_many([item for item in results if isinstance(item, dict)])
        pages_done += 1
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        if "count" in meta:
            total_remote = str(meta.get("count"))
        next_cursor = meta.get("next_cursor")
        if not next_cursor:
            break
        cursor = str(next_cursor)
    store.set_meta("fetched_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if total_remote:
        store.set_meta("total_remote", total_remote)
    store.set_meta("pages_fetched", str(pages_done))
    return {
        "fetched": fetched,
        "pages": pages_done,
        "cached": store.count(),
        "total_remote": total_remote,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh the OpenAlex example's SQLite cache")
    parser.add_argument("--db", default=DEFAULT_DB, help=f"SQLite cache path (default {DEFAULT_DB})")
    parser.add_argument("--pages", type=int, default=5, help="number of cursor pages to download")
    parser.add_argument("--per-page", type=int, default=200, help="works per page (OpenAlex allows up to 200)")
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--select", default=DEFAULT_SELECT)
    parser.add_argument("--mailto", default="", help="contact email for the OpenAlex polite pool")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--reset", action="store_true", help="clear existing cached works first")
    args = parser.parse_args(argv)

    # Running this file directly puts extensions/openalex on sys.path; import its sibling store.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from store import OpenAlexStore  # type: ignore[import-not-found]

    store = OpenAlexStore(args.db)
    result = refresh(
        store,
        api_base=args.api_base,
        pages=args.pages,
        per_page=args.per_page,
        select=args.select,
        mailto=args.mailto,
        timeout=args.timeout,
        reset=args.reset,
    )
    print(json.dumps({"db": args.db, **result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
