from __future__ import annotations

import aiosqlite

from casino_bot.bets_channel import publish_bet
from casino_bot.database.queries import add_bet, add_transaction, get_user, update_balance
from casino_bot.utils.referral_bonus import apply_referral_bonus


GAME_NAMES = {
    "dice": "Кубик",
    "bowling": "Боулинг",
    "darts": "Дартс",
    "basketball": "Баскетбол",
    "football": "Футбол",
    "rps": "КНБ",
    "roulette": "Рулетка",
    "blackjack": "Блэкджек",
    "crash": "Краш",
    "mines": "Мины",
}


async def settle_game(
    db: aiosqlite.Connection,
    bot,
    settings,
    user_id: int,
    game_code: str,
    bet_amount: float,
    outcome: str,
    multiplier: float,
    details: dict,
) -> tuple[float, float, str | None]:
    payout = round(bet_amount * multiplier, 2) if outcome == "win" else round(bet_amount, 2) if outcome == "push" else 0.0
    if payout > 0:
        await update_balance(db, user_id, payout)

    await add_bet(
        db=db,
        user_id=user_id,
        game=game_code,
        bet_amount=bet_amount,
        outcome=outcome,
        payout=payout,
        multiplier=multiplier,
        details=details,
    )

    tx_type = "game_win" if outcome == "win" else "game_loss"
    await add_transaction(
        db=db,
        user_id=user_id,
        tx_type=tx_type,
        amount=payout if outcome == "win" else bet_amount,
        method="game",
        status="confirmed",
        comment=f"{game_code}:{outcome}",
    )

    user = await get_user(db, user_id)
    channel_link = None
    if user:
        channel_link = await publish_bet(
            bot=bot,
            channel_id=settings.bets_channel_id,
            user_row=user,
            game_name=GAME_NAMES.get(game_code, game_code),
            bet_amount=bet_amount,
            outcome=outcome,
            payout=payout,
            multiplier=multiplier,
            details=details,
            player_sticker_id=settings.player_sticker_id,
            bot_sticker_id=settings.bot_sticker_id,
        )

        if outcome == "win":
            await apply_referral_bonus(
                db=db,
                bot=bot,
                winner_id=user_id,
                winner_username=user["username"],
                win_amount=payout,
                bonus_percent=settings.referral_bonus_percent,
            )

    return payout, float(user["balance"]) if user else 0.0, channel_link
