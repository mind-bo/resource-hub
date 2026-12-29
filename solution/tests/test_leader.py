"""One of several announcers does the work, and another one takes over if it stops. Whoever was replaced can do no harm, however long it slept."""
import os
import random
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path

import psycopg
import pytest
from confluent_kafka import KafkaException, Producer

import leader
import move_items
from database import Unreachable
from explain import explain, read
from helpers import BORROWER, OTHER, OWNER, at, in_shards, open_database, urls_of
from leader import Lease
from log import Log, tracing
from test_events import (GO_ON, announce, announcer_of, booked, catalog, deliver, effects, in_order, in_topic, in_turn, new_topic, ready, same_as_original, terms, there, waiting,  # noqa: F401
                         yes)
from test_lists import something_happens
from topic import Topic

HERE = Path(__file__).parent


@pytest.fixture
def quick(monkeypatch):
    """A lease that ends soon, so that a test need not wait."""
    monkeypatch.setattr(leader, "LENGTH", 0.6)
    monkeypatch.setattr(leader, "RENEW", 0.2)


def messages(there) -> list:
    return [m for some in there.from_the_start() for m in some]


def lost(catalog, there) -> int:
    """How many events of the shards are not in the topic?"""
    return len({(f"EQ-{r['item_id']}", r["id"]) for r in in_shards(catalog, "SELECT item_id, id FROM activity")} - {(e.item, e.number) for e in in_topic(there)})


def check(catalog, there) -> int:
    """All of it is there, in the right order and from one leader after the other. How many came more than once?"""
    events = in_topic(there)
    assert waiting(catalog) == 0
    assert {(e.item, e.number) for e in events} == {(f"EQ-{r['item_id']}", r["id"]) for r in in_shards(catalog, "SELECT item_id, id FROM activity")}
    assert in_order(events) and in_turn(there), terms(there)
    return len(events) - len({(e.item, e.number) for e in events})


@contextmanager
def at_work(one, stopped):
    """An announcer in a thread of its own. It ends with the test, also if the test fails. Else it would go on for ever, and the whole run with it."""
    thread = threading.Thread(target=one.run, args=[stopped])
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join()


def until(what, seconds=60) -> float:
    began = time.monotonic()
    while not what():
        assert time.monotonic() - began < seconds
        time.sleep(0.01)
    return time.monotonic() - began


# --- the lease ----------------------------------------------------------------------------------------------------------------

def test_of_many_who_ask_at_once_one_leads(new_database, quick, record_property):
    people, lead = new_database().people, []
    with ThreadPoolExecutor(20) as threads:
        leases = list(threads.map(lambda n: Lease(people, "x", f"number {n}"), range(20)))         # the table is new, too
        for term in range(1, 6):
            took = sorted(threads.map(Lease.take, leases))
            lead.append(sum(took))
            assert took == [False] * 19 + [True]
            assert [one.term for one in leases].count(term) == 1 and max(one.term for one in leases) == term
            time.sleep(0.7)
    record_property("asked", f"{len(leases)}, in each of {len(lead)} terms")
    record_property("lead", ", ".join(map(str, lead)))


def test_a_lease_is_renewed_given_back_and_lost(new_database, quick, record_property):
    people = new_database().people
    a, b, other = Lease(people, "x", "a"), Lease(people, "x", "b"), Lease(people, "another job", "b")
    assert a.take() and other.take() and not a.take()           # it does not matter who has it: it is not over
    for _ in range(5):
        time.sleep(0.3)
        assert a.renew() and a.holds() and not b.take()
    time.sleep(0.7)
    assert a.renew()                                            # over, but nobody took it
    time.sleep(0.7)
    assert b.take() and b.term == 2
    renewed, gave_back = a.renew(), a.give_back()
    row = people.ask("SELECT * FROM leases WHERE name = 'x'")[0]
    record_property("the old leader could renew, and give back", f"{renewed}, {gave_back}")
    record_property("the leader", row["holder"])
    record_property("the term", row["term"])
    assert not renewed and not a.holds() and not a.holds()      # lost, and it stays lost
    assert not gave_back and (row["holder"], row["term"]) == ("b", 2) and b.renew()         # an old leader cannot take away what is not its own any more
    assert b.give_back() and a.take() and a.term == 3           # at once


def test_without_people_the_leader_goes_on_and_nobody_else_begins(new_database, quick, monkeypatch, record_property):
    people = new_database().people
    a, b = Lease(people, "x", "a"), Lease(people, "x", "b")
    assert a.take()
    connection = type(people).connection
    monkeypatch.setattr(type(people), "connection", lambda self: (_ for _ in ()).throw(Unreachable("people")))
    time.sleep(0.7)
    goes_on, nobody_knows = a.holds(), 0
    for question in (a.renew, b.take):                          # who asks because it must be sure, hears that nobody knows
        with pytest.raises(Unreachable):
            question()
        nobody_knows += 1
    record_property("leaders while people was away", f"{goes_on + (b.term > 0)}, in term {a.term}")
    assert goes_on and nobody_knows == 2
    monkeypatch.setattr(type(people), "connection", connection)
    assert b.take()
    time.sleep(0.2)
    assert not a.holds()


# --- why not simply a lock, and why not only a lease ---------------------------------------------------------------------------

HOLDER = """import sys, time, psycopg
with psycopg.connect(sys.argv[1], autocommit=True) as db:
    db.execute("SELECT pg_advisory_lock(19)")
    print("it is mine", flush=True)
    time.sleep(1000)"""


@pytest.mark.parametrize("fault, free", [(signal.SIGKILL, True), (signal.SIGSTOP, False)])
def test_a_lock_of_the_connection_is_gone_with_the_dead_but_not_with_the_frozen(new_database, fault, free, record_property):
    url = new_database().people.url
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, url], stdout=subprocess.PIPE, text=True)
    holder.stdout.readline()
    with psycopg.connect(url, autocommit=True) as db:
        ask = lambda: db.execute("SELECT pg_try_advisory_lock(19)").fetchone()[0]
        assert not ask()
        holder.send_signal(fault)
        if free:
            took = until(ask, 5)
            record_property("after the kill", f"free after {took:.2f} s")
        else:
            time.sleep(5)
            got = ask()
            record_property("while frozen", "free after 5 s" if got else "not free after 5 s")
            assert not got                                      # and so for as long as it sleeps
    holder.kill()
    holder.wait()


class NoFence(Topic):
    """The way of Challenge 18: Kafka takes the events from everybody."""

    def shut_out_others(self, go_on):
        self.producer = Producer(self.settings | {"enable.idempotence": True})
        return True

    def send(self, events, term, go_on):
        for key, event in events:
            self.producer.produce(self.name, event, key, headers={"term": str(term)})
        return self.producer.flush(10) == 0


def terms_of(there, item="EQ-1001") -> list[int]:
    """Who sent each event of this item, in the order in which they lie in the topic."""
    return [int(dict(m.headers())["term"]) for m in messages(there) if m.key().decode() == item]


def story(catalog, there, kind, monkeypatch, log=None) -> list[int]:
    """A leads, asks for the events, and sleeps. B takes over, sends them and a later one. A wakes up and goes on in the middle of its line."""
    a, b = announcer_of(catalog, there, "a", log), announcer_of(catalog, there, "b")
    a.topic.__class__ = b.topic.__class__ = kind
    booked(catalog)
    send, stopped = a.topic.send, threading.Event()

    def sleeps(events, term, go_on):
        if events[0][0] != "EQ-1001":                           # that one is in the other shard
            return send(events, term, go_on)
        assert go_on()                                          # it looked just now, and all was well
        time.sleep(0.7)
        assert b.lease.take() and b.topic.shut_out_others(yes)
        while b.work(yes):
            pass
        with catalog.desk("EQ-1001", BORROWER) as desk:
            desk.cancel(BORROWER, "R-1")
        while b.work(yes):
            pass
        stopped.set()
        return send(events, term, yes)
    monkeypatch.setattr(a.topic, "send", sleeps)
    assert a.lease.take()
    with tracing(log):
        a.lead(stopped)
    return [e.number for e in in_topic(there) if e.item == "EQ-1001"]


def test_a_lease_alone_does_not_stop_who_sleeps_in_the_middle_of_a_line(catalog, there, quick, monkeypatch, record_property):
    numbers = story(catalog, there, NoFence, monkeypatch)
    record_property("the topic", f"events {', '.join(map(str, numbers))}, from the leaders of term {', '.join(map(str, terms_of(there)))}")
    assert numbers == [1, 2, 3, 4, 5, 1, 2, 3, 4]
    assert not in_turn(there)
    before = effects(catalog)
    deliver(catalog, there)                                     # our own readers survive it
    assert effects(catalog) != before
    same_as_original(catalog, there)


def test_with_the_fence_its_events_are_refused(catalog, there, quick, tmp_path, monkeypatch, record_property):
    numbers = story(catalog, there, Topic, monkeypatch, Log(tmp_path / "a.log"))
    record_property("the topic", f"events {', '.join(map(str, numbers))}, from the leaders of term {', '.join(map(str, terms_of(there)))}")
    refused = [line["error"] for line in read(tmp_path / "a.log") if line["event"] == "not-sent"]
    record_property("the refusal", ", ".join(refused))
    assert numbers == [1, 2, 3, 4, 5] and refused == ["_FENCED"]
    check(catalog, there)


def test_whoever_is_shut_out_in_the_middle_of_sending_says_why(there, record_property):
    """Slow enough for the library to hear the refusal between two events. Then produce() only says that something is wrong for good, and not what."""
    old, new = (Topic(there.settings["bootstrap.servers"], there.name) for _ in range(2))
    assert old.shut_out_others(yes) and new.shut_out_others(yes)
    producer, answers = old.producer, []

    class Slow:
        def __getattr__(self, name):
            return getattr(producer, name)

        def produce(self, *words, **more):
            try:
                producer.produce(*words, **more)
            except KafkaException as problem:
                answers.append(problem.args[0].name())
                raise
            time.sleep(0.5)
    old.producer = Slow()
    with pytest.raises(KafkaException) as refused:
        old.send([("EQ-1001", "{}")] * 3, 1, yes)
    record_property("produce said", ", ".join(answers))
    record_property("the refusal", refused.value.args[0].name())
    assert answers == ["_FATAL"] and refused.value.args[0].name() == "_FENCED"
    assert new.send([("EQ-1001", "{}")], 2, yes) and terms(there) == [[2] if some else [] for some in terms(there)]      # and nothing of it is there


@pytest.mark.parametrize("looks_again", [True, False])
def test_whoever_shuts_out_others_must_look_again_whether_it_leads(catalog, there, quick, monkeypatch, looks_again, record_property):
    """A takes the lease and sleeps, before it has said a word to Kafka. When it wakes up, it is the newest for Kafka, and shuts out B."""
    a, b = announcer_of(catalog, there, "a"), announcer_of(catalog, there, "b")
    booked(catalog)
    assert a.lease.take()
    time.sleep(0.7)
    assert b.lease.take() and b.topic.shut_out_others(yes) and b.lease.renew() and b.announce(catalog.shards.shards[0], yes)
    monkeypatch.setattr(a.lease, "holds", lambda: True)         # if Kafka is slow, A asks this while it waits, and might hear the truth too early
    if not looks_again:
        monkeypatch.setattr(a.lease, "renew", lambda: True)
    stopped, work = threading.Event(), a.work
    monkeypatch.setattr(a, "work", lambda go_on: work(go_on) and stopped.set())
    a.lead(stopped)
    with pytest.raises(KafkaException) as refused:              # B has done nothing wrong, and is refused as well
        b.announce(catalog.shards.shards[1], yes) or b.topic.send([("EQ-1001", "{}")], 2, yes)
    assert refused.value.args[0].name() == "_FENCED"
    record_property("terms in the topic", "; ".join(f"partition {n}: {', '.join(map(str, some))}" for n, some in enumerate(terms(there)) if some))
    assert any(1 in some for some in terms(there)) != looks_again       # did A send after B?
    if looks_again:
        assert b.lease.renew() and b.topic.shut_out_others(yes) and b.lease.renew()            # a new producer, and it goes on
        while b.work(yes):
            pass
        check(catalog, there)


# --- the "done when" -------------------------------------------------------------------------------------------------------------

def one_that_freezes(catalog, there, point):
    url = catalog.shards.people.url
    return subprocess.Popen([sys.executable, HERE / "stopping_reader.py", str(point), "announcer", there.settings["bootstrap.servers"], there.name, "SIGSTOP"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])})


def test_a_leader_is_frozen_at_every_point_and_wakes_up_after_its_successor_has_worked(new_url, new_topic, record_property):
    """A real process. Meanwhile the new leader has sent more, and the bucket has moved. (Killed at every point: see test_events.py.)"""
    def start():
        catalog, there = ready(new_url(), 2), new_topic()
        booked(catalog), booked(catalog, "EQ-1002")
        return catalog, there

    first = one_that_freezes(*start(), 0)
    points = first.communicate()[0].strip().split(",")
    assert first.returncode == 0 and len(points) > 20
    twice, ended, missing = Counter(), Counter(), []

    def stop(point):
        catalog, there = start()
        old = one_that_freezes(catalog, there, point)
        _, status = os.waitpid(old.pid, os.WUNTRACED)
        frozen = os.WIFSTOPPED(status)
        assert frozen or status == 0                            # Kafka is asked again if it needs more than half a second, so a run may have a few points more or less
        try:
            with at_work(announcer_of(catalog, there, "new"), threading.Event()):
                until(lambda: waiting(catalog) == 0)
                move_items.move(open_database(catalog.shards.people.url), 1, 1)
                with catalog.desk("EQ-1001", BORROWER) as desk:
                    desk.cancel(BORROWER, "R-1")
                until(lambda: waiting(catalog) == 0)
                if frozen:
                    os.kill(old.pid, signal.SIGCONT)
                    said = old.stderr.read()
                    assert os.waitpid(old.pid, 0)[1] == 0, said
                    assert '"not-sent"' not in said or "_FENCED" in said, said          # no other reason to stop
                    ended["Kafka refused it" if "_FENCED" in said else "it asked people first"] += 1
                with catalog.desk("EQ-1002", BORROWER) as desk:
                    desk.cancel(BORROWER, "R-1")
                until(lambda: waiting(catalog) == 0)
        finally:
            old.kill()                                          # only if it is still there
        old.stdout.close(), old.stderr.close()
        missing.append(lost(catalog, there))
        twice[points[point - 1]] += check(catalog, there) > 0
        deliver(catalog, there)
        same_as_original(catalog, there)
        catalog.shards.close()

    with ThreadPoolExecutor(4) as threads:
        list(threads.map(stop, range(1, len(points) + 1)))
    print(f"\n{len(points)} points {dict(Counter(points))}. Events came twice after: {dict(+twice)}. How it ended: {dict(ended)}")
    record_property("points", len(points))
    record_property("refused by Kafka", ended["Kafka refused it"])
    record_property("asked people first", ended["it asked people first"])
    record_property("events missing", sum(missing))
    record_property("events twice", ", ".join(f"after {what}: {times} times" for what, times in sorted((+twice).items())) or 0)
    assert ended["Kafka refused it"] > 5 and ended.total() > len(points) - 5


PROGRAM = f"""import sys; sys.path.insert(0, {str(HERE.parent)!r}); import announcer, leader, topic
leader.LENGTH, leader.RENEW = 0.6, 0.2
topic.Topic.__init__.__defaults__ = (sys.argv.pop(),)
announcer.main()"""


@pytest.mark.parametrize("count", [2, 5])
def test_announcers_are_frozen_killed_and_stopped_at_random(catalog, there, tmp_path, count, record_property):
    """Real programs, while people book and buckets move. Whatever happens, one leader comes after the other."""
    url, dice, done, problems = catalog.shards.people.url, random.Random(count), threading.Event(), []
    env = os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "KAFKA_URL": there.settings["bootstrap.servers"]}

    def begin(n):
        with open(tmp_path / f"said-{n}", "w") as said:
            return subprocess.Popen([sys.executable, "-c", PROGRAM, "--name", f"announcer-{n}", there.name], env=env, cwd=tmp_path, stdout=said, stderr=subprocess.DEVNULL)

    def live():
        mine, mover, n = random.Random(count), open_database(url), 0
        while not done.is_set():
            try:
                something_happens(catalog, mine)
                if (n := n + 1) % 20 == 0:
                    move_items.move(mover, 1 + n // 20 % 4, 1 + n // 80 % 2)
            except Exception as problem:
                problems.append(problem)
            time.sleep(0.03)

    def leaders():
        return {int(dict(m.headers())["term"]) for m in messages(there)}

    def disturb(n, turn):
        mine, over = random.Random(f"{count} {n} {turn}"), time.monotonic() + 25
        while time.monotonic() < over:
            time.sleep(mine.uniform(0.2, 3))
            what = mine.choice(["pause", "pause", "pause", "kill", "stop"])
            counted[what] += 1
            if what == "pause":
                programs[n].send_signal(signal.SIGSTOP)
                time.sleep(mine.uniform(0.1, 2))
                programs[n].send_signal(signal.SIGCONT)
            else:
                programs[n].send_signal(signal.SIGKILL if what == "kill" else signal.SIGTERM)
                programs[n].wait()
                programs[n] = begin(n)
    counted, programs = Counter(), [begin(n) for n in range(count)]
    life = threading.Thread(target=live)
    life.start()
    try:
        with ThreadPoolExecutor(count) as threads:
            for turn in range(4):                               # on a busy machine, some lead too briefly to send anything
                list(threads.map(disturb, range(count), [turn] * count))
                if len(leaders()) > 3:
                    break
        done.set()
        life.join()
        until(lambda: waiting(catalog) == 0)
        until(lambda: all("is ready" in (tmp_path / f"said-{n}").read_text() for n in range(count)))    # one may have been started just now
        [p.send_signal(signal.SIGTERM) for p in programs]
        assert [p.wait() for p in programs] == [0] * count and problems == []
    finally:                                                    # or they would go on after a failure
        done.set()
        life.join()
        [p.kill() for p in programs]
    record_property("what was done to them", ", ".join(f"{what}: {times}" for what, times in sorted(counted.items())))
    record_property("events", len(messages(there)))
    record_property("events missing", lost(catalog, there))
    twice, all_ = check(catalog, there), messages(there)
    record_property("twice", twice)
    record_property("leaders", len(leaders()))
    lines = [line for n in range(count) for line in read(tmp_path / f"announcer-{n}.log")]
    said = Counter(line["event"] for line in lines) | Counter(line["error"] for line in lines if line["event"] == "not-sent")
    print(f"\n{count} announcers, {dict(counted)}: {len(all_)} events, {twice} of them again, from {len(leaders())} leaders."
          f" {said['leads']} times one began, {said['replaced']} were replaced, {said['_FENCED']} refused by Kafka")
    assert len(leaders()) > 3 and len(all_) > 100
    assert {line["error"] for line in lines if line["event"] == "not-sent"} <= {"_FENCED"}
    deliver(catalog, there)
    same_as_original(catalog, there)


# --- when a part is away -----------------------------------------------------------------------------------------------------------

def test_without_kafka_the_announcers_take_turns_and_nothing_is_lost(catalog, there, kafka, quick, monkeypatch, record_property):
    """Longer than a transaction may take. Who cannot send lets go, for the other one may have a better way to Kafka."""
    monkeypatch.setattr("topic.ALL_OF_IT", 3)
    there.settings["socket.timeout.ms"] = 3000
    booked(catalog)
    a, b, stopped = announcer_of(catalog, there, "a"), announcer_of(catalog, there, "b"), threading.Event()
    with at_work(a, stopped), at_work(b, stopped):
        until(lambda: waiting(catalog) == 0)
        subprocess.run(["docker", "pause", kafka[1]], check=True, capture_output=True)
        try:
            with catalog.desk("EQ-1001", BORROWER) as desk:
                desk.cancel(BORROWER, "R-1")
            time.sleep(8)
            assert waiting(catalog) == 1 and max(a.lease.term, b.lease.term) >= 3
        finally:
            subprocess.run(["docker", "unpause", kafka[1]], check=True, capture_output=True)
        took = until(lambda: waiting(catalog) == 0)
        print(f"\nback after {took:.1f} s, in term {max(a.lease.term, b.lease.term)}")
        record_property("seconds until it was back", round(took, 1))
        record_property("events lost", lost(catalog, there))
    check(catalog, there)


def test_without_people_the_events_still_go_out(catalog, there, quick, monkeypatch, record_property):
    a, stopped = announcer_of(catalog, there, "a"), threading.Event()
    with ExitStack() as both:
        both.enter_context(at_work(a, stopped))
        until(lambda: waiting(catalog) == 0)
        monkeypatch.setattr(Lease, "_ask", lambda self, question: (_ for _ in ()).throw(Unreachable("people")))
        b = announcer_of(catalog, there, "b")
        both.enter_context(at_work(b, stopped))
        time.sleep(0.7)
        booked(catalog)
        until(lambda: waiting(catalog) == 0, 10)
        record_property("events while people was away", len(in_topic(there)))
        record_property("leaders", f"a in term {a.lease.term}, b in term {b.lease.term}")
        assert b.lease.term == 0
        monkeypatch.undo()
        monkeypatch.setattr(leader, "LENGTH", 0.6)
        until(lambda: b.lease.term == 2 or a.lease.renew(), 10)
    announce(catalog, there)
    check(catalog, there)


# --- what one can see ----------------------------------------------------------------------------------------------------------------

def test_the_log_and_the_tool_say_who_leads(catalog, there, quick, tmp_path, monkeypatch, capsys, record_property):
    monkeypatch.setenv("PEOPLE_URL", catalog.shards.people.url)
    a, b = (announcer_of(catalog, there, f"announcer-{n}", Log(tmp_path / f"{n}.log")) for n in "ab")
    leader.main()
    assert f"{there.name}: nobody leads. The last one was nobody, in term 0" in capsys.readouterr().out
    booked(catalog)
    stopped = threading.Event()
    with ExitStack() as both:
        both.enter_context(at_work(a, stopped))
        until(lambda: waiting(catalog) == 0)
        leader.main()
        tool = capsys.readouterr().out
        record_property("the tool says", tool.strip().removeprefix(f"{there.name}: "))
        assert f"{there.name}: announcer-a leads in term 1, since " in tool
        monkeypatch.setattr(a.lease, "holds", lambda: True)         # it sleeps, and does not renew
        both.enter_context(at_work(b, stopped))
        until(lambda: b.lease.term == 2)
        until(lambda: any(line["event"] == "replaced" for line in read(tmp_path / "a.log")) or booked_again(catalog))
    log = list(read(tmp_path / "a.log"))
    [id] = {line["id"] for line in log if line["event"] == "leads"}
    said = explain(log, id)
    record_property("the log says", " ".join(said.split()))
    assert "leads the announcers now, in term 1" in said and "Kafka refused its events, for somebody newer has shut it out" in said and "It was replaced" in said
    log = list(read(tmp_path / "b.log"))
    [id] = {line["id"] for line in log if line["event"] == "leads"}
    assert "It let go of its lease" in explain(log, id)
    monkeypatch.setenv("PEOPLE_URL", "postgresql://x:x@127.0.0.1:1/x")
    with pytest.raises(SystemExit, match="The database people does not answer"):
        leader.main()


def booked_again(catalog) -> bool:
    with catalog.desk("EQ-1002", OWNER) as desk:
        desk.set_paused(OWNER, not desk.item.paused)
    time.sleep(0.1)
    return False
