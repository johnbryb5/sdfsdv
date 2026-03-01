from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from casino_bot.database.queries import create_user, get_user, redeem_promo, update_user_telegram_data
from casino_bot.middlewares.subscription_check import is_user_subscribed
from casino_bot.utils.keyboards import main_reply_keyboard, required_subscription_kb
from casino_bot.utils.messages import WELCOME_TEXT

router = Router()
logger = logging.getLogger(__name__)


def _is_admin(user_id: int, settings) -> bool:
    return user_id in settings.admin_ids


@router.message(Command("chatid"))
async def chat_id_handler(message: Message) -> None:
    await message.answer(
        (
            "🆔 Данные чата\n"
            f"chat_id: <code>{message.chat.id}</code>\n"
            f"your_user_id: <code>{message.from_user.id}</code>"
        )
    )


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext, db, settings, bot) -> None:
    await state.clear()

    existing = await get_user(db, message.from_user.id)
    referrer_id = None
    target_player_id = None
    promo_code = None
    args = (message.text or "").split(maxsplit=1)
    if len(args) > 1:
        payload = args[1]
        if payload.startswith("ref_"):
            raw_ref = payload.replace("ref_", "")
            if raw_ref.isdigit():
                referrer_id = int(raw_ref)
        elif payload.startswith("user_"):
            raw_user = payload.replace("user_", "")
            if raw_user.isdigit():
                target_player_id = int(raw_user)
        elif payload.startswith("promo_"):
            promo_code = payload.replace("promo_", "", 1).strip().upper()

    await create_user(
        db=db,
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        referrer_id=referrer_id,
    )
    await update_user_telegram_data(
        db,
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
    )

    user = await get_user(db, message.from_user.id)
    _ = user

    if target_player_id:
        from casino_bot.handlers.profile import build_public_player_stats_text

        stats_text = await build_public_player_stats_text(db, target_player_id)
        if stats_text:
            await message.answer(
                stats_text,
                reply_markup=main_reply_keyboard(is_admin=_is_admin(message.from_user.id, settings)),
            )
            return

    if promo_code:
        success, info, bonus_amount, new_balance = await redeem_promo(db, message.from_user.id, promo_code)
        if success:
            await message.answer(
                (
                    "🎉 <b>Промокод активирован по ссылке!</b>\n\n"
                    f"Начислено: <b>+{bonus_amount:.2f}$</b>\n"
                    f"Текущий баланс: <b>{new_balance:.2f}$</b>"
                )
            )
        else:
            await message.answer(info)

    if existing is None and settings.admin_chat_id:
        username = f"@{message.from_user.username}" if message.from_user.username else "—"
        try:
            await bot.send_message(
                settings.admin_chat_id,
                (
                    "🆕 <b>Новый пользователь</b>\n"
                    f"Имя: {message.from_user.first_name or '—'}\n"
                    f"Username: {username}\n"
                    f"ID: <code>{message.from_user.id}</code>\n"
                    f"Реферер: <code>{referrer_id or 0}</code>"
                ),
            )
        except TelegramAPIError as exc:
            logger.exception("Failed to send new user notification: %s", exc)

    await message.answer(
        WELCOME_TEXT,
        reply_markup=main_reply_keyboard(is_admin=_is_admin(message.from_user.id, settings)),
    )


@router.message(F.text == "🎮 ИГРАТЬ")
async def play_button(message: Message) -> None:
    from casino_bot.utils.keyboards import games_menu_kb

    await message.answer("Выберите игру:", reply_markup=games_menu_kb())


@router.message(F.text == "📲 Профиль")
async def profile_button(message: Message, db, settings) -> None:
    from casino_bot.handlers.profile import build_profile_text
    from casino_bot.utils.keyboards import profile_kb

    user = await get_user(db, message.from_user.id)
    if not user:
        await message.answer("Пользователь не найден")
        return

    text = await build_profile_text(user, settings)
    await message.answer(text, reply_markup=profile_kb(int(user["show_username"]) == 1))


@router.message(F.text == "👥 Реферальная система")
async def referral_button(message: Message, db, bot, settings) -> None:
    from casino_bot.handlers.referral import build_referral_text
    from casino_bot.utils.keyboards import referral_kb

    text = await build_referral_text(db, bot, settings, message.from_user.id)
    await message.answer(text, reply_markup=referral_kb())


@router.callback_query(F.data == "back:close")
async def close_back(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.delete()
    await callback.answer()


@router.callback_query(F.data == "menu:main")
async def menu_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        WELCOME_TEXT,
    )
    await callback.answer()


@router.callback_query(F.data == "sub:check")
async def subscription_check(callback: CallbackQuery, settings, bot) -> None:
    channel_id = settings.subscription_channel_id
    if not channel_id:
        await callback.message.answer(
            WELCOME_TEXT,
            reply_markup=main_reply_keyboard(is_admin=_is_admin(callback.from_user.id, settings)),
        )
        await callback.answer("Проверка не настроена")
        return

    subscribed = await is_user_subscribed(bot, channel_id, callback.from_user.id)
    if subscribed:
        await callback.message.answer(
            WELCOME_TEXT,
            reply_markup=main_reply_keyboard(is_admin=_is_admin(callback.from_user.id, settings)),
        )
        await callback.answer("Доступ открыт")
        return

    await callback.message.answer(
        "🔒 Вы ещё не подписаны на канал. Подпишитесь и нажмите «Проверить подписку».",
        reply_markup=required_subscription_kb(settings.subscription_channel_link),
    )
    await callback.answer("Подписка не найдена", show_alert=True)
