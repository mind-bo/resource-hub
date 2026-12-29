from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

from clock import Clock
from models import (ActivityEntry, EndReason, Item, ItemState, Loan, LoanState, Refused,
                    Reservation, ReservationKind, ReservationState)

SHORTEST = timedelta(hours=1)


@dataclass(frozen=True)
class TimeRules:
    approval_window: timedelta = timedelta(hours=24)
    pickup_window: timedelta = timedelta(minutes=30)
    return_answer: timedelta = timedelta(hours=48)


class LendingDesk:
    """Decides every change to one item."""

    def __init__(self, item: Item, clock: Clock, new_code: Callable[[], str],
                 rules: TimeRules = TimeRules()):
        self.item = item
        self.reservations: list[Reservation] = []
        self.loans: list[Loan] = []
        self.activity: list[ActivityEntry] = []
        self.clock = clock
        self.new_code = new_code
        self.rules = rules

    # --- questions -------------------------------------------------------

    @property
    def open_loan(self) -> Loan | None:
        return next((loan for loan in self.loans if loan.is_open()), None)

    @property
    def is_ready(self) -> bool:
        return self.item.state is ItemState.IN_SERVICE and self.open_loan is None

    @property
    def live_reservation(self) -> Reservation | None:
        """Pending, Confirmed, or Fulfilled with an open loan."""
        if not self.reservations:
            return None
        last = self.reservations[-1]
        waiting = last.state in (ReservationState.PENDING, ReservationState.CONFIRMED)
        return last if waiting or self.open_loan else None

    # --- reservation -----------------------------------------------------

    def request_later(self, start: datetime, end: datetime) -> Reservation:
        now = self.apply_deadlines()
        if self.item.state not in (ItemState.IN_SERVICE, ItemState.AWAITING_INSPECTION):
            raise Refused(f"{self.item.display_code} is {self.item.state} and takes no requests.")
        self._check_no_live_reservation()
        if start <= now:
            raise Refused("The start must be in the future. To start now, use borrow.")
        check_length(start, end)
        reservation = Reservation(
            id=f"R-{len(self.reservations) + 1}",
            kind=ReservationKind.BOOK_FOR_LATER,
            start=start,
            end=end,
            pickup_deadline=start + self.rules.pickup_window,
            approval_deadline=min(now + self.rules.approval_window, start),
        )
        self.reservations.append(reservation)
        self._note(now, "borrower", "requested", reservation.id)
        return reservation

    def borrow_now(self, end: datetime) -> Reservation:
        now = self.apply_deadlines()
        self._check_ready()
        self._check_no_live_reservation()
        check_length(now, end)
        reservation = Reservation(
            id=f"R-{len(self.reservations) + 1}",
            kind=ReservationKind.BORROW_NOW,
            start=now,
            end=end,
            pickup_deadline=now + self.rules.pickup_window,
            pickup_code=self.new_code(),
            state=ReservationState.CONFIRMED,
        )
        self.reservations.append(reservation)
        self._note(now, "borrower", "borrowed now", reservation.id)
        return reservation

    def approve(self) -> None:
        now = self.apply_deadlines()
        reservation = self._last_reservation()
        reservation.confirm(now)            # the only step that can refuse
        reservation.pickup_code = self.new_code()
        self._note(now, "owner", "approved", reservation.id)

    def decline(self) -> None:
        now = self.apply_deadlines()
        reservation = self._last_reservation()
        reservation.decline(EndReason.DECLINED)
        self._note(now, "owner", "declined", reservation.id)

    def withdraw(self) -> None:
        now = self.apply_deadlines()
        reservation = self._last_reservation()
        reservation.cancel(EndReason.WITHDRAWN)
        self._note(now, "borrower", "withdrew", reservation.id)

    def cancel(self, reason: EndReason) -> None:
        """The owner or the borrower cancels a Confirmed reservation."""
        now = self.apply_deadlines()
        who = {EndReason.CANCELLED_BY_OWNER: "owner",
               EndReason.CANCELLED_BY_BORROWER: "borrower"}[reason]
        reservation = self._last_reservation()
        reservation.cancel(reason)
        self._note(now, who, "cancelled", reservation.id)

    # --- loan ------------------------------------------------------------

    def hand_over(self, code: str) -> Loan:
        now = self.apply_deadlines()
        reservation = self._last_reservation()
        self._check_ready()
        reservation.fulfill(code, now)      # the last step that can refuse
        loan = Loan(
            id=f"L-{len(self.loans) + 1}",
            reservation_id=reservation.id,
            picked_up_at=now,
            due_at=reservation.end,
        )
        self.loans.append(loan)
        self._note(now, "owner", "handed over", reservation.id)
        self._note(now, "owner", "started", loan.id)
        return loan

    def claim_return(self) -> None:
        now = self.apply_deadlines()
        loan = self._last_loan()
        loan.claim_return(now)
        self._note(now, "borrower", "said it is back", loan.id)

    def acknowledge_return(self) -> None:
        now = self.apply_deadlines()
        loan = self._last_loan()
        loan.acknowledge(now)
        self._note(now, "owner", "acknowledged the return", loan.id)
        self._item_is_back(now, "owner")

    def dispute_return(self) -> None:
        now = self.apply_deadlines()
        self._dispute(self._last_loan(), now, "owner")

    def settle(self, came_back: bool) -> None:
        now = self.apply_deadlines()
        loan = self._last_loan()
        loan.settle(came_back, now)
        if came_back:
            self._note(now, "operator", "settled: it came back", loan.id)
            self._item_is_back(now, "operator")
        else:
            self._note(now, "operator", "settled: it did not come back", loan.id)
            self._retire(now, "operator", "retired as lost")

    # --- item ------------------------------------------------------------

    def inspect(self, passed: bool) -> None:
        now = self.apply_deadlines()
        if passed:
            self.item.pass_inspection()
            self._note(now, "owner", "passed inspection", self.item.display_code)
        else:
            self.item.fail_inspection()
            self._note(now, "owner", "failed inspection", self.item.display_code)
            self._end_reservations(now)

    def send_to_maintenance(self) -> None:
        now = self.apply_deadlines()
        self._check_not_on_loan("be sent to maintenance")
        self.item.send_to_maintenance()
        self._note(now, "owner", "sent to maintenance", self.item.display_code)
        self._end_reservations(now)

    def mark_repaired(self) -> None:
        now = self.apply_deadlines()
        self.item.mark_repaired()
        self._note(now, "owner", "repaired", self.item.display_code)

    def report_missing(self) -> None:
        now = self.apply_deadlines()
        self.item.report_missing()
        self._note(now, "owner", "reported missing", self.item.display_code)
        self._end_reservations(now)

    def mark_found(self) -> None:
        now = self.apply_deadlines()
        if self.item.state is not ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is {self.item.state}, so it cannot be marked as found.")
        loan = self.open_loan
        if loan:
            loan.acknowledge(now)
            self._note(now, "owner", "acknowledged the return", loan.id)
        self._item_is_back(now, "owner")

    def confirm_loss(self) -> None:
        now = self.apply_deadlines()
        if self.item.state is not ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is {self.item.state}, so its loss cannot be confirmed.")
        loan = self.open_loan
        if loan:
            loan.confirm_loss(now)          # the last step that can refuse
            self._note(now, "owner", "confirmed the loss", loan.id)
        self._retire(now, "owner", "retired as lost")

    def retire(self) -> None:
        now = self.apply_deadlines()
        self._check_not_on_loan("be retired")
        if self.item.state is ItemState.MISSING:
            raise Refused(f"{self.item.display_code} is Missing. Mark it as found or confirm the loss.")
        self._retire(now, "owner", "retired")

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
            yield answer_by, lambda at: self._dispute(loan, at, "product")

    def _approval_timed_out(self, reservation: Reservation, at: datetime) -> None:
        reservation.expire(EndReason.APPROVAL_TIMED_OUT)
        self._note(at, "product", "expired: approval timed out", reservation.id)

    def _pickup_window_closed(self, reservation: Reservation, at: datetime) -> None:
        if self.is_ready:
            reservation.expire(EndReason.PICKUP_MISSED)
            self._note(at, "product", "expired: pickup missed", reservation.id)
        else:
            reservation.cancel(EndReason.ITEM_NOT_READY)
            self._note(at, "product", "cancelled: item not ready", reservation.id)

    # --- changes shared by several actions ---------------------------------

    def _dispute(self, loan: Loan, at: datetime, who: str) -> None:
        loan.dispute()
        self._note(at, who, "disputed the return" if who == "owner" else "disputed: no answer in time",
                   loan.id)
        if self.item.state is not ItemState.MISSING:
            self.item.report_missing()
            self._note(at, "product", "marked missing", self.item.display_code)
            self._end_reservations(at)

    def _item_is_back(self, at: datetime, who: str) -> None:
        if self.item.state is ItemState.MISSING:
            self.item.mark_found()
            self._note(at, who, "found, awaiting inspection", self.item.display_code)
        else:
            self.item.mark_returned()
            self._note(at, "product", "awaiting inspection", self.item.display_code)

    def _retire(self, at: datetime, who: str, what: str) -> None:
        self.item.retire()
        self._note(at, who, what, self.item.display_code)
        self._end_reservations(at)

    def _end_reservations(self, at: datetime) -> None:
        """The item left service, so end the reservations it can no longer honor."""
        for r in self.reservations:
            if r.state is ReservationState.PENDING:
                r.decline(EndReason.ITEM_UNAVAILABLE)
                self._note(at, "product", "declined: item unavailable", r.id)
            elif r.state is ReservationState.CONFIRMED and self.item.state is ItemState.RETIRED:
                r.cancel(EndReason.ITEM_UNAVAILABLE)
                self._note(at, "product", "cancelled: item unavailable", r.id)

    # --- checks ------------------------------------------------------------

    def _check_ready(self) -> None:
        if not self.is_ready:
            why = "on loan" if self.open_loan else self.item.state
            raise Refused(f"{self.item.display_code} is not ready: it is {why}.")

    def _check_not_on_loan(self, action: str) -> None:
        if self.open_loan:
            raise Refused(f"{self.item.display_code} is on loan, so it cannot {action}.")

    def _check_no_live_reservation(self) -> None:
        live = self.live_reservation
        if live:
            raise Refused(f"One reservation at a time: {live.id} is {live.state}.")

    def _last_reservation(self) -> Reservation:
        if not self.reservations:
            raise Refused("There is no reservation yet.")
        return self.reservations[-1]

    def _last_loan(self) -> Loan:
        if not self.loans:
            raise Refused("There is no loan yet.")
        return self.loans[-1]

    def _note(self, at: datetime, who: str, what: str, record: str) -> None:
        self.activity.append(ActivityEntry(at, who, what, record))


def minute(moment: datetime) -> datetime:
    """The minute that has begun. People see and type no seconds, so from 20 seconds after two until three is one hour."""
    return moment.replace(second=0, microsecond=0)


def check_length(start: datetime, end: datetime) -> None:
    if end <= start:
        raise Refused("The end must be after the start.")
    if end - minute(start) < SHORTEST:
        raise Refused("A booking lasts at least one hour.")
