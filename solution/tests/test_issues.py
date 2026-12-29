"""Pickup codes, condition checks, issues, and the switches of a listing."""
from datetime import timedelta

import pytest

from helpers import BORROWER, OTHER, OWNER, at, bare_desk, new_desk, snapshot, soon
from models import MOST_WRONG_CODES, OPERATOR, ItemState, Refused, ReservationState, WrongCode
from test_exceptions import booked, lent, move_to, refused

R = ReservationState


# --- wrong pickup codes ------------------------------------------------------------

def try_wrong(desk, times):
    for _ in range(times):
        with pytest.raises(WrongCode):
            desk.hand_over(OWNER, "R-1", "0000", "Good")


def test_a_wrong_code_changes_one_number_and_nothing_else():
    desk = booked()
    move_to(desk, at(9, 14, 10))
    r = desk.reservations[0]
    try_wrong(desk, 4)
    assert (r.wrong_code_tries, r.pickup_code, r.state) == (4, "4821", R.CONFIRMED)
    assert not desk.loans and not desk.checks
    desk.hand_over(OWNER, "R-1", "4821", "Good")        # the fifth try is right


def test_the_fifth_wrong_code_replaces_the_code(record_property):
    desk = booked()
    move_to(desk, at(9, 14, 10))
    r = desk.reservations[0]
    record_property("code before", r.pickup_code)
    try_wrong(desk, MOST_WRONG_CODES)
    record_property("tries counted after the fifth", r.wrong_code_tries)
    record_property("code after", r.pickup_code)
    assert (r.wrong_code_tries, r.pickup_code) == (0, "4823")
    with pytest.raises(WrongCode) as refusal:
        desk.hand_over(OWNER, "R-1", "4821", "Good")    # the old code is dead
    record_property("the old code", refusal.value)
    assert r.wrong_code_tries == 1
    desk.hand_over(OWNER, "R-1", "4823", "Good")
    record_property("the new code", f"R-1 is {r.state}")
    assert not any("4821" in e.what or "4823" in e.what for e in desk.activity)


def test_only_a_real_try_is_counted():
    desk = booked()
    refused(desk, "has not started", lambda: desk.hand_over(OWNER, "R-1", "0000", "Good"))
    move_to(desk, at(9, 14, 10))
    refused(desk, "Only the owner", lambda: desk.hand_over(OTHER, "R-1", "0000", "Good"))
    refused(desk, "not listed with", lambda: desk.hand_over(OWNER, "R-1", "0000", "Good", ["case"]))


# --- condition checks ---------------------------------------------------------------

def test_the_checks_of_a_loan_and_of_a_repair():
    desk = lent()
    desk.acknowledge_return(OWNER)
    desk.inspect(OWNER, False, "Bent", without=["charger"])
    desk.mark_repaired(OWNER)
    desk.inspect(OWNER, True, "New chuck")
    assert [(c.id, c.moment, c.loan_id, c.accessories, c.passed) for c in desk.checks] == [
        ("C-1", "at pickup", "L-1", ["two batteries", "charger"], None),
        ("C-2", "at return", "L-1", ["two batteries"], False),
        ("C-3", "after a repair or recovery", None, ["two batteries", "charger"], True)]


def test_a_lost_and_found_item_is_still_checked_for_its_loan():
    desk = lent()
    desk.report_missing(BORROWER, "I cannot find it")
    desk.mark_found(OWNER)
    desk.inspect(OWNER, True, "Fine")
    assert (desk.checks[-1].moment, desk.checks[-1].loan_id) == ("at return", "L-1")


# --- issues ----------------------------------------------------------------------------

def test_each_account_is_given_once():
    desk = lent()
    desk.report_damage(BORROWER, "It fell")
    refused(desk, "already has your account", lambda: desk.add_account(BORROWER, "I-1", "It did not"))
    desk.add_account(OWNER, "I-1", "It was fine at pickup")
    refused(desk, "already has your account", lambda: desk.add_account(OWNER, "I-1", "x"))
    for who in (OTHER, OPERATOR):
        refused(desk, "You have no issue I-1", lambda: desk.add_account(who, "I-1", "x"))
    refused(desk, "You have no issue I-9", lambda: desk.add_account(BORROWER, "I-9", "x"))


def test_a_damage_report_closes_when_the_item_is_retired():
    desk = new_desk()
    desk.report_damage(OWNER, "It smells burnt")
    desk.retire(OWNER)
    assert desk.issues[0].outcome == "the item was retired"
    refused(desk, "is settled", lambda: desk.add_account(OWNER, "I-1", "x"))
    refused(desk, "is Retired", lambda: desk.report_damage(OWNER, "x"))


def test_a_loss_closes_when_the_item_is_found_and_the_damage_stays_open():
    desk = lent()
    desk.report_damage(BORROWER, "It fell")
    desk.report_missing(BORROWER, "And now it is gone")
    desk.mark_found(OWNER)
    assert [i.outcome for i in desk.issues] == [None, "found"]


def test_settling_a_dispute_closes_the_loss_too():
    for came_back, loss in ((True, "found"), (False, "the loss was confirmed")):
        desk = lent()
        desk.report_missing(OWNER, "It is gone")
        desk.claim_return(BORROWER)
        desk.dispute_return(OWNER, "It is not here")
        desk.settle(OPERATOR, came_back)
        assert [i.outcome for i in desk.issues] == [loss, "it came back" if came_back else "it did not come back"]


def test_damage_found_while_awaiting_inspection_waits_for_the_inspection():
    desk = lent()
    desk.acknowledge_return(OWNER)
    desk.report_damage(OWNER, "The chuck is bent")
    assert desk.item.state is ItemState.AWAITING_INSPECTION
    refused(desk, "damage report", lambda: desk.request_later(OTHER, at(9, 20), at(9, 21)))


def test_damage_found_after_the_return_belongs_to_the_loan_that_just_ended(record_property):
    desk = lent()
    desk.acknowledge_return(OWNER)
    issue = desk.report_damage(OWNER, "The chuck is bent")
    assert issue.loan_id == "L-1"
    assert desk.sees(BORROWER, issue.id) and not desk.sees(OTHER, issue.id) and not desk.sees(OPERATOR, issue.id)
    for stranger in (OTHER, OPERATOR):                              # nobody settles it but the inspection
        refused(desk, "You have no issue", lambda: desk.add_account(stranger, issue.id, "I decide"))
    desk.add_account(BORROWER, issue.id, "It was bent before")
    refused(desk, "already has your account", lambda: desk.add_account(BORROWER, issue.id, "And rusty"))
    desk.inspect(OWNER, passed=True, notes="It turns")
    assert (issue.outcome, issue.settled_by) == ("passed inspection", OWNER)
    later = desk.report_damage(OWNER, "It fell from my table")
    assert later.loan_id is None                                    # that loan was inspected
    record_property("the first report belongs to", issue.loan_id)
    record_property("the borrower's account", issue.borrower_account)
    record_property("how it closed", issue.outcome)
    record_property("the second report belongs to", str(later.loan_id))


# --- borrow now, pause, edit, retire ------------------------------------------------------

def test_the_switches_leave_existing_reservations_alone():
    desk = new_desk()
    desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    waiting = desk.request_later(OTHER, at(9, 18), at(9, 19))
    before = repr(desk.reservations)
    desk.set_borrow_now(OWNER, False)
    desk.set_paused(OWNER, True)
    desk.edit(OWNER, name="Drill", pickup_address="1 New Street")
    assert repr(desk.reservations) == before
    refused(desk, "paused", lambda: desk.request_later(OTHER, at(9, 20), at(9, 21)))
    refused(desk, "paused", lambda: desk.borrow_now(OTHER, at(8, 11)))
    assert desk.approve(OWNER, waiting.id).state is R.CONFIRMED     # asked before the pause
    move_to(desk, at(9, 14))
    desk.hand_over(OWNER, "R-1", "4821", "Good")


def test_borrow_now_off_stops_only_borrow_now():
    desk = new_desk()
    desk.set_borrow_now(OWNER, False)
    refused(desk, "Borrow now is off", lambda: desk.borrow_now(OTHER, at(8, 11)))
    desk.request_later(OTHER, at(8, 11), at(8, 12))
    desk.set_borrow_now(OWNER, True)
    desk.borrow_now(BORROWER, at(8, 11))


def test_a_switch_that_is_already_set_changes_nothing():
    desk = new_desk()
    before = snapshot(desk)
    desk.set_paused(OWNER, False)
    desk.set_borrow_now(OWNER, True)
    assert snapshot(desk) == before


def test_the_time_zone_cannot_be_edited():
    desk = bare_desk()
    refused(desk, "keeps its time zone", lambda: desk.edit(OWNER, name="x", time_zone=None))


# --- at risk ----------------------------------------------------------------------------------

def test_only_the_next_reservation_is_at_risk():
    desk = booked()
    assert desk.at_risk() is None
    desk.send_to_maintenance(OWNER)
    assert desk.at_risk()[0].id == "R-1"
    desk.mark_repaired(OWNER)
    assert desk.at_risk() is None                       # an inspection is due, and there is time
    move_to(desk, at(9, 14))
    assert desk.at_risk()[1] == "is not ready yet"
    desk.inspect(OWNER, True, "Good")
    assert desk.at_risk() is None


# --- FR-03 -----------------------------------------------------------------------------------------

def test_one_person_lends_one_item_and_borrows_another():
    ana, bens_tent = new_desk(), new_desk()
    bens_tent.item.owner_id = BORROWER
    ana.borrow_now(BORROWER, soon(ana, 2))
    bens_tent.borrow_now(OWNER, soon(bens_tent, 2))
    refused(bens_tent, "is yours", lambda: bens_tent.borrow_now(BORROWER, soon(bens_tent, 2)))
