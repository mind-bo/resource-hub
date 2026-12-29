"""Two copies of the program that share nothing. The first test passes because the product fails."""
import json
import random
import shutil
import socket
from datetime import timedelta

import pytest

from database import Database
from helpers import BORROWER, OTHER, OWNER, at, catalog_on
from models import Refused
from twice import Browser, other_faults, prepare, programs, promised_twice, race, saved

ROUNDS = 100
DRILLS = [f"EQ-{1001 + n}" for n in range(ROUNDS)]


def free_ports() -> list[int]:
    with socket.socket() as one, socket.socket() as other:
        for s in (one, other):
            s.bind(("127.0.0.1", 0))
        return [one.getsockname()[1], other.getsockname()[1]]


def copies(folder, names):
    """One prepared file, copied once for each name."""
    prepare(folder / "start.db", ROUNDS + 1)
    files = [folder / f"{name}.db" for name in names]
    for file in files:
        shutil.copy(folder / "start.db", file)
    return files


def confirmed(rounds) -> list[int]:
    """How many people were told "Confirmed", in each round."""
    return [sum(status == 200 and answer["state"] == "Confirmed" for status, answer, _ in answers) for answers in rounds]


# EXPECTED FAILURE OF THE PRODUCT. Both people get the slot, against BR-04 and QR-01.
# Challenge 10 turns this test round: then every round must have one winner, and no item is promised twice.
@pytest.mark.parametrize("together", [True, False], ids=["at the same moment", "one after the other"])
def test_two_copies_promise_the_same_slot_twice_every_time(tmp_path, together, record_property):
    a, b = files = copies(tmp_path, "ab")
    with programs(files, free_ports()) as addresses:
        rounds = race(*addresses, DRILLS, together)
    record_property("rounds", len(rounds))
    record_property("both confirmed", confirmed(rounds).count(2))
    record_property("promised twice in the files", len(promised_twice(files)))
    assert confirmed(rounds) == [2] * ROUNDS
    assert promised_twice(files) == set(DRILLS)

    # and nothing is wrong inside either copy
    for file, answers in zip(files, zip(*rounds)):
        record_property(f"overlaps in {file.name}", len(promised_twice([file])))
        assert promised_twice([file]) == set()
        log = [json.loads(line) for line in file.with_suffix(".log").read_text().splitlines()]
        wrong = [line for line in log if line["event"] in ("refused", "failed", "undone")]
        record_property(f"refusals and errors in {file.stem}.log", len(wrong))
        assert not wrong
        decided = {line["id"]: line["state"] for line in log if line["event"] == "decided"}
        assert decided == {id: "Confirmed" for _, _, id in answers}


@pytest.mark.parametrize("names", ["a", "aa"], ids=["one program", "two programs on one file"])
def test_with_one_file_there_is_one_winner(tmp_path, names, record_property):
    files = copies(tmp_path, names)
    with programs(files, free_ports()) as addresses:
        rounds = race(addresses[0], addresses[-1], DRILLS)
    record_property("rounds", len(rounds))
    record_property("one confirmed", confirmed(rounds).count(1))
    record_property("promised twice", len(promised_twice(files)))
    assert confirmed(rounds) == [1] * ROUNDS
    assert promised_twice(files) == set()


def test_what_else_two_copies_get_wrong(tmp_path, record_property):
    files = copies(tmp_path, "ab")
    with programs(files, free_ports()) as (a, b):
        faults = list(other_faults(a, b, "EQ-1101"))
        for number, fault in enumerate(faults, start=1):
            record_property(f"fault {number}", fault)
        assert faults == [
            "Ben asks A for EQ-1101: R-1 is Pending. He presses again: R-1 is Pending. One request key, one reservation.",
            "His browser sends the same request to B: 401 Sign in first.",
            "He signs in at B and presses again: R-1 is Pending. The same request key, and a second reservation.",
            "Ana lists a Kayak at A: EQ-1102. She opens it at B: There is no item EQ-1102.",
            "Ana lists a Ladder at B: EQ-1102.",
            "Dan signs up at A: M-104.",
            "Eve signs up at B: M-104."]
        # Ana hands the one drill over twice, because each copy checks its own loans (BR-05)
        for (_, answer, _), address in zip(race(a, b, ["EQ-1001"])[0], (a, b)):
            ana = Browser().sign_in(address, "ana")
            assert ana.ask("POST", f"{address}/api/items/EQ-1001/reservations/{answer['id']}/handover",
                           {"code": answer["pickup_code"], "condition": "Good"})[0] == 200
    asked = "SELECT borrower_id, count(*) FROM reservations WHERE item_id = 1101"
    assert [saved(file, asked) for file in files] == [[("M-102", 1)]] * 2
    open_loans = """SELECT borrower_id FROM loans JOIN reservations r ON r.item_id = loans.item_id AND r.id = reservation_id
                    WHERE closed_at IS NULL"""
    for file, copy in zip(files, "AB"):
        record_property(f"open loans at {copy}", ", ".join(borrower for borrower, in saved(file, open_loans)))
    assert [saved(file, open_loans) for file in files] == [[("M-102",)], [("M-103",)]]


def test_a_sign_in_from_before_the_copy_counts_at_both(tmp_path, record_property):
    prepare(tmp_path / "a.db", 1)
    ben = Browser()
    with programs([tmp_path / "a.db"], free_ports()) as (a,):
        ben.sign_in(a, "ben")
    Database(tmp_path / "a.db").connection.close()
    shutil.copy(tmp_path / "a.db", tmp_path / "b.db")
    with programs([tmp_path / "a.db", tmp_path / "b.db"], free_ports()) as addresses:
        answers = [ben.ask("GET", f"{address}/api/me")[0] for address in addresses]
    record_property("answers", " and ".join(map(str, answers)))
    assert answers == [200, 200]


@pytest.mark.parametrize("seed", range(5))
def test_random_bookings_each_copy_is_right_and_both_together_are_not(tmp_path, seed, record_property):
    """People ask for random times at random copies. BR-04 holds in each file, and not across them."""
    dice, files = random.Random(seed), [tmp_path / "a.db", tmp_path / "b.db"]
    catalogs = [catalog_on(Database(file)) for file in files]
    accepted = 0
    for _ in range(300):
        start = at(9, 0) + timedelta(minutes=30 * dice.randrange(400))
        with dice.choice(catalogs).desk("EQ-1001") as desk:
            try:
                wanted = desk.request_later(dice.choice([BORROWER, OTHER]), start, start + timedelta(hours=dice.randint(1, 6)))
                desk.approve(OWNER, wanted.id)
                accepted += 1
            except Refused:
                pass
    record_property("accepted", accepted)
    record_property("items promised twice in one file", sum(len(promised_twice([file])) for file in files))
    record_property("in both together", len(promised_twice(files)))
    assert accepted > 40
    assert [promised_twice([file]) for file in files] == [set(), set()]
    assert promised_twice(files) == {"EQ-1001"}
