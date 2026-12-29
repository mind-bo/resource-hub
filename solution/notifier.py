"""Turns what happened to an item into notifications for its people."""
from collections.abc import Iterator
from datetime import datetime

from desk import LendingDesk
from members import Members
from models import EndReason, LoanState, Notification, ReservationKind, ReservationState
from text import show_next, show_span, show_time

OWNER, BORROWER, BOTH, OTHER_SIDE = "owner", "borrower", "both", "other side"

# (record, how its activity entry begins, type, who is told, what they read). The first match counts,
# and an entry without a match tells nobody. From the domain model's Events table.
NOTICES = [
    ("R", "requested", "Reservation requested", OWNER, "{borrower} asks for {item}, {period}."),
    ("R", "approved", "Reservation confirmed", BORROWER,
     "Confirmed: {item}, {period}. The pickup code is under My borrowing."),
    ("R", "borrowed now", "Reservation confirmed", BOTH, "Confirmed: {borrower} borrows {item}, {period}."),
    ("R", "tried to approve", "Reservation declined", BORROWER,
     "Declined: {item}, {period}. The slot is taken. {next}"),
    ("R", "declined: slot taken", "Reservation declined", BORROWER,
     "Declined: {item}, {period}. The slot is taken. {next}"),
    ("R", "declined: item unavailable", "Reservation declined", BORROWER,
     "Declined: {item}, {period}. The item is no longer available."),
    ("R", "declined", "Reservation declined", BORROWER, "{owner} declined your request for {item}, {period}."),
    ("R", "withdrew", "Reservation cancelled", OWNER, "{borrower} withdrew the request for {item}, {period}."),
    ("R", "cancelled: ", "Reservation cancelled", BORROWER, "Cancelled: {item}, {period}. Reason: {reason}."),
    ("R", "cancelled", "Reservation cancelled", OTHER_SIDE, "{who} cancelled the reservation of {item}, {period}."),
    ("R", "expired: approval timed out", "Reservation expired", BORROWER,
     "Your request for {item}, {period}, was not answered in time."),
    ("R", "expired: pickup missed", "Reservation expired", BOTH,
     "The reservation of {item}, {period}, was not collected in time."),
    ("R", "changed the pickup address", "Pickup address changed", BORROWER,
     "{owner} changed the pickup address of {item}, {period}. See Pickup and return."),
    ("L", "started", "Loan started", BOTH, "{borrower} has {item}. It is due {due}."),
    ("L", "said it is back", "Return claimed", OWNER, "{borrower} says that {item} is back. Is it?"),
    ("L", "disputed", "Return disputed", BOTH, "The return of {item} is disputed. An operator will settle it."),
    ("L", "acknowledged the return", "Loan returned", BOTH, "{item} is back with {owner}. The loan is closed."),
    ("L", "settled: it came back", "Loan returned", BOTH, "Settled: {item} is back. The loan is closed."),
    ("L", "settled: it did not come back", "Loan lost", BOTH, "Settled: {item} is lost. The loan is closed."),
    ("L", "confirmed the loss", "Loan lost", BOTH, "{owner} confirmed that {item} is lost. The loan is closed."),
    ("I", "opened: ", "Issue reported", BOTH, "A report about {item} was opened: {issue}."),
    ("I", "settled: ", "Issue settled", BOTH, "The report about {item} ({issue}) is settled: {outcome}."),
]


# These also go by email: what somebody must answer or plan for, and every reminder. The rest happens while both are there, or can wait.
BY_EMAIL = {"Reservation requested", "Reservation confirmed", "Reservation declined", "Reservation cancelled", "Reservation expired",
            "Return claimed", "Return disputed", "Issue reported", "Loan lost",
            "Pickup address changed"}


def by_email(notice: Notification) -> bool:
    return notice.type in BY_EMAIL or notice.type.startswith("Reminder")


class Notifier:
    def __init__(self, members: Members):
        self.members = members

    def tell(self, desk: LendingDesk) -> list[Notification]:
        """What people should read now, each thing once. Saved in the transaction of the change itself."""
        notices = []
        for entry in desk.activity[desk.told:]:
            for record, begins, type, whom, text in NOTICES:
                if entry.record.startswith(f"{record}-") and entry.what.startswith(begins):
                    notices += self._make(desk, type, whom, text, entry.record, entry.who)
                    break
        desk.told = len(desk.activity)
        for type, whom, text, record in self._reminders(desk, desk.clock.now()):
            if (type, record) not in desk.reminded:
                desk.reminded.add((type, record))
                notices += self._make(desk, type, whom, text, record)
        return notices

    def _reminders(self, desk: LendingDesk, now: datetime) -> Iterator[tuple[str, str, str, str]]:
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

    def _make(self, desk: LendingDesk, type: str, whom: str, text: str, record: str,
              who: str | None = None) -> list[Notification]:
        reservation = desk.reservation_behind(record)       # None for an issue outside a loan
        owner, borrower = desk.item.owner_id, reservation and reservation.borrower_id
        told = {OWNER: [owner], BORROWER: [borrower], BOTH: [owner, borrower],
                OTHER_SIDE: [borrower if who == owner else owner]}[whom]
        sentence = text.format(**self._words(desk, reservation, record, who))
        return [Notification(None, member_id, type, desk.item.display_code, record, sentence, desk.clock.now())
                for member_id in told if member_id]

    def _words(self, desk: LendingDesk, r, record: str, who: str | None) -> dict[str, str]:
        zone = desk.item.time_zone
        issue = next((i for i in desk.issues if i.id == record), None)
        words = {"item": f"{desk.item.name} ({desk.item.display_code})",
                 "owner": self.members.name(desk.item.owner_id),
                 "who": self.members.name(who) if who else "",
                 "issue": issue.type if issue else "", "outcome": issue.outcome if issue else ""}
        if r:
            words |= {"borrower": self.members.name(r.borrower_id), "period": show_span(r.start, r.end, zone),
                      "due": show_time(r.end, zone), "reason": r.end_reason or "", "next": ""}
            if r.end_reason is EndReason.SLOT_TAKEN and desk.is_open_to_requests:
                start = max(r.start, desk.clock.now())
                words["next"] = show_next(desk.next_free(start, start + (r.end - r.start)), zone)
        return words
