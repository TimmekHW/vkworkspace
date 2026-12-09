"""A mention in the caption of a file: VK Teams sends no mention part for it, only the
caption's own ``format``. The shape of the events below is the one the server sends.
"""

from __future__ import annotations

from typing import Any

from vkworkspace import Dispatcher, F
from vkworkspace.filters import MentionFilter
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message

BOT_ID = "1000000001"


class _Bot:
    token = f"001.0123456789.0123456789:{BOT_ID}"


def _utf16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _message(**payload: Any) -> dict[str, Any]:
    return {
        "msgId": "1",
        "chat": {"chatId": "1@chat.agent", "type": "group"},
        "from": {"userId": "ivanov@company.test", "firstName": "Иван"},
        "timestamp": 1,
        **payload,
    }


def _captioned(caption: str, *, with_format: bool = True) -> dict[str, Any]:
    file: dict[str, Any] = {"fileId": "f1", "type": "image", "caption": caption}
    mention = f"@[{BOT_ID}]"
    if with_format and mention in caption:
        start = caption.index(mention)
        file["format"] = {
            "mention": [{"offset": _utf16(caption[:start]), "length": _utf16(mention)}]
        }
    return _message(parts=[{"type": "file", "payload": file}])


def test_a_mention_in_a_caption_is_a_mention():
    message = Message.model_validate(_captioned(f"Сервер недоступен @[{BOT_ID}] "))
    assert message.text is None  # unchanged: the caption is not the text
    assert message.caption == f"Сервер недоступен @[{BOT_ID}] "
    assert message.mentioned_user_ids == [BOT_ID]
    assert message.files[0].format is not None
    assert message.files[0].format.mention[0].length == len(f"@[{BOT_ID}]")


def test_offsets_are_counted_in_utf16_as_the_server_does():
    message = Message.model_validate(_captioned(f"🔥🔥 Авария @[{BOT_ID}]"))
    assert message.mentioned_user_ids == [BOT_ID]


def test_a_caption_without_format_is_read_by_its_mention_form():
    message = Message.model_validate(_captioned(f"Авария @[{BOT_ID}]", with_format=False))
    assert message.mentioned_user_ids == [BOT_ID]


def test_a_name_typed_as_text_is_not_a_mention():
    message = Message.model_validate(_captioned("Картинка для alert_bot"))
    assert message.mentions == []


def test_a_text_mention_is_counted_once_with_its_name():
    message = Message.model_validate(
        _message(
            text=f"@[{BOT_ID}] помоги",
            format={"mention": [{"offset": 0, "length": _utf16(f"@[{BOT_ID}]")}]},
            parts=[{"type": "mention", "payload": {"userId": BOT_ID, "firstName": "Бот"}}],
        )
    )
    assert [(m.user_id, m.first_name) for m in message.mentions] == [(BOT_ID, "Бот")]


def _files(text: str | None, *ids: str) -> Message:
    """Several files: no caption in the parts, their URLs and then the caption in the text."""
    payload = _message(
        parts=[{"type": "file", "payload": {"fileId": i, "type": "image"}} for i in ids]
    )
    if text is not None:
        payload["text"] = text
    return Message.model_validate(payload)


def test_several_files_carry_the_caption_after_their_urls():
    urls = "https://files.test/get/f1\nhttps://files.test/get/f2\nhttps://files.test/get/f3"
    message = _files(f"{urls}\nтри фото, авария @[{BOT_ID}]", "f1", "f2", "f3")
    assert message.text == f"{urls}\nтри фото, авария @[{BOT_ID}]"  # as the server sent it
    assert message.caption == f"три фото, авария @[{BOT_ID}]"
    assert message.content == message.caption
    assert message.mentioned_user_ids == [BOT_ID]


def test_several_files_without_a_caption_have_no_content():
    message = _files("https://files.test/get/f1\nhttps://files.test/get/f2", "f1", "f2")
    assert message.caption is None
    assert message.content is None


def test_a_text_of_another_shape_is_left_as_it_is():
    message = _files("сначала текст\nhttps://files.test/get/f1", "f1", "f2")
    assert message.caption is None
    assert message.content == "сначала текст\nhttps://files.test/get/f1"


def test_a_single_file_and_plain_text_are_unchanged():
    single = Message.model_validate(_captioned("подпись"))
    assert (single.text, single.caption, single.content) == (None, "подпись", "подпись")
    plain = Message.model_validate(_message(text="просто текст"))
    assert (plain.caption, plain.content) == (None, "просто текст")


async def test_filters_see_a_mention_in_a_caption():
    dp = Dispatcher()
    got: list[str] = []

    @dp.message(MentionFilter(BOT_ID))
    async def by_filter(message: Message) -> None:
        got.append("MentionFilter")

    @dp.message(F.mentions)
    async def by_magic(message: Message) -> None:  # pragma: no cover - the first one takes it
        got.append("F.mentions")

    update = Update.model_validate(
        {"eventId": 1, "type": "newMessage", "payload": _captioned(f"Авария @[{BOT_ID}] ")}
    )
    await dp.feed_update(_Bot(), update)
    assert got == ["MentionFilter"]
    assert await MentionFilter()(Message.model_validate(_captioned(f"@[{BOT_ID}]")))
    assert not await MentionFilter("someone@company.test")(
        Message.model_validate(_captioned(f"@[{BOT_ID}]"))
    )
