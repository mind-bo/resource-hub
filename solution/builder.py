"""The work of the reader called builder. An event only says that EQ-1001 has changed. How it is now, the desk says, and we write that down."""
import os
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from types import SimpleNamespace

from cache import Recent
from catalog import Catalog
from clock import SystemClock
from desk import LendingDesk
from events import Event
from history import History
from main import CACHE_URL, open_views, random_code
from models import ItemState, LoanState, ReservationState
from read_views import ReadViews, Rows, free_periods
from shards import Shards
from shared import Shared
from storage import item_number
from views import STRANGER, WAITING, Views

IDS = Views(SimpleNamespace(name=str))      # M-102 stays M-102: a name can change without an event, so whoever reads looks it up
LONG_AGO = datetime.min.replace(tzinfo=UTC)


class Builder:
    def __init__(self, shards: Shards, views: ReadViews, history: History, recent: Recent):
        self.shards, self.views, self.history, self.recent = shards, views, history, recent
        self.desks = Catalog(shards, SimpleNamespace(now=lambda: LONG_AGO), random_code)       # so no deadline is applied that is not saved yet

    def take(self, events: Sequence[Event]) -> None:
        """First the lines, then the cache, and last the note that these events are here. So whoever finds the note finds the lines too."""
        self.views.replace(self.rows({event.item_id for event in events}))      # ten events of one item cost one question
        self.recent.searches_changed()
        self.history.add(events)

    def rows(self, items: Iterable[int]) -> Rows:
        """What the views should say about these items."""
        found: Rows = {"items": [], "free": [], "borrowings": []}
        for item_id in sorted(items):
            with self.desks.look(f"EQ-{item_id}") as desk:
                for table, lines in lines_of(desk).items():
                    found[table] += lines
        return found


def open_builder(shards: Shards, **options) -> Builder:
    clock = SystemClock()                   # no line depends on it
    views = open_views(clock, **options)
    return Builder(shards, views, History(views.database), Recent(Shared(os.environ.get("CACHE_URL", CACHE_URL)), clock))


def lines_of(desk: LendingDesk) -> Rows:
    """The desk as its last event left it. So the same events give the same lines, whether we look now or make the views again in a year."""
    item, at = desk.item, desk.activity[-1].at
    desk.clock = SimpleNamespace(now=lambda: at)
    item_id, risk = item_number(item.display_code), desk.at_risk()
    warned, warning = (risk[0].id, IDS.warning(desk, item.owner_id)) if risk else (None, None)
    records = IDS.records(desk, item.owner_id)
    for line in records["reservations"]:
        line.pop("wrong_tries", None)       # for the owner alone, who reads it on the page of the item. The borrower reads this line
    return {
        "items": [{"item_id": item_id, "version": len(desk.activity), "good_until": text(good_until(desk, at)),
                   "owner_id": item.owner_id, "time_zone": item.time_zone.key, "category": item.category,
                   "name_folded": item.name.casefold(), "area_folded": item.general_area.casefold(),
                   "listed": item.state is not ItemState.RETIRED, "ready": desk.is_ready, "open_to_requests": desk.is_open_to_requests,
                   "line": IDS.item(desk, STRANGER), "calendar": IDS.calendar(desk, item.owner_id, at), "warning": warning}],
        "free": [{"item_id": item_id, "time_zone": item.time_zone.key, "during": f"[{start.isoformat()},{end.isoformat()})"}
                 for start, end in free_periods(desk, at)],
        "borrowings": [{"item_id": item_id, "record": line["id"], "owner_id": item.owner_id,
                        "borrower_id": desk.reservation_behind(line["id"]).borrower_id, "state": line["state"], "line": line,
                        "warning": warning if line["id"] == warned else None}
                       for line in [*records["reservations"], *([records["loan"]] if records["loan"] else [])]]}


def good_until(desk: LendingDesk, at: datetime) -> datetime | None:
    """The next moment at which time alone changes something: a deadline passes, a pickup should begin, a loan is overdue."""
    moments = [t for r in desk.reservations if r.state in WAITING
               for t in ((r.approval_deadline,) if r.state is ReservationState.PENDING else (r.start, r.pickup_deadline))]
    if (loan := desk.open_loan) and loan.state is LoanState.ACTIVE:
        moments.append(loan.due_at)
    elif loan and loan.state is LoanState.RETURN_CLAIMED:
        moments.append(loan.return_claimed_at + desk.rules.return_answer)
    return min((t for t in moments if t > at), default=None)


def text(moment: datetime | None) -> str | None:
    return moment and moment.isoformat()
