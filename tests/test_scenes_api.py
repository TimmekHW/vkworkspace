"""Scene API pieces, after aiogram's unit tests: history, wizard data, actions, registry."""

from __future__ import annotations

from typing import Any

import pytest

from vkworkspace import Dispatcher, F, Router
from vkworkspace.exceptions import SceneException
from vkworkspace.filters import Command
from vkworkspace.fsm import FSMContext
from vkworkspace.fsm.scene import (
    ActionContainer,
    After,
    HistoryManager,
    ObserverDecorator,
    Scene,
    SceneAction,
    SceneRegistry,
    ScenesManager,
    SceneWizard,
    on,
)
from vkworkspace.fsm.storage.base import StorageKey
from vkworkspace.fsm.storage.memory import MemoryStorage, MemoryStorageRecord
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


BOT = _Bot()
_ids = iter(range(1, 1_000_000))


def _message(text: str) -> Update:
    return Update.model_validate(
        {
            "eventId": next(_ids),
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": "a@x", "type": "private"},
                "from": {"userId": "a@x", "firstName": "A"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


def _state() -> FSMContext:
    return FSMContext(MemoryStorage(), StorageKey(bot_id="1", chat_id="a@x", user_id="a@x"))


async def test_the_history_keeps_the_last_states_and_rolls_back():
    state = _state()
    history = HistoryManager(state, size=2)
    assert await history.get() is None
    assert await history.pop() is None
    assert await history.all() == []

    for name in ("one", "two", "three"):
        await history.push(name, {"at": name})
    assert await history.all() == [
        MemoryStorageRecord(state="two", data={"at": "two"}),
        MemoryStorageRecord(state="three", data={"at": "three"}),
    ]
    assert await history.get() == MemoryStorageRecord(state="three", data={"at": "three"})

    await state.set_state("four")
    await state.set_data({"at": "four"})
    await history.snapshot()
    assert (await history.get()) == MemoryStorageRecord(state="four", data={"at": "four"})

    assert await history.rollback() == "four"
    assert await history.rollback() == "three"
    assert await state.get_data() == {"at": "three"}
    await history.clear()
    assert await history.rollback() is None
    assert await state.get_state() is None
    assert await state.get_data() == {}


log: list[str] = []


class First(Scene, state="first"):
    @on.message.enter()
    async def on_enter(self, message: Message) -> None:
        log.append("enter first")

    @on.message.leave()
    async def on_leave(self, message: Message) -> None:
        log.append("leave first")

    @on.message.back()
    async def on_back(self, message: Message) -> None:
        log.append("back from first")

    @on.message(F.text == "next")
    async def go_next(self, message: Message) -> None:
        await self.wizard.goto(Second)

    @on.message(F.text == "data")
    async def data(self, message: Message) -> None:
        await self.wizard.set_data({"a": 1})
        await self.wizard.update_data({"b": 2}, c=3)
        data = await self.wizard.get_data()
        log.append(f"data {sorted(data.items())} {await self.wizard.get_value('b')}")
        await self.wizard.clear_data()
        log.append(f"cleared {await self.wizard.get_value('a', 'none')}")


class Second(Scene, state="second", reset_history_on_enter=False):
    @on.message.enter()
    async def on_enter(self, message: Message) -> None:
        log.append("enter second")

    @on.message(F.text == "back")
    async def back(self, message: Message) -> None:
        await self.wizard.back()


class Fresh(Scene, state="fresh", reset_history_on_enter=True):
    @on.message.enter()
    async def on_enter(self, message: Message, scenes: ScenesManager) -> None:
        log.append(f"fresh history {await scenes.history.all()}")


def _bot() -> Dispatcher:
    log.clear()
    dp = Dispatcher()
    dp.message.register(First.as_handler(), Command("first"))
    dp.message.register(Fresh.as_handler(), Command("fresh"))
    SceneRegistry(dp).add(First, Second, Fresh)
    return dp


async def _send(dp: Dispatcher, *texts: str) -> None:
    for text in texts:
        await dp.feed_update(BOT, _message(text))


async def test_leave_and_back_actions_run_on_goto_and_back():
    dp = _bot()
    await _send(dp, "/first", "next", "back")
    assert log == ["enter first", "leave first", "enter second", "enter first"]
    assert await dp.fsm_context(BOT, "a@x").get_state() == "first"


async def test_the_wizard_keeps_the_data_of_the_state():
    dp = _bot()
    await _send(dp, "/first", "data")
    assert log == ["enter first", "data [('a', 1), ('b', 2), ('c', 3)] 2", "cleared none"]


async def test_entering_with_reset_history_clears_it():
    dp = _bot()
    await _send(dp, "/first", "next", "/fresh")
    assert log[-1] == "fresh history []"


async def test_entering_an_unknown_scene_is_an_error():
    dp = Dispatcher()
    SceneRegistry(dp)

    @dp.message()
    async def enter(message: Message, scenes: ScenesManager) -> None:
        await scenes.enter("nowhere")

    with pytest.raises(SceneException, match="'nowhere' is not registered"):
        await dp.feed_update(BOT, _message("x"))


async def test_closing_without_an_active_scene_does_nothing():
    dp = Dispatcher()
    SceneRegistry(dp)
    closed: list[bool] = []

    @dp.message()
    async def close(message: Message, scenes: ScenesManager) -> None:
        await scenes.close()
        closed.append(True)

    await dp.feed_update(BOT, _message("x"))
    assert closed == [True]


async def test_after_back_and_the_action_containers():
    calls: list[str] = []

    class Wizard:
        async def goto(self, target: Any) -> None:
            calls.append(f"goto {target}")

        async def leave(self) -> None:
            calls.append("leave")

        async def exit(self) -> None:
            calls.append("exit")

        async def back(self) -> None:
            calls.append("back")

    marker = on.message(F.text == "x")
    wizard: Any = Wizard()
    for container in (marker.enter(First), marker.leave(), marker.exit(), marker.back()):
        await container.execute(wizard)
    await ActionContainer("x", (), SceneAction.enter).execute(wizard)  # no target: nothing
    assert calls == [f"goto {First}", "leave", "exit", "back"]
    assert After.back() == After(action=SceneAction.back)
    assert on.message.exit().action is SceneAction.exit


def test_a_marker_takes_only_functions():
    with pytest.raises(TypeError, match="Only function or method is allowed"):
        ObserverDecorator("message", ())(object())  # type: ignore[arg-type]


async def test_retake_without_a_state_and_an_action_without_a_scene_are_errors():
    class Stateless(Scene):
        pass

    wizard = SceneWizard(
        Stateless.__scene_config__,
        manager=Any,
        state=_state(),
        update_type="message",
        event=None,
        data={},
    )  # type: ignore[arg-type]
    with pytest.raises(SceneException, match="state is not specified"):
        await wizard.retake()
    with pytest.raises(SceneException, match="not initialized"):
        await wizard.enter()


def test_the_registry_adds_to_a_router_it_is_given_or_registers():
    root, other = Router(name="root"), Router(name="other")
    registry = SceneRegistry(root, register_on_add=False)
    registry.add(First)
    assert root.sub_routers == []
    registry.add(Second, router=other)
    assert len(other.sub_routers) == 1
    registry.register(Fresh)
    assert len(root.sub_routers) == 1
    with pytest.raises(SceneException, match="must be a subclass of Scene"):
        registry.get(42)  # type: ignore[arg-type]
    assert "SceneHandlerWrapper" in str(other.sub_routers[0].message.handlers[0].callback)
