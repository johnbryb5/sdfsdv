from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass
class Settings:
    bot_token: str
    admin_ids: set[int]
    admin_chat_id: int
    withdraw_chat_id: int
    bets_channel_id: int
    ton_wallet: str
    usdt_trc20_wallet: str
    cryptobot_token: str
    cryptobot_webhook_url: str
    payment_gateway_url: str
    payment_secret: str
    player_sticker_id: str
    bot_sticker_id: str
    min_bet: float
    min_deposit_usdt: float
    stars_to_usd: float
    min_withdrawal: float
    referral_bonus_percent: float
    currency_api_url: str
    currency_update_interval: int
    subscription_channel_id: int
    subscription_channel_link: str
    db_path: Path



def _parse_admin_ids(raw: str) -> set[int]:
    values = [item.strip() for item in raw.split(",") if item.strip()]
    result: set[int] = set()
    for item in values:
        try:
            result.add(int(item))
        except (TypeError, ValueError):
            continue
    return result


def _parse_int(raw: str | None, default: int = 0) -> int:
    try:
        if raw is None:
            return default
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return default


def _parse_float(raw: str | None, default: float = 0.0) -> float:
    try:
        if raw is None:
            return default
        return float(str(raw).strip().replace(",", "."))
    except (TypeError, ValueError):
        return default



def get_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is required")

    subscription_channel_id = _parse_int(
        os.getenv("SUBSCRIPTION_CHANNEL_ID", os.getenv("BETS_CHANNEL_ID", "0")),
        0,
    )
    subscription_channel_link = os.getenv(
        "SUBSCRIPTION_CHANNEL_LINK",
        "https://t.me/+mRokw-XT6fYyM2Fi",
    ).strip()
    if subscription_channel_id == 0:
        raise RuntimeError("SUBSCRIPTION_CHANNEL_ID is required")
    if not subscription_channel_link:
        raise RuntimeError("SUBSCRIPTION_CHANNEL_LINK is required")

    return Settings(
        bot_token=token,
        admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS", "")),
        admin_chat_id=_parse_int(os.getenv("ADMIN_CHAT_ID", "0"), 0),
        withdraw_chat_id=_parse_int(os.getenv("WITHDRAW_CHAT_ID", os.getenv("ADMIN_CHAT_ID", "0")), 0),
        bets_channel_id=_parse_int(os.getenv("BETS_CHANNEL_ID", "0"), 0),
        ton_wallet=os.getenv("TON_WALLET", ""),
        usdt_trc20_wallet=os.getenv("USDT_TRC20_WALLET", ""),
        cryptobot_token=os.getenv("CRYPTOBOT_TOKEN", ""),
        cryptobot_webhook_url=os.getenv("CRYPTOBOT_WEBHOOK_URL", "").strip(),
        payment_gateway_url=os.getenv("PAYMENT_GATEWAY_URL", ""),
        payment_secret=os.getenv("PAYMENT_SECRET", ""),
        player_sticker_id=os.getenv("PLAYER_STICKER_ID", ""),
        bot_sticker_id=os.getenv("BOT_STICKER_ID", ""),
        min_bet=_parse_float(os.getenv("MIN_BET", "0.5"), 0.5),
        min_deposit_usdt=_parse_float(os.getenv("MIN_DEPOSIT_USDT", "1.0"), 1.0),
        stars_to_usd=_parse_float(os.getenv("STARS_TO_USD", "0.013"), 0.013),
        min_withdrawal=_parse_float(os.getenv("MIN_WITHDRAWAL", "5.0"), 5.0),
        referral_bonus_percent=_parse_float(os.getenv("REFERRAL_BONUS_PERCENT", "10"), 10.0),
        currency_api_url=os.getenv("CURRENCY_API_URL", "https://open.er-api.com/v6/latest/USD"),
        currency_update_interval=_parse_int(os.getenv("CURRENCY_UPDATE_INTERVAL", "600"), 600),
        subscription_channel_id=subscription_channel_id,
        subscription_channel_link=subscription_channel_link,
        db_path=BASE_DIR / "casino.sqlite3",
    )
