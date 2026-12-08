from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING, cast

from ..types.message import Message
from .base import BaseHandler, BaseHandlerMixin

if TYPE_CHECKING:
    from ..filters.command import CommandObject
    from ..types.chat import Chat
    from ..types.user import Contact


class MessageHandler(BaseHandler[Message], ABC):
    """Base class of message handlers."""

    @property
    def from_user(self) -> Contact | None:
        return self.event.from_user

    @property
    def chat(self) -> Chat:
        return self.event.chat


class MessageHandlerCommandMixin(BaseHandlerMixin[Message]):
    """``self.command`` — the ``CommandObject`` of a ``Command`` filter."""

    @property
    def command(self) -> CommandObject | None:
        if "command" in self.data:
            return cast("CommandObject", self.data["command"])
        return None
