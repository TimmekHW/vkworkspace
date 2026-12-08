"""Command reads captions and takes magic=; CallbackDataFactory packs values that come back."""

from __future__ import annotations

import enum
import logging
import uuid
import warnings
from typing import Any

import pytest

from vkworkspace import Dispatcher, F
from vkworkspace.dispatcher.event.bases import UNHANDLED
from vkworkspace.filters import (
    CallbackData,
    CallbackDataFactory,
    Command,
    CommandObject,
    RegexpFilter,
)
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


def _message(text: str | None = None, caption: str | None = None) -> Update:
    payload: dict[str, Any] = {
        "msgId": "1",
        "chat": {"chatId": "a@x", "type": "private"},
        "from": {"userId": "a@x", "firstName": "U"},
        "timestamp": 1,
    }
    if text is not None:
        payload["text"] = text
    if caption is not None:
        payload["parts"] = [
            {"type": "file", "payload": {"fileId": "f1", "type": "image", "caption": caption}}
        ]
    return Update.model_validate({"eventId": 1, "type": "newMessage", "payload": payload})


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


async def test_a_command_in_a_file_caption_reaches_its_handler():
    dp = Dispatcher()
    got: list[str] = []

    @dp.message(Command("report"))
    async def report(message: Message, command: CommandObject) -> None:
        got.append(command.args)

    @dp.message(RegexpFilter(r"^#(\w+)"))
    async def tagged(message: Message, regexp_match: Any) -> None:
        got.append(regexp_match.group(1))

    await dp.feed_update(_Bot(), _message(caption="/report weekly"))
    await dp.feed_update(_Bot(), _message(caption="#invoice for March"))
    assert got == ["weekly", "invoice"]


async def test_command_magic_checks_the_command_object():
    dp = Dispatcher()

    @dp.message(Command("ban", magic=F.args))
    async def ban(message: Message, command: CommandObject) -> str:
        return command.args

    assert await dp.feed_update(_Bot(), _message("/ban")) is UNHANDLED
    assert await dp.feed_update(_Bot(), _message("/ban bob")) == "bob"


def test_a_multi_character_punctuation_prefix_is_flagged():
    with pytest.warns(UserWarning, match=r"prefix=\('/', '!'\)"):
        Command("start", prefix="/!")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        Command("start", prefix=("/!",))
        Command("start", prefix=("/", "!"))


def test_regexp_match_is_an_alias_of_match():
    import re

    command = CommandObject(
        prefix="/", command="x", args="", raw_text="/x", match=re.match("x", "x")
    )
    assert command.regexp_match is command.match


class Color(enum.Enum):
    RED = "red"


class Pick(CallbackDataFactory, prefix="pick"):
    color: Color
    note: str | None = None
    on: bool = False
    ref: uuid.UUID | None = None


def test_an_empty_string_and_none_come_back_as_they_were():
    class Named(CallbackDataFactory, prefix="n"):
        name: str = "guest"
        limit: int | None = 5

    assert Named.unpack(Named(name="", limit=None).pack()) == Named(name="", limit=None)


def test_values_pack_so_that_they_come_back():
    ident = uuid.UUID(int=255)
    packed = Pick(color=Color.RED, note=None, on=True, ref=ident).pack()
    assert packed == f"pick:red::1:{ident.hex}"
    back = Pick.unpack(packed)
    assert back == Pick(color=Color.RED, note=None, on=True, ref=ident)


def test_a_value_holding_the_separator_cannot_be_packed():
    with pytest.raises(ValueError, match="separator"):
        Pick(color=Color.RED, note="12:30").pack()


def test_a_prefix_holding_the_separator_is_refused():
    with pytest.raises(ValueError, match="cannot be part of the prefix"):

        class Bad(CallbackDataFactory, prefix="a:b"):
            x: int


def test_the_string_filter_points_to_the_factory():
    with pytest.raises(TypeError, match="CallbackDataFactory"):

        class Product(CallbackData, prefix="product"):  # type: ignore[call-arg]
            pass


async def test_a_press_with_the_prefix_that_does_not_fit_is_logged(caplog):
    dp = Dispatcher()

    @dp.callback_query(Pick.filter())
    async def picked(query: CallbackQuery, callback_data: Pick) -> str:
        return callback_data.color.value

    with caplog.at_level(logging.WARNING, logger="vkworkspace.filters.callback_data"):
        packed = Pick(color=Color.RED).pack()
        assert packed == "pick:red::0:"
        assert await dp.feed_update(_Bot(), _press(packed)) == "red"
        assert await dp.feed_update(_Bot(), _press("pick:blue::0:")) is UNHANDLED
    assert (
        "Button data with the prefix of Pick does not fit it: color: Input should be" in caplog.text
    )
    assert "blue" not in caplog.text  # the data of a button is logged at DEBUG only
