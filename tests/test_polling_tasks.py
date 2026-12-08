"""Polling with ``handle_as_tasks``: a stuck handler does not stop polling, updates
of one conversation keep their order, the concurrency limit and the wait on stop."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.fsm.context import FSMContext
from vkworkspace.fsm.storage.base import StorageKey
from vkworkspace.types import ErrorEvent
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message
from vkworkspace.utils.token import bot_id_from_token, bot_key


def _message(event_id: int, chat: str, text: str = "", user: str = "") -> Update:
    return Update.model_validate(
        {
            "eventId": event_id,
            "type": "newMessage",
            "payload": {
                "msgId": str(event_id),
                "chat": {"chatId": chat, "type": "group" if user else "private"},
                "from": {"userId": user or chat, "firstName": "U"},
                "text": text or f"m{event_id}",
                "timestamp": 1,
            },
        }
    )


def _callback(event_id: int, chat: str) -> Update:
    return Update.model_validate(
        {
            "eventId": event_id,
            "type": "callbackQuery",
            "payload": {
                "queryId": f"q{event_id}",
                "callbackData": "x",
                "from": {"userId": chat, "firstName": "U"},
                "message": {
                    "msgId": "1",
                    "chat": {"chatId": chat, "type": "private"},
                    "from": {"userId": "bot", "firstName": "B"},
                    "text": "menu",
                    "timestamp": 1,
                },
            },
        }
    )


class _Feed:
    """Stand-in for Bot: hands out *batches*, then keeps polling until stopped."""

    token = "test-token-001"

    def __init__(self, *batches: list[Update]) -> None:
        self.batches = list(batches)
        self.polls = 0

    async def get_events(self) -> list[Update]:
        self.polls += 1
        await asyncio.sleep(0)
        return self.batches.pop(0) if self.batches else []


async def _until(condition: Any, timeout: float = 2.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.005)


async def _stop(dp: Dispatcher, task: asyncio.Task[None]) -> None:
    dp._running = False
    task.cancel()
    await asyncio.wait_for(task, timeout=5)


async def test_stuck_handler_does_not_stop_polling_or_other_chats():
    dp = Dispatcher()
    dp._running = True
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.chat.chat_id == "stuck@x":
            await release.wait()
        handled.append(message.text)

    bot = _Feed([_message(1, "stuck@x"), _message(2, "a@x")], [_message(3, "b@x")])
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: handled == ["m2", "m3"])
    polls = bot.polls
    await _until(lambda: bot.polls > polls + 3)  # polling goes on while a handler hangs

    release.set()
    await _until(lambda: handled == ["m2", "m3", "m1"])
    await _stop(dp, task)


async def test_updates_of_one_chat_are_handled_in_order_one_at_a_time():
    dp = Dispatcher()
    dp._running = True
    order: list[str] = []
    running = 0
    overlap = False

    @dp.message()
    async def on_message(message: Message) -> None:
        nonlocal running, overlap
        running += 1
        overlap = overlap or running > 1
        # earlier updates take longer: without ordering they would finish last
        await asyncio.sleep(0.03 if message.text == "m1" else 0)
        order.append(message.text)
        running -= 1

    bot = _Feed([_message(1, "a@x"), _message(2, "a@x")], [_message(3, "a@x")])
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: len(order) == 3)
    assert order == ["m1", "m2", "m3"]
    assert overlap is False
    await _until(lambda: dp._tails == {})  # the queue is forgotten once it is empty
    await _stop(dp, task)


async def test_a_long_handler_holds_its_conversation_and_is_reported(caplog):
    """The order is never broken; the next update reports the handler it waits for."""
    dp = Dispatcher()
    dp._running = True
    dp.SLOW_HANDLER_WARNING = 0.05
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.text == "m1":
            await release.wait()
        handled.append(message.text)

    # m2, m3 and m4 arrive while m1 is running
    bot = _Feed([_message(1, "a@x"), _message(2, "a@x")], [_message(3, "a@x"), _message(4, "a@x")])
    with caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"):
        task = asyncio.create_task(dp._polling(bot))
        await _until(lambda: caplog.text.count("The handler of update 1 (") >= 3)
        assert handled == []  # nobody went past m1
        release.set()
        await _until(lambda: len(handled) == 4)
    assert handled == ["m1", "m2", "m3", "m4"]
    assert "The handler of update 1 (private chat #" in caplog.text
    assert "a@x" not in caplog.text  # the id of a person is not in a WARNING
    assert "3 update(s) are waiting for it" in caplog.text
    assert "The handler of update 2" not in caplog.text  # m3 waits for m2 without logging
    await _stop(dp, task)


@pytest.mark.parametrize("interval", [None, 0])
async def test_warnings_can_be_turned_off(caplog, interval: float | None):
    dp = Dispatcher()
    dp._running = True
    dp.SLOW_HANDLER_WARNING = interval
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        await asyncio.sleep(0.05 if message.text == "m1" else 0)
        handled.append(message.text)

    with caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"):
        task = asyncio.create_task(dp._polling(_Feed([_message(1, "a@x"), _message(2, "a@x")])))
        await _until(lambda: len(handled) == 2)
    assert handled == ["m1", "m2"]
    assert "running for" not in caplog.text
    await _stop(dp, task)


async def test_members_of_a_group_chat_are_handled_at_the_same_time():
    """``user_in_chat`` (default): a user's slow handler holds back only that user."""
    dp = Dispatcher()
    dp._running = True
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.text == "slow":
            await release.wait()
        handled.append(message.text)

    bot = _Feed(
        [
            _message(1, "group@x", "slow", user="ann@x"),
            _message(2, "group@x", "ann again", user="ann@x"),
            _message(3, "group@x", "bob", user="bob@x"),
        ]
    )
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: handled == ["bob"])
    release.set()
    await _until(lambda: handled == ["bob", "slow", "ann again"])
    await _stop(dp, task)


async def test_chat_strategy_handles_a_group_chat_one_update_at_a_time():
    dp = Dispatcher(fsm_strategy="chat")
    dp._running = True
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.text == "slow":
            await release.wait()
        handled.append(message.text)

    bot = _Feed(
        [
            _message(1, "group@x", "slow", user="ann@x"),
            _message(2, "group@x", "bob", user="bob@x"),
            _message(3, "other@x", "other chat", user="bob@x"),
        ]
    )
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: handled == ["other chat"])
    await asyncio.sleep(0.05)
    assert handled == ["other chat"]  # bob waits for ann in the same chat
    release.set()
    await _until(lambda: handled == ["other chat", "slow", "bob"])
    await _stop(dp, task)


async def test_global_user_strategy_orders_a_user_across_chats():
    dp = Dispatcher(fsm_strategy="global_user")
    dp._running = True
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.text == "slow":
            await release.wait()
        handled.append(message.text)

    bot = _Feed(
        [
            _message(1, "one@x", "slow", user="ann@x"),
            _message(2, "two@x", "ann elsewhere", user="ann@x"),
            _message(3, "one@x", "bob", user="bob@x"),
        ]
    )
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: handled == ["bob"])
    release.set()
    await _until(lambda: handled == ["bob", "slow", "ann elsewhere"])
    await _stop(dp, task)


@pytest.mark.parametrize(
    ("strategy", "bob_sees"),
    [("user_in_chat", None), ("chat", "asked"), ("global_user", None)],
)
async def test_fsm_state_follows_the_strategy(strategy: str, bob_sees: str | None):
    dp = Dispatcher(fsm_strategy=strategy)
    seen: dict[str, str | None] = {}

    @dp.message()
    async def on_message(message: Message, state: FSMContext) -> None:
        if message.text == "ask":
            await state.set_state("asked")
        else:
            seen[message.text] = await state.get_state()

    bot = _Feed()
    await dp.feed_update(bot, _message(1, "group@x", "ask", user="ann@x"))
    await dp.feed_update(bot, _message(2, "group@x", "bob", user="bob@x"))
    await dp.feed_update(bot, _message(3, "group@x", "ann", user="ann@x"))
    assert seen == {"bob": bob_sees, "ann": "asked"}


def test_chat_order_timeout_has_no_effect_and_says_so(caplog):
    dp = Dispatcher()
    with (
        pytest.warns(DeprecationWarning, match=r"Dispatcher\.CHAT_ORDER_TIMEOUT has no effect"),
        caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"),
    ):
        dp.CHAT_ORDER_TIMEOUT = 5
    assert "never handled out of order" in caplog.text
    assert dp.CHAT_ORDER_TIMEOUT is None


def test_unknown_fsm_strategy_is_an_error():
    with pytest.raises(ValueError, match=r"'user_in_chat', 'chat', 'global_user', not 'user'"):
        Dispatcher(fsm_strategy="user")


async def test_button_press_is_ordered_with_messages_of_its_chat():
    dp = Dispatcher()
    dp._running = True
    order: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        await asyncio.sleep(0.03)
        order.append("message")

    @dp.callback_query()
    async def on_button(query: Any) -> None:
        order.append("button")

    bot = _Feed([_message(1, "a@x"), _callback(2, "a@x")])
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: len(order) == 2)
    assert order == ["message", "button"]
    await _stop(dp, task)


async def test_different_chats_are_handled_at_the_same_time():
    dp = Dispatcher()
    dp._running = True
    started: list[str] = []
    release = asyncio.Event()

    @dp.message()
    async def on_message(message: Message) -> None:
        started.append(message.chat.chat_id)
        await release.wait()

    bot = _Feed([_message(1, "a@x"), _message(2, "b@x"), _message(3, "c@x")])
    task = asyncio.create_task(dp._polling(bot))
    await _until(lambda: sorted(started) == ["a@x", "b@x", "c@x"])
    release.set()
    await _stop(dp, task)


async def test_concurrency_limit():
    dp = Dispatcher()
    dp._running = True
    running = 0
    peak = 0
    done = 0

    @dp.message()
    async def on_message(message: Message) -> None:
        nonlocal running, peak, done
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        done += 1

    bot = _Feed([_message(i, f"chat{i}@x") for i in range(1, 9)])
    task = asyncio.create_task(dp._polling(bot, tasks_concurrency_limit=2))
    await _until(lambda: done == 8)
    assert peak == 2
    await _stop(dp, task)


class _Closable:
    async def close(self) -> None:
        return None


async def test_handle_as_tasks_true_has_no_effect_and_says_so(
    monkeypatch: pytest.MonkeyPatch, caplog
):
    dp = Dispatcher()
    started: list[dict[str, Any]] = []

    async def polling(bot: Any, **kwargs: Any) -> None:
        started.append(kwargs)

    monkeypatch.setattr(dp, "_polling", polling)
    with (
        pytest.warns(DeprecationWarning, match=r"handle_as_tasks=True\) has no effect"),
        caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"),
    ):
        await dp.start_polling(_Closable(), handle_signals=False, handle_as_tasks=True)
    assert "remove the argument" in caplog.text
    assert len(started) == 1  # polling ran as usual


async def test_handle_as_tasks_false_is_an_error_before_anything_starts():
    dp = Dispatcher()
    hooks: list[str] = []
    dp.on_startup(lambda: hooks.append("startup"))
    with pytest.raises(ValueError, match=r"fsm_strategy='chat'"):
        await dp.start_polling(_Closable(), handle_signals=False, handle_as_tasks=False)
    assert hooks == []
    assert dp.is_running is False


async def test_failing_handler_is_logged_and_the_rest_is_handled(caplog):
    dp = Dispatcher()
    dp._running = True
    handled: list[str] = []

    async def feed_update(bot: Any, update: Update, **data: Any) -> None:
        if update.event_id == 1:
            raise RuntimeError("storage is down")
        handled.append(str(update.event_id))

    dp.feed_update = feed_update  # type: ignore[method-assign]
    bot = _Feed([_message(1, "a@x"), _message(2, "a@x"), _message(3, "b@x")])
    with caplog.at_level(logging.ERROR, logger="vkworkspace.dispatcher.dispatcher"):
        task = asyncio.create_task(dp._polling(bot))
        await _until(lambda: sorted(handled) == ["2", "3"])
    assert "Update 1 was not processed" in caplog.text
    await _stop(dp, task)


async def test_stop_waits_for_running_handlers():
    dp = Dispatcher()
    dp._running = True
    started = asyncio.Event()
    finished: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        started.set()
        await asyncio.sleep(0.05)
        finished.append(message.text)

    task = asyncio.create_task(dp._polling(_Feed([_message(1, "a@x")])))
    await started.wait()
    await _stop(dp, task)
    assert finished == ["m1"]
    assert dp._handler_tasks == set()


async def test_stop_cancels_handlers_that_outlive_the_timeout(caplog):
    dp = Dispatcher()
    dp._running = True
    started = asyncio.Event()
    cancelled: list[bool] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(True)
            raise

    task = asyncio.create_task(
        dp._polling(_Feed([_message(1, "a@x")]), tasks_shutdown_timeout=0.05)
    )
    await started.wait()
    with caplog.at_level(logging.WARNING, logger="vkworkspace.dispatcher.dispatcher"):
        await _stop(dp, task)
    assert cancelled == [True]
    assert "1 update(s) were still being handled" in caplog.text
    assert dp._handler_tasks == set()


async def test_stop_leaves_handlers_running_when_told_not_to_wait():
    dp = Dispatcher()
    dp._running = True
    started = asyncio.Event()
    release = asyncio.Event()
    finished: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        started.set()
        await release.wait()
        finished.append(message.text)

    task = asyncio.create_task(
        dp._polling(_Feed([_message(1, "a@x")]), tasks_shutdown_timeout=None)
    )
    await started.wait()
    await _stop(dp, task)
    assert finished == []
    release.set()
    await _until(lambda: finished == ["m1"])


_JOINED = Update.model_validate(
    {
        "eventId": 4,
        "type": "newChatMembers",
        "payload": {"chat": {"chatId": "group@x", "type": "group"}, "newMembers": []},
    }
)
_EMPTY = Update.model_validate({"eventId": 3, "type": "newMessage", "payload": {}})


@pytest.mark.parametrize(
    ("strategy", "update", "key"),
    [
        ("user_in_chat", _message(1, "group@x", user="ann@x"), ("group@x", "ann@x")),
        ("chat", _message(1, "group@x", user="ann@x"), ("group@x", "")),
        ("global_user", _message(1, "group@x", user="ann@x"), ("", "ann@x")),
        ("user_in_chat", _callback(2, "b@x"), ("b@x", "b@x")),  # chat and user from its message
        ("user_in_chat", _JOINED, ("group@x", "")),  # no user: the event belongs to its chat
        ("global_user", _JOINED, ("group@x", "")),
        ("user_in_chat", _EMPTY, None),
    ],
)
def test_state_key(strategy: str, update: Update, key: tuple[str, str] | None):
    bot = _Feed()
    expected = StorageKey(bot_key(bot), *key) if key is not None else None
    assert Dispatcher(fsm_strategy=strategy)._state_key(bot, update) == expected
    assert bot.token not in str(expected)


@pytest.mark.parametrize(
    ("token", "bot_id"),
    [
        ("001.0123456789.0123456789:1000000001", "1000000001"),  # the bot's user id
        ("test-token-001", None),  # another shape: a hash, never a piece of the token
    ],
)
def test_the_bot_part_of_the_key_is_not_a_piece_of_the_token(token: str, bot_id: str | None):
    result = bot_id_from_token(token)
    assert result == bot_id if bot_id is not None else len(result) == 16
    assert token[:16] not in result


async def test_start_polling_passes_the_options(monkeypatch: pytest.MonkeyPatch):
    dp = Dispatcher()
    seen: dict[str, Any] = {}

    async def polling(bot: Any, **kwargs: Any) -> None:
        seen.update(kwargs)

    monkeypatch.setattr(dp, "_polling", polling)
    await dp.start_polling(
        _Closable(),
        handle_signals=False,
        tasks_concurrency_limit=5,
        tasks_shutdown_timeout=3,
    )
    assert seen["tasks_concurrency_limit"] == 5
    assert seen["tasks_shutdown_timeout"] == 3
    assert seen["skip_updates"] is False
    assert seen["data"]["dispatcher"] is dp


async def test_startup_and_shutdown_hooks_may_be_sync_or_async():
    dp = Dispatcher()
    calls: list[str] = []

    @dp.on_startup
    async def async_start() -> None:
        calls.append("async start")

    @dp.on_startup
    def sync_start() -> None:
        calls.append("sync start")

    @dp.on_shutdown
    async def async_stop() -> None:
        calls.append("async stop")

    @dp.on_shutdown
    def sync_stop() -> None:
        calls.append("sync stop")

    await dp.emit_startup()
    await dp.emit_shutdown()
    assert calls == ["async start", "sync start", "async stop", "sync stop"]


async def test_event_with_an_unexpected_payload_does_not_stop_polling():
    dp = Dispatcher()
    dp._running = True
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        handled.append(message.text)

    odd = [
        Update.model_validate({"eventId": 1, "type": "newMessage", "payload": {"message": "text"}}),
        Update.model_validate({"eventId": 2, "type": "newMessage", "payload": {"chat": ["x"]}}),
    ]
    task = asyncio.create_task(dp._polling(_Feed(odd, [_message(3, "a@x")])))
    await _until(lambda: "m3" in handled)
    assert not task.done()
    await _stop(dp, task)


async def test_concurrency_limit_does_not_count_updates_waiting_for_their_chat():
    """A chat with a queue of its own does not take the places of other chats."""
    dp = Dispatcher()
    dp._running = True
    release = asyncio.Event()
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.chat.chat_id == "busy@x":
            await release.wait()
        handled.append(message.text)

    busy = [_message(i, "busy@x") for i in (1, 2, 3)]
    task = asyncio.create_task(
        dp._polling(_Feed(busy, [_message(4, "other@x")]), tasks_concurrency_limit=2)
    )
    await _until(lambda: handled == ["m4"])  # three queued updates of one chat, limit 2
    release.set()
    await _until(lambda: handled == ["m4", "m1", "m2", "m3"])
    await _stop(dp, task)


async def test_bot_server_stop_waits_for_running_handlers():
    from vkworkspace import Router
    from vkworkspace.server import BotServer

    server = BotServer(token="t", api_url="https://mock.test/bot/v1", host="127.0.0.1", port=0)
    router = Router()
    started = asyncio.Event()
    order: list[str] = []

    @router.message()
    async def on_message(message: Message) -> None:
        started.set()
        await asyncio.sleep(0.05)
        order.append("handler finished")

    server.include_router(router)
    server.on_shutdown(lambda: order.append("shutdown hook"))
    feed = _Feed([_message(1, "a@x")])
    server.bot.get_events = feed.get_events  # type: ignore[method-assign]

    async def me() -> Any:
        from vkworkspace.types.user import BotInfo

        return BotInfo.model_validate({"userId": "1", "nick": "bot"})

    server.bot.me = me  # type: ignore[method-assign]

    running = asyncio.create_task(server.start())
    await started.wait()
    server.stop()
    await asyncio.wait_for(running, timeout=5)
    assert order == ["handler finished", "shutdown hook"]


async def test_failing_error_handler_is_logged_and_does_not_stop_the_bot(caplog):
    """A handler raised, and the error handler raised too: both are in the log."""
    dp = Dispatcher()
    dp._running = True
    handled: list[str] = []

    @dp.message()
    async def on_message(message: Message) -> None:
        if message.chat.chat_id == "a@x":
            raise RuntimeError("handler is broken")
        handled.append(message.text)

    @dp.error()
    async def on_error(event: ErrorEvent) -> None:
        raise ValueError("error handler is broken")

    bot = _Feed([_message(1, "a@x"), _message(2, "b@x")])
    with caplog.at_level(logging.ERROR, logger="vkworkspace.dispatcher"):
        task = asyncio.create_task(dp._polling(bot))
        await _until(lambda: handled == ["m2"])
    assert "handler is broken" in caplog.text
    assert "error handler is broken" in caplog.text
    assert not task.done()
    await _stop(dp, task)
