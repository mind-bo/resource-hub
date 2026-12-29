"""Turns the desk of one item into rows, and rows into a desk. Decides nothing."""
import re
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import datetime
from functools import cache
from pathlib import Path
from types import NoneType
from typing import Any, get_args, get_type_hints
from zoneinfo import ZoneInfo

from psycopg import Connection

from clock import Clock
from desk import LendingDesk, TimeRules
from models import (ActivityEntry, Answer, AvailabilityPeriod, ConditionCheck, FirstResult, Issue, Item,
                    Loan, NotFound, Notification, Reservation)

HERE = Path(__file__).parent

# The lists of a desk. Each has a table of the same name, and each field a column of the same name.
RECORDS = {"availability": AvailabilityPeriod, "reservations": Reservation, "loans": Loan,
           "checks": ConditionCheck, "issues": Issue, "activity": ActivityEntry}
COUNTS = ("windows_added", "blocks_added", "told")      # numbers of the desk, kept in the item's row

type Row = dict[str, Any]                               # column -> value
type Rows = dict[tuple, Row]                            # (table, key...) -> row


def to_column(value: Any) -> Any:
    """Postgres knows moments, lists, and True and False by itself. Only a time zone needs help."""
    return value.key if isinstance(value, ZoneInfo) else value


AS_IT_IS = (datetime, list[str])            # everything else is made from its text or number, such as ReservationState


def to_row(record: Any) -> Row:
    return {f.name: to_column(getattr(record, f.name)) for f in fields(record)}


@cache
def readers(kind: type) -> dict[str, Callable[[Any], Any]]:
    """How to read each column. The type of the field says it: str, ReservationState, datetime | None."""
    found = {}
    for name, hint in get_type_hints(kind).items():
        [plain] = {hint} if NoneType not in get_args(hint) else set(get_args(hint)) - {NoneType}
        found[name] = (lambda value: value) if plain in AS_IT_IS else plain
    return found


def from_row(kind: type, row: Row) -> Any:
    return kind(**{name: None if row[name] is None else read(row[name]) for name, read in readers(kind).items()})


def rows_of(desk: LendingDesk) -> Rows:
    """Every row this desk should have."""
    rows = {("items",): to_row(desk.item) | {name: getattr(desk, name) for name in COUNTS} | {
        "name_folded": desk.item.name.casefold(), "area_folded": desk.item.general_area.casefold()}}
    for table in RECORDS:
        for number, record in enumerate(getattr(desk, table), start=1):
            row = to_row(record)
            row.setdefault("id", number)            # only activity entries have no ID of their own
            rows[table, row["id"]] = row
    for (actor, key), first in desk.first_results.items():
        rows["first_results", actor, key] = {"actor": actor, "key": key, "asked": first.asked} | to_row(first.answer)
    for type_, record in desk.reminded:
        rows["reminders_sent", type_, record] = {"type": type_, "record": record}
    for reservation, step in desk.steps.items():
        rows["processes", reservation] = {"id": reservation, "step": step}
    return rows


def number_of(id: str | int) -> tuple[int, str]:
    """Sorts R-2 before R-10. Activity entries have only a number."""
    return len(str(id)), str(id)


def item_number(code: str) -> int:
    """EQ-1001 -> 1001, which also says where the item lives."""
    if not (found := re.fullmatch(r"EQ-([1-9][0-9]{0,8})", code, re.ASCII)):
        raise NotFound("There is no item {}.", typed=code)
    return int(found[1])


def load(db: Connection, code: str, clock: Clock, new_code: Callable[[], str], rules: TimeRules,
         to_change: bool = False) -> tuple[LendingDesk, int]:
    """The desk of one item, as it was saved, and the ID of the item. To change it, wait until nobody else does."""
    item = db.execute(f"SELECT * FROM items WHERE display_code = %s {'FOR UPDATE' if to_change else ''}", (code,)).fetchone()
    if item is None:
        raise NotFound("There is no item {}.", typed=code)
    desk = LendingDesk(from_row(Item, item), clock, new_code, rules)
    for name in COUNTS:
        setattr(desk, name, item[name])
    with db.pipeline():                     # send every question at once, and then read the answers
        found = {table: db.execute(f"SELECT * FROM {table} WHERE item_id = %s", (item["id"],))
                 for table in (*RECORDS, "first_results", "reminders_sent", "processes")}
        look = db.execute("SELECT due FROM jobs WHERE item_id = %s AND kind = 'look'", (item["id"],))
        found = {table: answer.fetchall() for table, answer in found.items()}
    desk.wake_at = next((job["due"] for job in look), None)
    for table, kind in RECORDS.items():
        rows = sorted(found[table], key=lambda row: number_of(row["id"]))
        setattr(desk, table, [from_row(kind, row) for row in rows])
    for row in found["first_results"]:
        desk.first_results[row["actor"], row["key"]] = FirstResult(row["asked"], Answer(row["status"], row["body"]))
    for row in found["reminders_sent"]:
        desk.reminded.add((row["type"], row["record"]))
    desk.steps = {row["id"]: row["step"] for row in found["processes"]}
    return desk, item["id"]


def save(db: Connection, item_id: int, before: Rows, after: Rows) -> None:
    """Write the rows that are new or changed since the desk was loaded, and nothing else."""
    for place, row in after.items():
        table = place[0]
        if place not in before:
            insert(db, table, {"id" if table == "items" else "item_id": item_id} | row)
        elif row != before[place]:
            changed = {name: value for name, value in row.items() if value != before[place][name]}
            where = "id = %s" if table == "items" else "item_id = %s AND id = %s"
            db.execute(f"UPDATE {table} SET {', '.join(f'"{name}" = %s' for name in changed)} WHERE {where}",
                       (*changed.values(), item_id, *place[1:]))
    for table, record_id in before.keys() - after.keys():       # only a window or a block can go away
        db.execute(f"DELETE FROM {table} WHERE item_id = %s AND id = %s", (item_id, record_id))


def insert(db: Connection, table: str, row: Row) -> None:
    names = ", ".join(f'"{name}"' for name in row)
    db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join(['%s'] * len(row))})", tuple(row.values()))


def next_number(db: Connection, name: str, step: int = 1) -> int:
    """1, 2, 3, ... The row stays locked until the commit, so whoever reads number 7 can read all before it."""
    return db.execute("INSERT INTO counters VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET last = counters.last + excluded.last"
                      " RETURNING last", (name, step)).fetchone()["last"]


def count_events(db: Connection, who: str, count: int) -> None:
    """This member caused so many more events in this shard. The number reaches the replica together with the change, see replica.py.
    It comes after the item in every transaction, so nobody waits in a circle."""
    next_number(db, f"changes of {who}", count)


def add_notifications(db: Connection, item_id: int, notices: list[Notification]) -> list[Notification]:
    """Returns them with their numbers, counted for each item, which we have to ourselves. They live with the item, also when it moves."""
    numbered = []
    if notices:
        [last] = db.execute("SELECT coalesce(max(id), 0) AS last FROM notifications WHERE item_id = %s", (item_id,)).fetchone().values()
        for number, notice in enumerate(notices, start=last + 1):
            insert(db, "notifications", to_row(notice) | {"item_id": item_id, "id": number})
            numbered.append(replace(notice, id=number))
    return numbered
