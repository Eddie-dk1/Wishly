"""
Обработчики команд и callback-запросов для Wishly бота
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
from telegram.constants import ParseMode

from app.models import User, Wishlist, WishItem, WishItemStatus, Access
from app.database import get_session
from app.utils import (
    get_or_create_user,
    get_wishlist_by_token,
    generate_share_token,
    format_wishlist_list,
    format_my_wishlists,
    format_wishlist_details,
    format_wish_item,
    format_share_link
)
from app.keyboards import (
    main_menu_keyboard,
    wishlist_list_keyboard,
    my_wishlists_keyboard,
    wishlist_details_keyboard,
    wishlist_items_keyboard,
    wish_item_keyboard,
    share_link_keyboard,
    confirm_delete_wishlist_keyboard,
    confirm_delete_item_keyboard,
    cancel_keyboard
)


# Состояния для ConversationHandler
TITLE, ITEM_TITLE, ITEM_DESCRIPTION, ITEM_LINK, EDIT_TITLE, EDIT_DESCRIPTION, EDIT_LINK = range(7)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    import logging
    logger = logging.getLogger(__name__)
    
    async for session in get_session():
        user = await get_or_create_user(
            session,
            update.effective_user.id,
            update.effective_user.username
        )
        
        # Проверяем, есть ли параметр start с токеном вишлиста
        if context.args and len(context.args) > 0:
            token_arg = context.args[0]
            logger.info(f"Получен start параметр: {token_arg}, для пользователя {update.effective_user.id}")
            
            if token_arg.startswith("wl_"):
                token = token_arg[3:]  # Убираем префикс "wl_"
                logger.info(f"Извлечен токен вишлиста: {token}")
                
                # Загружаем вишлист с eager loading для items
                stmt = (
                    select(Wishlist)
                    .where(Wishlist.share_token == token)
                    .options(selectinload(Wishlist.items))
                )
                result = await session.execute(stmt)
                wishlist = result.scalar_one_or_none()
                
                if wishlist:
                    logger.info(f"Вишлист найден: {wishlist.id}, название: {wishlist.title}, items: {len(wishlist.items)}")
                    is_owner = wishlist.owner_id == user.id
                    
                    # Подсчитываем количество пользователей, добавивших вишлист
                    stmt_access_count = select(Access).where(Access.wishlist_id == wishlist.id)
                    result_access_count = await session.execute(stmt_access_count)
                    access_count = len(result_access_count.scalars().all())
                    
                    # Если пользователь не владелец, сохраняем доступ к вишлисту
                    if not is_owner:
                        stmt_access = select(Access).where(
                            Access.wishlist_id == wishlist.id,
                            Access.user_id == user.id
                        )
                        result_access = await session.execute(stmt_access)
                        access = result_access.scalar_one_or_none()
                        
                        if not access:
                            # Создаем запись о доступе
                            access = Access(wishlist_id=wishlist.id, user_id=user.id)
                            session.add(access)
                            await session.commit()
                            access_count += 1  # Увеличиваем счетчик после добавления
                            logger.info(f"Создан доступ пользователя {user.id} к вишлисту {wishlist.id}")
                    
                    # Получаем username владельца для отображения
                    owner = await session.get(User, wishlist.owner_id)
                    owner_username = owner.username if owner else None
                    
                    text = format_wishlist_details(wishlist, user.id, access_count, owner_username)
                    keyboard = wishlist_details_keyboard(wishlist.id, is_owner, wishlist.items)
                    
                    await update.message.reply_text(
                        text,
                        reply_markup=keyboard,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True
                    )
                    break  # Важно: выходим из цикла после использования сессии
                else:
                    logger.warning(f"Вишлист с токеном {token} не найден")
                    # Вишлист не найден - показываем сообщение об ошибке
                    await update.message.reply_text(
                        "❌ Вишлист не найден. Возможно, ссылка устарела или вишлист был удален.",
                        reply_markup=main_menu_keyboard(),
                        parse_mode=ParseMode.HTML
                    )
                    break
        
        # Обычное приветствие
        text = (
            "👋 <b>Добро пожаловать в Wishly!</b>\n\n"
            "Создавайте вишлисты и делитесь ими с друзьями.\n"
            "Друзья смогут анонимно бронировать подарки из вашего списка.\n\n"
            "Выберите действие в меню ниже:"
        )
        
        await update.message.reply_text(
            text,
            reply_markup=main_menu_keyboard(),
            parse_mode=ParseMode.HTML
        )


async def main_menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик главного меню"""
    text = "📋 <b>Главное меню</b>\n\nВыберите действие:"
    await update.message.reply_text(
        text,
        reply_markup=main_menu_keyboard(),
        parse_mode=ParseMode.HTML
    )


async def my_wishlists_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды 'Мои вишлисты'"""
    async for session in get_session():
        user = await get_or_create_user(
            session,
            update.effective_user.id,
            update.effective_user.username
        )
        
        # Загружаем созданные вишлисты (где пользователь - владелец)
        stmt_owned = (
            select(Wishlist)
            .where(Wishlist.owner_id == user.id)
            .options(selectinload(Wishlist.items))
            .order_by(Wishlist.created_at.desc())
        )
        result_owned = await session.execute(stmt_owned)
        owned_wishlists = result_owned.scalars().all()
        
        # Загружаем добавленные вишлисты (через Access)
        stmt_accessed = (
            select(Wishlist)
            .join(Access, Wishlist.id == Access.wishlist_id)
            .where(Access.user_id == user.id)
            .options(selectinload(Wishlist.items))
            .order_by(Access.created_at.desc())
        )
        result_accessed = await session.execute(stmt_accessed)
        accessed_wishlists = result_accessed.scalars().all()
        
        text = format_my_wishlists(owned_wishlists, accessed_wishlists)
        keyboard = my_wishlists_keyboard(owned_wishlists, accessed_wishlists)
        
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )


async def create_wishlist_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало создания вишлиста"""
    text = "📋 <b>Создание вишлиста</b>\n\nВведите название вишлиста:"
    await update.message.reply_text(
        text,
        reply_markup=cancel_keyboard(),
        parse_mode=ParseMode.HTML
    )
    return TITLE


async def create_wishlist_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка названия вишлиста"""
    title = update.message.text.strip()
    
    if len(title) > 255:
        await update.message.reply_text(
            "❌ Название слишком длинное (максимум 255 символов). Попробуйте снова:",
            reply_markup=cancel_keyboard()
        )
        return TITLE
    
    async for session in get_session():
        user = await get_or_create_user(
            session,
            update.effective_user.id,
            update.effective_user.username
        )
        
        # Генерируем уникальный токен
        token = generate_share_token()
        while True:
            existing = await get_wishlist_by_token(session, token)
            if not existing:
                break
            token = generate_share_token()
        
        wishlist = Wishlist(
            owner_id=user.id,
            title=title,
            share_token=token,
            is_private=False
        )
        session.add(wishlist)
        await session.commit()
        await session.refresh(wishlist)
        
        text = f"✅ Вишлист «{title}» успешно создан!\n\nТеперь вы можете добавить подарки."
        keyboard = wishlist_details_keyboard(wishlist.id, is_owner=True, items=[])
        
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        
        return ConversationHandler.END


async def add_item_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало добавления подарка"""
    # Извлекаем wishlist_id из callback data
    if update.callback_query:
        data = update.callback_query.data
        if data.startswith("item_add_"):
            wishlist_id = int(data.split("_")[-1])
            context.user_data['wishlist_id'] = wishlist_id
        else:
            wishlist_id = context.user_data.get('wishlist_id')
    else:
        wishlist_id = context.user_data.get('wishlist_id')
    
    if not wishlist_id:
        if update.callback_query:
            await update.callback_query.answer("Ошибка: не найден вишлист", show_alert=True)
        return ConversationHandler.END
    
    text = "🎁 <b>Добавление подарка</b>\n\nВведите название подарка:"
    if update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            reply_markup=cancel_keyboard(),
            parse_mode=ParseMode.HTML
        )
    elif update.message:
        await update.message.reply_text(
            text,
            reply_markup=cancel_keyboard(),
            parse_mode=ParseMode.HTML
        )
    return ITEM_TITLE


async def add_item_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка названия подарка"""
    title = update.message.text.strip()
    
    if len(title) > 255:
        await update.message.reply_text(
            "❌ Название слишком длинное (максимум 255 символов). Попробуйте снова:",
            reply_markup=cancel_keyboard()
        )
        return ITEM_TITLE
    
    context.user_data['item_title'] = title
    text = "📝 Введите описание подарка (или нажмите /skip, чтобы пропустить):"
    await update.message.reply_text(text, reply_markup=cancel_keyboard())
    return ITEM_DESCRIPTION


async def add_item_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка описания подарка"""
    description = update.message.text.strip()
    context.user_data['item_description'] = description
    text = "🔗 Введите ссылку на подарок (или нажмите /skip, чтобы пропустить):"
    await update.message.reply_text(text, reply_markup=cancel_keyboard())
    return ITEM_LINK


async def skip_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пропуск описания"""
    context.user_data['item_description'] = None
    text = "🔗 Введите ссылку на подарок (или нажмите /skip, чтобы пропустить):"
    await update.message.reply_text(text, reply_markup=cancel_keyboard())
    return ITEM_LINK


async def add_item_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ссылки подарка"""
    link = update.message.text.strip()
    context.user_data['item_link'] = link
    await _save_wish_item(update, context)
    return ConversationHandler.END


async def skip_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пропуск ссылки"""
    context.user_data['item_link'] = None
    await _save_wish_item(update, context)
    return ConversationHandler.END


async def _save_wish_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение подарка"""
    wishlist_id = context.user_data.get('wishlist_id')
    title = context.user_data.get('item_title')
    description = context.user_data.get('item_description')
    link = context.user_data.get('item_link')
    
    async for session in get_session():
        wishlist = await session.get(Wishlist, wishlist_id)
        if not wishlist:
            await update.message.reply_text("❌ Вишлист не найден")
            return
        
        # Проверяем валидность ссылки (простая проверка)
        if link and not (link.startswith('http://') or link.startswith('https://')):
            if link:
                link = 'https://' + link
        
        item = WishItem(
            wishlist_id=wishlist_id,
            title=title,
            description=description,
            link=link,
            status=WishItemStatus.FREE
        )
        session.add(item)
        await session.commit()
        await session.refresh(item)
        
        # Уведомляем владельца при добавлении подарка (если это не он сам добавил)
        user = await get_or_create_user(session, update.effective_user.id, update.effective_user.username)
        if wishlist.owner_id != user.id:
            owner = await session.get(User, wishlist.owner_id)
            if owner:
                try:
                    await context.bot.send_message(
                        chat_id=owner.telegram_id,
                        text=f"🎁 В ваш вишлист «{wishlist.title}» добавлен новый подарок:\n\n<b>{title}</b>",
                        parse_mode=ParseMode.HTML
                    )
                except Exception as e:
                    import logging
                    logger = logging.getLogger(__name__)
                    logger.error(f"Не удалось отправить уведомление владельцу: {e}")
        
        text = f"✅ Подарок «{title}» успешно добавлен!"
        # Перезагружаем вишлист с items для клавиатуры
        await session.refresh(wishlist, ['items'])
        keyboard = wishlist_details_keyboard(wishlist_id, wishlist.owner_id == user.id, wishlist.items)
        
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        
        # Очищаем временные данные
        context.user_data.pop('item_title', None)
        context.user_data.pop('item_description', None)
        context.user_data.pop('item_link', None)


async def cancel_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена действия"""
    text = "❌ Действие отменено"
    
    # Обработка как сообщения, так и callback query
    if update.message:
        await update.message.reply_text(
            text,
            reply_markup=main_menu_keyboard()
        )
    elif update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            reply_markup=main_menu_keyboard()
        )
    
    return ConversationHandler.END


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик всех callback-запросов"""
    query = update.callback_query
    data = query.data
    
    # Пропускаем callback'и, которые обрабатываются ConversationHandler
    # НЕ вызываем query.answer() для них, чтобы ConversationHandler мог их обработать
    if (data.startswith("edit_item_title_") or 
        data.startswith("edit_item_description_") or 
        data.startswith("edit_item_link_") or
        data.startswith("item_add_")):
        # Эти callback'и обрабатываются ConversationHandler
        return
    
    # Для остальных callback'ов вызываем answer
    await query.answer()
    
    # Просмотр вишлиста
    if data.startswith("wl_view_"):
        wishlist_id = int(data.split("_")[-1])
        await view_wishlist(query, wishlist_id)
    
    # Поделиться вишлистом
    elif data.startswith("wl_share_"):
        wishlist_id = int(data.split("_")[-1])
        await share_wishlist(query, wishlist_id)
    
    # Удаление вишлиста (подтверждение)
    elif data.startswith("wl_delete_"):
        wishlist_id = int(data.split("_")[-1])
        if data.startswith("wl_delete_confirm_"):
            await delete_wishlist_confirm(query, wishlist_id)
        else:
            await delete_wishlist_ask(query, wishlist_id)
    
    # Просмотр подарка
    elif data.startswith("item_view_"):
        item_id = int(data.split("_")[-1])
        await view_wish_item(query, item_id)
    
    # Добавление подарка обрабатывается ConversationHandler
    
    # Бронирование подарка
    elif data.startswith("item_reserve_"):
        item_id = int(data.split("_")[-1])
        await reserve_item(query, item_id)
    
    # Отмена бронирования
    elif data.startswith("item_unreserve_"):
        item_id = int(data.split("_")[-1])
        await unreserve_item(query, item_id)
    
    # Редактирование подарка
    elif data.startswith("item_edit_"):
        # edit_item_start обрабатывается через ConversationHandler
        # Создаем временный Update для передачи в функцию
        temp_update = Update(update.update_id, callback_query=query)
        await edit_item_start(temp_update, context)
    
    # Удаление подарка (подтверждение)
    elif data.startswith("item_delete_"):
        item_id = int(data.split("_")[-1])
        if data.startswith("item_delete_confirm_"):
            await delete_item_confirm(query, item_id)
        else:
            await delete_item_ask(query, item_id)
    
    # Удаление доступа к вишлисту (удалить из добавленных)
    elif data.startswith("access_remove_"):
        wishlist_id = int(data.split("_")[-1])
        await remove_access(query, wishlist_id)
    
    # Копирование ссылки
    elif data.startswith("copy_link_"):
        token = data.split("_")[-1]
        await copy_share_link(query, token)
    
    # Управление доступом к вишлисту (для владельца)
    elif data.startswith("access_manage_"):
        wishlist_id = int(data.split("_")[-1])
        await manage_access(query, wishlist_id)
    
    # Удаление доступа пользователя владельцем
    elif data.startswith("access_delete_"):
        parts = data.split("_")
        wishlist_id = int(parts[2])
        user_id = int(parts[-1])
        await delete_user_access(query, wishlist_id, user_id)
    
    # Навигация
    elif data == "back_to_menu":
        await query.edit_message_text(
            "📋 Главное меню",
            reply_markup=main_menu_keyboard()
        )
    elif data == "back_to_wishlists":
        await show_my_wishlists_callback(query, context)


async def show_my_wishlists_callback(query, context: ContextTypes.DEFAULT_TYPE):
    """Показать список вишлистов через callback query"""
    async for session in get_session():
        user = await get_or_create_user(
            session,
            query.from_user.id,
            query.from_user.username
        )
        
        # Загружаем созданные вишлисты (где пользователь - владелец)
        stmt_owned = (
            select(Wishlist)
            .where(Wishlist.owner_id == user.id)
            .options(selectinload(Wishlist.items))
            .order_by(Wishlist.created_at.desc())
        )
        result_owned = await session.execute(stmt_owned)
        owned_wishlists = result_owned.scalars().all()
        
        # Загружаем добавленные вишлисты (через Access)
        stmt_accessed = (
            select(Wishlist)
            .join(Access, Wishlist.id == Access.wishlist_id)
            .where(Access.user_id == user.id)
            .options(selectinload(Wishlist.items))
            .order_by(Access.created_at.desc())
        )
        result_accessed = await session.execute(stmt_accessed)
        accessed_wishlists = result_accessed.scalars().all()
        
        text = format_my_wishlists(owned_wishlists, accessed_wishlists)
        keyboard = my_wishlists_keyboard(owned_wishlists, accessed_wishlists)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )


async def view_wishlist(query, wishlist_id: int):
    """Просмотр вишлиста"""
    async for session in get_session():
        # Загружаем вишлист с eager loading для items
        stmt = (
            select(Wishlist)
            .where(Wishlist.id == wishlist_id)
            .options(selectinload(Wishlist.items))
        )
        result = await session.execute(stmt)
        wishlist = result.scalar_one_or_none()
        
        if not wishlist:
            await query.edit_message_text("❌ Вишлист не найден")
            return
        
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        is_owner = wishlist.owner_id == user.id
        
        # Подсчитываем количество пользователей, добавивших вишлист
        stmt_access_count = select(Access).where(Access.wishlist_id == wishlist_id)
        result_access_count = await session.execute(stmt_access_count)
        access_count = len(result_access_count.scalars().all())
        
        # Получаем username владельца для отображения
        owner = await session.get(User, wishlist.owner_id)
        owner_username = owner.username if owner else None
        
        text = format_wishlist_details(wishlist, user.id, access_count, owner_username)
        keyboard = wishlist_details_keyboard(wishlist_id, is_owner, wishlist.items)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )


async def share_wishlist(query, wishlist_id: int):
    """Поделиться вишлистом"""
    import logging
    import os
    logger = logging.getLogger(__name__)
    
    try:
        async for session in get_session():
            wishlist = await session.get(Wishlist, wishlist_id)
            if not wishlist:
                await query.edit_message_text("❌ Вишлист не найден")
                return
            
            # Получаем username бота - пробуем несколько способов
            bot_username = None
            
            # Способ 1: Через get_me() (основной способ)
            try:
                bot_info = await query.bot.get_me()
                bot_username = bot_info.username
                if bot_username:
                    logger.debug(f"Bot username получен через get_me(): {bot_username}")
            except Exception as e:
                logger.warning(f"Не удалось получить bot username через get_me(): {e}")
            
            # Способ 2: Из атрибута bot (если доступен)
            if not bot_username:
                try:
                    bot_username = getattr(query.bot, 'username', None)
                    if bot_username:
                        logger.debug(f"Bot username получен из атрибута: {bot_username}")
                except Exception as e:
                    logger.warning(f"Не удалось получить bot username из атрибута: {e}")
            
            # Способ 3: Из переменной окружения (если задана)
            if not bot_username:
                bot_username = os.getenv("BOT_USERNAME")
                if bot_username:
                    logger.debug(f"Bot username получен из переменной окружения: {bot_username}")
            
            # Способ 4: Используем ID бота (последний резерв)
            if not bot_username:
                try:
                    bot_info = await query.bot.get_me()
                    bot_username = f"bot{bot_info.id}"
                    logger.warning(f"Используется fallback bot username: {bot_username}")
                except Exception:
                    bot_username = "YourBot"
                    logger.error("Не удалось получить bot username, используется дефолтное значение")
            
            # Формируем ссылку
            share_url = format_share_link(bot_username, wishlist.share_token)
            
            text = (
                f"📤 <b>Поделиться вишлистом</b>\n\n"
                f"<b>{wishlist.title}</b>\n\n"
                f"Используйте эту ссылку, чтобы поделиться вишлистом:\n"
                f"<code>{share_url}</code>\n\n"
                f"Или нажмите кнопку ниже:"
            )
            keyboard = share_link_keyboard(bot_username, wishlist.share_token)
            
            await query.edit_message_text(
                text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            break  # Важно: выходим из цикла после первого использования сессии
            
    except Exception as e:
        # Логируем ошибку с полной информацией
        logger.error(f"Ошибка при получении ссылки для вишлиста {wishlist_id}: {e}", exc_info=True)
        
        # Показываем пользователю понятное сообщение с инструкцией
        error_text = (
            "❌ <b>Ошибка при создании ссылки</b>\n\n"
            "Не удалось создать ссылку для поделиться вишлистом.\n\n"
            "<b>Что можно сделать:</b>\n"
            "1. Попробуйте позже\n"
            "2. Проверьте, что бот запущен и работает\n"
            "3. Обратитесь к администратору\n\n"
            "Вы можете скопировать токен вишлиста вручную:\n"
            f"<code>wl_{wishlist.share_token if 'wishlist' in locals() else 'N/A'}</code>"
        )
        
        # Создаем клавиатуру с кнопкой "Назад"
        from app.keyboards import InlineKeyboardMarkup, InlineKeyboardButton
        back_keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("◀️ Назад к списку", callback_data="back_to_wishlists")]
        ])
        
        try:
            await query.edit_message_text(
                error_text,
                reply_markup=back_keyboard,
                parse_mode=ParseMode.HTML
            )
        except Exception as edit_error:
            # Если не удалось отредактировать сообщение, отправляем новое
            logger.error(f"Не удалось отредактировать сообщение: {edit_error}")
            await query.message.reply_text(
                error_text,
                reply_markup=back_keyboard,
                parse_mode=ParseMode.HTML
            )


async def delete_wishlist_ask(query, wishlist_id: int):
    """Запрос подтверждения удаления вишлиста"""
    async for session in get_session():
        wishlist = await session.get(Wishlist, wishlist_id)
        if not wishlist:
            await query.edit_message_text("❌ Вишлист не найден")
            return
        
        text = (
            f"⚠️ <b>Удаление вишлиста</b>\n\n"
            f"Вы уверены, что хотите удалить вишлист «{wishlist.title}»?\n\n"
            f"Все подарки в нем также будут удалены."
        )
        keyboard = confirm_delete_wishlist_keyboard(wishlist_id)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )


async def delete_wishlist_confirm(query, wishlist_id: int):
    """Подтверждение удаления вишлиста"""
    async for session in get_session():
        wishlist = await session.get(Wishlist, wishlist_id)
        if not wishlist:
            await query.edit_message_text("❌ Вишлист не найден")
            return
        
        title = wishlist.title
        await session.delete(wishlist)
        await session.commit()
        
        await query.edit_message_text(
            f"✅ Вишлист «{title}» успешно удален",
            reply_markup=None
        )


async def view_wish_item(query, item_id: int):
    """Просмотр подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return
        
        await session.refresh(item, ['wishlist'])
        wishlist = item.wishlist
        
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        is_owner = wishlist.owner_id == user.id
        is_reserved = item.status == WishItemStatus.RESERVED
        reserved_by_user = item.reserved_by == user.id if item.reserved_by else False
        
        text = format_wish_item(item)
        keyboard = wish_item_keyboard(item_id, wishlist.id, is_owner, is_reserved, reserved_by_user)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )


async def reserve_item(query, item_id: int):
    """Бронирование подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return
        
        await session.refresh(item, ['wishlist'])
        wishlist = item.wishlist
        
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        # Защита: нельзя бронировать свой подарок
        if wishlist.owner_id == user.id:
            await query.answer("❌ Вы не можете забронировать подарок из своего вишлиста", show_alert=True)
            return
        
        # Защита: нельзя дважды бронировать
        if item.status == WishItemStatus.RESERVED:
            if item.reserved_by == user.id:
                await query.answer("ℹ️ Вы уже забронировали этот подарок", show_alert=True)
            else:
                await query.answer("❌ Подарок уже забронирован другим пользователем", show_alert=True)
            return
        
        # Валидация: проверяем, что подарок существует и доступен
        if not item.title or len(item.title.strip()) == 0:
            await query.answer("❌ Ошибка: некорректные данные подарка", show_alert=True)
            return
        
        # Бронируем
        item.status = WishItemStatus.RESERVED
        item.reserved_by = user.id
        await session.commit()
        
        # Уведомляем владельца (анонимно - без имени)
        owner = await session.get(User, wishlist.owner_id)
        if owner:
            try:
                await query.bot.send_message(
                    chat_id=owner.telegram_id,
                    text=f"🎁 Кто-то забронировал подарок «{item.title}» из вашего вишлиста «{wishlist.title}»",
                    parse_mode=ParseMode.HTML
                )
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Не удалось отправить уведомление владельцу: {e}")
        
        # Уведомляем дарителя об успешной брони
        await query.answer("✅ Подарок успешно забронирован!", show_alert=False)
        
        # Обновляем вишлист, чтобы показать изменения
        await view_wishlist(query, wishlist.id)
        break


async def unreserve_item(query, item_id: int):
    """Отмена бронирования подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return
        
        await session.refresh(item, ['wishlist'])
        wishlist = item.wishlist
        
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        # Защита: отменить может только тот, кто забронировал
        if item.status != WishItemStatus.RESERVED:
            await query.answer("❌ Подарок не забронирован", show_alert=True)
            return
        
        if item.reserved_by != user.id:
            await query.answer("❌ Вы не можете отменить чужую бронь. Только тот, кто забронировал, может отменить.", show_alert=True)
            return
        
        # Отменяем бронь
        item.status = WishItemStatus.FREE
        item.reserved_by = None
        await session.commit()
        
        # Уведомляем владельца об отмене брони (анонимно)
        owner = await session.get(User, wishlist.owner_id)
        if owner:
            try:
                await query.bot.send_message(
                    chat_id=owner.telegram_id,
                    text=f"🔄 Бронь подарка «{item.title}» из вишлиста «{wishlist.title}» была отменена",
                    parse_mode=ParseMode.HTML
                )
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Не удалось отправить уведомление владельцу: {e}")
        
        await query.answer("✅ Бронь отменена")
        
        # Обновляем вишлист, чтобы показать изменения
        await view_wishlist(query, wishlist.id)
        break


async def edit_item_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало редактирования подарка"""
    query = update.callback_query
    await query.answer()
    
    item_id = int(query.data.split("_")[-1])
    context.user_data['edit_item_id'] = item_id
    
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return ConversationHandler.END
        
        # Проверяем права доступа
        await session.refresh(item, ['wishlist'])
        wishlist = item.wishlist
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        if wishlist.owner_id != user.id:
            await query.answer("❌ Только владелец может редактировать подарок", show_alert=True)
            return ConversationHandler.END
        
        # Показываем меню редактирования
        text = (
            f"✏️ <b>Редактирование подарка</b>\n\n"
            f"<b>Текущие данные:</b>\n"
            f"Название: {item.title}\n"
            f"Описание: {item.description or 'не указано'}\n"
            f"Ссылка: {item.link or 'не указана'}\n\n"
            f"Что вы хотите изменить?"
        )
        
        from app.keyboards import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📝 Название", callback_data=f"edit_item_title_{item_id}")],
            [InlineKeyboardButton("📄 Описание", callback_data=f"edit_item_description_{item_id}")],
            [InlineKeyboardButton("🔗 Ссылка", callback_data=f"edit_item_link_{item_id}")],
            [InlineKeyboardButton("❌ Отмена", callback_data=f"item_view_{item_id}")]
        ])
        
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)
        return ConversationHandler.END


async def edit_item_title_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало редактирования названия"""
    query = update.callback_query
    if query:
        await query.answer()
        
        item_id = int(query.data.split("_")[-1])
        context.user_data['edit_item_id'] = item_id
        context.user_data['edit_field'] = 'title'
        
        text = "📝 <b>Редактирование названия</b>\n\nВведите новое название подарка:"
        await query.edit_message_text(text, reply_markup=cancel_keyboard(), parse_mode=ParseMode.HTML)
        return EDIT_TITLE
    return ConversationHandler.END


async def edit_item_description_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало редактирования описания"""
    query = update.callback_query
    if query:
        await query.answer()
        
        item_id = int(query.data.split("_")[-1])
        context.user_data['edit_item_id'] = item_id
        context.user_data['edit_field'] = 'description'
        
        text = "📄 <b>Редактирование описания</b>\n\nВведите новое описание (или /skip, чтобы удалить):"
        await query.edit_message_text(text, reply_markup=cancel_keyboard(), parse_mode=ParseMode.HTML)
        return EDIT_DESCRIPTION
    return ConversationHandler.END


async def edit_item_link_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало редактирования ссылки"""
    query = update.callback_query
    if query:
        await query.answer()
        
        item_id = int(query.data.split("_")[-1])
        context.user_data['edit_item_id'] = item_id
        context.user_data['edit_field'] = 'link'
        
        text = "🔗 <b>Редактирование ссылки</b>\n\nВведите новую ссылку (или /skip, чтобы удалить):"
        await query.edit_message_text(text, reply_markup=cancel_keyboard(), parse_mode=ParseMode.HTML)
        return EDIT_LINK
    return ConversationHandler.END


async def edit_item_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нового названия"""
    title = update.message.text.strip()
    
    if len(title) > 255:
        await update.message.reply_text(
            "❌ Название слишком длинное (максимум 255 символов). Попробуйте снова:",
            reply_markup=cancel_keyboard()
        )
        return EDIT_TITLE
    
    item_id = context.user_data.get('edit_item_id')
    await _save_item_edit(update, context, item_id, 'title', title)
    return ConversationHandler.END


async def edit_item_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нового описания"""
    description = update.message.text.strip()
    item_id = context.user_data.get('edit_item_id')
    await _save_item_edit(update, context, item_id, 'description', description)
    return ConversationHandler.END


async def skip_edit_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пропуск описания (удаление)"""
    item_id = context.user_data.get('edit_item_id')
    await _save_item_edit(update, context, item_id, 'description', None)
    return ConversationHandler.END


async def edit_item_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка новой ссылки"""
    link = update.message.text.strip()
    
    # Проверяем валидность ссылки
    if link and not (link.startswith('http://') or link.startswith('https://')):
        link = 'https://' + link
    
    item_id = context.user_data.get('edit_item_id')
    await _save_item_edit(update, context, item_id, 'link', link)
    return ConversationHandler.END


async def skip_edit_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пропуск ссылки (удаление)"""
    item_id = context.user_data.get('edit_item_id')
    await _save_item_edit(update, context, item_id, 'link', None)
    return ConversationHandler.END


async def _save_item_edit(update: Update, context: ContextTypes.DEFAULT_TYPE, item_id: int, field: str, value):
    """Сохранение изменений подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            if update.message:
                await update.message.reply_text("❌ Подарок не найден")
            return
        
        # Проверяем права доступа
        await session.refresh(item, ['wishlist'])
        wishlist = item.wishlist
        
        # Получаем user_id и username из update
        if update.effective_user:
            user_id = update.effective_user.id
            username = update.effective_user.username
        elif update.callback_query and update.callback_query.from_user:
            user_id = update.callback_query.from_user.id
            username = update.callback_query.from_user.username
        else:
            return
        
        user = await get_or_create_user(session, user_id, username)
        
        if wishlist.owner_id != user.id:
            if update.message:
                await update.message.reply_text("❌ Только владелец может редактировать подарок")
            return
        
        # Сохраняем изменения
        if field == 'title':
            item.title = value
        elif field == 'description':
            item.description = value
        elif field == 'link':
            item.link = value
        
        await session.commit()
        await session.refresh(item, ['wishlist'])
        await session.refresh(wishlist, ['items'])
        
        # Обновляем вишлист
        if update.message:
            # Если это сообщение, отправляем новое сообщение с обновленным вишлистом
            owner = await session.get(User, wishlist.owner_id)
            owner_username = owner.username if owner else None
            
            # Подсчитываем количество пользователей, добавивших вишлист
            stmt_access_count = select(Access).where(Access.wishlist_id == wishlist.id)
            result_access_count = await session.execute(stmt_access_count)
            access_count = len(result_access_count.scalars().all())
            
            text = format_wishlist_details(wishlist, user.id, access_count, owner_username)
            text = f"✅ Подарок успешно обновлен!\n\n{text}"
            keyboard = wishlist_details_keyboard(wishlist.id, True, wishlist.items)
            await update.message.reply_text(
                text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
        elif update.callback_query:
            # Если это callback, обновляем через view_wishlist
            await view_wishlist(update.callback_query, wishlist.id)
        
        # Очищаем временные данные
        context.user_data.pop('edit_item_id', None)
        context.user_data.pop('edit_field', None)
        break


async def delete_item_ask(query, item_id: int):
    """Запрос подтверждения удаления подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return
        
        text = (
            f"⚠️ <b>Удаление подарка</b>\n\n"
            f"Вы уверены, что хотите удалить подарок «{item.title}»?"
        )
        keyboard = confirm_delete_item_keyboard(item_id, item.wishlist_id)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )


async def delete_item_confirm(query, item_id: int):
    """Подтверждение удаления подарка"""
    async for session in get_session():
        item = await session.get(WishItem, item_id)
        if not item:
            await query.edit_message_text("❌ Подарок не найден")
            return
        
        wishlist_id = item.wishlist_id
        title = item.title
        
        await session.delete(item)
        await session.commit()
        
        # Возвращаемся к вишлисту
        await view_wishlist(query, wishlist_id)
        await query.answer(f"✅ Подарок «{title}» удален")


async def remove_access(query, wishlist_id: int):
    """Удалить доступ пользователя к вишлисту (удалить из добавленных)"""
    async for session in get_session():
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        # Находим запись о доступе
        stmt = select(Access).where(
            Access.wishlist_id == wishlist_id,
            Access.user_id == user.id
        )
        result = await session.execute(stmt)
        access = result.scalar_one_or_none()
        
        if not access:
            await query.answer("❌ Доступ к вишлисту не найден", show_alert=True)
            return
        
        # Получаем название вишлиста для сообщения
        wishlist = await session.get(Wishlist, wishlist_id)
        title = wishlist.title if wishlist else "вишлист"
        
        # Удаляем доступ
        await session.delete(access)
        await session.commit()
        
        await query.answer(f"✅ Вишлист «{title}» удален из вашего списка")
        
        # Возвращаемся к списку вишлистов
        await show_my_wishlists_callback(query, None)
        break


async def copy_share_link(query, token: str):
    """Копирование ссылки в буфер обмена"""
    import os
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Получаем username бота
        bot_username = None
        try:
            bot_info = await query.bot.get_me()
            bot_username = bot_info.username
        except Exception:
            bot_username = os.getenv("BOT_USERNAME") or "YourBot"
        
        share_link = format_share_link(bot_username, token)
        
        # Показываем ссылку для копирования через всплывающее окно
        await query.answer(
            f"📋 Ссылка для копирования:\n{share_link}",
            show_alert=True
        )
        
        # Также отправляем сообщение со ссылкой для удобства
        await query.message.reply_text(
            f"📋 <b>Ссылка для поделиться:</b>\n\n"
            f"<code>{share_link}</code>\n\n"
            f"Нажмите на ссылку выше, чтобы скопировать её.",
            parse_mode=ParseMode.HTML
        )
    except Exception as e:
        logger.error(f"Ошибка при копировании ссылки: {e}", exc_info=True)
        await query.answer("❌ Ошибка при создании ссылки", show_alert=True)


async def manage_access(query, wishlist_id: int):
    """Управление доступом к вишлисту (для владельца)"""
    async for session in get_session():
        user = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        # Загружаем вишлист
        wishlist = await session.get(Wishlist, wishlist_id)
        if not wishlist:
            await query.edit_message_text("❌ Вишлист не найден")
            return
        
        # Проверяем, что пользователь - владелец
        if wishlist.owner_id != user.id:
            await query.answer("❌ Только владелец может управлять доступом", show_alert=True)
            return
        
        # Загружаем список пользователей с доступом
        stmt = (
            select(Access, User)
            .join(User, Access.user_id == User.id)
            .where(Access.wishlist_id == wishlist_id)
            .order_by(Access.created_at.desc())
        )
        result = await session.execute(stmt)
        accesses = result.all()
        
        if not accesses:
            text = (
                f"👥 <b>Управление доступом</b>\n\n"
                f"<b>{wishlist.title}</b>\n\n"
                f"Пока никто не добавил этот вишлист."
            )
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("◀️ Назад к вишлисту", callback_data=f"wl_view_{wishlist_id}")]
            ])
        else:
            text = (
                f"👥 <b>Управление доступом</b>\n\n"
                f"<b>{wishlist.title}</b>\n\n"
                f"<b>Пользователи с доступом ({len(accesses)}):</b>\n\n"
            )
            
            buttons = []
            for access, access_user in accesses:
                username = access_user.username or f"ID: {access_user.telegram_id}"
                text += f"👤 @{username}\n"
                text += f"   📅 Добавлен: {access.created_at.strftime('%d.%m.%Y %H:%M')}\n\n"
                
                buttons.append([
                    InlineKeyboardButton(
                        f"❌ Удалить @{username}",
                        callback_data=f"access_delete_{wishlist_id}_{access_user.id}"
                    )
                ])
            
            buttons.append([
                InlineKeyboardButton("◀️ Назад к вишлисту", callback_data=f"wl_view_{wishlist_id}")
            ])
            keyboard = InlineKeyboardMarkup(buttons)
        
        await query.edit_message_text(
            text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        break


async def delete_user_access(query, wishlist_id: int, user_id: int):
    """Удаление доступа пользователя владельцем вишлиста"""
    async for session in get_session():
        owner = await get_or_create_user(session, query.from_user.id, query.from_user.username)
        
        # Загружаем вишлист
        wishlist = await session.get(Wishlist, wishlist_id)
        if not wishlist:
            await query.edit_message_text("❌ Вишлист не найден")
            return
        
        # Проверяем, что пользователь - владелец
        if wishlist.owner_id != owner.id:
            await query.answer("❌ Только владелец может удалять доступ", show_alert=True)
            return
        
        # Находим запись о доступе
        stmt = select(Access).where(
            Access.wishlist_id == wishlist_id,
            Access.user_id == user_id
        )
        result = await session.execute(stmt)
        access = result.scalar_one_or_none()
        
        if not access:
            await query.answer("❌ Доступ не найден", show_alert=True)
            return
        
        # Получаем информацию о пользователе для уведомления
        user_to_remove = await session.get(User, user_id)
        username = user_to_remove.username if user_to_remove else f"ID: {user_to_remove.telegram_id}"
        
        # Удаляем доступ
        await session.delete(access)
        await session.commit()
        
        # Уведомляем пользователя об удалении доступа
        if user_to_remove:
            try:
                await query.bot.send_message(
                    chat_id=user_to_remove.telegram_id,
                    text=f"🔒 Владелец вишлиста «{wishlist.title}» удалил ваш доступ к вишлисту.",
                    parse_mode=ParseMode.HTML
                )
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Не удалось отправить уведомление пользователю: {e}")
        
        await query.answer(f"✅ Доступ пользователя @{username} удален")
        
        # Возвращаемся к управлению доступом
        await manage_access(query, wishlist_id)
        break

