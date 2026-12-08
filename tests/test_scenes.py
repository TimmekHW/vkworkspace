"""Scenes, as in aiogram: a quiz through the dispatcher, middleware data, inheritance, order."""

from __future__ import annotations

import dataclasses
import time
from typing import Any

import fakeredis
import pytest

from vkworkspace import Dispatcher, F, Router
from vkworkspace.exceptions import SceneException
from vkworkspace.filters import Command
from vkworkspace.fsm import FSMContext, State, StatesGroup
from vkworkspace.fsm.scene import (
    After,
    Scene,
    SceneAction,
    SceneRegistry,
    ScenesManager,
    _empty_handler,  # pyright: ignore[reportPrivateUsage]
    on,
)
from vkworkspace.fsm.storage.base import SCENES_HISTORY_DESTINY, StorageKey
from vkworkspace.fsm.storage.redis import RedisStorage
from vkworkspace.types.callback_query import CallbackQuery
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


BOT = _Bot()
KEY = StorageKey(bot_id="1000000001", chat_id="a@x", user_id="a@x")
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


def _press(data: str) -> Update:
    return Update.model_validate(
        {
            "eventId": next(_ids),
            "type": "callbackQuery",
            "payload": {
                "queryId": "q",
                "callbackData": data,
                "from": {"userId": "a@x", "firstName": "A"},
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


QUESTIONS = ["Capital of France?", "Capital of Spain?"]
log: list[str] = []


class Quiz(Scene, state="quiz"):
    @on.message.enter()
    async def on_enter(self, message: Message, state: FSMContext, step: int | None = 0) -> None:
        step = step or 0
        if step >= len(QUESTIONS):
            await self.wizard.exit()
            return
        log.append(f"ask {step}")
        await state.update_data(step=step)

    @on.message.exit()
    async def on_exit(self, message: Message, state: FSMContext) -> None:
        log.append(f"result {await state.get_value('answers', {})}")
        await state.set_data({})

    @on.message(F.text == "back")
    async def back(self, message: Message, state: FSMContext) -> None:
        step = await state.get_value("step")
        if not step:
            await self.wizard.exit()
            return
        await self.wizard.back(step=step - 1)

    @on.message(F.text == "exit")
    async def exit(self, message: Message) -> None:
        await self.wizard.exit()

    @on.message(F.text)
    async def answer(self, message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        answers = data.get("answers", {})
        answers[str(data["step"])] = message.text
        await state.update_data(answers=answers)
        await self.wizard.retake(step=data["step"] + 1)


def _quiz_bot(**dispatcher: Any) -> Dispatcher:
    log.clear()
    dp = Dispatcher(**dispatcher)
    dp.message.register(Quiz.as_handler(), Command("quiz"))

    @dp.message(Command("start"))
    async def start(message: Message, scenes: ScenesManager) -> None:
        await scenes.close()
        log.append("start")

    SceneRegistry(dp).add(Quiz)
    fallback = dp.include_router(Router(name="fallback"))

    @fallback.message()
    async def outside(message: Message) -> None:
        log.append(f"outside {message.text}")

    return dp


async def _send(dp: Dispatcher, *texts: str) -> None:
    for text in texts:
        await dp.feed_update(BOT, _message(text))


async def test_a_quiz_runs_through_its_scene_and_ends_outside_it():
    dp = _quiz_bot()
    await _send(dp, "hello", "/quiz", "Paris", "Madrid", "after")
    assert log == [
        "outside hello",
        "ask 0",
        "ask 1",
        "result {'0': 'Paris', '1': 'Madrid'}",
        "outside after",
    ]
    assert await dp.fsm_context(BOT, "a@x").get_state() is None


async def test_back_returns_to_the_previous_step_from_the_history():
    dp = _quiz_bot()
    await _send(dp, "/quiz", "Paris", "back")
    assert log == ["ask 0", "ask 1", "ask 0"]
    state = dp.fsm_context(BOT, "a@x")
    assert await state.get_state() == "quiz"
    assert await state.get_data() == {"step": 0, "answers": {"0": "Paris"}}


async def test_a_command_outside_the_scene_closes_it():
    dp = _quiz_bot()
    await _send(dp, "/quiz", "Paris", "/start", "Paris")
    assert log == ["ask 0", "ask 1", "result {'0': 'Paris'}", "start", "outside Paris"]


async def test_the_history_of_scenes_lives_in_redis_as_json():
    dp = _quiz_bot(storage=RedisStorage(fakeredis.FakeAsyncRedis()))
    await _send(dp, "/quiz", "Paris", "back", "Paris", "Madrid")
    assert log == [
        "ask 0",
        "ask 1",
        "ask 0",
        "ask 1",
        "result {'0': 'Paris', '1': 'Madrid'}",
    ]


async def test_an_expired_session_clears_the_history_of_scenes():
    dp = _quiz_bot(session_timeout=5.0)
    await _send(dp, "/quiz", "Paris")
    history = dataclasses.replace(KEY, destiny=SCENES_HISTORY_DESTINY)
    assert await dp.storage.get_data(history)
    session = dataclasses.replace(KEY, destiny="session")
    await dp.storage.set_data(session, {"at": time.time() - 10})

    await _send(dp, "back")
    assert log[-1] == "outside back"
    assert await dp.storage.get_data(history) == {}


class _Context:
    """A middleware that adds ``test_context`` to the data."""

    async def __call__(self, handler: Any, event: Any, data: dict[str, Any]) -> Any:
        data["test_context"] = "from middleware"
        return await handler(event, data)


entered: list[str] = []


class Target(Scene, state="target"):
    @on.message.enter()
    async def on_enter(self, message: Message, test_context: str) -> None:
        entered.append(test_context)


class Start(Scene, state="start"):
    @on.message.enter()
    async def on_start(self, message: Message) -> None:
        await self.wizard.goto(Target)


class StartWithAfter(Scene, state="start_with_after"):
    @on.message(after=After.goto(Target))
    async def go(self, message: Message) -> None:
        return None


@pytest.mark.parametrize("outer", [True, False])
async def test_middleware_data_reaches_a_scene_entered_with_goto(outer: bool):
    entered.clear()
    dp = Dispatcher()
    SceneRegistry(dp).add(Start, Target)
    dp.message.register(Start.as_handler(), Command("start"))
    if outer:
        dp.message.outer_middleware(_Context())
    else:
        dp.message.middleware(_Context())

    await dp.feed_update(BOT, _message("/start"))
    assert entered == ["from middleware"]


async def test_middleware_data_reaches_a_scene_entered_after_a_handler():
    entered.clear()
    dp = Dispatcher()
    SceneRegistry(dp).add(StartWithAfter, Target)
    dp.message.register(StartWithAfter.as_handler(), Command("start"))
    dp.message.middleware(_Context())

    await dp.feed_update(BOT, _message("/start"))
    await dp.feed_update(BOT, _message("go"))
    assert entered == ["from middleware"]


async def test_entering_with_reset_data_clears_the_data():
    class Fresh(Scene, state="fresh", reset_data_on_enter=True):
        @on.message.enter()
        async def on_enter(self, message: Message, state: FSMContext) -> None:
            log.append(f"data {await state.get_data()}")

    log.clear()
    dp = Dispatcher()
    SceneRegistry(dp).add(Fresh)

    @dp.message(Command("go"))
    async def go(message: Message, state: FSMContext, scenes: ScenesManager) -> None:
        await state.update_data(left="over")
        await scenes.enter(Fresh)

    await dp.feed_update(BOT, _message("/go"))
    assert log == ["data {}"]


async def test_button_presses_reach_a_scene_in_any_state_when_allowed():
    class Menu(Scene, state="menu", callback_query_without_state=True):
        @on.callback_query(F.callback_data == "open")
        async def open(self, query: CallbackQuery) -> None:
            log.append("open")
            await self.wizard.goto(Menu)

        @on.callback_query.enter()
        async def on_enter(self, query: CallbackQuery) -> None:
            log.append("menu")

    log.clear()
    dp = Dispatcher()
    SceneRegistry(dp).add(Menu)
    await dp.feed_update(BOT, _press("open"))
    assert log == ["open", "menu"]
    assert await dp.fsm_context(BOT, "a@x").get_state() == "menu"


async def test_a_scene_takes_a_state_of_a_group():
    class Steps(StatesGroup):
        first = State()

    class First(Scene, state=Steps.first):
        @on.message()
        async def got(self, message: Message) -> None:
            log.append(f"first {message.text}")

    log.clear()
    dp = Dispatcher()
    registry = SceneRegistry(dp)
    registry.add(First)
    assert registry.get(Steps.first) is First
    await dp.fsm_context(BOT, "a@x").set_state(Steps.first)
    await dp.feed_update(BOT, _message("hi"))
    assert log == ["first hi"]


async def test_a_scene_without_the_registry_says_what_is_missing():
    dp = Dispatcher()
    dp.include_router(Quiz.as_router())
    await dp.fsm_context(BOT, "a@x").set_state("quiz")
    with pytest.raises(SceneException, match="'scenes'"):
        await dp.feed_update(BOT, _message("Paris"))


def test_the_registry_refuses_a_second_scene_of_the_same_state_and_an_unknown_one():
    registry = SceneRegistry(Router(), register_on_add=False)
    registry.add(Quiz)
    with pytest.raises(SceneException, match="already exists"):
        registry.add(Quiz)
    with pytest.raises(SceneException, match="not registered"):
        registry.get("nope")
    with pytest.raises(ValueError, match="At least one scene"):
        registry.add()


def test_filters_on_enter_are_deprecated():
    with pytest.warns(DeprecationWarning, match="not checked"):
        on.message.enter(F.text)


# ── Inheritance and order, as in aiogram's tests ──────────────────────


def test_inherit_handlers():
    class ParentScene(Scene):
        @on.message(Command("exit"))
        async def command_exit(self, message: Message) -> None:
            pass

    class ChildScene(ParentScene):
        pass

    assert len(ParentScene.__scene_config__.handlers) == 1
    assert len(ChildScene.__scene_config__.handlers) == 1
    assert ParentScene.__scene_config__.handlers[0].handler is ParentScene.command_exit
    assert ChildScene.__scene_config__.handlers[0].handler is ParentScene.command_exit


def test_override_handlers():
    class ParentScene(Scene):
        @on.message(Command("exit"))
        async def command_exit(self, message: Message) -> int:
            return 1

    class ChildScene(ParentScene):
        @on.message(Command("exit"))
        async def command_exit(self, message: Message) -> int:
            return 2

    assert len(ChildScene.__scene_config__.handlers) == 1
    assert ChildScene.__scene_config__.handlers[0].handler is ChildScene.command_exit
    assert ChildScene.__scene_config__.handlers[0].handler is not ParentScene.command_exit


def test_inherit_and_override_actions():
    class ParentScene(Scene):
        @on.message.enter()
        async def on_enter(self, message: Message) -> int:
            return 1

    class Inherits(ParentScene):
        pass

    class Overrides(ParentScene):
        @on.message.enter()
        async def on_enter(self, message: Message) -> int:
            return 2

    def enter_of(scene: type[Scene]) -> Any:
        return scene.__scene_config__.actions[SceneAction.enter]["message"].callback

    assert enter_of(Inherits) is ParentScene.on_enter
    assert enter_of(Overrides) is Overrides.on_enter


def test_override_non_function_handler_by_function():
    class ParentScene(Scene):
        do_exit = on.message(Command("exit"), after=After.exit())

    class ChildScene1(ParentScene):
        pass

    class ChildScene2(ParentScene):
        do_exit = on.message(Command("exit"), after=After.back())

    class ChildScene3(ParentScene):
        @on.message(Command("exit"), after=After.back())
        async def do_exit(self, message: Message) -> None:
            pass

    parent = ParentScene.__scene_config__.handlers
    child_1 = ChildScene1.__scene_config__.handlers
    child_2 = ChildScene2.__scene_config__.handlers
    child_3 = ChildScene3.__scene_config__.handlers
    assert len(parent) == len(child_1) == len(child_2) == len(child_3) == 1
    assert child_1[0].handler is _empty_handler
    assert child_1[0].after == parent[0].after
    assert child_2[0].handler is _empty_handler
    assert child_2[0].after != parent[0].after
    assert child_3[0].handler is not _empty_handler


def _handler_names(scene: type[Scene]) -> list[str]:
    return [h.handler.__name__ for h in scene.__scene_config__.handlers]


def test_handlers_keep_the_order_of_the_class():
    class Scene1(Scene):
        @on.message()
        async def handler1(self, message: Message) -> None:
            pass

        @on.message()
        async def handler2(self, message: Message) -> None:
            pass

    class Scene2(Scene):
        @on.message()
        async def handler2(self, message: Message) -> None:
            pass

        @on.message()
        async def handler1(self, message: Message) -> None:
            pass

    assert _handler_names(Scene1) == ["handler1", "handler2"]
    assert _handler_names(Scene2) == ["handler2", "handler1"]


def test_inherited_handlers_follow_the_mro():
    class Scene1(Scene):
        @on.message()
        async def handler1(self, message: Message) -> None:
            pass

        @on.message()
        async def handler2(self, message: Message) -> None:
            pass

    class Scene2(Scene1):
        @on.message()
        async def handler3(self, message: Message) -> None:
            pass

        @on.message()
        async def handler2(self, message: Message) -> None:
            pass

    assert _handler_names(Scene2) == ["handler3", "handler1", "handler2"]
