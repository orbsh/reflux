#!/usr/bin/env python3
"""Tree gate — a tree's rows keep their nodes while the row set changes.

What only a browser can answer about `tree`: that a flat list of paths draws as a hierarchy, that a
twisty folds its subtree without touching anything else, and — the reason this gate exists — that a
row nobody acted on is still the **same DOM node** after a fold and an unfold.

That last one is the renderer's keyed list. Rebuilding the rows on every pass draws the same picture
and passes a text check, so the check is a mark on the node itself (`dataset.kept`): a rebuilt row is
a new element and the mark is gone.

    python3 tools/gate_tree.py

Exit code 0 = gate passed.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the example package

from cdp import console_errors, open_page, report

from examples.zh import demo_app as example

PAGE = "/tree"
ROWS = "#filetree .tree-row"

# The page's six paths, in drawing order (examples/zh/demo_tree.py).
ORDER = ["src", "main.rs", "lib.rs", "docs", "README.md", "Cargo.toml"]


def wait_for(probe, timeout: float = 20.0, step: float = 0.15):
    """Poll a probe until it is truthy (or the deadline passes, and it answers once more)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = probe()
        if value:
            return value
        time.sleep(step)
    return probe()


def rows(cdp) -> int:
    return int(cdp.eval(f"document.querySelectorAll('{ROWS}').length") or 0)


def labels(cdp) -> list[str]:
    return list(
        cdp.eval(
            f"[...document.querySelectorAll('{ROWS} .tree-label')].map(e => e.innerText.trim())"
        )
        or []
    )


def marked(cdp) -> bool:
    """Is the marked row still the element it was marked on?"""
    return bool(
        cdp.eval(f"[...document.querySelectorAll('{ROWS}')].some(r => r.dataset.kept === '1')")
    )


def browser_phase() -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []
    with open_page(app=example.app, path=PAGE, settle=0.6) as (cdp, _base):
        drawn = wait_for(lambda: rows(cdp) == len(ORDER))
        checks.append(
            (
                "six paths draw as six rows, in drawing order",
                bool(drawn),
                f"rows={rows(cdp)} labels={labels(cdp)}",
            )
        )
        if not drawn:
            checks.append(("the page logged no console errors", not console_errors(cdp), ""))
            return checks

        # A row's depth is its path's, not its index's: `src/main.rs` sits one level in.
        level = cdp.eval(
            f"[...document.querySelectorAll('{ROWS}')].map(r => r.getAttribute('aria-level')).join(',')"
        )
        checks.append(
            (
                "the depth comes from the path",
                level == "1,2,2,1,2,1",
                f"aria-level={level!r}",
            )
        )

        # Mark the last row — `Cargo.toml`, a root nobody folds — then fold and unfold `src`.
        marked_ok = cdp.eval(
            f"(() => {{const rs = [...document.querySelectorAll('{ROWS}')];"
            " const row = rs[rs.length - 1]; row.dataset.kept = '1';"
            " return row.innerText.trim();})()"
        )
        checks.append(("a row takes a mark", marked_ok == "Cargo.toml", f"marked={marked_ok!r}"))

        folded = cdp.eval(
            f"(() => {{const rs = [...document.querySelectorAll('{ROWS}')];"
            " const twisty = rs[0].querySelector('.tree-twisty');"
            " if (!twisty) return ''; twisty.click(); return 'clicked';})()"
        )
        shrank = wait_for(lambda: rows(cdp) == 4)
        checks.append(
            (
                "a twisty folds its subtree and only its subtree",
                folded == "clicked" and bool(shrank),
                f"rows={rows(cdp)} labels={labels(cdp)}",
            )
        )

        checks.append(
            (
                "the rows that stayed are the nodes they were",
                marked(cdp),
                "the marked row came back as a new element" if not marked(cdp) else "kept",
            )
        )

        expanded = cdp.eval(
            f"(() => {{const rs = [...document.querySelectorAll('{ROWS}')];"
            " const twisty = rs[0].querySelector('.tree-twisty');"
            " if (!twisty) return ''; twisty.click(); return 'clicked';})()"
        )
        grew = wait_for(lambda: rows(cdp) == len(ORDER))
        checks.append(
            (
                "unfolding brings the subtree back",
                expanded == "clicked" and bool(grew) and labels(cdp) == ORDER,
                f"rows={rows(cdp)} labels={labels(cdp)}",
            )
        )

        checks.append(
            (
                "and the untouched row is still the same node",
                marked(cdp),
                "kept" if marked(cdp) else "the marked row was rebuilt",
            )
        )

        errors = console_errors(cdp)
        checks.append(("the page logged no console errors", not errors, f"errors={errors[:2]}"))
    return checks


def main() -> int:
    return report(browser_phase(), gate="TREE GATE")


if __name__ == "__main__":
    raise SystemExit(main())
