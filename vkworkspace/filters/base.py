from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .logic import _AndFilter, _InvertFilter, _OrFilter


class BaseFilter(ABC):
    """Base class for custom filters.

    Subclass and implement ``__call__``. It gets the event and the data it
    names (``bot``, ``state``, application data, …). Return ``True`` /
    ``False``, or a ``dict`` to pass values to the handler; ``None`` and other
    false values mean no match.

    Combine filters with ``&`` (and), ``|`` (or) and ``~`` (not); the values a
    filter passes on survive the combination.

    Example::

        class IsAdmin(BaseFilter):
            async def __call__(self, event, bot) -> bool:
                admins = await bot.get_chat_admins(event.chat.chat_id)
                return any(a.user_id == event.from_user.user_id for a in admins)

        @router.message(IsAdmin() & Command("ban"))
        async def ban(message: Message, command: CommandObject): ...

        @router.message(IsAdmin() | IsModerator())
        @router.message(~IsAdmin())  # NOT admin

    ``F.text & IsAdmin()`` does not work: the magic filter on the left takes
    the ``&``. Write ``IsAdmin() & F.text``, ``and_f(F.text, IsAdmin())``, or
    pass the filters as separate arguments.
    """

    @abstractmethod
    async def __call__(self, event: Any, **kwargs: Any) -> bool | dict[str, Any]: ...

    def __invert__(self) -> _InvertFilter:
        from .logic import invert_f

        return invert_f(self)

    def __and__(self, other: Any) -> _AndFilter:
        from .logic import and_f

        return and_f(self, other)

    def __or__(self, other: Any) -> _OrFilter:
        from .logic import or_f

        return or_f(self, other)
