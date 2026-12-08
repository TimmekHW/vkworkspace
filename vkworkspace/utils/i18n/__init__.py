"""Translations with gettext catalogs, as in aiogram: ``pip install "vkworkspace[i18n]"``.

Example::

    from vkworkspace.utils.i18n import FSMI18nMiddleware, I18n
    from vkworkspace.utils.i18n import gettext as _
    from vkworkspace.utils.i18n import lazy_gettext as __

    i18n = I18n(path="locales", default_locale="ru", domain="messages")
    FSMI18nMiddleware(i18n).setup(dp)

    @router.message(F.text == __("Menu"))
    async def menu(message: Message) -> None:
        await message.answer(_("Hello, {name}!").format(name=message.from_user.first_name))

Catalogs are made with Babel::

    pybabel extract -k _:1,1t -k _:1,2 -k __ -o locales/messages.pot .
    pybabel init -i locales/messages.pot -d locales -D messages -l en
    pybabel compile -d locales -D messages

VK Teams does not send the language of a user: the locale comes from the
FSM storage (:class:`FSMI18nMiddleware`, the user's choice), is fixed
(:class:`ConstI18nMiddleware`), or is chosen by a ``get_locale`` of your
own in a subclass of :class:`I18nMiddleware`.
"""

from .context import get_i18n, gettext, lazy_gettext, lazy_ngettext, ngettext
from .core import I18n
from .middleware import ConstI18nMiddleware, FSMI18nMiddleware, I18nMiddleware

__all__ = [
    "ConstI18nMiddleware",
    "FSMI18nMiddleware",
    "I18n",
    "I18nMiddleware",
    "get_i18n",
    "gettext",
    "lazy_gettext",
    "lazy_ngettext",
    "ngettext",
]
