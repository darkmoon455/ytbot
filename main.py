#!/usr/bin/env python3
import sys
import time
import shutil
import logging
import threading

import telebot

from config import BOT_TOKEN, BOT_USERNAME
from handlers import register_handlers, clear_search_cache
from downloader import get_temp_dir

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="Markdown")

register_handlers(bot)

def cache_cleaner():
    while True:
        time.sleep(1800)
        clear_search_cache()
        logger.info("Кэш очищен")

if __name__ == "__main__":
    logger.info(f"🚀 Запуск @{BOT_USERNAME}...")

    threading.Thread(target=cache_cleaner, daemon=True).start()

    temp_dir = get_temp_dir()
    if temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)
        temp_dir.mkdir(parents=True, exist_ok=True)

    logger.info("✅ Бот запущен!")

    while True:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except KeyboardInterrupt:
            logger.info("👋 Остановлен")
            break
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            time.sleep(5)
