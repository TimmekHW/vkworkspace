from __future__ import annotations

from abc import ABC

from ..types.error_event import ErrorEvent
from .base import BaseHandler


class ErrorHandler(BaseHandler[ErrorEvent], ABC):
    """Base class of error handlers; ``self.event`` is the :class:`ErrorEvent`."""

    @property
    def exception(self) -> Exception:
        return self.event.exception

    @property
    def exception_name(self) -> str:
        return type(self.event.exception).__name__

    @property
    def exception_message(self) -> str:
        return str(self.event.exception)
