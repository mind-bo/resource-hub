"""The activity history that people read, one line for each event. Made from events only, so it can be thrown away and made again."""
import json
from collections.abc import Sequence

from database import ViewsDatabase
from events import Event
from lists import AFTER_ALL, PAGE, Page, cut, moment, number, read_place
from log import note
from read_views import complete

# A line belongs to the owner of the item, and to the borrower if it is about their reservation. Nobody is both.
PAGE_OF_ONE_SIDE = """
(SELECT item_id, number AS id, at, who, what, record, time_zone, 'EQ-' || item_id AS display_code FROM history
 WHERE {side} = %(who)s AND (%(item_id)s::integer IS NULL OR item_id = %(item_id)s)
   AND (at, item_id, number) < (%(at)s, %(item)s, %(id)s)
 ORDER BY at DESC, history.item_id DESC, number DESC LIMIT %(count)s)"""
ACTIVITY = (PAGE_OF_ONE_SIDE.format(side="owner_id") + " UNION ALL " + PAGE_OF_ONE_SIDE.format(side="borrower_id")
            + " ORDER BY at DESC, item_id DESC, id DESC LIMIT %(count)s")


class History:
    def __init__(self, views: ViewsDatabase):
        self.views = views

    def add(self, events: Sequence[Event]) -> int:
        """Any events, in any order, as often as you like: a line that is there stays as it is. Returns how many were new."""
        lines = [{"item_id": e.item_id, "number": e.number, "at": e.at.isoformat(), "who": e.who, "what": e.what, "record": e.record,
                  "owner_id": e.about.owner, "borrower_id": e.about.borrower, "time_zone": e.about.time_zone, "asked_by": e.asked_by}
                 for e in events]
        with self.views.writing() as db:
            new = db.execute("INSERT INTO history SELECT * FROM jsonb_populate_recordset(NULL::history, %s)"
                             " ORDER BY item_id, number ON CONFLICT DO NOTHING", [json.dumps(lines)]).rowcount
        note("noted", events=len(lines), new=new)
        return new

    def count(self, who: str) -> int:
        """How many events that this member caused are here? If all of them are, so are all lines that they changed: see Builder.take."""
        with complete(self.views) as db:
            return db.execute("SELECT count(*) AS count FROM history WHERE asked_by = %s", [who]).fetchone()["count"]

    def page(self, who: str, item_id: int | None = None, after: str | None = None) -> Page:
        at, item, id = read_place(after, moment, number, number) if after else (AFTER_ALL, 0, 0)
        with complete(self.views) as db:
            rows = db.execute(ACTIVITY, {"who": who, "item_id": item_id, "at": at, "item": item, "id": id, "count": PAGE + 1}).fetchall()
        note("searched", lines=len(rows))
        return cut(rows, lambda row: (row["at"], row["item_id"], row["id"]))
