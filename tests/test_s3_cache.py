"""The S3 cache extension: blobs written to a bucket under a prefix, read through a CDN URL prefix.

The S3 client is a fake (boto3 is an optional extra); what is verified is the extension's wiring,
the object key and cache headers, the CDN redirect, origin fallback reads, and config refusals.
"""

from __future__ import annotations

import http.client
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

from reflux import App, extensions
from reflux.protocol import FRAME_PATH
from reflux.sdk import h
from tests.fakes import run_sync

EXT_ROOT = Path(__file__).resolve().parent.parent / "extensions"


class FakeS3Error(Exception):
    def __init__(self, code: str = "NoSuchKey", status: int = 404) -> None:
        self.response = {
            "Error": {"Code": code},
            "ResponseMetadata": {"HTTPStatusCode": status},
        }
        super().__init__(code)


class _Body:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[str, bytes]] = {}
        self.puts: list[dict] = []
        self.heads = 0
        self.gets = 0
        self.kwargs: dict = {}

    def head_object(self, Bucket: str, Key: str) -> dict:
        self.heads += 1
        row = self.objects.get(Key)
        if row is None or row[0] != Bucket:
            raise FakeS3Error()
        return {"ContentLength": len(row[1])}

    def put_object(
        self,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str | None = None,
        CacheControl: str | None = None,
    ) -> dict:
        self.puts.append(
            {
                "Bucket": Bucket,
                "Key": Key,
                "Body": Body,
                "ContentType": ContentType,
                "CacheControl": CacheControl,
            }
        )
        self.objects[Key] = (Bucket, bytes(Body))
        return {}

    def get_object(self, Bucket: str, Key: str) -> dict:
        self.gets += 1
        row = self.objects.get(Key)
        if row is None or row[0] != Bucket:
            raise FakeS3Error()
        return {"Body": _Body(row[1])}


def fake_boto3() -> tuple[types.ModuleType, list[FakeS3Client]]:
    module = types.ModuleType("boto3")
    created: list[FakeS3Client] = []

    def client(service: str, **kwargs) -> FakeS3Client:
        if service != "s3":
            raise AssertionError(f"unexpected service {service!r}")
        made = FakeS3Client()
        made.kwargs = kwargs
        created.append(made)
        return made

    module.client = client
    return module, created


class Served:
    def __init__(self, app: App) -> None:
        self.app = app
        self.server = app.make_server(0)
        self.host, self.port = self.server.server_address[:2]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def request(self, path: str, method: str = "GET") -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        conn.request(method, path)
        answer = conn.getresponse()
        body = answer.read()
        headers = {key.lower(): value for key, value in answer.getheaders()}
        conn.close()
        return answer.status, headers, body

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.app.stop()


class TestS3Extension(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: sys.modules.get(name) for name in ("boto3",)}
        self.fake, self.clients = fake_boto3()
        sys.modules["boto3"] = self.fake

    def tearDown(self) -> None:
        for name, previous in self._saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
        for name in list(sys.modules):
            if name == "reflux_ext_s3_cache" or name.startswith("reflux_ext_s3_cache."):
                sys.modules.pop(name, None)

    def make_app(self) -> App:
        app = App(mode="hybrid", cache_dir=tempfile.mkdtemp(prefix="reflux-s3-"))

        @app.page("/item/{id}", pure=True)
        def item(ctx, match):
            return h.frame(h.text(f"item {match.params['id']}"))

        return app

    def load(
        self,
        app: App,
        *,
        bucket: str | None = "bucket",
        prefix: str = "deploy/cache",
        cdn_base: str | None = "https://cdn.example.com/",
        cdn_prefix: str = "/assets/",
        **extra: object,
    ):
        config: dict = {
            "prefix": prefix,
            "cdn_prefix": cdn_prefix,
        }
        if bucket is not None:
            config["bucket"] = bucket
        if cdn_base is not None:
            config["cdn_base"] = cdn_base
        config.update(extra)
        return extensions.load(
            app,
            roots=[EXT_ROOT],
            enabled=["s3_cache"],
            settings={"extension": {"s3_cache": config}},
            strict=True,
        )

    def test_writes_to_s3_prefix_and_redirects_to_cdn_prefix(self) -> None:
        app = self.make_app()
        infos = self.load(app, region="eu-west-1", endpoint_url="https://s3.example.com")
        self.assertEqual(infos[0].status, "loaded")
        self.assertEqual(len(self.clients), 1)
        client = self.clients[0]
        self.assertEqual(client.kwargs["region_name"], "eu-west-1")
        self.assertEqual(client.kwargs["endpoint_url"], "https://s3.example.com")
        self.assertEqual(type(app.snapshots.blobs).__name__, "S3BlobStore")

        digest = run_sync(app.snapshots.resolve("/item/1"))
        key = f"deploy/cache/{digest}.acc"
        self.assertIn(key, client.objects)
        self.assertEqual(client.objects[key][0], "bucket")
        put = client.puts[0]
        self.assertEqual(put["ContentType"], "application/octet-stream")
        self.assertIn("immutable", put["CacheControl"])
        self.assertEqual(put["Body"], app.snapshots.blobs.get(digest))
        self.assertEqual(
            app.snapshots.blob_url(digest),
            f"https://cdn.example.com/assets/{digest}.acc",
        )
        # a second hit does not write again
        self.assertEqual(run_sync(app.snapshots.resolve("/item/1")), digest)
        self.assertEqual(len(client.puts), 1)

        served = Served(app)
        try:
            status, headers, _ = served.request(FRAME_PATH + "/item/1")
            self.assertEqual(status, 302)
            self.assertEqual(
                headers["location"], f"https://cdn.example.com/assets/{digest}.acc"
            )
            self.assertEqual(headers["x-reflux-hash"], digest)
            # origin fallback still reads the blob from the store when asked directly
            status, _, body = served.request(f"/cache/{digest}.acc")
            self.assertEqual(status, 200)
            self.assertEqual(body, client.objects[key][1])
        finally:
            served.close()

    def test_invalidation_then_new_content_gets_a_new_key(self) -> None:
        app = self.make_app()
        state = {"label": "A"}

        @app.page("/p/{id}", pure=True)
        def page(ctx, match):
            return h.frame(h.text(state["label"]))

        self.load(app)
        client = self.clients[0]
        old = run_sync(app.snapshots.resolve("/p/1"))
        state["label"] = "B"
        self.assertTrue(app.snapshots.delete("/p/1"))
        new = run_sync(app.snapshots.resolve("/p/1"))
        self.assertNotEqual(old, new)
        self.assertIn(f"deploy/cache/{old}.acc", client.objects)
        self.assertIn(f"deploy/cache/{new}.acc", client.objects)

    def test_blob_store_errors_are_misses_and_bad_digests_are_refused(self) -> None:
        app = self.make_app()
        self.load(app)
        module = sys.modules["reflux_ext_s3_cache"]
        client = FakeS3Client()
        store = module.S3BlobStore(client, bucket="bucket", prefix="/p/")
        missing = "a" * 64
        self.assertFalse(store.exists(missing))
        self.assertIsNone(store.get(missing))
        store.put_if_absent(missing, b"one")
        store.put_if_absent(missing, b"two")
        self.assertEqual(len(client.puts), 1)
        self.assertEqual(client.puts[0]["Key"], f"p/{missing}.acc")
        self.assertEqual(client.puts[0]["ContentType"], "application/octet-stream")
        self.assertEqual(store.get(missing), b"one")
        with self.assertRaises(ValueError):
            store.put_if_absent("short", b"x")

    def test_config_requires_bucket_and_cdn_base(self) -> None:
        for missing in ("bucket", "cdn_base"):
            app = self.make_app()
            kwargs = {"bucket": "bucket", "cdn_base": "https://cdn.example.com"}
            kwargs.pop(missing)
            with self.assertRaises(ValueError) as caught:
                extensions.load(
                    app,
                    roots=[EXT_ROOT],
                    enabled=["s3_cache"],
                    settings={"extension": {"s3_cache": kwargs}},
                    strict=True,
                )
            self.assertIn(missing, str(caught.exception))

    def test_missing_boto3_names_the_extra(self) -> None:
        app = self.make_app()
        sys.modules["boto3"] = None  # type: ignore[assignment]
        with self.assertRaises(RuntimeError) as caught:
            self.load(app)
        self.assertIn("reflux[s3]", str(caught.exception))

    def test_s3_follows_the_json_cache_codec_when_opted_in(self) -> None:
        app = App(mode="hybrid", cache_dir=tempfile.mkdtemp(prefix="reflux-s3-"), cache_codec="json")

        @app.page("/item/{id}", pure=True)
        def item(ctx, match):
            return h.frame(h.text(f"item {match.params['id']}"))

        self.load(app)
        client = self.clients[0]
        digest = run_sync(app.snapshots.resolve("/item/1"))
        key = f"deploy/cache/{digest}.json"
        self.assertIn(key, client.objects)
        self.assertEqual(client.puts[0]["ContentType"], "application/json")
        self.assertEqual(
            app.snapshots.blob_url(digest),
            f"https://cdn.example.com/assets/{digest}.json",
        )

    def test_dynamic_app_is_refused(self) -> None:
        app = App()
        with self.assertRaises(ValueError):
            self.load(app)


if __name__ == "__main__":
    unittest.main()
