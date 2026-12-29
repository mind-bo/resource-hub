"""The breaker itself, what counts as a failure, and what a slow search may take. With real containers: test_container.py."""
import socket
import threading
import time
from collections import Counter

import psycopg
import pytest

import api
import breaker
from breaker import Breaker, pause
from database import Database, ReplicaDatabase, Unreachable
from explain import explain, read
from helpers import catalog_on, open_database, urls_of, views_url
from log import Log, tracing
from models import TooBusy
from test_api import RESERVE
from test_races import at_once
from web import SLOT, WINDOW, Person, demo_app, running


# --- closed, open, half-open -----------------------------------------------------------------------------------------------

@pytest.fixture
def time_is(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(breaker, "monotonic", lambda: now[0])
    return now


def test_one_failure_opens_it_one_request_tries_and_one_success_closes_it(time_is, eager, record_property):
    b = Breaker("mail", rest=30)
    ask = lambda: sum(at_once(*[b.lets_through] * 40))
    assert ask() == 40                                      # closed
    b.failed(OSError())
    assert ask() == 0                                       # open
    time_is[0] += 29.9
    assert ask() == 0
    time_is[0] += 0.2
    tried = ask()                                           # half-open: one of forty
    record_property("tried", tried)
    record_property("refused at once", 40 - tried)
    assert tried == 1
    b.failed(OSError())
    assert ask() == 0
    time_is[0] += 30.1
    assert ask() == 1
    b.worked()
    assert ask() == 40


def test_if_the_one_that_tries_dies_another_one_tries_after_one_more_rest(time_is, record_property):
    b = Breaker("mail", rest=30)
    b.failed(OSError())
    tried = []
    for _ in range(3):
        time_is[0] += 30.1
        tried.append([b.lets_through() for _ in range(3)])
    record_property("tried", f"{sum(map(sum, tried))} in 3 rests")
    record_property("refused at once", sum(one.count(False) for one in tried))
    assert tried == [[True, False, False]] * 3


def test_one_line_when_it_opens_and_one_when_it_closes(tmp_path, eager):
    b = Breaker("cache", rest=0)
    with tracing(Log(tmp_path / "x.log")) as id:
        b.worked()
        [b.failed(TimeoutError()) for _ in range(5)]
        [b.worked() for _ in range(5)]
    log = list(read(tmp_path / "x.log"))
    assert [(line["event"], line["part"]) for line in log] == [("opened", "cache"), ("closed", "cache")]
    said = explain(log, id)
    assert "cache did not answer (TimeoutError), so leave it alone for 0 s" in said and "cache answers again" in said


def test_pauses_double_have_an_end_and_are_not_all_the_same():
    for tries, longest in [(0, 0.02), (1, 0.04), (3, 0.16), (4, 0.25), (50, 0.25)]:
        found = [pause(tries, 0.02, 0.25) for _ in range(50)]
        assert longest / 2 <= min(found) < max(found) <= longest and len(set(found)) > 10


# --- what counts as a failure of a database, and what does not ------------------------------------------------------------------

@pytest.fixture
def shard(new_url):
    return open_database(new_url(), patience=1, size=3).shards[1]


def test_a_question_that_the_database_refuses_or_gives_up_does_not_open_it(shard, record_property):
    with pytest.raises(psycopg.errors.UndefinedTable):
        shard.ask("SELECT * FROM nothing")
    with pytest.raises(TooBusy), shard.reading() as db:
        db.execute("SELECT pg_sleep(20)")
    record_property("the breaker", "open" if shard.breaker.open else "closed")
    assert not shard.breaker.open and shard.ask("SELECT 1 AS n") == [{"n": 1}]


def test_a_line_that_breaks_does_not_open_it(shard, record_property):
    with pytest.raises(Unreachable), shard.writing() as db:
        db.execute("SELECT pg_terminate_backend(pg_backend_pid())")
    record_property("the breaker", "open" if shard.breaker.open else "closed")
    assert not shard.breaker.open and shard.ask("SELECT 1 AS n") == [{"n": 1}]


def test_a_wait_for_a_lock_does_not_open_it(shard, record_property):
    with psycopg.connect(shard.url) as other:
        other.execute("LOCK TABLE items")
        with pytest.raises(Unreachable), shard.writing() as db:
            db.execute("SELECT * FROM items FOR UPDATE")
    record_property("the breaker", "open" if shard.breaker.open else "closed")
    assert not shard.breaker.open


def test_a_full_pool_does_not_open_it(shard, record_property):
    """All connections are in use, and the database is well. In Challenge 15, this looked like a shard that is away."""
    held, go = threading.Barrier(4), threading.Event()

    def hold():
        with shard.connection():
            held.wait(), go.wait()
    threads = [threading.Thread(target=hold) for _ in range(3)]
    [t.start() for t in threads], held.wait()
    with pytest.raises(Unreachable):
        shard.ask("SELECT 1")
    record_property("the breaker", "open" if shard.breaker.open else "closed")
    assert not shard.breaker.open
    go.set(), [t.join() for t in threads]
    assert shard.ask("SELECT 1 AS n") == [{"n": 1}]


def test_silence_opens_it(shard, record_property):
    """The database took the question, and says nothing for longer than any wait of its own."""
    with pytest.raises(Unreachable):
        shard.ask("SELECT pg_sleep(20)")                    # not inside reading(), so nobody there gives it up
    record_property("the breaker", "open" if shard.breaker.open else "closed")
    assert shard.breaker.open
    began = time.monotonic()
    with pytest.raises(Unreachable):
        shard.ask("SELECT 1")
    assert time.monotonic() - began < 0.05


@pytest.mark.parametrize("fault", ["stopped", "hanging"])
def test_a_server_that_is_away_costs_the_first_ones_and_then_nobody(fault):
    with socket.create_server(("127.0.0.1", 0), backlog=200) as deaf:
        port = deaf.getsockname()[1] if fault == "hanging" else 1
        away = ReplicaDatabase(f"postgresql://x:y@127.0.0.1:{port}/x")
        for longest in (3, 0.05, 0.05):
            began = time.monotonic()
            with pytest.raises(Unreachable):
                away.ask("SELECT 1")
            assert time.monotonic() - began < longest
        away.pool.close()


def test_people_is_not_waited_for_without_an_end(new_url, record_property):
    """Twenty ask at once, with the limits of the product. Then one more."""
    people, waited = Database(new_url()), []

    def ask():
        began = time.monotonic()
        with pytest.raises(Unreachable):
            people.ask("SELECT pg_sleep(20)")
        waited.append(time.monotonic() - began)
    at_once(*[ask] * 20)
    assert people.breaker.open and len(waited) == 20
    ask()
    longest, after = max(waited[:20]), waited[20]
    record_property("longest in seconds", f"{longest:.1f}")
    record_property("the next one in ms", f"{after * 1000:.1f}")
    assert longest < 4.5 and after < 0.05
    people.pool.close()


# --- a slow search ------------------------------------------------------------------------------------------------------------------

def make_searches_slow(url, seconds=20) -> None:
    """Only a search by words calls strpos. From now on it takes this long, for each item. No booking calls it."""
    for shard in [*urls_of(url)[1:], views_url(url)]:
        with psycopg.connect(shard, autocommit=True) as db:
            db.execute("CREATE SCHEMA slow")
            db.execute("CREATE FUNCTION slow.strpos(text, text) RETURNS integer VOLATILE LANGUAGE sql"
                       f" AS 'SELECT pg_catalog.strpos($1, $2) FROM pg_sleep({seconds})'")
            db.execute(f"ALTER DATABASE {shard.rpartition('/')[2]} SET search_path = slow, public, pg_catalog")


@pytest.fixture
def slow(new_url, tmp_path):
    make_searches_slow(url := new_url())
    app = demo_app(url, log=tmp_path / "x.log")
    with running(app) as address:
        ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        yield app, ana, ben, cal


def crowd(person, count, seconds) -> tuple[list, Counter]:
    """So many search without a pause. Gives threads that have started, and how often each status came."""
    person.get("/api/items")                                # the views have the items now
    over, seen = time.monotonic() + seconds, Counter()

    def search(n):
        while time.monotonic() < over:
            seen[person.web.get("/api/items", params={"name": f"drill {n} {time.monotonic()}"}).status_code] += 1
            time.sleep(0.1)
    threads = [threading.Thread(target=search, args=[n]) for n in range(count)]
    [t.start() for t in threads]
    return threads, seen


def longest_confirmation(ana, ben, rounds=10) -> float:
    longest = 0
    for _ in range(rounds):
        began = time.monotonic()
        made = ben.post(RESERVE, SLOT).json()
        assert ana.post(f"{RESERVE}/{made['id']}/approve").json()["state"] == "Confirmed"
        longest = max(longest, time.monotonic() - began)
        ben.post(f"{RESERVE}/{made['id']}/cancel")
    return longest


def test_the_database_gives_up_a_slow_search_and_the_person_is_told(slow, record_property):
    app, ana, ben, cal = slow
    began = time.monotonic()
    answer = cal.get("/api/items", name="drill")
    took, running = time.monotonic() - began, 0
    record_property("seconds", f"{took:.1f}")
    record_property("the person reads", f"{answer.status_code}: {answer.json()['refused']}")
    assert (answer.status_code, answer.json()["refused"]) == (503, "That takes too long at this moment. Try again, or ask for less.")
    assert 0.9 < took < 2.5
    for shard in [*app.state.catalog.shards.shards, app.state.lists.views.database]:           # nothing goes on there, and it counts as well
        assert not shard.breaker.open
        running += len(shard.ask("SELECT * FROM pg_stat_activity WHERE datname = current_database() AND state = 'active' AND pid <> pg_backend_pid()"))
    record_property("still running in the database", running)
    assert running == 0
    assert cal.get("/api/items").status_code == 200         # the same list without words is quick


def test_confirming_stays_quick_while_many_search(slow, record_property):
    app, ana, ben, cal = slow
    threads, seen = crowd(cal, 60, 6)
    time.sleep(0.5)
    longest = longest_confirmation(ana, ben)
    for _ in range(5):                                      # a place may just be free, and then he waits a second for nothing
        began = time.monotonic()
        answer = ben.web.get("/api/items?name=tent")
        if "Many people" in answer.text:
            break
    assert (answer.status_code, answer.json()["refused"]) == (503, "Many people are searching at this moment. Try again in a few seconds.")
    assert time.monotonic() - began < 0.5
    assert ben.get("/api/borrowing").status_code == 200     # what belongs to a loan is not in that share
    [t.join() for t in threads]
    record_property("longest confirmation in ms", f"{longest * 1000:.0f}")
    record_property("searches answered", seen[200])
    record_property("searches refused", seen[503])
    assert longest < 2 and set(seen) == {503}
    assert ben.get("/api/items").status_code == 200         # every place was given back


def test_without_a_share_the_searches_take_every_thread(new_url, monkeypatch, record_property):
    """The same, and each search is still given up after a second. A limit of time is not enough."""
    monkeypatch.setattr(api, "SEARCHES_AT_ONCE", 1000)
    make_searches_slow(url := new_url())
    with running(demo_app(url)) as address:
        ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        threads, seen = crowd(cal, 60, 6)
        time.sleep(0.5)
        longest = longest_confirmation(ana, ben, rounds=2)
        record_property("longest confirmation in ms", f"{longest * 1000:.0f}")
        [t.join() for t in threads]
        assert longest > 1, seen


def test_a_place_is_given_back_after_an_error_too(app, people, monkeypatch):
    ana, ben, cal = people
    monkeypatch.setattr(app.state.lists, "search", lambda *_: 1 / 0)
    for _ in range(3 * api.SEARCHES_AT_ONCE):
        assert cal.get("/api/items").status_code == 500
    monkeypatch.undo()
    assert cal.get("/api/items").status_code == 200


# --- repeats ---------------------------------------------------------------------------------------------------------------------------

def test_whoever_waits_for_a_bucket_does_not_ask_all_the_time(new_url, record_property):
    """The drill is on its way between two shards for longer than anybody waits. In Challenge 15 each one asked every shard 94 times."""
    url = new_url()
    catalog, mover = catalog_on(open_database(url), 1), open_database(url)
    with mover.shards[1].connection() as db:
        db.execute("UPDATE buckets SET moving_to = 1 WHERE bucket = 1")
    rounds, look_round = [], catalog.shards.look_round
    catalog.shards.look_round = lambda: rounds.append(look_round())
    with pytest.raises(Unreachable), catalog.desk("EQ-1001"):
        pass
    record_property("questions in 2 seconds", len(rounds))
    assert 8 <= len(rounds) <= 25
    with mover.shards[1].connection() as db:
        db.execute("UPDATE buckets SET moving_to = NULL WHERE bucket = 1")
    with catalog.desk("EQ-1001") as desk:
        assert desk.item.display_code == "EQ-1001"
