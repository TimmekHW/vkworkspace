from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from pydantic import Field

from .base import VKTeamsObject
from .chat import Chat
from .user import Contact, _NamedUser

if TYPE_CHECKING:
    from vkworkspace.enums import ChatAction, ParseMode
    from vkworkspace.utils.actions import ChatActionSender
    from vkworkspace.utils.text import _Node

_UNSET: Any = object()


# How VK Teams writes a mention in text: ``@[user id]``.
_MENTION_IN_TEXT = re.compile(r"@\[([^\[\]\s]+)\]")


def _utf16_slice(text: str, offset: int, length: int) -> str:
    """The part of *text* at *offset* / *length* in UTF-16 code units, as the server counts."""
    encoded = text.encode("utf-16-le")
    return encoded[offset * 2 : (offset + length) * 2].decode("utf-16-le", errors="ignore")


def _mentioned_in(text: str | None, text_format: MessageFormat | None) -> list[str]:
    """Ids of the people mentioned in *text*: inside its ``mention`` spans when it has
    any, else wherever ``@[id]`` stands.
    """
    if not text:
        return []
    if text_format is not None and text_format.mention:
        return [
            user_id
            for span in text_format.mention
            for user_id in _MENTION_IN_TEXT.findall(_utf16_slice(text, span.offset, span.length))
        ]
    return _MENTION_IN_TEXT.findall(text)


def _after_file_urls(text: str, file_ids: list[str]) -> tuple[bool, str | None]:
    """Whether *text* starts with the URLs of these files, one per line, and the caption
    that follows them (``None`` when nothing does).
    """
    lines = text.split("\n")
    if len(lines) < len(file_ids):
        return False, None
    for line, file_id in zip(lines, file_ids, strict=False):
        url = line.strip()
        if not (url.startswith(("https://", "http://")) and url.endswith(f"/get/{file_id}")):
            return False, None
    return True, "\n".join(lines[len(file_ids) :]).strip() or None


def _plain(text: Any) -> Any:
    """Text to keep on a sent message: a Text tree is kept as its plain text."""
    as_plain = getattr(text, "as_plain", None)
    return as_plain() if callable(as_plain) else text


# ── Format spans (offset/length ranges in text) ──────────────────


class FormatSpan(VKTeamsObject):
    """A single formatting span: offset + length within the text."""

    offset: int = 0
    length: int = 0
    url: str | None = None  # only for "link" spans


class MessageFormat(VKTeamsObject):
    """Parsed ``format`` field describing text formatting ranges."""

    bold: list[FormatSpan] = Field(default_factory=list)
    italic: list[FormatSpan] = Field(default_factory=list)
    underline: list[FormatSpan] = Field(default_factory=list)
    strikethrough: list[FormatSpan] = Field(default_factory=list)
    link: list[FormatSpan] = Field(default_factory=list)
    mention: list[FormatSpan] = Field(default_factory=list)
    inline_code: list[FormatSpan] = Field(default_factory=list, alias="inlineCode")
    pre: list[FormatSpan] = Field(default_factory=list)
    ordered_list: list[FormatSpan] = Field(default_factory=list, alias="orderedList")
    unordered_list: list[FormatSpan] = Field(default_factory=list, alias="unorderedList")
    quote: list[FormatSpan] = Field(default_factory=list)


# ── Thread parent (parent_topic) ─────────────────────────────────


class ParentMessage(VKTeamsObject):
    """Reference to the root message of a thread (``parent_topic``).

    Present in incoming events when the message was sent inside a thread.
    Pass it back via ``send_text(parent_topic=...)`` to reply in the same thread.

    From Go lib: ``ParentMessage{ChatID, MsgID int64, Type}`` json:"parent_topic"
    """

    chat_id: str = Field(default="", alias="chatId")
    message_id: int = Field(default=0, alias="messageId")
    type: str = ""


# ── Message parts (mention, reply, forward, file, …) ─────────────


class MentionPayload(_NamedUser, VKTeamsObject):
    """Payload for ``parts[].type == "mention"``.

    Properties: ``full_name``, ``mention``, ``mention_md``.

    Example::

        @router.message(F.mentions)
        async def on_mention(message: Message):
            who = message.mentions[0]
            who.user_id    # "ivanov@company.ru"
            who.full_name  # "Иван Иванов"
            await message.answer(f"{who.mention}, тебя звали")
    """

    user_id: str = Field(default="", alias="userId")
    first_name: str | None = Field(default=None, alias="firstName")
    last_name: str | None = Field(default=None, alias="lastName")
    nick: str | None = None


class ReplyMessagePayload(VKTeamsObject):
    """Inner message inside a reply/forward payload."""

    msg_id: str = Field(default="", alias="msgId")
    text: str | None = None
    timestamp: int | None = None
    from_user: Contact | None = Field(default=None, alias="from")
    format: MessageFormat | None = None  # present when quoted message has formatting


class ReplyPayload(VKTeamsObject):
    """Payload for ``parts[].type == "reply"``."""

    message: ReplyMessagePayload = Field(
        default_factory=lambda: ReplyMessagePayload(msgId=""),
    )


class ForwardPayload(VKTeamsObject):
    """Payload for ``parts[].type == "forward"``."""

    message: ReplyMessagePayload = Field(
        default_factory=lambda: ReplyMessagePayload(msgId=""),
    )


class FilePayload(VKTeamsObject):
    """Payload for ``parts[].type == "file"`` (also image / voice / sticker).

    When obtained from a :class:`Message` accessor (``message.files``,
    ``message.voice``, ``message.sticker``) it is bound to the bot, so you can
    download it directly — aiogram‑style::

        @router.message(F.files)
        async def on_file(message: Message):
            path = await message.files[0].download("/downloads/")
    """

    file_id: str = Field(default="", alias="fileId")
    type: str = ""  # "image", "audio", "video", etc.
    caption: str | None = None
    format: MessageFormat | None = None  # formatting of the caption, mentions included

    async def download(
        self,
        destination: str | Path | None = None,
        *,
        filename: str | None = None,
        **kwargs: Any,
    ) -> bytes | Path:
        """Download this attachment. ``bytes`` if *destination* is ``None``.

        Args:
            destination: ``None`` → return ``bytes``; a **directory** → save
                under the server filename and return the :class:`~pathlib.Path`;
                a **file path** → save there.
            filename: Override the name used when *destination* is a directory.

        See :meth:`Bot.download_file` for the full contract.
        """
        return await self.bot.download_file(
            self.file_id,
            destination,
            filename=filename,
            **kwargs,
        )


class Part(VKTeamsObject):
    """A single part of a message (mention, reply, forward, file, sticker, etc.).

    Use ``.as_mention``, ``.as_reply``, ``.as_forward``, ``.as_file``,
    ``.as_inline_keyboard`` properties to parse the raw payload into typed objects.

    Known ``type`` values:
        - ``"mention"`` — @mention
        - ``"reply"`` — reply/quote
        - ``"forward"`` — forwarded message
        - ``"file"`` / ``"image"`` — file or image attachment
        - ``"sticker"`` — sticker
        - ``"voice"`` — voice message
        - ``"inlineKeyboardMarkup"`` — inline keyboard (echoed in callbackQuery events)
    """

    type: str = ""
    payload: Any = Field(default_factory=dict)

    @property
    def as_inline_keyboard(self) -> list[list[dict[str, str]]] | None:
        """Return the inline keyboard markup if type == "inlineKeyboardMarkup".

        VK Teams echoes the full keyboard back inside ``callbackQuery`` events
        (in ``callbackQuery.message.parts``).  Use this to read the current
        keyboard state without storing it separately.

        Returns:
            Keyboard as ``list[list[dict]]`` (rows of buttons), or ``None``.

        Example::

            @router.callback_query()
            async def on_cb(cq: CallbackQuery):
                if cq.message:
                    for part in cq.message.parts:
                        kbd = part.as_inline_keyboard
                        if kbd:
                            print("Current keyboard rows:", len(kbd))
        """
        if self.type != "inlineKeyboardMarkup":
            return None
        if isinstance(self.payload, list):
            return self.payload
        return None

    @property
    def as_mention(self) -> MentionPayload | None:
        """Parse payload as MentionPayload if type == "mention"."""
        if self.type != "mention":
            return None
        data = self.payload if isinstance(self.payload, dict) else {}
        return MentionPayload.model_validate(data)

    @property
    def as_reply(self) -> ReplyPayload | None:
        """Parse payload as ReplyPayload if type == "reply"."""
        if self.type != "reply":
            return None
        data = self.payload if isinstance(self.payload, dict) else {}
        return ReplyPayload.model_validate(data)

    @property
    def as_forward(self) -> ForwardPayload | None:
        """Parse payload as ForwardPayload if type == "forward"."""
        if self.type != "forward":
            return None
        data = self.payload if isinstance(self.payload, dict) else {}
        return ForwardPayload.model_validate(data)

    @property
    def as_file(self) -> FilePayload | None:
        """Parse payload as FilePayload if type == "file"."""
        if self.type != "file":
            return None
        data = self.payload if isinstance(self.payload, dict) else {}
        return FilePayload.model_validate(data)


class Message(VKTeamsObject):
    """Incoming message from VK Teams.

    This is the main object you work with in ``@router.message()`` handlers.

    Key methods:
        - ``.answer(text)`` — send a reply to the same chat
        - ``.reply(text)`` — reply with quote (shows original message)
        - ``.edit_text(text)`` — edit this message's text
        - ``.delete()`` — delete this message
        - ``.pin()`` / ``.unpin()`` — pin/unpin in chat
        - ``.answer_file(file=...)`` — send a file to the same chat
        - ``.answer_voice(file=...)`` — send a voice message

    Note:
        Methods that send messages (``answer``, ``reply``, ``answer_file``, etc.)
        return a partially-populated :class:`Message`. VK Teams API only returns
        ``msgId`` on send — so ``timestamp``, ``from_user``, and ``parts`` will
        be ``None`` / empty in the returned object. Only ``msg_id`` and ``chat``
        are guaranteed. Use ``.delete()`` / ``.edit_text()`` freely — they only
        need ``msg_id`` and ``chat``.

    Key properties:
        - ``.text`` — message text (``None`` for files-with-caption and forwards)
        - ``.caption`` — file caption (``None`` if no caption)
        - ``.content`` — ``.text`` or ``.caption``, whichever is set
        - ``.chat`` — chat where the message was sent (**thread's own chat** for thread messages)
        - ``.from_user`` — who sent the message
        - ``.is_edited`` — ``True`` if the message was edited
        - ``.is_thread_message`` — ``True`` if sent inside a thread or channel comment
        - ``.thread_root_chat_id`` — original chat ID (for thread/comment messages)
        - ``.thread_root_message_id`` — root message ID as int (for thread/comment messages)
        - ``.mentions`` — list of @mentions, in the text and in file captions
        - ``.reply_to`` — original message if this is a reply
        - ``.forwards`` — list of forwarded messages
        - ``.files`` — list of file attachments
        - ``.sticker`` — sticker attachment or ``None``
        - ``.voice`` — voice attachment or ``None``

    Example::

        @router.message(Command("start"))
        async def start(message: Message):
            await message.answer("Hello!")
    """

    msg_id: str = Field(default="", alias="msgId")
    chat: Chat = Field(default_factory=lambda: Chat(chatId="", type=""))
    from_user: Contact | None = Field(default=None, alias="from")
    text: str | None = None
    timestamp: int | None = None
    edited_timestamp: int | None = Field(default=None, alias="editedTimestamp")
    format: MessageFormat | None = None
    parts: list[Part] = Field(default_factory=list)
    parent_topic: ParentMessage | None = Field(default=None, alias="parent_topic")

    @property
    def is_thread_message(self) -> bool:
        """``True`` if this message was sent inside a thread.

        Thread messages arrive as ``newMessage`` events with ``parent_topic``
        set.  Their ``chat.chat_id`` is the **thread's own chat ID** (not the
        original group/channel chat).  Use ``thread_root_chat_id`` and
        ``thread_root_message_id`` to reach the root message.

        .. note:: **Channel comments are thread messages.**
            When a bot is a member of a channel, it receives all comments
            to channel posts as thread messages — without any subscription.
            The comment's ``thread_root_chat_id`` will be the channel's chat ID.

        Example::

            @router.message(F.is_thread_message)
            async def on_thread_msg(message: Message):
                root_chat = message.thread_root_chat_id
                root_msg  = message.thread_root_message_id
                await message.answer("Вижу тред!")   # replies into the thread
        """
        return self.parent_topic is not None

    @property
    def thread_root_chat_id(self) -> str | None:
        """Chat ID of the original chat where the thread root message was posted.

        ``None`` if this message is not in a thread.
        For channel comments this equals the channel's chat ID.
        """
        return self.parent_topic.chat_id if self.parent_topic else None

    @property
    def thread_root_message_id(self) -> int | None:
        """Message ID (int) of the thread root message in the original chat.

        ``None`` if this message is not in a thread.
        """
        return self.parent_topic.message_id if self.parent_topic else None

    # ── Convenience accessors for parts ───────────────────────────

    @property
    def inline_keyboard(self) -> list[list[dict[str, str]]] | None:
        """Current inline keyboard markup attached to this message, or ``None``.

        VK Teams echoes the full keyboard back in ``callbackQuery`` events
        inside ``message.parts``.  Useful for editing keyboards after a button press.

        Example::

            @router.callback_query()
            async def on_cb(cq: CallbackQuery):
                kbd = cq.message.inline_keyboard if cq.message else None
                if kbd:
                    print("rows:", len(kbd), "first row:", kbd[0])
        """
        for p in self.parts:
            kbd = p.as_inline_keyboard
            if kbd is not None:
                return kbd
        return None

    @property
    def mentions(self) -> list[MentionPayload]:
        """Everyone @mentioned, as typed objects (``.user_id``, ``.full_name``, ``.mention``).

        Mention parts come first, with names. A mention in the caption of a file
        has no part — VK Teams marks it only in the caption's own ``format`` — so
        mentions of the text and of file captions are added by id, without names.
        """
        found = [m for p in self.parts if (m := p.as_mention) is not None]
        known = {m.user_id for m in found}
        sources = [(self.text, self.format)]
        sources += [(f.caption, f.format) for p in self.parts if (f := p.as_file) is not None]
        for text, text_format in sources:
            for user_id in _mentioned_in(text, text_format):
                if user_id not in known:
                    known.add(user_id)
                    found.append(MentionPayload.model_validate({"userId": user_id}))
        return found

    @property
    def mentioned_user_ids(self) -> list[str]:
        """IDs of everyone @mentioned in this message.

        Example::

            @router.message(F.mentions)
            async def on_mention(message: Message):
                for user_id in message.mentioned_user_ids:
                    ...
        """
        return [m.user_id for m in self.mentions if m.user_id]

    @property
    def reply_to(self) -> ReplyMessagePayload | None:
        """Original message if this is a reply, else None."""
        for p in self.parts:
            if r := p.as_reply:
                return r.message
        return None

    @property
    def forwards(self) -> list[ReplyMessagePayload]:
        """All forwarded messages as typed objects."""
        return [f.message for p in self.parts if (f := p.as_forward) is not None]

    def _bind(self, payload: FilePayload) -> FilePayload:
        """Bind an attachment payload to this message's bot (for ``.download()``)."""
        if self._bot is not None:
            payload.set_bot(self._bot)
        return payload

    @property
    def files(self) -> list[FilePayload]:
        """All file/image attachments as typed objects (bound → ``.download()``)."""
        return [self._bind(f) for p in self.parts if (f := p.as_file) is not None]

    @property
    def caption(self) -> str | None:
        """Caption of a file/image message, or ``None`` if absent.

        VK Teams sends a caption in two ways, and this property reads both:

        - a **single** file: the caption is in ``parts[0].payload.caption``,
          and the message has no ``text``;
        - **several** files: ``text`` holds their URLs, one per line, and then
          the caption — the caption is what follows the URLs. ``text`` is left
          as the server sent it.

        Example::

            @router.message(F.caption)
            async def on_photo(message: Message):
                print(message.caption)   # "фото с текстом"
        """
        files = [f for p in self.parts if (f := p.as_file) is not None]
        if not files:
            return None
        if files[0].caption is not None:
            return files[0].caption
        if self.text:
            return _after_file_urls(self.text, [f.file_id for f in files])[1]
        return None

    @property
    def content(self) -> str | None:
        """What a person wrote: the text, or the caption of files without their URLs.

        Handy for handlers that handle both plain text and files with a caption.

        Example::

            @router.message(F.content)
            async def on_any_text(message: Message):
                print(message.content)  # text or caption, whichever is set
        """
        files = [f for p in self.parts if (f := p.as_file) is not None]
        if not files or self.text is None:
            return self.text if self.text is not None else self.caption
        matched, caption = _after_file_urls(self.text, [f.file_id for f in files])
        return caption if matched else self.text

    @property
    def is_edited(self) -> bool:
        """``True`` if this message was edited (``editedTimestamp`` is set).

        .. note:: **VK Teams quirk — ghost delete event in private chats.**
            When a message is deleted in a **private** chat, VK Teams sends two
            events: a proper ``deletedMessage`` event *and* a ghost ``newMessage``
            event with the same ``msgId``, no ``text``, and ``editedTimestamp``
            set.  That ghost event lands in ``@router.message()`` handlers with
            ``is_edited=True`` and ``text=None``.

            Most handlers are unaffected (``F.text``, ``Command()``, etc. do not
            match ``None``).  If you use bare ``@router.message()`` without any
            filters, guard against it::

                @router.message(F.is_edited == False)  # skip ghost events
                async def on_msg(message: Message): ...

        Example::

            @router.edited_message(F.is_edited)
            async def on_edit(message: Message):
                print("edited at", message.edited_timestamp)
        """
        return self.edited_timestamp is not None

    @property
    def sticker(self) -> FilePayload | None:
        """Sticker attachment, or ``None`` if not a sticker message.

        Example::

            @router.message(F.sticker)
            async def on_sticker(message: Message):
                s = message.sticker
                print(s.file_id)   # sticker file ID
        """
        for part in self.parts:
            if part.type == "sticker":
                data = part.payload if isinstance(part.payload, dict) else {}
                return self._bind(FilePayload.model_validate(data))
        return None

    @property
    def voice(self) -> FilePayload | None:
        """Voice message attachment, or ``None`` if not a voice message.

        Example::

            @router.message(F.voice)
            async def on_voice(message: Message):
                v = message.voice
                await bot.get_file_info(v.file_id)
        """
        for part in self.parts:
            if part.type == "voice":
                data = part.payload if isinstance(part.payload, dict) else {}
                return self._bind(FilePayload.model_validate(data))
        return None

    @property
    def attachments(self) -> list[FilePayload]:
        """Every downloadable attachment: files/images + voice + sticker.

        Ordered as they appear; use :meth:`download` / :meth:`download_all`
        instead if you just want the bytes.
        """
        items = list(self.files)
        if (v := self.voice) is not None:
            items.append(v)
        if (s := self.sticker) is not None:
            items.append(s)
        return items

    async def download(
        self,
        destination: str | Path | None = None,
        *,
        index: int = 0,
        filename: str | None = None,
        **kwargs: Any,
    ) -> bytes | Path:
        """Скачать файл, который прислал пользователь. Как в aiogram.

        Удобный шорткат: берёт вложение из этого сообщения и скачивает его.

        Args:
            destination: ``None`` → вернуть ``bytes``; **папка** → сохранить
                под именем файла с сервера и вернуть :class:`~pathlib.Path`;
                **путь к файлу** → сохранить туда.
            index: Какое вложение брать, если их несколько (по умолчанию первое).
            filename: Переопределить имя при сохранении в папку.

        Raises:
            ValueError: Если в сообщении нет вложений (или нет вложения с таким
                *index*).

        Example::

            @router.message(F.files)
            async def on_file(message: Message):
                # в память
                data = await message.download()
                # в папку (имя файла — как на сервере)
                path = await message.download("/downloads/")
        """
        items = self.attachments
        if not items:
            raise ValueError("This message has no downloadable attachments.")
        if index >= len(items):
            raise ValueError(
                f"Attachment index {index} out of range (message has {len(items)} attachment(s))."
            )
        return await items[index].download(destination, filename=filename, **kwargs)

    async def download_all(
        self,
        destination: str | Path,
        **kwargs: Any,
    ) -> list[Path]:
        """Скачать ВСЕ вложения сообщения в папку *destination*.

        Возвращает список путей к сохранённым файлам (в порядке вложений).

        Example::

            @router.message(F.files)
            async def on_files(message: Message):
                paths = await message.download_all("/downloads/")
        """
        directory = Path(destination)
        await asyncio.to_thread(directory.mkdir, parents=True, exist_ok=True)
        results: list[Path] = []
        for item in self.attachments:
            path = await item.download(directory, **kwargs)
            results.append(Path(cast("Path", path)))  # a directory destination yields a Path
        return results

    async def answer(
        self,
        text: str | _Node,
        parse_mode: ParseMode | str | None = _UNSET,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Message:
        """Send a text message to the same chat.

        If this message is from a thread, the reply stays in the same thread.

        Returns a bound :class:`Message` — you can call ``.delete()``,
        ``.edit_text()``, etc. on it directly.

        Args:
            text: Message text — a string or a :class:`~vkworkspace.utils.text.Text` tree.
            parse_mode: ``"HTML"`` / ``"MarkdownV2"`` / ``None``.
            inline_keyboard_markup: Inline keyboard.
            **kwargs: Extra args passed to ``bot.send_text()``.

        Example::

            await message.answer("Got it!")
            await message.answer("*Bold*", parse_mode="MarkdownV2")

            # Delete the sent message after a delay:
            sent = await message.answer("I will vanish in 5 seconds")
            await asyncio.sleep(5)
            await sent.delete()

        Note:
            VK Teams API returns only ``msgId`` on send. The returned
            :class:`Message` has ``msg_id`` and ``chat`` set; ``timestamp``,
            ``from_user``, and ``parts`` are ``None`` / empty — VK Teams API
            limitation, not a bug.
        """
        if parse_mode is not _UNSET:
            kwargs["parse_mode"] = parse_mode
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        # If this message is from a thread, reply stays in the same thread
        if self.parent_topic is not None and "parent_topic" not in kwargs:
            kwargs["parent_topic"] = self.parent_topic
        resp = await self.bot.send_text(
            chat_id=self.chat.chat_id,
            text=text,
            **kwargs,
        )
        sent = Message.model_construct(msg_id=resp.msg_id or "", chat=self.chat, text=_plain(text))
        sent.set_bot(self.bot)
        return sent

    async def answer_thread(
        self,
        text: str | _Node,
        parse_mode: ParseMode | str | None = _UNSET,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Message:
        """Create a thread under this message and post *text* into it.

        If this message already lives in a thread, posts there instead.
        Returns a bound :class:`Message` — supports ``.delete()``, ``.edit_text()``.

        Note:
            VK Teams API returns only ``msgId`` on send. ``timestamp``,
            ``from_user``, and ``parts`` will be ``None`` / empty.
        """
        if parse_mode is not _UNSET:
            kwargs["parse_mode"] = parse_mode
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        pt = self.parent_topic
        if pt is None:
            # Build a parent_topic pointing at this message
            pt = ParentMessage(
                chatId=self.chat.chat_id,
                messageId=int(self.msg_id) if self.msg_id.isdigit() else 0,
                type="thread",
            )
        resp = await self.bot.send_text(
            chat_id=self.chat.chat_id,
            text=text,
            parent_topic=pt,
            **kwargs,
        )
        sent = Message.model_construct(msg_id=resp.msg_id or "", chat=self.chat, text=_plain(text))
        sent.set_bot(self.bot)
        return sent

    async def reply(
        self,
        text: str | _Node,
        parse_mode: ParseMode | str | None = _UNSET,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Message:
        """Reply with a quote — shows the original message above the response.

        Returns a bound :class:`Message` — supports ``.delete()``, ``.edit_text()``.

        Args:
            text: Reply text.
            parse_mode: ``"HTML"`` / ``"MarkdownV2"`` / ``None``.
            inline_keyboard_markup: Inline keyboard.

        Example::

            await message.reply("I see your message!")

        Note:
            VK Teams API returns only ``msgId`` on send. ``timestamp``,
            ``from_user``, and ``parts`` will be ``None`` / empty.
        """
        if parse_mode is not _UNSET:
            kwargs["parse_mode"] = parse_mode
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        resp = await self.bot.send_text(
            chat_id=self.chat.chat_id,
            text=text,
            reply_msg_id=self.msg_id,
            **kwargs,
        )
        sent = Message.model_construct(msg_id=resp.msg_id or "", chat=self.chat, text=_plain(text))
        sent.set_bot(self.bot)
        return sent

    async def delete(self) -> Any:
        """Delete this message from the chat."""
        return await self.bot.delete_messages(
            chat_id=self.chat.chat_id,
            msg_id=self.msg_id,
        )

    async def edit_text(
        self,
        text: str | _Node,
        parse_mode: ParseMode | str | None = _UNSET,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Any:
        """Edit the text of this message.

        Args:
            text: New message text.
            parse_mode: ``"HTML"`` / ``"MarkdownV2"`` / ``None``.
            inline_keyboard_markup: Updated inline keyboard.

        Example::

            await message.edit_text("Updated text!")
        """
        if parse_mode is not _UNSET:
            kwargs["parse_mode"] = parse_mode
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        return await self.bot.edit_text(
            chat_id=self.chat.chat_id,
            msg_id=self.msg_id,
            text=text,
            **kwargs,
        )

    async def pin(self) -> Any:
        """Pin this message in the chat."""
        return await self.bot.pin_message(
            chat_id=self.chat.chat_id,
            msg_id=self.msg_id,
        )

    async def unpin(self) -> Any:
        """Unpin this message from the chat."""
        return await self.bot.unpin_message(
            chat_id=self.chat.chat_id,
            msg_id=self.msg_id,
        )

    async def answer_chat_action(
        self,
        action: ChatAction | str | None = None,
    ) -> Any:
        """Send a one-shot chat action (typing/looking).

        Args:
            action: Action to send. Defaults to ``ChatAction.TYPING``.

        Example::

            await message.answer_chat_action()
            await message.answer_chat_action(ChatAction.LOOKING)
        """
        from vkworkspace.enums.chat_action import ChatAction as ChatActionEnum

        return await self.bot.send_actions(
            self.chat.chat_id,
            str(action or ChatActionEnum.TYPING),
        )

    def typing(
        self,
        action: ChatAction | str | None = None,
        interval: float = 3.0,
        initial_sleep: float = 0.0,
    ) -> ChatActionSender:
        """Async context manager that sends "typing..." while the block runs.

        A failed send of the indicator is logged and does not reach the block.

        Args:
            action: Action to send. Defaults to ``ChatAction.TYPING``.
                Pass ``ChatAction.LOOKING`` for "looking" indicator.
            interval: Resend interval in seconds (default 3.0).
            initial_sleep: Seconds before the first indicator: a block that
                ends sooner shows none (default 0).

        Returns:
            ``ChatActionSender`` — use with ``async with``.

        Example::

            @router.message(Command("report"))
            async def report(message: Message):
                async with message.typing():
                    result = await slow_computation()
                await message.answer(result)
        """
        from vkworkspace.enums.chat_action import ChatAction as ChatActionEnum
        from vkworkspace.utils.actions import ChatActionSender

        return ChatActionSender(
            bot=self.bot,
            chat_id=self.chat.chat_id,
            action=action or ChatActionEnum.TYPING,
            interval=interval,
            initial_sleep=initial_sleep,
        )

    async def answer_file(
        self,
        file_id: str | None = None,
        file: Any = None,
        caption: str | _Node | None = None,
        parse_mode: ParseMode | str | None = _UNSET,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Message:
        """Send a file/image to the same chat.

        Returns a bound :class:`Message` — supports ``.delete()``.

        Args:
            file_id: ID of a previously uploaded file (no re-upload).
            file: ``InputFile`` or open ``BinaryIO`` to upload.
            caption: Text caption below the file.

        Example::

            await message.answer_file(file=InputFile("report.pdf"), caption="Here!")

        Note:
            VK Teams API returns only ``msgId`` on send. ``timestamp``,
            ``from_user``, and ``parts`` will be ``None`` / empty.
        """
        if parse_mode is not _UNSET:
            kwargs["parse_mode"] = parse_mode
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        resp = await self.bot.send_file(
            chat_id=self.chat.chat_id,
            file_id=file_id,
            file=file,
            caption=caption,
            **kwargs,
        )
        sent = Message.model_construct(msg_id=resp.msg_id or "", chat=self.chat, text=caption)
        sent.set_bot(self.bot)
        return sent

    async def answer_voice(
        self,
        file_id: str | None = None,
        file: Any = None,
        inline_keyboard_markup: Any = None,
        **kwargs: Any,
    ) -> Message:
        """Send a voice message to the same chat.

        Returns a bound :class:`Message` — supports ``.delete()``.

        Recommended format: OGG/Opus. Convert with
        ``vkworkspace.utils.voice.convert_to_ogg_opus()`` if needed.

        Args:
            file_id: ID of a previously uploaded voice.
            file: ``InputFile`` with OGG/Opus data.

        Example::

            ogg = convert_to_ogg_opus("audio.mp3")
            await message.answer_voice(file=InputFile(ogg, filename="voice.ogg"))

        Note:
            VK Teams API returns only ``msgId`` on send. ``timestamp``,
            ``from_user``, and ``parts`` will be ``None`` / empty.
        """
        if inline_keyboard_markup is not None:
            kwargs["inline_keyboard_markup"] = inline_keyboard_markup
        resp = await self.bot.send_voice(
            chat_id=self.chat.chat_id,
            file_id=file_id,
            file=file,
            **kwargs,
        )
        sent = Message.model_construct(msg_id=resp.msg_id or "", chat=self.chat)
        sent.set_bot(self.bot)
        return sent
