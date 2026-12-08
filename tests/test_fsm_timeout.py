"""FSM session timeout: the time of the last update lives in the storage, next to the state."""

from __future__ import annotations

import time
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.dispatcher.middlewares.fsm_context import SESSION_DESTINY, FSMContextMiddleware
from vkworkspace.fsm.state import State, StatesGroup
from vkworkspace.fsm.storage.base import StorageKey
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message

pytestmark = pytest.mark.asyncio


class Form(StatesGroup):
    name = State()
    age = State()


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


def _update(text: str = "hi") -> Update:
    return Update.model_validate(
        {
            "eventId": 1,
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": "chat-1", "type": "group"},
                "from": {"userId": "user-1", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


KEY = StorageKey(bot_id="1000000001", chat_id="chat-1", user_id="user-1")
SESSION = StorageKey(
    bot_id="1000000001", chat_id="chat-1", user_id="user-1", destiny=SESSION_DESTINY
)


async def _run(mw: FSMContextMiddleware, handler: Any = None) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def call(event: Any, data: dict[str, Any]) -> None:
        seen.update(data)
        if handler is not None:
            await handler(data)

    await mw(call, _update(), {"bot": _Bot()})
    return seen


async def test_the_key_is_the_conversation_and_names_no_token() -> None:
    mw = FSMContextMiddleware(storage=MemoryStorage())
    assert mw.resolve_key(_Bot(), _update()) == KEY


async def test_no_timeout_by_default() -> None:
    storage = MemoryStorage()
    await storage.set_state(KEY, Form.name.state)
    seen = await _run(FSMContextMiddleware(storage=storage))
    assert seen["current_state"] == seen["raw_state"] == Form.name.state
    assert seen["fsm_storage"] is storage
    assert await storage.get_data(SESSION) == {}


async def test_an_expired_session_is_cleared_and_named() -> None:
    storage = MemoryStorage()
    mw = FSMContextMiddleware(storage=storage, session_timeout=5.0)
    await storage.set_state(KEY, Form.name.state)
    await storage.set_data(KEY, {"name": "Ann"})
    await storage.set_data(SESSION, {"at": time.time() - 10})

    seen = await _run(mw)
    assert seen["current_state"] is None
    assert seen["expired_state"] == Form.name.state
    assert await storage.get_state(KEY) is None
    assert await storage.get_data(KEY) == {}
    assert await storage.get_data(SESSION) == {}


async def test_expiry_survives_a_restart() -> None:
    """The time is in the storage, not in the process: a new dispatcher sees it."""
    storage = MemoryStorage()
    first = FSMContextMiddleware(storage=storage, session_timeout=5.0)

    async def ask(data: dict[str, Any]) -> None:
        await data["state"].set_state(Form.name)

    await _run(first, ask)
    stamped = await storage.get_data(SESSION)
    await storage.set_data(SESSION, {"at": stamped["at"] - 10})

    restarted = FSMContextMiddleware(storage=storage, session_timeout=5.0)
    assert (await _run(restarted))["current_state"] is None


async def test_a_fresh_session_is_kept_and_its_time_moves_on() -> None:
    storage = MemoryStorage()
    mw = FSMContextMiddleware(storage=storage, session_timeout=300.0)
    await storage.set_state(KEY, Form.age.state)

    assert (await _run(mw))["current_state"] == Form.age.state
    first = (await storage.get_data(SESSION))["at"]
    assert (await _run(mw))["current_state"] == Form.age.state
    assert (await storage.get_data(SESSION))["at"] >= first


async def test_clearing_the_state_forgets_the_session() -> None:
    storage = MemoryStorage()
    mw = FSMContextMiddleware(storage=storage, session_timeout=60.0)
    await storage.set_state(KEY, Form.name.state)
    await _run(mw)
    assert "at" in await storage.get_data(SESSION)

    async def clear(data: dict[str, Any]) -> None:
        await data["state"].clear()

    await _run(mw, clear)
    assert await storage.get_data(SESSION) == {}


async def test_no_state_leaves_no_session_record() -> None:
    storage = MemoryStorage()
    await _run(FSMContextMiddleware(storage=storage, session_timeout=60.0))
    assert await storage.get_data(SESSION) == {}


async def test_dispatcher_handler_is_told_the_state_expired() -> None:
    dp = Dispatcher(session_timeout=5.0)
    await dp.storage.set_state(KEY, Form.name.state)
    await dp.storage.set_data(SESSION, {"at": time.time() - 10})
    told: list[str | None] = []

    @dp.message()
    async def on_message(message: Message, expired_state: str | None = None) -> None:
        told.append(expired_state)

    await dp.feed_update(_Bot(), _update())
    await dp.feed_update(_Bot(), _update())
    assert told == [Form.name.state, None]
