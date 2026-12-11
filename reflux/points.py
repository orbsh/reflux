"""Points as attributes: the tree an app declares, and the binding to its table.

The table in `hooks.py` is a dict keyed by name; this module is the *shape* of those names. A point
is an attribute (`app.hooks.skill.filter`), a namespace is a class (`class SkillHook(Point)`), and a
constraint is an annotation (`Annotated[Callable, Uniq & Required]`). Three consequences, and they are
the reason it exists:

- a misspelt point is an `AttributeError`, at import or first call, never a name nobody registered;
- a constraint sits next to the point it constrains, so the two cannot drift;
- the name's namespace is the class hierarchy, so no textual prefix rule is needed to say whose table
  a name lives in.

The binding is per app: `app.hooks` is the root, and `app.hooks.skill` is that app's `SkillHook`
instance, not a class-level singleton. Two apps in one process are two trees over two tables.

`check()` is the startup gate: every `Required` point must have a handler once the extensions are
loaded, and every `Uniq` point must still have at most one. `audit()` is the test-time gate: a name
the table holds but the tree never declared is a point someone dispatched bare, and it should fail CI
rather than show up as a silent no-op.
"""

from __future__ import annotations

import functools
import inspect
from dataclasses import dataclass
from typing import Annotated, Any, ClassVar, get_args, get_origin, get_type_hints

__all__ = [
    "Marker",
    "Point",
    "Required",
    "Spec",
    "Uniq",
]


class Marker:
    """A constraint on a point, combinable with `&`: `Uniq & Required`.

    Instances, not classes: `int & str` is a TypeError, but two marker objects can define `__and__`
    and the annotation reads as written.
    """

    __slots__ = ("parts",)

    def __init__(self, *parts: str) -> None:
        self.parts = parts

    def __and__(self, other: Marker) -> Marker:
        if not isinstance(other, Marker):
            return NotImplemented
        return Marker(*self.parts, *other.parts)

    def __or__(self, other: Marker) -> Marker:
        return self.__and__(other)

    def __repr__(self) -> str:
        return " & ".join(self.parts)


Uniq = Marker("unique")
Required = Marker("required")


@dataclass(frozen=True, slots=True)
class Spec:
    """What one attribute of a point class declares."""

    name: str
    kind: str  # "group" or "leaf"
    marks: frozenset[str] = frozenset()
    child: type | None = None

    @property
    def unique(self) -> bool:
        return "unique" in self.marks

    @property
    def required(self) -> bool:
        return "required" in self.marks

    def __repr__(self) -> str:
        mark = f" [{', '.join(sorted(self.marks))}]" if self.marks else ""
        target = self.child.__name__ if self.child else "Callable"
        return f"<{self.kind} {self.name}: {target}{mark}>"


def _split(annotation: Any) -> tuple[Any, frozenset[str]]:
    if get_origin(annotation) is not Annotated:
        return annotation, frozenset()
    args = get_args(annotation)
    marks = frozenset(
        part for meta in args[1:] for part in getattr(meta, "parts", ())
    )
    return args[0], marks


def _is_handler(value: Any) -> bool:
    """A decorated function, not an event.

    Deliberately narrower than `callable()`: an event dataclass is never a routine, and a mistake
    here would register an event as a handler instead of failing.
    """
    return inspect.isroutine(value) or isinstance(value, functools.partial)


class _Contract:
    """The readonly view behind a class-level access: `SkillHook.filter.unique`.

    Reading the contract needs no app: a linter, a doc test or `check()` can ask what a point is
    without building one. Attribute access walks the child specs, so `AppHooks.skill.execute` reads
    like the instance access it mirrors.
    """

    __slots__ = ("spec",)

    def __init__(self, spec: Spec) -> None:
        self.spec = spec

    def __getattr__(self, name: str) -> Any:
        child = self.spec.child
        specs = getattr(child, "__specs__", {}) if child is not None else {}
        if name in specs:
            return _Contract(specs[name])
        try:
            return getattr(self.spec, name)
        except AttributeError:
            raise AttributeError(
                f"{self.spec.name!r} has no point or attribute {name!r}"
            ) from None

    def __repr__(self) -> str:
        return repr(self.spec)


class _Field:
    """One attribute of a point class, as a descriptor.

    Class access yields the contract (readable without an app); instance access binds the spec to
    that tree's table and returns the next node.
    """

    __slots__ = ("spec",)

    def __init__(self, spec: Spec) -> None:
        self.spec = spec

    def __get__(self, obj: Any, owner: type | None = None) -> Any:
        if obj is None:
            return _Contract(self.spec)
        return obj._bind(self.spec)

    def __repr__(self) -> str:
        return f"<field {self.spec!r}>"


class Point:
    """A node of the tree: a namespace, a point, or both.

    `app.hooks` is the root (`Hooks` in `hooks.py`); every attribute is either another `Point` or a
    leaf. A leaf registers when handed a routine and dispatches when handed anything else, so

        @app.hooks.skill.filter
        async def filter_skills(event): ...

        await app.hooks.skill.filter(event)

    are the same object, the way `@app.shell` and `app.shell()` are for reflux's own seams.
    """

    __specs__: ClassVar[dict[str, Spec]] = {}
    __slots__ = ("_hooks", "_prefix", "_spec")

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        inherited = dict(getattr(cls, "__specs__", {}) or {})
        raw = inspect.get_annotations(cls)
        if not raw:
            cls.__specs__ = inherited
            return
        hints = get_type_hints(cls, include_extras=True)
        specs = inherited
        for name in raw:
            try:
                base, marks = _split(hints[name])
            except KeyError:
                continue
            kind = "group" if isinstance(base, type) and issubclass(base, Point) else "leaf"
            specs[name] = Spec(
                name=name,
                kind=kind,
                marks=marks,
                child=base if kind == "group" else None,
            )
            setattr(cls, name, _Field(specs[name]))
        cls.__specs__ = specs

    def __init__(
        self,
        hooks: Any = None,
        prefix: str = "",
        spec: Spec | None = None,
    ) -> None:
        self._hooks = hooks
        self._prefix = prefix
        self._spec = spec

    # --- binding ----------------------------------------------------------------------

    def _bind(self, spec: Spec) -> Point:
        path = f"{self._prefix}.{spec.name}" if self._prefix else spec.name
        if spec.kind == "group":
            assert spec.child is not None
            return spec.child(hooks=self._hooks, prefix=path)
        return Point(hooks=self._hooks, prefix=path, spec=spec)

    @property
    def _path(self) -> str:
        return self._prefix

    # --- register / dispatch ----------------------------------------------------------

    def __call__(self, arg: Any = None, **kwargs: Any) -> Any:
        if not self._prefix or self._spec is None:
            raise TypeError(f"{self._prefix or 'the root'} is a namespace, not a point")
        if arg is not None and _is_handler(arg):
            return self._register(arg, **kwargs)
        return self._dispatch(arg, **kwargs)

    def __getattr__(self, name: str) -> Any:
        # A name the class did not declare: an extension may have brought it (see `Hooks.extend`).
        hooks = self._hooks
        extra = getattr(hooks, "_extra", None) if hooks is not None else None
        if extra:
            path = f"{self._prefix}.{name}" if self._prefix else name
            spec = extra.get(path)
            if spec is not None:
                return self._bind(spec)
        declared = sorted(type(self).__specs__)
        raise AttributeError(
            f"{type(self).__name__} has no point {name!r}; declared: {', '.join(declared) or 'none'}"
        )

    def _register(
        self,
        fn: Any,
        *,
        priority: int = 100,
        ext: str | None = None,
        log_fields: tuple[str, ...] | list[str] = (),
        log_result: bool = False,
    ) -> Any:
        if self._hooks is None:  # pragma: no cover - class-level access
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        self._hooks.add(
            self._prefix,
            fn,
            priority=priority,
            ext=ext,
            exclusive=bool(self._spec and self._spec.unique),
            log_fields=log_fields,
            log_result=log_result,
        )
        return fn

    def _dispatch(
        self,
        event: Any,
        *,
        propagate: tuple[type[BaseException], ...] = (),
    ) -> Any:
        if self._hooks is None:  # pragma: no cover - class-level access
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        return self._hooks.dispatch(self._prefix, event, propagate=propagate)

    def first(self, event: Any) -> Any:
        """The first non-`None` answer — for a point designed as "who claims this"."""
        if self._hooks is None:  # pragma: no cover
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        return self._hooks.dispatch_first(self._prefix, event)

    def blocking(self, event: Any, timeout: float = 30.0) -> Any:
        """The one bridge from a synchronous thread (see `Hooks.dispatch_blocking`)."""
        if self._hooks is None:  # pragma: no cover
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        return self._hooks.dispatch_blocking(self._prefix, event, timeout)

    def one(self) -> Any:
        """The handler this point has, if it has exactly one (a `Uniq` seam)."""
        if self._hooks is None:  # pragma: no cover
            raise RuntimeError(f"point {self._prefix!r} is not bound to an app")
        return self._hooks.hook(self._prefix)

    def __repr__(self) -> str:
        return f"<point {self._prefix or '/'}>"