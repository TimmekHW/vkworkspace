# vkworkspace — Complete LLM Reference

> Async Python framework for VK Teams (VK Workspace) bots, inspired by aiogram 3.
> Version 3.1.1 · Python 3.11+ · `pip install vkworkspace`

**Этот файл — полная справка по фреймворку vkworkspace.**
Отдайте его целиком в ChatGPT, Claude или любую другую LLM и попросите написать бота — модель сможет использовать все возможности фреймворка без дополнительной документации.

> Пример промпта: *«Вот справка по фреймворку vkworkspace (llm_full.md). Напиши бота, который принимает номер договора и возвращает список документов из базы данных.»*

---

## Quick Start

```python
import asyncio
from vkworkspace import Bot, Dispatcher, Router, F
from vkworkspace.filters import Command
from vkworkspace.types import Message

router = Router()

@router.message(Command("start"))
async def start(message: Message):
    await message.answer("Hello!")

@router.message(F.text)
async def echo(message: Message):
    assert message.text is not None
    await message.reply(message.text)

async def main():
    bot = Bot(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

asyncio.run(main())
```

---

## Bot — API Client

```python
from vkworkspace import Bot

bot = Bot(
    token="TOKEN_FROM_METABOT",  # Bot token from MetaBot
    api_url="https://api.icq.net/bot/v1",  # on-premise URL
    timeout=30.0,  # HTTP timeout in seconds
    poll_time=60,  # long-poll timeout
    rate_limit=None,  # max req/sec (token-bucket), None = unlimited
    proxy=None,  # corporate proxy URL
    parse_mode=None,  # default for all messages
    retry_on_5xx=3,  # auto-retry on server and network errors
    verify_ssl=True,  # OS trust by default; a CA bundle path; False = insecure
    mincifry=None,  # trust the Минцифры root CA shipped with the package
    format_fallback=True,  # resend a message rejected with «Format error»
    at_least_once=False,
)
```

### Bot Methods

| Method | API Endpoint | Description |
|--------|-------------|-------------|
| `await bot.get_me(...)` → `BotInfo` | `self/get` | Get bot's own info |
| `await bot.me(...)` → `BotInfo` |  | The bot's own profile, asked once: later calls return it without a request |
| `await bot.send_text(...)` → `APIResponse` | `messages/sendText` | Send a text message |
| `await bot.send_text_with_deeplink(...)` → `APIResponse` | `messages/sendTextWithDeeplink` | Send text with deeplink |
| `await bot.edit_text(...)` → `APIResponse` | `messages/editText` | Edit message text |
| `await bot.delete_messages(...)` → `APIResponse` | `messages/deleteMessages` | Delete messages |
| `await bot.send_file(...)` → `APIResponse` | `messages/sendFile` | Send a file or image |
| `await bot.send_voice(...)` → `APIResponse` | `messages/sendVoice` | Send a voice message |
| `await bot.answer_callback_query(...)` → `APIResponse` | `messages/answerCallbackQuery` | Answer a callback query (inline button press) |
| `await bot.get_chat_info(...)` → `ChatInfo` | `chats/getInfo` | Get chat info |
| `await bot.get_user(...)` → `UserInfo` | `chats/getInfo` | Resolve a user by(email) or |
| `await bot.get_user_name(...)` → `str` |  | of a user byor nick. Shortcut for :meth:`get_user` |
| `await bot.get_chat_admins(...)` → `list[ChatMember]` | `chats/getAdmins` | Get chat admins.(read-only) |
| `await bot.get_chat_members(...)` → `dict[str, Any]` | `chats/getMembers` | Get one page of chat members |
| `await bot.iter_chat_members(...)` → `AsyncIterator[dict[str, Any]]` | `chats/getMembers` | Every member of a chat, one by one |
| `await bot.get_blocked_users(...)` → `list[User]` | `chats/getBlockedUsers` | Get blocked users |
| `await bot.get_pending_users(...)` → `list[User]` | `chats/getPendingUsers` | Get pending users |
| `await bot.block_user(...)` → `APIResponse` | `chats/blockUser` | Block user |
| `await bot.unblock_user(...)` → `APIResponse` | `chats/unblockUser` | Unblock user |
| `await bot.resolve_pending(...)` → `APIResponse` | `chats/resolvePending` | Resolve pending join requests |
| `await bot.set_chat_title(...)` → `APIResponse` | `chats/setTitle` | Set chat title |
| `await bot.set_chat_about(...)` → `APIResponse` | `chats/setAbout` | Set chat description |
| `await bot.set_chat_rules(...)` → `APIResponse` | `chats/setRules` | Set chat rules |
| `await bot.delete_chat_members(...)` → `APIResponse` | `chats/members/delete` | Remove members from chat |
| `await bot.add_chat_members(...)` → `APIResponse` | `chats/members/add` | Add members to chat |
| `await bot.create_chat(...)` → `dict[str, Any]` | `chats/createChat` | Create a new chat |
| `await bot.set_chat_avatar(...)` → `APIResponse` | `chats/avatar/set` | Set chat avatar |
| `await bot.send_actions(...)` → `APIResponse` | `chats/sendActions` | Send chat actions (typing, looking) |
| `await bot.pin_message(...)` → `APIResponse` | `chats/pinMessage` | Pin a message |
| `await bot.unpin_message(...)` → `APIResponse` | `chats/unpinMessage` | Unpin a message |
| `await bot.get_file_info(...)` → `File` | `files/getInfo` | Get file info |
| `await bot.download(...)` → `bytes | Path` |  | aiogram‑style download. Accepts a file object **or** a file_id |
| `await bot.download_file(...)` → `bytes | Path` | `files/getInfo` | Download a file by its.+ GET |
| `await bot.download_file_by_url(...)` → `bytes | Path` |  | Download a file from an already‑known URL. GET (streamed) |
| `await bot.threads_get_subscribers(...)` → `ThreadSubscribers` | `threads/subscribers/get` | Get thread subscribers |
| `await bot.threads_autosubscribe(...)` → `APIResponse` | `threads/autosubscribe` | Toggle thread autosubscribe |
| `await bot.threads_add(...)` → `Thread` | `threads/add` | Create thread from message |

### send_text Parameters

```python
await bot.send_text(
    chat_id="user@company.ru",  # target chat ID
    text="Hello!",  # message text
    reply_msg_id=None,  # reply to message
    forward_chat_id=None,  # forward from
    forward_msg_id=None,  # forward message ID
    inline_keyboard_markup=None,  # inline keyboard
    parse_mode=...,  # "HTML" / "MarkdownV2" / None
    format_=None,  # offset/length formatting
    parent_topic=None,  # send in thread
    request_id=None,  # requestId for the server; NOT an idempotency key
)
```

### send_file Parameters

```python
await bot.send_file(
    chat_id="user@company.ru",  # target chat ID
    file_id=None,                # resend by file_id (instant, no re-upload)
    file=None,                   # InputFile or BinaryIO for upload
    caption=None,                # caption text
    reply_msg_id=None,           # reply to message
    forward_chat_id=None,        # forward from chat
    forward_msg_id=None,         # forward message ID
    inline_keyboard_markup=None, # inline keyboard
    parse_mode=...,              # "HTML" / "MarkdownV2" / None
    format_=None,                # offset/length formatting
    parent_topic=None,           # send in thread
    request_id=None,             # requestId; NOT an idempotency key, a repeat makes a duplicate
)
```

### edit_text Parameters

```python
await bot.edit_text(
    chat_id="user@company.ru",  # target chat ID
    msg_id="message_id",         # message to edit
    text="Updated text",         # new message text
    inline_keyboard_markup=None, # inline keyboard
    parse_mode=...,              # "HTML" / "MarkdownV2" / None
    format_=None,                # offset/length formatting
)
```

### Chat creation (myteam / on-premise only)

```python
# create_chat is available only on myteam / on-premise installations
# and may be disabled by the operator. On cloud myteam.mail.ru bots cannot
# create chats. If "ok": false / 404 — ask integrators to enable
# chats/createChat for your bot.
resp = await bot.create_chat(
    name="Incident #42",
    members=["dev1@corp.ru", "ops@corp.ru"],
    about="Investigation of CPU>95% alert",
    public=False,
    join_moderation=False,
    default_role="member",   # "member" | "readonly" | "admin"
)
# → {"ok": True, "sn": "<chat_id>"}
chat_id = resp["sn"]
await bot.send_text(chat_id, "Chat created, on-call invited")
```

### Proxy & Rate Limiting

```python
# Corporate proxy (only affects Bot API requests)
bot = Bot(
    token="TOKEN",
    api_url="https://myteam.mail.ru/bot/v1",
    proxy="http://proxy-server:8535",
    verify_ssl=False,          # self-signed certs on on-premise
)

# Rate limiting: max 5 requests/sec (token-bucket)
bot = Bot(token="TOKEN", api_url="...", rate_limit=5)

# Auto-retry on 5xx and network errors (default: 3 retries with exponential backoff)
bot = Bot(token="TOKEN", api_url="...", retry_on_5xx=3)  # None or 0 = no retry
```

---

## Dispatcher & Router

```python
from vkworkspace import Dispatcher, Router

# Create routers (order = priority)
admin_router = Router(name="admin")
user_router = Router(name="user")

# Dispatcher = root router + polling loop
dp = Dispatcher(
    storage=MemoryStorage(),      # FSM backend (or RedisStorage)
    session_timeout=300,          # auto-clear FSM after 5 min
    handle_edited_as_message=False,  # route edits to message handlers
    db=pool,                      # application data: handlers/filters/middlewares/hooks take `db`
)
dp.include_routers(admin_router, user_router)

# Lifecycle hooks get what they name: bot, bots, dispatcher, router, application data
@dp.on_startup
async def setup(bot: Bot, db: Database):
    me = await bot.me()           # cached profile
    await db.connect()

@dp.on_shutdown
async def cleanup(db: Database):
    await db.close()

# Start polling (blocks until SIGINT/SIGTERM)
await dp.start_polling(bot)
```

### Handler Decorators

```python
router = Router()

@router.message()                    # any message
@router.message(Command("start"))    # /start command
@router.message(F.text)              # messages with text
@router.edited_message()           # edited messages
@router.deleted_message()          # deleted messages
@router.pinned_message()           # message pinned
@router.unpinned_message()         # message unpinned
@router.new_chat_members()         # user joined
@router.left_chat_members()        # user left
@router.changed_chat_info()        # chat info changed
@router.callback_query()           # inline button presses
@router.error()                    # unhandled exceptions
```

---

## Filters

```python
from vkworkspace import F
from vkworkspace.filters import (
    Command, ChatTypeFilter, CallbackData, CallbackDataFactory, CallbackDataRegexpFilter,
    StateFilter, RegexpFilter,
    ReplyFilter, ForwardFilter, RegexpPartsFilter,
    FileFilter, ImageFilter, VideoFilter, AudioFilter, VoiceFilter, StickerFilter,
    MentionFilter, SenderFilter, URLFilter,
)
```

### Magic Filter (F)

```python
@router.message(F.text)                        # has text
@router.message(F.text.startswith("hello"))     # text starts with
@router.message(F.from_user.user_id == "admin@corp.ru")  # specific user
@router.callback_query(F.callback_data == "confirm")      # exact callback
@router.callback_query(F.callback_data.startswith("action_"))  # prefix
@router.message(F.text.regexp(r"order (\d+)").as_("m"))  # handler takes m: re.Match
```

A plain function is a filter too and gets only the data it names: `lambda m: m.text == "hi"`,
`lambda m, admins: m.from_user.user_id in admins` (with `Dispatcher(admins=...)`). A filter
returning `None` or another false value does not match; a non-callable filter is a `TypeError`.
A plain `def` filter runs in a worker thread, as a plain `def` handler does; magic filters
(`F...`) run on the event loop — wrap one that calls blocking code:
`blocking(F.from_user.user_id.func(load_role))` (`from vkworkspace.filters import blocking`).

### Command Filter

```python
@router.message(Command("start"))              # /start
@router.message(Command("help", "info"))       # /help OR /info
@router.message(Command(re.compile(r"cmd_\d+")))  # regex
@router.message(Command("menu", prefix=("!", "/")))  # !menu or /menu (NOT prefix="!/")
@router.message(Command())                     # any command
@router.message(Command("ban", magic=F.args))  # only with arguments
# the command is read from a file caption too: "/import" + a spreadsheet

# Access parsed command in handler:
@router.message(Command("greet"))
async def greet(message: Message, command: CommandObject):
    name = command.args or "World"    # /greet John → args="John"
    await message.answer(f"Hello, {name}!")
```

### CommandObject Fields

```python
command.prefix   # str — "/" (or custom prefix)
command.command   # str — command name without prefix ("start")
command.args     # str — everything after the command ("arg1 arg2")
command.raw_text # str — original full text ("/start arg1 arg2")
command.match    # re.Match | None — regex match (when using regex commands)
```

### Other Filters

```python
# Chat type
@router.message(ChatTypeFilter("private"))     # DM only
@router.message(ChatTypeFilter("group"))       # group only

# FSM state
@router.message(Form.waiting_name)                 # a state is a filter itself
@router.message(Form)                              # any state of the group (nested too)
@router.message(StateFilter(Form.a, Form.b))       # one of several
@router.message(StateFilter("*"))                  # any state, none included (= any_state)
@router.message(~StateFilter(None))                # in some state

# Regex
@router.message(RegexpFilter(r"\d{4}-\d{2}-\d{2}"))  # date pattern

# Callback data (exact or regex)
@router.callback_query(CallbackData("confirm"))
@router.callback_query(CallbackData(re.compile(r"^action_\d+$")))

# Reply / Forward
@router.message(ReplyFilter())     # message is a reply
@router.message(ForwardFilter())   # message is forwarded
@router.message(RegexpPartsFilter(r"urgent|asap"))  # regex on text inside reply/forward

# Attachments — file kind / sticker / voice
@router.message(FileFilter())      # any file
@router.message(ImageFilter())     # image only
@router.message(VideoFilter())     # video only
@router.message(AudioFilter())     # audio only
@router.message(VoiceFilter())     # voice message
@router.message(StickerFilter())   # sticker

# Mentions — any or specific user
@router.message(MentionFilter())                # any @mention
@router.message(MentionFilter("alice@corp"))    # mention of specific user

# Sender — single user_id or list
@router.message(SenderFilter("admin@corp"))
@router.message(SenderFilter(["alice@corp", "bob@corp"]))

# URL detection (http/https/www) — captured into kwargs
@router.message(URLFilter())
async def on_url(message: Message, url: str):
    await message.answer(f"Found a link: {url}")

# Callback data regex with captured groups
@router.callback_query(CallbackDataRegexpFilter(r"^order:(\d+)$"))
async def on_order(query: CallbackQuery, regexp_match):
    order_id = regexp_match.group(1)

# Combine filters — values (command, regexp_match) survive & and |
@router.message(Command("start"), ChatTypeFilter("private"))  # AND
@router.message(Command("a") | Command("b"))                  # OR, handler still gets `command`
@router.message(~Command("start"))                             # NOT
@router.message(SenderFilter("admin@corp") & ImageFilter())   # admin uploads image
@router.message(or_f(F.text == "yes", F.text == "ok"))         # and_f / or_f / invert_f: anything
# F.text & Command("x") does NOT work (magic filter takes &): use Command("x") & F.text

# Router-wide filter: the router and its sub-routers skip events that fail it
admin_router.message.filter(SenderFilter(["boss@corp"]))
```

### Custom Filters

```python
from vkworkspace.filters.base import BaseFilter

class AdminFilter(BaseFilter):
    def __init__(self, admin_ids: list[str]):
        self.admin_ids = admin_ids

    async def __call__(self, event, **kwargs) -> bool:
        user = getattr(event, "from_user", None)
        if user is None:
            return False
        return user.user_id in self.admin_ids

# Usage
admins = AdminFilter(["admin@corp.ru", "boss@corp.ru"])
@router.message(Command("ban"), admins)
async def cmd_ban(message: Message):
    await message.answer("User banned.")

# Return dict to inject kwargs into handler
class ExtractEmail(BaseFilter):
    async def __call__(self, event, **kwargs) -> bool | dict:
        text = getattr(event, "text", None) or ""
        import re
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
        if not m:
            return False
        return {"email": m.group(0)}  # injected as handler kwarg

@router.message(ExtractEmail())
async def on_email(message: Message, email: str):  # `email` auto-injected
    await message.answer(f"Got email: {email}")
```

---

## Class-based Handlers (as aiogram.handlers)

```python
from vkworkspace.handlers import (
    CallbackQueryHandler, ErrorHandler, MessageHandler, MessageHandlerCommandMixin,
)

@router.message(Command("order"))
class Order(MessageHandlerCommandMixin, MessageHandler):
    async def handle(self) -> None:
        # self.event (Message), self.data, self.bot, self.chat, self.from_user, self.command
        await self.event.answer(f"Order {self.command.args}")

@router.callback_query(F.callback_data == "save")
class Save(CallbackQueryHandler):
    async def handle(self) -> None:
        await self.event.answer("Saved")      # self.callback_data, self.message, self.from_user

@router.error()
class OnError(ErrorHandler):
    async def handle(self) -> None:
        logging.error("%s: %s", self.exception_name, self.exception_message)
```

---

## Message Object

```python
@router.message()
async def handler(message: Message):
    # Properties
    message.msg_id          # str — message ID
    message.text            # str | None — message text
    message.chat            # Chat — chat object
    message.chat.chat_id    # str — chat ID (email-like)
    message.chat.type       # "private" | "group" | "channel"
    message.from_user       # Contact | None — sender
    message.from_user.user_id  # str — sender ID
    message.timestamp       # int | None — unix timestamp
    message.parts           # list[Part] — mentions, files, etc.
    message.format          # MessageFormat | None — formatting
    message.parent_topic    # ParentMessage | None — thread info
    message.is_thread_message  # bool

    # Convenience accessors
    message.mentions        # list[MentionPayload]
    message.reply_to        # ReplyMessagePayload | None
    message.forwards        # list[ReplyMessagePayload]
    message.files           # list[FilePayload]

    # Actions
    await message.answer("text")              # reply in same chat
    await message.reply("quoted reply")       # reply with quote
    await message.answer_thread("in thread")  # create/reply in thread
    await message.edit_text("new text")       # edit this message
    await message.delete()                    # delete this message
    await message.pin()                       # pin
    await message.unpin()                     # unpin
    await message.answer_file(file=InputFile("doc.pdf"))
    await message.answer_voice(file=InputFile(ogg_bytes, filename="voice.ogg"))
    await message.answer_chat_action()        # one-shot "typing..."

    # Typing indicator while processing
    async with message.typing():
        result = await slow_computation()
    await message.answer(result)
```

---

## CallbackQuery Object

```python
@router.callback_query(F.callback_data == "confirm")
async def on_confirm(query: CallbackQuery):
    query.query_id          # str — unique query ID
    query.callback_data     # str — data from button
    query.from_user         # Contact — who pressed
    query.message           # Message | None — original message

    await query.answer("Done!")                    # toast notification; returns True/False
    await query.answer("Sure?", show_alert=True)   # popup alert
    await query.answer(url="https://example.com")  # open URL
    await query.answer("Saved", wait=False)        # in the background: nobody waits for the server

    # Edit the message that had the button
    if query.message:
        await query.message.edit_text("Updated!")
```

`query.answer()` never raises (a failed answer is logged): do the work, then answer.
To answer every press automatically:

```python
from vkworkspace.utils import CallbackAnswer, CallbackAnswerMiddleware

dp.callback_query.middleware(CallbackAnswerMiddleware())   # after the handler, even if it failed
dp.callback_query.middleware(CallbackAnswerMiddleware(wait=False))  # answered in the background

@router.callback_query(F.callback_data == "save")
async def save(query: CallbackQuery, callback_answer: CallbackAnswer):
    callback_answer.text = "Saved"          # or callback_answer.disable()
```

---

## Inline Keyboards

```python
from vkworkspace.utils.keyboard import InlineKeyboardBuilder
from vkworkspace.enums import ButtonStyle

builder = InlineKeyboardBuilder()
builder.button(text="Yes", callback_data="yes")
builder.button(text="No", callback_data="no")
builder.button(text="Delete", callback_data="del", style=ButtonStyle.ATTENTION)
builder.button(text="Docs", url="https://example.com/docs")
builder.adjust(2, 1)  # row 1: 2 buttons, then 1 per row (the last size repeats)

await message.answer("Choose:", inline_keyboard_markup=builder.as_markup())
```

Layout as in aiogram: without `adjust`, `button()` fills a row up to 8 buttons; rows keep the
call order; `callback_data` takes a `CallbackDataFactory` object too. A keyboard of another type
is a `TypeError`, never dropped silently.

### ButtonStyle

```python
ButtonStyle.BASE       # default gray
ButtonStyle.PRIMARY    # blue (default)
ButtonStyle.ATTENTION  # red
```

---

## CallbackDataFactory — Typed Callback Data

No more manual string parsing. Define fields once, pack/unpack automatically.

```python
from vkworkspace.filters import CallbackDataFactory

class ProductCB(CallbackDataFactory, prefix="product"):
    action: str   # "buy", "info", "fav"
    id: int       # product ID

# Pack into callback_data string
cb = ProductCB(action="buy", id=42)
cb.pack()  # "product:buy:42"

# Unpack from string
parsed = ProductCB.unpack("product:buy:42")
parsed.action  # "buy"
parsed.id      # 42

# Use as filter (with magic-filter rule)
@router.callback_query(ProductCB.filter(F.action == "buy"))
async def on_buy(query: CallbackQuery, callback_data: ProductCB):
    await query.answer(f"Buying product #{callback_data.id}")

# Filter without rule (match any ProductCB callback)
@router.callback_query(ProductCB.filter())
async def on_any_product(query: CallbackQuery, callback_data: ProductCB):
    ...

# Custom separator
class MyCB(CallbackDataFactory, prefix="my", sep="|"):
    field: str
# MyCB(field="val").pack() → "my|val"
```

---

## Paginator — Keyboard Pagination

```python
from vkworkspace.utils.paginator import Paginator, PaginationCB

ITEMS = ["Apple", "Banana", "Cherry", "Date", "Elderberry",
         "Fig", "Grape", "Honeydew", "Kiwi", "Lemon"]

def build_page(page: int):
    paginator = Paginator(data=ITEMS, per_page=3, current_page=page, name="fruits")

    builder = InlineKeyboardBuilder()
    for item in paginator.page_data:
        builder.button(text=item, callback_data=f"pick:{item}")
    builder.adjust(1)
    paginator.add_nav_row(builder)  # adds ◀ 2/4 ▶

    text = f"Page {page + 1}/{paginator.total_pages}"
    return text, builder.as_markup()

@router.message(Command("fruits"))
async def cmd_fruits(message: Message):
    text, markup = build_page(0)
    await message.answer(text, inline_keyboard_markup=markup)

@router.callback_query(PaginationCB.filter(F.name == "fruits"))
async def on_page(query: CallbackQuery, callback_data: PaginationCB):
    text, markup = build_page(callback_data.page)
    if query.message:
        await query.message.edit_text(text, inline_keyboard_markup=markup)
    await query.answer()
```

### Paginator Properties

```python
p = Paginator(data=items, per_page=5, current_page=0, name="my")
p.total_pages   # int — total page count
p.page_data     # slice of data for current page
p.offset        # int — start index
p.has_prev      # bool
p.has_next      # bool
p.nav_buttons() # list of InlineKeyboardButton (◀, 1/3, ▶)
p.add_nav_row(builder)  # appends nav row to builder
```

---

## FSM — Finite State Machine

Multi-step dialogs with state persistence.

```python
from vkworkspace.fsm import FSMContext, State, StatesGroup
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.filters.state import StateFilter

class RegistrationForm(StatesGroup):
    waiting_name = State()
    waiting_age = State()
    confirm = State()

@router.message(Command("register"))
async def cmd_register(message: Message, state: FSMContext):
    await state.set_state(RegistrationForm.waiting_name)
    await message.answer("What is your name?")

@router.message(RegistrationForm.waiting_name, F.text)
async def got_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(RegistrationForm.waiting_age)
    await message.answer("How old are you?")

@router.message(RegistrationForm.waiting_age, F.text)
async def got_age(message: Message, state: FSMContext):
    data = await state.get_data()  # {"name": "John"}
    await state.clear()            # reset state + data
    await message.answer(f"Done! {data['name']}, age {message.text}")

@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Cancelled.")
```

### FSMContext Methods

```python
await state.set_state(Form.step)    # set state
await state.get_state()             # get current state string | None
await state.update_data(key=val)    # merge data
await state.get_data()              # get all data dict
await state.set_data({"k": "v"})    # replace all data
await state.clear()                 # clear state + data
```

### Storage Backends

```python
# In-memory (default, lost on restart)
dp = Dispatcher(storage=MemoryStorage())

# Redis (persistent, multi-process safe)
from vkworkspace.fsm.storage.redis import RedisStorage
dp = Dispatcher(storage=RedisStorage.from_url("redis://localhost:6379/0"))
# values are JSON: datetime/Decimal/UUID come back as strings

# Session timeout (auto-clear after inactivity)
dp = Dispatcher(storage=MemoryStorage(), session_timeout=300)  # 5 min

# Whose state: "user_in_chat" (default), "chat" (one state per chat), "global_user"
dp = Dispatcher(fsm_strategy="chat")
```

### Scenes (as aiogram.fsm.scene)

A scene is a step of a dialog as a class: its state, its handlers, actions on enter/exit.

```python
from vkworkspace.fsm.scene import After, Scene, SceneRegistry, ScenesManager, on

QUESTIONS = ["Capital of France?", "Capital of Spain?"]

class Quiz(Scene, state="quiz"):           # reset_data_on_enter=True, reset_history_on_enter=True,
    @on.message.enter()                     # callback_query_without_state=True
    async def on_enter(self, message: Message, state: FSMContext, step: int = 0):
        if step >= len(QUESTIONS):
            return await self.wizard.exit()
        await state.update_data(step=step)
        await message.answer(QUESTIONS[step])

    @on.message.exit()
    async def on_exit(self, message: Message, state: FSMContext):
        await message.answer(f"Answers: {await state.get_value('answers', {})}")
        await state.set_data({})

    @on.message(F.text == "back")
    async def back(self, message: Message, state: FSMContext):
        step = await state.get_value("step", 0)
        await (self.wizard.back(step=step - 1) if step else self.wizard.exit())

    cancel = on.message(F.text == "exit", after=After.exit())   # handler without a body

    @on.message(F.text)
    async def answer(self, message: Message, state: FSMContext):
        data = await state.get_data()
        answers = {**data.get("answers", {}), str(data["step"]): message.text}
        await state.update_data(answers=answers)
        await self.wizard.retake(step=data["step"] + 1)

dp.message.register(Quiz.as_handler(), Command("quiz"))   # enter by a command

@dp.message(Command("start"))
async def start(message: Message, scenes: ScenesManager):  # `scenes` in any handler
    await scenes.close()                                    # leave the active scene

SceneRegistry(dp).add(Quiz)
```

`self.wizard`: `goto(OtherScene, **kwargs)`, `back()`, `exit()`, `retake()`, `get_data()`,
`update_data()`. Scene handlers work only in the scene's state. The history for `back()` is kept
in the storage under destiny `"scenes_history"`; an expired `session_timeout` clears it.

---

## Middleware

```python
from vkworkspace import BaseMiddleware

class LoggingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        print(f"Event: {event}")
        result = await handler(event, data)  # call next handler
        print(f"Result: {result}")
        return result

class AdminOnlyMiddleware(BaseMiddleware):
    def __init__(self, admin_ids: list[str]):
        self.admin_ids = admin_ids

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user and user.user_id not in self.admin_ids:
            await event.answer("Access denied.")
            return None
        return await handler(event, data)

# outer_middleware: before the filters, every event of the router (access, log context)
router.message.outer_middleware(AdminOnlyMiddleware(["admin@corp.ru"]))
# middleware (inner): around the handler that matched; data["handler"], get_flag(data, "x")
router.message.middleware(LoggingMiddleware())
# every event type at once, with event_chat / event_from_user / state already set
dp.update.outer_middleware(LoggingMiddleware())
```

### Application Data (no middleware needed)

```python
dp = Dispatcher(api=api_client)      # or dp["api"] = api_client, or start_polling(bot, api=...)

@router.message(Command("data"))
async def get_data(message: Message, api):  # `api` injected by name
    result = await api.fetch()
    await message.answer(str(result))
```

Data a handler can ask for by name: `bot`, `bots`, `dispatcher`, `event_update` (raw, also
`raw_event`), `event_chat`, `event_from_user`, `event_router`, `handler`, `state`,
`raw_state` / `current_state`, `fsm_storage`, `expired_state`, `scenes` (with a
`SceneRegistry`), `i18n` / `i18n_middleware` (with an i18n middleware), application data, and
what filters return. Typed as `vkworkspace.dispatcher.middlewares.MiddlewareData`.

---

## Translations (as aiogram.utils.i18n) — `pip install "vkworkspace[i18n]"`

```python
from vkworkspace.utils.i18n import ConstI18nMiddleware, FSMI18nMiddleware, I18n, I18nMiddleware
from vkworkspace.utils.i18n import gettext as _
from vkworkspace.utils.i18n import lazy_gettext as __

i18n = I18n(path="locales", default_locale="en", domain="messages")  # locales/<loc>/LC_MESSAGES/messages.mo
FSMI18nMiddleware(i18n).setup(dp)            # or ConstI18nMiddleware("ru", i18n).setup(dp)

@router.message(F.text == __("Menu"))        # lazy: translated in the locale of each update
async def menu(message: Message):
    await message.answer(_("Choose a section"))
    await message.answer(_("{n} file", "{n} files", 3).format(n=3))   # plural

@router.callback_query(F.callback_data.startswith("lang:"))
async def choose(query: CallbackQuery, state: FSMContext, i18n_middleware: FSMI18nMiddleware):
    await i18n_middleware.set_locale(state, query.callback_data.removeprefix("lang:"))
```

VK Teams does not send a user's language: there is no `SimpleI18nMiddleware`. The locale is the
user's choice (`FSMI18nMiddleware`, kept under destiny `"locale"` — `state.clear()` does not
reset it), fixed (`ConstI18nMiddleware`), or your `get_locale` in an `I18nMiddleware` subclass.
Catalogs: `pybabel extract -k _:1,1t -k _:1,2 -k __ -o locales/messages.pot .`, then
`pybabel init` / `pybabel compile -d locales -D messages`.

---

## Typing Actions

Show "Bot is typing..." while processing.

```python
from vkworkspace.utils.actions import typing_action, ChatActionSender
from vkworkspace.enums import ChatAction

# 1. Decorator — simplest way
@router.message(Command("slow"))
@typing_action
async def cmd_slow(message: Message):
    await asyncio.sleep(3)  # user sees "typing..."
    await message.answer("Done!")

# With custom action
@router.message(Command("look"))
@typing_action(action=ChatAction.LOOKING)
async def cmd_look(message: Message):
    await asyncio.sleep(2)
    await message.answer("Done looking!")

# 2. Context manager — explicit control
@router.message(Command("report"))
async def cmd_report(message: Message):
    async with message.typing():
        result = await slow_computation()
    await message.answer(result)

# 3. One-shot
@router.message(Command("ping"))
async def cmd_ping(message: Message):
    await message.answer_chat_action()  # sends "typing" once
    await asyncio.sleep(1)
    await message.answer("pong!")

# 4. Every message handler (aiogram's ChatActionMiddleware); the flag `chat_action` tunes it
from vkworkspace.utils import ChatActionMiddleware
dp.message.middleware(ChatActionMiddleware())

@router.message(Command("search"), flags={"chat_action": "looking"})
@router.message(Command("report"), flags={"chat_action": {"initial_sleep": 1, "interval": 3}})
@router.message(Command("ping"), flags={"chat_action": False})   # no indicator

# ChatActionSender.typing(chat_id, bot) / .looking(chat_id, bot) — the order of aiogram
```

---

## Text Formatting

```python
from vkworkspace.utils.text import html, md, Text, Bold, Italic, Code, Link

# HTML helpers
html.bold("text")               # <b>text</b>
html.italic("text")             # <i>text</i>
html.code("x = 1")             # <code>x = 1</code>
html.pre("code block")         # <pre>code block</pre>
html.link("click", "https://..") # <a href="...">click</a>
html.escape("<script>")        # &lt;script&gt;

# MarkdownV2 helpers
md.bold("text")                 # *text*
md.code("x = 1")              # `x = 1`

# Text builder (auto-escaping, composable)
content = Text(
    Bold("Welcome"), ", ", Italic("user"), "!\n",
    "Click ", Link("here", "https://example.com"),
)
await message.answer(content)   # a tree: rendered for the bot's parse_mode, HTML without one

# Layout helpers (as aiogram.utils.formatting)
from vkworkspace.utils.text import (
    as_key_value, as_line, as_list, as_marked_list, as_marked_section,
    as_numbered_list, as_numbered_section, as_section,
)
content = as_list(
    as_section(Bold("Summary:"), as_list(as_key_value("Correct", 4), as_key_value("Wrong", 1))),
    as_marked_section(Bold("Answers:"), "Paris", "Madrid"),   # "- Paris" lines
    sep="\n\n",
)

# Split long text
from vkworkspace.utils.text import split_text
chunks = split_text(long_text, max_length=4096)
for chunk in chunks:
    await bot.send_text(chat_id, chunk)
```

### Markdown from LLMs (`pip install "vkworkspace[markdown]"`)

```python
from vkworkspace.formatting import from_markdown

doc = from_markdown(llm_answer)          # GFM -> node tree, dialect "vkteams-25.4"
for part in doc.split("MarkdownV2"):     # cut between blocks/lines, never inside markup
    await message.answer(part, parse_mode="MarkdownV2")   # pass the tree, not a string

doc.as_plain()                           # no markup, for parse_mode=None
from_markdown(text, dialect="vkteams-docs")   # every documented style as markup
# VKT_DIALECT=<name or .toml path> sets the dialect for the whole process

from vkworkspace.formatting import from_html  # LLM wrote HTML (stdlib only)
doc = from_html(llm_html)                # <br> -> newline, `x` -> code, <p>/<h3> -> lines
await message.answer(doc, parse_mode="HTML")
```

Dialects (`vkworkspace/formatting/dialects/*.toml`) describe one VK Teams server
version: which styles render in MarkdownV2/HTML (`yes`/`no`/`untested`), escaping,
templates, plain-text fallbacks. Unsupported styles become text (`text (url)`,
`• item`, `│ quote`), never a «Format error». A file can `extends` another dialect.

### FormatBuilder (offset/length)

```python
from vkworkspace.utils.format_builder import FormatBuilder

fb = FormatBuilder()
fb.add("Hello, ")
fb.bold("World")
fb.add("! Visit ")
fb.link("our site", "https://example.com")

await bot.send_text(chat_id, fb.text, format_=fb.build())
```

---

## File Handling

```python
from vkworkspace.types import InputFile

# Upload from disk
await bot.send_file(chat_id, file=InputFile("report.pdf"))
await bot.send_file(chat_id, file=InputFile(Path("/tmp/photo.jpg")))

# From bytes
await bot.send_file(chat_id, file=InputFile(b"\x89PNG...", filename="image.png"))

# From URL (async download)
photo = await InputFile.from_url("https://http.cat/200.jpg")
await bot.send_file(chat_id, file=photo, caption="200 OK")

# From base64
file = InputFile.from_base64(b64_string, filename="avatar.png")

# Resend by file_id (instant, no re-upload)
await bot.send_file(chat_id, file_id="previously_uploaded_file_id")

# Voice (OGG/Opus recommended)
from vkworkspace.utils.voice import convert_to_ogg_opus
ogg = convert_to_ogg_opus("recording.mp3")  # requires pip install vkworkspace[voice]
await bot.send_voice(chat_id, file=InputFile(ogg, filename="voice.ogg"))

# Via message shortcut
await message.answer_file(file=InputFile("doc.pdf"), caption="Here!")
await message.answer_voice(file=InputFile(ogg, filename="voice.ogg"))
```

---

## Error Handling & Lifecycle

### Unhandled Exceptions

```python
from vkworkspace.filters import ExceptionTypeFilter
from vkworkspace.types import ErrorEvent

@router.error(ExceptionTypeFilter(VKTeamsNetworkError))
async def on_network(event: ErrorEvent):
    logging.warning("Network: %s", event)

@router.error()
async def on_error(event: ErrorEvent, bot: Bot):
    logging.error("Update %s failed", event.update.event_id, exc_info=event.exception)
    if isinstance(event.event, Message):          # typed event; None if it could not be parsed
        await event.event.answer("Something went wrong")
```

Error handlers also get errors of filters, middlewares, the FSM storage and event parsing.
An error they handled is not logged as ERROR. The first parameter is an `ErrorEvent`
(`exception`, `update`, `event`), not the exception.

### Lifecycle Hooks

```python
@dp.on_startup
async def setup(bot: Bot, dispatcher: Dispatcher):
    # Runs once before polling starts; takes what it names
    dispatcher["db"] = await create_pool(DSN)     # handlers take `db`
    scheduler.start(bot, db=dispatcher["db"])

@dp.on_shutdown
async def cleanup(db):
    # Runs on SIGINT/SIGTERM (Ctrl+C)
    await scheduler.stop()
    await db.close()
```

### Graceful Shutdown

```python
async def main():
    bot = Bot(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
    dp = Dispatcher()
    dp.include_router(router)
    # Blocks until Ctrl+C; on_shutdown hooks run automatically
    await dp.start_polling(bot)

asyncio.run(main())
```

### Edited Messages as Regular Messages

```python
dp = Dispatcher(handle_edited_as_message=True)
# edited_message events now routed to @router.message() handlers
```

### Errors Raised by Bot Methods

Everything a `Bot` method raises derives from `VKWorkspaceError`. Catch these, never `httpx2.*`:

```python
from vkworkspace.exceptions import (
    VKTeamsAPIError,       # the server answered ok=false: e.method, e.message
    VKTeamsNetworkError,   # no answer (connection, proxy, TLS, timeout): e.message, e.original
    VKTeamsHTTPError,      # HTTP 4xx/5xx from a gateway: e.status_code, e.details (who answered)
    VKTeamsOutcomeUnknown, # a send that may have arrived; also one of the three above
    SSLVerificationError,  # the server certificate is not trusted; the text says what to do
    FileDownloadError,     # download_file / InputFile.from_url failed
    VKWorkspaceError,      # base class of all of the above
)

try:
    await bot.send_text(chat_id, "Hello")
except VKTeamsAPIError as e:
    if e.message == "Permission denied":
        ...
except VKTeamsOutcomeUnknown:
    ...  # the message may or may not have been delivered: check before resending
except VKTeamsNetworkError:
    ...  # not sent (connection, proxy, TLS)
```

### What the Bot Does on Its Own (no code needed)

- **Retries** (`retry_on_5xx=3`, pauses of up to 1s, 2s, 4s): HTTP 5xx, `"Server error"`, and
  network errors. A request that was not sent is repeated for every method. One with an unknown
  outcome (read timeout, dropped connection, HTTP 504, `"Request timed out"`) is repeated for
  every method EXCEPT
  `send_text`, `send_text_with_deeplink`, `send_file`, `send_voice`, `create_chat`,
  `threads_add` — repeating those could create a duplicate, so they raise `VKTeamsOutcomeUnknown`.
  `answer_callback_query` is called once, without retries.
  `Bot(at_least_once=True)` repeats the message sends after an unknown outcome too (a message
  may arrive twice); `create_chat` and `threads_add` are never repeated after one.
- **«Format error»** (`format_fallback=True`): a message the server rejects for broken markup is
  resent with repaired HTML, then as plain text. Do not write your own try/except for it.
  Pass formatted text as a `Text` tree (`from_markdown(...)`, `Text(...)`), not as a rendered
  string: the plain text then comes from the tree, without markup characters.
- **Deadline**: a call without a file, with all its retries, is abandoned `timeout + 25`
  seconds after it started.
- **Polling never stops**: errors are logged as WARNING and retried every 1–5 s; an event the
  library cannot parse is skipped with an ERROR in the log.
- **TLS**: `verify_ssl=True` trusts what the machine trusts (Windows store, the system CA bundle
  of a Linux image, `SSL_CERT_FILE`). Never suggest `verify_ssl=False`; for a server behind the
  Минцифры CA on a machine without that certificate use `Bot(mincifry=True)`.

### Polling Options

```python
await dp.start_polling(
    bot,
    skip_updates=False,            # drop updates that arrived while the bot was down
    tasks_concurrency_limit=None,  # e.g. 50 = at most 50 handlers running at once, per bot
    tasks_shutdown_timeout=10,     # seconds to wait for running handlers on stop
    handle_signals=True,           # False when embedded in FastAPI etc.
    close_bot_on_stop=True,        # False when the Bot is shared with other code
)
```

Every update is handled in its own task. The updates of one conversation are handled one at
a time, in arrival order; the conversation is `Dispatcher(fsm_strategy=...)`, the same key as
the FSM state:

- `"user_in_chat"` (default) — a user in a chat; members of a group chat run concurrently.
- `"chat"` — the whole chat, one update at a time. Use it when handlers of a group chat change
  state the chat shares and the outcome depends on the order.
- `"global_user"` — a user in all chats at once.

The next update waits for the previous handler however long it runs; a WARNING every 60 s
names the conversation and how many updates wait. Give outside calls that may hang a deadline
(`async with asyncio.timeout(...)`). Handlers of different conversations run concurrently: do
not keep per-request state in module globals. A plain `def` handler runs in a worker thread
(to answer, `return message.answer(...)`); inside `async def`, wrap blocking code
(`time.sleep`, `requests`) in `run_sync`. `handle_as_tasks` is gone: `True` warns, `False`
raises `ValueError`.

### Request Middleware (wraps every Bot API call)

```python
@bot.request_middleware
async def timing(make_request, endpoint, params, files):
    started = time.monotonic()
    try:
        return await make_request(endpoint, params, files)   # retries happen inside
    finally:
        metrics.observe(endpoint, time.monotonic() - started)
```

### Tests: Mock the HTTP Client

```python
import httpx2

def handler(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json={"ok": True, "msgId": "1"})

bot = Bot(token="t", api_url="https://mock.test/bot/v1")
bot._session = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
```

---

## Threads

```python
# Create a thread under a message
thread = await bot.threads_add(chat_id, msg_id, title="Discussion")

# Send message inside a thread
await bot.send_text(chat_id, "In thread", parent_topic=parent_msg)

# Reply inside a thread (auto-propagates parent_topic)
await message.answer_thread("Starting a thread here!")

# Check if message is from a thread
if message.is_thread_message:
    topic = message.parent_topic  # ParentMessage(chat_id, message_id, type)
    await message.answer("Replying inside the thread")

# Thread subscribers
subs = await bot.threads_get_subscribers(chat_id, thread_msg_id)
# subs.subscribers → list[Subscriber]

# Auto-subscribe new members to a thread
await bot.threads_autosubscribe(chat_id, thread_msg_id, enable=True)
```

---

## BotServer — HTTP Service for Non-Python Integrations

**Not a webhook receiver.** BotServer exposes HTTP endpoints so that
external systems (PHP, Go, N8N, Grafana, Zabbix — any language) can
call the bot via simple HTTP requests. For Python apps, use `Bot` directly.

```python
from vkworkspace import BotServer, Bot

server = BotServer(
    token="TOKEN",
    api_url="https://myteam.mail.ru/bot/v1",
    port=8080,                 # listens on 127.0.0.1 by default
    # host="0.0.0.0", api_key=os.environ["BOT_API_KEY"],  # another address needs api_key
    # proxy="http://proxy:8535",
)

# HTTP endpoint: POST /send {"email": "...", "text": "..."}
@server.route("/send")
async def send(bot: Bot, data: dict):
    await bot.send_text(data["email"], data["text"])

# GET endpoint
@server.route("/status", methods=["GET"])
async def status(bot: Bot, data: dict):
    return {"ok": True, "bot": (await bot.get_me()).nick}

server.run()  # blocking; or `await server.start()` for async
```

### HTTP + VK Teams Polling in One Process

```python
from vkworkspace import BotServer, Router, F
from vkworkspace.filters import Command
from vkworkspace.types import Message

server = BotServer(token="TOKEN", api_url="...")
router = Router()

@server.route("/notify")
async def notify(bot, data):
    await bot.send_text(data["email"], data["text"])

@router.message(Command("start"))
async def start(message: Message):
    await message.answer("Hello!")

server.include_router(router)  # enables polling alongside HTTP
server.run()  # runs both HTTP server and VK Teams polling
```

### Built-in Features

- `GET /health` — health check (returns routes list and polling status)
- `api_key="secret"` — require `X-Api-Key` header on all requests
- POST handlers receive parsed JSON body, GET handlers receive query params
- Return a dict from handler → sent as JSON response; return None → `{"ok": true}`

### For Python Apps (no BotServer needed)

```python
# Standalone — just use Bot directly
from vkworkspace import Bot
bot = Bot(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
await bot.send_text("user@corp.ru", "Hello!")

# Background polling in async app (FastAPI, Quart)
import asyncio
from vkworkspace import Bot, Dispatcher
bot = Bot(token="TOKEN", api_url="...")
dp = Dispatcher()
dp.include_router(router)
asyncio.create_task(dp.start_polling(bot))  # runs in background
```

---

## RedisListener — Consume Tasks from Redis

Listen for tasks via Redis Streams. For non-Python producers that push
jobs into Redis for the bot to process.

```python
from vkworkspace import RedisListener, Router, F
from vkworkspace.filters import Command
from vkworkspace.types import Message

router = Router()
listener = RedisListener(
    redis_url="redis://localhost:6379",
    stream="bot:tasks",             # Redis Stream key
    group="bot-workers",            # consumer group
    consumer="worker-1",            # consumer name
)

@listener.on_task("send_message")
async def handle_send(bot, data: dict):
    await bot.send_text(data["chat_id"], data["text"])

@listener.on_task("send_file")
async def handle_file(bot, data: dict):
    await bot.send_file(data["chat_id"], file_id=data["file_id"])

# Combine with bot handlers
listener.include_router(router)
listener.run(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
```

### Producer Side (any language)

```bash
# Add task to Redis Stream
redis-cli XADD bot:tasks '*' type send_message chat_id user@corp.ru text "Hello!"
```

---

## Scheduler — Periodic Tasks

Zero dependencies, pure asyncio. No APScheduler needed.

```python
from vkworkspace import Scheduler

scheduler = Scheduler()

@scheduler.interval(seconds=300)
async def check_cpu(bot):
    cpu = await get_cpu_usage()
    if cpu > 90:
        await bot.send_text(ONCALL_CHAT, f"CPU: {cpu}%")

@scheduler.daily(hour=9, minute=0)
async def morning_report(bot):
    await bot.send_text(TEAM_CHAT, build_report())

@scheduler.weekly(weekday=4, hour=18)  # Friday 18:00
async def weekly_summary(bot):
    await bot.send_text(TEAM_CHAT, build_weekly())

# Start in on_startup hook
@dp.on_startup
async def setup():
    scheduler.start(bot, db=oracle_pool, config=app_config)
    # Jobs receive only kwargs matching their signature:
    # check_cpu(bot) gets bot only
    # A job with def report(bot, db): gets bot + db

@dp.on_shutdown
async def teardown():
    await scheduler.stop()
```

### Decorator Options

```python
@scheduler.interval(seconds=60)           # every 60s, runs immediately
@scheduler.interval(seconds=60, run_at_start=False)  # waits 60s first
@scheduler.daily(hour=9, minute=30)       # daily at 09:30 (local time)
@scheduler.weekly(weekday=0, hour=8)      # Monday 08:00
```

### DI — Extra Dependencies

```python
# scheduler.start() accepts **kwargs — injected by parameter name
scheduler.start(bot, db=pool, config=cfg)

@scheduler.interval(seconds=300)
async def job(bot, db):        # gets bot + db (config filtered out)
    ...

@scheduler.interval(seconds=300)
async def job(bot, **kwargs):  # gets bot + all extras (db, config)
    ...
```

---

## run_sync — Blocking Code in Async Handlers

Run synchronous / blocking functions (database queries, pandas, file I/O)
without blocking the event loop. Pure stdlib, zero dependencies.

```python
from vkworkspace.utils.sync import run_sync, sync_to_async

# 1. Wrap any blocking call
@router.message(Command("report"))
async def cmd_report(message: Message):
    df = await run_sync(pd.read_sql, "SELECT * FROM sales", conn)
    await message.answer(f"Rows: {len(df)}")

# 2. Decorator — converts sync function to async
@sync_to_async
def heavy_query(db, month: str) -> list[dict]:
    return db.execute(
        "SELECT * FROM kpi WHERE month = :m", {"m": month}
    ).fetchall()

@router.message(Command("kpi"))
async def cmd_kpi(message: Message, db):
    rows = await heavy_query(db, "2026-01")
    await message.answer(format_kpi(rows))
```

### When to Use

- **cx_Oracle / psycopg2** — synchronous DB drivers
- **pandas** — `read_sql`, `to_excel`, `DataFrame` operations
- **openpyxl / xlsxwriter** — Excel generation
- **subprocess** — calling external commands
- Any function that blocks for >50 ms

---

## Enums

```python
from vkworkspace.enums import (
    ChatAction,
    ChatType,
    ParseMode,
    EventType,
    ButtonStyle,
    PartType,
    StyleType,
)
```

- **ChatAction**: TYPING, LOOKING
- **ChatType**: PRIVATE, GROUP, CHANNEL
- **ParseMode**: MARKDOWNV2, HTML
- **ButtonStyle**: BASE, PRIMARY, ATTENTION
- **StyleType**: BOLD, ITALIC, UNDERLINE, STRIKETHROUGH, LINK, MENTION, INLINE_CODE, PRE, ORDERED_LIST, UNORDERED_LIST, QUOTE

---

## Types Reference

| Type | Module | Key Fields |
|------|--------|------------|
| `Message` | `vkworkspace.types` | msg_id, text, chat, from_user, parts, format, parent_topic |
| `CallbackQuery` | `vkworkspace.types` | query_id, callback_data, from_user, message |
| `Chat` | `vkworkspace.types` | chat_id, type, title |
| `Contact` | `vkworkspace.types.user` | user_id, first_name, last_name, nick |
| `ChatInfo` | `vkworkspace.types` | type, title, about, rules, is_public |
| `InputFile` | `vkworkspace.types` | file, filename; from_url(), from_base64() |
| `APIResponse` | `vkworkspace.types` | ok, msg_id, file_id |
| `Part` | `vkworkspace.types.message` | type, payload; as_mention, as_reply, as_forward, as_file |
| `FormatSpan` | `vkworkspace.types.message` | offset, length, url |
| `ParentMessage` | `vkworkspace.types.message` | chat_id, message_id, type |

Other exported types: `BotInfo`, `Button`, `ChangedChatInfoEvent`, `ChatMember`, `ErrorEvent`, `File`, `FilePayload`, `ForwardPayload`, `LeftChatMembersEvent`, `MentionPayload`, `MessageFormat`, `NewChatMembersEvent`, `Photo`, `ReplyMessagePayload`, `ReplyPayload`, `Subscriber`, `Thread`, `ThreadSubscribers`, `Update`, `User`, `UserInfo`

---

## Complete Example: Multi-Step Order Bot

```python
import asyncio
from vkworkspace import Bot, Dispatcher, F, Router
from vkworkspace.filters import Command, CallbackDataFactory
from vkworkspace.filters.state import StateFilter
from vkworkspace.fsm import FSMContext, State, StatesGroup
from vkworkspace.types import CallbackQuery, Message
from vkworkspace.utils.keyboard import InlineKeyboardBuilder

router = Router()

class OrderCB(CallbackDataFactory, prefix="order"):
    action: str
    product_id: int

class OrderForm(StatesGroup):
    choosing = State()
    confirming = State()

PRODUCTS = {1: "Laptop $999", 2: "Phone $699", 3: "Tablet $499"}

@router.message(Command("shop"))
async def cmd_shop(message: Message, state: FSMContext):
    builder = InlineKeyboardBuilder()
    for pid, name in PRODUCTS.items():
        builder.button(text=name, callback_data=OrderCB(action="select", product_id=pid).pack())
    builder.adjust(1)
    await state.set_state(OrderForm.choosing)
    await message.answer("Choose a product:", inline_keyboard_markup=builder.as_markup())

@router.callback_query(OrderCB.filter(F.action == "select"))
async def on_select(query: CallbackQuery, callback_data: OrderCB, state: FSMContext):
    product = PRODUCTS[callback_data.product_id]
    await state.update_data(product_id=callback_data.product_id, product=product)
    await state.set_state(OrderForm.confirming)

    builder = InlineKeyboardBuilder()
    builder.button(text="Confirm", callback_data=OrderCB(action="confirm", product_id=callback_data.product_id).pack())
    builder.button(text="Cancel", callback_data=OrderCB(action="cancel", product_id=0).pack())
    builder.adjust(2)

    if query.message:
        await query.message.edit_text(
            f"Order: {product}\nConfirm?",
            inline_keyboard_markup=builder.as_markup(),
        )
    await query.answer()

@router.callback_query(OrderCB.filter(F.action == "confirm"))
async def on_confirm(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    await query.answer(f"Ordered: {data['product']}!", show_alert=True)

@router.callback_query(OrderCB.filter(F.action == "cancel"))
async def on_cancel(query: CallbackQuery, state: FSMContext):
    await state.clear()
    await query.answer("Order cancelled.")

async def main():
    bot = Bot(token="TOKEN", api_url="https://myteam.mail.ru/bot/v1")
    dp = Dispatcher(session_timeout=300)
    dp.include_router(router)
    await dp.start_polling(bot)

asyncio.run(main())
```

---

## Installation

```bash
pip install vkworkspace                # core
pip install vkworkspace[redis]         # + Redis FSM storage
pip install vkworkspace[voice]         # + audio conversion (PyAV)
pip install "vkworkspace[markdown]"    # + from_markdown (markdown-it-py)
pip install "vkworkspace[i18n]"        # + translations (Babel)
pip install vkworkspace[all]           # everything
```

## Key Imports

```python
from vkworkspace import Bot, BotServer, Dispatcher, RedisListener, Router, Scheduler, F, BaseMiddleware
from vkworkspace.types import Message, CallbackQuery, InputFile
from vkworkspace.filters import Command, CallbackData, CallbackDataFactory, ChatTypeFilter
from vkworkspace.filters.state import StateFilter
from vkworkspace.filters.regexp import RegexpFilter
from vkworkspace.fsm import FSMContext, State, StatesGroup
from vkworkspace.fsm.storage.memory import MemoryStorage
from vkworkspace.fsm.scene import After, Scene, SceneRegistry, ScenesManager, on
from vkworkspace.handlers import CallbackQueryHandler, ErrorHandler, MessageHandler
from vkworkspace.utils.i18n import FSMI18nMiddleware, I18n, gettext as _, lazy_gettext as __
from vkworkspace.utils.keyboard import InlineKeyboardBuilder
from vkworkspace.utils.paginator import Paginator, PaginationCB
from vkworkspace.utils.actions import typing_action, ChatActionMiddleware, ChatActionSender
from vkworkspace.utils.text import html, md, Text, Bold, Italic, Code, Link, split_text, as_list, as_section, as_key_value
from vkworkspace.formatting import from_html, from_markdown
from vkworkspace.utils.format_builder import FormatBuilder
from vkworkspace.utils.sync import run_sync, sync_to_async
from vkworkspace.utils.scheduler import Scheduler
from vkworkspace.enums import ButtonStyle, ChatAction, ParseMode, ChatType
from vkworkspace.exceptions import VKTeamsAPIError, VKTeamsNetworkError, VKTeamsHTTPError, VKWorkspaceError
```
---

## VK Teams API Quirks

Verified behaviours discovered via live event logging. Not in official docs.

### Inline keyboard is echoed back in callbackQuery

When a button is pressed, VK Teams includes the **full keyboard markup** in the
`callbackQuery` event inside `message.parts[0]` (`type == "inlineKeyboardMarkup"`).
Use `message.inline_keyboard` to read it without storing it separately:

```python
@router.callback_query()
async def on_cb(cq: CallbackQuery):
    kbd = cq.message.inline_keyboard if cq.message else None
    # kbd = [[{"text": "...", "callbackData": "...", "style": "..."}], ...]
```

### URL buttons do NOT fire callbackQuery — confirmed

Buttons with `url=` open a browser link but send **absolutely no event to the bot**.
Verified: raw event logger (which catches every server response before routing)
recorded complete silence for 24+ seconds while URL button was pressed repeatedly.

```python
builder.button(text="Open site", url="https://example.com")  # bot sees nothing
builder.button(text="Action", callback_data="action:do")      # fires callbackQuery
```

Do not mix `url=` and `callback_data=` on the same button expecting both to work —
`url=` silently wins and no callback is sent.

### callbackQuery.message.from_user = bot, not user

`message.from_user` inside `callbackQuery` is the **bot** that sent the keyboard.
The **user who pressed the button** is `callbackQuery.from_user`.

### queryId format

`SVR:{user_id}:{bot_id}:{unix_ms}:{seq}-{unix_s}`

### Thread architecture

Each thread gets its own chat ID (`thread_id` from `threads/add`).
Thread messages arrive as `newMessage` with `parent_topic` set:

- `message.chat.chat_id` = thread's own chat ID (NOT original group/channel)
- `message.thread_root_chat_id` = original chat ID
- `message.thread_root_message_id` = root message ID (int)
- `parent_topic.type` = `"message"` (not `"thread"`)
- `message.answer()` replies into the thread

### Channel comments = thread messages (automatic)

Bot added to a channel automatically receives all post comments as `newMessage`
with `is_thread_message == True` — no subscription needed.

### deletedMessage only fires in private chats

Group/channel deletions are invisible to bots.
In private chats: proper `deletedMessage` + ghost `newMessage` (same `msgId`,
`editedTimestamp` set, `text=None`, `is_edited=True`).

```python
@router.message(F.is_edited == False)  # guard against ghost delete events
async def on_msg(message: Message): ...
```

### File with caption — text field absent

Single file with caption: `text=None`; the caption is in `parts[0].payload.caption`.
Multi-file with caption: `text` = the file URLs, one per line, then the caption.
`message.caption` / `message.content` give the caption in both cases (without URLs).
A mention in a caption has no `mention` part — only the caption's `format.mention`;
`message.mentions` / `mentioned_user_ids` / `MentionFilter` include it (id, no name).

### Forward — no top-level text

`message.text = None`. Content in `message.forwards[0].text`.

### Reactions and admin actions not exposed

Emoji reactions, admin grant/revoke/block send no bot events.

### Private chat chatId == userId

`message.chat.chat_id` in private chat equals the other user's email-like ID.

### threads/subscribers/get — Bad request

Fails even with a valid `thread_id` from `threads/add`. Do not rely on it.

