from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_reply_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton(text="🎮 ИГРАТЬ")],
        [
            KeyboardButton(text="📲 Профиль"),
            KeyboardButton(text="👥 Реферальная система"),
        ],
    ]
    if is_admin:
        keyboard.append([KeyboardButton(text="🛠 Админка")])

    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
        is_persistent=True,
    )


def main_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🎮 Играть", callback_data="games:menu")
    kb.button(text="👤 Профиль", callback_data="profile:open")
    kb.button(text="💳 Пополнить", callback_data="deposit:menu")
    kb.button(text="📤 Вывести", callback_data="withdraw:start")
    kb.button(text="🤝 Рефералы", callback_data="ref:menu")
    kb.button(text="🏆 Лидеры", callback_data="leaderboard:open")
    kb.adjust(2)
    return kb.as_markup()


def profile_kb(show_username: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="💳 Пополнить", callback_data="deposit:menu")
    kb.button(text="💸 Вывести", callback_data="withdraw:start")
    kb.button(text="🏆 Топ игроков", callback_data="leaderboard:open")
    kb.button(text="📋 История", callback_data="profile:history")
    toggle = "🔒 Скрыть ник" if show_username else "🔓 Показать ник"
    kb.button(text=toggle, callback_data="profile:toggle_nick")
    kb.button(text="‹ Назад", callback_data="back:close")
    kb.adjust(2, 2, 1, 1)
    return kb.as_markup()


def games_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🎲 Куб [Популярный] ⚡", callback_data="game:dice"))
    kb.button(text="🎳 Боулинг | 1.85x", callback_data="game:bowling")
    kb.button(text="🎯 Дартс | 1.85x", callback_data="game:darts")
    kb.button(text="🏀 Баскет | 1.85x", callback_data="game:basketball")
    kb.button(text="⚽ Футбол | 1.85x", callback_data="game:football")
    kb.button(text="💣 Мины | 100x", callback_data="game:mines")
    kb.button(text="✊ КНБ | 2.2x", callback_data="game:rps")
    kb.button(text="‹ Назад", callback_data="back:close")
    kb.adjust(2, 2, 2, 1)
    return kb.as_markup()


def deposit_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🤖 CryptoBot", callback_data="deposit:cryptobot")
    kb.button(text="⭐️ Telegram", callback_data="deposit:stars")
    kb.button(text="💳 СБП", callback_data="deposit:sbp")
    kb.button(text="‹ Назад", callback_data="back:profile")
    kb.adjust(1, 2, 1)
    return kb.as_markup()


def cryptobot_invoice_kb(invoice_url: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="💳 Оплатить", url=invoice_url))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="back_to_deposit"))
    return kb.as_markup()


def stars_packages_kb(stars_to_usd: float) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    packages = [50, 100, 500, 1000]
    for stars in packages:
        usd = stars * stars_to_usd
        kb.button(
            text=f"⭐ {stars} = {usd:.2f}$",
            callback_data=f"deposit:stars:pkg:{stars}",
        )
    kb.adjust(2, 2)
    kb.row(InlineKeyboardButton(text="✍️ Своя сумма", callback_data="deposit:stars:custom"))
    kb.row(InlineKeyboardButton(text="← Назад", callback_data="back_to_deposit"))
    return kb.as_markup()


def referral_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📋 Скопировать ссылку", callback_data="ref:copy")
    kb.button(text="📊 Мои рефералы", callback_data="ref:list")
    kb.button(text="‹ Назад", callback_data="back:close")
    kb.adjust(1, 1, 1)
    return kb.as_markup()


def required_subscription_kb(channel_link: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="📢 Наш канал с ставками", url=channel_link))
    kb.row(InlineKeyboardButton(text="✅ Проверить подписку", callback_data="sub:check"))
    return kb.as_markup()


def back_to_games_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="‹ Назад", callback_data="back:games")]]
    )


def back_to_profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="‹ Назад", callback_data="back:profile")]]
    )


def back_to_referral_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="‹ Назад", callback_data="back:referral")]]
    )


def withdraw_method_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🤖 CryptoBot", callback_data="withdraw:method:cryptobot")
    kb.button(text="💳 СБП", callback_data="withdraw:method:sbp")
    kb.row(InlineKeyboardButton(text="‹ Назад", callback_data="back:profile"))
    kb.adjust(2, 1)
    return kb.as_markup()


def post_game_kb(game_code: str, channel_link: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if channel_link:
        kb.row(InlineKeyboardButton(text="Ваша ставка", url=channel_link))
    kb.button(text="🔄 Играть снова", callback_data=f"game:{game_code}")
    kb.button(text="🎮 Меню игр", callback_data="games:menu")
    kb.button(text="📲 Профиль", callback_data="profile:open")
    kb.adjust(2, 1)
    return kb.as_markup()


def stake_amounts_kb(balance: float) -> InlineKeyboardMarkup:
    half = round(balance / 2, 2)
    full = round(balance, 2)
    kb = InlineKeyboardBuilder()
    presets = [0.5, 1, 5, 25, 30, 50, 250, 500]
    for amount in presets:
        label = f"{str(amount).replace('.', ',')}$"
        kb.button(text=label, callback_data=f"bet:fixed:{amount}")
    kb.button(text="Половина баланса", callback_data=f"bet:half:{half}")
    kb.button(text="Весь баланс", callback_data=f"bet:full:{full}")
    kb.button(text="‹ Назад", callback_data="back:games")
    kb.adjust(4, 4, 2, 1)
    return kb.as_markup()


def admin_decision_kb(prefix: str, tx_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Подтвердить", callback_data=f"{prefix}:confirm:{tx_id}")
    kb.button(text="❌ Отклонить", callback_data=f"{prefix}:reject:{tx_id}")
    kb.adjust(2)
    return kb.as_markup()


def admin_panel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 Статистика", callback_data="admin:stats:all")
    kb.button(text="🧾 Список игроков", callback_data="admin:players:0")
    kb.button(text="🎟 Промокоды", callback_data="admin:promo:menu")
    kb.button(text="💳 Заявки на пополнение", callback_data="admin:pending:deposit")
    kb.button(text="📤 Заявки на вывод", callback_data="admin:pending:withdraw")
    kb.button(text="👤 Управление пользователем", callback_data="admin:user")
    kb.adjust(1, 1, 1, 1, 1, 1)
    return kb.as_markup()


def admin_user_manage_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🔨 Бан", callback_data="admin:user:ban")
    kb.button(text="✅ Разбан", callback_data="admin:user:unban")
    kb.button(text="💰 Изменить баланс", callback_data="admin:user:balance")
    kb.button(text="⬅️ Назад", callback_data="admin:home")
    kb.adjust(2, 1, 1)
    return kb.as_markup()


def admin_players_nav_kb(offset: int, has_next: bool, current_page: int, total_pages: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if offset > 0:
        prev_offset = max(0, offset - 20)
        kb.button(text="⬅️ Назад", callback_data=f"admin:players:{prev_offset}")
    if has_next:
        next_offset = offset + 20
        kb.button(text="➡️ Далее", callback_data=f"admin:players:{next_offset}")
    kb.button(text=f"📄 {current_page}/{total_pages}", callback_data="admin:players:noop")
    kb.button(text="🔎 Поиск игрока", callback_data="admin:players:search")
    kb.button(text="🏠 В админку", callback_data="admin:home")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def admin_timeframe_kb(active: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    labels = [
        ("day", "📅 День"),
        ("week", "🗓 Неделя"),
        ("month", "🗓 Месяц"),
        ("all", "♾ Всё время"),
    ]
    for value, label in labels:
        prefix = "✅ " if value == active else ""
        kb.button(text=f"{prefix}{label}", callback_data=f"admin:stats:{value}")
    kb.button(text="🏠 В админку", callback_data="admin:home")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def admin_promo_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Создать промокод", callback_data="admin:promo:create")
    kb.button(text="📋 Актуальные промокоды", callback_data="admin:promo:list")
    kb.button(text="🗑 Удалить промокод", callback_data="admin:promo:delete:list")
    kb.button(text="🏠 В админку", callback_data="admin:home")
    kb.adjust(1, 1, 1, 1)
    return kb.as_markup()


def admin_promo_delete_kb(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for promo_id, code in items:
        kb.button(text=f"❌ {code}", callback_data=f"admin:promo:delete:{promo_id}")
    kb.button(text="⬅️ Назад", callback_data="admin:promo:menu")
    kb.adjust(1)
    return kb.as_markup()


def dice_prediction_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="БОЛЬШЕ 3", callback_data="dice:gt3")
    kb.button(text="МЕНЬШЕ/РАВНО 3", callback_data="dice:le3")
    kb.adjust(2)
    return kb.as_markup()


def rps_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✊ Камень", callback_data="rps:rock")
    kb.button(text="✌️ Ножницы", callback_data="rps:scissors")
    kb.button(text="🖐 Бумага", callback_data="rps:paper")
    kb.adjust(3)
    return kb.as_markup()


def roulette_bet_type_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🔴 Красное", callback_data="roulette:red")
    kb.button(text="⚫ Чёрное", callback_data="roulette:black")
    kb.button(text="2️⃣ Чётное", callback_data="roulette:even")
    kb.button(text="1️⃣ Нечётное", callback_data="roulette:odd")
    kb.button(text="1-18", callback_data="roulette:low")
    kb.button(text="19-36", callback_data="roulette:high")
    kb.button(text="1-12", callback_data="roulette:dozen1")
    kb.button(text="13-24", callback_data="roulette:dozen2")
    kb.button(text="25-36", callback_data="roulette:dozen3")
    kb.button(text="🎯 Конкретное число", callback_data="roulette:number")
    kb.adjust(2, 2, 2, 2, 1, 1)
    return kb.as_markup()


def blackjack_actions_kb(can_double: bool = True) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Hit", callback_data="blackjack:hit")
    kb.button(text="Stand", callback_data="blackjack:stand")
    if can_double:
        kb.button(text="Double", callback_data="blackjack:double")
        kb.adjust(2, 1)
    else:
        kb.adjust(2)
    return kb.as_markup()


def crash_cashout_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="💰 Cashout", callback_data="crash:cashout")
    return kb.as_markup()
