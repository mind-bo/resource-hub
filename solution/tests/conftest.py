import sys

import pytest

from web import WINDOW, Person, demo_app, running


@pytest.fixture
def eager():
    """Let Python change threads as often as it can, so that rare moments happen in a test."""
    usual = sys.getswitchinterval()
    sys.setswitchinterval(0.000001)
    yield
    sys.setswitchinterval(usual)


@pytest.fixture
def app():
    return demo_app()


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
