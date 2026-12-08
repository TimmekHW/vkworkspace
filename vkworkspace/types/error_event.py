from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .event import Update


@dataclass(frozen=True)
class ErrorEvent:
    """What an error handler gets: the exception and the update that raised it.

    Attributes:
        exception: The exception.
        update: The raw event (``event_id``, ``type``, ``payload``).
        event: The typed event — ``Message``, ``CallbackQuery``, … — or
            ``None`` when the update could not be parsed.

    Example::

        @router.error()
        async def on_error(event: ErrorEvent, event_chat: Chat | None):
            logger.error("Update %s failed", event.update.event_id, exc_info=event.exception)
            if isinstance(event.event, Message):
                await event.event.answer("Something went wrong, the team is on it")
    """

    exception: Exception
    update: Update
    event: Any = None

    def __str__(self) -> str:
        exc = self.exception
        return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
