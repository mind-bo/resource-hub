"""FR-25: who is told what, once, and the reminders."""
import random
import re
import time

import pytest

from clock import TestClock
from helpers import ALL_COMMANDS, BORROWER, FRIDAY_10AM, OTHER, OWNER, at, in_shards, new_desk
from members import Members
from models import Refused
from notifier import NOTICES, Notifier
from sweep import start_sweep
from test_api import LADDER, RESERVE, book, lend
from web import SLOT, WINDOW

NOBODY = re.compile("listed|edited|paused|resumed|turned borrow now|added|removed|passed inspection|failed inspection|"
                    "repaired|sent to maintenance|marked missing|found|awaiting inspection|retired|reported missing|"
                    "handed over|entered a wrong pickup code|pickup code replaced|freed the rest|gave their account")


@pytest.fixture
def told(new_database):
    """A desk with a notifier, without HTTP. told(member) lists what one person was told."""
    members, notices = Members(new_database().people, TestClock(FRIDAY_10AM)), []
    for name in ("Ana", "Ben", "Cal"):
        members.sign_up(name, name, "password", "Here")
    desk, notifier = new_desk(), Notifier(members)

    def types(member_id):
        notices.extend(notifier.tell(desk))
        return [n.type for n in notices if n.member_id == member_id]
    types.desk, types.notifier = desk, notifier
    return types


def after(told, *commands):
    for command in commands:
        ALL_COMMANDS[command](told.desk)
        told(OWNER)
    return told(OWNER), told(BORROWER)


REQ, CONF = "Reservation requested", "Reservation confirmed"
START, BACK = "Loan started", "Loan returned"
MOVED = "Pickup address changed"


@pytest.mark.parametrize("commands, owner, borrower", [
    (["request", "approve"], [REQ], [CONF, "Reminder: pickup is near"]),
    (["request", "decline"], [REQ], ["Reservation declined"]),
    (["request", "withdraw"], [REQ, "Reservation cancelled"], []),
    (["borrow"], [CONF], [CONF]),
    (["borrow", "cancel owner"], [CONF], [CONF, "Reservation cancelled"]),
    (["borrow", "cancel borrower"], [CONF, "Reservation cancelled"], [CONF]),
    (["borrow", "retire"], [CONF], [CONF, "Reservation cancelled"]),
    (["request", "maintenance"], [REQ], ["Reservation declined"]),
    (["borrow", "handover", "claim", "acknowledge", "pass"], [CONF, START, "Return claimed", BACK], [CONF, START, BACK]),
    (["borrow", "handover", "claim", "dispute"], [CONF, START, "Return claimed", "Return disputed", "Issue reported"],
     [CONF, START, "Return disputed", "Issue reported"]),
    (["borrow", "handover", "damage"], [CONF, START, "Issue reported"], [CONF, START, "Issue reported"]),
    (["damage"], ["Issue reported"], []),
    (["borrow", "new address"], [CONF], [CONF, MOVED]),
    (["borrow", "new address", "same address"], [CONF], [CONF, MOVED]),
    (["borrow", "handover", "new address"], [CONF, START], [CONF, START, MOVED]),
    (["request", "new address"], [REQ], []),
    (["borrow", "handover", "claim", "acknowledge", "new address"], [CONF, START, "Return claimed", BACK], [CONF, START, BACK]),
    (["borrow", "handover", "claim", "acknowledge", "damage"], [CONF, START, "Return claimed", BACK, "Issue reported"],
     [CONF, START, BACK, "Issue reported"]),
    (["borrow", "handover", "missing", "confirm-loss"], [CONF, START, "Issue reported", "Loan lost", "Issue settled"],
     [CONF, START, "Issue reported", "Loan lost", "Issue settled"])],
    ids=lambda value: ",".join(value))
def test_who_is_told(told, commands, owner, borrower):
    got = after(told, *commands)
    assert [t for t in got[0] if t != "Reminder: pickup is near"] == owner
    assert got[1] == borrower
    assert told(OTHER) == []


def test_everything_the_desk_writes_down_is_told_or_known_to_tell_nobody(told):
    """A new kind of activity entry cannot be forgotten."""
    begins = [text for _, text, *_ in NOTICES]
    for seed in range(300):
        dice, desk = random.Random(seed), new_desk()
        for _ in range(25):
            try:
                ALL_COMMANDS[dice.choice(list(ALL_COMMANDS))](desk)
            except Refused:
                pass
            if dice.random() < .2:
                desk.clock.advance(dice.choice([at(8, 11) - at(8, 10), at(10, 10) - at(8, 10)]))
        told.notifier.tell(desk)                                # and every sentence can be made
        for entry in desk.activity:
            known = any(entry.what.startswith(b) for b in begins) and entry.record[1] == "-"
            assert known != bool(NOBODY.match(entry.what)), entry


def test_nothing_is_told_twice(told):
    after(told, "borrow", "handover", "claim", "acknowledge")
    before = len(told(OWNER))
    for _ in range(3):
        assert told.notifier.tell(told.desk) == []
    assert len(told(OWNER)) == before


def types(person):
    return [n["type"] for n in person.get("/api/notifications").json()["lines"]][::-1]


def reminders(person):
    return [t.removeprefix("Reminder: ") for t in types(person) if t.startswith("Reminder")]


def test_the_reminders_of_one_loan(people, record_property):
    """The timeline of architecture diagram 11, up to the moment the borrower is a day without an answer."""
    ana, ben, cal = people
    book(ana, ben)
    ana.wait(27 * 60 - 1)                                       # 12:59 PM
    assert reminders(ana) == reminders(ben) == []
    ana.wait(1)                                                 # 1 PM
    assert reminders(ana) == reminders(ben) == ["pickup is near"]
    ana.wait(70)
    ana.post(f"{RESERVE}/R-1/handover", {"code": "4821", "condition": "Good"})
    ana.wait(110)                                               # 4 PM
    assert reminders(ben) == ["pickup is near", "return is due soon"] and len(reminders(ana)) == 1
    ana.wait(60)                                                # 5 PM
    assert reminders(ben)[-1] == reminders(ana)[-1] == "loan is overdue"
    ben.post("/api/items/EQ-1001/steps/claim")
    ana.wait(24 * 60)
    record_property("reminders after 24 hours", f"Ana: {', '.join(reminders(ana))}; Ben: {', '.join(reminders(ben))}")
    assert reminders(ana)[-1] == "return not answered" and reminders(ben)[-1] == "loan is overdue"
    for _ in range(5):
        ana.wait(1)
    assert len(reminders(ana)) == 3 and len(reminders(ben)) == 3                # each of them once
    ana.wait(24 * 60)
    record_property("told at 48 hours", ", ".join(types(ana)[-2:]))
    assert types(ana)[-2:] == types(ben)[-2:] == ["Return disputed", "Issue reported"]


def test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it(people, record_property):
    ana, ben, cal = people
    book(ana, ben)
    cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"})      # not approved yet
    change = lambda **what: ana.send("PATCH", "/api/items/EQ-1001", what)
    for what in ({"pickup_address": "9 Other Road"}, {"pickup_address": "9 Other Road"}, {"condition_notes": "Worn"}):
        assert change(**what).status_code == 200
    lines = lambda person: [n["text"] for n in person.get("/api/notifications").json()["lines"] if n["type"] == "Pickup address changed"]
    [text] = lines(ben)
    assert text.startswith("Ana changed the pickup address of Cordless power drill") and "Road" not in text
    assert ben.item()["reservations"][0]["pickup_address"] == "9 Other Road"
    record_property("Ben is told", text)
    record_property("notices for Ben, Ana and Cal", f"{len(lines(ben))}, {len(lines(ana))} and {len(lines(cal))}")
    assert lines(ana) == lines(cal) == [] and "Other Road" not in cal.get("/api/items/EQ-1001").text


def test_the_next_borrower_is_warned_once(people):
    ana, ben, cal = people
    lend(ana, ben)
    cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"})
    ana.post(f"{RESERVE}/R-2/approve")
    ana.wait(180)                                               # 5 PM, and Ben still has it
    ana.wait(10)
    assert reminders(cal).count("reservation at risk") == 1
    ana.wait(50)
    assert types(cal)[-1] == "Reservation cancelled"
    assert "Reason: item not ready" in cal.get("/api/notifications").json()["lines"][0]["text"]


def test_reminders_come_without_a_visitor(app, people, record_property):
    """The gap of Challenge 4: time passes, nobody opens the item, and Ben is reminded all the same."""
    ana, ben, cal = people
    book(ana, ben)
    stop = start_sweep(app.state.catalog, every=0.02)
    app.state.catalog.clock.advance(at(9, 13) - at(8, 10))
    time.sleep(0.5)
    stop.set()
    record_property("reminders", f"Ana: {', '.join(reminders(ana))}; Ben: {', '.join(reminders(ben))}")
    assert reminders(ben) == reminders(ana) == ["pickup is near"]


def test_a_reminder_that_is_no_longer_true_is_not_sent(app, people):
    ana, ben, cal = people
    book(ana, ben)
    app.state.catalog.clock.advance(at(9, 14, 30) - at(8, 10))  # the first look is after the pickup deadline
    app.state.catalog.apply_deadlines()
    assert types(ben)[-1] == "Reservation expired" and reminders(ben) == []


def test_reading(people):
    ana, ben, cal = people
    for _ in range(2):
        ben.post(RESERVE, SLOT)
    seen = ana.get("/api/notifications").json()
    ben.post(RESERVE, SLOT)                                     # arrives while Ana is reading
    for _ in range(2):                                          # doing it twice is the same as once
        assert ana.post("/api/notifications/read", {"shown": [{"item": n["item"], "id": n["id"]} for n in seen["lines"]]}).status_code == 204
    after = ana.get("/api/notifications").json()
    assert (seen["unread"], after["unread"], len(after["lines"])) == (2, 1, 3)
    assert ben.get("/api/notifications").json() == {"unread": 0, "lines": [], "next": None}


def test_times_are_on_the_clock_of_the_item(app, people, record_property):                          # BR-16
    """Ben asks for a drill in Detroit and a saw in Chicago at the same moment. They are in two shards, and both have one time for it."""
    ana, ben, cal = people
    saw = LADDER | {"name": "Circular saw", "time_zone": "America/Chicago"}
    assert [ana.post("/api/items", one).json()["code"] for one in (LADDER, saw)] == ["EQ-1003", "EQ-1004"]      # an odd number, and an even one
    for code in ("EQ-1001", "EQ-1004"):
        ana.post(f"/api/items/{code}/windows", WINDOW)
        assert ben.post(f"/api/items/{code}/reservations", SLOT).status_code == 200
    sent = {n["item"]: n["sent_at"] for n in ana.get("/api/notifications").json()["lines"]}
    record_property("Detroit", sent["EQ-1001"])
    record_property("Chicago", sent["EQ-1004"])
    assert sent == {"EQ-1001": "2027-01-08T10:00:00-05:00", "EQ-1004": "2027-01-08T09:00:00-06:00"}
    rows = in_shards(app.state.catalog, "SELECT DISTINCT sent_at FROM notifications")
    record_property("in the two shards", ", ".join(row["sent_at"].isoformat() for row in rows))
    assert [row["sent_at"].isoformat() for row in rows] == ["2027-01-08T15:00:00+00:00"] * 2
    ana.wait(60)
    for _ in range(10):                                         # 20 newer ones push the two onto the second page
        r = ben.post("/api/items/EQ-1004/reservations", SLOT).json()["id"]
        assert ben.post(f"/api/items/EQ-1004/reservations/{r}/withdraw").status_code == 200
    second = ana.get("/api/notifications", after=ana.get("/api/notifications").json()["next"]).json()
    assert {n["item"]: n["sent_at"] for n in second["lines"]} == sent and second["next"] is None
    record_property("on the second page", ", ".join(sorted(n["sent_at"] for n in second["lines"])))


def test_a_notification_never_holds_the_code_or_the_address(people):
    ana, ben, cal = people
    book(ana, ben)
    for person in people:
        text = person.get("/api/notifications").text
        assert "4821" not in text and "12 Example" not in text
