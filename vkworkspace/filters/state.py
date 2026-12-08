from __future__ import annotations

from inspect import isclass
from typing import Any

from ..fsm.state import State, StatesGroup
from .base import BaseFilter

StateType = str | State | StatesGroup | type[StatesGroup] | None


class StateFilter(BaseFilter):
    """The conversation is in one of *states*.

    Usage::

        @router.message(StateFilter(Form.name))             # one state
        @router.message(StateFilter(Form.name, Form.age))   # any of these
        @router.message(StateFilter(Form))                  # any state of a group, nested ones too
        @router.message(StateFilter("*"))                   # any state, none included
        @router.message(StateFilter(None))                  # in no state

    A state or a group can also be passed as a filter itself:
    ``@router.message(Form.name)``.
    """

    __slots__ = ("states",)

    def __init__(self, *states: StateType) -> None:
        if not states:
            msg = "StateFilter needs at least one state (None = no state)"
            raise ValueError(msg)
        for state in states:
            if not (
                state is None
                or isinstance(state, str | State | StatesGroup)
                or (isclass(state) and issubclass(state, StatesGroup))
            ):
                msg = f"StateFilter takes states, groups, strings or None, not {state!r}"
                raise TypeError(msg)
        self.states = states

    async def __call__(self, event: Any, raw_state: str | None = None, **kwargs: Any) -> bool:
        for state in self.states:
            if state is None:
                if raw_state is None:
                    return True
            elif state == "*":
                return True
            elif isinstance(state, str):
                if raw_state == state:
                    return True
            elif isinstance(state, State | StatesGroup):
                if state(event, raw_state=raw_state):
                    return True
            elif state()(event, raw_state=raw_state):
                return True
        return False
