from typing import TYPE_CHECKING, Any

from .base import BaseStorage, StorageKey
from .memory import MemoryStorage

if TYPE_CHECKING:
    from .redis import RedisStorage

__all__ = ["BaseStorage", "MemoryStorage", "RedisStorage", "StorageKey"]


def __getattr__(name: str) -> Any:
    if name == "RedisStorage":  # needs the ``redis`` extra only when used
        from .redis import RedisStorage

        return RedisStorage
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)
