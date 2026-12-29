"""Fills a new file with a large catalog. A few hundred desks live a real past, and SQL copies them many times."""
import argparse
import random
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import storage
from clock import SystemClock, TestClock
from database import Database
from desk import LendingDesk
from main import DEMO_PASSWORD
from members import Members, hash_password
from models import Category, Item, Member
from notifier import Notifier

PATTERNS = 500              # so many items get a life of their own
THINGS = ["Tent", "Drill", "Camera", "Ladder", "Oscilloscope", "Kayak", "Sewing machine", "Lawn mower"]
AREAS = [("Ann Arbor, MI", "America/Detroit"), ("Ypsilanti, MI", "America/Detroit"), ("Chicago, IL", "America/Chicago"),
         ("Phoenix, AZ", "America/Phoenix"), ("Denver, CO", "America/Denver"), ("Oakland, CA", "America/Los_Angeles")]
OWNER, BORROWERS = "M-101", ["M-102", "M-103", "M-104"]     # in the patterns; a copy has other people


def live(desk: LendingDesk, notifier: Notifier, dice: random.Random, now: datetime, past: int) -> list:
    """Ten past reservations or so, one a day, and for some items something that goes on right now."""
    clock = desk.clock
    desk.add_window(OWNER, clock.now(), now + timedelta(days=dice.choice([5, 30, 90])))
    for n in range(past):
        if n == past - 1:
            desk.told = len(desk.activity)              # people hear only of the last one, or the file gets too big
        borrower, free_until = dice.choice(BORROWERS), clock.now() + timedelta(days=1)
        if n % 5 == 4:                                  # one in five was never answered
            desk.request_later(borrower, clock.now() + timedelta(hours=1), clock.now() + timedelta(hours=3))
        else:
            r = desk.borrow_now(borrower, clock.now() + timedelta(hours=3))
            desk.hand_over(OWNER, r.id, r.pickup_code, "Good")
            clock.advance(timedelta(hours=2))
            desk.acknowledge_return(OWNER)
            desk.inspect(OWNER, passed=True, notes="Good")
        clock.advance(free_until - clock.now())
        desk.apply_deadlines()
    soon = now + timedelta(hours=dice.randint(4, 72))
    match dice.choices(["nothing", "asked", "booked", "out", "repair", "paused", "retired"], [70, 6, 8, 8, 3, 3, 2])[0]:
        case "asked":
            desk.request_later(BORROWERS[0], soon, soon + timedelta(hours=1))
        case "booked":
            desk.approve(OWNER, desk.request_later(BORROWERS[1], soon, soon + timedelta(hours=1)).id)
        case "out":
            r = desk.borrow_now(BORROWERS[2], clock.now() + timedelta(hours=dice.randint(4, 20)))
            desk.hand_over(OWNER, r.id, r.pickup_code, "Good")
        case "repair":
            desk.send_to_maintenance(OWNER)
        case "paused":
            desk.set_paused(OWNER, True)
        case "retired":
            desk.retire(OWNER)
    notices = notifier.tell(desk)
    desk.wake_at = desk.next_moment(clock.now())
    return notices


def fill(file: Path, people: int, items: int, past: int, now: datetime) -> None:
    if file.exists():
        raise SystemExit(f"{file} exists already. Give the name of a new file.")
    dice, database = random.Random(7), Database(file)
    notifier, password = Notifier(Members(database, SystemClock())), hash_password(DEMO_PASSWORD, bytes(16))
    database.connection.execute("PRAGMA synchronous = OFF")     # if the power fails now, we fill again
    with database.writing() as db:
        for n in range(people):
            storage.insert(db, "members", storage.to_row(
                Member(f"M-{101 + n}", f"Person {n}", f"p{n}@example.com", AREAS[n % len(AREAS)][0], password)))
        patterns = min(PATTERNS, items)
        for n in range(patterns):
            clock = TestClock(now - timedelta(days=past, minutes=dice.randrange(180)))
            area, zone = AREAS[n % len(AREAS)]
            desk = LendingDesk(Item(
                display_code=f"EQ-{1001 + n}", owner_id=OWNER, name=f"{THINGS[n % len(THINGS)]} {n}",
                category=list(Category)[n % len(Category)], description="Works well, and has a case",
                accessories=["case", "charger"], condition_notes="Good", general_area=area,
                pickup_address=f"{n} Example Street", time_zone=ZoneInfo(zone)), clock, lambda: "4821")
            for notice in live(desk, notifier, dice, now, past):
                storage.add_notification(db, notice)
            storage.save(db, 1001 + n, {}, storage.rows_of(desk))
        copy(db, people, items, patterns)
    database.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def copy(db, people: int, items: int, patterns: int) -> None:
    """Item n gets all rows of pattern n % patterns, and an owner and borrowers of its own."""
    db.execute("CREATE TEMP TABLE copies (item_id INTEGER PRIMARY KEY, n INTEGER, pattern INTEGER, area TEXT, zone TEXT)")
    db.executemany("INSERT INTO copies VALUES (?, ?, ?, ?, ?)", (
        (1001 + n, n, 1001 + n % patterns, *AREAS[n * 7 % len(AREAS)]) for n in range(patterns, items)))
    db.execute("CREATE TEMP TABLE roles (item_id INTEGER, old TEXT, new TEXT, PRIMARY KEY (item_id, old)) WITHOUT ROWID")
    db.executemany("INSERT INTO roles VALUES (?, ?, ?)", (
        (1001 + n, old, f"M-{101 + (n + n // people * 17 + part * people // 4) % people}")
        for n in range(patterns, items) for part, old in enumerate([OWNER, *BORROWERS])))
    other = {                               # what differs from the pattern. Every other column is copied as it is
        "items": {"id": "c.item_id", "display_code": "'EQ-' || c.item_id", "owner_id": role("t.owner_id"),
                  "name": "rtrim(t.name, '0123456789') || c.n", "general_area": "c.area", "time_zone": "c.zone",
                  "name_folded": "lower(rtrim(t.name, '0123456789') || c.n)", "area_folded": "lower(c.area)",
                  "pickup_address": "c.n || ' Example Street'"},
        "availability": {}, "reservations": {"borrower_id": role("t.borrower_id")}, "loans": {}, "checks": {},
        "issues": {}, "activity": {"who": f"coalesce({role('t.who')}, t.who)",
                                   "record": "CASE WHEN t.record LIKE 'EQ-%' THEN 'EQ-' || c.item_id ELSE t.record END"},
        "reminders_sent": {}, "notifications": {"id": "NULL", "member_id": role("t.member_id"), "item": "'EQ-' || c.item_id"}}
    for table, columns in other.items():
        names = [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]
        values = [columns.get(name, "c.item_id" if name == "item_id" else f't."{name}"') for name in names]
        same = {"items": "t.id = c.pattern", "notifications": "t.item = 'EQ-' || c.pattern"}
        db.execute(f"""INSERT INTO {table} ({", ".join(f'"{name}"' for name in names)})
                       SELECT {", ".join(values)} FROM copies c JOIN {table} t ON {same.get(table, "t.item_id = c.pattern")}
                       ORDER BY c.item_id""")


def role(member: str) -> str:
    return f"(SELECT new FROM roles WHERE roles.item_id = c.item_id AND old = {member})"


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("file", type=Path)
    options.add_argument("--people", type=int, default=10_000)
    options.add_argument("--items", type=int, default=100_000)
    options.add_argument("--past", type=int, default=10, help="past reservations of each item")
    given = options.parse_args()
    start = time.perf_counter()
    fill(given.file, given.people, given.items, given.past, SystemClock().now().replace(second=0, microsecond=0))
    db = Database(given.file).connection
    for table in ("members", "items", "reservations", "loans", "activity", "notifications"):
        print(f"{table:<15}{db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]:>10,}")
    print(f"{given.file.stat().st_size / 1e9:.1f} GB in {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
