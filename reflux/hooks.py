"""The hook table: one registry per app, and the dispatch that runs it.

A hook is a name and a list of handlers. Nothing here knows what a name means — `reflux.login`
belongs to reflux, `skill.filter` belongs to the application that declares it, and the table treats
both as strings. The *shape* of those names is `points.py`: a class per namespace, an annotation per
constraint, and `app.hooks.skill.filter` as the way to say it without a string. This module stays the
mechanism — order, isolation, the record, the bridge — and the tree binds to it. A prefix says whose table a name lives in: reflux prefixes its own because its table
is shared with every app's extensions; an application does not, because the process is its own. The
owner of the name documents its event and its return value; the registry only guarantees the order,
the isolation, and the record of what ran.

Four rules, and they are the whole of the mechanism:

- **order**: handlers run by ascending `priority`, and registration order within a priority;
- **isolation**: an ordinary handler that raises is logged and skipped — one extension cannot break
  the round. A `HookRejected` is different: it stops the round and reaches the caller, because a
  refusal is an answer, not an accident;
- **exclusivity**: a point that replaces an implementation is declared `exclusive` by its FIRST
  registration; after that, any second registration fails at the point of registration.
- **one bridge**: a synchronous thread reaches an async handler only through `dispatch_blocking`,
  which captures the loop, refuses to run on it, and has a timeout. No call site writes its own
  `run_coroutine_threadsafe`.

A handler is `async def` — one execution context, the loop. A hook is a lifecycle point, and its
handler very often touches something that belongs to the loop (a session, a device, a contextvar); a
plain function would run on a worker thread, where those are the wrong thread's, so the table refuses
one at registration instead of discovering it at three in the morning. `app.on` and pages keep
reflex's `maybe` convention (plain functions run off the loop); a hook does not need it.

Two access patterns follow from the point's declared shape, and they are not two mechanisms:

- an **exclusive** point is a replacement — one implementation, read it with `hook(name)` and call
  it (reflux's own `login` / `shell` / `login_request` are read this way, on every request);
- a **round** — any point with more than one handler — is `dispatch`ed: order, isolation and the log
  record are what the caller needs, and the point's owner decides whether anything came back.

The table belongs to the app, not to the module: two apps in one process share no handlers, and a
failed registration is undone by the app it was made for.
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Callable, Coroutine
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, TypeVar

from . import logs
from .points import Group, Node, Point

Handler = Callable[..., Coroutine[Any, Any, Any]]
N = TypeVar("N", bound=Node)


class HookRejected(Exception):
    """A veto: the point refuses what it was asked to do, with a code and a sentence.

    Raised by a handler, it stops the round and is re-raised to the caller, which turns it into the
    protocol's answer (a refusal frame, a 404, a 403). Names the point, not the handler: what was
    refused is the act.
    """

    def __init__(self, code: int | str = 400, message: str = "hook rejected") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class Registration:
    """One registration: who, in what order, and what the host may write into the log about it."""

    name: str
    fn: Handler
    priority: int = 100
    ext: str | None = None
    fn_name: str = ""
    log_fields: tuple[str, ...] = ()
    log_result: bool = False
    exclusive: bool = False


class AuthMethod(Point):
    """`(ctx) -> user id | None`: name this connection, or stay out of the way.

    A chain, not a policy: every method is asked, in registration order (which is the extension
    whitelist's order, then `priority`), each reading only the facts on `ctx` — the token in the
    hello, the headers captured at the upgrade, the cookies among them. `None` means "nothing here is
    mine". Because they all run, **the last one that names a user wins**: a credential the person just
    presented beats an ambient cookie read a moment earlier, which is the order the two built-in
    methods are loaded in (ADR 0009). `HookRejected` is not fatal: the method has no answer to give,
    the reason is kept for the login surface, and the rest of the chain is still asked.
    """

    mode = "all"


class Login(Point):
    """`(ctx, credentials, mode) -> (ok, user, info)`: prove a credential."""

    uniq = True
    mode = "read"


class LoginRequest(Point):
    """`(ctx, state) -> node`: the surface the login form is drawn in."""

    uniq = True
    mode = "read"


class Shell(Point):
    """`(ctx) -> node`: the frame around every page."""

    uniq = True
    mode = "read"


class Upload(Point):
    """`(request, file) -> JSON value | Response`: where an `upload` field's bytes go (ADR 0074).

    Fired over HTTP, not the socket: the framework parses the multipart body and hands the handler
    the request's facts (headers, cookies, the token-resolved `request.user`) plus the file. The
    returned value is JSON-encoded as the field record's `value`; a `Response` or `(status, body)`
    passes through unchanged, so a refusal (401, 413, ...) shows its message in the field.
    """

    uniq = True
    mode = "read"


class UploadSign(Point):
    """`(request, payload) -> JSON value | Response`: where a direct upload gets its target URL (ADR 0014).

    Fired over HTTP, not the socket: the page posts `{id?, name, size, type}` as JSON and the
    framework hands the handler the request's facts (the token-resolved `request.user`) plus that
    object. The returned value is JSON-encoded as the sign answer the page reads (`url`, optional
    `method`, `headers`, `key`); a `Response` or `(status, body)` passes through unchanged, so a
    refusal (401, 400, 413, ...) shows its message in the field.
    """

    uniq = True
    mode = "read"


class RefluxHook(Group):
    """reflux's own points. Prefixed in the table (`reflux.*`) because the table is shared."""

    auth: AuthMethod
    login: Login
    login_request: LoginRequest
    shell: Shell
    upload: Upload
    upload_sign: UploadSign


class Hooks(Group):
    """The tree's root and the app's table: `app.hooks.reflux.login`, `app.hooks.skill.filter`.

    Every name is an attribute of `Point` subclasses, so a misspelt point is an `AttributeError`
    rather than a name nobody happens to have registered. `check()` is the startup gate (a `Required`
    point with no handler); `audit()` is the test-time gate (a name the table holds that no class
    declares).
    """

    reflux: RefluxHook

    # `__weakref__` for the callers that key per-app state by the table (reSKILL's rbac source cache).
    __slots__ = (
        "_app",
        "_extra",
        "_loop",
        "_on_add",
        "_required_by",
        "_seen",
        "_table",
    )

    # An extension's subtree joins at its root name (see `extend`), by full path.
    _extra: dict[str, type[Node]]

    def __init__(self, app: Any = None) -> None:
        super().__init__(hooks=self, prefix="")
        self._app = app
        self._table: dict[str, list[Registration]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        # Sub-trees an extension brought at load time (see `extend`), by full path.
        self._extra = {}
        # Points a loaded extension said it needs: `{path: who}` (see `require`).
        self._required_by: dict[str, str] = {}
        # Every name a dispatch actually asked for, so `audit` can catch a typo that nobody
        # registered and nobody noticed.
        self._seen: set[str] = set()
        # What the app wants done when a point gets its first handler (`reflux.shell` is adopted by
        # the renderer, `reflux.login` opens the door). Keyed by name, so the mechanism still does
        # not know what any name means.
        self._on_add: dict[str, Callable[[Any, Any], None]] = {}

    # --- registration ----------------------------------------------------------------

    def add(
        self,
        name: str,
        fn: Handler | None = None,
        *,
        priority: int = 100,
        ext: str | None = None,
        exclusive: bool = False,
        log_fields: tuple[str, ...] | list[str] = (),
        log_result: bool = False,
    ) -> Any:
        """Register a handler for `name` (or return the decorator that will).

        `ext` is the name of the extension doing the registering, `None` for the app itself — it is
        what the log says and what a refused duplicate names back. `log_fields` are event attributes
        the host may record; `log_result` says the return value may be recorded too.
        """
        if fn is None:

            def decorator(handler: Handler) -> Handler:
                self.add(
                    name,
                    handler,
                    priority=priority,
                    ext=ext,
                    exclusive=exclusive,
                    log_fields=log_fields,
                    log_result=log_result,
                )
                return handler

            return decorator
        if not callable(fn):
            raise TypeError(f"hook {name!r}: handler must be callable")
        # A method object with `async def __call__` is a handler too: the auth chain's methods are
        # callables that carry their own config, not free functions (ADR 0009).
        call = getattr(type(fn), "__call__", None)  # noqa: B004 - the class's, not the instance's
        if not (inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(call)):
            raise TypeError(f"hook {name!r}: handler must be async def: {fn!r}")

        current = self._table.get(name, ())
        if current and (exclusive or any(h.exclusive for h in current)):
            first = current[0]
            reason = (
                "is exclusive, declared by"
                if first.exclusive
                else "cannot become exclusive — that is declared by the first registration,"
            )
            raise RuntimeError(
                f"hook {name!r} {reason} {first.ext or 'the app'!r}; refusing {ext or 'the app'!r}"
            )

        registration = Registration(
            name=name,
            fn=fn,
            priority=priority,
            ext=ext,
            fn_name=getattr(fn, "__qualname__", getattr(fn, "__name__", repr(fn))),
            log_fields=tuple(log_fields),
            log_result=log_result,
            exclusive=exclusive,
        )
        handlers = self._table.setdefault(name, [])
        handlers.append(registration)
        handlers.sort(key=lambda h: h.priority)  # stable: same priority keeps registration order
        if len(handlers) == 1:
            watcher = self._on_add.get(name)
            if watcher is not None:
                watcher(self._app, fn)
        return fn

    def on_add(self, name: str, fn: Callable[[Any, Any], None]) -> None:
        """Run `fn(app, handler)` the first time `name` gets a handler.

        This is where a seam's side effects belong now that registration is a point: reflux's own
        renderer adopts `reflux.shell`, and the auth door opens on `reflux.login`. The table stays
        name-agnostic — the app says which names it watches.
        """
        self._on_add[name] = fn

    def hook(self, name: str) -> Handler | None:
        """The handler a caller would run for `name` — the first by priority, or None."""
        found = self._table.get(name)
        return found[0].fn if found else None

    def handlers(self, name: str) -> tuple[Registration, ...]:
        """Every registration for `name`, in the order dispatch will run them."""
        return tuple(self._table.get(name, ()))

    def names(self) -> list[str]:
        """The points this table holds, sorted."""
        return sorted(self._table)

    def snapshot(self) -> dict[str, tuple[Registration, ...]]:
        """A copy of the table, for a caller that may have to undo registrations (the loader)."""
        return {name: tuple(handlers) for name, handlers in self._table.items()}

    def restore(self, snapshot: dict[str, tuple[Registration, ...]]) -> None:
        """Put the table back: everything registered after the snapshot is gone."""
        self._table.clear()
        self._table.update({name: list(handlers) for name, handlers in snapshot.items()})

    # --- the gates -------------------------------------------------------------------

    def require(self, name: str, by: str = "the app") -> None:
        """Say a point must have an implementation once the extensions are loaded.

        This is a dependency, not a constraint: `skill_rbac` needs `rbac.source`, but a deployment
        with neither is legal, so the requirement belongs to the extension that needs it rather than
        to the point. A name that is not in the tree is refused here — a typo must not become a
        check that never runs.
        """
        declared = {path for path, _ in self._declared()}
        if name not in declared:
            raise KeyError(f"{name!r} is not a declared point; cannot require it")
        self._required_by[name] = by

    def extend(self, name: str, point_class: type[N]) -> N:
        """Add a subtree this app's extensions own: `api.hooks.extend("pay", PayHook)`.

        The class *is* the declaration: its annotations are the points and their constraints, and the
        subtree joins this app's tree at `name`, beside `reflux` and the application's own groups.
        The same class twice is idempotent (a loader may re-run); a different class under the same
        name is an error, and so is shadowing a name the app declares itself.
        """
        if name in (getattr(type(self), "__children__", {}) or {}):
            raise RuntimeError(f"{name!r} is declared by the app itself; an extension cannot shadow it")
        previous = self._extra.get(name)
        if previous is not None and previous is not point_class:
            owner = getattr(previous, "__name__", "another extension")
            raise RuntimeError(f"{name!r} is already declared by {owner}")
        self._extra[name] = point_class
        return point_class(hooks=self, prefix=name)

    def _declared(self) -> Any:
        """Every declared node, as `(path, class)` — the app's own tree plus extension subtrees."""
        yield from type(self)._walk()
        for path, cls in sorted(self._extra.items()):
            yield path, cls
            if issubclass(cls, Group):
                yield from cls._walk(path)

    def check(self) -> list[str]:
        """What a started app must not have: a `Required` point with nobody behind it.

        Run once after the extensions are loaded. A failure here is a configuration error, not a runtime one:
        the app would start and silently do nothing at that point.
        """
        problems: list[str] = []
        for path, cls in self._declared():
            if not (isinstance(cls, type) and issubclass(cls, Point)):
                continue
            found = self._table.get(path, ())
            if cls.required and not found:
                problems.append(f"{path}: required, but nothing registered")
            if cls.uniq and len(found) > 1:
                problems.append(f"{path}: unique, but {len(found)} registered")
        for path, by in self._required_by.items():
            if not self._table.get(path):
                problems.append(f"{path}: required by {by}, but nothing registered")
        return problems

    def audit(self) -> list[str]:
        """Names that were used but never declared — a bare `dispatch("...")` or a typo.

        Both the table and every dispatch the app has seen are checked against the tree: a name
        registered by hand, and a name dispatched that nobody registered, are the same mistake seen
        from two sides.
        """
        declared = {path for path, _ in self._declared()}
        used = set(self._table) | self._seen
        return sorted(name for name in used if name not in declared)

    def __contains__(self, name: object) -> bool:
        return name in self._table

    def __len__(self) -> int:
        return len(self._table)

    def __repr__(self) -> str:
        return f"<hooks: {', '.join(self.names()) or 'none'}>"

    # --- dispatch --------------------------------------------------------------------

    async def dispatch(
        self,
        name: str,
        *args: Any,
        propagate: tuple[type[BaseException], ...] = (),
    ) -> list[Any]:
        """Run every handler for `name` in order; return the values that came back.

        A handler that raises is logged and skipped, and the round continues — unless the failure is
        in `propagate` (the caller maps it itself) or is a `HookRejected` (a refusal ends the round).
        Successes are recorded as one line per point, with a per-handler array inside it: one round,
        one record, however many handlers ran.
        """
        self._loop = asyncio.get_running_loop()
        self._seen.add(name)
        event = args[0] if len(args) == 1 else args
        handlers = tuple(self._table.get(name, ()))
        results: list[Any] = []
        details: list[dict[str, Any]] = []
        round_started = time.perf_counter()

        for handler in handlers:
            started = time.perf_counter()
            detail: dict[str, Any] = {"ext": handler.ext or "app", "fn": handler.fn_name}
            for field in handler.log_fields:
                detail[field] = _short(getattr(event, field, None))
            try:
                result = await handler.fn(*args)
            except HookRejected as refusal:
                detail["duration_ms"] = _ms(started)
                logs.event(
                    "ext.dispatch.failed",
                    level="warning",
                    hook=name,
                    code=refusal.code,
                    message=refusal.message,
                    **detail,
                )
                raise
            except Exception as error:
                if propagate and isinstance(error, propagate):
                    raise
                detail["duration_ms"] = _ms(started)
                logs.event("ext.dispatch.failed", level="warning", hook=name, error=str(error), **detail)
                continue
            detail["duration_ms"] = _ms(started)
            if handler.log_result:
                detail["result"] = _short(result)
            details.append(detail)
            results.append(result)

        if handlers:
            logs.event(
                "ext.dispatch",
                hook=name,
                handlers=details,
                duration_ms=_ms(round_started),
            )
        return results

    async def dispatch_first(self, name: str, *args: Any) -> Any | None:
        """Run in order and stop at the first non-`None` answer — the "who claims this" round.

        Same isolation as `dispatch`, and for the same reason: a broken candidate must not stop the
        next one from being asked. An empty answer is None, which is what a caller that reached the
        end of the list has anyway.
        """
        self._loop = asyncio.get_running_loop()
        self._seen.add(name)
        event = args[0] if len(args) == 1 else args
        handlers = tuple(self._table.get(name, ()))
        details: list[dict[str, Any]] = []
        round_started = time.perf_counter()
        winner: Any = None

        for handler in handlers:
            started = time.perf_counter()
            detail: dict[str, Any] = {"ext": handler.ext or "app", "fn": handler.fn_name}
            for field in handler.log_fields:
                detail[field] = _short(getattr(event, field, None))
            try:
                result = await handler.fn(*args)
            except HookRejected as refusal:
                detail["duration_ms"] = _ms(started)
                logs.event(
                    "ext.dispatch.failed",
                    level="warning",
                    hook=name,
                    code=refusal.code,
                    message=refusal.message,
                    **detail,
                )
                raise
            except Exception as error:  # noqa: BLE001 - the next candidate is still worth asking
                detail["duration_ms"] = _ms(started)
                logs.event("ext.dispatch.failed", level="warning", hook=name, error=str(error), **detail)
                details.append(detail)
                continue
            detail["duration_ms"] = _ms(started)
            if handler.log_result:
                detail["result"] = _short(result)
            details.append(detail)
            if result is not None:
                winner = result
                break

        if handlers:
            logs.event(
                "ext.dispatch",
                hook=name,
                hit=None if winner is None else details[-1]["ext"],
                handlers=details,
                duration_ms=_ms(round_started),
            )
        return winner

    async def chain(self, name: str, *args: Any) -> tuple[Any, list[str]]:
        """Run every handler in order; return the last non-`None` answer and the refusals met.

        The auth chain's primitive (ADR 0009 §2.1): later wins, because "later" is the method loaded
        after the other one, and a credential somebody just presented must beat an ambient cookie.
        Unlike `dispatch`, a `HookRejected` neither raises nor ends the round — it is a method saying
        it has nothing, so it is recorded and the next one is asked. An exception is a defect in one
        method and must not cost the others their turn; it is logged and skipped, exactly as
        `dispatch_first` does it.
        """
        self._loop = asyncio.get_running_loop()
        self._seen.add(name)
        event = args[0] if len(args) == 1 else args
        handlers = tuple(self._table.get(name, ()))
        details: list[dict[str, Any]] = []
        refusals: list[str] = []
        winner: Any = None
        round_started = time.perf_counter()

        for handler in handlers:
            started = time.perf_counter()
            detail: dict[str, Any] = {"ext": handler.ext or "app", "fn": handler.fn_name}
            for field in handler.log_fields:
                detail[field] = _short(getattr(event, field, None))
            try:
                result = await handler.fn(*args)
            except HookRejected as refusal:
                refusals.append(refusal.message or "认证被拒绝")
                detail["duration_ms"] = _ms(started)
                detail["refused"] = refusal.message
                details.append(detail)
                continue
            except Exception as error:  # noqa: BLE001 - one method must not cost the others a turn
                detail["duration_ms"] = _ms(started)
                logs.event("ext.dispatch.failed", level="warning", hook=name, error=str(error), **detail)
                details.append(detail)
                continue
            detail["duration_ms"] = _ms(started)
            if result is not None:
                detail["claimed"] = _short(result)
                winner = result
            details.append(detail)

        if handlers:
            logs.event(
                "ext.dispatch",
                hook=name,
                hit=None if winner is None else details[-1]["ext"],
                handlers=details,
                duration_ms=_ms(round_started),
            )
        return winner, refusals

    def dispatch_blocking(
        self,
        name: str,
        *args: Any,
        timeout: float = 30.0,
        propagate: tuple[type[BaseException], ...] = (),
    ) -> list[Any]:
        """The one bridge from a synchronous thread into an async handler.

        Refuses to run on the loop thread (there `await dispatch` is the answer), refuses silently
        before any dispatch has happened (there is no loop to hand the work to), and gives up after
        `timeout` with an empty answer — a worker thread waiting on the host must not hang forever.

        `propagate` is the same knob `dispatch` has: a caller that must not open on a broken
        handler (a permission projection, say) passes `(Exception,)` and gets the raise here, while
        the default keeps the defect in the log.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("on the event loop thread: use `await dispatch(...)`")

        if self._loop is None:
            logs.event("ext.dispatch.failed", level="warning", hook=name, error="no loop captured yet")
            return []
        try:
            future = asyncio.run_coroutine_threadsafe(
                self.dispatch(name, *args, propagate=propagate), self._loop
            )
            return future.result(timeout)
        except FutureTimeout:
            logs.event("ext.dispatch.failed", level="warning", hook=name, error=f"timed out after {timeout}s")
            return []
        except Exception as error:  # noqa: BLE001 - a hook cannot take the calling thread down
            logs.event("ext.dispatch.failed", level="warning", hook=name, error=str(error))
            if propagate and isinstance(error, propagate):
                # A caller that asked for propagation (a permission projection) gets the raise:
                # returning [] here would read as "no opinion", which opens what it must not.
                raise
            return []


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def _short(value: Any, limit: int = 200) -> Any:
    """A field value fit for a log line: short strings, and an ellipsis for the rest."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    text = value if isinstance(value, str) else repr(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else f"{text[:limit]}…"