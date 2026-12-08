from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING

from ..types.callback_query import CallbackQuery
from .base import BaseHandler

if TYPE_CHECKING:
    from ..types.message import Message
    from ..types.user import Contact


class CallbackQueryHandler(BaseHandler[CallbackQuery], ABC):
    """Base class of button press handlers.

    Example::

        @router.callback_query(F.callback_data == "save")
        class Save(CallbackQueryHandler):
            async def handle(self) -> None:
                await self.event.answer("Saved")
    """

    @property
    def from_user(self) -> Contact | None:
        return self.event.from_user

    @property
    def message(self) -> Message | None:
        return self.event.message

    @property
    def callback_data(self) -> str:
        return self.event.callback_data
