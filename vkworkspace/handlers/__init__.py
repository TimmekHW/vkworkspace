"""Class-based handlers, as in aiogram: register a class, write ``handle()``."""

from .base import BaseHandler, BaseHandlerMixin
from .callback_query import CallbackQueryHandler
from .error import ErrorHandler
from .message import MessageHandler, MessageHandlerCommandMixin

__all__ = [
    "BaseHandler",
    "BaseHandlerMixin",
    "CallbackQueryHandler",
    "ErrorHandler",
    "MessageHandler",
    "MessageHandlerCommandMixin",
]
