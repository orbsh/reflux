#!/usr/bin/env python3
"""Upload gate — a real file chooser, a real upload POST/PUT, a real loom submit.

What it proves (ADR 0074 + ADR 0014 end to end through reflux):
  - the page reads the boot config and installs `hooks.upload` only because the app declared a seam or signer;
  - picking a file posts bytes to the framework's upload endpoint (seam) and the seam's JSON return
    becomes the field record's `value`;
  - with the s3_upload extension the page signs once and PUTs the bytes straight to the returned
    bucket URL, never through reflux; the record's `value` is `{key}`;
  - a loom packs `{tag: record}` and the named handler receives it;
  - a handler refusal (Response 403) / a signer refusal (500) shows in the field and keeps the previous record;
  - an app with no upload seam leaves the field disabled, as Fluxen's contract asks.

    python3 tools/gate_upload.py

Needs the renderer bundle installed (`python3 tools/vendor.py fetch`). Exit code 0 = gate passed.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
import types
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Cdp, console_errors, open_page, report

from reflux import Context, Request, Response, UploadFile, create_app, extensions
from reflux.sdk import h

EXT_ROOT = Path(__file__).resolve().parent.parent / "extensions"


def build_app(*, seam: bool) -> tuple[object, dict]:
    app = create_app()
    state: dict = {"files": {}, "frames": []}

    if seam:

        @app.hooks.reflux.upload
        async def store(request: Request, file: UploadFile):
            if file.name == "bad.txt":
                return Response(403, "not allowed")
            state["files"][file.name] = file
            return {"key": f"k/{file.name}", "size": file.size, "id": file.id, "user": request.user}

    @app.on(app.slot / "upload" / "send")
    def on_send(ctx: Context, frame: dict) -> None:
        state["frames"].append(frame)

    @app.page("/", title="Upload")
    def home(ctx: Context, match):
        return h.frame(
            h.text("Upload", variant="heading-1"),
            h.loom(
                h.upload(tag="doc", id="doc", accept=".txt"),
                h.button("Send"),
                submit=["button"],
                id="upload-form",
                dest={'value': ctx.slot / "upload" / "send"},
            ),
            id="upload-page",
        )

    return app, state


def build_direct_app() -> tuple[object, dict]:
    """A page whose upload field signs and then PUTs straight to a bucket (outer loop)."""
    app = create_app()
    state: dict = {"signs": [], "puts": [], "frames": []}

    def put_object(request: Request):
        if request.method != "PUT":
            return Response(405, "PUT only")
        key = (request.query.get("key") or [""])[0]
        state["puts"].append(
            {
                "key": key,
                "body": request.body,
                "content_type": request.headers.get("content-type"),
            }
        )
        return Response(200, "")

    app.mount("/bucket-put", put_object)

    class FakeClient:
        def generate_presigned_url(self, method: str, Params: dict, ExpiresIn: int) -> str:
            state["signs"].append(
                {"method": method, "params": dict(Params), "expires": ExpiresIn}
            )
            if "bad-direct" in Params["Key"]:
                raise RuntimeError("sign refused")
            return "/bucket-put?key=" + quote(Params["Key"], safe="")

    fake = types.ModuleType("boto3")
    fake.client = lambda service, **kwargs: FakeClient()  # type: ignore[attr-defined]
    saved = sys.modules.get("boto3")
    sys.modules["boto3"] = fake
    for name in list(sys.modules):
        if name == "reflux_ext_s3_upload" or name.startswith("reflux_ext_s3_upload."):
            sys.modules.pop(name, None)
    extensions.load(
        app,
        roots=[EXT_ROOT],
        enabled=["s3_upload"],
        settings={
            "extension": {
                "s3_upload": {
                    "bucket": "gate-bucket",
                    "prefix": "direct",
                    "require_user": False,
                }
            }
        },
        strict=True,
    )
    if saved is None:
        sys.modules.pop("boto3", None)
    else:
        sys.modules["boto3"] = saved

    @app.on(app.slot / "upload" / "send")
    def on_send(ctx: Context, frame: dict) -> None:
        state["frames"].append(frame)

    @app.page("/", title="Upload")
    def home(ctx: Context, match):
        return h.frame(
            h.text("Upload", variant="heading-1"),
            h.loom(
                h.upload(tag="doc", id="doc", accept=".txt"),
                h.button("Send"),
                submit=["button"],
                id="upload-form",
                dest={'value': ctx.slot / "upload" / "send"},
            ),
            id="upload-page",
        )

    return app, state


def wait_for(predicate, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def pick_file(cdp: Cdp, path: Path) -> None:
    """Choose a file through CDP's file-input API (the browser's own change event follows)."""
    cdp.call("DOM.enable")
    root = cdp.call("DOM.getDocument", depth=1)["root"]["nodeId"]
    node = cdp.call("DOM.querySelector", nodeId=root, selector=".upload input[type=file]")
    if not node.get("nodeId"):
        raise RuntimeError("no upload file input on the page")
    cdp.call("DOM.setFileInputFiles", files=[str(path)], nodeId=node["nodeId"])


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="reflux-upload-gate-"))
    good = tmp / "note.txt"
    good.write_bytes(b"hello upload")
    bad = tmp / "bad.txt"
    bad.write_bytes(b"nope")
    direct = tmp / "direct.txt"
    direct.write_bytes(b"hello direct")
    bad_direct = tmp / "bad-direct.txt"
    bad_direct.write_bytes(b"nope")
    checks: list[tuple[str, bool, str]] = []
    app, state = build_app(seam=True)
    try:
        with open_page(path="/", app=app, settle=0.5) as (cdp, _base):
            pick_file(cdp, good)
            arrived = wait_for(lambda: "note.txt" in state["files"])
            file = state["files"].get("note.txt")
            checks.append((
                "picking a file posts its bytes to the upload seam",
                bool(arrived and file is not None and file.body == b"hello upload" and file.id == "doc"),
                f"file={file!r}",
            ))
            shown = wait_for(lambda: "note.txt" in str(cdp.eval("document.body.innerText")))
            checks.append((
                "the field shows the uploaded record",
                bool(shown and cdp.eval("!!document.querySelector('.upload-file')")),
                f"text={cdp.eval('document.body.innerText')!r}",
            ))

            cdp.click_js(
                "Array.from(document.querySelectorAll('button')).find((b) => b.innerText.trim() === 'Send')"
            )
            sent = wait_for(lambda: bool(state["frames"]))
            frame = state["frames"][0] if state["frames"] else {}
            data = (frame.get("data") or {}).get("doc") if isinstance(frame.get("data"), dict) else None
            packed = (
                isinstance(data, dict)
                and data.get("name") == "note.txt"
                and isinstance(data.get("value"), dict)
                and data["value"].get("key") == "k/note.txt"
                and data["value"].get("id") == "doc"
                and data["value"].get("size") == len(b"hello upload")
            )
            checks.append((
                "the loom packs the record and the handler receives it",
                bool(sent and packed),
                f"dest={frame.get('dest')!r} data={data!r}",
            ))

            pick_file(cdp, bad)
            refused = wait_for(
                lambda: "not allowed" in str(cdp.eval("document.querySelector('.upload-error')?.innerText || ''"))
            )
            still = str(cdp.eval("document.querySelector('.upload-file')?.innerText || ''"))
            checks.append((
                "a handler refusal shows in the field and keeps the previous record",
                bool(refused and "note.txt" in still),
                f"error={cdp.eval('document.querySelector(\".upload-error\")?.innerText || \"\"')!r} file={still!r}",
            ))

            # Chromium logs any non-2xx XHR as a "Failed to load resource" error; the 403 is the
            # refusal this check just asked for, so only that line is filtered — anything else fails.
            errors = [
                e for e in console_errors(cdp)
                if "status of 403" not in e
            ]
            checks.append(("zero console errors", not errors, "none" if not errors else str(errors)))

        # The direct-upload path (ADR 0014): the page signs once, then PUTs the bytes straight to
        # the bucket's URL; reflux's upload endpoint does not exist on this app.
        direct_app, direct_state = build_direct_app()
        with open_page(path="/", app=direct_app, settle=0.5) as (cdp, _base):
            pick_file(cdp, direct)
            arrived = wait_for(lambda: bool(direct_state["puts"]))
            put = direct_state["puts"][0] if direct_state["puts"] else {}
            sign = direct_state["signs"][0] if direct_state["signs"] else {}
            params = sign.get("params") or {}
            key = params.get("Key", "")
            shown = wait_for(lambda: "direct.txt" in str(cdp.eval("document.body.innerText")))
            checks.append((
                "picking a file signs once and PUTs its bytes straight to the bucket target",
                bool(
                    arrived
                    and sign.get("method") == "put_object"
                    and sign.get("expires") == 600
                    and params.get("Bucket") == "gate-bucket"
                    and params.get("ContentType") == "text/plain"
                    and key.startswith("direct/")
                    and key.endswith("-direct.txt")
                    and put.get("key") == key
                    and put.get("body") == b"hello direct"
                    and put.get("content_type") == "text/plain"
                    and shown
                ),
                f"sign={sign!r} put={put!r} shown={shown!r}",
            ))

            cdp.click_js(
                "Array.from(document.querySelectorAll('button')).find((b) => b.innerText.trim() === 'Send')"
            )
            sent = wait_for(lambda: bool(direct_state["frames"]))
            frame = direct_state["frames"][0] if direct_state["frames"] else {}
            data = (frame.get("data") or {}).get("doc") if isinstance(frame.get("data"), dict) else None
            checks.append((
                "the loom packs the direct record value",
                bool(
                    sent
                    and isinstance(data, dict)
                    and data.get("name") == "direct.txt"
                    and data.get("value") == {"key": key}
                ),
                f"dest={frame.get('dest')!r} data={data!r}",
            ))

            pick_file(cdp, bad_direct)
            refused = wait_for(
                lambda: "upload failed: HTTP 500"
                in str(cdp.eval("document.querySelector('.upload-error')?.innerText || ''"))
            )
            forced_error = str(
                cdp.eval("document.querySelector('.upload-error')?.innerText || ''")
            )
            still = str(cdp.eval("document.querySelector('.upload-file')?.innerText || ''"))
            checks.append((
                "a signer refusal shows in the field and keeps the previous record",
                bool(refused and "direct.txt" in still),
                f"error={forced_error!r} file={still!r}",
            ))

            errors = [e for e in console_errors(cdp) if "status of 500" not in e]
            checks.append((
                "zero console errors (direct)",
                not errors,
                "none" if not errors else str(errors),
            ))

        # An app that declares no seam: the boot config says null, no hook is installed, and the
        # renderer keeps the control disabled (Fluxen ADR 0074's absent-hook behaviour).
        bare, _state = build_app(seam=False)
        with open_page(path="/", app=bare, settle=0.5) as (cdp, _base):
            disabled = cdp.eval(
                "(() => { const b = document.querySelector('.upload-choose'); "
                "return b ? b.hasAttribute('disabled') : null; })()"
            )
            checks.append((
                "no upload seam means no hook: the choose button is disabled",
                disabled is True,
                f"disabled={disabled!r}",
            ))
            errors = console_errors(cdp)
            checks.append(("zero console errors (no seam)", not errors, "none" if not errors else str(errors)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return report(checks, gate="UPLOAD GATE")


if __name__ == "__main__":
    sys.exit(main())
