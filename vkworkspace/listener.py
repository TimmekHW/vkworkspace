"""Redis Stream listener for VK Teams bots.

Consume tasks from Redis Streams — reliable message queue with
acknowledgment, consumer groups, and dead letter handling.
Requires ``redis[hiredis]`` (same as FSM).

Usage::

    from vkworkspace.listener import RedisListener

    listener = RedisListener(
        token="TOKEN",
        api_url="https://myteam.mail.ru/bot/v1",
        redis_url="redis://localhost:6379",
    )

    @listener.handler("bot:tasks")
    async def on_task(bot, data):
        await bot.send_text(data["chat_id"], data["text"])
        # XACK sent automatically on success
        # on failure — message stays in pending, retried later

    listener.run()

    # PHP side:
    # $redis->xAdd("bot:tasks", "*", ["chat_id" => "user@corp.ru", "text" => "Hello!"]);

With Pydantic validation::

    from pydantic import BaseModel

    class TaskPayload(BaseModel):
        chat_id: str
        text: str

    @listener.handler("bot:tasks", model=TaskPayload)
    async def on_task(bot, data: TaskPayload):
        await bot.send_text(data.chat_id, data.text)

Lifecycle hooks::

    @listener.on_startup
    async def setup():
        logger.info("Listener starting...")

    @listener.on_shutdown
    async def cleanup():
        logger.info("Listener stopped")

With VK Teams event handlers (polling + Redis in one process)::

    from vkworkspace import Router
    from vkworkspace.filters import Command

    router = Router()

    @router.message(Command("status"))
    async def cmd_status(message):
        await message.answer("Listener is running!")

    listener.include_router(router)
    listener.run()  # Redis streams + VK Teams polling

Multiple streams::

    @listener.handler("bot:tasks")
    async def on_task(bot, data):
        await bot.send_text(data["chat_id"], data["text"])

    @listener.handler("bot:alerts")
    async def on_alert(bot, data):
        kb = InlineKeyboardBuilder()
        kb.button(text="ACK", callback_data="ack")
        await bot.send_text(data["chat_id"], data["text"],
                            inline_keyboard_markup=kb.as_markup())
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import signal
import socket
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import ValidationError

from vkworkspace._privacy import validation_summary
from vkworkspace.client.bot import Bot
from vkworkspace.dispatcher.event.handler import HookObject

logger = logging.getLogger(__name__)

ListenerHandler = Callable[..., Awaitable[Any]]

_DEFAULT_GROUP = "vkworkspace-workers"


def _default_consumer() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


class _Invalid(Exception):
    """The message does not fit the handler's model: a retry cannot help.

    ``str()`` is the full reason, for the dead letter; :attr:`summary` names
    the fields and the problems without their values, for the log.
    """

    def __init__(self, reason: str, summary: str) -> None:
        super().__init__(reason)
        self.summary = summary


def _summary(exc: Exception) -> str:
    """Why a message did not fit its model, without the values of its fields."""
    if isinstance(exc, ValidationError):
        return validation_summary(exc.errors())
    return type(exc).__name__


class RedisListener:
    """Consume Redis Streams and process messages with the Bot API.

    Uses Redis Streams with consumer groups for reliable delivery:

    - **XREADGROUP** — read new messages from a stream
    - **XACK** — acknowledge after successful processing
    - **Pending retry** — re-process messages that failed or timed out
    - **Dead letter** — move permanently failed messages to a separate stream

    Features:
        - Graceful shutdown on SIGINT/SIGTERM
        - ``on_startup`` / ``on_shutdown`` lifecycle hooks
        - Optional Pydantic model validation for incoming data
        - ``include_router()`` for VK Teams polling alongside Redis

    Args:
        redis_url: Redis connection URL (e.g. ``"redis://localhost:6379"``).
            Can also pass an existing ``redis.asyncio.Redis`` instance.
        token: Bot token. Not needed if ``bot`` is provided.
        api_url: VK Teams API URL. Not needed if ``bot`` is provided.
        bot: Existing :class:`Bot` instance. If provided, ``token``
            and ``api_url`` are ignored.
        group: Consumer group name (default ``"vkworkspace-workers"``).
        consumer: Consumer name within the group (default
            ``"<hostname>-<pid>"``, distinct for every process).
        max_retries: Attempts at a message, the first one included, before
            it goes to the dead letter stream ``<stream>:dead`` (default ``3``).
            A message that does not fit the handler's model goes there at once.
        retry_after: Seconds a message may stay unacknowledged — by this
            listener or a dead one of the group — before it is tried again
            (default ``30``).
        block_ms: XREADGROUP block timeout in milliseconds (default ``5000``).
        **bot_kwargs: Extra arguments for :class:`Bot`
            (``proxy``, ``rate_limit``, etc.).
    """

    def __init__(
        self,
        redis_url: str | Any,
        token: str | None = None,
        api_url: str | None = None,
        bot: Bot | None = None,
        group: str = _DEFAULT_GROUP,
        consumer: str | None = None,
        max_retries: int = 3,
        retry_after: float = 30.0,
        block_ms: int = 5000,
        **bot_kwargs: Any,
    ) -> None:
        if bot is not None:
            self.bot = bot
        elif token is not None and api_url is not None:
            self.bot = Bot(token=token, api_url=api_url, **bot_kwargs)
        else:
            msg = "Either 'bot' or both 'token' and 'api_url' are required"
            raise TypeError(msg)

        self._redis_url = redis_url
        self._redis: Any | None = None
        self.group = group
        self.consumer = consumer or _default_consumer()
        self.max_retries = max_retries
        self.retry_after = retry_after
        self.block_ms = block_ms
        self._running = False
        self._stopping = asyncio.Event()
        self._handlers: dict[str, tuple[ListenerHandler, type | None]] = {}
        self._on_startup: list[Callable[..., Any]] = []
        self._on_shutdown: list[Callable[..., Any]] = []
        self._dispatcher: Any | None = None

    # ── handler decorator ─────────────────────────────────────────────

    def handler(
        self,
        stream: str,
        model: type | None = None,
    ) -> Callable[[ListenerHandler], ListenerHandler]:
        """Register a handler for a Redis Stream.

        The handler receives ``(bot, data)`` where ``data`` is the stream
        message fields as a dict (or a model instance if ``model`` is set).
        If the handler completes without error, the message is acknowledged
        (XACK). If it raises, the message stays in pending and will be retried.

        Args:
            stream: Redis Stream name (e.g. ``"bot:tasks"``).
            model: Optional Pydantic model (or any class) for data validation.
                When set, raw dict is passed to ``model(**data)`` before
                calling the handler.

        Example::

            @listener.handler("bot:tasks")
            async def on_task(bot, data):
                await bot.send_text(data["chat_id"], data["text"])

        With validation::

            @listener.handler("bot:tasks", model=TaskPayload)
            async def on_task(bot, data: TaskPayload):
                await bot.send_text(data.chat_id, data.text)
        """

        def decorator(func: ListenerHandler) -> ListenerHandler:
            self._handlers[stream] = (func, model)
            return func

        return decorator

    # ── lifecycle hooks ────────────────────────────────────────────────

    def on_startup(
        self,
        callback: Callable[..., Any] | None = None,
    ) -> Any:
        """Register a startup hook. Runs before streams are consumed.

        Can be used as a decorator or called directly::

            @listener.on_startup
            async def setup():
                logger.info("Listener starting...")

            # or
            listener.on_startup(my_setup_function)
        """
        if callback:
            self._on_startup.append(callback)
            return callback

        def decorator(cb: Callable[..., Any]) -> Callable[..., Any]:
            self._on_startup.append(cb)
            return cb

        return decorator

    def on_shutdown(
        self,
        callback: Callable[..., Any] | None = None,
    ) -> Any:
        """Register a shutdown hook. Runs after streams stop.

        Example::

            @listener.on_shutdown
            async def cleanup():
                await db.close()
        """
        if callback:
            self._on_shutdown.append(callback)
            return callback

        def decorator(cb: Callable[..., Any]) -> Callable[..., Any]:
            self._on_shutdown.append(cb)
            return cb

        return decorator

    def _hook_data(self) -> dict[str, Any]:
        data: dict[str, Any] = {"bot": self.bot, "bots": (self.bot,), "listener": self}
        if self._dispatcher is not None:
            data = {**self._dispatcher.workflow_data, **data, "dispatcher": self._dispatcher}
        return data

    async def _emit_startup(self) -> None:
        data = self._hook_data()
        for cb in self._on_startup:
            await HookObject(cb).call(**data)
        if self._dispatcher:
            await self._dispatcher.emit_startup(**data)

    async def _emit_shutdown(self) -> None:
        data = self._hook_data()
        for cb in self._on_shutdown:
            await HookObject(cb).call(**data)
        if self._dispatcher:
            await self._dispatcher.emit_shutdown(**data)

    # ── VK Teams event handling ────────────────────────────────────────

    def include_router(self, router: Any, storage: Any | None = None) -> None:
        """Add VK Teams event handlers (enables polling alongside Redis).

        When at least one router is included, :meth:`start` runs both
        Redis stream consumers and ``Dispatcher`` polling concurrently.

        Args:
            router: A :class:`Router` with message/callback handlers.
            storage: FSM storage (default ``MemoryStorage()``).

        Example::

            router = Router()

            @router.message(Command("start"))
            async def start(message):
                await message.answer("Hello!")

            listener.include_router(router)
        """
        if self._dispatcher is None:
            from vkworkspace.dispatcher.dispatcher import Dispatcher
            from vkworkspace.fsm.storage.memory import MemoryStorage

            self._dispatcher = Dispatcher(storage=storage or MemoryStorage())
        self._dispatcher.include_router(router)

    # ── FSM access ─────────────────────────────────────────────────────

    def get_state(self, chat_id: str, user_id: str | None = None) -> Any:
        """Get :class:`FSMContext` for use in stream handlers.

        Bridges Redis stream handlers and bot event handlers — stream
        handler can set FSM state/data that callback/message handlers
        will read.

        Requires :meth:`include_router` to be called first (creates storage).

        Args:
            chat_id: Target chat ID.
            user_id: User ID (defaults to ``chat_id`` for DMs).

        Returns:
            :class:`FSMContext` instance.
        """
        if self._dispatcher is None:
            msg = "No router included. Call include_router() first."
            raise RuntimeError(msg)

        return self._dispatcher.fsm_context(self.bot, chat_id, user_id)

    # ── properties ─────────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        """Whether the listener is currently running.

        Useful for health checks::

            if listener.is_running:
                return {"status": "ok"}
        """
        return self._running

    # ── Redis connection ──────────────────────────────────────────────

    async def _get_redis(self) -> Any:
        if self._redis is not None:
            return self._redis

        if not isinstance(self._redis_url, str):
            self._redis = self._redis_url
            return self._redis

        from redis.asyncio import Redis

        self._redis = Redis.from_url(self._redis_url, decode_responses=True)
        return self._redis

    async def _ensure_group(self, redis: Any, stream: str) -> None:
        """Create consumer group if it doesn't exist."""
        try:
            await redis.xgroup_create(stream, self.group, id="0", mkstream=True)
            logger.info("Created consumer group '%s' on stream '%s'", self.group, stream)
        except Exception as exc:
            # BUSYGROUP = group already exists, that's fine
            if "BUSYGROUP" in str(exc):
                pass
            else:
                raise

    # ── process single message ────────────────────────────────────────

    async def _process_message(
        self,
        redis: Any,
        stream: str,
        msg_id: str,
        fields: dict[str, Any],
        func: ListenerHandler,
        model: type | None = None,
    ) -> None:
        """Run handler, XACK on success, leave pending on failure."""
        # Parse JSON values if they look like JSON
        data: dict[str, Any] = {}
        for k, v in fields.items():
            if isinstance(v, str) and v.startswith(("{", "[")):
                try:
                    data[k] = json.loads(v)
                except json.JSONDecodeError:
                    data[k] = v
            else:
                data[k] = v

        keepalive = asyncio.create_task(self._keep_claimed(redis, stream, msg_id))
        try:
            try:
                validated: Any = model(**data) if model is not None else data
            except (TypeError, ValueError) as exc:
                raise _Invalid(str(exc), _summary(exc)) from exc
            await func(self.bot, validated)
            await redis.xack(stream, self.group, msg_id)
            logger.debug("ACK %s:%s", stream, msg_id)
        except _Invalid as exc:
            logger.warning("%s:%s does not fit the model: %s", stream, msg_id, exc.summary)
            await self._dead_letter(redis, stream, msg_id, 1, reason=str(exc))
        except Exception:
            logger.exception("Handler failed for %s:%s — will retry", stream, msg_id)
        finally:
            keepalive.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await keepalive

    async def _keep_claimed(self, redis: Any, stream: str, msg_id: str) -> None:
        """While a message is handled, claim it again now and then (``XCLAIM … JUSTID``).

        That resets its idle time without counting a delivery, so a pending loop —
        of this listener or another one — takes over only a message whose
        consumer is gone, never one that is being handled slowly.
        """
        pause = max(self.retry_after / 3, 0.01)
        while True:
            await asyncio.sleep(pause)
            try:
                await redis.xclaim(
                    stream,
                    self.group,
                    self.consumer,
                    min_idle_time=0,
                    message_ids=[msg_id],
                    justid=True,
                )
            except Exception as exc:  # noqa: BLE001 - the next pause tries again
                logger.debug("Could not keep %s:%s claimed: %s", stream, msg_id, exc)

    async def _dead_letter(
        self, redis: Any, stream: str, msg_id: str, delivery_count: int, reason: str = ""
    ) -> None:
        """Copy the message to ``<stream>:dead`` and acknowledge it."""
        dead_letter = f"{stream}:dead"
        msgs = await redis.xrange(stream, min=msg_id, max=msg_id)
        if msgs:
            _, fields = msgs[0]
            fields = dict(fields)
            fields["_original_stream"] = stream
            fields["_original_id"] = msg_id
            fields["_delivery_count"] = str(delivery_count)
            if reason:
                fields["_reason"] = reason[:500]
            await redis.xadd(dead_letter, fields)
            logger.warning(
                "Dead letter: %s:%s → %s (after %d attempt(s))",
                stream,
                msg_id,
                dead_letter,
                delivery_count,
            )
        await redis.xack(stream, self.group, msg_id)

    # ── main read loop ────────────────────────────────────────────────

    async def _read_loop(
        self,
        stream: str,
        func: ListenerHandler,
        model: type | None,
    ) -> None:
        """XREADGROUP loop — read new messages from stream."""
        redis = await self._get_redis()
        await self._ensure_group(redis, stream)

        logger.info(
            "Listening on stream '%s' (group=%s, consumer=%s)",
            stream,
            self.group,
            self.consumer,
        )

        while self._running:
            try:
                results = await redis.xreadgroup(
                    self.group,
                    self.consumer,
                    {stream: ">"},
                    count=10,
                    block=self.block_ms,
                )
                if not results:
                    await asyncio.sleep(0)  # a client that does not block must not starve the loop
                    continue

                for _stream_name, messages in results:
                    for msg_id, fields in messages:
                        await self._process_message(
                            redis,
                            stream,
                            msg_id,
                            fields,
                            func,
                            model,
                        )

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Stream read error on '%s'", stream)
                await asyncio.sleep(1)

    # ── pending retry loop ────────────────────────────────────────────

    async def _pending_loop(
        self,
        stream: str,
        func: ListenerHandler,
        model: type | None,
    ) -> None:
        """Retry unacked messages of every consumer of the group, or move them to dead letter."""
        redis = await self._get_redis()

        while self._running:
            try:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._stopping.wait(), self.retry_after)
                if not self._running:
                    break

                # Pending messages of the whole group: a dead consumer's ones too
                pending = await redis.xpending_range(
                    stream,
                    self.group,
                    min="-",
                    max="+",
                    count=100,
                )

                if not pending:
                    continue

                for entry in pending:
                    msg_id = entry["message_id"]
                    delivery_count = entry["times_delivered"]
                    idle_ms = entry["time_since_delivered"]

                    # Skip if not idle long enough
                    if idle_ms < self.retry_after * 1000:
                        continue

                    if delivery_count >= self.max_retries:
                        await self._dead_letter(redis, stream, msg_id, delivery_count)
                        continue

                    # Retry: claim and re-process
                    claimed = await redis.xclaim(
                        stream,
                        self.group,
                        self.consumer,
                        min_idle_time=int(self.retry_after * 1000),
                        message_ids=[msg_id],
                    )

                    for claimed_id, fields in claimed:
                        if fields:
                            logger.info(
                                "Retrying %s:%s (attempt %d/%d)",
                                stream,
                                claimed_id,
                                delivery_count + 1,
                                self.max_retries,
                            )
                            await self._process_message(
                                redis,
                                stream,
                                claimed_id,
                                fields,
                                func,
                                model,
                            )

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Pending check error on '%s'", stream)
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._stopping.wait(), self.retry_after)

    # ── start / stop / run ────────────────────────────────────────────

    async def start(self) -> None:
        """Start all stream listeners (async).

        For each registered stream, starts two tasks:

        - **read loop** — XREADGROUP for new messages
        - **pending loop** — retry unacked messages, dead letter

        If routers were added via :meth:`include_router`, also starts
        VK Teams long-polling in the same event loop.

        Registers SIGINT/SIGTERM handlers for graceful shutdown.

        Use inside an existing event loop::

            asyncio.create_task(listener.start())
        """
        if not self._handlers:
            msg = "No handlers registered. Use @listener.handler() to add at least one."
            raise RuntimeError(msg)

        if self._dispatcher is not None:
            await self._dispatcher._prepare_bot(self.bot)  # token check, 2.x FSM keys
        self._running = True
        self._stopping = asyncio.Event()

        tasks: list[asyncio.Task[None]] = []
        polling: asyncio.Task[None] | None = None
        try:
            await self._emit_startup()
            self._handle_signals()
            tasks, polling = self._start_loops()
            logger.info(
                "RedisListener started: %s",
                ", ".join(self._handlers.keys()),
            )

            stopping = asyncio.create_task(self._stopping.wait())
            await asyncio.wait({*tasks, stopping}, return_when=asyncio.FIRST_COMPLETED)
            stopping.cancel()
            self._running = False  # a stop, or a loop that failed: everything stops
            self._stopping.set()
            if polling is not None:
                polling.cancel()  # a long-poll in flight; running handlers are awaited
            # Stream loops end after the message in hand and their read (block_ms).
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, Exception):
                    raise result
        except asyncio.CancelledError:
            logger.info("Listener cancelled")
        finally:
            self._running = False
            for t in tasks:
                if not t.done():
                    t.cancel()
            try:
                await self._emit_shutdown()
            finally:
                await self.bot.close()
                if self._dispatcher is not None:
                    await self._dispatcher.storage.close()

    def _handle_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self._stop_signal)

    def _start_loops(self) -> tuple[list[asyncio.Task[None]], asyncio.Task[None] | None]:
        """A read loop and a pending loop per stream, and polling when a router is included."""
        tasks: list[asyncio.Task[None]] = []
        for stream, (func, model) in self._handlers.items():
            tasks.append(asyncio.create_task(self._read_loop(stream, func, model)))
            tasks.append(asyncio.create_task(self._pending_loop(stream, func, model)))
        polling: asyncio.Task[None] | None = None
        if self._dispatcher:
            self._dispatcher._running = True
            # Application data is read live by the dispatcher for every update.
            data = {"bots": (self.bot,), "listener": self, "dispatcher": self._dispatcher}
            polling = asyncio.create_task(self._dispatcher._polling(self.bot, data=data))
            tasks.append(polling)
            logger.info("Polling enabled — bot handlers will receive VK Teams events")
        return tasks, polling

    def stop(self) -> None:
        """Stop the listener gracefully.

        A message being handled is finished; the stream loops end within
        ``block_ms``, polling at once (its running handlers are awaited).
        """
        self._running = False
        self._stopping.set()
        if self._dispatcher:
            self._dispatcher._running = False

    def _stop_signal(self) -> None:
        logger.info("Received stop signal")
        # Remove custom handlers so next Ctrl+C force-kills the process
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.remove_signal_handler(sig)
        self.stop()

    def run(self) -> None:
        """Start the listener (blocking).

        Convenience wrapper around ``asyncio.run(listener.start())``.
        """
        asyncio.run(self.start())
