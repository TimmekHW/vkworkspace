"""
Quiz bot — scenes, as in aiogram's examples/quiz_scene.py.

A scene is a step of a dialog as a class: its own state, its own handlers and
actions on enter and exit. "back" returns to the previous question from the
history of scenes, "exit" leaves the quiz.

Usage:
    python examples/features/scenes.py
"""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from vkworkspace import Bot, Dispatcher, F, Router
from vkworkspace.filters import Command
from vkworkspace.fsm import FSMContext
from vkworkspace.fsm.scene import After, Scene, SceneRegistry, ScenesManager, on
from vkworkspace.types import Message
from vkworkspace.utils.text import Bold, as_key_value, as_list, as_numbered_list, as_section


@dataclass
class Question:
    text: str
    answers: list[str]
    correct: str = field(default="")


QUESTIONS = [
    Question("What is the capital of France?", ["Paris", "London", "Berlin"], "Paris"),
    Question("What is the capital of Spain?", ["Paris", "Madrid", "Rome"], "Madrid"),
    Question("What is the capital of Italy?", ["Rome", "Berlin", "Madrid"], "Rome"),
]


class QuizScene(Scene, state="quiz"):
    @on.message.enter()
    async def on_enter(self, message: Message, state: FSMContext, step: int = 0) -> Any:
        if not step:
            await message.answer("Welcome to the quiz! Answer with the text of an option.")
        if step >= len(QUESTIONS):
            return await self.wizard.exit()

        question = QUESTIONS[step]
        await state.update_data(step=step)
        await message.answer(f"{question.text}\nOptions: {', '.join(question.answers)}")
        return None

    @on.message.exit()
    async def on_exit(self, message: Message, state: FSMContext) -> None:
        answers: dict[str, str] = await state.get_value("answers", {})
        lines = []
        correct = 0
        for step, question in enumerate(QUESTIONS):
            answer = answers.get(str(step))
            correct += answer == question.correct
            mark = "✅" if answer == question.correct else "❌"
            lines.append(f"{question.text} {mark} {answer or 'no answer'}")
        await message.answer(
            as_list(
                as_section(Bold("Your answers:"), as_numbered_list(*lines)),
                as_section(
                    Bold("Summary:"),
                    as_list(
                        as_key_value("Correct", correct),
                        as_key_value("Incorrect", len(QUESTIONS) - correct),
                    ),
                ),
                sep="\n\n",
            )
        )
        await state.set_data({})

    @on.message(F.text.casefold() == "back")
    async def back(self, message: Message, state: FSMContext) -> None:
        step = await state.get_value("step", 0)
        if not step:
            await self.wizard.exit()
            return
        await self.wizard.back(step=step - 1)

    # A handler without a body: leave the quiz on "exit".
    exit_quiz = on.message(F.text.casefold() == "exit", after=After.exit())

    @on.message(F.text)
    async def answer(self, message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        step = data["step"]
        answers = {**data.get("answers", {}), str(step): message.text}
        await state.update_data(answers=answers)
        await self.wizard.retake(step=step + 1)

    @on.message()
    async def unknown(self, message: Message) -> None:
        await message.answer("Please answer with text, or send back / exit.")


router = Router(name=__name__)
router.message.register(QuizScene.as_handler(), Command("quiz"))


@router.message(Command("start"))
async def cmd_start(message: Message, scenes: ScenesManager) -> None:
    await scenes.close()  # leaves the quiz, if the user is in it
    await message.answer("Hi! Send /quiz to start the quiz.")


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    # The registry gives every handler `scenes` and includes the router of each scene.
    SceneRegistry(dp).add(QuizScene)
    return dp


async def main() -> None:
    bot = Bot(
        token="YOUR_BOT_TOKEN",
        api_url="https://myteam.mail.ru/bot/v1",
    )
    print("Quiz bot is running...")
    await create_dispatcher().start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
