"""States and groups as in aiogram: as filters, nested names, StateFilter, FSMContext."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from vkworkspace import Dispatcher
from vkworkspace.dispatcher.event.bases import UNHANDLED
from vkworkspace.filters import StateFilter
from vkworkspace.fsm import FSMContext, State, StatesGroup, any_state, default_state
from vkworkspace.fsm.storage.base import StorageKey
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class Form(StatesGroup):
    name = State()
    age = State()
    done = State("finished")

    class Confirm(StatesGroup):
        yes = State()


class Survey(StatesGroup):
    class Confirm(StatesGroup):
        yes = State()


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


def _message(text: str = "x") -> Update:
    return Update.model_validate(
        {
            "eventId": 1,
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "a@x", "firstName": "U"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


def test_state_names_keep_the_group_path_and_their_own_name():
    assert Form.name.state == "Form:name"
    assert Form.done.state == "Form:finished"
    assert Form.Confirm.yes.state == "Form.Confirm:yes"
    assert Survey.Confirm.yes.state == "Survey.Confirm:yes"  # no clash with Form.Confirm
    assert default_state.state is None


def test_a_group_contains_its_nested_states_and_groups():
    assert Form.Confirm.yes in Form
    assert "Form.Confirm:yes" in Form
    assert Form.Confirm in Form
    assert Survey.Confirm.yes not in Form
    assert Form.Confirm.get_root() is Form
    assert [s.state for s in Form] == ["Form:name", "Form:age", "Form:finished", "Form.Confirm:yes"]


async def _route(state: str | None, *filters: Any) -> Any:
    dp = Dispatcher()
    if state is not None:
        await dp.fsm_context(_Bot(), "a@x").set_state(state)

    @dp.message(*filters)
    async def handler(message: Message) -> str:
        return "matched"

    return await dp.feed_update(_Bot(), _message())


@pytest.mark.parametrize(
    ("current", "flt", "matched"),
    [
        ("Form:name", Form.name, True),
        ("Form:age", Form.name, False),
        (None, Form.name, False),  # 2.x: a State as a filter matched every message
        ("Form.Confirm:yes", Form, True),  # a group: any of its states
        (None, Form, False),
        ("Form:age", StateFilter(Form.name, Form.age), True),
        ("Form.Confirm:yes", StateFilter(Form), True),
        ("Survey.Confirm:yes", StateFilter(Form), False),
        ("Form:name", StateFilter("*"), True),
        (None, StateFilter("*"), True),  # as in aiogram: any state, none included
        (None, StateFilter(any_state), True),
        (None, StateFilter(None), True),
        (None, StateFilter(default_state), True),
        ("Form:name", StateFilter(default_state), False),
    ],
)
async def test_states_as_filters(current: str | None, flt: Any, matched: bool):
    result = await _route(current, flt)
    assert (result == "matched") is matched
    if not matched:
        assert result is UNHANDLED


def test_state_filter_refuses_nothing_and_strangers():
    with pytest.raises(ValueError, match="at least one state"):
        StateFilter()
    with pytest.raises(TypeError, match="takes states"):
        StateFilter(42)  # type: ignore[arg-type]


async def test_fsm_context_values_and_updates():
    storage = MemoryStorage()
    key = StorageKey("1000000001", "a@x", "a@x")
    state = FSMContext(storage, key)
    await state.update_data({"user-id": 42}, name="Ann")
    assert await state.get_value("user-id") == 42
    assert await state.get_value("missing", "default") == "default"
    assert state.storage is storage
    assert state.key == key


async def test_fsm_context_of_another_user_is_the_one_its_handlers_see():
    dp = Dispatcher(fsm_strategy="chat")
    await dp.fsm_context(_Bot(), "a@x", "someone@x").set_state(Form.age)
    seen: list[str | None] = []

    @dp.message()
    async def handler(message: Message, raw_state: str | None) -> None:
        seen.append(raw_state)

    await dp.feed_update(_Bot(), _message())
    assert seen == ["Form:age"]  # "chat": one state for everyone in the chat


async def test_memory_storage_keeps_no_record_for_reads_or_cleared_state():
    storage = MemoryStorage()
    key = StorageKey("b", "c", "u")
    assert await storage.get_state(key) is None
    assert await storage.get_data(key) == {}
    await storage.set_state(key, "Form:name")
    await storage.set_data(key, {"a": 1})
    await storage.set_state(key, None)
    await storage.set_data(key, {})
    assert storage._storage == {}


async def test_memory_storage_close_keeps_the_data():
    storage = MemoryStorage()
    key = StorageKey("b", "c", "u")
    await storage.set_state(key, "Form:name")
    await storage.close()
    assert await storage.get_state(key) == "Form:name"


async def test_memory_storage_warns_once_about_data_redis_would_refuse(caplog):
    storage = MemoryStorage()
    key = StorageKey("b", "ivanov@corp.test", "ivanov@corp.test")
    with caplog.at_level(logging.WARNING, logger="vkworkspace.fsm.storage.memory"):
        await storage.set_data(key, {"lock": object()})
        await storage.set_data(key, {"lock": object()})
    assert caplog.text.count("cannot be stored as JSON") == 1
    assert "FSM data of private chat #" in caplog.text
    assert "ivanov" not in caplog.text
