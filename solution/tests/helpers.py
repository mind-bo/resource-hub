from datetime import datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from clock import TestClock
from desk import LendingDesk
from models import EndReason, Item

DETROIT = ZoneInfo("America/Detroit")
FRIDAY_10AM = datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=DETROIT)


def new_desk(start: datetime = FRIDAY_10AM) -> LendingDesk:
    codes = count(4821)
    item = Item("EQ-1001", "Cordless power drill", DETROIT)
    return LendingDesk(item, TestClock(start), lambda: str(next(codes)))


def soon(desk: LendingDesk, hours: int) -> datetime:
    return desk.clock.now() + timedelta(hours=hours)


# Every command a person can give, as one call on the desk.
COMMANDS = {
    "request": lambda d: d.request_later(soon(d, 1), soon(d, 4)),
    "borrow": lambda d: d.borrow_now(soon(d, 3)),
    "approve": lambda d: d.approve(),
    "decline": lambda d: d.decline(),
    "withdraw": lambda d: d.withdraw(),
    "cancel owner": lambda d: d.cancel(EndReason.CANCELLED_BY_OWNER),
    "cancel borrower": lambda d: d.cancel(EndReason.CANCELLED_BY_BORROWER),
    "handover": lambda d: d.hand_over(d.reservations[-1].pickup_code if d.reservations else "0000"),
    "claim": lambda d: d.claim_return(),
    "acknowledge": lambda d: d.acknowledge_return(),
    "dispute": lambda d: d.dispute_return(),
    "settle back": lambda d: d.settle(came_back=True),
    "settle lost": lambda d: d.settle(came_back=False),
    "pass": lambda d: d.inspect(passed=True),
    "fail": lambda d: d.inspect(passed=False),
    "maintenance": lambda d: d.send_to_maintenance(),
    "repaired": lambda d: d.mark_repaired(),
    "missing": lambda d: d.report_missing(),
    "found": lambda d: d.mark_found(),
    "confirm-loss": lambda d: d.confirm_loss(),
    "retire": lambda d: d.retire(),
}


def snapshot(desk: LendingDesk) -> str:
    """Everything the desk remembers, so a test can tell whether anything changed."""
    return repr((desk.item, desk.reservations, desk.loans, desk.activity))
