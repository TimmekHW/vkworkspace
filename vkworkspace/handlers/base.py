from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Generic, TypeVar, cast

if TYPE_CHECKING:
    from ..client.bot import Bot
    from ..types.event import Update

T = TypeVar("T")


class BaseHandlerMixin(Generic[T]):
    if TYPE_CHECKING:
        event: T
        data: dict[str, Any]


class BaseHandler(BaseHandlerMixin[T], ABC):
    """Base class of class-based handlers: register the class, write :meth:`handle`.

    Example::

        @router.message(Command("report"))
        class Report(MessageHandler):
            async def handle(self) -> None:
                await self.event.answer(f"Report for {self.from_user.full_name}")

    ``self.event`` is the event, ``self.data`` the data of the update
    (``bot``, ``state``, application data, …).
    """

    def __init__(self, event: T, **kwargs: Any) -> None:
        self.event: T = event
        self.data: dict[str, Any] = kwargs

    @property
    def bot(self) -> Bot:
        if "bot" in self.data:
            return cast("Bot", self.data["bot"])
        msg = "Bot instance not found in the context"
        raise RuntimeError(msg)

    @property
    def update(self) -> Update:
        """The raw event."""
        return cast("Update", self.data.get("event_update"))

    @abstractmethod
    async def handle(self) -> Any:  # pragma: no cover
        pass

    def __await__(self) -> Any:
        return self.handle().__await__()
