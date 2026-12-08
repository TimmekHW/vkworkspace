from __future__ import annotations

from typing import Any

from .core import I18n
from .lazy_proxy import LazyProxy


def get_i18n() -> I18n:
    """The ``I18n`` of the current update.

    Raises:
        LookupError: called outside of an update handled with an i18n middleware.
    """
    i18n = I18n.get_current(no_error=True)
    if i18n is None:
        msg = "I18n context is not set"
        raise LookupError(msg)
    return i18n


def gettext(*args: Any, **kwargs: Any) -> str:
    """Translate into the locale of the current update: ``_("Hello")``,
    ``_("{n} file", "{n} files", n)``.
    """
    return get_i18n().gettext(*args, **kwargs)


def lazy_gettext(*args: Any, **kwargs: Any) -> LazyProxy:
    """Like :func:`gettext`, translated when used: ``F.text == __("Menu")``."""
    return LazyProxy(gettext, *args, **kwargs, enable_cache=False)


ngettext = gettext
lazy_ngettext = lazy_gettext
