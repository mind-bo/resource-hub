"""The way of the events, with a real Kafka: nothing is lost, repeats do no harm, and what was made from them can be made again."""
import json
import os
import random
import signal
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from itertools import count, zip_longest
from pathlib import Path

import psycopg
import pytest

import add_events
import announcer
import move_items
import rebuild_views
import topic
from announcer import Announcer
from clock import DemoClock
from database import Unreachable
from events import Event
from explain import explain, read
from helpers import (BORROWER, FRIDAY_10AM, OTHER, OWNER, at, builder_of, catalog_on, change_all, in_queue, in_shards, lists_of, move_or_finish, notifier_of, open_database,
                     pass_on, saved, urls_of, views_on, views_url, work_off, worker_of)
from history import History
from leader import Lease
from lists import PAGE
from log import Log
from models import Refused
from reader import Reader
from shards import BUCKETS
from test_api import LADDER
from test_lists import something_happens
from test_shards import check_places, everything
from topic import Topic
from web import SLOT, WINDOW, Person, cache_of, demo_app, running
from workflow import Workflow

HERE = Path(__file__).parent
NUMBERS = count(1)
GO_ON = threading.Event()               # never set: nobody stops
QUICK = {"session.timeout.ms": 1000, "heartbeat.interval.ms": 300}


@pytest.fixture
def new_topic(kafka):
    def new_topic() -> Topic:
        there = Topic(kafka[0], f"events-{next(NUMBERS)}", **QUICK)
        there.wait_for(GO_ON)
        return there
    return new_topic


@pytest.fixture
def there(new_topic):
    return new_topic()


def ready(url, items=4):
    catalog = catalog_on(open_database(url), items)
    catalog.remind, catalog.clock = lambda desk: notifier_of(catalog).reminders(desk), DemoClock(catalog.shards.people, FRIDAY_10AM)
    return catalog


@pytest.fixture
def catalog(new_url):
    return ready(new_url())


def booked(catalog, code="EQ-1001"):
    with catalog.desk(code, BORROWER) as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))
    with catalog.desk(code, OWNER) as desk:
        desk.approve(OWNER, "R-1")


def yes() -> bool:
    return True


def announcer_of(catalog, there, holder="the test", log=None) -> Announcer:
    """With its own connection to Kafka, as in a process of its own."""
    return Announcer(catalog.shards, Topic(there.settings["bootstrap.servers"], there.name, **{"socket.timeout.ms": there.settings["socket.timeout.ms"]}), Lease(catalog.shards.people, there.name, holder), log)


@contextmanager
def leading(catalog, there, log=None):
    """An announcer that leads, without a loop. The test says when it works. In test_leader.py there are several."""
    one = Announcer(catalog.shards, there, Lease(catalog.shards.people, there.name, "the test"), log)
    assert one.lease.take() and there.shut_out_others(yes) and one.lease.renew()
    yield one
    one.lease.give_back()


def announce(catalog, there) -> None:
    with leading(catalog, there) as one:
        while one.work(yes):
            pass


def reader(catalog, there, role, group=None) -> Reader:
    take = {"builder": lambda: builder_of(catalog).take, "notifier": lambda: notifier_of(catalog).tell, "workflow": lambda: Workflow(catalog).take}[role]()
    return Reader(there, group or f"{there.name}-{role}", take)


def read_all(one: Reader) -> int:
    """Until this group has done everything that is there."""
    consumer, seen, over = one.topic.reader(one.group), 0, time.monotonic() + 120
    while any(one.topic.left(one.group)):
        assert time.monotonic() < over
        seen += one.work(consumer, GO_ON)
    consumer.close()
    return seen


def deliver(catalog, there) -> None:
    announce(catalog, there)
    for role in topic.READERS:
        read_all(reader(catalog, there, role))


def in_topic(there) -> list[Event]:
    return [Event.from_json(m.value()) for messages in there.from_the_start() for m in messages]


def in_order(events) -> bool:
    """Of each item, the first time that a number comes, all smaller ones came before."""
    highest = defaultdict(int)
    for event in events:
        if event.number > highest[event.item] + 1:
            return False
        highest[event.item] = max(highest[event.item], event.number)
    return True


def terms(there) -> list[list[int]]:
    """Which leader sent the events of each partition, in the order in which they lie there."""
    return [[int(dict(m.headers())["term"]) for messages in there.from_the_start() for m in messages if m.partition() == n] for n in range(topic.PARTITIONS)]


def in_turn(there) -> bool:
    """No leader ever sent something after a later one."""
    return all(some == sorted(some) for some in terms(there))


def waiting(catalog) -> int:
    return sum(row["n"] for row in in_shards(catalog, "SELECT count(*) AS n FROM activity WHERE event IS NOT NULL"))


def effects(catalog) -> dict:
    """What the readers made, without the times at which jobs may be tried."""
    views = views_on(catalog.shards, catalog.clock)
    return {"history": views.database.ask("SELECT * FROM history ORDER BY item_id, number"),
            "views": [views.database.ask(f"SELECT * FROM {table} ORDER BY item_id{more}") for table, more in (
                ("items", ""), ("free", ", during"), ("borrowings", ", record"))],
            "told": sorted((r["id"], r["told"]) for r in in_shards(catalog, "SELECT id, told FROM items")),
            "notices": sorted(tuple(r.values()) for r in in_shards(catalog, "SELECT * FROM notifications")),
            "jobs": [(j["item_id"], j["kind"], j["number"], j["due"]) for j in in_queue(catalog)],
            "processes": sorted(tuple(r.values()) for r in in_shards(catalog, "SELECT item_id, id, step FROM processes")),
            "places": catalog.shards.people.ask("SELECT item_id, name, member_id FROM places ORDER BY item_id, name")}


def same_as_original(catalog, there) -> None:
    assert rebuild_views.compare(builder_of(catalog))[2:] == (0, set())


# --- an event is written with its change --------------------------------------------------------------------------------------

def test_the_events_are_saved_with_the_change_or_not_at_all(catalog, record_property):
    before = everything(catalog.shards)
    with pytest.raises(ZeroDivisionError), catalog.desk("EQ-1001", BORROWER) as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))
        1 / 0
    after = everything(catalog.shards)
    record_property("new events after a change that was rolled back", len(after["activity"]) - len(before["activity"]))
    assert after == before
    booked(catalog)
    rows = in_shards(catalog, "SELECT * FROM activity WHERE item_id = 1001 ORDER BY id")
    events = [Event.from_json(json.dumps(row["event"])) for row in rows]
    assert [(e.number, e.at, e.who, e.what, e.record) for e in events] == [(r["id"], r["at"], r["who"], r["what"], r["record"]) for r in rows]
    record_property("new events after a request and an approval", ", ".join(e.kind for e in events[2:]))
    assert [(e.kind, e.asked_by) for e in events[2:]] == [("Reservation requested", BORROWER), ("Reservation confirmed", OWNER)]
    assert in_shards(catalog, "SELECT * FROM notifications") == []              # the booking tells nobody any more


def test_the_way_of_an_event(catalog, there, tmp_path):
    booked(catalog), booked(catalog, "EQ-1002")
    log = Log(path := tmp_path / "x.log")
    with leading(catalog, there, log) as one:
        assert one.work(yes) and waiting(catalog) == 0
    messages = [m for some in there.from_the_start() for m in some]
    assert len(messages) == 4 * 2 + 4 and all(json.loads(m.value())["item"] == m.key().decode() for m in messages)
    of_item = defaultdict(set)
    for m in messages:
        of_item[m.key()].add(m.partition())
    assert all(len(partitions) == 1 for partitions in of_item.values()) and in_order(in_topic(there))
    for role in topic.READERS:
        one = reader(catalog, there, role)
        one.log = log
        assert read_all(one) == 12
    same_as_original(catalog, there)
    assert sorted((n["item"], n["member_id"], n["type"]) for n in in_shards(catalog, "SELECT * FROM notifications")) == sorted(
        [(code, who, type) for code in ("EQ-1001", "EQ-1002") for who, type in [(OWNER, "Reservation requested"), (BORROWER, "Reservation confirmed")]])
    lines = list(read(path))
    said = "\n".join(explain(lines, id) for id in dict.fromkeys(line["id"] for line in lines))
    for words in ("events of shard 1 to Kafka", "4 of EQ-1001: its people are told", "of them new", "These events are done."):
        assert words in said


# --- repeated, killed, frozen --------------------------------------------------------------------------------------------------

def test_every_event_delivered_twice_changes_nothing(catalog, there, record_property):
    dice = random.Random(15)
    for _ in range(300):
        something_happens(catalog, dice)
    deliver(catalog, there)
    before, events = effects(catalog), in_topic(there)
    assert len(events) > 60 and len(before["notices"]) > 20
    assert there.send([(e.item, e.to_json()) for e in events], 2, yes)           # all of them once more, behind the others
    for role in topic.READERS:
        assert read_all(reader(catalog, there, role)) == len(events)
    assert effects(catalog) == before
    for role in topic.READERS:                                                  # and a reader that lost its place begins at the start
        assert read_all(reader(catalog, there, role, f"{there.name}-{role}-again")) == 2 * len(events)
    after = effects(catalog)
    record_property("events", len(events))
    record_property("delivered to each reader", 4 * len(events))
    for name, those in (("lines", lambda made: made["history"]), ("notices", lambda made: made["notices"]),
                        ("letters ordered", lambda made: [job for job in made["jobs"] if job[1] == "email"])):
        record_property(name, f"{len(those(before))} before, {len(those(after))} after")
    assert after == before


def program(catalog, there, role, point=0):
    url = catalog.shards.people.url
    return subprocess.run([sys.executable, HERE / "stopping_reader.py", str(point), role, there.settings["bootstrap.servers"], there.name],
                          capture_output=True, text=True, env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "VIEWS_URL": views_url(url), "CACHE_URL": cache_of(url)})


@pytest.mark.parametrize("role", ["announcer", *topic.READERS])
def test_killed_at_every_point(new_url, new_topic, role, record_property):
    """Whenever it dies, the same program does the rest when it starts again. The effects are the same as without a kill."""
    def start():
        catalog, there = ready(new_url(), 2), new_topic()
        booked(catalog), booked(catalog, "EQ-1002")
        if role != "announcer":
            announce(catalog, there)
        return catalog, there

    def finish(catalog, there):
        if role == "announcer":
            events = in_topic(there)
            assert waiting(catalog) == 0 and in_order(events) and in_turn(there) and len({(e.item, e.number) for e in events}) == 8
            deliver(catalog, there)
            return effects(catalog), len(events) - 8
        return effects(catalog), 0

    catalog, there = start()
    right = program(catalog, there, role)
    assert right.returncode == 0, right.stderr
    points, (expected, _) = right.stdout.strip().split(","), finish(catalog, there)
    made = {"announcer": ("history", "notices", "processes"), "builder": ("history", "views"), "notifier": ("notices",), "workflow": ("processes", "places")}
    assert all(expected[one] for one in made[role])
    twice, differed = Counter(), []

    def kill(point):
        catalog, there = start()
        killed = program(catalog, there, role, point)           # flush is asked again if Kafka needs more than half a second, so a run may have two points fewer
        assert killed.returncode == -signal.SIGKILL or killed.returncode == 0 and len(killed.stdout.split(",")) < point, killed.stderr
        assert (again := program(catalog, there, role)).returncode == 0, again.stderr
        found, repeated = finish(catalog, there)
        if found != expected:
            differed.append((point, points[point - 1]))
        twice[points[point - 1]] += repeated > 0
        catalog.shards.close()

    with ThreadPoolExecutor(4) as threads:
        list(threads.map(kill, range(1, len(points) + 1)))
    print(f"\n{role}: {len(points)} points {dict(Counter(points))}. Events were sent twice after: {dict(+twice)}")
    record_property("points", len(points))
    record_property("results that differed", len(differed))
    assert differed == []


def test_a_reader_that_was_away_for_too_long_does_no_harm(catalog, there):
    """It sleeps with events in its hands until Kafka gives its partitions to another one. Both write, and each event counts once."""
    booked(catalog), booked(catalog, "EQ-1002")
    announce(catalog, there)
    for role in topic.READERS:
        there.settings |= {"max.poll.interval.ms": 1000}
        slow, take = reader(catalog, there, role), None
        take, slept = slow.take, []

        def slowly(events):
            if not slept:
                slept.append(1)
                time.sleep(3)
                read_all(reader(catalog, there, role))          # the same group
                before.append(effects(catalog))
            take(events)
        slow.take, before = slowly, []
        consumer = there.reader(slow.group)
        while not before:
            slow.work(consumer, GO_ON)
        assert effects(catalog) == before[0]
        consumer.close()
    same_as_original(catalog, there)


# --- away --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fault, back", [("stop", "start"), ("pause", "unpause")])
def test_without_kafka_booking_goes_on_and_the_events_wait(catalog, there, kafka, fault, back):
    booked(catalog)
    deliver(catalog, there)
    stopped = threading.Event()
    programs = [announcer_of(catalog, there)] + [reader(catalog, there, role) for role in topic.READERS]
    threads = [threading.Thread(target=one.run, args=[stopped]) for one in programs]
    [t.start() for t in threads]
    subprocess.run(["docker", fault, kafka[1]], check=True, capture_output=True)
    try:
        time.sleep(1)
        before = len(effects(catalog)["history"])
        for n in range(4):
            with catalog.desk(f"EQ-{1001 + n}", OTHER) as desk:
                desk.request_later(OTHER, at(12, 14), at(12, 17))
        time.sleep(2)
        assert waiting(catalog) == 4 and len(effects(catalog)["history"]) == before
        assert not lists_of(catalog)._gather(lambda lists: []).missing
    finally:
        subprocess.run(["docker", back, kafka[1]], check=True, capture_output=True)
    over = time.monotonic() + 90
    while waiting(catalog) or len(effects(catalog)["history"]) < before + 4 or len(effects(catalog)["notices"]) < 2 + 4:
        assert time.monotonic() < over
        time.sleep(0.1)
    stopped.set()
    [t.join() for t in threads]
    assert in_order(in_topic(there))
    same_as_original(catalog, there)


def test_an_announcer_can_be_stopped_while_kafka_is_away(catalog):
    stopped = threading.Event()
    one = announcer_of(catalog, Topic("127.0.0.1:1"))
    one.topic.wait_for = lambda stopped: None
    thread = threading.Thread(target=one.run, args=[stopped])
    thread.start()
    time.sleep(1)
    stopped.set()
    thread.join(10)
    assert not thread.is_alive() and waiting(catalog) > 0


def test_a_reader_waits_for_a_database_and_loses_nothing(catalog, there, monkeypatch):
    booked(catalog), booked(catalog, "EQ-1002")
    announce(catalog, there)
    for role, database in (("builder", builder_of(catalog).views.database), ("notifier", catalog.shards.shards[0])):
        writing, away = type(database).writing, [3]

        def broken(self):
            if self is database and away[0]:
                away[0] -= 1
                raise Unreachable(self.name)
            return writing(self)
        monkeypatch.setattr(type(database), "writing", broken)
        read_all(reader(catalog, there, role))
        assert away == [0]
        monkeypatch.undo()
    assert len(effects(catalog)["notices"]) == 4
    same_as_original(catalog, there)


def test_an_event_that_nobody_can_read_does_not_block_the_others(catalog, there, tmp_path, record_property):
    booked(catalog)
    good = json.dumps(in_shards(catalog, "SELECT event FROM activity WHERE item_id = 1001 AND id = 3")[0]["event"])
    odd = [b"not json", json.dumps({"item": "EQ-1001"}), good.replace('"M-101"', '"M-101\\u0000"'), good.replace("Reservation requested", "Something new")]
    odd[3] = json.dumps(json.loads(odd[3]) | {"number": 77})
    assert there.shut_out_others(yes) and there.send([("EQ-1001", one) for one in odd], 1, yes)
    announce(catalog, there)
    for role in topic.READERS:
        one = reader(catalog, there, role)
        one.log = Log(path := tmp_path / f"{role}.log")
        assert read_all(one) == 4 + 10
        lines = list(read(path))
        assert [line["offset"] for line in lines if line["event"] == "not-understood"] == [0, 1]
        said = explain(lines, lines[0]["id"])
        if role == "builder":
            record_property("the log says", next(line.partition("nobody")[1] + line.partition("nobody")[2] for line in said.splitlines() if "nobody can read" in line))
        assert "partition" in said
        assert (role != "builder") or sum(line["event"] == "skipped" for line in lines) == 1
    assert len(effects(catalog)["notices"]) == 2
    record_property("lines behind it", len([line for line in effects(catalog)["history"] if line["number"] != 77]))
    assert len(effects(catalog)["history"]) == 10 + 1                   # a new kind is a line like any other
    assert rebuild_views.look_at(builder_of(catalog), [1001])[2] == {1001}


# --- a bucket that moves -------------------------------------------------------------------------------------------------------

def test_a_bucket_moves_while_its_events_wait(catalog, there, record_property):
    booked(catalog)
    mover = open_database(catalog.shards.people.url)
    count = waiting(catalog)
    move_items.move(mover, 1, 1)
    record_property("events before", count)
    record_property("events after", waiting(catalog))
    assert waiting(catalog) == count
    with catalog.desk("EQ-1001", BORROWER) as desk:
        desk.cancel(BORROWER, "R-1")
    deliver(catalog, there)
    numbers = [e.number for e in in_topic(there) if e.item == "EQ-1001"]
    record_property("in the topic, with one more", ", ".join(map(str, numbers)))
    assert numbers == [1, 2, 3, 4, 5]
    check_places(catalog.shards)
    same_as_original(catalog, there)


def test_a_bucket_moves_between_sending_and_noting(catalog, there):
    """The events are out, and their marks have moved away. So they are sent once more, from the other shard, before any later one."""
    booked(catalog)
    mover, send = open_database(catalog.shards.people.url), there.send

    def then_it_moves(events, term, go_on):
        there.send = send
        answer = send(events, term, go_on)
        if any(code == "EQ-1001" for code, _ in events):
            move_items.move(mover, 1, 1)
            with catalog.desk("EQ-1001", BORROWER) as desk:
                desk.cancel(BORROWER, "R-1")
        else:
            there.send = then_it_moves
        return answer
    there.send = then_it_moves
    deliver(catalog, there)
    assert [e.number for e in in_topic(there) if e.item == "EQ-1001"] == [1, 2, 3, 4, 1, 2, 3, 4, 5]
    assert len(effects(catalog)["notices"]) == 3 and waiting(catalog) == 0
    same_as_original(catalog, there)


def test_the_announcer_does_not_wait_for_a_bucket_that_is_moving(catalog, there):
    with leading(catalog, there) as one, open_database(catalog.shards.people.url).shards[1].writing() as mover:
        mover.execute("SELECT * FROM buckets WHERE bucket = 1 FOR UPDATE")
        began = time.monotonic()
        one.work(yes)
        assert time.monotonic() - began < 2.5 and waiting(catalog) == 2       # EQ-1001 still has its two marks
    deliver(catalog, there)
    assert waiting(catalog) == 0
    same_as_original(catalog, there)


# --- what members see ------------------------------------------------------------------------------------------------------------

def test_members_see_their_own_changes_at_once_and_others_a_moment_later(new_url, record_property):
    """The promise of Challenge 12, with a history that is behind. Nothing is announced here until we say so."""
    app = demo_app(new_url())
    catalog = app.state.catalog
    with running(app) as address:
        ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
        newest = lambda who, path="/api/activity": [(line["what"], line["record"]) for line in who.web.get(path).json()["lines"]][:1]
        assert newest(cal) == []
        ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-08T09:00", "end": "2027-01-09T18:00"})
        ana.post("/api/items/EQ-1001/steps/borrow-now-on")
        pass_on(catalog)
        assert (newest(ana), newest(ben)) == ([("added W-1", "EQ-1001")], [("listed", "EQ-1002")])
        catalog.clock.advance(timedelta(minutes=1))
        ben.post("/api/items/EQ-1001/reservations", {"kind": "Borrow now", "end": "2027-01-08T12:00"})
        assert newest(ben) == newest(ben, "/api/items/EQ-1001/activity") == [("borrowed now", "R-1")]       # his own, from the shards
        record_property("Ben's newest line", " ".join(newest(ben)[0]))
        record_property("Ana's newest line", " ".join(newest(ana)[0]))
        assert newest(ana) == [("added W-1", "EQ-1001")]                                                    # not here yet
        assert ana.item()["reservations"][0]["id"] == "R-1"                                                 # but the item never waits
        assert ben.web.get("/api/borrowing").json()[0]["reservations"][0]["pickup_code"] == "4821"
        assert not views_on(catalog.shards, catalog.clock).database.ask("SELECT * FROM history WHERE record = 'R-1'")
        pass_on(catalog)
        record_property("Ana's newest line later", " ".join(newest(ana)[0]))
        assert newest(ana) == [("borrowed now", "R-1")]
        catalog.clock.advance(timedelta(hours=1))
        assert newest(ben) == [("expired: pickup missed", "R-1")]       # opening the page saved it, so it counts as his


def test_a_walk_goes_on_when_the_history_catches_up_between_two_pages(catalog, record_property):
    """The first page from the shards, the second from the history: the same places, no line twice, none missing."""
    everyone = lists_of(catalog)
    for n in range(2 * PAGE):
        with catalog.desk(f"EQ-{1001 + n % 4}", OWNER) as desk:
            desk.set_paused(OWNER, n // 4 % 2 == 0)
        catalog.clock.advance(timedelta(minutes=1))
    key = lambda page: [(line["item_id"], line["id"]) for line in page.lines]
    first = everyone.activity(OWNER)[0]
    pass_on(catalog)
    second = everyone.activity(OWNER, after=first.next)[0]
    third = everyone.activity(OWNER, after=second.next)[0]
    seen = key(first) + key(second) + key(third)
    record_property("lines", len(seen))
    record_property("twice", len(seen) - len(set(seen)))
    record_property("missing", len({(row["item_id"], row["id"]) for row in in_shards(catalog, "SELECT item_id, id FROM activity")} - set(seen)))
    assert len(seen) == len(set(seen)) == 2 * PAGE + 2 * 4 and third.next is None
    views_on(catalog.shards, catalog.clock).now_complete(False)       # while it is made again, the shards answer, in the same way
    assert [key(everyone.activity(OWNER)[0])] == [key(first)] and everyone.activity(OWNER, "EQ-1002")[0].lines


def test_the_history_says_the_same_as_the_shards(catalog, record_property):
    """For each member, all of it and one item, page by page, after a long random life of everything."""
    dice, everyone = random.Random(8), lists_of(catalog)
    for _ in range(300):
        something_happens(catalog, dice)
        if dice.random() < 0.2:
            catalog.clock.advance(timedelta(hours=dice.randrange(30)))

    def walks():
        found = {}
        for who in (OWNER, BORROWER, OTHER, "M-104"):
            for code in (None, "EQ-1001", "EQ-1002"):
                rows, after = [], None
                while True:
                    page, _ = everyone.activity(who, code, after)
                    rows += [{name: row[name] for name in ("at", "item_id", "id", "who", "what", "record", "time_zone", "display_code", "name")} for row in page.lines]
                    if (after := page.next) is None:
                        break
                found[who, code] = rows
        return found
    views = views_on(catalog.shards, catalog.clock)
    views.now_complete(False)
    original = walks()
    pass_on(catalog)
    views.now_complete()
    built = walks()
    record_property("lines", sum(map(len, original.values())))
    record_property("different", sum(line != other for walk in original for line, other in zip_longest(original[walk], built[walk])))
    assert built == original and len(original[OWNER, None]) > 200 and original[BORROWER, None] and not original["M-104", None]


def test_with_a_shard_away_the_history_says_that_it_may_lack_something(catalog, monkeypatch):
    catalog.clock.advance(timedelta(minutes=1))
    with catalog.desk("EQ-1001", OWNER) as desk:
        desk.set_paused(OWNER, True)
    pass_on(catalog)
    shard, everyone = catalog.shards.shards[1], lists_of(catalog)
    assert everyone.activity(OWNER)[1].missing is False
    monkeypatch.setattr(shard, "ask", lambda *_: (_ for _ in ()).throw(Unreachable("shard 2")))
    page, found = everyone.activity(OWNER)
    assert found.missing and page.lines[0]["what"] == "paused"


# --- made again -----------------------------------------------------------------------------------------------------------------

def test_the_views_are_made_again_while_people_book(catalog, there, capsys, record_property):
    """The "done when", first half. Everything runs, and the views are thrown away three times."""
    done, stopped, problems = threading.Event(), threading.Event(), []

    def live(seed):
        dice = random.Random(seed)
        while not done.is_set():
            try:
                something_happens(catalog, dice)
            except Exception as problem:
                problems.append(problem)
    programs = [announcer_of(catalog, there)] + [reader(catalog, there, role) for role in topic.READERS]
    threads = [threading.Thread(target=one.run, args=[stopped]) for one in programs]
    people = [threading.Thread(target=live, args=[n]) for n in range(3)]
    [t.start() for t in threads + people]
    for _ in range(3):
        time.sleep(1)
        assert rebuild_views.run(builder_of(catalog), there), capsys.readouterr().out
    done.set()
    [t.join() for t in people]
    before = len(in_shards(catalog, "SELECT id FROM notifications"))
    assert rebuild_views.run(builder_of(catalog), there)
    record_property("the tool says", capsys.readouterr().out.strip().splitlines()[-1])
    over = time.monotonic() + 60
    while waiting(catalog):
        assert time.monotonic() < over
        time.sleep(0.1)
    same_as_original(catalog, there)
    stopped.set()
    [t.join() for t in threads]
    assert problems == [] and before > 0


def test_a_rebuild_that_was_killed_leaves_the_originals_to_read(catalog, there, record_property):
    booked(catalog)
    deliver(catalog, there)
    everyone, views = lists_of(catalog), views_on(catalog.shards, catalog.clock)
    right = everyone.activity(OWNER)[0].lines
    views.clear()                                                       # and there it died
    record_property("lines that people read", f"{len(right)} before, {len(everyone.activity(OWNER)[0].lines)} after it was killed")
    assert not views.is_complete() and [line["what"] for line in everyone.activity(OWNER)[0].lines] == [line["what"] for line in right]
    assert rebuild_views.run(builder_of(catalog), there)
    assert views.is_complete() and everyone.activity(OWNER)[0].lines == right


def test_a_wrong_line_is_found(catalog, there, capsys, monkeypatch, record_property):
    monkeypatch.setattr(rebuild_views, "PATIENCE", 1)
    booked(catalog)
    announce(catalog, there)
    change_all(catalog.shards, "UPDATE activity SET what = 'lent' WHERE item_id = 1001 AND id = 4", "DELETE FROM activity WHERE item_id = 1002 AND id = 2")
    assert not rebuild_views.run(builder_of(catalog), there)
    said = capsys.readouterr().out
    record_property("the tool says", said.strip().splitlines()[-1])
    assert "WRONG for 2 items: EQ-1001 EQ-1002" in said and not views_on(catalog.shards, catalog.clock).is_complete()


def test_notices_made_again_from_the_events_say_the_same(new_url, there, record_property):
    """An hour later, and as if nobody had been told. An event has the time zone of its item, so the words are the same, and the time is that of the new notice."""
    app = demo_app(new_url())
    catalog = app.state.catalog
    with running(app) as address:
        ana, ben = (Person(address, f"{name}@example.com") for name in ("ana", "ben"))
        code = ana.post("/api/items", LADDER | {"name": "Circular saw", "time_zone": "America/Chicago"}).json()["code"]
        for item in ("EQ-1001", code):
            ana.post(f"/api/items/{item}/windows", WINDOW)
            assert ben.post(f"/api/items/{item}/reservations", SLOT).status_code == 200
            ana.post(f"/api/items/{item}/reservations/R-1/approve")
        deliver(catalog, there)

        def read_them():
            return [(who, line["item"], line["type"], line["text"], line["sent_at"]) for who in (ana, ben) for line in who.get("/api/notifications").json()["lines"]]
        before = sorted(read_them(), key=lambda line: line[1:3])
        catalog.clock.advance(timedelta(hours=1))
        change_all(catalog.shards, "DELETE FROM jobs WHERE kind = 'email'", "DELETE FROM notifications", "UPDATE items SET told = 0")
        assert read_them() == []
        read_all(reader(catalog, there, "notifier", f"{there.name}-notifier-again"))
        after = sorted(read_them(), key=lambda line: line[1:3])
    record_property("notices", f"{len(before)} before, {len(after)} after")
    record_property("the saw in Chicago", f"{before[-1][3]} Written {before[-1][4]}, and again {after[-1][4]}")
    assert len(before) == 4 and [line[:4] for line in after] == [line[:4] for line in before]
    assert {(line[1], line[4][11:16]) for line in before} == {("EQ-1001", "10:00"), (code, "09:00")}
    assert {(line[1], line[4][11:16]) for line in after} == {("EQ-1001", "11:00"), (code, "10:00")}


# --- everything at once ----------------------------------------------------------------------------------------------------------

def test_everything_at_once_and_all_programs_die_again_and_again(catalog, there, tmp_path):
    """Real programs, killed at random, while people book, time passes and buckets move. Each event has one line, and each person one notice of it."""
    url, dice, done, problems, kills = catalog.shards.people.url, random.Random(15), threading.Event(), [], 0
    env = os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "VIEWS_URL": views_url(url), "CACHE_URL": cache_of(url), "KAFKA_URL": there.settings["bootstrap.servers"]}
    code = f"""import sys; sys.path.insert(0, {str(HERE.parent)!r}); import topic
topic.Topic.__init__.__defaults__ = ({there.name!r},)
reader = topic.Topic.reader
topic.Topic.reader = lambda self, group: (self.settings.update({QUICK!r}), reader(self, {there.name!r} + '-' + group))[1]
sys.argv = sys.argv[1:]
import announcer, leader, reader
leader.LENGTH = 0.6                # or it would be killed before it is its turn
leader.RENEW = 0.2
announcer.main() if sys.argv[0] == 'announcer' else reader.main()"""
    code = code.replace("reader = topic.Topic.reader", "old = topic.Topic.reader").replace("reader(self, ", "old(self, ")

    def begin(role):
        return subprocess.Popen([sys.executable, "-c", code, *(["announcer", "--name", role] if "announcer" in role else ["reader", role, "--demo"])], env=env, cwd=tmp_path,
                                stdout=subprocess.PIPE, text=True)

    def live(seed):
        mine = random.Random(seed)
        while not done.is_set():
            try:
                something_happens(catalog, mine)
            except Exception as problem:
                problems.append(problem)
            time.sleep(0.02)

    def move():
        mover, n = open_database(url), 0
        while not done.is_set():
            n += 1
            move_or_finish(mover, 1 + n % 4, 1 + (n // 4) % 2)
            time.sleep(0.05)
    roles = ["announcer", *topic.READERS, "announcer 2"]
    programs = {role: begin(role) for role in roles}
    threads = [threading.Thread(target=live, args=[n]) for n in range(3)] + [threading.Thread(target=move)]
    [t.start() for t in threads]
    try:
        while kills < 8 * len(roles):
            role = roles[kills % len(roles)]
            programs[role].stdout.readline()                                # it is at work
            time.sleep(dice.random())
            catalog.clock.advance(timedelta(minutes=20))
            programs[role].kill()
            programs[role].wait()
            programs[role], kills = begin(role), kills + 1
    finally:
        done.set()
        [t.join() for t in threads]
    [p.kill() for p in programs.values()], [p.wait() for p in programs.values()]
    deliver(catalog, there)
    assert problems == []
    check_places(catalog.shards)
    events = in_topic(there)
    assert in_order(events)
    same_as_original(catalog, there)
    kinds = notifier_of(catalog)
    once = {(e.item, e.number): e for e in events}
    expected = Counter((n.item, n.record, n.type, n.member_id) for e in once.values() for n in kinds.notices(e))
    told = Counter((n["item"], n["record"], n["type"], n["member_id"]) for n in in_shards(catalog, "SELECT * FROM notifications")
                   if not n["type"].startswith("Reminder"))
    assert told == expected
    print(f"\n{kills} kills. {len(once)} events, {len(events) - len(once)} of them sent again, {sum(told.values())} notices")
    assert len(once) > 100


# --- from Challenge 14, and without the topic ---------------------------------------------------------------------------------------

def test_databases_of_challenge_14_get_their_events_and_a_lost_topic_can_be_filled_again(server, new_url, new_topic):
    def shape(url):
        with psycopg.connect(url) as db:
            return [db.execute(q).fetchall() for q in (
                "SELECT table_schema, table_name, column_name, data_type, is_nullable, column_default FROM information_schema.columns"
                " WHERE table_schema IN ('public', 'arriving') ORDER BY 1, 2, 3", "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1")]
    catalog = ready(url := new_url())
    dice = random.Random(14)
    for _ in range(60):
        something_happens(catalog, dice)
    pass_on(catalog)
    Lease(catalog.shards.people, "x", "x")                                      # the announcer makes its table itself
    right = shape(url), [shape(one) for one in urls_of(url)[1:]]
    # what Challenge 14 left: no events, and people who were told everything
    change_all(catalog.shards, "DROP INDEX activity_waiting", "ALTER TABLE activity DROP COLUMN event", "ALTER TABLE arriving.activity DROP COLUMN event")
    with psycopg.connect(urls_of(url)[1]) as db:                                # and that is its schema
        old = db.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'activity' ORDER BY 1").fetchall()
    assert [name for name, in old] == ["at", "id", "item_id", "record", "what", "who"]
    notices = in_shards(catalog, "SELECT * FROM notifications ORDER BY item_id, id")
    everyone = lists_of(catalog)
    for there in (new_topic(), new_topic()):                                    # the second time, the first topic is lost
        add_events.run(catalog.shards, views_on(catalog.shards, catalog.clock))
        assert (shape(url), [shape(one) for one in urls_of(url)[1:]]) == right
        lines = everyone.activity(OWNER)[0].lines
        assert len(lines) == PAGE                                               # from the shards, until the views are there
        announce(catalog, there)
        assert rebuild_views.run(builder_of(catalog), there)
        assert [(line["item_id"], line["id"]) for line in everyone.activity(OWNER)[0].lines] == [(line["item_id"], line["id"]) for line in lines]
        read_all(reader(catalog, there, "notifier"))
        assert in_shards(catalog, "SELECT * FROM notifications ORDER BY item_id, id") == notices       # nobody hears old news again
    # as you would call it, with the views and without them
    env = os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])}
    for views, said, wrong in (views_url(url), "events wait for the announcer", ""), ("postgresql://x:x@127.0.0.1:1/x", "", "The database views does not answer."):
        done = subprocess.run([sys.executable, add_events.__file__], capture_output=True, text=True, env=env | {"VIEWS_URL": views})
        assert said in done.stdout and wrong in done.stderr and "Traceback" not in done.stderr and bool(done.returncode) == bool(wrong)


def test_the_tool_that_shows_the_places(catalog, there, kafka, monkeypatch, capsys):
    announce(catalog, there)
    monkeypatch.setattr(topic, "open_topic", lambda: there)
    monkeypatch.setattr(topic, "READERS", (f"{there.name}-builder",))
    monkeypatch.setattr(sys, "argv", ["topic.py"])
    topic.main()
    assert ": 8 events to do, by partition: " in capsys.readouterr().out
    read_all(reader(catalog, there, "builder"))
    topic.main()
    assert ": 0 events to do" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["topic.py", "EQ-1001"])
    topic.main()
    said = capsys.readouterr().out.splitlines()
    assert len(said) == 2 and "offset" in said[0] and "term 1:" in said[0] and '"what": "listed"' in said[0]
    monkeypatch.setattr(topic, "open_topic", lambda: Topic("127.0.0.1:1"))
    with pytest.raises(SystemExit, match="Kafka does not answer"):
        topic.main()
