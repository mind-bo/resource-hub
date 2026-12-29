"""The large file is a valid one, and page 1,000 costs as much work as page 1."""
import re
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

import lists
from catalog import Catalog
from clock import TestClock
from database import Database
from fill import fill
from lists import PAGE, Filters, Lists
from members import Members
from notifications import Notifications
from notifier import Notifier
from storage import rows_of
from walk import NEAR, all_codes, by_number

NOW = datetime(2027, 1, 8, 15, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    file = tmp_path_factory.mktemp("filled") / "a.db"
    fill(file, people=200, items=4000, past=10, now=NOW)
    return Database(file)


def test_every_copy_is_a_desk_that_could_have_lived_so(filled):
    catalog = Catalog(filled, TestClock(NOW - timedelta(hours=3)), lambda: "1", tell=Notifier(Members(filled, TestClock(NOW))).tell)
    states = set()
    for n in range(0, 4000, 9):
        with catalog.look(f"EQ-{1001 + n}") as desk:
            booked = sorted((r for r in desk.reservations if r.blocks_calendar), key=lambda r: r.start)
            assert not any(b.start < a.blocked_until for a, b in pairwise(booked))
            assert len(desk.reservations) in (10, 11) and desk.told == len(desk.activity)
            assert desk.item.owner_id not in {r.borrower_id for r in desk.reservations}
            assert {e.who for e in desk.activity} <= {"product", desk.item.owner_id, *(r.borrower_id for r in desk.reservations)}
            assert {e.record for e in desk.activity} <= {desk.item.display_code, *(r.id for r in desk.reservations),
                                                         *(loan.id for loan in desk.loans)}
            before = rows_of(desk)
            assert catalog.tell(desk) == [] and rows_of(desk) == before
            assert desk.wake_at is None or desk.wake_at == desk.next_moment(NOW - timedelta(hours=3))
            states.add((desk.item.state, desk.open_loan is not None, desk.item.paused))
    assert len(states) >= 5
    assert filled.connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert filled.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_the_same_moment_gives_the_same_file(filled, tmp_path):
    again = tmp_path / "b.db"
    fill(again, people=200, items=4000, past=10, now=NOW)
    for table in ("items", "reservations", "loans", "activity", "notifications", "availability"):
        rows = [db.execute(f"SELECT * FROM {table}").fetchall() for db in (filled.connection, Database(again).connection)]
        assert [tuple(row) for row in rows[0]] == [tuple(row) for row in rows[1]]


def work(database, act) -> int:
    """How many steps of its own does SQLite need? Unlike time, this is the same on every machine."""
    steps = [0]
    database.connection.set_progress_handler(lambda: steps.__setitem__(0, steps[0] + 1), 1)
    try:
        act()
    finally:
        database.connection.set_progress_handler(None, 0)
    return steps[0]


def test_the_last_page_is_as_much_work_as_the_first(filled, record_property):
    here = Lists(filled, TestClock(NOW))
    for filters in (Filters(), Filters(name="tent"), Filters(available_now=True)):
        _, places = all_codes(here, filters)
        steps = [work(filled, lambda: here.search(filters, NEAR, place)) for place in places[:-1]]
        middle = sorted(steps)[len(steps) // 2]
        name = "available now" if filters.available_now else f'the name "{filters.name}"' if filters.name else "all items"
        record_property(f"{name}: pages", len(steps))
        record_property(f"{name}: steps of the usual page", middle)
        record_property(f"{name}: most steps", max(steps))
        assert len(steps) > 20 and max(steps) < 4 * middle, (filters, middle, max(steps))
    assert work(filled, lambda: by_number(filled, 190)) > 50 * work(filled, lambda: here.search(Filters(), NEAR, "far,4500"))


def test_an_index_answers_every_question(filled, record_property):
    """If an index were forgotten, the lists would still be right, and slow. SQLite can say how it would search."""
    here, asked, db = Lists(filled, TestClock(NOW)), [], filled.connection
    db.set_trace_callback(asked.append)
    here.search(Filters(), NEAR), here.search(Filters(available_now=True), NEAR), here.search(Filters(start=NOW, end=NOW), NEAR)
    here.equipment("M-150"), here.borrowing("M-150"), here.requests("M-150"), here.disputes()
    here.past("M-150"), here.activity("M-150"), here.activity("M-150", "EQ-2000")
    Notifications(filled).of("M-150"), Notifications(filled).unread("M-150")
    Catalog(filled, TestClock(NOW - timedelta(hours=4)), None).apply_deadlines("M-150")
    db.set_trace_callback(None)
    questions = {question for question in asked if question.lstrip().startswith(("SELECT", "WITH"))}
    record_property("questions", len(questions))
    assert len(questions) >= 14
    whole = 0
    for question in questions:
        plan = [row["detail"] for row in db.execute("EXPLAIN QUERY PLAN " + question)]
        whole_tables = [line for line in plan if re.match("SCAN (items|reservations|loans|activity|notifications)", line)]
        rest = set(whole_tables) - {"SCAN items USING COVERING INDEX items_by_zone", "SCAN loans USING INDEX one_open_loan"}
        whole += len(rest)
        assert not rest, question
        if "instr" in question:
            assert "USE TEMP B-TREE FOR ORDER BY" not in plan       # a search is never sorted, so it can stop at line 21
    record_property("whole tables read", whole)


def test_pages_have_20_lines(filled):
    page = Lists(filled, TestClock(NOW)).search(Filters(), NEAR)
    assert len(page.lines) == PAGE == lists.PAGE == 20 and page.next == f"near,{page.lines[-1]['id']}"
