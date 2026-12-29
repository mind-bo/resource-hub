"""The disk, and the order in which a machine does things."""
import random
import sqlite3

import pytest

import machine as program
from machine import Disk, Machine
from raft import AskVote, Copy, Line, Raft


def test_the_disk_gives_back_what_it_was_given(tmp_path):
    chance = random.Random(1)
    raft = Raft("one", ["two", "three"], lambda: 10)
    disk = Disk(str(tmp_path / "log.db"))
    for _ in range(200):
        raft.term += chance.randint(0, 1)
        raft.vote = chance.choice(["", "one", "two"])
        del raft.log[chance.randint(1, len(raft.log)):]
        raft.log += [Line(raft.term, f"a 'line' {chance.random()}", "k") for _ in range(chance.randint(0, 4))]
        disk.save(raft)
        again = Disk(str(tmp_path / "log.db"))
        assert (again.term, again.vote, again.log) == (raft.term, raft.vote, raft.log)
        again.db.close()


@pytest.fixture
def two(tmp_path, monkeypatch):
    monkeypatch.setattr(Machine, "deliver", lambda *_: None)            # letters stay in the queue
    return Machine("two", Disk(str(tmp_path / "log.db")))


def test_it_saves_before_it_speaks(two, monkeypatch, record_property):
    order = []
    save = two.disk.save
    monkeypatch.setattr(two.disk, "save", lambda raft: (order.append("save"), save(raft)))
    monkeypatch.setattr(two.letters["one"], "put_nowait", lambda message: order.append(type(message).__name__))
    two.step(lambda raft: raft.receive(AskVote(1, "one", 0, 0)))
    two.step(lambda raft: raft.receive(Copy(1, "one", 0, 0, [Line(1)], 0)))
    record_property("what came first", ", then ".join(order))
    assert order == ["save", "Vote", "save", "Copied"]


def test_a_machine_that_cannot_save_is_silent(two, monkeypatch, record_property):
    class Gone(Exception):
        pass

    def leave(_):
        raise Gone

    def full(_):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(program.os, "_exit", leave)
    monkeypatch.setattr(two.disk, "save", full)
    with pytest.raises(Gone):
        two.step(lambda raft: raft.receive(AskVote(1, "one", 0, 0)))
    record_property("letters sent", two.letters["one"].qsize())
    assert two.letters["one"].empty()


def test_a_full_queue_holds_nobody_up(two):
    for _ in range(50):
        two.step(lambda raft: raft.receive(AskVote(1, "one", 0, 0)))
    assert two.letters["one"].full()
