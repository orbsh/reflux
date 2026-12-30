"""reflux's Python SDK: accrete's wire types, generated from the schema, plus reflux's profile.

    from reflux.sdk import frame, text, input, loom, parse, dump
    from reflux.sdk import h                 # the same builders, under the front-end name
    from reflux.sdk import markers

- `types` / `builders` are generated (`python3 tools/gen_sdk.py`) — never edit them.
- `markers` is hand-written: the page's two reserved ids (`reflux:path`, `reflux:title`) and the
  `page()` that puts them in front of a page. It is not the vocabulary — the spec does not know the
  words `path` or `title` — so it is not generated either.
- `profile` is reflux's selection over that vocabulary, read from `profile/profile.json`.
- `parse` validates a node; `dump` turns a built node back into the wire's dict.
- `h` is the vocabulary under its front-end name: `h.frame(...)` for a page written by hand,
  `h.node(('frame', props, children))` for a page that is data. Same builders, no second dialect.

The constructors are named after the wire's own `type` values, because the vocabulary has exactly
one source: `frame`, `text`, `input`, `tiles`, … Nothing here invents a second name for a node.
"""

from __future__ import annotations

from . import h, markers, profile
from ._parse import Sink, Source, dump, parse
from .builders import *
from .builders import __all__ as _builders
from .types import *

# The builder names are the SDK's surface; they are spliced in at the end, so the list as a whole
# cannot be alphabetised or read as string literals.
__all__ = [  # noqa: PLE0604
    "parse",
    "dump",
    "Source",
    "Sink",
    "profile",
    "markers",
    "h",
    *_builders,
]