from __future__ import annotations

import random

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import post_game_kb, rps_kb, stake_amounts_kb
from casino_bot.utils.messages import accepted_bet_text, game_final_screen, random_loss_quote
from casino_bot.utils.states import RPSFSM

router = Router()


def _enough(balance: float, amount: float) -> bool:
    return round(balance, 2) + 1e-9 >= round(amount, 2)

MOVES = {
    "rock": "✊",
    "scissors": "✌️",
    "paper": "🖐",
}

MOVE_LABELS = {
    "rock": "Камень",
    "scissors": "Ножницы",
    "paper": "Бумага",
}

WIN_PAIRS = {("rock", "scissors"), ("scissors", "paper"), ("paper", "rock")}


@router.callback_query(F.data == "game:rps")
async def rps_start(callback: CallbackQuery, state: FSMContext, db) -> None:
    user = await get_user(db, callback.from_user.id)
    balance = float(user["balance"]) if user else 0.0
    await state.set_state(RPSFSM.waiting_bet)
    await callback.message.edit_text(
        "✊ <b><u>КНБ</u></b>\n\n"
        "· Режим игры: Дуэль\n"
        "· Коэффициент: ×2.20\n\n"
        "💵 <b>Введите сумму ставки или выберите из предложенных:</b>",
        reply_markup=stake_amounts_kb(balance),
    )
    await callback.answer()


@router.callback_query(RPSFSM.waiting_bet, F.data.startswith("bet:"))
async def rps_bet_from_button(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    try:
        _, _, value_raw = callback.data.split(":")
        bet = round(float(value_raw), 2)
    except (ValueError, AttributeError):
        await callback.answer("Некорректная сумма", show_alert=True)
        return

    bet = round(bet, 2)

    if bet < settings.min_bet:
        await callback.answer(f"Минимальная ставка: {settings.min_bet:.2f}$", show_alert=True)
        return

    user = await get_user(db, callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    current_balance = round(float(user["balance"]), 2)
    if not _enough(current_balance, bet):
        await callback.message.edit_text(
            "✊ <b><u>КНБ</u></b>\n\n"
            "· Режим игры: Дуэль\n"
            "· Коэффициент: ×2.20\n\n"
            f"Недостаточно средств. Баланс: {current_balance:.2f}$\n"
            "💵 <b>Выберите другую сумму:</b>",
            reply_markup=stake_amounts_kb(current_balance),
        )
        await callback.answer("Недостаточно средств", show_alert=True)
        return

    await update_balance(db, callback.from_user.id, -bet)
    await state.update_data(bet=bet)
    await state.set_state(RPSFSM.waiting_move)
    await callback.message.edit_text("Выберите ход:", reply_markup=rps_kb())
    await callback.answer()


@router.message(RPSFSM.waiting_bet)
async def rps_bet(message: Message, state: FSMContext, db, settings) -> None:
    try:
        bet = round(float(message.text.replace(",", ".")), 2)
    except (ValueError, AttributeError):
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
    await state.update_data(bet=bet)
    await state.set_state(RPSFSM.waiting_move)
    await message.answer("Выберите ход:", reply_markup=rps_kb())


@router.callback_query(RPSFSM.waiting_move, F.data.startswith("rps:"))
async def rps_move(callback: CallbackQuery, state: FSMContext, db, settings, bot) -> None:
    player_move = callback.data.split(":", maxsplit=1)[1]
    bot_move = random.choice(list(MOVES.keys()))

    data = await state.get_data()
    bet = float(data["bet"])

    await callback.message.answer(
        accepted_bet_text(
            emoji="✊",
            game_name="КНБ",
            bet_amount=bet,
            multiplier=2.2,
        )
    )

    if player_move == bot_move:
        outcome = "push"
        multiplier = 1.0
    elif (player_move, bot_move) in WIN_PAIRS:
        outcome = "win"
        multiplier = 2.2
    else:
        outcome = "loss"
        multiplier = 0.0

    payout, balance, channel_link = await settle_game(
        db=db,
        bot=bot,
        settings=settings,
        user_id=callback.from_user.id,
        game_code="rps",
        bet_amount=bet,
        outcome=outcome,
        multiplier=multiplier,
        details={
            "player": player_move,
            "bot": bot_move,
            "emoji": "✊",
            "display_multiplier": 2.2,
            "player_move_text": "Камень" if player_move == "rock" else "Ножницы" if player_move == "scissors" else "Бумага",
            "bot_move_text": "Камень" if bot_move == "rock" else "Ножницы" if bot_move == "scissors" else "Бумага",
        },
    )

    marker = "🧨" if outcome == "loss" else "🎉"
    await callback.message.answer(marker)
    if outcome == "win":
        text = (
            "🔥 <b>Победа!</b>\n\n"
            f"✋ <b>Игрок</b>: {MOVE_LABELS[player_move]}\n"
            f"✌️ <b>Бот</b>: {MOVE_LABELS[bot_move]}\n\n"
            f"💰 <b>Выигрыш</b>: {payout:.2f}$"
        )
    elif outcome == "push":
        text = (
            "🤝 <b>Ничья!</b>\n\n"
            f"✋ <b>Игрок</b>: {MOVE_LABELS[player_move]}\n"
            f"✌️ <b>Бот</b>: {MOVE_LABELS[bot_move]}\n\n"
            f"💰 <b>Возврат ставки</b>: {bet:.2f}$"
        )
    else:
        text = (
            "🧨 <b>Проигрыш. Попробуй снова!</b>\n\n"
            f"✋ <b>Игрок</b>: {MOVE_LABELS[player_move]}\n"
            f"✌️ <b>Бот</b>: {MOVE_LABELS[bot_move]}\n\n"
            f"<i>{random_loss_quote()}</i>"
        )

    await callback.message.answer(text)
    await callback.message.answer(
        game_final_screen(
            outcome=outcome,
            bet=bet,
            multiplier=multiplier if outcome == "win" else 1.0,
            payout=payout,
            balance=balance,
        ),
        reply_markup=post_game_kb("rps", channel_link=channel_link),
    )
    await callback.answer()
    await state.clear()
