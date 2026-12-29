import pytest

from console import DeskConsole, read_duration
from helpers import at, new_desk
from models import Refused


def run(capsys, *lines):
    console = DeskConsole(new_desk())
    for line in lines:
        assert console.handle(line)
    return capsys.readouterr().out.splitlines()


def test_request_is_read_in_the_items_time_zone():
    console = DeskConsole(new_desk())
    console.handle("request 2027-01-09 14:00 17:00")
    assert console.desk.reservations[0].start == at(9, 14)


def test_a_passed_deadline_is_announced(capsys):
    out = run(capsys, "request 2027-01-09 14:00 17:00", "wait 24h", "approve")
    assert "* Sat, Jan 9, 2027, 10:00 AM: R-1 expired: approval timed out" in out
    assert out[-1] == "Refused: R-1 is Expired (approval timed out), so it cannot be approved."


@pytest.mark.parametrize("line", [
    "dance", "request", "request tomorrow", "borrow", "borrow 25:00", "handover", "wait soon",
    "cancel", "settle maybe", "approve R-1"])
def test_bad_lines_are_refused_and_the_loop_goes_on(capsys, line):
    assert run(capsys, line)[0].startswith("Refused: ")


def test_blank_line_and_quit():
    console = DeskConsole(new_desk())
    assert console.handle("")
    assert not console.handle("quit")


@pytest.mark.parametrize("text, minutes", [("24h", 1440), ("30m", 30), ("2h50m", 170)])
def test_duration(text, minutes):
    assert read_duration(text).total_seconds() == minutes * 60


@pytest.mark.parametrize("text", ["", "h", "50", "-1h", "30m2h"])
def test_bad_duration(text):
    with pytest.raises(Refused):
        read_duration(text)
