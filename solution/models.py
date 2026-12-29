import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from zoneinfo import ZoneInfo


OPERATOR = "operator"       # acts from outside the loan; not a member
PRODUCT = "product"         # who acted when a deadline passed
MOST_WRONG_CODES = 5
MOST_BORROWINGS = 3         # open at once, for each member: Confirmed reservations and open loans
A_RECORD = re.compile(r"[A-Z]{1,2}-\d{1,18}")      # the ID of a record, or the code of an item


class Refused(Exception):
    """A step the rules do not allow. Nothing has changed."""

    def __init__(self, sentence: str, typed: str | None = None):
        """If the sentence repeats what somebody typed, give that apart, and write {} where it belongs."""
        super().__init__(sentence if typed is None else sentence.replace("{}", typed, 1))
        hidden = typed is not None and not A_RECORD.fullmatch(typed)
        self.for_log = sentence.replace("{}", "(what was typed)", 1) if hidden else str(self)


class WrongCode(Refused):
    """The one refusal that leaves a mark: the try has been counted."""


class NotAllowed(Refused):
    """Only somebody else may do this."""


class NotFound(Refused):
    """There is no such thing, or none that this person may know about."""


class NotFree(Refused):
    """The item cannot be had at that time. Says when it can, if the calendar knows."""

    def __init__(self, reason: str, next_free: tuple[datetime, datetime] | None):
        super().__init__(reason)
        self.next_free = next_free


class NotSignedIn(Refused):
    """We do not know who is asking."""


class TooManyTries(Refused):
    """Too many wrong sign-ins for one email."""


class TooOften(Refused):
    """More requests than one person makes."""

    def __init__(self, wait: int):
        super().__init__(f"That was too fast. Try again in {wait} second{'s' * (wait != 1)}.")
        self.wait = wait


class TooBusy(Refused):
    """Not now. Nothing is wrong with the request, and nothing is broken."""


class NotUnderstood(Refused):
    """The request makes no sense as it stands, whatever the state of the item."""


@dataclass(frozen=True)
class Member:
    id: str                 # M-101
    name: str
    email: str              # unique, used to sign in, shown to nobody else
    general_area: str
    password: str = field(repr=False)       # a salt and a scrypt hash, never the password
    profile: str = ""


@dataclass(frozen=True)
class Answer:
    status: int
    body: str               # JSON text, so that nothing can change it later


@dataclass(frozen=True)
class FirstResult:
    asked: str              # the request, to notice a key that is used for something else
    answer: Answer          # what was sent back; the desk does not look inside


@dataclass(frozen=True)
class Notification:
    id: str | None          # N-1, given when it is saved
    member_id: str          # who it is for
    type: str               # "Reservation requested", "Reminder: return is due soon"
    item: str               # EQ-1001, so that the page can link to it
    record: str             # the record it is about
    text: str               # the whole sentence, in the item's time zone
    sent_at: datetime
    read: bool = False


class ItemState(StrEnum):
    IN_SERVICE = "In service"
    AWAITING_INSPECTION = "Awaiting inspection"
    MAINTENANCE = "Maintenance"
    MISSING = "Missing"
    RETIRED = "Retired"


class ReservationState(StrEnum):
    PENDING = "Pending"
    CONFIRMED = "Confirmed"
    FULFILLED = "Fulfilled"
    DECLINED = "Declined"
    CANCELLED = "Cancelled"
    EXPIRED = "Expired"


class LoanState(StrEnum):
    ACTIVE = "Active"
    RETURN_CLAIMED = "Return claimed"
    DISPUTED = "Disputed"
    RETURNED = "Returned"
    LOST = "Lost"


class ReservationKind(StrEnum):
    BORROW_NOW = "Borrow now"
    BOOK_FOR_LATER = "Book for later"


class EndReason(StrEnum):
    WITHDRAWN = "withdrawn"
    CANCELLED_BY_OWNER = "cancelled by owner"
    CANCELLED_BY_BORROWER = "cancelled by borrower"
    ITEM_NOT_READY = "item not ready"
    ITEM_UNAVAILABLE = "item unavailable"
    DECLINED = "declined"
    SLOT_TAKEN = "slot taken"
    APPROVAL_TIMED_OUT = "approval timed out"
    PICKUP_MISSED = "pickup missed"


class Category(StrEnum):
    POWER_TOOLS = "Power tools"
    CAMPING = "Camping and outdoor gear"
    PHOTOGRAPHY = "Photography"
    TEST_INSTRUMENTS = "Electronic test instruments"
    GARDENING = "Gardening"
    SPORTS = "Sports"
    HOBBY = "Hobby or maker equipment"


class PeriodKind(StrEnum):
    WINDOW = "window"
    OWNER_BLOCK = "owner block"


class CheckMoment(StrEnum):
    PICKUP = "at pickup"
    RETURN = "at return"
    REPAIR = "after a repair or recovery"


class IssueType(StrEnum):
    DAMAGE = "damage"
    LOSS = "loss"
    DISPUTE = "dispute"


def overlaps(start: datetime, end: datetime, other_start: datetime, other_end: datetime) -> bool:
    """True if the two periods share any time. Touching at one end is not sharing."""
    return start < other_end and other_start < end


@dataclass(frozen=True)
class AvailabilityPeriod:
    id: str
    kind: PeriodKind
    start: datetime
    end: datetime

    def holds(self, start: datetime, end: datetime) -> bool:
        return self.start <= start and end <= self.end


@dataclass
class Item:
    display_code: str
    owner_id: str           # never changes
    name: str
    category: Category
    description: str
    accessories: list[str]
    condition_notes: str
    general_area: str
    pickup_address: str     # private until a reservation is confirmed
    time_zone: ZoneInfo
    state: ItemState = ItemState.IN_SERVICE
    paused: bool = False
    borrow_now: bool = True

    def mark_returned(self) -> None:
        self._move("be returned", {ItemState.IN_SERVICE}, ItemState.AWAITING_INSPECTION)

    def pass_inspection(self) -> None:
        self._move("pass inspection", {ItemState.AWAITING_INSPECTION}, ItemState.IN_SERVICE)

    def fail_inspection(self) -> None:
        self._move("fail inspection", {ItemState.AWAITING_INSPECTION}, ItemState.MAINTENANCE)

    def mark_repaired(self) -> None:
        self._move("be marked as repaired", {ItemState.MAINTENANCE}, ItemState.AWAITING_INSPECTION)

    def send_to_maintenance(self) -> None:
        self._move("be sent to maintenance", {ItemState.IN_SERVICE}, ItemState.MAINTENANCE)

    def report_missing(self) -> None:
        self._move("be reported missing",
                   {ItemState.IN_SERVICE, ItemState.AWAITING_INSPECTION, ItemState.MAINTENANCE},
                   ItemState.MISSING)

    def mark_found(self) -> None:
        self._move("be marked as found", {ItemState.MISSING}, ItemState.AWAITING_INSPECTION)

    def retire(self) -> None:
        self._move("be retired",
                   {ItemState.IN_SERVICE, ItemState.MAINTENANCE, ItemState.MISSING},
                   ItemState.RETIRED)

    def _move(self, action: str, allowed_from: set[ItemState], to: ItemState) -> None:
        if self.state not in allowed_from:
            raise Refused(f"{self.display_code} is {self.state}, so it cannot {action}.")
        self.state = to


# Every way a reservation can end without a loan: (from, to) -> the reasons allowed.
ENDINGS = {
    (ReservationState.PENDING, ReservationState.DECLINED):
        {EndReason.DECLINED, EndReason.SLOT_TAKEN, EndReason.ITEM_UNAVAILABLE},
    (ReservationState.PENDING, ReservationState.CANCELLED):
        {EndReason.WITHDRAWN},
    (ReservationState.PENDING, ReservationState.EXPIRED):
        {EndReason.APPROVAL_TIMED_OUT},
    (ReservationState.CONFIRMED, ReservationState.CANCELLED):
        {EndReason.CANCELLED_BY_OWNER, EndReason.CANCELLED_BY_BORROWER,
         EndReason.ITEM_UNAVAILABLE, EndReason.ITEM_NOT_READY},
    (ReservationState.CONFIRMED, ReservationState.EXPIRED):
        {EndReason.PICKUP_MISSED},
}


@dataclass
class Reservation:
    id: str
    borrower_id: str
    kind: ReservationKind
    start: datetime
    end: datetime
    blocked_until: datetime                     # end plus the inspection buffer, or earlier
    pickup_deadline: datetime
    approval_deadline: datetime | None = None   # book for later only
    pickup_code: str | None = None              # created on confirmation
    wrong_code_tries: int = 0                   # for the current code
    state: ReservationState = ReservationState.PENDING
    end_reason: EndReason | None = None
    place: str | None = None                    # which of the borrower's three places it has, see places.py

    @property
    def blocks_calendar(self) -> bool:
        return self.state in (ReservationState.CONFIRMED, ReservationState.FULFILLED)

    def confirm(self, now: datetime) -> None:
        if self.state is not ReservationState.PENDING:
            raise Refused(f"{self._now_is()}, so it cannot be approved.")
        if now >= self.approval_deadline:
            raise Refused(f"The approval deadline of {self.id} has passed.")
        self.state = ReservationState.CONFIRMED

    def fulfill(self, code: str, now: datetime) -> None:
        if self.state is not ReservationState.CONFIRMED:
            raise Refused(f"{self._now_is()}, so it cannot be handed over.")
        if now < self.start:
            raise Refused(f"{self.id} has not started, so it cannot be handed over yet.")
        if now >= self.pickup_deadline:
            raise Refused(f"The pickup deadline of {self.id} has passed.")
        if code != self.pickup_code:
            self.wrong_code_tries += 1
            raise WrongCode("That is not the pickup code.")
        self.state = ReservationState.FULFILLED

    def replace_code(self, code: str) -> None:
        self.pickup_code = code
        self.wrong_code_tries = 0

    def free_rest(self, now: datetime) -> None:
        """An early return passed inspection, so stop blocking from now on."""
        if self.state is not ReservationState.FULFILLED:
            raise Refused(f"{self._now_is()}, so its slot cannot be freed early.")
        self.blocked_until = min(self.blocked_until, now)

    def decline(self, reason: EndReason) -> None:
        self._end(ReservationState.DECLINED, reason)

    def cancel(self, reason: EndReason) -> None:
        self._end(ReservationState.CANCELLED, reason)

    def expire(self, reason: EndReason) -> None:
        self._end(ReservationState.EXPIRED, reason)

    def _end(self, to: ReservationState, reason: EndReason) -> None:
        if reason not in ENDINGS.get((self.state, to), set()):
            raise Refused(f"{self._now_is()}, so it cannot end as {to}: {reason}.")
        self.state = to
        self.end_reason = reason

    def _now_is(self) -> str:
        why = f" ({self.end_reason})" if self.end_reason else ""
        return f"{self.id} is {self.state}{why}"


@dataclass
class Loan:
    id: str
    reservation_id: str
    picked_up_at: datetime
    due_at: datetime
    return_claimed_at: datetime | None = None
    closed_at: datetime | None = None
    state: LoanState = LoanState.ACTIVE

    def claim_return(self, now: datetime) -> None:
        self._move("be claimed as back", {LoanState.ACTIVE}, LoanState.RETURN_CLAIMED)
        self.return_claimed_at = now

    def acknowledge(self, now: datetime) -> None:
        self._move("be acknowledged as returned",
                   {LoanState.ACTIVE, LoanState.RETURN_CLAIMED}, LoanState.RETURNED)
        self.closed_at = now

    def dispute(self) -> None:
        self._move("be disputed", {LoanState.RETURN_CLAIMED}, LoanState.DISPUTED)

    def settle(self, came_back: bool, now: datetime) -> None:
        self._move("be settled", {LoanState.DISPUTED},
                   LoanState.RETURNED if came_back else LoanState.LOST)
        self.closed_at = now

    def confirm_loss(self, now: datetime) -> None:
        self._move("be confirmed as lost", {LoanState.ACTIVE}, LoanState.LOST)
        self.closed_at = now

    def is_open(self) -> bool:
        return self.closed_at is None

    def came_back_early(self) -> bool:
        return self.state is LoanState.RETURNED and self.closed_at < self.due_at

    def is_overdue(self, now: datetime) -> bool:
        return self.state is LoanState.ACTIVE and now >= self.due_at

    def _move(self, action: str, allowed_from: set[LoanState], to: LoanState) -> None:
        if self.state not in allowed_from:
            raise Refused(f"{self.id} is {self.state}, so it cannot {action}.")
        self.state = to


@dataclass(frozen=True)
class ConditionCheck:
    id: str
    loan_id: str | None         # None for a check after a repair
    moment: CheckMoment
    accessories: list[str]      # what was present
    notes: str
    passed: bool | None         # None at pickup, which only records the condition


@dataclass
class Issue:
    id: str
    type: IssueType
    loan_id: str | None         # None if the item was not on loan
    owner_account: str | None = None
    borrower_account: str | None = None
    outcome: str | None = None  # None while the issue is open
    settled_by: str | None = None

    def is_open(self) -> bool:
        return self.outcome is None

    def add_account(self, text: str, from_owner: bool) -> None:
        if not self.is_open():
            raise Refused(f"{self.id} is settled, so nothing can be added.")
        if self.owner_account if from_owner else self.borrower_account:
            raise Refused(f"{self.id} already has your account.")
        if from_owner:
            self.owner_account = text
        else:
            self.borrower_account = text

    def settle(self, outcome: str, who: str) -> None:
        if not self.is_open():
            raise Refused(f"{self.id} is already settled: {self.outcome}.")
        self.outcome = outcome
        self.settled_by = who


@dataclass(frozen=True)
class ActivityEntry:
    at: datetime
    who: str      # a member's ID, operator or product
    what: str
    record: str   # EQ-1001, R-1, L-1 or I-1
