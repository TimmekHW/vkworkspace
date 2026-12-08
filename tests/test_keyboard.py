"""The keyboard builder lays buttons out as aiogram does; sends refuse what they cannot send."""

from __future__ import annotations

import json

import pytest

from vkworkspace.client.bot import Bot
from vkworkspace.filters import CallbackDataFactory
from vkworkspace.types.keyboard import Button
from vkworkspace.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardButton


def _texts(builder: InlineKeyboardBuilder) -> list[list[str]]:
    return [[b["text"] for b in row] for row in builder.as_markup()]


def _five() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for text in "12345":
        builder.button(text=text, callback_data=text)
    return builder


def test_adjust_repeats_the_last_size_or_cycles_with_repeat():
    assert _texts(_five().adjust(1, 2)) == [["1"], ["2", "3"], ["4", "5"]]
    assert _texts(_five().adjust(1, 2, repeat=True)) == [["1"], ["2", "3"], ["4"], ["5"]]


def test_buttons_fill_a_row_and_rows_keep_the_call_order():
    builder = InlineKeyboardBuilder()
    builder.button(text="A", callback_data="a")
    builder.button(text="B", callback_data="b")
    builder.row(InlineKeyboardButton("C", "c"), InlineKeyboardButton("D", "d"))
    builder.button(text="E", callback_data="e")
    assert _texts(builder) == [["A", "B"], ["C", "D", "E"]]


def test_a_row_holds_at_most_max_width_buttons():
    with pytest.raises(ValueError, match="1 to 8"):
        _five().adjust(9)
    builder = InlineKeyboardBuilder()
    for i in range(10):
        builder.button(text=str(i), callback_data=str(i))
    assert [len(row) for row in builder.as_markup()] == [8, 2]


def test_callback_data_factory_is_packed():
    class Buy(CallbackDataFactory, prefix="buy"):
        product: int

    builder = InlineKeyboardBuilder().button(text="Buy", callback_data=Buy(product=42))
    assert builder.as_markup() == [[{"text": "Buy", "callbackData": "buy:42", "style": "primary"}]]


def test_copy_is_independent_and_attach_and_from_markup_work():
    original = _five().adjust(2)
    copied = original.copy()
    next(copied.buttons).text = "changed"
    assert _texts(original)[0] == ["1", "2"]
    joined = InlineKeyboardBuilder().button(text="top", callback_data="t").attach(original)
    assert _texts(joined) == [["top"], ["1", "2"], ["3", "4"], ["5"]]
    again = InlineKeyboardBuilder.from_markup(original.as_markup())
    assert again.as_markup() == original.as_markup()


@pytest.mark.parametrize(
    "keyboard",
    [
        [[InlineKeyboardButton("OK", "ok")]],
        ((InlineKeyboardButton("OK", "ok"),),),
        [[{"text": "OK", "callbackData": "ok", "style": "primary"}]],
        [[Button(text="OK", callbackData="ok", style="primary")]],
    ],
)
def test_send_methods_take_rows_of_buttons(keyboard: object):
    rows = json.loads(Bot._keyboard_json(keyboard) or "[]")
    assert rows[0][0]["text"] == "OK"
    assert rows[0][0]["callbackData"] == "ok"


@pytest.mark.parametrize("keyboard", [{"inline_keyboard": []}, 42, [["not a button"]]])
def test_a_keyboard_that_cannot_be_sent_is_an_error_not_a_message_without_buttons(keyboard: object):
    with pytest.raises(TypeError):
        Bot._keyboard_json(keyboard)


def test_format_builder_is_sent_and_an_unknown_format_is_an_error():
    from vkworkspace.utils.format_builder import FormatBuilder

    builder = FormatBuilder("hello world").bold(0, 5)
    assert json.loads(Bot._format_json(builder) or "{}") == builder.build()
    with pytest.raises(TypeError, match="format_"):
        Bot._format_json(42)
