"""Handler flags: settings a middleware reads from the handler it wraps.

Set them on registration or with a decorator::

    @router.message(Command("report"), flags={"chat_action": "typing"})
    async def report(message: Message): ...

    @router.callback_query(F.callback_data == "save")
    @flags.callback_answer(text="Saved")
    async def save(query: CallbackQuery): ...

Read them in an inner middleware (``router.message.middleware``), which runs
around the handler that matched::

    action = get_flag(data, "chat_action")
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar, cast, overload

from magic_filter import AttrDict, MagicFilter

_ATTRIBUTE = "vkworkspace_flags"
_F = TypeVar("_F", bound=Callable[..., Any])


@dataclass(frozen=True)
class Flag:
    name: str
    value: Any


@dataclass(frozen=True)
class FlagDecorator:
    """``flags.<name>`` — a decorator that sets one flag on a handler."""

    flag: Flag

    @overload
    def __call__(self, value: _F, /) -> _F: ...  # pyright: ignore[reportOverlappingOverload]

    @overload
    def __call__(self, value: Any, /) -> FlagDecorator: ...

    @overload
    def __call__(self, **kwargs: Any) -> FlagDecorator: ...

    def __call__(self, value: Any | None = None, **kwargs: Any) -> Any:
        if value is not None and kwargs:
            msg = "A flag takes a value or keyword arguments, not both"
            raise ValueError(msg)
        if value is not None and callable(value):
            setattr(
                value,
                _ATTRIBUTE,
                {**extract_flags_from_object(value), self.flag.name: self.flag.value},
            )
            return value
        return FlagDecorator(Flag(self.flag.name, AttrDict(kwargs) if value is None else value))


class FlagGenerator:
    """``flags.chat_action("typing")``, ``flags.callback_answer(text="Done")``, …"""

    def __getattr__(self, name: str) -> FlagDecorator:
        if name.startswith("_"):
            msg = "A flag name must not start with an underscore"
            raise AttributeError(msg)
        return FlagDecorator(Flag(name, True))


flags = FlagGenerator()


def extract_flags_from_object(obj: Any) -> dict[str, Any]:
    """Flags set on a function with ``@flags.<name>``."""
    return dict(getattr(obj, _ATTRIBUTE, None) or {})


def extract_flags(handler: Any) -> dict[str, Any]:
    """Flags of a handler, or of the handler in middleware data (``data["handler"]``)."""
    if isinstance(handler, dict):
        handler = cast(dict[str, Any], handler).get("handler")
    return cast(dict[str, Any], getattr(handler, "flags", None) or {})


def get_flag(handler: Any, name: str, *, default: Any = None) -> Any:
    """One flag of the handler (or of ``data["handler"]``); *default* when it is not set."""
    return extract_flags(handler).get(name, default)


def check_flags(handler: Any, magic: MagicFilter) -> Any:
    """The handler's flags checked with a magic filter: ``check_flags(data, F.chat_action)``."""
    return magic.resolve(AttrDict(extract_flags(handler)))
