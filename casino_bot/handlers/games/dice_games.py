from __future__ import annotations

import asyncio

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from casino_bot.constants import DICE_SLEEP
from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import post_game_kb, stake_amounts_kb
from casino_bot.utils.messages import accepted_bet_text, duel_result_text, game_final_screen, random_loss_quote
from casino_bot.utils.states import InstantDiceFSM

router = Router()

INSTANT_GAMES = {
    "dice": {"emoji": "🎲", "mult": 1.9, "name": "Куб", "name_lower": "куб"},
    "bowling": {"emoji": "🎳", "mult": 1.85, "name": "Боулинг", "name_lower": "боулинг"},
    "darts": {"emoji": "🎯", "mult": 1.85, "name": "Дартс", "name_lower": "дартс"},
    "basketball": {"emoji": "🏀", "mult": 1.85, "name": "Баскетбол", "name_lower": "баскетбол"},
    "football": {"emoji": "⚽", "mult": 1.85, "name": "Футбол", "name_lower": "футбол"},
}


def _enough(balance: float, amount: float) -> bool:
    return round(balance, 2) + 1e-9 >= round(amount, 2)


def _bet_prompt(game: dict, min_bet: float) -> str:
    return (
        f"{game['emoji']} <b><u>{game['name']}</u></b>\n\n"
        "· Режим игры: Дуэль\n"
        f"· Коэффициент: ×{game['mult']:.2f}\n"
        f"· Минимальная ставка: {min_bet:.2f}$\n\n"
        "💵 <b>Введите сумму ставки или выберите из предложенных:</b>"
    )


async def _start_game(callback: CallbackQuery, state: FSMContext, db, settings, game_code: str) -> None:
    await state.set_state(InstantDiceFSM.waiting_bet)
    await state.update_data(game=game_code)
    user = await get_user(db, callback.from_user.id)
    balance = float(user["balance"]) if user else 0.0
    await callback.message.edit_text(
        _bet_prompt(INSTANT_GAMES[game_code], settings.min_bet),
        reply_markup=stake_amounts_kb(balance),
    )
    await callback.answer()


@router.callback_query(F.data == "game:dice")
async def dice_start(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await _start_game(callback, state, db, settings, "dice")


@router.callback_query(F.data == "game:bowling")
async def bowling_start(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await _start_game(callback, state, db, settings, "bowling")


@router.callback_query(F.data == "game:darts")
async def darts_start(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await _start_game(callback, state, db, settings, "darts")


@router.callback_query(F.data == "game:basketball")
async def basketball_start(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await _start_game(callback, state, db, settings, "basketball")


@router.callback_query(F.data == "game:football")
async def football_start(callback: CallbackQuery, state: FSMContext, db, settings) -> None:
    await _start_game(callback, state, db, settings, "football")


async def _run_duel(bet: float, state: FSMContext, user_id: int, chat_id: int, message_obj, db, settings, bot) -> None:
    data = await state.get_data()
    game = data["game"]
    conf = INSTANT_GAMES[game]

    bet = round(bet, 2)

    if bet < settings.min_bet:
        await message_obj.answer(f"Минимальная ставка: {settings.min_bet:.2f}$")
        return

    user = await get_user(db, user_id)
    if not user:
        await message_obj.answer("Пользователь не найден")
        return

    current_balance = round(float(user["balance"]), 2)
    if not _enough(current_balance, bet):
        await message_obj.answer(
            f"Недостаточно средств. Баланс: {current_balance:.2f}$",
            reply_markup=stake_amounts_kb(current_balance),
        )
        return

    await update_balance(db, user_id, -bet)

    await bot.send_message(
        chat_id,
        accepted_bet_text(
            emoji=conf["emoji"],
            game_name=conf["name"],
            bet_amount=bet,
            multiplier=conf["mult"],
        ),
    )

    delay = DICE_SLEEP.get(conf["emoji"], 3)

    player_msg = await bot.send_dice(chat_id=chat_id, emoji=conf["emoji"])
    player_value = player_msg.dice.value
    await asyncio.sleep(delay)

    bot_msg = await bot.send_dice(chat_id=chat_id, emoji=conf["emoji"])
    bot_value = bot_msg.dice.value
    await asyncio.sleep(delay)

    if player_value > bot_value:
        outcome = "win"
        multiplier = conf["mult"]
    elif player_value == bot_value:
        outcome = "push"
        multiplier = 1.0
    else:
        outcome = "loss"
        multiplier = 0.0

    payout, balance, channel_link = await settle_game(
        db=db,
        bot=bot,
        settings=settings,
        user_id=user_id,
        game_code=game,
        bet_amount=bet,
        outcome=outcome,
        multiplier=multiplier,
        details={
            "player": player_value,
            "bot": bot_value,
            "emoji": conf["emoji"],
            "display_multiplier": conf["mult"],
            "source_chat_id": chat_id,
            "player_emoji_message_id": player_msg.message_id,
            "bot_emoji_message_id": bot_msg.message_id,
        },
    )

    marker = "🧨" if outcome == "loss" else "🎉"
    await bot.send_message(chat_id, marker)
    await bot.send_message(
        chat_id,
        duel_result_text(
            outcome=outcome,
            emoji=conf["emoji"],
            player_value=player_value,
            bot_value=bot_value,
            payout=payout,
            bet=bet,
            loss_quote=random_loss_quote(),
        ),
    )
    await bot.send_message(
        chat_id,
        game_final_screen(
            outcome=outcome,
            bet=bet,
            multiplier=multiplier if outcome == "win" else 1.0,
            payout=payout,
            balance=balance,
        ),
        reply_markup=post_game_kb(game, channel_link=channel_link),
    )
    await state.clear()


@router.callback_query(InstantDiceFSM.waiting_bet, F.data.startswith("bet:"))
async def instant_game_roll_from_button(callback: CallbackQuery, state: FSMContext, db, settings, bot) -> None:
    try:
        _, mode, value_raw = callback.data.split(":")
        bet = round(float(value_raw), 2)
    except (ValueError, AttributeError):
        await callback.answer("Некорректная сумма", show_alert=True)
        return
    await callback.answer("Ставка принята" if bet >= settings.min_bet else "Проверьте сумму")
    await _run_duel(bet, state, callback.from_user.id, callback.message.chat.id, callback, db, settings, bot)


@router.message(InstantDiceFSM.waiting_bet)
async def instant_game_roll(message: Message, state: FSMContext, db, settings, bot) -> None:
    try:
        bet = round(float((message.text or "").replace(",", ".")), 2)
    except (ValueError, AttributeError):
        await message.answer("Введите корректную ставку")
        return
    await _run_duel(bet, state, message.from_user.id, message.chat.id, message, db, settings, bot)
