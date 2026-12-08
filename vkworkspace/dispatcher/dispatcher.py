from __future__ import annotations

import asyncio
import contextlib
import difflib
import logging
import random
import signal
import time
import warnings
from typing import Any

from .._privacy import conversation_label
from ..enums.event_type import EventType
from ..exceptions import InvalidToken, VKTeamsAPIError, VKTeamsHTTPError, VKWorkspaceError
from ..fsm.context import FSMContext
from ..fsm.storage.base import BaseStorage, StorageKey
from ..fsm.strategy import FSMStrategy
from ..types.callback_query import CallbackQuery
from ..types.chat_member_event import (
    ChangedChatInfoEvent,
    LeftChatMembersEvent,
    NewChatMembersEvent,
)
from ..types.event import Update
from ..types.message import Message
from ..utils.token import bot_key
from .event.bases import UNHANDLED, CancelHandler, SkipHandler
from .event.observer import EventObserver
from .middlewares.error import ErrorsMiddleware
from .middlewares.fsm_context import FSMContextMiddleware
from .middlewares.user_context import UserContextMiddleware
from .router import Router

logger = logging.getLogger(__name__)
event_logger = logging.getLogger("vkworkspace.event")

EVENT_TYPE_MAP: dict[str, str] = {
    EventType.NEW_MESSAGE: "message",
    EventType.EDITED_MESSAGE: "edited_message",
    EventType.DELETED_MESSAGE: "deleted_message",
    EventType.PINNED_MESSAGE: "pinned_message",
    EventType.UNPINNED_MESSAGE: "unpinned_message",
    EventType.NEW_CHAT_MEMBERS: "new_chat_members",
    EventType.LEFT_CHAT_MEMBERS: "left_chat_members",
    EventType.CHANGED_CHAT_INFO: "changed_chat_info",
    EventType.CALLBACK_QUERY: "callback_query",
}

_MESSAGE_EVENTS = frozenset(
    {"message", "edited_message", "deleted_message", "pinned_message", "unpinned_message"}
)
_MEMBER_EVENTS: dict[str, Any] = {
    "new_chat_members": NewChatMembersEvent,
    "left_chat_members": LeftChatMembersEvent,
    "changed_chat_info": ChangedChatInfoEvent,
}
_PARAMETERS = ("storage", "fsm_strategy", "name", "handle_edited_as_message", "session_timeout")
_RESERVED = frozenset({"bot", "bots", "dispatcher", "event_update", "raw_event", "event_type"})
_TOKEN_CHECKS = 3


class _Turn:
    """One update's place in the queue of its conversation."""

    __slots__ = ("began", "began_at", "event_id", "number", "task")

    def __init__(self, event_id: int, number: int) -> None:
        self.began = asyncio.Event()
        self.began_at = 0.0
        self.event_id = event_id
        self.number = number
        self.task: asyncio.Task[None] | None = None


class _NoEffect:
    """A setting that no longer does anything: setting it warns, reading it gives ``None``."""

    def __init__(self, message: str) -> None:
        self._message = message
        self._name = ""

    def __set_name__(self, owner: type, name: str) -> None:
        self._name = f"{owner.__name__}.{name}"

    def __get__(self, obj: object, objtype: type | None = None) -> None:
        return None

    def __set__(self, obj: object, value: object) -> None:
        message = f"{self._name} {self._message}"
        warnings.warn(message, DeprecationWarning, stacklevel=2)
        logger.warning(message)


def _refuse_sequential_handling(handle_as_tasks: bool) -> None:
    """``handle_as_tasks`` of 2.x: ``True`` warns, ``False`` is an error."""
    if not handle_as_tasks:
        msg = (
            "handle_as_tasks=False was removed in vkworkspace 3.0: the library handles the "
            "updates of one conversation in order by itself. For one update at a time in a "
            "whole chat, use Dispatcher(fsm_strategy='chat')."
        )
        raise ValueError(msg)
    message = (
        "start_polling(handle_as_tasks=True) has no effect since vkworkspace 3.0: "
        "remove the argument"
    )
    warnings.warn(message, DeprecationWarning, stacklevel=3)
    logger.warning(message)


def _refuse_misspelled_parameters(data: dict[str, Any]) -> None:
    """A misspelled ``Dispatcher`` parameter would silently become application data."""
    for name in data:
        if name in _RESERVED:
            msg = (
                f"Dispatcher() got {name!r}: the dispatcher fills it in for every update. "
                "The bot is passed to start_polling(bot)."
            )
            raise TypeError(msg)
        close = difflib.get_close_matches(name, _PARAMETERS, n=1, cutoff=0.8)
        if close:
            msg = (
                f"Dispatcher() got {name!r}: did you mean {close[0]!r}? "
                f"Application data under this name: dp[{name!r}] = ..."
            )
            raise TypeError(msg)


def _conversation(key: StorageKey) -> str:
    """The conversation of a key for the log, without the ids of people."""
    return conversation_label(key.chat_id, key.user_id)


def _reason(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


class Dispatcher(Router):
    """Root router + polling loop + FSM.

    The Dispatcher is the entry point of the framework. It receives raw
    events from ``bot.get_events()``, resolves them into typed objects
    (``Message``, ``CallbackQuery``, etc.), injects FSM context, and
    propagates through the router tree.

    Usage::

        dp = Dispatcher()                              # basic
        dp = Dispatcher(storage=MemoryStorage())       # explicit storage
        dp = Dispatcher(session_timeout=300)           # auto-clear FSM after 5 min
        dp = Dispatcher(fsm_strategy="chat")           # a group chat is one conversation
        dp = Dispatcher(db=pool)                       # `db` in every handler that asks for it

        dp.include_router(my_router)
        await dp.start_polling(bot)                    # or dp.run_polling(bot)

    Features:
        - Long-polling with auto-reconnect and exponential backoff
        - Every update in its own task; the updates of one conversation (a
          user in a chat, by default) one at a time, in arrival order
        - FSM context injection (``state: FSMContext`` in handlers)
        - Application data: ``Dispatcher(**data)``, ``dp["key"]``,
          ``start_polling(bot, **data)``
        - ``dp.update.outer_middleware`` — one middleware for every event type
        - Graceful shutdown on SIGINT/SIGTERM
        - ``is_running`` property for health checks
        - ``handle_signals=False`` for embedding in FastAPI / Quart
        - ``close_bot_on_stop=False`` for shared Bot instances

    The data a handler can ask for by name: ``bot``, ``bots``, ``dispatcher``,
    ``event_update`` (the raw event), ``event_chat``, ``event_from_user``,
    ``event_router``, ``handler``, ``state``, ``current_state`` /
    ``raw_state``, ``fsm_storage``, ``expired_state``, the application data
    and what filters and middlewares add.

    Embedded in FastAPI::

        asyncio.create_task(
            dp.start_polling(bot, handle_signals=False, close_bot_on_stop=False)
        )
    """

    _includable = False

    def __init__(
        self,
        storage: BaseStorage | None = None,
        fsm_strategy: FSMStrategy | str = FSMStrategy.USER_IN_CHAT,
        name: str | None = None,
        handle_edited_as_message: bool = False,
        session_timeout: float | None = None,
        **data: Any,
    ) -> None:
        """
        Args:
            storage: FSM storage backend. Defaults to ``MemoryStorage()``.
                Use ``RedisStorage`` to keep states across restarts.
            fsm_strategy: Whose conversation an update belongs to — the key
                of its FSM state and of the queue its updates are handled
                in, one at a time (:class:`~vkworkspace.fsm.FSMStrategy`):
                ``"user_in_chat"`` (default) — a user in a chat, members of
                a group chat are handled at the same time; ``"chat"`` — the
                whole chat, one update of the chat at a time, one state for
                all its members; ``"global_user"`` — a user in all chats.
            name: Router name (for logging).
            handle_edited_as_message: Route ``editedMessage`` events to
                ``@router.message()`` handlers (default ``False``).
            session_timeout: Clear an FSM state not touched for this many
                seconds; ``expired_state`` in the data of the next update
                names the state that expired. ``None`` = never (default).
            **data: Application data, passed by name to handlers, filters,
                middlewares and startup/shutdown hooks.

        Raises:
            ValueError: *fsm_strategy* is not one of the above.
            TypeError: *storage* is not an FSM storage, or a keyword looks
                like a misspelled parameter.
        """
        super().__init__(name=name or "Dispatcher")
        _refuse_misspelled_parameters(data)

        if storage is None:
            from vkworkspace.fsm.storage.memory import MemoryStorage

            storage = MemoryStorage()
        elif not isinstance(storage, BaseStorage):
            msg = (
                f"storage must be an FSM storage (MemoryStorage, RedisStorage, …), "
                f"not {type(storage).__name__}. The bot is passed to start_polling(bot)."
            )
            raise TypeError(msg)

        try:
            strategy = FSMStrategy(fsm_strategy)
        except ValueError:
            choices = ", ".join(repr(s.value) for s in FSMStrategy)
            msg = f"fsm_strategy must be one of {choices}, not {fsm_strategy!r}"
            raise ValueError(msg) from None

        self.storage: BaseStorage = storage
        self.fsm_strategy = strategy
        self.handle_edited_as_message = handle_edited_as_message
        self.session_timeout = session_timeout
        self.workflow_data: dict[str, Any] = data

        self.fsm = FSMContextMiddleware(storage, strategy, session_timeout)
        self.update = EventObserver(router=self, event_name="update")
        self.update.register(self._listen_update)
        self.update.outer_middleware(ErrorsMiddleware(self))
        self.update.outer_middleware(UserContextMiddleware())
        self.update.outer_middleware(self.fsm)

        self._running = False
        self._polling_active = False
        self._polling_owner: asyncio.Task[Any] | None = None
        self._stopped: asyncio.Event | None = None
        self._polling_tasks: list[asyncio.Task[None]] = []
        self._handler_tasks: set[asyncio.Task[None]] = set()
        self._tails: dict[StorageKey, _Turn] = {}
        self._unknown_types: set[str] = set()
        self._failing_since: dict[int, float] = {}

    # ── Application data ──────────────────────────────────────────

    def __getitem__(self, key: str) -> Any:
        return self.workflow_data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.workflow_data[key] = value

    def __delitem__(self, key: str) -> None:
        del self.workflow_data[key]

    def get(self, key: str, default: Any = None) -> Any:
        """Application data under *key*, or *default*."""
        return self.workflow_data.get(key, default)

    def fsm_context(self, bot: Any, chat_id: str, user_id: str | None = None) -> FSMContext:
        """The FSM state of a user in a chat, as its handlers see it — for admin commands,
        schedules and webhooks. *user_id* defaults to *chat_id* (a private chat).
        """
        return self.fsm.get_context(bot, chat_id, user_id)

    # ── Handling one update ───────────────────────────────────────

    def _resolve_event(self, update: Update, bot: Any) -> tuple[str | None, Any]:
        """Observer name and typed event of *update*; ``(None, None)`` for an unknown type."""
        update_type = EVENT_TYPE_MAP.get(update.type)
        if update_type is None:
            if update.type not in self._unknown_types:
                self._unknown_types.add(update.type)
                logger.warning(
                    "Unknown event type %r: events of this type are skipped", update.type
                )
            return None, None

        payload = update.payload
        if update_type in _MESSAGE_EVENTS:
            message = Message.model_validate(payload)
            message.set_bot(bot)
            if update_type == "edited_message" and self.handle_edited_as_message:
                return "message", message
            return update_type, message

        if update_type == "callback_query":
            query = CallbackQuery.model_validate(payload)
            query.set_bot(bot)
            if query.message:
                query.message.set_bot(bot)
            return update_type, query

        event = _MEMBER_EVENTS[update_type].model_validate(payload)
        event.set_bot(bot)
        return update_type, event

    async def _listen_update(self, update: Update, **data: Any) -> Any:
        update_type, event = self._resolve_event(update, data["bot"])
        if update_type is None:
            return UNHANDLED
        return await self.propagate_event(update_type=update_type, event=event, **data)

    def _state_key(self, bot: Any, update: Update) -> StorageKey | None:
        """Conversation of the update: the key of its FSM state and of its queue."""
        return self.fsm.resolve_key(bot, update)

    async def feed_update(self, bot: Any, update: Update, **kwargs: Any) -> Any:
        """Handle one update — what polling does with every event; handy in tests."""
        started = time.monotonic()
        outcome = "failed"
        data: dict[str, Any] = {
            **self.workflow_data,
            **kwargs,
            "bot": bot,
            "dispatcher": self,
            "event_update": update,
            "raw_event": update,
            "event_type": update.type,
        }
        try:
            try:
                response = await self.update.wrap_outer_middleware(
                    self.update.trigger, update, data
                )
            except (SkipHandler, CancelHandler):
                response = UNHANDLED
            outcome = "not handled" if response is UNHANDLED else "handled"
            return response
        finally:
            event_logger.info(
                "Update %s (%s) %s in %.0f ms",
                update.event_id,
                update.type,
                outcome,
                (time.monotonic() - started) * 1000,
            )

    # ── Polling ───────────────────────────────────────────────────

    # Longest pause between polling attempts while the server is unreachable.
    POLLING_BACKOFF_MAX = 5

    # Seconds before the first repeated token check; the next waits twice as long.
    TOKEN_CHECK_PAUSE = 1.0

    # Longest wait for one token check: a server that does not answer does not hold the start.
    TOKEN_CHECK_TIMEOUT = 10.0

    # Seconds of a handler's run between two warnings, while the next update
    # of its conversation waits for it. ``None`` = no warnings.
    SLOW_HANDLER_WARNING: float | None = 60.0

    # Until 3.0, the order of a chat was broken after this many seconds of a
    # handler's run. To be removed in 4.0.
    CHAT_ORDER_TIMEOUT = _NoEffect(
        "has no effect since vkworkspace 3.0: the updates of a conversation are never "
        "handled out of order. A handler that runs long is reported every "
        "Dispatcher.SLOW_HANDLER_WARNING seconds."
    )

    def _backoff(self, errors: int) -> float:
        delay = min(2 ** (errors - 1), self.POLLING_BACKOFF_MAX)
        # Many bots that lost the same server do not all return at once.
        return delay * random.uniform(0.5, 1.0)  # noqa: S311

    async def _polling(
        self,
        bot: Any,
        tasks_concurrency_limit: int | None = None,
        tasks_shutdown_timeout: float | None = 10.0,
        *,
        skip_updates: bool = False,
        data: dict[str, Any] | None = None,
    ) -> None:
        if data is None:
            data = {"dispatcher": self, "bots": (bot,)}
        logger.info("Polling started")
        semaphore = asyncio.Semaphore(tasks_concurrency_limit) if tasks_concurrency_limit else None
        consecutive_errors = 0
        failing_since = 0.0
        try:
            if skip_updates:
                await self._skip_pending(bot)
            while self._running:
                try:
                    updates = await bot.get_events()
                except asyncio.CancelledError:
                    break
                except Exception as e:  # noqa: BLE001 - polling goes on after any failure
                    consecutive_errors += 1
                    if consecutive_errors == 1:
                        failing_since = time.monotonic()
                        self._failing_since[id(bot)] = failing_since
                    delay = self._backoff(consecutive_errors)
                    self._log_polling_error(e, consecutive_errors, failing_since, delay)
                    await asyncio.sleep(delay)
                    continue

                if consecutive_errors:
                    logger.info(
                        "Connection restored after %d retries (%.0fs without events)",
                        consecutive_errors,
                        time.monotonic() - failing_since,
                    )
                    consecutive_errors = 0
                    self._failing_since.pop(id(bot), None)
                for update in updates:
                    if semaphore is not None:
                        # Polling waits while the limit is hit. The permit itself is
                        # taken by the handler when its turn comes: an update queued
                        # behind its own conversation does not take a place from others.
                        await semaphore.acquire()
                        semaphore.release()
                    self._spawn_update(bot, update, semaphore, data)
                    if semaphore is not None:
                        await asyncio.sleep(0)  # let the new task take its permit
        except asyncio.CancelledError:
            pass
        finally:
            self._failing_since.pop(id(bot), None)
            await self._finish_handlers(tasks_shutdown_timeout)

    async def _finish_handlers(self, timeout: float | None) -> None:
        """:meth:`_wait_handler_tasks`, which a repeated stop does not cut short.

        The wait is bounded by *timeout*: then the handlers are cancelled.
        """
        waiting = asyncio.ensure_future(self._wait_handler_tasks(timeout))
        while True:
            try:
                await asyncio.shield(waiting)
            except asyncio.CancelledError:
                if not waiting.done():
                    continue
            return

    async def _skip_pending(self, bot: Any, max_batches: int = 100) -> None:
        """Drop the events that arrived while the bot was down; waits out network errors."""
        skipped = errors = batches = 0
        while self._running and batches < max_batches:
            try:
                events = await bot.get_events(poll_time=0)
            except Exception as e:  # noqa: BLE001 - the server may be down at start
                errors += 1
                delay = self._backoff(errors)
                logger.warning(
                    "Skipping pending updates: %s — retrying in %.1fs", _reason(e), delay
                )
                await asyncio.sleep(delay)
                continue
            if not events:
                break
            batches += 1
            skipped += len(events)
        if skipped:
            logger.info("Skipped %d pending update(s)", skipped)

    async def _process_update(
        self, bot: Any, update: Update, data: dict[str, Any] | None = None
    ) -> None:
        """``feed_update`` that never raises: a failed update is logged and dropped."""
        extra = {k: v for k, v in (data or {}).items() if k not in ("bot", "update")}
        try:
            await self.feed_update(bot, update, **extra)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Update %s was not processed", update.event_id)

    def _spawn_update(
        self,
        bot: Any,
        update: Update,
        semaphore: asyncio.Semaphore | None = None,
        data: dict[str, Any] | None = None,
    ) -> asyncio.Task[None]:
        """Handle *update* in its own task, after the previous update of its conversation."""
        key = self._state_key(bot, update)
        previous = self._tails.get(key) if key is not None else None
        turn = _Turn(update.event_id, previous.number + 1 if previous is not None else 0)
        task = asyncio.create_task(
            self._handle_in_order(previous, turn, key, bot, update, semaphore, data)
        )
        turn.task = task
        self._handler_tasks.add(task)
        task.add_done_callback(self._handler_tasks.discard)
        if key is not None:
            self._tails[key] = turn

            def forget(_done: asyncio.Task[None], key: StorageKey = key) -> None:
                if self._tails.get(key) is turn:
                    del self._tails[key]

            task.add_done_callback(forget)
        return task

    async def _handle_in_order(
        self,
        previous: _Turn | None,
        turn: _Turn,
        key: StorageKey | None,
        bot: Any,
        update: Update,
        semaphore: asyncio.Semaphore | None,
        data: dict[str, Any] | None = None,
    ) -> None:
        try:
            if previous is not None and key is not None:
                await self._wait_for_turn(previous, key)
            async with semaphore if semaphore is not None else contextlib.nullcontext():
                turn.began_at = time.monotonic()
                turn.began.set()
                await self._process_update(bot, update, data)
        finally:
            turn.began.set()

    async def _wait_for_turn(self, previous: _Turn, key: StorageKey) -> None:
        """Wait until the previous update of the conversation is handled, however long.

        While its handler runs, a WARNING is logged every
        :attr:`SLOW_HANDLER_WARNING` seconds of that handler's run. An update
        further back in the queue waits without logging.
        """
        task = previous.task
        if task is None or task.done():
            return
        began = asyncio.ensure_future(previous.began.wait())
        try:
            await asyncio.wait({task, began}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            began.cancel()
        interval = self.SLOW_HANDLER_WARNING
        if not interval or interval <= 0:
            await asyncio.wait({task})
            return
        warned = int((time.monotonic() - previous.began_at) // interval)
        while not task.done():
            due = previous.began_at + (warned + 1) * interval
            await asyncio.wait({task}, timeout=max(0.0, due - time.monotonic()))
            if task.done():
                return
            warned += 1
            tail = self._tails.get(key)
            logger.warning(
                "The handler of update %s (%s) has been running for %.0fs; "
                "%d update(s) are waiting for it",
                previous.event_id,
                _conversation(key),
                time.monotonic() - previous.began_at,
                tail.number - previous.number if tail is not None else 1,
            )
            logger.debug("%s: chat %r, user %r", _conversation(key), key.chat_id, key.user_id)

    async def _wait_handler_tasks(self, timeout: float | None) -> None:
        """Let running handlers finish; cancel the ones still running after *timeout*.

        ``None`` = do not wait and do not cancel.
        """
        tasks = {t for t in self._handler_tasks if t is not asyncio.current_task()}
        if timeout is None or not tasks:
            return
        logger.info("Waiting up to %gs for %d update(s) being handled", timeout, len(tasks))
        _, pending = await asyncio.wait(tasks, timeout=timeout)
        if not pending:
            return
        logger.warning(
            "%d update(s) were still being handled after %gs — cancelled", len(pending), timeout
        )
        for task in pending:
            task.cancel()
        await asyncio.wait(pending)

    @staticmethod
    def _log_polling_error(
        exc: Exception, consecutive_errors: int, failing_since: float, delay: float
    ) -> None:
        reason = _reason(exc)
        msg = "Polling error (%d): %s — retrying in %.1fs"
        logger.warning(msg, consecutive_errors, reason, delay, exc_info=consecutive_errors == 1)
        if consecutive_errors % 10 == 0:
            logger.error(
                "No events for %.0fs: %d polling errors in a row, last: %s",
                time.monotonic() - failing_since,
                consecutive_errors,
                reason,
            )

    async def _check_token(self, bot: Any) -> None:
        """Fail at start when the server rejects the token; a network error does not stop it.

        «Invalid token» is confirmed by repeated answers: the server has been
        seen to give it once for a valid token.
        """
        me = getattr(bot, "me", None)
        if me is None:
            return
        for attempt in range(1, _TOKEN_CHECKS + 1):
            try:
                async with asyncio.timeout(self.TOKEN_CHECK_TIMEOUT):
                    info = await me()
            except TimeoutError:
                logger.warning(
                    "Could not check the bot token within %gs — polling anyway",
                    self.TOKEN_CHECK_TIMEOUT,
                )
                return
            except VKTeamsAPIError as e:
                if "invalid token" not in str(e.message).lower():
                    logger.warning("Could not check the bot token: %s — polling anyway", e)
                    return
                rejection: VKWorkspaceError = e
            except VKTeamsHTTPError as e:
                if e.status_code != 401:
                    logger.warning("Could not check the bot token: %s — polling anyway", e)
                    return
                rejection = e
            except VKWorkspaceError as e:
                logger.warning("Could not check the bot token: %s — polling anyway", e)
                return
            else:
                logger.info("Bot %s (%s) connected", info.nick or info.first_name, info.user_id)
                return
            if attempt == _TOKEN_CHECKS:
                msg = (
                    f"The server rejected the bot token {_TOKEN_CHECKS} times ({rejection}). "
                    "Check the token and api_url of the Bot."
                )
                raise InvalidToken(msg) from rejection
            await asyncio.sleep(attempt * self.TOKEN_CHECK_PAUSE)

    async def _prepare_bot(self, bot: Any) -> None:
        """Before a bot is polled: its token is checked, its 2.x FSM keys are moved."""
        await self._check_token(bot)
        await self._migrate_fsm_keys(bot)

    async def _migrate_fsm_keys(self, bot: Any) -> None:
        """Move FSM states stored under the 2.x bot part of the key (16 characters of the token)."""
        migrate = getattr(self.storage, "migrate_bot_id", None)
        token = getattr(bot, "token", None)
        if migrate is None or not isinstance(token, str):
            return
        moved = await migrate(old=token[:16], new=bot_key(bot))
        if moved:
            logger.info("Moved %d FSM key(s) of the bot to the 3.0 layout", moved)

    async def start_polling(
        self,
        *bots: Any,
        skip_updates: bool = False,
        handle_signals: bool = True,
        close_bot_on_stop: bool = True,
        handle_as_tasks: bool | None = None,
        tasks_concurrency_limit: int | None = None,
        tasks_shutdown_timeout: float | None = 10.0,
        **kwargs: Any,
    ) -> None:
        """Start long-polling for one or more bots.

        Blocks until stopped by SIGINT/SIGTERM or ``dp.stop()``. Checks each
        bot's token first: a token the server rejects is an
        :class:`~vkworkspace.exceptions.InvalidToken`, not a bot that never
        answers. Auto-reconnects on network errors and HTTP errors of the
        server with exponential backoff (up to 1s → 2s → 4s → 5s). Every
        failed attempt is logged.

        Every update is handled in its own task: a slow or stuck handler does
        not delay polling or other conversations. The updates of one
        conversation — a user in a chat, or what ``fsm_strategy`` of the
        dispatcher says — are handled one at a time, in arrival order: the
        next one waits for the previous handler however long it runs, and a
        WARNING is logged every 60 seconds of that handler's run
        (``Dispatcher.SLOW_HANDLER_WARNING``).

        Args:
            *bots: One or more ``Bot`` instances to poll.
            skip_updates: Discard pending updates on startup (default False).
                While the server is unreachable, polling waits for it.
            handle_signals: Register SIGINT/SIGTERM handlers (default True).
                Set ``False`` when running as a background task inside
                another framework (FastAPI, Quart) that manages signals.
            close_bot_on_stop: Close bot sessions on stop (default True).
                Set ``False`` when sharing a ``Bot`` instance with other
                parts of your app (e.g. FastAPI endpoints).
            handle_as_tasks: No longer used: since 3.0 every update is handled
                in its own task. ``True`` warns and changes nothing,
                ``False`` raises ``ValueError``. To be removed in 4.0.
            tasks_concurrency_limit: Most handlers running at once, per bot
                (``None`` = no limit). Polling waits while the limit is hit.
                An update waiting for the previous one of its conversation
                does not count.
            tasks_shutdown_timeout: On stop, seconds to wait for running
                handlers before cancelling them (default 10). ``None`` =
                leave them running.
            **kwargs: Application data for this run, on top of
                ``Dispatcher(**data)``.

        Example::

            bot = Bot(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
            dp = Dispatcher()
            dp.include_router(router)
            await dp.start_polling(bot)

        Embedded in FastAPI::

            asyncio.create_task(
                dp.start_polling(bot, handle_signals=False, close_bot_on_stop=False)
            )

        Raises:
            ValueError: No bot given, a bot passed as ``bot=``, or
                ``handle_as_tasks=False``.
            RuntimeError: Polling is already running.
            InvalidToken: The server rejects a bot's token.
        """
        if not bots:
            msg = "start_polling() needs at least one bot: dp.start_polling(bot)"
            raise ValueError(msg)
        if "bot" in kwargs:
            msg = "Pass the bot as a positional argument: dp.start_polling(bot)"
            raise ValueError(msg)
        if handle_as_tasks is not None:
            _refuse_sequential_handling(handle_as_tasks)
        if self._polling_active:
            msg = "Polling is already running"
            raise RuntimeError(msg)

        self._polling_active = True
        self._polling_owner = asyncio.current_task()
        self._stopped = stopped = asyncio.Event()
        # Application data is read when each update comes: what a startup hook
        # puts into dp[...] reaches the handlers.
        data: dict[str, Any] = {"dispatcher": self, "bots": bots, **kwargs}
        started = False
        self._running = True
        try:
            try:
                for bot in bots:
                    await self._prepare_bot(bot)
                await self.emit_startup(bot=bots[-1], **{**self.workflow_data, **data})
                started = True
                if not self._running:
                    logger.info("Stopped before polling started")
                    return

                if handle_signals:
                    self._handle_signals()
                self._polling_tasks = [
                    asyncio.create_task(
                        self._polling(
                            bot,
                            tasks_concurrency_limit=tasks_concurrency_limit,
                            tasks_shutdown_timeout=tasks_shutdown_timeout,
                            skip_updates=skip_updates,
                            data=data,
                        )
                    )
                    for bot in bots
                ]
                await asyncio.gather(*self._polling_tasks)
            except asyncio.CancelledError:
                logger.info("Polling cancelled")
            finally:
                self._running = False
                self._polling_tasks = []
                try:
                    if started:
                        await self.emit_shutdown(bot=bots[-1], **{**self.workflow_data, **data})
                finally:
                    await self._close(bots, close_bots=close_bot_on_stop)
        finally:
            self._polling_active = False
            self._polling_owner = None
            stopped.set()

    def _handle_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self._stop_signal)

    async def _close(self, bots: tuple[Any, ...], *, close_bots: bool) -> None:
        """After polling: the bots (unless shared) and the FSM storage are closed."""
        if close_bots:
            for bot in bots:
                await bot.close()
        await self.storage.close()

    def run_polling(self, *bots: Any, **kwargs: Any) -> None:
        """``start_polling`` for a script: runs the event loop, Ctrl+C stops it quietly.

        Example::

            if __name__ == "__main__":
                dp.run_polling(Bot(token="TOKEN"))
        """
        with contextlib.suppress(KeyboardInterrupt):
            asyncio.run(self.start_polling(*bots, **kwargs))

    def _stop_signal(self) -> None:
        logger.info("Received stop signal")
        # Remove custom handlers so next Ctrl+C force-kills the process
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.remove_signal_handler(sig)
        self._cancel_polling()

    @property
    def is_running(self) -> bool:
        """Whether the dispatcher is currently polling."""
        return self._running

    @property
    def polling_failing_for(self) -> float:
        """Seconds since polling last got an answer, for a bot whose polling is failing;
        ``0.0`` while every bot gets events. For health checks.
        """
        if not self._failing_since:
            return 0.0
        return time.monotonic() - min(self._failing_since.values())

    async def stop(self) -> None:
        """Stop polling and wait until it has stopped: handlers finished, hooks run,
        bots closed. Called from a handler, it returns at once.
        """
        self._cancel_polling()
        current = asyncio.current_task()
        if current is self._polling_owner:
            return  # a startup or shutdown hook: polling stops after it
        if current in self._handler_tasks or current in self._polling_tasks:
            return
        if self._polling_active and self._stopped is not None:
            await self._stopped.wait()

    def _cancel_polling(self) -> None:
        """Stop the polling loops once; a repeated stop leaves the shutdown under way."""
        self._running = False
        for task in self._polling_tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
