"""The order in which a scene finds the handlers of its class and its bases, as in aiogram."""

from __future__ import annotations

import inspect
from collections.abc import Generator
from dataclasses import dataclass
from operator import itemgetter
from typing import Any, NamedTuple, Protocol


class ClassAttrsResolver(Protocol):
    def __call__(self, cls: type) -> Generator[tuple[str, Any], None, None]: ...


def inspect_members_resolver(cls: type) -> Generator[tuple[str, Any], None, None]:
    """All attributes of *cls*, in alphabetical order (``inspect.getmembers``)."""
    yield from inspect.getmembers(cls)


def get_reversed_mro_unique_attrs_resolver(cls: type) -> Generator[tuple[str, Any], None, None]:
    """Attributes from the base classes down to *cls*; a name seen once is not repeated."""
    known_attrs: set[str] = set()
    for base in reversed(inspect.getmro(cls)):
        for name, value in vars(base).items():
            if name in known_attrs:
                continue
            yield name, value
            known_attrs.add(name)


class _Position(NamedTuple):
    in_mro: int
    in_class: int


@dataclass(slots=True)
class _AttributeContainer:
    position: _Position
    value: Any

    def __lt__(self, other: _AttributeContainer) -> bool:
        return self.position < other.position


def get_sorted_mro_attrs_resolver(cls: type) -> Generator[tuple[str, Any], None, None]:
    """Attributes of *cls* and its bases, the class first, each in definition order.

    A name defined in several classes of the MRO keeps the value of the first
    one and takes the position of the last.
    """
    attributes: dict[str, _AttributeContainer] = {}
    for position_in_mro, base in enumerate(inspect.getmro(cls)):
        for position_in_class, (name, value) in enumerate(vars(base).items()):
            position = _Position(position_in_mro, position_in_class)
            if attribute := attributes.get(name):
                attribute.position = position
                continue
            attributes[name] = _AttributeContainer(value=value, position=position)

    for name, attribute in sorted(attributes.items(), key=itemgetter(1)):
        yield name, attribute.value
