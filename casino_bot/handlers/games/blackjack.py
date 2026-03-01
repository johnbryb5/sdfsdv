from __future__ import annotations

import random

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.types import Message

from casino_bot.database.queries import get_user, update_balance
from casino_bot.handlers.games.common import settle_game
from casino_bot.utils.keyboards import back_to_games_kb, blackjack_actions_kb
from casino_bot.utils.states import BlackjackFSM

router = Router()

SUITS = ["♠️", "♥️", "♦️", "♣️"]
RANKS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]


def _build_deck() -> list[tuple[str, str]]:
    deck = [(rank, suit) for suit in SUITS for rank in RANKS]
    random.shuffle(deck)
    return deck


def _hand_value(hand: list[tuple[str, str]]) -> int:
    value = 0
    aces = 0
    for rank, _ in hand:
        if rank in {"J", "Q", "K"}:
            value += 10
        elif rank == "A":
            value += 11
            aces += 1
        else:
            value += int(rank)

    while value > 21 and aces > 0:
        value -= 10
        aces -= 1
    return value


def _fmt_cards(hand: list[tuple[str, str]]) -> str:
    return " ".join(f"{rank}{suit}" for rank, suit in hand)


def _playing_text(player: list[tuple[str, str]], dealer: list[tuple[str, str]], bet: float) -> str:
    return (
        f"Ваши карты: {_fmt_cards(player)} → {_hand_value(player)}\n"
        f"Дилер: {dealer[0][0]}{dealer[0][1]} [🂠]\n\n"
        f"Ставка: {bet:.2f}$"
    )


@router.callback_query(F.data == "game:blackjack")
async def blackjack_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BlackjackFSM.waiting_bet)
    await callback.message.edit_text("🃏 Блэкджек: введите ставку (USDT):", reply_markup=back_to_games_kb())
    await callback.answer()


@router.callback_query(F.data == "back:games")
async def blackjack_back_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message(BlackjackFSM.waiting_bet)
async def blackjack_bet(message: Message, state: FSMContext, db, settings, bot) -> None:
    try:
        bet = round(float((message.text or "").replace(",", ".")), 2)
    except ValueError:
        await message.answer("Введите корректную ставку")
        return

    if bet < max(settings.min_bet, 0.5):
        await message.answer("Минимальная ставка для блэкджека: 0.50$")
        return

    user = await get_user(db, message.from_user.id)
    if not user or float(user["balance"]) < bet:
        await message.answer("Недостаточно средств")
        return

    await update_balance(db, message.from_user.id, -bet)

    deck = _build_deck()
    player = [deck.pop(), deck.pop()]
    dealer = [deck.pop(), deck.pop()]

    player_value = _hand_value(player)
    dealer_value = _hand_value(dealer)

    if player_value == 21:
        if dealer_value == 21:
            outcome = "push"
            mult = 1.0
        else:
            outcome = "win"
            mult = 1.5

        payout, _ = await settle_game(
            db=db,
            bot=bot,
            settings=settings,
            user_id=message.from_user.id,
            game_code="blackjack",
            bet_amount=bet,
            outcome=outcome,
            multiplier=mult,
            details={"player": _fmt_cards(player), "dealer": _fmt_cards(dealer), "natural": True},
        )

        text = (
            f"Ваши карты: {_fmt_cards(player)} → {player_value}\n"
            f"Дилер: {_fmt_cards(dealer)} → {dealer_value}\n\n"
        )
        if outcome == "win":
            text += f"🃏 Блэкджек! ✅ +{payout:.2f}$"
        else:
            text += f"🤝 Push. Возврат {payout:.2f}$"

        await message.answer(text)
        await state.clear()
        return

    await state.set_state(BlackjackFSM.playing)
    await state.update_data(
        deck=deck,
        player=player,
        dealer=dealer,
        bet=bet,
        can_double=True,
    )

    await message.answer(_playing_text(player, dealer, bet), reply_markup=blackjack_actions_kb(can_double=True))


async def _finish_blackjack(
    message_or_callback,
    state: FSMContext,
    db,
    settings,
    bot,
    user_id: int,
    deck: list[tuple[str, str]],
    player: list[tuple[str, str]],
    dealer: list[tuple[str, str]],
    bet: float,
) -> None:
    while _hand_value(dealer) < 17:
        dealer.append(deck.pop())

    p_val = _hand_value(player)
    d_val = _hand_value(dealer)

    if p_val > 21:
        outcome, mult = "loss", 0.0
    elif d_val > 21 or p_val > d_val:
        outcome, mult = "win", 2.0
    elif p_val == d_val:
        outcome, mult = "push", 1.0
    else:
        outcome, mult = "loss", 0.0

    payout, _ = await settle_game(
        db=db,
        bot=bot,
        settings=settings,
        user_id=user_id,
        game_code="blackjack",
        bet_amount=bet,
        outcome=outcome,
        multiplier=mult,
        details={"player": _fmt_cards(player), "dealer": _fmt_cards(dealer), "natural": False},
    )

    text = (
        f"Ваши карты: {_fmt_cards(player)} → {p_val}\n"
        f"Дилер: {_fmt_cards(dealer)} → {d_val}\n\n"
    )
    if outcome == "win":
        text += f"✅ Победа! +{payout:.2f}$"
    elif outcome == "push":
        text += f"➖ Ничья. Возврат {payout:.2f}$"
    else:
        text += f"❌ Поражение. -{bet:.2f}$"

    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.answer(text)
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text)

    await state.clear()


@router.callback_query(BlackjackFSM.playing, F.data.startswith("blackjack:"))
async def blackjack_action(callback: CallbackQuery, state: FSMContext, db, settings, bot) -> None:
    data = await state.get_data()
    action = callback.data.split(":", maxsplit=1)[1]

    deck = [tuple(card) for card in data["deck"]]
    player = [tuple(card) for card in data["player"]]
    dealer = [tuple(card) for card in data["dealer"]]
    bet = float(data["bet"])
    can_double = bool(data.get("can_double", False))

    def pop_card() -> tuple[str, str]:
        return deck.pop()

    if action == "hit":
        player.append(pop_card())
        p_val = _hand_value(player)
        if p_val > 21:
            await state.update_data(deck=deck, player=player, dealer=dealer, bet=bet)
            await _finish_blackjack(
                callback,
                state,
                db,
                settings,
                bot,
                callback.from_user.id,
                deck,
                player,
                dealer,
                bet,
            )
            return

        await state.update_data(deck=deck, player=player, dealer=dealer, bet=bet, can_double=False)
        await callback.message.edit_text(
            _playing_text(player, dealer, bet),
            reply_markup=blackjack_actions_kb(can_double=False),
        )
        await callback.answer()
        return

    if action == "double" and can_double:
        user = await get_user(db, callback.from_user.id)
        if not user or float(user["balance"]) < bet:
            await callback.answer("Недостаточно средств для Double", show_alert=True)
            return

        await update_balance(db, callback.from_user.id, -bet)
        bet = round(bet * 2, 2)
        player.append(pop_card())
        await state.update_data(deck=deck, player=player, dealer=dealer, bet=bet, can_double=False)
        await _finish_blackjack(
            callback,
            state,
            db,
            settings,
            bot,
            callback.from_user.id,
            deck,
            player,
            dealer,
            bet,
        )
        return

    await state.update_data(deck=deck, player=player, dealer=dealer, bet=bet, can_double=False)
    await _finish_blackjack(
        callback,
        state,
        db,
        settings,
        bot,
        callback.from_user.id,
        deck,
        player,
        dealer,
        bet,
    )
