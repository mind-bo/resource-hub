import random
from collections import Counter
from datetime import datetime, timedelta

import pytest

from helpers import BORROWER, ALL_COMMANDS, DETROIT, OWNER, at, new_desk
from models import EndReason, ItemState, LoanState, Refused, ReservationState
from test_desk import POSSIBLE

MINUTE = timedelta(minutes=1)


def requested():
    desk = new_desk()
    desk.request_later(BORROWER, at(9, 14), at(9, 17))
    return desk


def move_to(desk, moment):
    desk.clock.advance(moment - desk.clock.now())


def approved():
    desk = requested()
    move_to(desk, at(8, 18))
    desk.approve(OWNER, "R-1")
    return desk


def test_the_loan_on_the_clock():
    desk = approved()
    move_to(desk, at(9, 14, 10))
    loan = desk.hand_over(OWNER, "R-1", "4821", "Good")
    move_to(desk, at(9, 17))
    assert loan.is_overdue(desk.clock.now())
    desk.claim_return(BORROWER)
    assert not loan.is_overdue(desk.clock.now())
    move_to(desk, at(9, 17, 5))
    desk.acknowledge_return(OWNER)
    move_to(desk, at(9, 17, 20))
    desk.inspect(OWNER, passed=True, notes="Looked at it")
    assert desk.is_ready
    assert loan.closed_at == at(9, 17, 5)


def test_approval_times_out_at_the_deadline(record_property):
    desk = requested()
    move_to(desk, at(9, 10) - MINUTE)
    desk.apply_deadlines()
    record_property("one minute before", desk.reservations[0].state)
    assert desk.reservations[0].state is ReservationState.PENDING
    move_to(desk, at(9, 10))
    with pytest.raises(Refused, match="approval timed out") as refusal:
        desk.approve(OWNER, "R-1")
    record_property("at the deadline", desk.reservations[0].state)
    record_property("answer to approve", refusal.value)
    assert desk.reservations[0].state is ReservationState.EXPIRED


def test_the_start_is_the_deadline_when_it_comes_first():
    desk = new_desk()
    r = desk.request_later(BORROWER, at(8, 12), at(8, 13))
    assert r.approval_deadline == at(8, 12)


def test_pickup_missed_when_the_item_is_ready(record_property):
    desk = approved()
    move_to(desk, at(9, 14, 30))
    with pytest.raises(Refused, match="pickup missed") as refusal:
        desk.hand_over(OWNER, "R-1", "4821", "Good")
    record_property("answer to the code", refusal.value)
    record_property("reason noted", desk.reservations[0].end_reason)
    assert desk.reservations[0].end_reason is EndReason.PICKUP_MISSED


def test_item_not_ready_when_it_is_not():
    desk = approved()
    desk.send_to_maintenance(OWNER)
    move_to(desk, at(9, 14, 30))
    desk.apply_deadlines()
    assert desk.reservations[0].state is ReservationState.CANCELLED
    assert desk.reservations[0].end_reason is EndReason.ITEM_NOT_READY


def test_a_late_repair_does_not_rewrite_the_reason():
    desk = approved()
    desk.send_to_maintenance(OWNER)
    move_to(desk, at(9, 20))
    desk.mark_repaired(OWNER)                    # the deadline passed five and a half hours ago
    desk.inspect(OWNER, passed=True, notes="Looked at it")
    assert desk.is_ready
    assert desk.reservations[0].end_reason is EndReason.ITEM_NOT_READY


def test_an_entry_carries_the_time_of_the_deadline():
    desk = approved()
    move_to(desk, at(12, 9))
    desk.apply_deadlines()
    assert desk.activity[-1].at == at(9, 14, 30)
    assert desk.activity[-1].who == "product"


def test_no_answer_for_48_hours_disputes_the_return(record_property):
    desk = approved()
    move_to(desk, at(9, 14, 10))
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    move_to(desk, at(9, 17))
    desk.claim_return(BORROWER)
    move_to(desk, at(11, 17) - MINUTE)
    desk.apply_deadlines()
    record_property("one minute before", f"loan {desk.open_loan.state}, item {desk.item.state}")
    assert desk.open_loan.state is LoanState.RETURN_CLAIMED
    move_to(desk, at(11, 17))
    desk.apply_deadlines()
    record_property("at 48 hours", f"loan {desk.open_loan.state}, item {desk.item.state}")
    assert desk.open_loan.state is LoanState.DISPUTED
    assert desk.item.state is ItemState.MISSING


def test_24_hours_are_24_real_hours_when_the_clocks_change():
    saturday = datetime(2027, 3, 13, 10, 0, tzinfo=DETROIT)
    desk = new_desk(saturday)
    r = desk.request_later(BORROWER, datetime(2027, 3, 15, 9, 0, tzinfo=DETROIT),
                           datetime(2027, 3, 15, 12, 0, tzinfo=DETROIT))
    assert r.approval_deadline.astimezone(DETROIT).hour == 11


@pytest.mark.parametrize("seed", range(200))
def test_random_steps_never_break_a_rule(seed, record_property):
    dice = random.Random(seed)
    desk = new_desk()
    counted = Counter({"steps": 0, "steps refused": 0, "steps with two open loans": 0, "impossible pairs": 0,
                       "disputes without a disputed loan": 0})
    try:
        for _ in range(200):
            desk.clock.advance(dice.choice([0, 0, 0, 10, 30, 60, 600]) * MINUTE)
            counted["steps"] += 1
            try:
                dice.choice(list(ALL_COMMANDS.values()))(desk)
            except Refused:
                counted["steps refused"] += 1
            open_loans = [loan for loan in desk.loans if loan.is_open()]
            counted["steps with two open loans"] += len(open_loans) > 1
            assert len(open_loans) <= 1                                             # BR-05
            pair_is_possible = (open_loans[0].state if open_loans else None) in POSSIBLE[desk.item.state]
            counted["impossible pairs"] += not pair_is_possible
            assert pair_is_possible
            assert len({loan.reservation_id for loan in desk.loans}) == len(desk.loans)     # BR-07
            times = [entry.at for entry in desk.activity]
            assert times == sorted(times)
            if desk.has_open_damage and desk.item.state is ItemState.IN_SERVICE:
                assert open_loans                       # damage always meets an inspection before lending
            disputes = [issue for issue in desk.issues if issue.type == "dispute" and issue.is_open()]
            loan_is_disputed = desk.open_loan is not None and desk.open_loan.state is LoanState.DISPUTED
            counted["disputes without a disputed loan"] += len(disputes) > loan_is_disputed
            assert len(disputes) == loan_is_disputed
            assert all(r.wrong_code_tries < 5 and r.borrower_id != OWNER for r in desk.reservations)
    finally:                                    # also when a rule was broken
        for name, number in counted.items():
            record_property(name, number)
