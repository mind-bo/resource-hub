"""Real replicas of both shards that are behind, paused or gone. Members see their own changes, and nobody waits for it."""
import json
import random
import socket
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import psycopg
import pytest

import lists
from clock import TestClock
from database import REST
from explain import explain, read, summary
from helpers import BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, counted_codes, in_shards, open_database, urls_of
from history import History
from log import Log, tracing
from main import build
from models import Member, TooBusy
from replica import Replica
from storage import insert, item_number, to_row
from test_api import RESERVE
from test_cache import PEOPLE, browser
from test_failures import Wire
from test_lists import pager, something_happens
from test_races import at_once
from truth import Truth
from web import MANY, SLOT, WINDOW, Person, cache_of, demo_app, every_page, running

EVER = float("inf")                 # as far behind as it likes, so that only the member's own number protects them


class Forgetful(Replica):
    """The fault: it never asks whether the replica has this member's own changes."""
    def _why_not(self, there):
        return super()._why_not(there and there | {"has_own": True})


class Trusting(Replica):
    """The fault: it says that every answer is complete, so the cache keeps old ones under a new version."""
    def read(self, who, make):
        return super().read(who, make)[0], True


def replicas_of(replica, url) -> list[str]:
    return [replica.of(one) for one in urls_of(url)[1:]]


def become(app, kind) -> None:
    for shard in app.state.lists.shards:
        shard.__class__ = kind


def drills(app) -> Replica:
    """The shard of EQ-1001, with its replica."""
    return app.state.lists.shards[1]


@pytest.fixture
def two(new_url, replica):
    """Two copies of the program with two shards and a replica of each."""
    def make(kind=Replica, may_lag=EVER, count=2, **more):
        url = new_url()
        apps = [demo_app(url, replica_urls=replicas_of(replica, url), may_lag=may_lag, **more) for _ in range(count)]
        from_the_shards(apps[0])
        for app in apps:
            become(app, kind)
        replica.catch_up()
        return apps
    yield make


def from_the_shards(app):
    """As if the history were being made again: until it is there, activity comes from the shards and their replicas. See test_events.py for the rest."""
    History(app.state.catalog.shards.people).clear()


def names(person, path="/api/items") -> list[str]:
    return [line["name"] for line in every_page(person, path)]


# --- the "done when" ------------------------------------------------------------------------------------

def a_new_booking(two, replica, kind):
    """The replica is 5 seconds behind. Ben books at one copy, and at once asks the other. Is his booking there, in every list,
    for the next 6 seconds? And when does Cal see it?"""
    a, b = two(kind)
    with running(a) as here, running(b) as there:
        ana, ben, cal = Person(here, "ana@example.com"), Person(here, "ben@example.com"), Person(there, "cal@example.com")
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        ana.post("/api/items/EQ-1001/steps/borrow-now-on")
        ben_there = Person(there, "ben@example.com")
        replica.catch_up()
        replica.stay_behind(5)
        free = "/api/items?available_now=true&name=drill"
        ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-08T09:00", "end": "2027-01-08T18:00"})
        assert ben.post(RESERVE, {"kind": "Borrow now", "end": "2027-01-08T12:00"}).json()["state"] == "Confirmed"
        began, missed, looks, cal_saw = time.monotonic(), 0, 0, None
        assert cal.post(RESERVE, {"kind": "Borrow now", "end": "2027-01-08T12:00"}).status_code == 409      # what is old never decides
        while time.monotonic() < began + 6:
            for person in (ben, ben_there):
                what = [line["what"] for line in person.get("/api/activity").json()["lines"]]
                missed += "borrowed now" not in str(what)
                missed += "borrowed now" not in str(person.get("/api/items/EQ-1001/activity").json())
                missed += person.get("/api/borrowing").json() == []
                looks += 3
            if cal_saw is None and "borrowed now" in str(replica_says(b, BORROWER)):
                cal_saw = time.monotonic() - began
        return missed, looks, cal_saw


def replica_says(app, who):
    return drills(app).replica.activity(who)


def test_with_the_replica_5_seconds_behind_ben_sees_his_booking_right_away(two, replica):
    missed, _, arrived = a_new_booking(two, replica, Replica)
    assert missed == 0 and 4.5 < arrived < 5.8
    print(f"\nThe booking reached the replica after {arrived:.1f} seconds")


def test_that_test_without_the_number(two, replica, record_property):
    missed, looks, _ = a_new_booking(two, replica, Forgetful)
    record_property("answers with the booking", f"{looks - missed} of {looks}")
    assert missed > 10


def test_every_kind_of_own_change_shows_at_once_while_the_replica_stands_still(two, replica, record_property):
    a, b = two()
    with running(a) as here, running(b) as there:
        ana, ben, cal = [Person(here, f"{n}@example.com") for n in ("ana", "ben", "cal")]
        ana_there, ben_there = Person(there, "ana@example.com"), Person(there, "ben@example.com")
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        before = names(cal)
        replica.catch_up()
        replica.pause()
        own, others = [], []        # change by change: what the member sees, and what somebody gets whom the replica answers
        see = lambda member, stranger: (own.append(member), others.append(stranger))
        alone = lambda: (replica.resume(), replica.catch_up(), replica.pause())         # else a change is noticed only because of the one before it

        ana.send("PATCH", "/api/items/EQ-1001", {"name": "Hammer drill"})
        stranger = names(cal) != before                                 # a stranger may see what was
        see("Hammer drill" in names(ana) and "Hammer drill" in names(ana_there), stranger)
        alone()
        ana.post("/api/items", {k: str(v) if k == "time_zone" else v for k, v in DRILL.items()} | {"name": "Kayak"})
        stranger = "Kayak" in names(cal)
        see("Kayak" in names(ana) and "Kayak" in names(ana_there), stranger)
        ben.post(RESERVE, SLOT)
        see("requested" in str(ben_there.get("/api/activity").json()), "requested" in str(replica_says(b, BORROWER)))
        alone()
        ben.post(f"{RESERVE}/R-1/withdraw")
        see([line["id"] for line in ben_there.get("/api/past").json()["lines"]] == ["R-1"], drills(b).replica.past(BORROWER) != [])
        alone()
        ben.send("PATCH", "/api/me", {"name": "Benedict", "general_area": "Ann Arbor, MI"})
        renamed = {line["who"] for line in ben_there.get("/api/activity").json()["lines"]} == {"Benedict"}
        see(renamed, "Benedict" in str(replica_says(b, BORROWER)))                      # names are in people, which has no replica
        record_property("changes", len(own))
        record_property("seen by the member", sum(own))
        record_property("seen by a stranger", sum(others))
        for _ in range(3):
            assert ben.post(RESERVE, SLOT | {"end": "2027-01-20T17:00"}).status_code == 409
        assert own == [True] * 5 and others == [False] * 5


def test_what_a_stranger_makes_from_an_old_replica_is_not_kept_for_the_owner(two, replica, record_property):
    """Cal searches after Ana's change, under the new version. The replica is behind, then it catches up, and Ana looks."""
    def last_name(kind):
        [app] = two(kind, count=1)
        with running(app) as address:
            ana, cal = Person(address, "ana@example.com"), Person(address, "cal@example.com")
            replica.catch_up()
            replica.pause()
            ana.send("PATCH", "/api/items/EQ-1001", {"name": "Hammer drill"})
            assert "Hammer drill" not in names(cal)
            replica.resume()
            replica.catch_up()
            return names(ana)[0]
    found = last_name(Replica)
    record_property("Ana finds", found)
    assert found == "Hammer drill"
    found = last_name(Trusting)
    record_property("Ana finds, if everything is kept", found)
    assert found == "Cordless power drill"


# --- how old may it be? -----------------------------------------------------------------------------------

@pytest.mark.parametrize("behind", [0, 2, 5])
def test_nobody_reads_a_search_that_is_5_seconds_old(two, replica, behind, record_property):
    """QR-05. Ana numbers her changes, a few every second. How long after its successor was committed is a number still shown?"""
    a, b = two(may_lag=4)
    done, oldest, over = [time.monotonic()], [0.0], time.monotonic() + 9
    with running(a) as here, running(b) as there:
        ana, *readers = [Person(address, f"{n}@example.com") for n, address in [("ana", here), ("cal", here), ("cal", there), ("ben", there)]]
        replica.stay_behind(behind)

        def write():
            while time.monotonic() < over:
                assert ana.send("PATCH", "/api/items/EQ-1001", {"condition_notes": str(len(done))}).status_code == 200
                done.append(time.monotonic())
                time.sleep(0.2)

        def look(person):
            while time.monotonic() < over:
                notes = person.get("/api/items", name="drill").json()["lines"][0]["condition_notes"]
                now, seen = time.monotonic(), 0 if notes == "Good" else int(notes)
                if seen + 1 < len(done):
                    oldest[0] = max(oldest[0], now - done[seen + 1])
                time.sleep(0.01)
        at_once(write, *[lambda p=p: look(p) for p in readers])
    record_property("oldest answer in seconds", f"{oldest[0]:.1f}")
    assert oldest[0] < (4.5 if behind else 1.5) and (behind != 2 or oldest[0] > 1.5)


def test_too_far_behind_and_the_main_one_reads_again(two, replica, record_property, tmp_path):
    [app] = two(may_lag=0.5, count=1)
    read = drills(app).read
    with app.state.catalog.desk("EQ-1001", OWNER) as desk:
        desk.edit(OWNER, name="Old")
    replica.catch_up()
    replica.pause()
    with app.state.catalog.desk("EQ-1001", OWNER) as desk:
        desk.edit(OWNER, name="New")
    first = lambda lists: lists.search(lists_filters(), "")[0]["name"]
    assert read(OTHER, first) == ("Old", False) and read(OWNER, first) == ("New", True)
    time.sleep(0.6)
    with tracing(Log(tmp_path / "x.log")):
        assert read(OTHER, first) == ("New", True)
    [line] = [line for line in map(json.loads, (tmp_path / "x.log").read_text().splitlines()) if line["event"] == "read"]
    record_property("read from", line["where"])
    record_property("why", line["why"])
    assert (line["where"], line["why"]) == ("main", "too old")
    replica.resume()
    replica.catch_up()
    assert read(OTHER, first) == ("New", True)


def lists_filters():
    return lists.Filters()


def test_a_quiet_product_does_not_make_the_replica_look_old(two, replica):
    """Nothing was committed for a while, and the replica has all of it. Its last commit is old, and it is not."""
    [app] = two(may_lag=0.5, count=1)
    replica.catch_up()
    time.sleep(0.8)
    asked = []
    drills(app).read(OTHER, lambda lists: asked.append(lists is drills(app).replica))
    assert asked == [True]


def test_an_item_that_is_not_there_yet_is_not_a_no(two, replica):
    [app] = two(count=1)
    with running(app) as address:
        ana, cal = Person(address, "ana@example.com"), Person(address, "cal@example.com")
        replica.catch_up()
        replica.pause()
        code = ana.post("/api/items", {k: str(v) if k == "time_zone" else v for k, v in DRILL.items()}).json()["code"]
        assert cal.get(f"/api/items/{code}/activity").status_code == 200
        assert cal.get("/api/items/EQ-9999/activity").status_code == 404


# --- anything may happen, in any order -----------------------------------------------------------------------

@pytest.fixture
def world(new_database, replica):
    def make(kind=Replica, items=3):
        shards = new_database()
        with shards.people.writing() as db:
            for n, id in enumerate(PEOPLE):
                insert(db, "members", to_row(Member(id, f"P{n}", f"{id}@example.com", ["Ann Arbor, MI", "Chicago, IL"][n % 2], "no:password")))
        app = build(shards, TestClock(FRIDAY_10AM), counted_codes(4821), "op", cache_url=cache_of(shards.people.url), most_requests=MANY,
                    replica_urls=replicas_of(replica, shards.people.url), may_lag=EVER)
        become(app, kind)
        from_the_shards(app)
        catalog = app.state.catalog
        for _ in range(items):
            with catalog.desk(catalog.list_item(OWNER, **DRILL), OWNER) as desk:
                desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=300))
        replica.catch_up()
        return app, catalog, Truth(catalog, app.state.members)
    return make


def compare(app, catalog, truth, replica, dice, steps):
    """After each step, every member's list holds all that they did themselves, and its lines from one shard are what was right
    there at some moment since the replica stopped. Two shards may be at two moments. Returns how many lists were compared,
    how many of them were old, and how many wrong."""
    ask, compared, old, paused = pager(app), 0, 0, False
    paths = {"/api/activity": truth.activity, "/api/past": truth.past, "/api/items": lambda who: [
        line | {"mine": who == OWNER} for line in truth.search(lists.Filters(), app.state.members.get(who).general_area.casefold())]}
    now = lambda: {(path, who): right(who) for path, right in paths.items() for who in (OWNER, BORROWER, OTHER)}
    wrong, moments, theirs = [], [now()], {}                 # theirs: who, shard -> the moment of their own last change there
    numbers = lambda who: [shard.ask("SELECT last FROM counters WHERE name = %s", [f"changes of {who}"]) for shard in catalog.shards.shards]
    of_shard = lambda rows, n: [row for row in rows if item_number(row.get("item") or row["code"]) % 2 == n]
    for _ in range(steps):
        if dice.random() < 0.15:
            replica.resume() if paused else replica.pause()
            paused = not paused
            if not paused:
                replica.catch_up()
                moments, theirs = moments[-1:], {}
        who = dice.choice([OWNER, BORROWER, OTHER])
        before = numbers(who)
        real, catalog.desk = catalog.desk, lambda code: real(code, who)
        try:
            something_happens(catalog, dice)
        finally:
            del catalog.desk
        moments.append(now())
        theirs |= {(who, n): len(moments) - 1 for n, number in enumerate(numbers(who)) if number != before[n]}
        if not paused:
            replica.catch_up()
            moments, theirs = moments[-1:], {}
        for (path, reader), right in dice.sample(list(moments[-1].items()), 5):
            shown = ask(reader, path)
            possible = [[of_shard(moment[path, reader], n) for moment in moments[theirs.get((reader, n), 0):]] for n in (0, 1)]
            if any(of_shard(shown, n) not in possible[n] for n in (0, 1)):
                wrong.append((path, reader))
            assert len(shown) == sum(len(of_shard(shown, n)) for n in (0, 1))
            compared, old = compared + 1, old + (shown != right)
    assert wrong == []
    return compared, old, len(wrong)


@pytest.mark.parametrize("seed", range(4))
def test_random_changes_and_a_replica_that_stops_and_goes(world, replica, seed, record_property):
    compared, old, missing = compare(*world(), replica, random.Random(seed), 150)
    record_property("lists compared", compared)
    record_property("of these behind", old)
    record_property("own changes missing", missing)
    assert old > 5


@pytest.mark.parametrize("fault", [Forgetful, Trusting])
def test_that_test_notices(world, replica, fault):
    with pytest.raises(AssertionError):
        for seed in range(4):
            compare(*world(fault), replica, random.Random(seed), 150)


def test_a_walk_that_changes_between_the_two(world, replica, monkeypatch, record_property):
    """Page 1 from the replica, page 2 from the main one, and back. Nothing twice, and only what is new may be missing."""
    monkeypatch.setattr(lists, "PAGE", 3)
    app, catalog, _ = world(items=20)
    get, dice, counted = browser(app), random.Random(3), Counter()
    for shard in app.state.lists.shards:
        shard._why_not = lambda there: dice.choice([None, "too old"])
    for walk in range(4):
        there = set(catalog.codes())
        replica.catch_up()
        replica.pause()
        for path in ("/api/items", "/api/activity"):
            shown, after = [], None
            while True:
                page = get(OWNER, path, {"after": after} if after else {})
                shown += [line["code"] if path == "/api/items" else str(line) for line in page["lines"]]
                if (after := page["next"]) is None:
                    break
                if dice.random() < 0.3:
                    code = catalog.list_item(OWNER, **DRILL)
                    with catalog.desk(dice.choice(sorted(there)), OWNER) as desk:
                        desk.edit(OWNER, condition_notes=str(walk) + code)
            assert len(shown) == len(set(shown)) or path == "/api/activity"
            if path == "/api/items":
                assert there <= set(shown)
                counted["lines"] += len(shown)
                counted["twice"] += len(shown) - len(set(shown))
                counted["missing"] += len(there - set(shown))
        replica.resume()
    for name in ("lines", "twice", "missing"):
        record_property(name, counted[name])


# --- the number --------------------------------------------------------------------------------------------------

def test_the_number_goes_up_with_the_change_or_not_at_all(new_database):
    from helpers import catalog_on
    catalog = catalog_on(new_database())
    number = lambda who: sum(row["last"] for row in in_shards(catalog, "SELECT last FROM counters WHERE name = %s", [f"changes of {who}"]))
    before = number(OWNER)
    with catalog.desk("EQ-1001", OWNER) as desk:
        desk.edit(OWNER, name="New")
    assert number(OWNER) == before + 1
    with catalog.desk("EQ-1001", OWNER):
        pass                                                    # nothing changed, so nothing to wait for
    with pytest.raises(ZeroDivisionError), catalog.desk("EQ-1001", OWNER) as desk:
        desk.edit(OWNER, name="Never")
        1 / 0
    assert number(OWNER) == before + 1 and number(BORROWER) == 0


def test_a_deadline_that_opening_a_list_saves_is_in_that_list(two, replica):
    """Ben opens Past after a day without an answer. His own request saves the end of R-1, and the replica cannot have it."""
    [app] = two(count=1)
    with running(app) as address:
        ana, ben = Person(address, "ana@example.com"), Person(address, "ben@example.com")
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        ben.post(RESERVE, SLOT)
        replica.catch_up()
        replica.pause()
        app.state.catalog.clock.advance(timedelta(hours=24))
        assert [line["state"] for line in ben.get("/api/past").json()["lines"]] == ["Expired"]


def test_many_changes_of_one_member_at_once_wait_for_each_other_and_never_in_a_circle(new_url, record_property):
    """Ana and Ben change 20 items at two copies, and both get notices for each. No deadlock, and every change is counted."""
    url = new_url()
    apps = [demo_app(url) for _ in range(2)]
    catalogs = [app.state.catalog for app in apps]
    codes = []
    for n in range(20):
        owner, codes = (OWNER, BORROWER)[n % 2], [*codes, catalogs[0].list_item((OWNER, BORROWER)[n % 2], **DRILL)]
        with catalogs[0].desk(codes[-1], owner) as desk:
            desk.add_window(owner, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=30))
            desk.set_borrow_now(owner, True)
    total = lambda: sum(row["last"] for row in in_shards(catalogs[0], "SELECT last FROM counters WHERE name LIKE 'changes of %%'", {}))
    before = total()

    def act(n):
        code, owner, borrower = codes[n % 20], *((OWNER, BORROWER), (BORROWER, OWNER))[n % 2]
        for _ in range(10):
            with catalogs[n % 4 // 2].desk(code, borrower) as desk:
                r = desk.borrow_now(borrower, at(8, 12))
            with catalogs[n % 4 // 2].desk(code, borrower) as desk:
                desk.cancel(borrower, r.id)
    with ThreadPoolExecutor(20) as threads:
        list(threads.map(act, range(20)))
    record_property("changes", 400)
    record_property("counted", int(total() - before))
    assert total() == before + 400


# --- the main one is away -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("lost", ["every main one", "only people"])
def test_a_copy_that_reaches_only_the_replica_says_so(new_url, replica, tmp_path, record_property, lost):
    """One copy loses its line to the main databases, or only to people, and still has one to the replicas. It must not answer
    from there: it cannot know who asks, and not what this member did last."""
    url = new_url()
    line = Wire(url)
    shards = open_database(line.url, shard_urls=urls_of(url)[1:] if lost == "only people" else None, patience=1)
    cut = demo_app(url, shards=shards, replica_urls=replicas_of(replica, url), may_lag=EVER, log=tmp_path / "x.log")
    paths = ["/api/items", "/api/items/EQ-1001", "/api/items/EQ-1001/activity", "/api/activity", "/api/past", "/api/me"]
    with running(cut) as here, running(demo_app(url, replica_urls=replicas_of(replica, url), may_lag=EVER)) as there:
        replica.catch_up()
        ben = Person(here, "ben@example.com")
        ben_there = Person(there, "ben@example.com")
        assert {ben.get(path).status_code for path in paths} == {200}
        line.cut = "now"
        answers = [ben.get(path) for path in paths]
        record_property("answers", ", ".join(sorted({f"{answer.status_code}: {answer.json()['refused']}" for answer in answers})))
        assert {answer.status_code for answer in answers} == {503} and "cannot reach its data" in answers[0].json()["refused"]
        assert any(shard.replica.activity(BORROWER) for shard in cut.state.lists.shards)       # the replicas would have answered
        assert ben.get("/").status_code == 200                                      # the files of the page come
        others = {ben_there.get(path).status_code for path in paths}
        record_property("answers of the other copy meanwhile", ", ".join(map(str, others)))
        assert others == {200}
        line.cut = None
        back = time.monotonic()
        while {ben.get(path).status_code for path in paths} != {200}:               # until each breaker has rested, and one request tried
            assert time.monotonic() - back < REST + 2
            time.sleep(0.1)
        after = {ben.get(path).status_code for path in paths}                       # still signed in, and nothing was started again
        record_property("answers when the line is back", ", ".join(map(str, after)))
        assert after == {200}


# --- the replica is away ------------------------------------------------------------------------------------------

@pytest.fixture
def deaf():
    with socket.create_server(("127.0.0.1", 0), backlog=200) as door:
        yield f"postgresql://x:y@127.0.0.1:{door.getsockname()[1]}/x"


@pytest.mark.parametrize("fault", ["stopped", "hanging"])
def test_replicas_that_do_not_answer_cost_one_request_half_a_second_each(new_url, deaf, fault, monkeypatch, tmp_path):
    monkeypatch.setattr("database.REST", 2)
    app = demo_app(new_url(), replica_urls=[deaf if fault == "hanging" else "postgresql://x:y@127.0.0.1:1/x"] * 2, log=tmp_path / "x.log")
    with running(app) as address:
        cal, times, over = Person(address, "cal@example.com"), [], time.monotonic() + 7
        cal.get("/api/past")                                    # the first ones to notice

        def look():
            while time.monotonic() < over:
                began = time.monotonic()
                assert cal.get("/api/past").status_code == 200
                times.append(time.monotonic() - began)
        at_once(*[look] * 4)                                    # one less than may search at once: a place comes back a moment late
    slow = [t for t in times if t > 0.4]
    assert max(times) < 1.5 and len(slow) <= 6 and len(times) > 100
    assert summary(list(read(tmp_path / "x.log"))).count("(away)") == 1


def test_a_replica_that_freezes_during_a_question(two, replica, follower):
    """It took the question and never answers. Two seconds later the main one does, and the broken line is not used again."""
    [app] = two(count=1)
    freezes = lambda lists: lists.database.ask("SELECT 7 AS n FROM (SELECT pg_sleep(CASE WHEN pg_is_in_recovery() THEN 5 ELSE 0 END)) x")
    who_answers = lambda: drills(app).read(OTHER, lambda lists: lists.database.ask("SELECT pg_is_in_recovery() AS r"))[0][0]["r"]
    began = time.monotonic()
    assert drills(app).read(OTHER, freezes) == ([{"n": 7}], True)
    assert 1.9 < time.monotonic() - began < 2.4 and drills(app).replica.database.breaker.open
    assert not who_answers()                                                # the main one, at once
    drills(app).replica.database.breaker.again_at = 0
    assert who_answers() and not drills(app).replica.database.breaker.open


def test_a_question_that_is_too_slow_for_the_replica_is_not_asked_again_at_the_main_one(two, replica):
    """The replica is well and says so: it gives the question up after a second. The main one has the same data, and would take as long."""
    [app] = two(count=1)
    asked = []

    def slow(lists):
        asked.append(lists)
        with lists.database.reading() as db:
            db.execute("SELECT pg_sleep(5)")
    with pytest.raises(TooBusy):
        drills(app).read(OTHER, slow)
    assert asked == [drills(app).replica] and not drills(app).replica.database.breaker.open


def test_a_question_that_the_replica_gives_up(two, replica, tmp_path):
    """The main one throws away old rows that a question at the replica still reads. After a while, the replica prefers to follow."""
    [app] = two(count=1)
    database = app.state.catalog.shards.shards[1]
    with psycopg.connect(f"{replica.address}/postgres", autocommit=True) as db:
        db.execute("ALTER SYSTEM SET max_standby_streaming_delay = 0")
        db.execute("SELECT pg_reload_conf()")
    replica.catch_up()

    def throw_away():
        with database.connection() as db:
            db.execute("UPDATE items SET description = 'x'")
            db.execute("VACUUM items")

    def question(lists):
        with lists.database.reading() as db:
            seen = db.execute("SELECT count(*) AS n FROM items").fetchall()
            if lists is drills(app).replica:
                threading.Timer(0.1, throw_away).start()
                db.execute("SELECT pg_sleep(0.8)")
            return seen
    try:
        with tracing(Log(tmp_path / "x.log")) as id:
            answer, complete = drills(app).read(OTHER, question)
        assert answer == [{"n": 1}] and complete and not drills(app).replica.database.breaker.open
        assert "read from shard 2 itself, because its replica gave up on the question" in explain(list(read(tmp_path / "x.log")), id)
    finally:
        with psycopg.connect(f"{replica.address}/postgres", autocommit=True) as db:
            db.execute("ALTER SYSTEM RESET max_standby_streaming_delay")
            db.execute("SELECT pg_reload_conf()")


def test_nobody_can_write_to_the_replica(two, replica):
    [app] = two(count=1)
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        drills(app).replica.database.ask("UPDATE items SET name = 'x' RETURNING id")


def test_without_a_replica_the_main_one_reads_everything(app):
    assert drills(app).read(OTHER, lambda lists: lists is drills(app).main) == (True, True)
