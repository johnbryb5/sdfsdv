from __future__ import annotations

import json
from typing import Any

import aiosqlite


def _safe_winrate(wins: int, games_played: int) -> float:
    if games_played <= 0:
        return 0.0
    return round((wins / games_played) * 100, 2)


async def get_user(db: aiosqlite.Connection, user_id: int) -> aiosqlite.Row | None:
    cursor = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    return await cursor.fetchone()


async def get_user_by_username(db: aiosqlite.Connection, username: str) -> aiosqlite.Row | None:
    cursor = await db.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.lstrip("@"),)
    )
    return await cursor.fetchone()


async def create_user(
    db: aiosqlite.Connection,
    user_id: int,
    username: str | None,
    first_name: str | None,
    referrer_id: int | None = None,
) -> None:
    await db.execute(
        """
        INSERT OR IGNORE INTO users (id, username, first_name, referrer_id)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, username, first_name, referrer_id),
    )
    if referrer_id and referrer_id != user_id:
        await db.execute(
            """
            INSERT OR IGNORE INTO referrals (referrer_id, referred_id)
            VALUES (?, ?)
            """,
            (referrer_id, user_id),
        )
    await db.commit()


async def update_user_telegram_data(
    db: aiosqlite.Connection, user_id: int, username: str | None, first_name: str | None
) -> None:
    await db.execute(
        "UPDATE users SET username = ?, first_name = ? WHERE id = ?",
        (username, first_name, user_id),
    )
    await db.commit()


async def update_balance(db: aiosqlite.Connection, user_id: int, delta: float) -> float:
    await db.execute("UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?", (delta, user_id))
    await db.commit()
    row = await get_user(db, user_id)
    return float(row["balance"]) if row else 0.0


async def set_show_username(db: aiosqlite.Connection, user_id: int, show: int) -> None:
    await db.execute("UPDATE users SET show_username = ? WHERE id = ?", (show, user_id))
    await db.commit()


async def set_ban_status(db: aiosqlite.Connection, user_id: int, banned: int) -> None:
    await db.execute("UPDATE users SET is_banned = ? WHERE id = ?", (banned, user_id))
    await db.commit()


async def add_transaction(
    db: aiosqlite.Connection,
    user_id: int,
    tx_type: str,
    amount: float,
    method: str,
    status: str,
    comment: str = "",
) -> int:
    cursor = await db.execute(
        """
        INSERT INTO transactions (user_id, type, amount, method, status, comment)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, tx_type, amount, method, status, comment),
    )
    await db.commit()
    return int(cursor.lastrowid)


async def update_transaction_status(
    db: aiosqlite.Connection, tx_id: int, status: str, comment: str = ""
) -> None:
    await db.execute(
        "UPDATE transactions SET status = ?, comment = ? WHERE id = ?",
        (status, comment, tx_id),
    )
    await db.commit()


async def get_transaction(db: aiosqlite.Connection, tx_id: int) -> aiosqlite.Row | None:
    cursor = await db.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    return await cursor.fetchone()


async def get_pending_transactions(db: aiosqlite.Connection, tx_type: str) -> list[aiosqlite.Row]:
    cursor = await db.execute(
        "SELECT * FROM transactions WHERE type = ? AND status = 'pending' ORDER BY id DESC", (tx_type,)
    )
    return await cursor.fetchall()


async def add_bet(
    db: aiosqlite.Connection,
    user_id: int,
    game: str,
    bet_amount: float,
    outcome: str,
    payout: float,
    multiplier: float,
    details: dict[str, Any],
) -> None:
    await db.execute(
        """
        INSERT INTO bets (user_id, game, bet_amount, outcome, payout, multiplier, details_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, game, bet_amount, outcome, payout, multiplier, json.dumps(details, ensure_ascii=False)),
    )

    delta_won = payout if outcome == "win" else 0.0
    delta_lost = bet_amount if outcome == "loss" else 0.0
    is_win = 1 if outcome == "win" else 0

    user = await get_user(db, user_id)
    wins = int(user["wins"]) + is_win if user else is_win
    games_played = int(user["games_played"]) + 1 if user else 1

    await db.execute(
        """
        UPDATE users
        SET total_wagered = ROUND(total_wagered + ?, 2),
            total_won = ROUND(total_won + ?, 2),
            total_lost = ROUND(total_lost + ?, 2),
            games_played = ?,
            wins = ?,
            winrate = ?
        WHERE id = ?
        """,
        (
            bet_amount,
            delta_won,
            delta_lost,
            games_played,
            wins,
            _safe_winrate(wins, games_played),
            user_id,
        ),
    )
    await db.commit()


async def get_top_players(db: aiosqlite.Connection, limit: int = 10) -> list[aiosqlite.Row]:
    cursor = await db.execute(
        "SELECT * FROM users ORDER BY total_wagered DESC, id ASC LIMIT ?", (limit,)
    )
    return await cursor.fetchall()


async def get_user_rank(db: aiosqlite.Connection, user_id: int) -> tuple[int, float]:
    cursor = await db.execute(
        """
        SELECT rank, total_wagered FROM (
            SELECT id, total_wagered,
            ROW_NUMBER() OVER (ORDER BY total_wagered DESC, id ASC) as rank
            FROM users
        ) ranked
        WHERE id = ?
        """,
        (user_id,),
    )
    row = await cursor.fetchone()
    if not row:
        return 0, 0.0
    return int(row["rank"]), float(row["total_wagered"])


async def get_referrals(db: aiosqlite.Connection, referrer_id: int) -> list[aiosqlite.Row]:
    cursor = await db.execute(
        """
        SELECT r.*, u.username, u.first_name
        FROM referrals r
        JOIN users u ON u.id = r.referred_id
        WHERE r.referrer_id = ?
        ORDER BY r.id DESC
        """,
        (referrer_id,),
    )
    return await cursor.fetchall()


async def add_referral_earning(
    db: aiosqlite.Connection, referrer_id: int, referred_id: int, amount: float
) -> None:
    await db.execute(
        """
        UPDATE referrals
        SET total_earned = ROUND(total_earned + ?, 2)
        WHERE referrer_id = ? AND referred_id = ?
        """,
        (amount, referrer_id, referred_id),
    )
    await db.commit()


async def create_promo(
    db: aiosqlite.Connection,
    code: str,
    bonus_amount: float,
    max_activations: int,
    created_by: int,
) -> bool:
    normalized_code = code.strip().upper()
    if not normalized_code:
        return False

    try:
        await db.execute(
            """
            INSERT INTO promos (code, bonus_amount, max_activations, created_by)
            VALUES (?, ?, ?, ?)
            """,
            (normalized_code, bonus_amount, max_activations, created_by),
        )
        await db.commit()
        return True
    except aiosqlite.IntegrityError:
        await db.rollback()
        return False


async def list_active_promos(db: aiosqlite.Connection, limit: int = 50) -> list[aiosqlite.Row]:
    cursor = await db.execute(
        """
        SELECT id, code, bonus_amount, max_activations, activations_count, created_at
        FROM promos
        WHERE is_active = 1
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )
    return await cursor.fetchall()


async def deactivate_promo(db: aiosqlite.Connection, promo_id: int) -> bool:
    cursor = await db.execute(
        "UPDATE promos SET is_active = 0 WHERE id = ? AND is_active = 1",
        (promo_id,),
    )
    await db.commit()
    return int(cursor.rowcount or 0) > 0


async def redeem_promo(
    db: aiosqlite.Connection,
    user_id: int,
    code: str,
) -> tuple[bool, str, float, float]:
    normalized_code = code.strip().upper()
    if not normalized_code:
        return False, "Промокод пустой.", 0.0, 0.0

    await db.execute("BEGIN IMMEDIATE")
    try:
        promo = await (
            await db.execute(
                """
                SELECT id, code, bonus_amount, max_activations, activations_count, is_active
                FROM promos
                WHERE code = ?
                """,
                (normalized_code,),
            )
        ).fetchone()

        if not promo:
            await db.rollback()
            return False, "❌ Промокод не найден.", 0.0, 0.0

        if int(promo["is_active"]) != 1:
            await db.rollback()
            return False, "❌ Этот промокод не активен.", 0.0, 0.0

        if int(promo["activations_count"]) >= int(promo["max_activations"]):
            await db.rollback()
            return False, "❌ Лимит активаций этого промокода исчерпан.", 0.0, 0.0

        already_used = await (
            await db.execute(
                "SELECT 1 FROM promo_activations WHERE promo_id = ? AND user_id = ?",
                (int(promo["id"]), user_id),
            )
        ).fetchone()
        if already_used:
            await db.rollback()
            return False, "❌ Вы уже активировали этот промокод.", 0.0, 0.0

        await db.execute(
            "INSERT INTO promo_activations (promo_id, user_id) VALUES (?, ?)",
            (int(promo["id"]), user_id),
        )
        await db.execute(
            "UPDATE promos SET activations_count = activations_count + 1 WHERE id = ?",
            (int(promo["id"]),),
        )

        bonus_amount = float(promo["bonus_amount"])
        await db.execute(
            "UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?",
            (bonus_amount, user_id),
        )
        await db.execute(
            """
            INSERT INTO transactions (user_id, type, amount, method, status, comment)
            VALUES (?, 'deposit', ?, 'promo', 'confirmed', ?)
            """,
            (user_id, bonus_amount, f"promo:{normalized_code}"),
        )

        user = await (await db.execute("SELECT balance FROM users WHERE id = ?", (user_id,))).fetchone()
        await db.commit()
        new_balance = float(user["balance"]) if user else 0.0
        return True, "ok", bonus_amount, new_balance
    except Exception:
        await db.rollback()
        raise
