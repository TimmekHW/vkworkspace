"""i18n, as in aiogram: catalogs, the locale of each update, lazy texts in filters."""

from __future__ import annotations

import asyncio
import dataclasses
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from vkworkspace import Dispatcher, F
from vkworkspace.filters import Command
from vkworkspace.fsm import FSMContext
from vkworkspace.fsm.storage.base import StorageKey
from vkworkspace.types.event import Update
from vkworkspace.types.message import Message
from vkworkspace.utils.i18n import (
    ConstI18nMiddleware,
    FSMI18nMiddleware,
    I18n,
    I18nMiddleware,
    get_i18n,
)
from vkworkspace.utils.i18n import gettext as _
from vkworkspace.utils.i18n import lazy_gettext as __


class _Bot:
    token = "001.0123456789.0123456789:1000000001"


BOT = _Bot()
_ids = iter(range(1, 1_000_000))


def _message(text: str, user: str = "a@x") -> Update:
    return Update.model_validate(
        {
            "eventId": next(_ids),
            "type": "newMessage",
            "payload": {
                "msgId": "1",
                "chat": {"chatId": user, "type": "private"},
                "from": {"userId": user, "firstName": "A"},
                "text": text,
                "timestamp": 1,
            },
        }
    )


@pytest.fixture
def i18n(tmp_path: Path) -> I18n:
    """A catalog compiled with Babel (the extra ``i18n``); without it the test is skipped."""
    Catalog = pytest.importorskip("babel.messages.catalog").Catalog  # noqa: N806
    write_mo = pytest.importorskip("babel.messages.mofile").write_mo
    catalog = Catalog(locale="ru", domain="messages")
    catalog.add("Hello", "Привет")
    catalog.add("Menu", "Меню")
    catalog.add(("{n} file", "{n} files"), ("{n} файл", "{n} файла", "{n} файлов"))
    mo = tmp_path / "ru" / "LC_MESSAGES" / "messages.mo"
    mo.parent.mkdir(parents=True)
    with mo.open("wb") as file:
        write_mo(file, catalog)
    return I18n(path=tmp_path, default_locale="en")


def test_a_catalog_translates_and_a_locale_without_one_keeps_the_text(i18n: I18n):
    assert i18n.available_locales == ("ru",)
    assert i18n.gettext("Hello", locale="ru") == "Привет"
    assert i18n.gettext("Hello", locale="de") == "Hello"
    assert i18n.gettext("{n} file", "{n} files", 5, locale="ru") == "{n} файлов"
    assert i18n.gettext("{n} file", "{n} files", 2, locale="de") == "{n} files"
    with i18n.use_locale("ru"):
        assert i18n.gettext("Hello") == "Привет"
    assert i18n.gettext("Hello") == "Hello"


def test_a_locale_that_is_not_compiled_is_an_error(tmp_path: Path):
    po = tmp_path / "ru" / "LC_MESSAGES" / "messages.po"
    po.parent.mkdir(parents=True)
    po.write_text("", encoding="utf-8")
    with pytest.raises(RuntimeError, match="not compiled"):
        I18n(path=tmp_path)


def test_gettext_outside_of_an_update_says_so():
    with pytest.raises(LookupError, match="I18n context is not set"):
        get_i18n()


def _bot_with(middleware: I18nMiddleware, **dispatcher: Any) -> tuple[Dispatcher, list[str]]:
    dp = Dispatcher(**dispatcher)
    middleware.setup(dp)
    said: list[str] = []

    @dp.message(Command("ru"))
    async def choose(message: Message, state: FSMContext, i18n_middleware: Any) -> None:
        await i18n_middleware.set_locale(state, "ru")
        said.append(_("Hello"))

    @dp.message(Command("clear"))
    async def clear(message: Message, state: FSMContext) -> None:
        await state.clear()

    @dp.message(F.text == __("Menu"))
    async def menu(message: Message, i18n: I18n) -> None:
        said.append(f"menu in {i18n.current_locale}")

    @dp.message()
    async def hello(message: Message) -> None:
        said.append(_("Hello"))

    return dp, said


async def test_the_locale_a_user_chose_stays_after_the_state_is_cleared(i18n: I18n):
    dp, said = _bot_with(FSMI18nMiddleware(i18n))
    for text in ("hi", "/ru", "hi", "/clear", "hi"):
        await dp.feed_update(BOT, _message(text))
    assert said == ["Hello", "Привет", "Привет", "Привет"]


async def test_an_expired_session_keeps_the_locale(i18n: I18n):
    dp, said = _bot_with(FSMI18nMiddleware(i18n), session_timeout=5.0)
    await dp.feed_update(BOT, _message("/ru"))
    await dp.fsm_context(BOT, "a@x").set_state("form")
    key = StorageKey(bot_id="1000000001", chat_id="a@x", user_id="a@x", destiny="session")
    await dp.storage.set_data(key, {"at": time.time() - 10})
    await dp.feed_update(BOT, _message("hi"))
    assert said == ["Привет", "Привет"]


async def test_a_lazy_text_in_a_filter_is_compared_in_the_locale_of_the_update(i18n: I18n):
    dp, said = _bot_with(ConstI18nMiddleware("ru", i18n))
    await dp.feed_update(BOT, _message("Menu"))
    await dp.feed_update(BOT, _message("Меню"))
    assert said == ["Привет", "menu in ru"]


async def test_users_with_different_locales_at_the_same_time(i18n: I18n):
    dp = Dispatcher()
    FSMI18nMiddleware(i18n).setup(dp)
    said: dict[str, str] = {}
    both_inside = asyncio.Barrier(2)

    @dp.message()
    async def hello(message: Message) -> None:
        await both_inside.wait()
        said[message.chat.chat_id] = _("Hello")

    state = dp.fsm_context(BOT, "ru@x")
    await FSMI18nMiddleware(i18n).set_locale(state, "ru")
    await asyncio.gather(
        dp.feed_update(BOT, _message("hi", user="ru@x")),
        dp.feed_update(BOT, _message("hi", user="en@x")),
    )
    assert said == {"ru@x": "Привет", "en@x": "Hello"}


async def test_a_plain_def_handler_translates_in_its_thread(i18n: I18n):
    dp = Dispatcher()
    ConstI18nMiddleware("ru", i18n).setup(dp)
    seen: list[tuple[str, bool]] = []

    @dp.message()
    def hello(message: Message) -> None:
        seen.append((_("Hello"), threading.current_thread() is threading.main_thread()))

    await dp.feed_update(BOT, _message("hi"))
    assert seen == [("Привет", False)]


async def test_the_locale_is_kept_apart_from_the_data_of_the_state(i18n: I18n):
    dp, _said = _bot_with(FSMI18nMiddleware(i18n))
    await dp.feed_update(BOT, _message("/ru"))
    key = StorageKey(bot_id="1000000001", chat_id="a@x", user_id="a@x")
    assert await dp.storage.get_data(key) == {}
    assert await dp.storage.get_data(dataclasses.replace(key, destiny="locale")) == {"locale": "ru"}
