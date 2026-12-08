"""
Magic Filter setup.

The ``F`` object allows expressive filtering::

    F.text                        # message.text is truthy
    F.text == "hello"             # exact match
    F.text.startswith("hi")       # method delegation
    F.from_user.user_id == "x"    # nested attribute access
    F.chat.type == "private"      # chat type check
    F.callback_data == "abc"      # callback data check

``.as_(name)`` passes the value to the handler under *name*::

    @router.message(F.text.regexp(r"order (\\d+)").as_("match"))
    async def order(message: Message, match: re.Match[str]): ...
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from magic_filter import MagicFilter as _MagicFilter
from magic_filter import MagicT as _MagicT
from magic_filter.operations import BaseOperation


class AsFilterResultOperation(BaseOperation):
    """The value so far as ``{name: value}``; empty values do not match."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if value is None or (isinstance(value, Iterable) and not value):
            return None
        return {self.name: value}


class MagicFilter(_MagicFilter):
    """``magic_filter.MagicFilter`` with ``.as_(name)``."""

    def as_(self: _MagicT, name: str) -> _MagicT:
        return self._extend(AsFilterResultOperation(name=name))


F = MagicFilter()
