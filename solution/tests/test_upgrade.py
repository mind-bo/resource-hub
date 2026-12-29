"""A file from Challenge 5 or 6 becomes a file of version 2, completely or not at all."""
import shutil
import sqlite3
from pathlib import Path

import pytest

import database
from database import Database
from helpers import at
from storage import to_column
from test_races import at_once
from web import Person, demo_app, running

OLD = Path(__file__).parent / "challenge-5.db"          # made by python main.py --demo of Challenge 5
TABLES = ["members", "sessions", "notifications", "items", "availability", "reservations", "loans", "checks", "issues",
          "activity", "first_results", "reminders_sent", "listing_keys", "demo_clock"]


@pytest.fixture
def old_file(new_file):
    return shutil.copy(OLD, new_file())


def content(file) -> dict:
    """Every row and every column that version 1 knows."""
    old, db = sqlite3.connect(OLD), sqlite3.connect(file)
    columns = {table: ", ".join(f'"{column[1]}"' for column in old.execute(f"PRAGMA table_info({table})")) for table in TABLES}
    return {table: db.execute(f"SELECT {names} FROM {table} ORDER BY rowid").fetchall() for table, names in columns.items()}


def version(file) -> int:
    return sqlite3.connect(file).execute("PRAGMA user_version").fetchone()[0]


def schema(file) -> list:
    return sqlite3.connect(file).execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()


def test_an_old_file_keeps_every_row(old_file, new_file, record_property):
    before = content(old_file)
    assert version(old_file) == 1 and len(before["loans"]) == 1
    record_property("rows before", sum(len(rows) for rows in before.values()))
    Database(old_file)
    record_property("rows after", sum(len(rows) for rows in content(old_file).values()))
    record_property("version", version(old_file))
    assert version(old_file) == 2 and content(old_file) == before == content(OLD)
    new = new_file()
    Database(new)
    assert schema(old_file) == schema(new)              # both took the same steps, so there is nothing to compare by hand
    Database(old_file)                                  # the second start changes nothing
    assert content(old_file) == before


def test_people_go_on_where_they_were(old_file):
    """Ben has the drill, Cal waits for an answer. Then the program is replaced by the new one."""
    app = demo_app(old_file)
    with running(app) as address:
        ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
        assert [i["code"] for i in cal.get("/api/items", name="DRILL").json()["lines"]] == ["EQ-1001"]
        assert ben.get("/api/borrowing").json()[0]["loan"]["state"] == "Active"
        assert [r["id"] for r in ana.get("/api/requests").json()] == ["R-2"]
        newest = lambda: ben.get("/api/notifications").json()["lines"][0]["type"]
        ana.wait(150)
        assert newest() == "Reminder: return is due soon"
        ana.wait(35)                                    # five minutes after the due time
        assert newest() == "Reminder: loan is overdue"
        ana.post("/api/items/EQ-1001/steps/acknowledge")
        assert ben.get("/api/past").json()["lines"][0]["state"] == "Returned"


def test_the_first_sweep_finds_out_which_items_are_due(old_file):
    app = demo_app(old_file)
    db = app.state.catalog.database.connection
    wakes = lambda: [row[0] for row in db.execute("SELECT wake_at FROM items ORDER BY id")]
    assert wakes() == ["2000-01-01T00:00:00.000000+00:00"] * 2
    app.state.catalog.apply_deadlines()
    assert wakes() == [to_column(at(9, 16)), None]      # an hour before the drill is due; nothing for the tent


def test_an_upgrade_that_fails_changes_nothing(old_file, tmp_path, monkeypatch, record_property):
    broken = tmp_path / "broken.sql"
    broken.write_text(database.STEPS[1].read_text() + "INSERT INTO items (id) VALUES (1);")     # after everything else
    before = content(old_file), schema(old_file)
    with monkeypatch.context() as patch:
        patch.setattr(database, "STEPS", [database.STEPS[0], broken])
        with pytest.raises(sqlite3.IntegrityError):
            Database(old_file)
    record_property("version after the failure", version(old_file))
    assert version(old_file) == 1 and (content(old_file), schema(old_file)) == before
    Database(old_file)
    record_property("version after the next start", version(old_file))
    assert version(old_file) == 2


def test_two_programs_that_start_at_once_upgrade_it_once(old_file, eager):
    assert at_once(*[lambda: bool(Database(old_file))] * 8) == [True] * 8
    assert version(old_file) == 2 and content(old_file) == content(OLD)
