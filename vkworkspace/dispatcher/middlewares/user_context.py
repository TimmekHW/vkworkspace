from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, cast

from pydantic import ValidationError

from ...types.chat import Chat
from ...types.user import Contact
from .base import BaseMiddleware


def chat_and_user(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Chat and author of an event payload; a button press carries them in its ``message``."""
    message = payload.get("message")
    nested = cast(dict[str, Any], message) if isinstance(message, dict) else {}
    chat = payload.get("chat")
    if not isinstance(chat, dict):
        chat = nested.get("chat")
    user = payload.get("from")
    if not isinstance(user, dict):
        user = nested.get("from")
    return (
        cast(dict[str, Any], chat) if isinstance(chat, dict) else None,
        cast(dict[str, Any], user) if isinstance(user, dict) else None,
    )


def chat_and_user_ids(payload: dict[str, Any]) -> tuple[str, str]:
    """Chat id and author id of an event payload, ``""`` where there is none."""
    chat, user = chat_and_user(payload)
    chat_id = chat.get("chatId") if chat else None
    user_id = user.get("userId") if user else None
    return (str(chat_id) if chat_id else "", str(user_id) if user_id else "")


def _parse(model: Any, raw: dict[str, Any] | None) -> Any:
    if raw is None:
        return None
    try:
        return model.model_validate(raw)
    except ValidationError:
        return None


class UserContextMiddleware(BaseMiddleware):
    """Puts ``event_chat`` (:class:`Chat`) and ``event_from_user`` (:class:`Contact`)
    into the data of every update; ``None`` where the event has none.

    The author is the ``from`` of the event: members joining or leaving a chat
    have no author.
    """

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        chat, user = chat_and_user(getattr(event, "payload", None) or {})
        data["event_chat"] = _parse(Chat, chat)
        data["event_from_user"] = _parse(Contact, user)
        return await handler(event, data)
