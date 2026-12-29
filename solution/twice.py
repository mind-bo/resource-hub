"""Three copies of the program, one slot. How often is it promised to two people? Needs the demo:

python twice.py [--rounds 100] [--at ADDRESS ...]"""
import argparse
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.client import HTTPException
from itertools import combinations
from threading import Barrier

import psycopg

from main import DATABASE_URL, DEMO_PASSWORD, DETROIT
from models import Category, overlaps

SATURDAY = datetime(2027, 1, 9, tzinfo=DETROIT)
DRILL = dict(name="Cordless power drill", category=Category.POWER_TOOLS, description="With carrying case",
             accessories=["two batteries", "charger"], condition_notes="Good", general_area="Ann Arbor, MI",
             pickup_address="12 Example Street, Ann Arbor", time_zone="America/Detroit")
BORROW_NOW = {"kind": "Borrow now", "end": "2027-01-09T17:00"}
NAMES = ["Ben", "Cal", "Dan"]


class Person:
    """One browser without the pictures. It asks one copy, and if no answer comes, the next one, with the same key."""

    def __init__(self, name: str, addresses: list[str]):
        self.name, self.addresses, self.cookie, self.again = name, addresses, "", 0
        account = {"email": f"{name.lower()}@example.com", "password": DEMO_PASSWORD}
        self.ask("POST", "/api/members", account | {"name": name, "general_area": "Ann Arbor, MI"})     # or has one already
        if self.ask("POST", "/api/session", account)[0] != 200:
            raise SystemExit(f"{name} cannot sign in. Is this the demo?")

    def ask(self, method: str, path: str, body: dict | None = None, key: str | None = None) -> tuple[int, dict, str]:
        """Returns the status, the answer and the ID of the request."""
        key, over = key or str(uuid.uuid4()), time.monotonic() + 30
        while True:
            request = urllib.request.Request(self.addresses[0] + path, body and json.dumps(body).encode(), method=method, headers={
                "Content-Type": "application/json", "Idempotency-Key": key, "Cookie": self.cookie})
            try:
                answer = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10)
            except urllib.error.HTTPError as refusal:
                answer = refusal
            except (OSError, HTTPException):
                answer = None
            if answer and "Retry-After" in answer.headers:             # we ask more than a person would. Wait as we are told
                time.sleep(int(answer.headers["Retry-After"]))
                continue
            if answer and answer.status < 500:
                with answer:
                    self.cookie = answer.headers.get("Set-Cookie", self.cookie).split(";")[0]
                    return answer.status, json.load(answer), answer.headers["X-Request-ID"]
            if time.monotonic() > over:
                raise SystemExit(f"{self.name} got no answer for 30 seconds.")
            self.again += 1
            self.addresses = self.addresses[1:] + self.addresses[:1]
            time.sleep(0.1)


def prepare(addresses: list[str], drills: int) -> list[str]:
    """It is Saturday, 2 PM. Ana lists these drills. All are free until 6 PM and can be borrowed now."""
    ana = Person("Ana", addresses)

    def ask(*request) -> dict:
        status, answer, _ = ana.ask(*request)
        if status != 200:
            raise SystemExit(f"{request}: {answer}")
        return answer

    now = datetime.fromisoformat(ask("GET", "/api/demo")["now"])
    if (early := (SATURDAY.replace(hour=14) - now) // timedelta(minutes=1)) > 0:
        ask("POST", "/api/demo/wait", {"minutes": early})
    codes = [ask("POST", "/api/items", DRILL)["code"] for _ in range(drills)]
    for code in codes:
        ask("POST", f"/api/items/{code}/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
        ask("POST", f"/api/items/{code}/steps/borrow-now-on")
    return codes


def race(addresses: list[str], drills: list[str]) -> tuple[list[list[tuple[int, dict, str]]], int]:
    """One round for each drill: three people at different copies borrow it now, until 5 PM.
    Returns their answers, and how often somebody had to ask again."""
    people = [Person(name, addresses[n % len(addresses):] + addresses[:n % len(addresses)]) for n, name in enumerate(NAMES)]
    start = Barrier(len(people))

    def borrow(person: Person, drill: str) -> tuple[int, dict, str]:
        start.wait()                                # all are ready, so go
        return person.ask("POST", f"/api/items/{drill}/reservations", BORROW_NOW)

    with ThreadPoolExecutor(len(people)) as threads:
        rounds = [list(threads.map(borrow, people, [drill] * len(people))) for drill in drills]
    return rounds, sum(person.again for person in people)


def winners(rounds: list) -> Counter:
    """How many rounds had 0, 1, 2 or 3 people who were told "Confirmed"."""
    return Counter(sum(status == 200 and answer["state"] == "Confirmed" for status, answer, _ in answers) for answers in rounds)


def saved(url: str, question: str) -> list[tuple]:
    with psycopg.connect(url) as db:
        return db.execute(question).fetchall()


def promises(url: str) -> dict[str, list[tuple]]:
    """What the database says, item by item: from when, until when, and to whom."""
    found = defaultdict(list)
    for code, *promise in saved(url, """SELECT display_code, "start", blocked_until, members.name FROM reservations
            JOIN items ON items.id = item_id JOIN members ON members.id = borrower_id
            WHERE reservations.state IN ('Confirmed', 'Fulfilled')"""):
        found[code].append(tuple(promise))
    return found


def promised_twice(url: str) -> set[str]:
    """The items that are promised to two people for the same time (BR-04)."""
    return {code for code, all in promises(url).items() if any(overlaps(*one[:2], *other[:2]) for one, other in combinations(all, 2))}


def not_saved(url: str, rounds: list) -> list[str]:
    """Who was told "Confirmed" and is not in the database (BR-12)."""
    names = {code: {name for *_, name in all} for code, all in promises(url).items()}
    return [f"{answer['item']} {name}" for answers in rounds for name, (status, answer, _) in zip(NAMES, answers)
            if status == 200 and name not in names.get(answer["item"], ())]


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--rounds", type=int, default=100)
    options.add_argument("--at", nargs="+", metavar="ADDRESS", default=["http://127.0.0.1:8000"],
                         help="the door, or several copies: then each person starts at another one")
    given = options.parse_args()
    url = os.environ.get("DATABASE_URL", DATABASE_URL)
    drills = prepare(given.at, given.rounds)
    print(f"{drills[0]} to {drills[-1]} are free. Go.", flush=True)
    rounds, again = race(given.at, drills)
    count = winners(rounds)
    print(f"{len(rounds)} rounds, {len(NAMES)} people each. Confirmed: nobody {count[0]}, one {count[1]}, more {count[2] + count[3]}")
    print(f"Asked again after no answer: {again} times")
    print(f"In the database: promised twice {len(promised_twice(url))}, told but not saved {len(not_saved(url, rounds))}")
    print(f"\nThe last round, {drills[-1]}:")
    for name, (_, answer, id) in zip(NAMES, rounds[-1]):
        print(f"  {name}, request {id}: " + (f"{answer['id']} is {answer['state']}" if "id" in answer else answer["refused"]))


if __name__ == "__main__":
    main()
