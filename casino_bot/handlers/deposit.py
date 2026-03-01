from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from casino_bot.database.queries import add_transaction, update_balance
from casino_bot.services.cryptobot import create_cryptobot_invoice, get_crypto_client
from casino_bot.utils.keyboards import (
    admin_decision_kb,
    back_to_profile_kb,
    cryptobot_invoice_kb,
    deposit_menu_kb,
    stars_packages_kb,
)
from casino_bot.utils.states import DepositFSM

router = Router()
logger = logging.getLogger(__name__)


async def _send_stars_invoice(callback_or_message, bot, settings, user_id: int, stars: int) -> None:
    usd = stars * settings.stars_to_usd
    payload = f"deposit_stars:{user_id}:{stars}"

    await bot.send_invoice(
        chat_id=user_id,
        title="Пополнение M Casino",
        description=f"Зачисление на баланс казино ({stars} Stars ≈ {usd:.2f}$)",
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="Пополнение", amount=stars)],
    )

    if isinstance(callback_or_message, CallbackQuery):
        await callback_or_message.answer("Инвойс отправлен")
    else:
        await callback_or_message.answer("Инвойс отправлен ✅")


@router.callback_query(F.data == "deposit:menu")
async def deposit_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text("💳 <b>Выберите метод пополнения:</b>", reply_markup=deposit_menu_kb())
    await callback.answer()


@router.callback_query(
    F.data.in_(
        {
            "deposit:menu",
            "deposit:cryptobot",
            "deposit:stars",
            "deposit:sbp",
        }
    )
)
async def deposit_method(callback: CallbackQuery, state: FSMContext, settings) -> None:
    method = callback.data.split(":", maxsplit=1)[1]
    if method == "menu":
        return

    if method == "sbp":
        await callback.answer("⚠️ Временно не работает", show_alert=True)
        return

    instructions = {
        "stars": (
            "⭐️ <b>Пополнение через Telegram Stars</b>\n\n"
            "Введите сумму пополнения в USDT (например: 10.5). "
            "После этого заявка уйдёт администратору на подтверждение."
        ),
        "cryptobot": "🤖 <b>Пополнение через CryptoBot</b>",
    }

    await state.set_state(DepositFSM.waiting_amount)
    await state.update_data(method=method)
    if method == "cryptobot":
        await callback.message.edit_text(
            "🤖 <b>Пополнение через CryptoBot</b>\n\nВведите сумму в USDT:",
            reply_markup=back_to_profile_kb(),
        )
        await callback.answer()
        return

    if method == "stars":
        await state.clear()
        await callback.message.edit_text(
            "⭐️ <b>Пополнение через Telegram Stars</b>\n\n"
            "Выберите пакет звёзд или введите свою сумму:",
            reply_markup=stars_packages_kb(settings.stars_to_usd),
        )
        await callback.answer()
        return

    if method not in {"stars", "cryptobot"}:
        await callback.message.edit_text("💳 <b>Выберите метод пополнения:</b>", reply_markup=deposit_menu_kb())
        await callback.answer()
        return

    await callback.message.edit_text(
        instructions.get(method, "Выберите метод"),
        reply_markup=back_to_profile_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("deposit:stars:pkg:"))
async def deposit_stars_package(callback: CallbackQuery, settings, bot) -> None:
    try:
        stars = int(callback.data.split(":")[-1])
    except (TypeError, ValueError, AttributeError):
        await callback.answer("Некорректный пакет", show_alert=True)
        return

    if stars <= 0:
        await callback.answer("Некорректный пакет", show_alert=True)
        return

    await _send_stars_invoice(callback, bot, settings, callback.from_user.id, stars)


@router.callback_query(F.data == "deposit:stars:custom")
async def deposit_stars_custom(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(DepositFSM.waiting_stars_amount)
    await callback.message.edit_text(
        "⭐️ <b>Пополнение через Telegram Stars</b>\n\n"
        "Введите количество звёзд (например: 250):",
        reply_markup=back_to_profile_kb(),
    )
    await callback.answer()


@router.message(DepositFSM.waiting_stars_amount)
async def deposit_stars_custom_amount(message: Message, state: FSMContext, settings, bot) -> None:
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit():
        await message.answer("Введите целое количество звёзд, например: 250")
        return

    stars = int(raw)
    if stars <= 0:
        await message.answer("Количество звёзд должно быть больше 0")
        return

    await _send_stars_invoice(message, bot, settings, message.from_user.id, stars)
    await state.clear()


@router.pre_checkout_query()
async def pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    payload = pre_checkout_query.invoice_payload or ""
    if payload.startswith("deposit_stars:"):
        await pre_checkout_query.answer(ok=True)
        return
    await pre_checkout_query.answer(ok=False, error_message="Неверный платёж")


@router.message(F.successful_payment)
async def stars_paid(message: Message, db, settings, bot) -> None:
    payment = message.successful_payment
    if not payment or payment.currency != "XTR":
        return

    payload = payment.invoice_payload or ""
    if not payload.startswith("deposit_stars:"):
        return

    try:
        _, user_id_raw, stars_raw = payload.split(":")
        user_id = int(user_id_raw)
        stars = int(stars_raw)
    except (ValueError, AttributeError):
        return

    if user_id != message.from_user.id or stars <= 0:
        return

    charge_comment = f"stars_charge:{payment.telegram_payment_charge_id}"
    cursor = await db.execute(
        """
        SELECT id FROM transactions
        WHERE method = 'stars' AND status = 'confirmed' AND comment = ?
        LIMIT 1
        """,
        (charge_comment,),
    )
    duplicate = await cursor.fetchone()
    if duplicate:
        return

    amount_usd = round(stars * settings.stars_to_usd, 2)
    new_balance = await update_balance(db, user_id, amount_usd)
    await add_transaction(
        db=db,
        user_id=user_id,
        tx_type="deposit",
        amount=amount_usd,
        method="stars",
        status="confirmed",
        comment=charge_comment,
    )

    await message.answer(
        (
            "✅ <b>Баланс пополнен!</b>\n\n"
            f"⭐️ <b>Звёзд</b>: {stars}\n"
            f"💰 <b>Зачислено</b>: +{amount_usd:.2f}$\n\n"
            f"👛 <b>Баланс</b>: {new_balance:.2f}$"
        )
    )

    if settings.admin_chat_id:
        try:
            await bot.send_message(
                settings.admin_chat_id,
                (
                    "✅ <b>Stars депозит оплачен</b>\n\n"
                    f"User ID: <code>{user_id}</code>\n"
                    f"Stars: {stars}\n"
                    f"Сумма: {amount_usd:.2f}$"
                ),
            )
        except Exception as exc:
            logger.exception("Failed to send Stars admin notification: %s", exc)


@router.message(DepositFSM.waiting_amount)
async def deposit_amount(message: Message, state: FSMContext, db, settings, bot) -> None:
    try:
        amount = round(float(message.text.replace(",", ".")), 2)
    except (ValueError, AttributeError):
        await message.answer("Введите корректную сумму, например 10.5")
        return

    if amount <= 0:
        await message.answer("Сумма должна быть больше 0")
        return

    data = await state.get_data()
    method = data.get("method", "manual")

    if method == "cryptobot":
        if amount < settings.min_deposit_usdt:
            await message.answer(f"Минимальная сумма пополнения: {settings.min_deposit_usdt:.2f} USDT")
            return

        crypto = get_crypto_client(settings.cryptobot_token)
        if not crypto:
            await message.answer("CryptoBot временно недоступен. Попробуйте позже.")
            await state.clear()
            return

        me = await bot.get_me()
        try:
            invoice = await create_cryptobot_invoice(
                crypto=crypto,
                user_id=message.from_user.id,
                amount=amount,
                bot_username=me.username,
            )
        except Exception as exc:
            logger.exception("Failed to create CryptoBot invoice: %s", exc)
            await message.answer("Не удалось создать счёт CryptoBot. Попробуйте позже.")
            await state.clear()
            await crypto.close()
            return
        finally:
            await crypto.close()

        invoice_id = int(invoice.invoice_id)
        await add_transaction(
            db=db,
            user_id=message.from_user.id,
            tx_type="deposit",
            amount=amount,
            method="cryptobot",
            status="pending",
            comment=f"Invoice #{invoice_id}",
        )

        await message.answer(
            (
                "✅ <b>Счёт создан</b>\n\n"
                f"💰 <b>Сумма</b>: {amount:.2f} USDT\n"
                f"🔢 <b>ID платежа</b>: {invoice_id}\n"
                "⏱ <b>Время на оплату</b>: 60 минут\n\n"
                "После оплаты деньги автоматически зачислятся\n"
                "на ваш баланс в течение нескольких секунд."
            ),
            reply_markup=cryptobot_invoice_kb(invoice.bot_invoice_url),
        )
        await state.clear()
        return

    tx_id = await add_transaction(
        db=db,
        user_id=message.from_user.id,
        tx_type="deposit",
        amount=amount,
        method=method,
        status="pending",
        comment="user_submitted",
    )

    admin_text = (
        "💳 <b>Новый депозит (pending)</b>\n\n"
        f"TX ID: <code>{tx_id}</code>\n"
        f"User ID: <code>{message.from_user.id}</code>\n"
        f"Метод: {method}\n"
        f"Сумма: {amount:.2f}$"
    )
    if settings.admin_chat_id:
        try:
            await bot.send_message(
                settings.admin_chat_id,
                admin_text,
                reply_markup=admin_decision_kb("admin_deposit", tx_id),
            )
        except TelegramAPIError as exc:
            logger.exception("Failed to send deposit notification to admin chat: %s", exc)
            await message.answer(
                "Заявка создана ✅ Но уведомление админу не отправилось. Проверьте ADMIN_CHAT_ID в .env"
            )
            await state.clear()
            return

    await message.answer("Заявка создана и отправлена администратору на проверку ✅")
    await state.clear()


@router.callback_query(F.data == "back_to_deposit")
async def back_to_deposit(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("💳 <b>Выберите метод пополнения:</b>", reply_markup=deposit_menu_kb())
    await callback.answer()
