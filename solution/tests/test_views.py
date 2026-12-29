"""The "done when" of Challenge 17: a view can be deleted and made again, and it says what the desks say. See test_events.py for Kafka."""
import json
import random
import re
import threading
import time
from copy import copy
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
import pytest

import rebuild_views
from builder import good_until, lines_of
from clock import DemoClock, to_utc
from database import Counting, Unreachable, ViewsDatabase
from explain import read, summary
from helpers import (BORROWER, FRIDAY_10AM, OTHER, OWNER, at, bare_desk, builder_of, catalog_on, in_shards, lists_of, open_database, pass_on, views_on,
                     views_url)
from lists import Filters
from log import Log
from models import Refused, TooBusy
from read_views import ReadViews, first_fit, free_periods
from test_api import RESERVE, lend
from test_cache import browser
from test_lists import DETROIT, pager, something_happens, world  # noqa: F401
from web import SLOT, WINDOW, Person, demo_app, running

MINUTE, HOUR = timedelta(minutes=1), timedelta(hours=1)
TABLES = {"items": "item_id", "free": "item_id, during", "borrowings": "item_id, record", "history": "item_id, number"}


# --- is it free? ------------------------------------------------------------------------------------------------------

def any_calendar(dice):
    """Windows that touch, overlap or stand alone, blocks in them, and confirmed times. Then some time passes."""
    desk = bare_desk(at(9, 0))
    moment = lambda: at(9, 0) + dice.randint(0, 40) * 15 * MINUTE
    for _ in range(dice.randint(1, 14)):
        start = moment()
        end = start + dice.randint(1, 12) * 15 * MINUTE
        try:
            match dice.randint(0, 3):
                case 0 | 1: desk.add_window(OWNER, start, end + 2 * HOUR)
                case 2: desk.add_block(OWNER, start, end)
                case 3: desk.approve(OWNER, desk.request_later(BORROWER, start, end).id)
        except Refused:
            pass
    desk.clock.advance(dice.choice([0, 0, 1, 95, 400]) * MINUTE)
    return desk


def disagreements(calendars=3000, periods=free_periods) -> tuple[int, int, int]:
    """How often do the ready periods say something else than the desk? And how often was a time free, and how often not?"""
    dice, wrong, free, taken = random.Random(17), 0, 0, 0
    for _ in range(calendars):
        desk = any_calendar(dice)
        now, ready = desk.clock.now(), list(periods(desk, desk.clock.now()))
        for _ in range(8):
            start = max(now, at(9, 0) + dice.randint(0, 50) * 15 * MINUTE)
            length = dice.choice([1, 15, 30, 45, 60, 90, 240]) * MINUTE
            fits = any(first <= start and start + length <= last for first, last in ready)
            wrong += fits != desk.is_available(start, start + length)
            wrong += first_fit(ready, start, length) != desk.next_free(start, start + length)
            free, taken = free + fits, taken + (not fits)
    return wrong, free, taken


def test_the_free_periods_say_what_the_desk_says_for_3000_random_calendars(record_property):
    wrong, free, taken = disagreements()
    record_property("calendars", "3,000")
    record_property("questions", f"{free:,} that the ready periods called free, {taken:,} that they called taken")
    record_property("different", wrong)
    assert wrong == 0 and min(free, taken) > 5000


def test_that_test_notices_a_buffer_or_a_window_that_is_forgotten():
    def no_buffer(desk, now):
        desk = copy(desk)
        desk.rules = replace(desk.rules, inspection_buffer=timedelta(0))
        return free_periods(desk, now)

    def joined(desk, now):                                  # two windows that touch are still two (BR-06)
        found = []
        for start, end in sorted(free_periods(desk, now)):
            if found and found[-1][1] >= start:
                found[-1] = found[-1][0], max(end, found[-1][1])
            else:
                found.append((start, end))
        return found
    assert disagreements(500, no_buffer)[0] > 0 and disagreements(500, joined)[0] > 0


# --- the lines ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def catalog(new_database):
    return catalog_on(new_database(), 4, new_code=lambda: "74821")


def tables(catalog) -> dict[str, list]:
    """All there is, but for whose request it was: FromTheShards does not know that."""
    return {table: [{name: value for name, value in row.items() if name != "asked_by"}
                    for row in views_on(catalog.shards, catalog.clock).database.ask(f"SELECT * FROM {table} ORDER BY {place}")] for table, place in TABLES.items()}


def codes(catalog) -> list[int]:
    return [int(code[3:]) for code in catalog.codes()]


def test_the_same_desk_gives_the_same_lines_whenever_we_look(catalog):
    """So made at once or made again a year later, the lines are the same, and a comparison finds every wrong one."""
    dice = random.Random(1)
    for _ in range(150):
        something_happens(catalog, dice)
        catalog.clock.advance(dice.choice([0, 20, 300]) * MINUTE)
    with catalog.desk("EQ-1004") as desk:
        desk.add_window(OWNER, catalog.clock.now() + HOUR, catalog.clock.now() + 9 * HOUR)
        desk.request_later(BORROWER, catalog.clock.now() + 2 * HOUR, catalog.clock.now() + 3 * HOUR)
    rows = builder_of(catalog).rows(codes(catalog))
    catalog.clock.advance(timedelta(days=400))
    assert builder_of(catalog).rows(codes(catalog)) == rows and len(rows["borrowings"]) > 0


def test_an_old_line_never_takes_the_place_of_a_newer_one(catalog, record_property):
    """A builder that slept with its lines in hand, and one that got the same event twice."""
    builder = builder_of(catalog)
    old = builder.rows(codes(catalog))
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(9, 14), at(9, 17)).id)
    new = builder.rows(codes(catalog))
    builder.views.replace(new)
    right = tables(catalog)
    assert len(right["borrowings"]) == 1 and len(right["free"]) == 5
    builder.views.replace(old), builder.views.replace(new)
    after = tables(catalog)
    record_property("written", "the new lines, then the old ones, then the new ones once more")
    record_property("lines that differ from the new ones", sum(after[table] != right[table] for table in right))
    assert after == right


def test_nothing_private_is_in_the_views(catalog, record_property):
    dice, searched = random.Random(2), 0
    for _ in range(200):
        something_happens(catalog, dice)
        pass_on(catalog)
        there = tables(catalog)
        text, searched = json.dumps(there, default=str), searched + sum(map(len, there.values()))
        assert not re.search(r"74821|12 Example Street|@x|\"P\d", text)
    record_property("rows searched", f"{searched:,}")
    record_property("found", 0)
    assert "R-1" in text and OWNER in text


def test_a_line_knows_until_when_it_is_true():
    desk = bare_desk()
    desk.add_window(OWNER, FRIDAY_10AM, at(10, 18))
    known = lambda: good_until(desk, desk.clock.now())
    assert known() is None
    desk.request_later(BORROWER, at(9, 14), at(9, 17))
    assert known() == desk.reservations[0].approval_deadline
    desk.approve(OWNER, "R-1")
    assert known() == at(9, 14)
    desk.clock.advance(at(9, 14) - desk.clock.now())
    assert known() == at(9, 14, 30)
    desk.hand_over(OWNER, "R-1", desk.reservations[0].pickup_code, "Good")
    assert known() == at(9, 17)
    desk.claim_return(BORROWER)
    assert known() == at(11, 14)
    assert lines_of(desk)["items"][0]["good_until"] == to_utc(at(11, 14)).isoformat()


# --- what people see ------------------------------------------------------------------------------------------------------

def lists_say(person) -> dict[str, object]:
    """Without passing anything on, so what is there now."""
    return {path: person.web.get(path).json() for path in ("/api/items", "/api/equipment", "/api/borrowing", "/api/requests",
                                                           "/api/items/EQ-1001/free?start=2027-01-09T14:00&end=2027-01-09T17:00")}


def test_your_own_change_shows_at_once_in_every_list_and_others_see_it_when_the_builder_has_it(app, people, record_property):
    ana, ben, cal = people
    ana.item(), pass_on(app.state.catalog)
    before = lists_say(cal), lists_say(ana)
    ben.post(RESERVE, SLOT)
    assert lists_say(ben)["/api/borrowing"][0]["reservations"][0]["state"] == "Pending"
    assert (lists_say(cal), lists_say(ana)) == before
    pass_on(app.state.catalog)
    assert lists_say(ana)["/api/requests"][0]["borrower"] == "Ben"
    before = lists_say(cal), lists_say(ben)
    ana.post(f"{RESERVE}/R-1/approve")
    ana.send("PATCH", "/api/items/EQ-1001", {"name": "Hammer drill"})
    mine = lists_say(ana)
    assert mine["/api/requests"] == [] and mine["/api/items"]["lines"][0]["name"] == "Hammer drill"
    assert [row["what"] for row in mine["/api/equipment"]["lines"][0]["calendar"]] == ["open", "taken"]
    assert not [free for path, free in mine.items() if "free" in path][0]["free"]
    hers = lists_say(cal), lists_say(ben)
    record_property("the owner reads", mine["/api/items"]["lines"][0]["name"])
    record_property("the stranger reads", hers[0]["/api/items"]["lines"][0]["name"])
    assert hers == before
    pass_on(app.state.catalog)
    later = lists_say(cal)["/api/items"]["lines"][0]["name"]
    record_property("afterwards", later)
    assert later == "Hammer drill"
    [booked] = lists_say(ben)["/api/borrowing"][0]["reservations"]
    assert (booked["state"], booked["pickup_code"], booked["pickup_address"]) == ("Confirmed", "4821", "12 Example Street, Ann Arbor")


def test_time_that_passes_needs_no_event(app, people, record_property):
    """Nobody works and nothing is passed on. What a deadline changes is right in the lists of the people it concerns, to the second."""
    ana, ben, cal = people
    lend(ana, ben)                                          # until Saturday, 5 PM
    clock = app.state.catalog.clock
    pass_on(app.state.catalog)
    overdue = lambda: ben.web.get("/api/borrowing").json()[0]["loan"]["overdue"]
    clock.advance(at(9, 17) - clock.now() - timedelta(seconds=1))
    assert not overdue()
    clock.advance(timedelta(seconds=1))
    late = overdue()
    record_property("one second later", "overdue" if late else "not overdue")
    assert late
    ben.post("/api/items/EQ-1001/steps/claim"), ana.post("/api/items/EQ-1001/steps/acknowledge")
    asked = cal.post(RESERVE, {"kind": "Book for later", "start": "2027-01-09T17:30", "end": "2027-01-09T18:30"})
    pass_on(app.state.catalog)
    if asked.status_code == 200:
        assert len(ana.web.get("/api/requests").json()) == 1
        clock.advance(HOUR)
        assert ana.web.get("/api/requests").json() == [] == cal.web.get("/api/borrowing").json()


def test_a_member_who_did_nothing_reads_only_the_views(app, people, tmp_path):
    cal = people[2]
    cal.get("/api/items")
    asked = []
    for shard in app.state.lists.shards:
        shard.read = lambda *_: asked.append(1)
    assert [len(cal.get(path).json()) for path in ("/api/items", "/api/equipment", "/api/borrowing", "/api/requests", "/api/activity")] == [2, 2, 0, 0, 2]
    assert asked == []
    assert "Lists that the views had ready: 6 of 6" in summary(list(read(tmp_path / "demo.log")))


# --- the seven days of a search ---------------------------------------------------------------------------------------------

def test_the_strip_is_what_a_stranger_sees_on_the_page(world, record_property):
    """200 random steps, in three time zones, while the clocks change. After each, somebody searches for a time or for none, and opens each item.
    The strip is the calendar of the page, cut to seven days by the clock of the item. Without its numbers, also for the owner."""
    app, catalog, _ = world(start=datetime(2027, 3, 8, 10, tzinfo=DETROIT))
    walk, page, dice = pager(app), browser(app), random.Random(17)
    names, times, whose = ("what", "start", "end"), lambda rows: [tuple(row[name] for name in names) for row in rows], set()
    compared, different, others, offsets = 0, 0, 0, set()
    for step in range(200):
        something_happens(catalog, dice)
        catalog.clock.advance(dice.choice([0, 20, 90]) * MINUTE)
        catalog.apply_deadlines()
        who, day = dice.choice([OWNER, BORROWER, OTHER]), catalog.clock.now().date() + timedelta(days=dice.randint(1, 9))
        asked = {"start": f"{day}T10:00", "end": f"{day}T11:00"} if step % 2 else {}
        for line in walk(who, "/api/items", asked):
            zone = ZoneInfo(line["time_zone"])
            first = day if asked else catalog.clock.now().astimezone(zone).date()
            begin, end = (datetime.combine(first + timedelta(days=n), datetime.min.time(), zone) for n in (0, 7))
            whole = page(who, f"/api/items/{line['code']}")["calendar"]
            right = [row for row in whole if datetime.fromisoformat(row["start"]) < end and datetime.fromisoformat(row["end"]) > begin]
            compared, different = compared + 1, different + (times(line["calendar"]) != times(right))
            others += sum(set(row) != set(names) for row in line["calendar"])
            whose |= {(row["what"], line["mine"]) for row in line["calendar"]}
            offsets.add(len({row["start"][-6:] for row in line["calendar"]}))
    record_property("items compared", compared)
    record_property("different", different)
    record_property("other names in it", others)
    assert different == others == 0 and compared > 500
    assert whose >= {("open", True), ("taken", True), ("taken", False), ("owner block", False)} and 2 in offsets


def test_the_shards_answer_without_a_strip(app, people, record_property):
    """The same lines, and no seven days: for Ana while her change is on its way, and for everybody while the views are made again."""
    ana, ben, cal = people
    ben.post(RESERVE, SLOT), ana.post(f"{RESERVE}/R-1/approve"), pass_on(app.state.catalog)
    lines = lambda person: person.web.get("/api/items").json()["lines"]
    assert [[row["what"] for row in line["calendar"]] for line in lines(cal)] == [["open", "taken"], []]
    ana.post(f"{RESERVE}/R-1/cancel")
    hers = lines(ana)
    pass_on(app.state.catalog)
    assert [[row["what"] for row in line["calendar"]] for line in lines(ana)] == [["open"], []]
    app.state.lists.views.now_complete(False)
    everybody = [lines(person) for person in people]
    app.state.lists.views.now_complete()
    ready = [lines(person) for person in people]
    record_property("lines with a strip", f"{sum('calendar' in line for line in hers)} for Ana before her change is in the views, "
                                          f"{sum('calendar' in line for some in everybody for line in some)} for all three without the views, "
                                          f"{sum('calendar' in line for some in ready for line in some)} of {sum(map(len, ready))} with them")
    assert "calendar" not in str(hers) and "calendar" not in str(everybody)
    for some in ready:
        assert [line.pop("calendar") is not None for line in some] == [True, True]
    assert everybody == ready and hers == ready[0]


# --- away, thrown away, or silent -------------------------------------------------------------------------------------------

def without_views(new_url, url, tmp_path):
    """The same product, whose views are at this address."""
    shards = open_database(new_url())
    from main import build, demo_codes
    from web import MANY, cache_of
    clock = DemoClock(shards.people, FRIDAY_10AM)
    return build(shards, ReadViews(ViewsDatabase(url, name="views"), clock), clock, demo_codes(shards.people), "op", Log(tmp_path / "x.log"),
                 cache_of(shards.people.url), MANY)


@pytest.mark.parametrize("fault", ["stopped", "hanging"])
def test_the_product_starts_and_works_without_the_views(new_url, tmp_path, fault):
    import socket
    with socket.create_server(("127.0.0.1", 0), backlog=200) as deaf:
        app = without_views(new_url, f"postgresql://x:y@127.0.0.1:{deaf.getsockname()[1] if fault == 'hanging' else 1}/x", tmp_path)
        with running(app) as address:
            ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
            ana.post("/api/items/EQ-1001/windows", WINDOW)
            ben.post(RESERVE, SLOT)
            began = time.monotonic()
            assert [len(lists_say(cal)["/api/items"]["lines"]), len(lists_say(ana)["/api/requests"]), len(lists_say(ben)["/api/borrowing"])] == [2, 1, 1]
            assert time.monotonic() - began < 4             # one of them waited, and then nobody
            assert "X-Partial" not in cal.web.get("/api/items").headers
        app.state.lists.views.database.pool.close()


def without_strip(said) -> dict:
    """What lists_say gave, without the seven days that only the views know."""
    for line in said["/api/items"]["lines"]:
        line.pop("calendar", None)
    return said


def test_a_new_and_empty_database_is_not_read(app, people):
    """Somebody threw the volume away. The next question makes the tables, and with them the mark that they are not complete."""
    ana, ben, cal = people
    ben.post(RESERVE, SLOT), pass_on(app.state.catalog)
    right = [without_strip(lists_say(person)) for person in people]
    with psycopg.connect(views_url(app.state.catalog.shards.people.url), autocommit=True) as db:
        db.execute("DROP SCHEMA public CASCADE"), db.execute("CREATE SCHEMA public")
    for _ in range(3):
        assert [without_strip(lists_say(person)) for person in people] == right
    views = app.state.lists.views
    assert views.database.ask("SELECT * FROM items") == [] and not views.is_complete()


def test_a_question_that_is_too_slow_for_the_views_is_not_asked_again_at_the_shards(catalog, monkeypatch):
    everyone = lists_of(catalog)
    monkeypatch.setattr(everyone.views, "search", lambda *_: (_ for _ in ()).throw(TooBusy("too long")))
    monkeypatch.setattr(everyone, "_gather", lambda *_: 1 / 0)
    with pytest.raises(TooBusy):
        everyone.search(OTHER, Filters(), "")


# --- made again ------------------------------------------------------------------------------------------------------------------

class FromTheShards:
    """A topic with everything that is announced: enough for a rebuild, and no Kafka."""

    def __init__(self, catalog):
        self.catalog = catalog

    def from_the_start(self):
        from types import SimpleNamespace

        import events
        for code in self.catalog.codes():
            with self.catalog.look(code) as desk:
                there = {row["id"] for row in in_shards(self.catalog, "SELECT id FROM activity WHERE item_id = %s AND event IS NULL", [int(code[3:])])}
                for one in events.since(desk, 0, None):
                    if one.number in there:
                        yield [SimpleNamespace(value=lambda one=one: one.to_json(), partition=lambda: 0, offset=lambda: 0)]


def lived(catalog, seed=3, steps=120):
    dice = random.Random(seed)
    for _ in range(steps):
        something_happens(catalog, dice)
        catalog.clock.advance(dice.choice([0, 0, 20]) * MINUTE)
    pass_on(catalog)
    return catalog


def run(catalog, **options) -> bool:
    return rebuild_views.run(builder_of(catalog), FromTheShards(catalog), **options)


BY_HAND = {"one view is emptied": "DELETE FROM borrowings", "one view is gone": "DROP TABLE free",
           "a line is wrong": "UPDATE items SET line = line || '{\"name\": \"Tent\"}' WHERE item_id = 1002",
           "a line is missing": "DELETE FROM history WHERE item_id = 1003 AND number = 2", "a period is wrong": "UPDATE free SET during = during * '[2027-01-01,2027-01-12)'",
           "a line too many": "INSERT INTO borrowings SELECT 1004, 'R-99', owner_id, borrower_id, state, line, warning FROM borrowings LIMIT 1"}


@pytest.mark.parametrize("what", BY_HAND)
def test_what_somebody_broke_by_hand_is_found_and_made_again(catalog, monkeypatch, capsys, what, record_property):
    monkeypatch.setattr(rebuild_views, "PATIENCE", 1)
    right, views = tables(lived(catalog)), views_on(catalog.shards, catalog.clock)
    assert run(catalog, only_compare=True) and tables(catalog) == right
    with psycopg.connect(views.database.url, autocommit=True) as db:
        assert db.execute(BY_HAND[what]).rowcount != 0
    said = ""
    if what != "one view is gone":                          # the shards answer from the first question on, without anybody's help
        assert not run(catalog, only_compare=True) and not views.is_complete()
        said = capsys.readouterr().out
        assert "WRONG for" in said
    record_property("the tool says", f"{what}: {next((line.strip() for line in said.splitlines() if 'WRONG for' in line), 'made again, without a comparison before')}")
    assert run(catalog) and views.is_complete() and tables(catalog) == right


def test_a_rebuild_that_is_killed_at_any_statement_leaves_no_half_view_to_read(catalog, monkeypatch, record_property):
    """At each point, the views are as they were, or nobody reads them. And another run finishes the work."""
    right, views, execute = tables(lived(catalog, steps=40)), views_on(catalog.shards, catalog.clock), Counting.execute
    statements, last = [0], [0]

    def dies(self, *given, **options):
        if self.info.dbname.endswith("_views"):
            statements[0] += 1
            if statements[0] == last[0]:
                raise KeyboardInterrupt
        return execute(self, *given, **options)
    monkeypatch.setattr(Counting, "execute", dies)
    assert run(catalog)
    count, unfinished = statements[0], 0
    for point in range(1, count + 1):
        statements[0], last[0] = 0, point
        with pytest.raises(KeyboardInterrupt):
            run(catalog)
        last[0] = 0
        assert not views.is_complete() or tables(catalog) == right
        unfinished += not views.is_complete()
        assert run(catalog) and tables(catalog) == right
    record_property("points", count)
    record_property("views not complete", unfinished)
    record_property("half views read", 0)
    assert unfinished > 5


def test_whoever_is_reading_when_the_views_are_thrown_away_still_sees_all_of_them(catalog):
    """Several questions, one answer: either from before, or none at all."""
    lived(catalog)
    views, right, half = views_on(catalog.shards, catalog.clock), {}, [0, 0]
    done = threading.Event()
    ask = lambda: views.search(Filters(start=at(20, 9).replace(tzinfo=None), end=at(20, 10).replace(tzinfo=None)), "")
    right, lines = ask(), builder_of(catalog).rows(codes(catalog))
    assert right[0]

    def look():
        while not done.is_set():
            try:
                assert ask() == right
                half[0] += 1
            except Unreachable:
                half[1] += 1
    threads, wrong = [threading.Thread(target=look) for _ in range(4)], []
    usual, threading.excepthook = threading.excepthook, lambda problem: wrong.append(problem.exc_value)
    [t.start() for t in threads]
    try:
        for _ in range(40):
            views.clear()
            views.replace(lines)
            views.now_complete()
            time.sleep(0.02)
    finally:
        done.set(), [t.join() for t in threads]
        threading.excepthook = usual
    assert wrong == [] and min(half) > 10, half


def test_ben_is_told_the_truth_all_the_time_while_the_views_are_made_again_and_again(new_url, record_property):
    """He books and cancels, and after each step he looks. His events come late, in the middle of a rebuild, or when it is over."""
    app = demo_app(new_url())
    catalog, done, times = app.state.catalog, threading.Event(), [0]
    steps, wrong = 0, 0
    with catalog.desk("EQ-1001") as desk:
        desk.add_window(OWNER, at(9, 9), at(9, 18))
    helper = catalog_later(catalog)

    def make_again():
        while not done.is_set():
            pass_on(helper)
            run(helper)
            times[0] += 1
    again = threading.Thread(target=make_again)
    again.start()
    try:
        with running(app) as address:
            ben, seen = Person(address, "ben@example.com"), lambda: [r["id"] for one in ben.web.get("/api/borrowing").json() for r in one["reservations"]]
            over = time.monotonic() + 12
            while time.monotonic() < over:
                made = ben.post(RESERVE, SLOT).json()["id"]
                right = [seen() for _ in range(5)] == [[made]] * 5
                ben.post(f"{RESERVE}/{made}/withdraw")
                right = [seen() for _ in range(5)] == [[]] * 5 and right
                steps, wrong = steps + 2, wrong + (not right)
    finally:
        done.set(), again.join()
    record_property("steps", steps)
    record_property("rebuilds", times[0])
    record_property("wrong answers", wrong)
    assert wrong == 0 and steps > 0 and times[0] > 3


def catalog_later(catalog):
    """The same databases, as another program has them."""
    from catalog import Catalog
    shards = open_database(catalog.shards.people.url)
    return Catalog(shards, DemoClock(shards.people, FRIDAY_10AM), lambda: "4821")
