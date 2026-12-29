"""BR-04 has two guards. Each is tested without the other."""
import random
import threading
from datetime import timedelta
from itertools import combinations

import psycopg
import pytest
from psycopg.errors import DeadlockDetected, ExclusionViolation, LockNotAvailable

from broken import NoLock, drop_constraint
from database import ShardDatabase
from helpers import BORROWER, OTHER, OWNER, at, catalog_on, open_database, saved, shard_url
from models import Refused, overlaps
from test_races import at_once
from test_restart import catalog_later

BY_HAND = """INSERT INTO reservations VALUES (1001, %s, 'M-102', 'Borrow now', %s, %s, %s, %s, NULL, '4821', 0, 'Confirmed', NULL)"""


def row(number, start, hours=3):
    end = start + timedelta(hours=hours)
    return f"R-{number}", start, end, end + timedelta(minutes=30), start + timedelta(minutes=30)


def both_at_once(url, rounds):
    """Two connections, no lock, no desk: each saves a Confirmed reservation for the same slot. How many are there, per round?"""
    gate, problems = threading.Barrier(2), []

    def save(who):
        with psycopg.connect(url, autocommit=True) as db:
            for n in range(rounds):
                gate.wait(timeout=30)
                try:
                    with db.transaction():
                        db.execute(BY_HAND, row(2 * n + who, at(9, 14) + timedelta(days=n)))
                        gate.wait(timeout=30)               # neither has committed yet
                except (ExclusionViolation, DeadlockDetected) as problem:
                    problems.append(type(problem).__name__)
    at_once(lambda: save(0), lambda: save(1))
    with psycopg.connect(url) as db:
        return [n for n, in db.execute('SELECT count(*) FROM reservations GROUP BY "start"')], problems


def test_the_constraint_alone(new_url, record_property):
    catalog_on(open_database(url := new_url()))
    counts, problems = both_at_once(shard_url(url), 50)
    record_property("rounds", len(counts))
    record_property("promised twice", sum(count > 1 for count in counts))
    record_property("refused by the database", len(problems))
    assert counts == [1] * 50 and len(problems) == 50


def test_that_test_without_the_constraint(new_url, record_property):
    catalog_on(database := open_database(url := new_url()))
    drop_constraint(database)
    counts, problems = both_at_once(shard_url(url), 50)
    record_property("rounds", len(counts))
    record_property("promised twice", sum(count > 1 for count in counts))
    assert (counts, problems) == ([2] * 50, [])


def race(url, kind, rounds=30):
    """Three copies, 12 people, the real desk."""
    copies = [catalog_on(open_database(url, kind)) if n == 0 else catalog_later(url, at(8, 10), kind) for n in range(3)]
    results = []
    for n in range(rounds):
        def borrow(who):
            start = at(9, 1) + timedelta(hours=4 * n)
            with copies[who % 3].desk("EQ-1001") as desk:
                return desk.approve(OWNER, desk.request_later(f"M-{200 + who}", start, start + timedelta(hours=3)).id)

        def answer(who):
            try:
                return borrow(who)
            except Exception as problem:
                return [problem]                # in a list, because at_once raises what broke
        results.append(at_once(*[lambda who=who: answer(who) for who in range(12)]))
    booked = [(r.start, r.blocked_until) for r in saved(copies[0]).reservations if r.blocks_calendar]
    assert not any(overlaps(*one, *other) for one, other in combinations(booked, 2))
    return results, len(booked)


def test_the_lock_alone(new_url, record_property):
    """The good answer: everyone but the winner hears "taken"."""
    drop_constraint(open_database(url := new_url()))
    results, booked = race(url, ShardDatabase)                       # it fails if two bookings overlap
    record_property("rounds", len(results))
    record_property("promised twice", booked - len(results))
    assert booked == 30
    assert all(sum(isinstance(answer, list) and isinstance(answer[0], Refused) for answer in answers) == 11 for answers in results)


def test_without_the_lock_nobody_is_promised_twice(new_url, record_property):
    """No good answers now, but no wrong ones either: the database refuses what the desks decided on old rows."""
    results, booked = race(new_url(), NoLock)
    broken = {type(answer[0]).__name__ for answers in results for answer in answers if isinstance(answer, list)}
    record_property("rounds", len(results))
    record_property("promised twice", booked - len(results))
    record_property("what the losers get", ", ".join(sorted(broken)))
    assert booked == 30 and broken - {"Refused", "NotFree"}


def test_a_refusal_by_the_constraint_is_a_refusal(new_url):
    """A desk that forgot the lock, and somebody who writes in the database by hand."""
    catalog = catalog_on(open_database(url := new_url(), NoLock))
    with pytest.raises(Refused, match="^The slot is taken for part of that time.$"):
        with catalog.desk("EQ-1001") as desk:
            desk.borrow_now(BORROWER, at(8, 13))
            with psycopg.connect(shard_url(url)) as db:
                db.execute(BY_HAND, row(9, at(8, 12)))
    assert [r.id for r in saved(catalog).reservations] == ["R-9"]


def test_by_hand_one_waits_for_the_desk_too(new_url):
    """A new reservation refers to its item, so saving one needs the item's row. It cannot slip past the lock."""
    catalog = catalog_on(open_database(url := new_url()))
    with catalog.desk("EQ-1001") as desk, psycopg.connect(shard_url(url), options="-c lock_timeout=200") as db:
        desk.borrow_now(BORROWER, at(8, 13))
        with pytest.raises(LockNotAvailable):
            db.execute(BY_HAND, row(9, at(8, 12)))


@pytest.mark.parametrize("seed", range(5))
def test_one_leaves_and_another_enters_in_one_save(new_url, seed):
    """The constraint looks at the commit, so the order of the rows in one save does not matter."""
    catalog, dice = catalog_on(open_database(new_url())), random.Random(seed)
    with catalog.desk("EQ-1001") as desk:
        for n in range(6):
            desk.approve(OWNER, desk.request_later(BORROWER, at(9, 10 + 2 * n), at(9, 11 + 2 * n)).id)
    with catalog.desk("EQ-1001") as desk:                   # everybody moves to another place, in any order
        slots = [(r.start, r.end, r.blocked_until) for r in desk.reservations]
        dice.shuffle(slots)
        for r, (r.start, r.end, r.blocked_until) in zip(desk.reservations, slots):
            pass
    assert sorted(r.start for r in saved(catalog).reservations) == [at(9, 10 + 2 * n) for n in range(6)]


def test_a_missed_pickup_makes_room_in_the_same_save(new_url):
    catalog = catalog_on(open_database(new_url()))
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    catalog.clock.advance(at(9, 14, 30) - catalog.clock.now())
    with catalog.desk("EQ-1001") as desk:
        desk.borrow_now(OTHER, at(9, 17))
    assert [r.state for r in saved(catalog).reservations] == ["Expired", "Confirmed"]


@pytest.mark.parametrize("seed", range(3))
def test_random_bookings_at_random_copies(new_url, seed):
    """The test of Challenge 9 that found overlaps across two files."""
    url, dice, accepted = new_url(), random.Random(seed), 0
    copies = [catalog_on(open_database(url)), catalog_later(url, at(8, 10)), catalog_later(url, at(8, 10))]
    for _ in range(300):
        start = at(9, 0) + timedelta(minutes=30 * dice.randrange(400))
        with dice.choice(copies).desk("EQ-1001") as desk:
            try:
                wanted = desk.request_later(dice.choice([BORROWER, OTHER]), start, start + timedelta(hours=dice.randint(1, 6)))
                desk.approve(OWNER, wanted.id)
                accepted += 1
            except Refused:
                pass
    booked = [(r.start, r.blocked_until) for r in saved(copies[0]).reservations if r.blocks_calendar]
    assert len(booked) == accepted > 25
    assert not any(overlaps(*one, *other) for one, other in combinations(booked, 2))
