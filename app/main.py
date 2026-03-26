"""
Точка входа для Wishly бота
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

# Добавляем корневую директорию проекта в PYTHONPATH
# Это позволяет импортировать модули как app.xxx
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters
)

from app.database import init_db
from app.handlers import (
    start_command,
    main_menu_command,
    my_wishlists_command,
    create_wishlist_start,
    create_wishlist_title,
    add_item_start,
    add_item_title,
    add_item_description,
    add_item_link,
    skip_description,
    skip_link,
    cancel_action,
    button_callback,
    edit_item_start,
    edit_item_title_start,
    edit_item_description_start,
    edit_item_link_start,
    edit_item_title,
    edit_item_description,
    edit_item_link,
    skip_edit_description,
    skip_edit_link
)

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Импортируем состояния из handlers
from app.handlers import TITLE, ITEM_TITLE, ITEM_DESCRIPTION, ITEM_LINK, EDIT_TITLE, EDIT_DESCRIPTION, EDIT_LINK


async def post_init(application: Application):
    """Инициализация после запуска бота"""
    logger.info("Инициализация базы данных...")
    await init_db()
    logger.info("База данных инициализирована")


def main():
    """Главная функция запуска бота"""
    # Получаем токен бота из переменных окружения
    bot_token = os.getenv("BOT_TOKEN")
    if not bot_token:
        raise ValueError("BOT_TOKEN не найден в переменных окружения. Создайте файл .env и добавьте BOT_TOKEN=your_token")
    
    # Создаем приложение
    application = Application.builder().token(bot_token).post_init(post_init).build()
    
    # Обработчик команды /start
    application.add_handler(CommandHandler("start", start_command))
    
    # ConversationHandler для создания вишлиста (должен быть раньше общего обработчика)
    create_wishlist_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ Создать вишлист$"), create_wishlist_start)],
        states={
            TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_wishlist_title)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_action),
            CallbackQueryHandler(cancel_action, pattern="^cancel_action$"),
            MessageHandler(filters.COMMAND, cancel_action)
        ],
    )
    application.add_handler(create_wishlist_conv)
    
    # Обработчик главного меню (после ConversationHandler)
    application.add_handler(MessageHandler(filters.Regex("^(📋 Мои вишлисты|⚙️ Настройки)$"), main_menu_handler))
    
    
    # ConversationHandler для добавления подарка
    add_item_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(add_item_start, pattern="^item_add_")],
        states={
            ITEM_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_item_title)],
            ITEM_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, add_item_description),
                CommandHandler("skip", skip_description)
            ],
            ITEM_LINK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, add_item_link),
                CommandHandler("skip", skip_link)
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_action),
            CallbackQueryHandler(cancel_action, pattern="^cancel_action$"),
            MessageHandler(filters.COMMAND, cancel_action)
        ],
    )
    application.add_handler(add_item_conv)
    
    # ConversationHandler для редактирования подарка (должен быть ДО общего обработчика callback)
    edit_item_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(edit_item_title_start, pattern="^edit_item_title_"),
            CallbackQueryHandler(edit_item_description_start, pattern="^edit_item_description_"),
            CallbackQueryHandler(edit_item_link_start, pattern="^edit_item_link_")
        ],
        states={
            EDIT_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_item_title)],
            EDIT_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_item_description),
                CommandHandler("skip", skip_edit_description)
            ],
            EDIT_LINK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_item_link),
                CommandHandler("skip", skip_edit_link)
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_action),
            CallbackQueryHandler(cancel_action, pattern="^cancel_action$"),
            MessageHandler(filters.COMMAND, cancel_action)
        ],
        per_message=False,  # Важно: позволяет обрабатывать callback'и
        per_chat=True,
        per_user=True
    )
    application.add_handler(edit_item_conv)
    
    # Обработчик всех callback-запросов (после ConversationHandler, чтобы не перехватывать их)
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Запускаем бота
    logger.info("Запуск бота...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


async def main_menu_handler(update: Update, context):
    """Обработчик главного меню"""
    text = update.message.text
    
    if text == "📋 Мои вишлисты":
        await my_wishlists_command(update, context)
    elif text == "⚙️ Настройки":
        await update.message.reply_text("⚙️ Настройки будут доступны в следующей версии.")
    else:
        await main_menu_command(update, context)


if __name__ == "__main__":
    main()

