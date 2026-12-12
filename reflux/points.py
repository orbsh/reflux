"""Points as classes: a namespace holds points, a point is an interface.

A namespace is a `Group` subclass with annotated children; a point is a `Point` subclass whose class
attributes say what it promises. Registering and firing are different syntaxes, so nothing has to
guess whether an argument is a handler or an event:

    class Complete(Point):
        uniq = True
        mode = "read"
        async def __getitem__(self, args: tuple[TurnCtx, Turn]) -> bool: ...   # the interface

    class Turn(Group):
        complete: Complete

    class Skill(Group):
        turn: Turn

    @app.hooks.skill.turn.complete            # register: the point is a decorator
    async def complete(ctx, turn) -> bool: ...

    await app.hooks.skill.turn.complete[ctx, turn]   # fire: arguments, not an event object

The handler's parameters are the caller's parameters, so Python checks the call. Wrapping them in an
event dataclass would hide the real signature and turn a wrong argument into a `KeyError` three frames
down; the old `dispatch("skill.filter", ev)` could not check anything at all.

`mode` says how a point consumes its handlers: `all` collects the results, `first` stops at the first
non-`None` answer (`"who claims this"`), `read` calls the single implementation and returns its own
answer (`read` therefore requires `uniq`). Contracts are checked when the class is created and again
after loading (`Hooks.check`); firing adds no checks to the round.

The binding is per app: `app.hooks` is the root and `app.hooks.skill` is that app's `Skill` instance,
not a class-level singleton. Two apps in one process are two trees over two tables.
"""

from __future__ import annotations

from typing import Any, ClassVar, get_type_hints

__all__ = ["Group", "Node", "Point"]


class Node:
    """Anything in the tree: a namespace or a point. Knows its table and its own path."""

    __slots__ = ("__weakref__", "_hooks", "_prefix")

    def __init__(self, hooks: Any = None, prefix: str = "") -> None:
        self._hooks = hooks
        self._prefix = prefix

    @property
    def path(self) -> str:
        return self._prefix

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self._prefix or '/'}>"


class _Child:
    """A declared child, as a descriptor: the class itself on class access, a bound node on a tree.

    Class access returns the child class, so a linter or a doc test can ask what a point promises
    (`SkillHook.filter.uniq`) without an app.
    """

    __slots__ = ("child", "name")

    def __init__(self, name: str, child: type[Node]) -> None:
        self.name = name
        self.child = child

    def __get__(self, obj: Any, owner: type | None = None) -> Any:
        if obj is None:
            return self.child
        path = f"{obj._prefix}.{self.name}" if obj._prefix else self.name
        return self.child(hooks=obj._hooks, prefix=path)


class Group(Node):
    """A namespace: its annotated attributes are its children."""

    __children__: ClassVar[dict[str, type[Node]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        children = dict(getattr(cls, "__children__", {}) or {})
        for name, child in get_type_hints(cls).items():
            if name.startswith("_") or not (isinstance(child, type) and issubclass(child, Node)):
                continue
            children[name] = child
            setattr(cls, name, _Child(name, child))
        cls.__children__ = children

    def __getattr__(self, name: str) -> Any:
        # A name no class declared: an extension may have brought a subtree (see `Hooks.extend`).
        hooks = self._hooks
        extra = getattr(hooks, "_extra", None) if hooks is not None else None
        if extra:
            path = f"{self._prefix}.{name}" if self._prefix else name
            child = extra.get(path)
            if child is not None:
                return child(hooks=hooks, prefix=path)
        declared = sorted(type(self).__children__)
        raise AttributeError(
            f"{type(self).__name__} has no point {name!r}; declared: {', '.join(declared) or 'none'}"
        )

    @classmethod
    def _walk(cls, prefix: str = "") -> Any:
        """Every declared point and namespace under this class, as `(path, class)`."""
        for name, child in getattr(cls, "__children__", {}).items():
            path = f"{prefix}.{name}" if prefix else name
            yield path, child
            if issubclass(child, Group):
                yield from child._walk(path)


class Point(Node):
    """A point: a leaf that registers with `@` and fires with `[...]`."""

    mode: ClassVar[str] = "all"
    uniq: ClassVar[bool] = False
    required: ClassVar[bool] = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.mode not in ("all", "first", "read"):
            raise TypeError(f"{cls.__name__}.mode must be all, first or read, not {cls.mode!r}")
        if cls.mode == "read" and not cls.uniq:
            raise TypeError(f"{cls.__name__} reads its one handler, so it must set uniq = True")

    # --- register ---------------------------------------------------------------------

    def __call__(self, fn: Any = None, *, priority: int = 100) -> Any:
        """Register a handler: `@app.hooks.skill.filter` or `app.hooks.auth(fn, priority=50)`.

        `priority` is what an ordered point reads: a chain asks its methods from the lowest number
        up, and a tie keeps registration order — which for an extension is the order the config
        loaded it in (ADR 0008 §2.7, ADR 0009).
        """
        if fn is None:

            def decorator(handler: Any) -> Any:
                return self(handler, priority=priority)

            return decorator
        if not callable(fn):
            raise TypeError(
                f"{self._prefix!r} registers a handler; fire it with `{self._prefix}[...]`"
            )
        if self._hooks is None:  # pragma: no cover - class-level access
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        self._hooks.add(self._prefix, fn, exclusive=self.uniq, priority=priority)
        return fn

    # --- fire -------------------------------------------------------------------------

    def __getitem__(self, args: Any) -> Any:
        """Fire the point: `await app.hooks.skill.filter[ctx, user, skills]`.

        Returns a coroutine; `read` resolves to the handler's own answer (`None` when absent).
        """
        if self._hooks is None:  # pragma: no cover - class-level access
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        if not isinstance(args, tuple):
            args = (args,)
        if self.mode == "read":
            return self._read(args)
        if self.mode == "first":
            return self._hooks.dispatch_first(self._prefix, *args)
        return self._hooks.dispatch(self._prefix, *args)

    async def _read(self, args: tuple[Any, ...]) -> Any:
        handler = self._hooks.hook(self._prefix)
        if handler is None:
            return None
        return await handler(*args)