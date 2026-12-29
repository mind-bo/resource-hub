"""Many threads on the same items. Every PRD exception row marked 3 is here."""
import random
import sys
import threading
import time
from collections import Counter
from contextlib import nullcontext
from datetime import timedelta
from itertools import pairwise

import pytest

from catalog import Catalog
from clock import TestClock
from console import DeskConsole
from helpers import BORROWER, DETROIT, DRILL, FRIDAY_10AM, OTHER, OWNER, at
from main import counted_codes
from members import Members
from models import Refused, ReservationState
from race import race, slow_code

R = ReservationState
MINUTE = timedelta(minutes=1)


@pytest.fixture
def eager():
    """Let Python change threads as often as it can, so that rare moments happen in a test."""
    usual = sys.getswitchinterval()
    sys.setswitchinterval(0.000001)
    yield
    sys.setswitchinterval(usual)


def new_catalog(items=1, start=FRIDAY_10AM, new_lock=threading.Lock, new_code=None):
    catalog = Catalog(TestClock(start), new_code or counted_codes(4821), new_lock=new_lock)
    for _ in range(items):
        with catalog.desk(catalog.list_item(OWNER, **DRILL)) as desk:
            desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=365))
    return catalog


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
        thread.join(timeout=60)
        assert not thread.is_alive(), "two threads wait for each other"
    for result in results:
        if isinstance(result, Exception) and not isinstance(result, Refused):
            raise result
    return results


# --- two people confirm the same slot at once ------------------------------------------

def test_100_people_race_for_one_slot_1000_times(eager, record_property):
    winners = race(people=100, rounds=1000, new_lock=threading.Lock)
    record_property("rounds", len(winners))
    record_property("most winners in a round", max(winners))
    record_property("fewest winners in a round", min(winners))
    assert winners == [1] * 1000


def test_the_same_race_without_the_lock_is_lost(record_property):
    """The test above can catch a double booking: take the lock out and there is one."""
    def slower_code():
        time.sleep(0.01)                            # so that a second person comes in time on a busy computer too
        return "4821"

    winners = race(people=100, rounds=20, new_lock=nullcontext, new_code=slower_code)
    record_property("rounds", len(winners))
    record_property("rounds with two or more winners", sum(n > 1 for n in winners))
    assert min(winners) > 1


def test_the_lock_covers_the_whole_gap():
    assert race(people=100, rounds=20, new_lock=threading.Lock, new_code=slow_code) == [1] * 20


def approvals(new_lock):
    """100 people have asked for one slot, and all 100 requests are approved at once."""
    catalog = new_catalog(new_lock=new_lock)
    with catalog.desk("EQ-1001") as desk:
        for n in range(100):
            desk.request_later(f"M-{200 + n}", at(9, 14), at(9, 17))
    at_once(*[on_drill(catalog, lambda d, n=n: d.approve(OWNER, f"R-{n + 1}")) for n in range(100)])
    return [r.state for r in desk.reservations]


def test_100_competing_requests_are_approved_at_once(eager, record_property):
    counted = Counter()
    try:
        for _ in range(50):
            states = approvals(threading.Lock)
            counted.update(states)
            counted["rounds"] += 1
            assert (states.count(R.CONFIRMED), states.count(R.DECLINED)) == (1, 99)
    finally:                                        # also when a round went wrong
        for name, what in (("rounds", "rounds"), ("confirmed", R.CONFIRMED), ("declined", R.DECLINED)):
            record_property(name, counted[what])


def test_approvals_without_the_lock_can_confirm_two(eager, record_property):
    """About 1 round in 20. The test stops at the first one."""
    lost = next((n for n in range(1, 1001) if approvals(nullcontext).count(R.CONFIRMED) > 1), None)
    record_property("rounds until two were confirmed", lost or "not in 1,000 rounds")
    assert lost


# --- the owner blocks a date while someone is booking it -------------------------------

@pytest.mark.parametrize("book", [
    lambda d: d.approve(OWNER, "R-1"), lambda d: d.borrow_now(OTHER, at(8, 17))], ids=["approve", "borrow"])
def test_a_block_and_a_booking_at_once(eager, book, record_property):
    first = {"booking": 0, "block": 0}
    neither_or_both = 0
    for n in range(300):
        catalog = new_catalog()
        with catalog.desk("EQ-1001") as desk:
            desk.request_later(BORROWER, at(8, 14), at(8, 17))
        both = [on_drill(catalog, book), on_drill(catalog, lambda d: d.add_block(OWNER, at(8, 13), at(8, 16)))]
        at_once(*(both if n % 2 else reversed(both)))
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


def test_a_block_and_a_booking_without_the_lock_both_succeed():
    checked, blocked = threading.Event(), threading.Event()

    def new_code():                                 # the booking has made its checks, and is not in the list yet
        checked.set()
        blocked.wait(5)
        return "4821"

    catalog = new_catalog(new_lock=nullcontext, new_code=new_code)
    block = on_drill(catalog, lambda d: d.add_block(OWNER, at(8, 13), at(8, 16)))
    results = at_once(on_drill(catalog, lambda d: d.borrow_now(OTHER, at(8, 17))),
                      lambda: (checked.wait(5), block(), blocked.set()))
    assert not any(isinstance(result, Refused) for result in results)


# --- pickup is confirmed just as the deadline passes -----------------------------------

def one_minute_before_the_deadline():
    catalog = new_catalog()
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    catalog.clock.advance(at(9, 14, 29) - catalog.clock.now())
    return catalog, desk


def test_a_handover_as_the_deadline_passes(eager, record_property):
    endings = {R.FULFILLED: 0, R.EXPIRED: 0}

    def time_passes(catalog):
        catalog.clock.advance(MINUTE)
        catalog.apply_deadlines()

    loans = Counter()
    try:
        for n in range(500):
            catalog, desk = one_minute_before_the_deadline()
            both = [on_drill(catalog, lambda d: d.hand_over(OWNER, "R-1", "4821", "Good")),
                    lambda: time_passes(catalog)]
            at_once(*(both if n % 2 else reversed(both)))
            [reservation] = desk.reservations
            endings[reservation.state] += 1
            loans[reservation.state] += len(desk.loans)
            assert len(desk.loans) == (1 if reservation.state is R.FULFILLED else 0)    # never both
            assert all(loan.picked_up_at < reservation.pickup_deadline for loan in desk.loans)
    finally:                                        # also when a round went wrong
        for state, number in endings.items():
            record_property(state, f"{number}, with {loans[state]} loans")
    assert min(endings.values()) > 0


def test_time_spent_waiting_for_the_lock_counts(record_property):
    """The owner presses enter at 2:29 and gets the desk at 2:30. That is too late."""
    catalog, desk = one_minute_before_the_deadline()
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
    assert desk.loans == []


# --- what else is shared -----------------------------------------------------------------

def test_items_listed_at_once_get_different_codes(eager):
    catalog = new_catalog(0)
    codes = at_once(*[lambda: catalog.list_item(OWNER, **DRILL)] * 100)
    assert sorted(codes) == [f"EQ-{1001 + n}" for n in range(100)] == list(catalog.desks)


def test_no_hour_and_no_pickup_code_is_lost(eager):
    clock, new_code = TestClock(FRIDAY_10AM), counted_codes(4821)
    codes = at_once(*[lambda: (clock.advance(MINUTE), new_code())[1]] * 100)
    assert clock.now() == FRIDAY_10AM + 100 * MINUTE
    assert len(set(codes)) == 100


def test_looking_waits_for_a_change_and_other_items_do_not():
    catalog = new_catalog(2)
    seen = []

    def look(code):
        with catalog.desk(code) as desk:
            seen.append(desk.item.display_code)

    looks = [threading.Thread(target=look, args=(code,)) for code in ("EQ-1001", "EQ-1002")]
    with catalog.desk("EQ-1001"):
        for thread in looks:
            thread.start()
        looks[1].join(timeout=10)
        assert seen == ["EQ-1002"]
    looks[0].join()
    assert seen == ["EQ-1002", "EQ-1001"]


# --- everything at once --------------------------------------------------------------------

def random_line(dice):
    item, r = f"EQ-{dice.choice([1001, 1002, 1003])}", f"R-{dice.randint(1, 8)}"
    hour = dice.randint(0, 21)
    return dice.choice([
        f"request {item} 2027-01-{dice.randint(8, 12):02} {hour:02}:00 {hour + 2}:00", f"approve {item} {r}",
        f"approve {item} {r}", f"decline {item} {r}", f"withdraw {item} {r}", f"cancel {item} {r}",
        f"borrow {item} {hour + 2}:00", f"borrow {item} {hour + 2}:00", f"borrow {item} {hour + 2}:00",
        f'handover {item} {r} 4821 "Good"', f'handover {item} {r} 4821 "Good"', f'handover {item} {r} 4821 "Good"',
        f"claim {item}", f"acknowledge {item}", f'pass {item} "Clean"', f'fail {item} "Bent"', f"repaired {item}",
        f'damage {item} "It fell"', f"block {item} 2027-01-{dice.randint(8, 12):02} {hour:02}:00 {hour + 1}:00",
        f"status {item}", f"history {item}", "mine", "items", "wait 2m",
        f"as {dice.choice(['Ana', 'Ben', 'Cal', 'operator'])}"])


def twenty_terminals(seed, typed):
    catalog, members = Catalog(TestClock(FRIDAY_10AM), lambda: "4821"), Members()
    ids = [members.add(name, "Ann Arbor, MI").id for name in ("Ana", "Ben", "Cal")]
    for owner in ids:
        with catalog.desk(catalog.list_item(owner, **DRILL)) as desk:
            desk.add_window(owner, FRIDAY_10AM, at(20, 10))

    def terminal(n):
        dice, console = random.Random(f"{seed} {n}"), DeskConsole(catalog, members, DETROIT)
        console.answer(f"as {('Ana', 'Ben', 'Cal')[n % 3]}")
        for _ in range(300):
            answer = console.answer(random_line(dice))
            typed.append(seed)                      # one for each answered command
            assert "\n\n" not in answer             # an empty line ends an answer

    at_once(*[lambda n=n: terminal(n) for n in range(20)])
    return catalog.desks.values()


def test_twenty_terminals_type_at_random(eager, record_property):
    """No thread is stuck, no error escapes, and every rule about one item still holds."""
    lent, typed, broken = 0, [], []
    try:
        desks = [desk for seed in range(10) for desk in twenty_terminals(seed, typed)]
    finally:                                                # also when a thread is stuck
        record_property("commands", len(typed))
    for desk in desks:
        try:
            blocked = sorted((r.start, r.blocked_until) for r in desk.reservations if r.blocks_calendar)
            assert all(a[1] <= b[0] for a, b in pairwise(blocked))                          # BR-04
            assert sum(loan.is_open() for loan in desk.loans) <= 1                          # BR-05
            assert len({loan.reservation_id for loan in desk.loans}) == len(desk.loans)     # BR-07
            assert [r.id for r in desk.reservations] == [f"R-{n + 1}" for n in range(len(desk.reservations))]
            times = [entry.at for entry in desk.activity]
            assert times == sorted(times)                   # the history never jumps back in time
        except AssertionError as problem:
            broken.append(problem)
        lent += len(desk.loans)
    record_property("items", len(desks))
    record_property("items with a broken rule", len(broken))
    record_property("loans", lent)
    if broken:
        raise broken[0]
    assert len(typed) == 10 * 20 * 300                      # no terminal ended early, on a refusal that escaped
    assert lent > 0                                         # handovers really happened
