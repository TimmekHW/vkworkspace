# vkworkspace

**Fully asynchronous** framework for building bots on **VK Teams** (VK Workspace / VK SuperApp), inspired by [aiogram 3](https://github.com/aiogram/aiogram).

A modern replacement for the official [mail-ru-im/bot-python](https://github.com/mail-ru-im/bot-python) (`mailru-im-bot`) library.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/TimmekHW/vkworkspace/blob/main/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/vkworkspace.svg)](https://pypi.org/project/vkworkspace/)
[![Downloads/month](https://img.shields.io/pypi/dm/vkworkspace.svg)](https://pypi.org/project/vkworkspace/)
[![Downloads](https://static.pepy.tech/badge/vkworkspace)](https://pepy.tech/projects/vkworkspace)

> **[README на русском языке](https://github.com/TimmekHW/vkworkspace/blob/main/README_ru.md)**

> **🤖 LLM-Assisted Development:** Feed [`llm_full.md`](https://github.com/TimmekHW/vkworkspace/blob/main/llm_full.md) to any LLM (ChatGPT, Claude, Gemini, etc.) and it will know the entire framework API — write handlers, keyboards, FSM dialogs, middleware, and more without reading the docs.

## Table of Contents

- [vkworkspace vs mailru-im-bot](#vkworkspace-vs-mailru-im-bot)
- [Why async?](#why-async)
- [Features](#features)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Bot Configuration](#bot-configuration)
- [Dispatcher](#dispatcher)
- [Router & Event Types](#router--event-types)
- [Filters](#filters)
- [Text Formatting](#text-formatting)
- [Inline Keyboards](#inline-keyboards)
- [FSM (Finite State Machine)](#fsm-finite-state-machine)
- [Custom Middleware](#custom-middleware)
- [Message Methods](#message-methods)
- [Bot API Methods](#bot-api-methods)
- [Handler Dependency Injection](#handler-dependency-injection)
- [Mini-Apps + Bots](#mini-apps--bots)
- [Versioning and compatibility](#versioning-and-compatibility)
- [Testing](#testing)
- [Examples](#examples)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Contact](#contact)
- [License](#license)

## vkworkspace vs mailru-im-bot

The official [mailru-im-bot](https://github.com/mail-ru-im/bot-python) library is synchronous, based on `requests`, and has not been updated in years. **vkworkspace** is a ground-up async rewrite with a modern developer experience.

### Feature Comparison

| | mailru-im-bot | vkworkspace |
|---|:---:|:---:|
| **HTTP client** | `requests` (sync) | `httpx2` (async) |
| **Models** | raw `dict` | Pydantic v2 |
| **Router / Dispatcher** | — | aiogram-style |
| **Magic filters (`F`)** | — | `F.text`, `F.chat.type == "private"` |
| **FSM (state machine)** | — | Memory + Redis backends |
| **Middleware pipeline** | — | inner/outer, per-event type |
| **Inline keyboard builder** | — | `InlineKeyboardBuilder` |
| **Rate limiter** | — | built-in token-bucket |
| **Retries, self-healing after outages** | — | 5xx and network errors, stuck pool replaced |
| **SSL control** | — | `verify_ssl=False` |
| **Proxy support** | — | `proxy=` parameter |
| **Handler DI** | — | auto-inject `bot`, `state`, `command` |
| **Custom command prefixes** | — | `prefix=("/", "!", "")` |
| **Error handlers** | — | `@router.error()` |
| **Type hints** | partial | full |

### Speed Benchmarks

Tested on Python 3.11, VK Teams corporate instance. 5 rounds per discipline, median values:

```
                          mailru-im-bot    vkworkspace     winner
                          (requests sync)  (httpx2 async)
 Bot Info (self/get)         34 ms            33 ms        ~tie
 Send Text                   82 ms           109 ms        mailru-im-bot
 Send Keyboard               97 ms            90 ms        vkworkspace
 Edit Message                57 ms            44 ms        vkworkspace
 Delete Message              33 ms            38 ms        mailru-im-bot
 Chat Info                   43 ms            42 ms        ~tie
 Send Actions                30 ms            28 ms        vkworkspace
 BURST (10 msgs)           1110 ms           335 ms        vkworkspace (3.3x!)
                          ───────────────────────────────────────────
 Score                        2                4           vkworkspace wins
```

**Key takeaway:** For single sequential requests, both libraries are within network noise (~1 ms difference). But when you need to send multiple messages or handle concurrent users, async wins decisively — **3.3x faster** on burst operations via `asyncio.gather()`.

The framework overhead is **zero** in real conditions. Network latency dominates 99%+ of total time.

## Why async?

VK Teams bots spend 99% of their time waiting for the network. Synchronous frameworks (`requests`) block the entire process on every API call. **vkworkspace** uses `httpx2.AsyncClient` and `asyncio` — while one request waits for a response, the bot handles other messages.

## Features

- **100% async** — `httpx2` + `asyncio`, zero blocking calls, real concurrency
- **Aiogram-like API** — `Router`, `Dispatcher`, `F` magic filters, middleware, FSM
- **Type-safe** — Pydantic v2 models for all API types, full type hints
- **Flexible filtering** — `Command`, `StateFilter`, `ChatTypeFilter`, `CallbackData`, `Reply/Forward/File/Image/Video/Audio/Voice/Sticker/Mention/Sender/URL` filters, regex, magic filters
- **Custom command prefixes** — `Command("start", prefix=("/", "!", ""))` for any prefix style
- **FSM** — Finite State Machine with Memory and Redis storage backends
- **Middleware** — inner/outer middleware pipeline for logging, auth, throttling
- **Text formatting** — `md`, `html` helpers for MarkdownV2/HTML + `FormatBuilder` for offset/length + `split_text` for long messages
- **Markdown from LLMs** — `from_markdown()` converts GFM to what your VK Teams server version renders (per-version dialect files), splits long answers without breaking markup
- **Keyboard builder** — fluent API for inline keyboards with button styles
- **Rate limiter** — built-in request throttling (`rate_limit=5` = max 5 req/sec)
- **Survives outages** — retries on 5xx and network errors, polling that never stops silently, a deadline on every call, a stuck connection pool replaced without a restart
- **«Format error» repaired** — a message the server rejects is resent with fixed HTML, or as plain text
- **Request middleware** — wrap every Bot API call: metrics, audit, your own retry policy
- **Certificates are found, not configured** — the Windows store (machine and user), the system bundle of a Linux image, a bundle mounted into a pod; the Минцифры root ships with the package for machines without it
- **FSM session timeout** — auto-clear abandoned FSM forms after configurable inactivity
- **Proxy support** — route API requests through corporate proxy
- **Edited message routing** — `handle_edited_as_message=True` to process edits as new messages
- **Lifecycle hooks** — `on_startup` / `on_shutdown` for init/cleanup logic
- **Error handlers** — `@router.error()` to catch exceptions from any handler
- **Multi-bot polling** — `dp.start_polling(bot1, bot2)` to poll multiple bots
- **9 event types** — message, edited, deleted, pinned, unpinned, members join/leave, chat info, callbacks
- **Python 3.11 — 3.15**, including the free-threaded (no-GIL) build: the tests run on it too

## Installation

```bash
pip install vkworkspace
```

With Redis FSM storage:

```bash
pip install vkworkspace[redis]
```

With Markdown conversion (`from_markdown`, for LLM answers):

```bash
pip install "vkworkspace[markdown]"
```

## Quick Start

```python
import asyncio
from vkworkspace import Bot, Dispatcher, Router, F
from vkworkspace.filters import Command
from vkworkspace.types import Message

router = Router()

@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer("Hello! I'm your bot.")

@router.message(F.text)
async def echo(message: Message) -> None:
    await message.answer(message.text)

async def main() -> None:
    bot = Bot(token="YOUR_TOKEN", api_url="https://myteam.mail.ru/bot/v1")
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

asyncio.run(main())
```

> **API URL:** Each company has its own VK Teams API endpoint. Check with your IT/integrator for the correct URL. Common examples:
> - `https://myteam.mail.ru/bot/v1` (Mail.ru default)
> - `https://api.teams.yourcompany.ru/bot/v1` (on-premise)
> - `https://agent.mail.ru/bot/v1` (SaaS variant)
>
> Even SaaS deployments may have custom URLs — always verify with your administrator.

## Bot Configuration

```python
bot = Bot(
    token="YOUR_TOKEN",
    api_url="https://myteam.mail.ru/bot/v1",
    timeout=30.0,               # Request timeout (seconds)
    poll_time=60,               # Long-poll timeout (seconds)
    rate_limit=5.0,             # Max 5 requests/sec (None = unlimited)
    proxy="http://proxy:8080",  # HTTP proxy for corporate networks
    parse_mode="HTML",          # Default parse mode for all messages (None = plain text)
    retry_on_5xx=3,             # Retry up to 3 times on 5xx and network errors (None = disabled)
    format_fallback=True,       # Resend a message rejected with «Format error» (False = raise)
    at_least_once=False,        # True = resend after an unknown outcome too (a duplicate is possible)
    verify_ssl=True,            # Trust what the machine trusts (False = insecure, last resort)
    mincifry=True,              # Trust the Минцифры root CA (on-premise VK Teams in Russia)
)
```

### Rate Limiter

Built-in token-bucket rate limiter prevents API throttling:

```python
# Max 10 requests per second — framework queues the rest automatically
bot = Bot(token="TOKEN", api_url="URL", rate_limit=10)
```

### Proxy

Corporate networks often require a proxy. The `proxy` parameter applies only to API calls.
If it is omitted, the **`VKT_PROXY`** environment variable is used (e.g. `VKT_PROXY=http://proxy:9090`):

```python
bot = Bot(
    token="TOKEN",
    api_url="https://api.internal.corp/bot/v1",
    proxy="http://corp-proxy.internal:3128",
)
```

### Retries

A failed call is repeated with a growing pause — up to 1s, 2s, 4s (max 8s). Each pause is slightly random, so that many bots do not return to the server at the same instant:

```python
bot = Bot(token="TOKEN", api_url="URL", retry_on_5xx=3)   # 3 retries (default)
bot = Bot(token="TOKEN", api_url="URL", retry_on_5xx=None) # Disabled
```

| What happened | Repeated for |
|---|---|
| HTTP 5xx other than 504; `"Server error"` | every method |
| The request was not sent: connection, proxy or pool error | every method |
| The outcome is unknown: read timeout, «Server disconnected without sending a response», HTTP 504 (the gateway stopped waiting for the server), `"Request timed out"` | every method except `sendText`, `sendTextWithDeeplink`, `sendFile`, `sendVoice`, `createChat`, `threads/add` — a repeat could create a duplicate |

A creating method with an unknown outcome raises `VKTeamsOutcomeUnknown` (see [Errors](#errors)). `answerCallbackQuery` is called once, without retries: its `queryId` is single-use, and acknowledging a press a few seconds later is pointless.

Rather a message twice than never? Turn on `at_least_once`:

```python
bot = Bot(token="TOKEN", api_url="URL", at_least_once=True)
```

Then `send_text`, `send_text_with_deeplink`, `send_file` and `send_voice` are repeated after an unknown outcome too (HTTP 504, read timeout, dropped connection, `"Request timed out"`), within `retry_on_5xx` and the deadline of the call. A message may arrive twice: the server has no protection against duplicates, and `request_id` does not provide one. `create_chat` and `threads_add` are never repeated after an unknown outcome. If the retries run out and the outcome is still unknown, `VKTeamsOutcomeUnknown` is raised.

Retries stay within the deadline of the call (below): when there is no time left for another attempt, the call fails.

### Network failures

The bot recovers from a network outage on its own, without a restart and without settings:

- **Polling never stops on an error** — a network one, or HTTP 404 / 5xx from the server. It retries with a pause of up to 1s → 5s, logs every failed attempt as a `WARNING` and every 10th in a row as an `ERROR` with the time without events.
- **A stuck handler does not stop the bot.** Every update is handled in its own task (see [Dispatcher](#dispatcher)).
- **Every call has a deadline that covers all its retries:** `timeout + 25` seconds, `poll_time + timeout + 25` for a long-poll. File uploads and downloads have no overall deadline — they take as long as the file needs.
- **The long-poll has a connection pool of its own.** Sends that hang on the server and fill the main pool do not keep `events/get` waiting for a connection.
- **A stuck connection pool is replaced.** Behind an HTTP proxy a failed TLS handshake leaves a connection the HTTP client never frees; after enough of them every request waits for a free connection forever. The bot notices and switches to a fresh pool; calls in flight finish on the old one.
- **Who answers behind a proxy.** `python scripts/check_proxy.py https://<server>/bot/v1/self/get --proxy http://<proxy>:<port>` — standard library only, no token: the proxy's answer to `CONNECT`, the certificate the bot sees through the tunnel (issuer, validity, whether this machine's trust store accepts it) and the headers of the server's answer. If the certificate is issued by the proxy's own CA, the proxy decrypts the traffic and can answer requests itself, for example with `504`.

### Errors

Any failure of a call — network, HTTP, the server's answer — is raised by a `Bot` method as a `VKWorkspaceError`:

```python
from vkworkspace.exceptions import (
    VKTeamsAPIError, VKTeamsHTTPError, VKTeamsNetworkError, VKTeamsOutcomeUnknown,
)

try:
    await bot.send_text(chat_id, "Hello")
except VKTeamsOutcomeUnknown:      # the request may have arrived, no answer came
    ...                            # do not resend blindly: check the chat first
except VKTeamsAPIError as e:       # the server answered ok=false
    print(e.method, e.message)     # "messages/sendText", "Permission denied"
except VKTeamsNetworkError as e:   # no answer: connection, proxy, TLS, timeout
    print(e.message, e.original)   # "ReadTimeout", the httpx2 exception
except VKTeamsHTTPError as e:      # HTTP 4xx / 5xx from a gateway
    print(e.status_code, e.details)  # 504, "612 ms; Server: angie; …"
```

`VKTeamsOutcomeUnknown` is raised by the methods that create something new (`send_text`, `send_text_with_deeplink`, `send_file`, `send_voice`, `create_chat`, `threads_add`) after a read timeout, a dropped connection, HTTP 504, `"Request timed out"` or the deadline of the call. The library does not repeat such a call, so as not to create a duplicate. The exception is also the class it came from — `VKTeamsNetworkError`, `VKTeamsHTTPError` (504) or `VKTeamsAPIError` — so the `except` clauses above work without it; the fields are the same: `method`, `message`, `original`.

The HTTP client is an implementation detail: catch the library's types, not `httpx2.*`. The original `httpx2` exception is kept on `.original`. A proxy's page instead of a Bot API answer (HTTP 200 with HTML) is a `VKTeamsNetworkError` too. Downloads — `download_file`, `InputFile.from_url` — raise `FileDownloadError`.

`VKTeamsHTTPError.details` says who answered: the time of the call, the headers that name the server or proxy (`Server`, `Via`, `X-Squid-Error`, `X-Cache`, `X-Cache-Lookup`, `Proxy-Agent`, `Content-Type`) and the start of the body, with the token masked. The same goes into the exception text and into the retry warning: `HTTP 504 (612 ms; Server: angie; Content-Type: text/html; body: '<html>…')`. It tells whether the server itself or a proxy between the bot and the server returned the error.

### Request middleware

Wrap every Bot API call — metrics, audit, your own retry policy:

```python
@bot.request_middleware
async def timing(make_request, endpoint, params, files):
    started = time.monotonic()
    try:
        return await make_request(endpoint, params, files)
    finally:
        metrics.observe(endpoint, time.monotonic() - started)
```

The middleware sees one logical call; the built-in retries happen inside `make_request`. `params` holds the bot token under `"token"`.

### «Format error» is repaired

When the server rejects a message with «Format error», the bot resends it instead of raising:

1. HTML is rebuilt by [`from_html`](#markdown--vk-teams-llm-answers) — unclosed tags, a stray `<` or `&`, nesting the server does not render;
2. if that is rejected too (or the message is MarkdownV2), the text goes without markup.

Where the text without markup comes from: for a message passed as a `Text` tree — from the tree (`as_plain()`): links as `text (url)`, list items with `•`, no asterisks or brackets. A ready MarkdownV2 string has no tree, so only its escaping is removed and the markup characters stay. Formatted text is better passed as a tree.

The user gets the message, the log gets a `WARNING` with the original text. `Bot(format_fallback=False)` turns it off.

### SSL verification (Минцифры / private CA)

With `verify_ssl=True` (default) the bot trusts what the machine it runs on trusts. Certificates are **found**, not configured:

| Where the CA certificate is | Found by |
|---|---|
| Windows — machine store, current user's store, group policy | the OS verifies the certificate itself (httpx2) |
| macOS keychain | the OS verifies the certificate itself (httpx2) |
| Linux image with a rebuilt system bundle: Debian / Ubuntu, Alpine, RHEL / Fedora / RedOS | OpenSSL system store (httpx2) |
| `SSL_CERT_FILE` / `SSL_CERT_DIR` — e.g. a bundle mounted into a Kubernetes pod | httpx2 |
| Copied into `/usr/local/share/ca-certificates`, `/etc/pki/ca-trust/source/anchors` and the like, but `update-ca-certificates` / `update-ca-trust` was not run | vkworkspace |
| A `.cer` file in such a directory — Debian's `update-ca-certificates` skips the extension even when it is run; a binary (DER) `.cer` is skipped on Alpine too | vkworkspace |
| A file mounted into `/etc/ssl/certs` without a hash link | vkworkspace |
| `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` | vkworkspace |
| A Python built elsewhere (uv, pyenv, conda) that does not know the distribution's bundle path | httpx2 + vkworkspace |

So a **Минцифры** root that is already in the image, in the Windows store or in a mounted bundle works with no settings. To see what was found on a machine:

```bash
python -c "from vkworkspace.client.ssl_utils import describe_trust; print(describe_trust())"
```

For machines that do not have it, the Минцифры root ships with the package — one switch, whichever is handier:

```python
bot = Bot(token="TOKEN", api_url="URL", mincifry=True)          # flag
bot = Bot(token="TOKEN", api_url="URL", verify_ssl="mincifry")  # same thing
# or without touching code:  VKT_MINCIFRY=1
```

Other cases:

```python
from vkworkspace import Bot, make_ssl_context

bot = Bot(..., verify_ssl="/certs/corp-ca.pem")      # private corporate CA, on top of the defaults
bot = Bot(..., verify_ssl=make_ssl_context(system_store=False, cafile="/certs/only-this.pem"))  # nothing but this CA
bot = Bot(..., verify_ssl=False)                      # last resort, insecure
```

A verification failure raises `SSLVerificationError`; its text says whether the Минцифры root was found on the machine and what to do.

### Users & mentions

`user_id` → name → mention, and back:

```python
# user_id -> name / mention
user = await bot.get_user("ivanov@company.ru")
user.full_name                                   # "Иван Иванов"
user.mention                                     # "@[ivanov@company.ru]"
await bot.get_user_name("ivanov@company.ru")     # "Иван Иванов"

# nick -> user_id (for bots: numeric ID from the avatar URL)
info = await bot.get_user("alert_bot")
info.user_id, info.is_bot

# mention -> user_id (incoming message)
@router.message(F.mentions)
async def on_mention(message: Message):
    message.mentioned_user_ids                   # ["petrov@company.ru"]
    who = message.mentions[0]
    who.user_id, who.full_name, who.mention
    await message.answer(f"{message.from_user.mention}, принял")
```

`full_name` / `mention` / `mention_md` are available on every user-like object
(`message.from_user`, `message.mentions[i]`, chat members, `bot.get_me()`).
A mention in the caption of a file is in `mentions` and `MentionFilter` too: VK Teams sends it
not as a part of its own but only in the caption's formatting, so such a mention has an id and no name.
`get_user` results are cached per bot — `cache=False` to bypass, `bot.clear_user_cache()` to reset.

### Downloading files (aiogram-style)

Grab files the user sent you straight off the `Message`:

```python
@router.message(F.files)
async def on_file(message: Message):
    data = await message.download()               # -> bytes
    path = await message.download("/downloads/")  # -> Path (server filename)
    await message.download("/tmp/report.pdf")     # exact path
    paths = await message.download_all("/downloads/")  # all attachments -> list[Path]

    # or off an individual attachment / via the bot
    await message.files[0].download("/downloads/")
    await bot.download(message.files[0])
```

Lower-level, by ID or URL:

```python
data = await bot.download_file(file_id)                 # -> bytes
path = await bot.download_file(file_id, "/downloads/")  # -> Path (server filename)
await bot.download_file_by_url(url)                     # already have the URL
```

> **Why downloads used to 500:** the signed URL's `token` contains a `:`.
> Passing it via `httpx`/`requests` `params=` percent-encodes it to `%3A` and
> the file host answers **HTTP 500**. These methods append the token to the URL
> string, so it is sent verbatim (like `curl`).

### Default Parse Mode

`parse_mode` can be set in **two places** — globally on `Bot`, or per-message on `answer()` / `reply()` / `send_text()`:

```python
from vkworkspace.enums import ParseMode

# ── 1. Global default on Bot ──────────────────────────────────────
# Applies to ALL send_text / answer / reply / edit_text / send_file
bot = Bot(
    token="TOKEN",
    api_url="https://myteam.mail.ru/bot/v1",
    parse_mode=ParseMode.HTML,  # or ParseMode.MARKDOWNV2
)

# parse_mode="HTML" is sent automatically — no need to pass it
await message.answer(f"{html.bold('Hello')}, world!")

# ── 2. Override per message ───────────────────────────────────────
await message.answer("*bold*", parse_mode=ParseMode.MARKDOWNV2)

# ── 3. Disable for a single message ──────────────────────────────
await message.answer("plain text", parse_mode=None)
```

> **Tip:** IDE autocomplete works — type `parse_mode=ParseMode.` and your editor will suggest `HTML` and `MARKDOWNV2`.

### Debug Logging

One-liner to see all API calls and events:

```python
import vkworkspace
vkworkspace.enable_debug()
```

Output:
```
14:32:01 [vkworkspace.client.bot] DEBUG: → self/get
14:32:01 [vkworkspace.client.bot] DEBUG: ← self/get 200 (0.142s)
14:32:02 [vkworkspace.dispatcher.dispatcher] DEBUG: Event: message from user@example.com
```

## Dispatcher

```python
dp = Dispatcher(
    storage=MemoryStorage(),            # FSM storage (default: MemoryStorage)
    fsm_strategy="user_in_chat",        # FSM key strategy
    handle_edited_as_message=False,     # Route edits to @router.message handlers
)

# Lifecycle hooks
@dp.on_startup
async def on_start():
    print("Bot started!")

@dp.on_shutdown
async def on_stop():
    print("Bot stopped!")

# Include routers
dp.include_router(router)
dp.include_routers(admin_router, user_router)

# Start polling (supports multiple bots)
await dp.start_polling(bot)
await dp.start_polling(bot1, bot2, skip_updates=True)
```

Every update is handled in its own task, so a slow or stuck handler never delays polling or other chats. Updates of **one chat** are still handled one at a time, in arrival order — FSM steps and a button press after a message do not race. A handler running longer than 60 seconds stops holding back the next updates of its chat, so a handler that never returns does not silence the chat.

```python
await dp.start_polling(
    bot,
    handle_as_tasks=True,          # default; False = handle inside the polling loop, one by one
    tasks_concurrency_limit=50,    # at most 50 handlers running per bot (default: no limit)
    tasks_shutdown_timeout=10,     # on stop, wait this long for running handlers (default 10s)
)
```

### Edited Message Routing

When `handle_edited_as_message=True`, edited messages are routed to `@router.message` handlers instead of `@router.edited_message`. Useful when you don't need to distinguish between new and edited messages:

```python
dp = Dispatcher(handle_edited_as_message=True)

# This handler fires for BOTH new and edited messages
@router.message(F.text)
async def handle_text(message: Message) -> None:
    await message.answer(f"Got: {message.text}")
```

## Router & Event Types

```python
router = Router(name="my_router")

# All 9 supported event types:
@router.message(...)              # New message
@router.edited_message(...)       # Edited message
@router.deleted_message(...)      # Deleted message
@router.pinned_message(...)       # Pinned message
@router.unpinned_message(...)     # Unpinned message
@router.new_chat_members(...)     # Users joined
@router.left_chat_members(...)    # Users left
@router.changed_chat_info(...)    # Chat info changed
@router.callback_query(...)       # Button clicked

# Error handler — catches exceptions from any handler
@router.error()
async def on_error(event, error: Exception) -> None:
    print(f"Error: {error}")

# Sub-routers for modular code
admin_router = Router(name="admin")
user_router = Router(name="user")
main_router = Router()
main_router.include_routers(admin_router, user_router)
```

## Filters

### Command Filter

```python
from vkworkspace.filters import Command

# Basic
@router.message(Command("start"))
@router.message(Command("help", "info"))     # Multiple commands

# Custom prefixes
@router.message(Command("start", prefix="/"))           # Only /start
@router.message(Command("menu", prefix=("/", "!", ""))) # /menu, !menu, menu

# Regex commands
import re
@router.message(Command(re.compile(r"cmd_\d+")))        # /cmd_1, /cmd_42, ...

# Access command arguments in handler
@router.message(Command("ban"))
async def ban_user(message: Message, command: CommandObject) -> None:
    user_to_ban = command.args  # Text after "/ban "
    await message.answer(f"Banned: {user_to_ban}")
```

`CommandObject` injected into handler:
- `prefix` — matched prefix (`"/"`, `"!"`, etc.)
- `command` — command name (`"ban"`)
- `args` — arguments after command (`"user123"`)
- `raw_text` — full message text
- `match` — `re.Match` if regex pattern was used

### Magic Filter (F)

```python
from vkworkspace import F

@router.message(F.text)                              # Has text
@router.message(F.text == "hello")                   # Exact match
@router.message(F.text.startswith("hi"))             # String methods
@router.message(F.from_user.user_id == "admin@co")   # Nested attrs
@router.message(F.chat.type == "private")            # Private chat
@router.message(F.chat.type.in_(["private", "group"]))
@router.callback_query(F.callback_data == "confirm")
```

### State Filter

```python
from vkworkspace.filters.state import StateFilter

@router.message(StateFilter(Form.name))     # Specific state
@router.message(StateFilter("*"))           # Any state (non-None)
@router.message(StateFilter(None))          # No state (default)
```

### Other Filters

```python
from vkworkspace.filters import (
    CallbackData, CallbackDataRegexpFilter, ChatTypeFilter, RegexpFilter,
    ReplyFilter, ForwardFilter, RegexpPartsFilter,
    FileFilter, ImageFilter, VideoFilter, AudioFilter, VoiceFilter, StickerFilter,
    MentionFilter, SenderFilter, URLFilter,
)

# Callback data
@router.callback_query(CallbackData("confirm"))
@router.callback_query(CallbackData(re.compile(r"^action_\d+$")))

# Callback data regex with captured groups
@router.callback_query(CallbackDataRegexpFilter(r"^order:(\d+)$"))
async def on_order(query, regexp_match) -> None:
    order_id = regexp_match.group(1)

# Chat type
@router.message(ChatTypeFilter("private"))
@router.message(ChatTypeFilter(["private", "group"]))

# Regex on message text
@router.message(RegexpFilter(r"\d{4}"))

# Reply / Forward detection
@router.message(ReplyFilter())       # Message is a reply
@router.message(ForwardFilter())     # Message contains forwards

# Regex on reply/forward text
@router.message(RegexpPartsFilter(r"urgent|asap"))
async def on_urgent(message: Message, regexp_parts_match) -> None:
    await message.answer("Forwarded message contains urgent text!")

# Attachments by kind
@router.message(FileFilter())     # any file
@router.message(ImageFilter())    # image only
@router.message(VideoFilter())    # video only
@router.message(AudioFilter())    # audio only
@router.message(VoiceFilter())    # voice message
@router.message(StickerFilter()) # sticker

# Mentions — any or specific user
@router.message(MentionFilter())                # any @mention
@router.message(MentionFilter("alice@corp"))    # mention of specific user

# Sender — single user or list
@router.message(SenderFilter("admin@corp"))
@router.message(SenderFilter(["alice@corp", "bob@corp"]))

# URL detection (http/https/www) → captured into kwargs
@router.message(URLFilter())
async def on_url(message: Message, url: str) -> None:
    await message.answer(f"Found link: {url}")

# Combine filters with &, |, ~
@router.message(ChatTypeFilter("private") & Command("secret"))
@router.message(SenderFilter("admin@corp") & ImageFilter())
```

### Custom Filters

```python
from vkworkspace.filters.base import BaseFilter

class IsAdmin(BaseFilter):
    async def __call__(self, event, **kwargs) -> bool:
        admins = await event.bot.get_chat_admins(event.chat.chat_id)
        return any(a.user_id == event.from_user.user_id for a in admins)

@router.message(IsAdmin())
async def admin_only(message: Message) -> None:
    await message.answer("Admin panel")
```

## Text Formatting

VK Teams supports MarkdownV2 and HTML formatting. Use the `md` and `html` helpers to build formatted messages safely:

```python
from vkworkspace.utils.text import md, html, split_text

# ── MarkdownV2 ──
text = f"{md.bold('Status')}: {md.escape(user_input)}"
await message.answer(text, parse_mode="MarkdownV2")

md.bold("text")            # *text*
md.italic("text")          # _text_
md.underline("text")       # __text__
md.strikethrough("text")   # ~text~
md.code("x = 1")           # `x = 1`
md.pre("code", "python")   # ```python\ncode\n```
md.link("Click", "https://example.com")  # [Click](https://example.com)
md.quote("quoted text")    # >quoted text
md.mention("user@company.ru")  # @\[user@company\.ru\]
md.escape("price: $100")   # Escapes special chars

# ── HTML ──
text = f"{html.bold('Status')}: {html.escape(user_input)}"
await message.answer(text, parse_mode="HTML")

html.bold("text")           # <b>text</b>
html.italic("text")         # <i>text</i>
html.underline("text")      # <u>text</u>
html.strikethrough("text")  # <s>text</s>
html.code("x = 1")          # <code>x = 1</code>
html.pre("code", "python")  # <pre><code class="python">code</code></pre>
html.link("Click", "https://example.com")  # <a href="...">Click</a>
html.quote("quoted text")   # <blockquote>quoted text</blockquote>
html.mention("user@company.ru")  # @[user@company.ru]
html.ordered_list(["a", "b"])    # <ol><li>a</li><li>b</li></ol>
html.unordered_list(["a", "b"]) # <ul><li>a</li><li>b</li></ul>

# ── Split long text ──
# VK Teams may lag on messages > 4096 chars; split_text breaks them up
for chunk in split_text(long_text):
    await message.answer(chunk)

# Custom limit
for chunk in split_text(long_text, max_length=2000):
    await message.answer(chunk)
```

### Text Builder (aiogram-style)

Composable formatting nodes with auto-escaping. A tree goes straight into `answer`, `reply`, `edit_text`, `send_text` and the caption of `send_file`, and is rendered for the parse mode of the call or of the bot; with neither set — as HTML:

```python
from vkworkspace.utils.text import Text, Bold, Italic, Code, Link, Pre, Quote, Mention

# Compose text from nodes — strings are auto-escaped
content = Text(
    Bold("Order #42"), "\n",
    "Status: ", Italic("processing"), "\n",
    "Total: ", Code("$99.99"),
)
await message.answer(content)               # the bot's parse_mode, or HTML without one

# Nesting works
content = Bold(Italic("bold italic"))           # <b><i>bold italic</i></b>

# Operator chaining
content = "Hello, " + Bold("World") + "!"      # Text node
await message.answer(content)

# Render as MarkdownV2 instead
await message.answer(content, parse_mode="MarkdownV2")

# Strings for your own use
content.as_html(), content.as_markdown(), content.as_plain()
```

Available nodes: `Text`, `Bold`, `Italic`, `Underline`, `Strikethrough`, `Code`, `Pre`, `Link`, `Mention`, `Quote`, `OrderedList`, `UnorderedList`, `Raw`

Every node also has `as_plain()` (no markup, for `parse_mode=None`) and `split()` (see below).

> **Warning:** Do not mix string helpers (`md.*` / `html.*`) with node builder — raw strings inside nodes get auto-escaped, so `Text(md.bold("x"))` produces literal `*x*`, not bold. Use `Bold("x")` instead.

> **Monospace:** a backtick typed inside a plain string is **literal text** — the builder escapes it, so `` Text("use `x` here") `` shows the backticks as characters. Monospace is the node: `Text("use ", Code("x"), " here")`; multi-line — `Pre("...", language="python")`. Special characters inside `Code` / `Pre` are escaped for you — VK Teams requires escaping inside code too.

### Markdown → VK Teams (LLM answers)

LLMs answer in Markdown: `**bold**`, `` `code` ``, fenced blocks, lists, tables. `from_markdown()` turns it into a node tree that renders to what **your** VK Teams server accepts — a style the server does not render becomes plain text, not a «Format error»:

```python
from vkworkspace.formatting import from_markdown   # pip install "vkworkspace[markdown]"

doc = from_markdown(llm_answer)

# long answers: split between blocks and lines, never inside markup
for part in doc.split("MarkdownV2"):
    await message.answer(part, parse_mode="MarkdownV2")
```

| Markdown | Sent as |
|---|---|
| `**bold**`, `# Heading` | bold |
| `` `code` ``, ```` ```python ```` | inline code / code block, every special character inside escaped |
| `@[user_id]` | mention |
| `> quote` | quote |
| `*italic*`, `~~strike~~`, `[text](url)`, lists | markup where the dialect says the server renders it, otherwise `italic`, `~strike~`, `text (url)`, `• item` / `1. item` |
| table | monospace block with aligned columns |
| code block inside a quote or a list | each line as inline code (a block there is a «Format error») |
| raw HTML | text |

The LLM writes HTML instead (`<b>`, `<i>`, `<br>`, sometimes `` `code` `` in backticks)? `from_html()` builds the same tree from it — standard library only, nothing to install:

```python
from vkworkspace.formatting import from_html

doc = from_html(llm_html)   # <br> → line break, `x` → code, <pre> in a quote → code lines
await message.answer(doc, parse_mode="HTML")
```

Tags VK Teams has become their nodes, `<p>` / `<div>` / headings start a line, a table becomes a monospace block, unknown tags keep their text, a stray `<` stays text. `split()`, `as_plain()` and dialects work the same.

**Dialects — one file per server version.** What a VK Teams server renders differs between releases, so the rules live in TOML files: which styles work in MarkdownV2 and HTML, the escaping, the markup templates, the plain-text fallbacks.

| Dialect | |
|---|---|
| `vkteams-25.4` | default for `from_markdown`. VK WorkSpace On-Premise 25.4, every style checked live on a 25.4.3p server in MarkdownV2 and HTML. `)` in a MarkdownV2 link URL is escaped; lists become list markup when every item is one line and numbering starts at 1. Inline code is wrapped in bold — the clients draw it almost like plain text |
| `vkteams-docs` | default for hand-built nodes. Everything the Bot API docs describe, as markup |

```python
from_markdown(text, dialect="vkteams-docs")             # trust the docs
from_markdown(text, dialect="/etc/bot/vkteams-26.3.toml")
doc.as_markdown(dialect="vkteams-docs")                 # override at render time
Italic("x").as_markdown(dialect="vkteams-25.4")         # "x"
# for the whole app: VKT_DIALECT=vkteams-docs (a name or a path)
```

Which release is your server? The web host serves the client config without login: `https://<web host>/myteam-config.json` (the host of your web client / profile links). `api-version` and the client builds it hands out (`apps.win_x64.full_version`, e.g. `25.4.3.78298`) give the server release — the desktop client's «About» shows only the client's own version.

A newer server is a small file that extends a known one and lists what changed:

```toml
# vkteams-26.3.toml
extends = "vkteams-25.4"

[support]
italic = { markdownv2 = "yes", html = "yes" }
link   = { html = "yes" }
```

The full format — support matrix, `[exclusive]` style pairs, escaping, templates, fallbacks, `[highlight]`, `max_length` — is documented in [`vkteams-docs.toml`](https://github.com/TimmekHW/vkworkspace/blob/main/vkworkspace/formatting/dialects/vkteams-docs.toml).

### Format Builder (offset/length)

VK Teams also supports formatting via the `format` parameter — a JSON dict with offset/length ranges instead of markup. `FormatBuilder` makes it easy:

```python
from vkworkspace.utils import FormatBuilder

# By offset/length
fb = FormatBuilder("Hello, World! Click here.")
fb.bold(0, 5)                               # "Hello" bold
fb.italic(7, 6)                              # "World!" italic
fb.link(14, 10, url="https://example.com")   # "Click here" as link
await bot.send_text(chat_id, fb.text, format_=fb.build())

# By substring (auto-find offset)
fb = FormatBuilder("Order #42 is ready! Visit https://shop.com")
fb.bold_text("Order #42")
fb.italic_text("ready")
fb.link_text("https://shop.com", url="https://shop.com")
await bot.send_text(chat_id, fb.text, format_=fb.build())
```

Supported styles: `bold`, `italic`, `underline`, `strikethrough`, `link`, `mention`, `inline_code`, `pre`, `ordered_list`, `unordered_list`, `quote`. All methods support chaining.

## Inline Keyboards

```python
from vkworkspace.utils.keyboard import InlineKeyboardBuilder
from vkworkspace.enums import ButtonStyle

builder = InlineKeyboardBuilder()
builder.button(text="Yes", callback_data="confirm", style=ButtonStyle.PRIMARY)
builder.button(text="No", callback_data="cancel", style=ButtonStyle.ATTENTION)
builder.button(text="Maybe", callback_data="maybe")
builder.adjust(2, 1)  # Row 1: 2 buttons, Row 2: 1 button

await message.answer("Are you sure?", inline_keyboard_markup=builder.as_markup())

# Copy & modify
builder2 = builder.copy()
builder2.button(text="Extra", callback_data="extra")
```

## FSM (Finite State Machine)

```python
from vkworkspace.fsm import StatesGroup, State, FSMContext
from vkworkspace.filters.state import StateFilter
from vkworkspace.fsm.storage.memory import MemoryStorage

class Form(StatesGroup):
    name = State()
    age = State()

@router.message(Command("start"))
async def start(message: Message, state: FSMContext) -> None:
    await state.set_state(Form.name)
    await message.answer("What is your name?")

@router.message(StateFilter(Form.name), F.text)
async def process_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text)
    await state.set_state(Form.age)
    await message.answer("How old are you?")

@router.message(StateFilter(Form.age), F.text)
async def process_age(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await message.answer(f"Name: {data['name']}, Age: {message.text}")
    await state.clear()

# Storage backends
dp = Dispatcher(storage=MemoryStorage())          # In-memory (dev)

from vkworkspace.fsm.storage.redis import RedisStorage
dp = Dispatcher(storage=RedisStorage())           # Redis (prod)
```

FSMContext methods:
- `await state.get_state()` — current state (or `None`)
- `await state.set_state(Form.name)` — transition to state
- `await state.get_data()` — get stored data dict
- `await state.update_data(key=value)` — merge into data
- `await state.set_data({...})` — replace data entirely
- `await state.clear()` — clear state and data

### FSM Session Timeout

Prevent users from getting stuck in abandoned FSM forms. When enabled, the middleware automatically clears expired FSM sessions:

```python
dp = Dispatcher(
    storage=MemoryStorage(),
    session_timeout=300,  # 5 minutes — clear FSM if user is inactive
)
```

If a user starts a form and doesn't finish within 5 minutes, the next message clears the state and goes through as a normal message — no more "Enter your age" after 3 days of silence.

Disabled by default (`session_timeout=None`).

## Custom Middleware

```python
from vkworkspace import BaseMiddleware

class LoggingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        print(f"Event from: {event.from_user.user_id}")
        result = await handler(event, data)
        print(f"Handled OK")
        return result

class ThrottleMiddleware(BaseMiddleware):
    def __init__(self, delay: float = 1.0):
        self.delay = delay
        self.last: dict[str, float] = {}

    async def __call__(self, handler, event, data):
        import time
        uid = getattr(event, "from_user", None)
        uid = uid.user_id if uid else "unknown"
        now = time.monotonic()
        if now - self.last.get(uid, 0) < self.delay:
            return None  # Skip handler — too fast
        self.last[uid] = now
        return await handler(event, data)

# Register on specific event observer
router.message.middleware.register(LoggingMiddleware())
router.message.middleware.register(ThrottleMiddleware(delay=0.5))
router.callback_query.middleware.register(LoggingMiddleware())
```

## Message Methods

```python
# In handler:
await message.answer("Hello!")                                # Send to same chat
await message.reply("Reply to you!")                          # Reply to this message
await message.edit_text("Updated text")                       # Edit this message
await message.delete()                                        # Delete this message
await message.pin()                                           # Pin this message
await message.unpin()                                         # Unpin this message
await message.answer_file(file=InputFile("photo.jpg"))        # Send file
await message.answer_voice(file=InputFile("audio.ogg"))       # Send voice
```

## Bot API Methods

```python
bot = Bot(token="TOKEN", api_url="URL")

# Self
await bot.get_me()

# Messages
await bot.send_text(chat_id, "Hello!", parse_mode="HTML")
await bot.send_text(chat_id, "Hi", reply_msg_id=msg_id)               # Reply
await bot.send_text(chat_id, "Hi", reply_msg_id=[id1, id2])           # Multi-reply
await bot.send_text(chat_id, "Hi", forward_chat_id=cid, forward_msg_id=mid)  # Forward
await bot.send_text(chat_id, "Hi", request_id="unique-123")           # requestId; no protection against duplicates
await bot.send_text_with_deeplink(chat_id, "Open", deeplink="payload")  # Deeplink
await bot.edit_text(chat_id, msg_id, "Updated")
await bot.delete_messages(chat_id, msg_id)
await bot.send_file(chat_id, file=InputFile("photo.jpg"), caption="Look!")
await bot.send_voice(chat_id, file=InputFile("voice.ogg"))
await bot.answer_callback_query(query_id, "Done!", show_alert=True)

# Chat management
await bot.get_chat_info(chat_id)
await bot.get_chat_admins(chat_id)
await bot.get_chat_members(chat_id)                # one page: {"members": [...], "cursor": ...}
async for member in bot.iter_chat_members(chat_id):  # every member, pages are fetched as needed
    ...
await bot.get_blocked_users(chat_id)
await bot.get_pending_users(chat_id)
await bot.set_chat_title(chat_id, "New Title")
await bot.set_chat_about(chat_id, "Description")
await bot.set_chat_rules(chat_id, "Rules")
await bot.set_chat_avatar(chat_id, file=InputFile("avatar.png"))
await bot.block_user(chat_id, user_id, del_last_messages=True)
await bot.unblock_user(chat_id, user_id)
await bot.resolve_pending(chat_id, approve=True, user_id=uid)
await bot.add_chat_members(chat_id, members=[uid1, uid2])              # Add members
await bot.delete_chat_members(chat_id, members=[uid1, uid2])           # Remove members
# create_chat — myteam / on-premise only; may be disabled on your installation.
# If "ok": false / 404 — ask integrators to enable chats/createChat for your bot.
resp = await bot.create_chat(name="Incident #42", members=[uid1, uid2])  # → {"ok": true, "sn": "..."}
await bot.pin_message(chat_id, msg_id)
await bot.unpin_message(chat_id, msg_id)
await bot.send_actions(chat_id, "typing")

# Files
await bot.get_file_info(file_id)

# Threads
thread = await bot.threads_add(chat_id, msg_id)   # thread.thread_id — the thread's own chat ID
await bot.threads_autosubscribe(chat_id, enable=True, with_existing=True)
```

## Threads

VK Teams threads work differently from Telegram topics — each thread gets its
own **chat ID**.  Thread messages arrive as ordinary `newMessage` events but
with `parent_topic` set.

```python
# Create a thread under a message
thread = await bot.threads_add(chat_id, msg_id)
# thread.thread_id = "XXXXXXX@chat.agent" — the new thread's own chat ID

# Enable autosubscribe so the bot receives thread replies
await bot.threads_autosubscribe(chat_id, enable=True)

# Reply into a thread (convenience method)
@router.message(Command("discuss"))
async def start_thread(message: Message):
    await message.answer_thread("Let's discuss here!")

# Handle messages sent inside a thread
@router.message(F.is_thread_message)
async def on_thread_msg(message: Message):
    # message.chat.chat_id          = thread's own chat ID
    # message.thread_root_chat_id   = original group/channel chat ID
    # message.thread_root_message_id = root message ID (int)
    await message.answer("Saw your thread reply!")
```

> **Channel comments are thread messages.**
> When a bot is added to a channel it automatically receives all post comments
> as `newMessage` events with `is_thread_message == True` and
> `thread_root_chat_id` equal to the channel's chat ID — no extra subscription needed.

## Handler Dependency Injection

Handlers receive only the parameters they declare. The framework inspects the signature and injects available values:

```python
@router.message(Command("info"))
async def full_handler(
    message: Message,              # The message object
    bot: Bot,                      # Bot instance
    state: FSMContext,             # FSM context (if storage configured)
    command: CommandObject,        # Parsed command (from Command filter)
    raw_event: dict,               # Raw VK Teams event dict
    event_type: str,               # "message", "callback_query", etc.
) -> None:
    ...

# Minimal — only take what you need
@router.message(F.text)
async def simple(message: Message) -> None:
    await message.answer(message.text)
```

## Mini-Apps + Bots

VK Teams mini-apps (WebView apps inside the client) **cannot send notifications or messages** to users. The official recommendation is to use a bot as the notification channel.

Typical pattern:

1. Bot sends a message with a **mini-app link** (with parameters for deep-linking)
2. Mini-app opens, identifies the user via `GetSelfId` / `GetAuth` (JS Bridge)
3. Mini-app communicates with its own backend (can be the same server as the bot)
4. For notifications back to the user — the **bot sends messages** via the Bot API

```python
# Bot sends a deep-link to a mini-app
miniapp_url = "https://u.myteam.mail.ru/miniapp/my-app-id?order=42"
await message.answer(
    f"Open your order: {miniapp_url}",
)
```

> Mini-apps are registered via **Metabot** (`/newapp`) — the same bot used for bot management (`/newbot`).

## Versioning and compatibility

The project follows [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

- **Public API** — everything importable from `vkworkspace` and its submodules whose name does not start with an underscore, and everything described in this README. Names with a leading underscore are internal and may change in any release. One exception: `bot._session` is the supported way to give the bot your own HTTP client (`httpx2.AsyncClient`), for example in tests.
- **A breaking change** is removing or renaming a public name, changing a signature, or changing default behaviour. It ships only in a major version and is described in the "Upgrading" section of the [CHANGELOG](CHANGELOG.md).
- **Not part of the API**: the text of exceptions and log messages, object `repr`s, the exact pauses between retries.
- **Deprecation**: anything to be removed first emits a `DeprecationWarning` naming its replacement — for at least one minor version — and is removed no earlier than the next major.
- **Python**: the versions CPython itself supports (3.11–3.15 today). Support for a Python version is dropped only in a minor or major release.
- **Vulnerabilities**: see [SECURITY.md](SECURITY.md) for how to report one.

## Testing

The project includes two types of tests:

### Unit Tests (mocked)

```bash
uv sync --all-extras        # the project, every extra, test + lint + typing tools
uv run pytest tests/test_bot_api.py -v
```

Without uv: `pip install -e ".[all]" --group dev` (pip 25.1 or newer).

98 tests covering all Bot API methods and FSM with mocked HTTP transport — no real API calls.

### Live API Tests

Run against a real VK Teams instance to verify all methods work in your environment:

```bash
python tests/test_bot_live.py \
    --token "YOUR_BOT_TOKEN" \
    --api-url "https://myteam.mail.ru/bot/v1" \
    --chat "GROUP_CHAT_ID"
```

Or via environment variables:

```bash
export VKWS_TOKEN="..."
export VKWS_API_URL="https://myteam.mail.ru/bot/v1"
export VKWS_CHAT_ID="12345@chat.agent"
python tests/test_bot_live.py
```

The live test sends real messages, tests all endpoints, and cleans up after itself. Methods unsupported on your installation (e.g. threads) are automatically skipped.

## Examples

**[Full examples guide](https://github.com/TimmekHW/vkworkspace/blob/main/examples/README.md)**

| Example | Description |
|---------|-------------|
| [echo_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/echo_bot.py) | Basic commands + text echo |
| **Features** | |
| [keyboards.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/keyboards.py) | Inline keyboards, callbacks, CallbackDataFactory, pagination |
| [formatting.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/formatting.py) | MarkdownV2/HTML + Text builder + FormatBuilder |
| [fsm.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/fsm.py) | Multi-step dialog with FSM + session timeout |
| [files.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/files.py) | 8 ways to send files + voice conversion |
| [typing_actions.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/typing_actions.py) | Typing indicator: decorator, context manager, one-shot |
| [middleware.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/middleware.py) | Custom middleware (logging, access control) |
| [multi_router.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/multi_router.py) | Modular sub-routers, chat events, ReplyFilter, ForwardFilter |
| [error_handling.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/error_handling.py) | Error handlers, lifecycle hooks, edited message routing |
| [custom_prefix.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/custom_prefix.py) | Custom command prefixes, regex commands, argument parsing |
| [proxy.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/proxy.py) | Corporate proxy + rate limiter + retry on 5xx + SSL control |
| **Integrations** | |
| [server_with_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/server_with_bot.py) | BotServer — HTTP API for non-Python systems |
| [fastapi_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/fastapi_bot.py) | Bot inside FastAPI with shared Bot instance and DI |
| [redis_listener.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/redis_listener.py) | RedisListener — consume tasks from Redis Streams |
| [zabbix_alert.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/zabbix_alert.py) | Zabbix alerts with feedback chain (FSM + BotServer) |
| [chatops.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/chatops.py) | ChatOps with RBAC, Scheduler, audit log |
| [report.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/report.py) | BI reports: run_sync() for Oracle/pandas, Scheduler |

## Project Structure

```
vkworkspace/
├── client/          # Async HTTP client (httpx2), rate limiter, proxy
├── types/           # Pydantic v2 models (Message, Chat, User, CallbackQuery, ...)
├── enums/           # EventType, ChatType, ParseMode, ButtonStyle, ...
├── dispatcher/      # Dispatcher, Router, EventObserver, Middleware pipeline
├── filters/         # Command, StateFilter, CallbackData, ChatType, Regexp
├── fsm/             # StatesGroup, State, FSMContext, Memory/Redis storage
├── formatting/      # from_markdown, per-server-version dialects (dialects/*.toml)
└── utils/           # InlineKeyboardBuilder, magic filter (F), text formatting (md, html, split_text)
```

## Requirements

- Python 3.11+
- httpx2 >= 2.16.2
- pydantic >= 2.6
- magic-filter >= 1.0.12

## Contact

Author: Timerkhan Fattakhov.

- Telegram: [@timmek1](https://t.me/timmek1)
- VK: [timmek](https://vk.com/timmek)
- Bugs and ideas: [Issues](https://github.com/TimmekHW/vkworkspace/issues)

## License

MIT [LICENSE](https://github.com/TimmekHW/vkworkspace/blob/main/LICENSE).

---

<sub>**Keywords:** VK Teams bot, VK Workspace bot, VK WorkSpace, VK SuperApp, vkteams, workspace.vk.ru, workspacevk, vkworkspace, myteam.mail.ru, agent.mail.ru, mail-ru-im-bot, mailru-im-bot, bot-python, VK Teams API, VK Teams framework, async bot framework, Python bot VK Teams, aiogram VK Teams, httpx2 bot, Pydantic bot framework</sub>
