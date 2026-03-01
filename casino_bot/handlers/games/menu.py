from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from casino_bot.utils.keyboards import games_menu_kb

router = Router()


@router.callback_query(F.data == "games:menu")
async def games_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Выберите игру:", reply_markup=games_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "back:games")
async def back_to_games(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Выберите игру:", reply_markup=games_menu_kb())
    await callback.answer()
