"""A real server and people who use it, for the tests that go through HTTP."""
import contextlib
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import httpx
import uvicorn

from clock import DemoClock
from helpers import FRIDAY_10AM, open_database, pass_on, urls_of, views_on, views_url
from log import Log
from main import DEMO_PASSWORD, build, demo_codes

APPS = {}                           # address -> the app that runs there, in this process
REDIS = "redis://127.0.0.1:1"        # nobody there, until conftest.py has started one
MANY = 1_000_000                    # the tests ask more than a person does. test_limit.py is about the limit
HERE = Path(__file__).parent.parent
WINDOW = {"start": "2027-01-09T09:00", "end": "2027-01-09T18:30"}
SLOT = {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}


@contextmanager
def running(app):
    """The app on a free port of this machine, stopped at the end."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    address = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    APPS[address] = app
    try:
        yield address
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def cache_of(url) -> str:
    """The cache that goes with this database: test_7 has number 7."""
    return f"{REDIS}/{url.rpartition('_')[2]}"


@contextmanager
def programs(url, count, folder, *options, start=("main.py",)):
    """The real program, as often as asked, in processes of their own. Gives (address, process) for each."""
    with contextlib.ExitStack() as sockets:
        free = [sockets.enter_context(socket.socket()) for _ in range(count)]
        for one in free:
            one.bind(("127.0.0.1", 0))
        ports = [one.getsockname()[1] for one in free]
    started = [subprocess.Popen([sys.executable, HERE / start[0], *start[1:], "--demo", "--name", f"copy{n}", "--port", str(port), *options],
                                cwd=folder, env={"CACHE_URL": cache_of(url), "REQUEST_LIMIT": str(MANY)} | os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "VIEWS_URL": views_url(url)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
               for n, port in enumerate(ports, start=1)]
    try:
        for program, port in zip(started, ports):
            while socket.socket().connect_ex(("127.0.0.1", port)):
                assert program.poll() is None, "the program did not start"
                time.sleep(0.02)
        yield [(f"http://127.0.0.1:{port}", program) for program, port in zip(started, ports)]
    finally:
        for program in started:
            program.send_signal(signal.SIGCONT)
            program.kill()
            program.wait()


def demo_app(url, start=FRIDAY_10AM, shards=None, log=None, cache_url=None, most_requests=MANY, **more):
    """One copy of the program. Call it again with the same address for another copy."""
    shards = shards or open_database(url)
    clock = DemoClock(shards.people, start)
    return build(shards, views_on(shards, clock), clock, demo_codes(shards.people), "op", log and Log(log), cache_url or cache_of(url), most_requests, **more)


def made_from_events(path) -> bool:
    """Lists that a reader fills. The page of one item is not one of them."""
    return bool(re.fullmatch(r"/api/(items|items/[^/]*/(free|activity)|activity|notifications|borrowing|equipment|requests)", path.partition("?")[0]))


class Person:
    """One browser without the pictures: a cookie jar and a new key for every change."""

    def __init__(self, address, email=None, password=DEMO_PASSWORD):
        self.address = address
        self.web = httpx.Client(base_url=address, trust_env=False, timeout=60,      # the server closes a line after 5 idle seconds, so end it before
                                limits=httpx.Limits(max_connections=200, keepalive_expiry=4))
        if email:
            answer = self.web.post("/api/session", json={"email": email, "password": password})
            assert answer.status_code == 200, answer.text

    def get(self, path, **query):
        if made_from_events(path) and (app := APPS.get(self.address)):             # a moment has passed since the last change
            pass_on(app.state.catalog)
        return self.web.get(path, params=query or None)

    def send(self, method, path, body=None, key=None):
        return self.web.request(method, path, json=body, headers={"Idempotency-Key": key or str(uuid.uuid4())})

    def post(self, path, body=None, key=None):
        return self.send("POST", path, body, key)

    def item(self, code="EQ-1001"):
        return self.get(f"/api/items/{code}").json()

    def wait(self, minutes):
        """Time passes, and everything due is done, as the workers would do a moment later. See test_jobs.py for real workers."""
        assert self.post("/api/demo/wait", {"minutes": minutes}).status_code == 200
        if app := APPS.get(self.address):
            app.state.catalog.apply_deadlines()


def every_page(person, path, **query) -> list:
    """Walk from the first page to the last."""
    lines, after = [], None
    while True:
        answer = person.web.get(httpx.URL(path).copy_merge_params(query | ({"after": after} if after else {})))
        if "Many people are searching" in answer.text:          # do what it says. Tests are quicker than people
            time.sleep(0.05)
            continue
        page = answer.json()
        lines += page["lines"]
        after = page["next"]
        if after is None:
            return lines
