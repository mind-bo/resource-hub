"""Every state and every action of each record, straight from the domain model."""
from copy import copy
from dataclasses import replace
from itertools import product

import pytest

from helpers import BORROWER, DRILL, OWNER, at
from models import (EndReason, Item, ItemState, Loan, LoanState, Refused, Reservation,
                    ReservationKind, ReservationState, WrongCode)

R, L, I, E = ReservationState, LoanState, ItemState, EndReason
NOW = at(9, 14, 10)

RESERVATION_ACTIONS = {
    "confirm": lambda r: r.confirm(at(9, 9)),
    "fulfill": lambda r: r.fulfill("4821", NOW),
}
for reason in EndReason:
    RESERVATION_ACTIONS |= {
        f"decline: {reason}": lambda r, reason=reason: r.decline(reason),
        f"cancel: {reason}": lambda r, reason=reason: r.cancel(reason),
        f"expire: {reason}": lambda r, reason=reason: r.expire(reason),
    }

RESERVATION_ALLOWED = {
    (R.PENDING, "confirm"): R.CONFIRMED,
    (R.PENDING, "decline: declined"): R.DECLINED,
    (R.PENDING, "decline: slot taken"): R.DECLINED,
    (R.PENDING, "decline: item unavailable"): R.DECLINED,
    (R.PENDING, "cancel: withdrawn"): R.CANCELLED,
    (R.PENDING, "expire: approval timed out"): R.EXPIRED,
    (R.CONFIRMED, "fulfill"): R.FULFILLED,
    (R.CONFIRMED, "cancel: cancelled by owner"): R.CANCELLED,
    (R.CONFIRMED, "cancel: cancelled by borrower"): R.CANCELLED,
    (R.CONFIRMED, "cancel: item unavailable"): R.CANCELLED,
    (R.CONFIRMED, "cancel: item not ready"): R.CANCELLED,
    (R.CONFIRMED, "expire: pickup missed"): R.EXPIRED,
}

LOAN_ACTIONS = {
    "claim_return": lambda l: l.claim_return(NOW),
    "acknowledge": lambda l: l.acknowledge(NOW),
    "dispute": lambda l: l.dispute(),
    "settle: came back": lambda l: l.settle(True, NOW),
    "settle: did not": lambda l: l.settle(False, NOW),
    "confirm_loss": lambda l: l.confirm_loss(NOW),
}

LOAN_ALLOWED = {
    (L.ACTIVE, "claim_return"): L.RETURN_CLAIMED,
    (L.ACTIVE, "acknowledge"): L.RETURNED,
    (L.ACTIVE, "confirm_loss"): L.LOST,
    (L.RETURN_CLAIMED, "acknowledge"): L.RETURNED,
    (L.RETURN_CLAIMED, "dispute"): L.DISPUTED,
    (L.DISPUTED, "settle: came back"): L.RETURNED,
    (L.DISPUTED, "settle: did not"): L.LOST,
}

ITEM_ACTIONS = {name: lambda i, name=name: getattr(i, name)() for name in (
    "mark_returned", "pass_inspection", "fail_inspection", "mark_repaired",
    "send_to_maintenance", "report_missing", "mark_found", "retire")}

ITEM_ALLOWED = {
    (I.IN_SERVICE, "mark_returned"): I.AWAITING_INSPECTION,
    (I.IN_SERVICE, "send_to_maintenance"): I.MAINTENANCE,
    (I.IN_SERVICE, "report_missing"): I.MISSING,
    (I.IN_SERVICE, "retire"): I.RETIRED,
    (I.AWAITING_INSPECTION, "pass_inspection"): I.IN_SERVICE,
    (I.AWAITING_INSPECTION, "fail_inspection"): I.MAINTENANCE,
    (I.AWAITING_INSPECTION, "report_missing"): I.MISSING,
    (I.MAINTENANCE, "mark_repaired"): I.AWAITING_INSPECTION,
    (I.MAINTENANCE, "retire"): I.RETIRED,
    (I.MAINTENANCE, "report_missing"): I.MISSING,
    (I.MISSING, "mark_found"): I.AWAITING_INSPECTION,
    (I.MISSING, "retire"): I.RETIRED,
}


def reservation(state):
    return Reservation("R-1", BORROWER, ReservationKind.BOOK_FOR_LATER, start=at(9, 14), end=at(9, 17),
                       blocked_until=at(9, 17, 30),
                       pickup_deadline=at(9, 14, 30), approval_deadline=at(9, 10),
                       pickup_code="4821", state=state)


def loan(state):
    return Loan("L-1", "R-1", picked_up_at=at(9, 14, 10), due_at=at(9, 17), state=state)


def item(state):
    return Item(display_code="EQ-1001", owner_id=OWNER, state=state, **DRILL)


def check(record, act, expected, record_property):
    before = copy(record)
    if expected:
        act(record)
        record_property("allowed", 1)
        assert record.state is expected
    else:
        with pytest.raises(Refused):
            act(record)
            record_property("allowed", 1)       # reached only if the step was not refused
        record_property("refused", 1)
        assert record == before         # a refused step changes nothing


@pytest.mark.parametrize("state, action", list(product(R, RESERVATION_ACTIONS)))
def test_reservation(state, action, record_property):
    check(reservation(state), RESERVATION_ACTIONS[action], RESERVATION_ALLOWED.get((state, action)), record_property)


@pytest.mark.parametrize("state, action", list(product(L, LOAN_ACTIONS)))
def test_loan(state, action, record_property):
    check(loan(state), LOAN_ACTIONS[action], LOAN_ALLOWED.get((state, action)), record_property)


@pytest.mark.parametrize("state, action", list(product(I, ITEM_ACTIONS)))
def test_item(state, action, record_property):
    check(item(state), ITEM_ACTIONS[action], ITEM_ALLOWED.get((state, action)), record_property)


@pytest.mark.parametrize("now, allowed", [
    (at(9, 9, 59), True), (at(9, 10), False), (at(9, 10, 1), False)])
def test_approval_deadline(now, allowed, record_property):
    check(reservation(R.PENDING), lambda r: r.confirm(now), allowed and R.CONFIRMED, record_property)


@pytest.mark.parametrize("now, allowed", [
    (at(9, 13, 59), False), (at(9, 14), True), (at(9, 14, 29), True), (at(9, 14, 30), False)])
def test_pickup_times(now, allowed, record_property):
    check(reservation(R.CONFIRMED), lambda r: r.fulfill("4821", now), allowed and R.FULFILLED, record_property)


def test_wrong_code_changes_one_number():
    r = reservation(R.CONFIRMED)
    with pytest.raises(WrongCode):
        r.fulfill("9999", NOW)
    assert r == replace(reservation(R.CONFIRMED), wrong_code_tries=1)


@pytest.mark.parametrize("state, now", [(R.PENDING, NOW), (R.CONFIRMED, at(9, 13, 59)),
                                        (R.CONFIRMED, at(9, 14, 30)), (R.FULFILLED, NOW)])
def test_a_code_is_not_even_read_outside_its_time(state, now, record_property):
    check(reservation(state), lambda r: r.fulfill("9999", now), None, record_property)


def test_ending_keeps_its_reason():
    r = reservation(R.PENDING)
    r.decline(E.SLOT_TAKEN)
    assert r.end_reason is E.SLOT_TAKEN


def test_overdue_is_calculated():
    l = loan(L.ACTIVE)
    assert not l.is_overdue(at(9, 16, 59))
    assert l.is_overdue(at(9, 17))
    l.claim_return(at(9, 17, 1))
    assert not l.is_overdue(at(9, 18))
