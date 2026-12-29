"""How fast is browsing? Starts main.py on a file, new or filled by fill.py, and lets people click around in it."""
import argparse
import http.client
import json
import random
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import quantiles
from zoneinfo import ZoneInfo

import storage
from clock import SystemClock, TestClock
from database import Database
from desk import LendingDesk
from models import Category, Item, Member
from sessions import Sessions

PORT = 8001
THINGS = ["Tent", "Drill", "Camera", "Ladder", "Oscilloscope", "Kayak", "Sewing machine", "Lawn mower"]


def fill(file: Path, people: int, items: int, loans: int) -> None:
    """Members, items and past loans, all made by the desk itself. The first two members own everything."""
    database, now, areas = Database(file), SystemClock().now(), ["Ann Arbor, MI", "Ypsilanti, MI"]
    with database.writing() as db:
        for n in range(people):
            storage.insert(db, "members", storage.to_row(
                Member(f"M-{101 + n}", f"Person {n}", f"p{n}@example.com", areas[n % 2], "no:password")))
        for n in range(items):
            owner, borrower = f"M-{101 + n % len(areas)}", f"M-{101 + (n + 1) % len(areas)}"
            clock = TestClock(now - timedelta(days=loans + 1))
            desk = LendingDesk(Item(
                display_code=f"EQ-{1001 + n}", owner_id=owner, name=f"{THINGS[n % len(THINGS)]} {n}",
                category=list(Category)[n % len(Category)], description="Works well, and has a case",
                accessories=["case", "charger"], condition_notes="Good", general_area=areas[n % 2],
                pickup_address=f"{n} Example Street", time_zone=ZoneInfo("America/Detroit")), clock, lambda: "4821")
            desk.add_window(owner, clock.now(), now + timedelta(days=90))
            for _ in range(loans):
                r = desk.borrow_now(borrower, clock.now() + timedelta(hours=3))
                desk.hand_over(owner, r.id, r.pickup_code, "Good")
                clock.advance(timedelta(hours=2))
                desk.acknowledge_return(owner)
                desk.inspect(owner, passed=True, notes="Good")
                clock.advance(timedelta(hours=22))
            desk.told = len(desk.activity)              # nobody needs a notice about these
            storage.save(db, 1001 + n, {}, storage.rows_of(desk))


def sign_in(file: Path, people: int) -> list[str]:
    sessions = Sessions(Database(file), SystemClock())
    return [sessions.start(f"M-{101 + n}") for n in range(people)]


class Browser:
    """One person: a connection that stays open, and a cookie."""

    def __init__(self, session: str):
        self.web = http.client.HTTPConnection("127.0.0.1", PORT, timeout=120)
        self.cookie = f"session={session}"

    def ask(self, method: str, path: str, body: dict | None = None) -> float:
        """Send one request, read the whole answer, and return the milliseconds it took."""
        start = time.perf_counter()
        status, _ = self.send(method, path, body)
        if status != 200:
            raise RuntimeError(f"{path}: {status}")
        return (time.perf_counter() - start) * 1000

    def send(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | list]:
        self.web.request(method, path, body and json.dumps(body), {
            "Cookie": self.cookie, "Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4())})
        answer = self.web.getresponse()
        return answer.status, json.loads(answer.read())


def click(items: int) -> tuple[str, str]:
    """What people open: often the same few pages, now and then something nobody else asks for."""
    match random.choices(["all items", "a later page", "a popular search", "a search by time", "a rare search",
                          "an item page", "my activity"], [20, 10, 15, 10, 5, 35, 5]):
        case ["all items" as what]:
            return what, "/api/items"
        case ["a later page" as what]:                  # Challenge 6 does not know after, and sends all items
            return what, f"/api/items?after=far,{1000 + random.randrange(items)}"
        case ["a search by time" as what]:
            day = date.today() + timedelta(days=random.randint(2, 40))
            return what, f"/api/items?start={day}T{random.randint(8, 12):02}:00&end={day}T{random.randint(13, 20)}:00"
        case ["my activity" as what]:
            return what, "/api/activity"
        case ["a popular search" as what]:
            return what, f"/api/items?name={random.choice(['tent', 'drill', 'camera'])}"
        case ["a rare search" as what]:
            return what, f"/api/items?name={random.choice('tdcloks')}%20{random.randrange(10**9)}"
        case [what]:
            return what, f"/api/items/EQ-{1001 + int(items * random.random() ** 4)}"       # some are popular


def browse(sessions: list[str], items: int, seconds: float, pause: float, change_every: float) -> tuple[dict, int]:
    """Everyone clicks, reads for a while and clicks again. Meanwhile one owner changes an item now and then.
    Returns the times by kind of page, and how many people were still waiting for an answer at the end."""
    took, waiting, over = defaultdict(list), set(), time.monotonic() + seconds

    def person(session: str) -> None:
        browser = Browser(session)
        time.sleep(random.random() * pause)
        while time.monotonic() < over:
            what, path = click(items)
            waiting.add(session)
            took[what].append(browser.ask("GET", path))
            waiting.discard(session)
            time.sleep(random.uniform(0.5, 1.5) * pause)

    def owner() -> None:
        while change_every and time.monotonic() + change_every < over:
            time.sleep(change_every)
            browser = Browser(sessions[0])      # M-101, who owns EQ-1001. uvicorn closes a connection after 5 idle seconds
            took["(a change)"].append(browser.ask("PATCH", "/api/items/EQ-1001", {"condition_notes": "Good"}))

    for act in [lambda s=s: person(s) for s in sessions[2:]] + [owner]:
        threading.Thread(target=act, daemon=True).start()
    time.sleep(seconds)
    return {what: list(times) for what, times in took.items() if times}, len(waiting)


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--file", type=Path, help="made by fill.py. Without it, a new small file")
    options.add_argument("--people", type=int, default=20)
    options.add_argument("--items", type=int, default=1000)
    options.add_argument("--loans", type=int, default=10, help="past loans of each item")
    options.add_argument("--seconds", type=float, default=30)
    options.add_argument("--pause", type=float, default=2, help="seconds a person reads before the next click")
    options.add_argument("--change-every", type=float, default=10, help="seconds between two changes; 0 for none")
    given = options.parse_args()
    random.seed(6)
    with tempfile.TemporaryDirectory() as folder:
        file = given.file or Path(folder) / "browse.db"
        if not given.file:
            fill(file, given.people + 2, given.items, given.loans)
        items = Database(file).connection.execute("SELECT count(*) FROM items").fetchone()[0]
        sessions = sign_in(file, given.people + 2)
        program = subprocess.Popen([sys.executable, "main.py", "--file", file, "--port", str(PORT)],
                                   stdout=subprocess.PIPE, text=True)
        try:
            while "is open" not in program.stdout.readline():
                pass
            time.sleep(1.5)                             # uvicorn starts, and the first sweep ends
            took, waiting = browse(sessions, items, given.seconds, given.pause, given.change_every)
        finally:
            threading.excepthook = lambda problem: None         # who is still waiting now gets no answer
            program.kill()
            program.wait()
    answers = sum(len(times) for what, times in took.items() if what != "(a change)")
    print(f"{given.people} people, {items:,} items, a change every"
          f" {given.change_every:g} s. {answers} answers in {given.seconds:g} s")
    print(f"Still waiting when we stopped: {waiting}")
    print(f"{'milliseconds':<18}{'count':>7}{'median':>9}{'95%':>9}")
    for what in sorted(took):
        cuts = quantiles(took[what] * 2, n=20, method="inclusive")
        print(f"{what:<18}{len(took[what]):>7}{cuts[9]:>9.1f}{cuts[18]:>9.1f}")


if __name__ == "__main__":
    main()
