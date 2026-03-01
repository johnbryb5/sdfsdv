from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from casino_bot.database.queries import get_top_players, get_user_rank

router = Router()


@router.callback_query(F.data == "leaderboard:open")
async def leaderboard_handler(callback: CallbackQuery, db) -> None:
    rows = await get_top_players(db, limit=10)
    rank, turnover = await get_user_rank(db, callback.from_user.id)

    lines = ["🏆 <b>Таблица лидеров</b>", ""]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}

    for index, row in enumerate(rows, start=1):
        icon = medals.get(index, f"{index}.")
        nickname = row["first_name"] if int(row["show_username"]) == 1 and row["first_name"] else "Аноним"
        lines.append(f"{icon} {nickname:<18} {float(row['total_wagered']):.2f}$")

    lines.append("")
    lines.append(f"📍 Ваше место: #{rank}  |  Оборот: {turnover:.2f}$")

    await callback.message.edit_text("\n".join(lines))
    await callback.answer()
