"""Many threads on the same items. Every PRD exception row marked 3 is here."""
import threading
import time
from collections import Counter
from datetime import timedelta

import pytest
from psycopg.errors import IntegrityError

from clock import DemoClock
from broken import NoTransactions
from helpers import BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, counted_codes, open_database, saved
from main import demo_codes
from models import Refused, ReservationState

R = ReservationState
MINUTE = timedelta(minutes=1)


def slow_code():
    time.sleep(0.001)
    return "4821"


def on_drill(catalog, act):
    """One command on EQ-1001, as a terminal would run it."""
    def run():
        with catalog.desk("EQ-1001") as desk:
            return act(desk)
    return run


def at_once(*acts):
    """Run every act in a thread of its own, all at the same moment. Return results and refusals."""
    gate, results = threading.Barrier(len(acts)), [None] * len(acts)

    def run(n):
        gate.wait()
        try:
            results[n] = acts[n]()
        except Exception as problem:
            results[n] = problem

    threads = [threading.Thread(target=run, args=(n,), daemon=True) for n in range(len(acts))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=180)          # a real hang never ends; a slow computer only needs longer
        assert not thread.is_alive(), "two threads wait for each other"
    for result in results:
        if isinstance(result, Exception) and not isinstance(result, Refused):
            raise result
    return results


# --- two people confirm the same slot at once ------------------------------------------

def test_100_people_race_for_one_slot_1000_times(new_database, record_property):
    """QR-01, now through Postgres: 100,000 transactions. One drill, and a slot of its own for every round."""
    catalog = catalog_on(new_database())
    gate, winners, each = threading.Barrier(101), [], []

    def borrow(who):
        for n in range(1000):
            gate.wait()
            try:
                with catalog.desk(f"EQ-{1001 + n % 100}") as desk:
                    desk.borrow_now(who, desk.clock.now() + 3 * 60 * MINUTE)
                    winners.append(who)
            except Refused:
                pass
            gate.wait()

    for n in range(99):
        with catalog.desk(catalog.list_item(OWNER, **DRILL)) as desk:
            desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=365))
    threads = [threading.Thread(target=borrow, args=(f"M-{200 + n}",), daemon=True) for n in range(100)]
    for thread in threads:
        thread.start()
    try:
        for n in range(1000):
            gate.wait(timeout=60)
            gate.wait(timeout=60)
            each.append(len(winners) - sum(each))
            assert len(winners) == n + 1, "nobody won, or two did"
            if n % 100 == 99:
                catalog.clock.advance(timedelta(hours=4))   # past the pickup deadline: the items are free again
    finally:                                                # also when a round went wrong
        record_property("rounds", len(each))
        record_property("most winners in a round", max(each, default=0))
        record_property("fewest winners in a round", min(each, default=0))
    booked = [r for code in catalog.codes() for r in saved(catalog, code).reservations]
    record_property("reservations in the database", len(booked))
    assert len(booked) == 1000


def approvals(database):
    """100 people have asked for one slot, and all 100 are approved at once. What was said, and what is saved?"""
    catalog = catalog_on(database, new_code=slow_code)
    said = []
    with catalog.desk("EQ-1001") as desk:
        for n in range(100):
            desk.request_later(f"M-{200 + n}", at(9, 14), at(9, 17))


    def approve(n):
        try:
            with catalog.desk("EQ-1001") as desk:
                state = desk.approve(OWNER, f"R-{n + 1}").state
            said.append(state)
        except Refused:                         # declined by the winner before it was their turn
            said.append(R.DECLINED)
        except IntegrityError:                  # only without transactions: a CHECK caught a half change
            said.append("broken")

    at_once(*[lambda n=n: approve(n) for n in range(100)])
    return said, [r.state for r in saved(catalog).reservations]


def test_100_competing_requests_are_approved_at_once(new_database, eager, record_property):
    counted = Counter()
    try:
        for _ in range(10):
            both = approvals(new_database())
            counted["rounds"] += 1
            for where, states in zip(("said", "saved"), both):
                counted.update((where, state) for state in states)
            for states in both:
                assert (states.count(R.CONFIRMED), states.count(R.DECLINED)) == (1, 99)
    finally:                                        # also when a round went wrong
        record_property("rounds", counted["rounds"])
        for name, state in (("confirmed", R.CONFIRMED), ("declined", R.DECLINED)):
            record_property(name, f"{counted['said', state]} said, {counted['saved', state]} saved")


def test_without_transactions_the_same_test_goes_wrong(new_url, record_property):
    """Approvals work on old copies of the drill. The schema notices some of it, as a program error."""
    said, _ = approvals(open_database(new_url(), NoTransactions))
    record_property("confirmed", said.count(R.CONFIRMED))
    record_property("half a change, refused by the database", said.count("broken"))
    assert said.count(R.CONFIRMED) > 1 or "broken" in said


# --- the owner blocks a date while someone is booking it -------------------------------

@pytest.mark.parametrize("book", [
    lambda d: d.approve(OWNER, "R-1"), lambda d: d.borrow_now(OTHER, at(8, 17))], ids=["approve", "borrow"])
def test_a_block_and_a_booking_at_once(new_database, eager, book, record_property):
    first = {"booking": 0, "block": 0}
    neither_or_both = 0
    for n in range(100):
        catalog = catalog_on(new_database())
        with catalog.desk("EQ-1001") as desk:
            desk.request_later(BORROWER, at(8, 14), at(8, 17))
        both = [on_drill(catalog, book), on_drill(catalog, lambda d: d.add_block(OWNER, at(8, 13), at(8, 16)))]
        at_once(*(both if n % 2 else reversed(both)))
        desk = saved(catalog)
        booked = sum(r.state is R.CONFIRMED for r in desk.reservations)
        blocked = sum(p.kind == "owner block" for p in desk.availability)
        if booked + blocked == 1:
            first["booking" if booked else "block"] += 1
        else:
            neither_or_both += 1
    record_property("the block won", first["block"])
    record_property("the booking won", first["booking"])
    record_property("neither or both", neither_or_both)
    assert neither_or_both == 0
    assert min(first.values()) > 0                  # both orders really happened


def test_a_block_and_a_booking_without_transactions_are_both_saved(new_url):
    """The owner's block arrives after the check of the booking, and before its change."""
    catalog = catalog_on(open_database(new_url(), NoTransactions))

    def new_code():
        at_once(on_drill(catalog, lambda d: d.add_block(OWNER, at(8, 13), at(8, 16))))
        return "4821"

    catalog.new_code = new_code
    with pytest.raises(IntegrityError):         # two activity entries with one number, noticed too late
        on_drill(catalog, lambda d: d.borrow_now(OTHER, at(8, 17)))()
    desk = saved(catalog)
    assert desk.reservations[0].state is R.CONFIRMED and desk.availability[0].kind == "owner block"


# --- pickup is confirmed just as the deadline passes -----------------------------------

def one_minute_before_the_deadline(database):
    catalog = catalog_on(database, new_code=counted_codes(4821))
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    catalog.clock.advance(at(9, 14, 29) - catalog.clock.now())
    return catalog


def test_a_handover_as_the_deadline_passes(new_database, eager, record_property):
    endings = {R.FULFILLED: 0, R.EXPIRED: 0}

    def time_passes(catalog, n):
        time.sleep(n % 10 / 1000)               # so that either can be first, also on a fast machine
        catalog.clock.advance(MINUTE)
        catalog.apply_deadlines()

    loans = Counter()
    try:
        for n in range(100):
            catalog = one_minute_before_the_deadline(new_database())
            both = [on_drill(catalog, lambda d: d.hand_over(OWNER, "R-1", "4821", "Good")),
                    lambda: time_passes(catalog, n)]
            at_once(*(both if n % 2 else reversed(both)))
            desk = saved(catalog)
            [reservation] = desk.reservations
            endings[reservation.state] += 1
            loans[reservation.state] += len(desk.loans)
            assert len(desk.loans) == (1 if reservation.state is R.FULFILLED else 0)    # never both
            assert all(loan.picked_up_at < reservation.pickup_deadline for loan in desk.loans)
    finally:                                        # also when a round went wrong
        for state, number in endings.items():
            record_property(state, f"{number}, with {loans[state]} loans")
    assert min(endings.values()) > 0


def test_time_spent_waiting_for_the_desk_counts(new_database, record_property):
    """The owner presses enter at 2:29 and gets the desk at 2:30. That is too late."""
    catalog = one_minute_before_the_deadline(new_database())
    answer = []

    def hand_over():
        try:
            answer.append(on_drill(catalog, lambda d: d.hand_over(OWNER, "R-1", "4821", "Good"))())
        except Refused as refusal:
            answer.append(str(refusal))

    owner = threading.Thread(target=hand_over)
    with catalog.desk("EQ-1001"):                   # someone else is at the desk
        owner.start()
        time.sleep(0.05)                            # the owner is now waiting for it
        catalog.clock.advance(MINUTE)
    owner.join()
    record_property("the answer", ", ".join(map(str, answer)))
    assert answer == ["R-1 is Expired (pickup missed), so it cannot be handed over."]
    assert saved(catalog).loans == []


# --- what else is shared -----------------------------------------------------------------

def test_items_listed_at_once_get_different_codes(new_database, eager):
    catalog = catalog_on(new_database(), 0)
    codes = at_once(*[lambda: catalog.list_item(OWNER, **DRILL)] * 100)
    assert sorted(codes) == [f"EQ-{1001 + n}" for n in range(100)] == catalog.codes()


def test_no_hour_and_no_pickup_code_is_lost(new_database, eager):
    database = new_database().people
    clock, new_code = DemoClock(database, FRIDAY_10AM), demo_codes(database)
    codes = at_once(*[lambda: (clock.advance(MINUTE), new_code())[1]] * 100)
    assert clock.now() == FRIDAY_10AM + 100 * MINUTE
    assert len(set(codes)) == 100


def test_looking_waits_for_nobody(new_database):
    """While one thread changes the drill, another reads it as it was before."""
    catalog = catalog_on(new_database())
    seen = []

    def look():
        with catalog.look("EQ-1001") as desk:
            seen.append(desk.item.paused)

    with catalog.desk("EQ-1001") as desk:
        desk.set_paused(OWNER, True)
        reader = threading.Thread(target=look)
        reader.start()
        reader.join(timeout=10)
        assert seen == [False]
    look()
    assert seen == [False, True]
