"""Who is told what? Turns events into notices, and moments that are near into reminders."""
from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

from psycopg import Connection

import jobs
import storage
from clock import Clock
from desk import LendingDesk
from events import About, Event, Kind, about
from log import note
from members import Members
from models import LoanState, Notification, ReservationKind, ReservationState
from shards import Shards
from text import show_next, show_span, show_time

OWNER, BORROWER, BOTH, OTHER_SIDE = "owner", "borrower", "both", "other side"

# (kind of event, how "what" begins, who is told, what they read). The first match counts,
# and an event without a match tells nobody. From the domain model's Events table.
NOTICES = [
    (Kind.REQUESTED, "requested", OWNER, "{borrower} asks for {item}, {period}."),
    (Kind.CONFIRMED, "approved", BORROWER,
     "Confirmed: {item}, {period}. The pickup code is under My borrowing."),
    (Kind.CONFIRMED, "borrowed now", BOTH, "Confirmed: {borrower} borrows {item}, {period}."),
    (Kind.DECLINED, "tried to approve", BORROWER,
     "Declined: {item}, {period}. The slot is taken. {next}"),
    (Kind.DECLINED, "declined: slot taken", BORROWER,
     "Declined: {item}, {period}. The slot is taken. {next}"),
    (Kind.DECLINED, "declined: item unavailable", BORROWER,
     "Declined: {item}, {period}. The item is no longer available."),
    (Kind.DECLINED, "declined", BORROWER, "{owner} declined your request for {item}, {period}."),
    (Kind.CANCELLED, "withdrew", OWNER, "{borrower} withdrew the request for {item}, {period}."),
    (Kind.CANCELLED, "cancelled: ", BORROWER, "Cancelled: {item}, {period}. Reason: {reason}."),
    (Kind.CANCELLED, "cancelled", OTHER_SIDE, "{who} cancelled the reservation of {item}, {period}."),
    (Kind.EXPIRED, "expired: approval timed out", BORROWER,
     "Your request for {item}, {period}, was not answered in time."),
    (Kind.EXPIRED, "expired: pickup missed", BOTH,
     "The reservation of {item}, {period}, was not collected in time."),
    (Kind.ITEM_CHANGED, "changed the pickup address", BORROWER,
     "{owner} changed the pickup address of {item}, {period}. See Pickup and return."),
    (Kind.LOAN_STARTED, "started", BOTH, "{borrower} has {item}. It is due {due}."),
    (Kind.RETURN_CLAIMED, "said it is back", OWNER, "{borrower} says that {item} is back. Is it?"),
    (Kind.RETURN_DISPUTED, "disputed", BOTH, "The return of {item} is disputed. An operator will settle it."),
    (Kind.LOAN_RETURNED, "acknowledged the return", BOTH, "{item} is back with {owner}. The loan is closed."),
    (Kind.LOAN_RETURNED, "settled: it came back", BOTH, "Settled: {item} is back. The loan is closed."),
    (Kind.LOAN_LOST, "settled: it did not come back", BOTH, "Settled: {item} is lost. The loan is closed."),
    (Kind.LOAN_LOST, "confirmed the loss", BOTH, "{owner} confirmed that {item} is lost. The loan is closed."),
    (Kind.ISSUE, "opened: ", BOTH, "A report about {item} was opened: {issue}."),
    (Kind.ISSUE, "settled: ", BOTH, "The report about {item} ({issue}) is settled: {outcome}."),
]

# What a notice is called, where the kind of its event says too much.
TYPES = {"opened: ": "Issue reported", "settled: ": "Issue settled", "changed the pickup address": "Pickup address changed"}

# These also go by email: what somebody must answer or plan for, and every reminder. The rest happens while both are there, or can wait.
BY_EMAIL = {"Reservation requested", "Reservation confirmed", "Reservation declined", "Reservation cancelled", "Reservation expired",
            "Return claimed", "Return disputed", "Issue reported", "Loan lost",
            "Pickup address changed"}


def by_email(notice: Notification) -> bool:
    return notice.type in BY_EMAIL or notice.type.startswith("Reminder")


def give(db: Connection, item_id: int, notices: list[Notification]) -> None:
    """Into the app, and some by email too. In the commit that also says why, so that it happens once."""
    for notice in storage.add_notifications(db, item_id, notices):
        if by_email(notice):
            jobs.email(db, item_id, notice.id, notice.sent_at)


class Notifier:
    def __init__(self, members: Members, shards: Shards, clock: Clock):
        self.members, self.shards, self.clock = members, shards, clock

    # --- what happened: from the events ---

    def tell(self, events: list[Event]) -> None:
        """The work of a reader. Each item has the number of the last event that its people were told about, so a repeat tells nobody."""
        for event in events:
            if not (notices := self.notices(event)):
                continue
            with self.shards.writing(event.item_id) as db:
                new = db.execute("UPDATE items SET told = %s WHERE id = %s AND told < %s",
                                 (event.number, event.item_id, event.number)).rowcount
                if new:
                    give(db, event.item_id, notices)
            note("told", item=event.item, number=event.number, new=bool(new))

    def notices(self, event: Event) -> list[Notification]:
        for kind, begins, whom, text in NOTICES:
            if event.kind == kind and event.what.startswith(begins):
                type = TYPES.get(begins, kind)
                return self._make(event.about, type, whom, text, event.item, event.record, event.who)
        return []

    # --- what is near or late: from the desk, for a reminder is no event ---

    def reminders(self, desk: LendingDesk) -> list[Notification]:
        """What people should be reminded of now, each thing once. Saved in the transaction that opened the desk."""
        notices = []
        for type, whom, text, record in self._due(desk, desk.clock.now()):
            if (type, record) not in desk.reminded:
                desk.reminded.add((type, record))
                notices += self._make(about(desk, record), type, whom, text, desk.item.display_code, record)
        return notices

    def _due(self, desk: LendingDesk, now: datetime) -> Iterator[tuple[str, str, str, str]]:
        """The reminders that are true at this moment, whether or not they were sent before."""
        for r in desk.reservations:
            if (r.state is ReservationState.CONFIRMED and r.kind is ReservationKind.BOOK_FOR_LATER
                    and now >= r.start - desk.rules.reminder):
                yield "Reminder: pickup is near", BOTH, "{borrower} collects {item}, {period}.", r.id
        loan = desk.open_loan
        if loan and loan.is_overdue(now):
            yield "Reminder: loan is overdue", BOTH, "{item} was due {due} and is not back.", loan.id
        elif loan and loan.state is LoanState.ACTIVE and now >= loan.due_at - desk.rules.reminder:
            yield "Reminder: return is due soon", BORROWER, "{item} is due {due}.", loan.id
        elif (loan and loan.state is LoanState.RETURN_CLAIMED
              and now >= loan.return_claimed_at + desk.rules.return_reminder):
            yield ("Reminder: return not answered", OWNER,
                   "{borrower} said a day ago that {item} is back. Is it?", loan.id)
        if risk := desk.at_risk():
            yield ("Reminder: reservation at risk", BORROWER,
                   "{item} may not be ready for you, {period}: it " + risk[1] + ".", risk[0].id)

    def _make(self, about: About, type: str, whom: str, text: str, item: str, record: str, who: str | None = None) -> list[Notification]:
        owner, borrower = about.owner, about.borrower       # no borrower for an issue outside a loan
        told = {OWNER: [owner], BORROWER: [borrower], BOTH: [owner, borrower],
                OTHER_SIDE: [borrower if who == owner else owner]}[whom]
        sentence, now = text.format(**self._words(about, item, who)), self.clock.now()
        return [Notification(None, member_id, type, item, record, sentence, now) for member_id in told if member_id]

    def _words(self, about: About, item: str, who: str | None) -> dict[str, str]:
        zone, names = ZoneInfo(about.time_zone), self.members.names({about.owner, about.borrower, who} - {None})
        words = {"item": f"{about.item_name} ({item})", "owner": names[about.owner], "who": names.get(who, ""),
                 "issue": about.issue or "", "outcome": about.outcome or ""}
        if about.borrower:
            words |= {"borrower": names[about.borrower], "period": show_span(about.start, about.end, zone),
                      "due": show_time(about.end, zone), "reason": about.reason or "",
                      "next": "" if about.next_free is None else show_next(about.next_free or None, zone)}
        return words
