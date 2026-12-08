"""``blocking()``, ported from aiogram's tests/test_filters/test_blocking.py."""

from __future__ import annotations

import asyncio
import threading
from typing import Any
from unittest.mock import patch

import pytest

from vkworkspace import F
from vkworkspace.dispatcher.event.handler import CallableObject, FilterObject, HandlerObject
from vkworkspace.dispatcher.flags import flags
from vkworkspace.filters import BaseFilter, and_f, blocking, invert_f
from vkworkspace.filters._blocking import Blocking
from vkworkspace.handlers import BaseHandler


def sync_filter(value: int) -> bool:
    return value == 42


async def async_filter(value: int) -> bool:  # pragma: no cover
    return True


class AsyncCallable:
    async def __call__(self, value: int) -> bool:  # pragma: no cover
        return True


class SyncCallFilter(BaseFilter):
    def __call__(self, value: int) -> bool:  # type: ignore[override]  # pragma: no cover
        return True


class ClassHandler(BaseHandler[Any]):
    async def handle(self) -> None:  # pragma: no cover
        pass


class AlwaysFilter(BaseFilter):
    async def __call__(self, value: int) -> bool:  # pragma: no cover
        return True


def to_thread_spy() -> Any:
    return patch("asyncio.to_thread", wraps=asyncio.to_thread)


async def test_a_magic_filter_runs_on_the_loop():
    loop_thread = threading.get_ident()
    seen: list[int] = []

    def probe(value: int) -> bool:
        seen.append(threading.get_ident())
        return value == 42

    filter_obj = FilterObject(F.func(probe))
    assert filter_obj.inline
    with to_thread_spy() as spy:
        assert await filter_obj.call(42) is True
    spy.assert_not_called()
    assert seen == [loop_thread]


async def test_a_sync_filter_keeps_its_thread():
    filter_obj = FilterObject(sync_filter)
    assert not filter_obj.inline
    with to_thread_spy() as spy:
        assert await filter_obj.call(42) is True
    spy.assert_called_once()


async def test_a_blocking_magic_filter_uses_a_thread():
    filter_obj = FilterObject(blocking(F.func(sync_filter)))
    assert not filter_obj.inline
    assert filter_obj.magic is not None
    with to_thread_spy() as spy:
        assert await filter_obj.call(42) is True
    spy.assert_called_once()


async def test_a_blocking_sync_filter_uses_a_thread():
    filter_obj = FilterObject(blocking(sync_filter))
    assert filter_obj.callback is sync_filter
    with to_thread_spy() as spy:
        assert await filter_obj.call(42) is True
    spy.assert_called_once()


async def test_blocking_in_logic_filters():
    with to_thread_spy() as spy:
        assert await FilterObject(and_f(blocking(F == 42), F > 0)).call(42) is True
        assert await FilterObject(invert_f(blocking(F == 1))).call(42) is True
    assert spy.call_count == 2


async def test_a_blocking_sync_handler_keeps_its_signature():
    def handler(value: int, foo: int) -> tuple[int, int]:
        return value, foo

    handler_obj = HandlerObject(blocking(handler))
    assert handler_obj.callback is handler
    assert handler_obj.params == {"value", "foo"}
    assert not handler_obj.awaitable
    assert await handler_obj.call(42, foo=1, bar=2) == (42, 1)


def test_flags_above_blocking_reach_the_handler():
    @flags.chat_action("typing")
    @blocking
    def handler(value: int) -> int:  # pragma: no cover
        return value

    assert HandlerObject(handler).flags == {"chat_action": "typing"}


def test_flags_below_blocking_reach_the_handler():
    @blocking
    @flags.chat_action("typing")
    def handler(value: int) -> int:  # pragma: no cover
        return value

    assert HandlerObject(handler).flags == {"chat_action": "typing"}


def test_callable_object_unwraps_the_marker():
    assert CallableObject(blocking(sync_filter)).callback is sync_filter


def test_the_wrapper_is_callable_and_wraps_once():
    wrapped = blocking(sync_filter)
    assert isinstance(wrapped, Blocking)
    assert wrapped(42) is True
    assert repr(wrapped) == f"blocking({sync_filter!r})"
    assert blocking(wrapped) is wrapped


@pytest.mark.parametrize(
    ("callback", "name"),
    [
        (async_filter, "async_filter"),
        (AsyncCallable(), "AsyncCallable"),
        (AlwaysFilter(), "AlwaysFilter"),
        (SyncCallFilter(), "SyncCallFilter"),
        (ClassHandler, "ClassHandler"),
    ],
)
def test_an_async_callable_is_refused(callback: Any, name: str):
    with pytest.raises(TypeError, match=rf"blocking\(\) expects a sync callable.*{name}"):
        blocking(callback)
