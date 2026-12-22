"""The OpenAlex example extension: local SQLite data cache + pure acc frame cache.

The tests use a seeded SQLite fixture (no network) and verify paging, detail, the bulk stress
route, cache hits without re-reading the data, explicit invalidation, and the refresh parser with
a fake fetch.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from reflux import App, acc as acc_codec, extensions
from tests.fakes import run_sync

EXT_ROOT = Path(__file__).resolve().parent.parent / "extensions"
OPENALEX = EXT_ROOT / "openalex"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


store_module = _load_module("openalex_store_test_mod", OPENALEX / "store.py")
refresh_module = _load_module("openalex_refresh_test_mod", OPENALEX / "refresh.py")

WORKS: list[dict[str, Any]] = [
    {
        "id": "https://openalex.org/W100",
        "display_name": "Large Graphs at Scale",
        "publication_year": 2024,
        "type": "article",
        "cited_by_count": 42,
        "authorships": [
            {"author": {"display_name": "Ada Lovelace"}},
            {"author": {"display_name": "Alan Turing"}},
        ],
        "primary_location": {"source": {"display_name": "Journal of Graphs"}},
        "doi": "https://doi.org/10.1000/graphs",
        "abstract_inverted_index": {"Large": [0], "graphs": [1], "scale": [2], "well": [3]},
    },
    {
        "id": "https://openalex.org/W200",
        "display_name": "Caching Structure Frames",
        "publication_year": 2023,
        "type": "preprint",
        "cited_by_count": 7,
        "authorships": [{"author": {"display_name": "Grace Hopper"}}],
        "primary_location": {"source": {"display_name": "Tech Report"}},
        "doi": "https://doi.org/10.1000/cache",
        "abstract_inverted_index": {"Frames": [0], "cache": [1], "well": [2]},
    },
    {
        "id": "https://openalex.org/W300",
        "display_name": "SQLite Local Data",
        "publication_year": 2022,
        "type": "book",
        "cited_by_count": 3,
        "authorships": [],
        "primary_location": None,
        "doi": None,
        "abstract_inverted_index": None,
    },
]


class TestOpenAlexExtension(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="reflux-openalex-")
        root = Path(self.temp.name)
        self.db_path = root / "works.sqlite3"
        self.store = store_module.OpenAlexStore(self.db_path)
        self.store.upsert_many(WORKS)
        self.store.set_meta("fetched_at", "2026-12-19T00:00:00+00:00")
        self.app = App(mode="hybrid", cache_dir=root / "frames")
        infos = extensions.load(
            self.app,
            roots=[EXT_ROOT],
            enabled=["openalex"],
            settings={
                "extension": {
                    "openalex": {
                        "cache_path": str(self.db_path),
                        "page_size": 2,
                        "max_bulk": 5,
                    }
                }
            },
            strict=True,
        )
        self.assertEqual([info.status for info in infos], ["loaded"])
        self.assertEqual(
            sorted(route.path for route in self.app.routes.routes()),
            ["/works", "/works/bulk/{count}", "/works/page/{page}", "/works/{work_id}"],
        )

    def tearDown(self) -> None:
        self.app.stop()
        self.temp.cleanup()
        for name in list(sys.modules):
            if name == "reflux_ext_openalex" or name.startswith("reflux_ext_openalex."):
                sys.modules.pop(name, None)

    def _decode(self, path: str) -> tuple[str, str]:
        digest = run_sync(self.app.snapshots.resolve(path))
        self.assertIsNotNone(digest, f"no cached frame for {path}")
        blob = self.app.snapshots.blobs.get(digest)
        self.assertEqual(blob[0], acc_codec.VERSION, "cached bytes are acc")
        text = json.dumps(acc_codec.decode_frame(blob), ensure_ascii=False)
        return digest, text

    def test_list_page_is_a_paged_pure_acc_cache_frame(self) -> None:
        digest, text = self._decode("/works/page/1")
        self.assertIn("OpenAlex Works", text)
        self.assertIn("本地 SQLite 缓存 3 篇", text)
        self.assertIn("第 1 / 2 页", text)
        self.assertIn("Large Graphs at Scale", text)
        self.assertIn("Caching Structure Frames", text)
        self.assertNotIn("SQLite Local Data", text)
        self.assertIn("works/W100", text)
        self.assertIn("scrolly", text)
        self.assertIn("works/page/2", text)
        self.assertTrue((Path(self.temp.name) / "frames" / f"{digest}.acc").is_file())

        second, _ = self._decode("/works/page/2")
        self.assertNotEqual(digest, second)
        _, page2 = self._decode("/works/page/2")
        self.assertIn("SQLite Local Data", page2)
        self.assertIn("第 2 / 2 页", page2)

        _, alias = self._decode("/works")
        self.assertIn("Large Graphs at Scale", alias)
        self.assertIn("第 1 / 2 页", alias)

    def test_page_cache_hit_does_not_read_the_database_again(self) -> None:
        digest, _ = self._decode("/works/page/1")
        # Change the data underneath: a cache hit must keep serving the old immutable blob.
        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.execute(
                "UPDATE works SET title = 'Changed After Materialization' WHERE id = 'W100'"
            )
        self.assertEqual(run_sync(self.app.snapshots.resolve("/works/page/1")), digest)
        # Explicit invalidation drops only the index entry; the new draw hashes to a new blob.
        self.assertEqual(self.app.snapshots.delete_route("/works/page/{page}"), 1)
        fresh, text = self._decode("/works/page/1")
        self.assertNotEqual(fresh, digest)
        self.assertIn("Changed After Materialization", text)

    def test_detail_reads_local_record_and_renders_abstract(self) -> None:
        digest, text = self._decode("/works/W100")
        self.assertIn("Large Graphs at Scale", text)
        self.assertIn("Ada Lovelace、Alan Turing", text)
        self.assertIn("Journal of Graphs", text)
        self.assertIn("被引用 42 次", text)
        self.assertIn("https://doi.org/10.1000/graphs", text)
        self.assertIn("Large graphs scale well", text)
        self.assertIn("works", text)
        self.assertIn("scrolly", text)
        missing, missing_text = self._decode("/works/W404")
        self.assertNotEqual(missing, digest)
        self.assertIn("本地缓存里没有这篇论文", missing_text)

    def test_bulk_route_is_bounded_by_max_bulk_and_counted(self) -> None:
        _, text = self._decode("/works/bulk/4")
        self.assertIn("请求 4 行 · 实际 3 行（上限 5）", text)
        self.assertIn("bulk-row-0", text)
        self.assertIn("bulk-row-2", text)
        self.assertNotIn("bulk-row-3", text)
        _, clamped = self._decode("/works/bulk/99")
        self.assertIn("请求 99 行 · 实际 3 行（上限 5）", clamped)


class TestOpenAlexRefresh(unittest.TestCase):
    def test_refresh_follows_cursor_and_normalizes_records(self) -> None:
        with tempfile.TemporaryDirectory(prefix="reflux-openalex-refresh-") as directory:
            store = store_module.OpenAlexStore(Path(directory) / "works.sqlite3")
            seen: list[str] = []

            def fake_fetch(url: str) -> dict[str, Any]:
                seen.append(url)
                if len(seen) == 1:
                    return {
                        "meta": {"count": 300, "next_cursor": "next-page"},
                        "results": [WORKS[0]],
                    }
                return {"meta": {"count": 300, "next_cursor": None}, "results": [WORKS[1]]}

            result = refresh_module.refresh(
                store, pages=5, per_page=2, mailto="demo@example.com", fetch=fake_fetch
            )
            self.assertEqual(result["pages"], 2)
            self.assertEqual(result["fetched"], 2)
            self.assertEqual(result["cached"], 2)
            self.assertEqual(result["total_remote"], "300")
            self.assertEqual(len(seen), 2)
            self.assertIn("per-page=2", seen[0])
            self.assertIn("cursor=%2A", seen[0])
            self.assertIn("mailto=demo%40example.com", seen[0])
            self.assertIn("cursor=next-page", seen[1])
            self.assertEqual(store.get("W100")["display_name"], "Large Graphs at Scale")
            self.assertEqual(store.page(10, 0)[0]["id"], "W100")
            self.assertTrue(store.meta("fetched_at"))


if __name__ == "__main__":
    unittest.main()
