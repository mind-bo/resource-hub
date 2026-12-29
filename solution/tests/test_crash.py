"""QR-02, BR-12 and the PRD exception row marked 5: the process is really killed."""
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from test_api import RESERVE, book
from web import Person, demo_app, running

HERE = Path(__file__).parent
BODY = {"code": "4821", "condition": "Good"}


def everything(file) -> list[str]:
    """Every row of every table. Sessions only say who is signed in."""
    db = sqlite3.connect(file)
    lines = [line for line in db.iterdump() if '"sessions"' not in line]
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.close()
    return lines


@pytest.fixture
def ready(new_file):
    """A file in which R-1 is Confirmed and it is 2 PM, and Ana's session token."""
    file = new_file()
    app = demo_app(file)
    with running(app) as address:
        ana, ben = Person(address, "ana@example.com"), Person(address, "ben@example.com")
        ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
        book(ana, ben)
        ana.wait(28 * 60)
        token = ana.web.cookies["session"]
    app.state.catalog.database.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return file, token


def hand_over_and_die(ready, new_file, kind, step):
    file, token = new_file(), ready[1]
    shutil.copy(ready[0], file)
    child = subprocess.run([sys.executable, HERE / "crash_child.py", file, kind, str(step), token],
                           env=os.environ | {"PYTHONPATH": f"{HERE.parent}:{HERE}"}, capture_output=True, text=True)
    assert child.returncode in (0, -signal.SIGKILL), child.stderr
    return file, child.stdout.splitlines()


def test_a_crash_at_every_step_of_a_handover(ready, new_file, record_property):
    before = everything(ready[0])
    done, lines = hand_over_and_die(ready, new_file, "Database", 0)
    after, steps = everything(done), int(lines[0])
    assert lines[-1] == "COMMIT" and sum(line.startswith("INSERT") for line in lines) >= 5
    seen = {"nothing": 0, "all": 0, "half": 0}
    with ThreadPoolExecutor(4) as pool:
        files = list(pool.map(lambda n: hand_over_and_die(ready, new_file, "Database", n)[0], range(1, steps + 2)))
    found = [everything(file) for file in files]
    for saved in found:
        seen["all" if saved == after else "nothing" if saved == before else "half"] += 1
    record_property("places", len(files))
    for what, times in seen.items():
        record_property(f"{what} saved", times)
    for n, (file, saved) in enumerate(zip(files, found), start=1):
        assert saved in (before, after), f"half a handover after step {n}"
        with running(demo_app(file)) as address:                # start again, and ask again with the same key
            ana = Person(address)
            ana.web.cookies.set("session", ready[1])
            again = ana.post(f"{RESERVE}/R-1/handover", BODY, key="h")
            assert (again.status_code, again.json()["loan"]["id"]) == (200, "L-1")
            assert ana.post(f"{RESERVE}/R-1/handover", BODY, key="new").status_code == 409  # never a second loan
        db = sqlite3.connect(file)
        assert db.execute("SELECT count(*) FROM loans").fetchone()[0] == 1
        db.close()
    assert seen == {"nothing": steps, "all": 1, "half": 0}      # only the step after COMMIT finds it saved


def test_the_test_above_finds_half_a_handover(ready, new_file, record_property):
    before = everything(ready[0])
    done, lines = hand_over_and_die(ready, new_file, "NoTransactions", 0)
    after = everything(done)
    with ThreadPoolExecutor(4) as pool:
        files = list(pool.map(lambda n: hand_over_and_die(ready, new_file, "NoTransactions", n)[0],
                              range(1, int(lines[0]) + 2)))
    halves = sum(everything(file) not in (before, after) for file in files)
    record_property("places", len(files))
    record_property("half saved", halves)
    assert halves >= 5


@pytest.mark.parametrize("broken, problem", [(None, None), ("LateCommit", "not saved"), ("NoTransactions", "half saved")],
                         ids=["the real program", "LateCommit", "NoTransactions"])
def test_killed_in_a_burst_of_bookings(broken, problem, record_property):
    """crash.py, short. The long run is: python crash.py 100"""
    rounds = "16" if broken == "NoTransactions" else "8"        # it is caught in about every second round only
    run = subprocess.run([sys.executable, HERE.parent / "crash.py", rounds, *([broken] if broken else [])],
                         capture_output=True, text=True)
    assert "Rounds with a problem: " in run.stdout, run.stderr
    for name, line in [("Pending and Confirmed answers", "Answers received: (.*)[.]"),
                       ("requests without an answer", r"without an answer: (\d+)"), ("of these saved", r"of which (\d+)"),
                       ("rounds with a problem", "with a problem: (.*)[.]")]:
        record_property(name, re.search(line, run.stdout)[1])
    if broken:
        assert run.returncode == 1 and problem in run.stdout
    else:
        assert run.returncode == 0 and "Rounds with a problem: 0 of 8." in run.stdout, run.stdout
