import sys
from itertools import count

import pytest

from database import Database
from web import WINDOW, Person, demo_app, running


@pytest.fixture
def eager():
    """Let Python change threads as often as it can, so that rare moments happen in a test."""
    usual = sys.getswitchinterval()
    sys.setswitchinterval(0.000001)
    yield
    sys.setswitchinterval(usual)


@pytest.fixture
def new_file(tmp_path):
    """Makes the path of a new database file, as often as you call it."""
    numbers = count(1)
    return lambda: tmp_path / f"{next(numbers)}.db"


@pytest.fixture
def new_database(new_file):
    return lambda: Database(new_file())


@pytest.fixture
def app(new_file):
    return demo_app(new_file())


@pytest.fixture
def address(app):
    with running(app) as address:
        yield address


@pytest.fixture
def people(address):
    """Ana, Ben and Cal, signed in. The drill is open on Saturday from 9 AM to 6:30 PM."""
    ana, ben, cal = (Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal"))
    assert ana.post("/api/items/EQ-1001/windows", WINDOW).status_code == 200
    yield ana, ben, cal
    for person in (ana, ben, cal):
        person.web.close()


@pytest.fixture
def app_people(app, people):
    return app, people
