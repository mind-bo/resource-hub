from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from clock import Clock, to_utc
from models import (MOST_BORROWINGS, MOST_WRONG_CODES, OPERATOR, PRODUCT, ActivityEntry, AvailabilityPeriod, CheckMoment,
                    ConditionCheck, EndReason, FirstResult, Issue, IssueType, Item, ItemState, Loan,
                    LoanState, NotAllowed, NotFound, NotFree, NotUnderstood, PeriodKind, Refused,
                    Reservation, ReservationKind, ReservationState, WrongCode, overlaps)

MOST_WEEKS = 52
SHORTEST = timedelta(hours=1)
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class TimeRules:
    approval_window: timedelta = timedelta(hours=24)
    pickup_window: timedelta = timedelta(minutes=30)
    inspection_buffer: timedelta = timedelta(minutes=30)
    return_answer: timedelta = timedelta(hours=48)
    reminder: timedelta = timedelta(hours=1)            # before a pickup and before a due time
    return_reminder: timedelta = timedelta(hours=24)    # without an answer to "it is back"


class LendingDesk:
    """Decides every change to one item."""

    def __init__(self, item: Item, clock: Clock, new_code: Callable[[], str],
                 rules: TimeRules = TimeRules()):
        self.item = item
        self.availability: list[AvailabilityPeriod] = []
        self.reservations: list[Reservation] = []
        self.loans: list[Loan] = []
        self.checks: list[ConditionCheck] = []
        self.issues: list[Issue] = []
        self.activity: list[ActivityEntry] = []
        self.first_results: dict[tuple[str, str], FirstResult] = {}     # by member and request key
        self.windows_added = 0                      # so that W-3 is never used twice
        self.blocks_added = 0
        self.told = 0                               # how many activity entries people were told about
        self.reminded: set[tuple[str, str]] = set() # which reminders were sent, about which record
        self.wake_at: datetime | None = None        # when to open this desk again, see next_moment
        self.steps: dict[str, str] = {}             # how far the process of each reservation is, see workflow.py
        self.clock = clock
        self.new_code = new_code
        self.rules = rules
        self._note(clock.now(), item.owner_id, "listed", item.display_code)

    # --- request keys ------------------------------------------------------

    def once(self, actor: str, key: str, asked: str, act: Callable[[], Any]) -> Any:
        """Run act and keep its answer. If this member used this key before, give that answer again."""
        first = self.first_results.get((actor, key))
        if first is None:
            first = self.first_results[actor, key] = FirstResult(asked, act())
        elif first.asked != asked:
            raise NotUnderstood("That request key already belongs to a different request.")
        return first.answer

    # --- questions -------------------------------------------------------

    @property
    def open_loan(self) -> Loan | None:
        return next((loan for loan in self.loans if loan.is_open()), None)

    def is_open(self, r: Reservation) -> bool:
        """An open borrowing: Confirmed, or collected and its loan not closed. Both together count as one."""
        return r.state is ReservationState.CONFIRMED or bool(self.open_loan and self.open_loan.reservation_id == r.id)

    @property
    def places(self) -> set[str]:
        """The places that the open borrowings of this item have."""
        return {r.place for r in self.reservations if r.place and self.is_open(r)}

    @property
    def is_ready(self) -> bool:
        return self.item.state is ItemState.IN_SERVICE and self.open_loan is None

    @property
    def is_open_to_requests(self) -> bool:
        return self._why_no_requests() is None

    @property
    def has_open_damage(self) -> bool:
        return any(i.type is IssueType.DAMAGE and i.is_open() for i in self.issues)

    def find_reservation(self, reservation_id: str) -> Reservation:
        for reservation in self.reservations:
            if reservation.id == reservation_id:
                return reservation
        raise NotFound(f"{self.item.display_code} has no reservation {{}}.", typed=reservation_id)

    def at_risk(self) -> tuple[Reservation, str] | None:
        """The next Confirmed reservation and why its item may be late. Worked out, never stored."""
        now = self.clock.now()
        waiting = [r for r in self.reservations if r.state is ReservationState.CONFIRMED]
        if not waiting:
            return None
        next_up = min(waiting, key=lambda r: r.start)
        if self.item.state in (ItemState.MAINTENANCE, ItemState.MISSING):
            return next_up, f"is {self.item.state}"
        if self.has_open_damage:
            return next_up, "has an open damage report"
        if self.open_loan and self.open_loan.is_overdue(now):
            return next_up, "has not come back on time"
        if next_up.start <= now and not self.is_ready:
            return next_up, "is not ready yet"
        return None

    def is_available(self, start: datetime, end: datetime) -> bool:
        return self._why_not_available(start, end) is None

    def next_free(self, start: datetime, end: datetime) -> tuple[datetime, datetime] | None:
        """The first period as long as this one, starting at start or later, that is available."""
        length = minute(end) - minute(start)
        starts = [start]                    # the only moments at which a taken time can become free
        for p in self.availability:
            starts.append(p.start if p.kind is PeriodKind.WINDOW else p.end)
        starts += [r.blocked_until for r in self.reservations if r.blocks_calendar]
        for begin in sorted(whole_minute(s) for s in starts if s >= start):
            if self._why_not_available(begin, begin + length) is None:
                return begin, begin + length
        return None

    # --- who may see what --------------------------------------------------

    def sees(self, actor: str, record_id: str) -> bool:
        """The owner sees every record of the item, others only those they are part of."""
        if actor == self.item.owner_id:
            return True
        reservation = self.reservation_behind(record_id)
        if reservation is None:
            return False
        if actor == OPERATOR:
            loan = self.open_loan
            return (loan is not None and loan.state is LoanState.DISPUTED
                    and loan.reservation_id == reservation.id)
        return reservation.borrower_id == actor

    def reservation_behind(self, record_id: str) -> Reservation | None:
        """R-1 for R-1, for its loan, and for the checks and issues of that loan."""
        for record in [*self.checks, *self.issues]:
            if record.id == record_id:
                record_id = record.loan_id
        for loan in self.loans:
            if loan.id == record_id:
                record_id = loan.reservation_id
        return next((r for r in self.reservations if r.id == record_id), None)

    # --- listing -----------------------------------------------------------

    def edit(self, actor: str, **changes) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "edit it")
        if "time_zone" in changes:
            raise Refused(f"{self.item.display_code} keeps its time zone, because its calendar was made in it.")
        moved = changes.get("pickup_address", self.item.pickup_address) != self.item.pickup_address
        for field, value in changes.items():
            setattr(self.item, field, value)
        self._note(now, actor, "edited", self.item.display_code)
        for r in self.reservations if moved else []:                # whoever will collect it, or has to bring it back
            if r.state is ReservationState.CONFIRMED or self.open_loan and self.open_loan.reservation_id == r.id:
                self._note(now, actor, "changed the pickup address", r.id)

    def set_paused(self, actor: str, paused: bool) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "pause it" if paused else "resume it")
        if self.item.paused != paused:
            self.item.paused = paused
            self._note(now, actor, "paused" if paused else "resumed", self.item.display_code)

    def set_borrow_now(self, actor: str, on: bool) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "turn borrow now on or off")
        if self.item.borrow_now != on:
            self.item.borrow_now = on
            self._note(now, actor, f"turned borrow now {'on' if on else 'off'}", self.item.display_code)

    # --- calendar --------------------------------------------------------

    def add_window(self, actor: str, start: datetime, end: datetime,
                   weeks: int = 1) -> list[AvailabilityPeriod]:
        now = self.apply_deadlines()
        self._check_owner(actor, "add a window")
        self._check_period(start, end, now)
        if not 1 <= weeks <= MOST_WEEKS:
            raise Refused(f"A window can repeat for at most {MOST_WEEKS} weeks.")
        local_start = start.astimezone(self.item.time_zone)
        local_end = end.astimezone(self.item.time_zone)
        times = []
        for n in range(weeks):
            later = timedelta(weeks=n)
            times.append((to_utc(local_start + later), to_utc(local_end + later)))
        windows = [AvailabilityPeriod(f"W-{self.windows_added + n}", PeriodKind.WINDOW, *t)
                   for n, t in enumerate(times, start=1)]
        self.windows_added += len(windows)
        self.availability += windows
        ids = windows[0].id if weeks == 1 else f"{windows[0].id} to {windows[-1].id}"
        self._note(now, actor, f"added {ids}", self.item.display_code)
        return windows

    def add_block(self, actor: str, start: datetime, end: datetime) -> AvailabilityPeriod:
        now = self.apply_deadlines()
        self._check_owner(actor, "block it")
        self._check_period(start, end, now)
        for r in self._promised(now):
            if overlaps(start, end, r.start, r.end):
                raise Refused(f"{r.id} is {r.state} for that time, so the owner cannot block it.")
        self.blocks_added += 1
        block = AvailabilityPeriod(f"B-{self.blocks_added}", PeriodKind.OWNER_BLOCK, start, end)
        self.availability.append(block)
        self._note(now, actor, f"added {block.id}", self.item.display_code)
        return block

    def remove_period(self, actor: str, period_id: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "change its calendar")
        rest = [p for p in self.availability if p.id != period_id]
        if len(rest) == len(self.availability):
            raise NotFound(f"{self.item.display_code} has no window or block {{}}.", typed=period_id)
        for r in self._promised(now):
            if not in_one_window(rest, r.start, r.end):
                raise Refused(f"{r.id} is {r.state} and needs {period_id}, so it cannot be removed.")
        self.availability = rest
        self._note(now, actor, f"removed {period_id}", self.item.display_code)

    # --- reservation -----------------------------------------------------

    def request_later(self, actor: str, start: datetime, end: datetime) -> Reservation:
        now = self.apply_deadlines()
        self._check_can_borrow(actor)
        self._check(self._why_no_requests())
        if start <= now:
            raise Refused("The start must be in the future. To start now, use borrow.")
        check_length(start, end)
        self._check_available(start, end)
        reservation = Reservation(
            id=f"R-{len(self.reservations) + 1}",
            borrower_id=actor,
            kind=ReservationKind.BOOK_FOR_LATER,
            start=start,
            end=end,
            blocked_until=end + self.rules.inspection_buffer,
            pickup_deadline=start + self.rules.pickup_window,
            approval_deadline=min(now + self.rules.approval_window, start),
        )
        self.reservations.append(reservation)
        self._note(now, actor, "requested", reservation.id)
        return reservation

    def borrow_now(self, actor: str, end: datetime, place: str | None = "") -> Reservation:
        """place: the one that was claimed for the borrower, or None if all three are in use. A desk cannot count over items."""
        now = self.apply_deadlines()
        self._check_can_borrow(actor)
        check_length(now, end)              # before a next free time of that length is offered
        self._check_ready_to_borrow(now, end)
        self._check(self._why_no_requests())
        if not self.item.borrow_now:
            raise Refused(f"Borrow now is off for {self.item.display_code}. Use request.")
        self._check_available(now, end)
        self._check_place(place, "You already have")
        reservation = Reservation(
            id=f"R-{len(self.reservations) + 1}",
            borrower_id=actor,
            kind=ReservationKind.BORROW_NOW,
            start=now,
            end=end,
            blocked_until=end + self.rules.inspection_buffer,
            pickup_deadline=now + self.rules.pickup_window,
            pickup_code=self.new_code(),
            state=ReservationState.CONFIRMED,
            place=place or None,
        )
        self.reservations.append(reservation)
        self._note(now, actor, "borrowed now", reservation.id)
        self._decline_overlapping(reservation, now)
        return reservation

    def approve(self, actor: str, reservation_id: str, place: str | None = "") -> Reservation:
        now = self.apply_deadlines()
        self._check_owner(actor, "approve a request")
        reservation = self.find_reservation(reservation_id)
        if reservation.state is ReservationState.PENDING:
            if self._why_not_available(reservation.start, reservation.end):
                reservation.decline(EndReason.SLOT_TAKEN)
                self._note(now, actor, "tried to approve, declined: slot taken", reservation.id)
                return reservation
            self._check(self._why_damaged())
            self._check_place(place, "The request stays Pending. The borrower already has")
        reservation.confirm(now)            # the last step that can refuse
        reservation.pickup_code, reservation.place = self.new_code(), place or None
        self._note(now, actor, "approved", reservation.id)
        self._decline_overlapping(reservation, now)
        return reservation

    def decline(self, actor: str, reservation_id: str) -> Reservation:
        now = self.apply_deadlines()
        self._check_owner(actor, "decline a request")
        reservation = self.find_reservation(reservation_id)
        reservation.decline(EndReason.DECLINED)
        self._note(now, actor, "declined", reservation.id)
        return reservation

    def withdraw(self, actor: str, reservation_id: str) -> Reservation:
        now = self.apply_deadlines()
        reservation = self._own_reservation(actor, reservation_id)
        reservation.cancel(EndReason.WITHDRAWN)
        self._note(now, actor, "withdrew", reservation.id)
        return reservation

    def cancel(self, actor: str, reservation_id: str) -> Reservation:
        """Either side cancels a Confirmed reservation. The reason follows from who asks."""
        now = self.apply_deadlines()
        if actor == self.item.owner_id:
            reservation, reason = self.find_reservation(reservation_id), EndReason.CANCELLED_BY_OWNER
        else:
            reservation = self._own_reservation(actor, reservation_id)
            reason = EndReason.CANCELLED_BY_BORROWER
        reservation.cancel(reason)
        self._note(now, actor, "cancelled", reservation.id)
        return reservation

    # --- loan ------------------------------------------------------------

    def hand_over(self, actor: str, reservation_id: str, code: str, notes: str,
                  without: Sequence[str] = ()) -> Loan:
        now = self.apply_deadlines()
        self._check_owner(actor, "hand it over")
        reservation = self.find_reservation(reservation_id)
        self._check_ready()
        present = self._accessories_present(without)
        try:
            reservation.fulfill(code, now)      # the last step that can refuse
        except WrongCode:
            self._count_wrong_code(reservation, actor, now)
            raise
        loan = Loan(
            id=f"L-{len(self.loans) + 1}",
            reservation_id=reservation.id,
            picked_up_at=now,
            due_at=reservation.end,
        )
        self.loans.append(loan)
        self._add_check(CheckMoment.PICKUP, loan.id, present, notes, None)
        self._note(now, actor, "handed over", reservation.id)
        self._note(now, actor, "started", loan.id)
        return loan

    def claim_return(self, actor: str) -> None:
        now = self.apply_deadlines()
        loan = self._own_loan(actor)
        loan.claim_return(now)
        self._note(now, actor, "said it is back", loan.id)

    def acknowledge_return(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "acknowledge a return")
        loan = self._last_loan()
        loan.acknowledge(now)
        self._note(now, actor, "acknowledged the return", loan.id)
        self._item_is_back(now, actor)

    def dispute_return(self, actor: str, account: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "dispute a return")
        self._dispute(self._last_loan(), now, actor, account)

    def settle(self, actor: str, came_back: bool) -> None:
        now = self.apply_deadlines()
        if actor != OPERATOR:
            raise NotAllowed("Only an operator can settle a return.")
        loan = self._last_loan()
        loan.settle(came_back, now)
        outcome = "it came back" if came_back else "it did not come back"
        self._note(now, actor, f"settled: {outcome}", loan.id)
        self._settle_issues(IssueType.DISPUTE, outcome, actor, now)
        if came_back:
            self._item_is_back(now, actor)
        else:
            self._lose(now, actor)

    # --- item ------------------------------------------------------------

    def inspect(self, actor: str, passed: bool, notes: str, without: Sequence[str] = ()) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "inspect it")
        present = self._accessories_present(without)
        if passed:
            self.item.pass_inspection()
        else:
            self.item.fail_inspection()
        loan = self._loan_to_inspect()
        self._add_check(CheckMoment.RETURN if loan else CheckMoment.REPAIR, loan and loan.id,
                        present, notes, passed)
        self._note(now, actor, f"{'passed' if passed else 'failed'} inspection", self.item.display_code)
        if passed:
            self._settle_issues(IssueType.DAMAGE, "passed inspection", actor, now)
            self._free_early_return(now)
        else:
            self._end_reservations(now)

    def send_to_maintenance(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "send it to maintenance")
        self._check_not_on_loan("be sent to maintenance")
        self._send_to_maintenance(now, actor)

    def mark_repaired(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "mark it as repaired")
        self.item.mark_repaired()
        self._note(now, actor, "repaired", self.item.display_code)

    def report_damage(self, actor: str, account: str) -> Issue:
        now = self.apply_deadlines()
        self._check_side_of_loan(actor, "report damage")
        if self.item.state is ItemState.RETIRED:
            raise Refused(f"{self.item.display_code} is Retired, so damage cannot be reported.")
        issue = self._open_issue(IssueType.DAMAGE, now, actor, account)
        if not self.open_loan and self.item.state is ItemState.IN_SERVICE:
            self._send_to_maintenance(now, actor)
        return issue

    def report_missing(self, actor: str, account: str) -> Issue:
        now = self.apply_deadlines()
        self._check_side_of_loan(actor, "report it missing")
        self.item.report_missing()
        issue = self._open_issue(IssueType.LOSS, now, actor, account)
        self._note(now, actor, "reported missing", self.item.display_code)
        self._end_reservations(now)
        return issue

    def add_account(self, actor: str, issue_id: str, account: str) -> Issue:
        """The other side of an issue tells its story. Neither account can be changed later."""
        now = self.apply_deadlines()
        issue = next((i for i in self.issues if i.id == issue_id), None)
        if actor == OPERATOR or issue is None or not self.sees(actor, issue_id):
            raise NotFound(f"You have no issue {{}} on {self.item.display_code}.", typed=issue_id)
        issue.add_account(account, from_owner=actor == self.item.owner_id)
        self._note(now, actor, "gave their account", issue.id)
        return issue

    def mark_found(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "mark it as found")
        if self.item.state is not ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is {self.item.state}, so it cannot be marked as found.")
        loan = self.open_loan
        if loan:
            loan.acknowledge(now)
            self._note(now, actor, "acknowledged the return", loan.id)
        self._item_is_back(now, actor)

    def confirm_loss(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "confirm the loss")
        if self.item.state is not ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is {self.item.state}, so its loss cannot be confirmed.")
        loan = self.open_loan
        if loan:
            loan.confirm_loss(now)          # the last step that can refuse
            self._note(now, actor, "confirmed the loss", loan.id)
        self._lose(now, actor)

    def retire(self, actor: str) -> None:
        now = self.apply_deadlines()
        self._check_owner(actor, "retire it")
        self._check_not_on_loan("be retired")
        if self.item.state is ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is Missing. Mark it as found or confirm the loss.")
        self._retire(now, actor, "retired")

    # --- deadlines -------------------------------------------------------

    def apply_deadlines(self) -> datetime:
        """Apply every deadline that has passed, oldest first. Return the time used."""
        now = self.clock.now()
        while passed := [d for d in self._deadlines() if d[0] <= now]:
            at, take_effect = min(passed, key=lambda d: d[0])
            take_effect(at)
        return now

    def _deadlines(self) -> Iterator[tuple[datetime, Callable[[datetime], None]]]:
        for r in self.reservations:
            if r.state is ReservationState.PENDING:
                yield r.approval_deadline, lambda at, r=r: self._approval_timed_out(r, at)
            elif r.state is ReservationState.CONFIRMED:
                yield r.pickup_deadline, lambda at, r=r: self._pickup_window_closed(r, at)
        loan = self.open_loan
        if loan and loan.state is LoanState.RETURN_CLAIMED:
            answer_by = loan.return_claimed_at + self.rules.return_answer
            yield answer_by, lambda at: self._dispute(loan, at, PRODUCT)

    def next_moment(self, after: datetime) -> datetime | None:
        """The next moment at which a deadline passes or a reminder may be due. Until then, time changes nothing."""
        moments = [at for at, _ in self._deadlines()]
        for r in self.reservations:
            if r.state is ReservationState.CONFIRMED:
                moments += [r.start - self.rules.reminder, r.start]     # at its start, an item not ready is a risk
        loan = self.open_loan
        if loan and loan.state is LoanState.ACTIVE:
            moments += [loan.due_at - self.rules.reminder, loan.due_at]
        elif loan and loan.state is LoanState.RETURN_CLAIMED:
            moments.append(loan.return_claimed_at + self.rules.return_reminder)
        return min((m for m in moments if m > after), default=None)

    def _approval_timed_out(self, reservation: Reservation, at: datetime) -> None:
        reservation.expire(EndReason.APPROVAL_TIMED_OUT)
        self._note(at, PRODUCT, "expired: approval timed out", reservation.id)

    def _pickup_window_closed(self, reservation: Reservation, at: datetime) -> None:
        if self.is_ready:
            reservation.expire(EndReason.PICKUP_MISSED)
            self._note(at, PRODUCT, "expired: pickup missed", reservation.id)
        else:
            reservation.cancel(EndReason.ITEM_NOT_READY)
            self._note(at, PRODUCT, "cancelled: item not ready", reservation.id)

    # --- changes shared by several actions ---------------------------------

    def _dispute(self, loan: Loan, at: datetime, who: str, account: str | None = None) -> None:
        loan.dispute()
        self._note(at, who, "disputed: no answer in time" if who == PRODUCT else "disputed the return",
                   loan.id)
        self._open_issue(IssueType.DISPUTE, at, who, account)
        if self.item.state is not ItemState.MISSING:
            self.item.report_missing()
            self._note(at, PRODUCT, "marked missing", self.item.display_code)
            self._end_reservations(at)

    def _open_issue(self, kind: IssueType, at: datetime, who: str, account: str | None) -> Issue:
        loan = self.open_loan
        if kind is IssueType.DAMAGE and not loan:
            loan = self._loan_to_inspect()      # found after the return, so it belongs to the loan that just ended
        issue = Issue(f"I-{len(self.issues) + 1}", kind, loan and loan.id)
        if account:
            issue.add_account(account, from_owner=who == self.item.owner_id)
        self.issues.append(issue)
        self._note(at, who, f"opened: {kind}", issue.id)
        return issue

    def _settle_issues(self, kind: IssueType, outcome: str, who: str, at: datetime) -> None:
        for issue in self.issues:
            if issue.type is kind and issue.is_open():
                issue.settle(outcome, who)
                self._note(at, who, f"settled: {outcome}", issue.id)

    def _count_wrong_code(self, reservation: Reservation, who: str, at: datetime) -> None:
        self._note(at, who, "entered a wrong pickup code", reservation.id)
        if reservation.wrong_code_tries >= MOST_WRONG_CODES:
            reservation.replace_code(self.new_code())
            self._note(at, PRODUCT, "pickup code replaced", reservation.id)

    def _add_check(self, moment: CheckMoment, loan_id: str | None, present: list[str], notes: str,
                   passed: bool | None) -> None:
        self.checks.append(ConditionCheck(f"C-{len(self.checks) + 1}", loan_id, moment, present,
                                          notes, passed))

    def _loan_to_inspect(self) -> Loan | None:
        """The last loan, if it was returned and its return has not been inspected yet."""
        loan = self.loans[-1] if self.loans else None
        inspected = {c.loan_id for c in self.checks if c.moment is CheckMoment.RETURN}
        return loan if loan and loan.state is LoanState.RETURNED and loan.id not in inspected else None

    def _send_to_maintenance(self, at: datetime, who: str) -> None:
        self.item.send_to_maintenance()
        self._note(at, who, "sent to maintenance", self.item.display_code)
        self._end_reservations(at)

    def _decline_overlapping(self, winner: Reservation, at: datetime) -> None:
        """A reservation was confirmed, so decline the requests that can no longer have their slot."""
        for r in self.reservations:
            if (r.state is ReservationState.PENDING
                    and overlaps(r.start, r.blocked_until, winner.start, winner.blocked_until)):
                r.decline(EndReason.SLOT_TAKEN)
                self._note(at, PRODUCT, "declined: slot taken", r.id)

    def _free_early_return(self, now: datetime) -> None:
        if not self.loans or not self.loans[-1].came_back_early():
            return
        reservation = self.find_reservation(self.loans[-1].reservation_id)
        if now < reservation.blocked_until:
            reservation.free_rest(now)
            self._note(now, PRODUCT, "freed the rest of its slot", reservation.id)

    def _item_is_back(self, at: datetime, who: str) -> None:
        if self.item.state is ItemState.MISSING:
            self.item.mark_found()
            self._note(at, who, "found, awaiting inspection", self.item.display_code)
            self._settle_issues(IssueType.LOSS, "found", who, at)
        else:
            self.item.mark_returned()
            self._note(at, PRODUCT, "awaiting inspection", self.item.display_code)

    def _retire(self, at: datetime, who: str, what: str) -> None:
        self.item.retire()
        self._note(at, who, what, self.item.display_code)
        self._settle_issues(IssueType.DAMAGE, "the item was retired", who, at)
        self._end_reservations(at)

    def _lose(self, at: datetime, who: str) -> None:
        self._settle_issues(IssueType.LOSS, "the loss was confirmed", who, at)
        self._retire(at, who, "retired as lost")

    def _end_reservations(self, at: datetime) -> None:
        """The item left service, so end the reservations it can no longer honor."""
        for r in self.reservations:
            if r.state is ReservationState.PENDING:
                r.decline(EndReason.ITEM_UNAVAILABLE)
                self._note(at, PRODUCT, "declined: item unavailable", r.id)
            elif r.state is ReservationState.CONFIRMED and self.item.state is ItemState.RETIRED:
                r.cancel(EndReason.ITEM_UNAVAILABLE)
                self._note(at, PRODUCT, "cancelled: item unavailable", r.id)

    # --- checks on the actor -------------------------------------------------

    def _check_owner(self, actor: str, action: str) -> None:
        if actor != self.item.owner_id:
            raise NotAllowed(f"Only the owner of {self.item.display_code} can {action}.")

    def _check_can_borrow(self, actor: str) -> None:
        if actor == OPERATOR:
            raise NotAllowed("Only a member can borrow.")
        if actor == self.item.owner_id:
            raise NotAllowed(f"{self.item.display_code} is yours, so you cannot borrow it.")

    def _check_side_of_loan(self, actor: str, action: str) -> None:
        """The owner at any time, or the borrower during a loan."""
        loan = self.open_loan
        borrower = self.find_reservation(loan.reservation_id).borrower_id if loan else None
        if actor not in (self.item.owner_id, borrower):
            raise NotAllowed(f"Only the owner of {self.item.display_code}, or its borrower during a loan, can {action}.")

    def _own_reservation(self, actor: str, reservation_id: str) -> Reservation:
        """The same answer whether the reservation is someone else's or does not exist."""
        for r in self.reservations:
            if r.id == reservation_id and r.borrower_id == actor:
                return r
        raise NotFound(f"You have no reservation {{}} on {self.item.display_code}.", typed=reservation_id)

    def _own_loan(self, actor: str) -> Loan:
        if self.loans:
            loan = self.loans[-1]
            if self.find_reservation(loan.reservation_id).borrower_id == actor:
                return loan
        raise NotFound(f"You have no loan of {self.item.display_code}.")

    # --- checks on the records -------------------------------------------------

    def _why_no_requests(self) -> str | None:
        """Why the item is not open to requests, or None if it is."""
        code, state = self.item.display_code, self.item.state
        if state not in (ItemState.IN_SERVICE, ItemState.AWAITING_INSPECTION):
            return f"{code} is {state} and takes no requests."
        if self.item.paused:
            return f"{code} is paused and takes no requests."
        return self._why_damaged()

    def _why_damaged(self) -> str | None:
        if self.has_open_damage:
            return f"{self.item.display_code} has an open damage report and takes no new reservations."
        return None

    def _check(self, why_not: str | None) -> None:
        if why_not:
            raise Refused(why_not)

    def _check_place(self, place: str | None, who_has: str) -> None:
        if place is None:
            raise Refused(f"{who_has} {MOST_BORROWINGS} open borrowings, the most at one time.")

    def _accessories_present(self, without: Sequence[str]) -> list[str]:
        for name in without:
            if name not in self.item.accessories:
                raise Refused(f"{self.item.display_code} is not listed with {{}}.", typed=name)
        return [name for name in self.item.accessories if name not in without]


    def _check_ready(self) -> None:
        if not self.is_ready:
            why = "on loan" if self.open_loan else self.item.state
            raise Refused(f"{self.item.display_code} is not ready: it is {why}.")

    def _check_ready_to_borrow(self, now: datetime, end: datetime) -> None:
        """As _check_ready, and names the next free time if the calendar knows one."""
        try:
            self._check_ready()
        except Refused as refusal:
            next_free = self.next_free(now, end) if self.is_open_to_requests and end > now else None
            if next_free and next_free[0] > now + MINUTE:
                raise NotFree(str(refusal), next_free) from None
            raise

    def _check_not_on_loan(self, action: str) -> None:
        if self.open_loan:
            raise Refused(f"{self.item.display_code} is on loan, so it cannot {action}.")

    def _why_not_available(self, start: datetime, end: datetime) -> str | None:
        """Why the item cannot be promised from start to end, or None if it can."""
        if not in_one_window(self.availability, start, end):
            return f"{self.item.display_code} has no window that holds the whole period."
        for p in self.availability:
            if p.kind is PeriodKind.OWNER_BLOCK and overlaps(start, end, p.start, p.end):
                return f"The owner keeps {self.item.display_code} for part of that time ({p.id})."
        blocked_until = end + self.rules.inspection_buffer
        for r in self.reservations:
            if r.blocks_calendar and overlaps(start, blocked_until, r.start, r.blocked_until):
                return "The slot is taken for part of that time."
        return None

    def _check_available(self, start: datetime, end: datetime) -> None:
        why_not = self._why_not_available(start, end)
        if why_not:
            raise NotFree(why_not, self.next_free(start, end))

    def _check_period(self, start: datetime, end: datetime, now: datetime) -> None:
        if end <= start:
            raise Refused("The end must be after the start.")
        if end <= now:
            raise Refused("That period is already over.")

    def _promised(self, now: datetime) -> list[Reservation]:
        """Reservations that still need their slot. Changes to availability must respect them."""
        return [r for r in self.reservations
                if r.blocks_calendar and now < min(r.end, r.blocked_until)]

    def _last_loan(self) -> Loan:
        if not self.loans:
            raise Refused("There is no loan yet.")
        return self.loans[-1]

    def _note(self, at: datetime, who: str, what: str, record: str) -> None:
        self.activity.append(ActivityEntry(at, who, what, record))


def whole_minute(moment: datetime) -> datetime:
    """The same moment, or the next whole minute: people cannot type seconds."""
    return minute(moment) if minute(moment) == moment else minute(moment) + MINUTE


def in_one_window(periods: list[AvailabilityPeriod], start: datetime, end: datetime) -> bool:
    return any(p.kind is PeriodKind.WINDOW and p.holds(start, end) for p in periods)


def minute(moment: datetime) -> datetime:
    """The minute that has begun. People see and type no seconds, so from 20 seconds after two until three is one hour."""
    return moment.replace(second=0, microsecond=0)


def check_length(start: datetime, end: datetime) -> None:
    if end <= start:
        raise Refused("The end must be after the start.")
    if end - minute(start) < SHORTEST:
        raise Refused("A booking lasts at least one hour.")
