#!/usr/bin/env python3
"""Run the OpenAlex example extension in hybrid mode.

    python3 extensions/openalex/refresh.py --pages 5
    python3 extensions/openalex/serve.py --port 8000

Then open `/works` (pages `/works/page/1`, `/works/{id}`, large stress frame
`/works/bulk/5000`). Frames are cached as acc blobs under `.reflux-cache/` and served from
`/cache/<sha256>.acc`; run `refresh.py` again and restart to materialize fresh frames.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from reflux import App, extensions  # noqa: E402

__all__ = ["main"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the OpenAlex example extension")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cache-dir", default=None, help="snapshot frame cache dir (default .reflux-cache)")
    parser.add_argument("--db", default=None, help="SQLite data cache (default extension setting)")
    args = parser.parse_args(argv)

    app = App(mode="hybrid", cache_dir=args.cache_dir)
    settings: dict = {}
    if args.db:
        settings = {"extension": {"openalex": {"cache_path": args.db}}}
    extensions.load(
        app,
        roots=[str(Path(__file__).resolve().parents[1])],
        enabled=["openalex"],
        settings=settings,
        strict=True,
    )
    app.serve_forever(port=args.port, host=args.host)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
