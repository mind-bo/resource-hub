"""The same rules through real connections."""
import socket
import threading
from collections import Counter
from contextlib import suppress

import pytest

from catalog import Catalog
from clock import TestClock
from console import DeskConsole
from helpers import DETROIT, DRILL, at
from main import counted_codes
from members import Members
from server import LONGEST_LINE, DeskServer
from test_races import at_once

PEOPLE = 100
ITEMS = 20


class Terminal:
    """What client.py does, without the keyboard."""

    def __init__(self, address, name=None):
        self.socket = socket.create_connection(address, timeout=60)
        self.stream = self.socket.makefile("rw", encoding="utf-8", newline="\n")
        if name:
            self.type(f"as {name}")

    def type(self, line):
        self.stream.write(line + "\n")
        self.stream.flush()
        return self.read()

    def read(self):
        lines = []
        while (line := self.stream.readline()) not in ("\n", ""):
            lines.append(line.removesuffix("\n"))
        return lines

    def leave(self):
        self.stream.close()
        self.socket.close()


@pytest.fixture
def desk_server():
    """A running server: Ana owns every item, all open from 2 PM to 6:30 PM. It is 2 PM."""
    members = Members()
    ana = members.add("Ana", "Ann Arbor, MI")
    for n in range(PEOPLE):
        members.add(f"P{n}", "Ann Arbor, MI")
    catalog = Catalog(TestClock(at(9, 14)), counted_codes(4821))
    for _ in range(ITEMS):
        with catalog.desk(catalog.list_item(ana.id, **DRILL)) as desk:
            desk.add_window(ana.id, at(9, 14), at(9, 18, 30))
    server = DeskServer(lambda: DeskConsole(catalog, members, DETROIT), port=0)
    server.address = server.listener.getsockname()
    server.catalog = catalog

    def run():
        with suppress(OSError):                 # the listener is closed below
            server.run()
    threading.Thread(target=run, daemon=True).start()
    yield server
    server.listener.shutdown(socket.SHUT_RDWR)
    server.listener.close()


def test_100_terminals_race_for_each_of_20_slots(desk_server, record_property):
    terminals = [Terminal(desk_server.address, f"P{n}") for n in range(PEOPLE)]
    counted = Counter()
    try:
        for n in range(ITEMS):
            answers = at_once(*[lambda t=t: t.type(f"borrow EQ-{1001 + n} 17:00") for t in terminals])
            lines = [next(line for line in a if not line.startswith("*")) for a in answers]
            confirmed = sum(" is Confirmed. Pickup code " in line for line in lines)
            taken = sum(line.startswith("Refused: The slot is taken for part of that time.") for line in lines)
            counted.update({"slots": 1, "confirmed": confirmed, "slot is taken": taken})
            assert confirmed == 1
            assert taken == 99
    finally:                                    # also when a slot went wrong
        for name, number in counted.items():
            record_property(name, number)
    for t in terminals:
        t.leave()


def test_the_loser_is_shown_the_next_free_time(desk_server, record_property):
    ben, cal = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "P2")
    assert "Confirmed" in ben.type("borrow EQ-1001 17:00")[0]
    answer = cal.type("borrow EQ-1001 15:00")
    record_property("the answer", answer[0])
    assert answer == [
        "Refused: The slot is taken for part of that time."
        " The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.", "P2> "]


def test_each_terminal_has_its_own_person(desk_server):
    nobody, ana, ben = Terminal(desk_server.address), Terminal(desk_server.address, "Ana"), Terminal(desk_server.address, "P1")
    assert nobody.type("status EQ-1001") == ["Refused: Say who you are first, such as: as Ben.", "nobody> "]
    assert ana.type("") == ["Ana> "] and ben.type("") == ["P1> "]


def test_half_a_line_is_not_a_command(desk_server):
    ben, cal = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "P2")
    ben.socket.sendall(b"borrow EQ-1001 17:00")         # no end of line
    ben.leave()
    assert "Confirmed" in cal.type("borrow EQ-1001 17:00")[0]
    assert len(desk_server.catalog.desks["EQ-1001"].reservations) == 1


def test_a_whole_line_counts_even_if_nobody_reads_the_answer(desk_server):
    ben, ana = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "Ana")
    ben.socket.sendall(b"borrow EQ-1001 17:00\n")
    ben.leave()
    for _ in range(100):
        news = "\n".join(ana.type("mine"))
        if "R-1" in news:
            break
        threading.Event().wait(0.02)
    assert "R-1 is Confirmed for P1" in news


def test_a_terminal_that_does_not_read_holds_up_nobody(desk_server):
    stuck, cal = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "P2")

    def flood():
        with suppress(OSError):
            stuck.socket.sendall(b"help\n" * 20_000)    # far more than the connection can hold
    threading.Thread(target=flood, daemon=True).start()
    threading.Event().wait(0.3)
    assert "Confirmed" in cal.type("borrow EQ-1001 17:00")[0]
    stuck.socket.close()


def test_quit_ends_one_terminal(desk_server):
    ben, cal = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "P2")
    assert ben.type("quit") == []
    assert cal.type("") == ["P2> "]


@pytest.mark.parametrize("sent", [b"x" * (LONGEST_LINE + 1), b"\xff\xfe\n"])
def test_strange_input_does_not_stop_the_server(desk_server, sent):
    ben, cal = Terminal(desk_server.address, "P1"), Terminal(desk_server.address, "P2")
    ben.socket.sendall(sent)
    with suppress(ConnectionError):
        assert ben.read() in ([], ["Refused: That is not a command. Type help.", "P1> "])
    assert cal.type("") == ["P2> "]


def test_help_has_no_empty_line(desk_server):
    assert Terminal(desk_server.address, "P1").type("help")[-2].startswith("Times look like")
