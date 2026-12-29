"""The "done when" of Challenge 18: the process is stopped at every step, and each reservation still finishes or is cleanly undone."""
import random
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

import add_workflow
import database
import move_items
from database import Unreachable
from helpers import VIEWS, DETROIT, FRIDAY_10AM, at, in_queue, in_shards, open_database, pass_on, urls_of, views_url, worker_of
from main import DEMO_PASSWORD
from places import Places
from test_jobs import leases_end
from test_places import OPEN, agree
from test_shards import everything
from web import demo_app
from workflow import Step, Workflow, differences

DRILL, TENT = "EQ-1001", "EQ-1002"
WINDOW = {"start": "2027-01-08T09:00", "end": "2027-01-15T18:00"}
SLOT = {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}


class Shop:
    """The product without the web around it. Members act through a copy, and the clock goes from one moment that matters to the next."""

    def __init__(self, url):
        self.app = demo_app(url, shards=open_database(url))
        self.catalog, self.keys = self.app.state.catalog, 0
        self.people = {}
        for name in ("ana", "ben", "cal"):
            self.people[name] = TestClient(self.app)
            assert self.people[name].post("/api/session", json={"email": f"{name}@example.com", "password": DEMO_PASSWORD}).status_code == 200
        self.people["operator"] = TestClient(self.app, headers={"Authorization": "Bearer op"})

    def throw_away(self) -> None:
        """The databases of the tests are in memory, and there are many."""
        self.catalog.shards.close()
        VIEWS.pop(views_url(self.catalog.shards.people.url)).pool.close()
        people = self.catalog.shards.people.url
        with psycopg.connect(people.rsplit("/", 1)[0] + "/postgres", autocommit=True) as db:
            for url in [*urls_of(people), views_url(people)]:
                db.execute(f"DROP DATABASE {url.rsplit('/', 1)[1]} WITH (FORCE)")

    def ask(self, who, path, body=None, status=200):
        self.keys += 1
        answer = self.people[who].post(f"/api/items/{path}", json=body, headers={"Idempotency-Key": f"key {self.keys}"})
        assert answer.status_code == status, answer.text
        return answer.json()

    def code(self, item=DRILL):
        [row] = in_shards(self.catalog, "SELECT pickup_code FROM reservations WHERE state = 'Confirmed' AND item_id = %s", [int(item[3:])])
        return {"code": row["pickup_code"], "condition": "Good"}

    def steps(self) -> dict[str, str]:
        return {f"EQ-{row['item_id']} {row['id']}": row["step"] for row in in_shards(self.catalog, "SELECT * FROM processes")}

    def programs(self) -> None:
        """What the announcer, the readers and the workers do, until there is nothing to do."""
        worker = worker_of(self.catalog)
        while pass_on(self.catalog) or worker.work():
            pass

    def until(self, moment, programs=None) -> None:
        """Time passes, and at every moment that a look waits for, the programs get their turn."""
        while True:
            now = self.catalog.clock.now()
            due = [row["due"] for row in in_shards(self.catalog, "SELECT due FROM jobs WHERE kind = 'look' AND due > %s", [now])]
            self.catalog.clock.advance(min([*due, moment]) - now)
            (programs or self.programs)()
            if self.catalog.clock.now() >= moment:
                return


@pytest.fixture
def shop(new_url):
    return Shop(new_url())


# Each story: when, who, what. The first is that of architecture diagram 11, but here Ben is five minutes early.
STORIES = {
    "in time": [
        (at(8, 10), "ben", f"{DRILL}/reservations", SLOT), (at(8, 18), "ana", f"{DRILL}/reservations/R-1/approve", None),
        (at(9, 14, 10), "ana", f"{DRILL}/reservations/R-1/handover", "code"), (at(9, 16, 55), "ben", f"{DRILL}/steps/claim", None),
        (at(9, 17, 5), "ana", f"{DRILL}/steps/acknowledge", None), (at(9, 17, 20), "ana", f"{DRILL}/inspection", {"passed": True, "condition": "Good"})],
    "late, and nobody answers": [
        (at(8, 10), "ben", f"{DRILL}/reservations", SLOT), (at(8, 18), "ana", f"{DRILL}/reservations/R-1/approve", None),
        (at(9, 14, 10), "ana", f"{DRILL}/reservations/R-1/handover", "code"), (at(9, 19), "ben", f"{DRILL}/steps/claim", None),
        (at(12, 10), "operator", f"{DRILL}/settlement", {"came_back": True})],
    "nobody approves, nobody collects": [
        (at(8, 10), "cal", f"{DRILL}/reservations", SLOT | {"start": "2027-01-10T14:00", "end": "2027-01-10T17:00"}),
        (at(8, 10), "ben", f"{DRILL}/reservations", SLOT), (at(8, 18), "ana", f"{DRILL}/reservations/R-2/approve", None), (at(10, 10), "ben", f"{TENT}/reservations", None)],
    "lost, with others waiting": [
        (at(8, 10), "ben", f"{DRILL}/reservations", {"kind": "Borrow now", "end": "2027-01-08T12:00"}),
        (at(8, 10, 5), "ana", f"{DRILL}/reservations/R-1/handover", "code"), (at(8, 11), "cal", f"{DRILL}/reservations", SLOT),
        (at(8, 11), "ana", f"{DRILL}/reservations/R-2/approve", None), (at(8, 13), "ben", f"{DRILL}/reports/missing", {"account": "I left it on a bus"}),
        (at(9, 9), "ana", f"{DRILL}/steps/confirm-loss", None)],
    "taken back": [
        (at(8, 10), "ben", f"{DRILL}/reservations", SLOT), (at(8, 10), "cal", f"{DRILL}/reservations", SLOT),
        (at(8, 11), "ana", f"{DRILL}/reservations/R-2/approve", None), (at(8, 12), "cal", f"{DRILL}/reservations/R-2/cancel", None),
        (at(8, 12), "ben", f"{DRILL}/reservations", SLOT), (at(8, 13), "ben", f"{DRILL}/reservations/R-3/withdraw", None)],
}


def tell(shop, story, programs=None, end=at(14, 10)) -> None:
    for moment, who, path, body in STORIES[story]:
        shop.until(moment, programs)
        if path.startswith(TENT):               # the tent is Ben's own, so this one is only a moment
            continue
        shop.ask(who, path, shop.code() if body == "code" else body)
        (programs or shop.programs)()
    shop.until(end, programs)


def begin(new_url) -> Shop:
    shop = Shop(new_url())
    shop.ask("ana", f"{DRILL}/windows", WINDOW)
    shop.programs()
    return shop


def outcome(catalog) -> dict:
    """All that may not differ: records, history, reminders, notices, processes and places. Only the words of keys and the letters are left out."""
    rows = {table: found for table, found in everything(catalog.shards).items() if table not in ("jobs", "first_results", "activity", "notifications")}
    return rows | {"places": [row["name"] for row in catalog.shards.people.ask("SELECT name FROM places ORDER BY name")],
                   "activity": in_shards(catalog, "SELECT item_id, id, at, who, what, record FROM activity ORDER BY item_id, id"),
                   "looks": [(job["item_id"], job["due"]) for job in in_queue(catalog) if job["kind"] == "look"],
                   "notices": sorted((r["member_id"], r["type"], r["record"], r["text"]) for r in in_shards(catalog, "SELECT * FROM notifications"))}


def reminders(catalog) -> list[tuple]:
    return [(r["sent_at"].astimezone(DETROIT).strftime("%d %H:%M"), r["type"].removeprefix("Reminder: "), r["member_id"])
            for r in in_shards(catalog, "SELECT * FROM notifications WHERE type LIKE 'Reminder%' ORDER BY sent_at, id")]


# --- one story, step by step -----------------------------------------------------------------------------------------------------

def test_one_loan_on_the_clock(new_url, record_property):
    """As in architecture diagram 11. Each row: until when, who does what, and what the process waits for then."""
    shop, seen = begin(new_url), []

    def now() -> str:
        [step] = shop.steps().values()
        if not seen or seen[-1][1] != step:
            seen.append((shop.catalog.clock.now().astimezone(DETROIT).strftime("%d %H:%M"), step))

    def programs():
        shop.programs()
        now()
    shop.until(at(8, 10))
    tell(shop, "in time", lambda: programs() if in_shards(shop.catalog, "SELECT * FROM reservations") else shop.programs())
    record_property("the process", "; ".join(f"{when} {step}" for when, step in seen))
    record_property("reminders", "; ".join(f"{when} {kind}, {who}" for when, kind, who in reminders(shop.catalog)))
    assert seen == [("08 10:00", Step.APPROVAL), ("08 18:00", Step.PICKUP), ("09 14:10", Step.RETURN),
                    ("09 16:55", Step.ANSWER), ("09 17:05", Step.FINISHED)]
    assert reminders(shop.catalog) == [("09 13:00", "pickup is near", "M-101"), ("09 13:00", "pickup is near", "M-102"), ("09 16:00", "return is due soon", "M-102")]


def test_a_late_return_that_nobody_answers(new_url, record_property):
    shop = begin(new_url)
    tell(shop, "late, and nobody answers", end=at(12, 9))
    disputed = [(r["at"], r["who"]) for r in in_shards(shop.catalog, "SELECT * FROM activity WHERE what LIKE 'disputed%%'")]
    record_property("reminders", "; ".join(f"{when} {kind}, {who}" for when, kind, who in reminders(shop.catalog)[3:]))
    record_property("Disputed", "; ".join(f"{when.astimezone(DETROIT):%d %H:%M} by {who}" for when, who in disputed))
    assert shop.steps() == {"EQ-1001 R-1": Step.FINISHED} and agree(shop.catalog)
    assert reminders(shop.catalog)[3:] == [("09 17:00", "loan is overdue", "M-101"), ("09 17:00", "loan is overdue", "M-102"), ("10 19:00", "return not answered", "M-101")]
    [(when, who)] = disputed
    assert (when, who) == (at(11, 19), "product")


# --- stopped at every step ----------------------------------------------------------------------------------------------------------

class Stopped(BaseException):
    """What a kill looks like from inside: nothing after this point happens, and the open transaction never did. No "except Exception" sees it."""


@pytest.fixture
def stop_at(monkeypatch):
    """Counts the points of the programs, not those of members: before every statement and around every commit. At those chosen, the program ends.
    A transaction that stops halfway never was, wherever that is. So worth holds four points for each one that saves something: its first statement,
    the last moment before the commit, the first one after it, and the next thing that anybody does."""
    here, execute, note = threading.local(), database.Counting.execute, database.note

    def point(name):
        if (chosen := getattr(here, "chosen", None)) is not None:
            here.passed.append(name)
            if chosen(len(here.passed)):
                raise Stopped

    def statement(*given, **options):
        point("before a statement")
        return execute(*given, **options)

    def commit(what, **options):
        if getattr(here, "chosen", None) is not None:
            if what == "began":
                here.began = len(here.passed)
            if what == "saved" and options["rows"]:
                here.worth |= {here.began + 2, len(here.passed), len(here.passed) + 1, len(here.passed) + 2}
        point("around a commit")
        return note(what, **options)
    monkeypatch.setattr(database.Counting, "execute", statement)
    monkeypatch.setattr(database, "note", commit)

    def run(shop, chosen, stops: Counter) -> list[str]:
        here.passed, here.worth = [], set()

        def programs():
            while True:
                here.chosen = chosen
                try:
                    shop.programs()
                    return
                except Stopped:                                 # another one starts. What the dead one had in hand is free after its lease
                    here.chosen = None
                    stops.update(shop.steps().values())
                    leases_end(shop.catalog)
                    with shop.catalog.shards.people.writing() as db:
                        db.execute("UPDATE places SET ask_at = now()")
                finally:
                    here.chosen = None
        return here.passed, here.worth, programs
    return run


@pytest.mark.parametrize("story", STORIES)
def test_stopped_once_at_every_point_of_the_story(new_url, stop_at, story, record_property):
    right = begin(new_url)
    passed, worth, programs = stop_at(right, lambda n: False, Counter())
    tell(right, story, programs)
    expected, stops, differed = outcome(right.catalog), Counter(), []
    assert set(right.steps().values()) == {Step.FINISHED} and not expected["places"]

    def stop(point):
        shop = begin(new_url)
        passed, _, programs = stop_at(shop, lambda n: n == point, stops)
        tell(shop, story, programs)
        assert len(passed) >= point
        found = outcome(shop.catalog)
        if found != expected:
            differed.append(point)
        assert found == expected, point
        assert max(Counter(reminders(shop.catalog)).values(), default=1) == 1
        shop.throw_away()
    chosen = sorted(n for n in worth if n <= len(passed))
    with ThreadPoolExecutor(4) as threads:
        ends = [threads.submit(stop, point) for point in chosen]
    record_property("points", len(chosen))
    record_property("ends that differed", len(differed))
    record_property("steps at a stop", ", ".join(f"{step}: {n}" for step, n in stops.most_common()))
    [end.result() for end in ends]


@pytest.mark.parametrize("seed", range(10))
def test_random_loans_and_programs_that_stop_again_and_again(new_url, stop_at, seed, record_property):
    """Ben and Cal borrow Ana's six drills in every way there is, for about a week. Every fiftieth step or so a program ends in the middle."""
    dice, shop, stops = random.Random(seed), Shop(new_url()), Counter()
    drill = {k: v for k, v in shop.people["ana"].get(f"/api/items/{DRILL}").json().items()
             if k in ("name", "category", "description", "accessories", "condition_notes", "general_area", "pickup_address", "time_zone")}
    codes = [DRILL, *(shop.people["ana"].post("/api/items", json=drill, headers={"Idempotency-Key": f"{n}"}).json()["code"] for n in range(5))]
    for code in codes:
        shop.ask("ana", f"{code}/windows", {"start": "2027-01-08T09:00", "end": "2027-02-08T18:00"})
    _, _, programs = stop_at(shop, lambda n: dice.random() < 0.02, stops)
    clock = shop.catalog.clock
    for _ in range(60):
        code, who = dice.choice(codes), dice.choice(["ben", "cal"])
        start = clock.now().astimezone(DETROIT).replace(tzinfo=None, second=0, microsecond=0) + dice.choice([1, 2, 5, 20, 40]) * timedelta(hours=1)
        end = start + dice.choice([1, 2, 8, 50]) * timedelta(hours=1)
        slot = {"start": start.isoformat(), "end": end.isoformat()}
        body, path = dice.choice([({"kind": "Book for later"} | slot, "reservations"), ({"kind": "Borrow now", "end": slot["end"]}, "reservations"), (None, None)])
        if path:
            shop.people[who].post(f"/api/items/{code}/{path}", json=body, headers={"Idempotency-Key": f"{seed} {_}"})
        for row in in_shards(shop.catalog, """SELECT r.item_id, r.id, r.state, r.pickup_code, l.state AS loan FROM reservations r LEFT JOIN loans l
                ON l.item_id = r.item_id AND l.reservation_id = r.id WHERE r.state IN ('Pending', 'Confirmed') OR l.closed_at IS NULL AND l.id IS NOT NULL ORDER BY 1, 2"""):
            if dice.random() < 0.6:
                continue
            at_, r = f"EQ-{row['item_id']}", f"EQ-{row['item_id']}/reservations/{row['id']}"
            borrower = "ben" if in_shards(shop.catalog, "SELECT borrower_id FROM reservations WHERE item_id = %s AND id = %s", [row["item_id"], row["id"]])[0]["borrower_id"] == "M-102" else "cal"
            choices = {"Pending": [("ana", f"{r}/approve", None)] * 3 + [("ana", f"{r}/decline", None), (borrower, f"{r}/withdraw", None)],
                       "Confirmed": [("ana", f"{r}/handover", {"code": row["pickup_code"], "condition": "Good"})] * 3 + [(borrower, f"{r}/cancel", None), ("ana", f"{r}/cancel", None)],
                       "Active": [("ana", f"{at_}/steps/acknowledge", None), (borrower, f"{at_}/steps/claim", None), (borrower, f"{at_}/reports/missing", {"account": "Gone"}),
                                  ("ana", f"{at_}/steps/confirm-loss", None), ("ana", f"{at_}/steps/found", None)],
                       "Return claimed": [("ana", f"{at_}/steps/acknowledge", None), ("ana", f"{at_}/reports/dispute", {"account": "No"})],
                       "Disputed": [("operator", f"{at_}/settlement", {"came_back": dice.random() < 0.7})]}
            by, where, body = dice.choice(choices[row["loan"] or row["state"]])
            shop.people[by].post(f"/api/items/{where}", json=body, headers={"Idempotency-Key": f"{seed} {_} {where}"})
        for code in codes:
            if dice.random() < 0.5:
                shop.people["ana"].post(f"/api/items/{code}/inspection", json={"passed": dice.random() < 0.9, "condition": "Good"}, headers={"Idempotency-Key": f"{seed} {_} {code} i"})
        if dice.random() < 0.05:
            shop.people["ana"].post(f"/api/items/{dice.choice(codes)}/steps/retire", headers={"Idempotency-Key": f"{seed} {_} r"})
        assert max(Counter(row["borrower_id"] for row in in_shards(shop.catalog, OPEN)).values(), default=0) <= 3
        shop.until(clock.now() + dice.choice([0, 10, 45, 120, 600]) * timedelta(minutes=1), programs)
        assert agree(shop.catalog)
    # Nobody books any more. Whatever is still open, somebody settles, and time does the rest.
    while in_shards(shop.catalog, OPEN) or in_shards(shop.catalog, "SELECT * FROM reservations WHERE state = 'Pending'"):
        for row in in_shards(shop.catalog, "SELECT * FROM loans WHERE closed_at IS NULL"):
            code = f"EQ-{row['item_id']}"
            who, path, body = ("operator", "settlement", {"came_back": True}) if row["state"] == "Disputed" else (
                ("ana", "steps/found", None) if row["state"] == "Active" and shop.people["ana"].get(f"/api/items/{code}").json()["state"] == "Missing" else ("ana", "steps/acknowledge", None))
            shop.ask(who, f"{code}/{path}", body)
        shop.until(clock.now() + timedelta(days=1), programs)
    told = Counter((r["item_id"], r["type"], r["record"], r["member_id"]) for r in in_shards(shop.catalog, "SELECT * FROM notifications WHERE type LIKE 'Reminder%%'"))
    record_property("processes", len(shop.steps()))
    record_property("unfinished", sum(step != Step.FINISHED for step in shop.steps().values()))
    record_property("places left over", shop.catalog.shards.people.ask("SELECT count(*) AS n FROM places")[0]["n"])
    record_property("reminders twice", sum(n > 1 for n in told.values()))
    assert set(shop.steps().values()) == {Step.FINISHED} and agree(shop.catalog) and differences(shop.catalog.shards) == set()
    made = in_shards(shop.catalog, "SELECT item_id, id FROM reservations")
    assert len(shop.steps()) == len(made) > 10 and sum(stops.values()) > 0
    assert set(told.values()) <= {1}


# --- without Kafka, without workers, without people -------------------------------------------------------------------------------------

def test_without_kafka_every_story_goes_on_in_time(new_url, record_property):
    """R-1 has its process when Kafka stops. R-2 is requested, approved and collected afterwards. No event of either comes through."""
    shop = begin(new_url)
    shop.ask("ben", f"{DRILL}/reservations", SLOT)
    shop.programs()
    worker = worker_of(shop.catalog)

    def only_workers():
        while worker.work():
            pass
    shop.ask("ana", f"{DRILL}/reservations/R-1/approve")                        # nobody tells the process, which waits for an approval until 10 AM
    shop.ask("cal", f"{DRILL}/reservations", SLOT | {"start": "2027-01-10T14:00", "end": "2027-01-10T17:00"})
    shop.ask("ana", f"{DRILL}/reservations/R-2/approve")
    assert shop.steps() == {"EQ-1001 R-1": Step.APPROVAL}
    shop.until(at(10, 14, 5), only_workers)
    shop.ask("ana", f"{DRILL}/reservations/R-2/handover", shop.code())
    shop.until(at(10, 18), only_workers)
    assert shop.steps() == {"EQ-1001 R-1": Step.FINISHED, "EQ-1001 R-2": Step.LATE_RETURN} and agree(shop.catalog)
    in_time = [("09 13:00", "pickup is near", "M-101"), ("09 13:00", "pickup is near", "M-102"),
               ("10 13:00", "pickup is near", "M-101"), ("10 13:00", "pickup is near", "M-103"),
               ("10 16:00", "return is due soon", "M-103"), ("10 17:00", "loan is overdue", "M-101"), ("10 17:00", "loan is overdue", "M-103")]
    record_property("reminders in time", f"{len(set(in_time) & set(reminders(shop.catalog)))} of {len(in_time)}")
    record_property("the processes", "; ".join(f"{r}: {step}" for r, step in sorted(shop.steps().items())))
    assert reminders(shop.catalog) == in_time
    shop.ask("ana", f"{DRILL}/steps/acknowledge")                               # and now Kafka is back
    before = reminders(shop.catalog)
    shop.programs()
    assert set(shop.steps().values()) == {Step.FINISHED} and reminders(shop.catalog) == before


def test_deadlines_need_no_process(new_url, record_property):
    """BR-08: with every program stopped, a request that ran out cannot be approved, and a place that a missed pickup had is free again."""
    shop = begin(new_url)
    shop.ask("ben", f"{DRILL}/reservations", SLOT)
    shop.ask("ana", f"{DRILL}/reservations/R-1/approve")
    shop.catalog.clock.advance(at(9, 14, 30) - FRIDAY_10AM)
    refusal = shop.ask("ana", f"{DRILL}/reservations/R-1/handover", {"code": "4821", "condition": "Good"}, status=409)["refused"]
    record_property("the refusal", refusal)
    record_property("the reservation", in_shards(shop.catalog, "SELECT state FROM reservations")[0]["state"])
    record_property("places used", shop.people["ben"].get("/api/places").json()["used"])
    assert "Expired" in refusal
    assert shop.people["ben"].get("/api/places").json()["used"] == 0 and shop.steps() == {}


def test_events_twice_late_and_in_any_order_change_nothing(new_url, record_property):
    shop = begin(new_url)
    tell(shop, "nobody approves, nobody collects")
    before, items = outcome(shop.catalog), [row["id"] for row in in_shards(shop.catalog, "SELECT id FROM items")]
    for item_id in items * 3:
        Workflow(shop.catalog).advance(item_id)
    after = outcome(shop.catalog)
    record_property("woken again", len(items) * 3)
    record_property("differences", sum(after[part] != before[part] for part in before))
    assert after == before


def test_people_is_away_when_a_place_should_go_back(new_url, monkeypatch, record_property):
    """The deadline is saved, and the process stays at its last step until the place is back."""
    shop = begin(new_url)
    shop.ask("ben", f"{DRILL}/reservations", SLOT)
    shop.ask("ana", f"{DRILL}/reservations/R-1/approve")
    shop.programs()
    shop.catalog.clock.advance(at(9, 14, 30) - FRIDAY_10AM)

    def away(*given):
        raise Unreachable("people")
    with monkeypatch.context() as patch:
        patch.setattr(Places, "give_back", away)
        while worker_of(shop.catalog).work():
            pass
        used = lambda: shop.people["ben"].get("/api/places").json()["used"]
        record_property("the process meanwhile", shop.steps()["EQ-1001 R-1"])
        record_property("used before", used())
        assert shop.steps() == {"EQ-1001 R-1": Step.GIVE_BACK} and not agree(shop.catalog)
        [r] = in_shards(shop.catalog, "SELECT state, end_reason FROM reservations")
        assert tuple(r.values()) == ("Expired", "pickup missed")
        pass_on(shop.catalog)                                   # the event comes, and will come again, for the reader could not finish it
        assert shop.steps() == {"EQ-1001 R-1": Step.GIVE_BACK}
    shop.programs()
    record_property("used after", used())
    assert shop.steps() == {"EQ-1001 R-1": Step.FINISHED} and agree(shop.catalog)


def test_a_process_moves_with_its_item(new_url):
    shop = begin(new_url)
    shop.ask("ben", f"{DRILL}/reservations", SLOT)
    shop.ask("ana", f"{DRILL}/reservations/R-1/approve")
    shop.programs()
    assert move_items.move(shop.catalog.shards, 1, 1)["processes"] == 1
    shop.until(at(9, 15))
    assert shop.steps() == {"EQ-1001 R-1": Step.FINISHED} and agree(shop.catalog)


# --- the way from Challenge 17 -----------------------------------------------------------------------------------------------------------

def columns(url) -> list[tuple]:
    with psycopg.connect(url) as db:
        return db.execute("""SELECT table_schema, table_name, column_name, data_type, is_nullable FROM information_schema.columns
            WHERE table_schema IN ('public', 'arriving') ORDER BY 1, 2, ordinal_position""").fetchall() + db.execute(
            "SELECT schemaname, tablename, indexname, indexdef FROM pg_indexes WHERE schemaname IN ('public', 'arriving') ORDER BY 1, 2, 3").fetchall()


def test_databases_of_challenge_17_get_places_and_processes(new_url, capsys, record_property):
    """Ben has four open borrowings from before. He keeps them, and gets no new one until fewer than three are left."""
    url = new_url()
    shop = Shop(url)
    codes = [DRILL, *(shop.catalog.list_item("M-101", name="Drill", category="Power tools", description="-", accessories=[], condition_notes="-",
                                             general_area="-", pickup_address="-", time_zone=DETROIT) for _ in range(5))]
    for code in codes:
        with shop.catalog.desk(code) as desk:
            desk.add_window("M-101", at(8, 9), at(8, 22))
    for code in codes[:4]:
        with shop.catalog.desk(code) as desk:
            desk.borrow_now("M-102", at(8, 17))
    with shop.catalog.desk(codes[4]) as desk:
        desk.request_later("M-103", at(8, 14), at(8, 17))
    with shop.catalog.desk(codes[0]) as desk:
        desk.hand_over("M-101", "R-1", desk.reservations[0].pickup_code, "Good")
    new = [columns(one) for one in urls_of(url)]
    for one, statements in zip(urls_of(url), ["DROP TABLE places", *["DROP TABLE processes; DROP TABLE arriving.processes; ALTER TABLE reservations DROP COLUMN place;"
                                                                    " ALTER TABLE arriving.reservations DROP COLUMN place"] * 2]):
        with psycopg.connect(one) as db:
            db.execute(statements)
    shards = open_database(url)
    add_workflow.run(shards), add_workflow.run(shards)
    assert [columns(one) for one in urls_of(url)] == new
    said = capsys.readouterr().out.splitlines()[-1]
    record_property("the tool says", said)
    record_property("used", shop.people["ben"].get("/api/places").json()["used"])
    record_property("the processes", ", ".join(f"{step}: {n}" for step, n in sorted(Counter(shop.steps().values()).items())))
    assert said == "5 processes, 4 places in use"
    assert agree(shop.catalog) and Counter(shop.steps().values()) == {Step.PICKUP: 3, Step.RETURN: 1, Step.APPROVAL: 1}
    now = {"kind": "Borrow now", "end": "2027-01-08T17:00"}
    for code, status in [(codes[0], 409), (codes[1], 409), (codes[2], 200)]:            # four, three, two
        shop.ask("ben", f"{codes[5]}/reservations", now, status=409)
        shop.ask("ana", f"{code}/steps/acknowledge") if code == codes[0] else shop.ask("ben", f"{code}/reservations/R-1/cancel")
        if status == 200:
            break
        shop.ask("ben", f"{codes[5]}/reservations", now, status=409) if code == codes[0] else shop.ask("ben", f"{codes[5]}/reservations", now)
    assert agree(shop.catalog)
