"""What is kept, for whom, and for how long. An old answer may be shown, and it never decides (BR-14)."""
import math
import random
import re
import threading
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import api
from cache import KEEP_FOR, Cache
from clock import TestClock
from database import Database
from helpers import ALL_COMMANDS, BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, saved
from lists import Lists
from main import build, counted_codes
from models import Member, NotFound, Refused, overlaps
from storage import insert, to_row
from test_api import RESERVE
from test_races import at_once
from web import SLOT, Person, every_page, running

SECOND = timedelta(seconds=1)
STRANGER, FAR_STRANGER = "M-104", "M-105"
SEARCHES = ["/api/items", "/api/items?name=dri", "/api/items?name=DRI", "/api/items?category=Photography",
            "/api/items?area=ypsi", "/api/items?available_now=true",
            "/api/items?available_now=true&end=2027-01-08T13:00",
            "/api/items?start=2027-01-09T14:00&end=2027-01-09T17:00"]
PEOPLE = [OWNER, BORROWER, OTHER, STRANGER, FAR_STRANGER]
CODES = ["EQ-1001", "EQ-1002", "EQ-1003"]


# --- three caches with a fault, to show that the tests would notice ----------------------------------

class PutsBack(Cache):
    """Keeps whatever was read, even if there was a change in the meantime."""
    def _keep(self, key, entry, changes):
        time.sleep(0.003)                   # long enough for a change, so that the fault does not depend on luck
        super()._keep(key, entry, self.changes)


class NeverForgets(Cache):
    """Hears of no change. With a clock that stands still, its answers stay forever."""
    def forget(self, key): pass
    def forget_all(self): pass


class KeepsNothing(Cache):
    """Not a fault: the program without a cache, to compare with."""
    def get(self, key, make):
        return make()


# --- the cache alone -----------------------------------------------------------------------------------

@pytest.fixture
def cache():
    return Cache(TestClock(FRIDAY_10AM), limit=3)


def never():
    raise AssertionError("it should still be kept")


def test_an_answer_is_made_once_until_it_is_forgotten(cache):
    assert cache.get("a", lambda: 1) == 1 and cache.get("a", never) == 1
    cache.get("b", lambda: 10)
    cache.forget("a")
    assert cache.get("a", lambda: 2) == 2 and cache.get("b", never) == 10
    cache.forget_all()
    assert cache.get("b", lambda: 11) == 11


def test_nothing_and_an_empty_list_are_kept_too(cache):
    assert cache.get("a", lambda: []) == [] and cache.get("a", never) == []
    assert cache.get("b", lambda: None) is None and cache.get("b", never) is None


def test_an_answer_runs_out(cache):
    cache.get("a", lambda: 1)
    cache.clock.advance(KEEP_FOR - SECOND)
    assert cache.get("a", never) == 1               # using it does not make it younger
    cache.clock.advance(SECOND)
    assert cache.get("a", lambda: 2) == 2


def test_an_answer_is_as_old_as_the_moment_we_began_to_read(cache):
    def slow():
        cache.clock.advance(KEEP_FOR)
        return 1
    cache.get("a", slow)
    assert cache.get("a", lambda: 2) == 2


def test_a_clock_that_is_set_back_does_not_make_answers_last_longer(cache):
    cache.get("a", lambda: 1)
    cache.clock.advance(-timedelta(hours=1))
    assert cache.get("a", lambda: 2) == 2


def test_the_oldest_makes_room(cache):
    for key in "abcad":
        cache.get(key, lambda: key)
    assert list(cache.entries) == ["b", "c", "d"]


def test_an_error_is_not_kept(cache):
    def missing():
        raise NotFound("There is no item EQ-9999.")
    for _ in range(2):
        with pytest.raises(NotFound):
            cache.get("EQ-9999", missing)
    assert cache.get("EQ-9999", lambda: "listed since") == "listed since"


# --- a slow reader, a commit, and many at once ----------------------------------------------------------

def slow_reader(cache):
    """Ben begins to read the file. A commit comes, and only then does he finish. What does Cal get?"""
    file, has_read, may_go_on = ["old"], threading.Event(), threading.Event()

    def read_slowly():
        seen = file[0]
        has_read.set()
        may_go_on.wait(timeout=10)
        return seen

    ben = threading.Thread(target=cache.get, args=("a", read_slowly))
    ben.start()
    has_read.wait(timeout=10)
    file[0] = "new"                     # the commit
    cache.forget("a")
    may_go_on.set()
    ben.join(timeout=10)
    return cache.get("a", lambda: file[0])


def test_a_slow_reader_cannot_put_an_old_answer_back(cache, record_property):
    seen, with_the_fault = slow_reader(cache), slow_reader(PutsBack(cache.clock, 3))
    record_property("the next reader sees", seen)
    record_property("without the count of changes", with_the_fault)
    assert seen == "new"
    assert with_the_fault == "old"                                  # the fault, for five more seconds


def test_whoever_asks_after_a_commit_does_not_get_what_was_read_before_it(cache, record_property):
    """Cal arrives while Ben is still reading, and waits for his turn. He came after the commit."""
    file, has_read, may_go_on, got = ["old"], threading.Event(), threading.Event(), {}

    def read_slowly():
        seen = file[0]
        has_read.set()
        may_go_on.wait(timeout=10)
        return seen

    ben = threading.Thread(target=lambda: got.update(ben=cache.get("a", read_slowly)))
    cal = threading.Thread(target=lambda: got.update(cal=cache.get("a", lambda: file[0])))
    ben.start()
    has_read.wait(timeout=10)
    file[0] = "new"
    cache.forget("a")
    cal.start()
    cal.join(timeout=0.05)
    assert cal.is_alive()               # he is waiting
    may_go_on.set()
    ben.join(timeout=10), cal.join(timeout=10)
    record_property("the slow reader sees", got["ben"])
    record_property("the next reader sees", got["cal"])
    assert got == {"ben": "old", "cal": "new"}


def test_40_people_who_miss_at_once_make_one_answer(cache, eager, record_property):
    made = []

    def make():
        made.append(1)
        threading.Event().wait(0.02)
        return "answer"

    answers = at_once(*[lambda: cache.get("a", make)] * 40)
    record_property("people who got it", answers.count("answer"))
    record_property("times made", len(made))
    assert answers == ["answer"] * 40
    assert len(made) == 1


# --- the program with a cache, and beside it the program without one ---------------------------------------

@pytest.fixture
def programs(new_file):
    """Two programs on one file. Only the first has a cache, and only the first changes anything."""
    def make(kind=Cache, items=3):
        database = Database(new_file())
        with database.writing() as db:
            for id, name, area in [(OWNER, "Ana", "Ann Arbor, MI"), (BORROWER, "Benedetto", "Ann Arbor, MI"),
                                   (OTHER, "Calista", "Ypsilanti, MI"), (STRANGER, "Dee", "Ann Arbor, MI"),
                                   (FAR_STRANGER, "Eli", "Ypsilanti, MI")]:
                insert(db, "members", to_row(Member(id, name, f"{id}@example.com", area, "no:password")))
        apps = [build(database, TestClock(FRIDAY_10AM), counted_codes(74821), "op") for _ in range(2)]
        for app, kind in zip(apps, (kind, KeepsNothing)):
            recent = app.state.recent
            recent.pages, recent.searches = kind(app.state.catalog.clock, 1000), kind(app.state.catalog.clock, 1000)
        catalog = apps[0].state.catalog
        for n in range(items):
            more = {"general_area": "Ypsilanti, MI", "category": "Photography", "name": "Camera"} if n % 3 == 2 else {}
            with catalog.desk(catalog.list_item(OWNER, **DRILL | {"pickup_address": f"{n} Secret Street"} | more)) as desk:
                desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=30))
        return apps
    return make


def browser(app):
    """browser(app)(who, path) is the answer that this person gets. The operator's key goes along with every request."""
    from sessions import Sessions
    web, sessions = TestClient(app), Sessions(app.state.catalog.database, app.state.catalog.clock)
    cookies = {who: sessions.start(who) for who in PEOPLE}

    def get(who, path, query=None):
        answer = web.get(path, params=query, headers={"cookie": f"session={cookies[who]}", "authorization": "Bearer op"})
        if answer.status_code == 401:               # 14 days have passed in this test
            cookies[who] = sessions.start(who)
            return get(who, path, query)
        return answer.json()
    return get


@pytest.mark.parametrize("seed", range(4))
def test_every_cached_answer_was_true_less_than_5_seconds_ago_and_since_the_last_change(programs, seed, record_property):
    """Random commands and random waits. After each, a few people look, with the cache and without."""
    rng = random.Random(seed)
    cached, plain = programs()
    catalog, truth = cached.state.catalog, plain.state.catalog.clock
    ask, ask_file = browser(cached), browser(plain)
    paths = SEARCHES + [f"/api/items/{code}" for code in CODES]
    moments, old, made = [catalog.clock.now()], 0, 0        # the times since the last change
    oldest, private = timedelta(0), 0
    version = lambda: plain.state.catalog.database.connection.execute("PRAGMA data_version").fetchone()[0]
    seen = version()                                        # goes up when another connection changes the file
    for _ in range(250):
        if rng.random() < 0.5:
            catalog.clock.advance(rng.choice([SECOND, 2 * SECOND, 4 * SECOND, 5 * SECOND, timedelta(minutes=20),
                                              timedelta(hours=1), timedelta(hours=5)]))
            if rng.random() < 0.3:
                catalog.apply_deadlines()                   # the sweep
        else:
            try:
                with catalog.desk(rng.choice(CODES)) as desk:
                    rng.choice(list(ALL_COMMANDS.values()))(desk)
            except Refused:
                pass
        now = catalog.clock.now()
        moments = [m for m in moments if now < m + KEEP_FOR] if version() == seen else []
        moments, seen = [*moments, now], version()
        for who, path in [(rng.choice(PEOPLE), rng.choice(paths)) for _ in range(6)]:
            answer, possible = ask(who, path), []
            for moment in reversed(moments):
                truth.advance(moment - truth.now())
                possible.append(ask_file(who, path))
            assert answer in possible, (who, path)
            oldest = max(oldest, now - moments[-1 - possible.index(answer)])       # when it was true for the last time
            if path not in SEARCHES and saved_part(catalog, path[-7:], who):
                assert answer == possible[0]                # your own records are never old
            old += answer != possible[0]
            made += 1
        kept = repr([[e.answer for e in c.entries.values()] for c in vars(cached.state.recent).values()])
        found = re.findall(r"Secret Street|748\d\d|Benedetto|Calista|@example|'[RLCI]-\d|It fell|It was like that|Looked at it", kept)
        private += len(found)
        assert not found
    record_property("answers compared", made)
    record_property("of these not the newest", old)
    record_property("oldest answer in seconds", f"{oldest.total_seconds():g}")
    record_property("private words kept", private)
    assert 0 < old < made / 4               # some answers really were a few seconds old


def saved_part(catalog, code, who):
    desk = saved(catalog, code)
    return who == desk.item.owner_id or any(r.borrower_id == who for r in desk.reservations)


# --- one person's view never reaches another --------------------------------------------------------------

def private_words(programs):
    """Everybody opens the same page, the two sides first. What does a stranger read?"""
    cached, _ = programs()
    catalog, ask = cached.state.catalog, browser(cached)
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(8, 14), at(8, 17)).id)
    for who in (OWNER, BORROWER):
        assert "0 Secret Street" in str(ask(who, "/api/items/EQ-1001"))
    assert "74821" in str(ask(BORROWER, "/api/items/EQ-1001")) and "Benedetto" in str(ask(OWNER, "/api/items/EQ-1001"))
    stranger = str(ask(STRANGER, "/api/items/EQ-1001"))
    assert "0 Secret Street" in str(ask(OWNER, "/api/items/EQ-1001"))       # and after the stranger, still theirs
    assert [line["mine"] for who in (OWNER, STRANGER, OWNER) for line in ask(who, "/api/items")["lines"]] == [True] * 3 + [False] * 3 + [True] * 3
    return re.findall("Secret Street|74821|Benedetto|R-1", stranger)


def test_no_private_field_reaches_another_member(programs, record_property):
    found = private_words(programs)
    record_property("private words found", len(found))
    assert found == []


def test_that_test_notices_a_page_kept_for_the_wrong_person(programs, monkeypatch, record_property):
    monkeypatch.setattr(api, "STRANGER", OWNER)         # keep what the owner sees, and give it to everybody
    found = set(private_words(programs))
    record_property("private words found", ", ".join(sorted(found)))
    assert {"Secret Street", "Benedetto", "R-1"} <= found


# --- what it saves -----------------------------------------------------------------------------------------

def test_a_second_search_asks_nothing(programs, monkeypatch, record_property):
    """Whoever asks, and however they write it. People from another area get another order, so another answer."""
    cached, _ = programs()
    catalog, ask, opened, asked = cached.state.catalog, browser(cached), [], []
    look, search = catalog.look, Lists.search
    catalog.look = lambda code: opened.append(code) or look(code)
    monkeypatch.setattr(Lists, "search", lambda *given: asked.append(given[2]) or search(*given))
    after = []
    for who in PEOPLE:
        ask(who, "/api/items?name=drill"), ask(who, "/api/items?name=DRILL")
        after.append(len(asked))
    record_property("questions to the database by the first person", after[0])
    record_property("by the next four", after[-1] - after[0])
    record_property("items opened", len(opened))
    assert asked == ["ann arbor, mi", "ypsilanti, mi"] and opened == []         # and no search opens a desk
    for who in (STRANGER, FAR_STRANGER):
        ask(who, "/api/items/EQ-1001")
    assert opened == ["EQ-1001"]
    ask(OWNER, "/api/items/EQ-1001"), ask(OWNER, "/api/items/EQ-1001")
    assert opened == ["EQ-1001"] * 3                                # the owner's page is never kept


# --- your own changes, and everybody else's --------------------------------------------------------------

def test_changes_show_at_once(app, people, record_property):
    """In the demo the clock stands still, so nothing here can come from an answer that ran out."""
    ana, ben, cal = people
    page, search = "/api/items/EQ-1001", "/api/items?start=2027-01-09T14:00&end=2027-01-09T17:00"
    codes = lambda: [line["code"] for line in cal.web.get(search).json()["lines"]]
    assert codes() == ["EQ-1001"] and len(cal.get(page).json()["calendar"]) == 1
    ben.post(RESERVE, SLOT)
    ana.post(f"{RESERVE}/R-1/approve")
    assert codes() == [] and len(cal.get(page).json()["calendar"]) == 2
    shown = ["a confirmed reservation"]
    assert ben.get(page).json()["reservations"][0]["pickup_code"] == "4821"
    ana.post(f"{RESERVE}/R-1/cancel")
    assert codes() == ["EQ-1001"]
    shown.append("a cancellation")
    assert cal.get(page).json()["owner"]["name"] == "Ana"           # kept again, now with the old name
    ana.send("PATCH", "/api/me", {"name": "Anastasia", "general_area": "Ann Arbor, MI"})
    assert cal.get(page).json()["owner"]["name"] == "Anastasia"
    shown.append("a new name")
    ana.post("/api/items", {"name": "Drill 2", "category": "Power tools", "description": "x", "accessories": [],
                            "condition_notes": "x", "general_area": "x", "pickup_address": "x",
                            "time_zone": "America/Detroit"})
    assert "EQ-1003" in [line["code"] for line in cal.get("/api/items").json()["lines"]]
    record_property("shown at once", ", ".join([*shown, "a new item"]))
    kept = dict(app.state.recent.pages.entries)
    app.state.catalog.apply_deadlines()
    assert kept and app.state.recent.pages.entries == kept          # a sweep that changes nothing forgets nothing


def old_answers(app, record_property):
    """An owner numbers his changes. Nobody who asks after an answer to him may read a smaller number."""
    done, wrong, answers = [0], [], []
    with running(app) as address:
        ana, *readers = [Person(address, f"{n}@example.com") for n in ("ana", "cal", "cal", "cal", "cal")]

        def write():
            for n in range(1, 301):
                assert ana.send("PATCH", "/api/items/EQ-1001", {"condition_notes": str(n)}).status_code == 200
                done[0] = n
            done.append("end")

        def read(person):
            while len(done) == 1:
                for path in ("/api/items/EQ-1001", "/api/items?name=drill"):
                    least, seen = done[0], person.web.get(path).json()
                    answers.append(path)
                    notes = (seen["lines"][0] if "lines" in seen else seen)["condition_notes"]
                    if (0 if notes == "Good" else int(notes)) < least:
                        wrong.append((path, least, notes))

        at_once(write, *[lambda p=p: read(p) for p in readers])
    record_property("answers read", len(answers))
    record_property("old answers", len(wrong))
    return len(wrong)


def test_no_reader_gets_an_answer_from_before_a_finished_change(app, eager, record_property):
    assert old_answers(app, record_property) == 0


def test_that_test_notices_an_old_answer_put_back(app, eager, record_property):
    recent = app.state.recent
    recent.pages, recent.searches = PutsBack(recent.pages.clock, 1000), PutsBack(recent.pages.clock, 50)
    assert old_answers(app, record_property) > 0


# --- booking from an out-of-date result --------------------------------------------------------------------

def test_search_shows_a_slot_that_has_just_gone(programs, record_property):
    """The PRD's exception row. Cal's screen says that the drill is free. Ben was faster."""
    cached, _ = programs(NeverForgets)
    catalog, ask = cached.state.catalog, browser(cached)
    free_now = "/api/items?available_now=true"
    assert "EQ-1001" in str(ask(OTHER, free_now))
    with catalog.desk("EQ-1001") as desk:
        desk.borrow_now(BORROWER, at(8, 12))
    seen = [line["code"] for line in ask(OTHER, free_now)["lines"]]
    record_property("Cal still sees", ", ".join(seen))
    assert "EQ-1001" in seen                                            # out of date
    with pytest.raises(Refused, match="taken for part of that time") as refusal, catalog.desk("EQ-1001") as desk:
        desk.borrow_now(OTHER, at(8, 12))
    record_property("the answer", str(refusal.value))
    record_property("the next free time begins", f"{refusal.value.next_free[0].astimezone(FRIDAY_10AM.tzinfo):%H:%M}")
    assert refusal.value.next_free[0] == at(8, 12, 30)


def test_20_people_book_50_items_from_results_that_never_change(programs, record_property):
    """The worst cache there could be: it never hears of a change. Every booking is still right."""
    cached, _ = programs(NeverForgets, items=50)
    catalog, gate = cached.state.catalog, threading.Barrier(20)
    with catalog.database.writing() as db:
        for n in range(20):
            insert(db, "members", to_row(Member(f"M-{200 + n}", f"P{n}", f"p{n}@x", "x", "no:password")))
    free_now = "/api/items?available_now=true"
    with running(cached) as address:
        from sessions import Sessions
        people = [Person(address) for _ in range(20)]
        for n, person in enumerate(people):
            person.web.cookies.set("session", Sessions(catalog.database, catalog.clock).start(f"M-{200 + n}"))

        def shop(person):
            answers = []
            for n in range(50):
                gate.wait(timeout=60)
                results = every_page(person, free_now)
                assert len(results) == 50                   # it always says that everything is free
                answers.append(person.post(f"/api/items/{results[n]['code']}/reservations",
                                           {"kind": "Borrow now", "end": "2027-01-08T13:00"}))
            return answers

        answers = [a for one in at_once(*[lambda p=p: shop(p) for p in people]) for a in one]
    codes, refused = [a.status_code for a in answers], [a.json()["refused"] for a in answers if a.status_code == 409]
    with_next = sum("next free time is Fri, Jan 8, 2027, 1:30 PM" in sentence for sentence in refused)
    booked = [len(saved(catalog, code).reservations) for code in catalog.codes()]
    record_property("answered 200", codes.count(200))
    record_property("answered 409", codes.count(409))
    record_property("refusals with a next free time", with_next)
    record_property("most reservations of one item", max(booked))
    assert sorted(codes) == [200] * 50 + [409] * 950
    assert with_next == len(refused)
    assert booked == [1] * 50


def test_random_bookings_from_out_of_date_results_never_overlap(programs, eager, record_property):
    """Everyone looks once, before the first booking, and then books whatever that old result offers."""
    cached, _ = programs(NeverForgets)
    catalog, ask = cached.state.catalog, browser(cached)
    slots = [(day, hour, hours) for day in (9, 10) for hour in range(8, 18) for hours in (1, 2, 4)]
    path = "/api/items?start=2027-01-{0:02}T{1:02}:00&end=2027-01-{0:02}T{2:02}:00"
    results = {slot: ask(STRANGER, path.format(slot[0], slot[1], slot[1] + slot[2])) for slot in slots}
    said = []

    def shop(n):
        rng = random.Random(n)
        for day, hour, hours in rng.sample(slots, 20):
            for line in results[day, hour, hours]["lines"]:
                try:
                    with catalog.desk(line["code"]) as desk:
                        asked = desk.request_later(rng.choice([BORROWER, OTHER]), at(day, hour), at(day, hour + hours))
                    with catalog.desk(line["code"]) as desk:
                        said.append(desk.approve(OWNER, asked.id).state)
                except Refused:
                    said.append("refused")

    at_once(*[lambda n=n: shop(n) for n in range(6)])
    confirmed = overlapping = 0
    for code in CODES:
        booked = sorted((r for r in saved(catalog, code).reservations if r.state == "Confirmed"), key=lambda r: r.start)
        overlapping += sum(overlaps(a.start, a.blocked_until, b.start, b.blocked_until) for a, b in zip(booked, booked[1:]))
        confirmed += len(booked)
    record_property("confirmed", confirmed)
    record_property("refused", said.count("refused"))
    record_property("overlaps", overlapping)
    assert overlapping == 0
    assert said.count("Confirmed") == confirmed > 10 and said.count("refused") > 100


# --- the clock alone -----------------------------------------------------------------------------------------

def test_a_deadline_that_passes_is_seen_after_5_seconds_and_at_once_by_those_it_concerns(programs, record_property):
    """Ben's pickup window closes at 2:30 PM. Nothing is saved, no sweep runs, and the slot is free again."""
    cached, _ = programs()
    catalog, ask = cached.state.catalog, browser(cached)
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(8, 14), at(8, 17)).id)
    catalog.clock.advance(at(8, 14, 30) - SECOND - catalog.clock.now())
    taken = lambda who: any(row["what"] == "taken" for row in ask(who, "/api/items/EQ-1001")["calendar"])
    assert taken(STRANGER) and taken(BORROWER)
    catalog.clock.advance(SECOND)
    stranger, ben = taken(STRANGER), taken(BORROWER)
    catalog.clock.advance(4 * SECOND)                       # now what the stranger got is 5 seconds old
    later = taken(STRANGER)
    for name, seen in [("Ben at 0 seconds", ben), ("Cal at 0 seconds", stranger), ("Cal at 4 seconds", later)]:
        record_property(name, "taken" if seen else "free")
    assert stranger and not ben
    assert not later


def test_a_free_item_is_called_free_on_a_page_from_the_cache(programs, record_property):
    """The page counts from the "now" that came with it, which may be almost 5 seconds old. So it adds 10 seconds first."""
    cached, _ = programs()
    clock, ask = cached.state.catalog.clock, browser(cached)
    clock.advance(timedelta(seconds=57))
    ask(BORROWER, "/api/items/EQ-1001")
    clock.advance(4 * SECOND)                               # 10:01:01
    now = datetime.fromisoformat(ask(OTHER, "/api/items/EQ-1001")["now"])
    assert now == FRIDAY_10AM + timedelta(seconds=57)       # Cal got the page that was made for Ben

    def first_minute(after):                                # the rule of nowPeriod in app.js
        return datetime.fromtimestamp(math.ceil(after.timestamp() / 60) * 60, now.tzinfo)

    free = lambda start: ask(OTHER, f"/api/items/EQ-1001/free?start={start:%Y-%m-%dT%H:%M}&end=2027-01-08T12:00")["free"]
    without, asked = first_minute(now), first_minute(now + 10 * SECOND)
    answers = free(without), free(asked)
    record_property("the page says", f"{now:%H:%M:%S}, at {clock.now().astimezone(now.tzinfo):%H:%M:%S}")
    record_property("asked from", f"{asked:%H:%M}")
    record_property("the answer", "free" if answers[1] else "not free")
    record_property(f"from {without:%H:%M}, without the 10 seconds", "free" if answers[0] else "not free")
    assert (without, asked) == (at(8, 10, 1), at(8, 10, 2)) and answers == (False, True)
