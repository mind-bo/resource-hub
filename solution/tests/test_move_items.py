"""The "done when", second half: moving items between shards loses nothing, whatever people do and whenever the mover dies."""
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pytest

import lists
import move_items
from database import ReplicaDatabase, Unreachable
from gather import AllLists
from helpers import (BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, lists_of, move_or_finish, notifier_of, open_database, pass_on, saved, shard_url,
                     three_of_a_bucket, urls_of)
from lists import Filters
from models import Refused
from shards import BUCKETS
from test_lists import something_happens
from test_restart import catalog_later
from test_shards import check_places, everything

HERE = Path(__file__).parent
BUCKET = 1001 % BUCKETS


def lived_in(url, items=130, seed=1):
    """Many items with a history of every kind: bucket 1 has EQ-1001, EQ-2001 and EQ-3001."""
    catalog, dice = three_of_a_bucket(open_database(url), items), random.Random(seed)
    catalog.remind = lambda desk: notifier_of(catalog).reminders(desk)
    ours, codes = ["EQ-1001", "EQ-2001", "EQ-3001"], catalog.codes
    catalog.codes = lambda: ours                                        # so that these have most of the history
    for n in range(300):
        something_happens(catalog, dice)
        if n % 10 == 0:
            catalog.clock.advance(timedelta(hours=dice.randint(1, 20)))
    for code in ours:
        with catalog.desk(code) as desk:
            for key in "ab":
                desk.once(BORROWER, key, "asked", lambda: __import__("models").Answer(200, "{}"))
    catalog.codes = codes
    pass_on(catalog)
    for _ in range(10):                                                  # and some events still wait
        something_happens(catalog, dice)
    return catalog


def run_mover(url, *words, point=0, **more):
    return subprocess.Popen([sys.executable, HERE / "stopping_mover.py", str(point), *map(str, words)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])} | more)


def test_a_bucket_moves_with_everything_and_back(new_url):
    catalog = lived_in(url := new_url())
    mover, before = open_database(url), everything(catalog.shards)
    for to in (1, 1, 2):
        rows = move_items.move(mover, BUCKET, to)
        check_places(mover)
        assert everything(mover) == before
        print(rows)
    assert min(move_items.move(mover, BUCKET, 1).values()) > 0          # there was something of every kind


def test_killed_at_every_point_and_run_again(new_url, record_property):
    """Before each statement and around each commit. After each kill: no bucket in two shards, and the product goes on, or says that
    it cannot. After the next run, every row is there once."""
    catalog, found = lived_in(url := new_url()), Counter()
    before, copy, lost = everything(catalog.shards), catalog_later(url, catalog.clock.now()), 0
    points = int(re.search(r"points (\d+)", run_mover(url, BUCKET, 1).communicate()[0])[1])
    to = 2
    for point in range(1, points + 1):
        killed = run_mover(url, BUCKET, to, point=point)
        killed.communicate(timeout=60)
        assert killed.returncode == -signal.SIGKILL, point
        owners = [n for n, shard in enumerate(copy.shards.shards, start=1)
                  if shard.ask("SELECT * FROM buckets WHERE bucket = %s AND moving_to IS NULL", [BUCKET])]
        assert len(owners) <= 1, point
        found[{(): "nobody", (to,): "new"}.get(tuple(owners), "old")] += 1
        if owners:
            with copy.look("EQ-1001"):                                  # wherever it is now, a copy finds it, and it can be changed
                pass
            with copy.desk("EQ-1001"):
                pass
        elif found["nobody"] == 1:                                      # the one bad place: it is given and not taken
            began = time.monotonic()
            with pytest.raises(Unreachable), copy.desk("EQ-1001"):
                pass
            assert 1.9 < time.monotonic() - began < 3
            with copy.desk("EQ-1002"):                                  # and it concerns this bucket only
                pass
        again = run_mover(url, *(["--finish"] if point % 2 and not owners else [BUCKET, to]))
        assert "Traceback" not in again.communicate(timeout=60)[1] and again.returncode == 0, point
        copy.shards.look_round()
        check_places(copy.shards)
        after = everything(copy.shards)
        lost += sum(len(set(rows) - set(after[table])) for table, rows in before.items())
        assert after == before, point
        assert copy.shards.where[BUCKET] is copy.shards.shards[to - 1]
        to = 3 - to
    record_property("points", points)
    record_property("bucket in the old shard", found["old"])
    record_property("in none", found["nobody"])
    record_property("in the new one", found["new"])
    record_property("rows lost", lost)
    assert min(found[where] for where in ("old", "new", "nobody")) > 1


def test_a_mover_that_freezes_with_the_lock_loses_everything(new_url, record_property):
    """It sleeps in the middle of the copy. After two seconds the shards close its connections, and with them go its locks. A second
    mover does the work, and somebody books. When the first one wakes up, it can write nowhere."""
    catalog = lived_in(url := new_url())
    points = int(re.search(r"points (\d+)", run_mover(url, BUCKET, 1).communicate()[0])[1])
    move_items.move(open_database(url), BUCKET, 2)
    frozen = run_mover(url, BUCKET, 1, point=points // 3, FREEZE="yes")
    time.sleep(1)
    began = time.monotonic()
    with catalog.desk("EQ-1001"):
        pass
    record_property("seconds that a booking waited", f"{time.monotonic() - began:.1f}")
    assert run_mover(url, BUCKET, 1).communicate(timeout=30)[0].startswith("points")
    with catalog.desk("EQ-1001") as desk:
        desk.edit(OWNER, condition_notes="written later")
    before = everything(catalog.shards)
    frozen.send_signal(signal.SIGCONT)
    reads = frozen.communicate(timeout=30)[1]
    after = everything(catalog.shards)
    record_property("the frozen one reads", reads.strip().splitlines()[-1])
    record_property("rows it wrote", sum(len(set(rows) ^ set(before[table])) for table, rows in after.items()))
    assert "does not answer. Run it again" in reads
    check_places(catalog.shards)
    assert after == before and saved(catalog).item.condition_notes == "written later"


def test_two_movers_at_once(new_url, record_property):
    """The first one sleeps between two transactions, so it keeps its locks, and the second one is refused."""
    catalog = lived_in(url := new_url())
    before, points = everything(catalog.shards), int(re.search(r"points (\d+)", run_mover(url, BUCKET, 1).communicate()[0])[1])
    frozen = run_mover(url, BUCKET, 2, point=6, FREEZE="yes")
    time.sleep(1)
    second = run_mover(url, BUCKET, 2).communicate(timeout=30)[1]
    record_property("the second one reads", second.strip().splitlines()[-1])
    assert "Somebody else is moving items" in second
    frozen.send_signal(signal.SIGCONT)
    first = frozen.communicate(timeout=30)[0]
    record_property("the first one reads", next(line for line in first.splitlines() if "Bucket" in line))
    assert "Bucket 1 is in shard 2" in first
    check_places(catalog.shards)
    assert everything(catalog.shards) == before


# --- while people use the product ------------------------------------------------------------------------------------------------

def test_moves_under_load_lose_nothing_and_do_nothing_twice(new_url, record_property):
    """Eight people at two copies book, cancel and read, on six items in two buckets, while these buckets move 20 times.
    Everything that was answered is there, once, and nothing else."""
    url = new_url()
    copies = [three_of_a_bucket(open_database(url)), catalog_later(url, FRIDAY_10AM)]
    codes, done, booked, longest = ["EQ-1001", "EQ-1002", "EQ-2001", "EQ-2002", "EQ-3001", "EQ-3002"], threading.Event(), [], [0.0]
    said, problems, count = Counter(), [], len(copies[0].codes())
    readers = [lists_of(c, ready=False) for c in copies]

    def book(who):
        dice, n = random.Random(who), 0
        while not done.is_set():
            catalog, code = dice.choice(copies), dice.choice(codes)
            start = at(9, 0) + timedelta(hours=dice.randrange(5000))
            n += 1
            began = time.monotonic()
            try:
                with catalog.desk(code, f"M-{200 + who}") as desk:
                    r = desk.approve(OWNER, desk.request_later(f"M-{200 + who}", start, start + timedelta(hours=1)).id)
                    if dice.random() < 0.3:
                        desk.cancel(f"M-{200 + who}", r.id)
                booked.append((code, r.id, f"M-{200 + who}", r.state, start))
                said["yes"] += 1
            except Refused:
                said["no"] += 1
            except Exception as problem:
                problems.append(problem)
            longest[0] = max(longest[0], time.monotonic() - began)

    def read(n):
        while not done.is_set():
            try:
                after, seen = None, []
                while True:
                    page = readers[n].search(OTHER, Filters(), "", after)
                    said["pages that lacked something"] += page.missing
                    assert not page.missing
                    seen += [line["code"] for _, line in page.lines]
                    if (after := page.next) is None:
                        break
                said["walks with a gap"] += not len(seen) == len(set(seen)) == count
                said["walks"] += 1
            except Exception as problem:
                problems.append(problem)

    threads = [threading.Thread(target=book, args=[n]) for n in range(8)] + [threading.Thread(target=read, args=[n]) for n in range(2)]
    [t.start() for t in threads]
    mover, moves = open_database(url), []
    try:
        for n in range(20):
            time.sleep(0.2)
            began = time.monotonic()
            bucket, to = (BUCKET, BUCKET + 1)[n % 2], 1 + n // 2 % 2 if n % 2 == 0 else 2 - n // 2 % 2
            mover.look_round()
            assert mover.where[bucket] is not mover.shards[to - 1]
            move_or_finish(mover, bucket, to)
            mover.look_round()
            assert mover.where[bucket] is mover.shards[to - 1]
            moves.append(time.monotonic() - began)
    finally:                                                        # also if a move fails, else they go on for ever
        done.set()
        [t.join() for t in threads]
    assert problems == [] and said["yes"] > 200 and said["walks"] > 5 and said["walks with a gap"] == 0
    check_places(mover)
    there = [(code, r.id, r.borrower_id, r.state, r.start) for code in codes for r in saved(copies[0], code).reservations]
    record_property("moves", len(moves))
    record_property("confirmed", said["yes"])
    record_property("lost", len(set(booked) - set(there)))
    record_property("twice", len(there) - len({(code, id) for code, id, *_ in there}))
    record_property("walks", said["walks"])
    record_property("walks with a gap", said["walks with a gap"])
    record_property("longest booking in milliseconds", f"{longest[0] * 1000:.0f}")
    assert sorted(there) == sorted(booked) and len({(code, id) for code, id, *_ in there}) == len(there)


class Careless(AllLists):
    """The fault: it takes what the shards say, and never asks whether they answered for every bucket once."""
    def _gather(self, ask, who=None, buckets=()):
        rows = []
        for shard in self.shards:
            rows += shard.read(who, lambda lists: ask(lists))
        from gather import Gathered
        return Gathered(rows)


def walk_during_moves(new_url, kind):
    """How many answers of 300 lacked an item or had one twice, while the bucket went to and fro?"""
    catalog = catalog_on(open_database(url := new_url()), 6)
    everyone, wrong, done = lists_of(catalog, kind=kind, ready=False), 0, threading.Event()
    mover = open_database(url)

    def go():
        while not done.is_set():
            for to in (1, 2):
                move_or_finish(mover, BUCKET, to)
    thread = threading.Thread(target=go)
    thread.start()
    try:
        for _ in range(300):
            codes = everyone.equipment(OWNER, None, list).lines
            wrong += [int(code[3:]) for code in codes] != [1006, 1005, 1004, 1003, 1002, 1001]
    finally:
        done.set()
        thread.join()
    return wrong


def test_no_list_lacks_an_item_or_has_it_twice_during_a_move(new_url, record_property):
    wrong = walk_during_moves(new_url, AllLists)
    record_property("answers", 300)
    record_property("wrong", wrong)
    assert wrong == 0
    wrong = walk_during_moves(new_url, Careless)
    record_property("wrong without the count", wrong)
    assert wrong > 0


def test_a_replica_that_has_not_heard_of_the_move(new_url, replica):
    """The replica of shard 2 still shows the drill, the one of shard 1 does not have it yet, or both have it. Nobody sees it twice."""
    catalog = catalog_on(open_database(url := new_url()), 4)
    everyone = lists_of(catalog, [ReplicaDatabase(replica.of(one), name="r") for one in urls_of(url)[1:]], may_lag=1000, ready=False)
    ids = lambda who: [int(line["code"][3:]) for _, line in everyone.search(who, Filters(), "").lines]
    replica.catch_up()
    replica.pause()
    with catalog.desk("EQ-1001", BORROWER) as desk:
        desk.borrow_now(BORROWER, at(8, 12))
    move_items.move(open_database(url), BUCKET, 1)
    for who in (OWNER, BORROWER, OTHER):
        assert ids(who) == [1001, 1002, 1003, 1004]
    with catalog.desk("EQ-1001", BORROWER) as desk:                     # Ben's own change is in shard 1 now
        desk.cancel(BORROWER, "R-1")
    assert everyone.activity(BORROWER)[0].lines[0]["what"].startswith("cancelled")
    replica.resume()
    replica.catch_up()
    assert ids(OTHER) == [1001, 1002, 1003, 1004]
    for shard in everyone.shards:
        shard.replica.database.pool.close()


def test_what_the_tool_says(new_url):
    catalog = lived_in(url := new_url())
    env = os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])}
    say = lambda *words: subprocess.run([sys.executable, HERE.parent / "move_items.py", *words], env=env, capture_output=True, text=True)
    assert "shard 1: 500 buckets, 64 items: 0 2 4" in say().stdout
    assert re.search(r"Bucket 1 is in shard 1. 3 items with \d+ other rows moved in", say("1", "1").stdout)
    assert "It was there already." in say("1", "1").stdout
    assert "shard 1: 501 buckets, 67 items" in say().stdout
    for wrong in (["1000", "1"], ["1", "3"], ["1", "0"], ["x"]):
        assert "python move_items.py 1 2" in say(*wrong).stderr
