"""QR-03 and QR-04: are 95% of searches under 300 ms and 95% of confirmations under 500 ms?
Lets many people search and book at a running product with a large catalog, see move.py. The database changes.

python check.py [--at http://127.0.0.1:8000] [--people 100] [--seconds 60] [--pause 2] [--popular 10]"""
import argparse
import http.client
import json
import random
import threading
import time
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import storage
from clock import SystemClock
from explain import faster_than
from main import open_shards
from sessions import SESSION_LENGTH, hash_token

SEARCHES = {"all items": 20, "a later page": 15, "a popular word": 20, "available now": 10, "a time": 20,
            "a rare word": 10, "a time when nothing is free": 5}
CONFIRMATIONS = ["borrow now", "approve"]
AROUND = ["the count", "places", "is it free?", "incoming requests"]     # only with --screens


class Browser:
    """One person: a connection that stays open, and a cookie."""

    def __init__(self, address: str, session: str):
        self.web = http.client.HTTPConnection(urlsplit(address).netloc, timeout=60)
        self.cookie = f"session={session}"

    def send(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | list]:
        self.web.request(method, path, body and json.dumps(body), {
            "Cookie": self.cookie, "Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4())})
        answer = self.web.getresponse()
        text = answer.read()
        return answer.status, json.loads(text) if answer.status < 500 else {}


def path_of(search: str, items: int) -> str:
    day = date.today() + timedelta(days=random.randint(2, 40) if search == "a time" else random.randint(200, 300))
    return "/api/items" + {
        "all items": "",
        "a later page": f"?after=far,{1000 + random.randrange(items)}",
        "a popular word": f"?name={random.choice(['tent', 'drill', 'camera'])}",
        "available now": "?available_now=true",
        "a rare word": f"?name={random.choice('tdcloks')}%20{random.randrange(10**9)}",
    }.get(search, f"?start={day}T{random.randint(8, 12):02}:00&end={day}T{random.randint(13, 20)}:00")


def use(address: str, people: int, seconds: float, pause: float, owners: dict[str, str],
        screens: bool = False) -> tuple[dict, Counter]:
    """Everyone does one thing, reads for a while, and does the next: of 11 times, 6 a search, 2 an item page, 1 My borrowing and 2 a booking.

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

        def book(what: str, start: str, body: dict) -> tuple[Browser, dict]:
            who = Browser(address, f"M-{random.randint(2000, 9999)}") if screens else me
            look(who, "item page", f"/api/items/{code}")
            look(who, "places", "/api/places")                  # Reserve says how many are free
            look(who, "is it free?", f"/api/items/{code}/free?start={start}&end={body['end']}")
            booked = ask(who, what, "POST", at, body)
            if booked:
                look(who, "My borrowing", "/api/borrowing")
                look(who, "places", "/api/places")
            return who, booked

        def room() -> None:
            """A member can have only three. So somebody who has them gives the first one back before the next."""
            if len(mine) >= 3:
                at, id = mine.pop(0)
                ask(me, "(cancel)", "POST", f"{at}/{id}/cancel")

        me, count_at = Browser(address, member), time.monotonic() + random.random() * 10
        mine = [(f"/api/items/{item['code']}/reservations", r["id"]) for item in me.send("GET", "/api/borrowing")[1]
                for r in item["reservations"] if r["state"] == "Confirmed"]
        time.sleep(random.random() * pause)
        while time.monotonic() < over:
            if time.monotonic() > count_at:
                look(me, "the count", "/api/notifications")
                count_at += 10
            code = f"EQ-{1001 + int(len(owners) * random.random() ** 2)}"
            at = f"/api/items/{code}/reservations"
            match random.choices(["search", "item page", "My borrowing", *CONFIRMATIONS], [60, 20, 10, 10, 10])[0]:
                case "search":
                    [search] = random.choices(list(SEARCHES), SEARCHES.values())
                    ask(me, search, "GET", path_of(search, len(owners)))
                case "item page":
                    ask(me, "item page", "GET", f"/api/items/{code}")
                case "My borrowing":
                    ask(me, "My borrowing", "GET", "/api/borrowing")
                case "borrow now":
                    now, minute = datetime.now(), "%Y-%m-%dT%H:%M"
                    room()
                    who, got = book("borrow now", f"{now + timedelta(minutes=1):{minute}}", {"kind": "Borrow now", "end": f"{now + timedelta(hours=3):{minute}}"})
                    if got and who is me:
                        mine.append((at, got["id"]))
                case "approve":
                    day, hour = date.today() + timedelta(days=random.randint(2, 28)), random.randint(8, 18)
                    start, end = f"{day}T{hour:02}:00", f"{day}T{hour + 1:02}:00"
                    who, asked = book("(request for later)", start, {"kind": "Book for later", "start": start, "end": end})
                    room()
                    if asked:
                        owner = Browser(address, owners[code])               # the owner sits at another machine
                        look(owner, "incoming requests", "/api/requests")
                        if ask(owner, "approve", "POST", f"{at}/{asked['id']}/approve").get("state") == "Confirmed" and who is me:
                            mine.append((at, asked["id"]))
            time.sleep(random.uniform(0.5, 1.5) * pause)

    threads = [threading.Thread(target=person, args=[f"M-{1000 + n}"]) for n in range(people)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return took, answers


def look(address: str, people: int, seconds: float, pause: float, change_every: float) -> tuple[dict, Counter]:
    """What a cache is good at: everybody looks at the same six things, and now and then an item changes."""
    took, answers, over = defaultdict(list), Counter(), time.monotonic() + seconds
    day = date.today() + timedelta(days=200)
    paths = ["/api/items", "/api/items?name=tent", "/api/items?name=drill", "/api/items?available_now=true",
             "/api/items/EQ-1001", f"/api/items?start={day}T10:00&end={day}T15:00"]

    def ask(who: Browser, what: str, *request) -> None:
        start = time.perf_counter()
        status, _ = who.send(*request)
        took[what].append((time.perf_counter() - start) * 1000)
        answers[what, status] += 1

    def visitor(member: str) -> None:
        me = Browser(address, member)
        time.sleep(random.random() * pause)
        while time.monotonic() < over:
            path = random.choice(paths)
            ask(me, path.replace(str(day), ""), "GET", path)
            time.sleep(random.uniform(0.5, 1.5) * pause)

    def borrower() -> None:
        me = Browser(address, "M-999")
        while time.monotonic() < over:
            ask(me, "(a change)", "POST", f"/api/items/EQ-{random.randint(2000, 50_000)}/reservations", {
                "kind": "Book for later", "start": f"{day - timedelta(days=190)}T09:00", "end": f"{day - timedelta(days=190)}T10:00"})
            time.sleep(change_every)

    threads = [threading.Thread(target=visitor, args=[f"M-{1000 + n}"]) for n in range(people)] + [threading.Thread(target=borrower)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return took, answers


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--at", default="http://127.0.0.1:8000", help="the door")
    options.add_argument("--people", type=int, default=100)
    options.add_argument("--seconds", type=float, default=60)
    options.add_argument("--pause", type=float, default=2, help="seconds a person reads before the next click; 0 for none")
    options.add_argument("--screens", action="store_true", help="also ask for everything that our pages ask for around it")
    options.add_argument("--popular", type=float, metavar="SECONDS", help="everybody looks at the same few things, and an item changes this often")
    given = options.parse_args()
    random.seed(8)
    shards = open_shards()
    owners = {row["display_code"]: row["owner_id"] for row in shards.ask_each("SELECT display_code, owner_id FROM items")}
    with shards.people.writing() as db:                 # everybody is signed in; the member's ID is the cookie
        db.execute("DELETE FROM sessions")
        for row in db.execute("SELECT id FROM members").fetchall():
            storage.insert(db, "sessions", {"token_hash": hash_token(row["id"]), "member_id": row["id"],
                                            "ends_at": SystemClock().now() + SESSION_LENGTH})
    shards.close()
    took, answers = look(given.at, given.people, given.seconds, given.pause, given.popular) if given.popular else \
        use(given.at, given.people, given.seconds, given.pause, owners, given.screens)
    count = sum(answers.values())
    print(f"{given.people} people{', whole screens' * given.screens}, {given.pause:g} s between two clicks, {given.seconds:g} s:"
          f" {count:,} requests, {count / given.seconds:.0f} a second. Answers with 5xx: "
          f"{sum(n for (_, status), n in answers.items() if status >= 500)}")
    if hasty := sum(n for (_, status), n in answers.items() if status == 429):
        print(f"{hasty:,} were refused as too fast. Start the copies with REQUEST_LIMIT=1000000 to measure.")
    print(f"{'milliseconds':<30}{'count':>7}{'average':>9}{'median':>8}{'95%':>8}{'worst':>8}")

    def show(what: str, times: list[float]) -> None:
        times = times or [0]                # nobody had to
        print(f"{what:<30}{len(times):>7,}{sum(times) / len(times):>9.1f}{faster_than(times, 0.5):>8.1f}"
              f"{faster_than(times, 0.95):>8.1f}{max(times):>8.1f}")
    if given.popular:
        for what in took:
            show(f"  {what}", took[what])
        return
    for what in [*SEARCHES, "item page", "My borrowing", "(request for later)", "(cancel)", *CONFIRMATIONS, *AROUND[:len(AROUND) * given.screens]]:
        show(f"  {what}", took[what])
    for name, kinds, target in [("QR-03, every search", SEARCHES, 300), ("QR-04, every confirmation", CONFIRMATIONS, 500)]:
        times = [ms for what in kinds for ms in took[what]]
        show(name, times)
        print(f"  target {target} ms: {'met' if faster_than(times, 0.95) < target else 'MISSED'}"
              f", {sum(ms < target for ms in times) / len(times):.1%} were faster"
              + (f", {sum(answers[what, 200] for what in kinds)} confirmed" if target == 500 else
                 f", {sum(n for (what, status), n in answers.items() if what in kinds and status == 503) / len(times):.1%} were told to try again"))


if __name__ == "__main__":
    main()
