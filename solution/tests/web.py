"""A real server and people who use it, for the tests that go through HTTP."""
import threading
import time
import uuid
from contextlib import contextmanager

import httpx
import uvicorn

from clock import DemoClock
from database import Database
from helpers import FRIDAY_10AM
from log import Log
from main import DEMO_PASSWORD, build, counted_codes, next_code

WINDOW = {"start": "2027-01-09T09:00", "end": "2027-01-09T18:30"}
SLOT = {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}


@contextmanager
def running(app, **settings):
    """The app on a free port of this machine, stopped at the end."""
    server = uvicorn.Server(uvicorn.Config(app, **{"host": "127.0.0.1", "log_level": "warning"} | settings | {"port": 0}))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def demo_app(file, start=FRIDAY_10AM, database=None, new_code=None):
    database = database or Database(file)
    return build(database, DemoClock(database, start), new_code or counted_codes(next_code(database)), "op",
                 Log(file.with_suffix(".log")))


class Person:
    """One browser without the pictures: a cookie jar and a new key for every change."""

    def __init__(self, address, email=None, password=DEMO_PASSWORD):
        self.web = httpx.Client(base_url=address, trust_env=False, timeout=60,      # the server closes a line after 5 idle seconds, so end it before
                                limits=httpx.Limits(max_connections=200, keepalive_expiry=4))
        if email:
            answer = self.web.post("/api/session", json={"email": email, "password": password})
            assert answer.status_code == 200, answer.text

    def get(self, path, **query):
        return self.web.get(path, params=query)

    def send(self, method, path, body=None, key=None):
        return self.web.request(method, path, json=body, headers={"Idempotency-Key": key or str(uuid.uuid4())})

    def post(self, path, body=None, key=None):
        return self.send("POST", path, body, key)

    def item(self, code="EQ-1001"):
        return self.get(f"/api/items/{code}").json()

    def wait(self, minutes):
        assert self.post("/api/demo/wait", {"minutes": minutes}).status_code == 200


def every_page(person, path, **query) -> list:
    """Walk from the first page to the last."""
    lines, after = [], None
    while True:
        page = person.web.get(httpx.URL(path).copy_merge_params(query | ({"after": after} if after else {}))).json()
        lines += page["lines"]
        after = page["next"]
        if after is None:
            return lines
