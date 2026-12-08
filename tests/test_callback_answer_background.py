"""An answer to a button press sent in the background: nobody waits for a slow server."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx2

from vkworkspace import Bot, Dispatcher
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.utils.callback_answer import CallbackAnswerMiddleware

API_URL = "https://mock.vkteams.test/bot/v1"
TOKEN = "001.0123456789.0123456789:1000000001"


def _press(event_id: int = 1, data: str = "x") -> Update:
    return Update.model_validate(
        {
            "eventId": event_id,
            "type": "callbackQuery",
            "payload": {
                "queryId": f"q{event_id}",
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


class _SlowServer:
    """answerCallbackQuery waits until released; then answers *reply*."""

    def __init__(self, reply: dict[str, Any] | None = None) -> None:
        self.release = asyncio.Event()
        self.started = asyncio.Event()
        self.answered: list[str] = []
        self.reply = reply or {"ok": True}

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("answerCallbackQuery"):
            self.started.set()
            await self.release.wait()
            self.answered.append(request.read().decode())
        return httpx2.Response(200, json=self.reply)


def _bot(server: _SlowServer) -> Bot:
    bot = Bot(token=TOKEN, api_url=API_URL)
    bot._session = httpx2.AsyncClient(transport=httpx2.MockTransport(server))
    return bot


async def test_an_answer_without_waiting_returns_at_once_and_is_sent_later():
    server = _SlowServer()
    bot = _bot(server)
    query = CallbackQuery.model_validate(_press().payload)
    query.set_bot(bot)

    assert await query.answer("Saved", wait=False) is None
    assert query.answered
    await asyncio.wait_for(server.started.wait(), 1)
    assert server.answered == []  # still on its way
    server.release.set()
    while not server.answered:
        await asyncio.sleep(0)
    assert "text=Saved" in server.answered[0]
    await bot.close()


async def test_a_failed_answer_in_the_background_is_logged_once(caplog):
    server = _SlowServer({"ok": False, "description": "Server error"})
    server.release.set()
    bot = _bot(server)
    with caplog.at_level(logging.DEBUG, logger="vkworkspace.types.callback_query"):
        for event_id in (1, 2):
            query = CallbackQuery.model_validate(_press(event_id).payload)
            query.set_bot(bot)
            await query.answer(wait=False)
        while len(server.answered) < 2 or len(caplog.records) < 2:
            await asyncio.sleep(0)
    levels = [r.levelname for r in caplog.records if "was not answered" in r.getMessage()]
    assert levels == ["WARNING", "DEBUG"]
    await bot.close()


async def test_closing_the_bot_cancels_an_answer_in_flight():
    server = _SlowServer()
    bot = _bot(server)
    query = CallbackQuery.model_validate(_press().payload)
    query.set_bot(bot)
    await query.answer(wait=False)
    await asyncio.wait_for(server.started.wait(), 1)
    (task,) = bot._background

    await asyncio.wait_for(bot.close(), 1)
    assert task.cancelled()
    assert server.answered == []
    assert bot._background == set()


async def test_the_middleware_without_waiting_does_not_hold_the_handler():
    server = _SlowServer()
    bot = _bot(server)
    dp = Dispatcher()
    dp.callback_query.middleware(CallbackAnswerMiddleware(pre=True, text="Done", wait=False))

    @dp.callback_query()
    async def press(query: CallbackQuery) -> str:
        return "handled"

    # The server has not answered, and will not until released: the update is handled anyway.
    assert await asyncio.wait_for(dp.feed_update(bot, _press()), 1) == "handled"
    server.release.set()
    while not server.answered:
        await asyncio.sleep(0)
    assert "text=Done" in server.answered[0]
    await bot.close()


async def test_a_bot_without_create_task_still_answers_in_the_background():
    sent: list[dict[str, Any]] = []

    class _Fake:
        token = TOKEN

        async def answer_callback_query(self, **kwargs: Any) -> None:
            sent.append(kwargs)

    query = CallbackQuery.model_validate(_press().payload)
    query.set_bot(_Fake())  # type: ignore[arg-type]
    await query.answer("ok", wait=False)
    while not sent:
        await asyncio.sleep(0)
    assert sent[0]["text"] == "ok"
