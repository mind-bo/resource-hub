"""Two copies of the program, one slot. How often is it promised to two people? Leaves its files in twice/."""
import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from http.cookiejar import CookieJar
from itertools import combinations
from pathlib import Path
from threading import Barrier

from catalog import Catalog
from clock import DemoClock
from database import Database
from main import DEMO_PASSWORD, DETROIT, counted_codes
from members import Members
from models import Category, overlaps

HERE = Path(__file__).parent
SATURDAY = datetime(2027, 1, 9, tzinfo=DETROIT)
DRILL = dict(name="Cordless power drill", category=Category.POWER_TOOLS, description="With carrying case",
             accessories=["two batteries", "charger"], condition_notes="Good", general_area="Ann Arbor, MI",
             pickup_address="12 Example Street, Ann Arbor", time_zone=DETROIT)
BORROW_NOW = {"kind": "Borrow now", "end": "2027-01-09T17:00"}


# --- one prepared file, and programs that run on copies of it ---

def prepare(file: Path, drills: int) -> None:
    """It is Saturday, 2 PM. Ana owns these drills. All are free until 6 PM and can be borrowed now."""
    database = Database(file)
    clock = DemoClock(database, SATURDAY.replace(hour=14))
    members, catalog = Members(database, clock), Catalog(database, clock, counted_codes(4821))
    ana, *_ = [members.sign_up(name, f"{name.lower()}@example.com", DEMO_PASSWORD, "Ann Arbor, MI")
               for name in ("Ana", "Ben", "Cal")]
    for _ in range(drills):
        with catalog.desk(catalog.list_item(ana.id, **DRILL)) as desk:
            desk.add_window(ana.id, SATURDAY.replace(hour=9), SATURDAY.replace(hour=18))
            desk.set_borrow_now(ana.id, True)
    database.connection.close()         # the last connection moves what is in the -wal file into the file itself


@contextmanager
def programs(files: list[Path], ports: list[int]) -> Iterator[list[str]]:
    """Start python main.py once for each file, and stop them all at the end. Gives their addresses."""
    running = [subprocess.Popen([sys.executable, HERE / "main.py", "--demo", "--file", file, "--port", str(port)],
                                stdout=subprocess.DEVNULL) for file, port in zip(files, ports)]
    try:
        addresses = [f"http://127.0.0.1:{port}" for _, port in zip(files, ports)]
        for program, address in zip(running, addresses):
            while not answers(address):
                if program.poll() is not None:
                    raise SystemExit(f"The program for {address} did not start. Is its port in use?")
                time.sleep(0.05)
        yield addresses
    finally:
        for program in running:
            program.terminate()
        for program in running:
            program.wait()


def answers(address: str) -> bool:
    try:
        return Browser().ask("GET", f"{address}/api/demo")[0] == 200
    except urllib.error.URLError:
        return False


class Browser:
    """One person's browser without the pictures. Like a real one, it sends its cookie to every port of a machine."""

    def __init__(self) -> None:
        self.web = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                               urllib.request.HTTPCookieProcessor(CookieJar()))

    def ask(self, method: str, url: str, body: dict | None = None, key: str | None = None) -> tuple[int, dict, str]:
        """Returns the status, the answer and the ID of the request."""
        request = urllib.request.Request(url, body and json.dumps(body).encode(), method=method, headers={
            "Content-Type": "application/json", "Idempotency-Key": key or str(uuid.uuid4())})
        try:
            answer = self.web.open(request, timeout=10)
        except urllib.error.HTTPError as refusal:
            answer = refusal
        with answer:
            return answer.status, json.load(answer), answer.headers["X-Request-ID"]

    def sign_in(self, address: str, name: str) -> "Browser":
        status, answer, _ = self.ask("POST", f"{address}/api/session",
                                     {"email": f"{name}@example.com", "password": DEMO_PASSWORD})
        if status != 200:
            raise RuntimeError(answer)
        return self


# --- the race, and the proof ---

def race(ben_at: str, cal_at: str, drills: list[str], together: bool = True) -> list[list[tuple[int, dict, str]]]:
    """One round for each drill: Ben and Cal both borrow it now, until 5 PM. Returns their two answers."""
    people = (Browser().sign_in(ben_at, "ben"), ben_at), (Browser().sign_in(cal_at, "cal"), cal_at)
    start = Barrier(2)

    def borrow(browser: Browser, address: str, drill: str) -> tuple[int, dict, str]:
        if together:
            start.wait()                            # both are ready, so go
        return browser.ask("POST", f"{address}/api/items/{drill}/reservations", BORROW_NOW)

    with ThreadPoolExecutor(2) as threads:
        if together:
            return [list(threads.map(lambda person: borrow(*person, drill), people)) for drill in drills]
        return [[borrow(*person, drill) for person in people] for drill in drills]      # Cal asks after Ben's answer


def saved(file: Path, question: str) -> list[tuple]:
    with closing(sqlite3.connect(file)) as db:
        return db.execute(question).fetchall()


def promised_twice(files: list[Path]) -> set[str]:
    """The items that these files, put together, promise to two people for the same time (BR-04)."""
    promises = defaultdict(list)
    for file in set(files):
        for code, start, until in saved(file, """SELECT display_code, "start", blocked_until
                FROM reservations JOIN items ON items.id = item_id WHERE reservations.state IN ('Confirmed', 'Fulfilled')"""):
            promises[code].append((start, until))
    return {code for code, periods in promises.items()
            if any(overlaps(*one, *other) for one, other in combinations(periods, 2))}


def prepare_running(addresses: list[str], drills: int) -> list[str]:
    """The same start as prepare, for two copies that run already: asked for over HTTP, as Ana would."""
    codes = []
    for address in addresses:
        ana = Browser().sign_in(address, "ana")

        def ask(method: str, path: str, body: dict | None = None) -> dict:
            status, answer, _ = ana.ask(method, address + path, body)
            if status != 200:
                raise SystemExit(f"{address}{path}: {answer}")
            return answer

        now = datetime.fromisoformat(ask("GET", "/api/demo")["now"])
        if (early := (SATURDAY.replace(hour=14) - now) // timedelta(minutes=1)) > 0:
            ask("POST", "/api/demo/wait", {"minutes": early})
        codes.append([ask("POST", "/api/items", DRILL | {"time_zone": "America/Detroit"})["code"] for _ in range(drills)])
        for code in codes[-1]:
            ask("POST", f"/api/items/{code}/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
            ask("POST", f"/api/items/{code}/steps/borrow-now-on")
    if codes[0] != codes[1]:
        raise SystemExit("The two copies count their items differently. Start with new volumes: docker compose down -v")
    return codes[0]


# --- what else goes wrong ---

def other_faults(a: str, b: str, drill: str) -> Iterator[str]:
    """Smaller faults of two copies that know nothing of each other."""
    ben, key = Browser().sign_in(a, "ben"), str(uuid.uuid4())
    later = {"kind": "Book for later", "start": "2027-01-09T15:00", "end": "2027-01-09T17:00"}

    def press(address: str) -> str:
        status, answer, _ = ben.ask("POST", f"{address}/api/items/{drill}/reservations", later, key)
        return f"{answer['id']} is {answer['state']}" if status == 200 else f"{status} {answer['refused']}"

    yield f"Ben asks A for {drill}: {press(a)}. He presses again: {press(a)}. One request key, one reservation."
    yield f"His browser sends the same request to B: {press(b)}"
    ben.sign_in(b, "ben")
    yield f"He signs in at B and presses again: {press(b)}. The same request key, and a second reservation."

    ana_a, ana_b = Browser().sign_in(a, "ana"), Browser().sign_in(b, "ana")
    kayak, ladder = [DRILL | {"name": name, "time_zone": "America/Detroit"} for name in ("Kayak", "Ladder")]
    code = ana_a.ask("POST", f"{a}/api/items", kayak)[1]["code"]
    yield f"Ana lists a Kayak at A: {code}. She opens it at B: {ana_b.ask('GET', f'{b}/api/items/{code}')[1]['refused']}"
    yield f"Ana lists a Ladder at B: {ana_b.ask('POST', f'{b}/api/items', ladder)[1]['code']}."

    for address, copy, name in (a, "A", "Dan"), (b, "B", "Eve"):
        account = {"name": name, "email": f"{name.lower()}@example.com", "password": DEMO_PASSWORD,
                   "general_area": "Ann Arbor, MI"}
        yield f"{name} signs up at {copy}: {Browser().ask('POST', f'{address}/api/members', account)[1]['id']}."


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--rounds", type=int, default=100)
    options.add_argument("--ports", type=int, nargs=2, default=[8001, 8002])
    options.add_argument("--at", nargs=2, metavar="ADDRESS", help="use two copies that run already, such as two containers")
    given = options.parse_args()
    if given.at:
        rounds = race(*given.at, prepare_running(given.at, given.rounds))
        winners = Counter(sum(status == 200 and answer["state"] == "Confirmed" for status, answer, _ in answers)
                          for answers in rounds)
        print(f"{len(rounds)} rounds. Confirmed: nobody {winners[0]}, one {winners[1]}, both {winners[2]}")
        return
    folder = Path("twice")
    folder.mkdir(exist_ok=True)
    for old in folder.glob("*.*"):
        old.unlink()
    drills = [f"EQ-{1001 + n}" for n in range(given.rounds)]
    prepare(folder / "start.db", given.rounds + 1)              # one more drill, for the other faults

    print(f"{'':<42}{'rounds':>7}{'confirmed: nobody':>19}{'one':>5}{'both':>6}{'promised twice in the files':>29}")
    for what, names, together in [("one program", "a", True),
                                  ("two programs on one file", "aa", True),
                                  ("a file each, Cal asks after Ben's answer", "ab", False),
                                  ("a file each, at the same moment", "ab", True)]:
        for old in folder.glob("[ab].*"):
            old.unlink()
        files = [folder / f"{name}.db" for name in names]
        for file in files:
            shutil.copy(folder / "start.db", file)
        with programs(files, given.ports) as addresses:
            rounds = race(addresses[0], addresses[-1], drills, together)
            faults = list(other_faults(*addresses, f"EQ-{1001 + given.rounds}")) if names == "ab" else []
        winners = Counter(sum(status == 200 and answer["state"] == "Confirmed" for status, answer, _ in answers)
                          for answers in rounds)
        print(f"{what:<42}{len(rounds):>7}{winners[0]:>19}{winners[1]:>5}{winners[2]:>6}{len(promised_twice(files)):>29}")

    print(f"\nThe last round, {drills[-1]}:")
    for name, copy, (_, answer, id) in zip(("Ben", "Cal"), "ab", rounds[-1]):
        print(f"  {name} at {copy.upper()}: {answer['id']} is {answer['state']}, {answer['start'][11:16]} to"
              f" {answer['end'][11:16]}, code {answer['pickup_code']}.  python explain.py twice/{copy}.log {id}")
    print("\nOther faults:", *faults, sep="\n  ")


if __name__ == "__main__":
    main()
