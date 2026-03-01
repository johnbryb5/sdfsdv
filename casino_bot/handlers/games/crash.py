from __future__ import annotations

import asyncio
import random

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.types import Message

from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import back_to_games_kb, crash_cashout_kb
from casino_bot.utils.states import CrashFSM

router = Router()

ACTIVE_CRASH: dict[int, dict] = {}


def _next_multiplier(current: float) -> float:
    return round(current * random.uniform(1.08, 1.25), 2)


def _crash_point() -> float:
    r = random.random()
    return round(max(1.0, (1 / max(1e-6, (1 - r))) * 0.95), 2)


@router.callback_query(F.data == "game:crash")
async def crash_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CrashFSM.waiting_bet)
    await callback.message.edit_text("📈 Краш: введите ставку (USDT):", reply_markup=back_to_games_kb())
    await callback.answer()


@router.message(CrashFSM.waiting_bet)
async def crash_bet(message: Message, state: FSMContext, db, settings, bot) -> None:
    try:
        bet = round(float((message.text or "").replace(",", ".")), 2)
    except ValueError:
        await message.answer("Введите корректную ставку")
        return

    if bet < settings.min_bet:
        await message.answer(f"Минимальная ставка: {settings.min_bet:.2f}$")
        return

    user = await get_user(db, message.from_user.id)
    if not user or float(user["balance"]) < bet:
        await message.answer("Недостаточно средств")
        return

    await update_balance(db, message.from_user.id, -bet)

    point = _crash_point()
    current = 1.00
    status = await message.answer(
        f"📈 Множитель: {current:.2f}x\nСтавка: {bet:.2f}$ | Потенциал: {bet * current:.2f}$",
        reply_markup=crash_cashout_kb(),
    )

    ACTIVE_CRASH[message.from_user.id] = {
        "bet": bet,
        "point": point,
        "current": current,
        "cashed_out": False,
        "finished": False,
        "message_id": status.message_id,
        "chat_id": status.chat.id,
    }

    await state.clear()

    while True:
        await asyncio.sleep(1)
        game = ACTIVE_CRASH.get(message.from_user.id)
        if not game or game["finished"]:
            break

        if game["cashed_out"]:
            multiplier = float(game["current"])
            payout, _ = await settle_game(
                db=db,
                bot=bot,
                settings=settings,
                user_id=message.from_user.id,
                game_code="crash",
                bet_amount=bet,
                outcome="win",
                multiplier=multiplier,
                details={"crash_point": point, "cashout": multiplier},
            )
            game["finished"] = True
            await bot.edit_message_text(
                chat_id=game["chat_id"],
                message_id=game["message_id"],
                text=(
                    f"📈 Множитель: {multiplier:.2f}x\n"
                    f"Ставка: {bet:.2f}$\n"
                    f"💰 Cashout! Выплата: +{payout:.2f}$"
                ),
            )
            ACTIVE_CRASH.pop(message.from_user.id, None)
            break

        current = _next_multiplier(float(game["current"]))
        game["current"] = current

        if current >= point:
            await settle_game(
                db=db,
                bot=bot,
                settings=settings,
                user_id=message.from_user.id,
                game_code="crash",
                bet_amount=bet,
                outcome="loss",
                multiplier=0.0,
                details={"crash_point": point, "cashout": None},
            )
            game["finished"] = True
            await bot.edit_message_text(
                chat_id=game["chat_id"],
                message_id=game["message_id"],
                text=(
                    f"💥 CRASH на {point:.2f}x!\n"
                    f"Ставка: {bet:.2f}$\n"
                    f"Результат: -{bet:.2f}$"
                ),
            )
            ACTIVE_CRASH.pop(message.from_user.id, None)
            break

        await bot.edit_message_text(
            chat_id=game["chat_id"],
            message_id=game["message_id"],
            text=(
                f"📈 Множитель: {current:.2f}x\n"
                f"Ставка: {bet:.2f}$ | Потенциал: {bet * current:.2f}$"
            ),
            reply_markup=crash_cashout_kb(),
        )


@router.callback_query(F.data == "crash:cashout")
async def crash_cashout(callback: CallbackQuery) -> None:
    game = ACTIVE_CRASH.get(callback.from_user.id)
    if not game or game["finished"]:
        await callback.answer("Игра уже завершена", show_alert=True)
        return

    game["cashed_out"] = True
    await callback.answer("Cashout принят ✅")
