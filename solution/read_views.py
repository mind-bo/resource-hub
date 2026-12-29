"""The ready-made lists: search, next free slot, My borrowing, My equipment and Incoming requests. The builder writes the lines, and
whoever reads finds them as the screen wants them. They may be a moment old, so they never decide."""
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg import Connection

from clock import Clock
from database import Unreachable, ViewsDatabase
from desk import LendingDesk, whole_minute
from lists import PAGE, Filters, Page, cut, number, part, periods, read_place
from log import note
from models import PeriodKind
from storage import number_of

PARTLY = "views are not complete"           # a row with this name in counters, as long as that is so

type Rows = dict[str, list[dict]]           # table -> its rows

SEARCH = """
SELECT item_id, owner_id, area_folded, line, calendar FROM items
WHERE listed AND item_id > %(last)s AND area_folded {same_area} %(near)s {more}
ORDER BY item_id LIMIT %(count)s"""
# Only what a search really asks for goes into the question.
NAME = "AND strpos(name_folded, %(name)s) > 0"
AREA = "AND strpos(area_folded, %(area)s) > 0"
CATEGORY = "AND category = %(category)s"
READY = "AND ready"
FREE = "AND open_to_requests AND item_id IN (SELECT item_id FROM free WHERE {any_zone})"


@contextmanager
def complete(database: ViewsDatabase) -> Iterator[Connection]:
    """Several questions about one moment, at which the views are whole. While they are being made, it is as if they were away."""
    with database.reading() as db:
        if db.execute("SELECT * FROM counters WHERE name = %s", [PARTLY]).fetchone():
            raise Unreachable(database.name)
        yield db


# Which time zones are there? The index leads from one to the next, so this takes as many steps as there are zones, not items.
ZONES = """
WITH RECURSIVE zones AS (
    SELECT min(time_zone) AS time_zone FROM items
    UNION ALL
    SELECT (SELECT min(time_zone) FROM items WHERE time_zone > zones.time_zone) FROM zones WHERE time_zone IS NOT NULL)
SELECT time_zone FROM zones WHERE time_zone IS NOT NULL"""


def free_periods(desk: LendingDesk, at: datetime) -> Iterator[tuple[datetime, datetime]]:
    """What is left of each window without the owner's blocks and the promised times. A borrowing also needs its buffer before the next
    promise, so each free period ends that much earlier. Then a time is free if one of these periods holds it, and that is all to ask."""
    taken = sorted([(p.start, p.end) for p in desk.availability if p.kind is PeriodKind.OWNER_BLOCK]
                   + [(r.start - desk.rules.inspection_buffer, r.blocked_until) for r in desk.reservations if r.blocks_calendar])
    for window in desk.availability:
        if window.kind is PeriodKind.WINDOW and window.end > at:
            begin = window.start
            for start, end in [*taken, (window.end, window.end)]:
                if begin < (until := min(start, window.end)) and until > at:
                    yield begin, until
                begin = max(begin, end)


def week(row: dict, start: datetime | None, now: datetime) -> list[dict]:
    """Seven days of the calendar, from the day that was asked for or from today. When, and never which reservation: anybody may read this."""
    first = (start or now.astimezone(ZoneInfo(row["line"]["time_zone"]))).date()
    begin, end = first.isoformat(), (first + timedelta(days=7)).isoformat()
    return [{name: period[name] for name in ("what", "start", "end")} for period in row["calendar"]
            if period["start"] < end and period["end"] > begin and datetime.fromisoformat(period["end"]) > now]


def first_fit(periods: list[tuple[datetime, datetime]], start: datetime, length: timedelta) -> tuple[datetime, datetime] | None:
    """The first time of this length, from start on, that one of these free periods holds."""
    begins = [begin for first, last in periods if (begin := whole_minute(max(first, start))) + length <= last]
    return (min(begins), min(begins) + length) if begins else None


class ReadViews:
    def __init__(self, database: ViewsDatabase, clock: Clock):
        self.database = database
        self.clock = clock

    # --- for the builder ---

    def replace(self, rows: Rows) -> None:
        """All lines of some items at once. An older line never takes the place of a newer one, however late it comes."""
        columns = [name for name in rows["items"][0] if name != "item_id"]
        with self.database.writing() as db:
            newer = [row["item_id"] for row in db.execute(
                "INSERT INTO items SELECT * FROM jsonb_populate_recordset(NULL::items, %s) ORDER BY item_id ON CONFLICT (item_id) DO UPDATE SET "
                + ", ".join(f"{name} = excluded.{name}" for name in columns) + " WHERE items.version <= excluded.version RETURNING item_id",
                [json.dumps(rows["items"])])]
            for table in ("free", "borrowings"):
                db.execute(f"DELETE FROM {table} WHERE item_id = ANY(%s)", [newer])
                db.execute(f"INSERT INTO {table} SELECT * FROM jsonb_populate_recordset(NULL::{table}, %s) WHERE item_id = ANY(%s)",
                           [json.dumps(rows[table]), newer])
        note("built", items=len(rows["items"]), new=len(newer))

    def clear(self) -> None:
        """Everything goes, and the mark that they are not complete is there again. See views.sql."""
        self.database.start_again()

    def is_complete(self) -> bool:
        return not self.database.ask("SELECT * FROM counters WHERE name = %s", [PARTLY])

    def now_complete(self, yes: bool = True) -> None:
        with self.database.writing() as db:
            db.execute("DELETE FROM counters WHERE name = %s" if yes else "INSERT INTO counters VALUES (%s, 0) ON CONFLICT DO NOTHING", [PARTLY])

    # --- for everybody else ---

    def search(self, filters: Filters, near: str, after: str | None = None) -> tuple[list, str | None]:
        """Items in the area near come first, the oldest listing first. The same places as in lists.py, so a walk can change between the two."""
        where, last = read_place(after, part, number) if after else ("near", 0)
        now, rows = self.clock.now(), []
        with complete(self.database) as db:
            more, values = self._asked(db, filters, now)
            for name, same_area in ("near", "="), ("far", "<>"):
                if where == name and len(rows) <= PAGE:
                    rows += db.execute(SEARCH.format(same_area=same_area, more=more), values | {"near": near, "last": last, "count": PAGE + 1 - len(rows)},
                                       prepare=False).fetchall()        # so the database plans for these values: nearly all items fit, or none
                    where, last = "far", 0
        note("searched", lines=len(rows))
        page = cut(rows, lambda row: ("near" if row["area_folded"] == near else "far", row["item_id"]))
        return [(row["owner_id"], row["line"] | {"calendar": week(row, filters.start, now)}) for row in page.lines], page.next

    def _asked(self, db: Connection, f: Filters, now: datetime) -> tuple[str, dict]:
        """The conditions of this search, and their values. For a time, each zone has a period of its own."""
        more = [part for wanted, part in [(f.name, NAME), (f.area, AREA), (f.category, CATEGORY), (f.available_now, READY)] if wanted]
        values = {"name": f.name, "area": f.area, "category": f.category}
        if f.available_now or f.start:
            zones = [row["time_zone"] for row in db.execute(ZONES)]
            each = []
            for n, (zone, period) in enumerate(periods(f, now, zones).items()):
                each.append(f"time_zone = %(zone{n})s AND during @> tstzrange(%(start{n})s, %(end{n})s)")
                values |= {f"zone{n}": zone, f"start{n}": period[0], f"end{n}": period[1]}
            more.append(FREE.format(any_zone=" OR ".join(each) or "FALSE"))
        return "\n  ".join(more), values

    def free(self, item_id: int) -> tuple[ZoneInfo, bool, list] | None:
        """None if the views do not know the item, or do not know how it is by now."""
        with complete(self.database) as db:
            item = db.execute("SELECT time_zone, open_to_requests, good_until FROM items WHERE item_id = %s", [item_id]).fetchone()
            rows = db.execute("SELECT lower(during) AS start, upper(during) AS until FROM free WHERE item_id = %s", [item_id]).fetchall()
        if item and not self._run_out([item]):
            return ZoneInfo(item["time_zone"]), item["open_to_requests"], [(row["start"], row["until"]) for row in rows]

    def equipment(self, who: str, after: str | None = None) -> Page | None:
        """A member's items, the newest first."""
        [last] = read_place(after, number) if after else [2**62]
        with complete(self.database) as db:
            rows = db.execute("SELECT * FROM items WHERE owner_id = %s AND item_id < %s ORDER BY item_id DESC LIMIT %s",
                              [who, last, PAGE + 1]).fetchall()
        if self._run_out(rows):
            return None
        now = self.clock.now()
        for row in rows:                                    # a window that is over goes away without an event
            row["calendar"] = [period for period in row["calendar"] if datetime.fromisoformat(period["end"]) > now]
        return cut(rows, lambda row: (row["item_id"],))

    def borrowing(self, who: str) -> list[dict] | None:
        return self._open("borrower_id = %s", who)

    def requests(self, who: str) -> list[dict] | None:
        rows = self._open("owner_id = %s AND state = 'Pending'", who)
        return rows and sorted(rows, key=lambda row: row["line"]["approval_deadline"])

    def _open(self, whose: str, who: str) -> list[dict] | None:
        with complete(self.database) as db:
            rows = db.execute("SELECT borrowings.*, good_until, item_state FROM borrowings"
                              " JOIN (SELECT item_id, good_until, line ->> 'state' AS item_state FROM items) items USING (item_id)"
                              f" WHERE {whose}", [who]).fetchall()
        return None if self._run_out(rows) else sorted(rows, key=lambda row: (row["item_id"], number_of(row["record"])))

    def _run_out(self, rows: list[dict]) -> bool:
        """Has time changed one of these lines since its last event? Then it needs its desk."""
        now = self.clock.now() if rows else None
        return any(row["good_until"] and row["good_until"] <= now for row in rows)
