"""People in the logs: a group chat by its id, a private chat and a person by a pseudonym."""

from __future__ import annotations

import re

from pydantic import BaseModel, ValidationError

from vkworkspace._privacy import (
    chat_label,
    conversation_label,
    pseudonym,
    user_label,
    validation_summary,
)

HEX8 = re.compile(r"#[0-9a-f]{8}$")


def test_a_pseudonym_is_stable_for_an_id_and_different_for_another():
    assert pseudonym("ivanov@corp.test") == pseudonym("ivanov@corp.test")
    assert pseudonym("ivanov@corp.test") != pseudonym("petrov@corp.test")
    assert re.fullmatch(r"[0-9a-f]{8}", pseudonym("ivanov@corp.test"))


def test_a_group_chat_is_named_by_its_id_a_private_chat_and_a_person_are_not():
    assert chat_label("681869378@chat.agent") == "chat 681869378@chat.agent"
    private = chat_label("ivanov@corp.test")
    assert private.startswith("private chat ")
    assert HEX8.search(private)
    assert "ivanov" not in private
    assert "ivanov" not in user_label("ivanov@corp.test")
    # In a private chat the chat id is the person's id: both get the same pseudonym.
    assert private.rsplit("#", 1)[1] == user_label("ivanov@corp.test").rsplit("#", 1)[1]


def test_a_conversation_shows_the_person_only_in_a_group_chat():
    group = conversation_label("1@chat.agent", "ivanov@corp.test")
    assert group.startswith("chat 1@chat.agent, user #")
    assert conversation_label("ivanov@corp.test", "ivanov@corp.test").startswith("private chat #")
    assert conversation_label("1@chat.agent", "") == "chat 1@chat.agent"
    assert conversation_label("", "ivanov@corp.test").startswith("user #")
    assert conversation_label("", "") == "no chat"
    assert all(
        "ivanov" not in label for label in (group, conversation_label("", "ivanov@corp.test"))
    )


def test_a_validation_summary_names_the_fields_without_their_values():
    class Task(BaseModel):
        n: int
        email: str

    try:
        Task.model_validate({"n": "secret-value-42"})
    except ValidationError as exc:
        summary = validation_summary(exc.errors())
    assert summary.startswith("n: Input should be a valid integer")
    assert summary.endswith("; email: Field required")
    assert "secret-value-42" not in summary


async def test_a_redis_message_that_does_not_fit_its_model_is_logged_without_values(caplog):
    import logging

    from vkworkspace.listener import RedisListener

    class Task(BaseModel):
        n: int

    acked: list[str] = []

    class _Redis:
        async def xack(self, stream: str, group: str, msg_id: str) -> None:
            acked.append(msg_id)

    class _Bot:
        token = "001.0123456789.0123456789:1000000001"

    async def handler(bot: object, data: Task) -> None:  # pragma: no cover - never called
        raise AssertionError

    listener = RedisListener(_Redis(), bot=_Bot())  # type: ignore[arg-type]
    with caplog.at_level(logging.WARNING, logger="vkworkspace.listener"):
        await listener._process_message(
            _Redis(), "tasks", "1-0", {"n": "secret-value-42"}, handler, Task
        )
    assert acked == []  # left pending: it is retried, as before
    assert "tasks:1-0 does not fit the model: n: Input should be a valid integer" in caplog.text
    assert "secret-value-42" not in caplog.text
