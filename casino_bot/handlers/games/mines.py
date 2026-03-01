from __future__ import annotations

import random
from math import comb

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton
from aiogram.types import InlineKeyboardMarkup
from aiogram.types import CallbackQuery
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import back_to_games_kb
from casino_bot.utils.messages import game_final_screen
from casino_bot.utils.states import MinesFSM

router = Router()


@router.callback_query(F.data == "game:mines")
async def mines_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(MinesFSM.waiting_bet)
    await callback.message.edit_text("💣 Мины: введите ставку (USDT):", reply_markup=back_to_games_kb())
    await callback.answer()


@router.message(MinesFSM.waiting_bet)
async def mines_bet(message: Message, state: FSMContext, db, settings) -> None:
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
    await state.update_data(bet=bet)
    await state.set_state(MinesFSM.waiting_mines_count)
    await message.answer("Выберите количество мин (1-24):", reply_markup=back_to_games_kb())


def _multiplier(mines_count: int, opened_safe: int) -> float:
    if opened_safe <= 0:
        return 1.0
    base = comb(25, opened_safe) / comb(25 - mines_count, opened_safe)
    return round(base * 0.95, 2)


def _mines_text(bet: float, mines_count: int, opened_safe: int) -> str:
    safe_total = 25 - mines_count
    mult = _multiplier(mines_count, opened_safe)
    return (
        f"💣 Мины: {mines_count} | Открыто: {opened_safe}/{safe_total} | Множитель: {mult:.2f}x\n"
        f"Ставка: {bet:.2f}$ | Забрать: {bet * mult:.2f}$"
    )


def _build_board_kb(
    opened: set[int],
    exploded: bool,
    mines: set[int],
    cashout_amount: float,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for index in range(25):
        if exploded and index in mines:
            text = "💥"
            callback = "mines:noop"
        elif index in opened:
            text = "💎"
            callback = "mines:noop"
        else:
            text = "❓"
            callback = f"mines:cell:{index}"
        kb.button(text=text, callback_data=callback)
    kb.adjust(5, 5, 5, 5, 5)

    if not exploded:
        kb.row(
            InlineKeyboardButton(
                text=f"💰 Забрать {cashout_amount:.2f}$",
                callback_data="mines:cashout",
            )
        )
    return kb.as_markup()


@router.message(MinesFSM.waiting_mines_count)
async def mines_count(message: Message, state: FSMContext) -> None:
    if not (message.text or "").isdigit():
        await message.answer("Введите число от 1 до 24")
        return

    mines_count = int(message.text)
    if mines_count < 1 or mines_count > 24:
        await message.answer("Количество мин должно быть от 1 до 24")
        return

    data = await state.get_data()
    bet = float(data["bet"])
    mines = set(random.sample(range(25), mines_count))
    opened: set[int] = set()

    await state.set_state(MinesFSM.playing)
    await state.update_data(
        mines_count=mines_count,
        mines=list(mines),
        opened=list(opened),
    )

    mult = _multiplier(mines_count, len(opened))
    await message.answer(
        _mines_text(bet, mines_count, len(opened)),
        reply_markup=_build_board_kb(opened, exploded=False, mines=mines, cashout_amount=bet * mult),
    )


@router.callback_query(MinesFSM.playing, F.data == "mines:cashout")
async def mines_cashout(callback: CallbackQuery, state: FSMContext, db, settings, bot) -> None:
    data = await state.get_data()
    bet = float(data["bet"])
    mines_count = int(data["mines_count"])
    opened = set(int(x) for x in data["opened"])

    mult = _multiplier(mines_count, len(opened))
    outcome = "push" if mult <= 1.0 else "win"
    settled_mult = 1.0 if outcome == "push" else mult

    payout, balance, _ = await settle_game(
        db=db,
        bot=bot,
        settings=settings,
        user_id=callback.from_user.id,
        game_code="mines",
        bet_amount=bet,
        outcome=outcome,
        multiplier=settled_mult,
        details={
            "mines_count": mines_count,
            "opened": sorted(opened),
            "cashout": True,
            "display_multiplier": settled_mult,
        },
    )

    outcome_text = (
        "🔥 <b>Победа!</b>\n\n"
        f"💣 <b>Открыто</b>: {len(opened)}\n"
        f"📈 <b>Множитель</b>: ×{settled_mult:.2f}\n\n"
        f"💰 <b>Выигрыш</b>: {payout:.2f}$"
    )
    await callback.message.edit_text(outcome_text)
    await callback.message.answer(
        game_final_screen(
            outcome=outcome,
            bet=bet,
            multiplier=settled_mult,
            payout=payout,
            balance=balance,
        )
    )
    await callback.answer("Выплата зафиксирована ✅")
    await state.clear()


@router.callback_query(MinesFSM.playing, F.data.startswith("mines:cell:"))
async def mines_open_cell(callback: CallbackQuery, state: FSMContext, db, settings, bot) -> None:
    data = await state.get_data()
    bet = float(data["bet"])
    mines_count = int(data["mines_count"])
    mines = set(int(x) for x in data["mines"])
    opened = set(int(x) for x in data["opened"])

    index = int(callback.data.split(":")[-1])
    if index in opened:
        await callback.answer("Клетка уже открыта", show_alert=True)
        return

    if index in mines:
        _, balance, _ = await settle_game(
            db=db,
            bot=bot,
            settings=settings,
            user_id=callback.from_user.id,
            game_code="mines",
            bet_amount=bet,
            outcome="loss",
            multiplier=0.0,
            details={
                "mines_count": mines_count,
                "opened": sorted(opened),
                "mine_hit": index,
                "display_multiplier": 1.0,
            },
        )
        await callback.message.edit_text(
            "🧨 <b>Проигрыш. Попробуйте снова!</b>\n\n"
            f"💣 <b>Клетка</b>: {index}\n\n"
            f"💸 <b>Потеряно</b>: {bet:.2f}$",
            reply_markup=_build_board_kb(opened, exploded=True, mines=mines, cashout_amount=0),
        )
        await callback.message.answer(
            game_final_screen(
                outcome="loss",
                bet=bet,
                multiplier=0.0,
                payout=0.0,
                balance=balance,
            )
        )
        await callback.answer()
        await state.clear()
        return

    opened.add(index)
    await state.update_data(opened=sorted(opened))

    safe_total = 25 - mines_count
    mult = _multiplier(mines_count, len(opened))

    if len(opened) >= safe_total:
        payout, balance, _ = await settle_game(
            db=db,
            bot=bot,
            settings=settings,
            user_id=callback.from_user.id,
            game_code="mines",
            bet_amount=bet,
            outcome="win",
            multiplier=mult,
            details={
                "mines_count": mines_count,
                "opened": sorted(opened),
                "all_safe": True,
                "display_multiplier": mult,
            },
        )
        await callback.message.edit_text(
            "🔥 <b>Победа!</b>\n\n"
            f"💎 <b>Все безопасные клетки открыты</b>\n"
            f"📈 <b>Множитель</b>: ×{mult:.2f}\n\n"
            f"💰 <b>Выигрыш</b>: {payout:.2f}$"
        )
        await callback.message.answer(
            game_final_screen(
                outcome="win",
                bet=bet,
                multiplier=mult,
                payout=payout,
                balance=balance,
            )
        )
        await callback.answer()
        await state.clear()
        return

    await callback.message.edit_text(
        _mines_text(bet, mines_count, len(opened)),
        reply_markup=_build_board_kb(opened, exploded=False, mines=mines, cashout_amount=bet * mult),
    )
    await callback.answer()


@router.callback_query(F.data == "mines:noop")
async def mines_noop(callback: CallbackQuery) -> None:
    await callback.answer()
