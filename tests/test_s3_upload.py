"""The S3 upload extension: signed direct uploads (ADR 0014) with a fake boto3 client.

What is verified is the extension's wiring: it registers the framework's `reflux.upload_sign`
seam, the boot config advertises `{"sign": ...}`, the sign answer names an object key the server
generated under the configured prefix, the presigned call carries bucket/key/content-type/expiry,
the caller must be signed in unless opted out, and invalid config or payloads are refused.
"""

from __future__ import annotations

import http.client
import json
import sys
import threading
import types
import unittest
from pathlib import Path
from typing import Any, Self

from reflux import App, Auth, create_app, extensions
from reflux.protocol import BOOT_PATH, UPLOAD_PATH, UPLOAD_SIGN_PATH
from reflux.server import SIGN

EXT_ROOT = Path(__file__).resolve().parent.parent / "extensions"


class FakeS3Client:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.signs: list[dict[str, Any]] = []

    def generate_presigned_url(
        self, method: str, Params: dict[str, Any], ExpiresIn: int
    ) -> str:
        self.signs.append({"method": method, "params": dict(Params), "expires": ExpiresIn})
        return f"https://bucket.example/{Params['Key']}?X-Amz-Signature=fake"


def fake_boto3() -> tuple[types.ModuleType, list[FakeS3Client]]:
    module = types.ModuleType("boto3")
    created: list[FakeS3Client] = []

    def client(service: str, **kwargs: Any) -> FakeS3Client:
        if service != "s3":
            raise AssertionError(f"unexpected service {service!r}")
        made = FakeS3Client()
        made.kwargs = kwargs
        created.append(made)
        return made

    module.client = client  # type: ignore[attr-defined]
    return module, created


def fake_botocore() -> tuple[types.ModuleType, types.ModuleType, list[Any]]:
    made: list[Any] = []
    config_module = types.ModuleType("botocore.config")

    class Config:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs
            made.append(kwargs)

    setattr(config_module, "Config", Config)  # noqa: B010
    root = types.ModuleType("botocore")
    setattr(root, "config", config_module)  # noqa: B010
    return root, config_module, made


class Served:
    def __init__(self, app: Any) -> None:
        self.app = app
        self.server = app.make_server(0)
        self.host, self.port = self.server.server_address[:2]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def raw(
        self,
        path: str,
        *,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        answer = conn.getresponse()
        payload = answer.read()
        conn.close()
        return answer.status, payload

    def sign(self, payload: Any, *, token: str | None = None) -> tuple[int, bytes]:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Reflux-Token"] = token
        return self.raw(UPLOAD_SIGN_PATH, method="POST", body=body, headers=headers)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.app.stop()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class TestS3UploadExtension(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {
            name: sys.modules.get(name)
            for name in ("boto3", "botocore", "botocore.config")
        }
        self.fake, self.clients = fake_boto3()
        sys.modules["boto3"] = self.fake

    def tearDown(self) -> None:
        for name, previous in self._saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
        for name in list(sys.modules):
            if name == "reflux_ext_s3_upload" or name.startswith("reflux_ext_s3_upload."):
                sys.modules.pop(name, None)

    def load(self, app: App, *, omit_bucket: bool = False, **config: Any) -> list[Any]:
        merged: dict[str, Any] = {} if omit_bucket else {"bucket": "bucket"}
        merged.update(config)
        return extensions.load(
            app,
            roots=[EXT_ROOT],
            enabled=["s3_upload"],
            settings={"extension": {"s3_upload": merged}},
            strict=True,
        )

    def signed_in_app(self) -> tuple[App, str]:
        app = create_app(auth=Auth(verify=lambda ctx, credentials, mode: "ada"))
        assert app.tokens is not None
        return app, app.tokens.mint("ada")

    def test_registers_the_sign_seam_and_boot_reports_sign(self) -> None:
        app = create_app()
        infos = self.load(app, prefix="uploads")
        self.assertEqual(infos[0].status, "loaded")
        self.assertIs(app.mounts[UPLOAD_SIGN_PATH], SIGN)
        self.assertEqual(app.boot(), {"upload": {"sign": UPLOAD_SIGN_PATH}})
        with Served(app) as served:
            status, body = served.raw(BOOT_PATH)
            self.assertEqual((status, json.loads(body)), (200, {"upload": {"sign": UPLOAD_SIGN_PATH}}))

    def test_sign_returns_a_presigned_put_for_a_server_generated_key(self) -> None:
        app, token = self.signed_in_app()
        self.load(app, prefix="uploads")
        client = self.clients[0]
        with Served(app) as served:
            status, body = served.sign(
                {"id": "doc-1", "name": "note.txt", "size": 5, "type": "text/plain"},
                token=token,
            )
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        key = answer["key"]
        self.assertTrue(key.startswith("uploads/"))
        self.assertTrue(key.endswith("-note.txt"))
        middle = key[len("uploads/") : -len("-note.txt")]
        self.assertEqual(len(middle), 32)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in middle))
        self.assertEqual(
            answer,
            {
                "url": f"https://bucket.example/{key}?X-Amz-Signature=fake",
                "method": "PUT",
                "headers": {"Content-Type": "text/plain"},
                "key": key,
            },
        )
        self.assertEqual(len(client.signs), 1)
        call = client.signs[0]
        self.assertEqual(call["method"], "put_object")
        self.assertEqual(call["expires"], 600)
        self.assertEqual(
            call["params"],
            {"Bucket": "bucket", "Key": key, "ContentType": "text/plain"},
        )

    def test_the_key_is_one_safe_segment_and_ignores_client_paths(self) -> None:
        app, token = self.signed_in_app()
        self.load(app)
        with Served(app) as served:
            status, body = served.sign(
                {"name": "../../etc/passwd.txt", "size": 0, "type": ""}, token=token
            )
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        key = answer["key"]
        self.assertNotIn("/", key)
        self.assertTrue(key.endswith("-passwd.txt"))
        self.assertEqual(answer["headers"], {"Content-Type": "application/octet-stream"})

    def test_require_user_is_the_default_and_can_be_opted_out(self) -> None:
        app = create_app()
        self.load(app)
        with Served(app) as served:
            status, body = served.sign({"name": "a.txt", "size": 1, "type": "text/plain"})
            self.assertEqual((status, body.decode()), (401, "sign-in required"))
            self.assertEqual(self.clients[0].signs, [])

        other = create_app()
        self.load(other, require_user=False)
        with Served(other) as served:
            status, body = served.sign({"name": "a.txt", "size": 1, "type": "text/plain"})
            self.assertEqual(status, 200, body)
            self.assertTrue(json.loads(body)["key"].endswith("-a.txt"))

    def test_prefix_expiry_region_endpoint_and_path_style_reach_the_client(self) -> None:
        botocore, config_module, configs = fake_botocore()
        sys.modules["botocore"] = botocore
        sys.modules["botocore.config"] = config_module
        app, token = self.signed_in_app()
        self.load(
            app,
            prefix="/x/y/",
            expires=120,
            region="cn-hangzhou",
            endpoint_url="https://oss-cn-hangzhou.aliyuncs.com",
            path_style=True,
        )
        client = self.clients[0]
        self.assertEqual(client.kwargs["region_name"], "cn-hangzhou")
        self.assertEqual(client.kwargs["endpoint_url"], "https://oss-cn-hangzhou.aliyuncs.com")
        self.assertEqual(configs, [{"s3": {"addressing_style": "path"}}])
        with Served(app) as served:
            status, body = served.sign({"name": "a.bin", "size": 2, "type": "x/y"}, token=token)
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        self.assertTrue(answer["key"].startswith("x/y/"))
        self.assertEqual(client.signs[0]["expires"], 120)

    def test_payload_shape_is_refused_before_signing(self) -> None:
        app, token = self.signed_in_app()
        self.load(app)
        with Served(app) as served:
            cases = [
                ({"size": 1, "type": "text/plain"}, 400, "sign request needs a name"),
                ({"name": "", "size": 1, "type": "text/plain"}, 400, "sign request needs a name"),
                ({"name": "a.txt", "type": "text/plain"}, 400, "sign request needs a size"),
                ({"name": "a.txt", "size": True, "type": "text/plain"}, 400, "sign request needs a size"),
                ({"name": "a.txt", "size": 1, "type": 5}, 400, "sign request needs a type"),
                ({"name": "a.txt", "size": 1, "type": "text/plain\r\nx: y"}, 400, "sign request needs a type"),
            ]
            for payload, expected_status, expected_body in cases:
                status, body = served.sign(payload, token=token)
                self.assertEqual((status, body.decode()), (expected_status, expected_body), payload)
            self.assertEqual(self.clients[0].signs, [])

    def test_config_refusals(self) -> None:
        app = create_app()
        with self.assertRaises(ValueError) as caught:
            self.load(app, omit_bucket=True)
        self.assertIn("bucket", str(caught.exception))

        for bad in ({"expires": 0}, {"unknown": 1}):
            other = create_app()
            with self.assertRaises(ValueError):
                self.load(other, **bad)

        bare = create_app()
        sys.modules["boto3"] = None  # type: ignore[assignment]
        with self.assertRaises(RuntimeError) as caught:
            self.load(bare)
        self.assertIn("reflux[s3]", str(caught.exception))

    def test_an_upload_seam_and_the_s3_signer_are_mutually_exclusive(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request, file):
            return {"key": "k"}

        with self.assertRaises(RuntimeError) as caught:
            self.load(app)
        self.assertIn("one upload adapter", str(caught.exception))
        self.assertIsNone(app.mounts.get(UPLOAD_SIGN_PATH))

        other = create_app()
        self.load(other)
        with self.assertRaises(RuntimeError) as caught:

            @other.hooks.reflux.upload
            async def store_second(request, file):
                return {"key": "k"}

        self.assertIn("one upload adapter", str(caught.exception))
        self.assertIs(other.boot()["upload"]["sign"], UPLOAD_SIGN_PATH)
        self.assertNotIn(UPLOAD_PATH, other.mounts)


if __name__ == "__main__":
    unittest.main()
