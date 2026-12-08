from __future__ import annotations

import dataclasses
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ...fsm.context import FSMContext
from ...fsm.storage.base import SCENES_HISTORY_DESTINY, BaseStorage, StorageKey
from ...fsm.strategy import FSMStrategy, apply_strategy
from ...utils.token import bot_key
from .base import BaseMiddleware
from .user_context import chat_and_user_ids

SESSION_DESTINY = "session"


class FSMContextMiddleware(BaseMiddleware):
    """The FSM state of every update, installed by the Dispatcher as ``dp.fsm``.

    Puts into the data: ``state`` (:class:`FSMContext`, or ``None`` for an
    update with neither a chat nor a user), ``current_state`` / ``raw_state``
    (the state string or ``None``) and ``fsm_storage``.

    With *session_timeout*, a state not touched for that many seconds is
    cleared before the update is handled, and ``expired_state`` in the data
    names the state that expired; the history of scenes is cleared with it.
    The time of the last update is kept in the storage (destiny ``"session"``),
    so it survives a restart and is shared by processes on one Redis.
    """

    def __init__(
        self,
        storage: BaseStorage,
        strategy: FSMStrategy | str = FSMStrategy.USER_IN_CHAT,
        session_timeout: float | None = None,
    ) -> None:
        self.storage = storage
        self.strategy = FSMStrategy(strategy)
        self.session_timeout = session_timeout

    def resolve_key(self, bot: Any, update: Any) -> StorageKey | None:
        """Key of the conversation the update belongs to; ``None`` without a chat and a user."""
        payload = getattr(update, "payload", None) or {}
        parts = apply_strategy(self.strategy, *chat_and_user_ids(payload))
        if parts is None:
            return None
        return StorageKey(bot_id=bot_key(bot), chat_id=parts[0], user_id=parts[1])

    def get_context(self, bot: Any, chat_id: str, user_id: str | None = None) -> FSMContext:
        """The FSM context of a user in a chat — for admin commands, schedules, webhooks.

        *user_id* defaults to *chat_id*: a private chat, where the chat is the user.
        """
        parts = apply_strategy(self.strategy, chat_id, user_id or chat_id)
        if parts is None:
            msg = "get_context() needs a chat_id"
            raise ValueError(msg)
        key = StorageKey(bot_id=bot_key(bot), chat_id=parts[0], user_id=parts[1])
        return FSMContext(storage=self.storage, key=key)

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        data["fsm_storage"] = self.storage
        bot = data.get("bot")
        key = self.resolve_key(bot, event) if bot is not None else None
        if key is None:
            data.update(state=None, current_state=None, raw_state=None)
            return await handler(event, data)

        context = FSMContext(storage=self.storage, key=key)
        # Set before the storage is read: when it fails, an error handler still gets them.
        data.update(state=context, current_state=None, raw_state=None)
        state = await context.get_state()
        had_state = state is not None
        if had_state and self.session_timeout is not None and await self._expired(key):
            await context.clear()
            await self.storage.set_data(self._session_key(key), {})
            history = dataclasses.replace(key, destiny=SCENES_HISTORY_DESTINY)
            await self.storage.set_data(history, {})
            data["expired_state"] = state
            state, had_state = None, False
        data.update(state=context, current_state=state, raw_state=state)

        result = await handler(event, data)

        if self.session_timeout is not None:
            new_state = await context.get_state()
            if new_state is not None:
                await self.storage.set_data(self._session_key(key), {"at": time.time()})
            elif had_state:
                await self.storage.set_data(self._session_key(key), {})
        return result

    @staticmethod
    def _session_key(key: StorageKey) -> StorageKey:
        return dataclasses.replace(key, destiny=SESSION_DESTINY)

    async def _expired(self, key: StorageKey) -> bool:
        seen = (await self.storage.get_data(self._session_key(key))).get("at")
        timeout = self.session_timeout
        return (
            timeout is not None and isinstance(seen, int | float) and time.time() - seen > timeout
        )
