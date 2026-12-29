"""Parts of the product stop, hang or are cut off, on purpose, at the worst moment. Real processes and a real network."""
import os
import signal
import socket
import threading
import time
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx
import pytest

from database import Unreachable
from helpers import DRILL, FRIDAY_10AM, OWNER, catalog_on, in_shards, open_database, shard_url, urls_of, work_off, worker_of
from log import Log
from storage import next_number
from test_restart import catalog_later
from twice import BORROW_NOW, DRILL as LISTING, Person, prepare, saved
from web import demo_app, programs, running
from web import Person as Browser

BORROW = "/api/items/{}/reservations"


@pytest.fixture
def slow_and_quick(new_url, tmp_path):
    """One copy that holds every lock for a second before it commits, and a good one. Gives a free drill too."""
    url = new_url()
    with programs(url, 1, tmp_path) as [(quick, _)]:
        [drill] = prepare([quick], 1)
        people = Person("Ben", [quick]), Person("Cal", [quick])
        folder = tmp_path / "slow"
        folder.mkdir()
        with programs(url, 1, folder, start=("broken.py", "Slow")) as [(slow, program)]:
            yield url, drill, people, slow, quick, program


def strike(slow, person, drill, program, how) -> Future:
    """The person borrows at the slow copy. When it has written everything and committed nothing, this happens to it."""
    person.addresses = [slow]
    answer = ThreadPoolExecutor(1).submit(send, slow, person, drill)
    time.sleep(0.5)
    program.send_signal(how)
    return answer


def send(address, person, drill, key="the same key"):
    """One attempt. None is no answer."""
    try:
        answer = httpx.post(address + BORROW.format(drill), json=BORROW_NOW, timeout=20, trust_env=False,
                            headers={"Cookie": person.cookie, "Idempotency-Key": key})
        return answer.status_code, answer.json()
    except httpx.TransportError:
        return None


def test_a_copy_that_dies_with_the_lock_gives_it_back_at_once(slow_and_quick, record_property):
    url, drill, (ben, cal), slow, quick, program = slow_and_quick
    lost = strike(slow, ben, drill, program, signal.SIGKILL)
    began = time.monotonic()
    assert send(quick, cal, drill)[1]["state"] == "Confirmed"
    waited = time.monotonic() - began
    record_property("seconds until the answer", f"{waited:.2f}")
    assert waited < 0.5
    assert lost.result() is None                                # Ben has no answer, and nothing of his was saved
    assert send(quick, ben, drill)[1]["refused"].startswith("The slot is taken")
    booked = saved(urls_of(url)[1:], "SELECT borrower_id, state FROM reservations")
    record_property("reservations", len(booked))
    assert booked == [("M-103", "Confirmed")]


def test_a_copy_that_freezes_with_the_lock_loses_it_after_two_seconds(slow_and_quick, record_property):
    url, drill, (ben, cal), slow, quick, program = slow_and_quick
    late = strike(slow, ben, drill, program, signal.SIGSTOP)    # the connection stays open and nobody speaks
    began = time.monotonic()
    assert send(quick, cal, drill)[1]["state"] == "Confirmed"
    waited = time.monotonic() - began
    record_property("seconds until the answer", f"{waited:.1f}")
    assert 1 < waited < 2.8
    program.send_signal(signal.SIGCONT)                         # it wakes up and still believes that it has the lock
    status, answer = late.result()
    assert status == 503 and "nothing is done twice" in answer["refused"]
    assert send(quick, ben, drill)[1]["refused"].startswith("The slot is taken")
    booked = saved(urls_of(url)[1:], "SELECT borrower_id, state FROM reservations")
    record_property("saved by the frozen copy", sum(who == "M-102" for who, _ in booked))
    assert booked == [("M-103", "Confirmed")]


def test_a_copy_that_freezes_in_the_middle_of_its_questions_loses_the_lock_too(new_url, tmp_path, record_property):
    """The database believes that more questions are coming, so it does not count this as silence. But a transaction ends after 8 seconds in any case."""
    url, folder = new_url(), tmp_path / "freezes"
    folder.mkdir()
    with programs(url, 1, tmp_path) as [(quick, _)], programs(url, 1, folder, start=("tests/freezing_copy.py",)) as [(slow, program)]:
        [drill] = prepare([quick], 1)
        ben, cal = Person("Ben", [quick]), Person("Cal", [quick])
        (folder / "now").touch()
        late = ThreadPoolExecutor(1).submit(send, slow, ben, drill)
        assert os.WIFSTOPPED(os.waitpid(program.pid, os.WUNTRACED)[1])
        began, answer = time.monotonic(), (503, None)
        while answer[0] == 503 and time.monotonic() - began < 20:       # "try again": nobody waits longer than 3 seconds for a lock
            answer = send(quick, cal, drill)
        waited = time.monotonic() - began
        record_property("seconds until the answer", f"{waited:.1f}")
        assert answer[0] == 200 and answer[1]["state"] == "Confirmed" and waited < 11
        (folder / "now").unlink()
        program.send_signal(signal.SIGCONT)
        status, answer = late.result()
        assert status == 503 and "nothing is done twice" in answer["refused"]
        assert send(quick, ben, drill)[1]["refused"].startswith("The slot is taken")
        booked = saved(urls_of(url)[1:], "SELECT borrower_id, state FROM reservations")
        record_property("saved by the frozen copy", sum(who == "M-102" for who, _ in booked))
        assert booked == [("M-103", "Confirmed")]


def test_a_copy_that_is_asked_to_stop_finishes_first(slow_and_quick):
    url, drill, (ben, _), slow, _, program = slow_and_quick
    answer = strike(slow, ben, drill, program, signal.SIGTERM).result()
    assert answer[1]["state"] == "Confirmed" and program.wait(5) in (0, -signal.SIGTERM)
    assert saved(urls_of(url)[1:], "SELECT borrower_id, state FROM reservations") == [("M-102", "Confirmed")]


class Wire:
    """Sits between one copy and the database, and passes everything on. Cuts the line at the next COMMIT that saves something, if asked, or now."""

    def __init__(self, url):
        self.there, self.cut = urlsplit(url), None
        self.door = socket.create_server(("127.0.0.1", 0))
        self.url = url.replace(f":{self.there.port}/", f":{self.door.getsockname()[1]}/")
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            copy, _ = self.door.accept()
            database = socket.create_connection((self.there.hostname, self.there.port))
            threading.Thread(target=self.carry, args=(copy, database, True), daemon=True).start()
            threading.Thread(target=self.carry, args=(database, copy, False), daemon=True).start()

    def carry(self, one, other, to_database):
        saves = False
        try:
            while data := one.recv(65536):
                saves = saves or b"INSERT" in data
                if to_database and (self.cut == "now" or self.cut and saves and b"COMMIT" in data):
                    if self.cut == "after":                     # the database hears it, and its answer gets lost
                        one.shutdown(socket.SHUT_RDWR)
                        other.sendall(data)
                        time.sleep(0.2)
                    break
                other.sendall(data)
        except OSError:
            pass
        for end in (one, other):
            try:
                end.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


@pytest.mark.parametrize("when, then", [("before", 0), ("after", 1)])
def test_a_line_cut_at_the_commit_is_settled_by_the_same_key(new_url, tmp_path, when, then, record_property):
    """The copy cannot know whether it was saved. It says so, and the same key finds out."""
    url = new_url()
    wire = Wire(shard_url(url, "EQ-1003"))                      # the drill that prepare() lists first
    with programs(url, 1, tmp_path) as [(good, _)], running(demo_app(url, shards=open_database(url, shard_urls=[shard_url(url, "EQ-1002"), wire.url]), log=(log := tmp_path / "cut.log"))) as cut:
        [drill] = prepare([good], 1)
        ben, cal = Person("Ben", [good]), Person("Cal", [good])
        wire.cut = when
        status, answer = send(cut, ben, drill)
        record_property("first answer", f"{status}: {answer['refused']}")
        assert status == 503 and "cannot reach its data" in answer["refused"]
        assert '"unsure"' in log.read_text()
        assert saved(urls_of(url)[1:], "SELECT id FROM reservations") == [("R-1",)] * then
        wire.cut = None
        status, answer = send(good, ben, drill)                 # as the page does: the same key, and perhaps another copy
        record_property("second answer", f"{status}: {answer['id']} is {answer['state']}")
        assert (status, answer["id"], answer["state"]) == (200, "R-1", "Confirmed")
        assert send(cut, ben, drill) == (status, answer)        # and the first copy has a new connection
        assert send(cut, cal, drill)[0] == 409
        booked = saved(urls_of(url)[1:], "SELECT borrower_id FROM reservations")
        record_property("reservations", len(booked))
        assert booked == [("M-102",)]


def test_nobody_waits_for_a_lock_longer_than_three_seconds(new_url):
    url = new_url()
    catalog, other = catalog_on(open_database(url)), catalog_later(url, FRIDAY_10AM)
    catalog.shards = open_database(url, patience=0.3)
    with other.desk("EQ-1001"):
        began = time.monotonic()
        with pytest.raises(Unreachable), catalog.desk("EQ-1001"):
            pass
        assert 0.2 < time.monotonic() - began < 1
    with catalog.desk("EQ-1001"):                               # at once: a lock that took long is not a shard that is away
        pass


def test_a_full_pool_says_so_and_recovers(new_url):
    """Ten connections and more people than that. Nobody waits for ever, and nobody needs two."""
    database = open_database(new_url(), patience=0.5, size=2).people
    held, go = threading.Barrier(3), threading.Event()

    def hold():
        with database.connection():
            held.wait()
            go.wait()
    threads = [threading.Thread(target=hold) for _ in range(2)]
    [t.start() for t in threads]
    held.wait()
    with pytest.raises(Unreachable):
        database.ask("SELECT 1")
    go.set()
    [t.join() for t in threads]
    assert database.ask("SELECT 1 AS one") == [{"one": 1}]


def test_three_workers_at_once_give_each_reminder_once(new_url, record_property):
    """There is no leader. Whoever takes a job first does the work, and the others find it done. Members who look do it too."""
    url = new_url()
    apps = [demo_app(url) for _ in range(3)]
    with running(apps[0]) as address:
        ana, ben = Browser(address, "ana@example.com"), Browser(address, "ben@example.com")
        code = ana.post("/api/items", LISTING).json()["code"]
        ana.post(f"/api/items/{code}/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
        ben.post(BORROW.format(code), {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"})
        ana.post(f"{BORROW.format(code)}/R-1/approve")
        ana.wait(28 * 60)                                       # Saturday, 2 PM: the pickup is due
        before = len(ben.get("/api/notifications").json()["lines"])
        ana.wait(31)                                            # and now Ben has missed it
        gate = threading.Barrier(3)

        def sweep(app):
            for _ in range(20):
                gate.wait()
                work_off(worker_of(app.state.catalog))
                app.state.catalog.apply_deadlines()
        with ThreadPoolExecutor(3) as threads:
            list(threads.map(sweep, apps))
        lines = [line["text"] for line in ben.get("/api/notifications").json()["lines"]]
        record_property("reminders", " / ".join(lines[:len(lines) - before]))
        record_property("the most often that one was sent", max(Counter(lines).values()))
        assert len(lines) > before and max(Counter(lines).values()) == 1


def watch(url, question, act) -> set[tuple]:
    """Reads the numbers again and again while others write. Returns every gap that a reader saw."""
    gaps, done = set(), threading.Event()

    def read():
        database = open_database(url).people
        while not done.is_set():
            numbers = [row["n"] for row in database.ask(question)]
            gaps.update((a, b) for a, b in zip(numbers, numbers[1:]) if b != a + 1)
    reader = threading.Thread(target=read)
    reader.start()
    with ThreadPoolExecutor(12) as threads:
        list(threads.map(act, range(400)))
    done.set()
    reader.join()
    return gaps


def test_numbers_become_visible_in_their_order(new_url, record_property):
    """So "newer than the last one I saw" never misses one. A sequence of the database cannot promise that."""
    catalogs = [catalog_on(open_database(url := new_url())), catalog_later(url, FRIDAY_10AM)]
    seen, late, done = [], set(), threading.Event()

    def read():
        numbers = lambda: {row["id"] for row in in_shards(catalogs[0], "SELECT id FROM items")}
        while not done.is_set():
            first, then = numbers(), numbers()              # two shards are not one moment. But the next question finds them all
            late.update(n for n in range(1001, max(first) + 1) if n not in then)
            seen.append(len(first))
    reader = threading.Thread(target=read)
    reader.start()
    with ThreadPoolExecutor(12) as threads:
        list(threads.map(lambda n: catalogs[n % 2].list_item(OWNER, **DRILL), range(400)))
    done.set()
    reader.join()
    record_property("gaps seen in the items", len(late))
    assert late == set() and len(set(seen)) > 20

    database = catalogs[0].shards.people
    with database.writing() as db:
        db.execute("CREATE TABLE early (n INTEGER); CREATE TABLE late (n INTEGER); CREATE SEQUENCE numbers")

    def sequence(_):
        with database.writing() as db:
            db.execute("INSERT INTO early VALUES (nextval('numbers'))")
            time.sleep(0.001)

    def counter(_):
        with database.writing() as db:
            db.execute("INSERT INTO late VALUES (%s)", [next_number(db, "late")])
            time.sleep(0.001)
    early, late = watch(url, "SELECT n FROM early ORDER BY n", sequence), watch(url, "SELECT n FROM late ORDER BY n", counter)
    record_property("with a sequence of the database", "some" if early else "none")
    record_property("with our counter", len(late))
    assert early
    assert late == set()


def test_wrong_sign_ins_count_at_every_copy(new_url, record_property):
    url = new_url()
    with running(demo_app(url)) as a, running(demo_app(url)) as b:
        tries = [httpx.post(f"{address}/api/session", json={"email": "ben@example.com", "password": "wrong"}, trust_env=False).status_code
                 for address in (a, b, a, b, a, b)]
    record_property("wrong tries counted", tries.count(401))
    record_property("the sixth", tries[-1])
    assert tries == [401] * 5 + [429]


def test_pickup_codes_of_the_demo_are_unique_across_copies(new_url):
    url = new_url()
    copies = [demo_app(url).state.catalog.new_code for _ in range(3)]
    with ThreadPoolExecutor(12) as threads:
        codes = list(threads.map(lambda n: copies[n % 3](), range(300)))
    assert sorted(codes) == [str(4821 + n) for n in range(300)]


def test_another_copy_shows_a_change_at_once(new_url, record_property):
    """In Challenge 10 this took 5 seconds."""
    url = new_url()
    with running(demo_app(url)) as a, running(demo_app(url)) as b:
        ana, cal = Browser(a, "ana@example.com"), Browser(b, "cal@example.com")
        old = 0
        for n in range(50):
            assert ana.send("PATCH", "/api/items/EQ-1001", {"name": f"Drill {n}"}).status_code == 200
            old += cal.item()["name"] != f"Drill {n}"
        record_property("changes", 50)
        record_property("old names at the other copy", old)
        assert old == 0


def test_a_worker_survives_a_database_that_is_away(new_url):
    """First people is away, which has the time of the demo, and then a shard."""
    catalog = demo_app(new_url()).state.catalog
    worker, shard = worker_of(catalog), catalog.shards.shards[0]
    for database in (catalog.shards.people, shard):
        way, database.connection = database.connection, lambda name=database.name: (_ for _ in ()).throw(Unreachable(name))
        assert worker.work() is False
        database.connection = way
    assert worker.work() is False
