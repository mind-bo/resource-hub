"""Every item is in one shard, and a booking uses only that one."""
import json
import random
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import timedelta

import pytest

import move_items
from database import Unreachable
from gather import AllLists
from helpers import (BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, in_shards, lists_of, open_database, saved, shard_url,
                     urls_of)
from lists import Filters
from log import Log, tracing
from members import Members
from models import NotFound, NotUnderstood, Refused
from move_items import TABLES
from shards import BUCKETS
from test_api import RESERVE, lend
from test_restart import catalog_later
from web import SLOT, WINDOW, Person, demo_app, programs, running

KAYAK = {k: str(v) if k == "time_zone" else v for k, v in DRILL.items()} | {"name": "Kayak"}


def check_places(shards) -> None:
    """Every bucket is in one shard, every row is where its bucket is, and nothing is on its way."""
    owned = Counter()
    for shard in shards.shards:
        ours = [row["bucket"] for row in shard.ask("SELECT bucket FROM buckets WHERE moving_to IS NULL")]
        assert len(ours) == shard.ask("SELECT count(*) AS n FROM buckets")[0]["n"]
        owned.update(ours)
        for table in TABLES:
            id = "id" if table == "items" else "item_id"
            assert shard.ask(f"SELECT * FROM {table} WHERE {id} %% {BUCKETS} <> ALL(%s)", [ours]) == [], table
            assert shard.ask(f"SELECT * FROM arriving.{table}") == []
    assert owned == Counter(range(BUCKETS))


def everything(shards) -> dict[str, list[str]]:
    """Every row of every item, wherever it is."""
    return {table: sorted(json.dumps(row, default=str) for row in shards.ask_each(f"SELECT * FROM {table}")) for table in TABLES}


# --- the "done when", first half: each booking uses one part only -------------------------------------------------

def test_every_change_of_a_whole_loan_opens_one_transaction_in_one_shard(app, people, record_property):
    """And since Challenge 18 one in people before it, to claim a place, or after it, to give the place back. Never both at once."""
    ana, ben, cal = people
    lend(ana, ben)
    ben.post("/api/items/EQ-1001/steps/claim")
    ana.post("/api/items/EQ-1001/steps/acknowledge")
    ana.post("/api/items/EQ-1001/inspection", {"passed": True, "condition": "Good"})
    cal.post("/api/items/EQ-1002/reservations", SLOT)
    asked, began = {}, {}
    for line in map(json.loads, app.log.path.read_text().splitlines()):
        if line["event"] == "arrived" and line["method"] != "GET" and "/items/" in line["path"]:
            asked[line["id"]] = line["path"]
        if line["event"] in ("began", "saved") and line["id"] in asked:
            began.setdefault(line["id"], []).append(line.get("database", "saved"))
    record_property("steps", len(asked))
    record_property("transactions", sum(where.count("saved") for where in began.values()))
    record_property("in the shard of the item", sum(("shard 2" if "EQ-1001" in asked[id] else "shard 1") in where for id, where in began.items()))
    assert len(began) >= 8
    for id, path in asked.items():
        in_shard, in_people = ["shard 2" if "EQ-1001" in path else "shard 1", "saved"], ["people", "saved"]
        assert began[id] == (in_people + in_shard if path.endswith("/approve") else in_shard + in_people if path.endswith("/acknowledge") else in_shard), path


def test_a_booking_does_not_even_open_a_connection_to_the_other_shard(app, people, monkeypatch):
    ana, ben, cal = people
    other = app.state.catalog.shards.shards[0]
    monkeypatch.setattr(other, "connection", lambda: pytest.fail("the other shard was asked"))
    assert ben.post(RESERVE, SLOT).status_code == 200
    assert ana.post(f"{RESERVE}/R-1/approve").status_code == 200


def test_items_are_spread_evenly_and_each_is_whole(new_url):
    catalog = catalog_on(open_database(url := new_url()), 40)
    for n, code in enumerate(catalog.codes()):
        with catalog.desk(code) as desk:
            desk.borrow_now(BORROWER, at(8, 12))
    check_places(catalog.shards)
    assert [shard.ask("SELECT count(*) AS n FROM items")[0]["n"] for shard in catalog.shards.shards] == [20, 20]
    assert {row["bucket"] for row in catalog.shards.shards[1].ask("SELECT bucket FROM buckets")} == set(range(1, BUCKETS, 2))


def test_buckets_are_given_out_once(new_url):
    """A shard that comes back empty is a loss. It must not look like a new product."""
    url = new_url()
    open_database(url).shards[1].ask("DELETE FROM buckets RETURNING bucket")
    again = open_database(url)
    assert again.shards[1].ask("SELECT * FROM buckets") == [] and len(again.where) == BUCKETS / 2


# --- a copy that remembers an old place -------------------------------------------------------------------------------

@pytest.fixture
def two(new_url, tmp_path):
    """Two copies, and the drill has just moved to shard 1. Neither has heard of it."""
    url = new_url()
    a, b = catalog_on(open_database(url), 2), catalog_later(url, FRIDAY_10AM)
    assert move_items.move(open_database(url), 1001 % BUCKETS, 1)["items"] == 1
    return url, a, b


def test_a_late_copy_is_refused_by_the_old_shard_and_goes_to_the_new_one(two, tmp_path, record_property):
    url, a, b = two
    with tracing(Log(log := tmp_path / "x.log")):
        with b.desk("EQ-1001") as desk:
            desk.borrow_now(BORROWER, at(8, 12))
        with b.desk("EQ-1001"):
            pass
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    asked = [line["database"] for line in lines if line["event"] in ("began", "moved")]         # asked, said no, and then the other one twice
    record_property("asked first", asked[0])
    record_property("booked in", asked[2])
    assert asked == ["shard 2", "shard 2", "shard 1", "shard 1"]
    assert saved(a).reservations[0].borrower_id == BORROWER         # looking finds it too
    with pytest.raises(Refused), a.desk("EQ-1001") as desk:
        desk.borrow_now(OTHER, at(8, 12))


def test_without_the_question_whose_bucket_it_is_the_old_shard_knows_no_such_item(two, monkeypatch):
    _, a, _ = two
    monkeypatch.setattr("shards.OURS", "SELECT %s::integer")
    monkeypatch.setattr("shards.TOGETHER", "")
    with pytest.raises(NotFound), a.shards.writing(1001, "") as db:
        from storage import load
        load(db, "EQ-1001", a.clock, a.new_code, a.rules)


def test_a_shard_that_gave_everything_away_can_be_switched_off(new_url):
    """The copy remembers 500 buckets in a shard that is gone. It asks the others, and does not say 503."""
    url = new_url()
    a, mover = catalog_on(open_database(url), 6), open_database(url)
    for bucket in range(1, BUCKETS, 2):
        move_items.move(mover, bucket, 1)
    check_places(mover)
    stop(a.shards.shards[1])
    for code in a.codes():
        with a.desk(code) as desk:
            desk.borrow_now(BORROWER, at(8, 12))
    lists = lists_of(a, ready=False)
    found = lists.search(BORROWER, Filters(), "")
    assert len(found.lines) == 6 and not found.missing


def test_a_third_shard_is_empty_until_something_moves_there(new_url, server):
    import psycopg
    url = new_url()
    catalog = catalog_on(open_database(url), 6)
    with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
        db.execute(f"CREATE DATABASE {(name := url.rpartition('/')[2])}_3")
    try:
        bigger = catalog_later(url, FRIDAY_10AM)
        bigger.shards = open_database(url, shard_urls=[*urls_of(url)[1:], f"{url}_3"])
        before = everything(bigger.shards)
        for bucket in (0, 2, 5, 8, 998):
            move_items.move(bigger.shards, bucket, 3)
        check_places(bigger.shards)
        assert everything(bigger.shards) == before and len(bigger.shards.shards[2].ask("SELECT * FROM items")) == 2
        with bigger.desk("EQ-1004") as desk:                    # bucket 4 stays, bucket 2 moved
            desk.borrow_now(BORROWER, at(8, 12))
        with bigger.desk("EQ-1002") as desk:
            desk.borrow_now(BORROWER, at(8, 12))
        assert len(bigger.shards.shards[2].ask("SELECT * FROM reservations")) == 1
    finally:
        from helpers import close_pools
        close_pools()
        with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
            db.execute(f"DROP DATABASE {name}_3 WITH (FORCE)")


# --- listing an item uses two databases ----------------------------------------------------------------------------------

def number_given(catalog) -> int:
    return catalog.shards.people.ask("SELECT last FROM counters WHERE name = 'items'")[0]["last"]


def dies(catalog, monkeypatch, where):
    """The next listing is killed before or after its shard has saved it."""
    save_new = catalog._save_new

    def broken(*given):
        if where == "after":
            save_new(*given)
        raise ZeroDivisionError
    monkeypatch.setattr(catalog, "_save_new", broken)
    with pytest.raises(ZeroDivisionError):
        catalog.list_item(OWNER, "k", **DRILL)
    monkeypatch.undo()


@pytest.mark.parametrize("where, others, code", [("before", 0, "EQ-1001"), ("after", 0, "EQ-1001"), ("before", 2, "EQ-1004"), ("after", 2, "EQ-1001")])
def test_a_listing_that_died_between_the_databases_is_finished_by_its_key(new_database, monkeypatch, where, others, code, record_property):
    """If the item was not saved and somebody has seen higher numbers since, it gets a new number, so none appears late."""
    catalog = catalog_on(new_database(), 0)
    dies(catalog, monkeypatch, where)
    for _ in range(others):
        catalog.list_item(OWNER, "another", **DRILL | {"name": "Tent"}) if _ == 0 else catalog.list_item(OWNER, **DRILL)
    again = [catalog.list_item(OWNER, "k", **DRILL) for _ in range(3)]
    record_property("the code, three times", ", ".join(again))
    record_property("items of this listing", len(catalog.codes()) - others)
    assert again == [code] * 3
    assert len(catalog.codes()) == others + 1
    with pytest.raises(NotUnderstood):
        catalog.list_item(OWNER, "k", **DRILL | {"name": "Tent"})


def test_a_listing_that_nobody_repeats_leaves_a_gap_and_nothing_else(new_database, monkeypatch):
    catalog = catalog_on(new_database(), 1)
    dies(catalog, monkeypatch, "before")
    assert catalog.list_item(OWNER, **DRILL) == "EQ-1003" and catalog.codes() == ["EQ-1001", "EQ-1003"]


# --- one shard is away ----------------------------------------------------------------------------------------------------------

def stop(shard, how="stopped"):
    """Nobody at that address any more, as this copy sees it."""
    shard.pool.close()

    @contextmanager
    def nobody(*_, **__):
        if how == "hanging":
            time.sleep(1)
        import psycopg
        raise psycopg.OperationalError("nobody there")
        yield
    shard.pool.connection = nobody


def test_the_items_of_the_other_shard_can_be_borrowed_and_lists_say_what_they_lack(app, people, monkeypatch):
    ana, ben, cal = people
    shards = app.state.catalog.shards
    ben.post(RESERVE, SLOT)
    connection = shards.shards[0].pool.connection
    pool = shards.shards[0].pool
    monkeypatch.setattr(pool, "connection", silent := lambda *_, **__: (_ for _ in ()).throw(__import__("psycopg").OperationalError("x")))
    tent = "/api/items/EQ-1002"
    assert cal.post(f"{tent}/reservations", SLOT).status_code == 503 and cal.get(tent).status_code == 503
    assert ana.post(f"{RESERVE}/R-1/approve").status_code == 200
    assert ben.get("/api/borrowing").json()[0]["reservations"][0]["pickup_code"] == "4821"
    for path in ("/api/items", "/api/borrowing", "/api/equipment", "/api/requests", "/api/activity", "/api/past", "/api/notifications"):
        answer = ben.get(path)
        assert answer.status_code == 200 and answer.headers["x-partial"] == "yes", path
        assert "EQ-1002" not in answer.text
    assert "x-partial" not in ben.get("/api/items/EQ-1001/activity").headers         # this one lacks nothing
    assert [line["code"] for line in cal.get("/api/items").json()["lines"]] == ["EQ-1001"]
    monkeypatch.setattr(pool, "connection", connection)
    shards.shards[0].breaker.again_at = 0
    answer = cal.get("/api/items")                                                  # and that list was not kept
    assert "x-partial" not in answer.headers and len(answer.json()["lines"]) == 2


def test_a_listing_for_a_shard_that_is_away_waits_and_the_next_one_goes_on(new_url):
    """EQ-1001 belongs to shard 2, which is away. EQ-1002 does not wait for it. Then EQ-1001 comes too late for its number."""
    catalog = catalog_on(open_database(url := new_url()), 0)
    stop(catalog.shards.shards[1])
    with pytest.raises(Unreachable):
        catalog.list_item(OWNER, "k", **DRILL)
    assert catalog.list_item(OWNER, **DRILL) == "EQ-1002"
    assert catalog_later(url, FRIDAY_10AM).list_item(OWNER, "k", **DRILL) == "EQ-1003"


def test_one_request_in_five_seconds_tries_a_shard_that_is_away(new_url):
    catalog = catalog_on(open_database(new_url()), 2)
    stop(catalog.shards.shards[1], "hanging")
    times = []
    for _ in range(100):
        began = time.monotonic()
        with pytest.raises(Unreachable), catalog.desk("EQ-1001"):
            pass
        times.append(time.monotonic() - began)
        with catalog.desk("EQ-1002"):
            pass
    assert sum(t > 0.5 for t in times) == 1


def test_a_copy_starts_while_a_shard_is_away_and_finds_it_later(new_url):
    url = new_url()
    catalog_on(open_database(url), 2)
    late = open_database(url, shard_urls=[urls_of(url)[1], "postgresql://x:y@127.0.0.1:1/x"], patience=0.5)
    assert len(late.where) == BUCKETS / 2


# --- read what was shown -----------------------------------------------------------------------------------------------------------

def test_a_notice_that_appears_below_the_newest_is_not_read_by_accident(app, people):
    """Two items, two shards: the commit of the older notice comes later. Ana has seen the newer one, and never the older."""
    ana, ben, cal = people
    catalog = app.state.catalog
    ladder = ana.post("/api/items", KAYAK | {"name": "Ladder"}).json()["code"], ana.post("/api/items", KAYAK).json()["code"]
    for code in ladder:
        ana.post(f"/api/items/{code}/windows", WINDOW)
    ana.post("/api/notifications/read", {"shown": [{"item": n["item"], "id": n["id"]} for n in ana.get("/api/notifications").json()["lines"]]})
    with catalog.desk(ladder[0]) as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))                          # not committed yet
        catalog.clock.advance(timedelta(minutes=5))
        catalog_now = threading.Thread(target=lambda: ben.post(f"/api/items/{ladder[1]}/reservations", SLOT))
        catalog_now.start(), catalog_now.join()
        seen = ana.get("/api/notifications").json()
        desk.clock = type("Then", (), {"now": lambda self: at(8, 10)})()            # the older notice carries the older time
    ana.post("/api/notifications/read", {"shown": [{"item": n["item"], "id": n["id"]} for n in seen["lines"]]})
    after = ana.get("/api/notifications").json()
    assert (seen["unread"], after["unread"]) == (1, 1)
    assert [(n["item"], n["read"]) for n in after["lines"]] == [(ladder[1], True), (ladder[0], False)]
    ben.post("/api/notifications/read", {"shown": [{"item": ladder[0], "id": "N-1"}]})       # somebody else's does nothing
    assert ana.get("/api/notifications").json()["unread"] == 1
