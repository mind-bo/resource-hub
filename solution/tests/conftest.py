import subprocess
import sys
import time
from contextlib import suppress
from itertools import count

import psycopg
import pytest

import web
from database import Database
from helpers import close_pools, open_database
from web import WINDOW, Person, demo_app, running

NUMBERS = count(1)


@pytest.fixture
def eager():
    """Let Python change threads as often as it can, so that rare moments happen in a test."""
    usual = sys.getswitchinterval()
    sys.setswitchinterval(0.000001)
    yield
    sys.setswitchinterval(usual)


@pytest.fixture(scope="session")
def server():
    """One Postgres in a container for all tests, with its data in memory. Gives the address of an empty product."""
    name = subprocess.run(["docker", "run", "-d", "--rm", "-e", "POSTGRES_USER=resourcehub", "-e", "POSTGRES_PASSWORD=test",
                           "-p", "127.0.0.1::5432", "--tmpfs", "/var/lib/postgresql", "postgres:18-alpine",
                           "-c", "max_connections=500"], capture_output=True, text=True, check=True).stdout.strip()
    try:
        port = subprocess.run(["docker", "port", name, "5432"], capture_output=True, text=True, check=True).stdout.split(":")[-1]
        address = f"postgresql://resourcehub:test@127.0.0.1:{port.strip()}"
        for _ in range(100):
            with suppress(psycopg.OperationalError):
                psycopg.connect(f"{address}/resourcehub").close()
                break
            time.sleep(0.1)
        Database(f"{address}/resourcehub").pool.close()         # makes the tables, once
        yield address
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture(scope="session", autouse=True)
def cache_server():
    """One Redis in a container for all tests. Each test uses a numbered part of its own, see cache_of."""
    name = subprocess.run(["docker", "run", "-d", "--rm", "-p", "127.0.0.1::6379", "redis:8-alpine", "redis-server",
                           "--save", "", "--databases", "5000"], capture_output=True, text=True, check=True).stdout.strip()
    try:
        port = subprocess.run(["docker", "port", name, "6379"], capture_output=True, text=True, check=True).stdout.split(":")[-1]
        web.REDIS = f"redis://127.0.0.1:{port.strip()}"
        yield web.REDIS
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture
def new_url(server):
    """Makes a new database with empty tables, as often as you call it. A copy takes a few hundredths of a second."""
    made = []

    def new_url() -> str:
        name = f"test_{next(NUMBERS)}"
        with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
            db.execute(f"CREATE DATABASE {name} TEMPLATE resourcehub STRATEGY file_copy")
        made.append(name)
        return f"{server}/{name}"

    yield new_url
    close_pools()
    with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
        for name in made:
            db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


@pytest.fixture
def new_database(new_url):
    return lambda: open_database(new_url())


@pytest.fixture
def app(new_url, tmp_path):
    return demo_app(new_url(), log=tmp_path / "demo.log")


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
