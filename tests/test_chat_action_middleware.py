"""ChatActionMiddleware and the flag ``chat_action``, as in aiogram."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from vkworkspace import Dispatcher
from vkworkspace.dispatcher.flags import flags
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message
from vkworkspace.utils import ChatActionMiddleware, ChatActionSender


class _Bot:
    token = "001.0123456789.0123456789:1000000001"

    def __init__(self) -> None:
        self.send_actions = AsyncMock()


def _message(text: str = "x") -> Update:
    return Update.model_validate(
        {
            "eventId": 1,
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "u@x", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


def _press() -> Update:
    return Update.model_validate(
        {
            "eventId": 2,
            "type": "callbackQuery",
            "payload": {
                "queryId": "q",
                "callbackData": "go",
                "from": {"userId": "u@x", "firstName": "U"},
                "message": {
                    "msgId": "1",
                    "chat": {"chatId": "a@x", "type": "private"},
                    "from": {"userId": "bot", "firstName": "B"},
                    "text": "menu",
                    "timestamp": 1,
                },
            },
        }
    )


def _dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.message.middleware(ChatActionMiddleware())
    dp.callback_query.middleware(ChatActionMiddleware())
    return dp


async def test_every_message_handler_shows_typing_by_default():
    dp, bot = _dispatcher(), _Bot()

    @dp.message()
    async def slow(message: Message) -> None:
        await asyncio.sleep(0.02)

    await dp.feed_update(bot, _message())
    bot.send_actions.assert_called_with("a@x", "typing")


async def test_the_flag_sets_the_action():
    dp, bot = _dispatcher(), _Bot()

    @dp.message()
    @flags.chat_action("looking")
    async def search(message: Message) -> None:
        await asyncio.sleep(0.02)

    await dp.feed_update(bot, _message())
    bot.send_actions.assert_called_with("a@x", "looking")


async def test_the_flag_as_settings_delays_the_first_action():
    dp, bot = _dispatcher(), _Bot()

    @dp.message(flags={"chat_action": {"action": "looking", "initial_sleep": 10}})
    async def quick(message: Message) -> None:
        return None

    await dp.feed_update(bot, _message())
    bot.send_actions.assert_not_called()


async def test_false_shows_no_action_for_that_handler():
    dp, bot = _dispatcher(), _Bot()

    @dp.message(flags={"chat_action": False})
    async def silent(message: Message) -> None:
        await asyncio.sleep(0.02)

    await dp.feed_update(bot, _message())
    bot.send_actions.assert_not_called()


async def test_a_button_press_passes_through_without_an_action():
    dp, bot = _dispatcher(), _Bot()
    seen: list[str] = []

    @dp.callback_query()
    async def press(query: CallbackQuery) -> None:
        seen.append(query.callback_data or "")
        await asyncio.sleep(0.02)

    await dp.feed_update(bot, _press())
    assert seen == ["go"]
    bot.send_actions.assert_not_called()


async def test_a_failed_action_does_not_reach_the_handler():
    dp, bot = _dispatcher(), _Bot()
    bot.send_actions.side_effect = RuntimeError("down")

    @dp.message()
    async def answer(message: Message) -> str:
        await asyncio.sleep(0.02)
        return "answered"

    assert await dp.feed_update(bot, _message()) == "answered"


async def test_shortcuts_take_chat_id_and_bot_in_the_aiogram_order():
    bot: Any = SimpleNamespace(send_actions=AsyncMock())
    async with ChatActionSender.typing("c1", bot) as sender:
        assert sender.running
        await asyncio.sleep(0.01)
    assert not sender.running
    bot.send_actions.assert_called_with("c1", "typing")


async def test_the_2x_order_still_works_with_a_warning():
    bot: Any = SimpleNamespace(send_actions=AsyncMock())
    with pytest.warns(DeprecationWarning, match=r"\(chat_id, bot\)"):
        sender = ChatActionSender.looking(bot, "c1")
    async with sender:
        await asyncio.sleep(0.01)
    bot.send_actions.assert_called_with("c1", "looking")
