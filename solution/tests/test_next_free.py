"""FR-16: who does not get a slot is shown the next free time of the same length."""
import random
from datetime import timedelta

import pytest

from helpers import BORROWER, OTHER, OWNER, at, bare_desk
from models import NotFree, Refused
from test_console import new_console, type_in

MINUTE = timedelta(minutes=1)


def saturday():
    """Open 9 to 6 on Saturday and 9 to 6 on Sunday. Ben has Saturday 2 to 5 PM."""
    desk = bare_desk()
    desk.add_window(OWNER, at(9, 9), at(9, 18, 30))
    desk.add_window(OWNER, at(10, 9), at(10, 18))
    desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    return desk


@pytest.mark.parametrize("start, end, next_start", [
    (at(9, 15), at(9, 16), at(9, 17, 30)),          # right after the buffer
    (at(9, 15), at(9, 18), at(10, 9)),              # three hours do not fit that evening
    (at(9, 12), at(9, 15), at(10, 9)),              # Saturday 9 to 12 is free, but it is earlier
    (at(9, 8), at(9, 10), at(9, 9)),                # too early: the window opens at 9
    (at(9, 9), at(9, 19), None)])                   # ten hours fit nowhere
def test_the_next_free_time(start, end, next_start):
    desk = saturday()
    with pytest.raises(NotFree) as refusal:
        desk.request_later(OTHER, start, end)
    found = refusal.value.next_free
    assert found == (next_start and (next_start, next_start + (end - start)))
    if found:
        desk.request_later(OTHER, *found)           # and it can really be asked for


@pytest.mark.parametrize("seed", range(200))
def test_the_next_free_time_agrees_with_trying_every_minute(seed, record_property):
    dice = random.Random(seed)
    desk = bare_desk(at(9, 0))
    minutes = lambda: at(9, 0) + dice.randint(1, 600) * MINUTE
    for _ in range(12):
        start = minutes()
        end = start + dice.randint(1, 200) * MINUTE
        act = dice.choice([lambda: desk.add_window(OWNER, start, end + 100 * MINUTE),
                           lambda: desk.add_block(OWNER, start, start + (end - start) / 4),
                           lambda: desk.approve(OWNER, desk.request_later(BORROWER, start, max(end, start + 60 * MINUTE)).id)])
        try:
            act()
        except Refused:
            pass
    start, length = minutes(), dice.randint(1, 90) * MINUTE
    every_minute = (start + n * MINUTE for n in range(24 * 60))
    first = next((m for m in every_minute if desk._why_not_available(m, m + length) is None), None)
    found, expected = desk.next_free(start, start + length), first and (first, first + length)
    record_property("agreed", int(found == expected))
    record_property("a free time existed", int(first is not None))
    assert found == expected


def test_seconds_are_rounded_up_to_a_time_you_can_type():
    desk = bare_desk()
    desk.add_window(OWNER, at(8, 9), at(8, 18))
    desk.clock.advance(timedelta(seconds=40))
    assert desk.next_free(desk.clock.now(), at(8, 12))[0] == at(8, 10, 1)


def test_borrow_now_while_the_item_is_not_ready():
    desk = saturday()
    desk.clock.advance(at(9, 14) - desk.clock.now())
    desk.hand_over(OWNER, "R-1", "4821", "Good")
    with pytest.raises(NotFree, match="not ready: it is on loan") as refusal:
        desk.borrow_now(OTHER, at(9, 15))
    assert refusal.value.next_free == (at(9, 17, 30), at(9, 18, 30))
    desk.clock.advance(at(9, 17, 30) - desk.clock.now())    # late: the calendar cannot say when it is back
    with pytest.raises(Refused) as refusal:
        desk.borrow_now(OTHER, at(9, 18, 30))
    assert not isinstance(refusal.value, NotFree)
    desk.report_missing(OWNER, "Gone")
    with pytest.raises(Refused) as refusal:
        desk.borrow_now(OTHER, at(9, 18, 30))
    assert not isinstance(refusal.value, NotFree)


CALENDAR = ["window EQ-1001 2027-01-09 09:00 18:30", "window EQ-1001 2027-01-10 09:00 18:00"]
NEXT = "The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM."


def test_the_loser_reads_the_next_free_time_and_not_who_won():
    console = new_console()
    type_in(console, *CALENDAR, "as Ben", "request EQ-1001 2027-01-09 14:00 17:00", "as Cal",
            "request EQ-1001 2027-01-09 16:00 17:00", "as Ana", "approve EQ-1001 R-1")
    assert type_in(console, "as Cal")[1:] == [
        f"* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken. {NEXT}"]
    [answer] = type_in(console, "request EQ-1001 2027-01-09 15:00 16:00")
    assert answer == f"Refused: The slot is taken for part of that time. {NEXT}"


def test_no_next_time_is_named_for_an_item_that_takes_no_requests():
    console = new_console()
    type_in(console, *CALENDAR, "as Ben", "request EQ-1001 2027-01-09 14:00 17:00", "as Cal",
            "request EQ-1001 2027-01-09 16:00 17:00", "as Ana", "approve EQ-1001 R-1", "pause EQ-1001")
    assert type_in(console, "as Cal")[1].endswith("EQ-1001 R-2 declined: slot taken")
