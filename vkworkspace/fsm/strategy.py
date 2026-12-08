from enum import StrEnum


class FSMStrategy(StrEnum):
    """Whose conversation an update belongs to.

    The conversation is the key of the update's FSM state and of the queue
    its updates are handled in, one at a time:

    - ``USER_IN_CHAT`` — a user in a chat (default). Members of a group chat
      are handled at the same time, each with their own state.
    - ``CHAT`` — the whole chat: one update of the chat at a time, one state
      for all its members.
    - ``GLOBAL_USER`` — a user in all chats at once.
    """

    USER_IN_CHAT = "user_in_chat"
    CHAT = "chat"
    GLOBAL_USER = "global_user"


def apply_strategy(strategy: FSMStrategy, chat_id: str, user_id: str) -> tuple[str, str] | None:
    """The chat and the user that make the key of a conversation under *strategy*.

    An event without a user (members joined a chat, for instance) belongs to
    its chat, and an event without a chat to its user, under any strategy.
    ``None`` = the event has neither.
    """
    if not chat_id and not user_id:
        return None
    if strategy == FSMStrategy.CHAT:
        return (chat_id, "") if chat_id else ("", user_id)
    if strategy == FSMStrategy.GLOBAL_USER:
        return ("", user_id) if user_id else (chat_id, "")
    return chat_id, user_id
