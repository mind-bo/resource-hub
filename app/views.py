"""What one person may see of an item, as plain values that can be sent as JSON."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from desk import LendingDesk
from members import Members
from models import (OPERATOR, Issue, Loan, Member, PeriodKind,
                    Reservation, ReservationState)
from storage import Row

HOUR = timedelta(hours=1)
STRANGER = "nobody"                 # no member has this ID, so it sees what everyone may see
WAITING = (ReservationState.PENDING, ReservationState.CONFIRMED)


def in_zone(moment: datetime | None, zone: ZoneInfo) -> str | None:
    """2027-01-09T14:00:00-05:00: the first 16 characters are what a clock beside the item shows."""
    return moment and moment.astimezone(zone).isoformat(timespec="seconds")


def account(member: Member) -> dict:
    """For the member themselves. The password hash never leaves the program."""
    return public(member) | {"email": member.email}


def public(member: Member) -> dict:
    return {"id": member.id, "name": member.name, "general_area": member.general_area,
            "profile": member.profile}


# One line of a long list. The row comes from lists.py, which found only what this person may see.

def notice(row: Row) -> dict:
    """N-3 is the third of this item, so its full name is the item's code and N-3."""
    return {name: row[name] for name in ("type", "item", "record", "text", "read")} | {
        "id": f"N-{row['id']}", "sent_at": local(row, "sent_at")}


def found(row: Row) -> dict:
    """An item in a search result: the same line as Views.item, without "mine"."""
    line = {name: row[name] for name in ("name", "category", "description", "condition_notes", "general_area", "time_zone")}
    yes_or_no = {name: row[name] for name in ("ready", "on_loan", "paused", "borrow_now", "open_to_requests")}
    return line | yes_or_no | {"code": row["display_code"], "accessories": row["accessories"],
                               "state": row["state_now"]}


def entry(row: Row) -> dict:
    return {"at": local(row, "at"), "who": row["name"], "what": row["what"], "item": row["display_code"],
            "record": row["record"]}


def past(row: Row) -> dict:
    """A closed loan, or a reservation that ended without one."""
    return {"id": row["id"], "state": row["state"], "reason": row["end_reason"], "item": row["display_code"],
            "item_name": row["item_name"], "borrower": row["borrower"], "mine": row["mine"],
            "start": local(row, "start"), "end": local(row, "end"), "closed_at": local(row, "closed_at")}


def local(row: Row, name: str) -> str | None:
    return row[name] and in_zone(row[name], ZoneInfo(row["time_zone"]))


class Views:
    """Every method gets the desk of one item, and returns plain values, never records."""

    def __init__(self, members: Members):
        self.members = members

    def item(self, desk: LendingDesk, who: str) -> dict:
        """One line of a list: what everyone may see."""
        item = desk.item
        return {"code": item.display_code, "name": item.name, "category": item.category,
                "description": item.description, "accessories": list(item.accessories),
                "condition_notes": item.condition_notes, "general_area": item.general_area,
                "time_zone": item.time_zone.key, "state": item.state, "ready": desk.is_ready,
                "on_loan": desk.open_loan is not None, "paused": item.paused, "borrow_now": item.borrow_now,
                "open_to_requests": desk.is_open_to_requests, "mine": item.owner_id == who}

    def details(self, desk: LendingDesk, who: str) -> dict:
        """One item in full: its calendar for everyone, the rest as far as this person is part of it."""
        now, zone = desk.apply_deadlines(), desk.item.time_zone
        return self.item(desk, who) | self.records(desk, who) | {
            "now": in_zone(now, zone),
            "owner": public(self.members.get(desk.item.owner_id)),
            "pickup_address": desk.item.pickup_address if desk.item.owner_id == who else None,
            "calendar": self.calendar(desk, who, now),
            "next_free": self.period(desk.next_free(now, now + HOUR), zone) if desk.is_open_to_requests else None,
            "checks": [{"id": c.id, "loan": c.loan_id, "moment": c.moment, "accessories": list(c.accessories),
                        "notes": c.notes, "passed": c.passed} for c in desk.checks if desk.sees(who, c.id)],
            "settled_issues": [self._issue(i) for i in desk.issues if not i.is_open() and desk.sees(who, i.id)],
            "warning": self.warning(desk, who),
        }

    # What two lists show of an item, and no more. The view of My equipment and of My borrowing holds the same, see builder.py.

    def equipment(self, desk: LendingDesk, who: str) -> dict:
        return self.item(desk, who) | {"pickup_address": desk.item.pickup_address, "warning": self.warning(desk, who),
                                       "calendar": self.calendar(desk, who, desk.clock.now())}

    def borrowing(self, desk: LendingDesk, who: str) -> dict:
        records = self.records(desk, who)
        return {"code": desk.item.display_code, "state": desk.item.state, "warning": self.warning(desk, who),
                "reservations": records["reservations"], "loan": records["loan"]}

    def warning(self, desk: LendingDesk, who: str) -> str | None:
        risk = desk.at_risk()
        return f"{risk[0].id} is at risk: the item {risk[1]}." if risk and desk.sees(who, risk[0].id) else None

    def records(self, desk: LendingDesk, who: str) -> dict:
        """Everything open on this item that this person is part of."""
        loan = desk.open_loan if desk.open_loan and desk.sees(who, desk.open_loan.id) else None
        return {"reservations": [self.reservation(desk, r, who) for r in desk.reservations
                                 if r.state in WAITING and desk.sees(who, r.id)],
                "loan": self.loan(desk, loan, who) if loan else None,
                "issues": [self._issue(i) for i in desk.issues if i.is_open() and desk.sees(who, i.id)]}

    def reservation(self, desk: LendingDesk, r: Reservation, who: str) -> dict:
        zone, mine = desk.item.time_zone, r.borrower_id == who
        shown = {"id": r.id, "item": desk.item.display_code, "item_name": desk.item.name, "kind": r.kind,
                 "state": r.state, "reason": r.end_reason, "start": in_zone(r.start, zone),
                 "end": in_zone(r.end, zone), "approval_deadline": in_zone(r.approval_deadline, zone),
                 "pickup_deadline": in_zone(r.pickup_deadline, zone),
                 "borrower": self.members.name(r.borrower_id), "mine": mine}
        if r.state is ReservationState.CONFIRMED:
            if mine:                                            # nobody else, and the code only while it is Confirmed
                shown |= {"pickup_code": r.pickup_code, "pickup_address": desk.item.pickup_address}
            elif who == desk.item.owner_id:
                shown["wrong_tries"] = r.wrong_code_tries       # after the fifth there is a new code, and this is 0 again
        return shown

    def loan(self, desk: LendingDesk, loan: Loan, who: str) -> dict:
        zone = desk.item.time_zone
        reservation = desk.find_reservation(loan.reservation_id)
        claimed, mine = loan.return_claimed_at, reservation.borrower_id == who
        shown = {"id": loan.id, "item": desk.item.display_code, "item_name": desk.item.name, "state": loan.state,
                "reservation": loan.reservation_id, "borrower": self.members.name(reservation.borrower_id),
                "mine": mine, "picked_up_at": in_zone(loan.picked_up_at, zone),
                "due_at": in_zone(loan.due_at, zone), "overdue": loan.is_overdue(desk.clock.now()),
                "answer_by": in_zone(claimed and claimed + desk.rules.return_answer, zone),
                "closed_at": in_zone(loan.closed_at, zone)}
        if mine and loan.is_open():                             # the borrower has to know where to bring it back
            shown["pickup_address"] = desk.item.pickup_address
        return shown

    def dispute(self, desk: LendingDesk) -> dict | None:
        """What the operator needs to settle a return: both accounts."""
        records = self.records(desk, OPERATOR)
        owner = self.members.name(desk.item.owner_id)
        return records | {"owner": owner} if records["loan"] else None

    def period(self, period: tuple[datetime, datetime] | None, zone: ZoneInfo) -> dict | None:
        return period and {"start": in_zone(period[0], zone), "end": in_zone(period[1], zone)}

    def _issue(self, issue: Issue) -> dict:
        return {"id": issue.id, "type": issue.type, "owner_account": issue.owner_account,
                "borrower_account": issue.borrower_account, "outcome": issue.outcome,
                "settled_by": issue.settled_by and self.members.name(issue.settled_by)}

    def calendar(self, desk: LendingDesk, who: str, now: datetime) -> list[dict]:
        """Windows, blocks and taken times that are not over. A stranger reads when, never who."""
        zone = desk.item.time_zone
        rows = [(p.start, {"id": p.id, "what": "open" if p.kind is PeriodKind.WINDOW else "owner block",
                           "start": in_zone(p.start, zone), "end": in_zone(p.end, zone)})
                for p in desk.availability if p.end > now]
        for r in desk.reservations:
            if r.blocks_calendar and r.blocked_until > now:
                rows.append((r.start, {"id": r.id if desk.sees(who, r.id) else None, "what": "taken",
                                       "start": in_zone(r.start, zone), "end": in_zone(r.blocked_until, zone)}))
        return [row for _, row in sorted(rows, key=lambda pair: pair[0])]
