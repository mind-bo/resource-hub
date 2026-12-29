"""QR-03 and QR-04: are 95% of searches under 300 ms and 95% of confirmations under 500 ms?
Starts main.py on a file made by fill.py and lets many people search and book in it. Use a copy: the file changes."""
import argparse
import random
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import storage
from browse import PORT, Browser
from clock import SystemClock
from database import Database
from explain import faster_than
from sessions import SESSION_LENGTH, hash_token

SEARCHES = {"all items": 20, "a later page": 15, "a popular word": 20, "available now": 10, "a time": 20,
            "a rare word": 10, "a time when nothing is free": 5}
CONFIRMATIONS = ["borrow now", "approve"]
AROUND = ["the count", "is it free?", "my borrowing", "incoming requests"]     # only with --screens


def path_of(search: str, items: int) -> str:
    day = date.today() + timedelta(days=random.randint(2, 40) if search == "a time" else random.randint(200, 300))
    return "/api/items" + {
        "all items": "",
        "a later page": f"?after=far,{1000 + random.randrange(items)}",
        "a popular word": f"?name={random.choice(['tent', 'drill', 'camera'])}",
        "available now": "?available_now=true",
        "a rare word": f"?name={random.choice('tdcloks')}%20{random.randrange(10**9)}",
    }.get(search, f"?start={day}T{random.randint(8, 12):02}:00&end={day}T{random.randint(13, 20)}:00")


def use(people: int, seconds: float, pause: float, owners: dict[str, str], screens: bool = False) -> tuple[dict, Counter]:
    """Everyone does one thing, reads for a while, and does the next: 3 of 5 times a search, 1 an item page, 1 a booking.

    With screens they also ask for what our pages ask for around a booking, and every 10 seconds for the count. Each
    booking is then made by somebody else, because My borrowing would grow with everything that one person collects."""
    took, answers, over = defaultdict(list), Counter(), time.monotonic() + seconds

    def person(member: str) -> None:
        used = {}                                               # when each connection answered last

        def ask(browser: Browser, what: str, *request) -> dict:
            start = time.perf_counter()
            if start - used.get(browser, start) > 4:            # the server closes a connection after 5 idle seconds,
                browser.web.close()                             # so begin a new one, as a real browser would
            status, answer = browser.send(*request)
            used[browser] = time.perf_counter()
            took[what].append((time.perf_counter() - start) * 1000)
            answers[what, status] += 1
            return answer if status == 200 else {}

        def look(browser: Browser, what: str, path: str) -> None:
            if screens:
                ask(browser, what, "GET", path)

        def book(what: str, start: str, body: dict) -> dict:
            who = Browser(f"M-{random.randint(2000, 9999)}") if screens else me
            look(who, "item page", f"/api/items/{code}")
            look(who, "is it free?", f"/api/items/{code}/free?start={start}&end={body['end']}")
            booked = ask(who, what, "POST", at, body)
            if booked:
                look(who, "my borrowing", "/api/borrowing")
            return booked

        me, count_at = Browser(member), time.monotonic() + random.random() * 10
        time.sleep(random.random() * pause)
        while time.monotonic() < over:
            if time.monotonic() > count_at:
                look(me, "the count", "/api/notifications")
                count_at += 10
            code = f"EQ-{1001 + int(len(owners) * random.random() ** 2)}"
            at = f"/api/items/{code}/reservations"
            match random.choices(["search", "item page", *CONFIRMATIONS], [60, 20, 10, 10])[0]:
                case "search":
                    [search] = random.choices(list(SEARCHES), SEARCHES.values())
                    ask(me, search, "GET", path_of(search, len(owners)))
                case "item page":
                    ask(me, "item page", "GET", f"/api/items/{code}")
                case "borrow now":
                    now, minute = datetime.now(), "%Y-%m-%dT%H:%M"
                    book("borrow now", f"{now + timedelta(minutes=1):{minute}}", {"kind": "Borrow now", "end": f"{now + timedelta(hours=3):{minute}}"})
                case "approve":
                    day, hour = date.today() + timedelta(days=random.randint(2, 28)), random.randint(8, 18)
                    start, end = f"{day}T{hour:02}:00", f"{day}T{hour + 1:02}:00"
                    asked = book("(request for later)", start, {"kind": "Book for later", "start": start, "end": end})
                    if asked:
                        owner = Browser(owners[code])               # the owner sits at another machine
                        look(owner, "incoming requests", "/api/requests")
                        ask(owner, "approve", "POST", f"{at}/{asked['id']}/approve")
            time.sleep(random.uniform(0.5, 1.5) * pause)

    threads = [threading.Thread(target=person, args=[f"M-{1000 + n}"]) for n in range(people)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return took, answers


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("file", type=Path)
    options.add_argument("--people", type=int, default=100)
    options.add_argument("--seconds", type=float, default=60)
    options.add_argument("--pause", type=float, default=2, help="seconds a person reads before the next click; 0 for none")
    options.add_argument("--screens", action="store_true", help="also ask for everything that our pages ask for around it")
    options.add_argument("--no-log", action="store_true")
    given = options.parse_args()
    random.seed(8)
    database = Database(given.file)
    owners = {code: owner for code, owner in database.connection.execute("SELECT display_code, owner_id FROM items")}
    with database.writing() as db:                  # everybody is signed in; the member's ID is the cookie
        db.execute("DELETE FROM sessions")
        for member, in db.execute("SELECT id FROM members").fetchall():
            storage.insert(db, "sessions", {"token_hash": hash_token(member), "member_id": member,
                                            "ends_at": storage.to_column(SystemClock().now() + SESSION_LENGTH)})
    database.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")      # a fresh copy may still be on its way to the disk
    program = subprocess.Popen([sys.executable, "main.py", "--file", given.file, "--port", str(PORT),
                                *["--no-log"] * given.no_log], stdout=subprocess.PIPE, text=True)
    try:
        while "is open" not in program.stdout.readline():
            pass
        time.sleep(3)                               # uvicorn starts, and the first sweep ends
        took, answers = use(given.people, given.seconds, given.pause, owners, given.screens)
    finally:
        program.terminate()
        program.wait()
    count = sum(answers.values())
    print(f"{given.people} people{', whole screens' * given.screens}, {given.pause:g} s between two clicks, {given.seconds:g} s:"
          f" {count:,} requests, {count / given.seconds:.0f} a second. Answers with 5xx: "
          f"{sum(n for (_, status), n in answers.items() if status >= 500)}")
    print(f"{'milliseconds':<30}{'count':>7}{'average':>9}{'median':>8}{'95%':>8}{'worst':>8}")

    def show(what: str, times: list[float]) -> None:
        print(f"{what:<30}{len(times):>7,}{sum(times) / len(times):>9.1f}{faster_than(times, 0.5):>8.1f}"
              f"{faster_than(times, 0.95):>8.1f}{max(times):>8.1f}")
    for what in [*SEARCHES, "item page", "(request for later)", *CONFIRMATIONS, *AROUND[:len(AROUND) * given.screens]]:
        show(f"  {what}", took[what])
    for name, kinds, target in [("QR-03, every search", SEARCHES, 300), ("QR-04, every confirmation", CONFIRMATIONS, 500)]:
        times = [ms for what in kinds for ms in took[what]]
        show(name, times)
        print(f"  target {target} ms: {'met' if faster_than(times, 0.95) < target else 'MISSED'}"
              f", {sum(ms < target for ms in times) / len(times):.1%} were faster"
              + (f", {sum(answers[what, 200] for what in kinds)} confirmed" if target == 500 else ""))


if __name__ == "__main__":
    main()
