from __future__ import annotations

import asyncio
import logging

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from casino_bot.config import get_settings
from casino_bot.database.db import create_tables, get_connection
from casino_bot.handlers import admin, deposit, leaderboard, profile, referral, start, withdraw
from casino_bot.handlers.games import dice_games, menu, mines, rps
from casino_bot.middlewares.ban_check import BanCheckMiddleware
from casino_bot.middlewares.db_middleware import DBMiddleware
from casino_bot.middlewares.subscription_check import SubscriptionCheckMiddleware
from casino_bot.services.cryptobot import cryptobot_webhook, get_crypto_client, register_pay_handler


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    settings = get_settings()
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    db = await get_connection(str(settings.db_path))
    await create_tables(db)

    dp.update.middleware(DBMiddleware(db))
    dp.message.middleware(BanCheckMiddleware())
    dp.callback_query.middleware(BanCheckMiddleware())
    dp.message.middleware(SubscriptionCheckMiddleware())
    dp.callback_query.middleware(SubscriptionCheckMiddleware())

    dp.workflow_data.update(settings=settings)

    dp.include_router(start.router)
    dp.include_router(profile.router)
    dp.include_router(deposit.router)
    dp.include_router(withdraw.router)
    dp.include_router(referral.router)
    dp.include_router(leaderboard.router)
    dp.include_router(admin.router)

    dp.include_router(menu.router)
    dp.include_router(dice_games.router)
    dp.include_router(rps.router)
    dp.include_router(mines.router)

    webhook_runner: web.AppRunner | None = None
    crypto = get_crypto_client(settings.cryptobot_token)
    if crypto:
        await register_pay_handler(crypto, db, bot, settings)
        aiohttp_app = web.Application()
        aiohttp_app["crypto"] = crypto
        aiohttp_app["cryptobot_token"] = settings.cryptobot_token
        aiohttp_app.router.add_post("/cryptobot/webhook", cryptobot_webhook)
        webhook_runner = web.AppRunner(aiohttp_app)
        await webhook_runner.setup()
        webhook_site = web.TCPSite(webhook_runner, "0.0.0.0", 8080)
        await webhook_site.start()
        logger.info("CryptoBot webhook listening at /cryptobot/webhook on port 8080")
        if settings.cryptobot_webhook_url:
            logger.info("Configured CRYPTOBOT_WEBHOOK_URL: %s", settings.cryptobot_webhook_url)

    me = await bot.get_me()
    logger.info("Bot authorized as @%s (id=%s)", me.username, me.id)

    try:
        await dp.start_polling(bot)
    finally:
        if webhook_runner:
            await webhook_runner.cleanup()
        if crypto:
            await crypto.close()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
