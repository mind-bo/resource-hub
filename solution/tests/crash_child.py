"""Hands over R-1 with the real app, and dies at the n-th SQL statement.

python crash_child.py <file> <kind of database> <n> <session token>"""
import os
import signal
import sys

from fastapi.testclient import TestClient

from broken import NoTransactions
from database import Database
from helpers import FRIDAY_10AM
from clock import DemoClock
from main import build

file, kind, last, token = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
steps = []


def step(statement):
    """SQLite calls this just before it runs a statement."""
    steps.append(statement)
    if len(steps) == last:
        os.kill(os.getpid(), signal.SIGKILL)


class Mortal(NoTransactions if kind == "NoTransactions" else Database):
    @property
    def connection(self):
        db = super().connection
        db.set_trace_callback(step)
        return db


database = Mortal(file)
web = TestClient(build(database, DemoClock(database, FRIDAY_10AM), lambda: "4821", "op"), cookies={"session": token})
steps.clear()
answer = web.post("/api/items/EQ-1001/reservations/R-1/handover", json={"code": "4821", "condition": "Good"},
                  headers={"Idempotency-Key": "h"})
assert answer.status_code == 200
if last == len(steps) + 1:          # saved, and the answer is about to leave
    os.kill(os.getpid(), signal.SIGKILL)
print(len(steps), *[" ".join(s.split())[:60] for s in steps], sep="\n")
