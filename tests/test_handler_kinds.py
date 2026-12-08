"""Handlers of every kind: ``async def`` in the event loop, plain ``def`` in a worker thread."""

from __future__ import annotations

import asyncio
import functools
import threading
import time
from collections.abc import Callable, Coroutine
from typing import Any

from vkworkspace import Dispatcher
from vkworkspace.dispatcher.event.bases import SkipHandler
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "test-token-001"


def _message(event_id: int) -> Update:
    return Update.model_validate(
        {
            "eventId": event_id,
            "type": "newMessage",
            "payload": {
                "msgId": str(event_id),
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "a@x", "firstName": "U"},
                "text": f"m{event_id}",
                "timestamp": 1,
            },
        }
    )


async def test_def_handler_runs_in_a_worker_thread():
    dp = Dispatcher()
    threads: list[int] = []

    @dp.message()
    def on_message(message: Message) -> str:
        threads.append(threading.get_ident())
        return message.text

    assert await dp.feed_update(_Bot(), _message(1)) == "m1"
    assert len(threads) == 1
    assert threads[0] != threading.get_ident()


async def test_blocking_code_in_a_def_handler_does_not_stop_the_event_loop():
    dp = Dispatcher()
    started = threading.Event()

    @dp.message()
    def on_message(message: Message) -> None:
        started.set()
        time.sleep(0.3)

    task = asyncio.create_task(dp.feed_update(_Bot(), _message(1)))
    assert await asyncio.to_thread(started.wait, 2)
    before = time.monotonic()
    await asyncio.sleep(0.01)
    assert time.monotonic() - before < 0.2  # the loop runs while the handler sleeps
    await task


async def test_coroutine_returned_by_a_def_handler_is_awaited_in_the_event_loop():
    dp = Dispatcher()
    ran_in: list[int] = []

    async def reply(text: str) -> str:
        ran_in.append(threading.get_ident())
        return text

    @dp.message()
    def on_message(message: Message) -> Coroutine[Any, Any, str]:
        return reply(message.text)

    assert await dp.feed_update(_Bot(), _message(1)) == "m1"
    assert ran_in == [threading.get_ident()]


async def test_def_handler_may_skip_to_the_next_one():
    dp = Dispatcher()

    @dp.message()
    def first(message: Message) -> None:
        raise SkipHandler

    @dp.message()
    async def second(message: Message) -> str:
        return "second"

    assert await dp.feed_update(_Bot(), _message(1)) == "second"


async def test_wrapped_and_callable_async_handlers_run_in_the_event_loop():
    seen: list[int] = []

    def logged(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)

        return wrapper

    @logged
    async def wrapped(message: Message) -> None:
        seen.append(threading.get_ident())

    class Handler:
        async def __call__(self, message: Message) -> None:
            seen.append(threading.get_ident())

    for handler in (wrapped, Handler()):
        dp = Dispatcher()
        dp.message.register(handler)
        await dp.feed_update(_Bot(), _message(1))
    assert seen == [threading.get_ident()] * 2


async def test_plain_filters_run_in_a_thread_and_magic_filters_on_the_loop():
    from vkworkspace import F
    from vkworkspace.filters import blocking

    dp = Dispatcher()
    loop_thread = threading.get_ident()
    where: dict[str, int] = {}

    def plain(message: Message) -> bool:
        where["plain"] = threading.get_ident()
        return True

    def lookup(text: str) -> bool:
        where["blocking magic"] = threading.get_ident()
        return True

    @dp.message(plain, F.text, blocking(F.text.func(lookup)))
    async def handler(message: Message) -> str:
        return "ok"

    assert await dp.feed_update(_Bot(), _message(1)) == "ok"
    assert where["plain"] != loop_thread
    assert where["blocking magic"] != loop_thread


def test_blocking_refuses_an_async_filter():
    import pytest

    from vkworkspace.filters import blocking

    async def check(message: Message) -> bool:
        return True

    with pytest.raises(TypeError, match="sync callable"):
        blocking(check)


async def test_class_based_handlers_as_in_aiogram():
    from vkworkspace.filters import Command
    from vkworkspace.handlers import ErrorHandler, MessageHandler, MessageHandlerCommandMixin

    dp = Dispatcher(db="pool")
    seen: list[Any] = []

    @dp.message(Command("report"))
    class Report(MessageHandler, MessageHandlerCommandMixin):
        async def handle(self) -> str:
            seen.append((self.chat.chat_id, self.command.args if self.command else None))
            seen.append((self.data["db"], self.update.event_id, threading.get_ident()))
            raise ValueError("report failed")

    @dp.error()
    class OnError(ErrorHandler):
        async def handle(self) -> bool:
            seen.append((self.exception_name, self.exception_message))
            return True

    update = _message(1)
    update.payload["text"] = "/report weekly"
    assert await dp.feed_update(_Bot(), update) is True
    assert seen == [
        ("a@x", "weekly"),
        ("pool", 1, threading.get_ident()),
        ("ValueError", "report failed"),
    ]
