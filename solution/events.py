"""What happened to an item, said so that others can react to it without asking us back. Knows nothing about Kafka."""
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from desk import LendingDesk
from models import ActivityEntry, EndReason


class Kind(StrEnum):
    """The 18 kinds of the domain model, by name. OTHER is ours: some lines of the activity history are none of the 18."""
    ITEM_CHANGED = "Item listed, edited, paused or retired"
    AVAILABILITY_CHANGED = "Availability changed"
    REQUESTED = "Reservation requested"
    CONFIRMED = "Reservation confirmed"
    DECLINED = "Reservation declined"
    CANCELLED = "Reservation cancelled"
    EXPIRED = "Reservation expired"
    LOAN_STARTED = "Loan started"
    RETURN_CLAIMED = "Return claimed"
    RETURN_DISPUTED = "Return disputed"
    LOAN_RETURNED = "Loan returned"
    LOAN_LOST = "Loan lost"
    INSPECTED = "Item inspected"
    MAINTENANCE = "Item sent to maintenance"
    REPAIRED = "Item repaired"
    MISSING = "Item reported missing"
    FOUND = "Item found"
    ISSUE = "Issue reported or settled"
    OTHER = "Other"


# (what the entry is about, how it begins) -> the kind of its event.
KINDS = {
    ("EQ", "listed"): Kind.ITEM_CHANGED, ("EQ", "edited"): Kind.ITEM_CHANGED, ("EQ", "paused"): Kind.ITEM_CHANGED,
    ("EQ", "resumed"): Kind.ITEM_CHANGED, ("EQ", "turned borrow now"): Kind.ITEM_CHANGED, ("EQ", "retired"): Kind.ITEM_CHANGED,
    ("EQ", "added"): Kind.AVAILABILITY_CHANGED, ("EQ", "removed"): Kind.AVAILABILITY_CHANGED,
    ("R", "requested"): Kind.REQUESTED, ("R", "approved"): Kind.CONFIRMED, ("R", "borrowed now"): Kind.CONFIRMED,
    ("R", "tried to approve"): Kind.DECLINED, ("R", "declined"): Kind.DECLINED,
    ("R", "withdrew"): Kind.CANCELLED, ("R", "cancelled"): Kind.CANCELLED, ("R", "expired"): Kind.EXPIRED,
    ("R", "changed the pickup address"): Kind.ITEM_CHANGED,
    ("L", "started"): Kind.LOAN_STARTED, ("L", "said it is back"): Kind.RETURN_CLAIMED, ("L", "disputed"): Kind.RETURN_DISPUTED,
    ("L", "acknowledged the return"): Kind.LOAN_RETURNED, ("L", "settled: it came back"): Kind.LOAN_RETURNED,
    ("L", "settled: it did not come back"): Kind.LOAN_LOST, ("L", "confirmed the loss"): Kind.LOAN_LOST,
    ("EQ", "passed inspection"): Kind.INSPECTED, ("EQ", "failed inspection"): Kind.INSPECTED,
    ("EQ", "sent to maintenance"): Kind.MAINTENANCE, ("EQ", "repaired"): Kind.REPAIRED,
    ("EQ", "reported missing"): Kind.MISSING, ("EQ", "marked missing"): Kind.MISSING, ("EQ", "found"): Kind.FOUND,
    ("I", "opened"): Kind.ISSUE, ("I", "settled"): Kind.ISSUE,
}


def kind_of(entry: ActivityEntry) -> Kind:
    about = entry.record.partition("-")[0]
    return next((kind for (record, begins), kind in KINDS.items() if record == about and entry.what.startswith(begins)), Kind.OTHER)


@dataclass(frozen=True)
class About:
    """What a reader needs besides, as it was at the commit. No code, no address, no account of a dispute, and no names of people."""
    item_name: str
    time_zone: str
    owner: str                              # M-101
    borrower: str | None = None             # of the reservation behind the record, if there is one
    start: datetime | None = None
    end: datetime | None = None
    reason: str | None = None               # why the reservation ended
    issue: str | None = None                # damage, loss or dispute
    outcome: str | None = None
    next_free: Sequence[datetime] | None = None         # after "slot taken": the next free time, or empty if there is none


@dataclass(frozen=True)
class Event:
    """A fact, for good. Item and number together are its ID, and the number is that of its activity entry."""
    item: str                               # EQ-1001
    number: int                             # 1, 2, 3, ... for this item
    kind: str
    at: datetime
    who: str
    what: str
    record: str
    about: About
    asked_by: str | None = None             # whose request it came from, see History.count

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=datetime.isoformat)

    @classmethod
    def from_json(cls, text: str | bytes) -> "Event":
        """Fields that we do not know are left out, so an event may get new ones later. The old ones never change their meaning."""
        found = json.loads(text)
        about = known(About, found["about"])
        times = {name: about[name] and datetime.fromisoformat(about[name]) for name in ("start", "end") if name in about}
        if about.get("next_free"):
            times["next_free"] = [datetime.fromisoformat(t) for t in about["next_free"]]
        return cls(**known(cls, found) | {"at": datetime.fromisoformat(found["at"]), "about": About(**about | times)})

    @property
    def item_id(self) -> int:
        return int(self.item.removeprefix("EQ-"))


def known(kind: type, found: dict[str, Any]) -> dict[str, Any]:
    names = {f.name for f in fields(kind)}
    return {name: value for name, value in found.items() if name in names}


def about(desk: LendingDesk, record: str) -> About:
    r = desk.reservation_behind(record)                                 # None for an issue outside a loan, and for the item
    issue = next((i for i in desk.issues if i.id == record), None)
    next_free = None
    if r and r.end_reason is EndReason.SLOT_TAKEN and desk.is_open_to_requests:
        start = max(r.start, desk.clock.now())
        next_free = desk.next_free(start, start + (r.end - r.start)) or ()
    return About(desk.item.name, desk.item.time_zone.key, desk.item.owner_id, r and r.borrower_id, r and r.start, r and r.end,
                 r and r.end_reason, issue and issue.type, issue and issue.outcome, next_free)


def since(desk: LendingDesk, known: int, asked_by: str | None) -> list[Event]:
    """One event for each activity entry after the first `known` ones."""
    return [Event(desk.item.display_code, number, kind_of(entry), entry.at, entry.who, entry.what, entry.record,
                  about(desk, entry.record), asked_by)
            for number, entry in enumerate(desk.activity[known:], start=known + 1)]
