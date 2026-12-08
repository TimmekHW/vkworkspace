from __future__ import annotations

import inspect
import logging
import warnings
from collections.abc import Callable
from typing import Any, TypeVar

from ..middlewares.manager import Middleware, MiddlewareManager
from .bases import UNHANDLED, SkipHandler
from .handler import CallbackType, FilterObject, HandlerObject, HookObject, _signature

logger = logging.getLogger(__name__)

_Handler = TypeVar("_Handler", bound=Callable[..., Any])


class EventObserver:
    """Handlers of one event type in one router.

    Usage::

        @router.message(Command("start"))
        async def start(message: Message): ...

        router.message.filter(F.chat.type == "private")       # for every handler here
        router.message.outer_middleware(LogContext())          # before the filters
        router.message.middleware(Throttle())                  # around the handler that matched

    A handler may be a plain ``def``: it runs in a worker thread.
    """

    def __init__(self, router: Any, event_name: str) -> None:
        self.router = router
        self.event_name = event_name
        self.handlers: list[HandlerObject] = []
        self.middleware = MiddlewareManager()
        self.outer_middleware = MiddlewareManager()
        self._filters: list[FilterObject] = []

    def filter(self, *filters: CallbackType) -> None:
        """Filters checked before any handler of this observer, in this router and below it.

        When one fails, the router and its sub-routers skip the event. A dict
        result goes into the data of their handlers.
        """
        self._filters.extend(FilterObject(f) for f in filters)

    def register(
        self,
        callback: _Handler,
        *filters: CallbackType,
        flags: dict[str, Any] | None = None,
    ) -> _Handler:
        self.handlers.append(self._handler(callback, filters, flags))
        return callback

    def _handler(
        self,
        callback: CallbackType,
        filters: tuple[CallbackType, ...],
        flags: dict[str, Any] | None,
    ) -> HandlerObject:
        return HandlerObject(
            callback=callback,
            filters=[FilterObject(f) for f in filters],
            flags=dict(flags or {}),
        )

    def __call__(
        self,
        *filters: CallbackType,
        flags: dict[str, Any] | None = None,
    ) -> Callable[[_Handler], _Handler]:
        def decorator(callback: _Handler) -> _Handler:
            self.register(callback, *filters, flags=flags)
            return callback

        return decorator

    async def check_root_filters(self, event: Any, **kwargs: Any) -> tuple[bool, dict[str, Any]]:
        for event_filter in self._filters:
            result = await event_filter.call(event, **kwargs)
            if not result:
                return False, kwargs
            if isinstance(result, dict):
                kwargs.update(result)
        return True, kwargs

    def wrap_outer_middleware(
        self, callback: Callable[..., Any], event: Any, data: dict[str, Any]
    ) -> Any:
        return MiddlewareManager.wrap_middlewares(self.outer_middleware, callback)(event, data)

    def _resolve_middlewares(self) -> list[Middleware]:
        """Inner middlewares of this event type from the root router down to this one."""
        middlewares: list[Middleware] = []
        for router in reversed(tuple(self.router.chain_head)):
            observer = self if router is self.router else router.observers.get(self.event_name)
            if observer is not None:
                middlewares.extend(observer.middleware)
        return middlewares

    def _subject(self, handler: HandlerObject, event: Any) -> Any:
        """What the handler and its filters get as the event."""
        return event

    async def trigger(self, event: Any, **kwargs: Any) -> Any:
        """The first handler whose filters pass handles the event; ``SkipHandler`` moves on."""
        for handler in self.handlers:
            subject = self._subject(handler, event)
            # Each attempt gets data of its own: what one handler's filters and inner
            # middlewares add does not reach the next handler after a SkipHandler.
            matched, data = await handler.check(subject, **{**kwargs, "handler": handler})
            if not matched:
                continue
            try:
                wrapped = MiddlewareManager.wrap_middlewares(
                    self._resolve_middlewares(), handler.call
                )
                return await wrapped(subject, data)
            except SkipHandler:
                continue
        return UNHANDLED


_LEGACY_ERROR_NAMES = frozenset({"e", "err", "error", "exc", "ex", "exception"})


def _takes_exception(callback: CallbackType) -> bool:
    """A 2.x error handler: its first parameter is an exception, by annotation or by name."""
    signature = _signature(callback)
    if signature is None or not signature.parameters:
        return False
    first = next(iter(signature.parameters.values()))
    if first.kind not in (first.POSITIONAL_ONLY, first.POSITIONAL_OR_KEYWORD):
        return False
    annotation = first.annotation
    if annotation is inspect.Parameter.empty:
        return first.name in _LEGACY_ERROR_NAMES
    annotation = getattr(annotation, "__forward_arg__", annotation)
    if isinstance(annotation, str):
        return annotation.rpartition(".")[2].endswith(("Error", "Exception"))
    return inspect.isclass(annotation) and issubclass(annotation, BaseException)


class ErrorObserver(EventObserver):
    """Error handlers: they get an :class:`~vkworkspace.types.ErrorEvent`.

    A 2.x handler whose first parameter is the exception — annotated as an
    exception, or named ``error``, ``exc``, ``e``… — gets the exception
    itself, it and its filters, with a ``DeprecationWarning``; until 4.0.
    """

    def _handler(
        self,
        callback: CallbackType,
        filters: tuple[CallbackType, ...],
        flags: dict[str, Any] | None,
    ) -> HandlerObject:
        handler = super()._handler(callback, filters, flags)
        if _takes_exception(callback):
            handler.takes_exception = True
            name = getattr(callback, "__qualname__", repr(callback))
            message = (
                f"Error handler {name} takes the exception as its first argument. Since "
                "vkworkspace 3.0 error handlers get ErrorEvent (event.exception, event.update, "
                "event.event): annotate the first parameter as ErrorEvent. The old form works "
                "until 4.0."
            )
            warnings.warn(message, DeprecationWarning, stacklevel=4)
            logger.warning(message)
        return handler

    def _subject(self, handler: HandlerObject, event: Any) -> Any:
        return getattr(event, "exception", event) if handler.takes_exception else event


class HookObserver:
    """Startup or shutdown hooks. Each gets the data its signature names:
    ``bot``, ``bots``, ``dispatcher``, ``router`` and the application data.
    """

    def __init__(self) -> None:
        self.handlers: list[HookObject] = []

    def register(self, callback: _Handler) -> _Handler:
        self.handlers.append(HookObject(callback))
        return callback

    def __call__(self) -> Callable[[_Handler], _Handler]:
        return self.register

    async def trigger(self, **kwargs: Any) -> None:
        for hook in self.handlers:
            await hook.call(**kwargs)
