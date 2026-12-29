"""Who may do each step: every command, tried by the owner, the borrower, another member and the operator."""
from datetime import timedelta
from itertools import product

import pytest

from helpers import BORROWER, OTHER, OWNER, new_desk, snapshot, soon
from models import OPERATOR, Refused

PEOPLE = {"owner": OWNER, "borrower": BORROWER, "other member": OTHER, "operator": OPERATOR}


# How to bring a desk to a point where the step would be allowed.
def fresh(d): pass
def requested(d): d.request_later(BORROWER, soon(d, 1), soon(d, 4))
def confirmed(d): d.borrow_now(BORROWER, soon(d, 3))
def paused(d): d.set_paused(OWNER, True)
def on_loan(d): confirmed(d); d.hand_over(OWNER, "R-1", "4821", "Good")
def claimed(d): on_loan(d); d.claim_return(BORROWER)
def disputed(d): claimed(d); d.dispute_return(OWNER, "It is not here")
def returned(d): on_loan(d); d.acknowledge_return(OWNER)
def broken(d): d.send_to_maintenance(OWNER)
def missing(d): d.report_missing(OWNER, "It is gone")
def unanswered(d): claimed(d); d.clock.advance(timedelta(hours=48)); d.apply_deadlines()


# command: (where it is allowed, the call, who may give it)
STEPS = {
    "edit": (fresh, lambda d, who: d.edit(who, condition_notes="Worn"), "owner"),
    "pause": (fresh, lambda d, who: d.set_paused(who, True), "owner"),
    "resume": (paused, lambda d, who: d.set_paused(who, False), "owner"),
    "borrow-now": (fresh, lambda d, who: d.set_borrow_now(who, False), "owner"),
    "window": (fresh, lambda d, who: d.add_window(who, soon(d, 1), soon(d, 2)), "owner"),
    "block": (fresh, lambda d, who: d.add_block(who, soon(d, 1), soon(d, 2)), "owner"),
    "remove": (fresh, lambda d, who: d.remove_period(who, "W-1"), "owner"),
    "request": (fresh, lambda d, who: d.request_later(who, soon(d, 1), soon(d, 2)), "borrower, other member"),
    "borrow": (fresh, lambda d, who: d.borrow_now(who, soon(d, 1)), "borrower, other member"),
    "approve": (requested, lambda d, who: d.approve(who, "R-1"), "owner"),
    "decline": (requested, lambda d, who: d.decline(who, "R-1"), "owner"),
    "withdraw": (requested, lambda d, who: d.withdraw(who, "R-1"), "borrower"),
    "cancel": (confirmed, lambda d, who: d.cancel(who, "R-1"), "owner, borrower"),
    "handover": (confirmed, lambda d, who: d.hand_over(who, "R-1", "4821", "Good"), "owner"),
    "claim": (on_loan, lambda d, who: d.claim_return(who), "borrower"),
    "acknowledge": (claimed, lambda d, who: d.acknowledge_return(who), "owner"),
    "dispute": (claimed, lambda d, who: d.dispute_return(who, "It is not here"), "owner"),
    "settle": (disputed, lambda d, who: d.settle(who, came_back=True), "operator"),
    "pass": (returned, lambda d, who: d.inspect(who, True, "Good"), "owner"),
    "fail": (returned, lambda d, who: d.inspect(who, False, "Bent"), "owner"),
    "maintenance": (fresh, lambda d, who: d.send_to_maintenance(who), "owner"),
    "repaired": (broken, lambda d, who: d.mark_repaired(who), "owner"),
    "found": (missing, lambda d, who: d.mark_found(who), "owner"),
    "confirm-loss": (missing, lambda d, who: d.confirm_loss(who), "owner"),
    "retire": (fresh, lambda d, who: d.retire(who), "owner"),
    "damage, not on loan": (returned, lambda d, who: d.report_damage(who, "Bent"), "owner"),
    "damage, on loan": (on_loan, lambda d, who: d.report_damage(who, "Bent"), "owner, borrower"),
    "missing, not on loan": (returned, lambda d, who: d.report_missing(who, "Gone"), "owner"),
    "missing, on loan": (on_loan, lambda d, who: d.report_missing(who, "Gone"), "owner, borrower"),
    "account": (unanswered, lambda d, who: d.add_account(who, "I-1", "It is here"), "owner, borrower"),
}


@pytest.mark.parametrize("step, person", list(product(STEPS, PEOPLE)))
def test_who_may_do_each_step(step, person, record_property):
    prepare, act, allowed = STEPS[step]
    desk = new_desk()
    prepare(desk)
    before = snapshot(desk)
    if person in allowed.split(", "):
        act(desk, PEOPLE[person])
        record_property("allowed", 1)
        assert snapshot(desk) != before
        assert desk.activity[-1].at == desk.clock.now()
        assert PEOPLE[person] in {entry.who for entry in desk.activity[before.count("ActivityEntry("):]}
    else:
        with pytest.raises(Refused, match="Only|yours|You have no"):
            act(desk, PEOPLE[person])
            record_property("allowed", 1)       # reached only if the step was not refused
        record_property("refused", 1)
        record_property("refusals that changed something", int(snapshot(desk) != before))
        assert snapshot(desk) == before


def test_every_public_step_of_the_desk_is_in_the_table():
    """A new command cannot be forgotten: every method that takes an actor must be tried above."""
    import inspect as look
    from desk import LendingDesk
    takes_actor = {name for name, f in vars(LendingDesk).items()
                   if look.isfunction(f) and "actor" in look.signature(f).parameters
                   and not name.startswith("_") and name not in ("sees", "once")}
    used = {name for _, act, _ in STEPS.values() for name in act.__code__.co_names}
    assert takes_actor <= used and len(takes_actor) == 26


def test_permission_comes_before_every_other_check():
    """A stranger learns nothing about the record: the answer is the same whatever its state."""
    answers = set()
    for prepare in (fresh, requested, confirmed, on_loan, returned):
        desk = new_desk()
        prepare(desk)
        with pytest.raises(Refused) as refusal:
            desk.withdraw(OTHER, "R-1")
        answers.add(str(refusal.value))
    assert answers == {"You have no reservation R-1 on EQ-1001."}


def test_nobody_borrows_their_own_item():                                       # BR-03
    desk = new_desk()
    for act in (lambda: desk.request_later(OWNER, soon(desk, 1), soon(desk, 2)),
                lambda: desk.borrow_now(OWNER, soon(desk, 1))):
        with pytest.raises(Refused, match="EQ-1001 is yours, so you cannot borrow it."):
            act()


def test_a_past_borrower_is_another_member():
    desk = new_desk()
    returned(desk)
    with pytest.raises(Refused, match="Only the owner"):
        desk.report_damage(BORROWER, "It fell")
