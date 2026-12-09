# vkworkspace

**Полностью асинхронный** фреймворк для создания ботов для **VK Teams** (VK WorkSpace / VK SuperApp), вдохновлённый [aiogram 3](https://github.com/aiogram/aiogram).

Современная замена официальной библиотеке [mail-ru-im/bot-python](https://github.com/mail-ru-im/bot-python) (`mailru-im-bot`).

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/TimmekHW/vkworkspace/blob/main/LICENSE)
[![PyPI](https://img.shields.io/pypi/v/vkworkspace.svg)](https://pypi.org/project/vkworkspace/)
[![Downloads/month](https://img.shields.io/pypi/dm/vkworkspace.svg)](https://pypi.org/project/vkworkspace/)
[![Downloads](https://static.pepy.tech/badge/vkworkspace)](https://pepy.tech/projects/vkworkspace)

> **[README in English](https://github.com/TimmekHW/vkworkspace/blob/main/README.md)**

> **🤖 Разработка с помощью LLM:** Отправьте файл [`llm_full.md`](https://github.com/TimmekHW/vkworkspace/blob/main/llm_full.md) любой LLM (ChatGPT, Claude, Gemini и др.) — она узнает весь API фреймворка и сможет писать хендлеры, клавиатуры, FSM-диалоги, middleware и многое другое без чтения документации.

## Оглавление

- [vkworkspace vs mailru-im-bot](#vkworkspace-vs-mailru-im-bot)
- [Зачем async?](#зачем-async)
- [Возможности](#возможности)
- [Установка](#установка)
- [Быстрый старт](#быстрый-старт)
- [Настройка бота](#настройка-бота)
- [Диспетчер](#диспетчер)
- [Роутер и типы событий](#роутер-и-типы-событий)
- [Фильтры](#фильтры)
- [Форматирование текста](#форматирование-текста)
- [Inline-клавиатуры](#inline-клавиатуры)
- [FSM (конечный автомат состояний)](#fsm-конечный-автомат-состояний)
- [Middleware (промежуточное ПО)](#middleware-промежуточное-по)
- [Переводы (i18n)](#переводы-i18n)
- [Методы объекта Message](#методы-объекта-message)
- [Все методы Bot API](#все-методы-bot-api)
- [Инъекция зависимостей в хендлеры](#инъекция-зависимостей-в-хендлеры)
- [Мини-приложения + Боты](#мини-приложения--боты)
- [BotServer и RedisListener](#botserver-и-redislistener)
- [Версии и совместимость](#версии-и-совместимость)
- [Тестирование](#тестирование)
- [Примеры](#примеры)
- [Структура проекта](#структура-проекта)
- [Требования](#требования)
- [Контакты](#контакты)
- [Лицензия](#лицензия)

## vkworkspace vs mailru-im-bot

Официальная библиотека [mailru-im-bot](https://github.com/mail-ru-im/bot-python) — синхронная, основана на `requests` и не обновлялась годами. **vkworkspace** — полностью асинхронная переработка с нуля с современным опытом разработки.

### Сравнение возможностей

| | mailru-im-bot | vkworkspace |
|---|:---:|:---:|
| **HTTP-клиент** | `requests` (sync) | `httpx2` (async) |
| **Модели данных** | сырые `dict` | Pydantic v2 |
| **Router / Dispatcher** | — | aiogram совместимые|
| **Магические фильтры (`F`)** | — | `F.text`, `F.chat.type == "private"` |
| **FSM (автомат состояний)** | — | бэкенды Memory + Redis |
| **Middleware** | — | inner/outer, per-event |
| **Конструктор клавиатур** | — | `InlineKeyboardBuilder` |
| **Rate limiter** | — | встроенный token-bucket |
| **Повторы, самовосстановление после сбоев** | — | 5xx и сетевые ошибки, замена залипшего пула |
| **Управление SSL** | — | `verify_ssl=False` |
| **Прокси** | — | параметр `proxy=` |
| **Инъекция зависимостей** | — | авто-инжект `bot`, `state`, `command` |
| **Кастомные префиксы** | — | `prefix=("/", "!", "")` |
| **Обработка ошибок** | — | `@router.error()` |
| **Type hints** | частично | полные |

### Бенчмарк скорости

Тесты на Python 3.11, корпоративный инстанс VK Teams. 5 раундов на дисциплину, значения — медиана:

```
                          mailru-im-bot    vkworkspace     победитель
                          (requests sync)  (httpx2 async)
 Bot Info (self/get)         34 мс            33 мс        ~ничья
 Send Text                   82 мс           109 мс        mailru-im-bot
 Send Keyboard               97 мс            90 мс        vkworkspace
 Edit Message                57 мс            44 мс        vkworkspace
 Delete Message              33 мс            38 мс        mailru-im-bot
 Chat Info                   43 мс            42 мс        ~ничья
 Send Actions                30 мс            28 мс        vkworkspace
 BURST (10 сообщ.)         1110 мс           335 мс        vkworkspace (3.3x!)
                          ───────────────────────────────────────────
 Счёт                         2                4           побеждает vkworkspace
```

**Главный вывод:** На одиночных последовательных запросах обе библиотеки в пределах шума сети (~1 мс разницы). Но когда нужно отправить несколько сообщений или обработать параллельных пользователей, async побеждает с разгромом — **в 3.3 раза быстрее** на burst-операциях через `asyncio.gather()`.

Framework overhead — **НОЛЬ** в реальных условиях. Сетевая задержка доминирует на 99%+ от общего времени.

## Зачем async?

Боты VK Teams 99% времени ждут сеть. Синхронные фреймворки (`requests`) блокируют весь процесс на каждом API-вызове. **vkworkspace** использует `httpx2.AsyncClient` и `asyncio` — пока один запрос ждёт ответ, бот обрабатывает другие сообщения.

## Возможности

- **100% async** — `httpx2` + `asyncio`, ноль блокирующих вызовов, реальная конкурентность
- **API как в aiogram** — `Router`, `Dispatcher`, магический фильтр `F`, middleware, FSM
- **Типобезопасность** — Pydantic v2 модели для всех типов API, полные type hints
- **Гибкая фильтрация** — `Command`, `StateFilter`, `ChatTypeFilter`, `CallbackData`, фильтры `Reply/Forward/File/Image/Video/Audio/Voice/Sticker/Mention/Sender/URL`, regex, магические фильтры
- **Кастомные префиксы команд** — `Command("start", prefix=("/", "!", ""))` для любого стиля
- **FSM** — конечный автомат состояний с бэкендами Memory и Redis
- **Сцены** — шаг диалога классом со своими хендлерами, «назад» и «выход», как `aiogram.fsm.scene`
- **Классовые хендлеры** — `MessageHandler`, `CallbackQueryHandler`, `ErrorHandler`, как в aiogram
- **Переводы** — `I18n`, `gettext` / `lazy_gettext` и middleware языка, как `aiogram.utils.i18n`
- **Middleware** — пайплайн inner/outer для логирования, авторизации, троттлинга
- **Форматирование текста** — хелперы `md`, `html` для MarkdownV2/HTML + `FormatBuilder` для offset/length + `split_text` для длинных сообщений
- **Markdown от LLM** — `from_markdown()` переводит GFM в то, что рисует ваша версия сервера VK Teams (диалекты по файлу на версию), и режет длинные ответы, не ломая разметку
- **Конструктор клавиатур** — fluent API для inline-клавиатур со стилями кнопок
- **Rate limiter** — встроенный ограничитель запросов (`rate_limit=5` = макс. 5 запросов/сек)
- **Переживает сбои** — повторы при 5xx и сетевых ошибках, поллинг, который не умирает молча, предел времени на каждый вызов, замена залипшего пула соединений без рестарта
- **«Format error» чинится сам** — отклонённое сервером сообщение уходит заново с исправленным HTML или простым текстом
- **Middleware запросов** — обёртка вокруг каждого вызова Bot API: метрики, аудит, своя политика повторов
- **Сертификаты находятся сами** — хранилище Windows (компьютера и пользователя), системный бандл Linux-образа, бандл, примонтированный в под; корень Минцифры идёт в комплекте для машин, где его нет
- **Управление SSL** — отключение проверки SSL для on-premise с самоподписанными сертификатами
- **Таймаут FSM-сессий** — автоочистка брошенных FSM-форм после настраиваемого периода неактивности
- **Прокси** — маршрутизация API-запросов через корпоративный прокси
- **Роутинг отредактированных сообщений** — `handle_edited_as_message=True` для обработки правок как новых сообщений
- **Хуки жизненного цикла** — `on_startup` / `on_shutdown` для инициализации и очистки
- **Обработка ошибок** — `@router.error()` для перехвата исключений
- **Мульти-бот polling** — `dp.start_polling(bot1, bot2)` для нескольких ботов
- **9 типов событий** — сообщения, правки, удаления, закрепления, вход/выход участников, инфо чата, callback
- **Python 3.11 — 3.15**, включая сборку без GIL (free-threaded): тесты идут и на ней

## Установка

```bash
pip install vkworkspace
```

С Redis хранилищем для FSM:

```bash
pip install vkworkspace[redis]
```

С конвертацией Markdown (`from_markdown`, для ответов LLM):

```bash
pip install "vkworkspace[markdown]"
```

С переводами (`vkworkspace.utils.i18n`, ставит Babel):

```bash
pip install "vkworkspace[i18n]"
```

## Быстрый старт

```python
import asyncio
from vkworkspace import Bot, Dispatcher, Router, F
from vkworkspace.filters import Command
from vkworkspace.types import Message

router = Router()

@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer("Привет! Я твой бот.")

@router.message(F.text)
async def echo(message: Message) -> None:
    await message.answer(message.text)

async def main() -> None:
    bot = Bot(token="ТВОЙ_ТОКЕН", api_url="https://myteam.mail.ru/bot/v1")
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

asyncio.run(main())
```

> **API URL:** У каждой компании свой URL для API VK Teams (VK WorkSpace). Уточняйте у своего интегратора или IT-отдела. Примеры:
> - `https://myteam.mail.ru/bot/v1` (Mail.ru по умолчанию)
> - `https://api.workspace.company.com/bot/v1` (on-premise)

> Даже в SaaS-инсталляциях URL может отличаться — всегда уточняйте у администратора.

## Настройка бота

```python
bot = Bot(
    token="ТВОЙ_ТОКЕН",
    api_url="https://myteam.mail.ru/bot/v1",
    timeout=30.0,               # Таймаут запроса (секунды)
    poll_time=60,               # Таймаут long-poll (секунды)
    rate_limit=5.0,             # Макс 5 запросов/сек (None = без ограничений)
    proxy="http://proxy:8080",  # HTTP-прокси для корпоративных сетей
    parse_mode="HTML",          # Режим парсинга по умолчанию (None = обычный текст)
    retry_on_5xx=3,             # До 3 повторов при 5xx и сетевых ошибках (None = отключено)
    format_fallback=True,       # Переотправить сообщение, отклонённое с «Format error» (False = исключение)
    at_least_once=False,        # True = повторять отправку и после неизвестного результата (возможен дубль)
    verify_ssl=True,            # Доверять тому же, чему доверяет машина (False = небезопасно, крайний случай)
    mincifry=True,              # Доверять корню Минцифры (on-premise VK Teams в РФ)
)
```

### Rate Limiter (ограничитель запросов)

Встроенный rate limiter предотвращает блокировку API:

```python
# Макс 10 запросов в секунду — фреймворк ставит остальные в очередь
bot = Bot(token="TOKEN", api_url="URL", rate_limit=10)
```

### Прокси

В корпоративных сетях часто нужен прокси. Параметр `proxy` применяется только к API-запросам.
Если он не задан, берётся переменная окружения **`VKT_PROXY`** (например, `VKT_PROXY=http://proxy:9090`):

```python
bot = Bot(
    token="TOKEN",
    api_url="https://api.internal.corp/bot/v1",
    proxy="http://corp-proxy.internal:3128",
)
```

### Повторы

Неудачный вызов повторяется с растущей паузой — до 1с, 2с, 4с (макс 8с). Пауза каждый раз немного случайная, чтобы много ботов не возвращались к серверу одновременно:

```python
bot = Bot(token="TOKEN", api_url="URL", retry_on_5xx=3)    # 3 повтора (по умолчанию)
bot = Bot(token="TOKEN", api_url="URL", retry_on_5xx=None)  # Отключено
```

| Что случилось | Для каких методов повторяем |
|---|---|
| HTTP 5xx, кроме 504; `"Server error"` | для всех |
| Запрос не ушёл: ошибка соединения, прокси или пула | для всех |
| Результат неизвестен: таймаут чтения, «Server disconnected without sending a response», HTTP 504 (шлюз не дождался сервера), `"Request timed out"` | для всех, кроме `sendText`, `sendTextWithDeeplink`, `sendFile`, `sendVoice`, `createChat`, `threads/add` — повтор может создать дубль |

Создающий метод с неизвестным результатом поднимает `VKTeamsOutcomeUnknown` (см. [Ошибки](#ошибки)). `answerCallbackQuery` вызывается один раз, без повторов: `queryId` одноразовый, а подтверждение нажатия через несколько секунд уже не нужно.

Сообщение лучше получить дважды, чем не получить вовсе? Включите `at_least_once`:

```python
bot = Bot(token="TOKEN", api_url="URL", at_least_once=True)
```

Тогда `send_text`, `send_text_with_deeplink`, `send_file` и `send_voice` повторяются и после неизвестного результата (HTTP 504, таймаут чтения, обрыв, `"Request timed out"`) — в пределах `retry_on_5xx` и предела времени вызова. Сообщение может прийти дважды: защиты от дублей на сервере нет, `request_id` её не даёт. `create_chat` и `threads_add` после неизвестного результата не повторяются никогда. Если повторы кончились, а результат так и неизвестен, поднимается `VKTeamsOutcomeUnknown`.

Повторы укладываются в предел времени вызова (см. ниже): когда времени на новую попытку не осталось, вызов завершается ошибкой.

### Сетевые сбои

Бот сам восстанавливается после сетевого сбоя — без рестарта и без настроек:

- **Поллинг не останавливается на ошибке** — ни на сетевой, ни на HTTP 404 / 5xx от сервера. Повторяет попытки с паузой до 1с → 5с, каждую неудачную попытку пишет как `WARNING`, каждую 10-ю подряд — как `ERROR` со временем без событий.
- **Зависший обработчик не останавливает бота.** Каждое событие обрабатывается в своей задаче (см. [Диспетчер](#диспетчер)).
- **У каждого вызова есть предел времени — вместе со всеми повторами:** `timeout + 25` секунд, у long-poll — `poll_time + timeout + 25`. У отправки и скачивания файлов общего предела нет — они идут столько, сколько нужно файлу.
- **У long-poll свой пул соединений.** Отправки, которые зависли на сервере и заняли основной пул, не заставляют `events/get` ждать свободного соединения.
- **Залипший пул соединений заменяется.** За HTTP-прокси сорванное TLS-рукопожатие оставляет соединение, которое HTTP-клиент не освобождает; когда их набирается достаточно, каждый запрос вечно ждёт свободного соединения. Бот это замечает и переходит на новый пул; вызовы в полёте завершаются на старом.
- **Кто отвечает за прокси.** `python scripts/check_proxy.py https://<сервер>/bot/v1/self/get --proxy http://<прокси>:<порт>` — только стандартная библиотека, без токена: ответ прокси на `CONNECT`, сертификат, который бот видит через туннель (издатель, срок, принимает ли его хранилище машины), и заголовки ответа сервера. Если сертификат выдан CA самого прокси, прокси расшифровывает трафик и может сам отвечать на запросы, например `504`.

### Ошибки

Любой сбой вызова — сеть, HTTP, ответ сервера — метод `Bot` поднимает как `VKWorkspaceError`:

```python
from vkworkspace.exceptions import (
    VKTeamsAPIError, VKTeamsHTTPError, VKTeamsNetworkError, VKTeamsOutcomeUnknown,
)

try:
    await bot.send_text(chat_id, "Привет")
except VKTeamsOutcomeUnknown:      # запрос мог дойти, ответа нет — сообщение могло прийти
    ...                            # не повторяйте вслепую: сначала проверьте чат
except VKTeamsAPIError as e:       # сервер ответил ok=false
    print(e.method, e.message)     # "messages/sendText", "Permission denied"
except VKTeamsNetworkError as e:   # ответа нет: соединение, прокси, TLS, таймаут
    print(e.message, e.original)   # "ReadTimeout", исключение httpx2
except VKTeamsHTTPError as e:      # HTTP 4xx / 5xx от шлюза
    print(e.status_code, e.details)  # 504, «612 ms; Server: angie; …»
```

`VKTeamsOutcomeUnknown` поднимают методы, которые создают что-то новое (`send_text`, `send_text_with_deeplink`, `send_file`, `send_voice`, `create_chat`, `threads_add`), после таймаута чтения, обрыва, HTTP 504, `"Request timed out"` или предела времени вызова. Библиотека такой вызов не повторяет, чтобы не создать дубль. Это исключение одновременно и прежний класс — `VKTeamsNetworkError`, `VKTeamsHTTPError` (504) или `VKTeamsAPIError`, — так что `except` из примера выше работают и без него; поля те же: `method`, `message`, `original`.

HTTP-клиент — деталь реализации: ловите типы библиотеки, а не `httpx2.*`. Исходное исключение `httpx2` лежит в `.original`. Страница прокси вместо ответа Bot API (HTTP 200 с HTML) — тоже `VKTeamsNetworkError`. Скачивание — `download_file`, `InputFile.from_url` — поднимает `FileDownloadError`.

У `VKTeamsHTTPError` есть `details` — кто ответил: время вызова, заголовки, по которым видно сервер или прокси (`Server`, `Via`, `X-Squid-Error`, `X-Cache`, `X-Cache-Lookup`, `Proxy-Agent`, `Content-Type`), и начало тела; токен в нём скрыт. Это же попадает в текст исключения и в предупреждение о повторе: `HTTP 504 (612 ms; Server: angie; Content-Type: text/html; body: '<html>…')`. По нему видно, кто вернул ошибку — сам сервер или прокси между ботом и сервером.

### Middleware запросов

Обёртка вокруг каждого вызова Bot API — метрики, аудит, своя политика повторов:

```python
@bot.request_middleware
async def timing(make_request, endpoint, params, files):
    started = time.monotonic()
    try:
        return await make_request(endpoint, params, files)
    finally:
        metrics.observe(endpoint, time.monotonic() - started)
```

Middleware видит один логический вызов; встроенные повторы происходят внутри `make_request`. В `params` под ключом `"token"` лежит токен бота.

### «Format error» чинится сам

Когда сервер отклоняет сообщение с «Format error», бот не падает, а отправляет заново:

1. HTML пересобирается через [`from_html`](#markdown--vk-teams-ответы-llm) — незакрытые теги, одиночные `<` и `&`, вложенность, которую сервер не отображает;
2. если и это отклонено (или сообщение в MarkdownV2) — текст уходит без разметки.

Откуда берётся текст без разметки: у сообщения, переданного деревом `Text`, — из дерева (`as_plain()`): ссылки как `текст (url)`, пункты списка с `•`, ни звёздочек, ни скобок. У готовой строки MarkdownV2 дерева нет, с неё снимается только экранирование, знаки разметки остаются. Поэтому отформатированный текст лучше передавать деревом.

Пользователь получает сообщение, в лог пишется `WARNING` — без текста сообщения, сам текст пишется на уровне DEBUG. Отключается через `Bot(format_fallback=False)`.

### Логи и личные данные

Выше DEBUG библиотека не пишет в лог личные данные: id людей, тексты сообщений, параметры запросов, сырые события, значения полей. Групповой чат называется своим id (`…@chat.agent`), личный чат и человек — псевдонимом вида `#1a2b3c4d`: он одинаков для одного id в пределах процесса и ничего не значит вне его. Подробности для отладки — на уровне DEBUG логгера `vkworkspace`.

### SSL-верификация (Минцифры / приватный CA)

При `verify_ssl=True` (по умолчанию) бот доверяет тому же, чему доверяет машина, на которой он запущен. Сертификаты **находятся сами**, настраивать ничего не нужно:

| Где лежит сертификат CA | Кто находит |
|---|---|
| Windows — хранилище компьютера, хранилище текущего пользователя, групповая политика | сертификат проверяет сама ОС (httpx2) |
| Связка ключей macOS | сертификат проверяет сама ОС (httpx2) |
| Linux-образ с пересобранным системным бандлом: Debian / Ubuntu, Alpine, RHEL / Fedora / РЕД ОС | системное хранилище OpenSSL (httpx2) |
| `SSL_CERT_FILE` / `SSL_CERT_DIR` — например, бандл, примонтированный в под Kubernetes | httpx2 |
| Скопирован в `/usr/local/share/ca-certificates`, `/etc/pki/ca-trust/source/anchors` и подобные, но `update-ca-certificates` / `update-ca-trust` не запускали | vkworkspace |
| Файл `.cer` в таком каталоге — `update-ca-certificates` в Debian пропускает это расширение, даже когда его запускают; двоичный (DER) `.cer` пропускает и Alpine | vkworkspace |
| Файл примонтирован в `/etc/ssl/certs` без хеш-ссылки | vkworkspace |
| `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` | vkworkspace |
| Python собран не дистрибутивом (uv, pyenv, conda) и не знает путь к системному бандлу | httpx2 + vkworkspace |

Поэтому корень **Минцифры**, который уже есть в образе, в хранилище Windows или в примонтированном бандле, работает без настроек. Посмотреть, что найдено на машине:

```bash
python -c "from vkworkspace.client.ssl_utils import describe_trust; print(describe_trust())"
```

Для машин, где его нет, корень Минцифры идёт в комплекте с пакетом — включается одним переключателем, как удобнее:

```python
bot = Bot(token="TOKEN", api_url="URL", mincifry=True)          # флаг
bot = Bot(token="TOKEN", api_url="URL", verify_ssl="mincifry")  # то же самое
# или без правки кода:  VKT_MINCIFRY=1
```

Остальные случаи:

```python
from vkworkspace import Bot, make_ssl_context

bot = Bot(..., verify_ssl="/certs/corp-ca.pem")      # приватный корпоративный CA, поверх дефолтов
bot = Bot(..., verify_ssl=make_ssl_context(system_store=False, cafile="/certs/only-this.pem"))  # только этот CA и ничего больше
bot = Bot(..., verify_ssl=False)                      # крайний случай, небезопасно
```

При ошибке проверки поднимается `SSLVerificationError`; в его тексте сказано, найден ли корень Минцифры на машине и что делать.

### Пользователи и упоминания

`user_id` → ФИО → упоминание, и обратно:

```python
# user_id -> ФИО / упоминание
user = await bot.get_user("ivanov@company.ru")
user.full_name                                   # "Иван Иванов"
user.mention                                     # "@[ivanov@company.ru]"
await bot.get_user_name("ivanov@company.ru")     # "Иван Иванов"

# ник -> user_id (у ботов — числовой ID из URL аватарки)
info = await bot.get_user("alert_bot")
info.user_id, info.is_bot

# упоминание -> user_id (входящее сообщение)
@router.message(F.mentions)
async def on_mention(message: Message):
    message.mentioned_user_ids                   # ["petrov@company.ru"]
    who = message.mentions[0]
    who.user_id, who.full_name, who.mention
    await message.answer(f"{message.from_user.mention}, принял")
```

`full_name` / `mention` / `mention_md` есть у любого объекта-пользователя
(`message.from_user`, `message.mentions[i]`, участники чата, `bot.get_me()`).
Упоминание в подписи к файлу тоже входит в `mentions` и `MentionFilter`: VK Teams присылает его
не отдельной частью, а только в разметке подписи, поэтому у такого упоминания есть id, но нет имени.
Результаты `get_user` кэшируются на время жизни бота — `cache=False`, чтобы обойти, `bot.clear_user_cache()`, чтобы сбросить.

### Скачивание файлов (как в aiogram)

Файлы, которые прислал пользователь, скачиваются прямо из `Message`:

```python
@router.message(F.files)
async def on_file(message: Message):
    data = await message.download()               # -> bytes
    path = await message.download("/downloads/")  # -> Path (имя с сервера)
    await message.download("/tmp/report.pdf")     # точный путь
    paths = await message.download_all("/downloads/")  # все вложения -> list[Path]

    # или c конкретного вложения / через bot
    await message.files[0].download("/downloads/")
    await bot.download(message.files[0])
```

Низкоуровнево — по ID или URL:

```python
data = await bot.download_file(file_id)                 # -> bytes
path = await bot.download_file(file_id, "/downloads/")  # -> Path (имя с сервера)
await bot.download_file_by_url(url)                      # если URL уже есть
```

> **Почему скачивание отдавало 500:** в подписанном URL `token` содержит `:`.
> При передаче через `params=` в `httpx`/`requests` он кодируется в `%3A`, и
> файловый хост отвечает **HTTP 500**. Эти методы дописывают токен в строку
> URL — он уходит как есть (как в `curl`).

### Режим парсинга по умолчанию

`parse_mode` можно указать в **двух местах** — глобально на `Bot` или для конкретного сообщения в `answer()` / `reply()` / `send_text()`:

```python
from vkworkspace.enums import ParseMode

# ── 1. Глобальный дефолт на Bot ──────────────────────────────────
# Применяется ко ВСЕМ send_text / answer / reply / edit_text / send_file
bot = Bot(
    token="TOKEN",
    api_url="https://myteam.mail.ru/bot/v1",
    parse_mode=ParseMode.HTML,  # или ParseMode.MARKDOWNV2
)

# parse_mode="HTML" отправляется автоматически — передавать не нужно
await message.answer(f"{html.bold('Привет')}, мир!")

# ── 2. Переопределить для конкретного сообщения ──────────────────
await message.answer("*жирный*", parse_mode=ParseMode.MARKDOWNV2)

# ── 3. Отключить для конкретного сообщения ───────────────────────
await message.answer("обычный текст", parse_mode=None)
```

> **Подсказка:** автодополнение IDE работает — наберите `parse_mode=ParseMode.` и редактор предложит `HTML` и `MARKDOWNV2`.

## Диспетчер

```python
dp = Dispatcher(
    storage=MemoryStorage(),            # Хранилище FSM (по умолчанию: MemoryStorage)
    fsm_strategy="user_in_chat",        # Чей это разговор: "user_in_chat", "chat", "global_user"
    handle_edited_as_message=False,     # Роутить правки в @router.message
    db=pool,                            # Данные приложения: придут в хендлеры, фильтры, middleware, хуки
)
dp["config"] = settings                 # то же самое

# Хуки жизненного цикла получают то, что назвали: bot, bots, dispatcher, router, данные приложения
@dp.on_startup
async def on_start(bot: Bot, db: Database):
    me = await bot.me()                 # профиль бота, спрашивается один раз
    await db.connect()

@dp.on_shutdown
async def on_stop(db: Database):
    await db.close()

# Подключение роутеров
dp.include_router(router)
dp.include_routers(admin_router, user_router)

# Запуск polling (поддерживает несколько ботов)
await dp.start_polling(bot)
await dp.start_polling(bot1, bot2, skip_updates=True)
dp.run_polling(bot)                     # из обычного скрипта: сам запускает цикл событий
```

Перед опросом диспетчер спрашивает у сервера, кто этот бот: токен, который сервер отверг трижды подряд, — это `InvalidToken` при старте, а не бот, который вечно опрашивает и никому не отвечает. Пустой токен или токен с пробелом и переводом строки — `InvalidToken` уже в `Bot()`. `await dp.stop()` ждёт полной остановки: обработчики закончили, хуки отработали, боты закрыты.

Каждое событие обрабатывается в своей задаче, поэтому медленный или зависший обработчик не задерживает поллинг и другие разговоры. События **одного разговора** обрабатываются по одному, в порядке прихода: шаги FSM и нажатие кнопки после сообщения не обгоняют друг друга. Чей это разговор, задаёт `fsm_strategy` — это тот же ключ, что у состояния FSM:

| `fsm_strategy` | Разговор | Групповой чат |
|---|---|---|
| `"user_in_chat"` (по умолчанию) | человек в чате | участники обрабатываются одновременно, у каждого своё состояние |
| `"chat"` | весь чат | по одному событию на чат, одно состояние на всех |
| `"global_user"` | человек во всех чатах сразу | участники обрабатываются одновременно |

Если обработчики группового чата меняют общее состояние (одна заявка или один инцидент на чат) и исход зависит от порядка, ставьте `Dispatcher(fsm_strategy="chat")`. В личке чат и человек совпадают, разницы нет. События без автора — вход и выход участников, смена информации о чате — относятся к своему чату.

Следующее событие разговора ждёт предыдущий обработчик, сколько бы тот ни работал: порядок не нарушается. Пока событие ждёт, раз в 60 секунд работы обработчика в лог пишется WARNING — чей разговор (групповой чат по id, личный — псевдонимом), какое событие обрабатывается и сколько событий его ждут (`Dispatcher.SLOW_HANDLER_WARNING`, `None` — не писать). У методов бота свои сроки; внешнему вызову, который может зависнуть, срок ставит обработчик — например, `async with asyncio.timeout(120):`.

```python
await dp.start_polling(
    bot,
    tasks_concurrency_limit=50,    # не больше 50 работающих обработчиков на бота (по умолчанию без лимита)
    tasks_shutdown_timeout=10,     # при остановке столько ждать работающие обработчики (по умолчанию 10с)
)
```

### Роутинг отредактированных сообщений

При `handle_edited_as_message=True` отредактированные сообщения попадают в хендлеры `@router.message` вместо `@router.edited_message`. Удобно, когда нужно получать обновление данные:

```python
dp = Dispatcher(handle_edited_as_message=True)

# Этот хендлер срабатывает И на новые, И на отредактированные сообщения
@router.message(F.text)
async def handle_text(message: Message) -> None:
    await message.answer(f"Получил: {message.text}")
```

## Роутер и типы событий

```python
router = Router(name="my_router")

# Все 9 поддерживаемых типов событий:
@router.message(...)              # Новое сообщение
@router.edited_message(...)       # Отредактированное сообщение
@router.deleted_message(...)      # Удалённое сообщение
@router.pinned_message(...)       # Закреплённое сообщение
@router.unpinned_message(...)     # Откреплённое сообщение
@router.new_chat_members(...)     # Пользователи вошли
@router.left_chat_members(...)    # Пользователи вышли
@router.changed_chat_info(...)    # Изменилась информация о чате
@router.callback_query(...)       # Нажата кнопка

# Подроутеры для модульного кода
admin_router = Router(name="admin")
user_router = Router(name="user")
main_router = Router()
main_router.include_routers(admin_router, user_router)

# Фильтр на весь роутер: не прошёл — роутер и его подроутеры пропускают событие
admin_router.message.filter(SenderFilter(["boss@corp"]))
```

Роутер пробует свои хендлеры по порядку регистрации, затем подроутеры по порядку подключения; событие берёт первый хендлер, чьи фильтры прошли. `include_router` возвращает подключённый роутер и не даст собрать петлю.

### Классовые хендлеры

Как `aiogram.handlers`: класс вместо функции, событие в `self.event`, данные в `self.data`.

```python
from vkworkspace.handlers import CallbackQueryHandler, MessageHandler, MessageHandlerCommandMixin

@router.message(Command("order"))
class Order(MessageHandlerCommandMixin, MessageHandler):
    async def handle(self) -> None:
        await self.event.answer(f"Заказ {self.command.args}")   # self.bot, self.chat, self.from_user

@router.callback_query(F.callback_data == "save")
class Save(CallbackQueryHandler):
    async def handle(self) -> None:
        await self.event.answer("Сохранено")
```

Для ошибок — `ErrorHandler`: `self.exception`, `self.exception_name`, `self.exception_message`.

### Обработка ошибок

Обработчик ошибок получает `ErrorEvent`: исключение, сырое событие и типизированное событие (`Message`, `CallbackQuery`, …; `None`, если событие не разобралось), а по имени — данные события (`event_chat`, `event_from_user`, `state`, данные приложения). Сюда попадают ошибки хендлеров, фильтров, middleware, хранилища FSM и разбора события.

```python
from vkworkspace.filters import ExceptionMessageFilter, ExceptionTypeFilter
from vkworkspace.types import ErrorEvent

@router.error(ExceptionTypeFilter(VKTeamsNetworkError))
async def on_network(event: ErrorEvent) -> None:
    logger.warning("Сеть: %s", event)

@router.error()
async def on_error(event: ErrorEvent) -> None:
    logger.error("Событие %s упало", event.update.event_id, exc_info=event.exception)
    if isinstance(event.event, Message):
        await event.event.answer("Что-то пошло не так, мы уже разбираемся")
```

Ошибку, которую обработчик ошибок обработал, библиотека не пишет в лог как ERROR; необработанная пишется со стеком. Обработчик 2.x, у которого первый параметр — исключение (`error: Exception`, `exc`, `e`), по-прежнему получает исключение, с `DeprecationWarning`, до 4.0.

## Фильтры

### Фильтр команд

```python
from vkworkspace.filters import Command

# Базовое использование
@router.message(Command("start"))
@router.message(Command("help", "info"))     # Несколько команд

# Кастомные префиксы
@router.message(Command("start", prefix="/"))           # Только /start
@router.message(Command("menu", prefix=("/", "!", ""))) # /menu, !menu, menu

# Только с аргументами
@router.message(Command("ban", magic=F.args))

# Regex-команды
import re
@router.message(Command(re.compile(r"cmd_\d+")))        # /cmd_1, /cmd_42, ...

# Доступ к аргументам команды в хендлере
@router.message(Command("ban"))
async def ban_user(message: Message, command: CommandObject) -> None:
    user_to_ban = command.args  # Текст после "/ban "
    await message.answer(f"Забанен: {user_to_ban}")
```

`CommandObject` инжектится в хендлер:
- `prefix` — совпавший префикс (`"/"`, `"!"`, и т.д.)
- `command` — имя команды (`"ban"`)
- `args` — аргументы после команды (`"user123"`; `""`, если их нет)
- `raw_text` — полный текст сообщения
- `match` (он же `regexp_match`) — `re.Match`, если использовался regex-паттерн

Команда читается из текста сообщения или из подписи к файлу: `/import` с таблицей попадёт в хендлер `Command("import")`. Строка `prefix="/!"` — это один префикс из двух символов; для «`/` или `!`» пишите `prefix=("/", "!")`.

### Магический фильтр (F)

```python
from vkworkspace import F

@router.message(F.text)                              # Есть текст
@router.message(F.text == "привет")                  # Точное совпадение
@router.message(F.text.startswith("ку"))             # Методы строк
@router.message(F.from_user.user_id == "admin@co")   # Вложенные атрибуты
@router.message(F.chat.type == "private")            # Личный чат
@router.message(F.chat.type.in_(["private", "group"]))
@router.callback_query(F.callback_data == "confirm")

# .as_() передаёт значение в хендлер
@router.message(F.text.regexp(r"заказ (\d+)").as_("order"))
async def on_order(message: Message, order: re.Match[str]) -> None:
    await message.answer(f"Заказ №{order.group(1)}")

# Фильтр по данным: F.event — событие, остальное — данные (приложения, state, …)
@router.message(MagicData(F.event.from_user.user_id.in_(F.admins)))
```

Ошибка внутри магического фильтра — например, сравнение строки с числом — попадает в обработчик ошибок, а не превращается молча в «не подходит».

### Фильтр состояний

```python
from vkworkspace.filters.state import StateFilter

@router.message(Form.name)                        # Состояние — само по себе фильтр
@router.message(Form)                             # Любое состояние группы, вложенные тоже
@router.message(StateFilter(Form.name, Form.age)) # Одно из нескольких
@router.message(StateFilter(Form))                # То же, что Form
@router.message(StateFilter("*"))                 # Любое состояние, в том числе никакого (any_state)
@router.message(StateFilter(None))                # Нет состояния (default_state)
@router.message(~StateFilter(None))               # В каком-то состоянии
```

### Другие фильтры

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

# Regex по callback_data с захватом групп
@router.callback_query(CallbackDataRegexpFilter(r"^order:(\d+)$"))
async def on_order(query, regexp_match) -> None:
    order_id = regexp_match.group(1)

# Тип чата
@router.message(ChatTypeFilter("private"))
@router.message(ChatTypeFilter(["private", "group"]))

# Regex по тексту сообщения
@router.message(RegexpFilter(r"\d{4}"))

# Детекция ответов и пересылок
@router.message(ReplyFilter())       # Сообщение является ответом
@router.message(ForwardFilter())     # Сообщение содержит пересылки

# Regex по тексту внутри ответов/пересылок
@router.message(RegexpPartsFilter(r"срочно|asap"))
async def on_urgent(message: Message, regexp_parts_match) -> None:
    await message.answer("В пересланном сообщении найден срочный текст!")

# Вложения по типу
@router.message(FileFilter())     # любой файл
@router.message(ImageFilter())    # только изображение
@router.message(VideoFilter())    # только видео
@router.message(AudioFilter())    # только аудио
@router.message(VoiceFilter())    # голосовое сообщение
@router.message(StickerFilter()) # стикер

# Упоминания — любые или конкретного пользователя
@router.message(MentionFilter())                # любое @упоминание
@router.message(MentionFilter("alice@corp"))    # упоминание конкретного юзера

# Отправитель — один user_id или список
@router.message(SenderFilter("admin@corp"))
@router.message(SenderFilter(["alice@corp", "bob@corp"]))

# Детекция URL (http/https/www) → попадает в kwargs
@router.message(URLFilter())
async def on_url(message: Message, url: str) -> None:
    await message.answer(f"Найдена ссылка: {url}")

# Комбинирование фильтров через &, |, ~ — значения фильтров (command, regexp_match) сохраняются
@router.message(ChatTypeFilter("private") & Command("secret"))
@router.message(Command("ban") | Command("kick"))
async def moderate(message: Message, command: CommandObject) -> None: ...

# and_f / or_f / invert_f — для чего угодно, в том числе функций и F
@router.message(or_f(F.text == "да", F.text == "yes"))
```

`F.text & Command("x")` не работает: `&` забирает магический фильтр слева. Пишите `Command("x") & F.text` или передавайте фильтры отдельными аргументами — это тоже «и».

### Свои фильтры

Фильтр — функция или класс, который получает событие и те данные, что назвал по имени. `True`/`False` — подходит или нет; `dict` — подходит, и его значения уйдут в хендлер. `None` и другие ложные значения — «не подходит».

```python
from vkworkspace.filters.base import BaseFilter

class IsAdmin(BaseFilter):
    async def __call__(self, event, bot: Bot) -> bool:
        admins = await bot.get_chat_admins(event.chat.chat_id)
        return any(a.user_id == event.from_user.user_id for a in admins)

@router.message(IsAdmin())
async def admin_only(message: Message) -> None:
    await message.answer("Панель администратора")

# Обычная функция тоже фильтр; данные — по имени параметра
@router.message(lambda message, admins: message.from_user.user_id in admins)
```

Фильтр-функция (`def`) выполняется в отдельном потоке, как и обычный хендлер, и блокирующий код в ней не останавливает бота. Магические фильтры (`F...`) — дешёвые проверки атрибутов, они выполняются в цикле событий; магический фильтр, который зовёт блокирующий код, уведите в поток через `blocking`:

```python
from vkworkspace.filters import blocking

@router.message(blocking(F.from_user.user_id.func(load_role_from_db) == "admin"))
```

## Форматирование текста

VK Teams поддерживает форматирование в MarkdownV2 и HTML. Используйте хелперы `md` и `html` для безопасного формирования сообщений:

```python
from vkworkspace.utils.text import md, html, split_text

# ── MarkdownV2 ──
text = f"{md.bold('Статус')}: {md.escape(user_input)}"
await message.answer(text, parse_mode="MarkdownV2")

md.bold("текст")            # *текст*
md.italic("текст")          # _текст_
md.underline("текст")       # __текст__
md.strikethrough("текст")   # ~текст~
md.code("x = 1")            # `x = 1`
md.pre("код", "python")     # ```python\nкод\n```
md.link("Ссылка", "https://example.com")  # [Ссылка](https://example.com)
md.quote("цитата")          # >цитата
md.mention("user@company.ru")  # @\[user@company\.ru\]
md.escape("цена: $100")     # Экранирует спецсимволы

# ── HTML ──
text = f"{html.bold('Статус')}: {html.escape(user_input)}"
await message.answer(text, parse_mode="HTML")

html.bold("текст")           # <b>текст</b>
html.italic("текст")         # <i>текст</i>
html.underline("текст")      # <u>текст</u>
html.strikethrough("текст")  # <s>текст</s>
html.code("x = 1")           # <code>x = 1</code>
html.pre("код", "python")    # <pre><code class="python">код</code></pre>
html.link("Ссылка", "https://example.com")  # <a href="...">Ссылка</a>
html.quote("цитата")         # <blockquote>цитата</blockquote>
html.mention("user@company.ru")  # @[user@company.ru]
html.ordered_list(["а", "б"])    # <ol><li>а</li><li>б</li></ol>
html.unordered_list(["а", "б"]) # <ul><li>а</li><li>б</li></ul>

# ── Разбиение длинного текста ──
# VK Teams может лагать на сообщениях > 4096 символов; split_text разбивает их
for chunk in split_text(long_text):
    await message.answer(chunk)

# Кастомный лимит
for chunk in split_text(long_text, max_length=2000):
    await message.answer(chunk)
```

### Text Builder (как в aiogram)

Компонуемые ноды форматирования с автоэкранированием. Дерево передаётся прямо в `answer`, `reply`, `edit_text`, `send_text` и в подпись `send_file` и рендерится под режим вызова или бота; если режим не задан нигде — как HTML:

```python
from vkworkspace.utils.text import Text, Bold, Italic, Code, Link, Pre, Quote, Mention

# Собираем текст из нод — строки экранируются автоматически
content = Text(
    Bold("Заказ #42"), "\n",
    "Статус: ", Italic("в обработке"), "\n",
    "Итого: ", Code("$99.99"),
)
await message.answer(content)               # под parse_mode бота, без него — HTML

# Вложенность работает
content = Bold(Italic("жирный курсив"))         # <b><i>жирный курсив</i></b>

# Операторы для цепочек
content = "Привет, " + Bold("Мир") + "!"        # нода Text
await message.answer(content)

# Отрендерить как MarkdownV2
await message.answer(content, parse_mode="MarkdownV2")

# Строки для своих нужд
content.as_html(), content.as_markdown(), content.as_plain()
```

Доступные ноды: `Text`, `Bold`, `Italic`, `Underline`, `Strikethrough`, `Code`, `Pre`, `Link`, `Mention`, `Quote`, `OrderedList`, `UnorderedList`, `Raw`

Раскладка, как в `aiogram.utils.formatting`: `as_list`, `as_marked_list`, `as_numbered_list`, `as_section`, `as_marked_section`, `as_numbered_section`, `as_key_value`, `as_line`:

```python
from vkworkspace.utils.text import Bold, as_key_value, as_list, as_marked_section, as_section

content = as_list(
    as_section(Bold("Итоги:"), as_list(as_key_value("Верно", 4), as_key_value("Ошибок", 1))),
    as_marked_section(Bold("Ответы:"), "Париж", "Мадрид"),
    sep="\n\n",
)
await message.answer(content)
```

У каждой ноды есть `as_plain()` (без разметки, для `parse_mode=None`) и `split()` (см. ниже).

> **Внимание:** Не смешивайте строковые хелперы (`md.*` / `html.*`) с нодами — строки внутри нод автоэкранируются, поэтому `Text(md.bold("x"))` выдаст литеральный `*x*`, а не жирный. Используйте `Bold("x")`.

> **Моноширинный:** бэктик, набранный внутри обычной строки, — **литеральный текст**: билдер его экранирует, и `` Text("use `x` here") `` покажет бэктики как символы. Моноширинный — это нода: `Text("use ", Code("x"), " here")`; многострочный — `Pre("...", language="python")`. Спецсимволы внутри `Code` / `Pre` экранируются сами — VK Teams требует экранирования и внутри кода.

### Markdown → VK Teams (ответы LLM)

LLM отвечают в Markdown: `**жирный**`, `` `код` ``, блоки кода, списки, таблицы. `from_markdown()` превращает это в дерево нод, которое рендерится в то, что принимает **ваш** сервер VK Teams: стиль, который сервер не рисует, уходит обычным текстом, а не «Format error»:

```python
from vkworkspace.formatting import from_markdown   # pip install "vkworkspace[markdown]"

doc = from_markdown(llm_answer)

# длинные ответы: режется между блоками и строками, никогда внутри разметки
for part in doc.split("MarkdownV2"):
    await message.answer(part, parse_mode="MarkdownV2")
```

| Markdown | Уходит как |
|---|---|
| `**жирный**`, `# Заголовок` | жирный |
| `` `код` ``, ```` ```python ```` | инлайн-код / блок кода, все спецсимволы внутри экранированы |
| `@[user_id]` | упоминание |
| `> цитата` | цитата |
| `*курсив*`, `~~зачёркнутый~~`, `[текст](url)`, списки | разметка, если диалект говорит, что сервер её рисует, иначе `курсив`, `~зачёркнутый~`, `текст (url)`, `• пункт` / `1. пункт` |
| таблица | моноширинный блок с выровненными колонками |
| блок кода внутри цитаты или списка | каждая строка инлайн-кодом (блок там — «Format error») |
| сырой HTML | текст |

LLM пишет сразу HTML (`<b>`, `<i>`, `<br>`, иногда `` `код` `` в бэктиках)? `from_html()` строит из него то же дерево — только стандартная библиотека, ставить ничего не нужно:

```python
from vkworkspace.formatting import from_html

doc = from_html(llm_html)   # <br> → перенос, `x` → код, <pre> в цитате → строки кода
await message.answer(doc, parse_mode="HTML")
```

Теги, которые есть в VK Teams, становятся нодами; `<p>` / `<div>` / заголовки начинают строку; таблица — моноширинный блок; неизвестные теги оставляют свой текст; одиночный `<` остаётся текстом. `split()`, `as_plain()` и диалекты работают так же.

**Диалекты — по файлу на версию сервера.** Что рисует сервер VK Teams, зависит от релиза, поэтому правила лежат в TOML-файлах: какие стили работают в MarkdownV2 и HTML, экранирование, шаблоны разметки, текстовые замены.

| Диалект | |
|---|---|
| `vkteams-25.4` | по умолчанию для `from_markdown`. VK WorkSpace On-Premise 25.4, все стили проверены живьём на сервере 25.4.3p в MarkdownV2 и HTML. `)` в адресе ссылки MarkdownV2 экранируется; списки идут разметкой, когда каждый пункт в одну строку и нумерация с 1. Инлайн-код обёрнут в жирный — клиенты рисуют его почти как обычный текст |
| `vkteams-docs` | по умолчанию для нод, собранных руками. Всё, что описано в документации Bot API, — разметкой |

```python
from_markdown(text, dialect="vkteams-docs")             # верить документации
from_markdown(text, dialect="/etc/bot/vkteams-26.3.toml")
doc.as_markdown(dialect="vkteams-docs")                 # переопределить при рендере
Italic("x").as_markdown(dialect="vkteams-25.4")         # "x"
# на всё приложение: VKT_DIALECT=vkteams-docs (имя или путь)
```

Какой релиз у вашего сервера? Веб-хост отдаёт конфиг клиента без логина: `https://<веб-хост>/myteam-config.json` (хост веб-клиента и ссылок на профили). `api-version` и сборки клиентов, которые он раздаёт (`apps.win_x64.full_version`, например `25.4.3.78298`), дают релиз сервера — «О программе» в десктоп-клиенте показывает только версию самого клиента.

Новый сервер — маленький файл, который наследует известный диалект и перечисляет, что изменилось:

```toml
# vkteams-26.3.toml
extends = "vkteams-25.4"

[support]
italic = { markdownv2 = "yes", html = "yes" }
link   = { html = "yes" }
```

Полный формат — матрица поддержки, пары `[exclusive]`, экранирование, шаблоны, замены, `[highlight]`, `max_length` — описан в [`vkteams-docs.toml`](https://github.com/TimmekHW/vkworkspace/blob/main/vkworkspace/formatting/dialects/vkteams-docs.toml).

### Format Builder (offset/length)

VK Teams также поддерживает форматирование через параметр `format` — JSON-словарь с диапазонами offset/length вместо разметки. `FormatBuilder` упрощает его создание:

```python
from vkworkspace.utils import FormatBuilder

# По offset/length
fb = FormatBuilder("Привет, Мир! Нажми сюда.")
fb.bold(0, 6)                               # "Привет" жирным
fb.italic(8, 3)                              # "Мир" курсивом
fb.link(13, 10, url="https://example.com")   # "Нажми сюда" как ссылка
await bot.send_text(chat_id, fb.text, format_=fb.build())

# По подстроке (offset находится автоматически)
fb = FormatBuilder("Заказ #42 готов! Откройте https://shop.com")
fb.bold_text("Заказ #42")
fb.italic_text("готов")
fb.link_text("https://shop.com", url="https://shop.com")
await bot.send_text(chat_id, fb.text, format_=fb.build())
```

Поддерживаемые стили: `bold`, `italic`, `underline`, `strikethrough`, `link`, `mention`, `inline_code`, `pre`, `ordered_list`, `unordered_list`, `quote`. Все методы поддерживают цепочки вызовов.

## Inline-клавиатуры

```python
from vkworkspace.utils.keyboard import InlineKeyboardBuilder
from vkworkspace.enums import ButtonStyle

builder = InlineKeyboardBuilder()
builder.button(text="Да", callback_data="confirm", style=ButtonStyle.PRIMARY)
builder.button(text="Нет", callback_data="cancel", style=ButtonStyle.ATTENTION)
builder.button(text="Может быть", callback_data="maybe")
builder.adjust(2, 1)  # Ряд 1: 2 кнопки, дальше — по 1

await message.answer("Вы уверены?", inline_keyboard_markup=builder.as_markup())

# Копирование (независимая копия) и сборка из частей
builder2 = builder.copy()
builder2.button(text="Ещё", callback_data="extra")
builder2.attach(other_builder)
```

Раскладка как в aiogram: `button()` заполняет ряд до 8 кнопок, `adjust(1, 2)` повторяет последний размер (`repeat=True` — по кругу), ряды идут в порядке вызовов. `callback_data` принимает и объект `CallbackDataFactory` — он упакуется сам. Клавиатуру, которую сервер не примет, отправка не выбросит молча, а ответит `TypeError`.

### Нажатия кнопок

`query.answer()` возвращает `True` или `False` и не бросает исключение: на сервере, который на каждый `answerCallbackQuery` отвечает «Server error», обработчик доделает свою работу. Сбой пишется в лог — WARNING в первый раз.

`await query.answer("Сохранено", wait=False)` отправляет ответ в фоне и сразу возвращает управление: ни хендлер, ни следующие события его разговора не ждут сервер. Это для сервера, который отвечает медленно или не отвечает совсем. Ответ, который не успел уйти, бот отменяет при закрытии.

Чтобы ни одна кнопка не крутилась, подключите `CallbackAnswerMiddleware`: он отвечает на нажатие после хендлера (или до него), даже если хендлер упал.

```python
from vkworkspace.utils import CallbackAnswer, CallbackAnswerMiddleware

dp.callback_query.middleware(CallbackAnswerMiddleware())         # нажатия, которые взял хендлер
dp.callback_query.outer_middleware(CallbackAnswerMiddleware())   # все нажатия
dp.callback_query.middleware(CallbackAnswerMiddleware(wait=False))  # ответ в фоне, никто не ждёт сервер

@router.callback_query(F.callback_data == "save")
async def save(query: CallbackQuery, callback_answer: CallbackAnswer) -> None:
    await storage.save(...)
    callback_answer.text = "Сохранено"

@router.callback_query(F.callback_data == "report", flags={"callback_answer": {"pre": True}})
async def report(query: CallbackQuery) -> None: ...   # ответ сразу, до долгой работы
```

## FSM (конечный автомат состояний)

FSM позволяет строить многошаговые диалоги: бот задаёт вопросы, сохраняет ответы пользователя и переходит между состояниями.

```python
from vkworkspace.fsm import StatesGroup, State, FSMContext
from vkworkspace.filters.state import StateFilter
from vkworkspace.fsm.storage.memory import MemoryStorage

# 1. Определяем состояния
class Form(StatesGroup):
    name = State()
    age = State()

# 2. Стартовый хендлер — устанавливает состояние
@router.message(Command("start"))
async def start(message: Message, state: FSMContext) -> None:
    await state.set_state(Form.name)
    await message.answer("Как тебя зовут?") #Данил Колбосенко

# 3. Хендлер для состояния Form.name — состояние само по себе фильтр
@router.message(Form.name, F.text)
async def process_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text)     # Сохраняем имя
    await state.set_state(Form.age)                # Переходим к следующему
    await message.answer("Сколько тебе лет?") #6

# 4. Хендлер для состояния Form.age
@router.message(Form.age, F.text)
async def process_age(message: Message, state: FSMContext) -> None:
    name = await state.get_value("name")           # Одно значение
    await message.answer(f"Имя: {name}, Возраст: {message.text}")
    await state.clear()                            # Очищаем состояние

# 5. Подключаем хранилище
dp = Dispatcher(storage=MemoryStorage())          # В памяти (для разработки)

from vkworkspace.fsm.storage import RedisStorage
dp = Dispatcher(storage=RedisStorage.from_url("redis://localhost:6379/0"))  # Redis (для продакшена)
```

Методы FSMContext:
- `await state.get_state()` — текущее состояние (или `None`)
- `await state.set_state(Form.name)` — перейти в состояние
- `await state.get_data()` — получить сохранённые данные (dict)
- `await state.get_value("name", default)` — одно значение
- `await state.update_data(key=value)` / `update_data({"user-id": 42})` — добавить/обновить данные
- `await state.set_data({...})` — заменить все данные
- `await state.clear()` — очистить состояние и данные

Вложенные группы получают полное имя (`"Order.Delivery:address"`), группа целиком — фильтр и `in` для всех своих состояний; `State("имя")` сохраняет своё имя. Состояние другого человека — для админ-команд и расписаний — `dp.fsm_context(bot, chat_id, user_id)`: тот же ключ, что видят его хендлеры.

В Redis значения хранятся как JSON: `datetime`, `Decimal`, `UUID` возвращаются строками, модели pydantic — словарями (свой формат — `json_dumps` / `json_loads`). `MemoryStorage` один раз предупредит о данных, которые Redis не примет, чтобы это не всплыло только в продакшене. В ключах Redis — id бота, а не кусок токена; ключи 2.x `start_polling` переносит сам.

### Таймаут FSM-сессий

Защита от "зависших" пользователей в незавершённых формах. При включении middleware автоматически очищает протухшие FSM-сессии:

```python
dp = Dispatcher(
    storage=MemoryStorage(),
    session_timeout=300,  # 5 минут — очищать FSM при неактивности
)
```

Если пользователь начал заполнять форму и не завершил её за 5 минут, следующее сообщение очистит состояние и пройдёт как обычное — больше никаких "Введите возраст" через 3 дня тишины. Время последнего события хранится в самом хранилище, поэтому срок переживает рестарт и деплой. В данных этого сообщения `expired_state` назовёт истёкшее состояние — скажите человеку, что форма истекла:

```python
@router.message(Command("start"))
async def start(message: Message, expired_state: str | None = None) -> None:
    if expired_state:
        await message.answer("Прошлая заявка не была закончена и истекла — начнём заново.")
```

По умолчанию отключено (`session_timeout=None`).

### Сцены

Сцена — шаг диалога классом: своё состояние, свои хендлеры и действия на вход и выход. Перенесены из `aiogram.fsm.scene` без изменений API:

```python
from vkworkspace.fsm.scene import After, Scene, SceneRegistry, ScenesManager, on

QUESTIONS = ["Столица Франции?", "Столица Испании?"]

class Quiz(Scene, state="quiz"):
    @on.message.enter()                           # вход в сцену
    async def on_enter(self, message: Message, state: FSMContext, step: int = 0) -> None:
        if step >= len(QUESTIONS):
            return await self.wizard.exit()
        await state.update_data(step=step)
        await message.answer(QUESTIONS[step])

    @on.message.exit()                            # выход из сцены
    async def on_exit(self, message: Message, state: FSMContext) -> None:
        await message.answer(f"Ответы: {await state.get_value('answers', {})}")
        await state.set_data({})

    @on.message(F.text == "назад")
    async def back(self, message: Message, state: FSMContext) -> None:
        step = await state.get_value("step", 0)
        await (self.wizard.back(step=step - 1) if step else self.wizard.exit())

    cancel = on.message(F.text == "выход", after=After.exit())

    @on.message(F.text)
    async def answer(self, message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        answers = {**data.get("answers", {}), str(data["step"]): message.text}
        await state.update_data(answers=answers)
        await self.wizard.retake(step=data["step"] + 1)

dp = Dispatcher()
dp.message.register(Quiz.as_handler(), Command("quiz"))    # вход по команде

@dp.message(Command("start"))
async def start(message: Message, scenes: ScenesManager) -> None:
    await scenes.close()                          # выйти из активной сцены

SceneRegistry(dp).add(Quiz)
```

- Хендлеры сцены работают, только пока разговор в её состоянии; кнопки — в любом, с `callback_query_without_state=True`.
- `self.wizard`: `goto(Другая)`, `back()`, `exit()`, `retake()`, данные состояния. `scenes` (`ScenesManager`) — в любом хендлере: `enter(Сцена)`, `close()`.
- Настройки — ключами класса: `Scene, state="quiz", reset_data_on_enter=True, reset_history_on_enter=True`. Подкласс наследует настройки и хендлеры базовой сцены.
- История для `back()` хранится в том же хранилище, под destiny `"scenes_history"`; истёкшая сессия (`session_timeout`) чистит и её.

## Middleware (промежуточное ПО)

Middleware — это обёртка вокруг обработки события. Как в aiogram, их два вида:

- `outer_middleware` — до фильтров, для каждого события, которое дошло до роутера: контекст лога, доступ, диагностика;
- `middleware` (внутренний) — вокруг хендлера, чьи фильтры прошли; видит его в `data["handler"]` и его флаги.

Один middleware на все типы событий — `dp.update.outer_middleware(...)`: он видит каждое событие уже с `event_chat`, `event_from_user` и `state`.

```python
from vkworkspace import BaseMiddleware

class LoggingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        print(f"Событие от: {event.from_user.user_id}")
        result = await handler(event, data)   # Вызываем хендлер
        print(f"Обработано")
        return result

class ThrottleMiddleware(BaseMiddleware):
    """Антифлуд: игнорирует сообщения чаще чем раз в delay секунд."""
    def __init__(self, delay: float = 1.0):
        self.delay = delay
        self.last: dict[str, float] = {}

    async def __call__(self, handler, event, data):
        import time
        uid = getattr(event, "from_user", None)
        uid = uid.user_id if uid else "unknown"
        now = time.monotonic()
        if now - self.last.get(uid, 0) < self.delay:
            return None  # Пропускаем — слишком часто
        self.last[uid] = now
        return await handler(event, data)

# Регистрация
dp.update.outer_middleware(LoggingMiddleware())             # все события
router.message.outer_middleware(ThrottleMiddleware(0.5))    # все сообщения роутера
router.message.middleware(TimingMiddleware())               # вокруг хендлера, который взял событие

# Middleware-функция и декоратор
@router.message.middleware()
async def timing(handler, event, data):
    started = time.monotonic()
    try:
        return await handler(event, data)
    finally:
        logger.info("%s: %.0f ms", data["handler"].callback.__name__, (time.monotonic() - started) * 1000)
```

Флаги — настройки хендлера для middleware: `flags={"rate": 5}` в регистрации или `@flags.rate(5)`; читаются `get_flag(data, "rate")`. Ключи `data` описаны в `MiddlewareData` (TypedDict).

«Печатает…» на каждом хендлере сообщений — `ChatActionMiddleware`, как в aiogram; флаг `chat_action` выбирает действие:

```python
from vkworkspace.utils import ChatActionMiddleware

dp.message.middleware(ChatActionMiddleware())

@router.message(Command("search"), flags={"chat_action": "looking"})      # «смотрит»
@router.message(Command("report"), flags={"chat_action": {"initial_sleep": 1}})  # не мигать на быстрых ответах
@router.message(Command("ping"), flags={"chat_action": False})            # без индикатора
```

## Переводы (i18n)

Как `aiogram.utils.i18n`: каталоги gettext, язык на каждое событие, `_()` и ленивый `__()` для текстов, заданных при импорте. Ставится extra `vkworkspace[i18n]` (Babel).

```python
from vkworkspace.utils.i18n import FSMI18nMiddleware, I18n
from vkworkspace.utils.i18n import gettext as _
from vkworkspace.utils.i18n import lazy_gettext as __

i18n = I18n(path="locales", default_locale="ru", domain="messages")
FSMI18nMiddleware(i18n).setup(dp)

@router.message(F.text == __("Меню"))
async def menu(message: Message) -> None:
    await message.answer(_("Выберите раздел"))

@router.callback_query(F.callback_data.startswith("lang:"))
async def choose(query: CallbackQuery, state: FSMContext, i18n_middleware: FSMI18nMiddleware) -> None:
    await i18n_middleware.set_locale(state, query.callback_data.removeprefix("lang:"))
    await query.message.answer(_("Язык сохранён"))
```

```bash
pybabel extract -k _:1,1t -k _:1,2 -k __ -o locales/messages.pot .
pybabel init -i locales/messages.pot -d locales -D messages -l en
pybabel compile -d locales -D messages
```

VK Teams не присылает язык пользователя, поэтому `SimpleI18nMiddleware` из aiogram нет: язык — это выбор человека (`FSMI18nMiddleware`), один на всех (`ConstI18nMiddleware`) или ваш `get_locale` в подклассе `I18nMiddleware`. `FSMI18nMiddleware` хранит язык отдельно от данных формы (destiny `"locale"`): `state.clear()` и истёкшая сессия его не сбрасывают.

## Методы объекта Message

```python
# В хендлере:
await message.answer("Привет!")                              # Отправить в тот же чат
await message.reply("Ответ на ваше сообщение!")              # Ответить с цитатой
await message.edit_text("Обновлённый текст")                 # Отредактировать это сообщение
await message.delete()                                       # Удалить это сообщение
await message.pin()                                          # Закрепить это сообщение
await message.unpin()                                        # Открепить это сообщение
await message.answer_file(file=InputFile("фото.jpg"))        # Отправить файл
await message.answer_voice(file=InputFile("голос.ogg"))      # Отправить голосовое
```

## Все методы Bot API

```python
bot = Bot(token="TOKEN", api_url="URL")

# Информация о боте
await bot.get_me()

# Сообщения
await bot.send_text(chat_id, "Привет!", parse_mode="HTML")
await bot.send_text(chat_id, "Ответ", reply_msg_id=msg_id)               # Ответ
await bot.send_text(chat_id, "Ответ", reply_msg_id=[id1, id2])           # Мульти-ответ
await bot.send_text(chat_id, "Пересылка", forward_chat_id=cid, forward_msg_id=mid)  # Пересылка
await bot.send_text(chat_id, "Привет", request_id="unique-123")           # requestId; от дублей не защищает
await bot.send_text_with_deeplink(chat_id, "Открой", deeplink="payload")  # Deeplink
await bot.edit_text(chat_id, msg_id, "Обновлено")
await bot.delete_messages(chat_id, msg_id)
await bot.send_file(chat_id, file=InputFile("фото.jpg"), caption="Смотри!")
await bot.send_voice(chat_id, file=InputFile("голос.ogg"))
await bot.answer_callback_query(query_id, "Готово!", show_alert=True)

# Управление чатом
await bot.get_chat_info(chat_id)
await bot.get_chat_admins(chat_id)
await bot.get_chat_members(chat_id)                # одна страница: {"members": [...], "cursor": ...}
async for member in bot.iter_chat_members(chat_id):  # все участники, страницы подтягиваются сами
    ...
await bot.get_blocked_users(chat_id)
await bot.get_pending_users(chat_id)
await bot.set_chat_title(chat_id, "Новое название")
await bot.set_chat_about(chat_id, "Описание")
await bot.set_chat_rules(chat_id, "Правила")
await bot.set_chat_avatar(chat_id, file=InputFile("avatar.png"))
await bot.block_user(chat_id, user_id, del_last_messages=True)
await bot.unblock_user(chat_id, user_id)
await bot.resolve_pending(chat_id, approve=True, user_id=uid)
await bot.add_chat_members(chat_id, members=[uid1, uid2])                  # Добавить участников
await bot.delete_chat_members(chat_id, members=[uid1, uid2])               # Удалить участников
# create_chat — только myteam / on-premise; на конкретной инсталляции может быть отключён.
# Если "ok": false / 404 — попросите интеграторов включить chats/createChat для вашего бота.
resp = await bot.create_chat(name="Инцидент #42", members=[uid1, uid2])    # → {"ok": true, "sn": "..."}
await bot.pin_message(chat_id, msg_id)
await bot.unpin_message(chat_id, msg_id)
await bot.send_actions(chat_id, "typing")

# Файлы
await bot.get_file_info(file_id)

# Треды
thread = await bot.threads_add(chat_id, msg_id)   # thread.thread_id — chat ID треда
await bot.threads_autosubscribe(chat_id, enable=True, with_existing=True)
```

## Треды

В VK Teams каждый тред получает **собственный chat ID**.  Сообщения в треде
приходят как обычные `newMessage`, но с заполненным полем `parent_topic`.

```python
# Создать тред под сообщением
thread = await bot.threads_add(chat_id, msg_id)
# thread.thread_id = "XXXXXXX@chat.agent" — chat ID нового треда

# Включить автоподписку бота на треды
await bot.threads_autosubscribe(chat_id, enable=True)

# Ответить в тред (удобный метод)
@router.message(Command("discuss"))
async def start_thread(message: Message):
    await message.answer_thread("Обсудим здесь!")

# Обработать сообщения из треда
@router.message(F.is_thread_message)
async def on_thread_msg(message: Message):
    # message.chat.chat_id           = собственный chat ID треда
    # message.thread_root_chat_id    = chat ID исходного чата (группа/канал)
    # message.thread_root_message_id = ID корневого сообщения (int)
    await message.answer("Вижу ответ в треде!")
```

> **Комментарии к каналу — это тредовые сообщения.**
> Когда бот добавлен в канал, он автоматически получает все комментарии к постам
> как `newMessage` с `is_thread_message == True` и `thread_root_chat_id`
> равным chat ID канала — никакой дополнительной подписки не нужно.

## Инъекция зависимостей в хендлеры

Хендлеры получают только те параметры, которые объявляют. Фреймворк проверяет сигнатуру и инжектит доступные значения:

```python
@router.message(Command("info"))
async def full_handler(
    message: Message,              # Объект сообщения
    bot: Bot,                      # Экземпляр бота
    state: FSMContext,             # Контекст FSM
    raw_state: str | None,         # Текущее состояние строкой (он же current_state)
    command: CommandObject,        # Распарсенная команда (от фильтра Command)
    event_chat: Chat,              # Чат события
    event_from_user: Contact,      # Автор события
    event_update: Update,          # Сырое событие VK Teams (он же raw_event)
    dispatcher: Dispatcher,        # Диспетчер
    db: Database,                  # Данные приложения: Dispatcher(db=...)
) -> None:
    ...

# Минимальный вариант — берём только что нужно
@router.message(F.text)
async def simple(message: Message) -> None:
    await message.answer(message.text)
```

Хендлер может быть и обычной функцией (`def`). Тогда он выполняется в отдельном потоке (`asyncio.to_thread`), и блокирующий код в нём — `requests`, работа с файлами, вычисления — не останавливает бота. Так же выполняются фильтры-функции и хуки `on_startup` / `on_shutdown`, объявленные через `def`. Методы бота — корутины, и в таком хендлере их не дождаться. Чтобы ответить, верните корутину — библиотека дождётся её сама:

```python
@router.message(Command("report"))
def report(message: Message):
    text = build_report_synchronously()            # блокирующий код
    return message.answer(text)
```

## Мини-приложения + Боты

Мини-приложения VK Teams (WebView-приложения внутри клиента) **не могут отправлять уведомления и сообщения** пользователям. Официальная рекомендация — использовать бота как канал уведомлений.

Типичная схема:

1. Бот отправляет сообщение со **ссылкой на мини-приложение** (с параметрами для deep-linking)
2. Мини-приложение открывается, идентифицирует пользователя через `GetSelfId` / `GetAuth` (JS Bridge)
3. Мини-приложение общается со своим бэкендом (может быть тот же сервер, что и у бота)
4. Для уведомлений пользователю — **бот отправляет сообщения** через Bot API

```python
# Бот отправляет deep-link на мини-приложение
miniapp_url = "https://u.myteam.mail.ru/miniapp/my-app-id?order=42"
await message.answer(
    f"Откройте ваш заказ: {miniapp_url}",
)
```

> Мини-приложения регистрируются через **Метабот** (`/newapp`) — тот же бот, который используется для управления ботами (`/newbot`).

## BotServer и RedisListener

`BotServer` — HTTP API, через которое другие системы (Zabbix, Grafana, PHP) заставляют бота действовать; `RedisListener` — обработчик задач из Redis Streams. Оба могут заодно опрашивать VK Teams (`include_router`).

```python
server = BotServer(token="TOKEN", api_url="...", host="0.0.0.0", api_key=os.environ["BOT_API_KEY"])

listener = RedisListener("redis://localhost:6379", bot=bot, max_retries=3)
```

- `BotServer` по умолчанию слушает только `127.0.0.1`. На другом адресе без `api_key` он не запустится: любой, кто дотянется до порта, мог бы писать от имени бота. Где сеть сама не пускает чужих — `allow_unauthenticated=True`.
- Лимиты: тело не больше `max_body` (1 МиБ, иначе 413), запрос — за `read_timeout` (10 с, иначе 408), одновременно не больше `max_connections` (100, иначе 503).
- `GET /health` отвечает 503, когда опрос VK Teams не получает событий дольше 60 секунд, — проверка живости контейнера видит мёртвый опрос.
- `BotServer(dispatcher=dp)` — со своим диспетчером: стратегия, хранилище, данные приложения.
- `RedisListener`: `max_retries` — всего попыток, первая тоже; сообщение, которое не подошло к модели, сразу уходит в `<stream>:dead`; сообщения упавшего воркера группы подхватываются; потребитель по умолчанию — `<hostname>-<pid>`. Остановка — за секунды.

## Примеры

**[Полный гайд по примерам](https://github.com/TimmekHW/vkworkspace/blob/main/examples/README.md)**

| Пример | Описание |
|--------|----------|
| [echo_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/echo_bot.py) | Базовые команды + эхо-бот |
| **Фичи** | |
| [keyboards.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/keyboards.py) | Inline-клавиатуры, callback, CallbackDataFactory, пагинация |
| [formatting.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/formatting.py) | MarkdownV2/HTML + Text builder + FormatBuilder |
| [fsm.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/fsm.py) | Многошаговый диалог с FSM + таймаут сессий |
| [files.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/files.py) | 8 способов отправки файлов + голосовые |
| [typing_actions.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/typing_actions.py) | Индикатор набора: декоратор, context manager, one-shot |
| [middleware.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/middleware.py) | Middleware (логирование, контроль доступа) |
| [multi_router.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/multi_router.py) | Подроутеры, события чата, ReplyFilter, ForwardFilter |
| [error_handling.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/error_handling.py) | Обработка ошибок, хуки жизненного цикла, роутинг правок |
| [custom_prefix.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/custom_prefix.py) | Кастомные префиксы команд, regex, парсинг аргументов |
| [proxy.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/features/proxy.py) | Корпоративный прокси + rate limiter + ретрай 5xx + SSL |
| **Интеграции** | |
| [server_with_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/server_with_bot.py) | BotServer — HTTP API для не-Python систем |
| [fastapi_bot.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/fastapi_bot.py) | Бот внутри FastAPI с общим Bot и DI |
| [redis_listener.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/redis_listener.py) | RedisListener — задачи из Redis Streams |
| [zabbix_alert.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/zabbix_alert.py) | Алерты Zabbix с цепочкой обратной связи (FSM + BotServer) |
| [chatops.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/chatops.py) | ChatOps с RBAC, Scheduler, аудит-логом |
| [report.py](https://github.com/TimmekHW/vkworkspace/blob/main/examples/integrations/report.py) | BI-отчёты: run_sync() для Oracle/pandas, Scheduler |

## Версии и совместимость

Проект следует [семантическому версионированию](https://semver.org/lang/ru/): `МАЖОР.МИНОР.ПАТЧ`.

- **Публичный API** — всё, что импортируется из `vkworkspace` и его подмодулей и не начинается с подчёркивания, и всё, что описано в этом README. Имена с подчёркиванием — внутренние и могут измениться в любой версии. Одно исключение: `bot._session` — поддерживаемый способ подставить свой HTTP-клиент (`httpx2.AsyncClient`), например в тестах.
- **Ломающее изменение** — удаление или переименование публичного имени, изменение сигнатуры, смена поведения по умолчанию. Такое выходит только в мажорной версии и описано в разделе «Upgrading» в [CHANGELOG](CHANGELOG.md).
- **Не входит в API**: тексты исключений и сообщений в логе, `repr` объектов, точные паузы между повторами.
- **Удаление с предупреждением**: то, что будет удалено, сначала выдаёт `DeprecationWarning` с названием замены — минимум одну минорную версию — и удаляется не раньше следующей мажорной.
- **Python**: поддерживаются версии, которые поддерживает сама CPython (сейчас 3.11–3.15). Поддержка версии Python снимается только в минорном или мажорном релизе.
- **Уязвимости**: как сообщить — в [SECURITY.md](SECURITY.md).

## Тестирование

В проекте два вида тестов:

### Unit-тесты (мок)

```bash
uv sync --all-extras        # проект, все extras, инструменты для тестов, линтера и типов
uv run pytest tests/test_bot_api.py -v
```

Без uv: `pip install -e ".[all]" --group dev` (pip 25.1 и новее).

98 тестов покрывают все методы Bot API и FSM с моком HTTP-транспорта — реальных запросов к API не делается.

### Live-тесты (боевой API)

Запуск на реальном инстансе VK Teams для проверки что все методы работают в вашем окружении:

```bash
python tests/test_bot_live.py \
    --token "ТОКЕН_БОТА" \
    --api-url "https://myteam.mail.ru/bot/v1" \
    --chat "ID_ГРУППОВОГО_ЧАТА"
```

Или через переменные окружения:

```bash
export VKWS_TOKEN="..."
export VKWS_API_URL="https://myteam.mail.ru/bot/v1"
export VKWS_CHAT_ID="12345@chat.agent"
python tests/test_bot_live.py
```

Live-тест отправляет реальные сообщения, проверяет все эндпоинты и убирает за собой. Методы, не поддерживаемые на вашей инсталляции (например, треды), автоматически пропускаются.

## Структура проекта

```
vkworkspace/
├── client/          # Асинхронный HTTP-клиент (httpx2), rate limiter, прокси
├── types/           # Pydantic v2 модели (Message, Chat, User, CallbackQuery, ...)
├── enums/           # EventType, ChatType, ParseMode, ButtonStyle, ...
├── dispatcher/      # Dispatcher, Router, EventObserver, Middleware pipeline
├── filters/         # Command, StateFilter, CallbackData, ChatType, Regexp
├── fsm/             # StatesGroup, State, FSMContext, сцены (scene.py), Memory/Redis хранилища
├── handlers/        # Классовые хендлеры: MessageHandler, CallbackQueryHandler, ErrorHandler
├── formatting/      # from_markdown, диалекты по версиям сервера (dialects/*.toml)
└── utils/           # InlineKeyboardBuilder, магический фильтр (F), форматирование текста (md, html, split_text), i18n
```

## Требования

- Python 3.11+
- httpx2 >= 2.16.2
- pydantic >= 2.6
- magic-filter >= 1.0.12

## Контакты

Автор — Тимерхан Фаттахов.

- Telegram: [@timmek1](https://t.me/timmek1)
- ВКонтакте: [timmek](https://vk.com/timmek)
- Ошибки и предложения: [Issues](https://github.com/TimmekHW/vkworkspace/issues)

## Лицензия

MIT [LICENSE](https://github.com/TimmekHW/vkworkspace/blob/main/LICENSE).

---

<sub>**Ключевые слова:** VK Teams бот, VK Workspace бот, VK WorkSpace, VK SuperApp, vkteams, workspace.vk.ru, workspacevk, vkworkspace, myteam.mail.ru, agent.mail.ru, mail-ru-im-bot, mailru-im-bot, bot-python, VK Teams API, VK Teams фреймворк, асинхронный бот фреймворк, Python бот VK Teams, aiogram VK Teams, httpx2 бот, бот для ВК Тимс, VK Workspace Python, ВК Воркспейс</sub>
