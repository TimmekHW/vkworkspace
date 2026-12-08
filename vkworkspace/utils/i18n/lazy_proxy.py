from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from babel.support import LazyProxy
else:
    try:
        from babel.support import LazyProxy
    except ImportError:

        class LazyProxy:
            def __init__(self, func: Any, *args: Any, **kwargs: Any) -> None:
                msg = (
                    "LazyProxy can be used only when Babel is installed: "
                    'pip install "vkworkspace[i18n]"'
                )
                raise RuntimeError(msg)


__all__ = ["LazyProxy"]
