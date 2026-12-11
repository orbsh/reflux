"""The log surface: one configuration, two channels.

Logging is the host's, not an extension point's. Every record has the same shape — an event name and
a flat dictionary of fields — and each channel decides how to say it:

- **console**: coloured text on stdout, one line per record, for a person watching a terminal;
- **json**: structlog's renderer, to a file or to a callable that writes it somewhere else (a
  stream, a queue, a data backend).

Both channels read the same shaped dictionary, so a field added once appears in both. A deployment
calls `configure()` (or `configure_from(section)`) once, at the entry; nothing else configures
logging, and an application does not get its own format.

    from reflux import logs
    logs.configure("info", console=True, json="logs/reflux.jsonl")

    logs.event("page.draw", path="/", duration_ms=3.1)

The console line is `13:04:05 INFO     page.draw  path=/ duration_ms=3.1`; the JSON line is the same
dictionary with a timestamp and a level, rendered by structlog. Records are emitted through the
`reflux` logger with `data` as the extra key, so an application that already has a logging setup can
route them wherever it likes — but the framework does not depend on that being done.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable, Mapping
from typing import Any, TextIO

import structlog

LOGGER_NAME = "reflux"

_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}

_DIM = "\x1b[2m"
_BOLD = "\x1b[1m"
_RESET = "\x1b[0m"
_BY_LEVEL = {
    "debug": "\x1b[2m",
    "info": "\x1b[36m",
    "warning": "\x1b[33m",
    "error": "\x1b[31m",
    "critical": "\x1b[35m",
}

# One stamp and one renderer, applied to the same dictionary by the JSON channel. Both come from
# structlog: the format (ISO 8601, UTC) and the escaping are its decisions, not a hand-written copy.
_stamp = structlog.processors.TimeStamper(fmt="iso", utc=True)
_render_json = structlog.processors.JSONRenderer(ensure_ascii=False)

logger = logging.getLogger(LOGGER_NAME)
logger.addHandler(logging.NullHandler())
# The framework owns its own channels: without this, a deployment that called `basicConfig` would get
# every record twice (once through our handler, once through the root logger's).
logger.propagate = False


def event(name: str, *, level: str = "info", **fields: Any) -> None:
    """Emit one record: the event name, and its fields as a flat dictionary.

    The name is the vocabulary (`page.draw`, `ext.dispatch`), not a sentence — `fields` carries what
    happened. Field values should be short and JSON-able; a formatter renders them, it does not
    summarise them.
    """
    logger.log(_LEVELS[level.lower()], name, extra={"data": fields})


def shaped(record: logging.LogRecord) -> dict[str, Any]:
    """The dictionary both channels read: event, level, timestamp, then the record's fields."""
    event_dict = {"event": record.getMessage(), "level": record.levelname.lower()}
    data = getattr(record, "data", None)
    if data:
        event_dict.update(data)
    return _stamp(None, record.levelname.lower(), event_dict)


class _Console(logging.Formatter):
    """One line per record: time, level, event name, then `key=value` pairs."""

    def __init__(self, colors: bool) -> None:
        super().__init__()
        self.colors = colors

    def format(self, record: logging.LogRecord) -> str:
        level = record.levelname.lower()
        when = self.formatTime(record, "%H:%M:%S")
        data = getattr(record, "data", None) or {}
        tail = " ".join(f"{key}={_short(value)}" for key, value in data.items())
        if not self.colors:
            return f"{when} {level:<8} {record.getMessage()}" + (f"  {tail}" if tail else "")
        paint = _BY_LEVEL.get(level, "")
        line = f"{_DIM}{when}{_RESET} {paint}{level:<8}{_RESET} {_BOLD}{record.getMessage()}{_RESET}"
        return line + (f"  {_DIM}{tail}{_RESET}" if tail else "")


class _Json(logging.Formatter):
    """One JSON line per record, rendered by structlog."""

    def format(self, record: logging.LogRecord) -> str:
        return _render_json(None, record.levelname.lower(), shaped(record))


class _Sink(logging.Handler):
    """Hand the shaped dictionary to a deployment's own writer (a queue, a socket, a data backend)."""

    def __init__(self, sink: Callable[[dict[str, Any]], None], level: int) -> None:
        super().__init__(level)
        self.sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.sink(shaped(record))
        except Exception:  # noqa: BLE001 - a broken sink must not take the request down
            self.handleError(record)


def _own(handler: logging.Handler) -> logging.Handler:
    """Mark a handler as ours, so the next `configure` replaces it instead of stacking another."""
    handler._reflux = True
    return handler


def _short(value: Any, limit: int = 200) -> str:
    """A field value as one short line: strings as themselves, everything else boxed by its own repr."""
    if isinstance(value, str):
        text = value
    else:
        try:
            import json as _json

            text = _json.dumps(value, ensure_ascii=False, default=str)
        except Exception:  # noqa: BLE001 - anything the encoder refuses is still worth a line
            text = repr(value)
    text = " ".join(text.split())  # a newline in a field would split the console line
    return text if len(text) <= limit else f"{text[:limit]}…"


def configure(
    level: str = "info",
    *,
    console: bool | Mapping[str, Any] | None = True,
    json: str | os.PathLike | TextIO | Mapping[str, Any] | None = None,
    sink: Callable[[dict[str, Any]], None] | None = None,
    colors: bool | None = None,
) -> None:
    """Set the host's log format, once.

    `console` is the coloured text channel (`True`, or `{"level": "debug", "colors": False}`);
    `json` is the structured channel, either a path, a writable stream, or
    `{"path"|"stream": …, "level": …}`; `sink` receives the shaped dictionary. Calling this again
    replaces the previous channels — it does not add a second copy of each.

    `colors=None` decides by the stream: colours only for a terminal, and never when `NO_COLOR` is
    set — read here, once, because the environment is a startup fact. `colors=True` forces them, for
    a deployment writing to a pager or a file that wants them.
    """
    for handler in list(logger.handlers):
        if getattr(handler, "_reflux", False):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(_LEVELS[level.lower()])

    attached = 0
    if console:
        options = dict(console) if isinstance(console, Mapping) else {}
        stream = options.get("stream") or sys.stdout
        want = options.get("colors", colors)
        handler = logging.StreamHandler(stream)
        handler.setFormatter(_Console(_uses_color(stream, want)))
        handler.setLevel(_LEVELS[str(options.get("level", level)).lower()])
        logger.addHandler(_own(handler))
        attached += 1

    if json:
        options = dict(json) if isinstance(json, Mapping) else {}
        target = options.get("path", json if not isinstance(json, Mapping) else None)
        stream = options.get("stream")
        if stream is not None:
            handler = logging.StreamHandler(stream)
        elif target is not None:
            # FileHandler opens and closes the file with the handler: configuring again closes the
            # previous one instead of leaking it until exit.
            handler = logging.FileHandler(target, encoding="utf-8")
        else:
            raise TypeError("logs.configure(json=...): needs a path or a stream")
        handler.setFormatter(_Json())
        handler.setLevel(_LEVELS[str(options.get("level", level)).lower()])
        logger.addHandler(_own(handler))
        attached += 1

    if sink is not None:
        logger.addHandler(_own(_Sink(sink, _LEVELS[level.lower()])))
        attached += 1

    if not attached:
        # No channel is a legal state (silence), and it must not fall through to the root logger's
        # last resort: one NullHandler keeps the library quiet on purpose.
        logger.addHandler(logging.NullHandler())


def configure_from(section: Mapping[str, Any] | None) -> None:
    """`configure` from a deployment's config section: the same keys, and no others.

    Unknown keys are refused rather than ignored — a typo in a log section is the kind of mistake
    that shows up as "the logs are missing" hours later.
    """
    if section is None:
        return configure()
    options = dict(section)
    level = options.pop("level", "info")
    console = options.pop("console", True)
    json = options.pop("json", None)
    sink = options.pop("sink", None)
    colors = options.pop("colors", None)
    if options:
        raise TypeError(f"logs: unknown key(s) {', '.join(sorted(options))}")
    configure(level, console=console, json=json, sink=sink, colors=colors)


def _uses_color(stream: Any, wanted: bool | None) -> bool:
    if wanted is not None:
        return bool(wanted)
    if os.environ.get("NO_COLOR"):
        return False
    return bool(getattr(stream, "isatty", lambda: False)())