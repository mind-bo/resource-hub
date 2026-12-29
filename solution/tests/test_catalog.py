"""Many items: each has its own code, and none of them affects another."""
import random
from datetime import timedelta

import pytest

from catalog import Catalog
from clock import TestClock
from helpers import BORROWER, ALL_COMMANDS, DRILL, FRIDAY_10AM, OWNER, at, snapshot
from models import Refused


def new_catalog(items):
    catalog = Catalog(TestClock(FRIDAY_10AM), lambda: "4821")
    for _ in range(items):
        with catalog.desk(catalog.list_item(OWNER, **DRILL)) as desk:
            desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=365))
    return catalog


def test_identical_units_are_separate_items():
    catalog = new_catalog(3)
    assert list(catalog.desks) == ["EQ-1001", "EQ-1002", "EQ-1003"]
    with catalog.desk("EQ-1002") as desk:
        assert desk.item.display_code == "EQ-1002"


def test_unknown_item():
    with pytest.raises(Refused, match="There is no item EQ-9999"):
        with new_catalog(1).desk("EQ-9999"):
            pass


def test_the_same_slot_can_be_booked_on_every_item():
    for desk in new_catalog(3).desks.values():
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
        assert desk.reservations[0].state == "Confirmed"


def perform(catalog, step):
    command, code, wait = step
    catalog.clock.advance(wait)
    try:
        with catalog.desk(code) as desk:
            ALL_COMMANDS[command](desk)
    except Refused:
        pass


@pytest.mark.parametrize("seed", range(100))
def test_items_never_affect_each_other(seed, record_property):
    """Mix random commands for three items, then give each item only its own commands again."""
    dice = random.Random(seed)
    codes = ["EQ-1001", "EQ-1002", "EQ-1003"]
    steps = [(dice.choice(list(ALL_COMMANDS)), dice.choice(codes),
              timedelta(minutes=dice.choice([0, 10, 30, 60, 600]))) for _ in range(300)]
    together = new_catalog(3)
    for step in steps:
        perform(together, step)
    together.apply_deadlines()
    record_property("commands", len(steps))
    for code in codes:
        alone = new_catalog(3)
        for command, owner, wait in steps:
            if owner == code:
                perform(alone, (command, code, wait))
            else:
                alone.clock.advance(wait)       # time passes, but the others do nothing
        alone.apply_deadlines()
        record_property("items whose records differ", int(snapshot(alone.desks[code]) != snapshot(together.desks[code])))
        assert snapshot(alone.desks[code]) == snapshot(together.desks[code])
