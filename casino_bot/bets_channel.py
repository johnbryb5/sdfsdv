from __future__ import annotations

import asyncio
from html import escape
from pathlib import Path

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.types import FSInputFile


def _display_nickname(user_row) -> str:
    first_name = user_row["first_name"]
    if first_name:
        return str(first_name)
    return "Игрок"


def _result_image_path(outcome: str) -> Path | None:
    base = Path(__file__).resolve().parent.parent
    if outcome == "win":
        path = base / "pic" / "win.png"
        return path if path.exists() else None
    if outcome == "push":
        path = base / "pic" / "nonono.png"
        return path if path.exists() else None
    if outcome == "loss":
        path = base / "pic" / "loss.png"
        return path if path.exists() else None
    return None


async def publish_bet(
    bot: Bot,
    channel_id: int,
    user_row,
    game_name: str,
    bet_amount: float,
    outcome: str,
    payout: float,
    multiplier: float,
    details: dict | None = None,
    player_sticker_id: str = "",
    bot_sticker_id: str = "",
) -> str | None:
    if not channel_id:
        return None

    icon = "🎲"
    if details and details.get("emoji"):
        icon = details["emoji"]

    display_multiplier = details.get("display_multiplier") if details else None
    if display_multiplier is None:
        display_multiplier = multiplier if multiplier > 0 else 1.0
    display_multiplier = float(display_multiplier)

    bet_link = None
    try:
        me = await bot.get_me()
        bet_link = f"https://t.me/{me.username}?start=user_{user_row['id']}"
    except Exception:
        bet_link = f"user_{user_row['id']}"

    msg1 = await bot.send_message(
        channel_id,
        (
            f"{icon}  <a href='{bet_link}'>{escape(_display_nickname(user_row))}</a> ставит {bet_amount:.2f}$ на \"{escape(game_name.lower())}\"\n\n"
            f"📈 Коэффициент: ×{display_multiplier:.2f}\n"
            f"💰 Ожидаемый выигрыш: {bet_amount * display_multiplier:.2f}$"
        ),
    )

    await asyncio.sleep(0.15)
    source_chat_id = details.get("source_chat_id") if details else None
    player_emoji_message_id = details.get("player_emoji_message_id") if details else None
    bot_emoji_message_id = details.get("bot_emoji_message_id") if details else None

    if source_chat_id and player_emoji_message_id and bot_emoji_message_id:
        try:
            await bot.forward_message(
                chat_id=channel_id,
                from_chat_id=source_chat_id,
                message_id=player_emoji_message_id,
            )
        except Exception:
            await bot.send_message(channel_id, icon, reply_to_message_id=msg1.message_id)
    else:
        await bot.send_message(channel_id, icon, reply_to_message_id=msg1.message_id)
    await asyncio.sleep(0.15)
    if source_chat_id and player_emoji_message_id and bot_emoji_message_id:
        try:
            await bot.forward_message(
                chat_id=channel_id,
                from_chat_id=source_chat_id,
                message_id=bot_emoji_message_id,
            )
        except Exception:
            await bot.send_message(channel_id, icon, reply_to_message_id=msg1.message_id)
    else:
        await bot.send_message(channel_id, icon, reply_to_message_id=msg1.message_id)
    await asyncio.sleep(0.15)

    player_value = details.get("player") if details else None
    bot_value = details.get("bot") if details else None
    roll_line = ""
    if details and details.get("player_move_text") and details.get("bot_move_text"):
        roll_line = f"\n✊ Игрок: {details['player_move_text']}\n✋ Бот: {details['bot_move_text']}"
    elif player_value is not None and bot_value is not None:
        roll_line = f"\n{icon} Игрок: {player_value}\n{icon} Бот: {bot_value}"
    elif details and details.get("value") is not None:
        roll_line = f"\n🎲 Результат: {details['value']}"

    if outcome == "win":
        text = (
            "🔥 <b>Победа!</b>\n\n"
            f"{roll_line.strip() if roll_line else ''}\n\n"
            f"💰 <b>Выигрыш</b>: {payout:.2f}$"
        )
    elif outcome == "push":
        text = (
            "🤝 <b>Ничья!</b>\n\n"
            f"{roll_line.strip() if roll_line else ''}\n\n"
            f"💰 <b>Возврат</b>: {bet_amount:.2f}$"
        )
    else:
        quote = "«Только тот, кто пробует, может выигрывать.»"
        text = (
            "🧨 <b>Проигрыш. Попробуйте снова!</b>\n\n"
            f"{roll_line.strip() if roll_line else ''}\n\n"
            f"<i>{quote}</i>"
        )
    image_path = _result_image_path(outcome)
    cta_markup = None
    try:
        me = await bot.get_me()
        cta_markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🚀 Сделать ставку", url=f"https://t.me/{me.username}?start")]
            ]
        )
    except Exception:
        cta_markup = None

    if image_path:
        result_msg = await bot.send_photo(
            channel_id,
            photo=FSInputFile(str(image_path)),
            caption=text,
            reply_markup=cta_markup,
        )
    else:
        result_msg = await bot.send_message(channel_id, text, reply_markup=cta_markup)

    try:
        chat = await bot.get_chat(channel_id)
        if getattr(chat, "username", None):
            return f"https://t.me/{chat.username}/{result_msg.message_id}"
        raw = str(channel_id)
        if raw.startswith("-100"):
            return f"https://t.me/c/{raw[4:]}/{result_msg.message_id}"
    except Exception:
        pass
    return None
