from __future__ import annotations

from typing import Any

from magic_filter import AttrDict, MagicFilter

from .base import BaseFilter


class MagicData(BaseFilter):
    """A magic filter over the event and the data: ``F.event`` is the event, ``F.<key>``
    any data — application data, ``state``, values of earlier filters.

    Example::

        dp = Dispatcher(admins={"boss@corp.ru"})

        @router.message(Command("ban"), MagicData(F.event.from_user.user_id.in_(F.admins)))
        async def ban(message: Message): ...
    """

    __slots__ = ("magic_data",)

    def __init__(self, magic_data: MagicFilter) -> None:
        self.magic_data = magic_data

    async def __call__(self, event: Any, **kwargs: Any) -> Any:
        return self.magic_data.resolve(AttrDict({"event": event, **kwargs}))
