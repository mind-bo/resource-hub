"""What the way in adds to the desk: status codes, who sees what, time zones, search and the operator."""
import random
import re
from itertools import pairwise

import httpx
import pytest

import events
from api import WEB
from helpers import saved
from test_races import at_once
from web import SLOT, Person

RESERVE = "/api/items/EQ-1001/reservations"


def book(ana, ben):
    ben.post(RESERVE, SLOT)
    assert ana.post(f"{RESERVE}/R-1/approve").json()["state"] == "Confirmed"


def lend(ana, ben):
    book(ana, ben)
    ana.wait(28 * 60)
    assert ana.post(f"{RESERVE}/R-1/handover", {"code": "4821", "condition": "Good"}).status_code == 200


# --- refusals -> status codes ---------------------------------------------------------------

@pytest.mark.parametrize("method, path, body, status, sentence", [
    ("GET", "/api/items/EQ-9999", None, 404, "There is no item EQ-9999."),
    ("POST", f"{RESERVE}/R-9/withdraw", None, 404, "You have no reservation R-9 on EQ-1001."),
    ("POST", f"{RESERVE}/R-1/approve", None, 403, "Only the owner of EQ-1001 can approve a request."),
    ("POST", "/api/items/EQ-1001/steps/dance", None, 404, "There is no step dance."),
    ("POST", RESERVE, SLOT, 409, "The slot is taken for part of that time. No later time"),
    ("POST", RESERVE, {"kind": "Borrow now", "end": "2027-01-08T12:00"}, 409, "EQ-1001 has no window"),
    ("POST", RESERVE, SLOT | {"start": "Saturday"}, 422, "start: "),
    ("POST", RESERVE, SLOT | {"start": "2027-01-09T14:00Z"}, 422, "start: "),      # a zone is not ours to read
    ("POST", RESERVE, {"kind": "Book for later", "end": "2027-01-09T17:00"}, 422, "body: "),
    ("POST", "/api/items/EQ-1002/reservations", SLOT, 409, "EQ-1002 has no window"),
    ("GET", "/api/items?start=2027-01-09T14:00", None, 422, "Give a pickup time and a return time")])
def test_a_refusal_has_a_number_and_a_sentence(people, method, path, body, status, sentence):
    ana, ben, cal = people
    book(ana, ben)
    answer = cal.send(method, path, body)
    assert answer.status_code == status and answer.json()["refused"].startswith(sentence)


def test_your_own_item(people):
    answer = people[0].post(RESERVE, SLOT)
    assert (answer.status_code, answer.json()) == (403, {"refused": "EQ-1001 is yours, so you cannot borrow it."})


def test_everything_but_signing_in_needs_a_session(address, record_property):
    paths = httpx.get(f"{address}/openapi.json", trust_env=False).json()["paths"]
    open_to_all = {("post", "/api/members"), ("post", "/api/session"), ("delete", "/api/session"),
                   ("get", "/api/demo"), ("post", "/api/demo/wait")}
    tried = refused = 0
    try:
        for path, methods in paths.items():
            for method in methods:
                if (method, path) not in open_to_all:
                    answer = Person(address).send(method.upper(), path.replace("{code}", "EQ-1001"))
                    tried += 1
                    refused += answer.status_code == 401
                    assert answer.status_code == 401 and answer.json()["refused"], (method, path)
    finally:
        record_property("routes", tried)
        record_property("answered 401", refused)
    assert tried == 29


# --- who sees what ----------------------------------------------------------------------------

def everything(person):
    return " ".join(person.get(path).text for path in (
        "/api/items", "/api/items/EQ-1001", "/api/items/EQ-1001/activity", "/api/borrowing", "/api/requests",
        "/api/activity", "/api/past", "/api/notifications"))


def test_only_the_borrower_sees_the_code_and_only_while_confirmed(people, record_property):
    """And the address as long as they need it: also during the loan, because the item has to go back there."""
    ana, ben, cal = people
    ben.post(RESERVE, SLOT)
    who_sees = lambda text: ", ".join(name for name, person in zip(("Ben", "Cal"), (ben, cal)) if text in everything(person)) or "nobody"
    see = lambda when: record_property(when, f"the code: {who_sees('4821')}; the address: {who_sees('12 Example')}")
    see("Pending")
    assert "12 Example" not in everything(ben)                  # Pending is not enough
    approved = ana.post(f"{RESERVE}/R-1/approve").text
    see("Confirmed")
    assert "4821" in everything(ben) and "12 Example" in everything(ben)
    assert "4821" not in everything(ana) + everything(cal) + approved
    assert "12 Example" not in everything(cal)
    ana.wait(28 * 60)
    handed_over = ana.post(f"{RESERVE}/R-1/handover", {"code": "4821", "condition": "Good"}).text
    assert "4821" not in everything(ben) + everything(cal) + handed_over
    for when, step in (("Active", None), ("Return claimed", (ben, "steps/claim", None)),
                       ("Disputed", (ana, "reports/dispute", {"account": "Not here"}))):
        if step:
            assert step[0].post(f"/api/items/EQ-1001/{step[1]}", step[2]).status_code == 200
        see(when)
        assert ben.item()["loan"]["state"] == when
        assert ben.item()["loan"]["pickup_address"] == ben.get("/api/borrowing").json()[0]["loan"]["pickup_address"] \
            == "12 Example Street, Ann Arbor"
        assert "12 Example" not in everything(cal) and "pickup_address" not in ana.item()["loan"]
    operator = Person(ana.web.base_url)
    operator.web.headers["authorization"] = "Bearer op"
    assert "12 Example" not in operator.get("/api/disputes").text
    operator.post("/api/items/EQ-1001/settlement", {"came_back": True})
    see("Returned")
    assert "12 Example" not in everything(ben) + everything(cal)


def test_only_the_owner_sees_how_many_wrong_codes_were_tried(people, record_property):
    ana, ben, cal = people
    book(ana, ben)
    ana.wait(28 * 60)
    seen = []
    for _ in range(5):
        assert ana.post(f"{RESERVE}/R-1/handover", {"code": "0000", "condition": "Good"}).status_code == 409
        seen.append(ana.item()["reservations"][0]["wrong_tries"])
    record_property("the owner reads after each wrong code", ", ".join(map(str, seen)))
    record_property("the borrower's code after the fifth", ben.item()["reservations"][0]["pickup_code"])
    assert seen == [1, 2, 3, 4, 0]                              # the fifth makes a new code, and the count begins again
    assert ben.item()["reservations"][0]["pickup_code"] == "4822"
    assert "wrong_tries" not in everything(ben) + everything(cal)


def test_a_stranger_sees_that_a_slot_is_taken_and_not_by_whom(people):
    ana, ben, cal = people
    book(ana, ben)
    seen = everything(cal)
    assert {"id": None, "what": "taken", "start": "2027-01-09T14:00:00-05:00",
            "end": "2027-01-09T17:30:00-05:00"} in cal.item()["calendar"]
    assert "R-1" not in seen and "Ben" not in cal.get("/api/items/EQ-1001").text


def test_past_lending_and_borrowing(people):                                             # FR-27
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/steps/acknowledge")
    for person, mine in ((ana, False), (ben, True)):
        past, seen = person.get("/api/past").json(), person.get("/api/activity").json()
        assert [(x["id"], x["state"], x["mine"]) for x in past["lines"]] == [("L-1", "Returned", mine)]
        assert "acknowledged the return" in [e["what"] for e in seen["lines"]]
        times = [e["at"] for e in seen["lines"]]
        assert times == sorted(times, reverse=True)
    for path in ("/api/activity", "/api/past", "/api/items/EQ-1001/activity"):
        assert cal.get(path).json() == {"lines": [], "next": None}
    assert "listed" in ana.get("/api/items/EQ-1001/activity").text
    assert "listed" not in ben.get("/api/items/EQ-1001/activity").text


# --- times ----------------------------------------------------------------------------------------

LADDER = dict(name="Ladder", category="Hobby or maker equipment", description="Tall", accessories=[],
              condition_notes="Good", general_area="Chicago, IL", pickup_address="1 Elm Street",
              time_zone="America/Chicago")


def test_times_are_read_and_written_in_the_items_zone(people):                          # BR-16
    ana, ben, cal = people
    code = cal.post("/api/items", LADDER).json()["code"]
    cal.post(f"/api/items/{code}/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
    detroit = ben.post(RESERVE, SLOT).json()
    chicago = ben.post(f"/api/items/{code}/reservations", SLOT).json()
    assert detroit["start"] == "2027-01-09T14:00:00-05:00"
    assert chicago["start"] == "2027-01-09T14:00:00-06:00"      # an hour later, and 2 PM where the ladder is


# --- search -----------------------------------------------------------------------------------------

def test_search(people):                                                                 # FR-09
    ana, ben, cal = people
    ladder = cal.post("/api/items", LADDER).json()["code"]
    find = lambda **query: [item["code"] for item in ben.get("/api/items", **query).json()["lines"]]
    assert find() == ["EQ-1001", "EQ-1002", ladder]
    assert find(name="DRILL") == ["EQ-1001"] and find(area="chicago") == [ladder]
    assert find(category="Camping and outdoor gear") == ["EQ-1002"]
    free = dict(start="2027-01-09T14:00", end="2027-01-09T17:00")
    assert find(**free) == ["EQ-1001"]
    assert find(start="2027-01-09T17:00", end="2027-01-09T19:00") == []
    ana.post("/api/items/EQ-1001/steps/pause")
    assert find(**free) == []
    cal.post(f"/api/items/{ladder}/steps/retire")
    assert find() == ["EQ-1001", "EQ-1002"]


def test_nearby_items_come_first(people):
    ana, ben, cal = people
    ladder = cal.post("/api/items", LADDER).json()["code"]
    cal.send("PATCH", "/api/me", {"name": "Cal", "general_area": "chicago, il"})
    assert cal.get("/api/items").json()["lines"][0]["code"] == ladder


def test_available_now_means_available_and_ready(people):
    ana, ben, cal = people
    now = lambda **more: [i["code"] for i in cal.get("/api/items", available_now=True, **more).json()["lines"]]
    assert now() == []                                          # Friday: no window
    book(ana, ben)
    ana.wait(23 * 60 + 30)                                      # Saturday 9:30 AM
    assert now() == ["EQ-1001"] and now(end="2027-01-09T13:30") == ["EQ-1001"]
    assert now(end="2027-01-09T13:31") == []                    # the inspection buffer would touch 2 PM
    ana.wait(4 * 60 + 40)                                       # 2:10 PM, and the slot is Ben's
    assert now() == []


def test_a_search_result_never_decides(people, record_property):                         # BR-14
    ana, ben, cal = people
    free = dict(start="2027-01-09T14:00", end="2027-01-09T17:00")
    assert len(cal.get("/api/items", **free).json()["lines"]) == 1       # Cal still has this on the screen ...
    book(ana, ben)
    answer = cal.post(RESERVE, SLOT)
    record_property("the answer", answer.json().get("refused", answer.text))
    assert answer.status_code == 409                            # ... and the desk decides again


def test_is_this_time_free(people):                                                       # FR-10
    ana, ben, cal = people
    book(ana, ben)
    ask = lambda start, end: cal.get("/api/items/EQ-1001/free", start=start, end=end).json()
    assert ask("2027-01-09T10:00", "2027-01-09T11:00")["free"] is True
    assert ask("2027-01-09T15:00", "2027-01-09T16:00") == {"free": False, "next_free": {
        "start": "2027-01-09T17:30:00-05:00", "end": "2027-01-09T18:30:00-05:00"}}
    assert ask("2027-01-01T10:00", "2027-01-01T11:00")["free"] is False     # in the past


def test_a_booking_lasts_at_least_one_hour(people):
    ana, ben, cal = people
    ask = lambda end: cal.get("/api/items/EQ-1001/free", start="2027-01-09T10:00", end=end)
    send = lambda end: cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T10:00", "end": end})
    for answer in (ask("2027-01-09T10:59"), send("2027-01-09T10:59")):
        assert answer.status_code == 409 and answer.json()["refused"] == "A booking lasts at least one hour."
    assert ask("2027-01-09T11:00").json()["free"] is True
    assert send("2027-01-09T11:00").status_code == 200 and len(ana.item()["reservations"]) == 1
    ana.wait(24 * 60)                                           # Saturday 10 AM: the request has lapsed, so Cal borrows now
    now = lambda end: cal.post(RESERVE, {"kind": "Borrow now", "end": end})
    free = lambda end: cal.get("/api/items/EQ-1001/free", end=end)      # the page asks without a start: from now
    assert now("2027-01-09T10:59").json()["refused"] == free("2027-01-09T10:59").json()["refused"] == "A booking lasts at least one hour."
    assert free("2027-01-09T11:00").json()["free"] is True
    assert now("2027-01-09T11:00").status_code == 200


def test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only(people, record_property):    # FR-24
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/steps/acknowledge")
    assert ana.post("/api/items/EQ-1001/reports/damage", {"account": "The chuck is bent"}).status_code == 200
    [issue] = ben.item()["issues"]
    assert (issue["type"], issue["owner_account"]) == ("damage", "The chuck is bent")
    [told] = [n for n in ben.get("/api/notifications").json()["lines"] if n["type"] == "Issue reported"]
    assert "damage" in told["text"]
    answer = lambda person, text: person.post("/api/items/EQ-1001/issues/I-1/account", {"account": text}).status_code
    answers = {"Cal": answer(cal, "I never had it"), "Ben": answer(ben, "It was bent before"), "Ben, once more": answer(ben, "And rusty")}
    assert list(answers.values()) == [404, 200, 409] and "chuck" not in everything(cal)
    record_property("Ben is told", told["text"])
    record_property("answers to an account", ", ".join(f"{who}: {status}" for who, status in answers.items()))
    ana.post("/api/items/EQ-1001/inspection", {"passed": True, "condition": "It turns"})
    cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"})
    assert ana.post(f"{RESERVE}/R-2/approve").json()["state"] == "Confirmed"
    assert "chuck" not in everything(cal) and "bent before" not in everything(cal)      # the next borrower


# --- the operator --------------------------------------------------------------------------------------

def test_the_operator_settles_a_dispute(people, address):                                  # BR-18
    ana, ben, cal = people
    lend(ana, ben)
    ben.post("/api/items/EQ-1001/steps/claim")
    operator = Person(address)
    operator.web.headers["authorization"] = "Bearer op"
    assert operator.get("/api/disputes").json() == []
    ana.post("/api/items/EQ-1001/reports/dispute", {"account": "The porch was empty"})
    ben.post("/api/items/EQ-1001/issues/I-1/account", {"account": "I left it on the porch"})
    [dispute] = operator.get("/api/disputes").json()
    assert (dispute["loan"]["id"], dispute["owner"], dispute["loan"]["borrower"]) == ("L-1", "Ana", "Ben")
    assert dispute["issues"][0]["owner_account"] == "The porch was empty"
    settle = "/api/items/EQ-1001/settlement"
    for person in (ana, ben, cal):
        assert person.post(settle, {"came_back": True}).status_code == 401
        assert person.get("/api/disputes").status_code == 401
    first = operator.post(settle, {"came_back": True}, key="s")
    assert first.json()["state"] == "Awaiting inspection"
    assert operator.post(settle, {"came_back": True}, key="s").text == first.text
    assert operator.get("/api/disputes").json() == []


# --- everything at once ---------------------------------------------------------------------------------

def random_request(dice):
    item, r = f"/api/items/EQ-{dice.choice([1001, 1002, 1003])}", f"R-{dice.randint(1, 8)}"
    day, hour = dice.randint(8, 11), dice.randint(0, 20)
    slot = {"start": f"2027-01-{day:02}T{hour:02}:00", "end": f"2027-01-{day:02}T{hour + 2:02}:00"}
    later, now = slot | {"kind": "Book for later"}, {"kind": "Borrow now", "end": slot["end"]}
    good = {"code": "4821", "condition": "Good"}
    return dice.choice([
        ("POST", f"{item}/reservations", later), ("POST", f"{item}/reservations", later),
        ("POST", f"{item}/reservations", now), ("POST", f"{item}/reservations", now),
        ("POST", f"{item}/reservations/{r}/approve", None), ("POST", f"{item}/reservations/{r}/approve", None),
        ("POST", f"{item}/reservations/{r}/handover", good), ("POST", f"{item}/reservations/{r}/handover", good),
        ("POST", f"{item}/reservations/{r}/cancel", None), ("POST", f"{item}/steps/claim", None),
        ("POST", f"{item}/steps/acknowledge", None), ("POST", f"{item}/steps/repaired", None),
        ("POST", f"{item}/inspection", {"passed": dice.random() < .8, "condition": "Looked"}),
        ("POST", f"{item}/blocks", slot), ("POST", "/api/demo/wait", {"minutes": 2}),
        ("GET", item, None), ("GET", "/api/items", None), ("GET", "/api/borrowing", None),
        ("GET", "/api/activity", None), ("GET", "/api/notifications", None)])


@pytest.mark.parametrize("seed", range(3))
def test_twenty_browsers_at_random(app, people, eager, seed, record_property):
    """No error, no thread stuck, and every rule about one item still holds."""
    app.state.catalog.new_code = lambda: "4821"
    ana, ben, cal = people
    cal.post("/api/items", LADDER)
    for person, code in ((ana, 1001), (ben, 1002), (cal, 1003)):
        person.post(f"/api/items/EQ-{code}/windows", {"start": "2027-01-08T00:00", "end": "2027-01-20T00:00"})

    codes = []

    def browser(n):
        dice = random.Random(f"{seed} {n}")
        for _ in range(100):
            method, path, body = random_request(dice)
            owners_work = re.search("approve|handover|acknowledge|inspection|repaired", path)
            person = people[int(path[14:18]) - 1001] if owners_work else people[n % 3]
            answer = person.send(method, path, body)
            codes.append(answer.status_code)
            busy = method == "GET" and answer.status_code == 503 and "Many people are searching" in answer.text       # these twenty never pause
            assert busy or answer.status_code in (200, 403, 404, 409), answer.text
            if method == "POST" and "demo" not in path and dice.random() < .2:         # now and then a repeat
                key = str(dice.random())
                assert person.send(method, path, body, key).text == person.send(method, path, body, key).text

    at_once(*[lambda n=n: browser(n) for n in range(20)])
    for name, number in (("answered 200", codes.count(200)), ("answered 409", codes.count(409)),
                         ("answered 403 or 404", codes.count(403) + codes.count(404)), ("told that many are searching", codes.count(503)),
                         ("errors", sum(code >= 500 and code != 503 for code in codes))):
        record_property(name, number)
    assert len(codes) == 2000                                   # nobody ended early
    lent = 0
    for code in app.state.catalog.codes():
        desk = saved(app.state.catalog, code)
        blocked = sorted((r.start, r.blocked_until) for r in desk.reservations if r.blocks_calendar)
        assert all(a[1] <= b[0] for a, b in pairwise(blocked))                          # BR-04
        assert sum(loan.is_open() for loan in desk.loans) <= 1                          # BR-05
        assert len({loan.reservation_id for loan in desk.loans}) == len(desk.loans)     # BR-07
        times = [entry.at for entry in desk.activity]
        assert times == sorted(times)
        assert [e.number for e in events.since(desk, 0, None)] == list(range(1, len(desk.activity) + 1))
        lent += len(desk.loans)
    assert lent > 0


# --- the files of the page ---------------------------------------------------------------------

@pytest.mark.parametrize("path", ["", *sorted(str(file.relative_to(WEB)) for file in WEB.rglob("*") if file.is_file())])
def test_the_files_are_asked_for_again(address, path):
    """A browser that keeps a file asks each time. Otherwise it could run a new page with an old app.js."""
    first = httpx.get(f"{address}/{path}", trust_env=False)
    assert first.status_code == 200 and first.headers["cache-control"] == "no-cache"
    again = httpx.get(f"{address}/{path}", headers={"If-None-Match": first.headers["etag"]}, trust_env=False)
    assert again.status_code == 304 and again.content == b"" and again.headers["cache-control"] == "no-cache"
