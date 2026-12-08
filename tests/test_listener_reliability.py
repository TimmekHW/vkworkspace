"""RedisListener on fakeredis: retries, dead letter, stuck messages of a dead worker, quick stop."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

import pytest
from pydantic import BaseModel

fakeredis = pytest.importorskip("fakeredis")

from vkworkspace.listener import RedisListener  # noqa: E402


class _BlockingRedis(fakeredis.FakeAsyncRedis):
    """fakeredis answers a blocking read at once; a real server waits ``block`` ms."""

    async def xreadgroup(self, *args: Any, block: int | None = None, **kwargs: Any) -> Any:
        result = await super().xreadgroup(*args, **kwargs)
        if not result and block:
            await asyncio.sleep(block / 1000)
        return result


class _Bot:
    token = "001.0123456789.0123456789:1000000001"

    async def close(self) -> None:
        return None


class Task(BaseModel):
    n: int


def _listener(redis: Any, **kwargs: Any) -> RedisListener:
    kwargs.setdefault("retry_after", 0.05)
    kwargs.setdefault("block_ms", 20)
    return RedisListener(redis, bot=_Bot(), **kwargs)  # type: ignore[arg-type]


async def _run_until(listener: RedisListener, condition: Any, timeout: float = 5.0) -> None:
    """Run the listener until ``await condition()`` is true."""
    task = asyncio.create_task(listener.start())
    try:
        async with asyncio.timeout(timeout):
            while not await condition():
                await asyncio.sleep(0.01)
    finally:
        listener.stop()
        await asyncio.wait_for(task, timeout=5)


def test_each_process_gets_a_consumer_name_of_its_own():
    listener = _listener(_BlockingRedis(decode_responses=True))
    assert listener.consumer not in ("", "worker-1")
    assert listener.consumer.endswith(f"-{os.getpid()}")


async def test_a_message_that_does_not_fit_the_model_goes_to_dead_letter_at_once(caplog):
    redis = _BlockingRedis(decode_responses=True)
    listener = _listener(redis)
    calls: list[Any] = []

    @listener.handler("tasks", model=Task)
    async def on_task(bot: Any, data: Task) -> None:
        calls.append(data)

    await redis.xadd("tasks", {"n": "secret-value-42"})

    async def dead() -> bool:
        return await redis.xlen("tasks:dead") == 1

    with caplog.at_level(logging.WARNING, logger="vkworkspace.listener"):
        await _run_until(listener, dead)
    assert calls == []
    (_, fields), *_ = await redis.xrange("tasks:dead")
    assert fields["_delivery_count"] == "1"
    assert "secret-value-42" in fields["_reason"]  # the dead letter keeps the whole reason
    assert "does not fit the model: n: Input should be a valid integer" in caplog.text
    assert "secret-value-42" not in caplog.text


async def test_max_retries_counts_every_attempt():
    redis = _BlockingRedis(decode_responses=True)
    listener = _listener(redis, max_retries=3)
    attempts: list[float] = []

    @listener.handler("tasks")
    async def on_task(bot: Any, data: dict[str, Any]) -> None:
        attempts.append(time.monotonic())
        raise RuntimeError("downstream is down")

    await redis.xadd("tasks", {"n": "1"})

    async def dead() -> bool:
        return await redis.xlen("tasks:dead") == 1

    await _run_until(listener, dead)
    assert len(attempts) == 3


async def test_a_message_left_by_a_dead_worker_is_taken_over():
    redis = _BlockingRedis(decode_responses=True)
    await redis.xgroup_create("tasks", "vkworkspace-workers", id="0", mkstream=True)
    await redis.xadd("tasks", {"n": "7"})
    # Another worker read it and died without acknowledging it.
    await redis.xreadgroup("vkworkspace-workers", "dead-worker", {"tasks": ">"}, count=1)
    listener = _listener(redis)
    done: list[str] = []

    @listener.handler("tasks")
    async def on_task(bot: Any, data: dict[str, Any]) -> None:
        done.append(data["n"])

    async def taken_over() -> bool:
        return done == ["7"]

    await _run_until(listener, taken_over)


async def test_stop_is_quick_even_with_a_long_retry_pause():
    redis = _BlockingRedis(decode_responses=True)
    listener = _listener(redis, retry_after=30, block_ms=50)

    @listener.handler("tasks")
    async def on_task(bot: Any, data: dict[str, Any]) -> None:
        return None

    task = asyncio.create_task(listener.start())
    await asyncio.sleep(0.1)
    started = time.monotonic()
    listener.stop()
    await asyncio.wait_for(task, timeout=5)
    assert time.monotonic() - started < 1.0


async def test_a_slow_message_of_a_live_worker_is_not_taken_over():
    redis = _BlockingRedis(decode_responses=True)
    runs: list[str] = []
    gate = asyncio.Event()

    def make(name: str) -> RedisListener:
        listener = _listener(redis, consumer=name, retry_after=0.05)

        @listener.handler("tasks")
        async def on_task(bot: Any, data: dict[str, Any]) -> None:
            runs.append(name)
            await asyncio.sleep(0.4)  # much longer than retry_after
            gate.set()

        return listener

    first, second = make("a"), make("b")
    await redis.xadd("tasks", {"n": "1"})
    one = asyncio.create_task(first.start())
    async with asyncio.timeout(2):
        while not runs:
            await asyncio.sleep(0.01)
    two = asyncio.create_task(second.start())
    await asyncio.wait_for(gate.wait(), timeout=3)
    await asyncio.sleep(0.2)  # both pending loops had time to look
    first.stop()
    second.stop()
    await asyncio.wait_for(asyncio.gather(one, two), timeout=5)
    assert runs == ["a"]
    assert await redis.xlen("tasks:dead") == 0
