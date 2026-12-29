"""Windows, owner blocks, the buffer and the overlap check, on one item."""
import random
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from helpers import BORROWER, ALL_COMMANDS, DETROIT, OWNER, at, bare_desk, snapshot
from models import EndReason, ItemState, PeriodKind, Refused, ReservationState, overlaps

R = ReservationState
MINUTE = timedelta(minutes=1)


def move_to(desk, moment):
    desk.clock.advance(moment - desk.clock.now())


def open_saturday():
    desk = bare_desk()
    desk.add_window(OWNER, at(9, 9), at(9, 18, 30))
    return desk


def booked():
    """The drill, open 9 AM to 6:30 PM, with one Confirmed reservation from 2 to 5 PM."""
    desk = open_saturday()
    desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    return desk


def can_book(desk, start, end):
    try:
        desk.request_later(BORROWER, start, end)      # Pending, so it holds nothing
        return True
    except Refused:
        return False


def refused(desk, match, act):
    """The words of the refusal, which must have changed nothing."""
    before = snapshot(desk)
    with pytest.raises(Refused, match=match) as refusal:
        act()
    assert snapshot(desk) == before
    return str(refusal.value)


# --- the PRD's worked example --------------------------------------------------

@pytest.mark.parametrize("start, end, fits", [
    (at(9, 9), at(9, 12), True),
    (at(9, 9), at(9, 13), True),
    (at(9, 9), at(9, 13, 30), True),            # the buffer ends at 2 PM exactly
    (at(9, 9), at(9, 13, 31), False),           # one minute over
    (at(9, 9), at(9, 15), False),
    (at(9, 15), at(9, 16), False),
    (at(9, 17, 30), at(9, 18, 30), True),       # the buffer runs past the end of the window
], ids=["9:00 to 12:00", "9:00 to 13:00", "9:00 to 13:30", "9:00 to 13:31", "9:00 to 15:00", "15:00 to 16:00", "17:30 to 18:30"])
def test_worked_example(start, end, fits, record_property):
    desk = booked()
    if fits:
        request = desk.request_later(BORROWER, start, end)
        answer = desk.approve(OWNER, request.id).state
        record_property("answer", answer)
        assert answer is R.CONFIRMED
    else:
        record_property("answer", refused(desk, "slot is taken", lambda: desk.request_later(BORROWER, start, end)))


# --- windows and owner blocks --------------------------------------------------

@pytest.mark.parametrize("start, end, fits", [
    (at(9, 9), at(9, 18, 30), True), (at(9, 8, 59), at(9, 10), False),
    (at(9, 17), at(9, 18, 31), False), (at(9, 18, 30), at(9, 19, 30), False)])
def test_a_period_fits_in_a_window(start, end, fits):
    assert can_book(open_saturday(), start, end) == fits


def test_two_windows_that_touch_are_still_two_windows():
    desk = bare_desk()
    desk.add_window(OWNER, at(9, 9), at(9, 12))
    desk.add_window(OWNER, at(9, 12), at(9, 18))
    refused(desk, "no window", lambda: desk.request_later(BORROWER, at(9, 11), at(9, 13)))


def test_an_item_without_a_window_cannot_be_borrowed():
    desk = bare_desk()
    refused(desk, "no window", lambda: desk.borrow_now(BORROWER, at(8, 11)))


@pytest.mark.parametrize("start, end, fits", [
    (at(9, 11), at(9, 12), True),               # only the buffer runs into the block
    (at(9, 11), at(9, 12, 1), False), (at(9, 12), at(9, 13), False),
    (at(9, 12, 59), at(9, 14), False), (at(9, 13), at(9, 14), True)])
def test_a_period_stays_out_of_an_owner_block(start, end, fits):
    desk = open_saturday()
    desk.add_block(OWNER, at(9, 12), at(9, 13))
    assert can_book(desk, start, end) == fits


def test_weekly_repeat_keeps_the_local_time_when_the_clocks_change(record_property):
    desk = bare_desk()
    windows = desk.add_window(OWNER, at(9, 9).astimezone(UTC), at(9, 18).astimezone(UTC), weeks=11)
    for name, zone in (("local hours", DETROIT), ("UTC hours", UTC)):
        hours = {f"{w.start.astimezone(zone):%H:%M} to {w.end.astimezone(zone):%H:%M}" for w in windows}
        record_property(name, " and ".join(sorted(hours)))
    assert [w.id for w in windows] == [f"W-{n}" for n in range(1, 12)]
    for w in windows:
        assert w.start.astimezone(DETROIT).hour == 9 and w.end.astimezone(DETROIT).hour == 18
    assert [w.start.hour for w in windows[-2:]] == [14, 13]     # stored in UTC: March 13 and 20


def test_a_repeat_that_lands_on_a_skipped_time_adds_nothing():
    desk = bare_desk(datetime(2027, 3, 1, 10, tzinfo=DETROIT))
    start = datetime(2027, 3, 7, 2, 30, tzinfo=DETROIT)
    refused(desk, "does not exist", lambda: desk.add_window(OWNER, start, start + timedelta(hours=5), weeks=2))


@pytest.mark.parametrize("weeks", [0, 53])
def test_a_repeat_has_a_limit(weeks):
    desk = bare_desk()
    refused(desk, "at most", lambda: desk.add_window(OWNER, at(9, 9), at(9, 18), weeks=weeks))


def test_bad_periods():
    desk = bare_desk()
    refused(desk, "after the start", lambda: desk.add_window(OWNER, at(9, 9), at(9, 9)))
    refused(desk, "already over", lambda: desk.add_block(OWNER, at(7, 9), at(8, 10)))
    refused(desk, "no window or block", lambda: desk.remove_period(OWNER, "W-1"))


# --- BR-15 ---------------------------------------------------------------------

@pytest.mark.parametrize("start, end, allowed", [
    (at(9, 13), at(9, 14), True), (at(9, 13), at(9, 14, 1), False),
    (at(9, 16, 59), at(9, 18), False), (at(9, 17), at(9, 18), True)],
    ids=["13:00 to 14:00", "13:00 to 14:01", "16:59 to 18:00", "17:00 to 18:00"])
def test_a_block_cannot_override_a_confirmed_reservation(start, end, allowed, record_property):
    desk = booked()
    if allowed:
        record_property("answer", f"{desk.add_block(OWNER, start, end).id} added")
    else:
        record_property("answer", refused(desk, "R-1 is Confirmed", lambda: desk.add_block(OWNER, start, end)))
        desk.cancel(OWNER, "R-1")
        record_property("answer after the cancellation", f"{desk.add_block(OWNER, start, end).id} added")


def test_a_needed_window_stays_until_the_reservation_is_gone():
    desk = booked()
    refused(desk, "needs W-1", lambda: desk.remove_period(OWNER, "W-1"))
    desk.cancel(OWNER, "R-1")
    desk.remove_period(OWNER, "W-1")
    assert desk.availability == []


def test_a_window_can_be_replaced_while_a_reservation_needs_it():
    desk = booked()
    desk.add_window(OWNER, at(9, 14), at(9, 17))
    desk.remove_period(OWNER, "W-1")
    assert [p.id for p in desk.availability] == ["W-2"]


def test_the_item_on_loan_keeps_its_window():
    desk = booked()
    move_to(desk, at(9, 14, 10))
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    refused(desk, "R-1 is Fulfilled", lambda: desk.remove_period(OWNER, "W-1"))
    refused(desk, "R-1 is Fulfilled", lambda: desk.add_block(OWNER, at(9, 16), at(9, 18)))


def test_a_past_window_can_go():
    desk = booked()
    move_to(desk, at(9, 18))
    desk.remove_period(OWNER, "W-1")


# --- the shortest booking --------------------------------------------------------

def test_a_booking_lasts_at_least_one_hour(record_property):
    desk = bare_desk()
    desk.add_window(OWNER, at(8, 9), at(9, 18))
    refused(desk, "at least one hour", lambda: desk.request_later(BORROWER, at(9, 14), at(9, 14, 59)))
    refused(desk, "after the start", lambda: desk.request_later(BORROWER, at(9, 14), at(9, 14)))
    later = desk.request_later(BORROWER, at(9, 14), at(9, 15))
    assert later.state is R.PENDING
    refused(desk, "at least one hour", lambda: desk.borrow_now(BORROWER, at(8, 10, 59)))
    now = desk.borrow_now(BORROWER, at(8, 11))
    assert now.state is R.CONFIRMED
    record_property("59 minutes, for later and for now", "refused")
    record_property("an hour for later", str(later.state))
    record_property("an hour from now", str(now.state))


def test_borrow_now_counts_from_the_minute_that_has_begun():
    desk = bare_desk()
    desk.add_window(OWNER, at(8, 9), at(8, 18))
    desk.clock.advance(timedelta(seconds=40))       # 10:00:40, and nobody types seconds
    refused(desk, "at least one hour", lambda: desk.borrow_now(BORROWER, at(8, 10, 59)))
    assert desk.borrow_now(BORROWER, at(8, 11)).start == at(8, 10) + timedelta(seconds=40)
    assert desk.next_free(desk.clock.now(), at(8, 11)) == (at(8, 11, 30), at(8, 12, 30))       # an hour, not 40 seconds less


# --- pending requests ------------------------------------------------------------

def test_pending_requests_do_not_hold_the_slot(record_property):
    desk = open_saturday()
    first = desk.request_later(BORROWER, at(9, 14), at(9, 17))
    second = desk.request_later(BORROWER, at(9, 13), at(9, 15))
    buffer_only = desk.request_later(BORROWER, at(9, 17, 29), at(9, 18, 29))
    clear = desk.request_later(BORROWER, at(9, 9), at(9, 12))
    desk.approve(OWNER, second.id)
    for name, r in (("2 to 5 PM", first), ("1 to 3 PM, approved", second), ("5:29 to 6:29 PM", buffer_only), ("9 AM to noon", clear)):
        record_property(name, f"{r.state}, {r.end_reason}" if r.end_reason else r.state)
    assert [r.state for r in (first, second, clear)] == [R.DECLINED, R.CONFIRMED, R.PENDING]
    assert first.end_reason is EndReason.SLOT_TAKEN
    assert buffer_only.state is R.PENDING       # 1:00 to 3:30 PM is blocked, and it starts at 5:29


def test_overlap_counts_both_buffers():
    desk = open_saturday()
    winner = desk.request_later(BORROWER, at(9, 14), at(9, 17))
    before = desk.request_later(BORROWER, at(9, 12), at(9, 13, 31))
    just_clear = desk.request_later(BORROWER, at(9, 12), at(9, 13, 30))
    after = desk.request_later(BORROWER, at(9, 17, 29), at(9, 18, 29))
    just_after = desk.request_later(BORROWER, at(9, 17, 30), at(9, 18, 30))
    desk.approve(OWNER, winner.id)
    assert [r.state for r in (before, just_clear, after, just_after)] == [
        R.DECLINED, R.PENDING, R.DECLINED, R.PENDING]


def test_borrow_now_declines_overlapping_requests():
    desk = bare_desk()
    desk.add_window(OWNER, at(8, 9), at(8, 18))
    request = desk.request_later(BORROWER, at(8, 12), at(8, 13))
    desk.borrow_now(BORROWER, at(8, 12))
    assert request.end_reason is EndReason.SLOT_TAKEN


def test_borrow_now_cannot_run_into_the_next_reservation():
    desk = booked()
    desk.add_window(OWNER, at(8, 9), at(9, 18))
    refused(desk, "slot is taken", lambda: desk.borrow_now(BORROWER, at(9, 13, 31)))
    desk.borrow_now(BORROWER, at(9, 13, 30))


@pytest.mark.parametrize("change", [
    lambda d: d.add_block(OWNER, at(9, 16), at(9, 18)), lambda d: d.remove_period(OWNER, "W-1")])
def test_approving_a_request_whose_slot_has_gone_declines_it(change):
    desk = open_saturday()
    request = desk.request_later(BORROWER, at(9, 14), at(9, 17))
    change(desk)
    assert request.state is R.PENDING
    desk.approve(OWNER, request.id)
    assert (request.state, request.end_reason) == (R.DECLINED, EndReason.SLOT_TAKEN)
    assert request.pickup_code is None


def test_a_missed_pickup_and_a_cancellation_free_the_slot():
    desk = booked()
    move_to(desk, at(9, 14, 30))
    assert can_book(desk, at(9, 15), at(9, 16))
    desk = booked()
    desk.cancel(BORROWER, "R-1")
    assert can_book(desk, at(9, 15), at(9, 16))


# --- the buffer and the end of a loan ----------------------------------------------

def returned(at_time):
    desk = booked()
    move_to(desk, at(9, 14, 10))
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    move_to(desk, at_time)
    desk.acknowledge_return(OWNER)
    return desk


def test_an_early_return_frees_the_slot_once_the_inspection_passes():
    desk = returned(at(9, 15))
    move_to(desk, at(9, 15, 20))
    refused(desk, "slot is taken", lambda: desk.request_later(BORROWER, at(9, 16), at(9, 17)))
    desk.inspect(OWNER, passed=True, notes="Looked at it")
    assert desk.reservations[0].blocked_until == at(9, 15, 20)
    assert desk.reservations[0].end == at(9, 17)        # what was agreed does not change
    desk.borrow_now(BORROWER, at(9, 17))


def test_a_failed_inspection_frees_nothing_until_the_repair_passes():
    desk = returned(at(9, 15))
    desk.inspect(OWNER, passed=False, notes="Looked at it")
    assert desk.reservations[0].blocked_until == at(9, 17, 30)
    desk.mark_repaired(OWNER)
    desk.inspect(OWNER, passed=True, notes="Looked at it")
    assert desk.reservations[0].blocked_until == at(9, 15)


def test_a_return_on_time_keeps_the_whole_buffer():
    desk = returned(at(9, 17, 5))
    move_to(desk, at(9, 17, 20))
    desk.inspect(OWNER, passed=True, notes="Looked at it")
    assert desk.reservations[0].blocked_until == at(9, 17, 30)


def test_a_late_item_cancels_the_next_reservation_as_not_ready():
    desk = booked()
    desk.approve(OWNER, desk.request_later(BORROWER, at(9, 17, 30), at(9, 18, 30)).id)
    move_to(desk, at(9, 14, 10))
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    move_to(desk, at(9, 17, 45))
    refused(desk, "on loan", lambda: desk.hand_over(OWNER, "R-2", "4822", "Good"))
    move_to(desk, at(9, 18))
    desk.apply_deadlines()
    assert desk.reservations[1].end_reason is EndReason.ITEM_NOT_READY


def test_commands_need_the_right_reservation():
    desk = booked()
    refused(desk, "has no reservation R-9", lambda: desk.approve(OWNER, "R-9"))


# --- thousands of random bookings, against a slow check that counts minutes ------------

def minutes(start, end):
    """Every minute of a period, as a set of whole numbers. The end minute is not included."""
    return set(range(int(start.timestamp()) // 60, int(end.timestamp()) // 60))


class PaperCalendar:
    """Colours in one minute at a time. Shares no code with the desk."""

    def __init__(self):
        self.windows, self.blocks, self.taken = {}, {}, {}

    def is_free(self, start, end):
        borrowing, with_buffer = minutes(start, end), minutes(start, end + 30 * MINUTE)
        return (len(borrowing) >= 60 and any(borrowing <= window for window in self.windows.values())
                and not any(borrowing & block for block in self.blocks.values())
                and not any(with_buffer & taken for taken in self.taken.values()))


def test_the_overlap_formula_agrees_with_counting():
    points = [at(9, 9) + n * MINUTE for n in range(7)]
    periods = [(a, b) for a in points for b in points if a < b]
    for a in periods:
        for b in periods:
            assert overlaps(*a, *b) == bool(minutes(*a) & minutes(*b))


def random_period(dice, longest):
    """Within three days, on a quarter of an hour or one minute beside it."""
    start = at(9, 6) + dice.randrange(0, 72 * 4) * 15 * MINUTE + dice.choice([-1, 0, 0, 1]) * MINUTE
    return start, start + dice.randrange(1, longest * 4) * 15 * MINUTE + dice.choice([0, 0, 1]) * MINUTE


@pytest.mark.parametrize("seed", range(100))
def test_random_bookings_never_overlap(seed, record_property):
    dice, desk, paper = random.Random(seed), bare_desk(), PaperCalendar()
    counted = Counter({"requests": 0, "accepted": 0, "answers that differ from the paper": 0, "minutes blocked twice": 0})
    for _ in range(3):
        start, end = random_period(dice, longest=48)
        paper.windows[desk.add_window(OWNER, start, end)[0].id] = minutes(start, end)

    try:
        for _ in range(100):
            # one booking request, accepted or refused exactly as on paper
            start, end = random_period(dice, longest=6)
            free, asked = paper.is_free(start, end), len(desk.reservations)
            counted["requests"] += 1
            try:
                if free:
                    desk.request_later(BORROWER, start, end)
                else:
                    refused(desk, "window|keeps|taken|at least one hour", lambda: desk.request_later(BORROWER, start, end))
            finally:
                accepted = len(desk.reservations) > asked
                counted["accepted"] += accepted
                counted["answers that differ from the paper"] += accepted != free

            # often, the owner answers one of the waiting requests
            waiting = [r for r in desk.reservations if r.state is R.PENDING]
            if waiting and dice.random() < 0.6:
                chosen = dice.choice(waiting)
                free = paper.is_free(chosen.start, chosen.end)
                desk.approve(OWNER, chosen.id)
                counted["answers that differ from the paper"] += (chosen.state is R.CONFIRMED) != free
                assert chosen.state is (R.CONFIRMED if free else R.DECLINED)
                if free:
                    paper.taken[chosen.id] = minutes(chosen.start, chosen.end + 30 * MINUTE)
                    for r in waiting:
                        if r is not chosen:
                            clash = minutes(r.start, r.end + 30 * MINUTE) & paper.taken[chosen.id]
                            assert r.state is (R.DECLINED if clash else R.PENDING)

            # sometimes a cancellation, a block or a removal
            chance, held = dice.random(), list(paper.taken)
            if chance < 0.15 and held:
                gone = dice.choice(held)
                desk.cancel(OWNER, gone)
                del paper.taken[gone]
            elif chance < 0.25:
                start, end = random_period(dice, longest=3)
                promised = [minutes(r.start, r.end) for r in desk.reservations if r.id in paper.taken]
                if any(minutes(start, end) & p for p in promised):
                    refused(desk, "cannot block it", lambda: desk.add_block(OWNER, start, end))
                else:
                    paper.blocks[desk.add_block(OWNER, start, end).id] = minutes(start, end)
            elif chance < 0.32 and paper.blocks:
                gone = dice.choice(list(paper.blocks))
                desk.remove_period(OWNER, gone)
                del paper.blocks[gone]

            # BR-04, counted: no minute is blocked twice, and the desk agrees with the paper
            blocked = [minutes(r.start, r.blocked_until) for r in desk.reservations if r.blocks_calendar]
            counted["minutes blocked twice"] += sum(len(b) for b in blocked) - len(set().union(*blocked))
            assert len(set().union(*blocked)) == sum(len(b) for b in blocked)
            assert set().union(*blocked) == set().union(*paper.taken.values())
    finally:                                    # also when an answer was wrong
        for name, number in counted.items():
            record_property(name, number)


# --- whole loans at random, with the clock running ------------------------------------------

def ahead(desk, dice, longest):
    start = desk.clock.now() + dice.randrange(0, 40) * 15 * MINUTE
    return start, start + dice.randrange(1, longest) * 15 * MINUTE


def random_step(desk, dice):
    pending = [r.id for r in desk.reservations if r.state is R.PENDING] or ["R-1"]
    confirmed = [r for r in desk.reservations if r.state is R.CONFIRMED]
    periods = [p.id for p in desk.availability] or ["W-1"]
    loan_steps = [name for name in ALL_COMMANDS if name != "retire"]
    match dice.randrange(10):
        case 0 | 1 | 2:
            desk.request_later(BORROWER, *ahead(desk, dice, 16))
        case 3 | 4:
            desk.approve(OWNER, dice.choice(pending))
        case 5 | 6 if confirmed and not desk.open_loan:
            chosen = min(confirmed, key=lambda r: r.start)
            move_to(desk, max(chosen.start, desk.clock.now()))
            desk.hand_over(OWNER, chosen.id, chosen.pickup_code, "Good")
        case 7:
            dice.choice([lambda: desk.add_window(OWNER, *ahead(desk, dice, 100), weeks=dice.choice([1, 3])),
                         lambda: desk.add_block(OWNER, *ahead(desk, dice, 8)),
                         lambda: desk.remove_period(OWNER, dice.choice(periods))])()
        case 8:
            ALL_COMMANDS[dice.choice(loan_steps)](desk)
        case _:         # bring the item back into service, one step at a time
            state = desk.item.state
            name = {ItemState.AWAITING_INSPECTION: "pass", ItemState.MAINTENANCE: "repaired",
                    ItemState.MISSING: "found"}.get(state, "acknowledge")
            ALL_COMMANDS[name](desk)


@pytest.mark.parametrize("seed", range(200))
def test_random_loans_keep_every_calendar_rule(seed, record_property):
    dice, desk = random.Random(seed), bare_desk()
    counted = Counter({"steps": 0, "steps refused": 0, "minutes blocked twice": 0, "promises without a window": 0})
    desk.add_window(OWNER, at(8, 9), at(11, 18), weeks=4)
    try:
        for _ in range(200):
            desk.clock.advance(dice.choice([0, 0, 0, 0, 1, 10, 30, 60]) * MINUTE)
            counted["steps"] += 1
            try:
                random_step(desk, dice)
            except Refused:
                counted["steps refused"] += 1
            now = desk.clock.now()
            blocking = [r for r in desk.reservations if r.blocks_calendar]
            blocked = [minutes(r.start, r.blocked_until) for r in blocking]
            counted["minutes blocked twice"] += sum(len(b) for b in blocked) - len(set().union(*blocked))
            assert len(set().union(*blocked)) == sum(len(b) for b in blocked)               # BR-04
            for r in blocking:
                if now < r.blocked_until and now < r.end:                                   # BR-06, BR-15
                    wanted = minutes(r.start, r.end)
                    has_a_window = any(wanted <= minutes(p.start, p.end) for p in desk.availability
                                       if p.kind is PeriodKind.WINDOW)
                    counted["promises without a window"] += not has_a_window
                    assert has_a_window
                    assert not any(wanted & minutes(p.start, p.end) for p in desk.availability
                                   if p.kind is PeriodKind.OWNER_BLOCK)
            assert sum(loan.is_open() for loan in desk.loans) <= 1                          # BR-05
            if desk.item.state is ItemState.RETIRED:        # the loss was confirmed
                break
    finally:                                    # also when a rule was broken
        for name, number in counted.items():
            record_property(name, number)
