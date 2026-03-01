from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from casino_bot.database.queries import add_transaction, get_user, update_balance
from casino_bot.utils.keyboards import admin_decision_kb, back_to_profile_kb, withdraw_method_kb
from casino_bot.utils.states import WithdrawFSM

router = Router()
logger = logging.getLogger(__name__)


@router.callback_query(F.data == "withdraw:start")
async def withdraw_start(callback: CallbackQuery, state: FSMContext, settings) -> None:
    await state.set_state(WithdrawFSM.waiting_amount)
    await callback.message.edit_text(
        f"📤 Введите сумму вывода (минимум {settings.min_withdrawal:.2f}$):",
        reply_markup=back_to_profile_kb(),
    )
    await callback.answer()


@router.message(WithdrawFSM.waiting_amount)
async def withdraw_amount(message: Message, state: FSMContext, db, settings) -> None:
    try:
        amount = round(float(message.text.replace(",", ".")), 2)
    except (ValueError, AttributeError):
        await message.answer("Введите корректную сумму")
        return

    if amount < settings.min_withdrawal:
        await message.answer(f"Минимальная сумма вывода: {settings.min_withdrawal:.2f}$")
        return

    user = await get_user(db, message.from_user.id)
    if not user or float(user["balance"]) < amount:
        await message.answer("Недостаточно средств")
        return

    await state.update_data(amount=amount)
    await state.set_state(WithdrawFSM.waiting_method)
    await message.answer("⬇️ Выберите метод вывода:", reply_markup=withdraw_method_kb())


@router.callback_query(WithdrawFSM.waiting_method, F.data.startswith("withdraw:method:"))
async def withdraw_choose_method(callback: CallbackQuery, state: FSMContext) -> None:
    method = callback.data.split(":")[-1]
    if method not in {"cryptobot", "sbp"}:
        await callback.answer("Некорректный метод", show_alert=True)
        return

    await state.update_data(method=method)
    await state.set_state(WithdrawFSM.waiting_details)

    if method == "cryptobot":
        prompt = "Введите реквизиты для вывода в CryptoBot (username или чек):"
    else:
        prompt = "Введите реквизиты для вывода через СБП (номер телефона/карты и банк):"

    await callback.message.edit_text(prompt, reply_markup=back_to_profile_kb())
    await callback.answer()


@router.message(WithdrawFSM.waiting_details)
async def withdraw_details(message: Message, state: FSMContext, db, settings, bot) -> None:
    data = await state.get_data()
    amount = float(data["amount"])
    method = data.get("method", "manual")
    details = (message.text or "").strip()

    await update_balance(db, message.from_user.id, -amount)
    tx_id = await add_transaction(
        db=db,
        user_id=message.from_user.id,
        tx_type="withdraw",
        amount=amount,
        method=method,
        status="pending",
        comment=details,
    )

    admin_text = (
        "📤 <b>Новая заявка на вывод (pending)</b>\n\n"
        f"TX ID: <code>{tx_id}</code>\n"
        f"User ID: <code>{message.from_user.id}</code>\n"
        f"Метод: {method}\n"
        f"Сумма: {amount:.2f}$\n"
        f"Реквизиты: {details}"
    )
    if settings.withdraw_chat_id:
        try:
            await bot.send_message(
                settings.withdraw_chat_id,
                admin_text,
                reply_markup=admin_decision_kb("admin_withdraw", tx_id),
            )
        except TelegramAPIError as exc:
            logger.exception("Failed to send withdraw notification to admin chat: %s", exc)
            await message.answer(
                "Заявка на вывод создана ✅ Но уведомление не отправилось. Проверьте WITHDRAW_CHAT_ID в .env"
            )
            await state.clear()
            return

    await message.answer("Заявка на вывод принята. Ожидайте подтверждения администратора ✅")
    await state.clear()
