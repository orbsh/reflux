"""A tree: the path is the hierarchy, and folding is the client's business.

This page declares six flat paths — `src`, `src/main.rs`, `src/lib.rs`, `docs`, `docs/README.md`,
`Cargo.toml` — and the tree reads the depth out of them: nesting in the wire format is not required,
one path is one row, and `a/b` is a child of `a`. Folding and unfolding never reach the server; they
change the renderer's own `collapsed` set.

The other half is `tools/gate_tree.py`. What that gate proves is that **a row nobody touched is the
same DOM node after a fold and an unfold**, so six rows are enough: the row count changes, the
identity does not, and the order comes from the paths.
"""

from __future__ import annotations

from typing import Any

from reflux import Context
from reflux.sdk import h
from reflux.sdk.types import Accrete

PAGE = "/tree"

# Flat paths, in drawing order. `src` closes over the two files under it.
FILES = ("src", "src/main.rs", "src/lib.rs", "docs", "docs/README.md", "Cargo.toml")


def register(app: Any) -> None:
    @app.page(PAGE, title="Tree")
    def tree_page(ctx: Context, match) -> Accrete:
        return h.frame(
            h.text("Tree", variant="heading-1", id="tree-title"),
            h.text(
                "Folding only changes the renderer's own set: the subtree leaves, every other row stays put.",
                variant="muted",
                id="tree-blurb",
            ),
            h.tiles(
                *(
                    h.entry(
                        # The label is the entry's own content; the path is its id.
                        h.text(path.rsplit("/", 1)[-1], id=f"label-{path.replace('/', '-')}"),
                        id=path,
                    )
                    for path in FILES
                ),
                tree=True,
                guides=True,
                id="filetree",
            ),
            id="tree-page",
        )
