"""Routing as in aiogram: outer and inner middlewares, router filters, flags, filter results."""

from __future__ import annotations

import re
from typing import Any

import pytest

from vkworkspace import Dispatcher, F, Router
from vkworkspace.dispatcher.event.bases import UNHANDLED, CancelHandler, SkipHandler, skip
from vkworkspace.dispatcher.flags import flags, get_flag
from vkworkspace.filters import Command, CommandObject
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


def _message(text: str, chat: str = "a@x", chat_type: str = "private") -> Update:
    return Update.model_validate(
        {
            "eventId": 1,
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": chat, "type": chat_type},
                "from": {"userId": "u@x", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


def _press(data: str) -> Update:
    return Update.model_validate(
        {
            "eventId": 2,
            "type": "callbackQuery",
            "payload": {
                "queryId": "q",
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


async def test_outer_middleware_runs_before_the_filters_for_every_event():
    dp = Dispatcher()
    seen: list[str] = []

    @dp.message.outer_middleware
    async def outer(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        seen.append(f"outer {event.text}")
        return await handler(event, data)

    @dp.message(F.text == "hi")
    async def hi(message: Message) -> None:
        seen.append("handler")

    await dp.feed_update(_Bot(), _message("hi"))
    await dp.feed_update(_Bot(), _message("no handler for this"))
    assert seen == ["outer hi", "handler", "outer no handler for this"]


async def test_inner_middleware_wraps_only_the_handler_that_matched_and_sees_it():
    dp = Dispatcher()
    child = dp.include_router(Router(name="child"))
    seen: list[Any] = []

    @dp.message.middleware()
    async def parent_inner(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        seen.append(("parent", data["handler"].callback.__name__, get_flag(data, "rate")))
        return await handler(event, data)

    @child.message.middleware
    async def child_inner(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        seen.append(("child", data["event_router"].name))
        return await handler(event, data)

    @child.message(F.text == "go", flags={"rate": 5})
    async def go(message: Message) -> str:
        return "went"

    assert await dp.feed_update(_Bot(), _message("go")) == "went"
    assert await dp.feed_update(_Bot(), _message("nothing")) is UNHANDLED
    assert seen == [("parent", "go", 5), ("child", "child")]


async def test_flags_set_by_decorator_reach_the_middleware():
    dp = Dispatcher()
    got: list[Any] = []

    @dp.message.middleware
    async def read(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        got.append(get_flag(data, "chat_action"))
        return await handler(event, data)

    @dp.message()
    @flags.chat_action("typing")
    async def handler(message: Message) -> None:
        return None

    await dp.feed_update(_Bot(), _message("x"))
    assert got == ["typing"]


async def test_update_outer_middleware_sees_every_event_type_with_its_context():
    dp = Dispatcher(db="pool")
    seen: list[tuple[str, str | None, bool, str]] = []

    @dp.update.outer_middleware
    async def log_context(handler: Any, event: Update, data: dict[str, Any]) -> Any:
        chat = data["event_chat"]
        chat_id = chat.chat_id if chat else None
        seen.append((event.type, chat_id, data["state"] is not None, data["db"]))
        return await handler(event, data)

    @dp.callback_query()
    async def press(query: CallbackQuery) -> None:
        return None

    await dp.feed_update(_Bot(), _message("x"))
    await dp.feed_update(_Bot(), _press("y"))
    assert seen == [("newMessage", "a@x", True, "pool"), ("callbackQuery", "a@x", True, "pool")]


async def test_router_filter_skips_the_router_and_its_subrouters():
    dp = Dispatcher()
    private = dp.include_router(Router(name="private"))
    inner = private.include_router(Router(name="inner"))
    other = dp.include_router(Router(name="other"))
    private.message.filter(F.chat.type == "private")
    handled: list[str] = []

    @inner.message()
    async def in_private(message: Message) -> None:
        handled.append("private")

    @other.message()
    async def anywhere(message: Message) -> None:
        handled.append("other")

    await dp.feed_update(_Bot(), _message("x", chat_type="private"))
    await dp.feed_update(_Bot(), _message("x", chat="g@chat", chat_type="group"))
    assert handled == ["private", "other"]


async def test_router_filter_result_reaches_the_handlers_below():
    dp = Dispatcher()
    router = dp.include_router(Router())
    router.message.filter(F.text.regexp(r"order (\d+)").as_("order"))
    got: list[str] = []

    @router.message()
    async def handler(message: Message, order: re.Match[str]) -> None:
        got.append(order.group(1))

    await dp.feed_update(_Bot(), _message("order 42"))
    assert got == ["42"]


async def test_skip_in_a_router_middleware_skips_the_whole_update():
    """As in aiogram: SkipHandler from an outer middleware is not a "try the next router"."""
    dp = Dispatcher()
    first = dp.include_router(Router(name="first"))
    second = dp.include_router(Router(name="second"))
    handled: list[str] = []

    @first.message.outer_middleware
    async def skip_it(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        skip()

    @first.message()
    async def never(message: Message) -> None:
        handled.append("first")

    @second.message()
    async def not_tried(message: Message) -> None:
        handled.append("second")

    assert await dp.feed_update(_Bot(), _message("x")) is UNHANDLED
    assert handled == []


async def test_cancel_in_a_middleware_drops_the_event_without_an_error(caplog):
    dp = Dispatcher()
    errors: list[Any] = []

    @dp.message.outer_middleware
    async def drop(handler: Any, event: Message, data: dict[str, Any]) -> Any:
        raise CancelHandler

    @dp.message()
    async def never(message: Message) -> str:
        return "handled"

    @dp.error()
    async def on_error(event: Any) -> None:
        errors.append(event)

    assert await dp.feed_update(_Bot(), _message("x")) is UNHANDLED
    assert errors == []


async def test_cancel_in_a_handler_drops_the_update_before_the_sub_routers():
    dp = Dispatcher()
    child = dp.include_router(Router(name="child"))
    handled: list[str] = []

    @dp.message()
    async def cancel(message: Message) -> None:
        raise CancelHandler

    @child.message()
    async def not_tried(message: Message) -> None:
        handled.append("child")

    assert await dp.feed_update(_Bot(), _message("x")) is UNHANDLED
    assert handled == []


async def test_not_in_no_state_is_some_state():
    from vkworkspace.filters import StateFilter

    dp = Dispatcher()

    @dp.message(~StateFilter(None))
    async def in_a_state(message: Message) -> str:
        return "in a state"

    assert await dp.feed_update(_Bot(), _message("x")) is UNHANDLED
    await dp.fsm_context(_Bot(), "a@x", "u@x").set_state("form:name")
    assert await dp.feed_update(_Bot(), _message("x")) == "in a state"


async def test_plain_function_filters_get_only_what_they_name():
    dp = Dispatcher(admins={"u@x"})

    @dp.message(lambda m: m.text == "hi", lambda m, admins: m.from_user.user_id in admins)
    async def hi(message: Message) -> str:
        return "hi"

    assert await dp.feed_update(_Bot(), _message("hi")) == "hi"


async def test_a_filter_returning_none_does_not_match():
    dp = Dispatcher()

    def forgot_to_return(message: Message) -> None:
        message.text.upper()

    @dp.message(forgot_to_return)
    async def never(message: Message) -> str:
        return "matched"

    assert await dp.feed_update(_Bot(), _message("x")) is UNHANDLED


def test_a_filter_that_is_not_callable_is_refused_at_registration():
    dp = Dispatcher()
    with pytest.raises(TypeError, match="must be callable or a magic filter"):

        @dp.message("start")
        async def start(message: Message) -> None:
            return None


async def test_a_plain_filter_returning_a_coroutine_is_an_error():
    dp = Dispatcher()
    errors: list[str] = []

    async def check(message: Message) -> bool:
        return True

    @dp.message(lambda m: check(m))
    async def never(message: Message) -> None:
        return None

    @dp.error()
    async def on_error(event: Any) -> None:
        errors.append(str(event))

    await dp.feed_update(_Bot(), _message("x"))
    assert len(errors) == 1
    assert "returned an awaitable" in errors[0]


async def test_magic_filter_value_goes_to_the_handler():
    dp = Dispatcher()
    got: list[str] = []

    @dp.message(F.text.as_("text"))
    async def handler(message: Message, text: str) -> None:
        got.append(text)

    await dp.feed_update(_Bot(), _message("hello"))
    assert got == ["hello"]


async def test_filters_injections_survive_and_or_not():
    dp = Dispatcher()
    got: list[str] = []

    @dp.message(Command("ban") & ~Command("unban"), F.text)
    async def ban(message: Message, command: CommandObject) -> None:
        got.append(command.args)

    @dp.message(Command("a") | Command("b"))
    async def a_or_b(message: Message, command: CommandObject) -> None:
        got.append(command.command)

    await dp.feed_update(_Bot(), _message("/ban bob"))
    await dp.feed_update(_Bot(), _message("/b"))
    assert got == ["bob", "b"]


def test_include_router_returns_it_and_refuses_loops():
    dp = Dispatcher()
    parent = dp.include_router(Router(name="parent"))
    child = parent.include_router(Router(name="child"))
    assert child.parent_router is parent
    assert list(child.chain_head) == [child, parent, dp]
    with pytest.raises(RuntimeError, match="already included"):
        child.include_router(parent)
    alone = Router(name="alone")
    with pytest.raises(RuntimeError, match="loop"):
        alone.include_router(alone)
    top = Router(name="top")
    below = top.include_router(Router(name="below"))
    with pytest.raises(RuntimeError, match="loop"):
        below.include_router(top)
    loose = Router(name="loose")
    loose.include_router(Router(name="leaf"))
    with pytest.raises(RuntimeError, match="cannot be included"):
        loose.include_router(Dispatcher())
    with pytest.raises(TypeError):
        dp.include_router("router")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at least one router"):
        dp.include_routers()


async def test_what_a_skipped_handler_got_does_not_reach_the_next_one():
    dp = Dispatcher()
    seen: list[Any] = []

    async def admin(message: Message) -> dict[str, bool]:
        return {"is_admin": True}

    @dp.message(admin)
    async def admin_only(message: Message, is_admin: bool) -> None:
        raise SkipHandler

    @dp.message()
    async def everyone(message: Message, is_admin: bool = False) -> None:
        seen.append(is_admin)

    await dp.feed_update(_Bot(), _message("x"))
    assert seen == [False]
