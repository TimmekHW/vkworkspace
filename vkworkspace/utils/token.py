"""Bot token helpers: the bot's id from its token, and the token hidden in text."""

from __future__ import annotations

import hashlib
import re
from typing import Any

_TOKEN_IN_URL = re.compile(r"([?&]token=)[^&#\s\"']*")


def bot_id_from_token(token: str) -> str:
    """The bot's user id: the part of a VK Teams token after ``:``.

    ``"001.….…:1011922141"`` → ``"1011922141"``. A token of another shape
    gives a hash of it, so the result never contains the secret.
    """
    head, sep, tail = token.rpartition(":")
    if sep and head and tail.isdigit():
        return tail
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def bot_key(bot: Any) -> str:
    """The bot part of an FSM key: ``bot.id``, else the id from ``bot.token``."""
    bot_id = getattr(bot, "id", None)
    if isinstance(bot_id, str) and bot_id:
        return bot_id
    return bot_id_from_token(str(getattr(bot, "token", "") or ""))


def hide_token(text: str) -> str:
    """*text* with every ``token=…`` query parameter replaced by ``token=***``."""
    return _TOKEN_IN_URL.sub(r"\1***", text)
