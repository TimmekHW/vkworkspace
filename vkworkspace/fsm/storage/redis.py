from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from pydantic_core import to_jsonable_python

from .base import DEFAULT_DESTINY, BaseStorage, StorageKey


def _dumps(data: dict[str, Any]) -> str:
    """JSON with datetime, date, Decimal, UUID, Enum, sets and pydantic models as JSON values."""
    return json.dumps(data, ensure_ascii=False, default=to_jsonable_python)


class RedisStorage(BaseStorage):
    """
    Redis-based FSM storage. Requires the ``redis`` extra: ``pip install "vkworkspace[redis]"``.

    Usage::

        storage = RedisStorage.from_url("redis://localhost:6379/0")
        dp = Dispatcher(storage=storage)

        # or with a client of your own
        from redis.asyncio import Redis
        storage = RedisStorage(Redis(host="localhost", port=6379, db=0))

    Values are stored as JSON: a ``datetime``, ``Decimal`` or ``UUID`` comes
    back as a string, a pydantic model as a dict. Pass *json_dumps* and
    *json_loads* to store them another way.

    Keys: ``<key_prefix>:fsm:<bot id>:<chat>:<user>:state|data``, with the
    destiny before ``state|data`` when it is not the default one. The bot id
    is the bot's user id; keys of 2.x, which held 16 characters of the token,
    are moved by the Dispatcher when polling starts.
    """

    def __init__(
        self,
        redis: Any,
        key_prefix: str = "vkworkspace",
        state_ttl: int | None = None,
        data_ttl: int | None = None,
        json_dumps: Callable[[dict[str, Any]], str] = _dumps,
        json_loads: Callable[[str], Any] = json.loads,
    ) -> None:
        self._redis = redis
        self._key_prefix = key_prefix
        self._state_ttl = state_ttl
        self._data_ttl = data_ttl
        self._json_dumps = json_dumps
        self._json_loads = json_loads

    @classmethod
    def from_url(
        cls, url: str, connection_kwargs: dict[str, Any] | None = None, **kwargs: Any
    ) -> RedisStorage:
        """A storage with its own Redis client: ``RedisStorage.from_url("redis://host:6379/0")``.

        Args:
            url: Redis URL.
            connection_kwargs: Passed to ``redis.asyncio.Redis.from_url``.
            **kwargs: Passed to :class:`RedisStorage` (``key_prefix``, ``state_ttl``, …).
        """
        from redis.asyncio import Redis

        return cls(Redis.from_url(url, **(connection_kwargs or {})), **kwargs)

    @property
    def redis(self) -> Any:
        return self._redis

    def _make_key(self, key: StorageKey, part: str) -> str:
        destiny = "" if key.destiny == DEFAULT_DESTINY else f"{key.destiny}:"
        return f"{self._key_prefix}:fsm:{key.bot_id}:{key.chat_id}:{key.user_id}:{destiny}{part}"

    async def set_state(self, key: StorageKey, state: str | None) -> None:
        redis_key = self._make_key(key, "state")
        if state is None:
            await self._redis.delete(redis_key)
        else:
            await self._redis.set(redis_key, state, ex=self._state_ttl)

    async def get_state(self, key: StorageKey) -> str | None:
        redis_key = self._make_key(key, "state")
        result = await self._redis.get(redis_key)
        if result is not None:
            return result.decode() if isinstance(result, bytes) else result
        return None

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        redis_key = self._make_key(key, "data")
        if data:
            await self._redis.set(redis_key, self._json_dumps(data), ex=self._data_ttl)
        else:
            await self._redis.delete(redis_key)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        redis_key = self._make_key(key, "data")
        result = await self._redis.get(redis_key)
        if result is not None:
            raw = result.decode() if isinstance(result, bytes) else result
            loaded: dict[str, Any] = self._json_loads(raw)
            return loaded
        return {}

    async def migrate_bot_id(self, old: str, new: str) -> int:
        """Rename the keys stored under the bot part *old* to *new*; how many moved.

        A key that already exists under *new* wins, and the old one is deleted.
        """
        if old == new:
            return 0
        head = f"{self._key_prefix}:fsm:"
        pattern = head + _glob_escape(old) + ":*"
        moved = 0
        async for raw in self._redis.scan_iter(match=pattern):
            old_key = raw.decode() if isinstance(raw, bytes) else raw
            new_key = head + new + old_key[len(head) + len(old) :]
            if await self._redis.renamenx(old_key, new_key):
                moved += 1
            else:
                await self._redis.delete(old_key)
        return moved

    async def close(self) -> None:
        await self._redis.aclose()


def _glob_escape(text: str) -> str:
    return "".join(f"\\{c}" if c in "*?[]\\" else c for c in text)
