"""The program ends and starts again on the same file. What is remembered, and what time does to it."""
import random
import re
import sqlite3
import stat
import threading
import time
from contextlib import contextmanager
from datetime import timedelta

import pytest

from clock import TestClock
from crash import Server
from database import Database
from explain import read
from helpers import ALL_COMMANDS, BORROWER, DETROIT, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, saved, snapshot
from log import Log
from models import Refused, ReservationState
from sweep import start_sweep
from test_api import RESERVE, book, lend
from test_races import at_once
from text import show_time
from web import SLOT, WINDOW, Person, demo_app, running

SCREENS = ["/api/me", "/api/items", "/api/items/EQ-1001", "/api/items/EQ-1002", "/api/items/EQ-1001/activity",
           "/api/borrowing", "/api/equipment", "/api/requests", "/api/activity", "/api/past", "/api/notifications", "/api/demo"]


@contextmanager
def started(file, *cookies):
    """The program on this file, with people who are still signed in from last time."""
    app = demo_app(file)
    with running(app) as address:
        people = [Person(address) for _ in cookies]
        for person, cookie in zip(people, cookies):
            person.web.cookies.set("session", cookie)
        yield app, people


@pytest.fixture
def first_run(new_file):
    """run(act) starts the program, lets Ana, Ben and Cal act, and stops it. Returns the file and their cookies."""
    def run(act):
        file = new_file()
        with running(demo_app(file)) as address:
            people = [Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal")]
            people[0].post("/api/items/EQ-1001/windows", WINDOW)
            cookies = [person.web.cookies["session"] for person in people]
            act(*people)
            return file, cookies
    return run


def test_every_screen_is_the_same_after_a_restart(first_run, record_property):
    before = []

    def act(ana, ben, cal):
        lend(ana, ben)
        cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"})
        ana.post(f"{RESERVE}/R-2/approve")
        ben.post("/api/items/EQ-1001/reports/damage", {"account": "It fell"})
        ben.post("/api/items/EQ-1001/steps/claim")
        ana.post("/api/items/EQ-1001/reports/dispute", {"account": "It is not here"})
        ben.send("PATCH", "/api/me", {"name": "Benjamin", "general_area": "Ypsilanti, MI", "profile": "I camp."})
        ana.post("/api/items/EQ-1002/steps/pause")
        cal.post("/api/notifications/read", {"up_to": "N-3"})
        before.extend([person.get(screen).json() for person in (ana, ben, cal) for screen in SCREENS])

    file, cookies = first_run(act)
    with started(file, *cookies) as (_, people):
        after = [person.get(screen).json() for person in people for screen in SCREENS]
        record_property("answers compared", len(after))
        record_property("different", sum(now != then for now, then in zip(after, before, strict=True)))
        assert after == before
        assert people[0].post("/api/members", {"name": "D", "email": "ben@example.com", "password": "12345678",
                                               "general_area": "X"}).status_code == 409


def test_the_same_key_gives_the_first_answer_after_a_restart(first_run, record_property):
    answers = []
    file, cookies = first_run(lambda ana, ben, cal: answers.append(ben.post(RESERVE, SLOT, key="k").text))
    with started(file, *cookies) as (_, (ana, ben, cal)):
        again = ben.post(RESERVE, SLOT, key="k")
        record_property("the answer", f"{again.status_code}, {again.json()['id']} {again.json()['state']}")
        record_property("answers that differ from the first", int(again.text != answers[0]))
        assert again.text == answers[0]
        assert [r["id"] for r in ana.item()["reservations"]] == ["R-1"]


def test_signed_out_stays_signed_out(first_run):
    file, cookies = first_run(lambda ana, ben, cal: ben.send("DELETE", "/api/session"))
    with started(file, *cookies) as (_, (ana, ben, cal)):
        assert (ana.get("/api/me").status_code, ben.get("/api/me").status_code) == (200, 401)
    for part in file.parent.glob(f"{file.name}*"):              # the file, and the -wal beside it
        assert not any(cookie.encode() in part.read_bytes() for cookie in cookies)          # only hashes are saved


def test_the_demo_goes_on_where_it_stopped(first_run):
    file, cookies = first_run(book_and_wait)
    with started(file, *cookies) as (_, (ana, ben, cal)):
        assert ana.get("/api/demo").json()["now"] == "2027-01-09T14:00:00-05:00"
        assert len(ana.get("/api/items").json()["lines"]) == 2                       # not listed a second time
        slot = {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"}
        cal.post(RESERVE, slot)
        ana.post(f"{RESERVE}/R-2/approve")
        assert cal.get("/api/borrowing").json()[0]["reservations"][0]["pickup_code"] == "4822"


def book_and_wait(ana, ben, cal):
    book(ana, ben)
    ana.wait(28 * 60)


def test_deadlines_that_passed_while_the_program_was_off(new_file, record_property):
    """R-1 was Confirmed, R-2 Pending, and the program was off for three days."""
    file = new_file()
    catalog = catalog_on(Database(file))
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
        desk.request_later(OTHER, at(10, 14), at(10, 17))
    catalog = catalog_later(file, at(11, 10))
    for when in ("only looked at", "saved by the sweep"):
        desk = saved(catalog)
        record_property(f"times in the history, {when}", "; ".join(
            f"{e.record} {e.what}, {show_time(e.at, DETROIT)}" for e in desk.activity[-2:]))
        assert [(r.state, r.end_reason) for r in desk.reservations] == [("Expired", "pickup missed"),
                                                                        ("Expired", "approval timed out")]
        assert [(e.record, e.at) for e in desk.activity[-2:]] == [("R-2", at(9, 10)), ("R-1", at(9, 14, 30))]
        assert states_in(catalog.database) == (["Confirmed", "Pending"] if when == "only looked at" else ["Expired"] * 2)
        catalog.apply_deadlines()


def states_in(database):
    """What the file has for each reservation. A look at the desk would apply the deadlines to it."""
    return [state for state, in database.connection.execute("SELECT state FROM reservations ORDER BY item_id, id")]


def catalog_later(file, now):
    from catalog import Catalog
    return Catalog(Database(file), TestClock(now), lambda: "4821")


@pytest.mark.parametrize("seed", range(10))
def test_a_late_sweep_never_changes_an_answer(new_file, seed):
    """The same commands, once with a sweep after every step and once without any."""
    results = []
    for sweeping in (True, False):
        dice, catalog, answers = random.Random(seed), catalog_on(Database(new_file())), []
        for _ in range(150):
            catalog.clock.advance(timedelta(minutes=dice.choice([0, 10, 30, 60, 600, 3000])))
            if sweeping:
                catalog.apply_deadlines()
            answers.append(snapshot(saved(catalog)))
            command = ALL_COMMANDS[dice.choice(list(ALL_COMMANDS))]
            with catalog.desk("EQ-1001") as desk:
                try:
                    answers.append(repr(command(desk)))
                except Refused as refusal:
                    answers.append(str(refusal))
        results.append(answers)
    assert results[0] == results[1]


def test_the_sweep_goes_on_when_one_item_fails(new_database, tmp_path, record_property):
    catalog = catalog_on(new_database(), 3)
    for code in catalog.codes():
        with catalog.desk(code) as desk:
            desk.request_later(BORROWER, at(9, 14), at(9, 17))
    tell, seen = catalog.tell, threading.Event()

    def fail_on_the_second(desk):
        if desk.item.display_code == "EQ-1002":
            raise ZeroDivisionError
        if desk.item.display_code == "EQ-1003":
            seen.set()
        return tell(desk)
    catalog.tell = fail_on_the_second
    catalog.clock.advance(timedelta(days=2))
    stop = start_sweep(catalog, every=60, log=(log := Log(tmp_path / "x.log")))
    assert seen.wait(10)
    stop.set()
    lines = list(read(log.path))
    broken = next(n for n, line in enumerate(lines) if line["event"] == "failed")
    assert lines[broken]["error"] == "ZeroDivisionError"
    assert [line.get("item") for line in lines[broken - 2:broken]] == ["EQ-1002", None]     # loaded, undone, failed
    assert len({line["id"] for line in lines}) == 1
    with catalog.database.writing() as db:                      # its turn comes when the third is saved
        done = [code for code, in db.execute("SELECT display_code FROM items JOIN reservations ON item_id = items.id"
                                             " WHERE reservations.state = 'Expired' ORDER BY display_code")]
    record_property("items finished", ", ".join(done))
    assert done == ["EQ-1001", "EQ-1003"]


def test_the_program_starts_the_sweep(new_file, record_property):
    """The real main.py. The request ran out while it was off, and nobody asks it for anything."""
    file = new_file()
    app = demo_app(file)
    with app.state.catalog.desk("EQ-1001") as desk:
        desk.add_window("M-101", at(9, 9), at(9, 18))
        desk.request_later("M-102", at(9, 14), at(9, 17))
    app.state.catalog.clock.advance(timedelta(days=3))
    assert states_in(app.state.catalog.database) == ["Pending"]
    server = Server(file, broken=None)
    try:
        for _ in range(100):
            if (states := states_in(app.state.catalog.database)) == ["Expired"]:
                break
            time.sleep(0.1)
    finally:
        server.kill()
    record_property("R-1 in the file", ", ".join(states))
    assert states == ["Expired"]


# --- transactions ------------------------------------------------------------------------------

def test_an_unexpected_error_leaves_nothing_behind(new_database):
    catalog = catalog_on(new_database())
    before = snapshot(saved(catalog))
    with pytest.raises(ZeroDivisionError):
        with catalog.desk("EQ-1001") as desk:
            desk.borrow_now(BORROWER, at(8, 12))
            1 / 0
    assert snapshot(saved(catalog)) == before


def rows_in(db):
    return sum(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
               for table, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall())


def test_a_full_disk_leaves_nothing_behind(new_database, record_property):
    """The commit fails. No memory is ahead of the file, because there is none."""
    catalog = catalog_on(new_database())
    before, db = snapshot(saved(catalog)), catalog.database.connection
    record_property("rows before", rows_in(db))
    db.execute(f"PRAGMA max_page_count = {db.execute('PRAGMA page_count').fetchone()[0]}")
    with pytest.raises(sqlite3.OperationalError, match="full"):
        with catalog.desk("EQ-1001") as desk:
            for n in range(100):
                desk.request_later(BORROWER, at(9, 14), at(9, 17))
    record_property("rows after", rows_in(db))
    assert snapshot(saved(catalog)) == before
    db.execute("PRAGMA max_page_count = 100000")
    with catalog.desk("EQ-1001") as desk:
        desk.borrow_now(BORROWER, at(8, 12))
    assert saved(catalog).reservations[0].state is ReservationState.CONFIRMED


def test_opening_a_desk_without_changing_it_writes_nothing(new_database):
    catalog = catalog_on(new_database())
    changes = catalog.database.connection.total_changes
    for door in (catalog.desk, catalog.look):
        with door("EQ-1001"):
            pass
    assert catalog.database.connection.total_changes == changes


def test_two_programs_on_one_file_still_have_one_winner(new_file, eager):
    """The transaction protects the slot. The lock in Database only makes an orderly queue."""
    for _ in range(20):
        file = new_file()
        first = catalog_on(Database(file))
        second = catalog_later(file, FRIDAY_10AM)

        def borrow(catalog, who):
            with catalog.desk("EQ-1001") as desk:
                return desk.borrow_now(who, at(8, 12))
        results = at_once(*[lambda n=n: borrow((first, second)[n % 2], f"M-{200 + n}") for n in range(10)])
        assert sum(isinstance(r, Refused) for r in results) == 9
        assert len(saved(first).reservations) == 1


def test_begin_without_immediate_fails(new_file):
    """Both transactions read, both want to write: SQLite refuses the second at once, however long it may wait."""
    first, second = Database(new_file()), None
    second = Database(first.path)
    one, two = first.connection, second.connection
    for db in (one, two):
        db.execute("BEGIN")
        db.execute("SELECT * FROM items").fetchall()
    one.execute("INSERT INTO demo_clock VALUES ('x')")
    one.execute("COMMIT")
    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        two.execute("INSERT INTO demo_clock VALUES ('y')")
    two.execute("ROLLBACK")


# --- the file ------------------------------------------------------------------------------------

def test_the_file_and_its_companions_are_private(new_file):
    file = new_file()
    catalog_on(Database(file))
    files = list(file.parent.iterdir())
    assert {f.name.removeprefix(file.name) for f in files} == {"", "-wal", "-shm"}
    assert {stat.S_IMODE(f.stat().st_mode) for f in files} == {0o600}


@pytest.mark.parametrize("statement, says", [
    ("INSERT INTO loans SELECT item_id, 'L-2', 'R-2', picked_up_at, due_at, NULL, NULL, 'Active' FROM loans", "loans.item_id"),
    ("INSERT INTO loans SELECT item_id, 'L-2', 'R-1', picked_up_at, due_at, NULL, due_at, 'Returned' FROM loans",
     "loans.item_id, loans.reservation_id"),
    ("INSERT INTO members VALUES ('M-999', 'X', 'p101@x', '', '', '')", "members.email"),
    ("UPDATE items SET display_code = 'EQ-1001' WHERE id = 1002", "items.display_code"),
    ("DELETE FROM items WHERE id = 1002", "FOREIGN KEY"),
    ("UPDATE reservations SET borrower_id = 'M-999'", "FOREIGN KEY"),
    ("UPDATE reservations SET state = 'Expired'", "CHECK"),
    ("UPDATE reservations SET state = 'Perhaps'", "CHECK"),
    ("UPDATE items SET paused = 'no'", "cannot store TEXT value in INTEGER column")],
    ids=["a second open loan", "a second loan for one reservation", "an email used twice", "an item code used twice",
         "deleting an item", "a borrower without an account", "expired without a reason", "a state that does not exist",
         "a word for a number"])
def test_what_the_file_refuses_by_itself(new_database, statement, says, record_property):
    db = lent_out(new_database).connection
    with pytest.raises(sqlite3.IntegrityError) as refusal:
        record_property("changed rows", db.execute(statement).rowcount)         # only if it was not refused
    record_property("the refusal", str(refusal.value))
    assert re.search(says, str(refusal.value))


def lent_out(new_database):
    catalog = catalog_on(new_database(), 2)
    with catalog.desk("EQ-1001") as desk:
        desk.borrow_now(BORROWER, at(8, 12))
        desk.request_later(OTHER, at(9, 14), at(9, 17))
        desk.hand_over(OWNER, "R-1", "4821", "Good")
    return catalog.database


def test_the_file_does_not_see_a_double_booking(new_database):
    """BR-04 is kept by the desk and the transaction. The schema would accept this. Challenge 10 changes that."""
    db = lent_out(new_database).connection
    db.execute("UPDATE reservations SET state = 'Confirmed', pickup_code = '1', \"start\" = "
               "(SELECT \"start\" FROM reservations WHERE id = 'R-1') WHERE id = 'R-2'")


def test_a_file_of_another_version_is_refused(new_file):
    file = new_file()
    Database(file).connection.execute("PRAGMA user_version = 7")
    with pytest.raises(SystemExit, match="has schema 7, and this program knows 2"):
        Database(file)
