"""SQLite cache of OpenAlex works for the example data extension.

Two kinds of state stay separate on purpose:

- this mutable data cache (raw API records + the small columns a list page needs), refreshed by
  `refresh.py` or a deployment's own downloader;
- reflux's immutable structure-frame cache (`.reflux-cache/<digest>.acc`), materialized from this
  database by pure routes.

Page handlers read only this local SQLite file, never the network, so a pure route's structure is
deterministic between data refreshes (birth checks and audits see the same bytes). After a refresh,
invalidate the affected routes with `app.snapshots.delete_route(...)` or restart the process.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable

__all__ = ["OpenAlexStore", "normalize_work"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    publication_year INTEGER,
    work_type TEXT NOT NULL DEFAULT '',
    cited_by_count INTEGER NOT NULL DEFAULT 0,
    authors TEXT NOT NULL DEFAULT '[]',
    venue TEXT NOT NULL DEFAULT '',
    raw_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _short_id(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return text.rstrip("/").rsplit("/", 1)[-1]


def _author_names(record: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for authorship in record.get("authorships") or []:
        if not isinstance(authorship, dict):
            continue
        author = authorship.get("author")
        name = author.get("display_name") if isinstance(author, dict) else None
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def _venue(record: dict[str, Any]) -> str:
    location = record.get("primary_location")
    if not isinstance(location, dict):
        return ""
    source = location.get("source")
    if not isinstance(source, dict):
        return ""
    name = source.get("display_name")
    return str(name).strip() if isinstance(name, str) else ""


def normalize_work(record: dict[str, Any]) -> dict[str, Any] | None:
    """The row written to SQLite from one OpenAlex work record (None when it has no id)."""
    work_id = _short_id(record.get("id"))
    if not work_id:
        return None
    title = record.get("display_name") or record.get("title") or "(untitled)"
    year = record.get("publication_year")
    try:
        year_value = int(year) if year is not None else None
    except (TypeError, ValueError):
        year_value = None
    try:
        cited = int(record.get("cited_by_count") or 0)
    except (TypeError, ValueError):
        cited = 0
    return {
        "id": work_id,
        "title": str(title),
        "publication_year": year_value,
        "work_type": str(record.get("type") or ""),
        "cited_by_count": cited,
        "authors": _author_names(record),
        "venue": _venue(record),
        "raw_json": json.dumps(record, ensure_ascii=False),
    }


class OpenAlexStore:
    """One SQLite file; short-lived connections are safe because handlers run on worker threads."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    def ensure_schema(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.executescript(SCHEMA)
    def clear(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute("DELETE FROM works")

    def upsert_many(self, records: Iterable[dict[str, Any]]) -> int:
        rows = [row for record in records if isinstance(record, dict) and (row := normalize_work(record))]
        if not rows:
            return 0
        with closing(self._connect()) as connection, connection:
            connection.executemany(
                """
                INSERT INTO works (id, title, publication_year, work_type, cited_by_count, authors, venue, raw_json)
                VALUES (:id, :title, :publication_year, :work_type, :cited_by_count, :authors, :venue, :raw_json)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    publication_year = excluded.publication_year,
                    work_type = excluded.work_type,
                    cited_by_count = excluded.cited_by_count,
                    authors = excluded.authors,
                    venue = excluded.venue,
                    raw_json = excluded.raw_json
                """,
                [{**row, "authors": json.dumps(row["authors"], ensure_ascii=False)} for row in rows],
            )
        return len(rows)

    def set_meta(self, key: str, value: str) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    def meta(self, key: str, default: str = "") -> str:
        with closing(self._connect()) as connection, connection:
            row = connection.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row is not None else default

    def count(self) -> int:
        with closing(self._connect()) as connection, connection:
            row = connection.execute("SELECT COUNT(*) AS n FROM works").fetchone()
        return int(row["n"]) if row is not None else 0

    @staticmethod
    def _summary(row: sqlite3.Row) -> dict[str, Any]:
        try:
            authors = json.loads(row["authors"])
        except (TypeError, ValueError):
            authors = []
        return {
            "id": row["id"],
            "title": row["title"],
            "publication_year": row["publication_year"],
            "work_type": row["work_type"],
            "cited_by_count": row["cited_by_count"],
            "authors": authors if isinstance(authors, list) else [],
            "venue": row["venue"],
        }

    def page(self, limit: int, offset: int) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection, connection:
            rows = connection.execute(
                """
                SELECT id, title, publication_year, work_type, cited_by_count, authors, venue
                FROM works ORDER BY id LIMIT ? OFFSET ?
                """,
                (max(0, int(limit)), max(0, int(offset))),
            ).fetchall()
        return [self._summary(row) for row in rows]

    def bulk(self, limit: int) -> list[dict[str, Any]]:
        return self.page(limit, 0)

    def get(self, work_id: str) -> dict[str, Any] | None:
        clean = _short_id(work_id)
        if not clean:
            return None
        with closing(self._connect()) as connection, connection:
            row = connection.execute("SELECT raw_json FROM works WHERE id = ?", (clean,)).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["raw_json"])
        except (TypeError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    def stats(self) -> dict[str, Any]:
        return {
            "count": self.count(),
            "fetched_at": self.meta("fetched_at", ""),
            "total_remote": self.meta("total_remote", ""),
        }
