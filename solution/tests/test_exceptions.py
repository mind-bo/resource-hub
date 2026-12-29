"""One test for every PRD exception row marked 2, with the row as its first line."""
from datetime import timedelta

import pytest

from helpers import BORROWER, OTHER, OWNER, at, new_desk, snapshot
from models import OPERATOR, PRODUCT, ItemState, LoanState, Refused, ReservationState

I, R, L = ItemState, ReservationState, LoanState
MINUTE = timedelta(minutes=1)


def move_to(desk, moment):
    desk.clock.advance(moment - desk.clock.now())
    desk.apply_deadlines()


def refused(desk, match, act):
    """The words of the refusal, which must have changed nothing."""
    before = snapshot(desk)
    with pytest.raises(Refused, match=match) as refusal:
        act()
    assert snapshot(desk) == before
    return str(refusal.value)


def booked():
    """Ben has the drill on Saturday from 2 to 5 PM, and Cal from 5:30 to 6:30 PM."""
    desk = new_desk()
    desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    desk.approve(OWNER, desk.request_later(OTHER, at(9, 17, 30), at(9, 18, 30)).id)
    return desk


def lent():
    desk = booked()
    move_to(desk, at(9, 14, 10))
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    return desk


def ending(desk, n):
    r = desk.reservations[n - 1]
    return r.state, r.end_reason


def test_approving_a_request_whose_slot_has_gone(record_property):
    desk = new_desk()
    request = desk.request_later(BORROWER, at(9, 14), at(9, 17))
    desk.add_block(OWNER, at(9, 16), at(9, 18))
    desk.approve(OWNER, request.id)
    record_property("R-1", ", ".join(ending(desk, 1)))
    assert ending(desk, 1) == (R.DECLINED, "slot taken")


def test_two_people_want_the_same_slot(record_property):
    desk = new_desk()
    desk.request_later(BORROWER, at(9, 14), at(9, 17))
    desk.request_later(OTHER, at(9, 15), at(9, 18))
    desk.approve(OWNER, "R-2")
    record_property("R-1", ", ".join(ending(desk, 1)))
    record_property("R-2, approved", desk.reservations[1].state)
    assert ending(desk, 1) == (R.DECLINED, "slot taken")
    assert desk.reservations[1].state is R.CONFIRMED


def test_the_owner_never_answers_a_request(record_property):
    desk = new_desk()
    desk.request_later(BORROWER, at(9, 14), at(9, 17))
    move_to(desk, at(9, 10))
    record_property("R-1", ", ".join(ending(desk, 1)))
    assert ending(desk, 1) == (R.EXPIRED, "approval timed out")


def test_borrow_now_while_overdue_or_awaiting_inspection(record_property):
    desk = lent()
    move_to(desk, at(9, 19))
    assert desk.open_loan.is_overdue(desk.clock.now())
    answer = refused(desk, "not ready: it is on loan", lambda: desk.borrow_now(OTHER, at(9, 20)))
    record_property("the answer while overdue", answer)
    desk.acknowledge_return(OWNER)
    answer = refused(desk, "not ready: it is Awaiting inspection", lambda: desk.borrow_now(OTHER, at(9, 20)))
    record_property("the answer while awaiting inspection", answer)


def test_the_borrower_never_collects(record_property):
    desk = booked()
    move_to(desk, at(9, 14, 30))
    record_property("R-1", ", ".join(ending(desk, 1)))
    assert ending(desk, 1) == (R.EXPIRED, "pickup missed")
    another = desk.borrow_now(OTHER, at(9, 17))         # the slot is free
    record_property("R-3, by another member", another.state)


def test_the_owner_cancels_and_frees_or_blocks_the_slot(record_property):
    desk = booked()
    answer = refused(desk, "cannot block it", lambda: desk.add_block(OWNER, at(9, 14), at(9, 17)))
    record_property("the answer to a block before", answer)
    desk.cancel(OWNER, "R-1")
    record_property("R-1", ", ".join(ending(desk, 1)))
    assert ending(desk, 1) == (R.CANCELLED, "cancelled by owner")
    entry = desk.activity[-1]
    assert (entry.who, entry.what) == (OWNER, "cancelled") and desk.sees(BORROWER, entry.record)
    another = desk.request_later(OTHER, at(9, 14), at(9, 17))       # free
    record_property("R-3, a new request", another.state)
    block = desk.add_block(OWNER, at(9, 14), at(9, 17))             # or kept by the owner
    record_property("the block after", f"{block.id} added")


def lateness(desk):
    risk = desk.at_risk()
    return (f"overdue {'yes' if desk.open_loan.is_overdue(desk.clock.now()) else 'no'}, "
            + (f"{risk[0].id} at risk: EQ-1001 {risk[1]}" if risk else "nothing at risk"))


def test_an_item_that_comes_back_late(record_property):
    desk = lent()
    move_to(desk, at(9, 17) - MINUTE)
    record_property("one minute before", lateness(desk))
    assert desk.at_risk() is None and not desk.open_loan.is_overdue(desk.clock.now())
    before = snapshot(desk)
    move_to(desk, at(9, 17))
    record_property("at the due time", lateness(desk))
    assert desk.open_loan.is_overdue(desk.clock.now())
    assert desk.at_risk() == (desk.reservations[1], "has not come back on time")
    assert snapshot(desk) == before                     # both are worked out, not stored
    desk.claim_return(BORROWER)
    record_property("after \"it is back\"", lateness(desk))
    assert desk.at_risk() is None


@pytest.mark.parametrize("late", ["on loan", "awaiting inspection", "maintenance", "missing"])
def test_an_item_that_is_still_not_ready_for_the_next_borrower(late, record_property):
    desk = lent()
    if late == "missing":
        desk.report_missing(BORROWER, "I left it on a bus")
    elif late != "on loan":
        desk.acknowledge_return(OWNER)
        if late == "maintenance":
            desk.inspect(OWNER, False, "Bent")
    move_to(desk, at(9, 18) - MINUTE)
    assert desk.reservations[1].state is R.CONFIRMED and desk.at_risk()
    record_property("the answer to a handover", refused(desk, "not ready", lambda: desk.hand_over(OWNER, "R-2", "4822", "Good")))
    move_to(desk, at(9, 18))
    record_property("R-2 at the deadline", ", ".join(ending(desk, 2)))
    assert ending(desk, 2) == (R.CANCELLED, "item not ready")


@pytest.mark.parametrize("who", [OWNER, BORROWER], ids=["by the owner", "by the borrower"])
def test_an_item_damaged_while_on_loan(who, record_property):
    desk = lent()
    waiting = desk.request_later(OTHER, at(9, 20), at(9, 21))
    desk.report_damage(who, "The chuck is bent")
    [issue] = desk.issues
    record_property("after the report", f"item {desk.item.state}, loan {desk.open_loan.state}, {issue.type} issue {issue.outcome or 'open'}")
    record_property("next borrower", lateness(desk).partition(", ")[2])
    assert (issue.type, issue.loan_id, issue.is_open()) == ("damage", "L-1", True)
    assert desk.item.state is I.IN_SERVICE and desk.open_loan.state is L.ACTIVE     # nothing else moved
    assert desk.at_risk() == (desk.reservations[1], "has an open damage report")
    record_property("the answer to a request", refused(desk, "damage report", lambda: desk.request_later(OTHER, at(9, 22), at(9, 23))))
    record_property("the answer to an approval", refused(desk, "damage report", lambda: desk.approve(OWNER, waiting.id)))
    assert waiting.state is R.PENDING
    desk.acknowledge_return(OWNER)
    refused(desk, "damage report", lambda: desk.approve(OWNER, waiting.id))
    desk.inspect(OWNER, False, "Bent")
    record_property("after a failed inspection", f"item {desk.item.state}, damage issue {issue.outcome or 'open'}")
    assert desk.item.state is I.MAINTENANCE and issue.is_open()
    assert ending(desk, 3) == (R.DECLINED, "item unavailable")
    desk.mark_repaired(OWNER)
    desk.inspect(OWNER, True, "New chuck")
    record_property("after the repair", f"item {desk.item.state}, damage issue {issue.outcome}")
    assert (issue.outcome, issue.settled_by) == ("passed inspection", OWNER)
    desk.request_later(OTHER, at(9, 22), at(9, 23))


@pytest.mark.parametrize("report", [
    lambda d: d.send_to_maintenance(OWNER), lambda d: d.report_damage(OWNER, "It smells burnt")],
    ids=["with maintenance", "with damage"])
def test_a_fault_found_while_the_item_is_not_on_loan(report, record_property):
    desk = booked()
    report(desk)
    record_property("item", desk.item.state)
    assert desk.item.state is I.MAINTENANCE
    assert desk.at_risk() == (desk.reservations[0], "is Maintenance")
    answer = refused(desk, "Maintenance and takes no requests", lambda: desk.request_later(OTHER, at(9, 20), at(9, 21)))
    record_property("the answer to a request", answer)
    answer = refused(desk, "not ready: it is Maintenance", lambda: desk.borrow_now(OTHER, at(8, 11)))
    record_property("the answer to borrow now", answer)


@pytest.mark.parametrize("prepare", [
    lambda d: None, lambda d: d.send_to_maintenance(OWNER),
    lambda d: (d.send_to_maintenance(OWNER), d.mark_repaired(OWNER))],
    ids=["from In service", "from Maintenance", "from Awaiting inspection"])
def test_a_lost_item_that_was_not_on_loan(prepare, record_property):
    desk = new_desk()
    prepare(desk)
    record_property("item before", desk.item.state)
    desk.report_missing(OWNER, "It is gone")
    record_property("after the report", desk.item.state)
    assert desk.item.state is I.MISSING
    desk.confirm_loss(OWNER)
    record_property("after the owner confirmed", f"{desk.item.state}, loss issue closed: {desk.issues[0].outcome}")
    assert desk.item.state is I.RETIRED and desk.issues[0].outcome == "the loss was confirmed"


@pytest.mark.parametrize("who", [OWNER, BORROWER], ids=["by the owner", "by the borrower"])
def test_a_lost_item_that_was_on_loan(who, record_property):
    desk = lent()
    desk.report_missing(who, "It was stolen")
    record_property("after the report", f"item {desk.item.state}, loan {desk.open_loan.state}")
    assert desk.item.state is I.MISSING and desk.open_loan.state is L.ACTIVE
    desk.confirm_loss(OWNER)
    record_property("after the owner confirmed", f"item {desk.item.state}, loan {desk.loans[0].state}")
    record_property("R-2", ", ".join(ending(desk, 2)))
    assert (desk.item.state, desk.loans[0].state) == (I.RETIRED, L.LOST)
    assert ending(desk, 2) == (R.CANCELLED, "item unavailable")


@pytest.mark.parametrize("leave", [
    lambda d: d.send_to_maintenance(OWNER), lambda d: d.report_missing(OWNER, "Gone"),
    lambda d: d.retire(OWNER)], ids=["maintenance", "missing", "retire"])
def test_a_request_is_pending_when_the_item_leaves_service(leave, record_property):
    desk = new_desk()
    desk.request_later(BORROWER, at(9, 14), at(9, 17))
    leave(desk)
    record_property("item", desk.item.state)
    record_property("R-1", ", ".join(ending(desk, 1)))
    assert ending(desk, 1) == (R.DECLINED, "item unavailable")


@pytest.mark.parametrize("came_back, item, loan", [(True, I.AWAITING_INSPECTION, L.RETURNED),
                                                   (False, I.RETIRED, L.LOST)],
                         ids=["settled as back", "settled as lost"])
def test_owner_and_borrower_disagree_about_a_return(came_back, item, loan, record_property):
    desk = lent()
    desk.claim_return(BORROWER)
    desk.dispute_return(OWNER, "The porch is empty")
    desk.add_account(BORROWER, "I-1", "I left it on the porch")
    [issue] = desk.issues
    record_property("both accounts", f"owner: {issue.owner_account}, borrower: {issue.borrower_account}")
    record_property("after the dispute", f"item {desk.item.state}, loan {desk.open_loan.state}")
    assert (issue.owner_account, issue.borrower_account) == ("The porch is empty", "I left it on the porch")
    assert (desk.item.state, desk.open_loan.state) == (I.MISSING, L.DISPUTED)
    answer = refused(desk, "takes no requests", lambda: desk.request_later(OTHER, at(9, 20), at(9, 21)))
    record_property("the answer to a request", answer)
    for act in (desk.mark_found, desk.confirm_loss, desk.acknowledge_return):
        answer = refused(desk, "is Disputed", lambda: act(OWNER))       # only an operator ends it
        record_property(f"the answer to {act.__name__}", answer)
    desk.settle(OPERATOR, came_back)
    record_property("after the operator", f"item {desk.item.state}, loan {desk.loans[0].state}")
    assert (desk.item.state, desk.loans[0].state, issue.settled_by) == (item, loan, OPERATOR)


def test_the_owner_never_answers_it_is_back(record_property):
    desk = lent()
    move_to(desk, at(9, 17))
    desk.claim_return(BORROWER)
    move_to(desk, at(11, 17) - MINUTE)
    record_property("one minute before 48 hours", f"loan {desk.open_loan.state}, item {desk.item.state}")
    assert desk.open_loan.state is L.RETURN_CLAIMED
    move_to(desk, at(11, 17))
    record_property("at 48 hours", f"loan {desk.open_loan.state}, item {desk.item.state}")
    record_property("operator sees the loan", "yes" if desk.sees(OPERATOR, "L-1") else "no")
    assert (desk.open_loan.state, desk.item.state) == (L.DISPUTED, I.MISSING)
    assert desk.issues[0].owner_account is None and desk.sees(OPERATOR, "L-1")
    assert PRODUCT in {e.who for e in desk.activity if e.record == "L-1"}


def test_an_item_on_loan_cannot_be_removed(record_property):
    desk = lent()
    record_property("the answer to retire", refused(desk, "on loan, so it cannot be retired", lambda: desk.retire(OWNER)))
    assert not hasattr(desk, "delete")                  # and nothing else removes it
