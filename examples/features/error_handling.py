"""
Error handling bot — demonstrates @router.error() with ErrorEvent, exception
filters, lifecycle hooks that take the bot, and handle_edited_as_message.

Usage:
    python examples/features/error_handling.py
"""

import logging

from vkworkspace import Bot, Dispatcher, F, Router
from vkworkspace.exceptions import VKTeamsNetworkError
from vkworkspace.filters import Command, ExceptionTypeFilter
from vkworkspace.types import ErrorEvent, Message

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")

router = Router(name="main")


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Error handling demo:\n"
        "/crash — trigger an error (caught by @router.error)\n"
        "Edit any message — handled as new message\n"
    )


@router.message(Command("crash"))
async def cmd_crash(message: Message) -> None:
    await message.answer("About to crash...")
    raise ValueError("Intentional error for demo")


@router.message(F.text)
async def echo(message: Message) -> None:
    await message.answer(f"Echo: {message.text}")


# The server was unreachable: the library already retried, tell the user plainly
@router.error(ExceptionTypeFilter(VKTeamsNetworkError))
async def on_network_error(event: ErrorEvent) -> None:
    logging.warning("Network trouble: %s", event)


# Every other error — from a handler, a filter, a middleware, the FSM storage
@router.error()
async def on_error(event: ErrorEvent) -> None:
    logging.error("Update %s failed", event.update.event_id, exc_info=event.exception)
    if isinstance(event.event, Message):
        await event.event.answer("Something went wrong, the team has been told.")


dp = Dispatcher(handle_edited_as_message=True)  # Edited messages go to @router.message
dp.include_router(router)


@dp.on_startup
async def on_startup(bot: Bot) -> None:
    me = await bot.me()
    logging.info("Bot '%s' started", me.nick or me.user_id)


@dp.on_shutdown
async def on_shutdown() -> None:
    logging.info("Bot stopped, cleaning up...")


if __name__ == "__main__":
    dp.run_polling(Bot(token="YOUR_BOT_TOKEN", api_url="https://myteam.mail.ru/bot/v1"))
