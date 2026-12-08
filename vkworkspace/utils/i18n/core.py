from __future__ import annotations

import gettext
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Any, ClassVar, Self

from .lazy_proxy import LazyProxy


class I18n:
    """Translations from compiled gettext catalogs, as in aiogram.

    *path* holds a directory per locale: ``<path>/<locale>/LC_MESSAGES/<domain>.mo``
    (``pybabel compile``). The locale of the current update is set by an
    :class:`~vkworkspace.utils.i18n.I18nMiddleware`; ``gettext`` /
    ``_()`` translate into it.
    """

    _current: ClassVar[ContextVar[Any]] = ContextVar("vkworkspace_i18n_I18n")

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls._current = ContextVar(f"vkworkspace_i18n_{cls.__name__}")

    def __init__(
        self,
        *,
        path: str | Path,
        default_locale: str = "en",
        domain: str = "messages",
    ) -> None:
        self.path = Path(path).resolve()
        self.default_locale = default_locale
        self.domain = domain
        self.ctx_locale = ContextVar("vkworkspace_ctx_locale", default=default_locale)
        self.locales = self.find_locales()

    @classmethod
    def get_current(cls, no_error: bool = True) -> Self | None:
        """The ``I18n`` of the current update; ``None`` outside of one (or ``LookupError``)."""
        try:
            return cls._current.get()
        except LookupError:
            if no_error:
                return None
            raise

    @classmethod
    def set_current(cls, value: I18n) -> Token[Any]:
        if not isinstance(value, cls):
            msg = f"Value should be instance of {cls.__name__!r} not {type(value).__name__!r}"
            raise TypeError(msg)
        return cls._current.set(value)

    @classmethod
    def reset_current(cls, token: Token[Any]) -> None:
        cls._current.reset(token)

    @property
    def current_locale(self) -> str:
        return self.ctx_locale.get()

    @current_locale.setter
    def current_locale(self, value: str) -> None:
        self.ctx_locale.set(value)

    @contextmanager
    def use_locale(self, locale: str) -> Generator[None, None, None]:
        """Translate into *locale* inside the block."""
        ctx_token = self.ctx_locale.set(locale)
        try:
            yield
        finally:
            self.ctx_locale.reset(ctx_token)

    @contextmanager
    def context(self) -> Generator[Self, None, None]:
        """Make this ``I18n`` the current one inside the block (``gettext``, ``_()``)."""
        token = self.set_current(self)
        # The module-level helpers read the context of the base class, also for subclasses.
        base_token = I18n.set_current(self)
        try:
            yield self
        finally:
            I18n.reset_current(base_token)
            self.reset_current(token)

    def find_locales(self) -> dict[str, gettext.GNUTranslations]:
        """Load the compiled catalogs of every locale under :attr:`path`.

        Raises:
            RuntimeError: a locale has a ``.po`` file but no compiled ``.mo``.
        """
        translations: dict[str, gettext.GNUTranslations] = {}
        for name in self.path.iterdir():
            if not name.is_dir():
                continue
            mo_path = name / "LC_MESSAGES" / (self.domain + ".mo")
            if mo_path.exists():
                with mo_path.open("rb") as fp:
                    translations[name.name] = gettext.GNUTranslations(fp)
            elif mo_path.with_suffix(".po").exists():
                msg = f"Found locale '{name.name}' but this language is not compiled!"
                raise RuntimeError(msg)
        return translations

    def reload(self) -> None:
        """Load the catalogs again."""
        self.locales = self.find_locales()

    @property
    def available_locales(self) -> tuple[str, ...]:
        """The loaded locales."""
        return tuple(self.locales.keys())

    def gettext(
        self,
        singular: str,
        plural: str | None = None,
        n: int = 1,
        locale: str | None = None,
    ) -> str:
        """*singular* (or *plural* for *n*) in *locale* — the current one by default.

        A locale without a catalog returns the text as it is.
        """
        if locale is None:
            locale = self.current_locale
        if locale not in self.locales:
            if n == 1:
                return singular
            return plural or singular
        translator = self.locales[locale]
        if plural is None:
            return translator.gettext(singular)
        return translator.ngettext(singular, plural, n)

    def lazy_gettext(
        self,
        singular: str,
        plural: str | None = None,
        n: int = 1,
        locale: str | None = None,
    ) -> LazyProxy:
        """Like :meth:`gettext`, translated when used — for texts defined at import time."""
        return LazyProxy(
            self.gettext,
            singular=singular,
            plural=plural,
            n=n,
            locale=locale,
            enable_cache=False,
        )
