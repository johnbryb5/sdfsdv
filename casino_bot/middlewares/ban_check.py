from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from casino_bot.database.queries import get_user


class BanCheckMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        db = data.get("db")
        if not db:
            return await handler(event, data)

        from_user = event.from_user if hasattr(event, "from_user") else None
        if not from_user:
            return await handler(event, data)

        user = await get_user(db, from_user.id)
        if user and int(user["is_banned"]) == 1:
            text = "⛔ Ваш аккаунт заблокирован администрацией."
            if isinstance(event, CallbackQuery):
                await event.answer(text, show_alert=True)
            else:
                await event.answer(text)
            return None

        return await handler(event, data)
