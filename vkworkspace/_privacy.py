"""What the library writes about people in its logs.

Personal data — the id of a person, the text of a message, the parameters of a
request, a raw event — is logged at DEBUG only. Above DEBUG a group chat is
named by its id (``…@chat.agent``); a private chat and a person by a
pseudonym: eight hex digits, the same for one id within a process and
meaningless outside it.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Iterable, Mapping
from typing import Any

GROUP_CHAT_SUFFIX = "@chat.agent"

# A new key in every process: a pseudonym cannot be matched to an id later.
_KEY = secrets.token_bytes(16)


def pseudonym(value: str) -> str:
    """Eight hex digits for *value*, the same for it within this process only."""
    return hmac.new(_KEY, value.encode("utf-8"), hashlib.sha256).hexdigest()[:8]


def is_group_chat(chat_id: str) -> bool:
    """A chat of several people: its id names no person."""
    return chat_id.endswith(GROUP_CHAT_SUFFIX)


def chat_label(chat_id: str) -> str:
    """``chat <id>`` for a group chat, ``private chat #<pseudonym>`` for any other."""
    if is_group_chat(chat_id):
        return f"chat {chat_id}"
    return f"private chat #{pseudonym(chat_id)}"


def user_label(user_id: str) -> str:
    """``user #<pseudonym>``."""
    return f"user #{pseudonym(user_id)}"


def conversation_label(chat_id: str, user_id: str) -> str:
    """The chat of a conversation, and its person when the chat is a group chat."""
    if chat_id and user_id and is_group_chat(chat_id):
        return f"{chat_label(chat_id)}, {user_label(user_id)}"
    if chat_id:
        return chat_label(chat_id)
    if user_id:
        return user_label(user_id)
    return "no chat"


def validation_summary(errors: Iterable[Mapping[str, Any]]) -> str:
    """Where and why data did not fit a model, without the values themselves."""
    return "; ".join(
        f"{'.'.join(map(str, error.get('loc', ()))) or '(root)'}: {error.get('msg', '')}"
        for error in errors
    )
