"""Filters for error handlers: by exception type, by exception text."""

from __future__ import annotations

import re
from typing import Any

from ..types.error_event import ErrorEvent
from .base import BaseFilter


def _exception(event: Any) -> Any:
    return event.exception if isinstance(event, ErrorEvent) else event


class ExceptionTypeFilter(BaseFilter):
    """The exception is one of *exceptions*.

    Example::

        @router.error(ExceptionTypeFilter(VKTeamsNetworkError))
        async def network(event: ErrorEvent): ...
    """

    __slots__ = ("exceptions",)

    def __init__(self, *exceptions: type[BaseException]) -> None:
        if not exceptions:
            msg = "ExceptionTypeFilter needs at least one exception type"
            raise ValueError(msg)
        self.exceptions = exceptions

    async def __call__(self, event: Any, **kwargs: Any) -> bool:
        return isinstance(_exception(event), self.exceptions)


class ExceptionMessageFilter(BaseFilter):
    """The text of the exception matches *pattern* (``re.match``); the match goes to the
    handler as ``match_exception``.
    """

    __slots__ = ("pattern",)

    def __init__(self, pattern: str | re.Pattern[str]) -> None:
        self.pattern = re.compile(pattern) if isinstance(pattern, str) else pattern

    async def __call__(self, event: Any, **kwargs: Any) -> bool | dict[str, Any]:
        match = self.pattern.match(str(_exception(event)))
        return {"match_exception": match} if match else False
