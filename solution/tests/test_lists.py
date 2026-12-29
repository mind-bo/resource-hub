"""FR-11: long lists, page by page. The same answers as opening every desk, and no repeats or gaps."""
import json
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import lists
from clock import TestClock
from helpers import ALL_COMMANDS, BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, counted_codes, in_shards, pass_on, views_on
from lists import Filters
from main import build
from models import Category, Member, Refused
from storage import insert, rows_of, to_row
from test_cache import browser
from truth import Truth

DETROIT, CHICAGO, PHOENIX = (ZoneInfo(f"America/{name}") for name in ("Detroit", "Chicago", "Phoenix"))
AREAS = ["Ann Arbor, MI", "ANN ARBOR, mi", "Chicago, IL", "Großstraße"]
NAMES = ["Cordless drill", "DRILL press", "Tent", "Äpfelpflücker", "Straßenkreide"]
PEOPLE = [OWNER, BORROWER, OTHER]
HOUR, MINUTE, TICK = timedelta(hours=1), timedelta(minutes=1), timedelta(microseconds=1)


@pytest.fixture
def world(new_database):
    """A program without the web around it, and beside it the slow way that opens every desk."""
    def make(items=5, start=FRIDAY_10AM, page=2):
        lists.PAGE = page
        shards = new_database()
        with shards.people.writing() as db:
            for id, name, area in [(OWNER, "Ana", AREAS[0]), (BORROWER, "Ben", AREAS[2]), (OTHER, "Cal", AREAS[3]),
                                   ("M-104", "Dee", AREAS[0]), ("M-105", "Eli", AREAS[0])]:
                insert(db, "members", to_row(Member(id, name, f"{id}@example.com", area, "no:password")))
        clock = TestClock(start)
        app = build(shards, views_on(shards, clock), clock, counted_codes(4821), "op")
        dice, catalog = random.Random(items), app.state.catalog
        for n in range(items):
            list_one(catalog, dice)
        return app, catalog, Truth(catalog, app.state.members)
    usual = lists.PAGE
    yield make
    lists.PAGE = usual


def list_one(catalog, dice) -> str:
    code = catalog.list_item(OWNER, **DRILL | {"name": dice.choice(NAMES), "general_area": dice.choice(AREAS),
                                               "time_zone": dice.choice([DETROIT, CHICAGO, PHOENIX]),
                                               "category": dice.choice([Category.POWER_TOOLS, Category.CAMPING])})
    now = catalog.clock.now()
    with catalog.desk(code) as desk:
        desk.add_window(OWNER, now, now + timedelta(days=300))
    return code


MORE = {
    "window": lambda d, dice: d.add_window(OWNER, *period(d, dice), weeks=dice.choice([1, 3])),
    "block": lambda d, dice: d.add_block(OWNER, *period(d, dice)),
    "remove": lambda d, dice: d.remove_period(OWNER, dice.choice(d.availability).id if d.availability else "W-1"),
    "rename": lambda d, dice: d.edit(OWNER, name=dice.choice(NAMES)),
    "move": lambda d, dice: d.edit(OWNER, general_area=dice.choice(AREAS)),
    "request": lambda d, dice: d.request_later(dice.choice([BORROWER, OTHER]), *period(d, dice)),
    "approve one": lambda d, dice: d.approve(OWNER, dice.choice(d.reservations).id if d.reservations else "R-1"),
}


def period(desk, dice):
    start = desk.clock.now().replace(second=0, microsecond=0) + dice.randint(-2, 60) * timedelta(minutes=30)
    return start, start + dice.choice([2, 3, 5, 48, 200]) * timedelta(minutes=30)


def next_step(desk, dice) -> str:
    """What might come next for this item. Some things are left undone for days, so that deadlines pass."""
    loan, states = desk.open_loan, {r.state for r in desk.reservations}
    if desk.item.state == "Missing":
        return dice.choice(["found", "settle back", *["-"] * 6])
    if desk.item.state == "Maintenance":
        return dice.choice(["repaired", "-"])
    if loan:
        return dice.choice(["claim", "claim", "damage by borrower", "acknowledge", *["-"] * 3]
                           if loan.state == "Active" else ["acknowledge", *["-"] * 7])
    if desk.item.state == "Awaiting inspection":
        return dice.choice(["pass", "pass", "fail", "damage", "request", "-", "-"])
    if "Confirmed" in states:
        return dice.choice(["handover", "handover", "missing", "-"])
    return dice.choice(["approve", "borrow", "request", "request by another", "request by another"])


def something_happens(catalog, dice) -> None:
    with catalog.desk(dice.choice(catalog.codes())) as desk:
        try:
            match dice.random():
                case luck if luck < 0.3:
                    MORE[dice.choice(list(MORE))](desk, dice)
                case luck if luck < 0.4:
                    ALL_COMMANDS[dice.choice(list(ALL_COMMANDS))](desk)
                case _:
                    ALL_COMMANDS.get(next_step(desk, dice), lambda desk: None)(desk)
        except Refused:
            pass


def time_passes(catalog, dice) -> None:
    """Often to the very moment of a deadline, or to just before it. No worker is there."""
    now = catalog.clock.now()
    deadlines = [row["due"] for row in in_shards(catalog, "SELECT due FROM jobs WHERE kind = 'look' AND due > %s ORDER BY due, item_id", [now])]
    if deadlines and dice.random() < 0.5:
        catalog.clock.advance(dice.choice(deadlines) - now - dice.choice([TICK, 0 * TICK]))
    else:
        catalog.clock.advance(dice.choice([0, 1, 20, 60, 300, 1000]) * MINUTE)


def any_filters(catalog, dice) -> Filters:
    """Every filter of FR-09, alone and together."""
    some = lambda choices: dice.choice(choices) if dice.random() < 0.3 else None
    start = end = None
    if dice.random() < 0.6:
        start = catalog.clock.now().astimezone(CHICAGO).replace(tzinfo=None, second=0, microsecond=0) + dice.randint(
            -3, 200) * timedelta(minutes=30)
        end = start + dice.choice([-1, 0, 1, 2, 6, 60]) * timedelta(minutes=30)
        booked = in_shards(catalog, 'SELECT "start", blocked_until FROM reservations'
                                    " WHERE state = 'Confirmed' ORDER BY pickup_code DESC LIMIT 1")
        if booked and dice.random() < 0.4:              # right before a reservation, or right after its buffer
            before, after = (t.astimezone(CHICAGO).replace(tzinfo=None) for t in booked[0].values())
            start, end = dice.choice([(before - HOUR, before), (before - 2 * HOUR, before - HOUR / 2),
                                      (after, after + HOUR), (after - MINUTE, after + HOUR)])
    return Filters((some(["dri", "DRILL", "ä", "STRASSE", "%", "zz"]) or "").casefold(),
                   some([Category.POWER_TOOLS, Category.CAMPING, Category.SPORTS]),
                   (some(["ann", "GROSS", "il", ", "]) or "").casefold(), start, end, dice.random() < 0.4)


def as_query(filters, after=None) -> dict:
    given = {name: value for name, value in vars(filters).items() if value} | ({"after": after} if after else {})
    return {name: value.isoformat() if isinstance(value, datetime) else value for name, value in given.items()}


def who_answers(app, catalog, dice) -> None:
    """The views or, as if they were being made, the shards. The views know of a deadline when a worker and the builder have done their part."""
    ready = dice.random() < 0.5
    app.state.lists.views.now_complete(ready)
    if ready:
        catalog.apply_deadlines()
        pass_on(catalog)


def compare(app, catalog, truth, dice, steps) -> dict[str, int]:
    """Random commands and random waits. After each, every list says what the desks say, whoever answers. Counts the lines."""
    ask, seen = pager(app), {}
    for _ in range(steps):
        (time_passes if dice.random() < 0.4 else something_happens)(catalog, dice)
        who_answers(app, catalog, dice)
        who = dice.choice(PEOPLE)
        near = app.state.members.get(who).general_area.casefold()
        for _ in range(4):
            filters = any_filters(catalog, dice)
            right = truth.search(filters, near)
            kind = "now" if filters.available_now else "time" if filters.start else "no time"
            shown = ask(who, "/api/items", as_query(filters))
            for line in shown:
                line.pop("calendar", None)      # the seven days come from the views only. See test_views.py
            assert shown == [
                line | {"mine": who == OWNER} for line in right], (filters, catalog.clock.now())
            seen[kind] = seen.get(kind, 0) + len(right)
        path, right = dice.choice([
            ("/api/borrowing", truth.borrowing), ("/api/equipment", truth.equipment), ("/api/requests", truth.requests),
            ("/api/disputes", lambda who: truth.disputes()), ("/api/past", truth.past), ("/api/activity", truth.activity),
            ("/api/items/EQ-1002/activity", lambda who: truth.activity(who, "EQ-1002"))])
        right = right(who)                          # first, because the lists of one member save what is due
        assert ask(who, path) == right, (path, who)
        seen[path] = seen.get(path, 0) + len(right)
    return seen


def pager(app):
    """ask(who, path, query) walks to the last page and returns all lines."""
    get = browser(app)

    def ask(who, path, query={}) -> list:
        lines, after = [], None
        while True:
            page = get(who, path, query | ({"after": after} if after else {}))
            if isinstance(page, list):
                return page                                 # one of the short lists
            assert "lines" in page, (page, path, query, after)
            assert len(page["lines"]) == lists.PAGE or page["next"] is None
            lines, after = lines + page["lines"], page["next"]
            if after is None:
                return lines
    return ask


# --- the same answers as opening every desk ---------------------------------------------------------

@pytest.mark.parametrize("seed", range(8))
def test_every_list_says_what_the_desks_say_at_any_moment(world, seed, record_property):
    seen = compare(*world(), random.Random(seed), steps=200)
    names = {"now": "available now", "time": "a search by time", "no time": "a search without a time"}
    record_property("lines compared", ", ".join(f"{names.get(kind, kind)}: {seen[kind]:,}" for kind in sorted(seen)))
    record_property("different", 0)
    assert min(seen["now"], seen["time"], seen["no time"], seen["/api/activity"], seen["/api/past"]) > 50, seen


@pytest.mark.parametrize("rule, without", [
    ("AND (state = 'Fulfilled' OR pickup_deadline > %(now)s)", ""),            # a missed pickup that is not saved yet
    ("AND return_claimed_at <= %(claimed_by)s", "AND FALSE"),                  # 48 hours without an answer, not saved yet
    ("AND a.\"start\" < asked.\"end\" AND asked.\"start\" < a.\"end\"", "AND FALSE"),               # owner blocks
    ("asked.blocked_until AND", "asked.\"end\" AND"),                       # the buffer after the new borrowing
    ("AND outcome IS NULL", "AND FALSE")])                                  # open damage reports
def test_that_test_notices_a_missing_rule(world, monkeypatch, rule, without, record_property):
    assert (lists.SEARCH + lists.FREE).count(rule) == 1
    monkeypatch.setattr(lists, "SEARCH", lists.SEARCH.replace(rule, without))
    monkeypatch.setattr(lists, "FREE", lists.FREE.replace(rule, without))
    with pytest.raises(AssertionError):
        for seed in range(8):
            compare(*world(), random.Random(seed), steps=200)
    record_property("noticed", f"in run {seed + 1} of 8")


def test_a_time_that_the_clocks_skip_somewhere(world):
    """On March 14, 2027, 2:30 AM does not exist in Detroit. In Phoenix it does."""
    app, catalog, truth = world(12, start=datetime(2027, 3, 13, 10, tzinfo=DETROIT))
    filters = Filters(start=datetime(2027, 3, 14, 2, 30), end=datetime(2027, 3, 14, 4))
    found = pager(app)(OWNER, "/api/items", as_query(filters))
    assert {line["time_zone"] for line in found} == {"America/Phoenix"}
    assert len(found) == len(truth.search(filters, "ann arbor, mi")) > 0


# --- no repeats or gaps -------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(12))
def test_a_walk_while_the_list_changes(world, seed, record_property):
    """An item that stays in the list, and in its place, is shown exactly once. Every other one at most once,
    unless its owner moves it to another area on the way. And whatever is shown was right when its page was read."""
    dice, (app, catalog, truth) = random.Random(seed), world(20, page=3)
    get, count = browser(app), dict.fromkeys(("walks", "shown once", "repeated", "missing"), 0)      # of items that stayed in their place
    for _ in range(12):
        count["walks"] += 1
        who = dice.choice(PEOPLE)
        near = app.state.members.get(who).general_area.casefold()
        filters = Filters() if dice.random() < 0.3 else any_filters(catalog, dice)
        place = lambda line: (line["general_area"].casefold() != near, int(line["code"][3:]))
        moments, shown, after = [], [], None                # moments: at each one, the place of every item in the list
        while True:
            for _ in range(dice.randint(0, 4)):
                match dice.random():
                    case luck if luck < 0.3: list_one(catalog, dice)
                    case luck if luck < 0.4: time_passes(catalog, dice)
                    case _: something_happens(catalog, dice)
                if moments:                                 # the walk begins with its first page
                    moments.append({line["code"]: place(line) for line in truth.search(filters, near)})
            who_answers(app, catalog, dice)
            page = get(who, "/api/items", as_query(filters, after))
            moments.append({line["code"]: place(line) for line in truth.search(filters, near)})
            assert all(place(line) == moments[-1][line["code"]] for line in page["lines"])
            shown += [line["code"] for line in page["lines"]]
            if (after := page["next"]) is None:
                break
        everything = {code for moment in moments for code in moment}
        for code in everything:
            places = {moment.get(code) for moment in moments}
            if places == {moments[0].get(code)}:
                times = shown.count(code)
                count["shown once" if times == 1 else "repeated" if times else "missing"] += 1
                assert shown.count(code) == 1               # it never left the list, and never moved in it
            elif len(places - {None}) == 1:
                assert shown.count(code) <= 1               # it left or came, and may be shown or not
            # or it moved, and may be shown once, twice or not at all: see the next test
        assert set(shown) <= everything
    for what, number in count.items():
        record_property(what, number)


def test_the_one_way_to_see_an_item_twice(world, record_property):
    """Ana moves her drill from the reader's area to another one, after the reader has passed it."""
    app, catalog, _ = world(0, page=1)
    for area in ("Ann Arbor, MI", "Ann Arbor, MI", "Chicago, IL"):
        catalog.list_item(OWNER, **DRILL | {"general_area": area})
    get, codes, after = browser(app), [], None
    for n in range(4):
        page = get("M-104", "/api/items", {"after": after} if after else {})
        codes, after = codes + [line["code"] for line in page["lines"]], page["next"]
        if n == 0:
            with catalog.desk("EQ-1001") as desk:
                desk.edit(OWNER, general_area="Chicago, IL")
    record_property("the codes in order", ", ".join(codes))
    assert codes == ["EQ-1001", "EQ-1002", "EQ-1001", "EQ-1003"]


def test_page_numbers_repeat_and_skip(world, record_property):
    """The fault that a place cures: a new item near the reader pushes a line onto the next page."""
    app, catalog, _ = world(0, page=2)
    for area in ("Ann Arbor, MI", "Chicago, IL", "Chicago, IL", "Chicago, IL"):
        catalog.list_item(OWNER, **DRILL | {"general_area": area})
    number = lambda page: [row["display_code"] for row in sorted(in_shards(
        catalog, "SELECT id, display_code, area_folded <> 'ann arbor, mi' AS far FROM items WHERE state <> 'Retired'"),
        key=lambda row: (row["far"], row["id"]))][2 * page:2 * page + 2]
    get = browser(app)
    first = get("M-104", "/api/items", {})
    assert number(0) == [line["code"] for line in first["lines"]] == ["EQ-1001", "EQ-1002"]
    catalog.list_item(OWNER, **DRILL)                                   # EQ-1005, near
    record_property("page 1", ", ".join(line["code"] for line in first["lines"]))
    record_property("page 2 by number, after a new item near the reader", ", ".join(number(1)))
    assert number(1) == ["EQ-1002", "EQ-1003"]                          # EQ-1002 again
    with catalog.desk("EQ-1001") as desk, pytest.raises(Refused, match="no loan"):
        desk.acknowledge_return(OWNER)
    for code in ("EQ-1001", "EQ-1005"):
        with catalog.desk(code) as desk:
            desk.retire(OWNER)
    record_property("page 2 by number, after two near the reader are retired", ", ".join(number(1)))
    assert number(1) == ["EQ-1004"]                                     # and EQ-1003 was never shown
    rest = get("M-104", "/api/items", {"after": first["next"]})
    record_property("page 2 by place", ", ".join(line["code"] for line in rest["lines"]))
    assert [line["code"] for line in rest["lines"]] == ["EQ-1003", "EQ-1004"] and rest["next"] is None


@pytest.mark.parametrize("path", ["/api/equipment", "/api/notifications", "/api/activity", "/api/past",
                                  "/api/items/EQ-1001/activity"])
def test_new_lines_on_top_do_not_disturb_a_walk(world, path, record_property):
    """These lists begin with the newest. What is added during the walk stands above the place we are at."""
    app, catalog, _ = world(3, page=3)
    get, dice = browser(app), random.Random(1)

    def one_more():
        with catalog.desk("EQ-1001") as desk:
            r = desk.borrow_now(BORROWER, catalog.clock.now() + timedelta(hours=1))
            desk.cancel(OWNER, r.id)
        list_one(catalog, dice)
        catalog.clock.advance(MINUTE)

    for _ in range(12):
        one_more()
    before = pager(app)(OWNER, path)
    walked, after = [], None
    while True:
        page = get(OWNER, path, {"after": after} if after else {})
        walked, after = walked + page["lines"], page["next"]
        if after is None:
            break
        one_more()
    names = lambda lines: [json.dumps(line if path != "/api/equipment" else line["code"]) for line in lines]
    record_property("lines", len(walked))
    record_property("twice", len(walked) - len(set(names(walked))))
    assert names(walked) == names(before) and len(set(names(walked))) == len(walked) > 9


# --- a place is only a place ----------------------------------------------------------------------------

@pytest.mark.parametrize("path, after", [
    ("/api/items", "1040"), ("/api/items", "here,1040"), ("/api/items", "near,-1"), ("/api/items", "near,1e3"),
    ("/api/items", "near," + "9" * 40), ("/api/items", "near,1,2"), ("/api/equipment", "x"), ("/api/equipment", "٣"),
    ("/api/notifications", "N-3"), ("/api/activity", "2027"), ("/api/past", "2027,1001")])
def test_a_place_that_is_none_is_refused(world, path, after, record_property):
    app, _, _ = world(1)
    answer = browser(app)(OWNER, path, {"after": after})
    record_property("the answer", json.dumps(answer))
    assert answer == {"refused": "That is not a place in this list."}


def test_a_place_opens_nothing_to_anybody(world, record_property):
    """Ben sends the places of Ana's lists. He gets his own lines, and never hers."""
    app, catalog, _ = world(6)
    get = browser(app)
    with catalog.desk("EQ-1001") as desk:
        for _ in range(3):                                      # so that each of Ana's lists has a second page
            desk.cancel(OTHER, desk.borrow_now(OTHER, catalog.clock.now() + timedelta(hours=1)).id)
    seen = []
    for path in ("/api/equipment", "/api/activity", "/api/notifications", "/api/past", "/api/items/EQ-1001/activity"):
        place = get(OWNER, path, {})["next"]
        assert get(OWNER, path, {"after": place})["lines"], path                    # for her it leads to more
        answer = get(BORROWER, path, {"after": place})
        seen += answer["lines"]
        assert (answer["lines"], answer["next"], answer.get("unread", 0)) == ([], None, 0), path
    record_property("lines of Ana that Ben sees", len(seen))
    assert get(BORROWER, "/api/items/EQ-9999/activity", {}) == {"refused": "There is no item EQ-9999."}


# --- which items are due ----------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(6))
def test_an_item_that_is_not_due_has_nothing_to_save(world, seed, record_property):
    """It has no job, or a later one: opening it would change no row and give no reminder. And after the work none is due."""
    app, catalog, _ = world(4)
    dice, skipped, to_save, swept = random.Random(seed), 0, 0, 0
    for _ in range(300):
        (time_passes if dice.random() < 0.4 else something_happens)(catalog, dice)
        now = catalog.clock.now()
        rows = in_shards(catalog, "SELECT display_code, coalesce(due > %s, TRUE) FROM items LEFT JOIN jobs ON item_id = items.id AND kind = 'look'", [now])
        for code, later in [row.values() for row in rows]:
            if later:
                with catalog.look(code) as desk:
                    after = rows_of(desk)
                    assert catalog.remind(desk) == [] and rows_of(desk) == after
                with catalog.shards.reading(int(code[3:])) as db:
                    saved, _ = lists_load(db, catalog, code)
                to_save += rows_of(saved) != after
                assert rows_of(saved) == after
                skipped += 1
        if dice.random() < 0.2:
            catalog.apply_deadlines()
            swept += 1
            assert in_shards(catalog, "SELECT * FROM jobs WHERE kind = 'look' AND due <= %s", [now]) == []
    record_property("opened", skipped)
    record_property("with something to save", to_save)
    assert skipped > 300 and swept > 20


def lists_load(db, catalog, code):
    from storage import load
    return load(db, code, catalog.clock, catalog.new_code, catalog.rules)


def test_only_what_is_due_is_opened(world):
    app, catalog, _ = world(5)
    with catalog.desk("EQ-1003") as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))
    opened, desk_of = [], catalog.desk
    catalog.desk = lambda code, who=None: opened.append(code) or desk_of(code, who)
    catalog.apply_deadlines()
    assert opened == []
    catalog.clock.advance(timedelta(hours=24))              # nobody answered
    catalog.apply_deadlines()
    catalog.apply_deadlines()
    assert opened == ["EQ-1003"]
