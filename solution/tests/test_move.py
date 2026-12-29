"""From a file of Challenge 8 or 9 to Postgres. The three files here were made by the programs of those challenges."""
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg.errors import ExclusionViolation

from clock import SystemClock
from helpers import open_database, saved
from main import check_kind
from members import Members
from move import TABLES, move
from web import Person, demo_app, running

HERE = Path(__file__).parent
EIGHT, A, B = HERE / "challenge-8.db", HERE / "challenge-9-a.db", HERE / "challenge-9-b.db"


def rows_of_file(file, table) -> list[dict]:
    old = sqlite3.connect(file)
    old.row_factory = sqlite3.Row
    return [dict(row) for row in old.execute(f"SELECT * FROM {table}")]


def as_in_the_file(value):
    """How Challenge 5 wrote it down."""
    match value:
        case datetime():
            return value.astimezone(UTC).isoformat()
        case list():
            return json.dumps(value)
        case bool():
            return int(value)
        case _:
            return value


def as_seen(value):
    """Moments compare as moments, whatever their spelling."""
    try:
        return datetime.fromisoformat(value).astimezone(UTC).isoformat() if "T" in value else value
    except (TypeError, ValueError):
        return value


@pytest.mark.parametrize("file", [EIGHT, A], ids=["8", "9"])
def test_every_value_arrives(new_url, file, record_property):
    database = open_database(new_url())
    counts = move(file, database)
    for table in TABLES:
        before = [{name: as_seen(value) for name, value in row.items()} for row in rows_of_file(file, table)]
        after = [{name: as_in_the_file(value) for name, value in row.items() if table != "demo_clock" or name != "id"}
                 for row in database.ask(f"SELECT * FROM {table}")]
        order = lambda row: json.dumps(row, sort_keys=True)
        assert sorted(before, key=order) == sorted(after, key=order), table
        assert counts[table] == len(before)
    record_property("rows", sum(counts.values()))
    record_property("tables with rows", sum(count > 0 for count in counts.values()))
    if file == EIGHT:
        assert not [table for table in TABLES if not counts[table]]             # no table was tested empty


def test_the_product_goes_on_where_the_file_stopped(new_url):
    database = open_database(url := new_url())
    move(EIGHT, database)
    codes = {row["pickup_code"] for row in database.ask("SELECT pickup_code FROM reservations")}
    app = demo_app(url)
    with running(app) as address:
        ana = Person(address, "ana@example.com")
        assert ana.item("EQ-1003")["name"] == "Çelik kayak" and len(saved(app.state.catalog, "EQ-1003").reservations) == 4
        new = ana.post("/api/items", {"name": "Kayak", "category": "Sports", "description": "Long", "accessories": [], "condition_notes": "Good",
                                      "general_area": "Ann Arbor, MI", "pickup_address": "x", "time_zone": "America/Detroit"}).json()["code"]
        assert new == "EQ-1004" and app.state.catalog.new_code() not in codes
        assert app.state.members.sign_up("Dan", "dan@example.com", "a long password", "Ann Arbor, MI").id == "M-104"
        last = ana.get("/api/notifications").json()["lines"][0]["id"]
        ben = Person(address, "ben@example.com")
        ben.post("/api/items/EQ-1003/reports/damage", {"account": "The chuck is bent"})
        assert int(ana.get("/api/notifications").json()["lines"][0]["id"][2:]) == int(last[2:]) + 1


def test_a_second_file_is_refused(new_url):
    database = open_database(new_url())
    move(A, database)
    with pytest.raises(SystemExit, match="The database is not empty"):
        move(B, database)
    assert len(database.ask("SELECT * FROM reservations")) == len(rows_of_file(A, "reservations"))


def test_the_two_truths_of_challenge_9_do_not_fit_into_one_database(new_url):
    """Whoever pushes them in by hand meets the constraint. Somebody has to call Ben or Cal: no program can decide it."""
    database = open_database(url := new_url())
    move(A, database)
    other = [row for row in rows_of_file(B, "reservations") if row["state"] == "Confirmed"]
    assert len(other) >= 3
    for row in other:
        row |= {"id": "R-9"}
        names = ", ".join(f'"{name}"' for name in row)
        with pytest.raises(ExclusionViolation), psycopg.connect(url) as db:
            db.execute(f"INSERT INTO reservations ({names}) VALUES ({', '.join(['%s'] * len(row))})", list(row.values()))


def test_a_file_that_breaks_a_rule_does_not_arrive_at_all(new_url, tmp_path, record_property):
    broken = tmp_path / "broken.db"
    broken.write_bytes(A.read_bytes())
    with sqlite3.connect(broken) as old:
        old.execute("CREATE TEMP TABLE twin AS SELECT * FROM reservations LIMIT 1")
        old.execute("UPDATE twin SET id = 'R-9'")
        old.execute("INSERT INTO reservations SELECT * FROM twin")
    database = open_database(new_url())
    with pytest.raises(ExclusionViolation):
        move(broken, database)
    left = sum(len(database.ask(f"SELECT * FROM {table}")) for table in TABLES)
    record_property("rows after", left)
    assert left == 0


def test_what_is_not_our_file_is_refused(new_url, tmp_path):
    database = open_database(new_url())
    with pytest.raises(SystemExit, match="There is no file"):
        move(tmp_path / "none.db", database)
    assert not (tmp_path / "none.db").exists()
    sqlite3.connect(tmp_path / "old.db").execute("CREATE TABLE items (id)").connection.close()
    with pytest.raises(SystemExit, match="is not a file of Challenge"):
        move(tmp_path / "old.db", database)


def test_a_demo_never_becomes_the_real_product(new_url):
    database = open_database(new_url())
    check_kind(database, demo=False)                # empty: it may become either
    move(EIGHT, database)
    check_kind(database, demo=True)
    with pytest.raises(SystemExit, match="holds a demo"):
        check_kind(database, demo=False)
    with database.writing() as db:
        db.execute("DELETE FROM demo_clock")
    with pytest.raises(SystemExit, match="holds real data"):
        check_kind(database, demo=True)


def test_a_copy_with_the_wrong_clock_does_not_start(new_url, tmp_path, record_property):
    """It says why, and then it ends at once. The threads of its pool would hold it for a long time."""
    def start(url, *options):
        began = time.monotonic()
        done = subprocess.run([sys.executable, HERE.parent / "main.py", *options], cwd=tmp_path, capture_output=True, text=True, timeout=90,
                              env=os.environ | {"DATABASE_URL": url})
        took.append(time.monotonic() - began)
        return done.returncode, done.stderr
    demo, real, took = new_url(), new_url(), []
    demo_app(demo)
    assert start(demo) == (1, "This database holds a demo. Give the product one of its own.\n")
    people = open_database(real)
    Members(people, SystemClock()).sign_up("Dan", "dan@example.com", "a long password", "")
    assert start(real, "--demo") == (1, "This database holds real data. Give the demo one of its own.\n")
    record_property("seconds until it had ended", round(max(took), 1))
    assert people.ask("SELECT * FROM demo_clock") == []
    assert max(took) < 10
