"""
Вспомогательные функции
"""
import secrets
import string
from datetime import datetime
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models import User, Wishlist, WishItem, WishItemStatus, Access


def generate_share_token(length: int = 32) -> str:
    """Генерирует уникальный токен для вишлиста"""
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def format_wishlist_list(wishlists: list[Wishlist], title_prefix: str = "Ваши вишлисты") -> str:
    """Форматирует список вишлистов для отображения"""
    if not wishlists:
        return ""
    
    text = f"📋 <b>{title_prefix}:</b>\n\n"
    for i, wl in enumerate(wishlists, 1):
        items_count = len([item for item in wl.items]) if wl.items else 0
        text += f"{i}. {wl.title}\n"
        text += f"   🎁 Подарков: {items_count}\n"
        text += f"   📅 {wl.created_at.strftime('%d.%m.%Y')}\n\n"
    
    return text


def format_my_wishlists(owned_wishlists: list[Wishlist], accessed_wishlists: list[Wishlist]) -> str:
    """Форматирует список всех вишлистов пользователя (созданные и добавленные)"""
    text = "📋 <b>Мои вишлисты</b>\n\n"
    
    # Созданные вишлисты
    if owned_wishlists:
        text += format_wishlist_list(owned_wishlists, "🟢 Созданные мной")
        text += "\n"
    else:
        text += "🟢 <b>Созданные мной:</b>\n"
        text += "У вас пока нет созданных вишлистов.\n\n"
    
    # Добавленные по ссылке
    if accessed_wishlists:
        text += format_wishlist_list(accessed_wishlists, "🔵 Добавленные по ссылке")
    else:
        text += "🔵 <b>Добавленные по ссылке:</b>\n"
        text += "Вы пока не добавили ни одного вишлиста.\n\n"
    
    if not owned_wishlists and not accessed_wishlists:
        text += "Нажмите «➕ Создать вишлист», чтобы начать!"
    
    return text


def format_wishlist_details(wishlist: Wishlist, user_id: int, access_count: int = 0, owner_username: str = None) -> str:
    """Форматирует детали вишлиста"""
    owner = user_id == wishlist.owner_id
    text = f"📋 <b>{wishlist.title}</b>\n\n"
    
    # Для не-владельца показываем username владельца
    if not owner and owner_username:
        text += f"👤 <b>Владелец:</b> @{owner_username}\n\n"
    
    # Для владельца показываем количество пользователей, добавивших вишлист
    if owner and access_count > 0:
        text += f"👥 <b>Пользователей добавили вишлист:</b> {access_count}\n\n"
    
    if not wishlist.items:
        text += "🎁 Подарки пока не добавлены.\n\n"
        if owner:
            text += "Добавьте первый подарок с помощью кнопки ниже."
        return text
    
    text += f"🎁 <b>Подарки ({len(wishlist.items)}):</b>\n\n"
    
    for i, item in enumerate(wishlist.items, 1):
        status_emoji = "🔒" if item.status == WishItemStatus.RESERVED else "🟢"
        text += f"{i}. {status_emoji} <b>{item.title}</b>\n"
        
        if item.description:
            text += f"   {item.description}\n"
        
        if item.link:
            text += f"   🔗 <a href='{item.link}'>Ссылка</a>\n"
        
        if item.status == WishItemStatus.RESERVED:
            if owner:
                text += "   👤 Забронировано (анонимно)\n"
            else:
                text += "   👤 Забронировано\n"
        
        text += "\n"
    
    return text


def format_wish_item(item: WishItem) -> str:
    """Форматирует подарок для детального просмотра"""
    status_emoji = "🔒" if item.status == WishItemStatus.RESERVED else "🟢"
    text = f"{status_emoji} <b>{item.title}</b>\n\n"
    
    if item.description:
        text += f"{item.description}\n\n"
    
    if item.link:
        text += f"🔗 <a href='{item.link}'>Ссылка на товар</a>\n\n"
    
    if item.status == WishItemStatus.RESERVED:
        text += "👤 Забронировано\n"
    else:
        text += "🟢 Свободно\n"
    
    return text


async def get_or_create_user(session: AsyncSession, telegram_id: int, username: Optional[str] = None) -> User:
    """Получить или создать пользователя"""
    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    
    if user:
        # Обновляем username если изменился
        if username and user.username != username:
            user.username = username
            await session.commit()
        return user
    
    # Создаем нового пользователя
    user = User(telegram_id=telegram_id, username=username)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def get_wishlist_by_token(session: AsyncSession, token: str) -> Optional[Wishlist]:
    """Получить вишлист по токену"""
    stmt = select(Wishlist).where(Wishlist.share_token == token)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


def format_share_link(bot_username: str, token: str) -> str:
    """Форматирует ссылку для поделиться"""
    return f"https://t.me/{bot_username}?start=wl_{token}"
