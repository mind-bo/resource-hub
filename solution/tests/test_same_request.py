"""FR-17, BR-11: the same request is decided once, however often it arrives."""
import pytest

from helpers import BORROWER, new_desk, saved
from models import NotUnderstood
from test_races import at_once
from web import SLOT, Person

RESERVE = "/api/items/EQ-1001/reservations"


def reservations(ana):
    return [r["id"] for r in ana.item()["reservations"]]


def test_one_request_sent_10_times_one_after_another(people, record_property):
    ana, ben, cal = people
    answers = [ben.post(RESERVE, SLOT, key="ben-1") for _ in range(10)]
    record_property("different answers", len({a.text for a in answers}))
    record_property("reservations", len(reservations(ana)))
    assert {a.status_code for a in answers} == {200} and len({a.text for a in answers}) == 1
    assert reservations(ana) == ["R-1"]


def test_one_request_sent_10_times_at_the_same_moment(people, eager, record_property):
    ana, ben, cal = people
    most = 0
    for n in range(20):
        slot = SLOT | {"end": f"2027-01-09T17:{n:02}"}
        answers = at_once(*[lambda: ben.post(RESERVE, slot, key=f"ben-{n}")] * 10)
        most = max(most, len({a.text for a in answers}))
        if most > 1 or n == 19:
            record_property("rounds", n + 1)
            record_property("most different answers in a round", most)
            record_property("reservations", len(reservations(ana)))
        assert {a.status_code for a in answers} == {200} and len({a.text for a in answers}) == 1
        assert reservations(ana) == [f"R-{m + 1}" for m in range(n + 1)]


def test_without_a_shared_key_the_same_click_makes_ten(people, record_property):
    """What the key is for: a Pending request holds nothing, so ten of them all fit."""
    ana, ben, cal = people
    for _ in range(10):
        ben.post(RESERVE, SLOT)
    record_property("reservations", len(reservations(ana)))
    assert len(reservations(ana)) == 10


def test_borrow_now_10_times_at_the_same_moment(people, eager, record_property):
    ana, ben, cal = people
    ana.wait(28 * 60)
    now = {"kind": "Borrow now", "end": "2027-01-09T17:00"}
    answers = at_once(*[lambda: ben.post(RESERVE, now, key="k")] * 10)
    record_property("reservations", len(reservations(ana)))
    record_property("pickup codes", ", ".join(sorted({a.json().get("pickup_code", "none") for a in answers})))
    assert {(a.status_code, a.json()["pickup_code"]) for a in answers} == {(200, "4821")}
    assert reservations(ana) == ["R-1"]
    assert ben.post(RESERVE, now).status_code == 409        # a new key is a new request, and the slot is gone


def test_a_handover_sent_twice_starts_one_loan(people, record_property):
    ana, ben, cal = people
    ben.post(RESERVE, SLOT)
    ana.post(f"{RESERVE}/R-1/approve")
    ana.wait(28 * 60)
    body = {"code": "4821", "condition": "Good"}
    first = ana.post(f"{RESERVE}/R-1/handover", body, key="h")
    again = ana.post(f"{RESERVE}/R-1/handover", body, key="h")
    loans = [e["what"] for e in ana.get("/api/items/EQ-1001/activity").json()["lines"]].count("started")
    record_property("loans", loans)
    assert first.text == again.text and first.json()["loan"]["id"] == "L-1"
    assert loans == 1


def test_a_refusal_is_a_first_result_too(people, record_property):
    """The slot becomes free, and the old request still gets its old answer. A new key gets a new one."""
    ana, ben, cal = people
    ben.post(RESERVE, SLOT)
    ana.post(f"{RESERVE}/R-1/approve")
    no = cal.post(RESERVE, SLOT, key="cal-1")
    ben.post(f"{RESERVE}/R-1/cancel")
    again = cal.post(RESERVE, SLOT, key="cal-1")
    new = cal.post(RESERVE, SLOT, key="cal-2")
    record_property("the first answer", no.json()["refused"])
    record_property("the same key, when the slot is free", again.json()["refused"])
    record_property("a new key", f"{new.json()['id']} is {new.json()['state']}" if new.status_code == 200 else new.text)
    assert (no.status_code, again.status_code) == (409, 409) and no.text == again.text
    assert new.status_code == 200


def test_one_wrong_pickup_code_sent_10_times_counts_once(app_people, record_property):
    app, (ana, ben, cal) = app_people
    ben.post(RESERVE, SLOT)
    ana.post(f"{RESERVE}/R-1/approve")
    ana.wait(28 * 60)
    for _ in range(10):
        assert ana.post(f"{RESERVE}/R-1/handover", {"code": "0000", "condition": "Good"}, key="w").status_code == 409
    [reservation] = saved(app.state.catalog).reservations
    record_property("wrong tries counted", reservation.wrong_code_tries)
    assert (reservation.wrong_code_tries, reservation.pickup_code) == (1, "4821")


def test_one_key_for_two_different_requests_is_refused(people):
    ana, ben, cal = people
    ben.post(RESERVE, SLOT, key="k")
    answer = ben.post(RESERVE, SLOT | {"end": "2027-01-09T16:00"}, key="k")
    assert answer.status_code == 422
    assert answer.json() == {"refused": "That request key already belongs to a different request."}
    assert reservations(ana) == ["R-1"]


def test_a_key_belongs_to_one_member(people, record_property):
    """Cal cannot read Ben's pickup code by guessing Ben's key."""
    ana, ben, cal = people
    ana.wait(28 * 60)
    now = {"kind": "Borrow now", "end": "2027-01-09T17:00"}
    assert ben.post(RESERVE, now, key="k").json()["pickup_code"] == "4821"
    answer = cal.post(RESERVE, now, key="k")
    record_property("what Cal reads with Ben's key", answer.json().get("refused", answer.text))
    assert answer.status_code == 409 and "4821" not in answer.text


def test_listing_10_times_at_once_lists_one_item(people, eager):
    ana, ben, cal = people
    ladder = dict(name="Ladder", category="Hobby or maker equipment", description="Tall", accessories=[],
                  condition_notes="Good", general_area="Ann Arbor, MI", pickup_address="1 Elm Street",
                  time_zone="America/Detroit")
    answers = at_once(*[lambda: cal.post("/api/items", ladder, key="l")] * 10)
    assert {a.text for a in answers} == {'{"code":"EQ-1003"}'}
    assert cal.post("/api/items", ladder | {"name": "Stool"}, key="l").status_code == 422
    assert len(cal.get("/api/equipment").json()["lines"]) == 1


def test_an_unexpected_error_keeps_no_result():
    desk = new_desk()
    with pytest.raises(ZeroDivisionError):
        desk.once(BORROWER, "k", "ask", lambda: 1 / 0)
    assert desk.once(BORROWER, "k", "ask", lambda: "yes") == "yes"
    with pytest.raises(NotUnderstood):
        desk.once(BORROWER, "k", "something else", lambda: "no")


def test_100_requests_race_for_one_slot_through_http(address, people, eager, record_property):           # QR-01, FR-16
    """Signing in is slow on purpose, so ten people send ten requests each, all with keys of their own."""
    ana, ben, cal = people
    ana.wait(28 * 60)
    borrowers = []
    for n in range(10):
        cal.post("/api/members", {"name": f"P{n}", "email": f"p{n}@x", "password": "password", "general_area": "Here"})
        borrowers.append(Person(address, f"p{n}@x", "password"))
    now = {"kind": "Borrow now", "end": "2027-01-09T15:00"}
    answers = at_once(*[lambda n=n: borrowers[n % 10].post(RESERVE, now) for n in range(100)])
    codes = [a.status_code for a in answers]
    for name, number in (("answered 200", codes.count(200)), ("answered 409", codes.count(409)),
                         ("errors", sum(code >= 500 for code in codes))):
        record_property(name, number)
    assert sorted(a.status_code for a in answers) == [200] + [409] * 99
    assert {a.json()["next_free"]["start"] for a in answers if a.status_code == 409} == {"2027-01-09T15:30:00-05:00"}
