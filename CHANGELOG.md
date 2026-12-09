# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [3.1.1] - 2026-12-09

### Fixed

- **A mention in the caption of a file was not a mention.** VK Teams sends no mention part for it — only the caption's own `format` — so `message.mentions`, `mentioned_user_ids`, `F.mentions` and `MentionFilter` did not see it, and a bot called in a caption stayed silent. They now read the mentions of the text and of file captions too, by their `format` spans (or by `@[id]` where there is no `format`); such a mention has an id and no name. `FilePayload.format` keeps the formatting of the caption. `text` is still `None` for a file with a caption.
- **`message.caption` of several files was `None`.** VK Teams puts their URLs, one per line, and then the caption into `text`; `caption` now gives what follows the URLs, and `content` gives the caption rather than the URLs (`None` for files without a caption). `text` stays as the server sent it.

## [3.1.0] - 2026-12-08

### Added

- **`query.answer(..., wait=False)`** and **`CallbackAnswerMiddleware(wait=False)`** — the answer to a button press goes in the background: neither the handler nor the next updates of its conversation wait for the server. For a server that answers `answerCallbackQuery` slowly or never. An answer still on its way is cancelled when the bot closes.
- **`Bot.create_task(coro)`** — a background task for as long as the bot is open: `Bot.close()` cancels what still runs before it closes the HTTP clients, and an error the task ends with is logged.

### Security

- **The library no longer logs personal data above DEBUG.** At WARNING and ERROR it logged the ids of people (a handler running long, a chat action that failed, FSM data that JSON cannot hold), the text of a message after «Format error», the parameters of a request after a persisting server error, a raw event it could not read, the data of a button that did not fit its factory and the values of a Redis message that did not fit its model. Now a group chat is named by its id (`…@chat.agent`) and a private chat or a person by a pseudonym (`#1a2b3c4d`, the same for one id within a process only); texts, parameters, raw events and values are logged at DEBUG.

## [3.0.0] - 2026-12-08

**The library takes on the routing, the order and the failures, the way aiogram does.** Middlewares, filters, error handlers, application data, hooks, FSM states, scenes, class-based handlers and translations work as in aiogram 3; the updates of a conversation are handled in order by the library itself, however long a handler runs; a failure the bot cannot see — a filter that matches everything, a button that reaches no handler, an error handler that never runs — is an error or a log line now.

Why: a comparison with aiogram 3.34 found what a vkworkspace bot had to write by hand, and fourteen ways it broke without an error. In 2.x a handler that ran longer than 60 seconds stopped holding back its chat, and `handle_as_tasks=False`, offered by the 2.0 notes, stopped the whole bot while one handler ran.

### Upgrading from 2.x

**1. You register middlewares with `router.<event>.middleware(...)`** — such a middleware now runs around the handler whose filters passed, as in aiogram, and sees it in `data["handler"]` with its flags. In 2.x it ran before the filters, for every event that reached the router. A middleware that must see every event — log context, access control, diagnostics — goes to `outer_middleware`, which now works (2.x accepted it and never ran it); one for every event type goes to `dp.update.outer_middleware` once:

```python
dp.update.outer_middleware(LogContext())                # every update, before anything else
router.message.outer_middleware(AdminOnly(admins))     # every message of this router
router.message.middleware(Throttle())                  # around the handler that matched
```

**2. Your bot works in group chats, and its handlers change state the chat shares** — one ticket or one incident per chat. Members of a group chat are now handled at the same time, each in a conversation of their own; in 2.x a chat was handled one update at a time. To keep that, `dp = Dispatcher(fsm_strategy="chat")`. The FSM state follows the same key: with `"chat"` all members of a chat share one state. Private chats are not affected.

**3. You have error handlers** — they get an `ErrorEvent`: `event.exception`, `event.update` (the raw event) and `event.event` (the typed `Message`, `CallbackQuery`, …, or `None` when the update could not be parsed), plus the data of the update: `event_chat`, `event_from_user`, `state`, application data. A 2.x handler whose first parameter is the exception — annotated as an exception, or named `error`, `exc`, `e` — still gets the exception, it and its filters, with a `DeprecationWarning`, until 4.0. `ExceptionTypeFilter` and `ExceptionMessageFilter` route errors by type and text. The 2.x README form `on_error(event, error)` never worked.

```python
@router.error(ExceptionTypeFilter(VKTeamsNetworkError))
async def on_network(event: ErrorEvent): ...

@router.error()
async def on_error(event: ErrorEvent):
    if isinstance(event.event, Message):
        await event.event.answer("Something went wrong")
```

Errors of the FSM storage and of parsing an event now reach the error handlers too. An error an error handler dealt with is no longer logged as an ERROR with a traceback.

**4. You write filters** —
- a filter function gets only the data it names: `lambda m: m.text == "hi"` used to fail with `TypeError` on every event;
- `None` and other false results mean no match; in 2.x `None` matched;
- a filter that is neither callable nor a magic filter is a `TypeError` at registration; `"start"` used to match every message;
- a state is a filter of that state, a group class of any state in it: `@router.message(Form.name)` used to match every message in any state;
- `&`, `|` and `~` keep the values a filter passes on (`command`, `regexp_match`), and mix with `F` on the right: `Command("ban") & F.text`; `and_f`, `or_f` and `invert_f` combine anything;
- `F.text.as_("text")` passes the value to the handler, and an error inside a magic filter — a wrong comparison — reaches the error handlers instead of never matching.

**5. A handler of yours may run for minutes or hang** — the next updates of its conversation now wait for it, however long it runs; in 2.x they went ahead after 60 seconds. While they wait, a WARNING every 60 seconds names the conversation, the update being handled and how many wait for it. Give an outside call that may hang a deadline: `async with asyncio.timeout(120):`. Setting `Dispatcher.CHAT_ORDER_TIMEOUT` has no effect and warns.

**6. You pass `handle_as_tasks` to `start_polling`** — remove it. `True` changes nothing and warns; `False` raises `ValueError` before polling starts.

**7. You pass `fsm_strategy`** — it now works: until 3.0 it was ignored, and every bot used `"user_in_chat"`. A value other than `"user_in_chat"`, `"chat"` and `"global_user"` raises `ValueError` — `"user"` too, which the docstring used to name.

**8. You keep FSM states in Redis, or across restarts** —
- the bot part of a key is the bot's user id, not 16 characters of its token. `start_polling` — and `BotServer` / `RedisListener` with a router — moves the keys of 2.x once, by itself, and logs how many;
- states of a nested group are named with the path, `"Order.Delivery:address"`, so that two flows with a `Confirm` subgroup no longer share states; a conversation stored in such a state under its 2.x name `"Delivery:address"` starts over;
- `State("name")` keeps its name; 2.x replaced it with the attribute name. A state outside any group is stored as `"@:name"` (2.x: `":name"`);
- with `session_timeout`, the time of the last update is kept in the storage (destiny `"session"`), so a session expires across restarts too; `expired_state` in the data of the next update names the state that expired;
- `MemoryStorage.close()` no longer clears the data, and the dispatcher closes the storage at shutdown.

**9. You call `query.answer()`** — it returns `True` or `False` and no longer raises: a server that answers every `answerCallbackQuery` with «Server error» left a handler that answered first without its work done. The failure is logged, a WARNING the first time. `CallbackAnswerMiddleware` answers every press for you.

**10. You build keyboards** — `InlineKeyboardBuilder` lays buttons out as aiogram does: `button()` fills a row up to 8 buttons (2.x put each on its own row), `adjust()` without sizes makes rows of 8 (2.x: of 1), `adjust(1, 2)` repeats the last size (`repeat=True` cycles, as 2.x always did), and rows keep the order of the calls. A row holds 1 to 8 buttons: `adjust(9)` is a `ValueError`, and `row()` splits longer rows. A keyboard the server cannot take — a dict, a list of something else — is a `TypeError`; 2.x dropped it and sent the message without buttons. The same for an unknown `format_`; a `FormatBuilder` is now taken as it is.

**11. Your token comes from a file or a variable** — an empty token, or one with a space or a newline, is an `InvalidToken` in `Bot()`. `start_polling` asks the server who the bot is first: a token it rejects three times in a row is an `InvalidToken`, not a bot that polls forever and never answers. Request middlewares no longer see the token in `params`; it is added when the request is sent.

**12. You run `BotServer` or `RedisListener`** —
- `BotServer` listens on `127.0.0.1` by default; on another address it refuses to start without `api_key` (`allow_unauthenticated=True` where the network itself keeps strangers out);
- `/health` answers 503 once polling has been failing for 60 seconds;
- `RedisListener` names its consumer `<hostname>-<pid>` and takes over messages a dead consumer of the group left unacknowledged. A message being handled is kept claimed (`XCLAIM … JUSTID`), so neither this listener nor another one runs it again while it is handled;
- with a router included, both check the token at start like `start_polling`, and close the FSM storage at shutdown;
- `max_retries` counts every attempt, the first one included (2.x made one more);
- a message that does not fit the handler's model goes to the dead letter stream at once.

**13. You pass callback data with `None`, an enum, a `bool` or a `UUID`** — they pack as an empty value, the enum's value, `1`/`0` and the hex. Buttons sent by 2.x still parse; `None` and plain enums used to make buttons that reached no handler. A value with the separator in it is a `ValueError` at pack time.

**14. Smaller changes** — `CancelHandler` raised in a handler drops the update, as in aiogram; in 2.x the sub-routers still got it. `dp.stop()` waits until polling has stopped; `start_polling()` without a bot is a `ValueError`, a second run at the same time a `RuntimeError`; `Dispatcher(storge=...)` (a misspelled parameter) and `Dispatcher(bot)` are a `TypeError`; `Command`, `RegexpFilter` and `URLFilter` read the caption of a file too; `split_text` counts length as the server does (an emoji is two).

**15. You write filters or startup/shutdown hooks as a plain `def`** — they now run in a worker thread, as in aiogram and as a plain `def` handler does: blocking code in them no longer stops the bot. In 2.x they ran on the event loop. Code that needs the loop — `asyncio.get_running_loop()`, `asyncio.create_task()` — belongs in an `async def`. Magic filters (`F...`) stay on the loop; one that calls blocking code goes to a thread with `blocking(F.func(load))`.

**16. You use `StateFilter("*")`** — it matches every conversation, in no state too, as in aiogram (`any_state` is the same filter); in 2.x it matched only a conversation in some state. For that: `~StateFilter(None)`.

### Added

- **Application data** — `Dispatcher(db=pool)`, `dp["db"] = pool`, `start_polling(bot, db=pool)`: passed by name to handlers, filters, middlewares and startup/shutdown hooks. Hooks also get `bot`, `bots`, `dispatcher` and `router`.
- **Data of every update**: `event_update`, `event_chat`, `event_from_user`, `event_router`, `handler`, `raw_state`, `fsm_storage`, `dispatcher`, `bots`; typed as `MiddlewareData`.
- **`dp.update.outer_middleware`**, **`router.<event>.filter(...)`** for every handler of a router and its sub-routers, **handler flags** (`flags={...}`, `@flags.<name>(...)`, `get_flag(data, name)`).
- **`ErrorEvent`**, **`ExceptionTypeFilter`**, **`ExceptionMessageFilter`**, **`MagicData`**, **`and_f`**, **`or_f`**, **`invert_f`**, `Command(magic=...)`, `CommandObject.regexp_match`.
- **States as in aiogram**: states and groups as filters, nested groups with full names, `StateFilter(*states)` with groups, `default_state`, `StatesGroup.get_root()`, `in` for nested states and groups.
- **`FSMContext.get_value()`**, `update_data({...})`, `storage` and `key`; **`dp.fsm_context(bot, chat_id, user_id)`** — the state handlers see, for admin commands and schedules.
- **`RedisStorage.from_url()`**, `json_dumps` / `json_loads`, values such as `datetime`, `Decimal` and `UUID` stored as JSON; `MemoryStorage` warns once about data Redis would refuse.
- **`CallbackAnswerMiddleware`** and `CallbackAnswer` — every press answered, text and timing per handler.
- **`dp.run_polling(bot)`**, **`Bot.id`** (from the token), **`await bot.me()`** (asked once), `Dispatcher.polling_failing_for`.
- `ChatActionSender(initial_sleep=...)`, `message.typing(initial_sleep=...)`, `typing_action(initial_sleep=...)`: a handler that answers sooner shows no indicator.
- `InlineKeyboardBuilder.add()`, `attach()`, `from_markup()`, `export()`, `buttons`; a `CallbackDataFactory` object as `callback_data`.
- `BotServer(dispatcher=..., max_body=..., read_timeout=..., max_connections=...)`.
- One INFO line per update on the logger `vkworkspace.event`: its id, type, whether it was handled, how long it took.
- **Scenes**, ported from aiogram (`vkworkspace.fsm.scene`): `Scene` with `on.<event>(...)` handlers, `on.<event>.enter()` / `.leave()` / `.exit()` / `.back()` actions and `After.goto()` / `.back()` / `.exit()`; `SceneRegistry(dp).add(...)`; `scenes: ScenesManager` and `self.wizard` (`goto`, `back`, `exit`, `retake`, the data of the state). The history for `back()` is kept in the storage under the destiny `"scenes_history"` and cleared with an expired session.
- **Class-based handlers**, as in aiogram (`vkworkspace.handlers`): `MessageHandler`, `MessageHandlerCommandMixin`, `CallbackQueryHandler`, `ErrorHandler`, `BaseHandler` — `self.event`, `self.data`, `self.bot`, `self.update`.
- **`ChatActionMiddleware`**: «typing…» while every message handler runs; the flag `chat_action` sets the action (`"looking"`, `{"interval": 2, "initial_sleep": 1}`), `False` turns it off for a handler.
- **Translations**, ported from aiogram (`vkworkspace.utils.i18n`, `pip install "vkworkspace[i18n]"` for Babel): `I18n`, `gettext` / `lazy_gettext`, `I18nMiddleware`, `ConstI18nMiddleware`, `FSMI18nMiddleware`. VK Teams does not send the language of a user, so there is no `SimpleI18nMiddleware`: the locale a user chose is kept under the destiny `"locale"`, where `state.clear()` and an expired session do not reset it.
- **Layout helpers** of aiogram in `vkworkspace.utils.text`: `as_line`, `as_list`, `as_marked_list`, `as_numbered_list`, `as_section`, `as_marked_section`, `as_numbered_section`, `as_key_value`.
- **`blocking()`** — a magic filter that calls blocking code, or any sync filter or handler, runs in a worker thread; **`skip()`** raises `SkipHandler`; **`any_state`**; `SceneException`, `MemoryStorageRecord`.

### Changed

- **The updates of one conversation are never handled out of order.** A conversation is the key of the FSM state, built by `fsm_strategy`: `"user_in_chat"` (default), `"chat"` or `"global_user"`. An update without an author — members joined or left, chat info changed — belongs to its chat. `Dispatcher.SLOW_HANDLER_WARNING` (60; `None` = never) — how often a waiting update reports the handler it waits for.
- **A plain `def` handler runs in a worker thread** (`asyncio.to_thread`): blocking code in it — `requests`, files, computation — does not stop the bot. A coroutine it returns is awaited.
- The Dispatcher installs `ErrorsMiddleware`, `UserContextMiddleware` and `FSMContextMiddleware` (`dp.fsm`) as the outer middlewares of `dp.update`, as aiogram does; they are exported from `vkworkspace.dispatcher.middlewares`.
- With `"user_in_chat"`, a `changed_chat_info` handler gets the FSM state of the user who changed the chat info, not a state of the whole chat.
- `include_router()` returns the router, and refuses a loop or a `Dispatcher`; `include_routers()` needs at least one router.
- `SkipHandler` raised in an outer middleware skips the update, raised in a handler or an inner middleware it moves on to the next handler, as in aiogram; `CancelHandler` drops the update; neither is logged as an error.
- `ChatActionSender.typing(chat_id, bot)` and `.looking(chat_id, bot)` take the arguments in the order of aiogram, and `initial_sleep`; the 2.x order `(bot, chat_id)` works with a `DeprecationWarning` until 4.0. `ChatActionSender.running`.
- `@router.<event>()` and `register()` keep the type of the function they decorate; `@observer.middleware()` works as a decorator too.
- A partial download no longer replaces or truncates the file at the destination.

### Fixed

- `RedisListener.stop()` and SIGTERM took up to a minute: a long-poll in flight and the pause before retries were waited out.
- `RedisListener` ran a message again while it was still being handled, once handling took longer than `retry_after` (30 s).
- `MemoryStorage` kept a record of every conversation it was ever asked about.
- `RedisStorage()` and `RedisStorage(url=...)` from the documentation failed; `destiny` was not part of Redis keys, so two destinies of one conversation shared them.

### Removed

- `start_polling(handle_as_tasks=...)`: every update is handled in its own task. The parameter is kept until 4.0 to say so.
- The 60-second limit after which a running handler stopped holding back its chat (`Dispatcher.CHAT_ORDER_TIMEOUT`, kept until 4.0 to say so).
- The 2.0 upgrading notes no longer offer `handle_as_tasks=False`.

## [2.4.3] - 2026-12-09

Two fixes. Nothing else changes.

### Fixed

- **A mention in the caption of a file was not a mention.** VK Teams sends no mention part for it — only the caption's own `format` — so `message.mentions`, `mentioned_user_ids`, `F.mentions` and `MentionFilter` did not see it, and a bot called in a caption stayed silent. They now read the mentions of the text and of file captions too, by their `format` spans (or by `@[id]` where there is no `format`); such a mention has an id and no name. `FilePayload.format` keeps the formatting of the caption. `text` is still `None` for a file with a caption.
- **`message.caption` of several files was `None`.** VK Teams puts their URLs, one per line, and then the caption into `text`; `caption` now gives what follows the URLs, and `content` gives the caption rather than the URLs (`None` for files without a caption). `text` stays as the server sent it.

## [2.4.2] - 2026-12-08

One fix. Nothing else changes.

### Security

- **The library no longer logs personal data above DEBUG.** At WARNING and ERROR it logged the ids of people (a chat action that failed, a handler running for more than 60 seconds), the text of a message after «Format error», the parameters of a request after a persisting server error, a raw event it could not read and the values of a Redis message that did not fit its model. Now a group chat is named by its id (`…@chat.agent`) and a private chat by a pseudonym (`#1a2b3c4d`, the same for one id within a process only); texts, parameters, raw events and values are logged at DEBUG.

## [2.4.1] - 2026-12-08

Two fixes. Nothing else changes.

### Fixed

- **A chat action that failed to send broke the handler.** One failed `chats/sendActions` call inside `async with message.typing()`, `ChatActionSender` or `@typing_action` — a 504 from the gateway, a dropped connection — raised when the block ended. A reply sent after the block was lost, and a handler with a catch-all around the block reported an error after its work was done. The indicator also stopped for the rest of the block. A failed send is now logged (a `WARNING` the first time in a block, then `DEBUG`) and sent again on the next interval; the handler never sees it.
- A cancellation of the handler that arrived while the indicator was being stopped was swallowed, and the handler went on.
- **The bot token appeared in logs.** With `INFO` logging, httpx2 logged each file download URL with its `token=` parameter, and `FileDownloadError.url` kept it too. Both now show `token=***`.

## [2.4.0] - 2026-12-02

A bot can choose to deliver every message at least once: a lost message is worse for it than a duplicate. Nothing changes for bots that do not turn it on.

### Added

- **`Bot(at_least_once=True)`** — a message rather twice than never. `send_text`, `send_text_with_deeplink`, `send_file` and `send_voice` are repeated after an unknown outcome too — HTTP 504, read timeout, dropped connection, `"Request timed out"` — within `retry_on_5xx` and the deadline of the call. Off by default: without it the library never sends a message twice and may lose one. `create_chat` and `threads_add` are never repeated after an unknown outcome. When the retries run out with the outcome still unknown, the call raises `VKTeamsOutcomeUnknown`.

### Fixed

- The documentation called `request_id` of `send_text`, `send_file` and `send_voice` an idempotency key that prevents duplicate messages. It is not: the server creates a new message for every call with the same `request_id`, so a repeated send is still a duplicate.

## [2.3.0] - 2026-12-01

An HTTP error in the log now says who returned it — the server or a proxy on the way. Behaviour does not change.

### Added

- **`VKTeamsHTTPError.details` says who answered an HTTP error**: the time of the call, the headers that name the server or a proxy (`Server`, `Via`, `X-Squid-Error`, `X-Cache`, `X-Cache-Lookup`, `Proxy-Agent`, `Content-Type`) and the first 300 characters of the body, with the bot token masked. It is part of the exception text and of the retry warning — `HTTP 504 (612 ms; Server: angie; …) from events/get (attempt 1/4)` — so a log tells a server's error from a proxy's. Until now only the status was logged.
- **`scripts/check_proxy.py`** — who answers a bot behind an HTTP proxy: the proxy's answer to `CONNECT`, the TLS certificate seen through the tunnel (issuer, validity, whether this machine trusts it) and the headers of the server's answer. Standard library only, no token.

## [2.2.0] - 2026-11-27

A send that may have arrived is told apart from one that failed, with one `except`. Nothing changes for code that catches the existing errors.

### Added

- **`VKTeamsOutcomeUnknown`** — one class to catch when a send may have arrived and no answer came. Raised by `send_text`, `send_text_with_deeplink`, `send_file`, `send_voice`, `create_chat` and `threads_add` after a read timeout, a dropped connection, HTTP 504, `"Request timed out"` or the deadline of the call — the cases the library does not repeat so as not to create a duplicate. The exception is also the class raised before (`VKTeamsNetworkError`, `VKTeamsHTTPError` or `VKTeamsAPIError`), so existing `except` clauses keep working.

  ```python
  try:
      await bot.send_text(chat_id, text)
  except VKTeamsOutcomeUnknown:
      ...  # the message may have been delivered: check before resending
  ```

### Changed

- `answer_callback_query` makes one attempt, without retries on «Server error» or network errors, and without an `ERROR` in the log about a persisting server error. The `queryId` is single-use, and some servers answer «Server error» to every call of this method: retries only added four requests per button press.

## [2.1.0] - 2026-11-27

Formatted text goes to the bot as a tree, and a rejected one comes back to the chat as clean plain text. Nothing changes for code that sends strings.

### Added

- **Send methods take a `Text` tree, not only a string**: `send_text`, `edit_text`, `send_text_with_deeplink`, the caption of `send_file`, and `Message.answer` / `answer_thread` / `reply` / `edit_text` / `answer_file`. The tree is rendered for the `parse_mode` of the call, else of the bot, else as HTML; `parse_mode=None` sends its plain text.

  ```python
  for part in from_markdown(llm_answer).split("MarkdownV2"):
      await message.answer(part, parse_mode="MarkdownV2")
  ```

- **`bot.iter_chat_members(chat_id)`** — every member of a chat with `async for`; the pages of `chats/getMembers` are fetched as needed, and each item is the member as the server sent it. `get_chat_members` still returns one raw page.

- **«Format error» on a tree falls back to the tree's plain text** (`as_plain()`): links as `text (url)`, list items with `•`. A MarkdownV2 string used to go out with its asterisks, backticks and brackets, because only the escaping could be removed from a string. Bots that kept `format_fallback=False` and their own retry for this can drop both.

### Fixed

- `async with Bot(...) as bot` and `async with ChatActionSender(...)` are typed as the class they are called on (`Self`): a subclass of `Bot` used to come out of `async with` typed as plain `Bot`.
- An error handler (`@router.error()`) that raises is logged — «Error handler failed» with the traceback. It used to be dropped without a trace.

### Changed

- The linter checks ruff's default rule set plus the project's own groups (601 rules instead of 475): `extend-select` instead of `select`, which had replaced the defaults.
- Stale `# type: ignore` comments are a type-check error.
- «Error processing update» and «Error in handler» no longer repeat the exception text in the message line; it is in the traceback below.

## [2.0.0] - 2026-11-27

**A bot that takes care of itself.** It recovers from a network outage without a restart, finds the CA certificates the machine already has, and delivers a message even when its markup is broken — all with no settings. Under the hood the HTTP client is now `httpx2`, and what a `Bot` method raises is the library's own exception types.

Why now: bots behind a corporate HTTP proxy went deaf during a two-day network incident. The process was alive, the pod was green, and no event reached a handler until someone restarted it. The cause turned out to be a connection-pool leak in the HTTP client (below); this release makes that whole class of failure something the bot gets out of on its own — and says loudly when it cannot.

### Highlights

| | Before | 2.0 |
|---|---|---|
| Network outage | the bot could stay deaf until restarted, silently | recovers by itself in seconds once the network is back; every failed attempt is in the log |
| A stuck handler | stopped the whole bot | stops only its own chat |
| «Format error» | the handler crashed, the user got nothing | the message is resent with repaired HTML, or as plain text |
| CA certificates | OS store + `certifi`; anything else by hand | found wherever the machine keeps them — Windows stores, a Linux image, a Kubernetes mount; `certifi` is gone |
| Errors | `httpx.*` leaked out of bot methods | `VKTeamsNetworkError`, `VKTeamsHTTPError`, `VKTeamsAPIError` |
| Python | 3.11 — 3.14 | 3.11 — 3.15 |

### Upgrading from 1.x

Most bots need no changes. Check these six things:

**1. You catch `httpx` exceptions around bot calls** — catch the library's types instead. The `httpx2` exception is on `.original`.

```python
# 1.x
try:
    await bot.send_text(chat_id, text)
except httpx.HTTPError:
    ...

# 2.0
from vkworkspace.exceptions import VKTeamsHTTPError, VKTeamsNetworkError

try:
    await bot.send_text(chat_id, text)
except VKTeamsNetworkError:      # no answer: connection, proxy, TLS, timeout
    ...
except VKTeamsHTTPError as e:    # HTTP 4xx / 5xx; e.status_code
    ...
```

Both, and `VKTeamsAPIError`, derive from `VKWorkspaceError` — one `except` catches every failure of a call. An exception raised by your own hook on the HTTP client passes through unchanged. `InputFile.from_url` raises `FileDownloadError` instead of `httpx.HTTPStatusError` / `httpx.ConnectError`.

**2. You give the bot your own HTTP client, or mock it in tests** — it must be an `httpx2` one. The API is the same; only the import changes.

```python
import httpx2

bot._session = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
```

`bot.get_session()` returns an `httpx2.AsyncClient`. `vkworkspace` no longer installs `httpx`; if your own code imports it, keep it in your dependencies — the two packages live side by side. Loggers are named `httpx2` and `httpcore2.*`.

**3. A call of yours legitimately takes longer than 30 seconds** — API calls now use `timeout` as documented (30s by default) instead of `timeout + poll_time` (90s), and a call without a file, with all its retries, is abandoned `timeout + 25` seconds after it started. Pass `Bot(timeout=90)` to keep the old limit.

**4. You relied on the `certifi` bundle** — it is no longer loaded or installed; the bot trusts what the machine trusts. In an image with no CA certificates at all, install the distribution's `ca-certificates` package, or pass a bundle: `Bot(verify_ssl=certifi.where())`. If you call `make_ssl_context` yourself, drop its `use_truststore` and `certifi_bundle` arguments — they are gone, and passing them is a `TypeError`.

**5. You handle failed calls yourself** — three defaults are different:

- a network error is repeated like a 5xx (pauses of up to 1, 2 and 4 seconds) before the exception reaches your code; `Bot(retry_on_5xx=None)` turns every repeat off;
- «Format error» no longer reaches your code — the message is resent repaired; `Bot(format_fallback=False)` brings the exception back;
- after HTTP 504, `sendText`, `sendTextWithDeeplink`, `sendFile`, `sendVoice`, `createChat` and `threads/add` are not repeated any more: the gateway stopped waiting, but the server may still have carried the request out.

**6. You call `bot.get_events()` yourself** — on HTTP 404 and 5xx it raises `VKTeamsHTTPError` instead of returning an empty list. `dp.start_polling` needs no changes.

### Fixed

- **A bot behind an HTTP proxy stopped receiving events and sending messages after a series of failed TLS handshakes, until restarted.** A handshake that fails after the proxy has answered `CONNECT 200` — visible only as a `ConnectError` with an empty message — leaves a connection in the HTTP client's pool that is never freed. It happens in `httpcore` 1.0.9 and in `httpcore2` 2.16.2 alike. After 100 of them the pool has no free slot: every request, the `events/get` long-poll included, ends in `PoolTimeout`, forever. In production this looked like a day of `ConnectError`s followed by nothing but `PoolTimeout`s, six an hour, until the pod was restarted. The bot now notices a stuck pool — many failed connection attempts, or a `PoolTimeout` with fewer requests in flight than the pool has slots — and switches to a fresh one. Requests in flight finish on the old pool.
- **The polling loop went quiet.** From the 4th error in a row it logged at `DEBUG`, and the pause between attempts grew to 60 seconds. Now every failed attempt is a `WARNING` naming the exception (`PoolTimeout` used to be logged as an empty string), every 10th in a row is an `ERROR` with the time without events, and the pause is 1s → 2s → 4s → 5s at most.
- **A server that answered the long-poll with HTTP 404 or 5xx was polled in a tight loop with nothing in the log** — 65 requests a second on the test stand, for a wrong `api_url` just as well. The first successful-looking empty answer was also logged as «Connection restored». An HTTP error is now a polling error like any other: a `WARNING`, a pause, an `ERROR` on every 10th.
- **Nothing was retried except HTTP 5xx.** Network errors now use the same `retry_on_5xx` counter and backoff:

  | What happened | Repeated for |
  |---|---|
  | The request was not sent: connection, proxy or pool error | every method |
  | The outcome is unknown: read timeout, «Server disconnected without sending a response», HTTP 504, the `"Request timed out"` description | every method except `sendText`, `sendTextWithDeeplink`, `sendFile`, `sendVoice`, `createChat`, `threads/add` — a repeat could create a duplicate |
  | HTTP 5xx other than 504, `"Server error"` | every method, as before |

  HTTP 504 used to be repeated for every method: a message the server delivered after the gateway had stopped waiting arrived in up to four copies.

- **A call could wait without limit.** The HTTP client limits each phase of a request, not the request. Every call without a file now has a deadline that covers all its retries — `timeout + 25` seconds, `poll_time + timeout + 25` for a long-poll. A connection pool that kept a request past the deadline is replaced.
- An update that failed outside its handler — FSM storage down, for instance — dropped the rest of the batch it arrived in.
- **One event the library could not parse stopped polling for good.** `get_events` raised on it, the events before it in the batch were lost, and the server kept returning the same batch. Such an event is now skipped with an `ERROR` in the log, and polling moves past it.
- **An answer that is not Bot API JSON** — a proxy's sign-in page with HTTP 200, for instance — raised `json.JSONDecodeError` out of a bot method. It is a `VKTeamsNetworkError` that quotes the beginning of the answer.
- **A file sent by path stayed open** — `InputFile("report.pdf")` — until the garbage collector got to it; on Windows it could not be deleted or moved meanwhile. It is closed when the call ends.
- **`BotServer.stop()` did not wait for running handlers**: shutdown hooks and `bot.close()` ran while a handler was still working. It now waits like `dp.start_polling` does.
- `on_startup` / `on_shutdown` hooks and Redis listener handlers were told apart with `asyncio.iscoroutinefunction`, deprecated since Python 3.14 and removed in 3.16.
- Downloads wrote to disk inside the event loop: a slow disk stalled every chat. Files are written in a worker thread.
- An upload from a stream that cannot be rewound was repeated after a 5xx with an empty body. It is no longer repeated.
- `download_file` / `download_file_by_url` raised a bare `ConnectError` at once; a connection error is now retried like other network errors and ends in `FileDownloadError`.

### Added

- **Updates are handled in tasks** — `dp.start_polling(bot, handle_as_tasks=True, tasks_concurrency_limit=None, tasks_shutdown_timeout=10)`. A slow or stuck handler no longer delays polling or other chats. Updates of one chat are handled one at a time, in arrival order, and a button press is ordered with the messages of its chat, so FSM steps do not race. A handler running longer than 60 seconds stops holding back the next updates of its chat, so a handler that never returns does not silence the chat. On stop, running handlers get `tasks_shutdown_timeout` seconds, then are cancelled.
- **«Format error» is repaired** — `Bot(format_fallback=True)`, on by default. A message the server rejects with «Format error» is resent: HTML is rebuilt by `from_html` (unclosed tags, a stray `<` or `&`, nesting the server does not render); if that is rejected too — or the message is MarkdownV2 or uses `format_` — the text goes without markup. Works for `sendText`, `editText` and file captions; a `WARNING` with the original text is logged. On a live server `<b>5 < 10 & up<i>x</b>` and a `<pre>` inside a `<blockquote>` are delivered with their markup.
- **CA certificates are found, not configured.** `verify_ssl=True` starts from httpx2's own trust and adds the places OpenSSL does not read by itself:

  | Where the CA certificate is | Found by |
  |---|---|
  | Windows — machine store, current user's store, group policy; macOS keychain | the OS verifies the certificate (httpx2) |
  | A Linux image whose system bundle was rebuilt: Debian / Ubuntu, Alpine, RHEL / Fedora | OpenSSL system store (httpx2) |
  | `SSL_CERT_FILE` / `SSL_CERT_DIR`, e.g. a bundle mounted into a Kubernetes pod | httpx2 |
  | Copied into `/usr/local/share/ca-certificates`, `/etc/pki/ca-trust/source/anchors` and the like, bundle not rebuilt | vkworkspace |
  | A `.cer` file in such a directory — Debian's `update-ca-certificates` skips the extension even when it is run; a binary (DER) `.cer` is skipped on Alpine too | vkworkspace |
  | A file mounted into `/etc/ssl/certs` without a hash link | vkworkspace |
  | `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` | vkworkspace |
  | A Python from uv / pyenv / conda that does not know the distribution's bundle path | httpx2 + vkworkspace |

  A Минцифры root — or a private corporate CA — installed in any of these places works with no flag.
- **`describe_trust()`** in `vkworkspace.client.ssl_utils` prints what was found on the machine and whether the Минцифры root is among it; `SSLVerificationError` says the same and what to do next.
- **Request middleware** — `@bot.request_middleware` / `bot.request_middlewares`: `async def middleware(make_request, endpoint, params, files)` around every Bot API call, for metrics, audit or a retry policy of your own.
- **`VKTeamsNetworkError`** (no HTTP response: connection, proxy, TLS, timeout) and **`VKTeamsHTTPError`** (HTTP 4xx / 5xx, with `status_code`); both carry `method`, `message` and `original`.
- **The long-poll has a connection pool of its own.** With one shared pool, 300 sends hanging on the server delayed the next event by 9 seconds on the test stand; with a separate pool the delay is zero.
- **Python 3.15.**
- A written [versioning and compatibility policy](README.md#versioning-and-compatibility) and `SECURITY.md`.

### Changed

- **The HTTP client is `httpx2`** — the maintained fork of `httpx` 0.28.1 — instead of `httpx`.
- The `redis` extra allows `redis` 5 — 8 (was `<6.0`). The minimum versions of every dependency are tested in CI.
- Package metadata: the licence is the SPDX expression `MIT` with the licence file inside the wheel; PyPI keywords and classifiers describe a VK Teams bot framework (other projects' names are gone from the keywords); links to the changelog and to the Russian documentation; the version has one source, `vkworkspace/__meta__.py`; the source distribution holds the package, tests and examples only.
- The release pipeline builds and publishes in separate jobs with minimal permissions, checks that the tag matches the package version, smoke-tests the wheel and the source distribution before publishing, and creates the GitHub Release only after PyPI accepted the files. GitHub Actions are pinned by commit hash.
- CI checks formatting, runs the tests against the lowest dependency versions `pyproject.toml` allows, and treats every warning in the tests as an error.
- Waiting for a free connection is limited to 10 seconds (was `timeout + poll_time`).
- Pauses between retries — of a call, of a download, of polling — have a random part (from a half of the pause to all of it), so that many bots that lost the same server do not return in the same instant.

### Removed

- The `dev` extra. Development tools are dependency groups now (`test`, `lint`, `typing`, and `dev` = all three): `uv sync --all-extras`, or `pip install -e ".[all]" --group dev` with pip 25.1+. The `all` extra no longer pulls in pytest, ruff and pyright.
- The `certifi` dependency and the `certifi_bundle` argument of `make_ssl_context` — httpx2 itself no longer uses `certifi`.
- The `ssl` extra (`vkworkspace[ssl]`) and the `use_truststore` argument of `make_ssl_context` — `truststore` comes with httpx2 and is used where the OS can verify certificates.

### Verified

- An independent review of the whole change set before the release: 12 findings, each reproduced by a script; the confirmed ones are fixed above and covered by tests.
- Fault-injecting stand — an HTTPS server behind a CONNECT proxy that drops tunnels, breaks handshakes, hangs and answers 502: 1.13.0 did not deliver an event in 60 seconds after the network was back; 2.0 delivers it in about 2 seconds, no restart.
- Certificate search: Debian, Alpine and Fedora (with a Python from uv) containers, the Минцифры root installed in more than a dozen ways, against real servers behind the Минцифры CA; images without the certificate are, correctly, not trusted.
- «Format error» repair and Windows certificate verification: against a live VK Teams server.
- Python 3.11 — 3.15 and the free-threaded 3.15 build with the newest release of every dependency, 3.11 also with the lowest versions `pyproject.toml` allows; every warning is an error. `redis` 5.2.1 and 8.2.0 against a Redis 8 server.

## [1.13.0] - 2026-10-31

### Added
- **`vkworkspace.formatting.from_markdown()` — Markdown (CommonMark + GFM tables / `~~strike~~`) → a text node tree**, for LLM answers. Bold, headings (→ bold), inline code, fenced and indented code blocks, links, images (→ links), lists, quotes, tables (→ a monospace block with aligned columns), horizontal rules and `@[user_id]` mentions. A link that shows its own URL (`<https://…>`, `[url](url)`) goes as plain text — the clients linkify URLs. Raw HTML in the input stays text. Blank lines between blocks follow the source. Needs the new extra: `pip install "vkworkspace[markdown]"` (`markdown-it-py`).
- **Formatting dialects — the rules of one VK Teams server version in a TOML file:** which styles render in MarkdownV2 / HTML (`yes` / `no` / `untested`), mutually exclusive style pairs, escaping (text, code, URLs), the allowed code-block languages, markup templates, plain-text fallbacks, a style to wrap inline code in (`[highlight]`) and `max_length`. A dialect file can `extends` another one and list only what changed. Built-in:
  - `vkteams-25.4` — VK WorkSpace On-Premise 25.4 (`myteam-config.json`: `api-version` 133, clients 25.4.3.78298). Every style checked live in MarkdownV2 and HTML on a 25.4.3p server, seen the same in the 25.4.3 and 26.1 clients: an unescaped `)` ends a MarkdownV2 link URL (escaped now), `&amp;` in an HTML `href` shows `&` in the text (raw `&` is sent). List markup only for one-line items numbered from 1, otherwise `• item` / `1. item` text. Code-block languages `[A-Za-z0-9+]+` (`c++` included), others dropped. Inline code is wrapped in bold (`[highlight] inline_code = "bold"`): the clients draw it almost like body text. Default for `from_markdown`.
  - `vkteams-docs` — everything the Bot API docs describe, as markup. Default for hand-built nodes.
  - `get_dialect(name_or_path)`, `available_dialects()`, `Dialect`, `DialectError`; `VKT_DIALECT` (a name or a `.toml` path) sets the dialect for the whole process.
- Text builder: every render method takes `dialect=` (`as_markdown`, `as_html`, `as_kwargs`); `Text(..., dialect=...)` binds a subtree (the outermost binding wins, a render-time `dialect=` beats all). A style the dialect does not render becomes its plain-text fallback: `text (url)`, `• item`, `│ quote`, `~strike~`.
- **`vkworkspace.formatting.from_html()` — HTML (the way bots and LLMs write it for VK Teams) → the same node tree.** Supported tags become nodes (`<strong>`/`<em>`/`<ins>`/`<del>` aliases included), `<br>` a line break, `<p>` / `<div>` / headings (→ bold) start a line, tables a monospace block, unknown tags keep their text; GFM code typed into the text (`` `x` ``, ```` ```block``` ````) becomes code and `@[user_id]` a mention, outside `<code>` / `<pre>`. Entities are decoded; a `<` that does not open a known tag stays text (the stdlib parser would drop `a<b` silently). Unclosed tags are closed, stray closing tags dropped. Standard library only.
- `node.as_plain()` — plain text without markup or escaping, for `parse_mode=None` (the retry after a «Format error»).
- `node.split(parse_mode, max_length=None)` — parts that each render within the limit, cut between blocks and lines, never inside markup: a long code block becomes several blocks, a long list several lists (numbering continues), a long bold run several bold runs. Length in UTF-16 code units of the rendered text; the default limit comes from the dialect (4096).
- `OrderedList(*items, start=1)` / `UnorderedList(*items)` nodes.

### Changed
- `Pre` inside `Quote`, a list or an inline style (the docs list `pre` as exclusive with every other style; `<pre>` inside `<blockquote>` is a «Format error» on a live server) now renders each line as inline code instead of a block. Lists inside a quote render as text lines. Other default output of the text builder is unchanged.
- A style nested in itself (a heading containing `**bold**` → `Bold` inside `Bold`, bold inside bold, a quote inside a quote) no longer emits the wrapper twice: `<b><b>…</b></b>` is a «Format error» on a live server. The inner node renders its content without re-applying the style (verified live on 25.4.3p / cloud).
- `Mention` nested in `Code` / `Pre` contributes `@[user_id]` (was an empty string).

## [1.12.1] - 2026-10-30

### Fixed
- **MarkdownV2 inline code / pre:** `Code(...)`, `Pre(...)`, `md.code()` and `md.pre()` now escape special characters inside the content. VK Teams applies its rule «every special character that is not a style marker must be backslash-escaped» inside code too: before this fix `` Code("get_user()") `` or `` Code("a-b") `` was rejected with «Format error», a backtick in the content terminated the span, and a lone backslash was consumed (`` Code("C:\logs") `` showed `C:logs`).
- `Code(...)` / `Pre(...)` with nested nodes rendered the nested node as **HTML inside MarkdownV2** (`` `<b>x</b>` ``). Nested nodes now contribute plain text (code cannot contain other styles).

### Docs
- Text builder: a backtick typed inside a plain string is **literal text** (it is escaped) — monospace is the `Code(...)` / `Pre(...)` node. `str(node)` / f-strings render HTML; use `as_markdown()` / `as_kwargs("MarkdownV2")` for MD.
- Tests for the text builder's MarkdownV2 / HTML rendering (`tests/test_text_builder.py`) — there were none.

## [1.12.0] - 2026-10-15

### Added
- **`mincifry` — one switch to trust the Минцифры root CA (Russian Trusted Root CA).** `Bot(mincifry=True)`, `verify_ssl="mincifry"`, or the `VKT_MINCIFRY=1` environment variable. The root certificate ships inside the package (`vkworkspace/certs/`) and is loaded **on top of** the defaults. Same switch on `InputFile.from_url(mincifry=...)` and `create_session(mincifry=...)`.
- `vkworkspace.client.ssl_utils.MINCIFRY_DEFAULT` — build-time default for the switch (off in the public package).
- `make_ssl_context()` options `system_store`, `certifi_bundle`, `mincifry`; `default_ssl_context()`, `vendored_ca_pem()`.

### Changed
- **`verify_ssl=True` now trusts the OS trust store *and* the `certifi` bundle.** Plain httpx uses certifi only, so a CA installed into Windows, Linux (`/etc/pki/ca-trust`, `ca-certificates`) or a Docker image was silently ignored — that is why servers kept failing with `CERTIFICATE_VERIFY_FAILED` after "installing the certificate". `SSL_CERT_FILE` / `SSL_CERT_DIR` are honoured. Every httpx client the library creates (`Bot`, `InputFile.from_url`, `create_session`) uses this trust.
- `SSLVerificationError` text now says exactly how to enable Минцифры trust when it is off, and what else to check when it is on (private CA, missing Sub CA, intercepting proxy).

## [1.11.0] - 2026-10-15

### Added
- **User resolving: `user_id` ⇄ name ⇄ mention.**
  - `bot.get_user(user_id_or_nick)` → `UserInfo` (`full_name`, `mention`, `first_name`, `last_name`, `nick`, `is_bot`, `uin`) via `chats/getInfo`. Results are cached for the bot's lifetime (`cache=False` to bypass, `bot.clear_user_cache()` to reset).
  - `bot.get_user_name(user_id_or_nick)` → `"Имя Фамилия"`.
  - Nick lookup yields `user_id` = numeric `uin` parsed from the avatar URL (`targetSn=…`, the ID VK Teams uses for bots).
- **`full_name` / `mention` / `mention_md` properties** on every user-like object: `User`, `Contact` (`message.from_user`), `ChatMember`, `BotInfo`, `ChatInfo`, `MentionPayload`. `mention` renders `@[user_id]`, `mention_md` the MarkdownV2-escaped form.
- **`message.mentioned_user_ids`** — IDs of everyone @mentioned in a message (mention → `user_id`).
- **`VKT_PROXY` environment variable** — used as the Bot API proxy when `Bot(proxy=...)` is not given.

### Fixed
- `ChatInfo.photos` now reads the API's actual `photo` key (the old `photos` spelling is still accepted). Before this fix the avatar list was always empty on real responses.

## [1.10.0] - 2026-09-25

### Added
- **aiogram‑style download straight off the `Message`:** `message.download(dest=None)`, `message.download_all(dir)`, `message.files[0].download(...)`, `message.attachments`, and `Bot.download(file_or_id, dest=None)`. This is the convenient path for grabbing files a user sent. `dest=None` → `bytes`; a directory → save under the server filename and return the `Path`.
- **`Bot.download_file(file_id, destination=None)`** and **`Bot.download_file_by_url(url, ...)`** — lower‑level file download. Resolves the URL via `files/getInfo` and streams the file from the VK Teams file host. `destination=None` returns `bytes`; a directory saves under the server filename and returns the `Path`; a file path saves there. Retries on 5xx.
  - **Fixes the "download returns HTTP 500" bug.** The signed download URL's `token` query parameter contains a `:` (on‑prem tokens look like `001.123.456:789`). Passing it through `httpx`/`requests` `params=` percent‑encodes `:` → `%3A`, which the file host rejects with **500**. The new methods append the token to the URL *string*, so it is sent verbatim (like `curl`).
- **Минцифры / private‑CA TLS support.** `verify_ssl` now also accepts a **PEM bundle path** (`str`/`Path`) or a ready **`ssl.SSLContext`**, in addition to `bool`. New helper `vkworkspace.make_ssl_context(cafile=..., use_truststore=..., verify=...)` builds a context that trusts the Минцифры chain (from a file or the OS store via the optional `truststore` package — `pip install "vkworkspace[ssl]"`). The certificate is **not** vendored into the package.
- **Friendly SSL errors (in Russian).** A TLS verification failure now raises `SSLVerificationError` with a copy‑paste remedy **на русском** pointing at the Минцифры cert, instead of a bare `httpx.ConnectError` (the library's users are in RU/CIS).
- New exceptions: `SSLVerificationError`, `FileDownloadError`. New optional extra: `vkworkspace[ssl]` (`truststore`).

### Notes
- `File.filename` stays **optional** (the server does not always send it); `download_file` derives the name from `File.filename` → the URL basename → the `file_id`, so a downloaded file always has a name.

## [1.9.0] - 2026-04-26

### Added
- **`Bot.create_chat()`** — `chats/createChat` endpoint (myteam / on-premise only). Creates a new chat with title, description, rules, initial members, public/private flag, join moderation and default role. Includes explicit warning in docstring: may be disabled by the operator on a given installation, cloud myteam.mail.ru bots cannot create chats. Brings vkworkspace to **100% Bot API parity** with the official Mail.ru `bot-python` library.
- **10 new named filter classes** in `vkworkspace.filters`:
  - `FileFilter`, `ImageFilter`, `VideoFilter`, `AudioFilter`, `VoiceFilter` — match messages by attachment kind
  - `StickerFilter` — match sticker messages
  - `MentionFilter(user_id=None)` — match any `@mention` or a specific user
  - `SenderFilter(user_id)` — match by `from_user.user_id` (single ID or list)
  - `URLFilter` — detect `http(s)://` / `www.` links in `text`, captured into handler kwargs as `url`
  - `CallbackDataRegexpFilter(pattern)` — regex match on `callback_data`, captures `re.Match` into handler kwargs as `regexp_match`
- New example: `examples/features/filters.py` — demonstrates all built-in filters and composition.
- Documentation updates: `README.md`, `README_RU.md`, `examples/README.md`, and `llm_full.md` (regenerated via `scripts/gen_llm_ref.py`) all describe the new filters and `create_chat`.

## [1.8.9] - 2026-03-05

### Improved
- After all retry attempts exhausted on `"Server error"`, an **ERROR**-level log is now emitted with method name, attempt count, error description, and request params (token excluded) — makes debugging server-side failures much easier

## [1.8.8] - 2026-03-04

### Fixed
- `_request()` now retries on VK Teams `"Server error"` responses (HTTP 200 + `ok: false`) with the same exponential backoff as 5xx errors — applies to **all** API methods

## [1.8.7] - 2026-03-03

### Added
- `FormatBuilder.validate()` — checks for mutually exclusive style overlaps per VK Teams API rules (e.g. `pre` + `bold`, `link` + `mention`, `orderedList` + `unorderedList`)
- `FormatBuilder.build()` now auto-validates before returning; raises `ValueError` on conflicts
- Tests for `FormatBuilder` (20 test cases)

## [1.8.6] - 2026-02-28

### Added
- `vkworkspace.enable_debug()` — one-liner to enable DEBUG logging for all framework components (adds StreamHandler + sets level)
- `NullHandler` on the `vkworkspace` root logger (PEP best practice for libraries)
- `### Debug Logging` section in README

## [1.8.5] - 2026-02-27

### Fixed
- **Ctrl+C on Linux**: polling tasks are now cancelled immediately on SIGINT/SIGTERM instead of waiting up to 60s for the long-poll to return
- `Dispatcher.stop()` also cancels polling tasks (was only setting `_running = False`)

### Added
- DEBUG logging in `Bot._request()`: logs every API call with endpoint, HTTP status, and elapsed time (`→ send_text` / `← send_text 200 (0.142s)`)
- DEBUG logging in `Dispatcher.feed_update()`: logs event type and sender on every incoming update

## [1.8.4] - 2026-02-20

### Added
- `Part.as_inline_keyboard` — reads keyboard markup from parts (VK Teams echoes the full keyboard back in `callbackQuery` events)
- `Message.inline_keyboard` — shortcut to current keyboard on the message without storing it separately
- `llm_full.md` / `gen_llm_ref.py`: "VK Teams API Quirks" section — verified API behaviours from live event logging (keyboard echo, URL buttons fire no events, `from_user` in callback is the bot, ghost-delete in private chats, thread architecture, channel comments)

## [1.8.3] - 2026-02-20

### Added
- `Message.caption` — caption from file attachment (VK Teams hides it in `parts`, this property normalises it)
- `Message.content` — `text or caption`, universal getter for handlers that deal with both text and file-with-caption
- `Message.is_edited` — `True` when `editedTimestamp` is set; docstring covers VK Teams ghost-delete quirk in private chats
- `Message.sticker` — typed sticker attachment from `parts`
- `Message.voice` — typed voice attachment from `parts`
- `Message.thread_root_chat_id` — original chat ID for thread/comment messages
- `Message.thread_root_message_id` — root message ID (int) for thread/comment messages
- `Message.is_thread_message` — expanded docstring: channel comments are thread messages
- `ReplyMessagePayload.format` — captures formatting of quoted messages
- `Thread.ok` field; `thread_id` default `""` instead of required

### Changed
- `RateLimiter` upgraded from min-interval to **token-bucket** (`burst=5`) — allows short bursts before throttling
- Long-poll reconnects on HTTP 404 in addition to 5xx
- `llm_full.md`: new `Message` properties documented, token-bucket rate limiter description updated
- `README.md` / `README_RU.md`: added Threads section with thread chat ID explanation and channel comments note

## [1.8.2] - 2026-02-20

### Fixed
- `message.answer()` / `reply()` / `answer_thread()` / `answer_file()` / `answer_voice()`: use `model_construct()` instead of `Message(msg_id=...)` — fixes pyright `reportCallIssue` (alias `msgId` vs field name `msg_id`)

## [1.8.1] - 2026-02-20

### Added
- `message.answer()`, `reply()`, `answer_thread()`, `answer_file()`, `answer_voice()` now return a bound `Message` instead of `Any` — enables chaining `.delete()`, `.edit_text()` on the sent message directly
- `examples/echo_bot.py`: added `/vanish` command demonstrating `sent = await message.answer(...); await sent.delete()`

### Changed
- `PRESENTATION.md` added to `.gitignore` — kept out of public repository

## [1.8.0] - 2026-02-18

### Fixed
- **CWE-209**: `BotServer` HTTP 500 response no longer leaks exception details — was `str(exc)`, now generic `"internal server error"`
- `Scheduler.stop()` is now `async` — properly awaits task cancellation with `asyncio.gather` instead of sync cancel
- Double `Scheduler.start()` calls are safely ignored with a warning (was silently duplicating tasks)
- `await scheduler.stop()` in chatops and report examples (was sync call on async method)

### Added
- `Scheduler` exported from root package: `from vkworkspace import Scheduler`
- `Scheduler` exported from `vkworkspace.utils`: `from vkworkspace.utils import Scheduler`
- 14 tests for Scheduler (`test_scheduler.py`): time calculations, lifecycle, DI injection, exception resilience
- `examples/README.md` — learning path, feature/integration tables with links
- `SOLAR_REVIEW.md` — security review of SOLAR appScreener SAST report (15 false positives documented)
- `gen_llm_ref.py`: Scheduler and RedisListener documentation sections
- `llm_full.md` regenerated (884 → 1177 lines) — added Error Handling & Lifecycle, Threads, run_sync, Custom Filters, Proxy & Rate Limiting sections

### Changed
- Examples reorganized into `examples/features/` (10 files) and `examples/integrations/` (6 files) with `echo_bot.py` at root
- Moved `api_capabilities_test.py` and `diagnostic_bot.py` to `scripts/`
- Fixed all ruff errors in examples: unused `noqa` directives, f-strings without placeholders, unsorted imports, `E402` suppressed for intentional late imports

## [1.7.0] - 2026-02-18

### Added
- `BotServer` — HTTP server for running bots as HTTP services: `@server.route()` decorator, GET/POST, JSON parsing, `X-Api-Key` auth, built-in `/health` endpoint
- `BotServer.include_router()` — run HTTP server + VK Teams long-polling in a single process via `asyncio.gather`
- `BotServer.run()` / `BotServer.start()` — blocking and async entry points
- `BotServer` exported from root package: `from vkworkspace import BotServer`
- `server_with_bot.py` example — HTTP routes + FSM incident-bot in one process
- `scripts/gen_llm_ref.py` — auto-generates `llm_full.md` from source (AST-parsed Bot methods, enums, types, router observers)
- `llm_full.md` mention in README and README_RU

## [1.6.0] - 2026-02-18

### Added
- `CallbackDataFactory` — structured, typed callback data (aiogram-style): define fields once, `pack()`/`unpack()` automatically, `filter()` with magic-filter support
- `Paginator` — keyboard pagination helper with `◀`/`▶` navigation, `page_data`, `has_prev`/`has_next`, `add_nav_row()` for InlineKeyboardBuilder
- `PaginationCB` — ready-made callback data for paginator buttons
- `ChatActionSender` — async context manager that sends typing/looking action periodically while a block runs
- `@typing_action` decorator — wraps a handler to show "Bot is typing..." automatically (supports `action=` and `interval=` parameters)
- `Message.typing()` — shortcut returning `ChatActionSender` context manager
- `Message.answer_chat_action()` — one-shot action send (like aiogram's `answer_chat_action`)
- `ButtonStyle.BASE` enum value
- `typing_action_bot.py` example — demonstrates decorator, context manager, and one-shot approaches
- 18 new tests for typing actions (`test_typing_action.py`)
- PyPI download badges in README and README_RU

## [1.5.0] - 2026-02-18

### Added
- `InputFile.from_url()` — async download from URL with auto-detected filename and `max_size` protection (default 50 MB)
- `InputFile.from_base64()` — create InputFile from base64-encoded string
- `vkworkspace.utils.voice` module — `convert_to_ogg_opus()` for audio-to-OGG/Opus conversion (MP3, WAV, FLAC, etc.)
- `voice` optional dependency (`pip install vkworkspace[voice]`) — PyAV for audio conversion
- Comprehensive docstrings with Args, Returns, Raises, Examples across all public API: Bot, Dispatcher, Router, FSMContext, Message, CallbackQuery, InputFile, InlineKeyboardBuilder, FormatBuilder, all types and enums
- Exponential backoff in polling loop (2s → 4s → 8s → … → 60s max) with auto-reconnect and connection restored logging
- Full traceback (`exc_info=True`) on first polling error for easier debugging
- New tests: `test_input_file.py` (17 tests), `test_voice.py` (7 tests)

## [1.4.1] - 2026-02-17

### Fixed
- ReDoS mitigation: regex filters now limit input text to 8192 chars (`RegexpFilter`, `RegexpPartsFilter`)
- Path traversal mitigation: `InputFile.read()` resolves path via `.resolve()` and validates `.is_file()` before opening
- Admin check in `multi_router_bot.py` moved to router-level `AdminFilter` (was inline in handler)
- Added `assert message.text is not None` in examples for type safety with `F.text` filter

### Added
- Table of contents in README and README_RU

## [1.4.0] - 2026-02-17

### Added
- `retry_on_5xx` parameter in `Bot()` — automatic retry with exponential backoff on 5xx errors (default: 3 retries)
- `verify_ssl` parameter in `Bot()` — disable SSL verification for self-signed certificates
- `session_timeout` parameter in `Dispatcher()` and `FSMContextMiddleware` — auto-clear expired FSM sessions
- `ReplyFilter`, `ForwardFilter`, `RegexpPartsFilter` — new filters for reply/forward/regex-in-parts matching
- `FormatBuilder` — programmatic builder for offset/length text formatting (`format_=` parameter)
- FSM session timeout tests (`tests/test_fsm_timeout.py`)
- 504 Gateway Timeout handling in `get_events()` — silent reconnect instead of traceback

### Changed
- Ruff rules expanded: added `C901` (cyclomatic complexity ≤ 12), `PERF`, `RUF`
- Replaced mypy with pyright for stricter type checking
- All CI workflows now use `uv` (astral-sh/setup-uv) for faster dependency installation
- Release workflow builds with `uvx --from build` instead of pip

## [1.3.0] - 2026-02-17

### Added
- Thread support: `parent_topic` parameter in `send_text()`, `send_file()`, `send_voice()` for sending messages inside threads
- `Message.answer_thread()` — create a thread under a message or reply in existing thread
- `Message.answer()` auto-propagates `parent_topic` when replying inside threads
- `Message.is_thread_message` property
- `ParentMessage` model for thread parent references
- `Bot.send_text_with_deeplink()` — send text with deeplink for mini-app / bot-start scenarios
- `Bot.add_chat_members()` — add members to chat (`chats/members/add`)
- `reply_msg_id` and `forward_msg_id` now accept `list[str]` for multi-reply/forward
- `request_id` parameter (idempotency key) in `send_text()`, `send_file()`, `send_voice()`
- Typed message parts: `MentionPayload`, `ReplyPayload`, `ForwardPayload`, `FilePayload` with `Part.as_mention`, `as_reply`, `as_forward`, `as_file` accessors
- Convenience properties on `Message`: `mentions`, `reply_to`, `forwards`, `files`
- `FormatSpan` and `MessageFormat` — typed model for `format` field (offset/length text formatting)
- Typed chat member events: `NewChatMembersEvent`, `LeftChatMembersEvent`, `ChangedChatInfoEvent` (replacing generic `VKTeamsObject`)
- `ChatInfo.phone` and `ChatInfo.photos` fields
- 93 unit tests (`tests/test_bot_api.py`) covering all Bot API methods
- Live API test suite (`tests/test_bot_live.py`) for end-to-end verification
- mypy type checker added to CI (Lint workflow: ruff + mypy)
- Testing section in README with usage instructions

### Fixed
- Resolved all 15 mypy type errors across the codebase (strict type safety)

## [1.2.2] - 2026-02-17

### Fixed
- Graceful shutdown on Windows — handle `asyncio.CancelledError` in polling loop to avoid traceback on Ctrl+C

## [1.2.1] - 2026-02-17

### Improved
- Explicit `ParseMode | str | None` type hints in `Bot.send_text()`, `Bot.edit_text()`, `Bot.send_file()` and `Bot.__init__(parse_mode=...)`
- `Message.answer()`, `reply()`, `edit_text()`, `answer_file()`, `answer_voice()` now expose `parse_mode` and `inline_keyboard_markup` as named parameters (IDE autocomplete)

## [1.2.0] - 2026-02-16

### Added
- Text formatting string helpers: `md` (MarkdownV2) and `html` with `escape`, `bold`, `italic`, `underline`, `strikethrough`, `code`, `pre`, `link`, `quote`, `mention` methods
- Text builder (aiogram-style composable nodes): `Text`, `Bold`, `Italic`, `Underline`, `Strikethrough`, `Code`, `Pre`, `Link`, `Mention`, `Quote`, `Raw` with auto-escaping and `as_kwargs()` for automatic `parse_mode`
- `html.ordered_list()` and `html.unordered_list()` for HTML list formatting
- `split_text()` utility to split long messages into chunks (default 4096 chars), splitting on newlines/spaces
- `Bot(parse_mode=...)` — default parse mode applied to all `send_text`, `edit_text`, `send_file` calls (aiogram-style). Use `parse_mode=None` per-call to override
- `Bot.set_chat_avatar()` method (`chats/avatar/set`)
- Warning log when `send_text` / `edit_text` receive text longer than 4096 chars
- Example: `formatting_bot.py` — demonstrates string helpers, text builder, and split_text

### Changed
- `Message.answer()` now accepts `**kwargs` and forwards them to `Bot.send_text()` — automatically supports new parameters without signature changes

### Fixed
- Fixed `Bot._request()` to use POST with `data=` instead of GET with `params=` — fixes multipart form data (file uploads) and aligns with VK Teams API spec

## [1.1.0] - 2026-02-16

### Fixed
- Fixed middleware chain not passing kwargs to handlers with custom DI parameters (e.g. `api`, `db`), causing `missing required positional argument` errors
- Middleware now wraps the full handler chain including sub-routers, ensuring correct kwargs propagation

## [1.0.1] - 2025-02-14

### Fixed
- Fixed relative links in READMEs breaking on PyPI (now absolute GitHub URLs)
- Fixed tests workflow failing when no tests exist (exit code 5)

## [1.0.0] - 2025-02-14

### Changed
- Upgraded development status from Beta to Production/Stable
- Migrated CI linter from pylint to ruff (faster, already configured)
- Modernized type hints: `Optional[X]` replaced with `X | None` across the codebase
- Improved code quality (replaced `hasattr(__call__)` with `callable()`, added `contextlib.suppress`, etc.)

### Added
- GitHub Actions workflow for automated releases and PyPI publishing (Trusted Publishing)
- GitHub Actions workflow for running tests (pytest, Python 3.11-3.14)

## [0.1.0] - 2025-02-12

### Added
- Fully async VK Teams (VK Workspace) bot framework
- `Bot` client with httpx-based async HTTP session
- `Dispatcher` and `Router` for event handling (inspired by aiogram 3)
- Pydantic v2 models for all API types (Message, CallbackQuery, Chat, User, etc.)
- Filter system: `Command`, `StateFilter`, `ChatTypeFilter`, `RegexpFilter`, `CallbackData`
- `magic-filter` integration (`F` object)
- Finite State Machine (FSM) with `MemoryStorage` and `RedisStorage` backends
- Middleware pipeline (error handling, user context, FSM context)
- Inline keyboard builder utility
- 10 example bots (echo, keyboard, FSM, middleware, proxy, diagnostic, API tester, etc.)

[3.1.1]: https://github.com/TimmekHW/vkworkspace/compare/v3.1.0...v3.1.1
[3.1.0]: https://github.com/TimmekHW/vkworkspace/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/TimmekHW/vkworkspace/compare/v2.4.1...v3.0.0
[2.4.3]: https://github.com/TimmekHW/vkworkspace/compare/v2.4.2...v2.4.3
[2.4.2]: https://github.com/TimmekHW/vkworkspace/compare/v2.4.1...v2.4.2
[2.4.1]: https://github.com/TimmekHW/vkworkspace/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/TimmekHW/vkworkspace/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/TimmekHW/vkworkspace/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/TimmekHW/vkworkspace/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/TimmekHW/vkworkspace/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.13.0...v2.0.0
[1.13.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.12.1...v1.13.0
[1.12.1]: https://github.com/TimmekHW/vkworkspace/compare/v1.12.0...v1.12.1
[1.12.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.9...v1.9.0
[1.8.9]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.8...v1.8.9
[1.8.8]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.7...v1.8.8
[1.8.7]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.6...v1.8.7
[1.8.6]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.5...v1.8.6
[1.8.5]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.4...v1.8.5
[1.8.4]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.3...v1.8.4
[1.8.3]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.2...v1.8.3
[1.8.2]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.1...v1.8.2
[1.8.1]: https://github.com/TimmekHW/vkworkspace/compare/v1.8.0...v1.8.1
[1.8.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/TimmekHW/vkworkspace/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/TimmekHW/vkworkspace/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/TimmekHW/vkworkspace/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/TimmekHW/vkworkspace/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/TimmekHW/vkworkspace/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/TimmekHW/vkworkspace/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/TimmekHW/vkworkspace/releases/tag/v0.1.0
