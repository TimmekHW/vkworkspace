"""``and_f``, ``or_f``, ``invert_f``: combine any filters — functions, ``F``, ``BaseFilter``."""

from __future__ import annotations

from typing import Any

from ..dispatcher.event.handler import CallbackType, FilterObject
from .base import BaseFilter


class _InvertFilter(BaseFilter):
    __slots__ = ("target",)

    def __init__(self, target: FilterObject) -> None:
        self.target = target

    async def __call__(self, *args: Any, **kwargs: Any) -> bool:
        return not await self.target.call(*args, **kwargs)


class _AndFilter(BaseFilter):
    __slots__ = ("targets",)

    def __init__(self, *targets: FilterObject) -> None:
        self.targets = targets

    async def __call__(self, *args: Any, **kwargs: Any) -> bool | dict[str, Any]:
        found: dict[str, Any] = {}
        for target in self.targets:
            result = await target.call(*args, **kwargs)
            if not result:
                return False
            if isinstance(result, dict):
                found.update(result)
                kwargs.update(result)
        return found or True


class _OrFilter(BaseFilter):
    __slots__ = ("targets",)

    def __init__(self, *targets: FilterObject) -> None:
        self.targets = targets

    async def __call__(self, *args: Any, **kwargs: Any) -> bool | dict[str, Any]:
        for target in self.targets:
            result = await target.call(*args, **kwargs)
            if result:
                return result if isinstance(result, dict) else True
        return False


def and_f(*targets: CallbackType) -> _AndFilter:
    """All filters pass; the values each passes on go to the next one and to the handler."""
    return _AndFilter(*(FilterObject(target) for target in targets))


def or_f(*targets: CallbackType) -> _OrFilter:
    """The first filter that passes; its values go to the handler."""
    return _OrFilter(*(FilterObject(target) for target in targets))


def invert_f(target: CallbackType) -> _InvertFilter:
    """The filter does not pass."""
    return _InvertFilter(FilterObject(target))
