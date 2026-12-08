from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from ...client.bot import Bot
    from ...fsm.context import FSMContext
    from ...fsm.scene import ScenesManager
    from ...fsm.storage.base import BaseStorage
    from ...types.chat import Chat
    from ...types.event import Update
    from ...types.user import Contact
    from ...utils.callback_answer import CallbackAnswer
    from ...utils.i18n import I18n, I18nMiddleware
    from ..dispatcher import Dispatcher
    from ..event.handler import HandlerObject
    from ..router import Router


class MiddlewareData(TypedDict, total=False):
    """The data a middleware gets, and a handler can ask for by name.

    Extend it with the application data of your bot::

        class Data(MiddlewareData, total=False):
            db: Database

        async def __call__(self, handler, event, data: Data): ...
    """

    bot: Bot
    bots: tuple[Bot, ...]
    dispatcher: Dispatcher
    event_update: Update
    raw_event: Update
    event_type: str
    event_chat: Chat | None
    event_from_user: Contact | None
    event_router: Router
    handler: HandlerObject
    state: FSMContext | None
    current_state: str | None
    raw_state: str | None
    fsm_storage: BaseStorage
    expired_state: str
    callback_answer: CallbackAnswer
    scenes: ScenesManager
    i18n: I18n
    i18n_middleware: I18nMiddleware
