import time
from contextlib import suppress
from datetime import datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from catalog import Catalog
from clock import TestClock
from database import Database, ShardDatabase, ViewsDatabase
from desk import LendingDesk
from models import OPERATOR, Category, Item
from shards import BUCKETS, Shards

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


OPEN, VIEWS = [], {}


def urls_of(url) -> list[str]:
    """The databases that hold what is true: people, shard 1 and shard 2."""
    return [url, f"{url}_1", f"{url}_2"]


def views_url(url) -> str:
    return f"{url}_views"


def shard_url(url, code="EQ-1001") -> str:
    """The shard where this item is in a new product: odd numbers in shard 2, even ones in shard 1."""
    return urls_of(url)[1 + int(code[3:]) % BUCKETS % 2]


def open_database(url, kind=ShardDatabase, shard_urls=None, **options) -> Shards:
    """The tests start hundreds of threads on one item, so they wait longer than the product does."""
    options = {"patience": 30} | options
    databases = [Database(url, **options)]
    databases += [kind(one, name=f"shard {n}", **options) for n, one in enumerate(shard_urls or urls_of(url)[1:], start=1)]
    OPEN.extend(databases)
    return Shards(databases[0], databases[1:])


def views_on(shards, clock):
    """The views that go with these databases. In a test they are complete from the start."""
    from read_views import ReadViews
    url = views_url(shards.people.url)
    if url not in VIEWS:
        VIEWS[url] = ViewsDatabase(url, patience=30, name="views")
    return ReadViews(VIEWS[url], clock)


def close_pools() -> None:
    while VIEWS:
        VIEWS.popitem()[1].pool.close()
    while OPEN:
        OPEN.pop().pool.close()


def in_shards(catalog, question, values=None) -> list[dict]:
    """The rows of all shards."""
    return catalog.shards.ask_each(question, values)


def change_all(shards, *statements) -> None:
    for shard in shards.shards:
        for statement in statements:
            with shard.connection() as db:
                db.execute(statement)


def lists_of(catalog, *more, kind=None, ready=True, **options):
    """Not ready: as if the views were just being made, so that the shards answer."""
    from gather import AllLists
    from members import Members
    views_on(catalog.shards, catalog.clock).now_complete(ready)
    return (kind or AllLists)(catalog.shards, Members(catalog.shards.people, catalog.clock), views_on(catalog.shards, catalog.clock),
                              recent_of(catalog), catalog.clock, *more, **options)


def recent_of(catalog):
    """The cache that goes with these databases, as every copy has it."""
    from cache import Recent
    from shared import Shared
    from web import cache_of
    if not hasattr(catalog, "recent"):
        catalog.recent = Recent(Shared(cache_of(catalog.shards.people.url)), catalog.clock)
    return catalog.recent


def builder_of(catalog):
    from builder import Builder
    from history import History
    views = views_on(catalog.shards, catalog.clock)
    return Builder(catalog.shards, views, History(views.database), recent_of(catalog))


def worker_of(catalog, mail="127.0.0.1:1", **options):
    """A worker at this copy's databases. With the usual address, nobody takes its letters."""
    from members import Members
    from worker import Worker
    return Worker(catalog, Members(catalog.shards.people, catalog.clock), mail, **options)


def work_off(worker) -> int:
    """Until nothing is due now, and what happened is told. What failed waits for its next try, so this ends."""
    rounds = 0
    while worker.work() or pass_on(worker.catalog):
        rounds += 1
    return rounds


def notifier_of(catalog):
    from members import Members
    from notifier import Notifier
    return Notifier(Members(catalog.shards.people, catalog.clock), catalog.shards, catalog.clock)


def pass_on(catalog) -> int:
    """What the announcer and all three readers do a moment later, without Kafka between them. See test_events.py for the real ones."""
    from announcer import SENT, WAITING
    from database import Unreachable
    from events import Event
    from workflow import Workflow
    count = 0
    for shard in catalog.shards.shards:
        with suppress(Unreachable):
            while rows := shard.ask(WAITING, [500]):
                events = [Event.from_json(row["event"]) for row in rows]
                builder_of(catalog).take(events), notifier_of(catalog).tell(events), Workflow(catalog).take(events)
                with shard.writing() as db:
                    noted = db.execute(SENT, {"items": [row["item_id"] for row in rows], "numbers": [row["id"] for row in rows]}).rowcount
                count += noted
                if not noted:                       # a bucket is just moving
                    break
    return count


def in_queue(catalog) -> list[dict]:
    return sorted(in_shards(catalog, "SELECT * FROM jobs"), key=lambda job: (job["item_id"], job["kind"], job["number"]))


def move_or_finish(shards, bucket: int, to: int) -> dict:
    """On a slow computer a move can break off, and then its items may be in neither shard. As the tool tells whoever moves: run it again."""
    import move_items
    from database import Unreachable
    over = time.monotonic() + 60
    while True:
        try:
            return move_items.move(shards, bucket, to)
        except Unreachable:
            assert time.monotonic() < over, "A move could not be finished"
            time.sleep(0.1)


def counted_codes(first: int):
    codes = count(first)
    return lambda: str(next(codes))


def three_of_a_bucket(shards, items=130):
    """A catalog that begins at EQ-1001, goes on at EQ-2001 and then at EQ-3001, so some buckets have three items."""
    catalog = catalog_on(shards, items - 70)
    for start in (2000, 3000):
        with shards.people.writing() as db:
            db.execute("UPDATE counters SET last = %s WHERE name = 'items'", [start])
        fill(catalog, 35)
    return catalog


def catalog_on(shards, items=1, new_code=lambda: "4821", kind=Catalog) -> Catalog:
    """A catalog in these databases, with 300 members and some drills that are open all year."""
    with shards.people.writing() as db:
        db.execute("INSERT INTO members SELECT 'M-' || n, 'P' || n, 'p' || n || '@x', '', '', '' FROM generate_series(100, 399) n")
        db.execute("UPDATE counters SET last = 399 WHERE name = 'members'")
    catalog = kind(shards, TestClock(FRIDAY_10AM), new_code)
    fill(catalog, items)
    return catalog


def fill(catalog, items) -> None:
    for _ in range(items):
        with catalog.desk(catalog.list_item(OWNER, **DRILL)) as desk:
            desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=365))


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
