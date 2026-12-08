from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from ...types.error_event import ErrorEvent
from ..event.bases import UNHANDLED, CancelHandler, SkipHandler
from .base import BaseMiddleware

logger = logging.getLogger(__name__)


class ErrorsMiddleware(BaseMiddleware):
    """Hands an exception raised while an update is handled to the error handlers.

    Installed by the Dispatcher as the first outer middleware of ``dp.update``,
    so it also catches failures of the FSM storage and of parsing the event.
    The error handlers get an :class:`~vkworkspace.types.ErrorEvent` and the
    data of the update. When none of them handles it, the exception goes on.
    """

    def __init__(self, router: Any) -> None:
        self.router = router

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except (SkipHandler, CancelHandler):
            raise
        except Exception as exc:
            error = ErrorEvent(exception=exc, update=event, event=self._typed_event(event, data))
            response = await self.router.propagate_event(update_type="error", event=error, **data)
            if response is UNHANDLED:
                raise
            logger.debug(
                "Update %s: %s — handled by an error handler",
                getattr(event, "event_id", "?"),
                error,
                exc_info=exc,
            )
            return response

    def _typed_event(self, update: Any, data: dict[str, Any]) -> Any:
        """The update parsed again for the error handlers; ``None`` when it cannot be."""
        resolve = getattr(self.router, "_resolve_event", None)
        if resolve is None:
            return None
        try:
            return resolve(update, data.get("bot"))[1]
        except Exception:  # noqa: BLE001 - an update that cannot be parsed has no typed event
            return None
