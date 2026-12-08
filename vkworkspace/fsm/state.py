from __future__ import annotations

import inspect
from collections.abc import Iterator
from typing import Any, cast, no_type_check


class State:
    """One FSM state. In a ``StatesGroup`` its string is ``"<Group>:<name>"``.

    A state is a filter itself::

        class Form(StatesGroup):
            name = State()          # "Form:name"
            age = State()           # "Form:age"
            done = State("ok")      # "Form:ok" — a name of its own is kept

        @router.message(Form.name)  # only in state Form:name
        async def got_name(message: Message, state: FSMContext): ...
    """

    def __init__(self, state: str | None = None, group_name: str | None = None) -> None:
        self._state = state
        self._group_name = group_name
        self._group: type[StatesGroup] | None = None

    @property
    def group(self) -> type[StatesGroup]:
        if self._group is None:
            msg = "This state is not in any group"
            raise RuntimeError(msg)
        return self._group

    @property
    def state(self) -> str | None:
        """The string stored in the FSM storage; ``None`` for :data:`default_state`."""
        if self._state is None or self._state == "*":
            return self._state
        if self._group_name is None and self._group is not None:
            group = self._group.__full_group_name__
        elif self._group_name:
            group = self._group_name
        else:
            group = "@"
        return f"{group}:{self._state}"

    def set_parent(self, group: type[StatesGroup]) -> None:
        if not issubclass(group, StatesGroup):
            msg = "A state's group must be a StatesGroup"
            raise TypeError(msg)
        self._group = group

    def __set_name__(self, owner: type[StatesGroup], name: str) -> None:
        if self._state is None:
            self._state = name
        self.set_parent(owner)

    def __call__(self, event: Any, raw_state: str | None = None) -> bool:
        """As a filter: the conversation is in this state; ``State("*")`` matches any state,
        no state included.
        """
        if self._state == "*":
            return True
        return raw_state == self.state

    def __eq__(self, other: object) -> bool:
        if isinstance(other, State):
            return self.state == other.state
        if isinstance(other, str):
            return self.state == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.state)

    def __repr__(self) -> str:
        return f"<State '{self.state or ''}'>"

    __str__ = __repr__


class StatesGroupMeta(type):
    __parent__: type[StatesGroup] | None
    __childs__: tuple[type[StatesGroup], ...]
    __states__: tuple[State, ...]
    __state_names__: tuple[str, ...]
    __all_childs__: tuple[type[StatesGroup], ...]
    __all_states__: tuple[State, ...]
    __all_states_names__: tuple[str, ...]

    @no_type_check
    def __new__(mcs, name, bases, namespace, **kwargs):
        cls = super().__new__(mcs, name, bases, namespace)
        states: list[State] = []
        childs: list[type[StatesGroup]] = []
        for value in namespace.values():
            if isinstance(value, State):
                states.append(value)
            elif inspect.isclass(value) and issubclass(value, StatesGroup):
                childs.append(cls._prepare_child(value))
        cls.__parent__ = None
        cls.__childs__ = tuple(childs)
        cls.__states__ = tuple(states)
        cls.__state_names__ = tuple(s.state for s in states if s.state)
        cls.__all_childs__ = cls._get_all_childs()
        cls.__all_states__ = cls._get_all_states()
        cls.__all_states_names__ = cls._get_all_states_names()
        return cls

    @property
    def __full_group_name__(cls) -> str:
        if cls.__parent__ is not None:
            return f"{cls.__parent__.__full_group_name__}.{cls.__name__}"
        return cls.__name__

    def _prepare_child(cls, child: type[StatesGroup]) -> type[StatesGroup]:
        child.__parent__ = cls  # type: ignore[assignment]
        for group in (child, *child.__all_childs__):
            group.__all_states_names__ = group._get_all_states_names()
            group.__state_names__ = tuple(s.state for s in group.__states__ if s.state)
        return child

    def _get_all_childs(cls) -> tuple[type[StatesGroup], ...]:
        result = cls.__childs__
        for child in cls.__childs__:
            result += child.__all_childs__
        return result

    def _get_all_states(cls) -> tuple[State, ...]:
        result = cls.__states__
        for group in cls.__childs__:
            result += group.__all_states__
        return result

    def _get_all_states_names(cls) -> tuple[str, ...]:
        return tuple(s.state for s in cls.__all_states__ if s.state)

    def __contains__(cls, item: Any) -> bool:
        """A state, a state string or a nested group of this group, at any depth."""
        if isinstance(item, str):
            return item in cls.__all_states_names__
        if isinstance(item, State):
            return item in cls.__all_states__
        if isinstance(item, StatesGroupMeta):
            return cast(Any, item) in cls.__all_childs__
        return False

    def __iter__(cls) -> Iterator[State]:
        return iter(cls.__all_states__)

    def __str__(cls) -> str:
        return f"<StatesGroup '{cls.__full_group_name__}'>"


class StatesGroup(metaclass=StatesGroupMeta):
    """A group of states; nested groups get the full name (``"Order.Delivery:address"``).

    A group is a filter for any of its states, nested ones included::

        class Order(StatesGroup):
            product = State()

            class Delivery(StatesGroup):
                address = State()

        @router.message(Command("cancel"), StateFilter(Order))
        async def cancel(message: Message, state: FSMContext): ...
    """

    @classmethod
    def get_root(cls) -> type[StatesGroup]:
        """The outermost group this one is nested in."""
        if cls.__parent__ is None:
            return cls
        return cls.__parent__.get_root()

    def __call__(self, event: Any, raw_state: str | None = None) -> bool:
        return raw_state in type(self).__all_states_names__

    def __str__(self) -> str:
        return f"StatesGroup {type(self).__full_group_name__}"


default_state = State()
"""No state: ``StateFilter(default_state)`` is ``StateFilter(None)``."""

any_state = State(state="*")
"""Any state, no state included: ``StateFilter(any_state)`` is ``StateFilter("*")``."""
