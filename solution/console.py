import re
from datetime import UTC, datetime, timedelta

from clock import TestClock
from desk import LendingDesk
from models import EndReason, ItemState, LoanState, Refused, ReservationState

HELP = """\
Borrower   request <start> <end> | borrow <end> | withdraw | cancel borrower | claim
Owner      approve | decline | cancel owner | handover <code> | acknowledge | dispute
           pass | fail | maintenance | repaired | missing | found | confirm-loss | retire
Operator   settle back | settle lost
Anyone     status | history | help | quit
Demo only  wait <duration>, such as 24h, 30m or 2h50m
Times look like 2027-01-09 14:00. Leave out the end date if it is the start date."""


class DeskConsole:
    """Turns typed lines into calls on the desk, and results into text."""

    def __init__(self, desk: LendingDesk):
        self.desk = desk
        self.zone = desk.item.time_zone
        self.seen = 0       # activity entries already announced

    def handle(self, line: str) -> bool:
        """Run one command. Return False when it is time to stop."""
        words = line.split()
        if words == ["quit"]:
            return False
        self.desk.apply_deadlines()
        self._announce()
        try:
            if words:
                print(self._run(words))
        except Refused as refusal:
            print(f"Refused: {refusal}")
        self._announce()
        return True

    def _run(self, words: list[str]) -> str:
        desk = self.desk
        match words:
            case ["request", *when]:
                start, end = self._read_period(when)
                desk.request_later(start, end)
                return self._reservation()
            case ["borrow", *when]:
                desk.borrow_now(self._read_time(when))
                return self._reservation()
            case ["approve"]:
                desk.approve()
                return self._reservation()
            case ["decline"]:
                desk.decline()
                return self._reservation()
            case ["withdraw"]:
                desk.withdraw()
                return self._reservation()
            case ["cancel", "owner"]:
                desk.cancel(EndReason.CANCELLED_BY_OWNER)
                return self._reservation()
            case ["cancel", "borrower"]:
                desk.cancel(EndReason.CANCELLED_BY_BORROWER)
                return self._reservation()
            case ["handover", code]:
                desk.hand_over(code)
                return f"{self._reservation()}\n{self._loan()}"
            case ["claim"]:
                desk.claim_return()
                return self._loan()
            case ["acknowledge"]:
                desk.acknowledge_return()
                return f"{self._loan()}\n{self._item()}"
            case ["dispute"]:
                desk.dispute_return()
                return f"{self._loan()}\n{self._item()}"
            case ["settle", "back" | "lost" as outcome]:
                desk.settle(came_back=outcome == "back")
                return f"{self._loan()}\n{self._item()}"
            case ["pass"]:
                desk.inspect(passed=True)
                return self._item()
            case ["fail"]:
                desk.inspect(passed=False)
                return self._item()
            case ["maintenance"]:
                desk.send_to_maintenance()
                return self._item()
            case ["repaired"]:
                desk.mark_repaired()
                return self._item()
            case ["missing"]:
                desk.report_missing()
                return self._item()
            case ["found"]:
                desk.mark_found()
                return self._item()
            case ["confirm-loss"]:
                desk.confirm_loss()
                return self._item()
            case ["retire"]:
                desk.retire()
                return self._item()
            case ["wait", duration] if isinstance(desk.clock, TestClock):
                desk.clock.advance(read_duration(duration))
                desk.apply_deadlines()
                return f"It is {self._time(desk.clock.now())}."
            case ["status"]:
                return self.status()
            case ["history"]:
                return self._history()
            case ["help"]:
                return HELP
            case _:
                raise Refused("That is not a command. Type help.")

    # --- reading -----------------------------------------------------------

    def _read_period(self, words: list[str]) -> tuple[datetime, datetime]:
        if len(words) == 3:                     # date start end: same day
            words = [words[0], words[1], words[0], words[2]]
        if len(words) != 4:
            raise Refused("Write request <start> <end>, such as request 2027-01-09 14:00 17:00.")
        return self._read_time(words[:2]), self._read_time(words[2:])

    def _read_time(self, words: list[str]) -> datetime:
        if len(words) == 1:                     # only a time: today
            today = self.desk.clock.now().astimezone(self.zone)
            words = [f"{today:%Y-%m-%d}", words[0]]
        try:
            local = datetime.strptime(" ".join(words), "%Y-%m-%d %H:%M")
        except ValueError:
            raise Refused("Write a time like 2027-01-09 14:00.") from None
        return local.replace(tzinfo=self.zone).astimezone(UTC)

    # --- writing -----------------------------------------------------------

    def status(self) -> str:
        now = self.desk.apply_deadlines()
        lines = [self._time(now), self._item()]
        if self.desk.reservations:
            lines.append(self._reservation())
        if self.desk.loans:
            lines.append(self._loan())
        return "\n".join(lines)

    def _item(self) -> str:
        item = self.desk.item
        note = ""
        if self.desk.is_ready:
            note = " and ready"
        elif self.desk.open_loan and item.state is ItemState.IN_SERVICE:
            note = " and on loan"
        return f"{item.display_code} {item.name} is {item.state}{note}."

    def _reservation(self) -> str:
        r = self.desk.reservations[-1]
        match r.state:
            case ReservationState.PENDING:
                more = f". The owner has until {self._time(r.approval_deadline)} to approve it."
            case ReservationState.CONFIRMED:
                more = (f". Pickup code {r.pickup_code} works from {self._time(r.start)}"
                        f" until {self._time(r.pickup_deadline)}.")
            case ReservationState.FULFILLED:
                more = "."
            case _:
                more = f": {r.end_reason}."
        return f"{r.id} is {r.state}{more}"

    def _loan(self) -> str:
        loan = self.desk.loans[-1]
        more = ""
        if loan.is_overdue(self.desk.clock.now()):
            more = f" and overdue since {self._time(loan.due_at)}"
        elif loan.state is LoanState.ACTIVE:
            more = f", due {self._time(loan.due_at)}"
        elif loan.state is LoanState.RETURN_CLAIMED:
            answer_by = loan.return_claimed_at + self.desk.rules.return_answer
            more = f". The owner has until {self._time(answer_by)} to answer"
        return f"{loan.id} is {loan.state}{more}."

    def _history(self) -> str:
        rows = [f"{self._time(e.at):<26} {e.who:<9} {e.record:<8} {e.what}" for e in self.desk.activity]
        return "\n".join(rows) or "Nothing has happened yet."

    def _announce(self) -> None:
        """Print what the product did on its own since the last look."""
        for entry in self.desk.activity[self.seen:]:
            if entry.who == "product":
                print(f"* {self._time(entry.at)}: {entry.record} {entry.what}")
        self.seen = len(self.desk.activity)

    def _time(self, moment: datetime) -> str:
        t = moment.astimezone(self.zone)
        return f"{t:%a}, {t:%b} {t.day}, {t.year}, {t.hour % 12 or 12}:{t:%M} {t:%p}"


def read_duration(text: str) -> timedelta:
    found = re.fullmatch(r"(?:(\d{1,4})h)?(?:(\d{1,4})m)?", text)
    if not found or not text:
        raise Refused("Write a duration like 24h, 30m or 2h50m.")
    hours, minutes = (int(part or 0) for part in found.groups())
    return timedelta(hours=hours, minutes=minutes)
