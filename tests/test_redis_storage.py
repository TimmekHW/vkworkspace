"""RedisStorage on fakeredis: JSON values, destinies, keys without the token, moving 2.x keys."""

from __future__ import annotations

import datetime as dt
import decimal
import uuid
from typing import Any

import pytest

fakeredis = pytest.importorskip("fakeredis")

from vkworkspace import Dispatcher  # noqa: E402
from vkworkspace.fsm.storage.base import StorageKey  # noqa: E402
from vkworkspace.fsm.storage.redis import RedisStorage  # noqa: E402

KEY = StorageKey(bot_id="1000000001", chat_id="a@x", user_id="u@x")


def _storage(**kwargs: Any) -> RedisStorage:
    return RedisStorage(fakeredis.FakeAsyncRedis(decode_responses=False), **kwargs)


async def test_values_that_are_not_json_are_stored_as_json():
    storage = _storage()
    when = dt.datetime(2026, 12, 7, 21, 0, tzinfo=dt.UTC)
    ident = uuid.UUID(int=1)
    await storage.set_data(KEY, {"when": when, "sum": decimal.Decimal("1.50"), "id": ident})
    assert await storage.get_data(KEY) == {
        "when": "2026-12-07T21:00:00Z",
        "sum": "1.50",
        "id": str(ident),
    }


async def test_own_json_codec():
    storage = _storage(
        json_dumps=lambda data: "!" + repr(sorted(data)), json_loads=lambda raw: {"raw": raw}
    )
    await storage.set_data(KEY, {"b": 1, "a": 2})
    assert await storage.get_data(KEY) == {"raw": "!['a', 'b']"}


async def test_destinies_do_not_share_keys():
    storage = _storage()
    other = StorageKey(KEY.bot_id, KEY.chat_id, KEY.user_id, destiny="session")
    await storage.set_data(KEY, {"main": 1})
    await storage.set_data(other, {"at": 2})
    assert await storage.get_data(KEY) == {"main": 1}
    assert await storage.get_data(other) == {"at": 2}
    keys = sorted(k.decode() for k in await storage.redis.keys("*"))
    assert keys == [
        "vkworkspace:fsm:1000000001:a@x:u@x:data",
        "vkworkspace:fsm:1000000001:a@x:u@x:session:data",
    ]


async def test_2x_keys_are_moved_when_polling_starts():
    token = "001.0123456789.0123456789:1000000001"
    storage = _storage()
    old = f"vkworkspace:fsm:{token[:16]}:a@x:a@x"
    await storage.redis.set(f"{old}:state", "Form:name")
    await storage.redis.set(f"{old}:data", '{"name": "Ann"}')

    class Bot:
        def __init__(self) -> None:
            self.token = token

        async def get_events(self, poll_time: int | None = None) -> list[Any]:
            dp._running = False
            return []

        async def close(self) -> None:
            return None

    dp = Dispatcher(storage=storage)
    storage.close = _no_close  # type: ignore[method-assign]
    await dp.start_polling(Bot(), handle_signals=False)
    keys = sorted(k.decode() for k in await storage.redis.keys("*"))
    assert keys == [
        "vkworkspace:fsm:1000000001:a@x:a@x:data",
        "vkworkspace:fsm:1000000001:a@x:a@x:state",
    ]
    state = dp.fsm_context(Bot(), "a@x")
    assert await state.get_state() == "Form:name"
    assert await state.get_data() == {"name": "Ann"}


async def _no_close() -> None:
    return None


async def test_a_key_already_in_the_new_layout_wins():
    storage = _storage()
    await storage.redis.set("vkworkspace:fsm:OLDPART:a@x:u@x:state", "old")
    await storage.redis.set("vkworkspace:fsm:1000000001:a@x:u@x:state", "new")
    assert await storage.migrate_bot_id("OLDPART", "1000000001") == 0
    assert await storage.get_state(KEY) == "new"
    assert await storage.redis.get("vkworkspace:fsm:OLDPART:a@x:u@x:state") is None


def test_from_url_makes_its_own_client():
    pytest.importorskip("redis")
    storage = RedisStorage.from_url("redis://localhost:6379/0", key_prefix="bot")
    assert storage.redis.connection_pool.connection_kwargs["db"] == 0
