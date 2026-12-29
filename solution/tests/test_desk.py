"""Every situation the desk can be in, and every command."""
from itertools import product

import pytest

from helpers import BORROWER, COMMANDS, OWNER, new_desk, snapshot
from models import ItemState, LoanState, Refused, ReservationState

I, R, L = ItemState, ReservationState, LoanState

# A situation: item state, open loan state, live reservation state.
FREE, INSPECT, REPAIR, GONE, RETIRED = [(state, None, None) for state in I]
FREE_ASKED = (I.IN_SERVICE, None, R.PENDING)
INSPECT_ASKED = (I.AWAITING_INSPECTION, None, R.PENDING)
FREE_BOOKED = (I.IN_SERVICE, None, R.CONFIRMED)
INSPECT_BOOKED = (I.AWAITING_INSPECTION, None, R.CONFIRMED)
REPAIR_BOOKED = (I.MAINTENANCE, None, R.CONFIRMED)
GONE_BOOKED = (I.MISSING, None, R.CONFIRMED)
OUT = (I.IN_SERVICE, L.ACTIVE, R.FULFILLED)
OUT_CLAIMED = (I.IN_SERVICE, L.RETURN_CLAIMED, R.FULFILLED)
GONE_OUT = (I.MISSING, L.ACTIVE, R.FULFILLED)
GONE_CLAIMED = (I.MISSING, L.RETURN_CLAIMED, R.FULFILLED)
DISPUTED = (I.MISSING, L.DISPUTED, R.FULFILLED)

# How to get there, and every command allowed from there with the situation it leads to.
SITUATIONS = {
    FREE: ([], {
        "request": FREE_ASKED, "borrow": FREE_BOOKED,
        "maintenance": REPAIR, "missing": GONE, "retire": RETIRED}),
    INSPECT: (["missing", "found"], {
        "request": INSPECT_ASKED, "pass": FREE, "fail": REPAIR, "missing": GONE}),
    REPAIR: (["maintenance"], {
        "repaired": INSPECT, "missing": GONE, "retire": RETIRED}),
    GONE: (["missing"], {"found": INSPECT, "confirm-loss": RETIRED}),
    RETIRED: (["retire"], {}),
    FREE_ASKED: (["request"], {
        "request": FREE_ASKED, "borrow": FREE_BOOKED,       # new in Challenge 1
        "approve": FREE_BOOKED, "decline": FREE, "withdraw": FREE,
        "maintenance": REPAIR, "missing": GONE, "retire": RETIRED}),
    INSPECT_ASKED: (["missing", "found", "request"], {
        "request": INSPECT_ASKED,                           # new in Challenge 1
        "approve": INSPECT_BOOKED, "decline": INSPECT, "withdraw": INSPECT,
        "pass": FREE_ASKED, "fail": REPAIR, "missing": GONE}),
    FREE_BOOKED: (["borrow"], {
        "handover": OUT, "cancel owner": FREE, "cancel borrower": FREE,
        "maintenance": REPAIR_BOOKED, "missing": GONE_BOOKED, "retire": RETIRED}),
    INSPECT_BOOKED: (["borrow", "missing", "found"], {
        "cancel owner": INSPECT, "cancel borrower": INSPECT,
        "pass": FREE_BOOKED, "fail": REPAIR_BOOKED, "missing": GONE_BOOKED}),
    REPAIR_BOOKED: (["borrow", "maintenance"], {
        "cancel owner": REPAIR, "cancel borrower": REPAIR,
        "repaired": INSPECT_BOOKED, "missing": GONE_BOOKED, "retire": RETIRED}),
    GONE_BOOKED: (["borrow", "missing"], {
        "cancel owner": GONE, "cancel borrower": GONE,
        "found": INSPECT_BOOKED, "confirm-loss": RETIRED}),
    OUT: (["borrow", "handover"], {
        "claim": OUT_CLAIMED, "acknowledge": INSPECT, "missing": GONE_OUT}),
    OUT_CLAIMED: (["borrow", "handover", "claim"], {
        "acknowledge": INSPECT, "dispute": DISPUTED, "missing": GONE_CLAIMED}),
    GONE_OUT: (["borrow", "handover", "missing"], {
        "claim": GONE_CLAIMED, "acknowledge": INSPECT, "found": INSPECT, "confirm-loss": RETIRED}),
    GONE_CLAIMED: (["borrow", "handover", "claim", "missing"], {
        "acknowledge": INSPECT, "found": INSPECT, "dispute": DISPUTED}),
    DISPUTED: (["borrow", "handover", "claim", "dispute"], {
        "settle back": INSPECT, "settle lost": RETIRED}),
}

# The domain model's table: item state and open loan state that may exist together.
POSSIBLE = {
    I.IN_SERVICE: {None, L.ACTIVE, L.RETURN_CLAIMED},
    I.AWAITING_INSPECTION: {None},
    I.MAINTENANCE: {None},
    I.MISSING: {None, L.ACTIVE, L.RETURN_CLAIMED, L.DISPUTED},
    I.RETIRED: {None},
}


def situation(desk):
    loan, live = desk.open_loan, desk.reservations[-1] if desk.reservations else None
    if live and live.state not in (R.PENDING, R.CONFIRMED) and not loan:
        live = None
    return desk.item.state, loan and loan.state, live and live.state


def states(desk):
    loans = {loan.id: loan.state for loan in desk.loans}
    issues = {issue.id: issue.outcome or "open" for issue in desk.issues}
    return ({desk.item.display_code: desk.item.state} | {r.id: r.state for r in desk.reservations}
            | loans | issues)


def desk_in(where):
    desk = new_desk()
    for command in SITUATIONS[where][0]:
        COMMANDS[command](desk)
    assert situation(desk) == where
    return desk


@pytest.mark.parametrize("where, command", list(product(SITUATIONS, COMMANDS)))
def test_every_command_in_every_situation(where, command, record_property):
    desk = desk_in(where)
    before = snapshot(desk)
    leads_to = SITUATIONS[where][1].get(command)
    if leads_to:
        old, entries = states(desk), len(desk.activity)
        COMMANDS[command](desk)
        record_property("allowed", 1)
        assert situation(desk) == leads_to
        changed = {record for record, state in states(desk).items() if state != old.get(record)}
        assert changed == {entry.record for entry in desk.activity[entries:]}      # BR-17
    else:
        with pytest.raises(Refused):
            COMMANDS[command](desk)
            record_property("allowed", 1)       # reached only if the command was not refused
        record_property("refused", 1)
        record_property("refusals that changed something", int(snapshot(desk) != before))
        assert snapshot(desk) == before


OPEN_LOANS = [None, L.ACTIVE, L.RETURN_CLAIMED, L.DISPUTED]


@pytest.mark.parametrize("item_state, loan_state", list(product(I, OPEN_LOANS)))
def test_only_possible_combinations_are_reached(item_state, loan_state, record_property):
    seen, todo = set(), [FREE]
    while todo:
        where = todo.pop()
        if where not in seen:
            seen.add(where)
            for command in SITUATIONS[where][1]:
                desk = desk_in(where)
                COMMANDS[command](desk)
                todo.append(situation(desk))
    reached = {(item, loan) for item, loan, _ in seen}
    record_property("pairs reached", int((item_state, loan_state) in reached))
    assert ((item_state, loan_state) in reached) == (loan_state in POSSIBLE[item_state])


def test_retiring_cancels_a_confirmed_reservation():
    desk = desk_in(FREE_BOOKED)
    desk.retire(OWNER)
    assert desk.reservations[-1].state is R.CANCELLED
    assert desk.reservations[-1].end_reason == "item unavailable"


@pytest.mark.parametrize("command", ["maintenance", "missing", "retire"])
def test_leaving_service_declines_a_pending_request(command):
    desk = desk_in(FREE_ASKED)
    COMMANDS[command](desk)
    assert desk.reservations[-1].state is R.DECLINED
    assert desk.reservations[-1].end_reason == "item unavailable"


@pytest.mark.parametrize("where, command, reason", [
    (FREE_ASKED, "decline", "declined"),
    (FREE_ASKED, "withdraw", "withdrawn"),
    (FREE_BOOKED, "cancel owner", "cancelled by owner"),
    (FREE_BOOKED, "cancel borrower", "cancelled by borrower")])
def test_ending_a_reservation_keeps_who_ended_it(where, command, reason):
    desk = desk_in(where)
    COMMANDS[command](desk)
    assert desk.reservations[-1].end_reason == reason


def test_second_handover_starts_no_second_loan():
    desk = desk_in(OUT)
    with pytest.raises(Refused, match="on loan"):
        COMMANDS["handover"](desk)
    assert len(desk.loans) == 1


def test_each_record_changed_gets_its_own_entry():
    desk = desk_in(OUT)
    assert [(e.who, e.record, e.what) for e in desk.activity if e.record != "EQ-1001"] == [
        (BORROWER, "R-1", "borrowed now"),
        (OWNER, "R-1", "handed over"),
        (OWNER, "L-1", "started")]


def test_only_a_confirmed_reservation_gets_a_code():
    desk = desk_in(FREE_ASKED)
    assert desk.reservations[-1].pickup_code is None
    desk.approve(OWNER, "R-1")
    assert desk.reservations[-1].pickup_code == "4821"
