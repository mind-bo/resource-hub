import re
import shlex
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, available_timezones

from catalog import Catalog
from clock import TestClock, to_utc
from desk import LendingDesk
from models import (AvailabilityPeriod, Category, EndReason, ItemState, Loan, LoanState, PeriodKind,
                    Refused, Reservation, ReservationState)

HELP = """\
Items      list name=... category=... description=... accessories=... condition=... area=...
                address=... zone=...  (put quotes around values with spaces)
           items | status <item> | history <item>
Calendar   window <item> <start> <end> [weekly <count>] | block <item> <start> <end>
           remove <item> <W-1 or B-1>
Borrower   request <item> <start> <end> | borrow <item> <end> | withdraw <item> <R-1>
           cancel <item> <R-1> borrower | claim <item>
Owner      approve <item> <R-1> | decline <item> <R-1> | cancel <item> <R-1> owner
           handover <item> <R-1> <code> | acknowledge <item> | dispute <item>
           pass | fail | maintenance | repaired | missing | found | confirm-loss | retire <item>
Operator   settle <item> back | settle <item> lost
Anyone     help | quit
Demo only  wait <duration>, such as 24h, 30m or 2h50m
Times look like 2027-01-09 14:00. Leave out the end date if it is the start date."""

# What the owner types for a listing -> the field of Item it fills.
LISTING = {"name": "name", "category": "category", "description": "description",
           "accessories": "accessories", "condition": "condition_notes", "area": "general_area",
           "address": "pickup_address", "zone": "time_zone"}

# Commands that need nothing but the item.
ITEM_COMMANDS = {
    "claim": LendingDesk.claim_return,
    "acknowledge": LendingDesk.acknowledge_return,
    "dispute": LendingDesk.dispute_return,
    "pass": lambda desk: desk.inspect(passed=True),
    "fail": lambda desk: desk.inspect(passed=False),
    "maintenance": LendingDesk.send_to_maintenance,
    "repaired": LendingDesk.mark_repaired,
    "missing": LendingDesk.report_missing,
    "found": LendingDesk.mark_found,
    "confirm-loss": LendingDesk.confirm_loss,
    "retire": LendingDesk.retire,
}


class DeskConsole:
    """Turns typed lines into calls on the right desk, and results into text."""

    def __init__(self, catalog: Catalog, home_zone: ZoneInfo):
        self.catalog = catalog
        self.home_zone = home_zone          # for the time after wait, which belongs to no item
        self.seen: dict[str, int] = {}      # activity entries already announced, per item

    def handle(self, line: str) -> bool:
        """Run one command. Return False when it is time to stop."""
        if line.split() == ["quit"]:
            return False
        self.catalog.apply_deadlines()
        self._announce()
        try:
            words = read_words(line)
            if words:
                print(self._run(words))
        except Refused as refusal:
            print(f"Refused: {refusal}")
        self._announce()
        return True

    def _run(self, words: list[str]) -> str:
        match words:
            case ["list", *details]:
                desk = self.catalog.list_item(**read_listing(details))
                return f"{desk.item.display_code} {desk.item.name} is listed. Nobody can borrow it until you add a window."
            case ["items"]:
                return self.items()
            case ["help"]:
                return HELP
            case ["wait", duration] if isinstance(self.catalog.clock, TestClock):
                self.catalog.clock.advance(read_duration(duration))
                self.catalog.apply_deadlines()
                return f"It is {show_time(self.catalog.clock.now(), self.home_zone)}."
            case [command, code, *rest]:
                return self._run_on(self.catalog.desk(code), [command, *rest])
        raise Refused("That is not a command. Type help.")

    def _run_on(self, desk: LendingDesk, words: list[str]) -> str:
        """Run a command on one item. The item code has already been taken out."""
        zone = desk.item.time_zone
        match words:
            case ["status"]:
                return self._status(desk)
            case ["history"]:
                return self._history(desk)
            case ["window", *when, "weekly", weeks] if weeks.isdecimal():
                windows = desk.add_window(*self._read_period(desk, when), weeks=int(weeks))
                first, last = windows[0], windows[-1]
                return (f"{first.id} to {last.id} are open, first {show_span(first.start, first.end, zone)},"
                        f" last {show_span(last.start, last.end, zone)}.")
            case ["window", *when]:
                [window] = desk.add_window(*self._read_period(desk, when))
                return f"{window.id} is open {show_span(window.start, window.end, zone)}."
            case ["block", *when]:
                block = desk.add_block(*self._read_period(desk, when))
                return f"{block.id} is an owner block, {show_span(block.start, block.end, zone)}."
            case ["remove", period_id]:
                desk.remove_period(period_id)
                return f"{period_id} is removed."
            case ["request", *when]:
                return self._reservation(desk, desk.request_later(*self._read_period(desk, when)))
            case ["borrow", *when]:
                return self._reservation(desk, desk.borrow_now(self._read_time(desk, when)))
            case ["approve", r]:
                return self._reservation(desk, desk.approve(r))
            case ["decline", r]:
                return self._reservation(desk, desk.decline(r))
            case ["withdraw", r]:
                return self._reservation(desk, desk.withdraw(r))
            case ["cancel", r, "owner"]:
                return self._reservation(desk, desk.cancel(r, EndReason.CANCELLED_BY_OWNER))
            case ["cancel", r, "borrower"]:
                return self._reservation(desk, desk.cancel(r, EndReason.CANCELLED_BY_BORROWER))
            case ["handover", r, code]:
                loan = desk.hand_over(r, code)
                return f"{self._reservation(desk, desk.find_reservation(r))}\n{self._loan(desk, loan)}"
            case ["settle", "back" | "lost" as outcome]:
                desk.settle(came_back=outcome == "back")
                return f"{self._loan(desk, desk.loans[-1])}\n{self._item(desk)}"
            case [command] if command in ITEM_COMMANDS:
                ITEM_COMMANDS[command](desk)
                if command == "claim":
                    return self._loan(desk, desk.loans[-1])
                if command in ("acknowledge", "dispute"):
                    return f"{self._loan(desk, desk.loans[-1])}\n{self._item(desk)}"
                return self._item(desk)
        raise Refused("That is not a command. Type help.")

    # --- reading -----------------------------------------------------------

    def _read_period(self, desk: LendingDesk, words: list[str]) -> tuple[datetime, datetime]:
        if len(words) == 3:                     # date start end: same day
            words = [words[0], words[1], words[0], words[2]]
        if len(words) != 4:
            raise Refused("Write a start and an end, such as 2027-01-09 14:00 17:00.")
        return self._read_time(desk, words[:2]), self._read_time(desk, words[2:])

    def _read_time(self, desk: LendingDesk, words: list[str]) -> datetime:
        zone = desk.item.time_zone
        if len(words) == 1:                     # only a time: today
            words = [f"{desk.clock.now().astimezone(zone):%Y-%m-%d}", words[0]]
        try:
            local = datetime.strptime(" ".join(words), "%Y-%m-%d %H:%M")
        except ValueError:
            raise Refused("Write a time like 2027-01-09 14:00.") from None
        return to_utc(local.replace(tzinfo=zone))

    # --- writing -----------------------------------------------------------

    def items(self) -> str:
        return "\n".join(self._item(desk) for desk in self.catalog.desks.values())

    def _status(self, desk: LendingDesk) -> str:
        """The item, its calendar from now on in time order, and an open loan."""
        now, item = desk.apply_deadlines(), desk.item
        calendar = [(p.start, show_period(p, item.time_zone)) for p in desk.availability if p.end > now]
        for r in desk.reservations:
            waiting = r.state in (ReservationState.PENDING, ReservationState.CONFIRMED)
            if waiting or (r.blocks_calendar and r.blocked_until > now):
                calendar.append((r.start, self._slot(desk, r)))
        lines = [show_time(now, item.time_zone), self._item(desk),
                 f"{item.category}. {item.description}. With: {', '.join(item.accessories)}.",
                 f"Condition: {item.condition_notes}. Area: {item.general_area}. Times are {item.time_zone}."]
        lines += [row for _, row in sorted(calendar, key=lambda entry: entry[0])]
        if desk.open_loan:
            lines.append(self._loan(desk, desk.open_loan))
        return "\n".join(lines)

    def _slot(self, desk: LendingDesk, r: Reservation) -> str:
        zone = desk.item.time_zone
        blocks = f", blocks until {show_end(r.start, r.blocked_until, zone)}" if r.blocks_calendar else ""
        return f"  {r.id:<5} {r.state:<12} {show_span(r.start, r.end, zone)}{blocks}"

    def _item(self, desk: LendingDesk) -> str:
        item = desk.item
        note = ""
        if desk.is_ready:
            note = " and ready"
        elif desk.open_loan and item.state is ItemState.IN_SERVICE:
            note = " and on loan"
        return f"{item.display_code} {item.name} is {item.state}{note}."

    def _reservation(self, desk: LendingDesk, r: Reservation) -> str:
        zone = desk.item.time_zone
        match r.state:
            case ReservationState.PENDING:
                more = f". The owner has until {show_time(r.approval_deadline, zone)} to approve it."
            case ReservationState.CONFIRMED:
                more = (f". Pickup code {r.pickup_code} works from {show_time(r.start, zone)}"
                        f" until {show_time(r.pickup_deadline, zone)}."
                        f"\nPick it up at {desk.item.pickup_address}.")
            case ReservationState.FULFILLED:
                more = "."
            case _:
                more = f": {r.end_reason}."
        return f"{r.id} is {r.state}{more}"

    def _loan(self, desk: LendingDesk, loan: Loan) -> str:
        zone, more = desk.item.time_zone, ""
        if loan.is_overdue(desk.clock.now()):
            more = f" and overdue since {show_time(loan.due_at, zone)}"
        elif loan.state is LoanState.ACTIVE:
            more = f", due {show_time(loan.due_at, zone)}"
        elif loan.state is LoanState.RETURN_CLAIMED:
            answer_by = loan.return_claimed_at + desk.rules.return_answer
            more = f". The owner has until {show_time(answer_by, zone)} to answer"
        return f"{loan.id} is {loan.state}{more}."

    def _history(self, desk: LendingDesk) -> str:
        zone = desk.item.time_zone
        return "\n".join(f"{show_time(e.at, zone):<26} {e.who:<9} {e.record:<8} {e.what}"
                         for e in desk.activity)

    def _announce(self) -> None:
        """Print what the product did on its own since the last look, in time order."""
        new = []
        for code, desk in self.catalog.desks.items():
            new += [(e, desk) for e in desk.activity[self.seen.get(code, 0):] if e.who == "product"]
            self.seen[code] = len(desk.activity)
        for entry, desk in sorted(new, key=lambda pair: pair[0].at):
            code = desk.item.display_code
            record = code if entry.record == code else f"{code} {entry.record}"
            print(f"* {show_time(entry.at, desk.item.time_zone)}: {record} {entry.what}")


# --- text in, text out -------------------------------------------------------

def read_words(line: str) -> list[str]:
    try:
        return shlex.split(line)
    except ValueError:
        raise Refused("A quotation mark is not closed.") from None


def read_listing(words: list[str]) -> dict:
    typed = dict(word.split("=", 1) for word in words if "=" in word)
    missing = [key for key in LISTING if not typed.get(key, "").strip()]
    if missing:
        raise Refused(f"A listing also needs: {', '.join(missing)}.")
    if len(words) != len(LISTING) or typed.keys() != LISTING.keys():
        raise Refused(f"A listing has these parts, once each: {', '.join(LISTING)}.")
    details = {LISTING[key]: value.strip() for key, value in typed.items()}
    if details["category"] not in list(Category):
        raise Refused(f"The category is one of: {', '.join(Category)}.")
    if details["time_zone"] not in available_timezones():
        raise Refused("Write a time zone like America/Detroit.")
    details["category"] = Category(details["category"])
    details["accessories"] = [part.strip() for part in details["accessories"].split(",")]
    details["time_zone"] = ZoneInfo(details["time_zone"])
    return details


def read_duration(text: str) -> timedelta:
    found = re.fullmatch(r"(?:(\d{1,4})h)?(?:(\d{1,4})m)?", text)
    if not found or not text:
        raise Refused("Write a duration like 24h, 30m or 2h50m.")
    hours, minutes = (int(part or 0) for part in found.groups())
    return timedelta(hours=hours, minutes=minutes)


def show_time(moment: datetime, zone: ZoneInfo) -> str:
    t = moment.astimezone(zone)
    return f"{t:%a}, {t:%b} {t.day}, {t.year}, {t.hour % 12 or 12}:{t:%M} {t:%p}"


def show_end(start: datetime, end: datetime, zone: ZoneInfo) -> str:
    """The end of a period: only the time if it is on the day it started."""
    same_day = start.astimezone(zone).date() == end.astimezone(zone).date()
    return show_time(end, zone).rsplit(", ", 1)[1] if same_day else show_time(end, zone)


def show_span(start: datetime, end: datetime, zone: ZoneInfo) -> str:
    return f"{show_time(start, zone)} to {show_end(start, end, zone)}"


def show_period(period: AvailabilityPeriod, zone: ZoneInfo) -> str:
    kind = "open" if period.kind is PeriodKind.WINDOW else "owner block"
    return f"  {period.id:<5} {kind:<12} {show_span(period.start, period.end, zone)}"
