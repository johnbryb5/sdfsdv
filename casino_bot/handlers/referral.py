from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from casino_bot.database.queries import get_referrals
from casino_bot.utils.keyboards import back_to_referral_kb, referral_kb

router = Router()


async def build_referral_text(db, bot, settings, user_id: int) -> str:
    me = await bot.get_me()
    refs = await get_referrals(db, user_id)
    ref_link = f"https://t.me/{me.username}?start=ref_{user_id}"
    total_earned = sum(float(row["total_earned"]) for row in refs)
    first_level_percent = settings.referral_bonus_percent
    second_level_percent = 5.0
    return (
        "👥 <b>Реферальная система</b>\n\n"
        "🔗 <b>Ваша ссылка:</b>\n"
        f"{ref_link}\n\n"
        "📊 <b>Статистика:</b>\n"
        f"┣ Рефералов: {len(refs)}\n"
        f"┗ Заработано всего: {total_earned:.2f}$\n\n"
        f"💰 Вы получаете {first_level_percent:.2f}% с выигрышей ваших рефералов и {second_level_percent:.2f}% с выигрышей рефералов второго уровня.\n\n"
        "🚀 Приглашайте своих друзей и получайте пассивный доход!"
    )


@router.callback_query(F.data == "ref:menu")
async def referral_menu(callback: CallbackQuery, db, bot, settings) -> None:
    text = await build_referral_text(db, bot, settings, callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=referral_kb())
    await callback.answer()


@router.callback_query(F.data == "ref:list")
async def referral_list(callback: CallbackQuery, db) -> None:
    refs = await get_referrals(db, callback.from_user.id)
    if not refs:
        await callback.message.edit_text("📊 У вас пока нет рефералов", reply_markup=back_to_referral_kb())
        await callback.answer()
        return

    lines = ["📊 <b>Мои рефералы</b>", ""]
    for row in refs[:30]:
        nickname = row["first_name"] or "Игрок"
        lines.append(f"• {nickname} — {float(row['total_earned']):.2f}$")
    await callback.message.edit_text("\n".join(lines), reply_markup=back_to_referral_kb())
    await callback.answer()


@router.callback_query(F.data == "ref:copy")
async def referral_copy(callback: CallbackQuery, db, bot) -> None:
    me = await bot.get_me()
    ref_link = f"t.me/{me.username}?start=ref_{callback.from_user.id}"
    await callback.answer("Ссылка отправлена")
    await callback.message.answer(f"📋 Ваша ссылка:\n{ref_link}")


@router.callback_query(F.data == "back:referral")
async def back_to_referral(callback: CallbackQuery, state: FSMContext, db, bot, settings) -> None:
    await state.clear()
    text = await build_referral_text(db, bot, settings, callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=referral_kb())
    await callback.answer()
