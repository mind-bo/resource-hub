import pytest

from catalog import Catalog
from clock import TestClock
from console import DeskConsole, read_duration
from helpers import DETROIT, DRILL, FRIDAY_10AM, OWNER, at
from itertools import count
from members import Members
from models import Refused

LIST = ('list name="Cordless power drill" category="Power tools" description="A second drill"'
        ' accessories="one battery, charger" condition=Worn area="Ann Arbor, MI"'
        ' address="12 Example Street" zone=America/Chicago')
WINDOW = "window EQ-1001 2027-01-08 09:00 2027-01-20 18:00"


def new_console():
    codes = count(4821)
    catalog = Catalog(TestClock(FRIDAY_10AM), lambda: str(next(codes)))
    catalog.list_item(OWNER, **DRILL)
    members = Members()
    for name in ("Ana", "Ben", "Cal"):
        members.add(name, "Ann Arbor, MI")
    return DeskConsole(catalog, members, OWNER, DETROIT)


def run(capsys, *lines):
    console = new_console()
    for line in lines:
        assert console.handle(line)
    return capsys.readouterr().out.splitlines()


def test_request_is_read_in_the_items_time_zone():
    console = new_console()
    console.handle(LIST)
    for code in ("EQ-1001", "EQ-1002"):
        console.handle("as Ana")
        console.handle(f"window {code} 2027-01-09 09:00 18:00")
        console.handle("as Ben")
        console.handle(f"request {code} 2027-01-09 14:00 17:00")
    detroit, chicago = (d.reservations[0].start for d in console.catalog.desks.values())
    assert detroit == at(9, 14)
    assert chicago == at(9, 15)                 # 2 PM in Chicago is 3 PM in Detroit


def test_a_passed_deadline_is_announced(capsys):
    out = run(capsys, WINDOW, "as Ben", "request EQ-1001 2027-01-09 14:00 17:00", "as Ana", "wait 24h",
              "approve EQ-1001 R-1")
    assert "* Sat, Jan 9, 2027, 10:00 AM: EQ-1001 R-1 expired: approval timed out" in out
    assert out[-1] == "Refused: R-1 is Expired (approval timed out), so it cannot be approved."


def test_deadlines_of_several_items_are_announced_in_time_order(capsys):
    out = run(capsys, LIST, WINDOW, "window EQ-1002 2027-01-08 09:00 18:00", "as Ben",
              "request EQ-1001 2027-01-08 14:00 15:00", "request EQ-1002 2027-01-08 11:00 12:00", "wait 10h")
    assert [line.split(": ")[1] for line in out if line.startswith("*")] == [
        "EQ-1002 R-1 expired", "EQ-1001 R-1 expired"]


# --- who sees what -----------------------------------------------------------------

BOOKED = [WINDOW, "as Ben", "request EQ-1001 2027-01-09 14:00 17:00", "as Ana", "approve EQ-1001 R-1"]
LOOK = ["mine", "status EQ-1001", "history EQ-1001", "condition EQ-1001", "items"]


def look(capsys, before, name):
    """Everything this person can bring to the screen."""
    console = new_console()
    for line in before:
        console.handle(line)
    capsys.readouterr()
    for line in [f"as {name}", *LOOK]:
        console.handle(line)
    return capsys.readouterr().out


def test_only_the_borrower_sees_the_code_and_the_address(capsys, record_property):
    seen = {name: look(capsys, BOOKED, name) for name in ("Ana", "Ben", "Cal", "operator")}
    for thing, words in (("code", "4821"), ("address", "12 Example")):
        record_property(f"sees the {thing}", ", ".join(name for name, text in seen.items() if words in text))
    console_output = run(capsys, *BOOKED)
    assert not any("4821" in line or "12 Example" in line for line in console_output)
    assert "4821" in look(capsys, BOOKED, "Ben") and "12 Example" in look(capsys, BOOKED, "Ben")
    for name in ("Ana", "Cal", "operator"):
        assert "4821" not in look(capsys, BOOKED, name) and "12 Example" not in look(capsys, BOOKED, name)


@pytest.mark.parametrize("extra", [["cancel EQ-1001 R-1"], ["wait 28h30m"],
                                   ["wait 28h", 'handover EQ-1001 R-1 4821 "Good"']])
def test_the_address_is_hidden_again_when_the_reservation_is_no_longer_confirmed(capsys, extra):
    assert "12 Example" not in look(capsys, BOOKED + extra, "Ben")


def test_a_pending_borrower_sees_no_address(capsys):
    assert "12 Example" not in look(capsys, BOOKED[:3], "Ben")


def test_another_member_sees_that_a_slot_is_taken_and_not_by_whom(capsys):
    seen = look(capsys, BOOKED, "Cal")
    assert "taken        Sat, Jan 9, 2027, 2:00 PM to 5:30 PM" in seen
    assert "R-1" not in seen and "Ben" not in seen
    assert "R-1" not in look(capsys, BOOKED[:3], "Cal")        # a Pending request of someone else
    assert "R-1" in look(capsys, BOOKED, "Ana") and "Ben" in look(capsys, BOOKED, "Ana")


def test_the_operator_sees_a_loan_only_while_it_is_disputed(capsys):
    out = BOOKED + ["wait 28h", 'handover EQ-1001 R-1 4821 "Good"', "as Ben", "claim EQ-1001"]
    assert "L-1" not in look(capsys, out, "operator")
    disputed = out + ["as Ana", 'dispute EQ-1001 "The porch was empty"', "as Ben",
                      'account EQ-1001 I-1 "I left it on the porch"']
    seen = look(capsys, disputed, "operator")
    assert "L-1 is Disputed" in seen and "The porch was empty" in seen and "I left it" in seen
    assert "L-1" not in look(capsys, disputed + ["as operator", "settle EQ-1001 back"], "operator")


def test_people_read_what_others_did_when_they_come_back(capsys):
    out = run(capsys, *BOOKED, "cancel EQ-1001 R-1", "as Cal", "as Ben", "mine")
    after_cal = out[out.index("You are Cal.") + 1:]
    assert after_cal == ["You are Ben.",
                         "* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 approved (Ana)",
                         "* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 cancelled (Ana)", "Nothing is open."]


def test_a_whole_loan(capsys):
    out = run(capsys, WINDOW, "as Ben", "borrow EQ-1001 12:00", "as Ana",
              'handover EQ-1001 R-1 4821 "Good" without=charger', "as Ben", "claim EQ-1001", "as Ana",
              "acknowledge EQ-1001", 'pass EQ-1001 "Clean" without="charger, two batteries"',
              "condition EQ-1001")
    assert "* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 freed the rest of its slot" in out
    assert out[-2:] == ['C-1 at pickup of L-1: two batteries. "Good"',
                        'C-2 at return of L-1: no accessories. "Clean" Passed.']


def test_edit(capsys):
    out = run(capsys, 'edit EQ-1001 condition=Worn accessories="one battery"', "edit EQ-1001 zone=America/Chicago",
              "edit EQ-1001", "status EQ-1001")
    assert out[0] == "EQ-1001 is edited."
    assert out[1] == "Refused: EQ-1001 keeps its time zone, because its calendar was made in it."
    assert out[2].startswith("Refused: ")
    assert any("With: one battery." in line for line in out)


@pytest.mark.parametrize("line", [
    "dance", "status", "as Dee", "as", "pass EQ-1001", "damage EQ-1001", 'missing EQ-1001 ""',
    'pass EQ-1001 "Good" charger', 'pass EQ-1001 "Good" without=case', "borrow-now EQ-1001 maybe", "edit EQ-1001 price=5", "request EQ-1001", "request EQ-1001 tomorrow", "borrow EQ-1001",
    "borrow EQ-1001 25:00", "handover EQ-1001 R-1", "wait soon", "cancel EQ-1001 R-1 owner",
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
