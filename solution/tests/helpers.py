from datetime import datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from catalog import Catalog
from clock import TestClock
from database import Database
from desk import LendingDesk
from models import OPERATOR, Category, Item

DETROIT = ZoneInfo("America/Detroit")
OWNER, BORROWER, OTHER = "M-101", "M-102", "M-103"     # Ana, Ben and Cal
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
    item = Item(display_code="EQ-1001", owner_id=OWNER, **DRILL)
    return LendingDesk(item, TestClock(start), lambda: str(next(codes)))


def new_desk(start: datetime = FRIDAY_10AM) -> LendingDesk:
    """A desk that is open all year, for the tests that are not about the calendar."""
    desk = bare_desk(start)
    desk.add_window(OWNER, start, start + timedelta(days=365))
    return desk


OPEN = []


def open_database(url, kind=Database, **options) -> Database:
    """The tests start hundreds of threads on one item, so they wait longer than the product does."""
    OPEN.append(kind(url, **{"patience": 30} | options))
    return OPEN[-1]


def close_pools() -> None:
    while OPEN:
        OPEN.pop().pool.close()


def counted_codes(first: int):
    codes = count(first)
    return lambda: str(next(codes))


def catalog_on(database, items=1, new_code=lambda: "4821", kind=Catalog) -> Catalog:
    """A catalog in this database, with 300 members and some drills that are open all year."""
    with database.writing() as db:
        db.execute("INSERT INTO members SELECT 'M-' || n, 'P' || n, 'p' || n || '@x', '', '', '' FROM generate_series(100, 399) n")
        db.execute("UPDATE counters SET last = 399 WHERE name = 'members'")
    catalog = kind(database, TestClock(FRIDAY_10AM), new_code)
    for _ in range(items):
        with catalog.desk(catalog.list_item(OWNER, **DRILL)) as desk:
            desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=365))
    return catalog


def saved(catalog, code="EQ-1001") -> LendingDesk:
    """What the database says about an item now."""
    with catalog.look(code) as desk:
        return desk


def last(desk: LendingDesk) -> str:
    return desk.reservations[-1].id if desk.reservations else "R-1"


def soon(desk: LendingDesk, hours: int) -> datetime:
    return desk.clock.now() + timedelta(hours=hours)


# Every command that moves a loan along, given by the person who may give it.
COMMANDS = {
    "request": lambda d: d.request_later(BORROWER, soon(d, 1), soon(d, 4)),
    "borrow": lambda d: d.borrow_now(BORROWER, soon(d, 3)),
    "approve": lambda d: d.approve(OWNER, last(d)),
    "decline": lambda d: d.decline(OWNER, last(d)),
    "withdraw": lambda d: d.withdraw(BORROWER, last(d)),
    "cancel owner": lambda d: d.cancel(OWNER, last(d)),
    "cancel borrower": lambda d: d.cancel(BORROWER, last(d)),
    "handover": lambda d: d.hand_over(OWNER, last(d), d.reservations[-1].pickup_code if d.reservations else "0000", "Good"),
    "claim": lambda d: d.claim_return(BORROWER),
    "acknowledge": lambda d: d.acknowledge_return(OWNER),
    "dispute": lambda d: d.dispute_return(OWNER, "It is not here"),
    "settle back": lambda d: d.settle(OPERATOR, came_back=True),
    "settle lost": lambda d: d.settle(OPERATOR, came_back=False),
    "pass": lambda d: d.inspect(OWNER, passed=True, notes="Looked at it"),
    "fail": lambda d: d.inspect(OWNER, passed=False, notes="Looked at it"),
    "maintenance": lambda d: d.send_to_maintenance(OWNER),
    "repaired": lambda d: d.mark_repaired(OWNER),
    "missing": lambda d: d.report_missing(OWNER, "It is not in the shed"),
    "found": lambda d: d.mark_found(OWNER),
    "confirm-loss": lambda d: d.confirm_loss(OWNER),
    "retire": lambda d: d.retire(OWNER),
}


# The rest of the commands, so that random tests can use them too.
MORE_COMMANDS = {
    "damage": lambda d: d.report_damage(OWNER, "The chuck is bent"),
    "damage by borrower": lambda d: d.report_damage(BORROWER, "It fell"),
    "missing by borrower": lambda d: d.report_missing(BORROWER, "I left it on a bus"),
    "account": lambda d: d.add_account(BORROWER, f"I-{len(d.issues)}", "It was like that"),
    "pause": lambda d: d.set_paused(OWNER, True),
    "resume": lambda d: d.set_paused(OWNER, False),
    "borrow-now on": lambda d: d.set_borrow_now(OWNER, True),
    "borrow-now off": lambda d: d.set_borrow_now(OWNER, False),
    "edit": lambda d: d.edit(OWNER, condition_notes="Worn"),
    "new address": lambda d: d.edit(OWNER, pickup_address=f"{len(d.activity)} Other Road"),
    "same address": lambda d: d.edit(OWNER, pickup_address=d.item.pickup_address),
    "wrong code": lambda d: d.hand_over(OWNER, last(d), "0000", "Good"),
    "request by another": lambda d: d.request_later(OTHER, soon(d, 2), soon(d, 5)),
    "borrow by another": lambda d: d.borrow_now(OTHER, soon(d, 2)),
}
ALL_COMMANDS = COMMANDS | MORE_COMMANDS


def snapshot(desk: LendingDesk) -> str:
    """Everything the desk remembers, so a test can tell whether anything changed."""
    return repr((desk.item, desk.availability, desk.reservations, desk.loans, desk.checks,
                 desk.issues, desk.activity))
