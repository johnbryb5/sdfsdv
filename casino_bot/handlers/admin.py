from __future__ import annotations

import aiosqlite
from html import escape
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from casino_bot.database.queries import (
    create_promo,
    deactivate_promo,
    get_transaction,
    get_pending_transactions,
    get_user,
    list_active_promos,
    redeem_promo,
    set_ban_status,
    update_balance,
    update_transaction_status,
)
from casino_bot.utils.keyboards import (
    admin_panel_kb,
    admin_players_nav_kb,
    admin_promo_delete_kb,
    admin_promo_menu_kb,
    admin_timeframe_kb,
    admin_user_manage_kb,
)

router = Router()


class AdminFSM(StatesGroup):
    waiting_target_user = State()
    waiting_balance_change = State()
    waiting_player_search = State()
    waiting_promo_bonus = State()
    waiting_promo_max_users = State()
    waiting_promo_code = State()


def _is_admin(user_id: int, settings) -> bool:
    return user_id in settings.admin_ids


def _normalize_promo_code(raw: str) -> str:
    return raw.strip().upper()


def _timeframe_sql(timeframe: str) -> tuple[str | None, str]:
    if timeframe == "day":
        return "-1 day", "за день"
    if timeframe == "week":
        return "-7 day", "за неделю"
    if timeframe == "month":
        return "-30 day", "за месяц"
    return None, "за всё время"


def _created_at_filter(alias: str, delta: str | None) -> str:
    if delta is None:
        return "1=1"
    return (
        "COALESCE(datetime("
        + alias
        + ".created_at), datetime(" 
        + alias
        + ".created_at, 'unixepoch')) >= datetime('now', '"
        + delta
        + "')"
    )


async def _scalar_float(db: aiosqlite.Connection, query: str) -> float:
    row = await (await db.execute(query)).fetchone()
    if not row:
        return 0.0
    return float(row["total"] or 0.0)


async def _render_stats(callback: CallbackQuery, db: aiosqlite.Connection, timeframe: str) -> None:
    delta, label = _timeframe_sql(timeframe)
    bets_where = _created_at_filter("bets", delta)
    tx_where = _created_at_filter("transactions", delta)

    users_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM users")).fetchone()
    banned_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_banned = 1")).fetchone()
    balance_row = await (await db.execute("SELECT COALESCE(SUM(balance), 0) AS total FROM users")).fetchone()
    pending_dep_row = await (
        await db.execute("SELECT COUNT(*) AS cnt FROM transactions WHERE type = 'deposit' AND status = 'pending'")
    ).fetchone()
    pending_wd_row = await (
        await db.execute("SELECT COUNT(*) AS cnt FROM transactions WHERE type = 'withdraw' AND status = 'pending'")
    ).fetchone()

    turnover = await _scalar_float(db, f"SELECT COALESCE(SUM(bet_amount), 0) AS total FROM bets WHERE {bets_where}")
    deposits = await _scalar_float(
        db,
        f"SELECT COALESCE(SUM(amount), 0) AS total FROM transactions WHERE type='deposit' AND status='confirmed' AND {tx_where}",
    )
    withdrawals = await _scalar_float(
        db,
        f"SELECT COALESCE(SUM(amount), 0) AS total FROM transactions WHERE type='withdraw' AND status='confirmed' AND {tx_where}",
    )
    losses = await _scalar_float(
        db,
        f"SELECT COALESCE(SUM(bet_amount), 0) AS total FROM bets WHERE outcome='loss' AND {bets_where}",
    )
    wins = await _scalar_float(
        db,
        f"SELECT COALESCE(SUM(payout), 0) AS total FROM bets WHERE outcome='win' AND {bets_where}",
    )

    text = (
        f"📊 <b>Статистика {label}</b>\n\n"
        f"👥 Пользователей: <b>{int(users_row['cnt'])}</b>\n"
        f"🚫 Забанено: <b>{int(banned_row['cnt'])}</b>\n"
        f"💰 Суммарный баланс: <b>{float(balance_row['total']):.2f}$</b>\n"
        f"🎲 Оборот ставок: <b>{turnover:.2f}$</b>\n"
        f"💳 Депозиты: <b>{deposits:.2f}$</b>\n"
        f"📤 Выводы: <b>{withdrawals:.2f}$</b>\n"
        f"📉 Проигрыши: <b>{losses:.2f}$</b>\n"
        f"🏆 Выигрыши: <b>{wins:.2f}$</b>\n\n"
        f"⏳ Пополнения в ожидании: <b>{int(pending_dep_row['cnt'])}</b>\n"
        f"⏳ Выводы в ожидании: <b>{int(pending_wd_row['cnt'])}</b>"
    )
    await callback.message.edit_text(text, reply_markup=admin_timeframe_kb(timeframe))


@router.message(Command("admin"))
async def admin_panel(message: Message, settings) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    text = (
        "🛠 <b>Админ-панель</b>\n\n"
        "Выберите действие ниже.\n\n"
        "Доступны и старые команды:\n"
        "<code>/ban &lt;user_id&gt;</code>\n"
        "<code>/unban &lt;user_id&gt;</code>\n"
        "<code>/balance &lt;user_id&gt; &lt;+/-amount&gt;</code>\n\n"
        "Промокоды создаются только через вкладку «🎟 Промокоды»."
    )
    await message.answer(text, reply_markup=admin_panel_kb())


@router.message(F.text == "🛠 Админка")
async def admin_panel_button(message: Message, settings) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    text = (
        "🛠 <b>Админ-панель</b>\n\n"
        "Выберите действие ниже.\n\n"
        "Доступны и старые команды:\n"
        "<code>/ban &lt;user_id&gt;</code>\n"
        "<code>/unban &lt;user_id&gt;</code>\n"
        "<code>/balance &lt;user_id&gt; &lt;+/-amount&gt;</code>\n\n"
        "Промокоды создаются только через вкладку «🎟 Промокоды»."
    )
    await message.answer(text, reply_markup=admin_panel_kb())


@router.callback_query(F.data == "admin:home")
async def admin_home(callback: CallbackQuery, settings, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text("🛠 <b>Админ-панель</b>\n\nВыберите действие:", reply_markup=admin_panel_kb())
    await callback.answer()


@router.callback_query(F.data == "admin:promo:menu")
async def admin_promo_menu(callback: CallbackQuery, settings, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        "🎟 <b>Промокоды</b>\n\nВыберите действие:",
        reply_markup=admin_promo_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:promo:create")
async def admin_promo_create_start(callback: CallbackQuery, settings, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    await state.set_state(AdminFSM.waiting_promo_bonus)
    await callback.message.answer("Введите сумму бонуса в $ (например: 5 или 2.5):")
    await callback.answer()


@router.message(AdminFSM.waiting_promo_bonus)
async def admin_promo_bonus_input(message: Message, settings, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    raw = (message.text or "").replace(",", ".").strip()
    try:
        bonus = float(raw)
    except ValueError:
        await message.answer("Сумма должна быть числом.")
        return
    if bonus <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return

    await state.update_data(promo_bonus=bonus)
    await state.set_state(AdminFSM.waiting_promo_max_users)
    await message.answer("Введите, сколько человек может активировать промокод (целое число):")


@router.message(AdminFSM.waiting_promo_max_users)
async def admin_promo_max_users_input(message: Message, settings, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer("Нужно целое число.")
        return
    max_users = int(text)
    if max_users <= 0:
        await message.answer("Число должно быть больше 0.")
        return

    await state.update_data(promo_max_users=max_users)
    await state.set_state(AdminFSM.waiting_promo_code)
    await message.answer("Введите код промокода (без пробелов, от 3 символов):")


@router.message(AdminFSM.waiting_promo_code)
async def admin_promo_code_input(message: Message, settings, db, state: FSMContext, bot) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    promo_code = _normalize_promo_code(message.text or "")
    if len(promo_code) < 3 or " " in promo_code:
        await message.answer("Код должен быть без пробелов и длиной от 3 символов.")
        return

    data = await state.get_data()
    bonus = float(data["promo_bonus"])
    max_users = int(data["promo_max_users"])
    created = await create_promo(db, promo_code, bonus, max_users, message.from_user.id)
    await state.clear()

    if not created:
        await message.answer("❌ Такой промокод уже существует.", reply_markup=admin_promo_menu_kb())
        return

    promo_link = ""
    try:
        me = await bot.get_me()
        if me.username:
            promo_link = f"https://t.me/{me.username}?start=promo_{promo_code}"
    except Exception:
        promo_link = ""

    await message.answer(
        (
            "✅ <b>Промокод создан</b>\n\n"
            f"Код: <code>{promo_code}</code>\n"
            f"Бонус: <b>{bonus:.2f}$</b>\n"
            f"Лимит активаций: <b>{max_users}</b>"
            + (f"\n\n🔗 Ссылка: <code>{promo_link}</code>" if promo_link else "")
        ),
        reply_markup=admin_promo_menu_kb(),
    )


@router.callback_query(F.data == "admin:promo:list")
async def admin_promo_list(callback: CallbackQuery, settings, db) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    promos = await list_active_promos(db)
    if not promos:
        await callback.message.edit_text("📭 Активных промокодов нет.", reply_markup=admin_promo_menu_kb())
        await callback.answer()
        return

    lines = ["📋 <b>Актуальные промокоды</b>"]
    for row in promos:
        lines.append(
            (
                f"\n🎟 <code>{row['code']}</code>"
                f"\n💵 Бонус: {float(row['bonus_amount']):.2f}$"
                f"\n👥 Активации: {int(row['activations_count'])}/{int(row['max_activations'])}"
            )
        )

    await callback.message.edit_text("\n".join(lines), reply_markup=admin_promo_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "admin:promo:delete:list")
async def admin_promo_delete_list(callback: CallbackQuery, settings, db) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    promos = await list_active_promos(db)
    if not promos:
        await callback.message.edit_text("📭 Активных промокодов нет.", reply_markup=admin_promo_menu_kb())
        await callback.answer()
        return

    items = [(int(row["id"]), str(row["code"])) for row in promos[:30]]
    await callback.message.edit_text(
        "🗑 <b>Удаление промокодов</b>\n\nВыберите промокод для удаления:",
        reply_markup=admin_promo_delete_kb(items),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:promo:delete:"))
async def admin_promo_delete(callback: CallbackQuery, settings, db) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    raw = callback.data.split(":")[-1]
    if not raw.isdigit():
        await callback.answer("Неверный ID", show_alert=True)
        return

    deleted = await deactivate_promo(db, int(raw))
    if deleted:
        await callback.answer("Промокод удалён")
    else:
        await callback.answer("Промокод уже удалён или не найден", show_alert=True)

    promos = await list_active_promos(db)
    if not promos:
        await callback.message.edit_text("📭 Активных промокодов нет.", reply_markup=admin_promo_menu_kb())
        return
    items = [(int(row["id"]), str(row["code"])) for row in promos[:30]]
    await callback.message.edit_text(
        "🗑 <b>Удаление промокодов</b>\n\nВыберите промокод для удаления:",
        reply_markup=admin_promo_delete_kb(items),
    )


@router.callback_query(F.data.startswith("admin:stats"))
async def admin_stats(callback: CallbackQuery, settings, db: aiosqlite.Connection) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    parts = (callback.data or "").split(":")
    timeframe = parts[2] if len(parts) >= 3 else "all"
    if timeframe not in {"day", "week", "month", "all"}:
        timeframe = "all"

    await _render_stats(callback, db, timeframe)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:players:"))
async def admin_players_list(callback: CallbackQuery, settings, db: aiosqlite.Connection) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    raw_offset = callback.data.split(":")[-1]
    if raw_offset == "noop":
        await callback.answer()
        return
    if raw_offset == "search":
        await state.set_state(AdminFSM.waiting_player_search)
        await callback.message.answer(
            "Введите запрос для поиска игрока:\n"
            "• UID (например: 123456789)\n"
            "• @username или username\n"
            "• Имя (ник)"
        )
        await callback.answer()
        return

    offset = int(raw_offset) if raw_offset.isdigit() else 0
    limit = 20

    total_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM users")).fetchone()
    total_users = int(total_row["cnt"]) if total_row else 0
    total_pages = max(1, (total_users + limit - 1) // limit)
    current_page = (offset // limit) + 1

    cursor = await db.execute(
        """
        SELECT id, username, first_name, balance, total_wagered, total_won, total_lost, games_played, wins, winrate, is_banned
        FROM users
        ORDER BY id ASC
        LIMIT ? OFFSET ?
        """,
        (limit + 1, offset),
    )
    rows = await cursor.fetchall()
    has_next = len(rows) > limit
    page_rows = rows[:limit]

    if not page_rows:
        await callback.message.edit_text("📭 Пользователей пока нет.", reply_markup=admin_panel_kb())
        await callback.answer()
        return

    lines = [f"🧾 <b>Список игроков</b> — страница {current_page}/{total_pages} (всего: {total_users})"]
    for row in page_rows:
        nickname = row["first_name"] or (f"@{row['username']}" if row["username"] else "—")
        status = "🚫" if int(row["is_banned"] or 0) == 1 else "✅"
        lines.append(
            (
                f"\n{status} UID <code>{int(row['id'])}</code> | {escape(str(nickname))}\n"
                f"💰 Баланс: {float(row['balance']):.2f}$ | 🎲 Оборот: {float(row['total_wagered']):.2f}$\n"
                f"🏆 Выигрыши: {float(row['total_won']):.2f}$ | 📉 Проигрыши: {float(row['total_lost']):.2f}$\n"
                f"🎮 Игр: {int(row['games_played'])} | ✅ Побед: {int(row['wins'])} | 📊 WR: {float(row['winrate']):.2f}%"
            )
        )

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=admin_players_nav_kb(offset, has_next, current_page, total_pages),
    )
    await callback.answer()


@router.message(AdminFSM.waiting_player_search)
async def admin_players_search_input(message: Message, settings, db: aiosqlite.Connection, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id, settings):
        return

    query = (message.text or "").strip()
    if not query:
        await message.answer("Пустой запрос. Введите UID, @username или имя.")
        return

    rows = []
    if query.isdigit():
        cursor = await db.execute(
            """
            SELECT id, username, first_name, balance, total_wagered, total_won, total_lost, games_played, wins, winrate, is_banned
            FROM users
            WHERE id = ?
            LIMIT 20
            """,
            (int(query),),
        )
        rows = await cursor.fetchall()
    else:
        normalized = query.lstrip("@").lower()
        cursor = await db.execute(
            """
            SELECT id, username, first_name, balance, total_wagered, total_won, total_lost, games_played, wins, winrate, is_banned
            FROM users
            WHERE LOWER(COALESCE(username, '')) LIKE ?
               OR LOWER(COALESCE(first_name, '')) LIKE ?
            ORDER BY id ASC
            LIMIT 20
            """,
            (f"%{normalized}%", f"%{normalized}%"),
        )
        rows = await cursor.fetchall()

    await state.clear()

    if not rows:
        await message.answer("Ничего не найдено.", reply_markup=admin_panel_kb())
        return

    lines = [f"🔎 <b>Результаты поиска</b> (найдено: {len(rows)})"]
    for row in rows:
        nickname = row["first_name"] or (f"@{row['username']}" if row["username"] else "—")
        status = "🚫" if int(row["is_banned"] or 0) == 1 else "✅"
        lines.append(
            (
                f"\n{status} UID <code>{int(row['id'])}</code> | {escape(str(nickname))}\n"
                f"💰 Баланс: {float(row['balance']):.2f}$ | 🎲 Оборот: {float(row['total_wagered']):.2f}$\n"
                f"🏆 Выигрыши: {float(row['total_won']):.2f}$ | 📉 Проигрыши: {float(row['total_lost']):.2f}$\n"
                f"🎮 Игр: {int(row['games_played'])} | ✅ Побед: {int(row['wins'])} | 📊 WR: {float(row['winrate']):.2f}%"
            )
        )

    await message.answer("\n".join(lines), reply_markup=admin_panel_kb())


@router.callback_query(F.data.startswith("admin:statsfull:"))
async def admin_full_stats(callback: CallbackQuery, settings, db: aiosqlite.Connection) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    timeframe = callback.data.split(":")[-1]
    if timeframe not in {"day", "week", "month", "all"}:
        timeframe = "all"
    await _render_stats(callback, db, timeframe)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:pending:"))
async def admin_pending(callback: CallbackQuery, settings, db: aiosqlite.Connection) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    tx_type = callback.data.split(":")[-1]
    rows = await get_pending_transactions(db, tx_type)
    label = "пополнений" if tx_type == "deposit" else "выводов"
    if not rows:
        await callback.message.edit_text(
            f"📭 Нет заявок на {label}.",
            reply_markup=admin_panel_kb(),
        )
        await callback.answer()
        return

    lines = [f"🧾 <b>Последние заявки на {label}:</b>"]
    for row in rows[:10]:
        lines.append(
            f"#{int(row['id'])} | UID {int(row['user_id'])} | {float(row['amount']):.2f}$ | {row['method'] or '-'}"
        )
    lines.append("\nОткройте заявку в админ-чате и подтвердите/отклоните кнопками.")
    await callback.message.edit_text("\n".join(lines), reply_markup=admin_panel_kb())
    await callback.answer()


@router.callback_query(F.data == "admin:user")
async def admin_user_menu(callback: CallbackQuery, settings, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        "👤 <b>Управление пользователем</b>\n\nВыберите действие:",
        reply_markup=admin_user_manage_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.in_({"admin:user:ban", "admin:user:unban", "admin:user:balance"}))
async def admin_user_action_pick(callback: CallbackQuery, settings, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    action = callback.data.split(":")[-1]
    await state.update_data(admin_action=action)
    await state.set_state(AdminFSM.waiting_target_user)
    await callback.message.answer("Введите ID пользователя:")
    await callback.answer()


@router.message(AdminFSM.waiting_target_user)
async def admin_receive_target_user(message: Message, settings, db: aiosqlite.Connection, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id, settings):
        return

    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer("ID должен быть числом. Попробуйте снова.")
        return

    target_user_id = int(text)
    user = await get_user(db, target_user_id)
    if not user:
        await message.answer("Пользователь не найден.")
        return

    data = await state.get_data()
    action = data.get("admin_action")

    if action == "ban":
        await set_ban_status(db, target_user_id, 1)
        await state.clear()
        await message.answer(f"Пользователь {target_user_id} забанен.")
        return

    if action == "unban":
        await set_ban_status(db, target_user_id, 0)
        await state.clear()
        await message.answer(f"Пользователь {target_user_id} разбанен.")
        return

    if action == "balance":
        await state.update_data(target_user_id=target_user_id)
        await state.set_state(AdminFSM.waiting_balance_change)
        await message.answer("Введите изменение баланса (например: +10 или -5.5):")
        return

    await state.clear()
    await message.answer("Неизвестное действие. Откройте /admin снова.")


@router.message(AdminFSM.waiting_balance_change)
async def admin_receive_balance_change(
    message: Message,
    settings,
    state: FSMContext,
    db: aiosqlite.Connection,
) -> None:
    if not _is_admin(message.from_user.id, settings):
        return

    raw = (message.text or "").replace(",", ".").strip()
    try:
        delta = float(raw)
    except ValueError:
        await message.answer("Сумма должна быть числом, например +10 или -5.5")
        return

    data = await state.get_data()
    user_id = int(data["target_user_id"])
    new_balance = await update_balance(db, user_id, delta)
    await state.clear()
    await message.answer(f"Баланс пользователя {user_id} обновлён: {new_balance:.2f}$")


@router.message(Command("ban"))
async def ban_user(message: Message, settings, db) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Формат: <code>/ban &lt;user_id&gt;</code>")
        return
    user_id = int(parts[1])
    await set_ban_status(db, user_id, 1)
    await message.answer(f"Пользователь {user_id} забанен")


@router.message(Command("unban"))
async def unban_user(message: Message, settings, db) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Формат: <code>/unban &lt;user_id&gt;</code>")
        return
    user_id = int(parts[1])
    await set_ban_status(db, user_id, 0)
    await message.answer(f"Пользователь {user_id} разбанен")


@router.message(Command("balance"))
async def manual_balance(message: Message, settings, db) -> None:
    if not _is_admin(message.from_user.id, settings):
        return
    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.answer("Формат: <code>/balance &lt;user_id&gt; &lt;+/-amount&gt;</code>")
        return

    if not parts[1].isdigit():
        await message.answer("user_id должен быть числом")
        return

    try:
        delta = float(parts[2])
    except ValueError:
        await message.answer("amount должен быть числом")
        return

    user_id = int(parts[1])
    balance = await update_balance(db, user_id, delta)
    await message.answer(f"Баланс обновлен. Текущий баланс: {balance:.2f}$")


@router.message(Command("create_promo"))
async def create_promo_command(message: Message, settings, db) -> None:
    _ = db
    if not _is_admin(message.from_user.id, settings):
        return
    await message.answer("Создание промокодов через чат отключено. Используйте вкладку «🎟 Промокоды» в админке.")


@router.message(Command("promo"))
async def promo_command(message: Message, db) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("Формат: <code>/promo &lt;promo_code&gt;</code>")
        return

    user = await get_user(db, message.from_user.id)
    if not user:
        await message.answer("Сначала отправьте /start")
        return

    success, info, bonus_amount, new_balance = await redeem_promo(db, message.from_user.id, parts[1])
    if not success:
        await message.answer(info)
        return

    await message.answer(
        (
            "🎉 <b>Промокод активирован!</b>\n\n"
            f"Начислено: <b>+{bonus_amount:.2f}$</b>\n"
            f"Текущий баланс: <b>{new_balance:.2f}$</b>"
        )
    )


@router.callback_query(F.data.startswith("admin_deposit:"))
async def admin_deposit_actions(callback: CallbackQuery, settings, db, bot) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    _, action, tx_id_raw = callback.data.split(":")
    tx_id = int(tx_id_raw)
    tx = await get_transaction(db, tx_id)
    if not tx or tx["status"] != "pending":
        await callback.answer("Транзакция не найдена или уже обработана", show_alert=True)
        return

    if action == "confirm":
        await update_balance(db, int(tx["user_id"]), float(tx["amount"]))
        await update_transaction_status(db, tx_id, "confirmed", "approved_by_admin")
        await bot.send_message(int(tx["user_id"]), f"✅ Депозит подтвержден: +{float(tx['amount']):.2f}$")
        await callback.message.edit_text(f"✅ Депозит #{tx_id} подтвержден")
    else:
        await update_transaction_status(db, tx_id, "rejected", "rejected_by_admin")
        await bot.send_message(int(tx["user_id"]), f"❌ Депозит отклонен (TX #{tx_id})")
        await callback.message.edit_text(f"❌ Депозит #{tx_id} отклонен")

    await callback.answer()


@router.callback_query(F.data.startswith("admin_withdraw:"))
async def admin_withdraw_actions(callback: CallbackQuery, settings, db, bot) -> None:
    if not _is_admin(callback.from_user.id, settings):
        await callback.answer("Нет доступа", show_alert=True)
        return

    _, action, tx_id_raw = callback.data.split(":")
    tx_id = int(tx_id_raw)
    tx = await get_transaction(db, tx_id)
    if not tx or tx["status"] != "pending":
        await callback.answer("Транзакция не найдена или уже обработана", show_alert=True)
        return

    if action == "confirm":
        await update_transaction_status(db, tx_id, "confirmed", "paid_by_admin")
        await bot.send_message(int(tx["user_id"]), f"✅ Вывод подтвержден: {float(tx['amount']):.2f}$")
        await callback.message.edit_text(f"✅ Вывод #{tx_id} подтвержден")
    else:
        await update_transaction_status(db, tx_id, "rejected", "rejected_by_admin")
        await update_balance(db, int(tx["user_id"]), float(tx["amount"]))
        await bot.send_message(int(tx["user_id"]), f"❌ Вывод отклонен, сумма возвращена: {float(tx['amount']):.2f}$")
        await callback.message.edit_text(f"❌ Вывод #{tx_id} отклонен")

    await callback.answer()
