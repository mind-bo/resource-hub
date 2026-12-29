import re
import shlex
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, available_timezones

from catalog import Catalog
from clock import TestClock, to_utc
from desk import LendingDesk
from members import Members
from models import (OPERATOR, PRODUCT, ActivityEntry, AvailabilityPeriod, Category, ConditionCheck, EndReason,
                    Issue, ItemState, Loan, LoanState, NotFree, PeriodKind, Refused, Reservation, ReservationState)

HELP = """\
Anyone     as <name> | as operator | items | status <item> | history <item> | condition <item>
           mine | help | quit
Member     list name=... category=... description=... accessories=... condition=... area=...
                address=... zone=...  (put quotes around values with spaces)
           request <item> <start> <end> | borrow <item> <end>
Owner      edit <item> name=... (any part of a listing except zone)
           pause <item> | resume <item> | borrow-now <item> on | borrow-now <item> off
           window <item> <start> <end> [weekly <count>] | block <item> <start> <end>
           remove <item> <W-1 or B-1> | approve <item> <R-1> | decline <item> <R-1>
           handover <item> <R-1> <code> "<condition>" [without="<accessory>, ..."]
           acknowledge <item> | dispute <item> "<your account>"
           pass <item> "<condition>" [without=...] | fail <item> "<condition>" [without=...]
           maintenance | repaired | found | confirm-loss | retire <item>
Borrower   withdraw <item> <R-1> | claim <item>
Both       cancel <item> <R-1> | damage <item> "<your account>" | missing <item> "<your account>"
           account <item> <I-1> "<your account>"
Operator   settle <item> back | settle <item> lost
Demo only  wait <duration>, such as 24h, 30m or 2h50m
Times look like 2027-01-09 14:00. Leave out the end date if it is the start date."""

# What the owner types for a listing -> the field of Item it fills.
LISTING = {"name": "name", "category": "category", "description": "description",
           "accessories": "accessories", "condition": "condition_notes", "area": "general_area",
           "address": "pickup_address", "zone": "time_zone"}

# Commands that need nothing but the item.
ITEM_COMMANDS = {
    "pause": lambda desk, actor: desk.set_paused(actor, True),
    "resume": lambda desk, actor: desk.set_paused(actor, False),
    "maintenance": LendingDesk.send_to_maintenance,
    "repaired": LendingDesk.mark_repaired,
    "found": LendingDesk.mark_found,
    "confirm-loss": LendingDesk.confirm_loss,
    "retire": LendingDesk.retire,
}


class DeskConsole:
    """One per terminal. Turns its lines into calls on the right desk, and results into text."""

    def __init__(self, catalog: Catalog, members: Members, home_zone: ZoneInfo):
        self.catalog = catalog
        self.members = members
        self.actor: str | None = None       # who sits at this terminal; nobody yet
        self.home_zone = home_zone          # for the time after wait, which belongs to no item
        self.seen: dict[tuple[str, str], int] = {}  # entries already read, per person and item

    @property
    def prompt(self) -> str:
        return f"{self.members.name(self.actor) if self.actor else 'nobody'}> "

    def answer(self, line: str) -> str | None:
        """Run one command. Return all the text for this terminal, or None when it is done."""
        if line.split() == ["quit"]:
            return None
        lines = self._news()
        try:
            words = read_words(line)
            if words:
                lines.append(self._run(words))
        except Refused as refusal:
            lines.append(f"Refused: {refusal}")
        return "\n".join([*lines, *self._news(), self.prompt])

    def _run(self, words: list[str]) -> str:
        match words:
            case ["as", name]:
                self.actor = self.members.find(name)
                return f"You are {self.members.name(self.actor)}."
            case _ if self.actor is None:
                raise Refused("Say who you are first, such as: as Ben.")
            case ["list", *details]:
                listing = read_listing(details)
                code = self.catalog.list_item(self.actor, **listing)
                return f"{code} {listing['name']} is listed. Nobody can borrow it until you add a window."
            case ["items"]:
                return self.items()
            case ["mine"]:
                return self._mine()
            case ["help"]:
                return HELP
            case ["wait", duration] if isinstance(self.catalog.clock, TestClock):
                self.catalog.clock.advance(read_duration(duration))
                self.catalog.apply_deadlines()
                return f"It is {show_time(self.catalog.clock.now(), self.home_zone)}."
            case [command, code, *rest]:
                with self.catalog.desk(code) as desk:       # the lock is held until the text is made
                    try:
                        return self._run_on(desk, [command, *rest])
                    except NotFree as refusal:
                        raise Refused(f"{refusal} {show_next(refusal.next_free, desk.item.time_zone)}") from None
        raise Refused("That is not a command. Type help.")

    def _run_on(self, desk: LendingDesk, words: list[str]) -> str:
        """Run a command on one item. The item code has already been taken out."""
        actor, zone = self.actor, desk.item.time_zone
        match words:
            case ["status"]:
                return self._status(desk)
            case ["history"]:
                return self._history(desk)
            case ["condition"]:
                return self._condition(desk)
            case ["edit", *details]:
                desk.edit(actor, **read_listing(details, whole=False))
                return f"{desk.item.display_code} is edited."
            case ["borrow-now", "on" | "off" as switch]:
                desk.set_borrow_now(actor, switch == "on")
                return f"Borrow now is {switch} for {desk.item.display_code}."
            case ["window", *when, "weekly", weeks] if weeks.isdecimal():
                windows = desk.add_window(actor, *self._read_period(desk, when), weeks=int(weeks))
                first, last = windows[0], windows[-1]
                return (f"{first.id} to {last.id} are open, first {show_span(first.start, first.end, zone)},"
                        f" last {show_span(last.start, last.end, zone)}.")
            case ["window", *when]:
                [window] = desk.add_window(actor, *self._read_period(desk, when))
                return f"{window.id} is open {show_span(window.start, window.end, zone)}."
            case ["block", *when]:
                block = desk.add_block(actor, *self._read_period(desk, when))
                return f"{block.id} is an owner block, {show_span(block.start, block.end, zone)}."
            case ["remove", period_id]:
                desk.remove_period(actor, period_id)
                return f"{period_id} is removed."
            case ["request", *when]:
                return self._reservation(desk, desk.request_later(actor, *self._read_period(desk, when)))
            case ["borrow", *when]:
                return self._reservation(desk, desk.borrow_now(actor, self._read_time(desk, when)))
            case ["approve", r]:
                return self._reservation(desk, desk.approve(actor, r))
            case ["decline", r]:
                return self._reservation(desk, desk.decline(actor, r))
            case ["withdraw", r]:
                return self._reservation(desk, desk.withdraw(actor, r))
            case ["cancel", r]:
                return self._reservation(desk, desk.cancel(actor, r))
            case ["handover", r, code, notes, *without]:
                loan = desk.hand_over(actor, r, code, read_note(notes), read_without(without))
                return f"{r} is Fulfilled.\n{self._loan(desk, loan)}"
            case ["claim"]:
                desk.claim_return(actor)
                return self._loan(desk, desk.loans[-1])
            case ["acknowledge"]:
                desk.acknowledge_return(actor)
                return f"{self._loan(desk, desk.loans[-1])}\n{self._item(desk)}"
            case ["dispute", account]:
                desk.dispute_return(actor, read_note(account))
                return f"{self._loan(desk, desk.loans[-1])}\n{self._item(desk)}"
            case ["settle", "back" | "lost" as outcome]:
                desk.settle(actor, came_back=outcome == "back")
                return f"{self._loan(desk, desk.loans[-1])}\n{self._item(desk)}"
            case ["pass" | "fail" as result, notes, *without]:
                desk.inspect(actor, result == "pass", read_note(notes), read_without(without))
                return self._item(desk)
            case ["damage", account]:
                issue = desk.report_damage(actor, read_note(account))
                return f"{self._issue(issue)}\n{self._item(desk)}"
            case ["missing", account]:
                issue = desk.report_missing(actor, read_note(account))
                return f"{self._issue(issue)}\n{self._item(desk)}"
            case ["account", issue_id, account]:
                return self._issue(desk.add_account(actor, issue_id, read_note(account)))
            case [command] if command in ITEM_COMMANDS:
                ITEM_COMMANDS[command](desk, actor)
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

    # --- writing: every line about a record is for the person who is looking ----

    def items(self) -> str:
        lines = []
        for code in self.catalog.codes():
            with self.catalog.desk(code) as desk:
                lines.append(self._item(desk))
        return "\n".join(lines)

    def _status(self, desk: LendingDesk) -> str:
        """The item and its calendar for everyone, and the records this person is part of."""
        now, item = desk.apply_deadlines(), desk.item
        calendar = [(p.start, show_period(p, item.time_zone)) for p in desk.availability if p.end > now]
        for r in desk.reservations:
            waiting = r.state in (ReservationState.PENDING, ReservationState.CONFIRMED)
            if waiting or (r.blocks_calendar and r.blocked_until > now):
                if desk.sees(self.actor, r.id):
                    calendar.append((r.start, self._slot(desk, r)))
                elif r.blocks_calendar:
                    calendar.append((r.start, f"  {'-':<5} {'taken':<12} "
                                              f"{show_span(r.start, r.blocked_until, item.time_zone)}"))
        lines = [show_time(now, item.time_zone), self._item(desk),
                 f"{item.category}. {item.description}. With: {', '.join(item.accessories)}.",
                 f"Condition: {item.condition_notes}. Area: {item.general_area}. Times are {item.time_zone}.",
                 f"Owner: {self.members.name(item.owner_id)}. Borrow now is {'on' if item.borrow_now else 'off'}."]
        lines += [row for _, row in sorted(calendar, key=lambda entry: entry[0])]
        return "\n".join(lines + self._open_matters(desk))

    def _open_reservations(self, desk: LendingDesk) -> list[str]:
        return [self._reservation(desk, r) for r in desk.reservations
                if r.state in (ReservationState.PENDING, ReservationState.CONFIRMED)
                and desk.sees(self.actor, r.id)]

    def _open_matters(self, desk: LendingDesk) -> list[str]:
        """An open loan, open issues and a warning, as far as this person is part of them."""
        lines = []
        if desk.open_loan and desk.sees(self.actor, desk.open_loan.id):
            lines.append(self._loan(desk, desk.open_loan))
        lines += [self._issue(i) for i in desk.issues if i.is_open() and desk.sees(self.actor, i.id)]
        risk = desk.at_risk()
        if risk and desk.sees(self.actor, risk[0].id):
            lines.append(f"Warning: {risk[0].id} is at risk. {desk.item.display_code} {risk[1]}.")
        return lines

    def _mine(self) -> str:
        """Everything open that this person is part of, item by item."""
        lines = []
        for code in self.catalog.codes():
            with self.catalog.desk(code) as desk:
                records = self._open_reservations(desk) + self._open_matters(desk)
                if records or desk.item.owner_id == self.actor:
                    lines += [self._item(desk)] + [f"  {line}" for r in records for line in r.split("\n")]
        return "\n".join(lines) or "Nothing is open."

    def _slot(self, desk: LendingDesk, r: Reservation) -> str:
        zone = desk.item.time_zone
        blocks = f", blocks until {show_end(r.start, r.blocked_until, zone)}" if r.blocks_calendar else ""
        return (f"  {r.id:<5} {r.state:<12} {show_span(r.start, r.end, zone)}{blocks}"
                f" ({self.members.name(r.borrower_id)})")

    def _item(self, desk: LendingDesk) -> str:
        item = desk.item
        note = ""
        if desk.is_ready:
            note = " and ready"
        elif desk.open_loan and item.state is ItemState.IN_SERVICE:
            note = " and on loan"
        return f"{item.display_code} {item.name} is {item.state}{note}.{' It is paused.' if item.paused else ''}"

    def _reservation(self, desk: LendingDesk, r: Reservation) -> str:
        zone, mine = desk.item.time_zone, r.borrower_id == self.actor
        name, period = self.members.name(r.borrower_id), show_span(r.start, r.end, zone)
        match r.state:
            case ReservationState.PENDING if mine:
                more = f". The owner has until {show_time(r.approval_deadline, zone)} to approve it."
            case ReservationState.PENDING:
                more = f". {name} asks for {period}. Answer before {show_time(r.approval_deadline, zone)}."
            case ReservationState.CONFIRMED if mine:
                more = (f". Pickup code {r.pickup_code} works from {show_time(r.start, zone)}"
                        f" until {show_time(r.pickup_deadline, zone)}."
                        f"\nPick it up at {desk.item.pickup_address}.")
            case ReservationState.CONFIRMED:
                more = f" for {name}, {period}. Ask {name} for the pickup code."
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
        borrower = desk.find_reservation(loan.reservation_id).borrower_id
        who = f" {self.members.name(borrower)} has it." if loan.state is LoanState.ACTIVE else ""
        return f"{loan.id} is {loan.state}{more}.{who}"

    def _issue(self, issue: Issue) -> str:
        status = "is open" if issue.is_open() else f"is settled: {issue.outcome}, {self.members.name(issue.settled_by)}"
        accounts = [f' {side}: "{text}"' for side, text in
                    [("Owner", issue.owner_account), ("Borrower", issue.borrower_account)] if text]
        return f"{issue.id} ({issue.type}) {status}.{''.join(accounts)}"

    def _condition(self, desk: LendingDesk) -> str:
        """Checks and issues, as far as this person is part of them."""
        lines = [show_check(c) for c in desk.checks if desk.sees(self.actor, c.id)]
        lines += [self._issue(i) for i in desk.issues if desk.sees(self.actor, i.id)]
        return "\n".join(lines) or "Nothing you are part of."

    def _history(self, desk: LendingDesk) -> str:
        zone = desk.item.time_zone
        return "\n".join(f"{show_time(e.at, zone):<26} {self.members.name(e.who):<9} {e.record:<8} {e.what}"
                         for e in desk.activity if desk.sees(self.actor, e.record)) or "Nothing you are part of."

    def _news(self) -> list[str]:
        """What others did to this person's records since this terminal last looked, in time order."""
        if self.actor in (None, OPERATOR):  # has no records of its own; mine lists the disputes
            return []
        news: list[tuple[datetime, str]] = []
        for code in self.catalog.codes():
            with self.catalog.desk(code) as desk:
                start = self.seen.get((self.actor, code), 0)
                news += [(e.at, self._entry(desk, e)) for e in desk.activity[start:]
                         if e.who != self.actor and desk.sees(self.actor, e.record)]
                self.seen[self.actor, code] = len(desk.activity)
        return [text for _, text in sorted(news, key=lambda pair: pair[0])]

    def _entry(self, desk: LendingDesk, entry: ActivityEntry) -> str:
        code, zone = desk.item.display_code, desk.item.time_zone
        record = code if entry.record == code else f"{code} {entry.record}"
        by = f" ({self.members.name(entry.who)})" if entry.who != PRODUCT else ""
        return f"* {show_time(entry.at, zone)}: {record} {entry.what}{by}{self._lost_slot(desk, entry)}"

    def _lost_slot(self, desk: LendingDesk, entry: ActivityEntry) -> str:
        """For the borrower who lost a slot to someone else: the next free time, worked out now."""
        for r in desk.reservations:
            if (r.id == entry.record and r.end_reason is EndReason.SLOT_TAKEN
                    and r.borrower_id == self.actor and desk.is_open_to_requests):
                start = max(r.start, desk.clock.now())
                return f". {show_next(desk.next_free(start, start + (r.end - r.start)), desk.item.time_zone)}"
        return ""


# --- text in, text out -------------------------------------------------------

def read_words(line: str) -> list[str]:
    try:
        return shlex.split(line)
    except ValueError:
        raise Refused("A quotation mark is not closed.") from None


def read_listing(words: list[str], whole: bool = True) -> dict:
    """The parts of a listing: all of them for a new one, some of them for an edit."""
    typed = dict(word.split("=", 1) for word in words if "=" in word)
    missing = [key for key in (LISTING if whole else typed) if not typed.get(key, "").strip()]
    if missing:
        raise Refused(f"A listing also needs: {', '.join(missing)}.")
    if not words or len(words) != len(typed) or not typed.keys() <= LISTING.keys():
        raise Refused(f"A listing has these parts, once each: {', '.join(LISTING)}.")
    details = {LISTING[key]: value.strip() for key, value in typed.items()}
    if "category" in details:
        if details["category"] not in list(Category):
            raise Refused(f"The category is one of: {', '.join(Category)}.")
        details["category"] = Category(details["category"])
    if "time_zone" in details:
        if details["time_zone"] not in available_timezones():
            raise Refused("Write a time zone like America/Detroit.")
        details["time_zone"] = ZoneInfo(details["time_zone"])
    if "accessories" in details:
        details["accessories"] = [part.strip() for part in details["accessories"].split(",")]
    return details


def read_note(text: str) -> str:
    if not text.strip():
        raise Refused("Write what you saw, between quotation marks.")
    return text.strip()


def read_without(words: list[str]) -> list[str]:
    """without="charger, two batteries" -> the accessories that are not there."""
    match words:
        case []:
            return []
        case [word] if word.startswith("without="):
            return [part.strip() for part in word.removeprefix("without=").split(",")]
    raise Refused('End with without="...", or put quotation marks around your text.')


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


def show_next(period: tuple[datetime, datetime] | None, zone: ZoneInfo) -> str:
    if period is None:
        return "No later time of that length is free."
    return f"The next free time is {show_span(*period, zone)}."


def show_check(check: ConditionCheck) -> str:
    result = {True: " Passed.", False: " Failed.", None: ""}[check.passed]
    loan = f" of {check.loan_id}" if check.loan_id else ""
    return f'{check.id} {check.moment}{loan}: {", ".join(check.accessories) or "no accessories"}. "{check.notes}"{result}'


def show_period(period: AvailabilityPeriod, zone: ZoneInfo) -> str:
    kind = "open" if period.kind is PeriodKind.WINDOW else "owner block"
    return f"  {period.id:<5} {kind:<12} {show_span(period.start, period.end, zone)}"
