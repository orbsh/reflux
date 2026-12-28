#!/usr/bin/env python3
"""T10's gate: the same specification, a second language, the same bytes.

    python3 tools/gate_t10.py

The claim under test is narrow and checkable: the Rust SDK (`sdks/rust/`) is generated from the same
schema and profile as the Python SDK, so a frame it builds is **byte for byte** the frame Python
builds. Not "structurally equivalent", not "parses to the same object" — the same bytes, in the same
key order, with the same values.

Five turns, the reference app's own shapes:

  echo · add row · remove row · login surface · page turn (structure + two seeded rows)

Those are the same five `tools/measure.py` weighs, so the byte counts in `docs/PERF.md` double as the
expected sizes here.

The comparison is on **compact** JSON (no spaces around `:` and `,`). Whitespace is not part of the
contract — `App.send` writes Python's `json.dumps` default spacing and the renderer parses JSON — so
both sides are normalised to compact form before comparing. Key order and values are the contract.

Requires `cargo`; the first run needs crates.io reachable (serde_json, with `preserve_order`).
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CRATE = ROOT / "sdks" / "rust"
SESSION = "measure1"


def compact(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def python_turns() -> list[tuple[str, dict]]:
    """The reference app's turns, built with the Python SDK."""
    sys.path.insert(0, str(ROOT))
    import examples.zh.demo_app as demo
    from reflux import wire
    from reflux.sdk import h
    from reflux.sdk.types import Source

    return [
        ("echo", wire.draw(wire.set("echo", h.text("hello")))),
        (
            "add row",
            wire.draw(wire.append("rows", demo.row_node("第 4 行", "row-4"))),
        ),
        ("remove row", wire.draw(wire.remove("rows", "row-1"))),
        # One row to the head of its list: the same id, no new node (ADR 0040).
        ("move row", wire.draw(wire.move("rows", "row-3", -1))),
        (
            # The refused login surface: a real frame the app produces (its `view` seam), and a
            # deterministic one — which the old "form submit" turn is not any more, since a login
            # answer now carries a freshly minted token.
            "login surface",
            # `demo_view` is a coroutine (a view may await): the gate drives it, it never sends it.
            wire.draw(wire.set("auth", asyncio.run(demo.demo_view(_ctx(), "refused")))),
        ),
        (
            "page turn",
            wire.draw(
wire.create(*_page_nodes("/")),  # the app's own page root: markers and all
                *[wire.append("rows", demo.row_node(text, row_id)) for row_id, text in demo.SEED_ROWS]),
        ),
        # The second page, through the same sugar: it proves `markers.page` on both sides and
        # covers a page whose node mix is not the reference page's.
        ("about page", wire.draw(wire.create(*_page_nodes("/about")))),
        # The `local` scope and its `path` rider: a client-side slot, addressed one level in.
        (
            "local binding",
            wire.draw(
wire.create(h.frame(h.text(source=Source(slot="chan", scope="local", path="$.data"), id="local-echo"), id="root"))),
        ),
    ]


def _ctx():
    """A delivery with no device: these frames are built and compared, never sent."""
    import examples.zh.demo_app as demo

    return demo.app.context(None)


def _page_nodes(path: str) -> list[dict]:
    """The nodes the app sends for `path`: its route, drawn once into a fake device."""
    import examples.zh.demo_app as demo
    from tests.fakes import page_nodes

    return page_nodes(demo.app, path)


def rust_frames() -> list[bytes]:
    """`cargo run --bin frames` — the same turns, built by the Rust SDK."""
    out = subprocess.run(
        ["cargo", "run", "--quiet", "--bin", "frames"],
        cwd=CRATE,
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        tail = out.stderr.decode(errors="replace").strip().splitlines()[-12:]
        raise SystemExit("`cargo run --bin frames` failed:\n  " + "\n  ".join(tail))
    return [line.encode("utf-8") for line in out.stdout.decode("utf-8").splitlines() if line.strip()]


def first_difference(left: bytes, right: bytes) -> str:
    """Where two JSON texts part ways, with a little context on both sides."""
    offset = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), min(len(left), len(right)))
    start = max(0, offset - 40)
    return (
        f"first difference at byte {offset} (python {len(left)} B, rust {len(right)} B)\n"
        f"    python: …{left[start:offset + 40].decode('utf-8', 'replace')}…\n"
        f"    rust  : …{right[start:offset + 40].decode('utf-8', 'replace')}…"
    )


def main() -> int:
    checks: list[tuple[str, bool, str]] = []
    expected = python_turns()
    actual = rust_frames()

    if len(actual) != len(expected):
        print(f"FAIL: rust printed {len(actual)} frames, python built {len(expected)}")
        return 1

    for (label, frame), got in zip(expected, actual):
        want = compact(frame)
        ok = want == got
        checks.append((label, ok, f"{len(want)} B" if ok else first_difference(want, got)))

    # The frames are distinct turns, not the same frame N times: a green run that compared a
    # constant against itself would prove nothing.
    distinct = len({bytes(got) for got in actual}) == len(actual)
    checks.append((f"{len(actual)} distinct frames", distinct, f"{len(set(actual))} unique of {len(actual)}"))

    for index, (label, ok, detail) in enumerate(checks, 1):
        print(f"[{index}/{len(checks)}] {'PASS' if ok else 'FAIL'}  {label}: {detail}")
    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\nT10 GATE {'PASSED' if passed == len(checks) else 'FAILED'} — {passed}/{len(checks)} checks")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())