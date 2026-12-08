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

3. **Middleware** — for every message handler, as in aiogram::

    dp.message.middleware(ChatActionMiddleware())

    @router.message(Command("search"), flags={"chat_action": "looking"})
    async def search(message: Message): ...

A chat action that fails to send is logged and sent again on the next
interval; it never raises into the handler.
"""

from __future__ import annotations

import asyncio
import functools
import logging
import warnings
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any, Self, cast

from vkworkspace._privacy import chat_label
from vkworkspace.dispatcher.flags import get_flag
from vkworkspace.dispatcher.middlewares.base import BaseMiddleware
from vkworkspace.enums.chat_action import ChatAction

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from vkworkspace.client.bot import Bot

logger = logging.getLogger(__name__)


async def _send_until_cancelled(
    bot: Any, chat_id: str, action: str, interval: float, initial_sleep: float = 0.0
) -> None:
    """Send *action* every *interval* seconds; a failed send is logged, not raised."""
    if initial_sleep > 0:
        await asyncio.sleep(initial_sleep)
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
    initial_sleep: float = 0.0,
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
        initial_sleep: Seconds to wait before the first action: a handler
            that answers sooner shows none (default 0).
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

            task = asyncio.create_task(
                _send_until_cancelled(bot, chat_id, str(action), interval, initial_sleep)
            )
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
        initial_sleep: Seconds to wait before the first action: a block that
            ends sooner shows none (default 0).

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
        initial_sleep: float = 0.0,
    ) -> None:
        self.bot = bot
        self.chat_id = chat_id
        self.action = str(action)
        self.interval = interval
        self.initial_sleep = initial_sleep
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None

    async def __aenter__(self) -> Self:
        if self._task is not None:
            msg = "This ChatActionSender is already running"
            raise RuntimeError(msg)
        self._task = asyncio.create_task(
            _send_until_cancelled(
                self.bot, self.chat_id, self.action, self.interval, self.initial_sleep
            )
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
        chat_id: str,
        bot: Bot,
        interval: float = 3.0,
        initial_sleep: float = 0.0,
    ) -> ChatActionSender:
        """Shortcut for ``ChatActionSender(..., action=ChatAction.TYPING)``."""
        chat_id, bot = _chat_and_bot(chat_id, bot)
        return cls(
            bot=bot,
            chat_id=chat_id,
            action=ChatAction.TYPING,
            interval=interval,
            initial_sleep=initial_sleep,
        )

    @classmethod
    def looking(
        cls,
        chat_id: str,
        bot: Bot,
        interval: float = 3.0,
        initial_sleep: float = 0.0,
    ) -> ChatActionSender:
        """Shortcut for ``ChatActionSender(..., action=ChatAction.LOOKING)``."""
        chat_id, bot = _chat_and_bot(chat_id, bot)
        return cls(
            bot=bot,
            chat_id=chat_id,
            action=ChatAction.LOOKING,
            interval=interval,
            initial_sleep=initial_sleep,
        )


def _chat_and_bot(chat_id: Any, bot: Any) -> tuple[Any, Any]:
    """``(chat_id, bot)``; the 2.x order ``typing(bot, chat_id)`` still works, with a warning."""
    if isinstance(bot, str) and not isinstance(chat_id, str):
        warnings.warn(
            "ChatActionSender.typing(bot, chat_id) is deprecated: the order is "
            "(chat_id, bot) as in aiogram; pass them by name. Removed in 4.0.",
            DeprecationWarning,
            stacklevel=3,
        )
        return bot, chat_id
    return chat_id, bot


class ChatActionMiddleware(BaseMiddleware):
    """Shows a chat action while each message handler runs, as in aiogram.

    Register it as an inner middleware of the message observer::

        dp.message.middleware(ChatActionMiddleware())

    The flag ``chat_action`` of a handler sets the action: ``"looking"``, or
    ``{"action": "looking", "interval": 2, "initial_sleep": 1}``. Without the
    flag the action is ``typing``; ``False`` shows none for that handler.
    """

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        from vkworkspace.types.message import Message

        chat_action = get_flag(data, "chat_action")
        if not isinstance(event, Message) or chat_action is False:
            return await handler(event, data)
        kwargs: dict[str, Any] = {}
        if isinstance(chat_action, dict):
            settings = cast(dict[str, Any], chat_action)
            if initial_sleep := settings.get("initial_sleep"):
                kwargs["initial_sleep"] = initial_sleep
            if interval := settings.get("interval"):
                kwargs["interval"] = interval
            if action := settings.get("action"):
                kwargs["action"] = action
        elif chat_action and not isinstance(chat_action, bool):
            kwargs["action"] = chat_action
        async with ChatActionSender(bot=data["bot"], chat_id=event.chat.chat_id, **kwargs):
            return await handler(event, data)
