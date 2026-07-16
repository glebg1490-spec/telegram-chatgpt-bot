import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from dotenv import load_dotenv

from handlers import router
from llm import LLM
from utils import setup_logger


async def main() -> None:
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    api_key = os.getenv("OPENAI_API_KEY")
    if not token or not api_key:
        raise RuntimeError("Заполните TELEGRAM_BOT_TOKEN и OPENAI_API_KEY в файле .env")

    logger = setup_logger()
    bot = Bot(token=token)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["llm"] = LLM(
        api_key=api_key,
        default_model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
        max_history=int(os.getenv("MAX_HISTORY", "10")),
    )
    dispatcher.include_router(router)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Главное меню"),
            BotCommand(command="random", description="Случайный факт"),
            BotCommand(command="gpt", description="Чат с ChatGPT"),
            BotCommand(command="talk", description="Диалог с известной личностью"),
            BotCommand(command="quiz", description="Квиз"),
            BotCommand(command="translate", description="Переводчик"),
            BotCommand(command="voice", description="Голосовой чат"),
        ]
    )

    logger.info("Бот запущен")
    try:
        await dispatcher.start_polling(bot)
    finally:
        await dispatcher["llm"].close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
