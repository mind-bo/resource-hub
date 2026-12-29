from datetime import datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from clock import TestClock
from desk import LendingDesk
from models import Category, EndReason, Item

DETROIT = ZoneInfo("America/Detroit")
FRIDAY_10AM = datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=DETROIT)


DRILL = dict(name="Cordless power drill", category=Category.POWER_TOOLS,
             description="Cordless drill with carrying case", accessories=["two batteries", "charger"],
             condition_notes="Good", general_area="Ann Arbor, MI",
             pickup_address="12 Example Street, Ann Arbor", time_zone=DETROIT)


def bare_desk(start: datetime = FRIDAY_10AM) -> LendingDesk:
    """A desk with an empty calendar."""
    codes = count(4821)
    item = Item(display_code="EQ-1001", **DRILL)
    return LendingDesk(item, TestClock(start), lambda: str(next(codes)))


def new_desk(start: datetime = FRIDAY_10AM) -> LendingDesk:
    """A desk that is open all year, for the tests that are not about the calendar."""
    desk = bare_desk(start)
    desk.add_window(start, start + timedelta(days=365))
    return desk


def last(desk: LendingDesk) -> str:
    return desk.reservations[-1].id if desk.reservations else "R-1"


def soon(desk: LendingDesk, hours: int) -> datetime:
    return desk.clock.now() + timedelta(hours=hours)


# Every command a person can give, as one call on the desk.
COMMANDS = {
    "request": lambda d: d.request_later(soon(d, 1), soon(d, 4)),
    "borrow": lambda d: d.borrow_now(soon(d, 3)),
    "approve": lambda d: d.approve(last(d)),
    "decline": lambda d: d.decline(last(d)),
    "withdraw": lambda d: d.withdraw(last(d)),
    "cancel owner": lambda d: d.cancel(last(d), EndReason.CANCELLED_BY_OWNER),
    "cancel borrower": lambda d: d.cancel(last(d), EndReason.CANCELLED_BY_BORROWER),
    "handover": lambda d: d.hand_over(last(d), d.reservations[-1].pickup_code if d.reservations else "0000"),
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
    return repr((desk.item, desk.availability, desk.reservations, desk.loans, desk.activity))
