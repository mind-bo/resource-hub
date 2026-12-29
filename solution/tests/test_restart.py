"""The program ends and starts again on the same database. What is remembered, and what time does to it."""
import os
import random
import re
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import timedelta

import psycopg
import pytest
from psycopg.errors import IntegrityError

from clock import TestClock
from database import ShardDatabase
from explain import read
from helpers import (ALL_COMMANDS, BORROWER, DETROIT, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, counted_codes, in_queue, in_shards, open_database, pass_on, saved,
                     snapshot, urls_of, work_off, worker_of)
from log import Log
from main import check_kind
from models import Refused, ReservationState
from shards import BUCKETS
from test_api import RESERVE, book, lend
from test_races import at_once
from text import show_time
from web import HERE, SLOT, WINDOW, Person, cache_of, demo_app, running

SCREENS = ["/api/me", "/api/items", "/api/items/EQ-1001", "/api/items/EQ-1002", "/api/items/EQ-1001/activity",
           "/api/borrowing", "/api/equipment", "/api/requests", "/api/activity", "/api/past", "/api/notifications", "/api/demo"]


@contextmanager
def started(url, *cookies):
    """The program on this database, with people who are still signed in from last time."""
    app = demo_app(url)
    with running(app) as address:
        people = [Person(address) for _ in cookies]
        for person, cookie in zip(people, cookies):
            person.web.cookies.set("session", cookie)
        yield app, people


@pytest.fixture
def first_run(new_url):
    """run(act) starts the program, lets Ana, Ben and Cal act, and stops it. Returns the address of the database and their cookies."""
    def run(act):
        url = new_url()
        with running(demo_app(url)) as address:
            people = [Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal")]
            people[0].post("/api/items/EQ-1001/windows", WINDOW)
            cookies = [person.web.cookies["session"] for person in people]
            act(*people)
            return url, cookies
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
        read_all(cal)
        before.extend([person.get(screen).json() for person in (ana, ben, cal) for screen in SCREENS])

    url, cookies = first_run(act)
    with started(url, *cookies) as (_, people):
        after = [person.get(screen).json() for person in people for screen in SCREENS]
        record_property("answers compared", len(after))
        record_property("different", sum(now != then for now, then in zip(after, before, strict=True)))
        assert after == before
        assert people[0].post("/api/members", {"name": "D", "email": "ben@example.com", "password": "12345678",
                                               "general_area": "X"}).status_code == 409


def test_the_same_key_gives_the_first_answer_after_a_restart(first_run, record_property):
    answers = []
    url, cookies = first_run(lambda ana, ben, cal: answers.append(ben.post(RESERVE, SLOT, key="k").text))
    with started(url, *cookies) as (_, (ana, ben, cal)):
        again = ben.post(RESERVE, SLOT, key="k")
        record_property("the answer", f"{again.status_code}, {again.json()['id']} {again.json()['state']}")
        record_property("answers that differ from the first", int(again.text != answers[0]))
        assert again.text == answers[0]
        assert [r["id"] for r in ana.item()["reservations"]] == ["R-1"]


def test_signed_out_stays_signed_out(first_run):
    url, cookies = first_run(lambda ana, ben, cal: ben.send("DELETE", "/api/session"))
    with started(url, *cookies) as (_, (ana, ben, cal)):
        assert (ana.get("/api/me").status_code, ben.get("/api/me").status_code) == (200, 401)
    with psycopg.connect(url) as db:                                                    # only hashes are saved
        assert not {token for token, in db.execute("SELECT token_hash FROM sessions")} & set(cookies)


def test_the_demo_goes_on_where_it_stopped(first_run):
    url, cookies = first_run(book_and_wait)
    with started(url, *cookies) as (_, (ana, ben, cal)):
        assert ana.get("/api/demo").json()["now"] == "2027-01-09T14:00:00-05:00"
        assert len(ana.get("/api/items").json()["lines"]) == 2                       # not listed a second time
        slot = {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"}
        cal.post(RESERVE, slot)
        ana.post(f"{RESERVE}/R-2/approve")
        assert cal.get("/api/borrowing").json()[0]["reservations"][0]["pickup_code"] == "4822"


def read_all(person):
    """What a person's screen sends for "Mark these as read"."""
    lines = person.get("/api/notifications").json()["lines"]
    assert person.post("/api/notifications/read", {"shown": [{"item": n["item"], "id": n["id"]} for n in lines]}).status_code == 204


def book_and_wait(ana, ben, cal):
    book(ana, ben)
    ana.wait(28 * 60)


def test_deadlines_that_passed_while_the_program_was_off(new_url, record_property):
    """R-1 was Confirmed, R-2 Pending, and the program was off for three days."""
    url = new_url()
    catalog = catalog_on(open_database(url))
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
        desk.request_later(OTHER, at(10, 14), at(10, 17))
    catalog = catalog_later(url, at(11, 10))
    for when in ("only looked at", "saved"):
        desk = saved(catalog)
        record_property(f"times in the history, {when}", "; ".join(
            f"{e.record} {e.what}, {show_time(e.at, DETROIT)}" for e in desk.activity[-2:]))
        assert [(r.state, r.end_reason) for r in desk.reservations] == [("Expired", "pickup missed"),
                                                                        ("Expired", "approval timed out")]
        assert [(e.record, e.at) for e in desk.activity[-2:]] == [("R-2", at(9, 10)), ("R-1", at(9, 14, 30))]
        assert states_in(catalog) == (["Confirmed", "Pending"] if when == "only looked at" else ["Expired"] * 2)
        catalog.apply_deadlines()


def states_in(catalog):
    """What the database has for each reservation. A look at the desk would apply the deadlines to it."""
    return [row["state"] for row in in_shards(catalog, "SELECT state FROM reservations ORDER BY item_id, id")]


def catalog_later(url, now, kind=ShardDatabase):
    from catalog import Catalog
    return Catalog(open_database(url, kind), TestClock(now), lambda: "4821")


@pytest.mark.parametrize("seed", range(10))
def test_a_late_worker_never_changes_an_answer(new_url, seed):
    """The same commands, once with a worker after every step and once without any."""
    results = []
    for working in (True, False):
        dice, catalog, answers = random.Random(seed), catalog_on(open_database(new_url())), []
        worker = worker_of(catalog)
        for _ in range(150):
            catalog.clock.advance(timedelta(minutes=dice.choice([0, 10, 30, 60, 600, 3000])))
            if working:
                work_off(worker)
            answers.append(snapshot(saved(catalog)))
            command = ALL_COMMANDS[dice.choice(list(ALL_COMMANDS))]
            with catalog.desk("EQ-1001") as desk:
                try:
                    answers.append(repr(command(desk)))
                except Refused as refusal:
                    answers.append(str(refusal))
                for r in desk.reservations:             # nobody claimed a place for these. A worker would write this down
                    r.place = r.place or (f"before {r.id}" if desk.is_open(r) else None)
        results.append(answers)
    assert results[0] == results[1]


def test_a_worker_goes_on_when_one_item_fails(new_database, tmp_path, record_property):
    catalog = catalog_on(new_database(), 3)
    for code in catalog.codes():
        with catalog.desk(code) as desk:
            desk.request_later(BORROWER, at(9, 14), at(9, 17))
    pass_on(catalog)                                                    # the news of these requests are through
    tell, seen = catalog.remind, []

    def fail_on_the_second(desk):
        if desk.item.display_code == "EQ-1002":
            raise ZeroDivisionError
        if desk.item.display_code == "EQ-1003":
            seen.append(1)
        return tell(desk)
    catalog.remind = fail_on_the_second
    catalog.clock.advance(timedelta(days=2))
    work_off(worker_of(catalog, log=(log := Log(tmp_path / "x.log"))))
    assert seen                                                         # its job, and then the news of what the job did
    assert [(job["item_id"], job["error"]) for job in in_queue(catalog) if job["kind"] == "look"] == [(1002, "ZeroDivisionError")]
    lines = list(read(log.path))
    broken = next(n for n, line in enumerate(lines) if line["event"] == "failed")
    assert lines[broken]["error"] == "ZeroDivisionError"
    assert [line.get("item") for line in lines[broken - 2:broken]] == ["EQ-1002", None]     # loaded, undone, failed
    assert len({line["id"] for line in lines}) >= 3                     # each job has an ID of its own
    done = []
    for shard in catalog.shards.shards:
        with shard.writing() as db:
            db.execute("SELECT * FROM items FOR UPDATE")        # its turn comes when the third is saved
            done += [row["display_code"] for row in db.execute("SELECT display_code FROM items JOIN reservations ON item_id = items.id"
                                                               " WHERE reservations.state = 'Expired' ORDER BY display_code")]
    record_property("items finished", ", ".join(done))
    assert done == ["EQ-1001", "EQ-1003"]


def test_the_worker_begins_with_what_is_due(new_url, tmp_path, record_property):
    """The real worker.py. The request ran out while it was off, and nobody asks for anything."""
    url = new_url()
    app = demo_app(url)
    with app.state.catalog.desk("EQ-1001") as desk:
        desk.add_window("M-101", at(9, 9), at(9, 18))
        desk.request_later("M-102", at(9, 14), at(9, 17))
    app.state.catalog.clock.advance(timedelta(days=3))
    assert states_in(app.state.catalog) == ["Pending"]
    worker = subprocess.Popen([sys.executable, HERE / "worker.py", "--demo"], cwd=tmp_path, stdout=subprocess.DEVNULL,
                              env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "CACHE_URL": cache_of(url)})
    try:
        for _ in range(100):
            if (states := states_in(app.state.catalog)) == ["Expired"]:
                break
            time.sleep(0.1)
    finally:
        worker.kill()
        worker.wait()
    record_property("R-1 in the database", ", ".join(states))
    assert states == ["Expired"]


def test_a_demo_never_becomes_the_real_product(new_url):
    shards = open_database(url := new_url())
    check_kind(shards.people, demo=False)                       # empty: it may become either
    demo_app(url)
    check_kind(shards.people, demo=True)
    with pytest.raises(SystemExit, match="holds a demo"):
        check_kind(shards.people, demo=False)
    with shards.people.writing() as db:
        db.execute("DELETE FROM demo_clock")
    with pytest.raises(SystemExit, match="holds real data"):
        check_kind(shards.people, demo=True)


# --- transactions ------------------------------------------------------------------------------

def test_an_unexpected_error_leaves_nothing_behind(new_database):
    catalog = catalog_on(new_database())
    before = snapshot(saved(catalog))
    with pytest.raises(ZeroDivisionError):
        with catalog.desk("EQ-1001") as desk:
            desk.borrow_now(BORROWER, at(8, 12))
            1 / 0
    assert snapshot(saved(catalog)) == before


def test_opening_a_desk_without_changing_it_writes_nothing(new_database):
    catalog = catalog_on(new_database())
    with catalog.shards.where[1001 % BUCKETS].connection() as db:       # this thread keeps it, so every row it writes is counted here
        before = db.written
        for door in (catalog.desk, catalog.look):
            with door("EQ-1001"):
                pass
        assert db.written == before


def test_three_copies_on_one_database_have_one_winner(new_url, eager):
    """Three catalogs with a pool of their own, as in three programs."""
    for _ in range(20):
        url = new_url()
        first = catalog_on(open_database(url))
        copies = first, catalog_later(url, FRIDAY_10AM), catalog_later(url, FRIDAY_10AM)

        def borrow(catalog, who):
            with catalog.desk("EQ-1001") as desk:
                return desk.borrow_now(who, at(8, 12))
        results = at_once(*[lambda n=n: borrow(copies[n % 3], f"M-{200 + n}") for n in range(12)])
        assert sum(isinstance(r, Refused) for r in results) == 11
        assert len(saved(first).reservations) == 1


# --- what the database refuses by itself -----------------------------------------------------------

@pytest.mark.parametrize("statement, says", [
    ("INSERT INTO loans SELECT item_id, 'L-2', 'R-2', picked_up_at, due_at, NULL, NULL, 'Active' FROM loans", "one_open_loan"),
    ("INSERT INTO loans SELECT item_id, 'L-2', 'R-1', picked_up_at, due_at, NULL, due_at, 'Returned' FROM loans",
     "loans_item_id_reservation_id_key"),
    ("UPDATE items SET display_code = 'EQ-1001' WHERE id = 1003", "items_display_code_key"),
    ("DELETE FROM items WHERE id = 1003", "foreign key"),
    ("INSERT INTO buckets VALUES (1)", "buckets_pkey"),
    ("UPDATE reservations SET state = 'Expired'", "check constraint"),
    ("UPDATE reservations SET state = 'Perhaps'", "check constraint"),
    ("UPDATE reservations SET state = 'Confirmed', pickup_code = '1', \"start\" ="
     " (SELECT \"start\" FROM reservations WHERE id = 'R-1') WHERE id = 'R-2'", "one_promise_at_a_time")],
    ids=["a second open loan", "a second loan for one reservation", "an item code used twice", "deleting an item",
         "a bucket that is there already", "expired without a reason", "a state that does not exist",
         "a second promise for the same time"])
def test_what_the_database_refuses_by_itself(new_database, statement, says, record_property):
    database = lent_out(new_database)
    with database.connection() as db, pytest.raises(IntegrityError) as refusal:
        record_property("changed rows", db.execute(statement).rowcount)         # only if it was not refused
    record_property("the refusal", str(refusal.value).splitlines()[0])
    assert re.search(says, str(refusal.value))


def test_no_email_twice(new_database):
    people = catalog_on(new_database(), 0).shards.people
    with people.connection() as db, pytest.raises(IntegrityError, match="members_email_key"):
        db.execute("INSERT INTO members VALUES ('M-999', 'X', 'p101@x', '', '', '')")


def lent_out(new_database):
    """The shard of the drill, which has EQ-1001 and EQ-1003."""
    catalog = catalog_on(new_database(), 3)
    with catalog.desk("EQ-1001") as desk:
        desk.borrow_now(BORROWER, at(8, 12))
        desk.request_later(OTHER, at(9, 14), at(9, 17))
        desk.hand_over(OWNER, "R-1", "4821", "Good")
    return catalog.shards.where[1001 % BUCKETS]
