from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from magic_filter import MagicFilter

from ..dispatcher.flags import extract_flags_from_object


class Blocking:
    """Marks a sync filter or handler that must run in a worker thread (see :func:`blocking`)."""

    __slots__ = ("callback",)

    def __init__(self, callback: Callable[..., Any]) -> None:
        self.callback = callback

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.callback(*args, **kwargs)

    # Handler flags (``@flags.x`` above ``@blocking``) land on the callback,
    # which HandlerObject reads after unwrapping the marker.
    @property
    def vkworkspace_flags(self) -> dict[str, Any]:
        return extract_flags_from_object(self.callback)

    @vkworkspace_flags.setter
    def vkworkspace_flags(self, value: dict[str, Any]) -> None:
        self.callback.vkworkspace_flags = value  # type: ignore[attr-defined]

    def __repr__(self) -> str:
        return f"blocking({self.callback!r})"


def blocking(callback: Callable[..., Any]) -> Blocking:
    """Run a sync filter in a worker thread (:func:`asyncio.to_thread`) instead of on the loop.

    Magic filters are resolved on the event loop, so wrap one that calls
    blocking code, for example ``blocking(F.func(load_from_db))``. Sync filter
    functions and sync handlers already run in a thread; there the marker
    changes nothing.

    Raises:
        TypeError: The callback is async (a filter class and a class-based
            handler always run on the loop).
    """
    if isinstance(callback, Blocking):
        return callback
    if not isinstance(callback, MagicFilter):
        from ..dispatcher.event.handler import CallableObject
        from ..handlers.base import BaseHandler
        from .base import BaseFilter

        if (
            isinstance(callback, BaseFilter)
            or (inspect.isclass(callback) and issubclass(callback, BaseHandler))
            or CallableObject(callback).awaitable
        ):
            msg = f"blocking() expects a sync callable, got async {callback!r}"
            raise TypeError(msg)
    return Blocking(callback)
