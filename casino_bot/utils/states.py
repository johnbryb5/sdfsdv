from aiogram.fsm.state import State, StatesGroup


class DepositFSM(StatesGroup):
    waiting_amount = State()
    waiting_stars_amount = State()


class WithdrawFSM(StatesGroup):
    waiting_amount = State()
    waiting_method = State()
    waiting_details = State()


class DiceFSM(StatesGroup):
    waiting_bet = State()
    waiting_prediction = State()


class InstantDiceFSM(StatesGroup):
    waiting_bet = State()


class RPSFSM(StatesGroup):
    waiting_bet = State()
    waiting_move = State()


class RouletteFSM(StatesGroup):
    waiting_bet_type = State()
    waiting_number = State()
    waiting_amount = State()


class BlackjackFSM(StatesGroup):
    waiting_bet = State()
    playing = State()


class CrashFSM(StatesGroup):
    waiting_bet = State()


class MinesFSM(StatesGroup):
    waiting_bet = State()
    waiting_mines_count = State()
    playing = State()
