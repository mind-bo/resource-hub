"""Three copies of the program, one slot. How often is it promised to two people? Needs the demo:

python twice.py [--rounds 100] [--searching 60] [--at ADDRESS ...]"""
import argparse
import json
import os
import random
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.client import HTTPException
from itertools import combinations
from threading import Barrier, Event, Thread

import psycopg

from explain import faster_than
from main import DEMO_PASSWORD, DETROIT, PEOPLE_URL, SHARD_URLS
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
        self.name, self.addresses, self.cookie, self.again, self.hasty = name, addresses, "", 0, 0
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
                try:
                    answer = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10)
                except urllib.error.HTTPError as refusal:
                    answer = refusal
                with answer:
                    text = answer.read()                                # a copy that is killed now has sent half an answer, and that is none
            except (OSError, HTTPException):
                answer = None
            if answer and "Retry-After" in answer.headers:             # we ask more than a person would. Wait as we are told
                self.hasty += 1
                time.sleep(int(answer.headers["Retry-After"]))
                continue
            if answer and answer.status < 500:
                self.cookie = answer.headers.get("Set-Cookie", self.cookie).split(";")[0]
                return answer.status, json.loads(text), answer.headers["X-Request-ID"]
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


def race(addresses: list[str], drills: list[str], took: list[float] | None = None) -> tuple[list[list[tuple[int, dict, str]]], int]:
    """One round for each drill: three people at different copies borrow it now, until 5 PM.
    Whoever has it gives it back before the next round, for a member can have only three.
    Returns their answers, and how often somebody had to ask again. Adds to took how long each one waited, in milliseconds."""
    people = [Person(name, addresses[n % len(addresses):] + addresses[:n % len(addresses)]) for n, name in enumerate(NAMES)]
    start = Barrier(len(people))

    def borrow(person: Person, drill: str) -> tuple[int, dict, str]:
        start.wait()                                # all are ready, so go
        began = time.perf_counter()
        answer = person.ask("POST", f"/api/items/{drill}/reservations", BORROW_NOW)
        if took is not None:
            took.append((time.perf_counter() - began) * 1000)
        return answer

    rounds = []
    with ThreadPoolExecutor(len(people)) as threads:
        for drill in drills:
            rounds.append(list(threads.map(borrow, people, [drill] * len(people))))
            for person, (status, answer, _) in zip(people, rounds[-1]):
                if status == 200:
                    person.ask("POST", f"/api/items/{drill}/reservations/{answer['id']}/cancel")
    return rounds, sum(person.again for person in people)


@contextmanager
def searching(addresses: list[str], count: int):
    """So many people search meanwhile, each for other words, so the cache cannot help. Gives what they were told, and how often."""
    eve, over, told = Person("Eve", addresses), Event(), Counter()
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def search(n: int) -> None:
        while not over.wait(random.uniform(0.25, 0.75)):
            path = f"{addresses[n % len(addresses)]}/api/items?name=drill%20{random.randrange(10**9)}"
            try:
                with web.open(urllib.request.Request(path, headers={"Cookie": eve.cookie}), timeout=10):
                    told["answered"] += 1
            except urllib.error.HTTPError as error:
                told[f"told to try again ({error.code})"] += 1
            except OSError:
                told["no answer for 10 seconds"] += 1
    threads = [Thread(target=search, args=[n]) for n in range(count)]
    for thread in threads:
        thread.start()
    time.sleep(5 * (count > 0))                     # until all of them are at it
    try:
        yield told
    finally:
        over.set()
        for thread in threads:
            thread.join()


def winners(rounds: list) -> Counter:
    """How many rounds had 0, 1, 2 or 3 people who were told "Confirmed"."""
    return Counter(sum(status == 200 and answer["state"] == "Confirmed" for status, answer, _ in answers) for answers in rounds)


def saved(urls: list[str], question: str) -> list[tuple]:
    """What these databases answer, one after the other."""
    rows = []
    for url in urls:
        with psycopg.connect(url) as db:
            rows += db.execute(question).fetchall()
    return rows


def promises(urls: list[str]) -> dict[str, list[tuple]]:
    """What the databases say, people first and then the shards. Item by item: from when, until when, and to whom.
    A reservation with a pickup code was confirmed once, also if it was cancelled since."""
    people, *shards = urls
    names, found = dict(saved([people], "SELECT id, name FROM members")), defaultdict(list)
    for item_id, start, until, borrower in saved(shards, """SELECT item_id, "start", blocked_until, borrower_id FROM reservations
            WHERE pickup_code IS NOT NULL"""):
        found[f"EQ-{item_id}"].append((start, until, names[borrower]))
    return found


def promised_twice(urls: list[str]) -> set[str]:
    """The items that are promised to two people for the same time (BR-04)."""
    return {code for code, all in promises(urls).items() if any(overlaps(*one[:2], *other[:2]) for one, other in combinations(all, 2))}


def not_saved(urls: list[str], rounds: list) -> list[str]:
    """Who was told "Confirmed" and is in no database (BR-12)."""
    names = {code: {name for *_, name in all} for code, all in promises(urls).items()}
    return [f"{answer['item']} {name}" for answers in rounds for name, (status, answer, _) in zip(NAMES, answers)
            if status == 200 and name not in names.get(answer["item"], ())]


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--rounds", type=int, default=100)
    options.add_argument("--searching", type=int, default=0, metavar="PEOPLE", help="so many others search all the time")
    options.add_argument("--at", nargs="+", metavar="ADDRESS", default=["http://127.0.0.1:8000"],
                         help="the door, or several copies: then each person starts at another one")
    given = options.parse_args()
    urls = [os.environ.get("PEOPLE_URL", PEOPLE_URL), *os.environ.get("SHARD_URLS", SHARD_URLS).split()]
    drills = prepare(given.at, given.rounds)
    print(f"{drills[0]} to {drills[-1]} are free. Go.", flush=True)
    took = []
    with searching(given.at, given.searching) as told:
        rounds, again = race(given.at, drills, took)
    count = winners(rounds)
    print(f"{len(rounds)} rounds, {len(NAMES)} people each. Confirmed: nobody {count[0]}, one {count[1]}, more {count[2] + count[3]}")
    print(f"Asked again after no answer: {again} times")
    print(f"Time to be told yes or no (QR-04: 95% under 500 ms): median {faster_than(took, 0.5):,.0f} ms, 95% {faster_than(took, 0.95):,.0f} ms, longest {max(took):,.0f} ms")
    if given.searching:
        print(f"{given.searching} people searched: " + (", ".join(f"{count:,} {what}" for what, count in told.most_common()) or "none got an answer"))
    print(f"In the shards: promised twice {len(promised_twice(urls))}, told but not saved {len(not_saved(urls, rounds))}")
    print(f"\nThe last round, {drills[-1]}:")
    for name, (_, answer, id) in zip(NAMES, rounds[-1]):
        print(f"  {name}, request {id}: " + (f"{answer['id']} is {answer['state']}" if "id" in answer else answer["refused"]))


if __name__ == "__main__":
    main()
