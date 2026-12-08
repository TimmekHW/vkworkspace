"""Application data, startup/shutdown hooks and the life of start_polling."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.exceptions import InvalidToken, VKTeamsAPIError, VKTeamsNetworkError
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message
from vkworkspace.types.user import BotInfo


def _message(event_id: int, text: str = "x") -> Update:
    return Update.model_validate(
        {
            "eventId": event_id,
            "type": "newMessage",
            "payload": {
                "msgId": str(event_id),
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "u@x", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


class _Bot:
    """Stand-in for Bot: batches of events, a token check and close()."""

    token = "001.0123456789.0123456789:1000000001"

    def __init__(self, *batches: list[Update], me: list[Any] | None = None) -> None:
        self.batches = list(batches)
        self.me_answers = list(me or [])
        self.me_calls = 0
        self.closed = False
        self.drained: list[int] = []

    async def me(self) -> BotInfo:
        self.me_calls += 1
        answer = self.me_answers.pop(0) if self.me_answers else None
        if isinstance(answer, BaseException):
            raise answer
        return BotInfo.model_validate({"userId": "1000000001", "nick": "testbot"})

    async def get_events(self, poll_time: int | None = None) -> list[Update]:
        await asyncio.sleep(0)
        if poll_time == 0:
            batch = self.batches.pop(0) if self.batches else []
            self.drained.append(len(batch))
            return batch
        return self.batches.pop(0) if self.batches else []

    async def close(self) -> None:
        self.closed = True


async def _start(dp: Dispatcher, bot: _Bot, **kwargs: Any) -> asyncio.Task[None]:
    task = asyncio.create_task(dp.start_polling(bot, handle_signals=False, **kwargs))
    async with asyncio.timeout(2):
        while not dp.is_running:
            await asyncio.sleep(0.005)
    return task


async def test_application_data_reaches_handlers_filters_and_hooks():
    dp = Dispatcher(db="pool")
    dp["config"] = {"admins": {"u@x"}}
    seen: list[Any] = []

    @dp.on_startup
    async def start(bot: Any, bots: tuple[Any, ...], dispatcher: Dispatcher, db: str) -> None:
        seen.append(("startup", bot is bots[0], dispatcher is dp, db))

    @dp.message(lambda m, config: m.from_user.user_id in config["admins"])
    async def handler(message: Message, db: str, run: str, dispatcher: Dispatcher) -> None:
        seen.append(("handler", db, run, dispatcher is dp))

    bot = _Bot([_message(1)])
    task = await _start(dp, bot, run="this run")
    async with asyncio.timeout(2):
        while len(seen) < 2:
            await asyncio.sleep(0.005)
    await dp.stop()
    await task
    assert seen == [("startup", True, True, "pool"), ("handler", "pool", "this run", True)]
    assert dp.get("missing", "default") == "default"
    del dp["config"]
    assert "config" not in dp.workflow_data


def test_a_misspelled_parameter_is_not_taken_for_application_data():
    with pytest.raises(TypeError, match="did you mean 'storage'"):
        Dispatcher(storge=MemoryStorage())


def test_a_bot_is_not_a_storage():
    with pytest.raises(TypeError, match="start_polling"):
        Dispatcher(_Bot())  # type: ignore[arg-type]


async def test_a_plain_def_hook_runs_in_a_worker_thread():
    dp = Dispatcher()
    threads: list[int] = []

    @dp.on_startup
    def start(bot: Any) -> None:
        threads.append(threading.get_ident())

    await dp.emit_startup(bot=_Bot())
    assert len(threads) == 1
    assert threads[0] != threading.get_ident()


async def test_start_polling_refuses_no_bot_a_bot_keyword_and_a_second_run():
    dp = Dispatcher()
    with pytest.raises(ValueError, match="at least one bot"):
        await dp.start_polling()
    with pytest.raises(ValueError, match="positional"):
        await dp.start_polling(_Bot(), bot=_Bot())
    task = await _start(dp, _Bot())
    with pytest.raises(RuntimeError, match="already running"):
        await dp.start_polling(_Bot(), handle_signals=False)
    await dp.stop()
    await task


async def test_a_rejected_token_stops_the_start_after_three_answers():
    dp = Dispatcher()
    dp.TOKEN_CHECK_PAUSE = 0
    hooks: list[str] = []
    dp.on_startup(lambda: hooks.append("startup"))
    rejected = VKTeamsAPIError("self/get", "Invalid token")
    bot = _Bot(me=[rejected, rejected, rejected])
    with pytest.raises(InvalidToken, match="rejected the bot token 3 times"):
        await dp.start_polling(bot, handle_signals=False)
    assert bot.me_calls == 3
    assert hooks == []
    assert bot.closed


async def test_one_invalid_token_answer_is_not_enough():
    dp = Dispatcher()
    dp.TOKEN_CHECK_PAUSE = 0
    bot = _Bot(me=[VKTeamsAPIError("self/get", "Invalid token")])
    task = await _start(dp, bot)
    assert bot.me_calls == 2
    await dp.stop()
    await task


async def test_an_unreachable_server_does_not_stop_the_start(caplog):
    dp = Dispatcher()
    bot = _Bot(me=[VKTeamsNetworkError("self/get", "ConnectError")])
    with caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"):
        task = await _start(dp, bot)
    assert "Could not check the bot token" in caplog.text
    await dp.stop()
    await task


async def test_stop_waits_for_the_shutdown_and_bots_close_even_if_a_hook_fails():
    dp = Dispatcher()
    order: list[str] = []

    @dp.on_shutdown
    async def broken() -> None:
        order.append("shutdown hook")
        raise RuntimeError("hook failed")

    bot = _Bot()
    task = await _start(dp, bot)
    await dp.stop()
    order.append("stop returned")
    with pytest.raises(RuntimeError, match="hook failed"):
        await task
    assert order == ["shutdown hook", "stop returned"]
    assert bot.closed
    assert dp.is_running is False


async def test_skip_updates_drains_until_empty_and_waits_out_errors():
    dp = Dispatcher()
    handled: list[int] = []

    @dp.message()
    async def handler(message: Message) -> None:
        handled.append(int(message.msg_id))

    class Flaky(_Bot):
        failures = 1

        async def get_events(self, poll_time: int | None = None) -> list[Update]:
            if poll_time == 0 and self.failures:
                self.failures -= 1
                raise VKTeamsNetworkError("events/get", "ConnectError")
            return await super().get_events(poll_time)

    dp.POLLING_BACKOFF_MAX = 0  # type: ignore[assignment]
    bot = Flaky([_message(1), _message(2)], [_message(3)], [], [_message(4)])
    task = await _start(dp, bot, skip_updates=True)
    async with asyncio.timeout(2):
        while handled != [4]:
            await asyncio.sleep(0.005)
    await dp.stop()
    await task
    assert bot.drained == [2, 1, 0]


async def test_every_update_is_logged_with_its_outcome(caplog):
    dp = Dispatcher()

    @dp.message(lambda m: m.text == "known")
    async def handler(message: Message) -> None:
        return None

    with caplog.at_level(logging.INFO, logger="vkworkspace.event"):
        await dp.feed_update(_Bot(), _message(1, "known"))
        await dp.feed_update(_Bot(), _message(2, "other"))
    assert "Update 1 (newMessage) handled in" in caplog.text
    assert "Update 2 (newMessage) not handled in" in caplog.text


async def test_a_stop_during_the_token_check_is_kept():
    class SlowCheck(_Bot):
        async def me(self) -> BotInfo:
            await asyncio.sleep(0.2)
            return await super().me()

    dp = Dispatcher()
    bot = SlowCheck([_message(1)])
    task = asyncio.create_task(dp.start_polling(bot, handle_signals=False))
    await asyncio.sleep(0.05)
    await asyncio.wait_for(dp.stop(), timeout=2)
    await asyncio.wait_for(task, timeout=2)
    assert bot.batches == [[_message(1)]]  # polling never started


async def test_stop_from_a_startup_hook_does_not_hang():
    dp = Dispatcher()

    @dp.on_startup
    async def refuse(dispatcher: Dispatcher) -> None:
        await dispatcher.stop()

    await asyncio.wait_for(dp.start_polling(_Bot(), handle_signals=False), timeout=2)


async def test_application_data_set_by_a_startup_hook_reaches_handlers():
    dp = Dispatcher(db="placeholder")
    got: list[str] = []

    @dp.on_startup
    async def connect(dispatcher: Dispatcher) -> None:
        dispatcher["db"] = "real pool"

    @dp.message()
    async def handler(message: Message, db: str) -> None:
        got.append(db)

    task = await _start(dp, _Bot([_message(1)]))
    async with asyncio.timeout(2):
        while not got:
            await asyncio.sleep(0.005)
    await dp.stop()
    await task
    assert got == ["real pool"]


async def test_a_second_stop_does_not_cut_the_wait_for_handlers_short():
    dp = Dispatcher()
    order: list[str] = []
    started = asyncio.Event()

    @dp.message()
    async def slow(message: Message) -> None:
        started.set()
        await asyncio.sleep(0.2)
        order.append("handler done")

    @dp.on_shutdown
    async def bye() -> None:
        order.append("shutdown hook")

    bot = _Bot([_message(1)])
    task = await _start(dp, bot)
    await started.wait()
    first = asyncio.create_task(dp.stop())
    await asyncio.sleep(0.05)
    await dp.stop()
    await first
    await task
    assert order == ["handler done", "shutdown hook"]
    assert bot.closed
