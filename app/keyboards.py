"""
Клавиатуры для бота
"""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Главное меню"""
    keyboard = [
        [KeyboardButton("📋 Мои вишлисты")],
        [KeyboardButton("➕ Создать вишлист")],
        # [KeyboardButton("⚙️ Настройки")]  # Позже
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def wishlist_list_keyboard(wishlists: list) -> InlineKeyboardMarkup:
    """Клавиатура для списка вишлистов"""
    buttons = []
    for wl in wishlists:
        buttons.append([
            InlineKeyboardButton(
                f"📋 {wl.title}",
                callback_data=f"wl_view_{wl.id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton("📤 Поделиться", callback_data=f"wl_share_{wl.id}"),
            InlineKeyboardButton("❌ Удалить", callback_data=f"wl_delete_{wl.id}")
        ])
    
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(buttons)


def my_wishlists_keyboard(owned_wishlists: list, accessed_wishlists: list) -> InlineKeyboardMarkup:
    """Клавиатура для раздела 'Мои вишлисты' с разделением на созданные и добавленные"""
    buttons = []
    
    # Созданные вишлисты
    for wl in owned_wishlists:
        buttons.append([
            InlineKeyboardButton(
                f"🟢 {wl.title}",
                callback_data=f"wl_view_{wl.id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton("📤 Поделиться", callback_data=f"wl_share_{wl.id}"),
            InlineKeyboardButton("❌ Удалить", callback_data=f"wl_delete_{wl.id}")
        ])
    
    # Добавленные вишлисты
    for wl in accessed_wishlists:
        buttons.append([
            InlineKeyboardButton(
                f"🔵 {wl.title}",
                callback_data=f"wl_view_{wl.id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton("🔗 Удалить из списка", callback_data=f"access_remove_{wl.id}")
        ])
    
    if not owned_wishlists and not accessed_wishlists:
        # Если нет вишлистов, показываем только кнопку "Назад"
        buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_menu")])
    
    return InlineKeyboardMarkup(buttons)


def wishlist_details_keyboard(wishlist_id: int, is_owner: bool, items: list = None) -> InlineKeyboardMarkup:
    """Клавиатура для детального просмотра вишлиста"""
    buttons = []
    
    # Если есть подарки, показываем их с кнопками
    if items:
        for item in items:
            status_emoji = "🔒" if item.status.value == "reserved" else "🟢"
            buttons.append([
                InlineKeyboardButton(
                    f"{status_emoji} {item.title}",
                    callback_data=f"item_view_{item.id}"
                )
            ])
            
            # Для не-владельца показываем кнопку "Я подарю" для свободных подарков
            if not is_owner and item.status.value == "free":
                buttons.append([
                    InlineKeyboardButton("🎁 Я подарю", callback_data=f"item_reserve_{item.id}")
                ])
    
    if is_owner:
        buttons.append([
            InlineKeyboardButton("➕ Добавить подарок", callback_data=f"item_add_{wishlist_id}")
        ])
        buttons.append([
            InlineKeyboardButton("👥 Управление доступом", callback_data=f"access_manage_{wishlist_id}")
        ])
    
    buttons.append([
        InlineKeyboardButton("◀️ Назад к списку", callback_data="back_to_wishlists")
    ])
    
    return InlineKeyboardMarkup(buttons)


def wishlist_items_keyboard(items: list, wishlist_id: int, is_owner: bool) -> InlineKeyboardMarkup:
    """Клавиатура со списком подарков в вишлисте"""
    buttons = []
    
    for item in items:
        status_emoji = "🔒" if item.status.value == "reserved" else "🟢"
        buttons.append([
            InlineKeyboardButton(
                f"{status_emoji} {item.title}",
                callback_data=f"item_view_{item.id}"
            )
        ])
    
    if is_owner:
        buttons.append([
            InlineKeyboardButton("➕ Добавить подарок", callback_data=f"item_add_{wishlist_id}")
        ])
    
    buttons.append([
        InlineKeyboardButton("◀️ Назад к списку", callback_data="back_to_wishlists")
    ])
    
    return InlineKeyboardMarkup(buttons)


def wish_item_keyboard(item_id: int, wishlist_id: int, is_owner: bool, is_reserved: bool, reserved_by_user: bool) -> InlineKeyboardMarkup:
    """Клавиатура для просмотра подарка"""
    buttons = []
    
    if is_owner:
        # Владелец может редактировать и удалять
        buttons.append([
            InlineKeyboardButton("✏️ Редактировать", callback_data=f"item_edit_{item_id}"),
            InlineKeyboardButton("❌ Удалить", callback_data=f"item_delete_{item_id}")
        ])
    elif not is_reserved:
        # Не владелец может забронировать свободный подарок
        buttons.append([
            InlineKeyboardButton("🎁 Я подарю", callback_data=f"item_reserve_{item_id}")
        ])
    elif reserved_by_user:
        # Тот, кто забронировал, может отменить
        buttons.append([
            InlineKeyboardButton("❌ Отменить бронь", callback_data=f"item_unreserve_{item_id}")
        ])
    
    buttons.append([
        InlineKeyboardButton("◀️ Назад к вишлисту", callback_data=f"wl_view_{wishlist_id}")
    ])
    
    return InlineKeyboardMarkup(buttons)


def share_link_keyboard(bot_username: str, token: str) -> InlineKeyboardMarkup:
    """Клавиатура со ссылкой для поделиться"""
    share_link = f"https://t.me/{bot_username}?start=wl_{token}"
    buttons = [
#        [InlineKeyboardButton("📤 Поделиться ссылкой", url=share_link)],
        [InlineKeyboardButton("📋 Копировать ссылку", callback_data=f"copy_link_{token}")],
        [InlineKeyboardButton("◀️ Назад", callback_data="back_to_wishlists")]
    ]
    return InlineKeyboardMarkup(buttons)


def confirm_delete_wishlist_keyboard(wishlist_id: int) -> InlineKeyboardMarkup:
    """Клавиатура подтверждения удаления вишлиста"""
    buttons = [
        [
            InlineKeyboardButton("✅ Да, удалить", callback_data=f"wl_delete_confirm_{wishlist_id}"),
            InlineKeyboardButton("❌ Отмена", callback_data="back_to_wishlists")
        ]
    ]
    return InlineKeyboardMarkup(buttons)


def confirm_delete_item_keyboard(item_id: int, wishlist_id: int) -> InlineKeyboardMarkup:
    """Клавиатура подтверждения удаления подарка"""
    buttons = [
        [
            InlineKeyboardButton("✅ Да, удалить", callback_data=f"item_delete_confirm_{item_id}"),
            InlineKeyboardButton("❌ Отмена", callback_data=f"item_view_{item_id}")
        ]
    ]
    return InlineKeyboardMarkup(buttons)


def cancel_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура отмены"""
    buttons = [
        [InlineKeyboardButton("❌ Отмена", callback_data="cancel_action")]
    ]
    return InlineKeyboardMarkup(buttons)

