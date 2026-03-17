"""
main.py — точка входа Mafia Bot.

Запуск:
    BOT_TOKEN=<token> python main.py
  или вписать токен в config.py.
"""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import TOKEN
from handlers import lobby, night, day

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger(__name__)


async def main():
    bot = Bot(token=TOKEN)
    dp  = Dispatcher()

    # Регистрируем все хэндлеры
    lobby.register(dp, bot)
    night.register(dp, bot)
    day.register(dp, bot)

    log.info("Mafia Bot запущен.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
