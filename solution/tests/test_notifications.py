"""FR-25: who is told what, once, and the reminders."""
import random
import re

import pytest

from clock import TestClock
from helpers import ALL_COMMANDS, BORROWER, FRIDAY_10AM, OTHER, OWNER, at, new_desk
from members import Members
from models import Refused
from notifications import Notifications
from notifier import NOTICES, Notifier
from test_api import RESERVE, book, lend
from web import SLOT

NOBODY = re.compile("listed|edited|paused|resumed|turned borrow now|added|removed|passed inspection|failed inspection|"
                    "repaired|sent to maintenance|marked missing|found|awaiting inspection|retired|reported missing|"
                    "handed over|entered a wrong pickup code|pickup code replaced|freed the rest|gave their account")


@pytest.fixture
def told():
    """A desk with a notifier, without locks and HTTP. told(name) lists what one person was told."""
    members, notices = Members(TestClock(FRIDAY_10AM)), Notifications()
    for name in ("Ana", "Ben", "Cal"):
        members.sign_up(name, name, "password", "Here")
    desk, notifier = new_desk(), Notifier(members, notices)

    def types(member_id):
        notifier.tell(desk)
        return [n.type for n in notices.of(member_id)[::-1]]
    types.desk, types.notices, types.notifier = desk, notices, notifier
    return types


def after(told, *commands):
    for command in commands:
        ALL_COMMANDS[command](told.desk)
        told.notifier.tell(told.desk)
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
        told.notifier.tell(told.desk)
    assert len(told(OWNER)) == before


def types(person):
    return [n["type"] for n in person.get("/api/notifications").json()["notifications"]][::-1]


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
    lines = lambda person: [n["text"] for n in person.get("/api/notifications").json()["notifications"] if n["type"] == "Pickup address changed"]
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
    assert "Reason: item not ready" in cal.get("/api/notifications").json()["notifications"][0]["text"]


def test_a_reminder_waits_until_someone_opens_the_item(app, people):
    """There is no background work yet. Challenge 5 adds it."""
    ana, ben, cal = people
    book(ana, ben)
    app.state.catalog.clock.advance(at(9, 13) - at(8, 10))      # time passes and nobody looks
    assert reminders(ben) == []                                 # the bell opens no item
    cal.get("/api/items")                                       # anybody's search does
    assert reminders(ben) == ["pickup is near"]


def test_a_reminder_that_is_no_longer_true_is_not_sent(app, people):
    ana, ben, cal = people
    book(ana, ben)
    app.state.catalog.clock.advance(at(9, 14, 30) - at(8, 10))  # the first look is after the pickup deadline
    ana.item()
    assert types(ben)[-1] == "Reservation expired" and reminders(ben) == []


def test_reading(people):
    ana, ben, cal = people
    for _ in range(2):
        ben.post(RESERVE, SLOT)
    seen = ana.get("/api/notifications").json()
    ben.post(RESERVE, SLOT)                                     # arrives while Ana is reading
    for _ in range(2):                                          # doing it twice is the same as once
        assert ana.post("/api/notifications/read", {"up_to": seen["notifications"][0]["id"]}).status_code == 204
    after = ana.get("/api/notifications").json()
    assert (seen["unread"], after["unread"], len(after["notifications"])) == (2, 1, 3)
    assert ben.get("/api/notifications").json() == {"unread": 0, "notifications": []}


def test_a_notification_never_holds_the_code_or_the_address(people):
    ana, ben, cal = people
    book(ana, ben)
    for person in people:
        text = person.get("/api/notifications").text
        assert "4821" not in text and "12 Example" not in text
