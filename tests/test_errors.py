"""Error handlers get an ErrorEvent with the update, its typed event and its data."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from vkworkspace import Dispatcher, Router
from vkworkspace.filters import ExceptionMessageFilter, ExceptionTypeFilter
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.types import Chat, ErrorEvent
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


def _message(text: str = "x", payload: dict[str, Any] | None = None) -> Update:
    return Update.model_validate(
        {
            "eventId": 7,
            "type": "newMessage",
            "payload": payload
            if payload is not None
            else {
                "msgId": "1",
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "u@x", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


async def test_error_handler_gets_the_event_and_the_data_of_the_update():
    dp = Dispatcher(db="pool")
    seen: dict[str, Any] = {}

    @dp.message()
    async def broken(message: Message) -> None:
        raise ValueError("bad input")

    @dp.error()
    async def on_error(event: ErrorEvent, event_chat: Chat, db: str, state: Any) -> str:
        seen.update(event=event, chat=event_chat.chat_id, db=db, state=state)
        return "apologised"

    assert await dp.feed_update(_Bot(), _message()) == "apologised"
    event = seen["event"]
    assert isinstance(event.exception, ValueError)
    assert isinstance(event.event, Message)
    assert event.event.text == "x"
    assert event.update.event_id == 7
    assert str(event) == "ValueError: bad input"
    assert seen["chat"] == "a@x"
    assert seen["db"] == "pool"
    assert seen["state"] is not None


async def test_a_handled_error_is_not_logged_as_an_error(caplog):
    dp = Dispatcher()

    @dp.message()
    async def broken(message: Message) -> None:
        raise ValueError("expected")

    @dp.error()
    async def on_error(event: ErrorEvent) -> bool:
        return True

    with caplog.at_level(logging.INFO):
        await dp._process_update(_Bot(), _message())
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


async def test_an_unhandled_error_is_logged_with_its_traceback(caplog):
    dp = Dispatcher()

    @dp.message()
    async def broken(message: Message) -> None:
        raise ValueError("nobody handles me")

    with caplog.at_level(logging.ERROR):
        await dp._process_update(_Bot(), _message())
    assert "Update 7 was not processed" in caplog.text
    assert "nobody handles me" in caplog.text


_got: list[Any] = []


async def _annotated_2x(error: Exception) -> bool:
    _got.append(error)
    return True


async def _unannotated_2x(exc) -> bool:
    _got.append(exc)
    return True


@pytest.mark.parametrize("handler", [_annotated_2x, _unannotated_2x])
async def test_a_2x_error_handler_still_gets_the_exception(handler: Any):
    dp = Dispatcher()
    got = _got
    got.clear()

    @dp.message()
    async def broken(message: Message) -> None:
        raise KeyError("k")

    with pytest.warns(DeprecationWarning, match="get ErrorEvent"):
        dp.error.register(handler, lambda e: isinstance(e, KeyError))

    await dp.feed_update(_Bot(), _message())
    assert len(got) == 1
    assert isinstance(got[0], KeyError)


async def test_storage_failure_reaches_the_error_handler():
    class DownStorage(MemoryStorage):
        async def get_state(self, key: Any) -> str | None:
            raise ConnectionError("redis down")

    dp = Dispatcher(storage=DownStorage())
    told: list[str] = []

    @dp.message()
    async def never(message: Message) -> None:
        return None

    @dp.error()
    async def on_error(event: ErrorEvent) -> bool:
        told.append(str(event))
        return True

    await dp.feed_update(_Bot(), _message())
    assert told == ["ConnectionError: redis down"]


async def test_an_event_that_cannot_be_parsed_reaches_the_error_handler():
    dp = Dispatcher()
    got: list[ErrorEvent] = []

    @dp.error()
    async def on_error(event: ErrorEvent) -> bool:
        got.append(event)
        return True

    await dp.feed_update(_Bot(), _message(payload={"chat": ["not", "a", "chat"]}))
    assert len(got) == 1
    assert got[0].event is None
    assert got[0].update.payload == {"chat": ["not", "a", "chat"]}


async def test_exception_filters_route_errors():
    dp = Dispatcher()
    routed: list[str] = []

    @dp.message()
    async def broken(message: Message) -> None:
        raise RuntimeError(message.text)

    @dp.error(ExceptionTypeFilter(KeyError))
    async def key_error(event: ErrorEvent) -> bool:
        routed.append("key")
        return True

    @dp.error(ExceptionMessageFilter(r"timeout after (\d+)s"))
    async def timeout(event: ErrorEvent, match_exception: Any) -> bool:
        routed.append(f"timeout {match_exception.group(1)}")
        return True

    assert await dp.feed_update(_Bot(), _message("timeout after 30s")) is True
    with pytest.raises(RuntimeError, match="something else"):  # no error handler took it
        await dp.feed_update(_Bot(), _message("something else"))
    assert routed == ["timeout 30"]


async def test_error_handlers_of_subrouters_are_tried_too():
    dp = Dispatcher()
    child = dp.include_router(Router(name="child"))
    order: list[str] = []

    @child.message()
    async def broken(message: Message) -> None:
        raise ValueError

    @child.error()
    async def child_error(event: ErrorEvent) -> bool:
        order.append("child")
        return True

    await dp.feed_update(_Bot(), _message())
    assert order == ["child"]


async def test_an_error_handler_that_takes_state_works_when_the_storage_fails():
    class DownStorage(MemoryStorage):
        async def get_state(self, key: Any) -> str | None:
            raise ConnectionError("redis down")

    dp = Dispatcher(storage=DownStorage())
    told: list[Any] = []

    @dp.message()
    async def never(message: Message) -> None:
        return None

    @dp.error()
    async def on_error(event: ErrorEvent, state: Any, event_chat: Chat) -> bool:
        told.append((state is not None, event_chat.chat_id))
        return True

    await dp.feed_update(_Bot(), _message())
    assert told == [(True, "a@x")]
