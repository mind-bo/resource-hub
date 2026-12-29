import pytest

from catalog import Catalog
from clock import TestClock
from console import DeskConsole, read_duration
from helpers import DETROIT, DRILL, FRIDAY_10AM, at
from itertools import count
from models import Refused

LIST = ('list name="Cordless power drill" category="Power tools" description="A second drill"'
        ' accessories="one battery, charger" condition=Worn area="Ann Arbor, MI"'
        ' address="12 Example Street" zone=America/Chicago')
WINDOW = "window EQ-1001 2027-01-08 09:00 2027-01-20 18:00"


def new_console():
    codes = count(4821)
    catalog = Catalog(TestClock(FRIDAY_10AM), lambda: str(next(codes)))
    catalog.list_item(**DRILL)
    return DeskConsole(catalog, DETROIT)


def run(capsys, *lines):
    console = new_console()
    for line in lines:
        assert console.handle(line)
    return capsys.readouterr().out.splitlines()


def test_request_is_read_in_the_items_time_zone():
    console = new_console()
    console.handle(LIST)
    for code in ("EQ-1001", "EQ-1002"):
        console.handle(f"window {code} 2027-01-09 09:00 18:00")
        console.handle(f"request {code} 2027-01-09 14:00 17:00")
    detroit, chicago = (d.reservations[0].start for d in console.catalog.desks.values())
    assert detroit == at(9, 14)
    assert chicago == at(9, 15)                 # 2 PM in Chicago is 3 PM in Detroit


def test_a_passed_deadline_is_announced(capsys):
    out = run(capsys, WINDOW, "request EQ-1001 2027-01-09 14:00 17:00", "wait 24h", "approve EQ-1001 R-1")
    assert "* Sat, Jan 9, 2027, 10:00 AM: EQ-1001 R-1 expired: approval timed out" in out
    assert out[-1] == "Refused: R-1 is Expired (approval timed out), so it cannot be approved."


def test_deadlines_of_several_items_are_announced_in_time_order(capsys):
    out = run(capsys, LIST, WINDOW, "window EQ-1002 2027-01-08 09:00 18:00",
              "request EQ-1001 2027-01-08 14:00 15:00", "request EQ-1002 2027-01-08 11:00 12:00", "wait 10h")
    assert [line.split(": ")[1] for line in out if line.startswith("*")] == [
        "EQ-1002 R-1 expired", "EQ-1001 R-1 expired"]


def test_the_address_is_shown_only_after_confirmation(capsys):
    out = run(capsys, WINDOW, "request EQ-1001 2027-01-09 14:00 17:00", "status EQ-1001", "items")
    assert not any("12 Example Street" in line for line in out)
    out = run(capsys, WINDOW, "request EQ-1001 2027-01-09 14:00 17:00", "approve EQ-1001 R-1")
    assert out[-1] == "Pick it up at 12 Example Street, Ann Arbor."


def test_a_whole_loan(capsys):
    out = run(capsys, WINDOW, "borrow EQ-1001 12:00", "handover EQ-1001 R-1 4821", "claim EQ-1001",
              "acknowledge EQ-1001", "pass EQ-1001", "status EQ-1001", "history EQ-1001")
    assert "* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 freed the rest of its slot" in out


@pytest.mark.parametrize("line", [
    "dance", "status", "request EQ-1001", "request EQ-1001 tomorrow", "borrow EQ-1001",
    "borrow EQ-1001 25:00", "handover EQ-1001 R-1", "wait soon", "cancel EQ-1001 R-1",
    "settle EQ-1001 maybe", "approve R-1", "approve EQ-1001", "status EQ-9999", "remove EQ-1001 W-1",
    "window EQ-1001 2027-01-09 09:00 18:00 weekly x", "window EQ-1001 2027-01-09 09:00 18:00 weekly 0",
    "block EQ-1001 2027-03-14 02:30 09:00", 'list name="Drill', "list name=Drill",
    LIST.replace("Power tools", "Boats"), LIST.replace("America/Chicago", "Mars/Olympus"),
    LIST + " price=5", LIST + " extra"])
def test_bad_lines_are_refused_and_the_loop_goes_on(capsys, line):
    assert run(capsys, line)[0].startswith("Refused: ")


def test_blank_line_and_quit():
    console = new_console()
    assert console.handle("")
    assert not console.handle("quit")


@pytest.mark.parametrize("text, minutes", [("24h", 1440), ("30m", 30), ("2h50m", 170)])
def test_duration(text, minutes):
    assert read_duration(text).total_seconds() == minutes * 60


@pytest.mark.parametrize("text", ["", "h", "50", "-1h", "30m2h"])
def test_bad_duration(text):
    with pytest.raises(Refused):
        read_duration(text)
