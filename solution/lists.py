"""Which lines belong on a page? Each shard answers with one page at most, however long the list is. Decides nothing."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from clock import Clock, to_utc
from database import Database
from desk import TimeRules
from log import note
from models import NotUnderstood, Refused

PAGE = 20                   # lines on a page
HOUR = timedelta(hours=1)
AFTER_ALL = datetime.max.replace(tzinfo=UTC)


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


def moment(text: str) -> datetime:
    at = datetime.fromisoformat(text)
    if at.tzinfo is None:                   # 2 PM where?
        raise ValueError
    return at


def part(text: str) -> str:
    if text not in ("near", "far"):
        raise ValueError
    return text


def periods(filters: Filters, now: datetime, zones: list[str]) -> dict[str, tuple[datetime, datetime]]:
    """2 PM is another moment in Detroit than in Chicago, so work out the period once for every zone."""
    found = {}
    for zone in zones:
        try:
            start, end = (to_utc(t.replace(tzinfo=ZoneInfo(zone))) if t else None for t in (filters.start, filters.end))
        except Refused:
            continue                    # the clocks there skip that time, so nothing can be free then
        if filters.available_now:
            start, end = now, end or now + HOUR
        if now <= start < end and (filters.available_now or now < start):
            found[zone] = start, end
    return found


# --- the questions --------------------------------------------------------------------------------

# How an item stands at %(now)s, also if a deadline has passed that nobody has saved yet. The desk says the same
# in apply_deadlines, is_ready and is_open_to_requests.
SEARCH = """
WITH standing AS (
    SELECT items.*, open.id IS NOT NULL AS on_loan,
        CASE WHEN open.state = 'Return claimed' AND return_claimed_at <= %(claimed_by)s
             THEN 'Missing' ELSE items.state END AS state_now,
        EXISTS (SELECT * FROM issues WHERE item_id = items.id AND type = 'damage' AND outcome IS NULL) AS damaged
    FROM items LEFT JOIN loans open ON open.item_id = items.id AND open.closed_at IS NULL),
lines AS (
    SELECT *, state_now = 'In service' AND NOT on_loan AS ready,
        state_now IN ('In service', 'Awaiting inspection') AND NOT paused AND NOT damaged AS open_to_requests
    FROM standing)
SELECT * FROM lines
WHERE state <> 'Retired' AND id > %(last)s AND area_folded {same_area} %(near)s {more}
ORDER BY id LIMIT %(count)s
"""
# What a search asks for besides. Only what it really asks for goes into the question, or the database plans badly.
NAME = "AND strpos(name_folded, %(name)s) > 0"
AREA = "AND strpos(area_folded, %(area)s) > 0"
CATEGORY = "AND category = %(category)s"
READY = "AND ready"
FREE = """
  AND open_to_requests AND EXISTS (
      SELECT * FROM (SELECT (%(asked)s::jsonb -> time_zone ->> 0)::timestamptz AS "start",
                            (%(asked)s::jsonb -> time_zone ->> 1)::timestamptz AS "end",
                            (%(asked)s::jsonb -> time_zone ->> 2)::timestamptz AS blocked_until) AS asked
      WHERE EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'window'
                    AND a."start" <= asked."start" AND asked."end" <= a."end")
      AND NOT EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'owner block'
                      AND a."start" < asked."end" AND asked."start" < a."end")
      AND NOT EXISTS (SELECT * FROM reservations r WHERE item_id = lines.id AND state IN ('Confirmed', 'Fulfilled')
                      AND r."start" < asked.blocked_until AND asked."start" < r.blocked_until
                      AND (state = 'Fulfilled' OR pickup_deadline > %(now)s)))"""

# Every record of which this member is the borrower.
MY_RECORDS = """
WITH mine(item_id, record) AS (
    SELECT item_id, id FROM reservations WHERE borrower_id = %(who)s
    UNION ALL
    SELECT l.item_id, l.id FROM reservations r JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
        WHERE r.borrower_id = %(who)s
    UNION ALL
    SELECT i.item_id, i.id FROM reservations r JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
        JOIN issues i ON i.item_id = l.item_id AND i.loan_id = l.id WHERE r.borrower_id = %(who)s)
"""
ACTIVITY = MY_RECORDS + """
SELECT a.*, items.display_code, items.time_zone
FROM activity a JOIN items ON items.id = a.item_id
WHERE a.item_id IN ({items}) AND (items.owner_id = %(who)s OR (a.item_id, a.record) IN (SELECT * FROM mine))
  AND (a.at, a.item_id, a.id) < (%(at)s, %(item)s, %(id)s)
ORDER BY a.at DESC, a.item_id DESC, a.id DESC LIMIT %(count)s
"""
MY_ITEMS = "SELECT id FROM items WHERE owner_id = %(who)s UNION SELECT item_id FROM mine"
ONE_ITEM = "SELECT id FROM items WHERE display_code = %(code)s"

PAST = """
SELECT coalesce(l.id, r.id) AS id, coalesce(l.state, r.state) AS state, r.end_reason, l.closed_at, r."start", r."end",
       r.item_id, r.id AS reservation, r.borrower_id, r.borrower_id = %(who)s AS mine,
       items.display_code, items.name AS item_name, items.time_zone
FROM reservations r JOIN items ON items.id = r.item_id
     LEFT JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
WHERE (r.item_id, r.id) IN (SELECT item_id, id FROM reservations WHERE borrower_id = %(who)s
                            UNION SELECT r.item_id, r.id FROM items JOIN reservations r ON r.item_id = items.id
                                  WHERE owner_id = %(who)s)
  AND (r.end_reason IS NOT NULL OR l.closed_at IS NOT NULL)
  AND (r."start", r.item_id, r.id COLLATE "C") < (%(start)s, %(item)s, %(id)s)
ORDER BY r."start" DESC, r.item_id DESC, r.id COLLATE "C" DESC LIMIT %(count)s
"""


class Lists:
    """The lists of one shard: of each, the first lines after a place, and one line more than a page holds."""

    def __init__(self, database: Database, clock: Clock, rules: TimeRules = TimeRules()):
        self.database = database
        self.clock = clock
        self.rules = rules

    def at_one_moment[T](self, ask: Callable[["Lists"], T]) -> tuple[T, list[int]]:
        """What ask finds, and the buckets that this shard had at that same moment."""
        with self.database.reading() as db:
            ours = db.execute("SELECT array_agg(bucket) AS buckets FROM buckets WHERE moving_to IS NULL").fetchone()
            return ask(self), ours["buckets"] or []

    def search(self, filters: Filters, near: str, after: str | None = None) -> list:
        """Items in the area near come first, the oldest listing first."""
        where, last = read_place(after, part, number) if after else ("near", 0)
        now = self.clock.now()
        more = "\n  ".join(part for wanted, part in [
            (filters.name, NAME), (filters.area, AREA), (filters.category, CATEGORY),
            (filters.available_now, READY), (filters.available_now or filters.start, FREE)] if wanted)
        rows = []
        values = {"name": filters.name, "category": filters.category, "area": filters.area, "near": near,
                  "now": now, "claimed_by": now - self.rules.return_answer,
                  "asked": Jsonb(self._asked(filters, now) if FREE in more else {})}
        for name, same_area in ("near", "="), ("far", "<>"):
            if where == name and len(rows) <= PAGE:
                rows += self.database.ask(SEARCH.format(same_area=same_area, more=more),
                                          values | {"last": last, "count": PAGE + 1 - len(rows)})
                where, last = "far", 0
        note("searched", lines=len(rows))
        return rows

    def _asked(self, filters: Filters, now: datetime) -> dict[str, list[str]]:
        zones = [row["time_zone"] for row in self.database.ask("SELECT DISTINCT time_zone FROM items")]
        return {zone: [t.isoformat() for t in (start, end, end + self.rules.inspection_buffer)]
                for zone, (start, end) in periods(filters, now, zones).items()}

    def equipment(self, who: str, after: str | None = None) -> list:
        """A member's items, the newest first, so that what you just listed is on the first page."""
        [last] = read_place(after, number) if after else [2**62]
        return self._all("SELECT id, display_code FROM items WHERE owner_id = %(who)s AND id < %(last)s"
                         " ORDER BY id DESC LIMIT %(count)s", who=who, last=last)

    def activity(self, who: str, code: str | None = None, after: str | None = None) -> list:
        """What happened to this member's items and borrowings, or to one item. The newest first."""
        at, item, id = read_place(after, moment, number, number) if after else (AFTER_ALL, 0, 0)
        return self._all(ACTIVITY.format(items=ONE_ITEM if code else MY_ITEMS), who=who, code=code, at=at, item=item, id=id)

    def past(self, who: str, after: str | None = None) -> list:
        """Closed loans, and reservations that ended without one. The one that started last comes first."""
        start, item, id = read_place(after, moment, number, str) if after else (AFTER_ALL, 0, "")
        return self._all(PAST, who=who, start=start, item=item, id=id)

    def notices(self, who: str, after: str | None = None) -> list:
        """The newest first."""
        at, item, id = read_place(after, moment, number, number) if after else (AFTER_ALL, 0, 0)
        return self._all("SELECT notifications.*, items.time_zone FROM notifications JOIN items ON items.id = item_id"
                         " WHERE member_id = %(who)s AND (sent_at, item_id, notifications.id) < (%(at)s, %(item)s, %(id)s)"
                         " ORDER BY sent_at DESC, item_id DESC, notifications.id DESC LIMIT %(count)s", who=who, at=at, item=item, id=id)

    def unread(self, who: str) -> list:
        return self.database.ask("SELECT count(*) AS unread FROM notifications WHERE member_id = %s AND NOT read", [who])

    # These lists are short, because their lines go away by themselves. The desk still has the last word on each item.

    def borrowing(self, who: str) -> list:
        return self._items("""id IN (SELECT item_id FROM reservations r WHERE borrower_id = %(who)s
            AND (state IN ('Pending', 'Confirmed') OR EXISTS (SELECT * FROM loans WHERE item_id = r.item_id
                                                              AND reservation_id = r.id AND closed_at IS NULL)))""", who)

    def requests(self, who: str) -> list:
        return self._items("owner_id = %(who)s AND EXISTS"
                           " (SELECT * FROM reservations WHERE item_id = items.id AND state = 'Pending')", who)

    def private(self, who: str, items: list[int]) -> list:
        """The address of these items for their owner and for whoever has a Confirmed reservation or an open loan of one. And the pickup
        code, only for the reservation."""
        return self._all("""SELECT items.id AS item_id, mine.record, mine.pickup_code, items.pickup_address
            FROM items LEFT JOIN (SELECT r.item_id, coalesce(l.id, r.id) AS record, CASE WHEN l.id IS NULL THEN r.pickup_code END AS pickup_code
                                  FROM reservations r LEFT JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id AND l.closed_at IS NULL
                                  WHERE r.borrower_id = %(who)s AND (r.state = 'Confirmed' OR l.id IS NOT NULL)) mine ON mine.item_id = items.id
            WHERE items.id = ANY(%(items)s) AND (items.owner_id = %(who)s OR mine.record IS NOT NULL)""", who=who, items=items)

    def disputes(self) -> list:
        """Also returns that nobody answered: their 48 hours may have passed and no worker has been there yet."""
        return self._items("id IN (SELECT item_id FROM loans WHERE closed_at IS NULL"
                           " AND state IN ('Disputed', 'Return claimed'))")

    def _items(self, where: str, who: str | None = None) -> list:
        return self._all(f"SELECT id, display_code FROM items WHERE {where} ORDER BY id", who=who)

    def _all(self, question: str, **values) -> list:
        rows = self.database.ask(question, values | {"count": PAGE + 1})
        note("searched", lines=len(rows))
        return rows
