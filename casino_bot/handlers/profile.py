from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from casino_bot.database.queries import get_user, set_show_username
from casino_bot.utils.currency import format_balance_with_rub
from casino_bot.utils.keyboards import back_to_profile_kb, profile_kb
from casino_bot.utils.messages import profile_text

router = Router()


FAVORITE_GAME_NAMES = {
    "dice": "Кубик",
    "bowling": "Боулинг",
    "darts": "Дартс",
    "basketball": "Баскетбол",
    "football": "Футбол",
    "rps": "КНБ",
    "mines": "Мины",
    "roulette": "Рулетка",
    "blackjack": "Блэкджек",
    "crash": "Краш",
}


async def build_profile_text(user, settings) -> str:
    balance_text = await format_balance_with_rub(
        float(user["balance"]),
        settings.currency_api_url,
        settings.currency_update_interval,
    )
    return profile_text(
        username=user["username"],
        first_name=user["first_name"],
        user_id=int(user["id"]),
        balance_text=balance_text,
        total_wagered=float(user["total_wagered"]),
        winrate=float(user["winrate"]),
        created_at=str(user["created_at"]),
        show_username=int(user["show_username"]) == 1,
    )


async def build_public_player_stats_text(db, player_id: int) -> str | None:
    user = await get_user(db, player_id)
    if not user:
        return None

    cursor = await db.execute(
        """
        SELECT game, COUNT(*) AS cnt
        FROM bets
        WHERE user_id = ?
        GROUP BY game
        ORDER BY cnt DESC, game ASC
        LIMIT 1
        """,
        (player_id,),
    )
    favorite_row = await cursor.fetchone()

    cursor = await db.execute(
        """
        SELECT COALESCE(MAX(payout), 0) AS max_win
        FROM bets
        WHERE user_id = ? AND outcome = 'win'
        """,
        (player_id,),
    )
    max_win_row = await cursor.fetchone()

    first_name = user["first_name"]
    display_name = first_name or "Игрок"
    games_played = int(user["games_played"])
    total_wagered = float(user["total_wagered"])
    favorite_game_code = favorite_row["game"] if favorite_row else None
    favorite_game = FAVORITE_GAME_NAMES.get(favorite_game_code, "Нет данных") if favorite_game_code else "Нет данных"
    max_win = float(max_win_row["max_win"]) if max_win_row else 0.0
    winrate = float(user["winrate"])

    return (
        f"👤 Пользователь {escape(display_name)}\n\n"
        f"🎮 Всего игр: {games_played} шт.\n"
        f"📊 Оборот ставок: {total_wagered:.2f}$\n"
        f"🎲 Любимая игра: {escape(favorite_game)}\n\n"
        f"💰 Максимальный вин: {max_win:.2f}$\n"
        f"🎯 Винрейт: {winrate:.1f}%"
    )


@router.callback_query(F.data == "profile:open")
async def profile_open(callback: CallbackQuery, db, settings) -> None:
    user = await get_user(db, callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    text = await build_profile_text(user, settings)

    await callback.message.edit_text(text, reply_markup=profile_kb(int(user["show_username"]) == 1))
    await callback.answer()


@router.callback_query(F.data == "profile:toggle_nick")
async def toggle_nick(callback: CallbackQuery, db) -> None:
    user = await get_user(db, callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    new_show = 0 if int(user["show_username"]) == 1 else 1
    await set_show_username(db, callback.from_user.id, new_show)
    await callback.answer("Статус никнейма обновлён")


@router.callback_query(F.data == "profile:history")
async def profile_history(callback: CallbackQuery, db) -> None:
    cursor = await db.execute(
        """
        SELECT game, bet_amount, outcome, payout, created_at
        FROM bets
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 10
        """,
        (callback.from_user.id,),
    )
    rows = await cursor.fetchall()
    if not rows:
        await callback.message.edit_text("📋 История ставок пока пуста", reply_markup=back_to_profile_kb())
        await callback.answer()
        return

    lines = ["📋 <b>История ставок</b>", ""]
    for row in rows:
        lines.append(
            f"• {row['game']} | {float(row['bet_amount']):.2f}$ | {row['outcome']} | {float(row['payout']):.2f}$"
        )
    await callback.message.edit_text("\n".join(lines), reply_markup=back_to_profile_kb())
    await callback.answer()


@router.callback_query(F.data == "back:profile")
async def back_to_profile(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await state.clear()
    user = await get_user(db, callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    text = await build_profile_text(user, settings)
    await callback.message.edit_text(text, reply_markup=profile_kb(int(user["show_username"]) == 1))
    await callback.answer()
