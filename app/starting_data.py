"""Fills the empty databases of the demonstration: people, equipment and three months of borrowing, up to this moment.

Everything goes through the web interface of the real program, on a clock that we move from then to now. So every rule was kept, and
every deadline, reminder and notice came at its time. Only the letters of these months are thrown away. Nobody waits for them."""
import json
import random
import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from heapq import heappop, heappush
from http.client import HTTPConnection
from itertools import count
from zoneinfo import ZoneInfo

import uvicorn

import jobs
from builder import Builder
from cache import Recent
from clock import SystemClock
from events import Event
from history import History
from main import DEMO_PASSWORD, build, open_shards, open_views, random_code
from notifications import Notifications
from notifier import Notifier
from shared import Shared
from starting_items import ITEMS, PEOPLE
from storage import item_number
from workflow import Workflow

HERE = ZoneInfo("America/Detroit")
DAY, HOUR, MINUTE = timedelta(days=1), timedelta(hours=1), timedelta(minutes=1)
PAST, FUTURE = 13, 12       # weeks
NOBODY = "redis://127.0.0.1:1"          # no cache: it would remember moments that we jump over
GOOD = ["As described.", "Clean and complete.", "Works. Tested together.", "Same as before.", "Fine, a little dusty."]


class World:
    """The program, a clock that we move, and what the workers and the readers do in between."""

    def __init__(self, start: datetime):
        self.time, self.seen, self.refused = start, {}, Counter()
        self.shards = open_shards()
        views = open_views(self)
        self.app = build(self.shards, views, self, random_code, "nobody", cache_url=NOBODY, most_requests=1_000_000)
        catalog, members = self.app.state.catalog, self.app.state.members
        self.workflow, self.notifier = Workflow(catalog), Notifier(members, self.shards, self)
        self.builder = Builder(self.shards, views, History(views.database), Recent(Shared(NOBODY), self))
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=0, log_level="warning",
                                                    timeout_keep_alive=3600))      # a person may be silent for longer than the usual 5 seconds
        threading.Thread(target=self.server.run, daemon=True).start()
        while not self.server.started:
            time.sleep(0.01)
        self.port = self.server.servers[0].sockets[0].getsockname()[1]

    def now(self) -> datetime:
        return self.time

    def go_to(self, moment: datetime) -> None:
        """Whatever is due on the way is done at its moment, as the workers do it."""
        while due := min((row["due"] for row in self.shards.ask_each("SELECT min(due) AS due FROM jobs WHERE kind = 'look'")
                          if row["due"] and row["due"] <= moment), default=None):
            self.time = max(self.time, due)
            for shard in self.shards.shards:
                while job := jobs.take(shard, self.time, kinds=("look",)):
                    self.workflow.advance(job["item_id"])
                    self.pass_on(job["item_id"])
        self.time = max(self.time, moment)

    def pass_on(self, item_id: int) -> None:
        """What happened to this item is told to people, and moves the processes on. The events stay, so that Kafka gets them later."""
        while rows := self.shards.ask_each("SELECT id, event::text AS event FROM activity WHERE item_id = %s AND id > %s ORDER BY id",
                                           [item_id, self.seen.get(item_id, 0)]):
            self.seen[item_id] = rows[-1]["id"]
            events = [Event.from_json(row["event"]) for row in rows]
            self.notifier.tell(events)
            self.workflow.take(events)

    def finish(self) -> None:
        for (item_id,) in [tuple(row.values()) for row in self.shards.ask_each("SELECT id FROM items")]:
            self.builder.take([Event.from_json(row["event"]) for row in self.shards.ask_each(
                "SELECT event::text AS event FROM activity WHERE item_id = %s ORDER BY id", [item_id])])
        self.builder.views.now_complete()
        for shard in self.shards.shards:
            with shard.writing() as db:
                db.execute("DELETE FROM jobs WHERE kind = 'email'")
        with self.shards.people.writing() as db:
            db.execute("DELETE FROM sessions")
            db.execute("INSERT INTO demo_clock VALUES (1, '0')")        # last: it says that everything above is there
        self.server.should_exit = True


class Person:
    def __init__(self, world: World, short: str):
        self.world, self.cookie, self.line = world, "", HTTPConnection("127.0.0.1", world.port)
        self.name, self.area, self.address, about = PEOPLE[short]
        self.account = {"email": f"{short}@example.com", "password": DEMO_PASSWORD}
        self.id = self.must("POST", "/api/members", self.account | {"name": self.name, "general_area": self.area})["id"]
        if about:
            self.must("PATCH", "/api/me", {"name": self.name, "general_area": self.area, "profile": about})

    def ask(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        self.line.request(method, path, body and json.dumps(body), {
            "Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4()), "Cookie": self.cookie})
        answer = self.line.getresponse()
        text, self.cookie = answer.read(), answer.headers.get("Set-Cookie", self.cookie).split(";")[0]
        if answer.status == 401 and path != "/api/session":             # not signed in yet, or two weeks ago
            self.must("POST", "/api/session", self.account)
            return self.ask(method, path, body)
        if answer.status >= 500:
            raise SystemExit(f"{method} {path} broke: {answer.status}")
        return answer.status, json.loads(text) if text else {}

    def must(self, method: str, path: str, body: dict | None = None) -> dict:
        status, answer = self.ask(method, path, body)
        if status >= 400:
            raise SystemExit(f"{method} {path} was refused: {answer}")
        return answer


class Item:
    """One piece of equipment, with a method for each thing that people do with it. False if the program refused."""

    def __init__(self, world: World, owner: Person, short: str, when: str, details: dict):
        self.world, self.owner, self.short, self.when = world, owner, short, when
        self.code = owner.must("POST", "/api/items", details)["code"]
        self.number = item_number(self.code)

    def do(self, who: Person, path: str, body: dict | None = None) -> dict | bool:
        status, answer = who.ask("POST", f"/api/items/{self.code}/{path}", body)
        self.world.pass_on(self.number)
        if status >= 400:
            self.world.refused[answer["refused"].split(".")[0][:60]] += 1
            return False
        return answer

    def open(self, start: datetime, end: datetime, weeks: int = 1) -> None:
        self.do(self.owner, "windows", {"start": local(start), "end": local(end), "weeks": weeks})

    def ask_for(self, who: Person, start: datetime, end: datetime) -> str | bool:
        asked = self.do(who, "reservations", {"kind": "Book for later", "start": local(start), "end": local(end)})
        return asked and asked["id"]

    def step(self, who: Person, r: str, step: str) -> dict | bool:
        return self.do(who, f"reservations/{r}/{step}")

    def state(self, who: Person) -> dict:
        return who.must("GET", f"/api/items/{self.code}")

    def hand_over(self, who: Person, r: str, notes: str) -> dict | bool:
        code = next((one["pickup_code"] for one in self.state(who)["reservations"] if one["id"] == r and one.get("pickup_code")), None)
        return bool(code) and self.do(self.owner, f"reservations/{r}/handover", {"code": code, "condition": notes})

    def answer(self, who: Person, account: str) -> dict | bool:
        """To the newest report that is still open."""
        return self.do(who, f"issues/{self.state(who)['issues'][-1]['id']}/account", {"account": account})

    def looked(self, passed: bool, notes: str) -> dict | bool:
        return self.do(self.owner, "inspection", {"passed": passed, "condition": notes})


def local(moment: datetime) -> str:
    return moment.astimezone(HERE).strftime("%Y-%m-%dT%H:%M")


def day(date: datetime, hour: float = 0) -> datetime:
    """That day, at this hour on the clock in Ann Arbor."""
    return datetime.combine(date.astimezone(HERE).date(), datetime.min.time(), HERE).replace(hour=int(hour), minute=int(hour % 1 * 60)).astimezone(UTC)


class Plan:
    """What will happen, by time. Something that happens can plan more."""

    def __init__(self, world: World):
        self.world, self.things, self.number = world, [], count()

    def at(self, moment: datetime, act: Callable[[], object]) -> None:
        heappush(self.things, (moment, next(self.number), act))

    def run(self, until: datetime) -> None:
        while self.things and self.things[0][0] <= until:
            moment, _, act = heappop(self.things)
            self.world.go_to(moment)
            act()
        self.world.go_to(until)


def confirm(plan: Plan, item: Item, who: Person, asked: datetime, start: datetime, end: datetime, then: Callable[[str], object] = lambda r: None) -> None:
    def ask() -> None:
        r = item.ask_for(who, start, end)
        plan.at(asked + 40 * MINUTE, lambda: item.step(item.owner, r, "approve"))
        then(r)
    plan.at(asked, ask)


def lend(plan: Plan, item: Item, who: Person, asked: datetime, start: datetime, end: datetime) -> None:
    """From the request to the handover."""
    confirm(plan, item, who, asked, start, end,
            lambda r: plan.at(start + 6 * MINUTE, lambda: item.hand_over(who, r, "Complete. Checked together.")))


class Past:
    """Three months of ordinary borrowing, by dice that always fall the same way."""

    def __init__(self, plan: Plan, people: dict[str, Person], items: dict[str, Item], over: datetime):
        self.plan, self.people, self.items, self.over, self.dice = plan, people, items, over, random.Random(2027)

    def fill(self, item: Item, begin: datetime) -> None:
        dice = self.dice
        start = day(begin + dice.randint(3, 9) * DAY)
        while True:
            pickup, back = self.period(item, start)
            if back > self.over:
                return
            who = dice.choice([p for p in self.people.values() if p is not item.owner])
            asked = max(begin + 10 * HOUR, pickup - dice.uniform(0.6, 4) * DAY)
            self.plan.at(asked, lambda who=who, pickup=pickup, back=back: self.ask(item, who, pickup, back))
            start = day(back + dice.randint(3, 12) * DAY)

    def period(self, item: Item, date: datetime) -> tuple[datetime, datetime]:
        dice, weekday = self.dice, date.astimezone(HERE).weekday()
        if item.when == "always":
            return day(date, dice.choice([9, 10, 11, 14, 16, 17.5])), day(date + dice.choice([1, 1, 2, 2, 3, 5]) * DAY, dice.choice([12, 15, 17, 18, 19]))
        if item.when == "days":
            hour = dice.choice([9, 9.5, 10, 11, 13])
            return day(date, hour), day(date, hour + dice.choice([2, 3, 4, 5]))
        if item.when == "evenings":
            date += max(0, 7 - weekday) % 7 * DAY if weekday > 4 else timedelta()
            return day(date, 17.5), day(date, 20.5)
        date += (4 - weekday) % 7 * DAY                                 # weekend
        return day(date, 18), day(date + 2 * DAY, dice.choice([14, 17, 19]))

    def ask(self, item: Item, who: Person, pickup: datetime, back: datetime) -> None:
        dice, plan, now = self.dice, self.plan, self.plan.world.time
        if not (r := item.ask_for(who, pickup, back)):
            return
        soon = lambda least, most: min(now + dice.uniform(least, most) * HOUR, pickup - 10 * MINUTE)
        fate = dice.random()
        if fate < 0.06:
            plan.at(soon(1, 9), lambda: item.step(item.owner, r, "decline"))
        elif fate < 0.11:
            plan.at(soon(1, 9), lambda: item.step(who, r, "withdraw"))
        elif fate >= 0.15:                                              # in between: the owner never answers
            plan.at(soon(0.3, 10), lambda: self.approve(item, who, r, pickup, back))

    def approve(self, item: Item, who: Person, r: str, pickup: datetime, back: datetime) -> None:
        if not item.step(item.owner, r, "approve"):
            return
        fate = self.dice.random()
        if fate < 0.05:
            self.plan.at(pickup - 15 * MINUTE, lambda: item.step(self.dice.choice([who, item.owner]), r, "cancel"))
        elif fate >= 0.08:                                              # in between: nobody comes for it
            self.plan.at(pickup + self.dice.randint(1, 20) * MINUTE, lambda: self.hand_over(item, who, r, back))

    def hand_over(self, item: Item, who: Person, r: str, back: datetime) -> None:
        if not item.hand_over(who, r, self.dice.choice(GOOD)):
            return
        late = self.dice.random() < 0.09
        returned = back + (self.dice.uniform(0.5, 9) if late else -self.dice.uniform(0.1, 1.5)) * HOUR
        self.plan.at(returned, lambda: self.bring_back(item, who))

    def bring_back(self, item: Item, who: Person) -> None:
        now, dice = self.plan.world.time, self.dice
        if dice.random() < 0.7:
            item.do(who, "steps/claim")
        self.plan.at(now + dice.uniform(0.05, 1.2) * HOUR, lambda: self.take_back(item, who))

    def take_back(self, item: Item, who: Person) -> None:
        now, dice = self.plan.world.time, self.dice
        if not item.do(item.owner, "steps/acknowledge"):
            return
        if dice.random() > 0.05:
            self.plan.at(now + 12 * MINUTE, lambda: item.looked(True, dice.choice(GOOD)))
            return
        item.do(item.owner, "reports/damage", {"account": "It came back with a part that is bent."})
        self.plan.at(now + 8 * MINUTE, lambda: item.answer(who, "I am sorry. It fell from my table on the last day."))
        self.plan.at(now + 20 * MINUTE, lambda: item.looked(False, "Needs a repair before the next loan."))
        self.plan.at(now + 30 * HOUR, lambda: item.do(item.owner, "steps/repaired"))
        self.plan.at(now + 31 * HOUR, lambda: item.looked(True, "Repaired and tested."))


STAGED = {"drill", "washer", "tent", "tiller", "telescope", "scope", "saw", "kayak", "sewing", "action", "croquet", "cooler", "stove", "projector", "ladder", "dehydrator",
          "snowshoes", "roofbox", "macro"}


def stage(plan: Plan, people: dict[str, Person], items: dict[str, Item], now: datetime) -> None:
    """The last days, so that every situation can be seen when the demonstration opens."""
    p, i, at = people, items, plan.at
    today = now
    # On loan to Leo until tomorrow
    lend(plan, i["drill"], p["leo"], now - 2 * DAY, day(today - DAY, 10), day(today + DAY, 18))
    # A request that waits for Nora, and one of Leo's that waits for Marcus
    at(now - 3 * HOUR, lambda: i["washer"].ask_for(p["grace"], day(today + 3 * DAY, 10), day(today + 4 * DAY, 17)))
    at(now - 5 * HOUR, lambda: i["saw"].ask_for(p["leo"], day(today + 4 * DAY, 9), day(today + 5 * DAY, 18)))
    # It came back an hour ago, and Nora has not inspected it yet
    lend(plan, i["tent"], p["daniel"], now - 4 * DAY, day(today - 3 * DAY, 16), day(today + DAY, 12))
    at(now - 80 * MINUTE, lambda: i["tent"].do(p["daniel"], "steps/claim"))
    at(now - 65 * MINUTE, lambda: i["tent"].do(p["nora"], "steps/acknowledge"))
    # It failed its inspection, and is in maintenance
    lend(plan, i["tiller"], p["ruth"], now - 6 * DAY, day(today - 5 * DAY, 9), day(today - 3 * DAY, 18))
    at(day(today - 3 * DAY, 17), lambda: i["tiller"].do(p["ruth"], "steps/claim"))
    at(day(today - 3 * DAY, 18.5), lambda: i["tiller"].do(p["nora"], "steps/acknowledge"))
    at(day(today - 3 * DAY, 19), lambda: i["tiller"].do(p["nora"], "reports/damage", {"account": "One tine is bent, and it shakes when it runs."}))
    at(day(today - 3 * DAY, 20), lambda: i["tiller"].answer(p["ruth"], "I hit a stone near the fence. I will get the part."))
    at(day(today - 2 * DAY, 9), lambda: i["tiller"].looked(False, "Bent tine. A new one is ordered."))
    # Confirmed for the coming days
    confirm(plan, i["telescope"], p["priya"], now - 30 * HOUR, day(today + 2 * DAY, 17), day(today + 4 * DAY, 12))
    confirm(plan, i["cooler"], p["helen"], now - 20 * HOUR, day(today + DAY, 15), day(today + 3 * DAY, 18))
    confirm(plan, i["stove"], p["tomas"], now - 9 * HOUR, day(today + 5 * DAY, 10), day(today + 7 * DAY, 18))
    confirm(plan, i["projector"], p["mei"], now - 15 * HOUR, day(today + DAY, 16), day(today + 2 * DAY, 12))
    # Ordinary loans, and one more request
    lend(plan, i["ladder"], p["ruth"], now - 3 * DAY, day(today - 2 * DAY, 14), day(today + 2 * DAY, 17))
    lend(plan, i["dehydrator"], p["mei"], now - 5 * DAY - 2 * HOUR, day(today - 4 * DAY, 10), day(today + DAY, 19))
    lend(plan, i["snowshoes"], p["owen"], now - 3 * DAY - HOUR, day(today - 2 * DAY, 9), day(today + 3 * DAY, 18))
    lend(plan, i["roofbox"], p["priya"], now - 2 * DAY - 3 * HOUR, day(today - DAY, 9), day(today + 6 * DAY, 18))
    at(now - 7 * HOUR, lambda: i["macro"].ask_for(p["daniel"], day(today + 2 * DAY, 10), day(today + 3 * DAY, 18)))
    # Overdue since yesterday, and somebody waits for it
    lend(plan, i["scope"], p["owen"], now - 5 * DAY, day(today - 4 * DAY, 10), day(today - DAY, 17))
    confirm(plan, i["scope"], p["samira"], now - 4 * DAY + 3 * HOUR, day(today + DAY, 17), day(today + 2 * DAY, 18))
    # The borrower says that it is back. The owner has not answered
    lend(plan, i["kayak"], p["tomas"], now - 4 * DAY - HOUR, day(today - 3 * DAY, 9), day(today, 0))
    at(now - 26 * HOUR, lambda: i["kayak"].do(p["tomas"], "steps/claim"))
    # The owner disagrees. An operator has to settle it
    lend(plan, i["sewing"], p["samira"], now - 5 * DAY - HOUR, day(today - 4 * DAY, 16), day(today - DAY, 0))
    at(now - 30 * HOUR, lambda: i["sewing"].do(p["samira"], "steps/claim"))
    at(now - 28 * HOUR, lambda: i["sewing"].do(p["mei"], "reports/dispute", {"account": "It is not on my porch and not with the neighbors."}))
    at(now - 27 * HOUR, lambda: i["sewing"].answer(p["samira"], "I left it on the porch at noon, in its cover, and rang the bell."))
    # Reported missing by the borrower
    lend(plan, i["action"], p["grace"], now - 4 * DAY - 2 * HOUR, day(today - 3 * DAY, 11), day(today + DAY, 17))
    at(now - 22 * HOUR, lambda: i["action"].do(p["grace"], "reports/missing", {"account": "It was on my handlebar when I left the trail, and not when I got home. I will look again."}))
    # Not offered for a while
    at(now - 8 * DAY, lambda: i["croquet"].do(p["ruth"], "steps/pause"))
    for short in ("saw", "kayak", "sewing", "projector", "printer"):            # these owners want to be asked first
        at(now - 9 * DAY, lambda short=short: i[short].do(i[short].owner, "steps/borrow-now-off"))


def lose_one(plan: Plan, people: dict[str, Person], owner: Person, begin: datetime) -> None:
    """An item that was lost weeks ago. So a Retired one with its history is there too."""
    world = plan.world
    item = Item(world, owner, "speaker", "always", {
        "name": "Portable speaker with microphone", "category": "Hobby or maker equipment", "description": "For small outdoor events. Runs six hours on a charge.",
        "accessories": ["microphone", "charger"], "condition_notes": "Good.", "general_area": owner.area, "pickup_address": owner.address,
        "time_zone": "America/Detroit"})
    item.open(day(begin + DAY, 8), day(begin + 60 * DAY, 20))
    lend(plan, item, people["leo"], begin + 20 * DAY, day(begin + 21 * DAY, 12), day(begin + 23 * DAY, 18))
    plan.at(day(begin + 23 * DAY, 16), lambda: item.do(people["leo"], "reports/missing", {"account": "It was gone from the park shelter after the party."}))
    plan.at(day(begin + 30 * DAY, 11), lambda: item.do(owner, "steps/confirm-loss"))


def list_everything(world: World, people: dict[str, Person], begin: datetime) -> dict[str, Item]:
    items = {}
    for short, owner, when, name, category, description, accessories, condition in ITEMS:
        who = people[owner]
        item = items[short] = Item(world, who, short, when, {
            "name": name, "category": category, "description": description, "accessories": accessories, "condition_notes": condition,
            "general_area": who.area, "pickup_address": who.address, "time_zone": "America/Detroit"})
        monday = day(begin + (7 - begin.astimezone(HERE).weekday()) * DAY)
        if when == "always":
            item.open(day(begin + DAY, 8), day(begin + (PAST + FUTURE) * 7 * DAY, 21))
        elif when == "weekend":
            item.open(day(monday + 4 * DAY, 17), day(monday + 6 * DAY, 20), PAST + FUTURE - 1)
        else:
            for n in range(7 if when == "days" else 5):
                item.open(day(monday + n * DAY, 9 if when == "days" else 17), day(monday + n * DAY, 18 if when == "days" else 21), PAST + FUTURE - 1)
        world.go_to(world.time + 5 * MINUTE)
    return items


def read_all(world: World, people: dict[str, Person]) -> None:
    """Everybody has read what is older than a day."""
    notices = Notifications(world.shards)
    for person in people.values():
        old = world.shards.ask_each("SELECT item_id, id FROM notifications WHERE member_id = %s AND NOT read", [person.id])
        notices.mark_read(person.id, [(f"EQ-{row['item_id']}", row["id"]) for row in old])


def check(world: World) -> None:
    """The demonstration opens with these, or not at all."""
    loans = Counter(row["state"] for row in world.shards.ask_each("SELECT state FROM loans"))
    items = Counter(row["state"] for row in world.shards.ask_each("SELECT state FROM items"))
    asked = Counter(row["state"] for row in world.shards.ask_each("SELECT state FROM reservations"))
    late = len(world.shards.ask_each("SELECT id FROM loans WHERE state = 'Active' AND due_at < %s", [world.time]))
    print(f"Items: {dict(items)}\nReservations: {dict(asked)}\nLoans: {dict(loans)}, of these {late} overdue")
    missing = [f"{name} {state}" for name, found, states in (
        ("item", items, ("In service", "Awaiting inspection", "Maintenance", "Missing", "Retired")),
        ("loan", loans, ("Active", "Return claimed", "Disputed", "Returned", "Lost")),
        ("reservation", asked, ("Pending", "Confirmed", "Declined", "Cancelled", "Expired", "Fulfilled"))) for state in states if not found[state]]
    if missing or not late:
        raise SystemExit(f"These situations are missing: {missing or 'an overdue loan'}")


def main() -> None:
    shards = open_shards()
    try:
        there, begun = shards.people.ask("SELECT EXISTS (SELECT * FROM demo_clock) AS there, EXISTS (SELECT * FROM members) AS begun")[0].values()
    finally:
        shards.close()
    if there:
        print("The data is there already.")
        return
    if begun:
        raise SystemExit("The starting data is only half there: it was stopped the last time. Use 'Return to starting data'.")
    began, now = time.monotonic(), SystemClock().now().replace(second=0, microsecond=0)
    begin = day(now - PAST * 7 * DAY, 8)
    print("Making the starting data: three months of borrowing. This takes a minute or two.", flush=True)
    world = World(begin)
    people = {}
    for short in PEOPLE:
        people[short] = Person(world, short)
        world.go_to(world.time + 7 * MINUTE)
    items, plan = list_everything(world, people, begin), Plan(world)
    lose_one(plan, people, people["owen"], begin)
    for short, item in items.items():
        past = Past(plan, people, items, now - (8 if short in STAGED else 1.5) * DAY)
        past.dice.seed(short)
        past.fill(item, begin)
    stage(plan, people, items, now)
    plan.at(now - 24 * HOUR, lambda: read_all(world, people))
    plan.run(now)
    check(world)
    world.finish()
    print(f"Ready after {time.monotonic() - began:.0f} seconds. The program refused {world.refused.total()} steps of these months: {dict(world.refused.most_common(6))}")


if __name__ == "__main__":
    main()
