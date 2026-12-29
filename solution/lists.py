"""Which lines belong on a page? The database answers with one page, however long the list is. Decides nothing."""
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from sqlite3 import Connection
from zoneinfo import ZoneInfo

from clock import Clock, to_utc
from database import Database
from desk import TimeRules
from log import note
from models import NotFound, NotUnderstood, Refused
from storage import to_column

PAGE = 20                   # lines on a page
HOUR = timedelta(hours=1)
AFTER_ALL = "9"             # later than every time in the file, because those begin with a year like 2027


@dataclass(frozen=True)
class Page:
    lines: list
    next: str | None        # the place of the last line, if there are more lines after it


@dataclass(frozen=True)
class Filters:
    """What a search asks for. Text without capitals, times without a zone."""
    name: str = ""
    category: str | None = None
    area: str = ""
    start: datetime | None = None
    end: datetime | None = None
    available_now: bool = False


# --- places in a list ---------------------------------------------------------------------------

def cut(rows: list, place: Callable) -> Page:
    """We always ask for one line more than a page holds. If it came, there is a next page."""
    more = len(rows) > PAGE
    return Page(rows[:PAGE], ",".join(str(part) for part in place(rows[PAGE - 1])) if more else None)


def read_place(text: str, *kinds: Callable) -> list:
    """near,1040 -> ["near", 1040]. Anyone can write anything here, so check it."""
    try:
        return [kind(part) for kind, part in zip(kinds, text.split(","), strict=True)]
    except ValueError:
        raise NotUnderstood("That is not a place in this list.") from None


def number(text: str) -> int:
    if not text.isascii() or not text.isdigit() or len(text) > 18:       # what a column can hold
        raise ValueError
    return int(text)


def part(text: str) -> str:
    if text not in ("near", "far"):
        raise ValueError
    return text


# --- the questions --------------------------------------------------------------------------------

# How an item stands at :now, also if a deadline has passed that nobody has saved yet. The desk says the same
# in apply_deadlines, is_ready and is_open_to_requests.
STANDING = """
WITH asked AS MATERIALIZED (
    SELECT value ->> 0 AS zone, value ->> 1 AS "start", value ->> 2 AS "end", value ->> 3 AS blocked_until
    FROM json_each(:asked)),
standing AS (
    SELECT items.*,
        EXISTS (SELECT * FROM loans WHERE item_id = items.id AND closed_at IS NULL) AS on_loan,
        CASE WHEN EXISTS (SELECT * FROM loans WHERE item_id = items.id AND closed_at IS NULL
                          AND state = 'Return claimed' AND return_claimed_at <= :claimed_by)
             THEN 'Missing' ELSE state END AS state_now,
        EXISTS (SELECT * FROM issues WHERE item_id = items.id AND type = 'damage' AND outcome IS NULL) AS damaged
    FROM items),
lines AS (
    SELECT *, state_now = 'In service' AND NOT on_loan AS ready,
        state_now IN ('In service', 'Awaiting inspection') AND NOT paused AND NOT damaged AS open_to_requests
    FROM standing)
"""
SEARCH = STANDING + """
SELECT * FROM lines
WHERE state <> 'Retired' AND instr(name_folded, :name) AND instr(area_folded, :area)
  AND (:category IS NULL OR category = :category)
  AND id > :last AND area_folded {same_area} :near {time}
ORDER BY id LIMIT :count
"""
READY = "AND ready"
FREE = """
  AND open_to_requests AND EXISTS (SELECT * FROM asked WHERE zone = lines.time_zone
      AND EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'window'
                  AND a."start" <= asked."start" AND asked."end" <= a."end")
      AND NOT EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'owner block'
                      AND a."start" < asked."end" AND asked."start" < a."end")
      AND NOT EXISTS (SELECT * FROM reservations r WHERE item_id = lines.id AND state IN ('Confirmed', 'Fulfilled')
                      AND r."start" < asked.blocked_until AND asked."start" < r.blocked_until
                      AND (state = 'Fulfilled' OR pickup_deadline > :now)))"""

# Every record of which this member is the borrower.
MY_RECORDS = """
WITH mine(item_id, record) AS (
    SELECT item_id, id FROM reservations WHERE borrower_id = :who
    UNION ALL
    SELECT l.item_id, l.id FROM reservations r JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
        WHERE r.borrower_id = :who
    UNION ALL
    SELECT i.item_id, i.id FROM reservations r JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
        JOIN issues i ON i.item_id = l.item_id AND i.loan_id = l.id WHERE r.borrower_id = :who)
"""
ACTIVITY = MY_RECORDS + """
SELECT a.*, items.display_code, items.time_zone, coalesce(members.name, a.who) AS name
FROM activity a JOIN items ON items.id = a.item_id LEFT JOIN members ON members.id = a.who
WHERE a.item_id IN ({items}) AND (items.owner_id = :who OR (a.item_id, a.record) IN mine)
  AND (a.at, a.item_id, a.id) < (:at, :item, :id)
ORDER BY a.at DESC, a.item_id DESC, a.id DESC LIMIT :count
"""
MY_ITEMS = "SELECT id FROM items WHERE owner_id = :who UNION SELECT item_id FROM mine"
ONE_ITEM = "SELECT id FROM items WHERE display_code = :code"

PAST = """
SELECT coalesce(l.id, r.id) AS id, coalesce(l.state, r.state) AS state, r.end_reason, l.closed_at, r."start", r."end",
       r.item_id, r.id AS reservation, r.borrower_id = :who AS mine, members.name AS borrower,
       items.display_code, items.name AS item_name, items.time_zone
FROM reservations r JOIN items ON items.id = r.item_id JOIN members ON members.id = r.borrower_id
     LEFT JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
WHERE r.rowid IN (SELECT rowid FROM reservations WHERE borrower_id = :who
                  UNION SELECT r.rowid FROM items JOIN reservations r ON r.item_id = items.id WHERE owner_id = :who)
  AND (r.end_reason IS NOT NULL OR l.closed_at IS NOT NULL)
  AND (r."start", r.item_id, r.id) < (:start, :item, :id)
ORDER BY r."start" DESC, r.item_id DESC, r.id DESC LIMIT :count
"""


class Lists:
    def __init__(self, database: Database, clock: Clock, rules: TimeRules = TimeRules()):
        self.database = database
        self.clock = clock
        self.rules = rules

    def search(self, filters: Filters, near: str, after: str | None = None) -> Page:
        """Items in the area near come first, the oldest listing first."""
        where, last = read_place(after, part, number) if after else ("near", 0)
        now = self.clock.now()
        time = (READY + FREE if filters.available_now else FREE if filters.start else "")
        rows = []
        with self.database.reading() as db:
            values = {"name": filters.name, "category": filters.category, "area": filters.area, "near": near,
                      "now": to_column(now), "claimed_by": to_column(now - self.rules.return_answer),
                      "asked": json.dumps(self._periods(db, filters, now) if time else [])}
            for name, same_area in ("near", "="), ("far", "<>"):
                if where == name and len(rows) <= PAGE:
                    rows += db.execute(SEARCH.format(same_area=same_area, time=time),
                                       values | {"last": last, "count": PAGE + 1 - len(rows)}).fetchall()
                    where, last = "far", 0
        note("searched", lines=len(rows))
        return cut(rows, lambda row: ("near" if row["area_folded"] == near else "far", row["id"]))

    def _periods(self, db: Connection, filters: Filters, now: datetime) -> list[tuple[str, str, str, str]]:
        """2 PM is another moment in Detroit than in Chicago, so work out the period once for every zone."""
        found = []
        for zone, in db.execute("SELECT DISTINCT time_zone FROM items"):
            try:
                start, end = (to_utc(t.replace(tzinfo=ZoneInfo(zone))) if t else None for t in (filters.start, filters.end))
            except Refused:
                continue                # the clocks there skip that time, so nothing can be free then
            if filters.available_now:
                start, end = now, end or now + HOUR
            if now <= start < end and (filters.available_now or now < start):
                found.append((zone, *map(to_column, (start, end, end + self.rules.inspection_buffer))))
        return found

    def equipment(self, who: str, after: str | None = None) -> Page:
        """The codes of a member's items, the newest first, so that what you just listed is on the first page."""
        [last] = read_place(after, number) if after else [2**62]
        rows = self._all("SELECT id, display_code FROM items WHERE owner_id = :who AND id < :last"
                         " ORDER BY id DESC LIMIT :count", who=who, last=last)
        return cut(rows, lambda row: [row["id"]])

    def activity(self, who: str, code: str | None = None, after: str | None = None) -> Page:
        """What happened to this member's items and borrowings, or to one item. The newest first."""
        if code and not self._codes("display_code = :who", code):
            raise NotFound("There is no item {}.", typed=code)
        at, item, id = read_place(after, str, number, number) if after else (AFTER_ALL, 0, 0)
        rows = self._all(ACTIVITY.format(items=ONE_ITEM if code else MY_ITEMS),
                         who=who, code=code, at=at, item=item, id=id)
        return cut(rows, lambda row: (row["at"], row["item_id"], row["id"]))

    def past(self, who: str, after: str | None = None) -> Page:
        """Closed loans, and reservations that ended without one. The one that started last comes first."""
        start, item, id = read_place(after, str, number, str) if after else (AFTER_ALL, 0, "")
        rows = self._all(PAST, who=who, start=start, item=item, id=id)
        return cut(rows, lambda row: (row["start"], row["item_id"], row["reservation"]))

    # These lists are short, because their lines go away by themselves. The desk still has the last word on each item.

    def borrowing(self, who: str) -> list[str]:
        return self._codes("""id IN (SELECT item_id FROM reservations r WHERE borrower_id = :who
            AND (state IN ('Pending', 'Confirmed') OR EXISTS (SELECT * FROM loans WHERE item_id = r.item_id
                                                              AND reservation_id = r.id AND closed_at IS NULL)))""", who)

    def requests(self, who: str) -> list[str]:
        return self._codes("owner_id = :who AND EXISTS"
                           " (SELECT * FROM reservations WHERE item_id = items.id AND state = 'Pending')", who)

    def disputes(self) -> list[str]:
        """Also returns that nobody answered: their 48 hours may have passed since the last sweep."""
        return self._codes("id IN (SELECT item_id FROM loans WHERE closed_at IS NULL"
                           " AND state IN ('Disputed', 'Return claimed'))")

    def _codes(self, where: str, who: str | None = None) -> list[str]:
        rows = self.database.connection.execute(f"SELECT display_code FROM items WHERE {where} ORDER BY id", {"who": who})
        codes = [code for code, in rows]
        note("searched", lines=len(codes))
        return codes

    def _all(self, question: str, **values) -> list:
        rows = self.database.connection.execute(question, values | {"count": PAGE + 1}).fetchall()
        note("searched", lines=len(rows))
        return rows
