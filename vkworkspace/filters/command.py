from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Any

from magic_filter import MagicFilter

from .base import BaseFilter


@dataclass
class CommandObject:
    """Parsed command, auto-injected as ``command`` kwarg in handler.

    Attributes:
        prefix: The prefix character (e.g. ``"/"``).
        command: The command name without prefix (e.g. ``"start"``).
        args: Everything after the command (e.g. ``"arg1 arg2"``).
        raw_text: Original full text.
        match: Regex match object (only when using regex commands).

    Example::

        @router.message(Command("greet"))
        async def greet(message: Message, command: CommandObject):
            name = command.args or "World"
            await message.answer(f"Hello, {name}!")
            # /greet John -> "Hello, John!"
    """

    prefix: str
    command: str
    args: str
    raw_text: str
    match: re.Match[str] | None = None

    @property
    def regexp_match(self) -> re.Match[str] | None:
        """aiogram's name for :attr:`match`."""
        return self.match


class Command(BaseFilter):
    """Filter for bot commands (e.g. ``/start``, ``/help arg1 arg2``).

    On match, injects ``command: CommandObject`` into handler kwargs. The
    command is read from the text of a message, or from the caption of a
    file sent with it (``/import`` with a spreadsheet).

    Args:
        *commands: Command names or regex patterns to match.
            If empty, matches **any** command.
        prefix: Command prefix(es). Default ``"/"``.
            Use ``("/" , "!", "")`` for multiple prefixes.
        ignore_case: Case-insensitive matching (default ``True``).
        magic: A magic filter on the ``CommandObject``:
            ``Command("ban", magic=F.args)`` — only with arguments.

    Examples::

        @router.message(Command("start"))
        @router.message(Command("help", "info"))           # either
        @router.message(Command(re.compile(r"cmd_\\d+")))  # regex
        @router.message(Command("menu", prefix=("!", "/")))
        @router.message(Command())                         # any command
    """

    def __init__(
        self,
        *commands: str | re.Pattern[str],
        prefix: str | tuple[str, ...] = "/",
        ignore_case: bool = True,
        magic: MagicFilter | None = None,
    ) -> None:
        if isinstance(prefix, str) and len(prefix) > 1 and not any(c.isalnum() for c in prefix):
            warnings.warn(
                f"Command(prefix={prefix!r}) is one {len(prefix)}-character prefix. For any "
                f"of these characters write prefix={tuple(prefix)!r}; for this exact prefix, "
                f"prefix=({prefix!r},)",
                stacklevel=2,
            )
        self.commands = commands
        self.prefixes: tuple[str, ...] = prefix if isinstance(prefix, tuple) else (prefix,)
        self.ignore_case = ignore_case
        self.magic = magic

    async def __call__(self, event: Any, **kwargs: Any) -> bool | dict[str, Any]:
        text = getattr(event, "content", None) or getattr(event, "text", None)
        if not text:
            return False

        text = text.strip()

        # Try each prefix (longest first to avoid empty prefix matching everything)
        matched_prefix: str | None = None
        for pfx in sorted(self.prefixes, key=len, reverse=True):
            if text.startswith(pfx):
                matched_prefix = pfx
                break

        if matched_prefix is None:
            return False

        without_prefix = text[len(matched_prefix) :]
        parts = without_prefix.split(maxsplit=1)
        command_text = parts[0] if parts else ""
        args_text = parts[1] if len(parts) > 1 else ""

        if not command_text:
            return False

        cmd_obj = CommandObject(
            prefix=matched_prefix,
            command=command_text,
            args=args_text,
            raw_text=text,
        )

        if self.commands and not self._names_it(cmd_obj):
            return False
        result: dict[str, Any] = {"command": cmd_obj}
        if self.magic is not None:
            checked = self.magic.resolve(cmd_obj)
            if not checked:
                return False
            if isinstance(checked, dict):
                result.update(checked)
        return result

    def _names_it(self, cmd_obj: CommandObject) -> bool:
        for cmd in self.commands:
            if isinstance(cmd, re.Pattern):
                match = cmd.match(cmd_obj.command)
                if match:
                    cmd_obj.match = match
                    return True
            else:
                target = cmd.lower() if self.ignore_case else cmd
                actual = cmd_obj.command.lower() if self.ignore_case else cmd_obj.command
                if target == actual:
                    return True
        return False
