from __future__ import annotations

import time

import aiohttp

_rate: float = 0.0
_updated: float = 0.0


async def get_usd_rub_rate(api_url: str, ttl_seconds: int) -> float | None:
    global _rate, _updated

    if _rate > 0 and time.time() - _updated <= ttl_seconds:
        return _rate

    try:
        async with aiohttp.ClientSession() as session:
            resp = await session.get(api_url, timeout=10)
            data = await resp.json()
            _rate = float(data["rates"]["RUB"])
            _updated = time.time()
            return _rate
    except Exception:
        return _rate if _rate > 0 else None


async def format_balance_with_rub(balance_usd: float, api_url: str, ttl_seconds: int) -> str:
    rate = await get_usd_rub_rate(api_url, ttl_seconds)
    if rate is None:
        return f"{balance_usd:.2f}$"
    rub = balance_usd * rate
    return f"{balance_usd:.2f}$ (≈ {rub:,.0f} ₽)".replace(",", " ")
