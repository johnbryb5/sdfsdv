from __future__ import annotations

import random

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.types import Message

from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import back_to_games_kb, roulette_bet_type_kb
from casino_bot.utils.states import RouletteFSM

router = Router()

RED_NUMBERS = {
    1,
    3,
    5,
    7,
    9,
    12,
    14,
    16,
    18,
    19,
    21,
    23,
    25,
    27,
    30,
    32,
    34,
    36,
}


@router.callback_query(F.data == "game:roulette")
async def roulette_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(RouletteFSM.waiting_bet_type)
    await callback.message.edit_text(
        "🎡 Рулетка: выберите тип ставки",
        reply_markup=roulette_bet_type_kb(),
    )
    await callback.answer()


@router.callback_query(RouletteFSM.waiting_bet_type, F.data.startswith("roulette:"))
async def roulette_bet_type(callback: CallbackQuery, state: FSMContext) -> None:
    bet_type = callback.data.split(":", maxsplit=1)[1]
    await state.update_data(bet_type=bet_type)

    if bet_type == "number":
        await state.set_state(RouletteFSM.waiting_number)
        await callback.message.edit_text("Введите число от 0 до 36:", reply_markup=back_to_games_kb())
    else:
        await state.set_state(RouletteFSM.waiting_amount)
        await callback.message.edit_text("Введите сумму ставки в USDT:", reply_markup=back_to_games_kb())

    await callback.answer()


@router.message(RouletteFSM.waiting_number)
async def roulette_number(message: Message, state: FSMContext) -> None:
    if not (message.text or "").isdigit():
        await message.answer("Введите целое число от 0 до 36")
        return

    number = int(message.text)
    if number < 0 or number > 36:
        await message.answer("Число должно быть в диапазоне 0-36")
        return

    await state.update_data(number=number)
    await state.set_state(RouletteFSM.waiting_amount)
    await message.answer("Введите сумму ставки в USDT:", reply_markup=back_to_games_kb())


def _roulette_color(value: int) -> str:
    if value == 0:
        return "green"
    return "red" if value in RED_NUMBERS else "black"


def _resolve_roulette(bet_type: str, result: int, selected_number: int | None) -> tuple[bool, float, str]:
    if bet_type == "red":
        return _roulette_color(result) == "red", 2.0, "Красное"
    if bet_type == "black":
        return _roulette_color(result) == "black", 2.0, "Чёрное"
    if bet_type == "even":
        return result != 0 and result % 2 == 0, 2.0, "Чётное"
    if bet_type == "odd":
        return result % 2 == 1, 2.0, "Нечётное"
    if bet_type == "low":
        return 1 <= result <= 18, 2.0, "1-18"
    if bet_type == "high":
        return 19 <= result <= 36, 2.0, "19-36"
    if bet_type == "dozen1":
        return 1 <= result <= 12, 3.0, "1-12"
    if bet_type == "dozen2":
        return 13 <= result <= 24, 3.0, "13-24"
    if bet_type == "dozen3":
        return 25 <= result <= 36, 3.0, "25-36"
    if bet_type == "number":
        return result == selected_number, 36.0, f"Число {selected_number}"
    return False, 0.0, bet_type


@router.message(RouletteFSM.waiting_amount)
async def roulette_amount(message: Message, state: FSMContext, db, settings, bot) -> None:
    try:
        amount = round(float((message.text or "").replace(",", ".")), 2)
    except ValueError:
        await message.answer("Введите корректную сумму")
        return

    if amount < settings.min_bet:
        await message.answer(f"Минимальная ставка: {settings.min_bet:.2f}$")
        return

    user = await get_user(db, message.from_user.id)
    if not user or float(user["balance"]) < amount:
        await message.answer("Недостаточно средств")
        return

    data = await state.get_data()
    bet_type = data["bet_type"]
    selected_number = data.get("number")

    await update_balance(db, message.from_user.id, -amount)

    result = random.randint(0, 36)
    is_win, win_mult, label = _resolve_roulette(bet_type, result, selected_number)
    outcome = "win" if is_win else "loss"
    multiplier = win_mult if is_win else 0.0

    payout, _ = await settle_game(
        db=db,
        bot=bot,
        settings=settings,
        user_id=message.from_user.id,
        game_code="roulette",
        bet_amount=amount,
        outcome=outcome,
        multiplier=multiplier,
        details={"result": result, "bet_type": bet_type, "selected_number": selected_number},
    )

    color_emoji = "🟢" if result == 0 else "🔴" if result in RED_NUMBERS else "⚫"
    if is_win:
        text = f"🎡 Выпало: {color_emoji} {result} | Ставка: {label} {amount:.2f}$ → ✅ +{payout:.2f}$"
    else:
        text = f"🎡 Выпало: {color_emoji} {result} | Ставка: {label} {amount:.2f}$ → ❌ -{amount:.2f}$"

    await message.answer(text)
    await state.clear()
