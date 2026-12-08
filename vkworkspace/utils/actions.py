"""Chat action helpers (typing, looking).

Provides two ways to show a chat action indicator:

1. **Decorator** — wraps a handler, sends action while it runs::

    from vkworkspace.utils.actions import typing_action

    @router.message(Command("report"))
    @typing_action
    async def generate_report(message: Message):
        result = await slow_computation()   # user sees "Bot is typing..."
        await message.answer(result)

2. **Async context manager** — explicit control::

    async with ChatActionSender(bot=bot, chat_id=chat_id):
        result = await slow_computation()

    # Or via Message shortcut:
    async with message.typing():
        result = await slow_computation()

A chat action that fails to send is logged and sent again on the next
interval; it never raises into the handler.
"""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any, Self

from vkworkspace._privacy import chat_label
from vkworkspace.enums.chat_action import ChatAction

if TYPE_CHECKING:
    from vkworkspace.client.bot import Bot

logger = logging.getLogger(__name__)


async def _send_until_cancelled(bot: Any, chat_id: str, action: str, interval: float) -> None:
    """Send *action* every *interval* seconds; a failed send is logged, not raised."""
    failures = 0
    while True:
        try:
            await bot.send_actions(chat_id, action)
        except Exception as exc:  # noqa: BLE001 - an indicator must not break the handler
            failures += 1
            log = logger.warning if failures == 1 else logger.debug
            reason = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            log("Chat action %r to %s was not sent: %s", action, chat_label(chat_id), reason)
        await asyncio.sleep(interval)


async def _stop(task: asyncio.Task[None]) -> None:
    """Cancel the sending task and wait for it, keeping a cancellation of the caller."""
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        current = asyncio.current_task()
        if current is not None and current.cancelling():
            raise


def typing_action(
    func: Callable[..., Coroutine[Any, Any, Any]] | None = None,
    *,
    action: str | ChatAction = ChatAction.TYPING,
    interval: float = 3.0,
) -> Any:
    """Show a chat action while the handler is running.

    Can be used as a simple decorator or with parameters::

        @typing_action
        async def handler(message): ...

        @typing_action(action=ChatAction.LOOKING)
        async def handler(message): ...

        @typing_action(interval=5.0)
        async def handler(message): ...

    Args:
        func: The handler function (auto-filled when used without parentheses).
        action: Action to send — ``ChatAction.TYPING`` (default) or
            ``ChatAction.LOOKING``.
        interval: How often to resend the action in seconds (default 3).
            VK Teams typing indicator expires after ~5s.
    """

    def decorator(
        fn: Callable[..., Coroutine[Any, Any, Any]],
    ) -> Callable[..., Coroutine[Any, Any, Any]]:
        @functools.wraps(fn)
        async def wrapper(event: Any, **kwargs: Any) -> Any:
            chat = getattr(event, "chat", None)
            chat_id = getattr(chat, "chat_id", None) if chat else None
            bot = getattr(event, "bot", None)

            if not chat_id or not bot:
                return await fn(event, **kwargs)

            task = asyncio.create_task(_send_until_cancelled(bot, chat_id, str(action), interval))
            try:
                return await fn(event, **kwargs)
            finally:
                await _stop(task)

        return wrapper

    if func is not None:
        return decorator(func)
    return decorator


class ChatActionSender:
    """Async context manager that sends a chat action periodically.

    Sends the action immediately on enter and repeats every *interval*
    seconds until the ``async with`` block exits.

    Args:
        bot: Bot instance.
        chat_id: Target chat ID.
        action: Action to send (default ``ChatAction.TYPING``).
        interval: Resend interval in seconds (default 3.0).
            VK Teams indicator expires after ~5 s.

    Example::

        async with ChatActionSender(bot=bot, chat_id=chat_id):
            result = await slow_computation()

        # With custom action:
        async with ChatActionSender(
            bot=bot, chat_id=chat_id, action=ChatAction.LOOKING,
        ):
            ...

    Typically used via ``Message.typing()`` shortcut::

        async with message.typing():
            result = await slow_computation()
    """

    def __init__(
        self,
        bot: Bot,
        chat_id: str,
        *,
        action: str | ChatAction = ChatAction.TYPING,
        interval: float = 3.0,
    ) -> None:
        self.bot = bot
        self.chat_id = chat_id
        self.action = str(action)
        self.interval = interval
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        self._task = asyncio.create_task(
            _send_until_cancelled(self.bot, self.chat_id, self.action, self.interval)
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        task, self._task = self._task, None
        if task is not None:
            await _stop(task)

    # ── Convenience constructors ──────────────────────────────────

    @classmethod
    def typing(
        cls,
        bot: Bot,
        chat_id: str,
        interval: float = 3.0,
    ) -> ChatActionSender:
        """Shortcut for ``ChatActionSender(..., action=ChatAction.TYPING)``."""
        return cls(bot=bot, chat_id=chat_id, action=ChatAction.TYPING, interval=interval)

    @classmethod
    def looking(
        cls,
        bot: Bot,
        chat_id: str,
        interval: float = 3.0,
    ) -> ChatActionSender:
        """Shortcut for ``ChatActionSender(..., action=ChatAction.LOOKING)``."""
        return cls(bot=bot, chat_id=chat_id, action=ChatAction.LOOKING, interval=interval)
