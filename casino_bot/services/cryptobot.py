from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Any

from aiohttp import web
from aiocryptopay import AioCryptoPay, Networks
from aiocryptopay.const import PaidButtons

from casino_bot.database.queries import add_transaction, get_user, update_balance, update_transaction_status

logger = logging.getLogger(__name__)


def _normalize_cryptobot_token(token: str) -> str:
    cleaned = (token or "").strip()
    if cleaned.count(":") >= 2:
        parts = [item for item in cleaned.split(":") if item]
        if len(parts) >= 2:
            return f"{parts[-2]}:{parts[-1]}"
    return cleaned


def verify_signature(token: str, body: bytes, signature: str) -> bool:
    secret = hashlib.sha256(token.encode()).digest()
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def get_crypto_client(token: str) -> AioCryptoPay | None:
    token = _normalize_cryptobot_token(token)
    if not token:
        return None
    return AioCryptoPay(token=token, network=Networks.MAIN_NET)


async def create_cryptobot_invoice(
    crypto: AioCryptoPay,
    user_id: int,
    amount: float,
    bot_username: str,
):
    return await crypto.create_invoice(
        asset="USDT",
        amount=amount,
        description=f"Пополнение баланса #{user_id}",
        expires_in=3600,
        paid_btn_name=PaidButtons.CALLBACK,
        paid_btn_url=f"https://t.me/{bot_username}",
    )


def _extract_user_id(description: str) -> int | None:
    if not description or "#" not in description:
        return None
    raw = description.split("#")[-1].strip()
    if not raw.isdigit():
        return None
    return int(raw)


def _extract_paid_usd_amount(invoice: Any) -> float:
    swapped_usd_amount = getattr(invoice, "swapped_usd_amount", None)
    if swapped_usd_amount not in (None, ""):
        try:
            return round(float(swapped_usd_amount), 2)
        except (TypeError, ValueError):
            pass

    paid_amount = getattr(invoice, "paid_amount", None)
    paid_usd_rate = getattr(invoice, "paid_usd_rate", None)
    if paid_amount not in (None, "") and paid_usd_rate not in (None, ""):
        try:
            return round(float(paid_amount) * float(paid_usd_rate), 2)
        except (TypeError, ValueError):
            pass

    amount = getattr(invoice, "amount", 0)
    try:
        return round(float(amount), 2)
    except (TypeError, ValueError):
        return 0.0


async def register_pay_handler(crypto: AioCryptoPay, db, bot, settings) -> None:
    @crypto.pay_handler()
    async def invoice_paid(update, app) -> None:
        invoice = update.payload
        if getattr(invoice, "status", "") != "paid":
            return

        user_id = _extract_user_id(getattr(invoice, "description", ""))
        if not user_id:
            logger.warning("CryptoBot paid webhook without valid user_id in description")
            return

        amount = _extract_paid_usd_amount(invoice)
        if amount <= 0:
            logger.warning("CryptoBot paid webhook with non-positive amount")
            return

        invoice_id = int(getattr(invoice, "invoice_id", 0) or 0)
        comment = f"Invoice #{invoice_id}" if invoice_id else "Invoice"

        cursor = await db.execute(
            """
            SELECT id FROM transactions
            WHERE user_id = ? AND type = 'deposit' AND method = 'cryptobot'
              AND status = 'confirmed' AND comment = ?
            LIMIT 1
            """,
            (user_id, comment),
        )
        already_confirmed = await cursor.fetchone()
        if already_confirmed:
            return

        new_balance = await update_balance(db, user_id, amount)
        cursor = await db.execute(
            """
            SELECT id FROM transactions
            WHERE user_id = ? AND type = 'deposit' AND method = 'cryptobot'
              AND status = 'pending' AND comment = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id, comment),
        )
        pending_tx = await cursor.fetchone()
        if pending_tx:
            await update_transaction_status(db, int(pending_tx["id"]), "confirmed", "webhook_paid")
        else:
            await add_transaction(
                db=db,
                user_id=user_id,
                tx_type="deposit",
                amount=amount,
                method="cryptobot",
                status="confirmed",
                comment=comment,
            )

        await bot.send_message(
            user_id,
            (
                "✅ <b>Баланс пополнен!</b>\n\n"
                f"💰 <b>Зачислено</b>: +{amount:.2f}$\n"
                f"👛 <b>Баланс</b>: {new_balance:.2f}$"
            ),
        )

        if settings.admin_chat_id:
            user = await get_user(db, user_id)
            username = f"@{user['username']}" if user and user["username"] else "—"
            try:
                await bot.send_message(
                    settings.admin_chat_id,
                    (
                        "✅ <b>CryptoBot депозит оплачен</b>\n\n"
                        f"User ID: <code>{user_id}</code>\n"
                        f"Username: {username}\n"
                        f"Сумма: {amount:.2f}$\n"
                        f"Инвойс: <code>{invoice_id}</code>"
                    ),
                )
            except Exception as exc:
                logger.exception("Failed to send CryptoBot admin notification: %s", exc)


async def cryptobot_webhook(request: web.Request) -> web.Response:
    crypto: AioCryptoPay = request.app["crypto"]
    token: str = request.app["cryptobot_token"]

    body = await request.read()
    signature = request.headers.get("Crypto-Pay-Api-Signature", "")
    if not verify_signature(token, body, signature):
        return web.Response(status=401, text="invalid signature")

    request._read_bytes = body
    response = await crypto.get_updates(request)
    return response or web.Response(text="Status OK!")
