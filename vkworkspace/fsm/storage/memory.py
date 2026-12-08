from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic_core import to_jsonable_python

from ..._privacy import conversation_label
from .base import BaseStorage, StorageKey

logger = logging.getLogger(__name__)


@dataclass
class MemoryStorageRecord:
    """A state and its data."""

    data: dict[str, Any] = field(default_factory=dict)
    state: str | None = None


class MemoryStorage(BaseStorage):
    """
    In-memory FSM storage. Data is lost on restart.
    Suitable for development and testing.

    Keeps a record only for a conversation that has a state or data. Warns
    once when data could not be stored in Redis (JSON), so that what works
    here does not fail in production.
    """

    def __init__(self) -> None:
        self._storage: dict[StorageKey, MemoryStorageRecord] = {}
        self._warned_json = False

    def _drop_if_empty(self, key: StorageKey) -> None:
        record = self._storage.get(key)
        if record is not None and record.state is None and not record.data:
            del self._storage[key]

    async def set_state(self, key: StorageKey, state: str | None) -> None:
        self._storage.setdefault(key, MemoryStorageRecord()).state = state
        self._drop_if_empty(key)

    async def get_state(self, key: StorageKey) -> str | None:
        record = self._storage.get(key)
        return record.state if record is not None else None

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        self._check_json(key, data)
        self._storage.setdefault(key, MemoryStorageRecord()).data = copy.copy(data)
        self._drop_if_empty(key)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        record = self._storage.get(key)
        return copy.copy(record.data) if record is not None else {}

    async def close(self) -> None:
        """Nothing to close: the data stays for the next start in this process."""

    def _check_json(self, key: StorageKey, data: dict[str, Any]) -> None:
        if self._warned_json or not data:
            return
        try:
            json.dumps(data, default=to_jsonable_python)
        except (TypeError, ValueError) as exc:
            self._warned_json = True
            logger.warning(
                "FSM data of %s cannot be stored as JSON (%s): it works in "
                "MemoryStorage, RedisStorage will refuse it",
                conversation_label(key.chat_id, key.user_id),
                exc,
            )
