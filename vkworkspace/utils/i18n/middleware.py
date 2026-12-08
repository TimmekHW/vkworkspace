from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from ...dispatcher.middlewares.base import BaseMiddleware
from ...fsm.context import FSMContext

if TYPE_CHECKING:
    from ...dispatcher.router import Router
    from .core import I18n

LOCALE_DESTINY = "locale"


class I18nMiddleware(BaseMiddleware, ABC):
    """Sets the locale of each update; ``gettext`` / ``_()`` translate into it.

    Register it on every event type of a router with :meth:`setup`::

        i18n = I18n(path="locales", default_locale="ru")
        FSMI18nMiddleware(i18n).setup(dp)

    Handlers get ``i18n`` (the :class:`I18n`) and ``i18n_middleware``.
    """

    def __init__(
        self,
        i18n: I18n,
        i18n_key: str | None = "i18n",
        middleware_key: str = "i18n_middleware",
    ) -> None:
        self.i18n = i18n
        self.i18n_key = i18n_key
        self.middleware_key = middleware_key

    def setup(self, router: Router, exclude: set[str] | None = None) -> I18nMiddleware:
        """Register on every event type of *router* except *exclude*."""
        exclude_events = {"update", *(exclude or ())}
        for event_name, observer in router.observers.items():
            if event_name in exclude_events:
                continue
            observer.outer_middleware(self)
        return self

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        current_locale = await self.get_locale(event=event, data=data) or self.i18n.default_locale

        if self.i18n_key:
            data[self.i18n_key] = self.i18n
        if self.middleware_key:
            data[self.middleware_key] = self

        with self.i18n.context(), self.i18n.use_locale(current_locale):
            return await handler(event, data)

    @abstractmethod
    async def get_locale(self, event: Any, data: dict[str, Any]) -> str:
        """The locale of *event*."""


class ConstI18nMiddleware(I18nMiddleware):
    """One locale for every update."""

    def __init__(
        self,
        locale: str,
        i18n: I18n,
        i18n_key: str | None = "i18n",
        middleware_key: str = "i18n_middleware",
    ) -> None:
        super().__init__(i18n=i18n, i18n_key=i18n_key, middleware_key=middleware_key)
        self.locale = locale

    async def get_locale(self, event: Any, data: dict[str, Any]) -> str:
        return self.locale


class FSMI18nMiddleware(I18nMiddleware):
    """The locale a user chose, kept in the FSM storage; the default one until then.

    VK Teams does not send the language of a user, so a bot asks for it and
    saves the answer::

        @router.callback_query(F.callback_data.startswith("lang:"))
        async def choose(query: CallbackQuery, state: FSMContext,
                         i18n_middleware: FSMI18nMiddleware):
            await i18n_middleware.set_locale(state, query.callback_data[5:])

    The locale is stored under its own destiny (``"locale"``): ``state.clear()``
    and an expired session do not reset it.
    """

    def __init__(
        self,
        i18n: I18n,
        key: str = "locale",
        i18n_key: str | None = "i18n",
        middleware_key: str = "i18n_middleware",
    ) -> None:
        super().__init__(i18n=i18n, i18n_key=i18n_key, middleware_key=middleware_key)
        self.key = key

    @staticmethod
    def _slot(state: FSMContext) -> FSMContext:
        return FSMContext(
            storage=state.storage, key=dataclasses.replace(state.key, destiny=LOCALE_DESTINY)
        )

    async def get_locale(self, event: Any, data: dict[str, Any]) -> str:
        state: FSMContext | None = data.get("state")
        locale = await self._slot(state).get_value(self.key) if state is not None else None
        return locale or self.i18n.default_locale

    async def set_locale(self, state: FSMContext, locale: str) -> None:
        """Save *locale* for the conversation of *state* and use it for the rest of this update."""
        await self._slot(state).update_data({self.key: locale})
        self.i18n.current_locale = locale
