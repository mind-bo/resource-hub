"""python stopping_booking.py POINT WHAT CODE KEY: one copy that does one request, and kills itself at this point, or freezes. Points are before every
statement and around every commit. Without a kill, it prints its points. WHAT: borrow, borrow a taken one, approve or cancel."""
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fastapi.testclient import TestClient

import database
from main import DEMO_PASSWORD, build, clock_of, demo_codes, open_shards, open_views

last, passed = int(sys.argv[1]), []
what, code, key = sys.argv[2:]


def before(name, function):
    def run(*given, **options):
        passed.append(name)
        if len(passed) == last:
            os.kill(os.getpid(), signal.SIGSTOP if os.environ.get("FREEZE") else signal.SIGKILL)
        return function(*given, **options)
    return run


shards = open_shards()
clock = clock_of(shards.people, True)
app = build(shards, open_views(clock), clock, demo_codes(shards.people), "op", cache_url=os.environ["CACHE_URL"], most_requests=1_000_000)
web = TestClient(app)
who = "ana" if what == "approve" else "ben"
assert web.post("/api/session", json={"email": f"{who}@example.com", "password": DEMO_PASSWORD}).status_code == 200
at = f"/api/items/{code}/reservations"
path, body = {"approve": (f"{at}/R-1/approve", None), "cancel": (f"{at}/R-1/cancel", None)}.get(what, (at, {"kind": "Borrow now", "end": "2027-01-08T17:00"}))

database.Counting.execute = before("statement", database.Counting.execute)
database.note = before("around a commit", database.note)
answer = web.post(path, json=body, headers={"Idempotency-Key": key})
print(answer.status_code, answer.text)
print(",".join(passed))
