from __future__ import annotations

import aiosqlite
from aiogram import Bot

from casino_bot.database.queries import add_referral_earning, add_transaction, get_user, update_balance


async def apply_referral_bonus(
    db: aiosqlite.Connection,
    bot: Bot,
    winner_id: int,
    winner_username: str | None,
    win_amount: float,
    bonus_percent: float,
) -> None:
    winner = await get_user(db, winner_id)
    if not winner:
        return

    referrer_id = winner["referrer_id"]
    if not referrer_id:
        return

    bonus = round((win_amount * bonus_percent) / 100, 2)
    if bonus <= 0:
        return

    await update_balance(db, int(referrer_id), bonus)
    await add_referral_earning(db, int(referrer_id), winner_id, bonus)
    await add_transaction(
        db=db,
        user_id=int(referrer_id),
        tx_type="referral_bonus",
        amount=bonus,
        method="system",
        status="confirmed",
        comment=f"bonus_from:{winner_id}",
    )

    winner_name = f"@{winner_username}" if winner_username else f"ID {winner_id}"
    await bot.send_message(
        chat_id=int(referrer_id),
        text=f"🎉 Ваш реферал {winner_name} выиграл {win_amount:.2f}$! Ваш бонус: +{bonus:.2f}$",
    )
