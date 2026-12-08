from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

DEFAULT_DESTINY = "default"
SCENES_HISTORY_DESTINY = "scenes_history"


@dataclass(frozen=True)
class StorageKey:
    """Whose state: a bot, a chat, a user, and a *destiny* — a separate slot for the same
    conversation (the session timeout keeps its time under ``"session"``, scenes their
    history under ``"scenes_history"``).
    """

    bot_id: str
    chat_id: str
    user_id: str
    destiny: str = DEFAULT_DESTINY


class BaseStorage(ABC):
    """FSM storage: a state string and a dict of JSON-compatible data per key.

    ``set_state(key, None)`` and ``set_data(key, {})`` delete what is stored.
    """

    @abstractmethod
    async def set_state(self, key: StorageKey, state: str | None) -> None: ...

    @abstractmethod
    async def get_state(self, key: StorageKey) -> str | None: ...

    @abstractmethod
    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None: ...

    @abstractmethod
    async def get_data(self, key: StorageKey) -> dict[str, Any]: ...

    @abstractmethod
    async def close(self) -> None: ...

    async def get_value(self, key: StorageKey, name: str, default: Any = None) -> Any:
        """One value of the data; a storage may read it without loading the rest."""
        return (await self.get_data(key)).get(name, default)

    async def update_data(self, key: StorageKey, data: Mapping[str, Any]) -> dict[str, Any]:
        """Merge *data* into the stored data and return the result."""
        merged = {**await self.get_data(key), **data}
        await self.set_data(key, merged)
        return merged

    async def migrate_bot_id(self, old: str, new: str) -> int:
        """Move what is stored under the bot part *old* of the key to *new*; how many keys
        moved. Nothing to do for a storage that does not outlive the process.
        """
        return 0
