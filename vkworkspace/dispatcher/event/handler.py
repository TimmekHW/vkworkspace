"""Callables the dispatcher runs: handlers, filters and startup/shutdown hooks.

Each gets only the data its signature names; ``**kwargs`` gets all of it.
"""

from __future__ import annotations

import asyncio
import inspect
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from magic_filter import MagicFilter

from ...fsm.state import StatesGroup
from ..flags import extract_flags_from_object

CallbackType = Callable[..., Any]

_BY_NAME = (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
_POSITIONAL = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)


def _is_async(callback: Any) -> bool:
    """A coroutine function, an object with an async ``__call__``, or a wrapper of either."""
    return any(
        inspect.iscoroutinefunction(f)
        or (callable(f) and inspect.iscoroutinefunction(type(f).__call__))
        for f in (callback, inspect.unwrap(callback))
    )


def _signature(callback: Any) -> inspect.Signature | None:
    """Signature of *callback* without evaluating annotations (``TYPE_CHECKING`` imports)."""
    kwargs: dict[str, Any] = {}
    if sys.version_info >= (3, 14):
        import annotationlib

        kwargs["annotation_format"] = annotationlib.Format.FORWARDREF
    try:
        return inspect.signature(callback, **kwargs)
    except (TypeError, ValueError):
        return None


@dataclass
class CallableObject:
    """A callable and the data it takes by name. A plain ``def`` runs in a worker thread."""

    callback: CallbackType
    awaitable: bool = field(init=False, repr=False)
    params: frozenset[str] = field(init=False, repr=False)
    positional: tuple[str, ...] = field(init=False, repr=False)
    varkw: bool = field(init=False, repr=False)

    def __post_init__(self) -> None:
        from ...filters._blocking import Blocking

        callback: Any = self.callback
        if isinstance(callback, Blocking):
            # A sync callable already runs in a thread here; FilterObject reads the marker first.
            self.callback = callback.callback
        self.awaitable = _is_async(self.callback)
        signature = _signature(self.callback)
        parameters = list(signature.parameters.values()) if signature is not None else []
        self.params = frozenset(p.name for p in parameters if p.kind in _BY_NAME)
        self.positional = tuple(p.name for p in parameters if p.kind in _POSITIONAL)
        self.varkw = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters)

    def prepare_kwargs(self, args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
        """The data the callback takes by name, less the names its positional arguments fill."""
        filled = self.positional[: len(args)]
        if self.varkw:
            return {k: v for k, v in kwargs.items() if k not in filled} if filled else kwargs
        return {k: kwargs[k] for k in self.params if k in kwargs and k not in filled}

    async def call(self, *args: Any, **kwargs: Any) -> Any:
        prepared = self.prepare_kwargs(args, kwargs)
        if self.awaitable:
            return await self.callback(*args, **prepared)
        result = await asyncio.to_thread(self.callback, *args, **prepared)
        return await result if inspect.isawaitable(result) else result


@dataclass
class HookObject(CallableObject):
    """A startup or shutdown hook. A plain ``def`` runs in a worker thread, as a handler."""


@dataclass
class FilterObject(CallableObject):
    """A filter. A plain ``def`` runs in a worker thread; a magic filter (``F...``) on the
    event loop, unless wrapped in :func:`~vkworkspace.filters.blocking`.
    """

    magic: MagicFilter | None = field(default=None, init=False, repr=False)
    inline: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        from ...filters._blocking import Blocking

        callback: Any = self.callback
        blocked = isinstance(callback, Blocking)
        if blocked:
            self.callback = callback.callback
        if isinstance(self.callback, MagicFilter):
            self.magic = self.callback
            self.callback = self.callback.resolve
        elif inspect.isclass(self.callback) and issubclass(self.callback, StatesGroup):
            self.callback = self.callback()  # a group class: any of its states
        elif not callable(self.callback):
            msg = (
                f"A filter must be callable or a magic filter (F...), not {self.callback!r}. "
                "A state is checked with StateFilter(...) or by passing the state itself."
            )
            raise TypeError(msg)
        super().__post_init__()
        # Magic filters are cheap attribute checks: they stay on the loop.
        self.inline = self.magic is not None and not blocked

    async def call(self, *args: Any, **kwargs: Any) -> Any:
        prepared = self.prepare_kwargs(args, kwargs)
        if self.awaitable:
            result = await self.callback(*args, **prepared)
        elif self.inline:
            result = self.callback(*args, **prepared)
        else:
            result = await asyncio.to_thread(self.callback, *args, **prepared)
        if inspect.isawaitable(result):
            if inspect.iscoroutine(result):
                result.close()
            name = self.magic if self.magic is not None else self.callback
            msg = (
                f"Filter {name!r} returned an awaitable instead of a result: declare an async "
                "filter with `async def`; a plain filter returns a bool or a dict"
            )
            raise TypeError(msg)
        return result


@dataclass
class HandlerObject(CallableObject):
    """A handler with its filters and flags."""

    filters: list[FilterObject] | None = None
    flags: dict[str, Any] = field(default_factory=dict)
    takes_exception: bool = False

    def __post_init__(self) -> None:
        super().__post_init__()
        from ...handlers.base import BaseHandler

        if inspect.isclass(self.callback) and issubclass(self.callback, BaseHandler):
            self.awaitable = True  # the instance is awaited: BaseHandler.__await__
        self.flags = {
            **extract_flags_from_object(inspect.unwrap(self.callback)),
            **extract_flags_from_object(self.callback),
            **self.flags,
        }

    async def check(self, *args: Any, **kwargs: Any) -> tuple[bool, dict[str, Any]]:
        """Run the filters in order; a falsy result is no match, a dict goes into the data."""
        for event_filter in self.filters or ():
            result = await event_filter.call(*args, **kwargs)
            if not result:
                return False, kwargs
            if isinstance(result, dict):
                kwargs.update(result)
        return True, kwargs
