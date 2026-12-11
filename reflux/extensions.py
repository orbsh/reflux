"""Loading extensions: a manifest, a package import, and the config an extension sees.

The loader is a function, not a singleton. It takes the app it fills, the roots to look in, and the
names to load; it returns what happened. Nothing is remembered between calls, so two apps in one
process load their own sets, and a test needs no `reset()`.

    from reflux.extensions import load

    infos = load(app, roots=["extensions", "…/builtin"], enabled=["core", "layout", "chat"],
                 required=["core"])

Four rules, and they are the whole of the loader (ADR 0008 §2.7):

- **the whitelist is the order**: `enabled` names are loaded in the given order, and registration
  order is what breaks a priority tie at the hook table. No directory discovery.
- **a package, not a file**: the entry is imported with its own directory on the package path, so
  `from .page import …` works and two extensions may both have `page.py` without colliding.
- **a failed extension leaves nothing behind**: its hooks are rolled back and its modules are
  removed from `sys.modules`. Registrations that are not hooks (a page, a mount) are not undone —
  those belong to the app, and an extension that half-registered them is a bug to see, not to hide.
- **`required` is a different promise from `strict`**: a failed required extension always stops the
  load, while `strict=False` isolates an optional one and says so in the log and in the result.

Each extension sees an `ExtensionAPI`: its own name and namespace, its merged config
(`api.config(Model)` validates it), the hook table (with `ext=` already filled in), and the live app
— so a page is registered on the app it will be served by, not collected for later.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import logs

API_VERSION = 1

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_ENTRY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_./-]*\.py$")


@dataclass(frozen=True, slots=True)
class ExtensionManifest:
    """`ext.toml`: identity, how to import it, and the defaults of its config."""

    name: str
    namespace: str
    api: int
    entry: str
    directory: Path
    setting: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dir(cls, directory: str | Path) -> "ExtensionManifest":
        directory = Path(directory)
        path = directory / "ext.toml"
        if not path.is_file():
            raise ValueError(f"no ext.toml in {directory}")
        with path.open("rb") as handle:
            data = tomllib.load(handle)

        name = str(data.get("name") or "").strip()
        namespace = str(data.get("namespace") or name).strip()
        api = int(data.get("api", 0))
        entry = str(data.get("entry") or "extension.py").strip()
        setting = data.get("setting") or {}

        if not _NAME_RE.fullmatch(name):
            raise ValueError(f"illegal extension name {name!r}: lowercase letters, digits, underscore")
        if name != directory.name:
            raise ValueError(f"manifest name={name!r} does not match its directory {directory.name!r}")
        if not _NAME_RE.fullmatch(namespace):
            raise ValueError(f"illegal namespace {namespace!r}")
        if api != API_VERSION:
            raise ValueError(f"unsupported extension api {api} (this reflux speaks {API_VERSION})")
        if not _ENTRY_RE.fullmatch(entry) or ".." in Path(entry).parts:
            raise ValueError(f"illegal entry {entry!r}")
        if not (directory / entry).is_file():
            raise ValueError(f"entry does not exist: {directory / entry}")
        if not isinstance(setting, dict):
            raise ValueError("[setting] must be a table")

        return cls(
            name=name,
            namespace=namespace,
            api=api,
            entry=entry,
            directory=directory,
            setting=dict(setting),
        )


@dataclass(frozen=True, slots=True)
class ExtensionInfo:
    """What a load did with one name: the answer the caller keeps and `/inspect` serves."""

    name: str
    status: str  # loaded | failed | skipped
    namespace: str = ""
    path: str = ""
    error: str = ""
    load_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "namespace": self.namespace,
            "path": self.path,
            "error": self.error,
            "load_ms": self.load_ms,
        }


class ExtensionAPI:
    """What one extension is handed: its identity, its config, and the app it fills.

    `hook` fills in `ext=` so every record names who registered; `dispatch` is the same table's
    dispatcher; `config(Model)` merges and validates in one step. `app` is the live app, which is
    the whole point of loading after the app exists (ADR 0008 §2.4).
    """

    __slots__ = ("name", "namespace", "directory", "manifest", "_app", "_raw")

    def __init__(
        self,
        *,
        name: str,
        namespace: str,
        directory: Path,
        manifest: ExtensionManifest,
        app: Any,
        config: Mapping[str, Any],
    ) -> None:
        self.name = name
        self.namespace = namespace
        self.directory = directory
        self.manifest = manifest
        self._app = app
        self._raw = dict(config)

    @property
    def app(self) -> Any:
        """The app being filled — pages, islands and mounts are registered here, now."""
        return self._app

    @property
    def raw_config(self) -> dict[str, Any]:
        """The merged config, before any model validated it."""
        return dict(self._raw)

    def config(self, model: Callable[..., Any]) -> Any:
        """`model(**merged)` — a pydantic model, or anything else that validates by keyword."""
        try:
            return model(**self._raw)
        except Exception as error:  # noqa: BLE001 - the extension's config is its own contract
            raise ValueError(f"extension {self.name!r}: invalid config: {error}") from error

    def hook(
        self,
        name: str,
        fn: Callable[..., Any] | None = None,
        *,
        priority: int = 100,
        exclusive: bool = False,
        log_fields: Sequence[str] = (),
        log_result: bool = False,
    ) -> Any:
        """Register a handler for `name`, recorded as this extension's."""
        return self._app.hooks.add(
            name,
            fn,
            priority=priority,
            ext=self.name,
            exclusive=exclusive,
            log_fields=tuple(log_fields),
            log_result=log_result,
        )

    async def dispatch(self, name: str, event: Any, **kwargs: Any) -> list[Any]:
        """Run the round at `name` — usually a point this extension declared itself."""
        return await self._app.hooks.dispatch(name, event, **kwargs)

    def log(self, event: str, *, level: str = "info", **fields: Any) -> None:
        """One record through the host's channels, tagged with this extension's name."""
        logs.event(event, level=level, extension=self.name, **fields)


def load(
    app: Any,
    *,
    roots: Sequence[str | Path],
    enabled: Sequence[str],
    required: Sequence[str] = (),
    disabled: Sequence[str] = (),
    strict: bool = False,
    settings: Mapping[str, Any] | None = None,
    read_config: Callable[[Path, ExtensionManifest], Mapping[str, Any]] | None = None,
    api_factory: Callable[..., ExtensionAPI] | None = None,
) -> list[ExtensionInfo]:
    """Load `enabled` (in order) from `roots` into `app`, and say what happened.

    `settings` is the host's own config tree: an `[extension.<name>]` table there overrides the
    manifest's `[setting]` defaults, and `read_config(directory, manifest)` is how a host whose
    config files are KDL or YAML supplies one extension's own section. reflux parses exactly one
    file format — `ext.toml` — and nothing else.

    `api_factory(**kwargs)` is how an app extends what an extension is handed: the loader calls it
    with `name`, `namespace`, `directory`, `manifest`, `app` and `config`, and expects an
    `ExtensionAPI` back. An app passes `functools.partial(MyAPI, extra=…)`; the mechanism stays one
    shape while the surface stays the app's.
    """
    started = time.perf_counter()
    roots = tuple(Path(root) for root in roots)
    disabled_names = set(disabled)
    required_names = set(required)
    host_tables = _host_tables(settings)
    infos: list[ExtensionInfo] = []
    namespaces: dict[str, str] = {}
    seen: set[str] = set()

    for name in enabled:
        if name in seen:
            continue
        seen.add(name)
        if name in disabled_names:
            infos.append(ExtensionInfo(name=name, status="skipped", error="disabled"))
            continue

        directory: Path | None = None
        try:
            directory = _find(name, roots)
            info = _load_one(
                app,
                name=name,
                directory=directory,
                namespaces=namespaces,
                host_table=host_tables.get(name, {}),
                read_config=read_config,
                api_factory=api_factory,
            )
        except Exception as error:  # noqa: BLE001 - isolation is the point of the loader
            logs.event(
                "ext.load.failed",
                level="error",
                extension=name,
                path=str(directory) if directory is not None else "",
                error=str(error),
            )
            infos.append(
                ExtensionInfo(
                    name=name,
                    status="failed",
                    path=str(directory) if directory is not None else "",
                    error=str(error),
                )
            )
            if strict or name in required_names:
                app.extensions = list(infos)
                raise
            continue

        infos.append(info)

    missing = sorted(name for name in required_names if name not in {info.name for info in infos if info.status == "loaded"})
    if missing:
        app.extensions = list(infos)
        raise RuntimeError(f"required extension(s) did not load: {', '.join(missing)}")

    app.extensions = list(infos)
    logs.event(
        "ext.loads",
        loaded=sum(1 for info in infos if info.status == "loaded"),
        failed=sum(1 for info in infos if info.status == "failed"),
        skipped=sum(1 for info in infos if info.status == "skipped"),
        duration_ms=round((time.perf_counter() - started) * 1000, 3),
    )
    return infos


def _find(name: str, roots: Sequence[Path]) -> Path:
    """The first root holding `name/ext.toml` — roots are ordered, and the first match wins."""
    for root in roots:
        candidate = root / name
        if (candidate / "ext.toml").is_file():
            return candidate
        if candidate.is_dir():
            # The directory is there and the manifest is not: a different mistake from "absent", and
            # one worth saying out loud rather than hiding behind "not found".
            raise ValueError(f"{candidate} has no ext.toml")
    searched = ", ".join(str(root) for root in roots) or "(no roots)"
    raise ValueError(f"extension {name!r} not found under {searched}")


def _load_one(
    app: Any,
    *,
    name: str,
    directory: Path,
    namespaces: dict[str, str],
    host_table: Mapping[str, Any],
    read_config: Callable[[Path, ExtensionManifest], Mapping[str, Any]] | None,
    api_factory: Callable[..., ExtensionAPI] | None,
) -> ExtensionInfo:
    started = time.perf_counter()
    manifest = ExtensionManifest.from_dir(directory)
    if manifest.namespace in namespaces:
        raise ValueError(
            f"namespace {manifest.namespace!r} is already taken by {namespaces[manifest.namespace]!r}"
        )

    raw = merge(manifest.setting, _read(manifest, read_config))
    api = (api_factory or ExtensionAPI)(
        name=manifest.name,
        namespace=manifest.namespace,
        directory=directory,
        manifest=manifest,
        app=app,
        config=merge(raw, host_table),
    )

    module_name = f"reflux_ext_{manifest.name}"
    spec = importlib.util.spec_from_file_location(
        module_name,
        directory / manifest.entry,
        submodule_search_locations=[str(directory)],
    )
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot import extension entry: {directory / manifest.entry}")

    snapshot = app.hooks.snapshot()
    try:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        register = getattr(module, "register", None)
        if not callable(register):
            raise ValueError(f"extension {manifest.name!r} has no register(api)")
        register(api)
    except Exception:
        app.hooks.restore(snapshot)
        for loaded in [key for key in sys.modules if key == module_name or key.startswith(f"{module_name}.")]:
            sys.modules.pop(loaded, None)
        raise

    namespaces[manifest.namespace] = manifest.name
    load_ms = round((time.perf_counter() - started) * 1000, 3)
    logs.event(
        "ext.loaded",
        extension=manifest.name,
        namespace=manifest.namespace,
        path=str(directory),
        load_ms=load_ms,
    )
    return ExtensionInfo(
        name=manifest.name,
        status="loaded",
        namespace=manifest.namespace,
        path=str(directory),
        load_ms=load_ms,
    )


def merge(*layers: Mapping[str, Any]) -> dict[str, Any]:
    """Deep-merge config tables left to right: the later layer wins, nested tables merge."""
    merged: dict[str, Any] = {}
    for layer in layers:
        for key, value in (layer or {}).items():
            if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
                merged[key] = merge(merged[key], value)
            elif isinstance(value, Mapping):
                merged[key] = merge(value)
            else:
                merged[key] = value
    return merged


def _host_tables(settings: Mapping[str, Any] | None) -> dict[str, Any]:
    """`[extension.<name>]` tables from the host's config, or nothing."""
    if not settings:
        return {}
    tables = settings.get("extension") or {}
    return dict(tables) if isinstance(tables, Mapping) else {}


def _read(
    manifest: ExtensionManifest,
    read_config: Callable[[Path, ExtensionManifest], Mapping[str, Any]] | None,
) -> Mapping[str, Any]:
    if read_config is None:
        return {}
    return read_config(manifest.directory, manifest) or {}