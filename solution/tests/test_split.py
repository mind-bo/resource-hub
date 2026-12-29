"""From the one database of Challenge 12 to people and two shards."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import pytest

from clock import SystemClock
from helpers import in_shards, open_database, saved, urls_of
from main import check_kind
from members import Members
from move_items import TABLES
from split import PEOPLE, split
from test_shards import check_places
from web import Person, demo_app, running

HERE = Path(__file__).parent


@pytest.fixture
def old(server):
    """A database as the program of Challenge 12 left it, with every kind of row."""
    with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
        db.execute("DROP DATABASE IF EXISTS twelve")
        db.execute("CREATE DATABASE twelve")
    url = f"{server}/twelve"
    with psycopg.connect(url) as db:
        db.execute((HERE / "challenge-12.sql").read_text())
    return url


def rows(url, table) -> list[dict]:
    with psycopg.connect(url, row_factory=psycopg.rows.dict_row) as db:
        return db.execute(f"SELECT * FROM public.{table}").fetchall()


def in_order(rows) -> list[str]:
    return sorted(json.dumps(row, default=str, sort_keys=True) for row in rows)


def test_every_row_arrives_in_its_place(new_url, old, record_property):
    shards = open_database(url := new_url())
    counts, came = split(old, shards), 0
    for table in [*TABLES, *PEOPLE]:
        before = rows(old, table)
        after = [row for one in urls_of(url)[1:] for row in rows(one, table)] if table in TABLES else rows(url, table)
        came += len(after)
        if table == "notifications":                            # counted per item now
            assert sorted({(row["item_id"], row["id"]) for row in after}) == sorted((row["item_id"], row["id"]) for row in after)
            assert all(row["item"] == f"EQ-{row.pop('item_id')}" for row in after)
            for row in before + after:
                del row["id"]
        assert in_order(before) == in_order(after) != [], table
        assert sum(counts[table]) == len(before)
    record_property("rows before", sum(len(rows(old, table)) for table in [*TABLES, *PEOPLE]))
    record_property("rows after", came)
    check_places(shards)


def test_the_product_goes_on(new_url, old):
    split(old, open_database(url := new_url()))
    app = demo_app(url)
    with running(app) as address:
        ana = Person(address, "ana@example.com")
        last = max(row["id"] for row in rows(old, "items"))
        new = ana.post("/api/items", {"name": "Kayak", "category": "Sports", "description": "Long", "accessories": [], "condition_notes": "Good",
                                      "general_area": "Ann Arbor, MI", "pickup_address": "x", "time_zone": "America/Detroit"}).json()["code"]
        assert new == f"EQ-{last + 1}"
        assert app.state.catalog.new_code() not in {row["pickup_code"] for row in rows(old, "reservations")}
        assert app.state.members.sign_up("Dan", "dan@example.com", "a long password", "x").id == "M-104"
        assert len(ana.get("/api/notifications").json()["lines"]) > 5


def test_not_into_a_product_that_is_used_and_again_after_a_stop(new_url, old, monkeypatch):
    shards = open_database(url := new_url())
    monkeypatch.setattr("split.PEOPLE", ["members", "nowhere"])
    with pytest.raises(psycopg.Error):
        split(old, shards)                                      # it stops after the shards were filled
    assert shards.people.ask("SELECT * FROM members") == [] and shards.ask_each("SELECT * FROM items")
    monkeypatch.undo()
    split(old, shards)
    check_places(shards)
    with pytest.raises(SystemExit, match="not empty"):
        split(old, shards)


def test_a_demo_never_becomes_the_real_product(new_url, old):
    shards = open_database(new_url())
    check_kind(shards.people, demo=False)                       # empty: it may become either
    split(old, shards)
    check_kind(shards.people, demo=True)
    with pytest.raises(SystemExit, match="holds a demo"):
        check_kind(shards.people, demo=False)
    with shards.people.writing() as db:
        db.execute("DELETE FROM demo_clock")
    with pytest.raises(SystemExit, match="holds real data"):
        check_kind(shards.people, demo=True)


def test_a_copy_with_the_wrong_clock_does_not_start(new_url, tmp_path, record_property):
    """It says why, and then it ends at once. The threads of its pools would hold it for a long time."""
    def start(url, *options):
        began = time.monotonic()
        done = subprocess.run([sys.executable, HERE.parent / "main.py", *options], cwd=tmp_path, capture_output=True, text=True, timeout=90,
                              env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])})
        took.append(time.monotonic() - began)
        return done.returncode, done.stderr
    demo, real, took = new_url(), new_url(), []
    demo_app(demo)
    assert start(demo) == (1, "This database holds a demo. Give the product one of its own.\n")
    people = open_database(real).people
    Members(people, SystemClock()).sign_up("Dan", "dan@example.com", "a long password", "")
    assert start(real, "--demo") == (1, "This database holds real data. Give the demo one of its own.\n")
    record_property("seconds until it had ended", round(max(took), 1))
    assert people.ask("SELECT * FROM demo_clock") == []
    assert max(took) < 10
