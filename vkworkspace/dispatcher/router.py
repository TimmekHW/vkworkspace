from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from typing import Any

from .event.bases import UNHANDLED
from .event.observer import ErrorObserver, EventObserver, HookObserver

logger = logging.getLogger(__name__)


class Router:
    """Handler registration hub. Mirrors aiogram 3's Router.

    Each router has observers for all VK Teams event types.
    Register handlers with decorators and combine routers into a tree.

    Available decorators:
        - ``@router.message()`` — new messages
        - ``@router.edited_message()`` — edited messages
        - ``@router.deleted_message()`` — deleted messages
        - ``@router.callback_query()`` — inline button presses
        - ``@router.new_chat_members()`` — users joined
        - ``@router.left_chat_members()`` — users left
        - ``@router.pinned_message()`` — message pinned
        - ``@router.unpinned_message()`` — message unpinned
        - ``@router.changed_chat_info()`` — chat info changed
        - ``@router.error()`` — unhandled exceptions, as :class:`~vkworkspace.types.ErrorEvent`

    Handler priority: a router tries its own handlers in registration order,
    then its sub-routers in include order. The first handler whose filters
    pass handles the event.

    Example::

        router = Router(name="my_router")

        @router.message(Command("start"))
        async def start(message: Message):
            await message.answer("Hello!")

        @router.callback_query(F.callback_data == "action")
        async def callback(query: CallbackQuery):
            await query.answer("Done!")

        # Combine routers — order matters for priority
        dp = Dispatcher()
        dp.include_routers(admin_router, user_router)
    """

    _includable = True

    def __init__(self, name: str | None = None) -> None:
        self.name = name or self.__class__.__name__
        self._sub_routers: list[Router] = []
        self._parent_router: Router | None = None

        # Event observers
        self.message = EventObserver(router=self, event_name="message")
        self.edited_message = EventObserver(router=self, event_name="edited_message")
        self.deleted_message = EventObserver(router=self, event_name="deleted_message")
        self.pinned_message = EventObserver(router=self, event_name="pinned_message")
        self.unpinned_message = EventObserver(router=self, event_name="unpinned_message")
        self.new_chat_members = EventObserver(router=self, event_name="new_chat_members")
        self.left_chat_members = EventObserver(router=self, event_name="left_chat_members")
        self.changed_chat_info = EventObserver(router=self, event_name="changed_chat_info")
        self.callback_query = EventObserver(router=self, event_name="callback_query")
        self.error = ErrorObserver(router=self, event_name="error")

        self.observers: dict[str, EventObserver] = {
            "message": self.message,
            "edited_message": self.edited_message,
            "deleted_message": self.deleted_message,
            "pinned_message": self.pinned_message,
            "unpinned_message": self.unpinned_message,
            "new_chat_members": self.new_chat_members,
            "left_chat_members": self.left_chat_members,
            "changed_chat_info": self.changed_chat_info,
            "callback_query": self.callback_query,
            "error": self.error,
        }

        self.startup = HookObserver()
        self.shutdown = HookObserver()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name!r}>"

    @property
    def parent_router(self) -> Router | None:
        return self._parent_router

    @property
    def sub_routers(self) -> list[Router]:
        return list(self._sub_routers)

    @property
    def chain_head(self) -> Iterator[Router]:
        """This router, its parent, …, the root."""
        router: Router | None = self
        while router is not None:
            yield router
            router = router._parent_router

    @property
    def chain_tail(self) -> Iterator[Router]:
        """This router and every router below it."""
        yield self
        for router in self._sub_routers:
            yield from router.chain_tail

    def include_router(self, router: Router) -> Router:
        """Attach a sub-router. Its handlers are tried after this router's own.

        Returns:
            The included router.

        Raises:
            TypeError: *router* is not a ``Router``.
            RuntimeError: *router* is a ``Dispatcher``, is already included somewhere,
                is this router, or contains this router.
        """
        if not isinstance(router, Router):
            msg = f"include_router() takes a Router, not {type(router).__name__}"
            raise TypeError(msg)
        if not router._includable:
            msg = f"{router!r} cannot be included into another router"
            raise RuntimeError(msg)
        if router._parent_router is not None:
            msg = f"{router!r} is already included in {router._parent_router!r}"
            raise RuntimeError(msg)
        if router is self or any(parent is router for parent in self.chain_head):
            msg = f"Including {router!r} into {self!r} makes a loop"
            raise RuntimeError(msg)
        router._parent_router = self
        self._sub_routers.append(router)
        return router

    def include_routers(self, *routers: Router) -> None:
        """Attach several sub-routers. Order = handler priority.

        Example::

            dp.include_routers(admin_router, user_router, fallback_router)
        """
        if not routers:
            msg = "include_routers() needs at least one router"
            raise ValueError(msg)
        for router in routers:
            self.include_router(router)

    async def propagate_event(self, update_type: str, event: Any, **kwargs: Any) -> Any:
        """Offer *event* to this router and its sub-routers; ``UNHANDLED`` if none took it."""
        kwargs["event_router"] = self
        observer = self.observers.get(update_type)

        async def propagate(event_: Any, **data: Any) -> Any:
            return await self._propagate_event(observer, update_type, event_, **data)

        if observer is not None:
            return await observer.wrap_outer_middleware(propagate, event, kwargs)
        return await propagate(event, **kwargs)

    async def _propagate_event(
        self, observer: EventObserver | None, update_type: str, event: Any, **kwargs: Any
    ) -> Any:
        if observer is not None:
            matched, data = await observer.check_root_filters(event, **kwargs)
            if not matched:
                return UNHANDLED
            kwargs.update(data)
            response = await observer.trigger(event, **kwargs)
            if response is not UNHANDLED:
                return response
        for router in self._sub_routers:
            response = await router.propagate_event(update_type=update_type, event=event, **kwargs)
            if response is not UNHANDLED:
                return response
        return UNHANDLED

    def on_startup(self, callback: Callable[..., Any] | None = None) -> Any:
        """Register a startup hook. Runs before polling starts.

        A hook gets what its signature names: ``bot``, ``bots``,
        ``dispatcher``, ``router`` and the application data
        (``Dispatcher(**data)``). Can be used as a decorator or called
        directly::

            @dp.on_startup
            async def setup(bot: Bot, db: Database):
                await db.connect()

            # or
            dp.on_startup(my_setup_function)
        """
        if callback is not None:
            return self.startup.register(callback)
        return self.startup.register

    def on_shutdown(self, callback: Callable[..., Any] | None = None) -> Any:
        """Register a shutdown hook. Runs after polling stops.

        Takes the same arguments as a startup hook. Example::

            @dp.on_shutdown
            async def cleanup(db: Database):
                await db.close()
        """
        if callback is not None:
            return self.shutdown.register(callback)
        return self.shutdown.register

    async def emit_startup(self, **kwargs: Any) -> None:
        """Run the startup hooks of this router, then of its sub-routers."""
        kwargs["router"] = self
        await self.startup.trigger(**kwargs)
        for sub in self._sub_routers:
            await sub.emit_startup(**kwargs)

    async def emit_shutdown(self, **kwargs: Any) -> None:
        """Run the shutdown hooks of this router, then of its sub-routers."""
        kwargs["router"] = self
        await self.shutdown.trigger(**kwargs)
        for sub in self._sub_routers:
            await sub.emit_shutdown(**kwargs)
