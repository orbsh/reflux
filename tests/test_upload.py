"""Uploads: the field's host hook, the framework endpoint, and the seam that stores the bytes (ADR 0074).

Two layers meet here. Fluxen's `upload` field carries the control — tag, value, progress, abort — and
sends the bytes through `hooks.upload`; reflux is the host, so it supplies that hook (the page runtime
posts multipart to the upload sentinel in the mount table) and a seam (`reflux.upload`) for the
application to store them. The wire never sees a byte.
"""

from __future__ import annotations

import json
import secrets
import threading
import unittest
import urllib.error
import urllib.request
from typing import Any

from pydantic import ValidationError

from reflux import Auth, Request, Response, UploadFile, create_app
from reflux.protocol import BOOT_PATH, UPLOAD_PATH, UPLOAD_SIGN_PATH
from reflux.sdk import h
from reflux.sdk._parse import dump
from reflux.server import SIGN, UPLOAD


def multipart(
    fields: dict[str, str] | None = None,
    *,
    filename: str = "hello.txt",
    content: bytes = b"hello world",
    content_type: str = "text/plain",
) -> tuple[bytes, str]:
    """A minimal multipart/form-data body carrying `fields` plus one `file` part."""
    boundary = "----reflux" + secrets.token_hex(8)
    out: list[bytes] = []
    for name, value in (fields or {}).items():
        out.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode()
        )
    out.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        + content
        + b"\r\n"
    )
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


class Served:
    """An app on a real bound server, torn down afterwards."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.server = app.make_server(0)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def raw(
        self,
        path: str,
        *,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(
            self.base + path, data=body, method=method, headers=headers or {}
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as bad:
            return bad.code, bad.read()

    def json(self, path: str) -> Any:
        status, body = self.raw(path)
        assert status == 200, (status, body)
        return json.loads(body)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.app.stop()


class TestTheBuilders(unittest.TestCase):
    def test_stamp_carries_name_and_data(self) -> None:
        node = h.stamp(name="greeting", data={"label": "hi"})
        self.assertEqual(dump(node), {"type": "stamp", "name": "greeting", "data": {"label": "hi"}})
        with self.assertRaises(ValidationError):
            h.stamp(name="only-name")  # `data` is required on the wire

    def test_upload_is_a_tagged_field(self) -> None:
        node = dump(h.upload(tag="doc", accept=".txt", multiple=True, slot={'value': {"name": "a.txt", "size": 3}}))
        self.assertEqual(node["type"], "upload")
        self.assertEqual(node["tag"], "doc")
        self.assertEqual(node["attrs"]["accept"], ".txt")
        self.assertIs(node["attrs"]["multiple"], True)
        self.assertEqual(node["slot"]["value"]["default"], {"name": "a.txt", "size": 3})
        self.assertNotIn("sink", node)  # a field never owns its exit

    def test_stamp_and_payload_have_no_id_keyword(self) -> None:
        # Neither node has an `id` field in the schema; the builder must not offer one that serde /
        # pydantic would quietly drop.
        self.assertNotIn("id", dump(h.stamp(name="t", data={})))
        self.assertNotIn("id", dump(h.payload(value=1)))


class TestTheSeamAndBootConfig(unittest.TestCase):
    def test_without_a_seam_there_is_no_route_and_boot_says_null(self) -> None:
        app = create_app()
        self.assertEqual(app.boot(), {"upload": None})
        self.assertNotIn(UPLOAD_PATH, app.mounts)
        with _served(app) as served:
            self.assertEqual(served.json(BOOT_PATH), {"upload": None})

    def test_declaring_the_seam_mounts_the_upload_route(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request, file):
            return {"key": file.name}

        self.assertIs(app.mounts[UPLOAD_PATH], UPLOAD)
        self.assertEqual(app.boot(), {"upload": {"url": UPLOAD_PATH}})
        self.assertIn(UPLOAD_PATH, app.describe()["http"])
        with _served(app) as served:
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"url": UPLOAD_PATH}})

    def test_the_upload_route_can_be_moved_and_boot_follows(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request, file):
            return {"key": "k"}

        app.unmount(UPLOAD_PATH)
        app.mount("/files/in", UPLOAD)
        self.assertEqual(app.boot(), {"upload": {"url": "/files/in"}})
        with _served(app) as served:
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"url": "/files/in"}})

    def test_declaring_an_upload_signer_mounts_the_sign_route_and_boot_reports_sign(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload_sign
        async def sign(request, payload):
            return {"url": "https://bucket.example/k", "key": "k"}

        self.assertIs(app.mounts[UPLOAD_SIGN_PATH], SIGN)
        self.assertEqual(app.boot(), {"upload": {"sign": UPLOAD_SIGN_PATH}})
        self.assertIn(UPLOAD_SIGN_PATH, app.describe()["http"])
        with _served(app) as served:
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"sign": UPLOAD_SIGN_PATH}})

    def test_the_upload_sign_route_can_be_moved_and_boot_follows(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload_sign
        async def sign(request, payload):
            return {"url": "https://bucket.example/k"}

        app.unmount(UPLOAD_SIGN_PATH)
        app.mount("/files/sign", SIGN)
        self.assertEqual(app.boot(), {"upload": {"sign": "/files/sign"}})
        with _served(app) as served:
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"sign": "/files/sign"}})

    def test_declaring_both_upload_modes_is_refused(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request, file):
            return {"key": "k"}

        with self.assertRaises(RuntimeError) as caught:

            @app.hooks.reflux.upload_sign
            async def sign(request, payload):
                return {"url": "https://bucket.example/k"}

        self.assertIn("one upload adapter", str(caught.exception))
        self.assertEqual(app.boot(), {"upload": {"url": UPLOAD_PATH}})

        other = create_app()

        @other.hooks.reflux.upload_sign
        async def sign_first(request, payload):
            return {"url": "https://bucket.example/k"}

        with self.assertRaises(RuntimeError) as caught:

            @other.hooks.reflux.upload
            async def store_second(request, file):
                return {"key": "k"}

        self.assertIn("one upload adapter", str(caught.exception))
        self.assertEqual(other.boot(), {"upload": {"sign": UPLOAD_SIGN_PATH}})


class _ServedContext:
    def __init__(self, app: Any) -> None:
        self._served = Served(app)

    def __enter__(self) -> Served:
        return self._served

    def __exit__(self, *exc: object) -> None:
        self._served.close()


def _served(app: Any) -> _ServedContext:
    return _ServedContext(app)


class TestTheUploadEndpoint(unittest.TestCase):
    def make_app(self, handler: Any, **kwargs: Any) -> Any:
        app = create_app(**kwargs)
        app.hooks.reflux.upload(handler)
        return app

    def test_multipart_post_reaches_the_seam_and_answers_its_json(self) -> None:
        seen: dict[str, Any] = {}

        async def store(request: Request, file: UploadFile) -> Any:
            seen["request"] = request
            seen["file"] = file
            return {"key": f"uploads/{file.name}", "bytes": file.size}

        app = self.make_app(store)
        body, content_type = multipart({"id": "doc-1"}, filename="note.md", content=b"# hi\n", content_type="text/markdown")
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_PATH, method="POST", body=body, headers={"Content-Type": content_type}
            )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(answer), {"key": "uploads/note.md", "bytes": 5})
        file = seen["file"]
        self.assertEqual((file.name, file.content_type, file.size, file.body, file.id),
                         ("note.md", "text/markdown", 5, b"# hi\n", "doc-1"))
        request = seen["request"]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.path, UPLOAD_PATH)
        self.assertIn("multipart/form-data", request.headers["content-type"])
        self.assertIsNone(request.user)

    def test_a_token_header_resolves_request_user(self) -> None:
        seen: list[Any] = []

        async def store(request: Request, file: UploadFile) -> Any:
            seen.append(request.user)
            return {"user": request.user}

        app = create_app(auth=Auth(verify=lambda ctx, credentials, mode: "ada"))
        app.hooks.reflux.upload(store)
        assert app.tokens is not None
        token = app.tokens.mint("ada")
        body, content_type = multipart()
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_PATH,
                method="POST",
                body=body,
                headers={"Content-Type": content_type, "X-Reflux-Token": token},
            )
        self.assertEqual((status, json.loads(answer)), (200, {"user": "ada"}))
        self.assertEqual(seen, ["ada"])

    def test_refusal_shapes_pass_through(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request: Request, file: UploadFile) -> Any:
            if file.name == "deny.txt":
                return Response(401, "请先登录")
            return (413, "too big")

        body, content_type = multipart(filename="deny.txt")
        with _served(app) as served:
            status, answer = served.raw(UPLOAD_PATH, method="POST", body=body, headers={"Content-Type": content_type})
            self.assertEqual((status, answer.decode()), (401, "请先登录"))
            body, content_type = multipart(filename="other.txt")
            status, answer = served.raw(UPLOAD_PATH, method="POST", body=body, headers={"Content-Type": content_type})
            self.assertEqual((status, answer.decode()), (413, "too big"))

    def test_a_raising_handler_is_a_500_and_the_server_survives(self) -> None:
        app = create_app()

        @app.hooks.reflux.upload
        async def store(request: Request, file: UploadFile) -> Any:
            raise RuntimeError("disk full")

        body, content_type = multipart()
        with _served(app) as served:
            status, answer = served.raw(UPLOAD_PATH, method="POST", body=body, headers={"Content-Type": content_type})
            self.assertEqual((status, answer.decode()), (500, "the upload handler raised"))
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"url": UPLOAD_PATH}})

    def test_method_and_shape_refusals(self) -> None:
        async def store(request: Request, file: UploadFile) -> Any:
            return {"ok": True}

        app = self.make_app(store)
        with _served(app) as served:
            status, _ = served.raw(UPLOAD_PATH, method="GET")
            self.assertEqual(status, 405)
            status, answer = served.raw(UPLOAD_PATH, method="POST", body=b"not multipart", headers={"Content-Type": "text/plain"})
            self.assertEqual((status, answer.decode()), (400, 'the multipart field "file" is required'))
            status, answer = served.raw(UPLOAD_PATH, method="POST", body=b"x", headers={"Content-Type": "multipart/form-data; boundary=nope"})
            self.assertEqual(status, 400)
            # a multipart body that names no file part
            boundary = "----refluxonly"
            field_only = (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"id\"\r\n\r\nx\r\n--{boundary}--\r\n"
            ).encode()
            status, _ = served.raw(UPLOAD_PATH, method="POST", body=field_only,
                                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
            self.assertEqual(status, 400)

    def test_max_upload_caps_the_body(self) -> None:
        async def store(request: Request, file: UploadFile) -> Any:
            return {"size": file.size}

        app = self.make_app(store, max_upload=64)
        body, content_type = multipart(filename="big.bin", content=b"x" * 200)
        with _served(app) as served:
            status, _ = served.raw(UPLOAD_PATH, method="POST", body=body, headers={"Content-Type": content_type})
        self.assertEqual(status, 413)

    def test_ordinary_http_routes_also_see_the_token_user(self) -> None:
        app = create_app(auth=Auth(verify=lambda ctx, credentials, mode: "ada"))
        app.mount(
            "/who",
            lambda request: Response(200, json.dumps({"user": request.user}), "application/json"),
        )
        assert app.tokens is not None
        token = app.tokens.mint("ada")
        with _served(app) as served:
            status, answer = served.raw("/who", headers={"X-Reflux-Token": token})
            self.assertEqual((status, json.loads(answer)), (200, {"user": "ada"}))
            status, answer = served.raw("/who")
            self.assertEqual((status, json.loads(answer)), (200, {"user": None}))


class TestTheUploadSignEndpoint(unittest.TestCase):
    def make_app(self, handler: Any, **kwargs: Any) -> Any:
        app = create_app(**kwargs)
        app.hooks.reflux.upload_sign(handler)
        return app

    def test_sign_post_reaches_the_seam_and_answers_its_json(self) -> None:
        seen: dict[str, Any] = {}

        async def sign(request: Request, payload: dict) -> Any:
            seen["request"] = request
            seen["payload"] = payload
            return {"url": "https://bucket.example/uploads/k", "key": "uploads/k"}

        app = self.make_app(sign)
        body = json.dumps({"id": "doc-1", "name": "note.txt", "size": 5, "type": "text/plain"}).encode()
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=body,
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 200, answer)
        self.assertEqual(
            json.loads(answer),
            {"url": "https://bucket.example/uploads/k", "key": "uploads/k"},
        )
        self.assertEqual(
            seen["payload"], {"id": "doc-1", "name": "note.txt", "size": 5, "type": "text/plain"}
        )
        request = seen["request"]
        self.assertEqual((request.method, request.path, request.body), ("POST", UPLOAD_SIGN_PATH, body))
        self.assertIn("application/json", request.headers["content-type"])
        self.assertIsNone(request.user)

    def test_a_token_header_resolves_request_user(self) -> None:
        seen: list[Any] = []

        async def sign(request: Request, payload: dict) -> Any:
            seen.append(request.user)
            return {"url": "https://bucket.example/k", "user": request.user}

        app = create_app(auth=Auth(verify=lambda ctx, credentials, mode: "ada"))
        app.hooks.reflux.upload_sign(sign)
        assert app.tokens is not None
        token = app.tokens.mint("ada")
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=b'{"name": "a.txt", "size": 1, "type": "text/plain"}',
                headers={"Content-Type": "application/json", "X-Reflux-Token": token},
            )
        self.assertEqual((status, json.loads(answer)), (200, {"url": "https://bucket.example/k", "user": "ada"}))
        self.assertEqual(seen, ["ada"])

    def test_refusal_shapes_pass_through(self) -> None:
        async def sign(request: Request, payload: dict) -> Any:
            if payload.get("name") == "deny.txt":
                return Response(401, "sign in first")
            return (400, "bad sign request")

        app = self.make_app(sign)
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=b'{"name": "deny.txt", "size": 1, "type": "text/plain"}',
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual((status, answer.decode()), (401, "sign in first"))
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=b'{"name": "other.txt", "size": 1, "type": "text/plain"}',
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual((status, answer.decode()), (400, "bad sign request"))

    def test_a_raising_handler_is_a_500_and_the_server_survives(self) -> None:
        async def sign(request: Request, payload: dict) -> Any:
            raise RuntimeError("no credentials")

        app = self.make_app(sign)
        with _served(app) as served:
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=b'{"name": "a.txt", "size": 1, "type": "text/plain"}',
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual((status, answer.decode()), (500, "the upload sign handler raised"))
            self.assertEqual(served.json(BOOT_PATH), {"upload": {"sign": UPLOAD_SIGN_PATH}})

    def test_method_and_shape_refusals(self) -> None:
        async def sign(request: Request, payload: dict) -> Any:
            return {"url": "https://bucket.example/k"}

        app = self.make_app(sign)
        with _served(app) as served:
            status, _ = served.raw(UPLOAD_SIGN_PATH, method="GET")
            self.assertEqual(status, 405)
            status, answer = served.raw(
                UPLOAD_SIGN_PATH, method="POST", body=b"{", headers={"Content-Type": "application/json"}
            )
            self.assertEqual((status, answer.decode()), (400, "JSON body expected"))
            status, answer = served.raw(
                UPLOAD_SIGN_PATH, method="POST", body=b"[]", headers={"Content-Type": "application/json"}
            )
            self.assertEqual((status, answer.decode()), (400, "the sign request must be a JSON object"))
            status, answer = served.raw(UPLOAD_SIGN_PATH, method="POST", body=b"", headers={})
            self.assertEqual((status, answer.decode()), (400, "the sign request must be a JSON object"))

        # A route sentinel mounted with no handler is an honest 404, like the upload endpoint.
        bare = create_app()
        bare.mount(UPLOAD_SIGN_PATH, SIGN)
        with _served(bare) as served:
            status, answer = served.raw(
                UPLOAD_SIGN_PATH,
                method="POST",
                body=b'{"name": "a.txt", "size": 1, "type": "text/plain"}',
            )
            self.assertEqual((status, answer.decode()), (404, "no upload sign handler"))


if __name__ == "__main__":
    unittest.main()
