"""Answer every button press, so that no button is left spinning.

Register the middleware on the callback observer::

    dp.callback_query.middleware(CallbackAnswerMiddleware())        # presses a handler took
    dp.callback_query.outer_middleware(CallbackAnswerMiddleware())  # every press

A handler may change the answer, or turn it off, through ``callback_answer``::

    @router.callback_query(F.callback_data == "save")
    async def save(query: CallbackQuery, callback_answer: CallbackAnswer):
        await storage.save(...)
        callback_answer.text = "Saved"

    @router.callback_query(F.callback_data == "open", flags={"callback_answer": {"pre": True}})
    async def slow(query: CallbackQuery): ...   # answered before the handler runs

A handler that calls ``query.answer()`` itself is not answered again.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from ..dispatcher.event.bases import SkipHandler
from ..dispatcher.flags import get_flag
from ..dispatcher.middlewares.base import BaseMiddleware
from ..types.callback_query import CallbackQuery


class CallbackAnswerException(Exception):
    """The answer was already sent: it cannot be changed any more."""


class CallbackAnswer:
    """How a press will be answered; a handler gets it as ``callback_answer``."""

    def __init__(
        self,
        answered: bool,
        disabled: bool = False,
        text: str | None = None,
        show_alert: bool | None = None,
        url: str | None = None,
    ) -> None:
        self._answered = answered
        self._disabled = disabled
        self._text = text
        self._show_alert = show_alert
        self._url = url

    def disable(self) -> None:
        """Do not answer this press."""
        self.disabled = True

    def _check(self) -> None:
        if self._answered:
            msg = "The button press is already answered"
            raise CallbackAnswerException(msg)

    @property
    def answered(self) -> bool:
        return self._answered

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self._check()
        self._disabled = value

    @property
    def text(self) -> str | None:
        return self._text

    @text.setter
    def text(self, value: str | None) -> None:
        self._check()
        self._text = value

    @property
    def show_alert(self) -> bool | None:
        return self._show_alert

    @show_alert.setter
    def show_alert(self, value: bool | None) -> None:
        self._check()
        self._show_alert = value

    @property
    def url(self) -> str | None:
        return self._url

    @url.setter
    def url(self, value: str | None) -> None:
        self._check()
        self._url = value

    def __repr__(self) -> str:
        return (
            f"CallbackAnswer(answered={self._answered}, disabled={self._disabled}, "
            f"text={self._text!r}, show_alert={self._show_alert}, url={self._url!r})"
        )


class CallbackAnswerMiddleware(BaseMiddleware):
    """Answers each button press after its handler (or before it, with *pre*).

    Args:
        pre: Answer before the handler runs.
        text: Default toast text.
        show_alert: Default: an alert instead of a toast.
        url: Default URL to open.
        wait: ``False`` — send the answer in the background: neither the
            handler nor the next updates of its conversation wait for the
            server (see :meth:`CallbackQuery.answer`). Useful where the
            server answers slowly or never.

    The flag ``callback_answer`` of a handler — ``{"pre": True, "text": "…"}``,
    or ``False`` to answer nothing — overrides these for that handler. The
    answer is sent even when the handler fails; a failed answer is logged
    and does not raise.
    """

    def __init__(
        self,
        pre: bool = False,
        text: str | None = None,
        show_alert: bool | None = None,
        url: str | None = None,
        *,
        wait: bool = True,
    ) -> None:
        self.pre = pre
        self.text = text
        self.show_alert = show_alert
        self.url = url
        self.wait = wait

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, CallbackQuery):
            return await handler(event, data)
        answer = data["callback_answer"] = self.construct_callback_answer(
            get_flag(data, "callback_answer")
        )
        if not answer.disabled and answer.answered:
            await self.answer(event, answer)
        skipped = False
        try:
            return await handler(event, data)
        except SkipHandler:
            skipped = True  # the next handler answers the press
            raise
        finally:
            if not skipped and not answer.disabled and not answer.answered:
                await self.answer(event, answer)

    def construct_callback_answer(self, properties: Any) -> CallbackAnswer:
        pre, disabled = self.pre, False
        text, show_alert, url = self.text, self.show_alert, self.url
        if properties is False:
            disabled = True
        elif isinstance(properties, dict):
            pre = properties.get("pre", pre)
            disabled = properties.get("disabled", disabled)
            text = properties.get("text", text)
            show_alert = properties.get("show_alert", show_alert)
            url = properties.get("url", url)
        return CallbackAnswer(
            answered=pre, disabled=disabled, text=text, show_alert=show_alert, url=url
        )

    async def answer(self, event: CallbackQuery, callback_answer: CallbackAnswer) -> None:
        callback_answer._answered = True
        if event.answered:
            return
        await event.answer(
            text=callback_answer.text or "",
            show_alert=bool(callback_answer.show_alert),
            url=callback_answer.url,
            wait=self.wait,
        )
