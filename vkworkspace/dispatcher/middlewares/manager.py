from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar, overload

NextHandler = Callable[[Any, dict[str, Any]], Awaitable[Any]]
Middleware = Callable[[NextHandler, Any, dict[str, Any]], Awaitable[Any]]
"""A ``BaseMiddleware`` or an ``async def middleware(handler, event, data)``."""

_M = TypeVar("_M", bound=Middleware)


class MiddlewareManager(Sequence[Middleware]):
    """Middlewares of one observer, in registration order.

    ``observer.middleware(mw)``, ``observer.middleware.register(mw)`` and the
    decorators ``@observer.middleware`` / ``@observer.middleware()`` all register.
    """

    def __init__(self) -> None:
        self._middlewares: list[Middleware] = []

    def register(self, middleware: _M) -> _M:
        self._middlewares.append(middleware)
        return middleware

    def unregister(self, middleware: Middleware) -> None:
        self._middlewares.remove(middleware)

    @overload
    def __call__(self, middleware: None = None) -> Callable[[_M], _M]: ...

    @overload
    def __call__(self, middleware: _M) -> _M: ...

    def __call__(self, middleware: _M | None = None) -> _M | Callable[[_M], _M]:
        if middleware is None:
            return self.register
        return self.register(middleware)

    @overload
    def __getitem__(self, item: int) -> Middleware: ...

    @overload
    def __getitem__(self, item: slice) -> Sequence[Middleware]: ...

    def __getitem__(self, item: int | slice) -> Middleware | Sequence[Middleware]:
        return self._middlewares[item]

    def __len__(self) -> int:
        return len(self._middlewares)

    @property
    def middlewares(self) -> list[Middleware]:
        """The registered middlewares (a copy)."""
        return list(self._middlewares)

    @staticmethod
    def wrap_middlewares(
        middlewares: Sequence[Middleware], handler: Callable[..., Awaitable[Any]]
    ) -> NextHandler:
        """*handler*, called as ``handler(event, **data)``, inside *middlewares* (first = outer)."""

        def call_handler(event: Any, data: dict[str, Any]) -> Awaitable[Any]:
            return handler(event, **data)

        wrapped: NextHandler = call_handler
        for middleware in reversed(middlewares):
            wrapped = functools.partial(middleware, wrapped)
        return wrapped
