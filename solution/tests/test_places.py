"""FR-18: a member has at most three open borrowings, whatever dies, freezes or comes twice on the way."""
import os
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import move_items
from database import Unreachable
from helpers import FRIDAY_10AM, in_shards, move_or_finish, open_database, pass_on, urls_of, worker_of
from places import AGAIN, Places
from test_races import at_once
from web import DEMO_PASSWORD, Person, cache_of, demo_app, running
from workflow import Workflow, differences, mend

HERE = Path(__file__).parent
FULL = "You already have 3 open borrowings, the most at one time."

NOW = {"kind": "Borrow now", "end": "2027-01-08T17:00"}
EVENING = {"kind": "Book for later", "start": "2027-01-08T18:00", "end": "2027-01-08T20:00"}
OPEN = """SELECT 'EQ-' || r.item_id || ' ' || r.id AS record, r.item_id, r.place, r.borrower_id FROM reservations r
    LEFT JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
    WHERE r.state = 'Confirmed' OR r.state = 'Fulfilled' AND l.closed_at IS NULL"""


def open_borrowings(catalog, who="M-102") -> list[str]:
    return [row["record"] for row in in_shards(catalog, OPEN) if row["borrower_id"] == who]


def places_of(catalog, who=None) -> set[tuple]:
    return {(row["item_id"], row["name"], row["member_id"]) for row in catalog.shards.people.ask("SELECT * FROM places")
            if who in (None, row["member_id"])}


def agree(catalog) -> bool:
    """Every open borrowing has its place, and there is no other place."""
    return places_of(catalog) == {(row["item_id"], row["place"], row["borrower_id"]) for row in in_shards(catalog, OPEN)}


def half_a_minute_later(catalog) -> None:
    """All claims are due, as if nobody had spoken of them for so long. Then the workers ask for them."""
    with catalog.shards.people.writing() as db:
        db.execute("UPDATE places SET ask_at = now()")
    worker = worker_of(catalog)
    while worker.ask_for_a_place():
        pass


def wait_until_given_up(catalog) -> None:
    """A database ends a transaction that stands still after 2 seconds, or at the latest after 8, if it stood still in the middle of its questions."""
    time.sleep(0.6)                                             # or a transaction that began just now would not be seen
    over = time.monotonic() + 30
    while catalog.shards.people.ask("SELECT * FROM pg_stat_activity WHERE datname = ANY(%s) AND xact_start < now() - interval '0.5 s'",
                                    [[url.rsplit("/", 1)[1] for url in urls_of(catalog.shards.people.url)]]):
        assert time.monotonic() < over
        time.sleep(0.1)


@pytest.fixture
def shop(app, people):
    """Ana has six more drills, in both shards, and all can be borrowed today."""
    ana, ben, cal = people
    return app.state.catalog, ana, ben, six_drills(ana)            # EQ-1003 to EQ-1008


def six_drills(ana) -> list[str]:
    today = {"start": "2027-01-08T09:00", "end": "2027-01-08T22:00"}
    drill = {k: v for k, v in ana.item().items() if k in ("name", "category", "description", "accessories", "condition_notes", "general_area", "pickup_address", "time_zone")}
    codes = [ana.post("/api/items", drill).json()["code"] for _ in range(6)]
    for code in codes:
        assert ana.post(f"/api/items/{code}/windows", today).status_code == 200
    return codes


def borrow(who, code, key=None):
    return who.post(f"/api/items/{code}/reservations", NOW, key)


def told(ask):
    """The answer that this person gets in the end. If a computer is so busy that a database is silent for half a second, everybody is told 503
    for 5 seconds. Then ask again, as the page does: a change with the same key, so nothing is done twice."""
    over = time.monotonic() + 30
    while (answer := ask()).status_code == 503 and time.monotonic() < over:
        time.sleep(0.2)
    return answer


def confirmed(answer) -> bool:
    return answer.status_code == 200 and answer.json()["state"] == "Confirmed"


def used(who) -> int:
    return who.web.get("/api/places").json()["used"]


@contextmanager
def another_copy(catalog):
    """A second copy at the same databases. It freezes after it has claimed a place, until somebody wakes it."""
    copy = demo_app(catalog.shards.people.url, shards=open_database(catalog.shards.people.url))
    claimed, awake, claim = threading.Event(), threading.Event(), copy.state.catalog.places.claim

    def claim_and_freeze(*given):
        place = claim(*given)
        claimed.set()
        assert awake.wait(60)
        return place
    copy.state.catalog.places.claim = claim_and_freeze
    with running(copy) as address:
        yield address, claimed, awake


# --- the rule ---------------------------------------------------------------------------------------------------------------

def test_three_and_no_fourth(shop):
    catalog, ana, ben, codes = shop
    assert [confirmed(borrow(ben, code)) for code in codes[:3]] == [True] * 3 and used(ben) == 3
    no = borrow(ben, codes[3])
    assert (no.status_code, no.json()["refused"]) == (409, FULL) and used(ben) == 3
    asked = ben.post(f"/api/items/{codes[3]}/reservations", EVENING)                    # a request holds nothing, so it needs no place
    assert asked.json()["state"] == "Pending" and used(ben) == 3 and agree(catalog)

    at = f"/api/items/{codes[3]}/reservations/{asked.json()['id']}"
    no = ana.post(f"{at}/approve")
    assert no.status_code == 409 and no.json() == {"refused": "The request stays Pending. The borrower already has 3 open borrowings, the most at one time."}
    assert ana.item(codes[3])["reservations"][0]["state"] == "Pending"
    assert ben.post(f"/api/items/{codes[0]}/reservations/R-1/cancel").status_code == 200 and used(ben) == 2
    assert confirmed(ana.post(f"{at}/approve")) and used(ben) == 3 and agree(catalog)


def test_who_approves_uses_no_place_of_their_own_and_a_stranger_uses_nobodys(shop, people):
    catalog, ana, ben, codes = shop
    r = ben.post(f"/api/items/{codes[0]}/reservations", EVENING).json()["id"]
    assert people[2].post(f"/api/items/{codes[0]}/reservations/{r}/approve").status_code == 403
    assert used(ben) == used(people[2]) == 0
    assert confirmed(ana.post(f"/api/items/{codes[0]}/reservations/{r}/approve")) and (used(ana), used(ben)) == (0, 1)


def test_a_slot_that_is_gone_declines_the_request_also_at_the_limit(shop):
    """The domain model asks for the limit only if the time is still available."""
    catalog, ana, ben, codes = shop
    r = ben.post(f"/api/items/{codes[3]}/reservations", EVENING).json()["id"]
    assert all(confirmed(borrow(ben, code)) for code in codes[:3])
    ana.post(f"/api/items/{codes[3]}/blocks", {"start": "2027-01-08T19:00", "end": "2027-01-08T21:00"})
    assert ana.post(f"/api/items/{codes[3]}/reservations/{r}/approve").json()["reason"] == "slot taken" and used(ben) == 3


def test_a_reservation_and_its_loan_are_one(shop):
    catalog, ana, ben, codes = shop
    r = borrow(ben, codes[0]).json()
    assert ana.post(f"/api/items/{codes[0]}/reservations/{r['id']}/handover", {"code": r["pickup_code"], "condition": "Good"}).status_code == 200
    assert used(ben) == 1 and agree(catalog)


def collected(ana, ben, code):
    r = borrow(ben, code).json()
    assert ana.post(f"/api/items/{code}/reservations/{r['id']}/handover", {"code": r["pickup_code"], "condition": "Good"}).status_code == 200


def settle(ana, code, came_back):
    ana.web.post(f"/api/items/{code}/reports/dispute", json={"account": "No"}, headers={"Idempotency-Key": "d"})
    assert ana.web.post(f"/api/items/{code}/settlement", json={"came_back": came_back}, headers={"Idempotency-Key": "s", "Authorization": "Bearer op"}).status_code == 200


def lost(ana, code, step):
    assert ana.post(f"/api/items/{code}/reports/missing", {"account": "Gone"}).status_code == 200
    assert ana.post(f"/api/items/{code}/steps/{step}").status_code == 200


ENDS = {"the borrower cancels": (False, lambda ana, ben, code: ben.post(f"/api/items/{code}/reservations/R-1/cancel")),
        "the owner cancels": (False, lambda ana, ben, code: ana.post(f"/api/items/{code}/reservations/R-1/cancel")),
        "the item is retired": (False, lambda ana, ben, code: ana.post(f"/api/items/{code}/steps/retire")),
        "the pickup is missed": (False, lambda ana, ben, code: ana.wait(30)),
        "the item is not ready": (False, lambda ana, ben, code: (ana.post(f"/api/items/{code}/steps/maintenance"), ana.wait(30))),
        "it is back": (True, lambda ana, ben, code: ana.post(f"/api/items/{code}/steps/acknowledge")),
        "an operator says it is back": (True, lambda ana, ben, code: (ben.post(f"/api/items/{code}/steps/claim"), settle(ana, code, True))),
        "an operator says it is lost": (True, lambda ana, ben, code: (ben.post(f"/api/items/{code}/steps/claim"), settle(ana, code, False))),
        "it is found": (True, lambda ana, ben, code: lost(ana, code, "found")),
        "it is lost": (True, lambda ana, ben, code: lost(ana, code, "confirm-loss"))}


@pytest.mark.parametrize("end", ENDS)
def test_every_way_to_end_gives_the_place_back_at_once(shop, end):
    """No reader and no worker is there. The commit that ended the borrowing is followed by the one that gives the place back."""
    catalog, ana, ben, codes = shop
    loan, act = ENDS[end]
    collected(ana, ben, codes[0]) if loan else borrow(ben, codes[0])
    assert used(ben) == 1
    act(ana, ben, codes[0])
    assert used(ben) == 0 and agree(catalog) and open_borrowings(catalog) == []


# --- the same request again ----------------------------------------------------------------------------------------------------

def test_the_same_request_claims_once(shop, eager):
    catalog, ana, ben, codes = shop
    answers = at_once(*[lambda: borrow(ben, codes[0], "ben-1")] * 10)
    assert {a.status_code for a in answers} == {200} and len({a.text for a in answers}) == 1 and used(ben) == 1 and agree(catalog)


def test_the_first_answer_stays_whatever_the_places_say_now(shop):
    """BR-11: yes stays yes when all places are in use, and no stays no when one is free."""
    catalog, ana, ben, codes = shop
    first = [borrow(ben, code, f"key {code}") for code in codes[:4]]
    assert [confirmed(one) for one in first] == [True, True, True, False]
    ben.post(f"/api/items/{codes[0]}/reservations/R-1/cancel")
    assert [borrow(ben, code, f"key {code}").text for code in codes[:4]] == [one.text for one in first]
    assert used(ben) == 2 and agree(catalog)                            # and no repeat has kept a place
    assert confirmed(borrow(ben, codes[3])) and used(ben) == 3


def test_a_refused_borrowing_gives_its_place_back_at_once(shop, people):
    catalog, ana, ben, codes = shop
    assert confirmed(borrow(people[2], codes[0]))
    assert borrow(ben, codes[0]).status_code == 409 and used(ben) == 0 and agree(catalog)
    assert ben.post("/api/items/EQ-9999/reservations", NOW).status_code == 404 and used(ben) == 0


# --- a copy that dies or freezes on the way --------------------------------------------------------------------------------------

def naive(self, claim) -> None:
    """What comes to mind first: nothing is booked under this place, so take it back."""
    with self.catalog.look(f"EQ-{claim['item_id']}") as desk:
        if claim["name"] not in desk.places:
            self.places.give_back(claim["item_id"], [claim["name"]])


@pytest.mark.parametrize("undo, most", [("naive", 4), ("in the shard", 3)])
def test_the_fourth_borrowing(shop, monkeypatch, undo, most):
    """A copy claims Ben's last place and freezes. The place is taken back, Ben uses it for something else, and then the copy wakes up."""
    if undo == "naive":
        monkeypatch.setattr(Workflow, "settle", naive)
    catalog, ana, ben, codes = shop
    assert confirmed(borrow(ben, codes[0])) and confirmed(borrow(ben, codes[1]))
    with another_copy(catalog) as (address, claimed, awake):
        there, answers = Person(address, "ben@example.com"), []
        late = threading.Thread(target=lambda: answers.append(borrow(there, codes[2], "late")))
        late.start()
        assert claimed.wait(10) and used(ben) == 3 and borrow(ben, codes[3]).json()["refused"] == FULL
        half_a_minute_later(catalog)
        assert used(ben) == 2 and confirmed(borrow(ben, codes[3]))
        awake.set()
        late.join()
    assert len(open_borrowings(catalog)) == most
    if most == 3:
        assert answers[0].json() == {"refused": "ResourceHub stopped in the middle of this, and nothing was booked. Try again."}
        assert agree(catalog) and borrow(ben, codes[2], "late").text == answers[0].text


@pytest.mark.parametrize("undo, most", [("naive", 4), ("in the shard", 3)])
def test_the_fourth_borrowing_by_an_approval(shop, monkeypatch, undo, most):
    """The same with the owner's key: here the reservation is there already, and must stay as it is."""
    if undo == "naive":
        monkeypatch.setattr(Workflow, "settle", naive)
    catalog, ana, ben, codes = shop
    r = ben.post(f"/api/items/{codes[2]}/reservations", EVENING).json()["id"]
    at = f"/api/items/{codes[2]}/reservations/{r}"
    assert confirmed(borrow(ben, codes[0])) and confirmed(borrow(ben, codes[1]))
    with another_copy(catalog) as (address, claimed, awake):
        there, answers = Person(address, "ana@example.com"), []
        late = threading.Thread(target=lambda: answers.append(there.post(f"{at}/approve")))
        late.start()
        assert claimed.wait(10) and used(ben) == 3
        half_a_minute_later(catalog)
        assert confirmed(borrow(ben, codes[3]))
        awake.set()
        late.join()
    assert len(open_borrowings(catalog)) == most
    if most == 3:
        assert answers[0].status_code == 409 and ana.item(codes[2])["reservations"][0]["state"] == "Pending" and agree(catalog)
        ben.post(f"/api/items/{codes[3]}/reservations/R-1/cancel")
        assert confirmed(ana.post(f"{at}/approve")) and agree(catalog)      # she tries again, and that is a new request


def test_a_repeat_that_comes_before_the_half_minute_is_over_goes_on(shop):
    """A copy claims and freezes. The browser asks another one, with the same key, and gets its drill. Then the first one wakes up."""
    catalog, ana, ben, codes = shop
    with another_copy(catalog) as (address, claimed, awake):
        there, answers = Person(address, "ben@example.com"), []
        late = threading.Thread(target=lambda: answers.append(borrow(there, codes[0], "same")))
        late.start()
        assert claimed.wait(10)
        now = borrow(ben, codes[0], "same")
        half_a_minute_later(catalog)
        awake.set()
        late.join()
    assert confirmed(now) and answers[0].text == now.text and used(ben) == 1 and agree(catalog)


def booking(catalog, point, what, code, key, **more) -> subprocess.Popen:
    url = catalog.shards.people.url
    return subprocess.Popen([sys.executable, HERE / "stopping_booking.py", str(point), what, code, key], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "CACHE_URL": cache_of(url)} | more)


BOOKINGS = ["borrow", "borrow a taken one", "approve", "cancel"]


@pytest.mark.parametrize("what", BOOKINGS)
@pytest.mark.parametrize("fault", ["killed", "frozen"])
def test_a_copy_stops_at_every_point_of_a_booking(new_url, what, fault, record_property):
    """Ben has two open borrowings. A copy stops in the middle of his third, or of giving one back. What is left is put in order, he borrows
    as much as he can elsewhere, and the frozen copy wakes up. He never has a fourth, and in the end every place is right."""
    def start():
        app = demo_app(new_url())
        catalog, codes = app.state.catalog, []
        for n in range(6):
            codes.append(catalog.list_item("M-101", name="Drill", category="Power tools", description="-", accessories=[], condition_notes="-",
                                           general_area="-", pickup_address="-", time_zone=ZoneInfo("America/Detroit")))
            with catalog.desk(codes[-1]) as desk:
                desk.add_window("M-101", FRIDAY_10AM, FRIDAY_10AM + timedelta(hours=12))
        return app, catalog, codes

    def signed_in(address, name) -> Person:
        person = Person(address)
        assert told(lambda: person.post("/api/session", {"email": f"{name}@example.com", "password": DEMO_PASSWORD})).status_code == 200
        return person

    def surely(who, code) -> bool:
        return confirmed(told(lambda: borrow(who, code, f"for {code}")))

    def prepare(app, codes):
        with running(app) as address:
            ben = signed_in(address, "ben")
            assert surely(ben, codes[0]) and surely(ben, codes[1])
            if what == "borrow a taken one":
                assert surely(signed_in(address, "cal"), codes[2])
            if what == "approve":
                assert told(lambda: ben.post(f"/api/items/{codes[2]}/reservations", EVENING, "later")).status_code == 200
        return codes[0] if what == "cancel" else codes[2]

    app, catalog, codes = start()
    out, wrong = booking(catalog, 0, what, prepare(app, codes), "k").communicate(timeout=60)
    assert out, wrong
    points = out.splitlines()[-1].split(",")
    seen = Counter()

    def stop(point):
        app, catalog, codes = start()
        code = prepare(app, codes)
        copy = booking(catalog, point, what, code, "k", **({"FREEZE": "yes"} if fault == "frozen" else {}))
        try:
            if fault == "killed":
                copy.communicate(timeout=60)
                assert copy.returncode == -signal.SIGKILL
            else:
                over = time.monotonic() + 60
                while os.waitpid(copy.pid, os.WNOHANG | os.WUNTRACED) == (0, 0):
                    assert time.monotonic() < over
                    time.sleep(0.01)
            with running(app) as address:
                ben = signed_in(address, "ben")
                if fault == "frozen":
                    wait_until_given_up(catalog)
                half_a_minute_later(catalog)
                assert agree(catalog), (point, points[point - 1])
                before = used(ben)
                got = [surely(ben, one) for one in codes[3:]]
                assert before + sum(got) == 3 == len(open_borrowings(catalog)), (point, points[point - 1])
                if fault == "frozen":
                    copy.send_signal(signal.SIGCONT)
                    copy.communicate(timeout=60)
                    half_a_minute_later(catalog)
                assert len(open_borrowings(catalog)) in ((2, 3) if what == "cancel" else (3,)) and agree(catalog), (point, points[point - 1])
                seen[before] += 1
        finally:
            copy.kill()
        catalog.shards.close()

    with ThreadPoolExecutor(4) as threads:
        list(threads.map(stop, range(1, len(points) + 1)))
    record_property("points", len(points))
    record_property("places in use afterwards", ", ".join(f"{places} at {n} points" for places, n in sorted(seen.items())))


# --- people is away, or somebody holds a member -----------------------------------------------------------------------------------

def test_the_answer_does_not_wait_for_a_place_that_cannot_be_given_back(shop, monkeypatch):
    catalog, ana, ben, codes = shop
    borrow(ben, codes[0])
    real = Places.give_back

    def away(*given):
        raise Unreachable("people")
    monkeypatch.setattr(Places, "give_back", away)
    assert ben.post(f"/api/items/{codes[0]}/reservations/R-1/cancel").json()["state"] == "Cancelled" and used(ben) == 1
    monkeypatch.setattr(Places, "give_back", real)
    pass_on(catalog)                                                    # the event of the cancellation comes to the workflow
    assert used(ben) == 0 and agree(catalog)


def test_a_claim_waits_a_second_for_another_one_of_the_same_member(shop, people):
    catalog, ana, ben, codes = shop
    catalog.shards.people.breaker.rest = 0.1
    with catalog.shards.people.writing() as db:
        db.execute("SELECT id FROM members WHERE id = 'M-102' FOR UPDATE")
        began = time.monotonic()
        assert borrow(ben, codes[0]).status_code == 503 and 0.9 < time.monotonic() - began < 2.5
        assert confirmed(borrow(people[2], codes[1]))                   # nobody else notices
    assert confirmed(borrow(ben, codes[0])) and agree(catalog)


# --- everything at once -------------------------------------------------------------------------------------------------------------

def test_a_move_that_broke_off_hides_a_borrowing_until_somebody_finishes_it(shop, monkeypatch, record_property):
    catalog, ana, ben, codes = shop
    assert all(confirmed(borrow(ben, code)) for code in codes[:3])
    shards, real, calls = open_database(catalog.shards.people.url), move_items.finish, []

    def finish(shards):
        calls.append(len(open_borrowings(catalog)))
        if len(calls) == 2:                                             # given away, and not taken yet
            raise Unreachable("shard 1")
        real(shards)
    monkeypatch.setattr(move_items, "finish", finish)
    bucket = int(codes[0][3:]) % 1000
    move_or_finish(shards, bucket, 1 if shards.where[bucket] is shards.shards[1] else 2)
    assert calls[:3] == [3, 2, 2] and used(ben) == 3                    # hidden, and still no place for a fourth
    assert len(open_borrowings(catalog)) == 3 and agree(catalog)
    refused = borrow(ben, codes[3])
    record_property("in the shards before the move, while it was broken off, and afterwards", f"{calls[0]}, {calls[1]}, {len(open_borrowings(catalog))}")
    record_property("a fourth borrowing", f"{refused.status_code}, {refused.json()['refused']}")
    assert refused.status_code == 409

def test_twenty_devices_of_one_member_race_for_places(shop, record_property):
    """1,000 rounds on six drills in both shards, while their buckets move. After each round the shards have three borrowings of Ben at most."""
    catalog, ana, ben, codes = shop
    over, moves, all_there = threading.Event(), Counter(), threading.Lock()

    def move() -> None:
        shards = open_database(catalog.shards.people.url)
        while not over.wait(1):
            bucket, to = int(codes[moves.total() % 6][3:]) % 1000, moves.total() // 6 % 2 + 1
            with all_there:
                moves[bool(move_or_finish(shards, bucket, to))] += 1
    moving, found, late = threading.Thread(target=move), Counter(), 0
    cancel = lambda row: ben.post(f"/api/items/{row['record'].replace(' ', '/reservations/')}/cancel")
    moving.start()
    try:
        with ThreadPoolExecutor(20) as devices:
            for n in range(1000):
                if n % 100 == 99:               # a desk with a long past takes longer
                    codes[:] = six_drills(ana)
                answers = list(devices.map(lambda d: borrow(ben, codes[(n + d) % 6]), range(20)))
                with all_there:                 # an item on its way is in neither shard, so whoever counts waits until it has arrived
                    here = in_shards(catalog, OPEN)
                told = Counter(a.status_code for a in answers)                  # 503: a slow computer, so we gave up waiting. Then nobody knows, but it is still no fourth
                late += told[503]
                assert told[200] <= len(here) <= 3 and told[200] + told[409] + told[503] == 20 and (late or told[200] == len(here))
                found[len(here)] += 1
                gone = sum(a.status_code == 503 for a in devices.map(cancel, here))        # then it may still be there in the next round
                late += gone
                if gone or told[503]:           # and a place may be left behind. In the product a worker asks for it after half a minute, and no worker is here
                    with all_there:
                        half_a_minute_later(catalog)
    finally:
        over.set()
        moving.join()
    record_property("most in a round", max(found))
    record_property("rounds", found.total())
    record_property("rounds with three", found[3])
    record_property("told 503", late)
    record_property("buckets moved", moves[True])
    list(map(cancel, in_shards(catalog, OPEN))), half_a_minute_later(catalog)
    assert found.total() == 1000 and found[3] > 500 and moves[True] > 20 and agree(catalog) and used(ben) == 0


# --- what the tool finds ---------------------------------------------------------------------------------------------------------------

def test_the_tool_finds_what_is_wrong_and_mends_it(shop, record_property):
    catalog, ana, ben, codes = shop
    shards, people = catalog.shards, catalog.shards.people
    borrow(ben, codes[0]), borrow(ben, codes[1])
    assert differences(shards) == set()
    with people.writing() as db:
        db.execute("DELETE FROM places WHERE item_id = 1003")
        db.execute("INSERT INTO places VALUES (1006, 'M-102 old', 'M-102', '', now() + interval '20 minutes')")
        db.execute("INSERT INTO places VALUES (1007, 'M-102 new', 'M-102', 'POST ...', now() + interval '20 seconds')")
    found = differences(shards)
    record_property("the tool says", "; ".join(sorted(found)))
    assert found == {"EQ-1003 R-1 is open, and M-102 has no place for it", "M-102 has a place for EQ-1006, and nothing is open there"}
    mend(Workflow(catalog))
    record_property("wrong afterwards", len(differences(shards)))
    assert differences(shards) == set()
    assert {item for item, *_ in places_of(catalog)} == {1003, 1004, 1007}          # the last one may be on its way, so it stays


def test_a_place_in_use_is_asked_for_again_and_a_wrong_one_does_not_stay(shop):
    """Whatever the reason, and also while Kafka is away for a long time: within an hour, a worker asks."""
    catalog, ana, ben, codes = shop
    borrow(ben, codes[0]), pass_on(catalog)
    [row] = catalog.shards.people.ask("SELECT ask_at - now() AS later FROM places")
    assert AGAIN - 60 < row["later"].total_seconds() <= AGAIN
    with catalog.shards.people.writing() as db:
        db.execute("INSERT INTO places VALUES (1006, 'M-102 old', 'M-102', '', now())")
    half_a_minute_later(catalog)
    assert agree(catalog) and used(ben) == 1
