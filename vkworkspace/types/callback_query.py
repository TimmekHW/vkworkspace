from __future__ import annotations

import asyncio
import logging
import weakref
from collections.abc import Coroutine
from typing import Any, Literal, overload

from pydantic import Field, model_validator

from .base import VKTeamsObject
from .chat import Chat
from .message import Message
from .user import Contact

logger = logging.getLogger(__name__)

# Reasons an answer failed, per bot: each is a WARNING once, then DEBUG.
_failed_answers: weakref.WeakKeyDictionary[Any, set[str]] = weakref.WeakKeyDictionary()


def _log_failed_answer(bot: Any, exc: BaseException) -> None:
    reason = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    try:
        seen = _failed_answers.setdefault(bot, set())
    except TypeError:  # an object that cannot be weakly referenced
        seen = set()
    log = logger.debug if reason in seen else logger.warning
    seen.add(reason)
    log("A button press was not answered (%s); the handler goes on", reason)


# Answers sent in the background by a bot without ``create_task`` (a test double).
_orphans: set[asyncio.Task[Any]] = set()


def _in_background(bot: Any, coro: Coroutine[Any, Any, Any]) -> None:
    create_task = getattr(bot, "create_task", None)
    if callable(create_task):
        create_task(coro)
        return
    task = asyncio.get_running_loop().create_task(coro)
    _orphans.add(task)
    task.add_done_callback(_orphans.discard)


class CallbackQuery(VKTeamsObject):
    """Incoming callback from an inline keyboard button press.

    Received in ``@router.callback_query()`` handlers.

    Attributes:
        query_id: Unique query ID (used internally by ``.answer()``).
        chat: Chat where the button was pressed.
        from_user: User who pressed the button.
        message: Original message that contained the keyboard.
        callback_data: Data string from the pressed button.

    Example::

        @router.callback_query(F.callback_data == "confirm")
        async def on_confirm(query: CallbackQuery):
            if query.message:
                await query.message.edit_text("Confirmed!")
            await query.answer("Done!")
    """

    query_id: str = Field(alias="queryId")
    chat: Chat | None = None
    from_user: Contact | None = Field(default=None, alias="from")
    message: Message | None = None
    callback_data: str = Field(default="", alias="callbackData")

    _answered: bool = False

    @model_validator(mode="after")
    def _extract_chat_from_message(self) -> CallbackQuery:
        """VK Teams API puts chat inside message, not at top level."""
        if self.chat is None and self.message is not None:
            self.chat = self.message.chat
        if self.from_user is None and self.message is not None:
            self.from_user = self.message.from_user
        return self

    @property
    def answered(self) -> bool:
        """Whether :meth:`answer` was called for this press (successfully or not)."""
        return self._answered

    @overload
    async def answer(
        self,
        text: str = "",
        show_alert: bool = False,
        url: str | None = None,
        *,
        wait: Literal[True] = True,
    ) -> bool: ...

    @overload
    async def answer(
        self,
        text: str = "",
        show_alert: bool = False,
        url: str | None = None,
        *,
        wait: Literal[False],
    ) -> None: ...

    @overload
    async def answer(
        self,
        text: str = "",
        show_alert: bool = False,
        url: str | None = None,
        *,
        wait: bool,
    ) -> bool | None: ...

    async def answer(
        self,
        text: str = "",
        show_alert: bool = False,
        url: str | None = None,
        *,
        wait: bool = True,
    ) -> bool | None:
        """Respond to the button press: a toast, an alert, or a link to open.

        Call it within ~30 seconds, otherwise the user sees a loading spinner
        on the button. One attempt: the query id is single-use.

        A failed answer does not stop the handler: some servers answer every
        ``answerCallbackQuery`` with «Server error». It is logged — a WARNING
        the first time for a bot, then DEBUG — and ``False`` is returned.

        Args:
            text: Notification text (toast or alert).
            show_alert: ``True`` = popup alert, ``False`` = small toast.
            url: URL to open in the user's browser.
            wait: ``False`` — send the answer in the background and return at
                once: neither the handler nor the next updates of its
                conversation wait for the server. The bot cancels an answer
                still in flight when it closes.

        Returns:
            Whether the server took the answer; ``None`` with ``wait=False``.
        """
        self._answered = True
        sending = self._send_answer(text, show_alert, url)
        if wait:
            return await sending
        _in_background(self.bot, sending)
        return None

    async def _send_answer(self, text: str, show_alert: bool, url: str | None) -> bool:
        from vkworkspace.exceptions import VKWorkspaceError

        try:
            await self.bot.answer_callback_query(
                query_id=self.query_id,
                text=text,
                show_alert=show_alert,
                url=url,
            )
        except VKWorkspaceError as exc:
            _log_failed_answer(self.bot, exc)
            return False
        return True
