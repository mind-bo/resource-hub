"""The tests of Challenge 9, turned round: now there are three copies, and one place for each item."""
import json

import pytest

from twice import Person, not_saved, prepare, promised_twice, race, saved, winners
from helpers import shard_url, urls_of
from web import programs

LATER = {"kind": "Book for later", "start": "2027-01-09T15:00", "end": "2027-01-09T17:00"}


@pytest.fixture
def copies(new_url, tmp_path):
    """Three real programs, started at the same moment on a database that has only its tables."""
    with programs(url := new_url(), 3, tmp_path) as started:
        yield url, [address for address, _ in started]


def test_every_round_has_one_winner(copies, tmp_path, record_property):
    url, addresses = copies
    rounds, again = race(addresses, prepare(addresses, 100))
    twice, lost = promised_twice(urls_of(url)), not_saved(urls_of(url), rounds)
    record_property("rounds", len(rounds))
    record_property("one confirmed", winners(rounds)[1])
    record_property("promised twice", len(twice))
    record_property("told but not saved", len(lost))
    assert winners(rounds) == {1: 100} and again == 0
    assert twice == set() and lost == []
    assert all(answer["refused"].startswith("The slot is taken") for answers in rounds for status, answer, _ in answers if status != 200)
    lines = [json.loads(line) for file in tmp_path.glob("*.log") for line in file.read_text().splitlines()]
    states = {line["id"]: line["state"] for line in lines if line["event"] == "decided"}
    assert all(states[id] == answer["state"] for answers in rounds for status, answer, id in answers if status == 200)


def test_copies_that_start_together_add_one_demo(copies):
    url, _ = copies
    assert saved([url], "SELECT id, name FROM members ORDER BY id") == [("M-101", "Ana"), ("M-102", "Ben"), ("M-103", "Cal")]
    assert saved(urls_of(url)[1:], "SELECT display_code FROM items") == [("EQ-1002",), ("EQ-1001",)]     # shard 1, shard 2


def test_what_two_copies_got_wrong_is_right(copies, record_property):
    url, (a, b, c) = copies
    drill, other = prepare([a], 2)
    ana, ben = Person("Ana", [a]), Person("Ben", [a])
    first = ben.ask("POST", f"/api/items/{drill}/reservations", LATER, key="one press")[:2]
    ben.addresses = [b]                                         # the same cookie and the same key, at another copy
    assert ben.ask("POST", f"/api/items/{drill}/reservations", LATER, key="one press")[:2] == first
    [(count,)] = saved([shard_url(url, drill)], "SELECT count(*) FROM reservations")
    record_property("reservations for one request key", count)
    assert first[0] == 200 and count == 1

    kayak = ana.ask("POST", "/api/items", {**ana_item(ana, drill), "name": "Kayak"})[1]["code"]
    ana.addresses = [b]
    assert ana.ask("GET", f"/api/items/{kayak}")[1]["name"] == "Kayak"
    ladder = ana.ask("POST", "/api/items", {**ana_item(ana, drill), "name": "Ladder"})[1]["code"]
    record_property("listed at a and at b", f"{kayak} and {ladder}")
    assert ladder != kayak

    Person("Dan", [a]), Person("Eve", [b])
    members = saved([url], "SELECT id FROM members ORDER BY id")[3:]
    record_property("signed up at a and at b", " and ".join(id for id, in members))
    assert members == [("M-104",), ("M-105",)]

    [answers], _ = race([a], [other])
    [loan] = [answer for status, answer, _ in answers if status == 200]
    path, answers = f"/api/items/{other}/reservations/{loan['id']}/handover", []
    for ana.addresses in ([a], [b], [c]):
        answers.append(ana.ask("POST", path, {"code": loan["pickup_code"], "condition": "Good"})[0])
    record_property("the handovers", ", ".join(map(str, answers)))
    assert answers == [200, 409, 409]


def ana_item(ana, code) -> dict:
    item = ana.ask("GET", f"/api/items/{code}")[1]
    return {name: item[name] for name in ("name", "category", "description", "accessories", "condition_notes",
                                          "general_area", "pickup_address", "time_zone")}
