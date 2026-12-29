"""Many items: each has its own code, and none of them affects another."""
import random
from datetime import timedelta

import pytest

from helpers import ALL_COMMANDS, BORROWER, OWNER, at, catalog_on, new_desk, saved, snapshot, soon
from models import Refused


def test_identical_units_are_separate_items(new_database):
    catalog = catalog_on(new_database(), 3)
    assert catalog.codes() == ["EQ-1001", "EQ-1002", "EQ-1003"]
    with catalog.desk("EQ-1002") as desk:
        assert desk.item.display_code == "EQ-1002"


def test_unknown_item(new_database):
    catalog = catalog_on(new_database())
    for door in (catalog.desk, catalog.look):
        with pytest.raises(Refused, match="There is no item EQ-9999"):
            with door("EQ-9999"):
                pass


def test_the_same_slot_can_be_booked_on_every_item(new_database):
    catalog = catalog_on(new_database(), 3)
    for code in catalog.codes():
        with catalog.desk(code) as desk:
            desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
        assert saved(catalog, code).reservations[0].state == "Confirmed"


CALENDAR = [lambda d: d.add_window(OWNER, soon(d, 1), soon(d, 9), weeks=3),
            lambda d: d.add_block(OWNER, soon(d, 30), soon(d, 31)),
            lambda d: d.remove_period(OWNER, "W-2"), lambda d: d.remove_period(OWNER, "B-1")]


@pytest.mark.parametrize("seed", range(30))
def test_a_saved_desk_is_the_same_as_one_that_stays_in_memory(new_database, seed, record_property):
    """Mix random commands for three items in one file. Give each item's commands to a desk in memory too."""
    dice = random.Random(seed)
    catalog = catalog_on(new_database(), 3)
    memory = {}
    for code in catalog.codes():
        memory[code] = new_desk()
        memory[code].item.display_code = code
        memory[code].activity[:] = saved(catalog, code).activity
        memory[code].new_code = lambda: "4821"
    commands = [*ALL_COMMANDS.values(), *CALENDAR]
    same = 0
    try:
        for _ in range(300):
            command, code = dice.choice(commands), dice.choice(list(memory))
            wait = timedelta(minutes=dice.choice([0, 10, 30, 60, 600]))
            catalog.clock.advance(wait)
            for desk in memory.values():
                desk.clock.advance(wait)
            answers = []
            try:
                answers.append(repr(command(memory[code])))
            except Refused as refusal:
                answers.append(str(refusal))
            with catalog.desk(code) as desk:
                try:
                    answers.append(repr(command(desk)))
                except Refused as refusal:
                    answers.append(str(refusal))
            same += answers[0] == answers[1]
            assert answers[0] == answers[1]
    finally:                                        # also when an answer differs
        record_property("commands with the same answer", same)
    for code, desk in memory.items():
        desk.apply_deadlines()
        desk.availability.sort(key=lambda p: (len(p.id), p.id))         # the file has B-1 before W-1
        assert snapshot(saved(catalog, code)) == snapshot(desk)         # the look applies them too
        with catalog.desk(code) as desk:
            pass
        equal = snapshot(saved(catalog, code)) == snapshot(memory[code])
        record_property("items equal at the end", int(equal))
        assert equal
