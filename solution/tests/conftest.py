import socket
import subprocess
import sys
import threading
import time
from contextlib import suppress
from itertools import count

import psycopg
import pytest
from confluent_kafka import KafkaException

import web
from clock import SystemClock
from helpers import close_pools, open_database, urls_of, views_on, views_url
from topic import Topic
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
                           "-e", "POSTGRES_INITDB_ARGS=-c max_connections=500", "-v", f"{web.HERE}/pg_hba.conf:/etc/pg_hba.conf:ro",
                           "-p", "127.0.0.1::5432", "--tmpfs", "/var/lib/postgresql", "postgres:18-alpine",
                           "-c", "hba_file=/etc/pg_hba.conf"], capture_output=True, text=True, check=True).stdout.strip()
    try:
        port = subprocess.run(["docker", "port", name, "5432"], capture_output=True, text=True, check=True).stdout.split(":")[-1]
        address = f"postgresql://resourcehub:test@127.0.0.1:{port.strip()}"
        for _ in range(100):
            with suppress(psycopg.OperationalError):
                psycopg.connect(f"{address}/resourcehub").close()
                break
            time.sleep(0.1)
        with psycopg.connect(f"{address}/postgres", autocommit=True) as db:
            for other in [*urls_of("resourcehub")[1:], views_url("resourcehub")]:
                db.execute(f"CREATE DATABASE {other}")
        shards = open_database(f"{address}/resourcehub")         # makes the tables and gives out the buckets, once
        views_on(shards, SystemClock()).now_complete()
        close_pools()
        yield address
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture(scope="session")
def follower(server):
    """A replica of that Postgres, started with our own script. It follows every database of the server."""
    main = next(line.split()[0] for line in subprocess.run(
        ["docker", "ps", "--format", "{{.ID}} {{.Ports}}"], capture_output=True, text=True, check=True).stdout.splitlines()
        if f":{server.rpartition(':')[2]}->" in line)
    address = subprocess.run(["docker", "inspect", main, "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"],
                             capture_output=True, text=True, check=True).stdout.strip()
    name = subprocess.run(["docker", "run", "-d", "--rm", "-e", "PGPASSWORD=test", "-e", "FOLLOWS=db", "--add-host", f"db:{address}", "--user", "postgres",
                           "-p", "127.0.0.1::5432", "--tmpfs", "/var/lib/postgresql", "-v", f"{web.HERE}/replica.sh:/replica.sh:ro",
                           "--entrypoint", "sh", "postgres:18-alpine", "/replica.sh"], capture_output=True, text=True, check=True).stdout.strip()
    try:
        port = subprocess.run(["docker", "port", name, "5432"], capture_output=True, text=True, check=True).stdout.split(":")[-1]
        follower = Follower(server, f"postgresql://resourcehub:test@127.0.0.1:{port.strip()}")
        for _ in range(200):
            with suppress(psycopg.OperationalError):
                follower.tell("SELECT 1")
                break
            time.sleep(0.1)
        yield follower
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


class Follower:
    """The replica, and how to hold it back."""

    def __init__(self, server, address):
        self.server, self.address = server, address

    def of(self, url) -> str:
        """The same database, at the replica."""
        return url.replace(self.server, self.address)

    def tell(self, question):
        with psycopg.connect(f"{self.address}/postgres", autocommit=True) as db:
            return db.execute(question).fetchone()

    def pause(self):
        """Everything still arrives, and nothing shows."""
        self.tell("SELECT pg_wal_replay_pause()")
        while self.tell("SELECT pg_get_wal_replay_pause_state()") != ("paused",):
            time.sleep(0.001)

    def resume(self):
        self.tell("SELECT pg_wal_replay_resume()")

    def stay_behind(self, seconds):
        with psycopg.connect(f"{self.address}/postgres", autocommit=True) as db:
            db.execute(f"ALTER SYSTEM SET recovery_min_apply_delay = '{seconds}s'")
            db.execute("SELECT pg_reload_conf()")
        time.sleep(0.1)

    def catch_up(self):
        with psycopg.connect(f"{self.server}/postgres", autocommit=True) as db:
            place, = db.execute("SELECT pg_current_wal_flush_lsn()").fetchone()
        while not self.tell(f"SELECT pg_last_wal_replay_lsn() >= '{place}'::pg_lsn")[0]:
            time.sleep(0.002)


@pytest.fixture
def replica(follower, new_url):
    """The replica with nothing in its way, before the test and after it."""
    yield follower
    follower.stay_behind(0)
    follower.resume()
    follower.catch_up()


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


@pytest.fixture(scope="session")
def kafka():
    """One Kafka in a container for all tests that ask for it, set up as in compose.yaml. Gives its address and its name."""
    with socket.socket() as free:                       # it must know its own address, so choose the port first
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    address = f"127.0.0.1:{port}"                       # the same inside, for it asks itself about each transaction, at the address that it tells its clients
    settings = {"NODE_ID": 1, "PROCESS_ROLES": "broker,controller", "CONTROLLER_QUORUM_VOTERS": "1@localhost:9093",
                "LISTENERS": f"PLAINTEXT://:{port},CONTROLLER://localhost:9093", "ADVERTISED_LISTENERS": f"PLAINTEXT://{address}",
                "CONTROLLER_LISTENER_NAMES": "CONTROLLER", "LISTENER_SECURITY_PROTOCOL_MAP": "PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT",
                "OFFSETS_TOPIC_REPLICATION_FACTOR": 1, "TRANSACTION_STATE_LOG_REPLICATION_FACTOR": 1, "TRANSACTION_STATE_LOG_MIN_ISR": 1, "GROUP_INITIAL_REBALANCE_DELAY_MS": 0, "AUTO_CREATE_TOPICS_ENABLE": "false",
                "LOG_FLUSH_INTERVAL_MESSAGES": 1, "GROUP_MIN_SESSION_TIMEOUT_MS": 1000}        # the last one, so that a test need not wait 10 s for a dead reader
    name = subprocess.run(["docker", "run", "-d", "-p", f"{address}:{port}", *(word for key, value in settings.items() for word in ("-e", f"KAFKA_{key}={value}")),
                           "apache/kafka-native:4.4.0"], capture_output=True, text=True, check=True).stdout.strip()
    try:
        first = Topic(address, "first")
        first.wait_for(threading.Event())
        while True:                                     # a moment longer, until it can say how far a group is
            with suppress(KafkaException):
                first.left("first")
                break
        yield address, name
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.fixture
def new_url(server):
    """Makes a new set of databases with empty tables, as often as you call it: people, whose address you get, two shards and the views."""
    made = []

    def new_url() -> str:
        name = f"test_{next(NUMBERS)}"
        with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
            for new, template in zip([*urls_of(name), views_url(name)], [*urls_of("resourcehub"), views_url("resourcehub")]):
                db.execute(f"CREATE DATABASE {new} TEMPLATE {template} STRATEGY file_copy")
                made.append(new)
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
