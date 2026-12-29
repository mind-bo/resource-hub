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
from cache import KEEP_FOR, Recent
from clock import TestClock
from database import Unreachable
from helpers import ALL_COMMANDS, BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, counted_codes, saved, pass_on, views_on
from main import build
from models import Member, NotFound, Refused, overlaps
from read_views import ReadViews
from shared import Shared
from storage import insert, to_row
from test_api import RESERVE
from test_races import at_once
from web import SLOT, Person, MANY, cache_of, demo_app, every_page, made_from_events, running

SECOND = timedelta(seconds=1)
STRANGER, FAR_STRANGER = "M-104", "M-105"
SEARCHES = ["/api/items", "/api/items?name=dri", "/api/items?name=DRI", "/api/items?category=Photography",
            "/api/items?area=ypsi", "/api/items?available_now=true",
            "/api/items?available_now=true&end=2027-01-08T13:00",
            "/api/items?start=2027-01-09T14:00&end=2027-01-09T17:00"]
PEOPLE = [OWNER, BORROWER, OTHER, STRANGER, FAR_STRANGER]
CODES = ["EQ-1001", "EQ-1002", "EQ-1003"]


# --- three caches with a fault, to show that the tests would notice ----------------------------------

class Removes(Recent):
    """The usual way: one key without a version, and a change removes it. A slow reader can put an old answer back."""
    def _version(self, about):
        return "only"

    def item_changed(self, *codes):
        self.shared.redis.delete(*(f"page:{code}:only" for code in codes))

    def searches_changed(self):
        if keys := self.shared.redis.keys("search:*"):
            self.shared.redis.delete(*keys)


class NeverForgets(Recent):
    """Hears of no change, and does not look at any clock: its answers stay forever."""
    def _get(self, about, key, make):
        kept = self.__dict__.setdefault("kept", {})
        if key not in kept:
            kept[key] = make()
        return kept[key]


class KeepsNothing(Recent):
    """Not a fault: the program without a cache, to compare with."""
    def _get(self, about, key, make):
        return make()


# --- the cache alone -----------------------------------------------------------------------------------

@pytest.fixture
def cache(new_url):
    return Recent(Shared(cache_of(new_url())), TestClock(FRIDAY_10AM))


@pytest.fixture
def other(cache):
    """The cache of another copy. It shares nothing with the first but Redis."""
    host = cache.shared.redis.connection_pool.connection_kwargs
    return Recent(Shared(f"redis://{host['host']}:{host['port']}/{host['db']}"), cache.clock)


def never():
    raise AssertionError("it should still be kept")


def test_an_answer_is_made_once_for_all_copies_until_there_is_a_change(cache, other):
    assert cache.page("a", lambda: 1) == 1 and cache.page("a", never) == 1 and other.page("a", never) == 1
    cache.page("b", lambda: 10), cache.search(["drill"], lambda: [1])
    other.item_changed("a")
    assert cache.page("a", lambda: 2) == 2 and other.page("a", never) == 2
    assert cache.page("b", never) == 10                     # the page of another item stays
    assert cache.search(["drill"], never) == [1]            # and searches, for the views do not know of it yet
    other.searches_changed()
    assert cache.search(["drill"], lambda: [1, 2]) == [1, 2]    # every search goes


def test_nothing_and_an_empty_list_are_kept_too(cache):
    assert cache.page("a", lambda: []) == [] and cache.page("a", never) == []
    assert cache.page("b", lambda: None) is None and cache.page("b", never) is None


def test_an_answer_runs_out_by_the_clock_of_the_product(cache):
    cache.page("a", lambda: 1)
    cache.clock.advance(KEEP_FOR - SECOND)
    assert cache.page("a", never) == 1              # using it does not make it younger
    cache.clock.advance(SECOND)
    assert cache.page("a", lambda: 2) == 2


def test_an_answer_runs_out_in_redis_too_counted_from_the_moment_we_began_to_read(cache):
    """The clock of the test stands still, as the one of the demo does. Making the answer took a second."""
    began = time.monotonic()
    cache.page("a", lambda: time.sleep(1) or "old")
    while cache.page("a", lambda: "new") == "old":
        time.sleep(0.01)
    assert 3.9 < time.monotonic() - began < 4.2


def test_an_answer_that_took_too_long_is_not_kept(cache, monkeypatch):
    monkeypatch.setattr("cache.KEEP_FOR", timedelta(milliseconds=50))
    cache.page("a", lambda: time.sleep(0.1))
    assert not cache.shared.redis.keys("page:*")


def test_a_clock_that_is_set_back_does_not_make_answers_last_longer(cache):
    cache.page("a", lambda: 1)
    cache.clock.advance(-timedelta(hours=1))
    assert cache.page("a", lambda: 2) == 2


def test_everything_in_redis_has_an_end(cache):
    cache.page("a", lambda: 1), cache.search(["x"], lambda: [1]), cache.item_changed("b")
    redis = cache.shared.redis
    assert len(redis.keys()) == 5 and all(0 < redis.ttl(key) <= 60 for key in redis.keys())


def test_an_error_is_not_kept(cache):
    def missing():
        raise NotFound("There is no item EQ-9999.")
    for _ in range(2):
        with pytest.raises(NotFound):
            cache.page("EQ-9999", missing)
    assert cache.page("EQ-9999", lambda: "listed since") == "listed since"


def test_a_version_that_was_thrown_out_never_comes_back(cache):
    """Redis may throw anything out when it is full. A count from 1 would then find what was kept under 1 before."""
    cache.item_changed("a")
    cache.page("a", lambda: "old")
    cache.shared.redis.delete("version:a")
    assert cache.page("a", lambda: "new") == "new"
    assert len(cache.shared.redis.keys("page:a:*")) == 2           # the old one is there, and nobody finds it


@pytest.mark.parametrize("rubbish", ["", "{", "7", "[]", "{}", '{"made_at": "soon", "answer": 1}', '{"made_at": "2027-01-08", "answer": 1}'])
def test_what_we_did_not_write_counts_as_nothing(cache, rubbish):
    cache.page("a", lambda: 1)
    [key] = cache.shared.redis.keys("page:*")
    cache.shared.redis.set(key, rubbish)
    assert cache.page("a", lambda: 2) == 2


def test_a_change_that_redis_never_heard_of_shows_after_4_seconds(cache, other):
    """The copy was killed between the commit and the new version, or its line to Redis was cut."""
    truth, began = ["old"], time.monotonic()
    other.page("a", lambda: truth[0])
    truth[0] = "new"                    # the commit, and then nothing
    while other.page("a", lambda: truth[0]) == "old":
        time.sleep(0.01)
    assert 3.5 < time.monotonic() - began < 4.2


# --- a slow reader, a commit, and many at once ----------------------------------------------------------

def slow_reader(ben_at, ana_at):
    """Ben begins to read the database. A commit comes at another copy, and only then does he finish. What does Cal get?"""
    truth, has_read, may_go_on = ["old"], threading.Event(), threading.Event()

    def read_slowly():
        seen = truth[0]
        has_read.set()
        may_go_on.wait(timeout=10)
        return seen

    ben = threading.Thread(target=ben_at.page, args=("a", read_slowly))
    ben.start()
    has_read.wait(timeout=10)
    truth[0] = "new"                    # the commit
    ana_at.item_changed("a")
    may_go_on.set()
    ben.join(timeout=10)
    return ben_at.page("a", lambda: truth[0])


def test_a_slow_reader_cannot_put_an_old_answer_back(cache, other, record_property):
    seen = slow_reader(cache, other)
    cache.__class__ = other.__class__ = Removes
    with_the_fault = slow_reader(cache, other)
    record_property("the next reader gets", seen)
    record_property("with one key that a change removes", with_the_fault)
    assert seen == "new"
    assert with_the_fault == "old"                                  # the fault, for four more seconds


def test_whoever_asks_after_a_commit_does_not_get_what_was_read_before_it(cache, other, record_property):
    """Cal arrives while Ben is still reading. He came after the commit, so he does not wait for Ben's answer."""
    has_read, may_go_on, got = threading.Event(), threading.Event(), {}

    def read_slowly():
        has_read.set()
        may_go_on.wait(timeout=10)
        return "old"

    ben = threading.Thread(target=lambda: got.update(ben=cache.page("a", read_slowly)))
    ben.start()
    has_read.wait(timeout=10)
    other.item_changed("a")
    assert other.page("a", lambda: "new") == "new"
    may_go_on.set()
    ben.join(timeout=10)
    record_property("the slow reader sees", got["ben"])
    record_property("the next reader sees", cache.page("a", never))
    assert got == {"ben": "old"} and cache.page("a", never) == "new"


def test_random_readers_and_writers_on_three_copies(cache, other, eager):
    """A number goes up. Nobody who asks after a change was answered may read a smaller one."""
    copies = [cache, other, Recent(cache.shared, cache.clock)]

    def old_answers():
        number, done, wrong, over = [0], [0], [], time.monotonic() + 1.5

        def write():
            while time.monotonic() < over:
                number[0] += 1
                random.choice(copies).item_changed("a")
                done[0] = number[0]

        def make():
            seen = number[0]
            time.sleep(random.random() / 500)
            return seen

        def read():
            while time.monotonic() < over:
                least = done[0]
                if random.choice(copies).page("a", make) < least:
                    wrong.append(least)
        at_once(write, *[read] * 8)
        return len(wrong)

    assert old_answers() == 0
    for copy in copies:
        copy.__class__ = Removes
    assert old_answers() > 0


def test_120_people_who_miss_at_once_at_3_copies_make_3_answers_at_most(cache, other, eager, record_property):
    made, copies = [], [cache, other, Recent(cache.shared, cache.clock)]

    def make():
        made.append(1)
        threading.Event().wait(0.1)
        return "answer"

    answers = at_once(*[lambda copy=copy: copy.page("a", make) for copy in copies * 40])
    record_property("people who got it", answers.count("answer"))
    record_property("times made", len(made))
    assert answers == ["answer"] * 120
    assert 1 <= len(made) <= 3


# --- the program with a cache, and beside it the program without one ---------------------------------------

@pytest.fixture
def programs(new_database):
    """Two programs on one database. Only the first has a cache, and only the first changes anything."""
    def make(kind=Recent, items=3):
        shards = new_database()
        with shards.people.writing() as db:
            for id, name, area in [(OWNER, "Ana", "Ann Arbor, MI"), (BORROWER, "Benedetto", "Ann Arbor, MI"),
                                   (OTHER, "Calista", "Ypsilanti, MI"), (STRANGER, "Dee", "Ann Arbor, MI"),
                                   (FAR_STRANGER, "Eli", "Ypsilanti, MI")]:
                insert(db, "members", to_row(Member(id, name, f"{id}@example.com", area, "no:password")))
        clocks = [TestClock(FRIDAY_10AM), TestClock(FRIDAY_10AM)]
        apps = [build(shards, views_on(shards, clock), clock, counted_codes(74821), "op", cache_url=cache_of(shards.people.url), most_requests=MANY) for clock in clocks]
        for app, kind in zip(apps, (kind, KeepsNothing)):
            app.state.recent.__class__ = kind
        catalog = apps[0].state.catalog
        for n in range(items):
            more = {"general_area": "Ypsilanti, MI", "category": "Photography", "name": "Camera"} if n % 3 == 2 else {}
            with catalog.desk(catalog.list_item(OWNER, **DRILL | {"pickup_address": f"{n} Secret Street"} | more)) as desk:
                desk.add_window(OWNER, FRIDAY_10AM, FRIDAY_10AM + timedelta(days=30))
        pass_on(catalog)
        return apps
    return make


def browser(app):
    """browser(app)(who, path) is the answer that this person gets. The operator's key goes along with every request."""
    from sessions import Sessions
    web, sessions = TestClient(app), Sessions(app.state.catalog.shards.people, app.state.catalog.clock)
    cookies = {who: sessions.start(who) for who in PEOPLE}

    def get(who, path, query=None):
        if made_from_events(path):                              # a moment has passed since the last change
            pass_on(app.state.catalog)
        answer = web.get(path, params=query, headers={"cookie": f"session={cookies[who]}", "authorization": "Bearer op"})
        if answer.status_code == 401:               # 14 days have passed in this test
            cookies[who] = sessions.start(who)
            return get(who, path, query)
        return answer.json()
    return get


@pytest.mark.parametrize("seed", range(4))
def test_every_cached_answer_was_true_less_than_4_seconds_ago(programs, seed, record_property):
    """Random commands and random waits. After each, a few people look, with the cache and without."""
    rng = random.Random(seed)
    cached, plain = programs()
    catalog, truth = cached.state.catalog, plain.state.catalog.clock
    ask, ask_file = browser(cached), browser(plain)
    plain.state.lists.history.count = away                      # so its searches come from the shards
    paths = SEARCHES + [f"/api/items/{code}" for code in CODES]
    moments, old, made = [catalog.clock.now()], 0, 0        # the times of the last 4 seconds
    oldest, private, entries = timedelta(0), 0, 0
    for _ in range(250):
        if rng.random() < 0.5:
            catalog.clock.advance(rng.choice([SECOND, 2 * SECOND, 3 * SECOND, 4 * SECOND, timedelta(minutes=20),
                                              timedelta(hours=1), timedelta(hours=5)]))
            if rng.random() < 0.3:
                catalog.apply_deadlines()                   # the workers
        else:
            try:
                with catalog.desk(rng.choice(CODES)) as desk:
                    rng.choice(list(ALL_COMMANDS.values()))(desk)
            except Refused:
                pass
        now = catalog.clock.now()
        moments = [*(m for m in moments if now < m + KEEP_FOR), now]
        for who, path in [(rng.choice(PEOPLE), rng.choice(paths)) for _ in range(6)]:
            if path in SEARCHES:
                catalog.apply_deadlines()                       # the views know of a deadline when a worker has saved it
            answer, possible = ask(who, path), []
            for line in answer["lines"] if path in SEARCHES else []:
                line.pop("calendar", None)                      # the seven days: the other copy asks the shards, and they do not give them
            for moment in reversed(moments):
                truth.advance(moment - truth.now())
                possible.append(ask_file(who, path))
            assert answer in possible, (who, path)
            oldest = max(oldest, now - moments[-1 - possible.index(answer)])       # when it was true for the last time
            if path not in SEARCHES and saved_part(catalog, path[-7:], who):
                assert answer == possible[0]                # your own records are never old
            old += answer != possible[0]
            made += 1
        redis = cached.state.recent.shared.redis
        kept = "".join(filter(None, redis.mget(keys))) if (keys := redis.keys()) else ""
        found = re.findall(r'Secret Street|\b748\d\d\b|Benedetto|Calista|@example|"[RLCI]-\d|It fell|It was like that|Looked at it', kept)
        entries, private = entries + len(keys), private + len(found)
        assert not found
    record_property("answers compared", made)
    record_property("of these not the newest", old)
    record_property("oldest answer in seconds", f"{oldest.total_seconds():g}")
    record_property("entries searched", entries)
    record_property("private words found", private)
    assert 0 < old < made / 4               # some answers really were a few seconds old


def away(*_):
    raise Unreachable("views")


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
    look, search = catalog.look, ReadViews.search
    catalog.look = lambda code: opened.append(code) or look(code)
    monkeypatch.setattr(ReadViews, "search", lambda *given: asked.append(given[2]) or search(*given))
    after = []
    for who in PEOPLE:
        ask(who, "/api/items?name=drill"), ask(who, "/api/items?name=DRILL")
        after.append(len(asked))
    record_property("questions to the database by the first person", after[0])
    record_property("by the next four", after[-1] - after[0])
    record_property("items opened", len(opened))
    assert asked == ["ann arbor, mi", "ypsilanti, mi"] and opened == []     # and no search opens a desk
    for who in (STRANGER, FAR_STRANGER):
        ask(who, "/api/items/EQ-1001")
    assert opened == ["EQ-1001"]
    ask(OWNER, "/api/items/EQ-1001"), ask(OWNER, "/api/items/EQ-1001")
    assert opened == ["EQ-1001"] * 3                                # the owner's page is never kept


# --- your own changes, and everybody else's --------------------------------------------------------------

def test_changes_show_as_soon_as_the_builder_has_them(app, people, record_property):
    """In the demo the clock stands still, so nothing here can come from an answer that ran out."""
    ana, ben, cal = people
    page, search = "/api/items/EQ-1001", "/api/items?start=2027-01-09T14:00&end=2027-01-09T17:00"
    codes = lambda: [line["code"] for line in cal.get(search).json()["lines"]]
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
    redis = app.state.recent.shared.redis
    versions = lambda: {key: redis.get(key) for key in redis.keys("version:*")}
    before = versions()
    app.state.catalog.apply_deadlines()
    assert before and versions() == before                          # where nothing changed, nothing is forgotten


def old_answers(new_url, record_property, kind=Recent):
    """An owner numbers his changes. Nobody who asks after an answer to him may read a smaller number on the page of the item,
    and nobody who searches after the builder has it."""
    page, search, wrong, answers, url = "/api/items/EQ-1001", "/api/items?name=drill", [], [], new_url()
    done, over = {page: 0, search: 0}, threading.Event()
    a, b = apps = [demo_app(url) for _ in range(2)]
    for app in apps:
        app.state.recent.__class__ = kind
        app.state.catalog.recent = app.state.recent
    pass_on(a.state.catalog)
    with running(a) as here, running(b) as there:
        ana, *readers = [Person(address, f"{n}@example.com") for n, address in [("ana", here), *[("cal", here), ("cal", there)] * 2]]

        def write():
            for n in range(1, 301):
                assert ana.send("PATCH", "/api/items/EQ-1001", {"condition_notes": str(n)}).status_code == 200
                done[page] = n
                pass_on(a.state.catalog)
                done[search] = n
            over.set()

        def read(person):
            while not over.is_set():
                for path in (page, search):
                    least, seen = done[path], person.web.get(path).json()
                    answers.append(path)
                    notes = (seen["lines"][0] if "lines" in seen else seen)["condition_notes"]
                    if (0 if notes == "Good" else int(notes)) < least:
                        wrong.append((path, least, notes))

        at_once(write, *[lambda p=p: read(p) for p in readers])
    record_property("reads", len(answers))
    record_property("older ones", len(wrong))
    return len(wrong)


def test_no_reader_at_any_copy_gets_an_answer_from_before_a_finished_change(new_url, eager, record_property):
    assert old_answers(new_url, record_property) == 0


def test_that_test_notices_an_old_answer_put_back(new_url, eager, record_property):
    assert old_answers(new_url, record_property, Removes) > 0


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
    with catalog.shards.people.writing() as db:
        for n in range(20):
            insert(db, "members", to_row(Member(f"M-{200 + n}", f"P{n}", f"p{n}@x", "x", "no:password")))
    free_now = "/api/items?available_now=true"
    with running(cached) as address:
        from sessions import Sessions
        people = [Person(address) for _ in range(20)]
        for n, person in enumerate(people):
            person.web.cookies.set("session", Sessions(catalog.shards.people, catalog.clock).start(f"M-{200 + n}"))

        def shop(person):
            answers = []
            for n in range(50):
                gate.wait(timeout=60)                       # all have asked. Whoever got it gives it back, for a member can have only three
                if answers and answers[-1].status_code == 200:
                    person.post(f"/api/items/{results[n - 1]['code']}/reservations/R-1/cancel")
                if gate.wait(timeout=60) == 0:              # one of them, for all: whose own change is on its way gets no old answer
                    pass_on(catalog)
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

def test_a_deadline_that_passes_is_seen_after_4_seconds_and_at_once_by_those_it_concerns(programs, record_property):
    """Ben's pickup window closes at 2:30 PM. Nothing is saved, no worker runs, and the slot is free again."""
    cached, _ = programs()
    catalog, ask = cached.state.catalog, browser(cached)
    with catalog.desk("EQ-1001") as desk:
        desk.approve(OWNER, desk.request_later(BORROWER, at(8, 14), at(8, 17)).id)
    catalog.clock.advance(at(8, 14, 30) - SECOND - catalog.clock.now())
    taken = lambda who: any(row["what"] == "taken" for row in ask(who, "/api/items/EQ-1001")["calendar"])
    assert taken(STRANGER) and taken(BORROWER)
    catalog.clock.advance(SECOND)
    stranger, ben = taken(STRANGER), taken(BORROWER)
    catalog.clock.advance(3 * SECOND)                       # now what the stranger got is 4 seconds old
    later = taken(STRANGER)
    for name, seen in [("Ben at 0 seconds", ben), ("Cal at 0 seconds", stranger), ("Cal at 3 seconds", later)]:
        record_property(name, "taken" if seen else "free")
    assert stranger and not ben
    assert not later


def test_a_free_item_is_called_free_on_a_page_from_the_cache(programs, record_property):
    """The page counts from the "now" that came with it, which may be almost 4 seconds old. So it adds 10 seconds first."""
    cached, _ = programs()
    clock, ask = cached.state.catalog.clock, browser(cached)
    clock.advance(timedelta(seconds=58))
    ask(BORROWER, "/api/items/EQ-1001")
    clock.advance(3 * SECOND)                               # 10:01:01
    now = datetime.fromisoformat(ask(OTHER, "/api/items/EQ-1001")["now"])
    assert now == FRIDAY_10AM + timedelta(seconds=58)       # Cal got the page that was made for Ben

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
