from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatMemberStatus
from aiogram.types import CallbackQuery, Message

from casino_bot.utils.keyboards import required_subscription_kb


async def is_user_subscribed(bot, channel_id: int, user_id: int) -> bool:
    if not channel_id:
        return True

    try:
        member = await bot.get_chat_member(channel_id, user_id)
    except Exception:
        return False

    status = member.status
    if status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.MEMBER}:
        return True

    if status == ChatMemberStatus.RESTRICTED:
        return bool(getattr(member, "is_member", False))

    return False


class SubscriptionCheckMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, (Message, CallbackQuery)):
            return await handler(event, data)

        settings = data.get("settings")
        bot = data.get("bot")
        if not settings or not bot:
            return await handler(event, data)

        from_user = event.from_user if hasattr(event, "from_user") else None
        if not from_user:
            return await handler(event, data)

        if from_user.id in settings.admin_ids:
            return await handler(event, data)

        channel_id = settings.subscription_channel_id
        if not channel_id:
            return await handler(event, data)

        if isinstance(event, CallbackQuery) and event.data == "sub:check":
            return await handler(event, data)

        if await is_user_subscribed(bot, channel_id, from_user.id):
            return await handler(event, data)

        text = (
            "<b>Для начала работы с ботом подпишитесь на наши каналы:</b>\n\n"
            "· Наш канал со ставками"
        )
        kb = required_subscription_kb(settings.subscription_channel_link)

        if isinstance(event, CallbackQuery):
            await event.answer("Требуется подписка на канал", show_alert=True)
            if event.message:
                await event.message.answer(text, reply_markup=kb)
            return None

        await event.answer(text, reply_markup=kb)
        return None
