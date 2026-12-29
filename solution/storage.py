"""Turns the desk of one item into rows, and rows into a desk. Decides nothing."""
import json
from collections.abc import Callable
from dataclasses import fields
from datetime import UTC, datetime
from functools import cache
from sqlite3 import Connection, Row
from types import NoneType
from typing import Any, get_args, get_type_hints
from zoneinfo import ZoneInfo

from clock import Clock
from desk import LendingDesk, TimeRules
from models import (ActivityEntry, Answer, AvailabilityPeriod, ConditionCheck, FirstResult, Issue, Item,
                    Loan, NotFound, Notification, Reservation)

# The lists of a desk. Each has a table of the same name, and each field a column of the same name.
RECORDS = {"availability": AvailabilityPeriod, "reservations": Reservation, "loans": Loan,
           "checks": ConditionCheck, "issues": Issue, "activity": ActivityEntry}
COUNTS = ("windows_added", "blocks_added", "told")      # numbers of the desk, kept in the item's row

type Rows = dict[tuple, dict[str, Any]]                 # (table, key...) -> column -> value


def to_column(value: Any) -> Any:
    match value:
        case datetime():
            return value.astimezone(UTC).isoformat(timespec="microseconds")
        case list():
            return json.dumps(value)
        case ZoneInfo():
            return value.key
        case _:
            return value                    # text (a state too), a number, True or False, or None


FROM_COLUMN = {datetime: datetime.fromisoformat, list[str]: json.loads}


def to_row(record: Any) -> dict[str, Any]:
    return {f.name: to_column(getattr(record, f.name)) for f in fields(record)}


@cache
def readers(kind: type) -> dict[str, Callable[[Any], Any]]:
    """How to read each column. The type of the field says it: str, ReservationState, datetime | None."""
    found = {}
    for name, hint in get_type_hints(kind).items():
        [plain] = {hint} if NoneType not in get_args(hint) else set(get_args(hint)) - {NoneType}
        found[name] = FROM_COLUMN.get(plain, plain)
    return found


def from_row(kind: type, row: Row) -> Any:
    return kind(**{name: None if row[name] is None else read(row[name]) for name, read in readers(kind).items()})


def rows_of(desk: LendingDesk) -> Rows:
    """Every row this desk should have."""
    rows = {("items",): to_row(desk.item) | {name: getattr(desk, name) for name in COUNTS} | {
        "name_folded": desk.item.name.casefold(), "area_folded": desk.item.general_area.casefold(),
        "wake_at": to_column(desk.wake_at)}}
    for table in RECORDS:
        for number, record in enumerate(getattr(desk, table), start=1):
            row = to_row(record)
            row.setdefault("id", number)            # only activity entries have no ID of their own
            rows[table, row["id"]] = row
    for (actor, key), first in desk.first_results.items():
        rows["first_results", actor, key] = {"actor": actor, "key": key, "asked": first.asked} | to_row(first.answer)
    for type_, record in desk.reminded:
        rows["reminders_sent", type_, record] = {"type": type_, "record": record}
    return rows


def load(db: Connection, code: str, clock: Clock, new_code: Callable[[], str], rules: TimeRules) -> tuple[LendingDesk, int]:
    """The desk of one item, as it was saved, and the ID of the item."""
    item = db.execute("SELECT * FROM items WHERE display_code = ?", (code,)).fetchone()
    if item is None:
        raise NotFound("There is no item {}.", typed=code)
    desk = LendingDesk(from_row(Item, item), clock, new_code, rules)
    for name in COUNTS:
        setattr(desk, name, item[name])
    desk.wake_at = item["wake_at"] and datetime.fromisoformat(item["wake_at"])
    for table, kind in RECORDS.items():
        found = db.execute(f"SELECT * FROM {table} WHERE item_id = ? ORDER BY length(id), id", (item["id"],))
        setattr(desk, table, [from_row(kind, row) for row in found])        # R-2 comes before R-10
    for row in db.execute("SELECT * FROM first_results WHERE item_id = ?", (item["id"],)):
        desk.first_results[row["actor"], row["key"]] = FirstResult(row["asked"], Answer(row["status"], row["body"]))
    for row in db.execute("SELECT * FROM reminders_sent WHERE item_id = ?", (item["id"],)):
        desk.reminded.add((row["type"], row["record"]))
    return desk, item["id"]


def save(db: Connection, item_id: int, before: Rows, after: Rows) -> None:
    """Write the rows that are new or changed since the desk was loaded, and nothing else."""
    for place, row in after.items():
        table = place[0]
        if place not in before:
            insert(db, table, {"id" if table == "items" else "item_id": item_id} | row)
        elif row != before[place]:
            changed = {name: value for name, value in row.items() if value != before[place][name]}
            where = "id = ?" if table == "items" else "item_id = ? AND id = ?"
            db.execute(f"UPDATE {table} SET {', '.join(f'"{name}" = ?' for name in changed)} WHERE {where}",
                       (*changed.values(), item_id, *place[1:]))
    for table, record_id in before.keys() - after.keys():       # only a window or a block can go away
        db.execute(f"DELETE FROM {table} WHERE item_id = ? AND id = ?", (item_id, record_id))


def insert(db: Connection, table: str, row: dict[str, Any]) -> None:
    names = ", ".join(f'"{name}"' for name in row)
    db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


def add_notification(db: Connection, notice: Notification) -> None:
    insert(db, "notifications", to_row(notice) | {"id": None})      # the database counts them
