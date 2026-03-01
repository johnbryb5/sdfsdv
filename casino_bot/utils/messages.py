from __future__ import annotations

import random


WELCOME_TEXT = (
    "🎰 <u>Добро пожаловать!</u>\n\n"
    "Ты только что вошёл в мир азарта, удачи и быстрых выигрышей. "
    "Испытай удачу в классических играх, делай ставки от минимальных до максимальных сумм "
    "и забирай выигрыш без каких-либо комиссий! Здесь всё зависит только от тебя! 🔥\n\n"
    "Удачи, игрок 🍀\n\n"
    "<a href=\"https://t.me/+mRokw-XT6fYyM2Fi\">Канал со ставками</a>"
)


LOSS_QUOTES = [
    "«Только тот, кто пробует, может выигрывать.»",
    "«Удача любит смелых — попробуй ещё раз.»",
    "«Каждый проигрыш — шаг к победе.»",
    "«Не сдавайся — следующий бросок твой.»",
    "«Великие победы рождаются после поражений.»",
    "«Риск — это плата за шанс выиграть.»",
    "«Сегодня не твой день, но завтра всё изменится.»",
    "«Фортуна переменчива — она уже возвращается.»",
    "«Одна игра ничего не решает — решает следующая.»",
    "«Проигрыш — это опыт. Опыт — это сила.»",
]


def random_loss_quote() -> str:
    return random.choice(LOSS_QUOTES)


def accepted_bet_text(
    emoji: str,
    game_name: str,
    bet_amount: float,
    multiplier: float,
) -> str:
    expected = round(bet_amount * multiplier, 2)
    return (
        f"{emoji} <b>{game_name}</b>\n\n"
        f"💵 <b>Ставка</b>: {bet_amount:.2f}$\n"
        f"📈 <b>Коэффициент</b>: ×{multiplier:.2f}\n"
        f"💰 <b>Ожидаемый выигрыш</b>: {expected:.2f}$"
    )


def duel_result_text(
    outcome: str,
    emoji: str,
    player_value,
    bot_value,
    payout: float,
    bet: float,
    loss_quote: str | None = None,
) -> str:
    if outcome == "win":
        return (
            "🔥 <b>Победа!</b>\n\n"
            f"{emoji} <b>Игрок</b>: {player_value}\n"
            f"{emoji} <b>Бот</b>: {bot_value}\n\n"
            f"💰 <b>Выигрыш</b>: {payout:.2f}$"
        )
    if outcome == "push":
        return (
            "🤝 <b>Ничья!</b>\n\n"
            f"{emoji} <b>Игрок</b>: {player_value}\n"
            f"{emoji} <b>Бот</b>: {bot_value}\n\n"
            f"💰 <b>Возврат</b>: {bet:.2f}$"
        )
    quote = loss_quote or random_loss_quote()
    return (
        "🧨 <b>Проигрыш. Попробуйте снова!</b>\n\n"
        f"{emoji} <b>Игрок</b>: {player_value}\n"
        f"{emoji} <b>Бот</b>: {bot_value}\n\n"
        f"<i>{quote}</i>"
    )


def game_final_screen(outcome: str, bet: float, multiplier: float, payout: float, balance: float) -> str:
    if outcome == "win":
        return (
            "✅ <b>Игра завершена</b>\n\n"
            "🏆 <b>Результат</b>: Победа\n"
            f"💰 <b>Ставка</b>: {bet:.2f}$\n"
            f"📈 <b>Множитель</b>: ×{multiplier:.2f}\n"
            f"💵 <b>Выигрыш</b>: {payout:.2f}$\n\n"
            f"👛 <b>Баланс</b>: {balance:.2f}$"
        )
    if outcome == "push":
        return (
            "🤝 <b>Игра завершена</b>\n\n"
            "⚖️ <b>Результат</b>: Ничья\n"
            f"🔄 <b>Возврат</b>: {payout:.2f}$\n\n"
            f"👛 <b>Баланс</b>: {balance:.2f}$"
        )
    return (
        "❌ <b>Игра завершена</b>\n\n"
        "💀 <b>Результат</b>: Проигрыш\n"
        f"💸 <b>Потеряно</b>: {bet:.2f}$\n\n"
        f"👛 <b>Баланс</b>: {balance:.2f}$"
    )


def main_menu_text(username: str | None, balance_text: str) -> str:
    user_line = f"@{username}" if username else "Без username"
    return (
        "🎰 <b>CASINO BOT</b>\n\n"
        f"👤 {user_line}  |  💰 {balance_text}"
    )


def profile_text(
    username: str | None,
    first_name: str | None,
    user_id: int,
    balance_text: str,
    total_wagered: float,
    winrate: float,
    created_at: str,
    show_username: bool,
) -> str:
    username_line = f"@{username}" if username else "—"
    display_name = first_name or username_line
    nick_status = "👁 Виден" if show_username else "🙈 Скрыт"

    return (
        "📱 <b>Ваш профиль</b>\n\n"
        f"┌ Имя: {display_name}\n"
        f"├ Юзернейм: {username_line}\n"
        f"└ ID: <code>{user_id}</code>\n\n"
        f"💰 Баланс: {balance_text}\n\n"
        "📊 <b>Статистика:</b>\n"
        f"├ Оборот ставок: {total_wagered:.2f}$\n"
        f"├ Винрейт: {winrate:.1f}%\n"
        f"└ Регистрация: {created_at[:10]}\n\n"
        f"🟢 Статус никнейма: {nick_status}"
    )
