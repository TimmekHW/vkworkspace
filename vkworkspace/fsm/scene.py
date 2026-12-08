"""Scenes: a step of a conversation as a class with its own handlers, as in aiogram.

Example::

    class Quiz(Scene, state="quiz"):
        @on.message.enter()
        async def on_enter(self, message: Message) -> None:
            await message.answer("2 + 2 = ?")

        @on.message(F.text == "4")
        async def right(self, message: Message) -> None:
            await message.answer("Right")
            await self.wizard.exit()

        @on.message()
        async def wrong(self, message: Message) -> None:
            await message.answer("Try again")

        cancel = on.message(F.text == "cancel", after=After.exit())

    dp = Dispatcher()
    registry = SceneRegistry(dp)
    registry.add(Quiz)
    dp.message.register(Quiz.as_handler(), Command("quiz"))

The handlers of a scene work only while the conversation is in its state.
A handler gets the scene as ``self``: ``self.wizard`` moves between scenes
(``goto``, ``back``, ``exit``, ``retake``) and keeps the data of the state.
Any handler can ask for ``scenes`` (:class:`ScenesManager`) to enter a
scene or close the active one.
"""

from __future__ import annotations

import inspect
import logging
import warnings
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Any, ClassVar, TypeVar, cast, overload

from ..dispatcher.event.handler import CallableObject, CallbackType
from ..dispatcher.flags import extract_flags_from_object
from ..dispatcher.router import Router
from ..exceptions import SceneException
from ..filters.state import StateFilter
from ..utils.class_attrs_resolver import ClassAttrsResolver, get_sorted_mro_attrs_resolver
from .context import FSMContext
from .state import State
from .storage.base import SCENES_HISTORY_DESTINY
from .storage.memory import MemoryStorageRecord

__all__ = [
    "After",
    "HistoryManager",
    "OnMarker",
    "Scene",
    "SceneAction",
    "SceneConfig",
    "SceneRegistry",
    "SceneWizard",
    "ScenesManager",
    "on",
]

logger = logging.getLogger("vkworkspace.scene")

_HANDLERS = "__vkworkspace_handler__"
_ACTIONS = "__vkworkspace_action__"
_F = TypeVar("_F", bound=Callable[..., Any])


class HistoryManager:
    """The states a conversation left, newest last, at most *size*: :meth:`SceneWizard.back`
    returns to them. Kept in the storage under its own destiny.
    """

    def __init__(
        self, state: FSMContext, destiny: str = SCENES_HISTORY_DESTINY, size: int = 10
    ) -> None:
        self._size = size
        self._state = state
        self._history_state = FSMContext(
            storage=state.storage, key=replace(state.key, destiny=destiny)
        )

    async def _history(self) -> list[dict[str, Any]]:
        history = (await self._history_state.get_data()).get("history")
        return list(cast(list[dict[str, Any]], history)) if history else []

    async def push(self, state: str | None, data: dict[str, Any]) -> None:
        history = await self._history()
        history.append({"state": state, "data": data})
        if len(history) > self._size:
            history = history[-self._size :]
        logger.debug("Push state=%s to history", state)
        await self._history_state.update_data(history=history)

    async def pop(self) -> MemoryStorageRecord | None:
        history = await self._history()
        if not history:
            return None
        record = history.pop()
        if history:
            await self._history_state.update_data(history=history)
        else:
            await self._history_state.set_data({})
        logger.debug("Pop state=%s from history", record["state"])
        return MemoryStorageRecord(state=record["state"], data=record["data"])

    async def get(self) -> MemoryStorageRecord | None:
        history = await self._history()
        if not history:
            return None
        return MemoryStorageRecord(**history[-1])

    async def all(self) -> list[MemoryStorageRecord]:
        return [MemoryStorageRecord(**item) for item in await self._history()]

    async def clear(self) -> None:
        logger.debug("Clear history")
        await self._history_state.set_data({})

    async def snapshot(self) -> None:
        await self.push(await self._state.get_state(), await self._state.get_data())

    async def _set_state(self, state: str | None, data: dict[str, Any]) -> None:
        await self._state.set_state(state)
        await self._state.set_data(data)

    async def rollback(self) -> str | None:
        previous = await self.pop()
        if previous is None:
            await self._set_state(None, {})
            return None
        logger.debug("Rollback to state=%s", previous.state)
        await self._set_state(previous.state, previous.data)
        return previous.state


class SceneAction(Enum):
    enter = auto()
    leave = auto()
    exit = auto()
    back = auto()


class ObserverDecorator:
    """``on.message(...)``: marks a method of a scene as a handler or an action."""

    def __init__(
        self,
        name: str,
        filters: tuple[CallbackType, ...],
        action: SceneAction | None = None,
        after: After | None = None,
    ) -> None:
        self.name = name
        self.filters = filters
        self.action = action
        self.after = after

    def _wrap_filter(self, target: CallbackType) -> None:
        handlers: list[HandlerContainer] | None = getattr(target, _HANDLERS, None)
        if not handlers:
            handlers = []
            setattr(target, _HANDLERS, handlers)
        handlers.append(
            HandlerContainer(name=self.name, handler=target, filters=self.filters, after=self.after)
        )

    def _wrap_action(self, target: CallbackType, action: SceneAction) -> None:
        actions: defaultdict[SceneAction, dict[str, CallableObject]] | None = getattr(
            target, _ACTIONS, None
        )
        if actions is None:
            actions = defaultdict(dict)
            setattr(target, _ACTIONS, actions)
        actions[action][self.name] = CallableObject(target)

    def __call__(self, target: _F) -> _F:
        function: Any = target
        if not inspect.isfunction(function):
            msg = "Only function or method is allowed"
            raise TypeError(msg)
        if self.action is None:
            self._wrap_filter(target)
        else:
            self._wrap_action(target, self.action)
        return target

    def leave(self) -> ActionContainer:
        return ActionContainer(self.name, self.filters, SceneAction.leave)

    def enter(self, target: type[Scene]) -> ActionContainer:
        return ActionContainer(self.name, self.filters, SceneAction.enter, target)

    def exit(self) -> ActionContainer:
        return ActionContainer(self.name, self.filters, SceneAction.exit)

    def back(self) -> ActionContainer:
        return ActionContainer(self.name, self.filters, SceneAction.back)


class ActionContainer:
    def __init__(
        self,
        name: str,
        filters: tuple[CallbackType, ...],
        action: SceneAction,
        target: type[Scene] | State | str | None = None,
    ) -> None:
        self.name = name
        self.filters = filters
        self.action = action
        self.target = target

    async def execute(self, wizard: SceneWizard) -> None:
        if self.action == SceneAction.enter and self.target is not None:
            await wizard.goto(self.target)
        elif self.action == SceneAction.leave:
            await wizard.leave()
        elif self.action == SceneAction.exit:
            await wizard.exit()
        elif self.action == SceneAction.back:
            await wizard.back()


@dataclass(slots=True)
class HandlerContainer:
    name: str
    handler: CallbackType
    filters: tuple[CallbackType, ...]
    after: After | None = None


@dataclass
class SceneConfig:
    state: str | None
    """The state of the scene."""
    handlers: list[HandlerContainer]
    """Handlers of the scene."""
    actions: dict[SceneAction, dict[str, CallableObject]]
    """Actions of the scene: enter, leave, exit, back — by event type."""
    reset_data_on_enter: bool | None = None
    """Clear the data of the state on enter."""
    reset_history_on_enter: bool | None = None
    """Clear the history of scenes on enter."""
    callback_query_without_state: bool | None = None
    """Button presses reach the scene in any state."""
    attrs_resolver: ClassAttrsResolver = get_sorted_mro_attrs_resolver
    """The order in which handlers are found in the class and its bases."""


async def _empty_handler(*args: Any, **kwargs: Any) -> None:
    pass


class SceneHandlerWrapper:
    """A handler of a scene, registered on a router: makes the scene and calls the method."""

    def __init__(
        self,
        scene: type[Scene],
        handler: CallbackType,
        after: After | None = None,
        *,
        update_type: str = "message",
    ) -> None:
        self.scene = scene
        self.handler = CallableObject(handler)
        self.after = after
        self.update_type = update_type

    async def __call__(self, event: Any, **kwargs: Any) -> Any:
        state: FSMContext | None = kwargs.get("state")
        scenes: ScenesManager | None = kwargs.get("scenes")
        if state is None or scenes is None:
            missing = "state" if state is None else "scenes"
            msg = (
                f"Scene context key {missing!r} is not available: register the scene with "
                "SceneRegistry; an event with neither a chat nor a user has no state"
            )
            raise SceneException(msg)
        scenes.data = {**scenes.data, **kwargs}
        scene = self.scene(
            wizard=SceneWizard(
                scene_config=self.scene.__scene_config__,
                manager=scenes,
                state=state,
                update_type=self.update_type,
                event=event,
                data=kwargs,
            )
        )

        result = await self.handler.call(scene, event, **kwargs)

        if self.after:
            action_container = ActionContainer("after", (), self.after.action, self.after.scene)
            await action_container.execute(scene.wizard)
        return result

    def __str__(self) -> str:
        result = f"SceneHandlerWrapper({self.scene}, {self.handler.callback}"
        if self.after:
            result += f", after={self.after}"
        return result + ")"


def _collect_handlers(
    cls: type, resolver: ClassAttrsResolver
) -> tuple[list[HandlerContainer], dict[SceneAction, dict[str, CallableObject]]]:
    """Handlers and actions of a scene class and its bases, in the order of *resolver*."""
    handlers: list[HandlerContainer] = []
    actions: defaultdict[SceneAction, dict[str, CallableObject]] = defaultdict(dict)
    for _name, value in resolver(cls):
        if scene_handlers := getattr(value, _HANDLERS, None):
            handlers.extend(scene_handlers)
        if isinstance(value, ObserverDecorator):
            handlers.append(
                HandlerContainer(value.name, _empty_handler, value.filters, after=value.after)
            )
        value_actions: dict[SceneAction, dict[str, CallableObject]] | None = getattr(
            value, _ACTIONS, None
        )
        if value_actions is not None:
            for action, action_handlers in value_actions.items():
                actions[action].update(action_handlers)
    return handlers, dict(actions)


class Scene:
    """A step of a conversation: a state and the handlers that work in it.

    Subclass it; the class keywords set it up::

        class Quiz(Scene, state="quiz", reset_data_on_enter=True): ...

    ``state`` — the state of the scene; ``reset_data_on_enter`` — clear the
    data of the state on enter; ``reset_history_on_enter`` — clear the
    history of scenes on enter; ``callback_query_without_state`` — button
    presses reach the scene in any state. A subclass inherits the settings
    and the handlers of its base scene.
    """

    __scene_config__: ClassVar[SceneConfig]

    def __init__(self, wizard: SceneWizard) -> None:
        self.wizard = wizard
        self.wizard.scene = self

    def __init_subclass__(cls, **kwargs: Any) -> None:
        state_name = kwargs.pop("state", None)
        if isinstance(state_name, State):
            state_name = state_name.state
        reset_data_on_enter = kwargs.pop("reset_data_on_enter", None)
        reset_history_on_enter = kwargs.pop("reset_history_on_enter", None)
        callback_query_without_state = kwargs.pop("callback_query_without_state", None)
        attrs_resolver = kwargs.pop("attrs_resolver", None)

        super().__init_subclass__(**kwargs)

        settings = {
            "reset_data_on_enter": reset_data_on_enter,
            "reset_history_on_enter": reset_history_on_enter,
            "callback_query_without_state": callback_query_without_state,
            "attrs_resolver": attrs_resolver,
        }
        for base in cls.__bases__:
            parent: SceneConfig | None = (
                getattr(base, "__scene_config__", None) if issubclass(base, Scene) else None
            )
            if parent:
                for name, value in settings.items():
                    if value is None:
                        settings[name] = getattr(parent, name)
        resolver: ClassAttrsResolver = settings.pop("attrs_resolver") or (
            get_sorted_mro_attrs_resolver
        )
        handlers, actions = _collect_handlers(cls, resolver)
        cls.__scene_config__ = SceneConfig(
            state=state_name,
            handlers=handlers,
            actions=actions,
            attrs_resolver=resolver,
            **settings,
        )

    @classmethod
    def add_to_router(cls, router: Router) -> None:
        """Register the handlers of the scene on *router*, working in the state of the scene."""
        scene_config = cls.__scene_config__
        used_observers: set[str] = set()

        for handler in scene_config.handlers:
            router.observers[handler.name].register(
                SceneHandlerWrapper(
                    cls, handler.handler, after=handler.after, update_type=handler.name
                ),
                *handler.filters,
                flags=extract_flags_from_object(handler.handler),
            )
            used_observers.add(handler.name)

        for observer_name in used_observers:
            if scene_config.callback_query_without_state and observer_name == "callback_query":
                continue
            router.observers[observer_name].filter(StateFilter(scene_config.state))

    @classmethod
    def as_router(cls, name: str | None = None) -> Router:
        """A new router with the handlers of the scene."""
        if name is None:
            name = (
                f"Scene '{cls.__module__}.{cls.__qualname__}' "
                f"for state {cls.__scene_config__.state!r}"
            )
        router = Router(name=name)
        cls.add_to_router(router)
        return router

    @classmethod
    def as_handler(cls, **handler_kwargs: Any) -> CallbackType:
        """A handler that enters the scene::

        dp.message.register(Quiz.as_handler(), Command("quiz"))
        """

        async def enter_to_scene_handler(
            event: Any, scenes: ScenesManager, **middleware_kwargs: Any
        ) -> None:
            await scenes.enter(cls, **{**handler_kwargs, **middleware_kwargs})

        return enter_to_scene_handler


class SceneWizard:
    """Moves a conversation between scenes and keeps the data of its state.

    A handler of a scene gets it as ``self.wizard``.
    """

    def __init__(
        self,
        scene_config: SceneConfig,
        manager: ScenesManager,
        state: FSMContext,
        update_type: str,
        event: Any,
        data: dict[str, Any],
    ) -> None:
        self.scene_config = scene_config
        self.manager = manager
        self.state = state
        self.update_type = update_type
        self.event = event
        self.data = data

        self.scene: Scene | None = None

    async def enter(self, **kwargs: Any) -> None:
        """Set the state of the scene and run its enter action."""
        logger.debug("Entering scene %r", self.scene_config.state)
        if self.scene_config.reset_data_on_enter:
            await self.state.set_data({})
        if self.scene_config.reset_history_on_enter:
            await self.manager.history.clear()
        await self.state.set_state(self.scene_config.state)
        await self._on_action(SceneAction.enter, **kwargs)

    async def leave(self, _with_history: bool = True, **kwargs: Any) -> None:
        """Run the leave action of the scene; the state goes into the history first."""
        logger.debug("Leaving scene %r", self.scene_config.state)
        if _with_history:
            await self.manager.history.snapshot()
        await self._on_action(SceneAction.leave, **kwargs)

    async def exit(self, **kwargs: Any) -> None:
        """Clear the history, run the exit action and leave all scenes (no state)."""
        logger.debug("Exiting scene %r", self.scene_config.state)
        await self.manager.history.clear()
        await self._on_action(SceneAction.exit, **kwargs)
        await self.manager.enter(None, _check_active=False, **kwargs)

    async def back(self, **kwargs: Any) -> None:
        """Return to the previous scene of the history."""
        logger.debug("Back to previous scene from scene %s", self.scene_config.state)
        await self.leave(_with_history=False, **kwargs)
        new_scene = await self.manager.history.rollback()
        await self.manager.enter(new_scene, _check_active=False, **kwargs)

    async def retake(self, **kwargs: Any) -> None:
        """Enter this scene again."""
        if self.scene_config.state is None:
            msg = "Scene state is not specified"
            raise SceneException(msg)
        await self.goto(self.scene_config.state, **kwargs)

    async def goto(self, scene: type[Scene] | State | str, **kwargs: Any) -> None:
        """Leave this scene and enter *scene*."""
        await self.leave(**kwargs)
        await self.manager.enter(scene, _check_active=False, **kwargs)

    async def _on_action(self, action: SceneAction, **kwargs: Any) -> bool:
        if not self.scene:
            msg = "Scene is not initialized"
            raise SceneException(msg)

        logger.debug("Call action %r in scene %r", action.name, self.scene_config.state)
        action_config = self.scene_config.actions.get(action, {})
        if not action_config:
            logger.debug("Action %r not found in scene %r", action.name, self.scene_config.state)
            return False

        event_type = self.update_type
        if event_type not in action_config:
            logger.debug(
                "Action %r for event %r not found in scene %r",
                action.name,
                event_type,
                self.scene_config.state,
            )
            return False

        await action_config[event_type].call(self.scene, self.event, **{**self.data, **kwargs})
        return True

    async def set_data(self, data: Mapping[str, Any]) -> None:
        """Replace the data of the state."""
        await self.state.set_data(data=data)

    async def get_data(self) -> dict[str, Any]:
        """The data of the state."""
        return await self.state.get_data()

    @overload
    async def get_value(self, key: str) -> Any | None: ...

    @overload
    async def get_value(self, key: str, default: Any) -> Any: ...

    async def get_value(self, key: str, default: Any | None = None) -> Any | None:
        """One value of the data of the state, or *default*."""
        return await self.state.get_value(key, default)

    async def update_data(
        self, data: Mapping[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        """Merge *data* and *kwargs* into the data of the state; the result."""
        if data:
            kwargs.update(data)
        return await self.state.update_data(data=kwargs)

    async def clear_data(self) -> None:
        """Clear the data of the state."""
        await self.set_data({})


class ScenesManager:
    """Enters scenes and closes the active one. A handler gets it as ``scenes``."""

    def __init__(
        self,
        registry: SceneRegistry,
        update_type: str,
        event: Any,
        state: FSMContext,
        data: dict[str, Any],
    ) -> None:
        self.registry = registry
        self.update_type = update_type
        self.event = event
        self.state = state
        self.data = data

        self.history = HistoryManager(self.state)

    async def _get_scene(self, scene_type: type[Scene] | State | str | None) -> Scene:
        scene_class = self.registry.get(scene_type)
        return scene_class(
            wizard=SceneWizard(
                scene_config=scene_class.__scene_config__,
                manager=self,
                state=self.state,
                update_type=self.update_type,
                event=self.event,
                data=self.data,
            )
        )

    async def _get_active_scene(self) -> Scene | None:
        state = await self.state.get_state()
        try:
            return await self._get_scene(state)
        except SceneException:
            return None

    async def enter(
        self,
        scene_type: type[Scene] | State | str | None,
        _check_active: bool = True,
        **kwargs: Any,
    ) -> None:
        """Enter *scene_type*, leaving the active scene first; ``None`` — no scene, no state.

        *kwargs* reach the enter action of the scene.
        """
        if kwargs:
            self.data = {**self.data, **kwargs}

        if _check_active:
            active_scene = await self._get_active_scene()
            if active_scene is not None:
                await active_scene.wizard.exit(**kwargs)

        try:
            scene = await self._get_scene(scene_type)
        except SceneException:
            if scene_type is not None:
                raise
            await self.state.set_state(None)
        else:
            await scene.wizard.enter(**kwargs)

    async def close(self, **kwargs: Any) -> None:
        """Exit the active scene, if there is one."""
        scene = await self._get_active_scene()
        if not scene:
            return
        await scene.wizard.exit(**kwargs)


class _ScenesMiddleware:
    """Puts ``scenes`` into the data of every event of one type."""

    def __init__(self, registry: SceneRegistry, update_type: str) -> None:
        self.registry = registry
        self.update_type = update_type

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        state: FSMContext | None = data.get("state")
        if state is not None:
            data["scenes"] = ScenesManager(
                registry=self.registry,
                update_type=self.update_type,
                event=event,
                state=state,
                data=data,
            )
        return await handler(event, data)


class SceneRegistry:
    """The scenes of a bot. Gives every handler of *router* and below ``scenes``.

    With *register_on_add* (default), :meth:`add` also includes the router of
    each scene into *router*.
    """

    def __init__(self, router: Router, register_on_add: bool = True) -> None:
        self.router = router
        self.register_on_add = register_on_add

        self._scenes: dict[str | None, type[Scene]] = {}
        self._setup_middleware(router)

    def _setup_middleware(self, router: Router) -> None:
        for name, observer in router.observers.items():
            if name == "error":
                continue
            observer.outer_middleware(_ScenesMiddleware(self, name))

    def add(self, *scenes: type[Scene], router: Router | None = None) -> None:
        """Add *scenes*; include their routers into *router*, or into the router of the
        registry with *register_on_add*.

        Raises:
            SceneException: a scene with the same state is already added.
        """
        if not scenes:
            msg = "At least one scene must be specified"
            raise ValueError(msg)

        for scene in scenes:
            if scene.__scene_config__.state in self._scenes:
                msg = f"Scene with state {scene.__scene_config__.state!r} already exists"
                raise SceneException(msg)

            self._scenes[scene.__scene_config__.state] = scene

            if router:
                router.include_router(scene.as_router())
            elif self.register_on_add:
                self.router.include_router(scene.as_router())

    def register(self, *scenes: type[Scene]) -> None:
        """Add *scenes* and include their routers into the router of the registry."""
        self.add(*scenes, router=self.router)

    def get(self, scene: type[Scene] | State | str | None) -> type[Scene]:
        """The scene class of a scene class, a state or a state name.

        Raises:
            SceneException: no such scene is added.
        """
        if inspect.isclass(scene) and issubclass(scene, Scene):
            scene = scene.__scene_config__.state
        if isinstance(scene, State):
            scene = scene.state
        if scene is not None and not isinstance(scene, str):
            msg = "Scene must be a subclass of Scene, State or a string"
            raise SceneException(msg)

        try:
            return self._scenes[scene]
        except KeyError:
            msg = f"Scene {scene!r} is not registered"
            raise SceneException(msg) from None


@dataclass
class After:
    """What a handler of a scene does after it ran: ``on.message(..., after=After.exit())``."""

    action: SceneAction
    scene: type[Scene] | State | str | None = None

    @classmethod
    def exit(cls) -> After:
        return cls(action=SceneAction.exit)

    @classmethod
    def back(cls) -> After:
        return cls(action=SceneAction.back)

    @classmethod
    def goto(cls, scene: type[Scene] | State | str | None) -> After:
        return cls(action=SceneAction.enter, scene=scene)


class ObserverMarker:
    """``on.<event>``: a handler of a scene, or an action with ``.enter()``, ``.leave()``,
    ``.exit()``, ``.back()``.
    """

    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self, *filters: CallbackType, after: After | None = None) -> ObserverDecorator:
        return ObserverDecorator(self.name, filters, after=after)

    def enter(self, *filters: CallbackType) -> ObserverDecorator:
        if filters:
            warnings.warn(
                f"Filters passed to on.{self.name}.enter() are not checked when "
                "the scene is entered and will be rejected in a future version. "
                "Put them on the handler that enters the scene instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        return ObserverDecorator(self.name, filters, action=SceneAction.enter)

    def leave(self) -> ObserverDecorator:
        return ObserverDecorator(self.name, (), action=SceneAction.leave)

    def exit(self) -> ObserverDecorator:
        return ObserverDecorator(self.name, (), action=SceneAction.exit)

    def back(self) -> ObserverDecorator:
        return ObserverDecorator(self.name, (), action=SceneAction.back)


class OnMarker:
    """The events a scene handles: ``on.message``, ``on.callback_query``, …"""

    message = ObserverMarker("message")
    edited_message = ObserverMarker("edited_message")
    deleted_message = ObserverMarker("deleted_message")
    pinned_message = ObserverMarker("pinned_message")
    unpinned_message = ObserverMarker("unpinned_message")
    new_chat_members = ObserverMarker("new_chat_members")
    left_chat_members = ObserverMarker("left_chat_members")
    changed_chat_info = ObserverMarker("changed_chat_info")
    callback_query = ObserverMarker("callback_query")


on = OnMarker()
