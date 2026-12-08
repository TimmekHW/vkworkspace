"""Button presses: a failed answer never stops a handler; the middleware answers every press."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.dispatcher.flags import flags
from vkworkspace.exceptions import VKTeamsAPIError
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.utils.callback_answer import (
    CallbackAnswer,
    CallbackAnswerException,
    CallbackAnswerMiddleware,
)


class _Bot:
    token = "001.0123456789.0123456789:1000000001"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.answers: list[dict[str, Any]] = []

    async def answer_callback_query(self, **kwargs: Any) -> None:
        self.answers.append(kwargs)
        if self.fail:
            raise VKTeamsAPIError("messages/answerCallbackQuery", "Server error")


def _press(data: str = "x") -> Update:
    return Update.model_validate(
        {
            "eventId": 1,
            "type": "callbackQuery",
            "payload": {
                "queryId": "q1",
                "callbackData": data,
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


async def test_a_failed_answer_does_not_stop_the_handler(caplog):
    dp = Dispatcher()
    done: list[bool] = []

    @dp.callback_query()
    async def press(query: CallbackQuery) -> None:
        done.append(await query.answer("Saving"))
        done.append(True)

    bot = _Bot(fail=True)
    with caplog.at_level(logging.DEBUG, logger="vkworkspace.types.callback_query"):
        await dp.feed_update(bot, _press())
        await dp.feed_update(bot, _press())
    assert done == [False, True, False, True]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "Server error" in warnings[0].getMessage()


async def test_the_middleware_answers_after_the_handler_with_its_flags():
    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware())
    order: list[str] = []

    @dp.callback_query()
    @flags.callback_answer(text="Saved")
    async def press(query: CallbackQuery) -> None:
        order.append("handler")

    bot = _Bot()
    await dp.feed_update(bot, _press())
    assert order == ["handler"]
    assert bot.answers == [{"query_id": "q1", "text": "Saved", "show_alert": False, "url": None}]


async def test_pre_answers_before_the_handler_and_the_handler_cannot_change_it():
    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware(pre=True, text="Wait…"))
    bot = _Bot()
    seen: list[int] = []

    @dp.callback_query()
    async def press(query: CallbackQuery, callback_answer: CallbackAnswer) -> None:
        seen.append(len(bot.answers))
        with pytest.raises(CallbackAnswerException):
            callback_answer.text = "too late"

    await dp.feed_update(bot, _press())
    assert seen == [1]
    assert bot.answers[0]["text"] == "Wait…"


async def test_a_handler_that_answers_itself_or_disables_it_is_not_answered_again():
    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware())
    bot = _Bot()

    @dp.callback_query(lambda q: q.callback_data == "self")
    async def by_itself(query: CallbackQuery) -> None:
        await query.answer("mine")

    @dp.callback_query(lambda q: q.callback_data == "quiet")
    async def quiet(query: CallbackQuery, callback_answer: CallbackAnswer) -> None:
        callback_answer.disable()

    await dp.feed_update(bot, _press("self"))
    await dp.feed_update(bot, _press("quiet"))
    assert [a["text"] for a in bot.answers] == ["mine"]


async def test_the_press_is_answered_even_when_the_handler_fails():
    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware(text="Something went wrong"))
    bot = _Bot()

    @dp.callback_query()
    async def broken(query: CallbackQuery) -> None:
        raise RuntimeError("bug")

    @dp.error()
    async def on_error(event: Any) -> bool:
        return True

    await dp.feed_update(bot, _press())
    assert bot.answers[0]["text"] == "Something went wrong"


async def test_as_outer_middleware_it_answers_presses_no_handler_took():
    dp = Dispatcher()
    dp.callback_query.outer_middleware(CallbackAnswerMiddleware())
    bot = _Bot()
    await dp.feed_update(bot, _press("nobody handles this"))
    assert len(bot.answers) == 1


async def test_a_skipped_handler_leaves_the_answer_to_the_next_one():
    from vkworkspace.dispatcher.event.bases import SkipHandler

    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware())
    bot = _Bot()

    @dp.callback_query()
    async def not_mine(query: CallbackQuery) -> None:
        raise SkipHandler

    @dp.callback_query()
    async def mine(query: CallbackQuery, callback_answer: CallbackAnswer) -> None:
        callback_answer.text = "Done"

    await dp.feed_update(bot, _press())
    assert [a["text"] for a in bot.answers] == ["Done"]
