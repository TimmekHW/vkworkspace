from __future__ import annotations

import copy
import json
from collections.abc import Iterable, Iterator
from typing import Any, Self

from vkworkspace.enums.button_style import ButtonStyle


class InlineKeyboardButton:
    """Single inline keyboard button.

    Args:
        text: Button label shown to the user.
        callback_data: Data sent to bot when button is pressed: a string, or
            a ``CallbackDataFactory`` object, which is packed.
            Handle with ``@router.callback_query()``.
        url: URL to open when button is pressed (instead of callback).
        style: Visual style — ``"primary"`` (blue) or ``"attention"`` (red).
    """

    def __init__(
        self,
        text: str,
        callback_data: Any = None,
        url: str | None = None,
        style: str | ButtonStyle = ButtonStyle.PRIMARY,
    ) -> None:
        if callback_data is not None and not isinstance(callback_data, str):
            pack = getattr(callback_data, "pack", None)
            if pack is None:
                msg = f"callback_data is a string or a CallbackDataFactory, not {callback_data!r}"
                raise TypeError(msg)
            callback_data = pack()
        self.text = text
        self.callback_data: str | None = callback_data
        self.url = url
        self.style = str(style)

    def to_dict(self) -> dict[str, str]:
        result: dict[str, str] = {"text": self.text}
        if self.callback_data is not None:
            result["callbackData"] = self.callback_data
        if self.url is not None:
            result["url"] = self.url
        if self.style:
            result["style"] = self.style
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InlineKeyboardButton:
        """A button from its VK Teams form: ``{"text", "callbackData", "url", "style"}``."""
        return cls(
            text=data.get("text", ""),
            callback_data=data.get("callbackData"),
            url=data.get("url"),
            style=data.get("style", ""),
        )

    def __repr__(self) -> str:
        return f"InlineKeyboardButton({self.to_dict()!r})"


class InlineKeyboardBuilder:
    """Fluent builder for inline keyboards, laid out as in aiogram.

    ``button()`` and ``add()`` fill the last row up to :attr:`max_width`
    buttons; ``row()`` adds rows of its own; ``adjust()`` lays out every
    button again. Rows keep the order of the calls.

    Example::

        builder = InlineKeyboardBuilder()
        builder.button(text="Yes", callback_data="yes")
        builder.button(text="No", callback_data="no")
        builder.button(text="Later", callback_data="later")
        builder.adjust(2)  # [Yes, No] [Later]

        await message.answer("Confirm?", inline_keyboard_markup=builder.as_markup())

    With URL buttons::

        builder = InlineKeyboardBuilder()
        builder.button(text="Open docs", url="https://example.com/docs")

    With styles::

        from vkworkspace.enums import ButtonStyle
        builder.button(text="Delete", callback_data="del", style=ButtonStyle.ATTENTION)
    """

    max_width = 8

    def __init__(self, markup: Iterable[Iterable[InlineKeyboardButton]] | None = None) -> None:
        self._markup: list[list[InlineKeyboardButton]] = [list(row) for row in markup or ()]

    @property
    def buttons(self) -> Iterator[InlineKeyboardButton]:
        """Every button, row by row."""
        for row in self._markup:
            yield from row

    def _check_width(self, size: int) -> None:
        if not 1 <= size <= self.max_width:
            msg = f"A row holds 1 to {self.max_width} buttons, not {size}"
            raise ValueError(msg)

    def add(self, *buttons: InlineKeyboardButton) -> Self:
        """Add buttons, filling the last row up to :attr:`max_width`."""
        for button in buttons:
            if self._markup and len(self._markup[-1]) < self.max_width:
                self._markup[-1].append(button)
            else:
                self._markup.append([button])
        return self

    def button(
        self,
        text: str,
        callback_data: Any = None,
        url: str | None = None,
        style: str | ButtonStyle = ButtonStyle.PRIMARY,
    ) -> Self:
        """Add a button. Returns ``self`` for chaining.

        Args:
            text: Button label.
            callback_data: Callback data (triggers ``callback_query``): a string,
                or a ``CallbackDataFactory`` object, which is packed.
            url: URL to open (mutually exclusive with *callback_data*).
            style: ``"primary"`` (blue, default) or ``"attention"`` (red).
        """
        return self.add(InlineKeyboardButton(text, callback_data, url, style))

    def row(self, *buttons: InlineKeyboardButton, width: int | None = None) -> Self:
        """Add *buttons* as new rows of *width* (:attr:`max_width` by default)."""
        width = width or self.max_width
        self._check_width(width)
        for start in range(0, len(buttons), width):
            self._markup.append(list(buttons[start : start + width]))
        return self

    def adjust(self, *sizes: int, repeat: bool = False) -> Self:
        """Lay out every button again in rows of *sizes*.

        When the sizes run out, the last one repeats; with ``repeat=True``
        they start over::

            builder.adjust(2)            # rows of 2
            builder.adjust(1, 2)         # [1] [2] [2] [2] …
            builder.adjust(1, 2, repeat=True)  # [1] [2] [1] [2] …
        """
        sizes = sizes or (self.max_width,)
        for size in sizes:
            self._check_width(size)
        buttons = list(self.buttons)
        self._markup = []
        index = 0
        while buttons:
            size = sizes[index % len(sizes)] if repeat else sizes[min(index, len(sizes) - 1)]
            self._markup.append(buttons[:size])
            buttons = buttons[size:]
            index += 1
        return self

    def attach(self, builder: InlineKeyboardBuilder) -> Self:
        """Add the rows of another builder below these."""
        self._markup.extend(builder.export())
        return self

    def export(self) -> list[list[InlineKeyboardButton]]:
        """The rows, as copies: changing them does not change the builder."""
        return copy.deepcopy(self._markup)

    def copy(self) -> InlineKeyboardBuilder:
        """An independent copy of this builder."""
        return type(self)(self.export())

    @classmethod
    def from_markup(cls, markup: Iterable[Iterable[dict[str, Any]]]) -> InlineKeyboardBuilder:
        """A builder from a keyboard as VK Teams sends it (``message.inline_keyboard``)."""
        return cls([[InlineKeyboardButton.from_dict(b) for b in row] for row in markup])

    def as_markup(self) -> list[list[dict[str, str]]]:
        """Convert to VK Teams JSON format. Pass to ``inline_keyboard_markup``."""
        return [[button.to_dict() for button in row] for row in self._markup]

    def as_json(self) -> str:
        """Convert to JSON string (for raw API calls)."""
        return json.dumps(self.as_markup(), ensure_ascii=False)
